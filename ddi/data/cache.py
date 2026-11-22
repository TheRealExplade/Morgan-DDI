"""On-disk HTTP cache, rate limiting and injectable network access.

Every external call in ``ddi.data`` goes through :class:`Fetcher`. A response is
cached as one JSON file per request, keyed by the full request URL. Network
access is a ``Transport`` passed in by the caller; with ``transport=None`` the
fetcher is offline and a cache miss raises :class:`NetworkDisabled`. That is how
the test suite runs against committed fixtures.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

# A transport takes a URL and returns (status_code, body_text).
Transport = Callable[[str], tuple[int, str]]

# Statuses that are a real answer and safe to cache. 404 matters: PubChem
# answers "No CID found" with a 404, and that answer must be replayable offline.
CACHEABLE = frozenset({200, 404})
RETRYABLE = frozenset({429, 500, 502, 503, 504})


class NetworkDisabled(RuntimeError):
    """Raised on a cache miss when no transport was injected."""


class FetchError(RuntimeError):
    """Raised when a request still fails after every retry."""


@dataclass(frozen=True)
class Response:
    url: str
    status: int
    text: str
    fetched_on: date

    def json(self) -> object:
        return json.loads(self.text)


class DiskCache:
    """A directory of JSON files, one per URL. The URL is stored in the file."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def _path(self, url: str) -> Path:
        return self.root / (hashlib.sha256(url.encode("utf-8")).hexdigest() + ".json")

    def get(self, url: str) -> Response | None:
        p = self._path(url)
        if not p.exists():
            return None
        rec = json.loads(p.read_text(encoding="utf-8"))
        if rec["url"] != url:  # hash collision guard; never expected
            return None
        return Response(url, rec["status"], rec["body"],
                        date.fromisoformat(rec["fetched_on"]))

    def put(self, resp: Response) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        rec = {"url": resp.url, "status": resp.status, "body": resp.text,
               "fetched_on": resp.fetched_on.isoformat()}
        # Unique temp name: concurrent writers of one URL must not collide.
        tmp = self._path(resp.url).with_suffix(f".{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        target = self._path(resp.url)
        for attempt in range(5):
            try:
                tmp.replace(target)
                return
            except PermissionError:
                # Windows: the target is open in another thread (which fetched
                # the same URL). Retry briefly; if it is there, that copy is
                # the same response and ours can go.
                if target.exists() and attempt == 4:
                    tmp.unlink(missing_ok=True)
                    return
                time.sleep(0.05 * (attempt + 1))
        tmp.replace(target)


class RateLimiter:
    """Sliding-window limiter: at most ``max_calls`` per ``period`` seconds.

    ``clock`` and ``sleep`` are injectable so the limit can be tested without
    waiting in real time.
    """

    def __init__(self, max_calls: int, period: float = 1.0, *,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.max_calls = max_calls
        self.period = period
        self._clock = clock
        self._sleep = sleep
        self._calls: deque[float] = deque()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        # Thread-safe: concurrent fetchers share one limit per host.
        with self._lock:
            while True:
                now = self._clock()
                while self._calls and now - self._calls[0] >= self.period:
                    self._calls.popleft()
                if len(self._calls) < self.max_calls:
                    self._calls.append(now)
                    return
                self._sleep(self.period - (now - self._calls[0]))


# Requests per second, per host. PubChem asks for <= 5/s. NLM documents
# 20/s for RxNav; we stay well under it.
DEFAULT_LIMITS = {
    "pubchem.ncbi.nlm.nih.gov": 5,
    "rxnav.nlm.nih.gov": 10,
}


class Fetcher:
    def __init__(self, cache: DiskCache, transport: Transport | None = None, *,
                 limits: dict[str, int] | None = None,
                 max_retries: int = 4, backoff_base: float = 1.0,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.cache = cache
        self.transport = transport
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self._sleep = sleep
        self._limiters = {
            host: RateLimiter(n, clock=clock, sleep=sleep)
            for host, n in (limits or DEFAULT_LIMITS).items()
        }

    def get(self, url: str) -> Response:
        hit = self.cache.get(url)
        if hit is not None:
            return hit
        if self.transport is None:
            raise NetworkDisabled(f"cache miss with network disabled: {url}")

        limiter = self._limiters.get(urlsplit(url).hostname or "")
        last_error: str = ""
        for attempt in range(self.max_retries + 1):
            if attempt:
                self._sleep(self.backoff_base * 2 ** (attempt - 1))
            if limiter is not None:
                limiter.acquire()
            try:
                status, text = self.transport(url)
            except Exception as exc:  # timeouts, resets: retry like a 503
                last_error = f"{type(exc).__name__}: {exc}"
                continue
            if status in RETRYABLE:
                last_error = f"HTTP {status}"
                continue
            resp = Response(url, status, text, datetime.now(timezone.utc).date())
            if status in CACHEABLE:
                self.cache.put(resp)
            return resp
        raise FetchError(f"{url} failed after {self.max_retries + 1} attempts: {last_error}")


def httpx_transport(timeout: float = 30.0) -> Transport:
    """The default live transport.

    Uses the operating system's trust store when ``truststore`` is installed;
    on machines behind TLS-inspecting proxies certifi's bundle alone fails.
    """
    import httpx

    verify: object = True
    try:
        import ssl

        import truststore

        verify = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:
        pass
    # httpx's default User-Agent ("python-httpx/<ver>"). A custom UA string got
    # a 302 to a block page from fda.gov (2026-11-20); the default is honest
    # and accepted everywhere we fetch.
    client = httpx.Client(timeout=timeout, verify=verify)

    def _get(url: str) -> tuple[int, str]:
        r = client.get(url)
        return r.status_code, r.text

    return _get
