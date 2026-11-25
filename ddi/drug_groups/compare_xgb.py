"""Like-for-like drug-group comparison with one extra estimator family: XGBoost.

Research-only. Reuses ddi.drug_groups.fit unchanged: the same features, the same
chemical-group split (read back from a written split manifest), the same inner
folds, calibration, thresholding, masking and metrics. The XGBoost family is
added by wrapping fit.estimators(), never by editing fit.py.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np
import sklearn
import xgboost
from rdkit import rdBase
from scipy.sparse import csr_matrix, hstack
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score

from ddi.data.chem.features import REPRESENTATION_VERSION
from ddi.property_ml import evaluate as E
from ddi.property_ml.train import write_csv, write_json

from . import fit as F
from .data import CLASSES, digest

VERSION = "drug-groups-xgb-compare"
XGB = "xgboost"
# Reported families: the five requested models plus the two logistic controls
# fit.py already carries, so the macro aggregate stays comparable to v1.
FAMILIES = ("linear_svm", "rbf_svm", "random_forest", XGB,
            "morgan_logistic", "descriptor", "combined", "prevalence")

# fit.train_group calls estimators() with no access to y, so the per-class
# positive weight is handed over here, set immediately before each call.
_POS_WEIGHT: float | None = None


def xgb_candidates(pos_weight):
    """max_depth 3/6/8/10 at 200 trees, lr 0.1; CPU hist, one thread, shared SEED."""
    return [(depth, xgboost.XGBClassifier(
        max_depth=depth, n_estimators=200, learning_rate=0.1, tree_method="hist",
        device="cpu", n_jobs=1, random_state=E.SEED, scale_pos_weight=pos_weight,
        eval_metric="aucpr", verbosity=0)) for depth in (3, 6, 8, 10)]


BASE_ESTIMATORS = F.estimators


def patched_estimators():
    base = BASE_ESTIMATORS()
    if _POS_WEIGHT is not None:
        base[XGB] = xgb_candidates(_POS_WEIGHT)
    return base


def recompute_split(y, arrays, manifest, keys):
    """The frozen split, with its original row order.

    fit.partition emits each partition's rows grouped by chemical group in a
    permuted order, and that order feeds the random forest's bootstrap, the
    grouped inner folds and libsvm's numerics. A split manifest records only
    partition membership, so reading it back cannot reproduce the fitted
    models. Recompute with the same seed and data, then require the result to
    agree with the manifest on both chemical groups and membership.
    """
    groups, refs = F.chemical_groups(arrays["fps"], arrays["keys"], arrays["scaffolds"])
    parts, supported = F.partition(y, groups)
    frozen_parts, frozen_groups = read_split(manifest, keys)
    if not bool((groups == frozen_groups).all()):
        raise ValueError(f"Recomputed chemical groups disagree with {manifest}")
    for name in F.FOLDS:
        if set(parts[name].tolist()) != set(frozen_parts[name].tolist()):
            raise ValueError(f"Recomputed {name!r} partition disagrees with {manifest}")
    print(f"Split reproduces {manifest}: groups and all four partitions agree.", flush=True)
    return parts, groups, refs, supported


def read_split(manifest, keys):
    """Partition and chemical group per structure, from a written split manifest."""
    rows = {}
    with Path(manifest).open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            rows[row["structure_key"]] = row
    missing = [k for k in keys if k not in rows]
    if missing:
        raise ValueError(f"{len(missing)} featurized structures absent from {manifest}")
    groups = np.array([int(rows[k]["group"]) for k in keys])
    parts = {name: np.array([i for i, k in enumerate(keys) if rows[k]["partition"] == name])
             for name in F.FOLDS}
    return parts, groups


def aggregate(scores, evaluations, families=FAMILIES):
    """Macro/micro over the same measured test cells for every family."""
    output = {}
    for model in tuple(families) + ("selected",):
        label, prob, flags, aps, aucs, f1s = [], [], [], [], [], []
        for tag, rows in scores.items():
            family = evaluations[tag]["selected"] if model == "selected" else model
            p = np.asarray([r[family] for r in rows])
            y = np.asarray([r["label"] for r in rows])
            cutoff = evaluations[tag]["selection"].get(family, {}).get("threshold")
            flag = p >= (cutoff if cutoff is not None else .5)
            aps.append(average_precision_score(y, p))
            aucs.append(roc_auc_score(y, p))
            f1s.append(f1_score(y, flag, zero_division=0))
            label.extend(y.tolist())
            prob.extend(p.tolist())
            flags.extend(flag.tolist())
        output[model] = {"macro_ap": float(np.mean(aps)), "macro_auc": float(np.mean(aucs)),
                         "macro_f1": float(np.mean(f1s)),
                         "micro_ap": float(average_precision_score(label, prob)),
                         "micro_auc": float(roc_auc_score(label, prob)),
                         "micro_f1": float(f1_score(label, flags)), "label_cells": len(label)}
    return output


def run(snapshot, split_manifest, out, with_xgb=True):
    global _POS_WEIGHT
    if out.exists():
        raise FileExistsError(out)
    molecules, arrays, excluded = F.build_features(snapshot)
    print(f"Featurized {len(molecules)} structures. Excluded {len(excluded)}.", flush=True)
    arrays["combined"] = hstack((csr_matrix(arrays["fps"]), csr_matrix(arrays["desc"])), format="csr")
    y = np.asarray([[-1 if m["labels"][tag] is None else m["labels"][tag] for tag in CLASSES]
                    for m in molecules])
    keys = [m["structure_key"] for m in molecules]
    parts, groups, refs, supported = recompute_split(y, arrays, split_manifest, keys)
    families = FAMILIES if with_xgb else tuple(f for f in FAMILIES if f != XGB)
    print({k: len(v) for k, v in parts.items()}, flush=True)

    evaluations, scores = {}, {}
    for j, tag in enumerate(CLASSES):
        if not supported[tag]:
            print(f"Skipping {tag}: insufficient measured support", flush=True)
            continue
        ys = y[:, j]
        train = parts["train"][ys[parts["train"]] != -1]
        if with_xgb:
            positives = int((ys[train] == 1).sum())
            negatives = int((ys[train] == 0).sum())
            if not positives or not negatives:
                raise ValueError(f"{tag}: single-class training fold")
            _POS_WEIGHT = negatives / positives
        else:
            _POS_WEIGHT = None
        print(f"Training {tag}: n={len(train)} scale_pos_weight={_POS_WEIGHT}", flush=True)
        evaluations[tag], scores[tag], _ = F.train_group(ys, arrays, groups, refs, parts)
    _POS_WEIGHT = None

    out.mkdir(parents=True)
    write_csv(out / "test_predictions.csv", [{**r, "group": tag,
              "structure_key": molecules[r["index"]]["structure_key"]}
              for tag, rows in scores.items() for r in rows])
    write_json(out / "evaluation.json", {
        "version": VERSION, "features": REPRESENTATION_VERSION, "xgboost_included": with_xgb,
        "versions": {"rdkit": rdBase.rdkitVersion, "sklearn": sklearn.__version__,
                     "xgboost": xgboost.__version__},
        "data_manifest_sha256": digest(snapshot / "data_manifest.json"),
        "split_source": str(split_manifest), "supported": supported,
        "split_totals": {k: len(v) for k, v in parts.items()},
        "unfeaturizable": excluded, "per_class": evaluations,
        "masked_macro_micro": aggregate(scores, evaluations, families)})
    print(f"Wrote {out}", flush=True)


def verify(reference, candidate, families, tolerance=1e-12):
    """Confirm the shared families reproduce a previous run exactly."""
    a = json.loads(Path(reference).read_bytes())["per_class"]
    b = json.loads(Path(candidate).read_bytes())["per_class"]
    worst, failures = 0.0, []
    for tag in a:
        for family in families:
            for metric in ("auprc", "auroc"):
                x, z = a[tag]["test"][family][metric], b[tag]["test"][family][metric]
                worst = max(worst, abs(x - z))
                if abs(x - z) > tolerance:
                    failures.append(f"{tag}/{family}/{metric}: {x!r} vs {z!r}")
        for family in families:
            x = a[tag]["selection"][family]["validation_ap"]
            z = b[tag]["selection"][family]["validation_ap"]
            worst = max(worst, abs(x - z))
            if abs(x - z) > tolerance:
                failures.append(f"{tag}/{family}/validation_ap: {x!r} vs {z!r}")
    print(f"max |diff| over {len(families)} shared families = {worst:.3e}", flush=True)
    if failures:
        print("MISMATCH:", flush=True)
        for line in failures[:20]:
            print(" ", line, flush=True)
        raise SystemExit(1)
    print("Shared families reproduce the reference exactly.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    train = commands.add_parser("train")
    train.add_argument("--snapshot", required=True, type=Path)
    train.add_argument("--split", required=True, type=Path)
    train.add_argument("--out", required=True, type=Path)
    train.add_argument("--no-xgb", action="store_true")
    check = commands.add_parser("verify")
    check.add_argument("--reference", required=True, type=Path)
    check.add_argument("--candidate", required=True, type=Path)
    args = parser.parse_args()
    F.estimators = patched_estimators
    if args.command == "train":
        run(args.snapshot, args.split, args.out, with_xgb=not args.no_xgb)
    else:
        verify(args.reference, args.candidate,
               ("linear_svm", "rbf_svm", "random_forest", "morgan_logistic", "descriptor", "combined"))


if __name__ == "__main__":
    main()
