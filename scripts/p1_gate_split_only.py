"""Split-only variant of the multi-seed P1 gate check (CYP3A4, CYP2D6).

Same pipeline, data, gate and seeds as scripts/p1_gate_multiseed.py, with one change:
only the scaffold split uses the run's seed. The model random states, the calibrators
and the bootstrap draws stay at the committed value (20261123). The seed is switched
for the single call to `evaluate.partition`, the only place the split reads it, and
restored before `train.fit_setting`.

Usage:
    python scripts/p1_gate_split_only.py --endpoint cyp3a4 --seeds 20261123 --check --out SCRATCH
    python scripts/p1_gate_split_only.py --endpoint cyp3a4 --seeds 20261124 20261125 20261126 20261127 --out SCRATCH
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ddi.property_ml import evaluate as E          # noqa: E402
from ddi.property_ml import train as T             # noqa: E402
from ddi.property_ml.curate import ENDPOINTS       # noqa: E402
from p1_gate_multiseed import RUNS, SEEDS, committed, gate   # noqa: E402

FIXED = 20261123


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", choices=sorted(RUNS), required=True)
    parser.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if ROOT in args.out.resolve().parents or args.out.resolve() == ROOT:
        raise SystemExit("--out must be outside the repository")
    args.out.mkdir(parents=True, exist_ok=True)

    csv_path, model_dir = RUNS[args.endpoint]
    molecules, _, curation, arrays = T.dataset(ROOT / csv_path, None, ENDPOINTS[args.endpoint])
    meta = json.loads((ROOT / model_dir / "metadata.json").read_text(encoding="utf-8"))
    if curation["sha256"] != meta["input_sha256"]:
        raise SystemExit("input data differs from the committed run")
    y = np.asarray([m["label"] for m in molecules])
    _, scaffold = E.groups_for(arrays["fps"], arrays["keys"].tolist(), arrays["scaffolds"].tolist())

    rows = []
    for seed in args.seeds:
        t0 = time.time()
        E.SEED = seed
        parts = E.partition(y, scaffold, None)      # the only use of the split seed
        E.SEED = FIXED                              # models, calibrators, bootstrap stay fixed
        report, _, winner, _ = T.fit_setting("scaffold", arrays, y, scaffold, parts)
        row = report[winner]
        test = row["test"]
        passed, conditions, prec_low, ap_low = gate(row, test)
        allm, ind = test["all"], test["in_domain"]
        rows.append(dict(
            endpoint=args.endpoint, seed=seed, selected_family=winner,
            n_test=len(parts["test"]), n_test_in_domain=ind["n"], emitted=test["emitted"],
            precision=test["accepted_precision"], precision_lower=prec_low,
            ap_gain_over_descriptor_lower=ap_low, gate_pass=passed,
            failed_conditions=";".join(k for k, v in conditions.items() if not v),
            auroc_all=allm["auroc"], auprc_all=allm["auprc"], ece_all=allm["ece"],
            auroc_in_domain=ind["auroc"], auprc_in_domain=ind["auprc"], ece_in_domain=ind["ece"],
            threshold=row["threshold"], seconds=round(time.time() - t0)))
        (args.out / f"{args.endpoint}_{seed}.json").write_text(
            json.dumps(rows[-1], indent=2, default=float), encoding="utf-8")
        print(json.dumps(rows[-1], default=float), flush=True)

    if args.check:
        ref, got = committed(model_dir), rows[0]
        same = (got["selected_family"] == ref["family"] and got["emitted"] == ref["emitted"]
                and abs(got["precision"] - ref["precision"]) < 1e-9
                and abs(got["precision_lower"] - ref["precision_lower"]) < 1e-9)
        print("REPRODUCES" if same else "DOES NOT REPRODUCE", "committed:", ref, flush=True)
        if not same:
            raise SystemExit(2)


if __name__ == "__main__":
    main()
