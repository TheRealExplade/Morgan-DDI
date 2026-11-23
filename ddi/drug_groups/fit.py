"""Fit and evaluate independent masked drug-group classifiers on a shared molecular split."""

from __future__ import annotations

import json
from collections import Counter, defaultdict

import joblib
import numpy as np
import sklearn
from rdkit import DataStructs, rdBase
from scipy.sparse import csr_matrix, hstack
from sklearn.base import clone
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, f1_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.svm import LinearSVC, SVC

from ddi.data.chem.features import REPRESENTATION_VERSION
from ddi.property_ml import evaluate as E
from ddi.property_ml.train import write_csv, write_json
from ddi.data.chem.standardize import StandardizationError
from ddi.property_ml.curate import fingerprint

from .data import CLASSES, digest

VERSION = "drug-groups-v1"
FOLDS = ("train", "calibration", "validation", "test")
FLOOR = .30
NEAR = .85
MIN_EMISSIONS = 8


def bit_vector(row):
    return DataStructs.CreateFromBitString(np.asarray(row, dtype=np.uint8).tobytes().translate(
        bytes.maketrans(b"\x00\x01", b"01")).decode("ascii"))


def chemical_groups(fps, keys, scaffolds):
    parent = list(range(len(keys)))
    def root(i):
        while i != parent[i]:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def join(i, j):
        a, b = root(i), root(j)
        parent[max(a, b)] = min(a, b)

    refs = [bit_vector(fp) for fp in fps]
    for i, ref in enumerate(refs):
        similarity = DataStructs.BulkTanimotoSimilarity(ref, refs[:i])
        for j in np.flatnonzero(np.asarray(similarity) >= NEAR):
            join(i, int(j))
    identities, frameworks = {}, {}
    for i, (key, scaffold) in enumerate(zip(keys, scaffolds, strict=True)):
        skeleton = key.split("-")[0]
        join(i, identities.setdefault(skeleton, i))
        if scaffold:
            join(i, frameworks.setdefault(scaffold, i))
    return np.array([root(i) for i in range(len(keys))]), refs


def partition(y, groups):
    members = [np.flatnonzero(groups == g) for g in np.unique(groups)]
    rng = np.random.default_rng(E.SEED)
    best = None
    target = np.array([.60, .10, .10, .20])
    bounds = np.cumsum(target)[:-1] * len(y)
    for _ in range(64):
        order = rng.permutation(len(members))
        block_sizes = np.array([len(members[i]) for i in order])
        stops = np.searchsorted(np.cumsum(block_sizes), bounds) + 1
        divisions = np.split(order, stops)
        if any(not len(ids) for ids in divisions):
            continue
        folds = [np.concatenate([members[i] for i in ids]) for ids in divisions]
        support = np.array([[(y[rows] == 0).sum(axis=0), (y[rows] == 1).sum(axis=0)] for rows in folds])
        ok = (support >= np.array([30, 8, 8, 8])[:, None, None]).all(axis=(0, 1))
        score = (int(ok.sum()), -float(np.abs(support - target[:, None, None] * support.sum(axis=0)).sum()))
        if best is None or score > best[0]:
            best = score, folds, ok
    if best is None:
        raise ValueError("No complete chemical group split")
    return dict(zip(FOLDS, best[1], strict=True)), dict(zip(CLASSES, map(bool, best[2]), strict=True))


def closest(ref, train):
    scores = DataStructs.BulkTanimotoSimilarity(ref, train)
    return max(scores, default=0.0)


def estimators():
    logistic = lambda c: LogisticRegression(C=c, class_weight="balanced", max_iter=1500, random_state=E.SEED)
    return {
        "linear_svm": [(c, LinearSVC(C=c, class_weight="balanced", max_iter=5000, random_state=E.SEED))
                       for c in (.1, 1.)],
        "rbf_svm": [(c, SVC(C=c, gamma="scale", class_weight="balanced", cache_size=350)) for c in (1., 5.)],
        "random_forest": [(leaf, RandomForestClassifier(n_estimators=100, min_samples_leaf=leaf, n_jobs=1,
                           class_weight="balanced_subsample", random_state=E.SEED)) for leaf in (2, 6)],
        "morgan_logistic": [(c, logistic(c)) for c in (.1, 1.)],
        "descriptor": [(c, make_pipeline(StandardScaler(), logistic(c))) for c in (.1, 1.)],
        "combined": [(c, make_pipeline(StandardScaler(with_mean=False), logistic(c))) for c in (.1, 1.)],
    }


def raw_score(model, features):
    if hasattr(model, "decision_function"):
        return model.decision_function(features).reshape(-1, 1)
    p = np.clip(model.predict_proba(features)[:, 1], 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p)).reshape(-1, 1)


