"""reports/ablation_stage4.md and reports/ablation_collapse_stage4.png, generated from
results/ablation_stage4_*.csv (v2), the committed stage-2/3 CSVs (v1, reproduced
exactly by the v2 driver: .cache/ablation/p1_stage4/v1_reproduction_check.json) and
the P1-v2 audit files. Every number is read from those files; nothing is typed here.

    python -m ddi.evalh.ablation_v2_report
"""

from __future__ import annotations

import csv
import json

from ddi.evalh import ablation as A
from ddi.evalh import ablation_v2 as V
from ddi.evalh.runner import RESULTS
from ddi.evalh.splits import GROUPINGS

REPORTS = A.REPORTS
f = A._f
SET = A.SETTINGS


def _rd(name: str) -> list[dict]:
    return list(csv.DictReader((RESULTS / name).open(encoding="utf-8")))


def _find(rows, **kw):
    return next((r for r in rows if all(str(r.get(k)) == str(v) for k, v in kw.items())), None)


def _star(r):
    return " *" if r and r.get("excludes_zero") == "True" else ""


def _ci(r, a, lo, hi, d=3):
    return f"{f(r.get(a), d)} [{f(r.get(lo), d)}, {f(r.get(hi), d)}]" if r and r.get(a) not in (None, "") else "-"


