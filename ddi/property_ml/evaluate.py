"""Grouped held-out evaluation for molecular classifiers."""

from __future__ import annotations

from collections import defaultdict

import numpy as np
from sklearn.metrics import (average_precision_score, brier_score_loss, confusion_matrix,
                             f1_score, precision_score, recall_score, roc_auc_score)
from sklearn.model_selection import StratifiedGroupKFold
from threadpoolctl import threadpool_limits

from ddi.evalh.metrics import calibration
from ddi.models.domain import MIN_TANIMOTO, tanimoto_matrix
from ddi.report.tiering import TAU_RULE

SEED = 20261123
NEAR = 0.85
MIN_PRECISION = 0.80
MIN_EMITTED = 15
BOOTSTRAPS = 300
FOLDS = ("train", "calibration", "validation", "test")
EXTERNAL_SOURCE = "BindingDB Patent Bioactivity Data"


def groups_for(fps: np.ndarray, keys: list[str], scaffolds: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """Connect stereofamilies and every near-duplicate fingerprint pair."""
    parent = list(range(len(keys)))

    def root(i):
        while i != parent[i]:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def join(i, j):
        a, b = root(i), root(j)
        parent[max(a, b)] = min(a, b)

    skeletons = {}
    for i, key in enumerate(keys):
        skeleton = key.split("-", 1)[0]
        join(i, skeletons.setdefault(skeleton, i))
    with threadpool_limits(limits=4, user_api="blas"):
        for start in range(0, len(fps), 256):
            stop = min(start + 256, len(fps))
            sim = tanimoto_matrix(fps[start:stop], fps[:stop])
            a, b = np.nonzero(sim >= NEAR)
            for i, j in zip(a + start, b):
                if i > j:
                    join(int(i), int(j))
    compound = np.array([root(i) for i in range(len(keys))])
    known_scaffolds = {}
    for i, scaffold in enumerate(scaffolds):
        if scaffold:
            join(i, known_scaffolds.setdefault(scaffold, i))
    return compound, np.array([root(i) for i in range(len(keys))])


def partition(y, groups, sources=None):
    idx = np.arange(len(y))
    external = None
    if sources is not None:
        external = np.array([i for i, src in enumerate(sources) if src == [EXTERNAL_SOURCE]], dtype=int)
        test_groups = set(groups[external])
        idx = np.array([i for i, src in enumerate(sources)
                        if EXTERNAL_SOURCE not in src and groups[i] not in test_groups], dtype=int)
    cv = StratifiedGroupKFold(n_splits=10, shuffle=True, random_state=SEED)
    folds = [idx[test] for _, test in cv.split(idx, y[idx], groups[idx])]
    parts = {"calibration": folds[0], "validation": folds[1]}
    if external is None:
        parts.update(train=np.concatenate(folds[4:]), test=np.concatenate(folds[2:4]))
    else:
        parts.update(train=np.concatenate(folds[2:]), test=external)
    if any(len(np.unique(y[parts[k]])) != 2 for k in FOLDS):
        raise ValueError("Each fold must contain both experimental labels")
    group_sets = [set(groups[parts[k]]) for k in FOLDS]
    if sum(map(len, group_sets)) != len(set.union(*group_sets)):
        raise AssertionError("Chemical group crossed a fold")
    return parts


def nearest(fps, candidates, train):
    with threadpool_limits(limits=4, user_api="blas"):
        return np.concatenate([tanimoto_matrix(fps[candidates[i:i + 256]], fps[train]).max(axis=1)
                               for i in range(0, len(candidates), 256)])


def selected_threshold(y, scores, inside):
    """Maximum emission count subject to fixed validation precision and support."""
    for threshold in sorted(set(scores[inside & (scores >= TAU_RULE)])):
        emitted = inside & (scores >= threshold)
        if emitted.sum() >= MIN_EMITTED and y[emitted].mean() >= MIN_PRECISION:
            return float(threshold)
    return None


def label_counts(y):
    return {"n": len(y), "positive": int(y.sum()), "negative": int(len(y) - y.sum()),
            "prevalence": float(y.mean()) if len(y) else None}


def measurements(y, scores, threshold):
    out = label_counts(y)
    if not len(y):
        return out
    two_classes = len(np.unique(y)) == 2
    ece, curve = calibration(y, scores)
    out.update(auroc=float(roc_auc_score(y, scores)) if two_classes else None,
               auprc=float(average_precision_score(y, scores)) if two_classes else None,
               brier=float(brier_score_loss(y, scores)), ece=ece, reliability=curve)
    if threshold is not None:
        p = scores >= threshold
        tn, fp, fn, tp = confusion_matrix(y, p, labels=[0, 1]).ravel()
        out.update(threshold=threshold, precision=float(precision_score(y, p, zero_division=0)),
                   recall=float(recall_score(y, p, zero_division=0)),
                   specificity=float(tn / (tn + fp)) if tn + fp else None,
                   f1=float(f1_score(y, p, zero_division=0)),
                   confusion={"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)})
    return out


def intervals(y, scores, groups, threshold, baseline=None):
    """Resample whole chemical groups, using paired draws for AP vs baseline."""
    groups_to_rows = defaultdict(list)
    for i, group in enumerate(groups):
        groups_to_rows[int(group)].append(i)
    blocks = list(groups_to_rows.values())
    if len(blocks) < 2:
        return {}
    rng = np.random.default_rng(SEED)
    values = defaultdict(list)
    for _ in range(BOOTSTRAPS):
        take = np.concatenate([blocks[i] for i in rng.integers(0, len(blocks), len(blocks))])
        yy, pp = y[take], scores[take]
        if len(np.unique(yy)) < 2:
            continue
        ap = average_precision_score(yy, pp)
        values["auprc"].append(ap)
        values["auroc"].append(roc_auc_score(yy, pp))
        if baseline is not None:
            values["auprc_minus_descriptor"].append(ap - average_precision_score(yy, baseline[take]))
        if threshold is not None and (flag := pp >= threshold).any():
            values["precision"].append(yy[flag].mean())
    return {k: list(map(float, np.percentile(v, [2.5, 97.5]))) for k, v in values.items()}


def operating_metrics(y, scores, sim, threshold):
    inside = sim >= MIN_TANIMOTO
    emitted = inside & (scores >= threshold) if threshold is not None else np.zeros(len(y), bool)
    return {"all": measurements(y, scores, threshold),
            "in_domain": measurements(y[inside], scores[inside], threshold),
            "domain_coverage": float(inside.mean()),
            "domain_abstention_rate": float(1 - inside.mean()),
            "emitted": int(emitted.sum()), "emission_abstention_rate": float(1 - emitted.mean()),
            "accepted_precision": float(y[emitted].mean()) if emitted.any() else None}