def accepted_threshold(y, p, domain):
    for cutoff in sorted(set(p[domain & (p >= .50)])):
        emit = domain & (p >= cutoff)
        if emit.sum() >= MIN_EMISSIONS and y[emit].mean() >= .80:
            return float(cutoff)
    return None


def calibrated(model, calibrator, x):
    return calibrator.predict_proba(raw_score(model, x))[:, 1]


def panel(y, p, similarity, threshold, groups, baseline=None):
    domain = (similarity >= FLOOR) & (similarity < NEAR)
    diagnostic = threshold if threshold is not None else .5
    out = E.measurements(y, p, diagnostic)
    selective = (p >= threshold) & domain if threshold is not None else np.zeros(len(y), dtype=bool)
    out.update(ci95=E.intervals(y, p, groups, diagnostic, baseline), domain_coverage=float(domain.mean()),
               n_in_domain=int(domain.sum()), emitted=int(selective.sum()),
               abstention=1.0 - float(selective.mean()), threshold=threshold,
               selective_precision=float(y[selective].mean()) if selective.any() else None,
               selective_recall=float(y[selective].sum() / y.sum()))
    out["in_domain"] = E.measurements(y[domain], p[domain], diagnostic)
    out["in_domain"]["ci95"] = E.intervals(y[domain], p[domain], groups[domain], diagnostic,
                                         baseline[domain] if baseline is not None else None)
    distant = similarity < .50
    out["tanimoto_below_0_50"] = E.measurements(y[distant], p[distant], diagnostic)
    return out


def train_group(y, arrays, groups, refs, parts):
    train, cal, val, test = (parts[k][y[parts[k]] != -1] for k in FOLDS)
    train_refs = [refs[i] for i in train]
    val_sim = np.array([closest(refs[i], train_refs) for i in val])
    test_sim = np.array([closest(refs[i], train_refs) for i in test])
    choices, fitted, tests = {}, {}, {}
    splitter = StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=E.SEED)
    inner = list(splitter.split(train, y[train], groups[train]))
    for family, candidates in estimators().items():
        x = arrays["desc"] if family == "descriptor" else arrays["combined"] if family == "combined" else arrays["fps"]
        trials = []
        for param, estimator in candidates:
            scores = []
            for a, b in inner:
                model = clone(estimator).fit(x[train[a]], y[train[a]])
                scores.append(average_precision_score(y[train[b]], raw_score(model, x[train[b]]).ravel()))
            trials.append((float(np.mean(scores)), param, estimator))
        _, param, estimator = max(trials, key=lambda r: r[0])
        model = estimator.fit(x[train], y[train])
        cali = LogisticRegression(max_iter=1000).fit(raw_score(model, x[cal]), y[cal])
        probability = calibrated(model, cali, x[val])
        threshold = accepted_threshold(y[val], probability, (val_sim >= FLOOR) & (val_sim < NEAR))
        choices[family] = {"parameter": param, "training_cv_ap": [[p, s] for s, p, _ in trials],
                           "validation_ap": float(average_precision_score(y[val], probability)),
                           "threshold": threshold}
        fitted[family] = model, cali
        tests[family] = calibrated(model, cali, x[test])
    selected = max(("linear_svm", "rbf_svm", "random_forest", "morgan_logistic", "combined"), key=lambda k: (
        choices[k]["threshold"] is not None, choices[k]["validation_ap"]))
    tests["prevalence"] = np.full(len(test), y[train].mean())
    evals = {k: panel(y[test], score, test_sim, choices.get(k, {}).get("threshold"), groups[test],
                      tests["descriptor"] if k not in {"descriptor", "prevalence"} else None)
             for k, score in tests.items()}
    picked = evals[selected]
    ci = picked["in_domain"]["ci95"]
    release = bool(picked["emitted"] >= MIN_EMISSIONS and picked["selective_precision"] >= .75
                   and ci.get("precision", [0])[0] >= .55
                   and ci.get("auprc_minus_descriptor", [0])[0] > 0)
    scores = [{"index": int(i), "label": int(y[i]), "nearest_train": float(test_sim[j]),
               **{k: float(v[j]) for k, v in tests.items()}} for j, i in enumerate(test)]
    return {"selected": selected, "selection": choices, "test": evals, "research_gate": release,
            "test_groups": len(set(groups[test]))}, scores, {
                "family": selected, "model": fitted[selected][0], "calibrator": fitted[selected][1],
                "threshold": choices[selected]["threshold"], "gate": release,
                "train_bits": arrays["fps"][train], "class_train_n": len(train)}


def aggregate(scores, evaluations):
    output = {}
    for model in ("linear_svm", "rbf_svm", "random_forest", "morgan_logistic", "descriptor", "combined", "prevalence", "selected"):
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
                         "macro_f1": float(np.mean(f1s)), "micro_ap": float(average_precision_score(label, prob)),
                         "micro_auc": float(roc_auc_score(label, prob)), "micro_f1": float(f1_score(label, flags)),
                         "label_cells": len(label)}
    return output


