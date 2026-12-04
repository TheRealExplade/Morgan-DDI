"""A-series ablation, stage 4: P1-v2 (ChEMBL + the public Veith CYP3A4 screen).

    python -m ddi.evalh.ablation_v2 pool        # pooled table, dedup counts -> .cache/ablation/p1_stage4/
    python -m ddi.evalh.ablation_v2 fit         # S0 + butina + fpident P1-v2, leakage asserted in code
    python -m ddi.evalh.ablation_v2 gate        # v1 refit (reproduction) + v1/v2 gate and coverage tables

The protocol is in DECISIONS.md ("Stage 4 PROTOCOL"), written before any v2
number was read. Nothing committed is edited: v2 uses new modules and new files.
The Veith file stays outside the repository (path below; CC BY 4.0, not committed).
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path

import joblib
import numpy as np

from ddi.evalh import ablation as A
from ddi.evalh import ablation_p1 as P1
from ddi.evalh import baselines as B
from ddi.evalh.runner import RESULTS
from ddi.evalh.splits import GROUPINGS
from ddi.models.domain import MIN_TANIMOTO, tanimoto_matrix

VEITH_CSV = Path("/home/banu/external-data/tdc_cyp3a4_veith/cyp3a4_veith_tdc.csv")
VEITH_SHA256 = "471c1f8c3462ec4109f05d53b956c8404c4d25f64880800a47eb4f8ce109ae87"
VEITH_ROWS, VEITH_ACTIVE = 12328, 5110
VEITH_SOURCE = "Veith2009:AID1851:TDC"
OUT = A.CACHE / "p1_stage4"
CELLS = ("S0",) + tuple(GROUPINGS)           # S0 = no held-out drug; butina/fpident serve S1 and S2
FINGERPRINT_FAMILIES = ("random_forest", "xgboost", "rbf_svm")
GRAPH_DEPTHS = (3, 5)                        # fixed in DECISIONS.md before any number
VERSION = "p1-stage4-v2"


# ----------------------------------------------------------------------- pooling

def load_veith() -> list[dict]:
    raw = VEITH_CSV.read_bytes()
    if hashlib.sha256(raw).hexdigest() != VEITH_SHA256:
        raise SystemExit("the Veith file does not match the hash recorded in DECISIONS.md")
    rows = list(csv.DictReader(raw.decode("utf-8").splitlines()))
    ones = sum(int(r["Y"]) for r in rows)
    if len(rows) != VEITH_ROWS or ones != VEITH_ACTIVE:
        raise SystemExit(f"Veith counts {len(rows)}/{ones} differ from the recorded {VEITH_ROWS}/{VEITH_ACTIVE}")
    return rows


def pool() -> dict:
    """Cached by the two input hashes (the build takes ~17 minutes)."""
    cache = OUT / "pooled.joblib"
    if cache.exists():
        got = joblib.load(cache)
        if got["key"] == (VEITH_SHA256, joblib.load(P1.COMMITTED / "model.joblib")["input_sha256"]):
            return got["pool"]
    P = _build_pool()
    OUT.mkdir(parents=True, exist_ok=True)
    joblib.dump({"key": (VEITH_SHA256, P["report"]["chembl_input_sha256"]), "pool": P}, cache, compress=3)
    return P


def _build_pool() -> dict:
    """The pooled labelled table: ChEMBL (committed curation, unchanged) plus the
    Veith rows that are not already in ChEMBL by full InChIKey. ChEMBL wins on overlap."""
    from ddi.data.chem.features import feature_smiles_from
    from ddi.property_ml import train as T
    from ddi.property_ml.curate import ENDPOINTS, fingerprint, structure

    chembl, _, curation, _ = T.dataset(P1.CSV_PATH, None, ENDPOINTS["cyp3a4"])
    base = joblib.load(P1.COMMITTED / "model.joblib")
    if curation["sha256"] != base["input_sha256"]:
        raise SystemExit("the ChEMBL input differs from the committed run")
    for m in chembl:
        m["origin"] = "chembl"
    chembl_label = {m["structure_key"]: m["label"] for m in chembl}

    rows = load_veith()
    fail, by_key = Counter(), {}
    for r in rows:
        try:
            key, std = structure(r["Drug"])
            fingerprint(key, std)
        except (ValueError, RuntimeError):
            fail["standardisation_or_features"] += 1
            continue
        by_key.setdefault(key, {"std": std, "labels": [], "cids": []})
        by_key[key]["labels"].append(int(r["Y"]))
        by_key[key]["cids"].append(r["Drug_ID"])
    veith, merged, conflict, overlap = [], 0, 0, Counter()
    for key, e in sorted(by_key.items()):
        merged += len(e["labels"]) - 1
        if len(set(e["labels"])) != 1:
            conflict += 1
            continue
        label = e["labels"][0]
        if key in chembl_label:
            overlap[(chembl_label[key], label)] += 1
            continue
        veith.append({"structure_key": key, "smiles": e["std"], "label": label,
                      "compound_ids": sorted(set(e["cids"])), "assay_ids": ["AID1851"],
                      "document_ids": ["PMC2783980"], "sources": [VEITH_SOURCE],
                      "usable_rows": len(e["labels"]), "origin": "veith"})
    pooled = chembl + veith
    arrays = T.feature_arrays(pooled)
    smiles = [feature_smiles_from(m["smiles"]) for m in pooled]
    n_overlap = sum(overlap.values())
    report = {
        "veith_file_sha256": VEITH_SHA256, "veith_rows": len(rows), "veith_active": VEITH_ACTIVE,
        "veith_standardisation_failures": dict(fail), "veith_rows_merged_same_inchikey": merged,
        "veith_conflicting_structures_dropped": conflict,
        "veith_structures_after_cleaning": len(by_key) - conflict,
        "overlap_with_chembl_full_inchikey": n_overlap,
        "overlap_label_agreement": {"chembl0_veith0": overlap[(0, 0)], "chembl1_veith1": overlap[(1, 1)],
                                    "chembl0_veith1": overlap[(0, 1)], "chembl1_veith0": overlap[(1, 0)]},
        "veith_only_added": len(veith), "veith_only_active": sum(m["label"] for m in veith),
        "chembl_structures": len(chembl), "chembl_active": sum(m["label"] for m in chembl),
        "pooled_structures": len(pooled), "pooled_active": sum(m["label"] for m in pooled),
        "chembl_input_sha256": curation["sha256"]}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pooled_report.json").write_text(json.dumps(report, indent=2))
    return {"molecules": pooled, "arrays": arrays, "smiles": smiles, "report": report,
            "chembl_seen": set(curation["structures_seen"]), "base": base}


# ------------------------------------------------------------------------- fitting

def fit_setting_v2(arrays, smiles, y, groups, parts):
    """The committed ``train.fit_setting`` logic over the extended family set.
    Test scores are computed once, after the winner, calibrator and threshold are frozen."""
    from sklearn.metrics import average_precision_score
    from sklearn.linear_model import LogisticRegression
    from ddi.evalh.metrics import threshold_from_validation
    from ddi.property_ml import evaluate as E
    from ddi.property_ml import train as T
    from ddi.property_ml.ensemble import MeanEnsemble
    from ddi.property_ml.graph import GraphClassifier
    from ddi.property_ml.runtime import logit

    train, cal, val, test = (parts[k] for k in E.FOLDS)
    fps = arrays["fps"]
    sims = {k: E.nearest(fps, parts[k], train) for k in ("validation", "test")}
    val_mask = sims["validation"] >= MIN_TANIMOTO
    feats = {"descriptor": arrays["desc"], "fps": fps}

    def raw(model, kind, idx):
        if kind == "smiles":
            return model.predict_proba([smiles[i] for i in idx])[:, 1]
        return model.predict_proba(feats[kind][idx])[:, 1]

    fit, report = {}, {}

    def finish(family, model, kind, raw_ap, trials, params):
        calibrator = LogisticRegression(random_state=E.SEED).fit(logit(raw(model, kind, cal)), y[cal])
        pv = calibrator.predict_proba(logit(raw(model, kind, val)))[:, 1]
        threshold = E.selected_threshold(y[val], pv, val_mask)
        diagnostic = threshold if threshold is not None else threshold_from_validation(y[val], pv)
        report[family] = {"parameters": params, "tuning": trials, "raw_validation_auprc": raw_ap,
                          "threshold": threshold, "classification_threshold": diagnostic,
                          "validation": E.operating_metrics(y[val], pv, sims["validation"], threshold)}
        if threshold is None:
            report[family]["validation"]["all"] = E.measurements(y[val], pv, diagnostic)
            report[family]["validation"]["in_domain"] = E.measurements(
                y[val][val_mask], pv[val_mask], diagnostic)
        fit[family] = (model, calibrator, kind)

    cands = T.candidates(y[train], ("descriptor",) + FINGERPRINT_FAMILIES)
    for family, options in cands.items():
        kind = "descriptor" if family == "descriptor" else "fps"
        trials = []
        for m in options:
            print(f"  fitting {family}", flush=True)
            m.fit(feats[kind][train], y[train])
            trials.append((float(average_precision_score(y[val], raw(m, kind, val))), m))
        ap, model = max(trials, key=lambda t: t[0])
        finish(family, model, kind, ap, [{"validation_auprc": a, "parameters": T.parameters(m)}
                                         for a, m in trials], T.parameters(model))
    trials = []
    for depth in GRAPH_DEPTHS:
        t0 = time.time()
        g = GraphClassifier(depth=depth).fit([smiles[i] for i in train], y[train],
                                             ([smiles[i] for i in val], y[val]))
        trials.append((float(average_precision_score(y[val], raw(g, "smiles", val))), g))
        print(f"  graph depth {depth}: val AP {trials[-1][0]:.4f}, epoch {g.best_epoch}, "
              f"{time.time() - t0:.0f}s", flush=True)
    ap, g = max(trials, key=lambda t: t[0])
    finish("graph", g, "smiles", ap, [{"validation_auprc": a, "parameters": m.get_params(),
                                        "best_epoch": m.best_epoch} for a, m in trials], g.get_params())
    best2 = sorted(FINGERPRINT_FAMILIES, key=lambda f: -report[f]["raw_validation_auprc"])[:2]
    ens = MeanEnsemble([fit[f][0] for f in best2], best2)
    finish("ensemble", ens, "fps", float(average_precision_score(y[val], raw(ens, "fps", val))),
           [], {"members": best2})

    winner = max((k for k in fit if k != "descriptor"), key=lambda k: (
        report[k]["threshold"] is not None,
        report[k]["validation"]["in_domain"]["auprc"] or 0,
        -(report[k]["validation"]["in_domain"]["brier"] or 1)))
    # Frozen. Only now score TEST, once.
    scored = {k: c.predict_proba(logit(raw(m, kind, test)))[:, 1] for k, (m, c, kind) in fit.items()}
    test_mask = sims["test"] >= MIN_TANIMOTO
    for k, pp in scored.items():
        cutoff, diagnostic = report[k]["threshold"], report[k]["classification_threshold"]
        metrics = E.operating_metrics(y[test], pp, sims["test"], cutoff)
        if cutoff is None:
            metrics["all"] = E.measurements(y[test], pp, diagnostic)
            metrics["in_domain"] = E.measurements(y[test][test_mask], pp[test_mask], diagnostic)
        report[k]["test"] = metrics
        report[k]["test"]["all"]["ci95"] = E.intervals(
            y[test], pp, groups[test], diagnostic, scored["descriptor"] if k != "descriptor" else None)
        report[k]["test"]["in_domain"]["ci95"] = E.intervals(
            y[test][test_mask], pp[test_mask], groups[test][test_mask], diagnostic,
            scored["descriptor"][test_mask] if k != "descriptor" else None)
    return report, fit, winner, scored, sims["test"]


def chembl_only(y, scores, sims, origin, threshold):
    """Non-gating diagnostic: the winner's test metrics on the ChEMBL rows of the fold."""
    from ddi.property_ml import evaluate as E
    m = origin == "chembl"
    if m.sum() < 2 or len(np.unique(y[m])) < 2:
        return {"n": int(m.sum())}
    r = E.operating_metrics(y[m], scores[m], sims[m], threshold)
    return {"n": int(m.sum()), "n_in_domain": r["in_domain"]["n"], "auroc_in_domain": r["in_domain"]["auroc"],
            "auprc_in_domain": r["in_domain"]["auprc"], "emitted": r["emitted"],
            "accepted_precision": r["accepted_precision"]}


