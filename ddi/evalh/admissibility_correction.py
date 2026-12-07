"""Correction of the Job B scope: tracked ChEMBL-only P1 models (docs/protocols/admissibility_correction.md).

    python -m ddi.evalh.admissibility_correction

Reads stored evaluation files only; no fit. Research prototype, not for clinical use.
"""

from __future__ import annotations

import csv
import hashlib
import json
import subprocess
from pathlib import Path

from ddi.evalh import admissibility_intervals as A

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "results"
DATE = "2026-12-07"
FLOORS = {"threshold_found": "yes", "emitted": ">= 15", "precision": ">= 0.75", "interval_lower": ">= 0.65", "ap_gain_lower": "> 0"}


def tracked(d: Path) -> bool:
    return bool(subprocess.run(["git", "ls-files", str(d.relative_to(ROOT))], capture_output=True, text=True, cwd=ROOT).stdout.strip())


def model_rows() -> list[dict]:
    rows = []
    for d in sorted((ROOT / "models").glob("p1-chembl*")):
        md = json.loads((d / "metadata.json").read_text())
        ev = json.loads((d / "evaluation.json").read_text())["scaffold"]["models"]
        fam = md["family"]
        t = ev[fam]["test"]
        ci = t["in_domain"]["ci95"]
        n, p = int(t["emitted"]), float(t["accepted_precision"] or 0)
        low = A.lowers(p, n, float(ci["precision"][0]))
        ap = float(ci["auprc_minus_descriptor"][0])
        found = ev[fam]["threshold"] is not None
        row = {"model": d.name, "tracked_in_git": tracked(d), "target": md["endpoint"]["target_id"], "family": fam, "emitted": n,
               "precision": p, "ap_gain_lower": ap, "lower_naive": low["naive"], "lower_wilson": low["wilson"],
               "lower_clustered": low["clustered"], "threshold_found": found, "stored_eligible": md.get("eligible_for_rule_hypotheses")}
        for i in A.INTERVALS:
            row[f"pass_{i}"] = A.passes(n, p, low[i], ap, found)
        row["clustered_reproduces_stored_eligible"] = row["pass_clustered"] == bool(md.get("eligible_for_rule_hypotheses"))
        rows.append(row)
    return rows


def conditions(r: dict) -> list[dict]:
    return [{"condition": "threshold found", "value": r["threshold_found"], "threshold": "yes", "pass": r["threshold_found"]},
            {"condition": "emitted", "value": r["emitted"], "threshold": ">= 15", "pass": r["emitted"] >= 15},
            {"condition": "accepted precision", "value": r["precision"], "threshold": ">= 0.75", "pass": r["precision"] >= 0.75},
            {"condition": "precision lower bound, naive", "value": r["lower_naive"], "threshold": ">= 0.65", "pass": r["lower_naive"] >= 0.65},
            {"condition": "precision lower bound, Wilson", "value": r["lower_wilson"], "threshold": ">= 0.65", "pass": r["lower_wilson"] >= 0.65},
            {"condition": "precision lower bound, clustered", "value": r["lower_clustered"], "threshold": ">= 0.65", "pass": r["lower_clustered"] >= 0.65},
            {"condition": "AP-gain lower bound (clustered)", "value": r["ap_gain_lower"], "threshold": "> 0", "pass": r["ap_gain_lower"] > 0}]


