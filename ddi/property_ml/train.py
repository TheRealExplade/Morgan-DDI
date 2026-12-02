"""Train and freeze the ChEMBL CYP3A4 research benchmark and inference artifact."""

from __future__ import annotations

import csv
import hashlib
import json
from datetime import date
from pathlib import Path

import joblib
import numpy as np
import scipy
import sklearn
import xgboost
from rdkit import rdBase
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.svm import SVC
from sklearn.preprocessing import StandardScaler

from ddi.data.chem.features import N_BITS, RADIUS, REPRESENTATION_VERSION
from ddi.evalh.metrics import threshold_from_validation
from ddi.models.domain import MIN_TANIMOTO

from . import evaluate as E
from .curate import CYP3A4, Endpoint, curate, fingerprint
from .runtime import logit

MODEL_VERSION = "p1-chembl-cyp3a4-v1"
DEFAULT_CSV = Path("data/raw/chembl/cyp3a4_activities_raw.csv")
DEFAULT_OUT = Path("models") / MODEL_VERSION
RUN_CACHE = Path(".cache/p1-chembl")


def pip_freeze() -> list[str]:
    """Pinned versions of the interpreter that produced this artifact."""
    import subprocess
    import sys
    try:
        out = subprocess.run([sys.executable, "-m", "pip", "freeze"],
                             capture_output=True, text=True, timeout=180, check=True)
        return [line for line in out.stdout.splitlines() if line.strip()]
    except Exception as exc:                       # noqa: BLE001 - never fail a run over this
        return [f"pip freeze unavailable: {exc}"]


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows({k: json.dumps(v) if isinstance(v, (dict, list)) else v for k, v in r.items()}
                         for r in rows)


def feature_arrays(molecules):
    fps, desc, scaffolds = zip(*(fingerprint(m["structure_key"], m["smiles"]) for m in molecules))
    return {"fps": np.asarray(fps, dtype=np.uint8), "desc": np.asarray(
        [list(d.values()) for d in desc], dtype=np.float32), "names": np.asarray(list(desc[0])),
        "scaffolds": np.asarray(scaffolds), "keys": np.asarray([m["structure_key"] for m in molecules])}