def fit_cell(cell: str, P: dict) -> dict:
    """P1-v2 for one cell. ``S0`` holds out nothing; a grouping holds out every
    validation- and test-fold drug of that grouping, as stage 2 did."""
    from ddi.data.store import default_store
    from ddi.property_ml import evaluate as E

    store = default_store()
    mol, arrays, smiles = P["molecules"], P["arrays"], P["smiles"]
    keys = arrays["keys"].tolist()
    origin = np.array([m["origin"] for m in mol])
    held, held_skel, held_fp = [], set(), np.zeros((0, 1024), dtype=np.uint8)
    drop = by_skel = by_sim = np.zeros(len(keys), dtype=bool)
    if cell != "S0":
        held = P1.held_out_drugs(cell)
        bits = B.load_bits(store)
        fps_h = []
        for k in held:
            d = store.get_drug(k)
            if d is not None and d.inchikey_skeleton:
                held_skel.add(d.inchikey_skeleton)
            if k in bits:
                fps_h.append(bits[k])
        held_fp = np.asarray(fps_h, dtype=np.uint8)
        drop, by_skel, by_sim = P1.exclusion_mask(keys, arrays["fps"], held_skel, held_fp)
    keep = ~drop
    kept = {k: (v[keep] if k != "names" else v) for k, v in arrays.items()}
    kept_smiles = [s for s, kp in zip(smiles, keep) if kp]
    kept_mol = [m for m, kp in zip(mol, keep) if kp]
    k_origin = origin[keep]
    y = np.asarray([m["label"] for m in kept_mol])
    _, scaffold = E.groups_for(kept["fps"], kept["keys"].tolist(), kept["scaffolds"].tolist())
    E.SEED = P1.P1_SEED
    parts = E.partition(y, scaffold, None)

    # ---- leakage assertions, on the pooled export and again on the Veith rows alone
    kept_skel = {k.split("-", 1)[0] for k in kept["keys"].tolist()}
    max_sim = {"pooled": 0.0, "veith": 0.0}
    if len(held_fp):
        max_sim["pooled"] = float(tanimoto_matrix(held_fp, kept["fps"]).max())
        vm = k_origin == "veith"
        max_sim["veith"] = float(tanimoto_matrix(held_fp, kept["fps"][vm]).max())
    v_skel = {k.split("-", 1)[0] for k, o in zip(kept["keys"].tolist(), k_origin) if o == "veith"}
    assert not (kept_skel & held_skel), "a held-out skeleton remains in the pooled training export"
    assert not (v_skel & held_skel), "a held-out skeleton remains among the Veith rows"
    assert max_sim["pooled"] < P1.NEAR and max_sim["veith"] < P1.NEAR, \
        "a held-out drug has a near-duplicate in the training export"

    t0 = time.time()
    report, fit, winner, scored, sim_test = fit_setting_v2(kept, kept_smiles, y, scaffold, parts)
    row = report[winner]
    passed, cond = P1.gate(row, row["test"])
    test = row["test"]
    diag = chembl_only(y[parts["test"]], scored[winner], sim_test, k_origin[parts["test"]], row["threshold"])
    model, calibrator, _ = fit[winner]
    seen = kept_skel | ({k.split("-", 1)[0] for k in P["chembl_seen"]} if cell == "S0" else set())
    art = {**P["base"], "family": winner, "estimator": model, "calibrator": calibrator,
           "reference": kept["fps"][parts["train"]], "threshold": row["threshold"],
           "eligible_for_rule_hypotheses": bool(passed), "version": f"{VERSION}-{cell}",
           "seen_skeletons": sorted(seen), "input_sha256": P["report"]["chembl_input_sha256"],
           "veith_sha256": VEITH_SHA256}
    d_out = OUT / cell
    d_out.mkdir(parents=True, exist_ok=True)
    joblib.dump(art, d_out / "model.joblib", compress=3)
    audit = {"cell": cell, "model": art["version"], "n_heldout_drugs": len(held),
             "n_heldout_with_fingerprint": int(len(held_fp)), "n_export_before": len(keys),
             "n_export_dropped": int(drop.sum()), "n_dropped_by_skeleton": int(by_skel.sum()),
             "n_dropped_by_similarity_only": int((by_sim & ~by_skel).sum()),
             "n_dropped_chembl": int((drop & (origin == "chembl")).sum()),
             "n_dropped_veith": int((drop & (origin == "veith")).sum()),
             "n_export_after": int(keep.sum()), "n_export_after_veith": int((k_origin == "veith").sum()),
             "max_tanimoto_heldout_to_export": round(max_sim["pooled"], 4),
             "max_tanimoto_heldout_to_veith_rows": round(max_sim["veith"], 4),
             "selected_family": winner, "n_test": len(parts["test"]),
             "n_test_in_domain": test["in_domain"]["n"], "emitted": test["emitted"],
             "precision": test["accepted_precision"], "precision_lower": cond["_prec_low"],
             "ap_gain_over_descriptor_lower": cond["_ap_low"], "gate_pass": bool(passed),
             "failed_conditions": ";".join(k for k, v in cond.items() if not k.startswith("_") and not v),
             "threshold": row["threshold"], "seed": P1.P1_SEED, "fit_seconds": round(time.time() - t0),
             "chembl_only_test": diag}
    (d_out / "audit.json").write_text(json.dumps(audit, indent=2, default=float))
    (d_out / "evaluation.json").write_text(json.dumps(
        {"scaffold": {"selection": winner, "models": report}}, indent=2, default=float))
    (d_out / "metadata.json").write_text(json.dumps(
        {"version": art["version"], "eligible_for_rule_hypotheses": bool(passed),
         "threshold": row["threshold"], "seed": P1.P1_SEED}, indent=2))
    return audit


