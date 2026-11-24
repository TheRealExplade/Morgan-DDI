"""Frozen label replay, diagnostic structure models and matched-partner checks."""

import argparse
import json
from collections.abc import Callable
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import SGDClassifier
from sklearn.metrics import brier_score_loss, confusion_matrix
from threadpoolctl import threadpool_limits

from ddi.evalh import baselines as B, metrics as M
from ddi.evalh.splits import GROUPINGS, SETTINGS
from ddi.models import domain
from ui.readonly import ReadOnlyStore

from .runtime import frozen_data, model_for

BATCH = 4096


def fingerprints(data, pairs, joint):
    a, b = data.fps[pairs[:, 0]], data.fps[pairs[:, 1]]
    return np.concatenate((a + b, a * b), axis=1) if joint else a + b


def batch_scores(data, pairs, function: Callable, joint):
    return np.concatenate([function(fingerprints(data, pairs[i:i + BATCH], joint))
                           for i in range(0, len(pairs), BATCH)])


def train_diagnostics(data, pairs, labels, validation, val_labels, out):
    methods = {
        "RF": (RandomForestClassifier(n_estimators=24, max_depth=12, min_samples_leaf=20,
                                      max_samples=.6, n_jobs=4, random_state=0), True),
        "additive": (SGDClassifier(loss="log_loss", alpha=.002, random_state=0), False),
    }
    scores = {}
    for name, (classifier, joint) in methods.items():
        classifier.fit(fingerprints(data, pairs, joint), labels)
        raw = batch_scores(data, validation, lambda x: classifier.predict_proba(x)[:, 1], joint)
        calibrator = IsotonicRegression(out_of_bounds="clip").fit(raw, val_labels)
        joblib.dump({"classifier": classifier, "calibrator": calibrator, "joint": joint},
                    out / f"{name}.joblib", compress=3)
        scores[name] = calibrator.predict(raw)
        print(f"  fitted {name}", flush=True)
    return scores


def benchmark_counts(labels):
    return {"total": len(labels), "positive": int(labels.sum()), "unlabelled": int((1 - labels).sum())}


def analogue_popularity(inp):
    """Use training degree for known drugs and analogous drug degrees for unseen ones."""
    refs = inp.analogue_pool()
    similarities = domain.tanimoto_matrix(inp.fps, inp.fps[refs])
    degrees = np.log1p(inp.degree_train)
    count = min(10, len(refs))
    neighbors = np.argsort(-similarities, axis=1, kind="stable")[:, :count]
    weight = np.take_along_axis(similarities, neighbors, axis=1)
    total = weight.sum(axis=1)
    cold = (weight * degrees[refs[neighbors]]).sum(axis=1) / np.where(total > 0, total, 1)
    cold[inp.train_drugs] = degrees[inp.train_drugs]
    return cold[inp.pairs].sum(axis=1)


def score_baselines(inp):
    return {"B0": B.b0_prevalence(inp), "B1": B.b1_degree(inp),
            "B2": B.b2_similarity_transfer(inp), "analogue_degree": analogue_popularity(inp),
            "set_bit": inp.fps.sum(axis=1)[inp.pairs].sum(axis=1)}


def matched_concordance(inp, mask, scores):
    """Rank a positive against unlabelled partners in the same anchor/degree bin."""
    pairs = inp.pairs[mask]
    yy = inp.y[mask]
    known = np.zeros(len(inp.drug_keys), dtype=bool)
    known[inp.train_drugs] = True
    reverse = known[pairs[:, 0]] if inp.setting == "S1" else np.zeros(len(pairs), dtype=bool)
    anchor = np.where(reverse, pairs[:, 1], pairs[:, 0])
    partner = np.where(reverse, pairs[:, 0], pairs[:, 1])
    bins = np.floor(np.log2(1 + inp.degree_train[partner])).astype(int)
    strata = anchor * (int(bins.max()) + 1) + bins
    order = np.argsort(strata, kind="stable")
    cuts = np.flatnonzero(np.diff(strata[order])) + 1
    groups = [g for g in np.split(order, cuts) if yy[g].any() and not yy[g].all()]
    n_pos = sum(int(yy[ix].sum()) for ix in groups)
    n_comp = sum(int(yy[ix].sum()) * int((1 - yy[ix]).sum()) for ix in groups)
    result = {}
    for name, raw in scores.items():
        local = raw[mask]
        win = 0.0
        for group in groups:
            positive = local[group[yy[group] == 1]]
            unlabelled = np.sort(local[group[yy[group] == 0]])
            lo = np.searchsorted(unlabelled, positive, side="left")
            hi = np.searchsorted(unlabelled, positive, side="right")
            win += float((lo + hi).sum()) / 2
        result[name] = win / n_comp if n_comp else None
    return {"positive_pairs": n_pos, "comparisons": n_comp, "strata": len(groups), "concordance": result}


