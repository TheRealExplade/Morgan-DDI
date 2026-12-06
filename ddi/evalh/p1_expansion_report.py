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
            f"Q2: {s['q2_label']}; split-only passes {json.dumps(s['q2_split_only_passes'])}; pending fits {s['q2_pending_fits']}."]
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
            print(step3(k), "\n")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
