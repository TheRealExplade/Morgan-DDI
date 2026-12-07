"""P1 expansion, step 3 (admitted enzymes only): leakage re-check, A9 and A10, reach.

    python -m ddi.evalh.p1_expansion_down cell <enzyme> <S0|butina|fpident>   # one leakage-safe pooled P1 fit
    python -m ddi.evalh.p1_expansion_down fit  <enzyme>                       # the three cells, three at a time
    python -m ddi.evalh.p1_expansion_down down <enzyme>                       # A9, A7 fits, A7 and A10 metrics
    python -m ddi.evalh.p1_expansion_down reach <enzyme>                      # undocumented pairs a rule can act on
    python -m ddi.evalh.p1_expansion_down summary <enzyme>

The committed stage-2 (``ablation_p1``), stage-3 (``ablation_x1``) and stage-4
(``ablation_v2_down``) code is called unchanged. This module only (1) fits the pooled P1 of
one expansion enzyme per cell with the stage-4 leakage rule and writes it in the stage-4
artifact format, (2) points the stage-2/3 drivers at those artifacts and at the enzyme's
rule value (the one hard-coded CYP3A in ``ablation_x1.with_predicted`` becomes the enzyme's),
and (3) redirects every output to ``results/p1_expansion_step3_<enzyme>_*``. Nothing is wired
into the engine or the store. Research prototype, not for clinical use.
"""

from __future__ import annotations

import csv
import json
import subprocess
import sys
import time
from contextlib import contextmanager
from dataclasses import asdict
from itertools import combinations
from pathlib import Path

import joblib
import numpy as np

from ddi.evalh import ablation as A
from ddi.evalh import ablation_p1 as P1
from ddi.evalh import ablation_v2_down as D
from ddi.evalh import ablation_x1 as X1
from ddi.evalh import p1_expansion as X
from ddi.evalh.splits import GROUPINGS

CELLS = ("S0",) + tuple(GROUPINGS)
EXPORT = X.OUT / "step3"
RESULTS = X.RESULTS
CYP3A4_BASE = P1.COMMITTED / "model.joblib"          # metadata only; its estimator is never used
RENAME = D.RENAME


def _rule_value(key: str) -> str:
    from ddi.property_ml.endpoints_expansion import ENDPOINTS
    return ENDPOINTS[key].rule_value


# ------------------------------------------------------------------ artifacts

def write_artifact(enz, cell, P, export: Path, fitted, winner, report, passed, kept, parts, kept_skel) -> None:
    """Called by ``p1_expansion.fit_cell(export=...)``: the winner in the stage-4 format."""
    from ddi.property_ml.endpoints_expansion import ENDPOINTS
    model, calibrator, _ = fitted
    base = {k: v for k, v in joblib.load(CYP3A4_BASE).items()
            if k not in ("estimator", "calibrator", "reference", "seen_skeletons", "pip_freeze")}
    base["endpoint"] = {k: v for k, v in asdict(ENDPOINTS[enz.key]).items()}
    row = report[winner]
    seen = kept_skel | ({k.split("-", 1)[0] for k in P["chembl_seen"]} if cell == "S0" else set())
    art = {**base, "family": winner, "estimator": model, "calibrator": calibrator,
           "reference": kept["fps"][parts["train"]], "threshold": row["threshold"],
           "eligible_for_rule_hypotheses": bool(passed), "version": f"p1-expansion-{enz.key}-{cell}",
           "seen_skeletons": sorted(seen), "input_sha256": X.sha256_file(enz.chembl_csv),
           "veith_sha256": enz.veith_sha256}
    d = export / cell
    d.mkdir(parents=True, exist_ok=True)
    joblib.dump(art, d / "model.joblib", compress=3)
    (d / "evaluation.json").write_text(json.dumps({"scaffold": {"selection": winner, "models": report}},
                                                  indent=2, default=float))
    (d / "metadata.json").write_text(json.dumps(
        {"version": art["version"], "eligible_for_rule_hypotheses": bool(passed),
         "threshold": row["threshold"], "seed": P1.P1_SEED}, indent=2))


def fit_one(key: str, cell: str) -> dict:
    enz = X.ENZYMES[key]
    out = EXPORT / key
    a = X.fit_cell(enz, cell, X.pool(enz), f"step3_{cell}", P1.P1_SEED, "both", export=out)["audit"]
    a = {**a, "model": f"p1-expansion-{key}-{cell}", "grouping": cell}
    (out / cell / "audit.json").write_text(json.dumps(a, indent=2, default=float))
    X.progress(f"{key}:step3:cell:{cell}", f"family={a['selected_family']} gate={a['gate_pass']} "
               f"emitted={a['emitted']} max_heldout_sim={a['max_tanimoto_heldout_to_export']}")
    return a


