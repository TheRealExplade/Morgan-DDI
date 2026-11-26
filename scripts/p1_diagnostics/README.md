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

CYP3A4 artifacts (primary and `-svm`) regenerate **byte-identical** to the
committed ones, apart from `metadata.json` (`as_of` and the git commit inside
`pip_freeze`) and `model.joblib` (which embeds that metadata; the fitted
estimator predicts identically).

CYP2D6 artifacts (primary and `-svm`) reproduce every decision and metric to
floating-point rounding, not byte-for-byte. The maximum difference seen is
about 2e-16 (float accumulation order), including a one-ulp shift in the
classification and emission thresholds of the primary run. Winner, emitted
counts, accepted precision, AUROC, AUPRC and the bootstrap precision lower
bound are identical to the printed digits, and no compound changes side of a
threshold. This was observed in the latest regeneration; an earlier set of
three default-grid runs also differed from each other only at the ~1e-17 level
in ECE, Brier and the reliability curve's `mean_predicted`. Treat every CYP2D6
number as reproducible to about 1e-15, not as exact.