def dataset(path, cache_dir=None, endpoint: Endpoint = CYP3A4):
    if cache_dir is not None:
        cur_path, feat_path = cache_dir / "curation.json", cache_dir / "features.npz"
        if cur_path.is_file() and feat_path.is_file():
            molecules, audits, summary = json.loads(cur_path.read_text(encoding="utf-8"))
            with np.load(feat_path, allow_pickle=False) as features:
                cached = dict(features)
            if (summary["endpoint"]["target_id"] == endpoint.target_id
                    and summary["endpoint"]["cutoff_nm"] == endpoint.cutoff_nm
                    and summary["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
                    and cached["keys"].tolist() == [m["structure_key"] for m in molecules]):
                return molecules, audits, summary, cached
            raise ValueError("Feature cache does not match the requested dataset")
    molecules, audits, summary = curate(path, endpoint)
    return molecules, audits, summary, feature_arrays(molecules)


class SigmoidSVC:
    """RBF SVC whose decision_function is exposed as a pseudo-probability.

    Opt-in only (see DEFAULT_FAMILIES). probability=False on purpose: SVC's own
    probability=True runs an internal 5-fold Platt fit, which the pipeline's
    calibrator would then calibrate a second time, diverging from how every
    other family is treated. Routing decision_function through a sigmoid means
    logit() recovers the margin, so the existing LogisticRegression calibrator
    performs ONE Platt fit, on the calibration fold, exactly as elsewhere.
    """

    def __init__(self, **kw):
        self.kw = dict(kw)
        self.svc = SVC(probability=False, **kw)

    def get_params(self, deep=True):
        return dict(self.kw)

    def fit(self, x, y):
        self.svc.fit(x, y)
        return self

    def predict_proba(self, x):
        d = self.svc.decision_function(x)
        p = 1.0 / (1.0 + np.exp(-np.clip(d, -30, 30)))
        return np.column_stack([1.0 - p, p])


# The committed grid. rbf_svm is NOT in it: it is a comparison family, enabled
# only by --families, so the default run, its gate and its artifacts are
# unchanged.
DEFAULT_FAMILIES = ("descriptor", "random_forest", "xgboost")
OPTIONAL_FAMILIES = ("rbf_svm",)


def candidates(y, families: tuple[str, ...] = DEFAULT_FAMILIES):
    weights = float((y == 0).sum() / (y == 1).sum())
    grid = {
        "descriptor": [make_pipeline(StandardScaler(), LogisticRegression(
            class_weight="balanced", max_iter=2500, random_state=E.SEED))],
        "random_forest": [RandomForestClassifier(
            n_estimators=250, min_samples_leaf=leaf, class_weight="balanced_subsample",
            n_jobs=6, random_state=E.SEED) for leaf in (1, 4)],
        "xgboost": [xgboost.XGBClassifier(
            n_estimators=300, max_depth=depth, learning_rate=.04, min_child_weight=2,
            subsample=.85, colsample_bytree=.8, scale_pos_weight=weights, tree_method="hist",
            eval_metric="logloss", random_state=E.SEED, n_jobs=6) for depth in (4, 7)],
        "rbf_svm": [SigmoidSVC(kernel="rbf", gamma="scale", C=c,
                               class_weight="balanced", random_state=E.SEED)
                    for c in (1, 5)],
    }
    unknown = set(families) - set(grid)
    if unknown:
        raise ValueError(f"unknown families: {sorted(unknown)}")
    # Preserve the grid's own order, so a family's position never depends on
    # the order they were requested in.
    return {k: v for k, v in grid.items() if k in set(families)}


def parameters(model):
    if hasattr(model, "steps"):
        return {"type": "standard_scaler+logistic", "class_weight": "balanced", "C": 1}
    if isinstance(model, SigmoidSVC):
        # Handled separately: adding "gamma" to the shared allow-list below
        # would also start recording XGBoost's own gamma and change the
        # default artifacts.
        return {"type": "rbf_svc+sigmoid", **model.get_params()}
    return {k: v for k, v in model.get_params().items()
            if k in {"n_estimators", "min_samples_leaf", "class_weight", "max_depth",
                     "learning_rate", "min_child_weight", "subsample", "colsample_bytree",
                     "scale_pos_weight", "tree_method", "random_state"}}


def fit_setting(setting, arrays, y, groups, parts,
                families: tuple[str, ...] = DEFAULT_FAMILIES):
    from sklearn.metrics import average_precision_score

    train, cal, val, test = (parts[k] for k in E.FOLDS)
    fps = arrays["fps"]
    similarities = {k: E.nearest(fps, parts[k], train) for k in ("validation", "test")}
    val_mask = similarities["validation"] >= MIN_TANIMOTO
    fit, report = {}, {}
    for family, options in candidates(y[train], families).items():
        print(f"{setting}: fitting {family}", flush=True)
        x = arrays["desc"] if family == "descriptor" else fps
        trials = []
        for m in options:
            m.fit(x[train], y[train])
            score = average_precision_score(y[val], m.predict_proba(x[val])[:, 1])
            trials.append((float(score), m))
        raw_ap, model = max(trials, key=lambda trial: trial[0])
        calibrator = LogisticRegression(random_state=E.SEED).fit(
            logit(model.predict_proba(x[cal])[:, 1]), y[cal])
        pv = calibrator.predict_proba(logit(model.predict_proba(x[val])[:, 1]))[:, 1]
        threshold = E.selected_threshold(y[val], pv, val_mask)
        diagnostic = threshold if threshold is not None else threshold_from_validation(y[val], pv)
        report[family] = {"parameters": parameters(model), "tuning": [
            {"validation_auprc": ap, "parameters": parameters(m)} for ap, m in trials],
            "raw_validation_auprc": raw_ap, "threshold": threshold,
            "classification_threshold": diagnostic,
            "validation": E.operating_metrics(y[val], pv, similarities["validation"], threshold)}
        if threshold is None:
            report[family]["validation"]["all"] = E.measurements(y[val], pv, diagnostic)
            report[family]["validation"]["in_domain"] = E.measurements(
                y[val][val_mask], pv[val_mask], diagnostic)
        fit[family] = (model, calibrator, x)
    winner = max((k for k in fit if k != "descriptor"), key=lambda k: (
        report[k]["threshold"] is not None,
        report[k]["validation"]["in_domain"]["auprc"] or 0,
        -(report[k]["validation"]["in_domain"]["brier"] or 1)))
    # Model, calibration and reporting threshold are frozen above. Only now score TEST.
    scored = {k: c.predict_proba(logit(m.predict_proba(x[test])[:, 1]))[:, 1]
              for k, (m, c, x) in fit.items()}
    test_mask = similarities["test"] >= MIN_TANIMOTO
    for k, pp in scored.items():
        cutoff = report[k]["threshold"]
        diagnostic = report[k]["classification_threshold"]
        metrics = E.operating_metrics(y[test], pp, similarities["test"], cutoff)
        if cutoff is None:
            metrics["all"] = E.measurements(y[test], pp, diagnostic)
            metrics["in_domain"] = E.measurements(y[test][test_mask], pp[test_mask], diagnostic)
        report[k]["test"] = metrics
        report[k]["test"]["all"]["ci95"] = E.intervals(y[test], pp, groups[test], diagnostic,
            scored["descriptor"] if k != "descriptor" else None)
        report[k]["test"]["in_domain"]["ci95"] = E.intervals(y[test][test_mask], pp[test_mask],
            groups[test][test_mask], diagnostic,
            scored["descriptor"][test_mask] if k != "descriptor" else None)
    prediction = [{"structure_key": str(arrays["keys"][i]), "actual": int(y[i]),
                   "nearest_train_tanimoto": float(similarities["test"][j]),
                   **{k: float(pp[j]) for k, pp in scored.items()}}
                  for j, i in enumerate(test)]
    return report, fit, winner, prediction


def plot_evaluations(path, all_reports):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, len(all_reports), figsize=(4.1 * len(all_reports), 4.2),
                             constrained_layout=True)
    for ax, (scheme, reports) in zip(np.atleast_1d(axes), all_reports.items()):
        ax.plot([0, 1], [0, 1], "--", color="grey", label="Ideal")
        for model, row in reports["models"].items():
            points = row["test"]["all"]["reliability"]
            ax.plot([p["mean_predicted"] for p in points], [p["observed"] for p in points],
                    marker="o", label=model.replace("_", " "))
        ax.set(title=scheme.replace("_", " ").title(), xlim=(0, 1), ylim=(0, 1),
               xlabel="Mean calibrated probability", ylabel="Observed frequency")
        ax.legend(fontsize=8)
    fig.savefig(path / "reliability.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 4), constrained_layout=True)
    settings = list(all_reports)
    for i, name in enumerate(("descriptor", "random_forest", "xgboost")):
        ap = [all_reports[s]["models"][name]["test"]["all"]["auprc"] for s in settings]
        ax.bar(np.arange(len(settings)) + (i - 1) * .22, ap, width=.21, label=name.replace("_", " "))
    ax.scatter(range(len(settings)), [all_reports[s]["folds"]["test"]["prevalence"] for s in settings],
               marker="_", color="black", s=240, label="Test prevalence")
    ax.set(xticks=range(len(settings)), xticklabels=[s.replace("_", " ") for s in settings],
           ylim=(0, 1), ylabel="Test AUPRC")
    ax.legend()
    fig.savefig(path / "comparison.png", dpi=150)
    plt.close(fig)


def train(path: Path, out: Path, *, endpoint: Endpoint = CYP3A4,
          version: str = MODEL_VERSION, cache_dir: Path | None = None,
          families: tuple[str, ...] = DEFAULT_FAMILIES):
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"Use a new output directory: {out}")
    molecules, audits, curation, arrays = dataset(path, cache_dir, endpoint)
    print(f"Prepared {len(molecules)} labelled structures", flush=True)
    y = np.asarray([m["label"] for m in molecules])
    compound, scaffold = E.groups_for(arrays["fps"], arrays["keys"].tolist(), arrays["scaffolds"].tolist())
    sources = [m["sources"] for m in molecules]
    settings = {"compound": (compound, None), "scaffold": (scaffold, None),
                "patent_source": (compound, sources)}
    report, predictions = {}, {}
    splits = [{"structure_key": m["structure_key"], "label": m["label"],
               "murcko_scaffold": str(arrays["scaffolds"][i]), "near_group": int(compound[i]),
               "scaffold_group": int(scaffold[i])} for i, m in enumerate(molecules)]
    selected = None
    for name, (groups, external) in settings.items():
        parts = E.partition(y, groups, external)
        for f in E.FOLDS:
            for i in parts[f]:
                splits[i][name] = f
        for row in splits:
            row.setdefault(name, "excluded")
        models, estimators, winner, predictions[name] = fit_setting(
            name, arrays, y, groups, parts, families)
        report[name] = {"folds": {k: E.label_counts(y[parts[k]]) | {
            "groups": len(set(groups[parts[k]]))} for k in E.FOLDS},
            "excluded": len(y) - sum(map(len, parts.values())),
            "max_crossfold_tanimoto": max(float(E.nearest(arrays["fps"], parts[k], parts["train"]).max())
                                        for k in ("calibration", "validation", "test")),
            "selection": winner, "models": models}
        if name == "scaffold":
            m, c, _ = estimators[winner]
            row = models[winner]
            test = row["test"]
            ci = test["in_domain"]["ci95"]
            ap_low = ci.get("auprc_minus_descriptor", [0])[0]
            prec_low = ci.get("precision", [0])[0]
            gate = (row["threshold"] is not None and test["emitted"] >= E.MIN_EMITTED
                    and (test["accepted_precision"] or 0) >= .75 and prec_low >= .65 and ap_low > 0)
            selected = {"family": winner, "estimator": m, "calibrator": c,
                        "reference": arrays["fps"][parts["train"]], "threshold": row["threshold"],
                        "eligible_for_rule_hypotheses": bool(gate)}
    assert selected is not None
    metadata = {"version": version, "as_of": date.today().isoformat(),
                "endpoint": curation["endpoint"], "input_sha256": curation["sha256"],
                "features": {"version": REPRESENTATION_VERSION, "radius": RADIUS, "bits": N_BITS,
                             "descriptors": arrays["names"].tolist()},
                "dependencies": {"rdkit": rdBase.rdkitVersion, "numpy": np.__version__,
                                 "scipy": scipy.__version__, "sklearn": sklearn.__version__,
                                 "xgboost": xgboost.__version__, "joblib": joblib.__version__},
                # Full environment pin: the six versions above do not capture a
                # transitive change (e.g. a numpy major) that can move metrics.
                "pip_freeze": pip_freeze(),
                "seed": E.SEED, "min_tanimoto": MIN_TANIMOTO, "near_duplicate_tanimoto": E.NEAR,
                "validation_precision_floor": E.MIN_PRECISION, "min_emitted": E.MIN_EMITTED,
                "bootstrap_draws": E.BOOTSTRAPS, "selection_split": "scaffold",
                **({} if tuple(families) == DEFAULT_FAMILIES else {"families": list(families)}),
                "gate": "scaffold test >=15 in-domain emissions, precision >=.75, bootstrap precision "
                        "lower >=.65 and paired in-domain AP gain over descriptors lower >0",
                **{k: selected[k] for k in ("family", "threshold", "eligible_for_rule_hypotheses")}}
    model = {**metadata, **selected,
             "seen_skeletons": sorted({k.split("-", 1)[0] for k in curation.pop("structures_seen")})}
    out.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, out / "model.joblib", compress=3)
    write_json(out / "metadata.json", metadata)
    write_json(out / "curation.json", curation)
    write_json(out / "evaluation.json", report)
    # Compound- and row-level data stay in the ignored raw-data directory.
    audit_out = Path("data/raw/chembl") / out.name
    audit_out.mkdir(parents=True, exist_ok=True)
    write_csv(audit_out / "labelled_molecules.csv", molecules)
    write_csv(audit_out / "measurement_audit.csv", audits)
    write_csv(audit_out / "folds.csv", splits)
    for name, rows in predictions.items():
        write_csv(audit_out / f"test_predictions_{name}.csv", rows)
    flat = []
    for setting, block in report.items():
        for name, row in block["models"].items():
            for scope in ("all", "in_domain"):
                metrics = row["test"][scope]
                flat.append({"setting": setting, "model": name, "scope": scope,
                             **{k: metrics.get(k) for k in ("n", "positive", "negative", "prevalence",
                                "auroc", "auprc", "precision", "recall", "specificity", "f1",
                                "brier", "ece", "confusion")},
                             "classification_threshold": row["classification_threshold"],
                             "emission_threshold": row["threshold"],
                             "domain_coverage": row["test"]["domain_coverage"],
                             "emitted": row["test"]["emitted"], "ci95": metrics.get("ci95")})
    write_csv(out / "model_comparison.csv", flat)
    plot_evaluations(out, report)
    print(json.dumps(metadata, indent=2), flush=True)
    return metadata
