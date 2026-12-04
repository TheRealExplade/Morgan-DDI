"""A-series ablation, stage 2: A9 (R2 rules + P1 premises) with a leakage-safe P1.

    python -m ddi.evalh.ablation_p1 fit       # retrain CYP3A4 P1 per grouping, held-out drugs excluded
    python -m ddi.evalh.ablation_p1 apply     # A9 rows -> results/ablation_stage2_*.csv
    python -m ddi.evalh.ablation_p1 report    # reports/ablation_stage2.md and figure

Only CYP3A4 (the endpoint whose admission gate passes on 5 of 5 seeds). A7 and
A10 stay blocked: stage 2 was approved for A9.

Protocol (fixed before any stage-2 number was read)

* S0 holds out no drug, so it uses the committed artifact
  (models/p1-chembl-v37-api-r2-cyp3a4), read only.
* S1 and S2 share their held-out drugs (every validation- and test-fold drug),
  so one retrained P1 per grouping serves both. Its training export drops every
  ChEMBL compound that shares an InChIKey skeleton with a held-out drug or sits
  at Tanimoto >= 0.85 (the committed near-duplicate bound) to one. The runtime
  already refuses a drug whose skeleton is in the export, so excluding the
  held-out drugs is what lets P1 predict for them at all.
* The retrain reuses the committed pipeline unchanged: ``train.dataset``,
  ``evaluate.groups_for`` / ``partition`` (seed 20261123), ``train.fit_setting``
  (default family grid), and the committed scaffold gate. Nothing is tuned.
* If the gate fails, no premise is emitted and A9 equals A8 for that cell.
* The runtime's "documented status" check is NOT applied: in an evaluation it
  would read the label. P1 premises are added for every pair that meets the
  runtime's other conditions (the drug has no retrieved CYP3A inhibitor claim,
  the partner has an independent retrieved FDA CYP3A substrate premise, the
  assessment is accepted).
* A9 is reported as the EXTRA firings it adds to A8: how many, what share of
  the P1-eligible pairs and of all positives they reach, and their precision,
  separately from A8 and never combined into one number.

Writes only new files: .cache/ablation/p1_stage2/ (artifacts), results/ablation_stage2_*.csv
and reports/ablation_stage2.*. Nothing committed is edited.
"""

from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np

from ddi.data.chem.features import REPRESENTATION_VERSION
from ddi.evalh import ablation as A
from ddi.evalh import baselines as B
from ddi.evalh.runner import RESULTS, Data
from ddi.evalh.splits import GROUPINGS, load
from ddi.models.domain import tanimoto_matrix

ROOT = Path(__file__).resolve().parents[2]
CSV_PATH = ROOT / "data/raw/chembl/cyp3a4_v37_api_r2_activities_raw.csv"
COMMITTED = ROOT / "models/p1-chembl-v37-api-r2-cyp3a4"
OUT = A.CACHE / "p1_stage2"
REPORTS = Path("reports")
P1_SEED = 20261123            # the committed run's seed; evaluate.SEED's default
NEAR = 0.85                   # evaluate.NEAR, the committed near-duplicate bound


# ------------------------------------------------------------------ exclusion

