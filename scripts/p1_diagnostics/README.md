# P1 diagnostics

Read-only investigations around the P1 property models. None of these changes
the gate, the threshold rule or the candidate grid, and none writes to a
committed model directory unless its command line says so.

The **primary** verdicts are the default-grid runs in
`models/p1-chembl-v37-api-r2-cyp3a4/` and `.../-cyp2d6/`. Everything here is
exploratory or a comparison row.

| Script | What it answers |
|---|---|
| `validate_r2_vs_frozen.py` | Does the API fetcher reproduce the frozen CYP3A4 web export? Joins r2 to the frozen CSV on a composite key (the export carries no activity ID), reports key uniqueness, one-sided rows, per-column agreement over every column `curate()` reads, then curates both and compares exclusions and label sets. |
| `exclusion_forensics.py` | Why was a row excluded? Tabulates `curate()`'s own audit rows per exclusion reason, with the Action Type and measurement breakdowns that diagnosed the three fetcher defects. |
| `diagnostics.py` | Three exploratory reads: **(a)** CYP3A4 down-sampled to CYP2D6's size and prevalence over 5 seeds; **(b)** both labels restricted to a structured human assay organism; **(c)** naive binomial and Wilson intervals for the CYP2D6 emitted set against the gate's clustered bootstrap. |
| `svm_compare.py` | RBF SVM as a fourth family, into `-svm` directories, plus the paired clustered bootstrap of each family against the run's winner (`train.py` pairs against the descriptor baseline only). |

## Running them

All take explicit paths and are safe to run from the repo root:

```bash
.venv/bin/python scripts/p1_diagnostics/validate_r2_vs_frozen.py
.venv/bin/python scripts/p1_diagnostics/exclusion_forensics.py
.venv/bin/python scripts/p1_diagnostics/diagnostics.py abc     # or a / b / c
.venv/bin/python scripts/p1_diagnostics/svm_compare.py cyp3a4 cyp2d6
```

`validate_r2_vs_frozen.py` needs the frozen export at
`data/raw/chembl/cyp3a4_activities_raw.csv` (gitignored; SHA-256 starts
`7c4d95aa584507c4`). The others need the r2 CSVs from
`scripts/fetch_chembl_activities.py`.

## The fourth family is a flag, not a patch

`svm_compare.py` once monkey-patched `train.candidates`. `rbf_svm` now lives in
`train.py` behind `--families`, **off by default**, so these artifacts are
reproducible from the repo alone:

```bash
python -m ddi.property_ml train --endpoint cyp2d6 \
    --families descriptor,random_forest,xgboost,rbf_svm \
    --csv data/raw/chembl/cyp2d6_v37_api_r2_activities_raw.csv \
    --out models/p1-chembl-v37-api-r2-cyp2d6-svm \
    --version p1-chembl-v37-api-r2-cyp2d6-svm
```

`metadata.json` records a `families` key only when the grid is not the default,
so a default run's metadata is unchanged.

## Reproducibility bound, measured

With the flag off, CYP3A4 regenerates **byte-identical** to the committed
artifact. CYP2D6 does not, and that is pre-existing: three runs of the
unmodified default grid produced three different `model_comparison.csv` byte
streams, differing only in the last one or two significant figures of ECE,
Brier and the reliability curve's `mean_predicted` (order ~1e-17, from
float accumulation order). Every gate-relevant value -- winner, threshold,
emitted, accepted precision, AUROC, AUPRC, bootstrap precision lower bound --
was identical to the last digit across all three. Treat ECE/Brier/reliability
as reproducible to about 1e-15, and everything the gate reads as exact.
