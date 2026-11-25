"""RBF SVC as a FOURTH family, into separate -svm directories.

SUPERSEDED MECHANISM: this used to monkey-patch train.candidates. The family
now lives in train.py behind --families (OFF by default), so this script just
asks for it. Equivalent command line:

    python -m ddi.property_ml train --endpoint cyp2d6 \
        --families descriptor,random_forest,xgboost,rbf_svm \
        --csv data/raw/chembl/cyp2d6_v37_api_r2_activities_raw.csv \
        --out models/p1-chembl-v37-api-r2-cyp2d6-svm \
        --version p1-chembl-v37-api-r2-cyp2d6-svm

What this script adds on top is the paired clustered bootstrap of every family
against the run's winner, which train.py does not compute (it pairs against
the descriptor baseline only).

The gate, threshold rule, calibration, splits, seed and bootstrap are the
committed ones. The primary verdict is the default-grid run; this is a
comparison row.
"""
import json
import sys
from pathlib import Path

import numpy as np

from ddi.property_ml import evaluate as E
from ddi.property_ml import train as T
from ddi.property_ml.curate import ENDPOINTS

FAMILIES = T.DEFAULT_FAMILIES + ("rbf_svm",)

R2 = {"cyp3a4": Path("data/raw/chembl/cyp3a4_v37_api_r2_activities_raw.csv"),
      "cyp2d6": Path("data/raw/chembl/cyp2d6_v37_api_r2_activities_raw.csv")}


def paired_vs_winner(out_dir: Path, run_dir: Path):
    """Paired clustered bootstrap of every family against the scaffold winner."""
    import csv
    ev = json.loads((out_dir / "evaluation.json").read_text())
    block = ev["scaffold"]
    winner = block["selection"]
    preds = run_dir / "test_predictions_scaffold.csv"
    folds = run_dir / "folds.csv"
    if not preds.is_file() or not folds.is_file():
        return winner, {"error": f"missing {preds} or {folds}"}
    rows = list(csv.DictReader(preds.open(newline="", encoding="utf-8")))
    group_of = {r["structure_key"]: int(r["scaffold_group"])
                for r in csv.DictReader(folds.open(newline="", encoding="utf-8"))}
    families = [k for k in rows[0] if k not in
                {"structure_key", "actual", "nearest_train_tanimoto"}]
    inside = np.array([float(r["nearest_train_tanimoto"]) >= 0.3 for r in rows])
    y = np.array([int(r["actual"]) for r in rows])[inside]
    groups = np.array([group_of[r["structure_key"]] for r in rows])[inside]
    scores = {f: np.array([float(r[f]) for r in rows])[inside] for f in families}
    out = {}
    for f in families:
        if f == winner:
            continue
        ci = E.intervals(y, scores[f], groups, None, baseline=scores[winner])
        d = ci.get("auprc_minus_descriptor")       # key name is generic: it is "minus baseline"
        out[f] = {"ap_minus_winner_95ci": d}
    return winner, out


def main():
    results = {}
    for name in sys.argv[1:] or ["cyp3a4", "cyp2d6"]:
        out = Path(f"models/p1-chembl-v37-api-r2-{name}-svm")
        print(f"\n######## SVM-grid train {name} -> {out}", flush=True)
        T.train(R2[name], out, endpoint=ENDPOINTS[name],
                version=f"p1-chembl-v37-api-r2-{name}-svm", families=FAMILIES)
        ev = json.loads((out / "evaluation.json").read_text())
        block = ev["scaffold"]
        results[name] = {"selection": block["selection"], "models": {}}
        for fam, row in block["models"].items():
            t = row["test"]
            ci = t["in_domain"]["ci95"]
            results[name]["models"][fam] = {
                "threshold": row["threshold"], "emitted": t["emitted"],
                "accepted_precision": t["accepted_precision"],
                "boot_prec_low": ci.get("precision", [None])[0],
                "ap_gain_low": ci.get("auprc_minus_descriptor", [None])[0],
                "auroc": t["in_domain"]["auroc"], "auprc": t["in_domain"]["auprc"],
                "ece": t["in_domain"]["ece"], "n": t["in_domain"]["n"],
                "prevalence": t["in_domain"]["prevalence"]}
        meta = json.loads((out / "metadata.json").read_text())
        results[name]["gate"] = meta["eligible_for_rule_hypotheses"]
        results[name]["family"] = meta["family"]
        w, paired = paired_vs_winner(out, Path("data/raw/chembl") / out.name)
        results[name]["paired_vs_winner"] = {"winner": w, "deltas": paired}
    print("\n" + json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