def phase_report() -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    gate = _rd("ablation_stage4_p1_gate_v1v2.csv")
    fam = _rd("ablation_stage4_p1_families_v2.csv")
    pool = json.loads((RESULTS / "ablation_stage4_pooling_v2.json").read_text())
    repro = json.loads((V.OUT / "v1_reproduction_check.json").read_text())
    data = {"v1": {"a9": _rd("ablation_stage2_a9_v1.csv"), "pr": _rd("ablation_stage3_a7_paired_v1.csv"),
                   "v9": _rd("ablation_stage3_a7_vs_a9_v1.csv"), "pt": _rd("ablation_stage3_a10_v1.csv"),
                   "tr": _rd("ablation_stage3_a10_tiers_v1.csv"), "a7": _rd("ablation_stage3_a7_v1.csv")},
            "v2": {"a9": _rd("ablation_stage4_v2_a9.csv"), "pr": _rd("ablation_stage4_v2_a7_paired.csv"),
                   "v9": _rd("ablation_stage4_v2_a7_vs_a9.csv"), "pt": _rd("ablation_stage4_v2_a10.csv"),
                   "tr": _rd("ablation_stage4_v2_a10_tiers.csv"), "a7": _rd("ablation_stage4_v2_a7.csv")}}
    audits = {c: json.loads((V.OUT / c / "audit.json").read_text()) for c in V.CELLS}
    a7_audit = _rd("ablation_stage4_v2_audit.csv")
    uni = json.loads((A.CACHE / "universe.json").read_text())
    banner = A.coverage_banner(uni["characterised_pairs"], uni["risk_finding_pairs"],
                               uni["characterised_drugs"], uni["universe_drugs"])
    import torch
    L = ["# A-series ablation, stage 4: P1-v2 (ChEMBL + public Veith CYP3A4 screen) and the A9, A7, A10 re-run", "",
         "Protocol: DECISIONS.md, \"Stage 4 PROTOCOL\", written before any P1-v2 number existed. "
         "Generated from results/ablation_stage4_*.csv, the committed stage-2/3 CSVs (v1) and the P1-v2 "
         "audit files. v1 is the committed P1; v2 is reported beside it, never combined with it. "
         "Overlapping intervals are reported as overlapping, not as wins.", "",
         f"**{banner}**", "",
         f"The v1 columns come from the committed CSVs. The v2 driver was first run on v1 and reproduced "
         f"all {len(repro)} committed stage-2/3 tables (largest absolute difference "
         f"{max(v['max_abs_diff'] for v in repro.values()):.1e}).", "",
         "## Data", "",
         f"Veith et al. 2009 qHTS (PubChem AID 1851) via TDC `CYP3A4_Veith`, CC BY 4.0 as stated on the TDC "
         f"page; kept outside the repository. SHA-256 `{pool['veith_file_sha256']}`. "
         f"{pool['veith_rows']} rows, {pool['veith_active']} labelled 1. "
         f"Standardisation failures: {pool['veith_standardisation_failures'] or 0}; rows merged on the same "
         f"InChIKey: {pool['veith_rows_merged_same_inchikey']}; conflicting structures dropped: "
         f"{pool['veith_conflicting_structures_dropped']}. Overlap with the ChEMBL export by full InChIKey: "
         f"{pool['overlap_with_chembl_full_inchikey']} structures (label agreement, ChEMBL/Veith: "
         + ", ".join(f"{k.replace('chembl', 'C').replace('_veith', '/V')} {v}" for k, v in pool["overlap_label_agreement"].items())
         + f"); ChEMBL kept. Pooled table: {pool['pooled_structures']} structures, {pool['pooled_active']} active "
         f"({pool['chembl_structures']} ChEMBL, {pool['veith_only_added']} Veith-only).", "",
         "**Label mapping, and why it is not the same definition.** ChEMBL: IC50 at or below 10,000 nM. Veith: the "
         "TDC label, with no potency in the file; the source assay tests to 57 µM, so a Veith active can lie between 10 "
         "and 57 µM, and the assay has no pre-incubation. The mapping is Y=1 to inhibitor, with no re-thresholding "
         "(none is possible). Treat the pooled label as noisier and biased toward 1 against the committed definition.", "",
         "## P1 gate (the committed scaffold gate, unchanged), v1 beside v2", "",
         "Test fold = the scaffold test fold of each artifact's own table. v2's table is about two thirds Veith "
         "rows, so its numbers are not the same measurement as v1's; the ChEMBL-only columns (non-gating) show the "
         "same fitted model on the ChEMBL rows of its fold.", "",
         "| P1 | cell | family | test in-domain n | AUROC in-domain [95% CI] | AP in-domain [95% CI] | emitted | precision [lower] | AP gain lower | gate | ChEMBL-only AUROC / AP / emitted / precision | universe drugs in domain | accepted claims |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in gate:
        co = (f"{f(r.get('chembl_only_auroc_in_domain'))} / {f(r.get('chembl_only_auprc_in_domain'))} / "
              f"{r.get('chembl_only_emitted', '')} / {f(r.get('chembl_only_precision'))}") if r["p1"] == "v2" else "n/a"
        L.append(f"| {r['p1']} | {r['cell']} | {r['family']} | {r['n_test_in_domain']} | "
                 f"{f(r['auroc_in_domain'])} [{f(r['auroc_lo'])}, {f(r['auroc_hi'])}] | "
                 f"{f(r['auprc_in_domain'])} [{f(r['auprc_lo'])}, {f(r['auprc_hi'])}] | {r['emitted']} | "
                 f"{f(r['precision'])} [{f(r['precision_lower'])}] | {f(r['ap_gain_lower'])} | "
                 f"{'pass' if r['gate_pass'] == 'True' else 'FAIL ' + r['failed_conditions']} | {co} | "
                 f"{r['universe_in_domain_n']} of {r['universe_n']} ({f(r['universe_in_domain_share'], 3)}) | "
                 f"{r['accepted_claims']} |")
    L += ["", "v1 S0 is the committed artifact; v1 butina and fpident are the stage-2 retrains, re-fitted here "
          "and asserted equal to the stage-2 audit. Cell `S0` holds out no drug; `butina` and `fpident` hold out "
          "every validation- and test-fold drug and serve S1 and S2. \"Universe drugs in domain\" counts drugs "
          "whose assessment is accepted, below threshold or withheld (similar enough, not in the export, not a "
          "near-duplicate). Status counts per cell are in results/ablation_stage4_p1_gate_v1v2.csv.", "",
          "### P1-v2 families, selected on validation only (test shown for all, scored once)", "",
          "| cell | family | selected | raw validation AUPRC | test in-domain AUROC | test in-domain AP | test emitted | test accepted precision |",
          "|---|---|---|---|---|---|---|---|"]
    for r in fam:
        L.append(f"| {r['cell']} | {r['family']} | {'**yes**' if r['selected'] == 'True' else ''} | "
                 f"{f(r['raw_validation_auprc'])} | {f(r['test_in_domain_auroc'])} | {f(r['test_in_domain_auprc'])} | "
                 f"{r['test_emitted']} | {f(r['test_accepted_precision'])} |")
    L += ["", "## Leakage audit (asserted in code; a violation raises)", "",
          "| cell | held-out drugs | pooled export before / dropped / after | dropped: ChEMBL / Veith | by skeleton / by similarity only | max Tanimoto held-out to export | to Veith rows |",
          "|---|---|---|---|---|---|---|"]
    for c, a in audits.items():
        L.append(f"| {c} | {a['n_heldout_drugs']} | {a['n_export_before']} / {a['n_export_dropped']} / "
                 f"{a['n_export_after']} | {a['n_dropped_chembl']} / {a['n_dropped_veith']} | "
                 f"{a['n_dropped_by_skeleton']} / {a['n_dropped_by_similarity_only']} | "
                 f"{f(a['max_tanimoto_heldout_to_export'], 4)} | {f(a['max_tanimoto_heldout_to_veith_rows'], 4)} |")
    L += ["", f"A7 fits audited: {len(a7_audit)}, {sum(1 for r in a7_audit if r['audit'] == 'passed')} passed "
          "(no training pair holds a held-out drug; no held-out skeleton in the property model's export; no "
          "held-out drug at Tanimoto 0.85 or above to its reference set).", ""]

    L += ["## A9: extra firings P1 premises add to A8, v1 beside v2 (full stratum, all pairs)", "",
          "Share and precision are of the extra firings only; A8 is never merged. Lift is against the prevalence "
          "among P1-eligible pairs.", "",
          "| setting | grouping | P1 | gate | P1-eligible pairs | drugs with predicted claim | extra firings | share of all positives | precision of extra [95% CI] | lift [95% CI] | A8 precision (reference) |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in SET:
        for g in GROUPINGS:
            for v in ("v1", "v2"):
                r = _find(data[v]["a9"], setting=s, grouping=g, stratum="full", population="all")
                if r:
                    L.append(f"| {s} | {g} | {v} | {'pass' if r['p1_gate_pass'] == 'True' else 'fail'} | "
                             f"{r['n_p1_eligible_pairs']} | {r['n_drugs_with_predicted_claim']} | {r.get('n_extra', 0)} | "
                             f"{f(r.get('share_of_positives'), 4)} | {_ci(r, 'extra_precision', 'extra_precision_lo', 'extra_precision_hi')} | "
                             f"{_ci(r, 'extra_lift', 'extra_lift_lo', 'extra_lift_hi', 2)} | {f(r.get('a8_precision'))} |")
    L += ["", "The controlled stratum and the in-domain populations are in results/ablation_stage4_v2_a9.csv.", ""]

    L += ["## A7 against A5 and A6, paired, controlled stratum, in domain, v1 beside v2", "",
          "| setting | grouping | comparison | seed | v1 AUROC delta [95% CI] | v2 AUROC delta [95% CI] | v1 AUPRC delta [95% CI] | v2 AUPRC delta [95% CI] |",
          "|---|---|---|---|---|---|---|---|"]
    for s in SET:
        for g in GROUPINGS:
            for comp in ("A7-A6", "A7-A5"):
                for sd in (0, 1, 2):
                    cells = []
                    for met in ("auroc", "auprc"):
                        for v in ("v1", "v2"):
                            r = _find(data[v]["pr"], setting=s, grouping=g, population="in_domain",
                                      stratum="controlled", comparison=comp, metric=met, seed=sd)
                            cells.append(_ci(r, "observed_delta", "lo", "hi") + _star(r) if r else "-")
                    L.append(f"| {s} | {g} | {comp} | {sd} | " + " | ".join(cells) + " |")
    L += ["", "`*` marks an interval that excludes zero.", "",
          "## A7 against A9: precision at matched count (seed 0), v1 beside v2", "",
          "| setting | grouping | stratum / population | P1 | A9 fired | A9 precision [95% CI] | A7 top-k precision [95% CI] | delta A9 - A7 [95% CI] |",
          "|---|---|---|---|---|---|---|---|"]
    for v in ("v1", "v2"):
        for r in data[v]["v9"]:
            if r["seed"] == "0":
                L.append(f"| {r['setting']} | {r['grouping']} | {r['stratum']} / {r['population']} | {v} | "
                         f"{r['n_a9_fired']} | {f(r['a9_precision'])} [{f(r['a9_precision_lo'])}, {f(r['a9_precision_hi'])}] | "
                         f"{f(r['a7_topk_precision'])} [{f(r['a7_topk_lo'])}, {f(r['a7_topk_hi'])}] | "
                         f"{f(r['delta_a9_minus_a7'])} [{f(r['delta_lo'])}, {f(r['delta_hi'])}]{_star(r)} |")
    L += ["", "## A10: the routes through X1, controlled stratum, seed 0, v1 beside v2", "",
          "| setting | grouping | partition | P1 | pairs | documented | precision [95% CI] | share of all positives |",
          "|---|---|---|---|---|---|---|---|"]
    for s in SET:
        for g in GROUPINGS:
            for part in ("rule_route", "model_route", "both_routes", "rule_route_only", "model_route_only", "union"):
                for v in ("v1", "v2"):
                    r = _find(data[v]["pt"], setting=s, grouping=g, stratum="controlled", seed=0, partition=part)
                    if r and r["n"] not in ("", "0"):
                        L.append(f"| {s} | {g} | {part} | {v} | {r['n']} | {r['n_documented_in_partition']} | "
                                 f"{f(r['precision'])} [{f(r['precision_lo'])}, {f(r['precision_hi'])}] | "
                                 f"{f(r['share_of_positives'])} |")
                    elif r:
                        L.append(f"| {s} | {g} | {part} | {v} | 0 | 0 | - | - |")
    L += ["", "![stage 4](ablation_collapse_stage4.png)", ""]
    (REPORTS / "ablation_stage4.md").write_text("\n".join(L), encoding="utf-8")

    # ------------------------------------------------------------------ figure
    ink2 = "#666666"
    c1, c2 = "#6a4ce2", "#f47230"
    fig, ax = plt.subplots(2, 2, figsize=(12, 8.4), constrained_layout=True)
    cells = list(V.CELLS)

    a = ax[0, 0]
    for j, (key, lab, mk) in enumerate((("auroc", "AUROC", "o"), ("auprc", "AP", "s"))):
        for v, col, dx in (("v1", c1, -.12), ("v2", c2, .12)):
            for i, c in enumerate(cells):
                r = _find(gate, p1=v, cell=c)
                p, lo, hi = (float(r[f"{key}_in_domain"] if key == "auroc" else r["auprc_in_domain"]),
                             float(r[f"{key}_lo"]), float(r[f"{key}_hi"]))
                a.errorbar([i + dx + (.0 if j == 0 else .0)], [p], yerr=[[p - lo], [hi - p]], color=col,
                           marker=mk, ms=7, capsize=2.5, lw=1.5, mfc=col if j == 0 else "white",
                           label=f"{v} {lab}" if i == 0 else None)
    a.set_xticks(range(3), ["S0 (committed / pooled)", "butina retrain", "fpident retrain"])
    a.set_ylim(.5, 1.0)
    a.set_ylabel("in-domain, scaffold test fold", color=ink2)
    a.set_title("P1 gate metrics: v1 (ChEMBL) and v2 (pooled test fold)", loc="left", fontsize=10)
    a.legend(frameon=False, fontsize=7.5, ncol=2, loc="lower right")

    b = ax[0, 1]
    for v, col, dx in (("v1", c1, -.2), ("v2", c2, .2)):
        for i, c in enumerate(cells):
            r = _find(gate, p1=v, cell=c)
            share, n = float(r["universe_in_domain_share"]), int(r["accepted_claims"])
            b.bar(i + dx, share, .38, color=col, label=v if i == 0 else None)
            b.text(i + dx, share + .01, f"{n} claims", ha="center", fontsize=8, color=ink2)
    b.set_xticks(range(3), cells)
    b.set_ylim(0, .8)
    b.set_ylabel("share of universe drugs in the applicability domain", color=ink2)
    b.set_title("Domain coverage and accepted predicted claims", loc="left", fontsize=10)
    b.legend(frameon=False, fontsize=8)

    c = ax[1, 0]
    labels = []
    for gi, g in enumerate(GROUPINGS):
        for si, s in enumerate(SET):
            x = gi * 3.6 + si
            labels.append((x, f"{g[:3]} {s}"))
            for v, col, mk, dx in (("v1", c1, "o", -.15), ("v2", c2, "s", .15)):
                r = _find(data[v]["a9"], setting=s, grouping=g, stratum="full", population="all")
                if r and r.get("extra_precision") not in (None, ""):
                    p, lo, hi = (float(r["extra_precision"]), float(r["extra_precision_lo"]),
                                 float(r["extra_precision_hi"]))
                    thin = int(r["n_extra"]) < 30
                    c.errorbar([x + dx], [p], yerr=[[p - lo], [hi - p]], color=col, marker=mk, ms=7,
                               capsize=2.5, lw=1.5, mfc="white" if thin else col,
                               label=f"{v} A9 extra firings" if (gi, si) == (0, 0) else None)
                    c.text(x + dx, 1.04, f"{r['n_extra']}", ha="center", fontsize=7, color=ink2)
                elif r:
                    c.text(x + dx, .02, "0", ha="center", fontsize=7, color=ink2)
    c.set_xticks([x for x, _ in labels], [t for _, t in labels], fontsize=8)
    c.set_ylim(0, 1.4)
    c.set_ylabel("precision of the extra firings (documented share)", color=ink2)
    c.set_title("A9: what P1 premises add to A8 (full stratum); hollow < 30; counts on top", loc="left", fontsize=10)
    c.legend(frameon=False, fontsize=8, loc="upper right", ncol=2)

    d = ax[1, 1]
    labels = []
    for gi, g in enumerate(GROUPINGS):
        for si, s in enumerate(SET):
            x = gi * 3.6 + si
            labels.append((x, f"{g[:3]} {s}"))
            for v, col, mk, dx in (("v1", c1, "o", -.15), ("v2", c2, "s", .15)):
                r = _find(data[v]["pr"], setting=s, grouping=g, population="in_domain", stratum="controlled",
                          comparison="A7-A6", metric="auroc", seed=0)
                if r:
                    p, lo, hi = float(r["observed_delta"]), float(r["lo"]), float(r["hi"])
                    d.errorbar([x + dx], [p], yerr=[[p - lo], [hi - p]], color=col, marker=mk, ms=7,
                               capsize=2.5, lw=1.5, label=f"{v} A7 - A6" if (gi, si) == (0, 0) else None)
    d.axhline(0, color="#bbbbbb", lw=1, ls=":")
    d.set_xticks([x for x, _ in labels], [t for _, t in labels], fontsize=8)
    d.set_ylabel("AUROC difference, controlled stratum, in domain", color=ink2)
    d.set_title("A7 minus A6 (predicted premises as features), seed 0", loc="left", fontsize=10)
    d.legend(frameon=False, fontsize=8)
    for axx in ax.flat:
        for sp in ("top", "right"):
            axx.spines[sp].set_visible(False)
    fig.suptitle("Stage 4: P1-v2 (ChEMBL + Veith) beside P1 v1; drug-clustered 95% intervals", x=0.01, ha="left")
    fig.text(0.01, -0.03, "v2 test-fold metrics are on a pooled fold (about two thirds Veith rows) and are not the "
             "same measurement as v1's. The Veith label is not the IC50 <= 10 uM definition (see report). "
             f"torch {torch.__version__}. " + banner, fontsize=7, color=ink2, wrap=True)
    fig.savefig(REPORTS / "ablation_collapse_stage4.png", dpi=160, bbox_inches="tight", facecolor="white")
    print("wrote reports/ablation_stage4.md and reports/ablation_collapse_stage4.png")


if __name__ == "__main__":
    phase_report()
