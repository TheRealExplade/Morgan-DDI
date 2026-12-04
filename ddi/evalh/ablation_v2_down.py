"""Stage 4 downstream: A9, A7 and A10 with the P1 of a chosen version.

    python -m ddi.evalh.ablation_v2_down v1 all     # reproduction: stage-2/3 code, scratch outputs, compared
    python -m ddi.evalh.ablation_v2_down v2 all     # P1-v2 premises -> results/ablation_stage4_v2_*.csv

The committed stage-2 and stage-3 drivers are called unchanged. This module only
(1) swaps the property model they load (artifact directories and the predictor
class, so a graph or ensemble estimator can score), and (2) redirects their
output files, so no committed result is overwritten. v1 is run through the same
driver first: its rows must reproduce the committed CSVs or nothing is reported.
"""

from __future__ import annotations

import csv
import json
import re
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import joblib
import numpy as np

from ddi import phrases
from ddi.data.chem.features import (REPRESENTATION_VERSION, feature_smiles, featurizable,
                                    representation_from_smiles)
from ddi.evalh import ablation as A
from ddi.evalh import ablation_p1 as P1
from ddi.evalh import ablation_v2 as V
from ddi.evalh import ablation_x1 as X1
from ddi.evalh.runner import RESULTS
from ddi.models.domain import tanimoto_matrix
from ddi.property_ml import runtime as R
from ddi.property_ml.graph import GraphClassifier

SCRATCH = V.OUT / "v1_repro"
RENAME = re.compile(r"^ablation_stage[23]_(.*)_v1\.csv$")


class V2Predictor(R.Predictor):
    """``Predictor`` whose estimator may be a graph model (it scores feature
    SMILES, not fingerprints) or an ensemble. For any other estimator ``assess``
    is the base class's, line for line."""

    def __init__(self, artifact: dict):
        super().__init__(artifact)
        for m in getattr(artifact["estimator"], "members", []):
            if hasattr(m, "n_jobs"):
                m.set_params(n_jobs=1)
        self.graph = isinstance(artifact["estimator"], GraphClassifier)

    def assess(self, drugs, store):
        drugs = list(drugs)
        pending = {}
        for d in drugs:
            if d.drug_key in self._scored:
                continue
            if not featurizable(d):
                self._scored[d.drug_key] = self.context(d, "no_structure", phrase=phrases.OUTSIDE_DOMAIN)
                continue
            if d.inchikey_skeleton in self.seen:
                self._scored[d.drug_key] = self.context(d, "seen_in_curated_export")
                continue
            cached = store.get_representation(d.inchikey, REPRESENTATION_VERSION)
            rep = cached or representation_from_smiles(d.drug_key, feature_smiles(d))
            pending[d.drug_key] = (d, rep.ecfp4_bits, feature_smiles(d))
        if pending:
            entries = list(pending.values())
            x = np.asarray([bits for _, bits, _ in entries], dtype=np.uint8)
            smiles = [s for _, _, s in entries]
            with R.threadpool_limits(limits=4, user_api="blas"):
                sim = tanimoto_matrix(x, self.artifact["reference"]).max(axis=1)
            keep = (sim >= self.artifact["min_tanimoto"]) & (sim < self.artifact["near_duplicate_tanimoto"])
            scores = np.full(len(x), np.nan)
            if keep.any():
                est = self.artifact["estimator"]
                raw = (est.predict_proba([s for s, k in zip(smiles, keep) if k])[:, 1] if self.graph
                       else est.predict_proba(x[keep])[:, 1])
                scores[keep] = self.artifact["calibrator"].predict_proba(R.logit(raw))[:, 1]
            for i, (drug, _, _) in enumerate(entries):
                self._scored[drug.drug_key] = self._assessed_score(
                    drug, float(sim[i]), float(scores[i]) if keep[i] else None)
        return [self._scored[d.drug_key] for d in drugs]


@contextmanager
def use_v2():
    """The stage-2/3 drivers read ``P1.OUT``/``P1.COMMITTED`` and import ``Predictor``
    when they build premises: point them at the P1-v2 artifacts."""
    view = V.OUT / "view"
    view.mkdir(parents=True, exist_ok=True)
    for g in V.GROUPINGS:
        link = view / f"{g}.joblib"
        if not link.exists():
            link.symlink_to((V.OUT / g / "model.joblib").resolve())
        (view / f"{g}.audit.json").write_text((V.OUT / g / "audit.json").read_text())
    saved = (P1.OUT, P1.COMMITTED, R.Predictor)
    P1.OUT, P1.COMMITTED, R.Predictor = view, V.OUT / "S0", V2Predictor
    try:
        yield
    finally:
        P1.OUT, P1.COMMITTED, R.Predictor = saved


@contextmanager
def redirect(version: str):
    """Send every ``A._write`` of the stage-2/3 drivers to a new file; a7 arrays and
    thresholds go to a per-version directory instead of the committed cache."""
    orig, cache = A._write, X1.CACHE
    target = SCRATCH if version == "v1" else RESULTS
    target.mkdir(parents=True, exist_ok=True)

    def write(path, rows):
        m = RENAME.match(Path(path).name)
        if not m:
            raise RuntimeError(f"unexpected output name {path}")
        name = m.group(1) if version == "v1" else f"ablation_stage4_{version}_{m.group(1)}.csv"
        orig(target / (f"{name}.csv" if version == "v1" else name), rows)

    X1.CACHE = V.OUT / f"a7_{version}"
    X1.CACHE.mkdir(parents=True, exist_ok=True)
    A._write = write
    try:
        yield
    finally:
        A._write, X1.CACHE = orig, cache