def operating(y, scores, threshold):
    tn, fp, fn, tp = confusion_matrix(y, scores >= threshold, labels=[0, 1]).ravel().tolist()
    ece, reliability = M.calibration(y, scores)
    return {"threshold": threshold, "confusion": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
            "precision": tp / (tp + fp) if tp + fp else None, "recall": tp / (tp + fn),
            "specificity": tn / (tn + fp), "f1": 2 * tp / (2 * tp + fp + fn),
            "emitted": tp + fp, "brier": brier_score_loss(y, scores), "ece": ece,
            "reliability": reliability,
            "selective": [{"threshold": c, "emitted": int((scores >= c).sum()),
                           "precision": float(y[scores >= c].mean()) if (scores >= c).any() else None}
                          for c in sorted(set((threshold, .5, .75, .9)))]}


def run(db, out):
    out.mkdir(parents=True, exist_ok=True)
    store = ReadOnlyStore(db)
    evaluations, training = {}, {}
    for grouping in GROUPINGS:
        print(grouping, flush=True)
        data = frozen_data(store, grouping)
        models, cutoffs = {}, {}
        for setting in ("S0", "S1"):
            train, train_labels = data.train_pairs(setting, seed=0)
            val, val_labels, dropped = data.eval_pairs(setting, "val")
            model = model_for(data, setting)
            np.testing.assert_allclose(model.drug_max, data.drug_max(setting), atol=1e-7, rtol=0)
            models[setting] = model
            folder = out / grouping / setting
            folder.mkdir(parents=True, exist_ok=True)
            training[f"{grouping}/{setting}"] = {"training": benchmark_counts(train_labels),
                                                 "validation": benchmark_counts(val_labels),
                                                 "validation_unscorable": dropped}
            print(f" {setting}: train={len(train)} val={len(val)}", flush=True)
            val_scores = train_diagnostics(data, train, train_labels, val, val_labels, folder)
            use = domain.in_domain(domain.pair_domain(model.drug_max, val))
            val_scores["P2"] = model.probabilities(val, data.fps, data.desc)
            cutoffs[setting] = {name: M.threshold_from_validation(val_labels[use], p[use])
                                for name, p in val_scores.items()}
        for setting in SETTINGS:
            base = "S0" if setting == "S0" else "S1"
            inp = data.baseline_inputs(setting)
            pairs, y, dropped = data.eval_pairs(setting, "test")
            assert np.array_equal(pairs, inp.pairs) and np.array_equal(y, inp.y)
            model = models[base]
            inside = domain.in_domain(domain.pair_domain(model.drug_max, pairs))
            with threadpool_limits(limits=4, user_api="blas"):
                scores = score_baselines(inp)
            scores["P2"] = model.probabilities(pairs, data.fps, data.desc)
            for name in ("RF", "additive"):
                saved = joblib.load(out / grouping / base / f"{name}.joblib")
                raw = batch_scores(data, pairs, lambda x: saved["classifier"].predict_proba(x)[:, 1], saved["joint"])
                scores[name] = saved["calibrator"].predict(raw)
            cell = {"test": benchmark_counts(y), "unscorable": dropped,
                    "domain": benchmark_counts(y[inside]), "strata": {}}
            for stratum in ("full", "controlled"):
                mask = B.strata(inp)[stratum] & inside
                cell["strata"][stratum] = {"counts": benchmark_counts(y[mask]),
                                            "models": {k: M.point_metrics(y[mask], p[mask]) for k, p in scores.items()}}
            cell["operating"] = {k: operating(y[inside], scores[k][inside], cut)
                                 for k, cut in cutoffs[base].items()}
            controlled = B.strata(inp)["controlled"] & inside
            cell["matched"] = matched_concordance(inp, controlled, scores)
            if setting != "S0":
                selected = pairs[controlled]
                yy = y[controlled]
                comparisons = (("P2", "analogue_degree"), ("P2", "B2"), ("RF", "P2"),
                               ("RF", "B2"), ("P2", "B1"))
                cell["paired_auroc"] = {
                    f"{a}-{b}": M.paired_clustered_bootstrap(
                        yy, scores[a][controlled], scores[b][controlled], selected,
                        np.unique(selected), n_boot=150, seed=0)
                    for a, b in comparisons}
            evaluations[f"{grouping}/{setting}"] = cell
            print(f" {setting}: scored {len(y)} pairs", flush=True)
            (out / "benchmark.json").write_text(json.dumps({"training": training, "test": evaluations},
                                                            indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("models/direct-ddi-followup"))
    args = parser.parse_args()
    run(args.db, args.out)


if __name__ == "__main__":
    main()