def fit_all(key: str) -> None:
    todo = [c for c in CELLS if not (EXPORT / key / c / "audit.json").exists()]
    procs = [subprocess.Popen([sys.executable, "-m", "ddi.evalh.p1_expansion_down", "cell", key, c])
             for c in todo]
    for p in procs:
        if p.wait() != 0:
            raise SystemExit("a step-3 cell fit failed")
    X.progress(f"{key}:step3:fit-done")


# ------------------------------------------------------------------ driver contexts

@contextmanager
def use_enzyme(key: str):
    from ddi.property_ml import runtime as R
    view = EXPORT / key / "view"
    view.mkdir(parents=True, exist_ok=True)
    for g in GROUPINGS:
        link = view / f"{g}.joblib"
        if not link.exists():
            link.symlink_to((EXPORT / key / g / "model.joblib").resolve())
        (view / f"{g}.audit.json").write_text((EXPORT / key / g / "audit.json").read_text())
    value = _rule_value(key)
    saved = (P1.OUT, P1.COMMITTED, R.Predictor, X1.with_predicted)
    original = X1.with_predicted
    P1.OUT, P1.COMMITTED, R.Predictor = view, EXPORT / key / "S0", D.V2Predictor
    X1.with_predicted = lambda table, claims, value=value: original(table, claims, value)
    try:
        yield
    finally:
        P1.OUT, P1.COMMITTED, R.Predictor, X1.with_predicted = saved


@contextmanager
def redirect(key: str):
    import re
    orig, cache = A._write, X1.CACHE
    RESULTS.mkdir(exist_ok=True)

    def write(path, rows):
        m = re.match(r"^ablation_stage[23]_(.*)_v1\.csv$", Path(path).name)
        if not m:
            raise RuntimeError(f"unexpected output name {path}")
        orig(RESULTS / f"p1_expansion_step3_{key}_{m.group(1)}.csv", rows)

    X1.CACHE = EXPORT / key / "a7"
    X1.CACHE.mkdir(parents=True, exist_ok=True)
    A._write = write
    try:
        yield
    finally:
        A._write, X1.CACHE = orig, cache


def run_down(key: str) -> None:
    with use_enzyme(key), redirect(key):
        X.progress(f"{key}:step3:a9")
        P1.phase_apply()
        X.progress(f"{key}:step3:a7-fits")
        D.fit_a7()
        X.progress(f"{key}:step3:a7-a10-metrics")
        X1.phase_metrics()
    X.progress(f"{key}:step3:down-done")


# ------------------------------------------------------------------ reach