def phase_pool() -> None:
    print(json.dumps(pool()["report"], indent=2), flush=True)


def phase_fit() -> None:
    P = pool()
    print(json.dumps(P["report"], indent=2), flush=True)
    for cell in CELLS:
        print("fit", cell, flush=True)
        print(json.dumps(fit_cell(cell, P), indent=2, default=float), flush=True)


# --------------------------------------------------- v1 refit, gate and coverage

def v1_refit(grouping: str) -> tuple[dict, dict, str]:
    """Re-run the stage-2 retrain into a scratch directory with the committed code,
    capturing the report the committed code discards. Must reproduce the stage-2 audit."""
    from ddi.property_ml import train as T
    captured = {}
    orig, out = T.fit_setting, P1.OUT
    scratch = OUT / "v1_refit"

    def spy(*a, **k):
        r = orig(*a, **k)
        captured["report"], captured["winner"] = r[0], r[2]
        return r

    T.fit_setting, P1.OUT = spy, scratch
    try:
        audit = P1.fit_excluded(grouping)
    finally:
        T.fit_setting, P1.OUT = orig, out
    old = json.loads((out / f"{grouping}.audit.json").read_text())
    for k in ("selected_family", "emitted", "precision", "threshold", "gate_pass"):
        assert audit[k] == old[k], f"v1 refit does not reproduce stage 2 on {k}: {audit[k]} vs {old[k]}"
    return captured["report"], captured["winner"], audit


