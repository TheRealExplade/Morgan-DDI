"""Print the tables of docs/reports/P1_expansion_results.md from the committed result files.

    python -m ddi.evalh.p1_expansion_report [summary|runs|e2|paper|step3]

Every number comes from ``results/p1_expansion_*`` and ``docs/data/*_counts.json``; nothing
is typed in. Research prototype, not for clinical use.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

R = Path("results")
ENZ = ("cyp2d6", "cyp2c9", "cyp2c19", "cyp1a2")


def _runs(key: str) -> list[dict]:
    return list(csv.DictReader((R / f"p1_expansion_e1_{key}_runs.csv").open(encoding="utf-8")))


def _summary(key: str) -> dict:
    return json.loads((R / f"p1_expansion_e1_{key}_summary.json").read_text())


def _committed(key: str) -> dict:
    return next(r for r in _runs(key) if r["variant"] == "both" and r["seed"] == "20261123" and r["rep"] == "0")


def _f(x, n=4):
    return "n/a" if x in ("", None) else f"{float(x):.{n}f}"


def label_words(key: str) -> tuple[str, str]:
    """The admission label in the report's own words, and the screen-driven wording."""
    a = _summary(key)["admission"]
    c = _committed(key)
    screen = (float(c["chembl_only_precision"] or 0) < 0.75 or int(c["chembl_only_emitted"]) < 15)
    word = {"admitted": "admitted", "split-dependent": "split-dependent (not admitted)",
            "graph-unstable": "graph-unstable (not admitted)", "not admitted": "not admitted"}[a["label"]]
    return word, "pass driven by screen rows" if screen else "holds on ChEMBL rows"