def fit_a7() -> None:
    """``ablation_x1.phase_fit`` without its refusal when a property-model gate failed:
    then no premise exists, the predicted columns are zero and A7 equals A6's feature set."""
    from ddi.data.store import default_store
    from ddi.evalh import baselines as B
    from ddi.evalh import metrics as M
    from ddi.evalh.runner import SEEDS, Data
    from ddi.evalh.splits import GROUPINGS
    from ddi.models import domain as DOM
    from ddi.models import pairwise as Pw
    store = default_store()
    cfg = A._chosen()
    use_gpu = Pw.gpu_available()
    bits = B.load_bits(store)
    audits, thresholds = [], {}
    for grouping in GROUPINGS:
        d = Data(grouping, cfg["radius"], A.LABEL)
        base = A.PropertyTable.build(d.keys, store)
        prem = X1._premises(grouping, base, store)
        drug_max = d.drug_max("S0")
        for train_setting, serves in (("S0", ("S0",)), ("S1", ("S1", "S2"))):
            pm, art = prem[train_setting]
            table = X1.with_predicted(base, pm.claim)
            vp, vy, _ = d.eval_pairs(train_setting, "val")
            v_in = DOM.in_domain(DOM.pair_domain(drug_max, vp))
            for seed in SEEDS:
                t0 = time.time()
                tp, ty = d.train_pairs(train_setting, seed)
                audits.append(X1.audit_fit(grouping, train_setting, d.keys, tp, pm, art, store, bits)
                              | {"seed": seed, "p1_gate_pass": pm.eligible})
                model = A.train_a6(table, tp, ty, vp, vy, d.fps, d.desc, drug_max,
                                   params=cfg["params"], seed=seed, use_gpu=use_gpu)
                pv = model.probabilities(vp[v_in], d.fps, d.desc)
                thresholds[f"{grouping}|{train_setting}|{seed}"] = float(
                    M.threshold_from_validation(vy[v_in], pv))
                print(f"A7 {grouping} seed{seed} {train_setting}: {len(ty)} pairs, "
                      f"{time.time() - t0:.0f}s, {len(pm.claim)} predicted claims, gate {pm.eligible}",
                      flush=True)
                for setting in serves:
                    z = np.load(A._npz(grouping, setting))
                    pairs, inside = z["pairs"], z["inside"]
                    probs = np.full(len(pairs), np.nan)
                    probs[inside] = model.probabilities(pairs[inside], d.fps, d.desc)
                    np.save(X1.CACHE / f"a7_{grouping}_{setting}_seed{seed}.npy", probs)
    (X1.CACHE / "a7_thresholds.json").write_text(json.dumps(thresholds, indent=2))
    A._write(RESULTS / "ablation_stage3_audit_v1.csv", audits)
    print(f"{len(audits)} audit rows, all passed", flush=True)


def run(version: str) -> None:
    ctx = use_v2() if version == "v2" else _null()
    with ctx, redirect(version):
        print(f"== {version}: A9", flush=True)
        P1.phase_apply()
        print(f"== {version}: A7 fits", flush=True)
        fit_a7()
        print(f"== {version}: A7 and A10 metrics", flush=True)
        X1.phase_metrics()


@contextmanager
def _null():
    yield


def compare_v1(tol: float = 1e-6) -> dict:
    """The v1 re-run through this driver against the committed stage-2 and stage-3 CSVs."""
    pairs = {"a9": "ablation_stage2_a9_v1.csv", "audit": "ablation_stage3_audit_v1.csv",
             "a7": "ablation_stage3_a7_v1.csv", "a7_paired": "ablation_stage3_a7_paired_v1.csv",
             "a7_vs_a9": "ablation_stage3_a7_vs_a9_v1.csv", "a10": "ablation_stage3_a10_v1.csv",
             "a10_tiers": "ablation_stage3_a10_tiers_v1.csv"}
    out = {}
    for tag, committed in pairs.items():
        new = list(csv.DictReader((SCRATCH / f"{tag}.csv").open(encoding="utf-8")))
        old = list(csv.DictReader((RESULTS / committed).open(encoding="utf-8")))
        if len(new) != len(old):
            raise RuntimeError(f"{tag}: {len(new)} rows against {len(old)} committed")
        worst, cells = 0.0, 0
        for a, b in zip(new, old):
            for k, v in b.items():
                if k not in a:
                    raise RuntimeError(f"{tag}: column {k} missing")
                try:
                    d = abs(float(a[k]) - float(v))
                except ValueError:
                    if k in {"p1_model", "audit"} or a[k] == v:
                        continue
                    raise RuntimeError(f"{tag}: {k} differs: {a[k]!r} vs {v!r}")
                worst, cells = max(worst, d), cells + 1
        if worst > tol:
            raise RuntimeError(f"{tag}: v1 does not reproduce the committed rows (max diff {worst:.3e})")
        out[tag] = {"rows": len(new), "numeric_cells": cells, "max_abs_diff": worst}
    (V.OUT / "v1_reproduction_check.json").write_text(json.dumps(out, indent=2))
    return out


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2 or args[0] not in ("v1", "v2") or args[1] != "all":
        raise SystemExit("usage: python -m ddi.evalh.ablation_v2_down {v1|v2} all")
    run(args[0])
    if args[0] == "v1":
        print(json.dumps(compare_v1(), indent=2), flush=True)


if __name__ == "__main__":
    main()