def coverage(path: Path | None, cell: str, v2: bool) -> dict:
    """Applicability-domain coverage of the universe drugs and the accepted claims."""
    from ddi.data.store import default_store
    store = default_store()
    from ddi.evalh.runner import Data
    grouping = "butina" if cell == "S0" else cell
    table = A.PropertyTable.build(Data(grouping, A._chosen()["radius"], A.LABEL).keys, store)
    if v2:
        from ddi.evalh import ablation_v2_down as D
        with D.use_v2():
            prem = P1.P1Premises(path, table, store)
            return _coverage_rows(prem, table, store)
    prem = P1.P1Premises(path, table, store)
    return _coverage_rows(prem, table, store)


def _coverage_rows(prem, table, store) -> dict:
    status = Counter()
    n_struct = 0
    for k in table.keys:
        d = store.get_drug(k)
        if d is None:
            continue
        a = prem.pred.assess([d], store)[0]
        status[a["status"]] += 1
        n_struct += a["status"] != "no_structure"
    in_dom = sum(v for s, v in status.items()
                 if s in {"accepted", "below_threshold", "experimental_only"})
    return {"n_universe_drugs": len(table.keys), "n_with_structure": int(n_struct),
            "n_in_domain": int(in_dom),
            "in_domain_share_of_universe": round(in_dom / len(table.keys), 4),
            "in_domain_share_of_structured": round(in_dom / max(n_struct, 1), 4),
            "n_accepted_claims": len(prem.claim), "status_counts": dict(status)}


