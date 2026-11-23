"""The statistical model's score on one pair: a built component, shown as one.

Reloads run 1's saved S0 boosters (seed 0, both groupings) and picks the
operating threshold on S0 VALIDATION with the harness's rule -- the same path
``scripts/p2_r2_overlap.py`` takes, line for line, so the threshold here
equals the one in the committed reports/p2_r2_overlap.json. Never retrained,
test never read, nothing written.

The score never enters the ladder: it is not reconciled into the pair's
claims, gets no tier here, and is never combined with the mechanism. `ddi
check` does not run P2 either; the panel exists because P2 is a built,
measured component, and RESULTS.md's measured result is printed above it.

Loading takes ~20-30 s (fingerprints for the split universe, the two
boosters, one validation pass each), so it happens once, on first use.
"""

from __future__ import annotations

import json
import threading
from unittest.mock import patch

from ddi import phrases
from ddi.data import store as stores

from .bridge import lock

SEED = 0
TRAIN_SETTING = "S0"
RESULTS_SECTION = "reports/RESULTS.md §2.3"
# Verbatim from reports/RESULTS.md §2.3; a test asserts it is still there.
MEASURED = ("P2 never clears B1 with an interval excluding zero in any S0 or S1 cell, and is "
            "below B1 on the controlled stratum in both settings, both groupings, all seeds.")


class Panel:
    def __init__(self, store: stores.Store) -> None:
        self.store = store
        self.models: dict | None = None
        self.load_lock = threading.Lock()

    def _load(self) -> dict:
        with self.load_lock:
            if self.models is None:
                self.models = self._load_models()
            return self.models

    def _load_models(self) -> dict:
        from ddi.data.labels import PRIMARY
        from ddi.evalh import final as F
        from ddi.evalh import metrics as M
        from ddi.evalh.runner import Data
        from ddi.models import domain as DOM
        cfg = json.loads((F.RESULTS / "p2_chosen_config.json").read_text(encoding="utf-8"))
        radius = int(cfg["radius"])
        out = {}
        for grouping in F.GROUPINGS:
            # The harness imports the default store inside its feature readers.
            # Inject the UI connection for those reads without entering Store.__init__.
            with lock(), patch.object(stores, "default_store", return_value=self.store):
                d = Data(grouping, radius, PRIMARY)
            model = F._load_model(grouping, TRAIN_SETTING, SEED, radius, PRIMARY)
            vp, vy, _ = d.eval_pairs(TRAIN_SETTING, "val")
            v_in = DOM.in_domain(DOM.pair_domain(model.drug_max, vp))
            thr = M.threshold_from_validation(
                vy[v_in], model.probabilities(vp[v_in], d.fps, d.desc))
            out[grouping] = {"data": d, "model": model, "threshold": float(thr),
                             "radius": radius, "label": PRIMARY}
        return out

    def score(self, pair_key: tuple[str, str]) -> dict:
        return score_pair(pair_key, self._load())


def score_pair(pair_key: tuple[str, str], models: dict) -> dict:
    """Per grouping: the PairPrediction for this pair, or why there is none."""
    import numpy as np

    from ddi.models.pairwise import predictions
    a, b = sorted(pair_key)
    rows = []
    for grouping, m in models.items():
        d = m["data"]
        row = {"grouping": grouping, "threshold": m["threshold"], "radius": m["radius"],
               "label_set": m["label"], "model": f"run 1 {TRAIN_SETTING} model, seed {SEED}",
               "prediction": None, "unscorable": None, "s0_fold": None, "phrase": None}
        missing = [k for k in (a, b) if k not in d.idx or not d.scorable[d.idx[k]]]
        if missing:
            row["unscorable"] = ("not scored: " + ", ".join(missing)
                                 + " is outside the split universe or has no fingerprint")
            rows.append(row)
            continue
        arr = np.array([(d.idx[a], d.idx[b])], dtype=np.int32)
        p = predictions(m["model"], arr, d.keys, d.fps, d.desc, threshold=m["threshold"])[0]
        row["prediction"] = p.model_dump(mode="json")
        row["s0_fold"] = d.split.pair_fold(TRAIN_SETTING, a, b)
        row["phrase"] = {"abstained": phrases.OUTSIDE_DOMAIN,
                         "no_positive_signal": phrases.BELOW_THRESHOLD}.get(p.label)
        rows.append(row)
    return {"pair_key": [a, b], "rows": rows}
