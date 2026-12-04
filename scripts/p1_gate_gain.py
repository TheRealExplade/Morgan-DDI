"""Point AP gain of the P1 gate, for both seed variants (CYP3A4, CYP2D6).

Re-runs the two variants of the multi-seed scaffold check and saves what the earlier
tables did not: the descriptor baseline's in-domain AUPRC, the selected model's in-domain
AUPRC, the point AP gain (model minus descriptor) and its 95% interval. The interval is
the one the gate's AP-gain condition uses: `evaluate.intervals` over the same clustered
bootstrap resamples (300 draws of whole chemical groups, percentile 2.5 and 97.5).

Variants (seeds 20261123 to 20261127):
  multiseed   `evaluate.SEED` set to the run's seed for the whole run (split, models,
              calibrators, bootstrap)             -> results/p1-gate-multiseed/
  split_only  the seed is used for `evaluate.partition` only; everything else stays at
              20261123                            -> results/p1-gate-split-only/

Determinism check: emitted, accepted precision, precision lower bound, AP-gain lower
bound and the gate decision must equal the committed per_seed.csv of the variant. The
script prints DIFFERS and exits non-zero if any value differs; only then are the files
in --out (outside the repository) not to be used.

Usage:
    python scripts/p1_gate_gain.py --out SCRATCH
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ddi.property_ml import evaluate as E          # noqa: E402
from ddi.property_ml import train as T             # noqa: E402
from ddi.property_ml.curate import ENDPOINTS       # noqa: E402
from p1_gate_multiseed import RUNS, SEEDS, gate    # noqa: E402

FIXED = 20261123
VARIANTS = {"multiseed": "results/p1-gate-multiseed/per_seed.csv",
            "split_only": "results/p1-gate-split-only/per_seed.csv"}
COLUMNS = ["endpoint", "seed", "selected_family", "emitted", "precision", "precision_lower",
           "descriptor_auprc_in_domain", "model_auprc_in_domain", "ap_gain",
           "ap_gain_lower", "ap_gain_upper", "gate_pass"]


def run(variant, endpoint, seed, arrays, y, scaffold):
    if variant == "multiseed":
        E.SEED = seed
        parts = E.partition(y, scaffold, None)
    else:
        E.SEED = seed
        parts = E.partition(y, scaffold, None)
        E.SEED = FIXED
    report, _, winner, _ = T.fit_setting("scaffold", arrays, y, scaffold, parts)
    row = report[winner]
    test = row["test"]
    passed, _, prec_low, ap_low = gate(row, test)
    ci = test["in_domain"]["ci95"]["auprc_minus_descriptor"]
    model_ap = test["in_domain"]["auprc"]
    base_ap = report["descriptor"]["test"]["in_domain"]["auprc"]
    return dict(endpoint=endpoint, seed=seed, selected_family=winner, emitted=test["emitted"],
                precision=test["accepted_precision"], precision_lower=prec_low,
                descriptor_auprc_in_domain=base_ap, model_auprc_in_domain=model_ap,
                ap_gain=model_ap - base_ap, ap_gain_lower=ci[0], ap_gain_upper=ci[1],
                gate_pass=passed)


def compare(variant, rows):
    ref = {(r["endpoint"], int(r["seed"])): r
           for r in csv.DictReader((ROOT / VARIANTS[variant]).open(encoding="utf-8", newline=""))}
    out, ok = [], True
    for r in rows:
        c = ref[(r["endpoint"], r["seed"])]
        checks = {
            "emitted": int(c["emitted"]) == r["emitted"],
            "precision": (c["precision"] == "" and r["precision"] is None)
                         or (r["precision"] is not None and float(c["precision"]) == round(r["precision"], 4)),
            "precision_lower": float(c["precision_lower"]) == round(r["precision_lower"], 4),
            "ap_gain_lower": float(c["ap_gain_over_descriptor_lower"]) == round(r["ap_gain_lower"], 4),
            "gate": (c["gate_pass"] == "True") == r["gate_pass"]}
        ok &= all(checks.values())
        out.append((variant, r["endpoint"], r["seed"], checks))
    return out, ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if ROOT in args.out.resolve().parents or args.out.resolve() == ROOT:
        raise SystemExit("--out must be outside the repository")
    args.out.mkdir(parents=True, exist_ok=True)

    rows = {v: [] for v in VARIANTS}
    for endpoint, (csv_path, model_dir) in RUNS.items():
        molecules, _, curation, arrays = T.dataset(ROOT / csv_path, None, ENDPOINTS[endpoint])
        meta = json.loads((ROOT / model_dir / "metadata.json").read_text(encoding="utf-8"))
        if curation["sha256"] != meta["input_sha256"]:
            raise SystemExit("input data differs from the committed run")
        y = np.asarray([m["label"] for m in molecules])
        _, scaffold = E.groups_for(arrays["fps"], arrays["keys"].tolist(), arrays["scaffolds"].tolist())
        for variant in VARIANTS:
            for seed in SEEDS:
                rows[variant].append(run(variant, endpoint, seed, arrays, y, scaffold))
                print(json.dumps({"variant": variant, **rows[variant][-1]}, default=float), flush=True)

    ok_all, report = True, []
    for variant, vrows in rows.items():
        checks, ok = compare(variant, vrows)
        ok_all &= ok
        report += checks
    (args.out / "determinism.json").write_text(json.dumps(
        [dict(variant=v, endpoint=e, seed=s, **c) for v, e, s, c in report], indent=1), encoding="utf-8")
    for variant, vrows in rows.items():
        with (args.out / f"{variant}.csv").open("w", newline="", encoding="utf-8") as handle:
            w = csv.writer(handle)
            w.writerow(COLUMNS)
            for r in vrows:
                w.writerow(["" if r[c] is None else (round(r[c], 4) if isinstance(r[c], float) else r[c])
                            for c in COLUMNS])
    print("DETERMINISTIC" if ok_all else "DIFFERS", flush=True)
    if not ok_all:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
