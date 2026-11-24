"""Adapter for the experimental direct pairwise P2 model.

Calls `ddi.direct_ddi.runtime.Scorer.check` per pair and returns its document unchanged,
including its own benchmark statement and its recorded limitation that no gain over degree was
established in S0 or S1.

P2 is isolated on purpose. Its first call loads the frozen benchmark split and costs about ten
seconds and a few hundred MB; later calls are cached. If it fails to load, this adapter reports
`unavailable` and the orchestrator keeps every other subsystem's results. A P2 failure never
becomes a negative interaction result, and its score is never combined with P1 or the group
route.
"""

from __future__ import annotations

import threading
import time

from ..config import Config

NAME = "direct-p2"
ROLE = "Experimental direct Morgan-fingerprint pairwise DDInter-label discrimination"
LIMITS = (
    "Experimental. The score discriminates recorded DDInter Moderate/Major labels on a frozen "
    "benchmark; it is not a calibrated clinical interaction probability.",
    "Independent human exposure evaluation showed weak generalization.",
    "A pair absent from the benchmark is unlabelled, which is not a negative outcome.",
)
_LOCK = threading.Lock()


class PairwiseAdapter:
    def __init__(self, config: Config, services_provider):
        self.config = config
        self._services_provider = services_provider
        self._scorer = None
        self._error: str | None = (
            "Live P2 requires the frozen DDInter-dependent benchmark inputs and is "
            "unavailable in the public demo." if config.public_demo else None
        )
        self._load_seconds: float | None = None

    def _ensure(self):
        """Load the frozen benchmark once. A load failure is recorded, not raised."""
        with _LOCK:
            if self._scorer is None and self._error is None:
                started = time.perf_counter()
                try:
                    from ddi.direct_ddi.runtime import Scorer
                    scorer = Scorer(self._services_provider())
                    scorer.data  # force the frozen split to load now, not mid-request
                    self._scorer = scorer
                except Exception as exc:                      # noqa: BLE001 - reported, not raised
                    self._error = "%s: %s" % (type(exc).__name__, exc)
                finally:
                    self._load_seconds = round(time.perf_counter() - started, 2)
            return self._scorer

    @property
    def error(self) -> str | None:
        return self._error

    @property
    def load_seconds(self) -> float | None:
        return self._load_seconds

    def version(self) -> str | None:
        if self.config.public_demo:
            return None
        try:
            from ddi.direct_ddi.runtime import VERSION
            return VERSION
        except Exception:                                      # noqa: BLE001
            return None

    def score(self, names: list[str]) -> dict:
        """One pair. Returns the model's own document, or a recorded unavailability."""
        scorer = self._ensure()
        if scorer is None:
            return {"status": "subsystem_unavailable", "score": None, "threshold": None,
                    "error": self._error, "limitations": list(LIMITS),
                    "note": "P2 could not be loaded in this process. This says nothing about "
                            "the pair; every other subsystem's result still stands."}
        started = time.perf_counter()
        try:
            document = scorer.check(names)
        except Exception as exc:                               # noqa: BLE001
            return {"status": "subsystem_error", "score": None, "threshold": None,
                    "error": "%s: %s" % (type(exc).__name__, exc), "limitations": list(LIMITS)}
        document = dict(document)
        document["limitations"] = list(LIMITS)
        document["elapsed_s"] = round(time.perf_counter() - started, 3)
        return document
