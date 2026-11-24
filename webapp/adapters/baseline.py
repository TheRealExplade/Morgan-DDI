"""Adapter for the validated baseline: identity, DDInter, P1 CYP3A4, R2 rules, X1 reconciliation.

It calls `ui.bridge.run_check`, the seam the validated viewer already uses, which invokes the
real `ddi check --json` Typer command in-process and returns whatever it printed, byte for
byte, including the CLI's own forbidden-phrase guard. Nothing about P1, R2 or the tiering is
reimplemented here.

The one composition this module performs is attaching `property_predictor` to the read-only
`Services`, exactly as `ddi.cli.default_services` does, because `ui.readonly.services()` omits
it and P1 is therefore off in the validated viewer. The store stays read-only.
"""

from __future__ import annotations

import threading
import time

from ddi import cli
from ddi.data.cache import Fetcher, httpx_transport
from ddi.data.registry import Registry
from ddi.property_ml.runtime import load
from ui import bridge
from ui.readonly import ReadOnlyStore, ViewerCache

from ..config import Config

NAME = "baseline-p1-r2"
ROLE = "Identity resolution, DDInter retrieval, CYP3A4 P1 inference, R2 mechanistic rules, X1 tiering"
_BUILD_LOCK = threading.Lock()


class BaselineAdapter:
    """Thin wrapper over `ddi check --json` with P1 enabled."""

    def __init__(self, config: Config):
        self.config = config
        self._services: cli.Services | None = None
        self._p1_version: str | None = None
        self.p1_error: str | None = None

    def services(self) -> cli.Services:
        """Read-only services, built once. Raises if the store is absent; never creates one."""
        with _BUILD_LOCK:
            if self._services is None:
                cache = ViewerCache(self.config.http_cache)
                transport = None if self.config.offline else httpx_transport(timeout=5)
                predictor = None
                try:
                    predictor = load(self.config.p1_model)
                except Exception as exc:
                    if self.config.public_demo:
                        raise
                    self.p1_error = f"{type(exc).__name__}: {exc}"
                self._p1_version = predictor.artifact.get("version") if hasattr(
                    predictor, "artifact") else None
                self._services = cli.Services(
                    store=ReadOnlyStore(self.config.store),
                    registry=Registry(Fetcher(cache, transport, max_retries=0)),
                    property_predictor=predictor)
            return self._services

    @property
    def p1_version(self) -> str | None:
        return self._p1_version

    def check(self, names: list[str]) -> dict:
        """Run the real CLI command. Returns its JSON plus the argv that produced it."""
        started = time.perf_counter()
        result = bridge.run_check(self.services(), names)
        return {"output": result.output, "exit_code": result.exit_code,
                "argv": list(result.argv), "elapsed_s": round(time.perf_counter() - started, 3)}


def section(pair: dict, route: str) -> dict | None:
    return next((s for s in pair.get("sections", []) if s.get("route") == route), None)


def documented_record(pair: dict) -> dict | None:
    sec = section(pair, "documented")
    return ((sec.get("record") or {}).get("documented_interaction") if sec else None)


def rules_record(pair: dict) -> dict:
    sec = section(pair, "rules")
    return (sec.get("record") or {}) if sec else {}


def findings(pair: dict) -> list[dict]:
    """R2 findings as the engine recorded them, directional and with their premises."""
    return list(rules_record(pair).get("findings") or [])


def p1_assessments(pair: dict) -> list[dict]:
    return list(rules_record(pair).get("p1_assessments") or [])


def tier_of(pair: dict, route: str) -> int | None:
    sec = section(pair, route)
    return sec.get("tier") if sec else None