def exclusion_mask(keys: list[str], fps: np.ndarray, held_skeletons: set[str],
                   held_fps: np.ndarray, near: float = NEAR) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Rows of the ChEMBL export that must not train a P1 meant to predict for
    the held-out drugs: same connectivity (InChIKey skeleton), or a fingerprint
    at Tanimoto >= ``near`` to any held-out drug. Returns (drop, by_skeleton, by_similarity)."""
    by_skel = np.array([k.split("-", 1)[0] in held_skeletons for k in keys], dtype=bool)
    sim = np.zeros(len(keys))
    if len(held_fps):
        for lo in range(0, len(keys), 512):
            sim[lo:lo + 512] = tanimoto_matrix(fps[lo:lo + 512], held_fps).max(axis=1)
    by_sim = sim >= near
    return by_skel | by_sim, by_skel, by_sim


def gate(row: dict, test: dict) -> tuple[bool, dict]:
    """The committed scaffold gate (train.train / scripts/p1_gate_multiseed.py)."""
    from ddi.property_ml import evaluate as E
    ci = test["in_domain"]["ci95"]
    ap_low = ci.get("auprc_minus_descriptor", [0])[0]
    prec_low = ci.get("precision", [0])[0]
    cond = {"threshold_found": row["threshold"] is not None,
            "emitted_ge_15": test["emitted"] >= E.MIN_EMITTED,
            "precision_ge_0.75": (test["accepted_precision"] or 0) >= .75,
            "precision_lower_ge_0.65": prec_low >= .65,
            "ap_gain_lower_gt_0": ap_low > 0}
    return all(cond.values()), {**cond, "_prec_low": prec_low, "_ap_low": ap_low}


def held_out_drugs(grouping: str) -> list[str]:
    split = load(grouping)
    return sorted(set(split.drugs_in("val")) | set(split.drugs_in("test")))


# ------------------------------------------------------------------ retrain

def fit_excluded(grouping: str) -> dict:
    """Retrain the CYP3A4 P1 without the held-out drugs and score the committed
    gate on its own scaffold test fold. Returns the artifact and an audit row."""
    from ddi.data.store import default_store
    from ddi.property_ml import evaluate as E
    from ddi.property_ml import train as T
    from ddi.property_ml.curate import ENDPOINTS

    store = default_store()
    base = joblib.load(COMMITTED / "model.joblib")           # trusted, committed artifact
    molecules, _, curation, arrays = T.dataset(CSV_PATH, None, ENDPOINTS["cyp3a4"])
    if curation["sha256"] != base["input_sha256"]:
        raise SystemExit("input data differs from the committed run")

    held = held_out_drugs(grouping)
    bits = B.load_bits(store)
    held_skel, held_fp = set(), []
    for k in held:
        d = store.get_drug(k)
        if d is not None and d.inchikey_skeleton:
            held_skel.add(d.inchikey_skeleton)
        if k in bits:
            held_fp.append(bits[k])
    held_fp = np.asarray(held_fp, dtype=np.uint8)
    keys = arrays["keys"].tolist()
    drop, by_skel, by_sim = exclusion_mask(keys, arrays["fps"], held_skel, held_fp)
    keep = ~drop

    kept = {k: (v[keep] if k != "names" else v) for k, v in arrays.items()}
    mol = [m for m, kp in zip(molecules, keep) if kp]
    y = np.asarray([m["label"] for m in mol])
    _, scaffold = E.groups_for(kept["fps"], kept["keys"].tolist(), kept["scaffolds"].tolist())
    E.SEED = P1_SEED
    parts = E.partition(y, scaffold, None)
    t0 = time.time()
    report, fit, winner, _ = T.fit_setting("scaffold", kept, y, scaffold, parts)
    row = report[winner]
    passed, cond = gate(row, row["test"])

    # Leakage audit on the exported structures: nothing held out may remain.
    kept_skel = {k.split("-", 1)[0] for k in kept["keys"].tolist()}
    max_sim = float(tanimoto_matrix(held_fp, kept["fps"]).max()) if len(held_fp) else 0.0
    assert not (kept_skel & held_skel), "a held-out skeleton remains in the training export"
    assert max_sim < NEAR, "a held-out drug has a near-duplicate in the training export"

    model, calibrator, _ = fit[winner]
    art = {**base, "family": winner, "estimator": model, "calibrator": calibrator,
           "reference": kept["fps"][parts["train"]], "threshold": row["threshold"],
           "eligible_for_rule_hypotheses": bool(passed),
           "version": f"p1-stage2-{grouping}-heldout-excluded",
           "seen_skeletons": sorted(kept_skel)}
    OUT.mkdir(parents=True, exist_ok=True)
    joblib.dump(art, OUT / f"{grouping}.joblib", compress=3)
    test = row["test"]
    audit = {"grouping": grouping, "model": art["version"], "n_heldout_drugs": len(held),
             "n_heldout_with_fingerprint": int(len(held_fp)),
             "n_export_before": len(keys), "n_export_dropped": int(drop.sum()),
             "n_dropped_by_skeleton": int(by_skel.sum()),
             "n_dropped_by_similarity_only": int((by_sim & ~by_skel).sum()),
             "n_export_after": int(keep.sum()),
             "max_tanimoto_heldout_to_training_export": round(max_sim, 4),
             "selected_family": winner, "n_test": len(parts["test"]),
             "n_test_in_domain": test["in_domain"]["n"], "emitted": test["emitted"],
             "precision": test["accepted_precision"], "precision_lower": cond["_prec_low"],
             "ap_gain_over_descriptor_lower": cond["_ap_low"], "gate_pass": bool(passed),
             "failed_conditions": ";".join(k for k, v in cond.items()
                                           if not k.startswith("_") and not v),
             "threshold": row["threshold"], "seed": P1_SEED,
             "fit_seconds": round(time.time() - t0)}
    (OUT / f"{grouping}.audit.json").write_text(json.dumps(audit, indent=2, default=float))
    return audit


def committed_audit() -> dict:
    meta = json.loads((COMMITTED / "metadata.json").read_text())
    ev = json.loads((COMMITTED / "evaluation.json").read_text())["scaffold"]
    row = ev["models"][ev["selection"]]
    ci = row["test"]["in_domain"]["ci95"]
    return {"grouping": "both", "model": meta["version"], "n_heldout_drugs": 0,
            "selected_family": ev["selection"], "emitted": row["test"]["emitted"],
            "precision": row["test"]["accepted_precision"],
            "precision_lower": ci["precision"][0],
            "ap_gain_over_descriptor_lower": ci["auprc_minus_descriptor"][0],
            "gate_pass": bool(meta["eligible_for_rule_hypotheses"]),
            "threshold": meta["threshold"], "seed": meta["seed"]}


def phase_fit() -> None:
    for g in GROUPINGS:
        print("fit", g, flush=True)
        a = fit_excluded(g)
        print(json.dumps(a, default=float), flush=True)


# --------------------------------------------------------------------- apply

class P1Premises:
    """Accepted predicted CYP3A-inhibitor claims for the universe, from one artifact."""

    def __init__(self, artifact_path: Path | None, table: A.PropertyTable, store) -> None:
        from ddi.property_ml.runtime import Predictor
        art = joblib.load(artifact_path or COMMITTED / "model.joblib")
        self.pred = Predictor(art)
        self.eligible = bool(art["eligible_for_rule_hypotheses"])
        self.version = art["version"]
        drugs = [store.get_drug(k) for k in table.keys]
        self.has_inh = np.array([self.pred.retrieved_inhibitor(p) for p in table.props])
        self.indep_sub = np.array([self.pred.independent_substrate(p) for p in table.props])
        self.claim: dict[int, object] = {}
        self.status: dict[int, str] = {}
        for i, d in enumerate(drugs):
            if d is None or self.has_inh[i]:
                continue
            a = self.pred.assess([d], store)[0]
            self.status[i] = a["status"]
            c = self.pred.claim(a)
            if c is not None and self.eligible:
                self.claim[i] = c


def a9_cell(z: dict, table: A.PropertyTable, rules: A.RuleScorer, prem: P1Premises
            ) -> dict[str, np.ndarray]:
    """Per-pair arrays: P1-eligible candidates, new firing from a predicted premise,
    and the minimum premise confidence of that firing."""
    from ddi.reasoning.engine import fire
    from ddi.report.reconcile import intended_for
    pairs = z["pairs"]
    a, b = pairs[:, 0], pairs[:, 1]
    cand = ((~prem.has_inh[a]) & prem.indep_sub[b]) | ((~prem.has_inh[b]) & prem.indep_sub[a])
    new = np.zeros(len(pairs), dtype=bool)
    conf = np.full(len(pairs), np.nan)
    for i in np.flatnonzero(cand):
        x, y_ = int(a[i]), int(b[i])
        pa, pb = table.props[x], table.props[y_]
        used = []
        if x in prem.claim and not prem.has_inh[x] and prem.indep_sub[y_]:
            pa = pa.model_copy(update={"claims": [*pa.claims, prem.claim[x]]})
            used.append(prem.claim[x].provenance.confidence)
        if y_ in prem.claim and not prem.has_inh[y_] and prem.indep_sub[x]:
            pb = pb.model_copy(update={"claims": [*pb.claims, prem.claim[y_]]})
            used.append(prem.claim[y_].provenance.confidence)
        if not used:
            continue
        found = fire(pa, pb, templates=rules.templates)
        if any(intended_for(f, rules.intended) is None for f in found):
            new[i] = True
            conf[i] = float(min(used))
    return {"candidate": cand, "new": new, "conf": conf}


def phase_apply(n_boot: int = A.N_BOOT) -> None:
    from ddi.data.store import default_store
    store = default_store()
    rows, gates = [], [committed_audit()]
    for g in GROUPINGS:
        gates.append(json.loads((OUT / f"{g}.audit.json").read_text()))
    cfg = A._chosen()
    for grouping in GROUPINGS:
        d = Data(grouping, cfg["radius"], A.LABEL)
        table = A.PropertyTable.build(d.keys, store)
        rules = A.RuleScorer(table)
        models = {"S0": P1Premises(None, table, store),
                  "S1": P1Premises(OUT / f"{grouping}.joblib", table, store)}
        models["S2"] = models["S1"]
        for setting in A.SETTINGS:
            z = A._load(grouping, setting)
            prem = models[setting]
            res = a9_cell(z, table, rules, prem)
            y, pairs, inside = z["y"], z["pairs"], z["inside"]
            a8 = np.nan_to_num(z["A8"]) > 0
            for stratum in ("full", "controlled"):
                for population, pm in (("all", z[f"mask_{stratum}"]),
                                       ("in_domain", z[f"mask_{stratum}"] & inside)):
                    if pm.sum() < A.MIN_PAIRS or y[pm].min() == y[pm].max():
                        continue
                    yp, cand, new = y[pm], res["candidate"][pm], res["new"][pm]
                    extra = new & ~a8[pm]
                    row = {"config": "A9", "name": A.CONFIG_NAMES["A9"], "setting": setting,
                           "grouping": grouping, "stratum": stratum, "population": population,
                           "label": A.LABEL, "p1_model": prem.version,
                           "p1_gate_pass": prem.eligible, "n_pairs": int(pm.sum()),
                           "n_p1_eligible_pairs": int(cand.sum()),
                           "n_a8_fired": int(a8[pm].sum()), "n_positive": int(yp.sum()),
                           "prevalence_all": round(float(yp.mean()), 6),
                           "n_drugs_with_predicted_claim": len(prem.claim),
                           "coverage_note": ""}
                    if not prem.eligible:
                        row.update(status="gate failed: A9 equals A8 for this cell", n_extra=0)
                    elif extra.sum() == 0:
                        row.update(status="run: P1 added no firing", n_extra=0)
                    else:
                        ids = np.unique(pairs[pm])
                        rb = A.ratio_bootstrap(yp, extra, cand, pairs[pm], ids, n_boot=n_boot)
                        k = int(extra.sum())
                        c = res["conf"][pm][extra]
                        row.update(
                            status="run", n_extra=k, n_extra_positive=int(yp[extra].sum()),
                            share_of_p1_eligible=round(k / int(cand.sum()), 6),
                            share_lo=round(rb["coverage"][0], 6), share_hi=round(rb["coverage"][1], 6),
                            share_of_positives=round(float(yp[extra].sum() / yp.sum()), 6),
                            share_of_positives_lo=round(rb["recall"][0], 6),
                            share_of_positives_hi=round(rb["recall"][1], 6),
                            extra_precision=round(float(yp[extra].mean()), 6),
                            extra_precision_lo=round(rb["precision"][0], 6),
                            extra_precision_hi=round(rb["precision"][1], 6),
                            prevalence_p1_eligible=round(float(yp[cand].mean()), 6),
                            extra_lift=round(float(yp[extra].mean() / yp[cand].mean()), 4),
                            extra_lift_lo=round(rb["lift"][0], 4),
                            extra_lift_hi=round(rb["lift"][1], 4),
                            min_premise_confidence_min=round(float(np.nanmin(c)), 4),
                            min_premise_confidence_median=round(float(np.nanmedian(c)), 4),
                            n_drugs_effective=rb["n_drugs"])
                    # A8 beside it, never merged into the extra figures
                    if a8[pm].any():
                        row.update(a8_precision=round(float(yp[a8[pm]].mean()), 6))
                    rows.append(row)
            print(f"a9 {grouping} {setting}: P1-eligible {int(res['candidate'].sum())}, "
                  f"new firings {int(res['new'].sum())}, gate {prem.eligible}", flush=True)
    A._write(RESULTS / "ablation_stage2_a9_v1.csv", rows)
    A._write(RESULTS / "ablation_stage2_p1_gate_v1.csv", gates)
    print(f"wrote {len(rows)} A9 rows", flush=True)


# -------------------------------------------------------------------- report

def phase_report() -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rd = lambda n: list(csv.DictReader((RESULTS / n).open(encoding="utf-8")))  # noqa: E731
    a9, gates = rd("ablation_stage2_a9_v1.csv"), rd("ablation_stage2_p1_gate_v1.csv")
    s1 = rd("ablation_stage1_v1.csv")
    rules = rd("ablation_rules_v1.csv")
    uni = json.loads((A.CACHE / "universe.json").read_text())
    banner = A.coverage_banner(uni["characterised_pairs"], uni["risk_finding_pairs"],
                               uni["characterised_drugs"], uni["universe_drugs"])
    f = A._f
    L = ["# A-series ablation, stage 2: A9 with a leakage-safe CYP3A4 P1", "",
         "A7 and A10 remain " + A.BLOCKED_STATUS.replace("blocked: ", "blocked: ") + " "
         "(stage 2 was approved for A9 only). Generated from results/ablation_stage2_*.csv.", "",
         f"**{banner}**", "",
         "## P1 gate (the committed scaffold gate, applied to every artifact)", "",
         "| model | held-out drugs | export before / dropped / after | max Tanimoto held-out to export | family | emitted | precision [lower] | AP gain lower | gate | failed |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for g in gates:
        L.append(f"| {g['model']} | {g.get('n_heldout_drugs', '')} | "
                 f"{g.get('n_export_before', '-')} / {g.get('n_export_dropped', '-')} / "
                 f"{g.get('n_export_after', '-')} | {f(g.get('max_tanimoto_heldout_to_training_export'))} | "
                 f"{g['selected_family']} | {g['emitted']} | {f(g['precision'])} "
                 f"[{f(g['precision_lower'])}] | {f(g['ap_gain_over_descriptor_lower'])} | "
                 f"{'pass' if g['gate_pass'] == 'True' else 'FAIL'} | {g.get('failed_conditions', '')} |")
    L += ["", "## A9: the extra firings P1 premises add to A8 (reported separately, never combined)", "",
          "Share and precision are of the extra firings only; prevalence is among P1-eligible "
          "pairs (a drug lacks a retrieved CYP3A inhibitor claim and the partner has an "
          "independent retrieved FDA substrate premise).", "",
          "| setting | grouping | stratum / population | P1 gate | P1-eligible pairs | extra firings | share of eligible | share of all positives | precision of extra [95% CI] | prevalence (eligible) | lift [95% CI] | A8 precision (reference) | status |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in a9:
        L.append(f"| {r['setting']} | {r['grouping']} | {r['stratum']} / {r['population']} | "
                 f"{'pass' if r['p1_gate_pass'] == 'True' else 'fail'} | {r['n_p1_eligible_pairs']} | "
                 f"{r.get('n_extra', 0)} | {f(r.get('share_of_p1_eligible'))} | "
                 f"{f(r.get('share_of_positives'))} | {f(r.get('extra_precision'))} "
                 f"[{f(r.get('extra_precision_lo'))}, {f(r.get('extra_precision_hi'))}] | "
                 f"{f(r.get('prevalence_p1_eligible'))} | {f(r.get('extra_lift'), 2)} "
                 f"[{f(r.get('extra_lift_lo'), 2)}, {f(r.get('extra_lift_hi'), 2)}] | "
                 f"{f(r.get('a8_precision'))} | {r['status']} |")
    L += ["", "## Blocked", "", "| config | status |", "|---|---|",
          f"| A7 {A.CONFIG_NAMES['A7']} | {A.BLOCKED_STATUS} |",
          f"| A10 {A.CONFIG_NAMES['A10']} | {A.BLOCKED_STATUS} |", "",
          "![collapse](ablation_collapse_stage2.png)", ""]
    (REPORTS / "ablation_stage2.md").write_text("\n".join(L), encoding="utf-8")

    # figure: precision of A8 and of A9's extra firings, with firing counts
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), constrained_layout=True)
    ink2 = "#666666"
    for ax, grouping in zip(axes, GROUPINGS):
        for si, s in enumerate(A.SETTINGS):
            r8 = next((x for x in rules if x["config"] == "A8" and x["setting"] == s
                       and x["grouping"] == grouping and x["stratum"] == "full"
                       and x["population"] == "all"), None)
            r9 = next((x for x in a9 if x["setting"] == s and x["grouping"] == grouping
                       and x["stratum"] == "full" and x["population"] == "all"), None)
            if r8:
                p, lo, hi = float(r8["precision"]), float(r8["precision_lo"]), float(r8["precision_hi"])
                ax.errorbar([si - .12], [p], yerr=[[p - lo], [hi - p]], color="#6a4ce2",
                            marker="o", ms=8, capsize=3, lw=2,
                            label="A8 precision" if si == 0 else None)
                ax.text(si - .16, 1.04, f"A8\n{int(r8['n_fired'])} fired", ha="center",
                        fontsize=8, color=ink2)
            if r9 and r9.get("extra_precision"):
                p, lo, hi = (float(r9["extra_precision"]), float(r9["extra_precision_lo"]),
                             float(r9["extra_precision_hi"]))
                thin = int(r9["n_extra"]) < 30
                ax.errorbar([si + .12], [p], yerr=[[p - lo], [hi - p]], color="#f47230",
                            marker="s", ms=8, capsize=3, lw=2, mfc="white" if thin else "#f47230",
                            label="A9 extra firings, precision (hollow: under 30)" if si == 0 else None)
                ax.text(si + .16, 1.04, f"A9 extra\n{r9['n_extra']}", ha="center", fontsize=8, color=ink2)
            elif r9:
                ax.text(si + .16, 1.04, f"A9 extra\n0 ({r9['status'].split(':')[0]})",
                        ha="center", fontsize=8, color=ink2)
            if r9 and r9.get("prevalence_p1_eligible"):
                ax.plot([si - .3, si + .3], [float(r9["prevalence_p1_eligible"])] * 2,
                        color="#999999", lw=1.5, ls=":",
                        label="prevalence, P1-eligible pairs" if si == 0 else None)
        ax.set_xticks(range(3), ["S0 both seen", "S1 one unseen", "S2 both unseen"])
        ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
        ax.set_ylim(0, 1.6)
        ax.set_ylabel("precision (documented share of firings)", color=ink2)
        ax.set_title(f"{grouping}: A8 and the extra firings of A9", loc="left")
        ax.legend(frameon=False, fontsize=8, loc="upper right")
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
    fig.text(0.01, -0.04, "A9 uses a CYP3A4 P1 retrained without the held-out drugs (S1, S2) under the "
             "committed gate; S0 uses the committed artifact. A7, A10: " + A.BLOCKED_STATUS + ". " + banner,
             fontsize=7, color=ink2, wrap=True)
    fig.savefig(REPORTS / "ablation_collapse_stage2.png", dpi=160, bbox_inches="tight",
                facecolor="white")
    print("wrote reports/ablation_stage2.md and reports/ablation_collapse_stage2.png")


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    fns = {"fit": phase_fit, "apply": phase_apply, "report": phase_report}
    if not args or args[0] not in fns:
        raise SystemExit(f"usage: python -m ddi.evalh.ablation_p1 {{{'|'.join(fns)}}}")
    fns[args[0]]()


if __name__ == "__main__":
    main()
