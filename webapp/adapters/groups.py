"""Adapter for the six-class drug-group subsystem and its v1.1 evidence gate.

Calls `ddi.drug_groups.runtime.Study.demo` in both modes on the same input: the v1 unfiltered
mode and the filtered mode with the curated gate. Running both is what lets the page show a
withheld candidate beside the v1 finding it replaced, which is the point of the gate.

Model artifact, thresholds, applicability domain, gate policy and rule book are all the
committed ones. Nothing is retrained or retuned.
"""

from __future__ import annotations

import json
import threading
import time
from copy import copy
from pathlib import Path

from ddi.drug_groups.data import CLASSES
from ddi.drug_groups.gate import Gate
from ddi.drug_groups.fit import FLOOR, NEAR
from ddi.drug_groups.runtime import ANCHORS, RULEBOOK, Study
from ui.readonly import ReadOnlyStore

from ..config import Config

NAME = "drug-groups"
ROLE = "Six-class molecular group classification and DG-001..DG-004 group-interaction rules"

LABELS = {"sert": "SERT", "maoa": "MAO-A", "maob": "MAO-B",
          "cox1": "COX-1", "cox2": "COX-2", "herg": "hERG"}
_LOCK = threading.Lock()


class GroupsAdapter:
    def __init__(self, config: Config, services_provider=None):
        self.config = config
        self.services_provider = services_provider
        self._plain: Study | None = None
        self._filtered: Study | None = None
        self._gate: Gate | None = None

    def _studies(self) -> tuple[Study, Study]:
        with _LOCK:
            if self._plain is None:
                store, model = Path(self.config.store), Path(self.config.group_model)
                gate = Gate()
                plain = Study(store, model)
                # The standalone Study uses a per-thread SQLite pool. Flask
                # serves repeated requests on different threads, so use the
                # dashboard's cross-thread, read-only connection instead.
                read_only = self.services_provider().store if self.services_provider else ReadOnlyStore(store)
                plain.store = plain.services.store = read_only
                if self.services_provider is not None:
                    plain.services.registry = self.services_provider().registry
                filtered = copy(plain)
                filtered.gate = gate
                filtered.scores = plain.scores
                self._gate, self._plain, self._filtered = gate, plain, filtered
            return self._plain, self._filtered

    @property
    def gate(self) -> Gate | None:
        return self._gate

    def version(self) -> str:
        return self._studies()[0].version

    def analyse(self, names: list[str]) -> dict:
        """Both modes on the same names, plus the rule book and the gate policy."""
        started = time.perf_counter()
        plain, filtered = self._studies()
        v1 = plain.demo(names)
        v11 = filtered.demo(names)
        return {"v1": v1, "filtered": v11,
                "models": {k: {"family": m["family"], "threshold": m["threshold"],
                               "domain_floor": FLOOR, "domain_ceiling": NEAR}
                           for k, m in plain.artifact["models"].items()},
                "rules": json.loads(RULEBOOK.read_bytes()),
                "anchors": json.loads(ANCHORS.read_bytes()),
                "gate_policy": self._gate.policy if self._gate else None,
                "classes": {k: {"label": LABELS.get(k, k), "target": CLASSES[k][0],
                                "description": CLASSES[k][1]} for k in CLASSES},
                "elapsed_s": round(time.perf_counter() - started, 3)}


def drug_entry(document: dict, drug_key: str) -> dict | None:
    """The per-drug block from a demo document, matched on InChIKey-derived key."""
    for entry in document.get("drugs", []):
        if entry.get("inchikey") and drug_key.endswith(entry["inchikey"]):
            return entry
    return None


def group_rows(filtered_drug: dict | None, plain_drug: dict | None,
               models: dict | None = None) -> list[dict]:
    """One row per class: score, threshold, domain status, gate verdict, evidence kind.

    SERT is included deliberately. Its probability is shown as a diagnostic with the gate
    verdict that withholds it, because hiding the score would hide the reason.
    """
    if filtered_drug is None and not models:
        return []
    filtered_drug = filtered_drug or {}
    gate_log = filtered_drug.get("gate") or {}
    retrieved = filtered_drug.get("retrieved") or {}
    rows = []
    predictions = filtered_drug.get("predictions") or {}
    for key in models or predictions:
        prediction = predictions.get(key, {})
        model = (models or {}).get(key, {})
        decision = gate_log.get(key) or {}
        rows.append({
            "group": key, "label": LABELS.get(key, key),
            "training_target": CLASSES[key][0],
            "family": model.get("family"),
            "domain_floor": model.get("domain_floor"),
            "domain_ceiling": model.get("domain_ceiling"),
            "probability": prediction.get("probability"),
            "similarity": prediction.get("similarity"),
            "threshold": prediction.get("threshold", model.get("threshold")),
            "model_status": prediction.get("status", filtered_drug.get("status", "not_assessed")),
            "model_version": prediction.get("model"),
            "gate_outcome": decision.get("outcome"),
            "gate_checks": decision.get("checks", []),
            "retrieved": key in retrieved,
            "retrieved_source": (retrieved.get(key) or {}).get("source"),
            "retrieved_evidence": (retrieved.get(key) or {}).get("evidence"),
        })
    for key, entry in retrieved.items():
        if key in (models or predictions):
            continue
        # A retrieved-only membership (anticoagulant, say) is still an active premise, so the
        # gate judges it. Same row shape as a predicted row, so the table never renders a hole.
        decision = gate_log.get(key) or {}
        rows.append({
            "group": key, "label": LABELS.get(key, key),
            "training_target": CLASSES[key][0] if key in CLASSES else None,
            "probability": None, "similarity": None, "threshold": None,
            "model_status": None, "model_version": None,
            "gate_outcome": decision.get("outcome"), "gate_checks": decision.get("checks", []),
            "retrieved": True, "retrieved_source": entry.get("source"),
            "retrieved_evidence": entry.get("evidence")})
    return rows


def pair_entry(document: dict, pair_key: list[str]) -> dict | None:
    wanted = sorted(pair_key)
    for pair in document.get("pairs", []):
        if sorted(pair.get("pair_key", [])) == wanted:
            return pair
    return None