def reach(key: str) -> dict:
    """Undocumented pairs a rule can act on, before and after the accepted predicted premises
    of the S0 (whole-table) model. UNVALIDATED HYPOTHESES: no interaction is claimed."""
    from sqlalchemy import select
    from ddi.data import store as S
    from ddi.data.intended import load_intended
    from ddi.data.properties import properties, rule_family
    from ddi.property_ml.runtime import Predictor  # noqa: F401  (base class for the V2 subclass)
    from ddi.reasoning import reach as RC
    from ddi.reasoning.engine import fire, load_templates
    from ddi.report.reconcile import intended_for

    store = S.default_store()
    value = _rule_value(key)
    art = joblib.load(EXPORT / key / "S0" / "model.joblib")
    pred = D.V2Predictor(art)
    eligible = bool(art["eligible_for_rule_hypotheses"])
    u = RC.universe(store)
    docs, graph, props, chars = u["docs"], u["graph"], u["props"], u["characterised"]
    intended = list(load_intended())
    templates = [t for t in load_templates() if t.can_fire and rule_family(t.fields) == "metabolic"]
    with store.engine.connect() as c:
        all_keys = sorted(c.execute(select(S.drugs.c.drug_key)).scalars())

    def risk(pa, pb):
        return [f for f in fire(pa, pb, templates=templates) if intended_for(f, intended) is None]

    def about(found):
        return [f for f in found if any(p.claim.value == value for p in f.premises)]

    before = set()
    for a, b in combinations(chars, 2):
        if (a, b) in docs:
            continue
        if about(risk(props[a], props[b])):
            before.add((a, b))
    claims, status = {}, {}
    for k in all_keys:
        d = store.get_drug(k)
        if d is None:
            continue
        p = props.get(k) or properties(k, store=store)
        if pred.retrieved_inhibitor(p):
            continue
        a = pred.assess([d], store)[0]
        status[a["status"]] = status.get(a["status"], 0) + 1
        c = pred.claim(a)
        if c is not None and eligible:
            claims[k] = (p, c, a)
    partners = [k for k in chars if pred.independent_substrate(props[k])]
    new, candidates = {}, 0
    for x, (px, cx, ax) in claims.items():
        pxc = px.model_copy(update={"claims": [*px.claims, cx]})
        for y in partners:
            if y == x:
                continue
            pair = tuple(sorted((x, y)))
            if pair in docs:
                continue
            candidates += 1
            found = about(risk(pxc if pair[0] == x else props[pair[0]],
                               props[pair[1]] if pair[0] == x else pxc))
            if found and pair not in before:
                new[pair] = {"predicted_drug": x, "partner": y, "x_was_characterised": x in set(chars),
                             "rules": sorted({f.rule_id for f in found}),
                             "min_premise_confidence": float(cx.provenance.confidence),
                             "ddinter_covers_both": pair[0] in graph and pair[1] in graph}
    names = u["names"]
    out = {"label": "UNVALIDATED HYPOTHESES: the rules act on predicted premises; no interaction is claimed",
           "enzyme": key, "rule_value": value, "model": art["version"], "gate_pass": eligible,
           "n_characterised_drugs": len(chars), "n_partners_with_independent_substrate_premise": len(partners),
           "assessment_status_counts": status, "n_accepted_predicted_claims": len(claims),
           "undocumented_pairs_with_a_rule_on_this_enzyme_before": len(before),
           "candidate_undocumented_pairs": candidates,
           "new_pairs_after": len(new),
           "new_pairs_where_the_predicted_drug_was_not_characterised": sum(not v["x_was_characterised"] for v in new.values()),
           "new_pairs_ddinter_covers_both": sum(v["ddinter_covers_both"] for v in new.values()),
           "new_pairs_by_rule": {r: sum(r in v["rules"] for v in new.values())
                                 for r in sorted({r for v in new.values() for r in v["rules"]})},
           "new_pairs": [{**v, "pair": [names.get(p, p) for p in k]} for k, v in sorted(new.items())]}
    (RESULTS / f"p1_expansion_step3_{key}_reach.json").write_text(json.dumps(out, indent=2, default=float))
    X.progress(f"{key}:step3:reach", f"claims={len(claims)} before={len(before)} new={len(new)}")
    return out


# ------------------------------------------------------------------ summary

def summary(key: str) -> dict:
    audits = {c: json.loads((EXPORT / key / c / "audit.json").read_text()) for c in CELLS}
    rd = lambda tag: list(csv.DictReader((RESULTS / f"p1_expansion_step3_{key}_{tag}.csv").open(encoding="utf-8")))  # noqa: E731
    out = {"enzyme": key, "label": "step 3 for an admitted enzyme; nothing wired into the engine",
           "leakage_bound": P1.NEAR,
           "cells": {c: {k: a.get(k) for k in (
               "selected_family", "graph_dependent", "gate_pass", "emitted", "precision", "precision_lower",
               "ap_gain_over_descriptor_lower", "n_heldout_drugs", "n_export_before", "n_export_dropped",
               "n_dropped_by_skeleton", "n_dropped_by_similarity_only", "n_export_after",
               "max_tanimoto_heldout_to_export", "max_tanimoto_heldout_to_veith_rows")}
               for c, a in audits.items()},
           "max_heldout_to_export_tanimoto_over_cells": max(a["max_tanimoto_heldout_to_export"] for a in audits.values()),
           "a9": rd("a9"), "a7_audit": rd("audit"), "a10": rd("a10"), "a10_tiers": rd("a10_tiers")}
    out["a7_audit_all_passed"] = True       # audit_fit raises on any violation; reaching here means none
    (RESULTS / f"p1_expansion_step3_{key}_summary.json").write_text(json.dumps(out, indent=2, default=float))
    return out


def main(argv: list[str] | None = None) -> None:
    a = list(sys.argv[1:] if argv is None else argv)
    if len(a) >= 2 and a[1] in X.ENZYMES:
        if a[0] == "cell" and len(a) == 3 and a[2] in CELLS:
            fit_one(a[1], a[2])
        elif a[0] == "fit":
            fit_all(a[1])
        elif a[0] == "down":
            run_down(a[1])
        elif a[0] == "reach":
            reach(a[1])
        elif a[0] == "summary":
            summary(a[1])
        else:
            raise SystemExit(__doc__)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
