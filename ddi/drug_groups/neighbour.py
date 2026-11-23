"""Tanimoto nearest-neighbour group baseline, scored on the frozen split without refitting it.

The structural-similarity comparator of Vilar et al. (2012) applied to group membership: no
supervised parameters, only the labelled training neighbours of a query structure. The frozen
split manifest and the frozen test score table are read, never rewritten, so the baseline is
compared against the released families on identical rows, folds and applicability domains.
"""

from __future__ import annotations

import csv
import json

import numpy as np
from rdkit import DataStructs, rdBase
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold

from ddi.property_ml import evaluate as E
from ddi.property_ml.train import write_csv, write_json

from .data import CLASSES
from .fit import FLOOR, FOLDS, NEAR, accepted_threshold, bit_vector, build_features, panel

NEIGHBOURS = (1, 3, 5, 9)
BASELINE_VERSION = "drug-groups-nn-v1"


def ranked(queries, references, labels, width):
    """Top-`width` training similarities and their labels for every query structure.

    Equal similarities are broken by reference order, never by label. Breaking ties toward
    positives would inflate this comparator, and the comparator is the thing the supervised
    families have to beat, so it must not be given the benefit of the doubt.
    """
    labels = np.asarray(labels, dtype=np.float64)
    width = min(width, len(references))
    sims = np.zeros((len(queries), width))
    votes = np.zeros((len(queries), width))
    for i, query in enumerate(queries):
        similarity = np.asarray(DataStructs.BulkTanimotoSimilarity(query, references))
        top = np.argpartition(-similarity, width - 1)[:width]
        top = top[np.lexsort((top, -similarity[top]))]  # similarity desc, then reference index asc
        sims[i] = similarity[top]
        votes[i] = labels[top]
    return sims, votes


def vote_score(sims, votes, k):
    """Similarity-weighted neighbour vote. Falls back to the unweighted share at zero similarity."""
    weight = sims[:, :k]
    share = votes[:, :k]
    total = weight.sum(axis=1)
    weighted = np.where(total > 0, (weight * share).sum(axis=1) / np.where(total > 0, total, 1),
                        share.mean(axis=1))
    return weighted


class TanimotoNeighbours:
    """Unsupervised structural comparator with a single hyperparameter."""

    def __init__(self, k):
        self.k = k

    def fit(self, references, labels):
        self.references_ = references
        self.labels_ = labels
        return self

    def decision_function(self, queries):
        sims, votes = ranked(queries, self.references_, self.labels_, min(self.k, len(self.references_)))
        return vote_score(sims, votes, self.k)