def per_enzyme() -> str:
    L = ["| Enzyme | Labelled structures (positive) | Emitted | Precision | Clustered lower bound | Committed split | "
         "Split-only passes (of 5) | All-vary passes (of 5) | Label | ChEMBL-row precision (emitted) | Screen-row precision |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k in ENZ:
        s, c = _summary(k)["admission"], _committed(k)
        n = json.loads(Path(f"docs/data/{k}_counts.json").read_text())
        w, sc = label_words(k)
        L.append(f"| {k.upper()} | {n['table_structures']:,} ({n['table_positive']:,}) | {c['emitted']} | "
                 f"{_f(c['precision'])} | {_f(c['precision_lower'])} | {'pass' if c['gate_pass'] == 'True' else 'fail'} | "
                 f"{s['splits_passed_split_only']} | {s['splits_passed_all_vary']} | {w}; {sc} | "
                 f"{_f(c['chembl_only_precision'])} ({c['chembl_only_emitted']}) | {_f(c['screen_only_precision'])} |")
    return "\n".join(L)


def run_rows(key: str) -> str:
    v = _summary(key)["verdicts"]
    L = [f"| Run | Verdict | Family | Emitted | Precision | Lower bound | AP-gain lower | ChEMBL-row prec (n) | Screen-row prec | Screen share |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for r in _runs(key):
        if r["rep"] != "0":
            continue
        name = f"{r['variant']}:{r['seed']}"
        L.append(f"| {name} | {v[name]['status']}{' (graph-dependent)' if v[name]['graph_dependent'] else ''} | "
                 f"{r['selected_family']} | {r['emitted']} | {_f(r['precision'])} | {_f(r['precision_lower'])} | "
                 f"{_f(r['ap_gain_lower'])} | {_f(r['chembl_only_precision'])} ({r['chembl_only_emitted']}) | "
                 f"{_f(r['screen_only_precision'])} | {_f(r['test_share_screen_rows'], 3)} |")
    return "\n".join(L)


def e2() -> str:
    rows = list(csv.DictReader((R / "p1_expansion_e2_cyp2d6_figure_data.csv").open(encoding="utf-8")))
    s = json.loads((R / "p1_expansion_e2_cyp2d6_summary.json").read_text())
    out = []
    for fold in ("chembl_test", "pooled_test"):
        out += [f"**Fold {fold}** (seed-mean lower bound; min to max over three subsamples; fits passing the gate)", "",
                "| Arm | Size label | Training size | Lower bound | Min to max | Passing |", "|---|---|---|---|---|---|"]
        for r in rows:
            if r["fold"] == fold and not r["arm"].startswith("sd"):
                out.append(f"| {r['arm']} | {r['size_label']} | {float(r['train_size_mean']):.0f} | "
                           f"{float(r['lower_bound_mean']):.3f} | {float(r['lower_bound_min']):.3f} to "
                           f"{float(r['lower_bound_max']):.3f} | {r['subsamples_passing_gate']}/{r['n_subsamples']} |")
        out.append("")
    q1, q1p = s["q1_primary_fold_chembl_test"], s["q1_secondary_fold_pooled_test"]
    out += [f"Q1 (primary fold): {q1['label']}; conditions {json.dumps(q1['conditions'])}.",
            f"Q1 (secondary fold): {q1p['label']}; conditions {json.dumps(q1p['conditions'])}.",
            f"Q2 (original run, 5 December, before the late fits): {s['q2_label']}; split-only passes {json.dumps(s['q2_split_only_passes'])}; pending fits {s['q2_pending_fits']}."]
    return "\n".join(out)


def step3(key: str) -> str:
    p = R / f"p1_expansion_step3_{key}_summary.json"
    if not p.exists():
        return f"(step 3 for {key} not run)"
    s = json.loads(p.read_text())
    out = [f"**{key.upper()} leakage re-check** (bound {s['leakage_bound']}): maximum held-out-to-export Tanimoto "
           f"over cells {s['max_heldout_to_export_tanimoto_over_cells']}", "",
           "| Cell | Family | Gate | Emitted | Precision | Lower bound | Held-out drugs | Export before | Dropped (skeleton / similarity only) | Max held-out Tanimoto |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for c, a in s["cells"].items():
        out.append(f"| {c} | {a['selected_family']}{' (graph-dependent)' if a['graph_dependent'] else ''} | "
                   f"{'pass' if a['gate_pass'] else 'fail'} | {a['emitted']} | {_f(a['precision'])} | {_f(a['precision_lower'])} | "
                   f"{a['n_heldout_drugs']} | {a['n_export_before']} | {a['n_dropped_by_skeleton']} / "
                   f"{a['n_dropped_by_similarity_only']} | {a['max_tanimoto_heldout_to_export']} |")
    return "\n".join(out)


def a9_table(key: str) -> str:
    """Extra firings that accepted predicted premises add to A8, in-domain pairs, both strata."""
    rows = [r for r in csv.DictReader((R / f"p1_expansion_step3_{key}_a9.csv").open(encoding="utf-8"))
            if r["population"] == "in_domain"]
    L = [f"**{key.upper()} A9** (extra firings over A8, in-domain pairs; interval = 95% drug-clustered bootstrap)", "",
         "| Grouping | Setting | Stratum | Gate | P1-eligible pairs | A8 fired | Extra firings | Extra positive | Extra precision (interval) | Eligible prevalence | Lift (interval) |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        ep = (f"{_f(r['extra_precision'], 3)} ({_f(r['extra_precision_lo'], 3)} to {_f(r['extra_precision_hi'], 3)})"
              if r.get("extra_precision") not in ("", None) else "none")
        lift = (f"{_f(r['extra_lift'], 2)} ({_f(r['extra_lift_lo'], 2)} to {_f(r['extra_lift_hi'], 2)})"
                if r.get("extra_lift") not in ("", None) else "none")
        L.append(f"| {r['grouping']} | {r['setting']} | {r['stratum']} | {r['p1_gate_pass']} | {r['n_p1_eligible_pairs']} | "
                 f"{r['n_a8_fired']} | {r['n_extra']} | {r.get('n_extra_positive') or 0} | {ep} | "
                 f"{_f(r.get('prevalence_p1_eligible'), 3)} | {lift} |")
    return "\n".join(L)


def a10_table(key: str) -> str:
    """A10 partitions (seed means over seeds 0 to 2) for the controlled stratum."""
    from collections import defaultdict
    rows = list(csv.DictReader((R / f"p1_expansion_step3_{key}_a10.csv").open(encoding="utf-8")))
    g = defaultdict(list)
    for r in rows:
        if r["partition"] in ("both_routes", "rule_route_only", "model_route_only"):
            g[(r["grouping"], r["setting"], r["partition"])].append(r)
    L = [f"**{key.upper()} A10** (controlled stratum, label_major; mean over seeds 0 to 2)", "",
         "| Grouping | Setting | Partition | Pairs flagged (mean) | Precision (mean) | Precision lower (mean) | Prevalence |",
         "|---|---|---|---|---|---|---|"]
    for k in sorted(g):
        v = g[k]
        def m(c):
            xs = [float(x[c]) for x in v if x[c] != ""]
            return f"{sum(xs) / len(xs):.3f}" if xs else "none"
        L.append(f"| {k[0]} | {k[1]} | {k[2]} | {m('n')} | {m('precision')} | {m('precision_lo')} | "
                 f"{m('prevalence')} |")
    return "\n".join(L)


def a7_table(key: str) -> str:
    """A7 (P6 features plus predicted-claim columns) minus A6, in-domain controlled pairs."""
    rows = [r for r in csv.DictReader((R / f"p1_expansion_step3_{key}_a7_paired.csv").open(encoding="utf-8"))
            if r["comparison"] == "A7-A6" and r["population"] == "in_domain" and r["stratum"] == "controlled"
            and r["metric"] in ("auroc", "auprc")]
    L = [f"**{key.upper()} A7 minus A6** (controlled, in-domain, label_major; paired difference, mean over seeds 0 to 2; "
         "intervals excluding zero counted over seeds)", "",
         "| Grouping | Setting | Metric | Mean difference | Seeds with interval excluding zero (of 3) |", "|---|---|---|---|---|"]
    keys = sorted({(r["grouping"], r["setting"], r["metric"]) for r in rows})
    for g, st, m in keys:
        v = [r for r in rows if (r["grouping"], r["setting"], r["metric"]) == (g, st, m)]
        L.append(f"| {g} | {st} | {m} | {sum(float(x['observed_delta']) for x in v) / len(v):+.4f} | "
                 f"{sum(x['excludes_zero'] == 'True' for x in v)} |")
    return "\n".join(L)


def reach_table(key: str) -> str:
    p = R / f"p1_expansion_step3_{key}_reach.json"
    if not p.exists():
        return f"(reach for {key} not run)"
    r = json.loads(p.read_text())
    return "\n".join([
        f"**{key.upper()} reach** ({r['label']})", "",
        "| Quantity | Value |", "|---|---|",
        f"| Characterised drugs | {r['n_characterised_drugs']} |",
        f"| Partners with an independent retrieved substrate premise | {r['n_partners_with_independent_substrate_premise']} |",
        f"| Accepted predicted inhibitor claims (whole-table model) | {r['n_accepted_predicted_claims']} |",
        f"| Undocumented pairs a rule on this enzyme acts on, before | {r['undocumented_pairs_with_a_rule_on_this_enzyme_before']} |",
        f"| Candidate undocumented pairs with a predicted premise | {r['candidate_undocumented_pairs']} |",
        f"| New pairs a rule acts on, after | {r['new_pairs_after']} |",
        f"| of which the predicted drug was not previously characterised | {r['new_pairs_where_the_predicted_drug_was_not_characterised']} |",
        f"| New pairs by rule | {json.dumps(r['new_pairs_by_rule'])} |",
        f"| Assessment status counts | {json.dumps(r['assessment_status_counts'])} |"])


def main(argv: list[str] | None = None) -> None:
    a = list(sys.argv[1:] if argv is None else argv) or ["summary"]
    if a[0] == "summary":
        print(per_enzyme())
    elif a[0] == "runs":
        for k in ENZ:
            print(f"### {k.upper()}\n\n{run_rows(k)}\n")
    elif a[0] == "e2":
        print(e2())
    elif a[0] == "step3":
        for k in ("cyp2c9", "cyp1a2"):
            if (R / f"p1_expansion_step3_{k}_summary.json").exists():
                print(step3(k), "\n", a9_table(k), "\n", a10_table(k), "\n", a7_table(k), "\n", reach_table(k), "\n", sep="\n")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
