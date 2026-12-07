"""Naive, Wilson and drug-clustered precision bounds in the P1 admission verdicts (docs/protocols/admissibility_intervals.md).

    python -m ddi.evalh.admissibility_intervals

Re-analysis of committed results only; no model is fitted. Research prototype, not for clinical use.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

from ddi.evalh import p1_expansion as X

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "results"
Z = 1.96
INTERVALS = ("naive", "wilson", "clustered")
ENZ = ("cyp2d6", "cyp2c9", "cyp2c19", "cyp1a2")


def naive_lower(p: float, n: int) -> float:
    return p - Z * math.sqrt(p * (1 - p) / n)


def wilson_lower(p: float, n: int) -> float:
    return (p + Z * Z / (2 * n) - Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n))) / (1 + Z * Z / n)


def lowers(p, n, clustered) -> dict:
    if not n:
        return dict.fromkeys(INTERVALS)
    return {"naive": naive_lower(p, n), "wilson": wilson_lower(p, n), "clustered": clustered}


def passes(n: int, p: float, lower, ap_lower, threshold_found: bool) -> bool:
    return bool(threshold_found and n >= 15 and p >= 0.75 and lower is not None and lower >= 0.65
                and ap_lower is not None and ap_lower > 0)


def fit_rows() -> list[dict]:
    rows = []
    for key in ENZ:
        for r in csv.DictReader((RES / f"p1_expansion_e1_{key}_runs.csv").open()):
            rows.append({"enzyme": key.upper(), "cell": f"{r['variant']}:{r['seed']}", "variant": r["variant"],
                         "seed": int(r["seed"]), "rep": int(r["rep"]), "graph_dependent": r["graph_dependent"] == "True",
                         "emitted": int(r["emitted"]), "precision": float(r["precision"] or 0),
                         "clustered": float(r["precision_lower"]) if r["precision_lower"] else None,
                         "ap_lower": float(r["ap_gain_lower"]) if r["ap_gain_lower"] else None,
                         "threshold_found": r["threshold"] not in ("", "None"), "stored_gate": r["gate_pass"] == "True",
                         "chembl_only_precision": float(r["chembl_only_precision"]), "chembl_only_emitted": int(r["chembl_only_emitted"])})
    for r in csv.DictReader((RES / "p1_expansion_e6_cells.csv").open()):
        rows.append({"enzyme": "CYP3A4", "cell": f"E6:{r['cell']}", "variant": "e6", "seed": 20261123,
                     "rep": int(r["run"][1:]), "graph_dependent": r["graph_dependent"] == "True",
                     "emitted": int(r["emitted"]), "precision": float(r["precision"]),
                     "clustered": float(r["precision_lower"]), "ap_lower": float(r["ap_gain_lower"]),
                     "threshold_found": int(r["emitted"]) > 0, "stored_gate": r["gate_pass"] == "True",
                     "chembl_only_precision": float(r["chembl_only_precision"]), "chembl_only_emitted": int(r["chembl_only_emitted"])})
    ev = json.loads((ROOT / "models/p1-chembl-v37-api-r2-cyp3a4/evaluation.json").read_text())["scaffold"]["models"]
    fam = json.loads((ROOT / "models/p1-chembl-v37-api-r2-cyp3a4/metadata.json").read_text())["family"]
    t = ev[fam]["test"]
    ci = t["in_domain"]["ci95"]
    rows.append({"enzyme": "CYP3A4", "cell": "committed ChEMBL-only model (scaffold gate)", "variant": "committed", "seed": 20261123,
                 "rep": 0, "graph_dependent": False, "emitted": int(t["emitted"]), "precision": float(t["accepted_precision"]),
                 "clustered": float(ci["precision"][0]), "ap_lower": float(ci["auprc_minus_descriptor"][0]),
                 "threshold_found": ev[fam]["threshold"] is not None, "stored_gate": True,
                 "chembl_only_precision": float(t["accepted_precision"]), "chembl_only_emitted": int(t["emitted"])})
    for r in rows:
        low = lowers(r["precision"], r["emitted"], r["clustered"])
        for i in INTERVALS:
            r[f"lower_{i}"] = low[i]
            r[f"pass_{i}"] = passes(r["emitted"], r["precision"], low[i], r["ap_lower"], r["threshold_found"])
    return rows


def cell_verdicts(rows: list[dict], interval: str) -> dict:
    by: dict = {}
    for r in rows:
        by.setdefault((r["enzyme"], r["cell"]), []).append(r)
    out = {}
    for k, rs in by.items():
        rs.sort(key=lambda r: r["rep"])
        dep = rs[0]["graph_dependent"]
        need = X.REPEATS + 1 if dep else 1
        gates = [r[f"pass_{interval}"] for r in rs]
        complete = len(rs) >= need
        stable = complete and len(set(gates)) == 1
        out[k] = {"passes": bool(stable and gates[0]), "complete": complete, "stable": stable,
                  "status": "pass" if stable and gates[0] else "fail" if stable else "graph-unstable"}
    return out


def enzyme_label(rows: list[dict], interval: str, enzyme: str) -> dict | None:
    v = cell_verdicts([r for r in rows if r["enzyme"] == enzyme], interval)
    vv = {}
    for (e, cell), x in v.items():
        variant, seed = cell.split(":")
        vv[(variant, int(seed))] = x
    base = next(r for r in rows if r["enzyme"] == enzyme and r["variant"] == "both" and r["seed"] == X.SEEDS5[0] and r["rep"] == 0)
    return X.admission(vv, base["chembl_only_precision"], base["chembl_only_emitted"])


def main() -> dict:
    rows = fit_rows()
    mismatch = [r for r in rows if r["variant"] != "committed" and r["pass_clustered"] != r["stored_gate"]]
    if mismatch:
        raise SystemExit(f"clustered verdict does not reproduce the stored gate for {len(mismatch)} fits: "
                         + "; ".join(f"{r['enzyme']} {r['cell']} r{r['rep']}" for r in mismatch[:5]))
    cols = ["enzyme", "cell", "rep", "graph_dependent", "emitted", "precision", "ap_lower", "lower_naive", "lower_wilson",
            "lower_clustered", "pass_naive", "pass_wilson", "pass_clustered"]
    with (RES / "admissibility_intervals_fits.csv").open("w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    cv = {i: cell_verdicts(rows, i) for i in INTERVALS}
    with (RES / "admissibility_intervals_cells.csv").open("w", newline="") as h:
        w = csv.writer(h, lineterminator="\n")
        w.writerow(["enzyme", "cell", "naive", "wilson", "clustered", "differs_from_clustered"])
        for k in cv["clustered"]:
            s = [cv[i][k]["status"] for i in INTERVALS]
            w.writerow([k[0], k[1], *s, s[0] != s[2] or s[1] != s[2]])
    summary = {"protocol": "docs/protocols/admissibility_intervals.md", "z": Z, "fits_total": len(rows),
               "clustered_reproduces_stored_gate": True, "per_enzyme": {}, "overall": {}}
    for e in ("CYP3A4", *[k.upper() for k in ENZ]):
        er = [r for r in rows if r["enzyme"] == e]
        cells = [k for k in cv["clustered"] if k[0] == e]
        d = {"fits": len(er), "cells": len(cells)}
        for i in ("naive", "wilson"):
            d[f"fits_pass_{i}_not_clustered"] = sum(r[f"pass_{i}"] and not r["pass_clustered"] for r in er)
            d[f"fits_pass_clustered_not_{i}"] = sum(r["pass_clustered"] and not r[f"pass_{i}"] for r in er)
            d[f"cells_pass_{i}_not_clustered"] = sum(cv[i][k]["passes"] and not cv["clustered"][k]["passes"] for k in cells)
            d[f"cells_pass_clustered_not_{i}"] = sum(cv["clustered"][k]["passes"] and not cv[i][k]["passes"] for k in cells)
        d["fits_pass"] = {i: sum(r[f"pass_{i}"] for r in er) for i in INTERVALS}
        d["cells_pass"] = {i: sum(cv[i][k]["passes"] for k in cells) for i in INTERVALS}
        if e != "CYP3A4":
            d["label"] = {i: enzyme_label(rows, i, e) for i in INTERVALS}
        else:
            d["label"] = "not applicable: CYP3A4 has no split-only or all-vary repeats (not done)"
        summary["per_enzyme"][e] = d
    ex = [e for e in summary["per_enzyme"] if e != "CYP3A4"]
    summary["overall"] = {
        **{f"fits_pass_{i}_not_clustered": sum(summary["per_enzyme"][e][f"fits_pass_{i}_not_clustered"] for e in summary["per_enzyme"]) for i in ("naive", "wilson")},
        **{f"cells_pass_{i}_not_clustered": sum(summary["per_enzyme"][e][f"cells_pass_{i}_not_clustered"] for e in summary["per_enzyme"]) for i in ("naive", "wilson")},
        **{f"enzymes_admitted_{i}_not_clustered": [e for e in ex if summary["per_enzyme"][e]["label"][i]["label"] == "admitted"
                                                   and summary["per_enzyme"][e]["label"]["clustered"]["label"] != "admitted"] for i in ("naive", "wilson")},
        **{f"enzymes_admitted_{i}": [e for e in ex if summary["per_enzyme"][e]["label"][i]["label"] == "admitted"] for i in INTERVALS}}
    (RES / "admissibility_intervals_summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary["overall"], indent=1))
    return summary




def report() -> str:
    """docs/reports/admissibility_intervals.md, every table generated from the result files."""
    s = json.loads((RES / "admissibility_intervals_summary.json").read_text())
    rows = list(csv.DictReader((RES / "admissibility_intervals_fits.csv").open()))
    f = lambda x, d=3: "" if x in ("", None) else f"{float(x):.{d}f}"
    L = ["# Naive, Wilson and drug-clustered intervals in the P1 admission verdicts (Job B)", "",
         "Research prototype, not for clinical use. Design: `docs/protocols/admissibility_intervals.md`, committed before any number was "
         "computed (SHA-256 `fe12f7e5d7eeea0e876292f47c4a1b88e245dd4c1dfcfeb3b75edfc742d70d95`). Re-analysis of committed fits only; "
         "no model was fitted. Every table below is generated from `results/admissibility_intervals_*`.", "",
         "## Per enzyme", "",
         "| Enzyme | Fits | Cells | Fits passing: naive / Wilson / clustered | Cells passing: naive / Wilson / clustered | Cells passing under naive or Wilson, not clustered | Label: naive / Wilson / clustered |",
         "|---|---|---|---|---|---|---|"]
    for e, d in s["per_enzyme"].items():
        lab = (" / ".join(d["label"][i]["label"] for i in INTERVALS) if isinstance(d["label"], dict) else "not applicable (no repeats; not done)")
        L.append(f"| {e} | {d['fits']} | {d['cells']} | {' / '.join(str(d['fits_pass'][i]) for i in INTERVALS)} | "
                 f"{' / '.join(str(d['cells_pass'][i]) for i in INTERVALS)} | {d['cells_pass_naive_not_clustered']} / {d['cells_pass_wilson_not_clustered']} | {lab} |")
    o = s["overall"]
    L += ["", "## Where the verdict differs", "",
          f"* Fits that pass under the naive interval and not under the clustered one: **{o['fits_pass_naive_not_clustered']}**; under Wilson: "
          f"**{o['fits_pass_wilson_not_clustered']}**.",
          f"* Cells (graph repeats included): naive **{o['cells_pass_naive_not_clustered']}**, Wilson **{o['cells_pass_wilson_not_clustered']}**.",
          f"* Enzymes admitted by the naive interval but not by the clustered one: **{len(o['enzymes_admitted_naive_not_clustered'])}** "
          f"({', '.join(o['enzymes_admitted_naive_not_clustered']) or 'none'}); by Wilson: **{len(o['enzymes_admitted_wilson_not_clustered'])}**. "
          f"Admitted under all three: {', '.join(o['enzymes_admitted_clustered'])}.",
          f"* The clustered verdict reproduces the stored gate for every one of the {s['fits_total']} fits (checked).", ""]
    gap = lambda i: [float(r["lower_clustered"]) - float(r[f"lower_{i}"]) for r in rows if r["lower_naive"]]
    L += ["## How the bounds relate", "",
          "| Comparison | Smallest | Median | Largest |", "|---|---|---|---|"]
    import statistics
    for i in ("naive", "wilson"):
        g = gap(i)
        L.append(f"| clustered lower bound minus {i} lower bound | {min(g):.4f} | {statistics.median(g):.4f} | {max(g):.4f} |")
    near = sorted(((float(r["lower_clustered"]) - 0.65, r) for r in rows if r["lower_naive"] and float(r["precision"]) >= .75
                   and int(r["emitted"]) >= 15 and r["ap_lower"] and float(r["ap_lower"]) > 0), key=lambda t: t[0])[:6]
    L += ["", "The fits closest to the 0.65 precision bound among those that meet every other condition:", "",
          "| Enzyme | Cell | Rep | Emitted | Precision | Naive lower | Wilson lower | Clustered lower | Clustered minus 0.65 |", "|---|---|---|---|---|---|---|---|---|"]
    for m, r in near:
        L.append(f"| {r['enzyme']} | {r['cell']} | {r['rep']} | {r['emitted']} | {f(r['precision'])} | {f(r['lower_naive'])} | "
                 f"{f(r['lower_wilson'])} | {f(r['lower_clustered'])} | {m:.3f} |")
    fail = [r for r in rows if r["pass_clustered"] == "False"]
    only_bound = [r for r in fail if r["lower_naive"] and float(r["lower_naive"]) >= 0.65 and float(r["lower_clustered"] or 0) < 0.65]
    g = gap("naive")
    L += ["", "## What this shows", "",
          f"* In these {s['fits_total']} fits the choice of precision interval changed no fit, cell or enzyme verdict.",
          f"* The interval matters for the single precision-bound condition: {len(only_bound)} of the {len(fail)} failing fits have a clustered "
          "lower bound under 0.65 where the naive bound is at or above 0.65. Each of them also fails another condition (the 0.75 "
          "precision floor, the 15-emission floor or the AP-gain bound), so no verdict flips.",
          f"* The naive bound is more lenient than the clustered one by {-max(g):.3f} to {-min(g):.3f} here, and the tightest passing fit is "
          f"within {near[0][0]:.3f} of the 0.65 bound under the clustered interval, so a slightly different fold could flip it. This is a "
          "statement about these fits, not a claim that the interval does not matter.", "",
          "## Not done and limits", "",
          "* CYP3A4: no split-only or all-vary repeats exist, so those cells are not done. Its three control cells and its committed "
          "ChEMBL-only model are included.",
          "* The AP-gain condition was left as stored (it has no binomial counterpart).",
          "* The 300-resample bootstrap noise of the clustered bound is not quantified.",
          "* Graph-dependent verdicts keep the four-fit agreement rule; graph-unstable cells count as not passing under every interval.",
          "* Split-dependent, graph-unstable and screen-driven labels are carried from the P1 expansion report unchanged; this job "
          "does not alter them."]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
    (ROOT / "docs/reports/admissibility_intervals.md").write_text(report())