def build_features(snapshot):
    molecules = json.loads((snapshot / "molecules.json").read_bytes())
    valid, failed, fp, desc, scaffolds = [], [], [], [], []
    with rdBase.BlockLogs():
        for m in molecules:
            try:
                bits, descriptors, scaffold = fingerprint(m["structure_key"], m["smiles"])
            except (StandardizationError, ValueError, RuntimeError) as exc:
                failed.append({"structure_key": m["structure_key"], "reason": str(exc)})
                continue
            valid.append(m)
            fp.append(bits)
            desc.append(list(descriptors.values()))
            scaffolds.append(scaffold)
    arrays = {"fps": np.asarray(fp, dtype=np.float32), "desc": np.asarray(desc, dtype=np.float32),
              "names": np.asarray(list(descriptors)), "scaffolds": np.asarray(scaffolds),
              "keys": np.asarray([m["structure_key"] for m in valid])}
    return valid, arrays, failed


def development_sources(snapshot, known):
    result = defaultdict(dict)
    with (snapshot / "measurements.jsonl").open(encoding="utf-8") as source:
        for line in source:
            m = json.loads(line)
            key, group = m["structure_key"], m["tag"]
            if m["vote"] == 1 and known.get(key, {}).get(group) == 1 and group not in result[key]:
                result[key][group] = {k: m[k] for k in ("activity", "assay", "document", "pubmed_id", "relation", "nm")}
    return dict(result)

def run(snapshot, out):
    if out.exists():
        raise FileExistsError(out)
    molecules, arrays, excluded = build_features(snapshot)
    print(f"Featurized {len(molecules)} structures. Excluded {len(excluded)}.", flush=True)
    arrays["combined"] = hstack((csr_matrix(arrays["fps"]), csr_matrix(arrays["desc"])), format="csr")
    y = np.asarray([[-1 if m["labels"][tag] is None else m["labels"][tag] for tag in CLASSES] for m in molecules])
    groups, refs = chemical_groups(arrays["fps"], arrays["keys"], arrays["scaffolds"])
    parts, supported = partition(y, groups)
    labels = {tag: {k: E.label_counts(ys[part][ys[part] >= 0]) | {
                "masked": int((ys[part] < 0).sum()), "distinct_scaffolds": len({
                    arrays["scaffolds"][i] for i in part if ys[i] >= 0 and arrays["scaffolds"][i]})}
                for k, part in parts.items()} for tag, ys in zip(CLASSES, y.T, strict=True)}
    fitted, evaluations, scores = {}, {}, {}
    for j, tag in enumerate(CLASSES):
        if supported[tag]:
            print(f"Training {tag}: {labels[tag]['train']}", flush=True)
            evaluations[tag], scores[tag], fitted[tag] = train_group(y[:, j], arrays, groups, refs, parts)
    if not fitted:
        raise ValueError("No class has sufficient measured support in all four partitions")
    by_index = {int(i): name for name, rows in parts.items() for i in rows}
    out.mkdir(parents=True)
    write_csv(out / "split_manifest.csv", [{"structure_key": m["structure_key"], "group": int(groups[i]),
              "scaffold": str(arrays["scaffolds"][i]), "partition": by_index[i], **m["labels"]}
              for i, m in enumerate(molecules)])
    write_csv(out / "test_predictions.csv", [{**r, "group": tag,
              "structure_key": molecules[r["index"]]["structure_key"]} for tag, rows in scores.items() for r in rows])
    write_json(out / "evaluation.json", {"version": VERSION, "features": REPRESENTATION_VERSION,
               "versions": {"rdkit": rdBase.rdkitVersion, "sklearn": sklearn.__version__},
               "data_manifest_sha256": digest(snapshot / "data_manifest.json"), "supported": supported,
               "split_totals": {k: len(v) for k, v in parts.items()}, "counts": labels,
               "unfeaturizable": excluded,
               "per_class": evaluations, "masked_macro_micro": aggregate(scores, evaluations)})
    metadata = {"version": VERSION, "representation": REPRESENTATION_VERSION, "radius": 2, "bits": 1024,
                "descriptors": arrays["names"].tolist(), "models": fitted,
                "seen": sorted({m["structure_key"].split("-")[0] for i, m in enumerate(molecules)
                                if by_index[i] != "test"}),
                "known_labels": {m["structure_key"]: m["labels"] for i, m in enumerate(molecules)
                                 if by_index[i] != "test"},
                "dataset_sha256": digest(snapshot / "molecules.json")}
    metadata["assay_provenance"] = development_sources(snapshot, metadata["known_labels"])
    joblib.dump(metadata, out / "model.joblib", compress=3)