def frozen_split(path):
    partitions, groups = {}, {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            partitions[row["structure_key"]] = row["partition"]
            groups[row["structure_key"]] = int(row["group"])
    return partitions, groups


def frozen_test_scores(path):
    rows = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            rows.setdefault(row["group"], {})[row["structure_key"]] = row
    return rows


def paired_difference(y, mine, other, groups):
    """Bootstrap AP(neighbour) - AP(comparator) over whole chemical groups."""
    blocks = {}
    for i, group in enumerate(groups):
        blocks.setdefault(int(group), []).append(i)
    blocks = list(blocks.values())
    rng = np.random.default_rng(E.SEED)
    deltas = []
    for _ in range(E.BOOTSTRAPS):
        take = np.concatenate([blocks[i] for i in rng.integers(0, len(blocks), len(blocks))])
        if len(np.unique(y[take])) < 2:
            continue
        deltas.append(average_precision_score(y[take], mine[take])
                      - average_precision_score(y[take], other[take]))
    return {"point": float(average_precision_score(y, mine) - average_precision_score(y, other)),
            "ci95": list(map(float, np.percentile(deltas, [2.5, 97.5])))}


STRATA = ((.30, .40), (.40, .50), (.50, .70), (.70, .85))


def strata(predictions, out):
    """Does the supervised advantage over structural similarity grow on distant chemistry?

    Reads the per-row baseline table and compares, inside each nearest-training-similarity
    band, the released selection against the neighbour baseline and against descriptors.
    A similarity comparator should decay fastest where the nearest neighbour is far away.
    """
    if out.exists():
        raise FileExistsError(out)
    rows = []
    with predictions.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            rows.append({"group": row["group"], "label": int(row["label"]),
                         **{k: float(row[k]) for k in
                            ("nearest_train", "neighbour", "released_selection", "descriptor")}})
    report = {"version": BASELINE_VERSION, "bands": [list(b) for b in STRATA], "per_class": {}, "pooled": {}}
    for low, high in STRATA:
        band = f"[{low:.2f},{high:.2f})"
        inside = [r for r in rows if low <= r["nearest_train"] < high]
        report["pooled"][band] = band_metrics(inside)
        for tag in sorted({r["group"] for r in rows}):
            report["per_class"].setdefault(tag, {})[band] = band_metrics(
                [r for r in inside if r["group"] == tag])
    write_json(out, report)
    return report


def band_metrics(rows):
    out = {"n": len(rows), "positive": sum(r["label"] for r in rows)}
    y = np.asarray([r["label"] for r in rows])
    if len(rows) < 2 or len(np.unique(y)) < 2:
        return out | {"note": "A band needs both labels before average precision is defined"}
    for key in ("released_selection", "neighbour", "descriptor"):
        out[f"ap_{key}"] = float(average_precision_score(y, np.asarray([r[key] for r in rows])))
    out["released_minus_neighbour"] = out["ap_released_selection"] - out["ap_neighbour"]
    out["released_minus_descriptor"] = out["ap_released_selection"] - out["ap_descriptor"]
    out["prevalence"] = float(y.mean())
    return out


def run(snapshot, model_dir, out):
    if out.exists():
        raise FileExistsError(out)
    molecules, arrays, excluded = build_features(snapshot)
    partitions, group_of = frozen_split(model_dir / "split_manifest.csv")
    keys = [m["structure_key"] for m in molecules]
    missing = [k for k in keys if k not in partitions]
    if missing or len(partitions) != len(keys):
        raise ValueError(f"Frozen split does not cover the snapshot: {len(missing)} unmatched")
    with rdBase.BlockLogs():
        refs = [bit_vector(fp) for fp in arrays["fps"]]
    groups = np.array([group_of[k] for k in keys])
    where = {fold: np.array([i for i, k in enumerate(keys) if partitions[k] == fold]) for fold in FOLDS}
    frozen = frozen_test_scores(model_dir / "test_predictions.csv")
    released = json.loads((model_dir / "evaluation.json").read_bytes())

    report = {"version": BASELINE_VERSION, "model_compared": released["version"],
              "split_source": "models/drug-groups-v1/split_manifest.csv",
              "neighbour_grid": list(NEIGHBOURS), "unfeaturizable": excluded, "per_class": {}}
    scores = {}
    for tag in CLASSES:
        if not released["supported"][tag]:
            continue
        y = np.asarray([-1 if m["labels"][tag] is None else m["labels"][tag] for m in molecules])
        parts = {fold: rows[y[rows] != -1] for fold, rows in where.items()}
        train = parts["train"]
        train_refs = [refs[i] for i in train]
        train_y = y[train]

        splitter = StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=E.SEED)
        trials = []
        for inner_train, inner_test in splitter.split(train, train_y, groups[train]):
            fitted = [refs[i] for i in train[inner_train]]
            sims, votes = ranked([refs[i] for i in train[inner_test]], fitted,
                                 train_y[inner_train], max(NEIGHBOURS))
            trials.append([average_precision_score(train_y[inner_test], vote_score(sims, votes, k))
                           for k in NEIGHBOURS])
        cv = np.asarray(trials).mean(axis=0)
        k = int(NEIGHBOURS[int(np.argmax(cv))])

        model = TanimotoNeighbours(k).fit(train_refs, train_y)
        raw_cal = model.decision_function([refs[i] for i in parts["calibration"]]).reshape(-1, 1)
        calibrator = LogisticRegression(max_iter=1000).fit(raw_cal, y[parts["calibration"]])

        def probability(rows):
            raw = model.decision_function([refs[i] for i in rows]).reshape(-1, 1)
            return calibrator.predict_proba(raw)[:, 1]

        similarity = {fold: np.asarray([max(DataStructs.BulkTanimotoSimilarity(refs[i], train_refs), default=0.0)
                                        for i in rows]) for fold, rows in
                      (("validation", parts["validation"]), ("test", parts["test"]))}
        val_p = probability(parts["validation"])
        threshold = accepted_threshold(y[parts["validation"]], val_p,
                                       (similarity["validation"] >= FLOOR) & (similarity["validation"] < NEAR))
        test_rows = parts["test"]
        test_p = probability(test_rows)
        test_keys = [keys[i] for i in test_rows]
        table = frozen[tag]
        if any(key not in table for key in test_keys) or len(table) != len(test_keys):
            raise ValueError(f"Frozen test rows for {tag} do not match the reconstructed split")
        drift = max(abs(float(table[key]["nearest_train"]) - s)
                    for key, s in zip(test_keys, similarity["test"], strict=True))
        descriptor = np.asarray([float(table[key]["descriptor"]) for key in test_keys])
        selected_family = released["per_class"][tag]["selected"]
        selected = np.asarray([float(table[key][selected_family]) for key in test_keys])
        y_test = y[test_rows]
        measured = panel(y_test, test_p, similarity["test"], threshold, groups[test_rows], descriptor)
        inside = (similarity["test"] >= FLOOR) & (similarity["test"] < NEAR)
        report["per_class"][tag] = {
            "neighbours": k, "training_cv_ap": [[int(n), float(v)] for n, v in zip(NEIGHBOURS, cv, strict=True)],
            "validation_ap": float(average_precision_score(y[parts["validation"]], val_p)),
            "threshold": threshold, "nearest_train_reconstruction_drift": float(drift),
            "test": measured,
            "versus_descriptor_logistic": paired_difference(y_test, test_p, descriptor, groups[test_rows]),
            "versus_released_selection": {"family": selected_family,
                **paired_difference(y_test, test_p, selected, groups[test_rows])},
            "in_domain_versus_released_selection": {"family": selected_family,
                **paired_difference(y_test[inside], test_p[inside], selected[inside], groups[test_rows][inside])},
        }
        scores[tag] = [{"structure_key": key, "label": int(label), "nearest_train": float(sim),
                        "neighbour": float(p), "released_selection": float(s), "descriptor": float(d)}
                       for key, label, sim, p, s, d in zip(test_keys, y_test, similarity["test"],
                                                           test_p, selected, descriptor, strict=True)]
        print(f"{tag}: k={k} test AP {measured['auprc']:.3f} "
              f"(released {selected_family} {released['per_class'][tag]['test'][selected_family]['auprc']:.3f})",
              flush=True)

    label = np.concatenate([[r["label"] for r in rows] for rows in scores.values()])
    cutoffs = {"neighbour": {tag: report["per_class"][tag]["threshold"] for tag in scores},
               "released_selection": {tag: released["per_class"][tag]["selection"][
                   released["per_class"][tag]["selected"]]["threshold"] for tag in scores},
               "descriptor": {tag: None for tag in scores}}

    def pooled(key):
        """Macro means over classes and micro pooling over cells, as fit.aggregate does."""
        aps, aucs, f1s, flags = [], [], [], []
        for tag, rows in scores.items():
            y = np.asarray([r["label"] for r in rows])
            p = np.asarray([r[key] for r in rows])
            cut = cutoffs[key][tag]
            flag = p >= (cut if cut is not None else .5)
            aps.append(average_precision_score(y, p))
            aucs.append(roc_auc_score(y, p))
            f1s.append(f1_score(y, flag, zero_division=0))
            flags.extend(flag.tolist())
        pool = np.concatenate([[r[key] for r in rows] for rows in scores.values()])
        return {"macro_ap": float(np.mean(aps)), "macro_auc": float(np.mean(aucs)),
                "macro_f1": float(np.mean(f1s)), "micro_ap": float(average_precision_score(label, pool)),
                "micro_auc": float(roc_auc_score(label, pool)),
                "micro_f1": float(f1_score(label, flags)), "label_cells": int(len(label))}

    report["masked_macro_micro"] = {
        name: pooled(key) for name, key in (("tanimoto_neighbour", "neighbour"),
                                            ("released_selection", "released_selection"),
                                            ("descriptor_logistic", "descriptor"))}
    write_csv(out.with_name(out.stem + "_test_predictions.csv"),
              [{"group": tag, **row} for tag, rows in scores.items() for row in rows])
    report["classes_where_neighbour_lower_bound_exceeds_release"] = sorted(
        tag for tag, row in report["per_class"].items()
        if row["versus_released_selection"]["ci95"][0] > 0)
    report["classes_where_release_exceeds_neighbour"] = sorted(
        tag for tag, row in report["per_class"].items()
        if row["versus_released_selection"]["ci95"][1] < 0)
    write_json(out, report)
    return report
