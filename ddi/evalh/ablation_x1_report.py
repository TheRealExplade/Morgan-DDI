"""reports/ablation_stage3.md and reports/ablation_collapse_stage3.png, generated
from results/ablation_stage3_*.csv (and stages 1 and 2). Every number is read from
those files; nothing is typed here."""

from __future__ import annotations

import csv
import json

from ddi.evalh import ablation as A
from ddi.evalh.runner import RESULTS
from ddi.evalh.splits import GROUPINGS

REPORTS = A.REPORTS
f = A._f


def _rd(name: str) -> list[dict]:
    return list(csv.DictReader((RESULTS / name).open(encoding="utf-8")))


def _find(rows, **kw):
    return next((r for r in rows if all(str(r.get(k)) == str(v) for k, v in kw.items())), None)


def phase_report() -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    a7 = _rd("ablation_stage3_a7_v1.csv")
    pr = _rd("ablation_stage3_a7_paired_v1.csv")
    v9 = _rd("ablation_stage3_a7_vs_a9_v1.csv")
    pt = _rd("ablation_stage3_a10_v1.csv")
    tr = _rd("ablation_stage3_a10_tiers_v1.csv")
    au = _rd("ablation_stage3_audit_v1.csv")
    s1 = _rd("ablation_stage1_v1.csv")
    gates = _rd("ablation_stage2_p1_gate_v1.csv")
    uni = json.loads((A.CACHE / "universe.json").read_text())
    banner = A.coverage_banner(uni["characterised_pairs"], uni["risk_finding_pairs"],
                               uni["characterised_drugs"], uni["universe_drugs"])
    SET = A.SETTINGS

    L = ["# A-series ablation, stage 3: A7 and A10", "",
         "Protocol: DECISIONS.md, \"Stage 3 PROTOCOL\", written before any number here existed. "
         "Generated from results/ablation_stage3_*.csv. Every comparison is drug-clustered "
         "(1000 draws), seeds 0/1/2; overlapping intervals are reported as overlapping, not as wins.", "",
         f"**{banner}**", "",
         "## Leakage audit (asserted in code for every A7 fit)", "",
         f"{len(au)} fits audited, "
         f"{sum(1 for r in au if r['audit'] == 'passed')} passed. No training pair contains a held-out "
         "drug (S1/S2 model) or a pair outside the S0 training fold (S0 model); the retrained property "
         "model has no held-out skeleton in its export and no held-out drug at Tanimoto 0.85 or above "
         "to its reference set. Maximum held-out similarity to the property model's reference: "
         + ", ".join(f"{g} {f(max(float(r['max_tanimoto_heldout_to_p1_reference']) for r in au if r['grouping'] == g and r['max_tanimoto_heldout_to_p1_reference']), 4)}"
                     for g in GROUPINGS) + ".", "",
         "Property-model gate (stage 2, unchanged): "
         + "; ".join(f"{g['model']} {'pass' if g['gate_pass'] == 'True' else 'FAIL'}" for g in gates) + ".", ""]

    L += ["## A7 against A5, A6, A1 and CLSDEG-L2, paired, seed 0", "",
          "| setting | grouping | population | stratum | comparison | AUROC delta [95% CI] | AUPRC delta [95% CI] |",
          "|---|---|---|---|---|---|---|"]
    for s in SET:
        for g in GROUPINGS:
            for pop, st in (("in_domain", "controlled"), ("characterised", "full"),
                            ("characterised", "controlled")):
                for comp in ("A7-A5", "A7-A6", "A7-A1", "A7-CLSDEG-L2"):
                    ra = _find(pr, setting=s, grouping=g, population=pop, stratum=st, comparison=comp,
                               metric="auroc", seed=0)
                    rp = _find(pr, setting=s, grouping=g, population=pop, stratum=st, comparison=comp,
                               metric="auprc", seed=0)
                    if ra and rp:
                        L.append(f"| {s} | {g} | {pop} | {st} | {comp} | {f(ra['observed_delta'])} "
                                 f"[{f(ra['lo'])}, {f(ra['hi'])}]{' *' if ra['excludes_zero'] == 'True' else ''} | "
                                 f"{f(rp['observed_delta'])} [{f(rp['lo'])}, {f(rp['hi'])}]"
                                 f"{' *' if rp['excludes_zero'] == 'True' else ''} |")
    L += ["", "`*` marks an interval that excludes zero. Seed 1 and 2 rows are in "
          "results/ablation_stage3_a7_paired_v1.csv; the sign across seeds is summarised below.", "",
          "### Sign of A7 - A5 and A7 - A6 across seeds (controlled stratum, in domain, AUROC)", "",
          "| setting | grouping | comparison | deltas, seeds 0 / 1 / 2 | intervals excluding zero |",
          "|---|---|---|---|---|"]
    for s in SET:
        for g in GROUPINGS:
            for comp in ("A7-A5", "A7-A6"):
                rs = [_find(pr, setting=s, grouping=g, population="in_domain", stratum="controlled",
                            comparison=comp, metric="auroc", seed=sd) for sd in (0, 1, 2)]
                if all(rs):
                    L.append(f"| {s} | {g} | {comp} | " + " / ".join(f(r["observed_delta"]) for r in rs)
                             + f" | {sum(r['excludes_zero'] == 'True' for r in rs)} of 3 |")

    L += ["", "## A7 against A9: precision at matched count, seed 0", "",
          "A9's fired set (A8 firings plus the extra firings from predicted premises) against A7's "
          "highest-scored pairs, same count, among pairs a rule could fire on. Both sets fixed on the "
          "point estimate; same resampled drugs.", "",
          "| setting | grouping | stratum / population | candidate pairs | A9 fired | A9 precision [95% CI] | A7 top-k precision [95% CI] | delta A9 - A7 [95% CI] |",
          "|---|---|---|---|---|---|---|---|"]
    for r in v9:
        if r["seed"] == "0":
            L.append(f"| {r['setting']} | {r['grouping']} | {r['stratum']} / {r['population']} | "
                     f"{r['n_candidate_pairs']} | {r['n_a9_fired']} | {f(r['a9_precision'])} "
                     f"[{f(r['a9_precision_lo'])}, {f(r['a9_precision_hi'])}] | {f(r['a7_topk_precision'])} "
                     f"[{f(r['a7_topk_lo'])}, {f(r['a7_topk_hi'])}] | {f(r['delta_a9_minus_a7'])} "
                     f"[{f(r['delta_lo'])}, {f(r['delta_hi'])}]{' *' if r['excludes_zero'] == 'True' else ''} |")

    L += ["", "## A10: A9 rule findings and the A7 prediction through X1, seed 0", "",
          "X1 is called as it exists with `documented=None`. The model route fires when the A7 "
          "probability reaches both the validation-fold reporting threshold and X1's TAU_MODEL (0.5). "
          "Partitions and the two net changes are reported separately; there is no combined score.", "",
          "| setting | grouping | stratum | partition | pairs | documented | precision [95% CI] | share of all positives | share of pairs |",
          "|---|---|---|---|---|---|---|---|---|"]
    order = ("rule_route", "model_route", "both_routes", "rule_route_only", "model_route_only", "union")
    for s in SET:
        for g in GROUPINGS:
            for part in order:
                r = _find(pt, setting=s, grouping=g, stratum="controlled", seed=0, partition=part)
                if r and r["n"] not in ("", "0"):
                    L.append(f"| {s} | {g} | controlled | {part} | {r['n']} | {r['n_documented_in_partition']} | "
                             f"{f(r['precision'])} [{f(r['precision_lo'])}, {f(r['precision_hi'])}] | "
                             f"{f(r['share_of_positives'])} | {f(r['share_of_pairs'], 4)} |")
                elif r:
                    L.append(f"| {s} | {g} | controlled | {part} | 0 | 0 | - | - | - |")
    L += ["", "Net change over A7 alone = `rule_route_only` (pairs A9 adds); net change over A9 alone = "
          "`model_route_only` (pairs A7 adds). Seeds 1 and 2 are in "
          "results/ablation_stage3_a10_v1.csv.", "",
          "### X1 tiers (controlled stratum, seed 0)", "",
          "| setting | grouping | X1 tier | pairs | documented | precision | X1 requires_review |",
          "|---|---|---|---|---|---|---|"]
    for r in tr:
        if r["stratum"] == "controlled" and r["seed"] == "0":
            L.append(f"| {r['setting']} | {r['grouping']} | {r['x1_tier']} | {r['n']} | {r['n_documented']} | "
                     f"{f(r['precision'])} | {r['n_x1_requires_review']} |")
    L += ["", "### Declared lexicographic ranking (X1 tier first, then A7 probability), controlled stratum, seed 0", "",
          "A declared choice, not an average. Compared with A7 alone on identical pairs.", "",
          "| setting | grouping | A10-lex - A7, AUROC [95% CI] | A10-lex - A7, AUPRC [95% CI] |", "|---|---|---|---|"]
    for s in SET:
        for g in GROUPINGS:
            ra = _find(pr, setting=s, grouping=g, population="in_domain", stratum="controlled",
                       comparison="A10-lex-A7", metric="auroc", seed=0)
            rp = _find(pr, setting=s, grouping=g, population="in_domain", stratum="controlled",
                       comparison="A10-lex-A7", metric="auprc", seed=0)
            if ra and rp:
                L.append(f"| {s} | {g} | {f(ra['observed_delta'])} [{f(ra['lo'])}, {f(ra['hi'])}]"
                         f"{' *' if ra['excludes_zero'] == 'True' else ''} | {f(rp['observed_delta'])} "
                         f"[{f(rp['lo'])}, {f(rp['hi'])}]{' *' if rp['excludes_zero'] == 'True' else ''} |")
    L += ["", "## Not done", "",
          "The Stockley seed-1 hand-check sample: it needs ddi_data_package/"
          "stockley_validation_pairs_cuefix_v2_scoped.csv, which is not in the repository (DECISIONS.md).", "",
          "![collapse](ablation_collapse_stage3.png)", ""]
    (REPORTS / "ablation_stage3.md").write_text("\n".join(L), encoding="utf-8")

    # ---- figure: AUROC (controlled, in domain) and precision at matched count
    series = (("A5", "P2 (A5)", "#257de0"), ("A6", "P2 + retrieved (A6)", "#00b894"),
              ("A7", "P2 + retrieved + predicted (A7)", "#6a4ce2"), ("A1", "Degree (A1)", "#f47230"),
              ("CLSDEG-L2", "Class degree (CLSDEG)", "#ee7fac"))
    fig, axes = plt.subplots(2, 2, figsize=(11.5, 8.2), constrained_layout=True)
    ink, ink2 = "#191919", "#666666"
    for gi, g in enumerate(GROUPINGS):
        ax = axes[gi, 0]
        for cfg, label, colour in series:
            xs, ys, lo, hi = [], [], [], []
            for si, s in enumerate(SET):
                src = a7 if cfg == "A7" else s1
                r = _find(src, config=cfg, setting=s, grouping=g, stratum="controlled",
                          population="in_domain", seed=0)
                if r:
                    xs.append(si); ys.append(float(r["auroc"]))
                    lo.append(float(r["auroc"]) - float(r["auroc_lo"]))
                    hi.append(float(r["auroc_hi"]) - float(r["auroc"]))
            if xs:
                ax.errorbar([x + {"A5": -.1, "A6": -.05, "A7": 0, "A1": .05, "CLSDEG-L2": .1}[cfg] for x in xs],
                            ys, yerr=[lo, hi], color=colour, marker="o", ms=6, lw=1.6, capsize=2.5,
                            label=label, mfc=colour, mec="white")
        ax.axhline(0.5, color="#bbbbbb", lw=1, ls=":")
        ax.set_xticks(range(3), ["S0 both seen", "S1 one unseen", "S2 both unseen"])
        ax.set_ylim(0.3, 1.0)
        ax.set_ylabel("AUROC, controlled stratum, in domain", color=ink2)
        ax.set_title(f"{g}: structure-based models and controls", loc="left", color=ink)
        ax.legend(frameon=False, fontsize=7.5, loc="upper right")
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        ax = axes[gi, 1]
        for si, s in enumerate(SET):
            r9 = _find(v9, setting=s, grouping=g, stratum="controlled", population="in_domain", seed=0)
            rb = _find(pt, setting=s, grouping=g, stratum="controlled", seed=0, partition="both_routes")
            pts = []
            if r9:
                pts += [(-.2, float(r9["a9_precision"]), float(r9["a9_precision_lo"]),
                         float(r9["a9_precision_hi"]), "#f47230", "s", int(r9["n_a9_fired"]), "A9 fired set"),
                        (0, float(r9["a7_topk_precision"]), float(r9["a7_topk_lo"]),
                         float(r9["a7_topk_hi"]), "#6a4ce2", "o", int(r9["n_a9_fired"]), "A7 top-k, same count")]
            if rb and rb["n"] not in ("", "0"):
                pts.append((.2, float(rb["precision"]), float(rb["precision_lo"]), float(rb["precision_hi"]),
                            "#00b894", "D", int(rb["n"]), "A10: both routes fire"))
            for dx, p, lo_, hi_, col, mk, n, lab in pts:
                ax.errorbar([si + dx], [p], yerr=[[p - lo_], [hi_ - p]], color=col, marker=mk, ms=7,
                            capsize=2.5, lw=1.6, mfc="white" if n < 30 else col,
                            label=lab if si == 0 else None)
                ax.text(si + dx, 1.04, f"n={n}", ha="center", fontsize=7, color=ink2)
        ax.set_xticks(range(3), ["S0", "S1", "S2"])
        ax.set_yticks([0, .2, .4, .6, .8, 1.0])
        ax.set_ylim(0, 1.3)
        ax.set_ylabel("precision (documented share)", color=ink2)
        ax.set_title(f"{g}: A9, A7 at matched count, and A10 (controlled stratum, in domain)", loc="left",
                     color=ink, fontsize=10)
        ax.legend(frameon=False, fontsize=7.5, loc="upper right")
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
    fig.suptitle("Stage 3: A7 and A10 across splits S0 to S2 (label_major, seed 0, drug-clustered 95% intervals)",
                 x=0.01, ha="left", color=ink)
    fig.text(0.01, -0.04, "Hollow markers: fewer than 30 pairs. A8, A9 and A10 use the held-out drugs' retrieved "
             "properties: Path B / C series, not cold-start tests.\n" + banner.replace(". Coverage", ".\nCoverage"), fontsize=7, color=ink2)
    fig.savefig(REPORTS / "ablation_collapse_stage3.png", dpi=160, bbox_inches="tight", facecolor="white")
    print("wrote reports/ablation_stage3.md and reports/ablation_collapse_stage3.png")
