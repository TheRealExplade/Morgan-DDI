"""Bootstrap intervals and a five-class headline for the drug-group model comparison.

Read-only on models/ and splits: it reads each folder's test_predictions.csv and
evaluation.json and the frozen split manifest, and writes only into --out.

Resampling follows ddi.evalh.metrics.clustered_bootstrap: resample CLUSTERS with
replacement, weight each row by its cluster's multiplicity, skip degenerate
resamples, 1,000 resamples, seed 0, 95% percentile interval. Here the cluster is
the chemical group (the unit the split holds out), not a single molecule. One draw
of group multiplicities is used per resample for every class, model and folder, so
macro averages and between-model differences are paired.

Reported:
  * per class: AUPRC and AUROC with intervals, plus the prevalence baseline
  * macro AUPRC / AUROC over all six classes, and over the five without sert
  * sert on its own row with its prevalence baseline
  * paired differences of macro AUPRC between families
  * the research-gate inputs per class

Usage:
    python scripts/drug_group_summary_v2.py --out results/drug-groups-summary-v2
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
FOLDERS = ["drug-groups-v1", "drug-groups-rerun", "drug-groups-xgb", "drug-groups-xgb-control",
           "drug-groups-xgb-deep", "drug-groups-xgb-deep-control"]
SPLIT = "models/drug-groups-rerun/split_manifest.csv"
CLASSES = ["sert", "maoa", "maob", "cox1", "cox2", "herg"]
FIVE = [c for c in CLASSES if c != "sert"]
N_BOOT, SEED, ALPHA = 1000, 0, 0.05


def ci(values):
    values = np.asarray(values, dtype=float)
    lo, hi = np.quantile(values, [ALPHA / 2, 1 - ALPHA / 2])
    return float(lo), float(hi)


def load_groups():
    with (ROOT / SPLIT).open(encoding="utf-8-sig", newline="") as handle:
        return {r["structure_key"]: int(r["group"]) for r in csv.DictReader(handle)}


def load_folder(name, groups):
    rows = list(csv.DictReader((ROOT / "models" / name / "test_predictions.csv").open(newline="")))
    families = [c for c in rows[0] if c not in
                {"index", "label", "nearest_train", "group", "structure_key"}]
    data = {}
    for tag in CLASSES:
        r = [x for x in rows if x["group"] == tag]
        data[tag] = dict(
            y=np.array([int(x["label"]) for x in r]),
            g=np.array([groups[x["structure_key"]] for x in r]),
            s={f: np.array([float(x[f]) for x in r]) for f in families})
    evaluation = json.loads((ROOT / "models" / name / "evaluation.json").read_bytes())
    return data, families, evaluation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    out = ROOT / args.out
    if out.exists():
        raise FileExistsError(out)

    groups = load_groups()
    loaded = {n: load_folder(n, groups) for n in FOLDERS}
    all_groups = sorted({int(g) for n in FOLDERS for t in CLASSES for g in loaded[n][0][t]["g"]})
    index = {g: i for i, g in enumerate(all_groups)}
    rng = np.random.default_rng(SEED)
    draws = [np.bincount(rng.integers(0, len(all_groups), len(all_groups)), minlength=len(all_groups))
             for _ in range(N_BOOT)]

    # One computation per distinct (class, score vector): shared families repeat across folders.
    cache = {}

    def stats(tag, y, g, s):
        key = (tag, hashlib.sha256(s.tobytes() + y.tobytes()).hexdigest())
        if key in cache:
            return cache[key]
        gi = np.array([index[int(x)] for x in g])
        point = (float(average_precision_score(y, s)), float(roc_auc_score(y, s)))
        ap, au = np.full(N_BOOT, np.nan), np.full(N_BOOT, np.nan)
        for b, mult in enumerate(draws):
            w = mult[gi].astype(float)
            keep = w > 0
            yk = y[keep]
            if yk.sum() == 0 or yk.sum() == len(yk):
                continue
            ap[b] = average_precision_score(yk, s[keep], sample_weight=w[keep])
            au[b] = roc_auc_score(yk, s[keep], sample_weight=w[keep])
        cache[key] = (point, ap, au)
        return cache[key]

    def macro(per, tags):
        point = tuple(np.mean([per[t][0][i] for t in tags]) for i in (0, 1))
        ap = np.mean([per[t][1] for t in tags], axis=0)
        au = np.mean([per[t][2] for t in tags], axis=0)
        return point, ap, au

    rows_class, rows_macro, curves = [], [], {}
    for name in FOLDERS:
        data, families, evaluation = loaded[name]
        shown = families + ["selected"]
        for family in shown:
            per = {}
            for tag in CLASSES:
                d = data[tag]
                fam = evaluation["per_class"][tag]["selected"] if family == "selected" else family
                per[tag] = stats(tag, d["y"], d["g"], d["s"][fam])
                prev = float(d["y"].mean())
                ap_ok, au_ok = ~np.isnan(per[tag][1]), ~np.isnan(per[tag][2])
                rows_class.append(dict(
                    folder=name, family=family, group=tag, n=len(d["y"]), positives=int(d["y"].sum()),
                    prevalence_baseline_auprc=round(prev, 4),
                    auprc=round(per[tag][0][0], 4),
                    auprc_lo=round(ci(per[tag][1][ap_ok])[0], 4), auprc_hi=round(ci(per[tag][1][ap_ok])[1], 4),
                    auroc=round(per[tag][0][1], 4),
                    auroc_lo=round(ci(per[tag][2][au_ok])[0], 4), auroc_hi=round(ci(per[tag][2][au_ok])[1], 4)))
            for label, tags in (("six_class", CLASSES), ("five_class_no_sert", FIVE)):
                point, ap, au = macro(per, tags)
                ok = ~np.isnan(ap) & ~np.isnan(au)
                curves[(name, family, label)] = ap
                rows_macro.append(dict(
                    folder=name, family=family, classes=label, valid_resamples=int(ok.sum()),
                    macro_auprc=round(point[0], 4), macro_auprc_lo=round(ci(ap[ok])[0], 4),
                    macro_auprc_hi=round(ci(ap[ok])[1], 4), macro_auroc=round(point[1], 4),
                    macro_auroc_lo=round(ci(au[ok])[0], 4), macro_auroc_hi=round(ci(au[ok])[1], 4)))

    # Paired differences against xgboost (both XGBoost runs) on identical resamples.
    rows_diff = []
    for xgb_folder in ("drug-groups-xgb", "drug-groups-xgb-deep"):
        for label in ("six_class", "five_class_no_sert"):
            x = curves[(xgb_folder, "xgboost", label)]
            for other in ("random_forest", "rbf_svm", "linear_svm", "morgan_logistic", "selected"):
                o = curves[(xgb_folder, other, label)]
                ok = ~np.isnan(x) & ~np.isnan(o)
                diff = x[ok] - o[ok]
                point = [r for r in rows_macro if r["folder"] == xgb_folder and r["family"] == "xgboost"
                         and r["classes"] == label][0]["macro_auprc"] - \
                        [r for r in rows_macro if r["folder"] == xgb_folder and r["family"] == other
                         and r["classes"] == label][0]["macro_auprc"]
                lo, hi = ci(diff)
                rows_diff.append(dict(folder=xgb_folder, classes=label, comparison=f"xgboost - {other}",
                                      difference=round(point, 4), lo=round(lo, 4), hi=round(hi, 4),
                                      interval_excludes_zero=bool(lo > 0 or hi < 0)))

    # Gate inputs per class, from the rerun evaluation.
    rows_gate = []
    ev = loaded["drug-groups-rerun"][2]
    for tag in CLASSES:
        c = ev["per_class"][tag]
        p = c["test"][c["selected"]]
        ind = p["in_domain"]
        rows_gate.append(dict(
            group=tag, selected=c["selected"], research_gate=c["research_gate"],
            test_prevalence=round(p["prevalence"], 4), emitted=p["emitted"],
            selective_precision=None if p["selective_precision"] is None else round(p["selective_precision"], 4),
            precision_ci_lo=None if not ind["ci95"].get("precision") else round(ind["ci95"]["precision"][0], 4),
            auprc_minus_descriptor_lo=None if not ind["ci95"].get("auprc_minus_descriptor") else
            round(ind["ci95"]["auprc_minus_descriptor"][0], 4),
            descriptor_auprc=round(c["test"]["descriptor"]["auprc"], 4),
            selected_auprc=round(p["auprc"], 4)))

    out.mkdir(parents=True)
    for fname, rows in (("per_class.csv", rows_class), ("macro.csv", rows_macro),
                        ("xgboost_paired_differences.csv", rows_diff), ("research_gate_inputs.csv", rows_gate)):
        with (out / fname).open("w", newline="", encoding="utf-8") as handle:
            w = csv.DictWriter(handle, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    (out / "settings.json").write_text(json.dumps(dict(
        n_boot=N_BOOT, seed=SEED, alpha=ALPHA, unit="chemical group (split manifest)",
        split=SPLIT, folders=FOLDERS, groups_in_test=len(all_groups)), indent=2), encoding="utf-8")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