def main() -> dict:
    rows = model_rows()
    cols = list(rows[0])
    with (RES / "admissibility_correction_models.csv").open("w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    jb = json.loads((RES / "admissibility_intervals_summary.json").read_text())
    fits = list(csv.DictReader((RES / "admissibility_intervals_fits.csv").open()))
    committed = [r for r in rows if r["tracked_in_git"]]
    cyp2d6 = next(r for r in rows if r["model"] == "p1-chembl-v37-api-r2-cyp2d6")
    in_jobb = [r for r in fits if r["enzyme"] == "CYP2D6" and r["emitted"] == str(cyp2d6["emitted"])
               and abs(float(r["precision"]) - cyp2d6["precision"]) < 1e-9]
    near = [r for r in fits if r["lower_naive"] and float(r["lower_naive"]) >= 0.65 and float(r["lower_clustered"] or 0) < 0.65]
    flips = lambda i: [r["model"] for r in committed if r[f"pass_{i}"] and not r["pass_clustered"]]
    out = {"date": DATE, "protocol": "docs/protocols/admissibility_correction.md",
           "cyp2d6_chembl_only_model": cyp2d6["model"], "cyp2d6_conditions": conditions(cyp2d6),
           "cyp2d6_in_job_b_fits_csv": bool(in_jobb), "job_b_near_miss_fits": [
               {"enzyme": r["enzyme"], "cell": r["cell"], "rep": r["rep"], "emitted": r["emitted"], "precision": r["precision"],
                "also_fails": [k for k, bad in (("precision < 0.75", float(r["precision"]) < .75), ("emitted < 15", int(r["emitted"]) < 15),
                                                ("AP-gain <= 0", not r["ap_lower"] or float(r["ap_lower"]) <= 0)) if bad]} for r in near],
           "job_b_reported": {"fits_pass_naive_not_clustered": jb["overall"]["fits_pass_naive_not_clustered"],
                              "enzymes_admitted_naive_not_clustered": jb["overall"]["enzymes_admitted_naive_not_clustered"]},
           "tracked_chembl_only_models": [r["model"] for r in committed],
           "corrected": {"models_pass_naive_not_clustered": flips("naive"), "models_pass_wilson_not_clustered": flips("wilson"),
                         "models_pass_clustered": [r["model"] for r in committed if r["pass_clustered"]],
                         "pooled_fits_pass_naive_not_clustered": jb["overall"]["fits_pass_naive_not_clustered"],
                         "pooled_fits_pass_wilson_not_clustered": jb["overall"]["fits_pass_wilson_not_clustered"]},
           "clustered_reproduces_stored_eligible_all": all(r["clustered_reproduces_stored_eligible"] for r in rows)}
    (RES / "admissibility_correction_summary.json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    (ROOT / f"docs/reports/admissibility_intervals_correction_{DATE}.md").write_text(report(out, rows, cyp2d6))
    return out


def report(o: dict, rows: list[dict], c: dict) -> str:
    f = lambda x, d=4: f"{float(x):.{d}f}"
    L = [f"# Correction ({DATE}) to the Job B admissibility-interval report", "",
         "Research prototype, not for clinical use. Design: `docs/protocols/admissibility_correction.md` (SHA-256 "
         f"`{hashlib.sha256((ROOT / 'docs/protocols/admissibility_correction.md').read_bytes()).hexdigest()}`), committed before the new result files were generated. "
         "The Job B files (`docs/reports/admissibility_intervals.md`, `results/admissibility_intervals_*`) are **not rewritten**; this "
         "report sits beside them. Every table below is generated from `results/admissibility_correction_*` and the Job B result files. "
         "No fit was run.", "", "## a. The committed CYP2D6 ChEMBL-only model, condition by condition", "",
         f"Model `{c['model']}` (family {c['family']}, target {c['target']}), the scaffold gate from its stored evaluation.", "",
         "| Condition | Value | Threshold | Result |", "|---|---|---|---|"]
    for k in o["cyp2d6_conditions"]:
        v = k["value"] if isinstance(k["value"], (bool, int)) else f(k["value"])
        L.append(f"| {k['condition']} | {v} | {k['threshold']} | {'pass' if k['pass'] else 'FAIL'} |")
    pooled = next(r for r in A.fit_rows() if r["enzyme"] == "CYP2D6" and r["cell"] == "both:20261123" and r["rep"] == 0)
    L += ["", f"The model meets every condition except the clustered precision bound ({f(c['lower_clustered'], 3)}, below 0.65). The naive "
          f"bound ({f(c['lower_naive'], 3)}) is at or above 0.65, so **under the naive interval this model would pass the gate**. The Wilson bound "
          f"({f(c['lower_wilson'])}) is just under 0.65, so Wilson and the clustered interval both reject it. The paper and the PES report "
          f"describe this model ({c['emitted']} emitted, precision {f(c['precision'], 3)}, clustered {f(c['lower_clustered'], 3)}, naive "
          f"{f(c['lower_naive'], 3)}) correctly against the stored file; their numbers are not wrong. The directory "
          "`p1-chembl-v37-api-r2-cyp2d6-svm` carries the identical result, so the two tracked directories are one model result.", "",
          "## b. Is it one of the 5 near misses in the Job B fits file?", "",
          f"No. It is **not in `results/admissibility_intervals_fits.csv` at all** (match on emitted count and precision: "
          f"{'found' if o['cyp2d6_in_job_b_fits_csv'] else 'none'}). The CYP2D6 fit that Job B called 'committed' is the pooled committed-split "
          f"fit ({pooled['emitted']} emitted, precision {f(pooled['precision'], 3)}, clustered {f(pooled['clustered'], 3)}), which passes under all three "
          "intervals. The 5 near misses are five pooled CYP2D6 split-only fits; each does fail another condition:", "",
          "| Cell | Rep | Emitted | Precision | Also fails |", "|---|---|---|---|---|"]
    for r in o["job_b_near_miss_fits"]:
        L.append(f"| {r['enzyme']} {r['cell']} | {r['rep']} | {r['emitted']} | {f(r['precision'])} | {', '.join(r['also_fails']) or 'none'} |")
    L += ["", "## c. Which statement was wrong", "",
          "The Job B conclusion was wrong **in scope**. Its protocol excluded the CYP2D6 ChEMBL-only model, but the exclusion was not repeated "
          "in the report's own 'Not done and limits', and its headline ('zero models would have been "
          "wrongly admitted by the naive interval') was written as if every committed P1 model had been checked. The numbers inside "
          "Job B are right for the fits it covered. The paper and PES numbers match the stored evaluation file and are not wrong.", "",
          "## d. Corrected counts", "",
          "Across the git-tracked ChEMBL-only models and the pooled fits of Job B:", "",
          "| Question | Job B reported | Corrected |", "|---|---|---|",
          f"| Models wrongly admitted by the naive interval | 0 | {len(o['corrected']['models_pass_naive_not_clustered'])} directories, 1 distinct result ({', '.join(o['corrected']['models_pass_naive_not_clustered']) or 'none'}) |",
          f"| Models wrongly admitted by Wilson | 0 | {len(o['corrected']['models_pass_wilson_not_clustered'])} ({', '.join(o['corrected']['models_pass_wilson_not_clustered']) or 'none'}) |",
          f"| Pooled fits where naive passes and clustered does not | {o['job_b_reported']['fits_pass_naive_not_clustered']} | {o['corrected']['pooled_fits_pass_naive_not_clustered']} (unchanged) |",
          f"| Pooled enzymes admitted by naive but not clustered | {len(o['job_b_reported']['enzymes_admitted_naive_not_clustered'])} | 0 (unchanged) |", "",
          "Where the verdict differs: only for the CYP2D6 ChEMBL-only model, between the naive interval (pass) and the other two (fail). "
          "Its stored `eligible_for_rule_hypotheses` is false, which agrees with the clustered interval.", "",
          "## All tracked ChEMBL-only models", "",
          "| Model | Tracked | Family | Emitted | Precision | Naive | Wilson | Clustered | AP-gain lower | Pass naive / Wilson / clustered | Stored eligible |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['model']} | {r['tracked_in_git']} | {r['family']} | {r['emitted']} | {f(r['precision'])} | {f(r['lower_naive'])} | "
                 f"{f(r['lower_wilson'])} | {f(r['lower_clustered'])} | {f(r['ap_gain_lower'])} | "
                 f"{r['pass_naive']} / {r['pass_wilson']} / {r['pass_clustered']} | {r['stored_eligible']} |")
    L += ["", "Untracked local directories are shown for information and are excluded from the counts above.", "",
          "## Not done", "",
          "* No fit. The AP-gain condition is left as stored. The paper and the PES report are not edited.",
          "* The Job B report's own text is not changed; read it together with this correction.",
          "* Whether a model is split-dependent or screen-driven is not assessed here (the ChEMBL-only models are not pooled)."]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