def phase_gate() -> None:
    from ddi.property_ml.curate import ENDPOINTS  # noqa: F401
    rows = []

    def add(version, cell, model, report, winner, audit, cov, extra=None):
        t = report[winner]["test"]
        ci = t["in_domain"].get("ci95", {})
        rows.append({
            "p1": version, "cell": cell, "model": model, "family": winner,
            "n_test": audit.get("n_test", ""), "n_test_in_domain": t["in_domain"]["n"],
            "auroc_in_domain": t["in_domain"].get("auroc"), "auprc_in_domain": t["in_domain"].get("auprc"),
            "auroc_lo": (ci.get("auroc") or [None, None])[0], "auroc_hi": (ci.get("auroc") or [None, None])[1],
            "auprc_lo": (ci.get("auprc") or [None, None])[0], "auprc_hi": (ci.get("auprc") or [None, None])[1],
            "auroc_all": t["all"].get("auroc"), "auprc_all": t["all"].get("auprc"),
            "emitted": t["emitted"], "precision": t["accepted_precision"],
            "precision_lower": audit["precision_lower"], "ap_gain_lower": audit["ap_gain_over_descriptor_lower"],
            "threshold": audit["threshold"], "gate_pass": audit["gate_pass"],
            "failed_conditions": audit.get("failed_conditions", ""),
            "domain_coverage_test": t["domain_coverage"],
            "universe_in_domain_share": cov["in_domain_share_of_universe"],
            "universe_in_domain_n": cov["n_in_domain"], "universe_n": cov["n_universe_drugs"],
            "accepted_claims": cov["n_accepted_claims"],
            "status_counts": json.dumps(cov["status_counts"], sort_keys=True), **(extra or {})})

    ev = json.loads((P1.COMMITTED / "evaluation.json").read_text())["scaffold"]
    c_audit = P1.committed_audit()
    c_audit["n_test"] = ev["models"][ev["selection"]]["test"]["all"]["n"]
    add("v1", "S0", c_audit["model"], ev["models"], ev["selection"], c_audit,
        coverage(P1.COMMITTED / "model.joblib", "S0", False))
    for g in GROUPINGS:
        rep, win, aud = v1_refit(g)
        aud["n_test"] = aud["n_test"]
        add("v1", g, aud["model"], rep, win, aud, coverage(OUT / "v1_refit" / f"{g}.joblib", g, False))
    for cell in CELLS:
        d = OUT / cell
        audit = json.loads((d / "audit.json").read_text())
        ev2 = json.loads((d / "evaluation.json").read_text())["scaffold"]
        diag = audit["chembl_only_test"]
        add("v2", cell, audit["model"], ev2["models"], ev2["selection"], audit,
            coverage(d / "model.joblib", cell, True),
            {"chembl_only_n": diag.get("n"), "chembl_only_auroc_in_domain": diag.get("auroc_in_domain"),
             "chembl_only_auprc_in_domain": diag.get("auprc_in_domain"),
             "chembl_only_emitted": diag.get("emitted"),
             "chembl_only_precision": diag.get("accepted_precision")})
    fam = []
    for cell in CELLS:
        ev2 = json.loads((OUT / cell / "evaluation.json").read_text())["scaffold"]
        for f, r in ev2["models"].items():
            fam.append({"cell": cell, "family": f, "selected": f == ev2["selection"],
                        "raw_validation_auprc": r["raw_validation_auprc"],
                        "val_in_domain_auprc": r["validation"]["in_domain"].get("auprc"),
                        "emission_threshold": r["threshold"],
                        "test_in_domain_auroc": r["test"]["in_domain"].get("auroc"),
                        "test_in_domain_auprc": r["test"]["in_domain"].get("auprc"),
                        "test_emitted": r["test"]["emitted"],
                        "test_accepted_precision": r["test"]["accepted_precision"]})
    A._write(RESULTS / "ablation_stage4_p1_gate_v1v2.csv", rows)
    A._write(RESULTS / "ablation_stage4_p1_families_v2.csv", fam)
    rep = json.loads((OUT / "pooled_report.json").read_text())
    (RESULTS / "ablation_stage4_pooling_v2.json").write_text(json.dumps(rep, indent=2))
    print(f"wrote {len(rows)} gate rows and {len(fam)} family rows", flush=True)


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    fns = {"pool": phase_pool, "fit": phase_fit, "gate": phase_gate}
    if not args or args[0] not in fns:
        raise SystemExit(f"usage: python -m ddi.evalh.ablation_v2 {{{'|'.join(fns)}}}")
    fns[args[0]]()


if __name__ == "__main__":
    main()
