"""The store, opened read-only. The UI never writes.

``ddi.data.store.Store.__init__`` creates the parent directory, runs
``create_all`` and migrates columns: right for an ingest, wrong for a viewer.
This subclass skips all three and opens the SQLite file with ``mode=ro``, so a
write is refused by SQLite itself ("attempt to write a readonly database"),
not by convention. Every read method is inherited unchanged, which is the
point: the UI reads through exactly the code the CLI reads through.
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from sqlalchemy import create_engine

from ddi import cli
from ddi.data.cache import DiskCache, Fetcher, Response, httpx_transport
from ddi.data.registry import Registry
from ddi.data.store import DEFAULT_URL, Store


class ReadOnlyStore(Store):
    def __init__(self, path: str | Path) -> None:      # noqa: D107 -- no super(): see module doc
        p = Path(path).resolve()
        if not p.is_file():
            raise FileNotFoundError(
                f"no store at {p}. Build it with `make data` (or set DDI_DB to an existing "
                "sqlite:/// store); the UI only reads a store, it never creates one.")
        self.path = p
        uri = f"{p.as_uri()}?mode=ro"
        self.engine = create_engine("sqlite://", creator=lambda: sqlite3.connect(
            uri, uri=True, check_same_thread=False))


def store_path_from_env() -> Path:
    """The store `ddi check` would open: DDI_DB if set, else data/ddi.sqlite."""
    url = os.environ.get("DDI_DB", DEFAULT_URL)
    if not url.startswith("sqlite:///") or url.startswith("sqlite:///:memory:"):
        raise ValueError(f"the UI opens a SQLite file store read-only; DDI_DB={url!r} is not one")
    return Path(url.removeprefix("sqlite:///"))


class ViewerCache(DiskCache):
    """Replay the CLI's on-disk cache and keep newly fetched answers in memory."""

    def __init__(self, root: str | Path) -> None:
        super().__init__(root)
        self.responses: dict[str, Response] = {}

    def get(self, url: str) -> Response | None:
        return self.responses.get(url) or super().get(url)

    def put(self, resp: Response) -> None:
        self.responses[resp.url] = resp


def services() -> cli.Services:
    cache = ViewerCache(os.environ.get("DDI_CACHE_DIR", ".cache/http"))
    transport = None if os.environ.get("DDI_OFFLINE") == "1" else httpx_transport()
    return cli.Services(ReadOnlyStore(store_path_from_env()), Registry(Fetcher(cache, transport)))
