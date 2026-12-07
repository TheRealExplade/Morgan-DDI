# Drug groups over several splits and seeds: protocol (Job A)

Research prototype, not for clinical use. Written and committed BEFORE any run of this job and before any result of it was
seen. If a definition changes after results are seen, the report says so and keeps both versions.

## 1. Question

The pharmacodynamic drug-group property models (classes `sert`, `maoa`, `maob`, `cox1`, `cox2`, `herg`) and their release gate
were fitted once, on one chemical-group split (`models/drug-groups-v1`). For each class, does the release gate still pass
under other splits and other seeds, and how large is the spread? Which classes are split-dependent?

## 2. What is unchanged

The committed code (`ddi/drug_groups/fit.py`, `ddi/drug_groups/data.py`, `ddi/property_ml/evaluate.py`) is not edited. The data
is the local snapshot `.cache/drug-group-classification/snapshot` (`data_manifest.json` SHA-256
`1b59bbff3c30eacd2277586d36094358fecfe372fcfc9b55b480aa6502039f2c`, the snapshot of the committed rerun
`models/drug-groups-rerun`; `molecules.json` SHA-256 `f3ffb7f03a8b89a4bad21688cc5bb10e26b47f1882f8e2412594514d49bddc1d`).
Families, parameter grids, folds (60/10/10/20 target), thresholds, the in-domain floor 0.30, the near-duplicate bound 0.85, the
bootstrap (300 drug-clustered resamples) and the release gate are all as committed. **The release gate**, as coded in
`train_group`: the selected family emits at least 8 structures in the test fold, selective precision at least 0.75, the lower
bound of the clustered precision interval at least 0.55, and the lower bound of the clustered AP gain over the descriptor
model above 0.

## 3. How the seed is injected (exactly)

The committed code reads one module constant, `ddi.property_ml.evaluate.SEED` (20261123), at call time. It drives (a) the group
split in `fit.partition` (`np.random.default_rng(E.SEED)`), (b) every estimator's `random_state`, (c) the inner
`StratifiedGroupKFold`, and (d) the bootstrap generator in `evaluate.intervals`. The driver `ddi/evalh/drug_groups_multisplit.py`
varies it from outside, in a context manager and without editing any committed file:

1. `E.SEED` is set to the **model seed** `m` for the whole run (this covers (b), (c), (d));
2. `fit.partition` is replaced by a wrapper that sets `E.SEED` to the **split seed** `s` for the duration of that one call and
   restores `m` afterwards (this covers (a));
3. everything is restored on exit, including on error.

With `s = m = 20261123` the context changes nothing: the run is the committed run. A test asserts this (section 8).

## 4. Cells

* Split seeds `s`: 20261123 (**the committed split, kept as one of the five**), 20261124, 20261125, 20261126, 20261127.
* Model seeds `m`: 20261123 (committed), 20261124, 20261125.
* 15 runs (5 x 3). Each run fits all supported classes with the committed pipeline. A class that lacks the minimum support
  (30/8/8/8 per label per fold) in a given split is reported as **not assessable in that split**, never as a failure.
* At most three fits at once. Each run is one process; results are written per run so the job can resume.

## 5. Definitions

* **Run verdict** of a class: the committed `research_gate` of that run.
* **Split verdict** of a class at split `s`: **pass** if the run verdict is pass for all three model seeds; **fail** if it fails
  for all three; **seed-unstable** otherwise. Seed-unstable counts as not passing, as graph-unstable does in the P1 expansion.
* **Primary analysis** (split-only): the five run verdicts at `m = 20261123`. **Secondary** (all-vary): the 15 run verdicts, and
  the split verdicts above.
* **Class labels**, from the primary analysis: **passes on all five splits**; **split-dependent** (passes on at least one and not
  on all five, with the number passing stated); **fails on all five**; **not assessable** where fewer than five splits are
  assessable (then the count is out of the assessable splits). A class that passes on the committed split but not on every
  split is called split-dependent, never a pass. No admission rule is invented for drug groups; the counts are reported.
* **Spread**: for every reported quantity, the mean, the minimum, the maximum and the standard deviation over the assessable
  splits (primary) and over the 15 runs (secondary).

## 6. Prevalence-only baseline, beside every number

For every class and run, the test-fold **prevalence** (the positive share of the test fold) is the precision of an
always-positive rule and the AP of the committed `prevalence` model. It is reported next to: the selected family's selective
precision (as "precision minus prevalence"), its test AP (as "AP minus prevalence"), and the lower bounds of both. The report
states the SERT prevalence (about 0.90 in the committed split) wherever a SERT number appears, and the headline of "passes" is
given for the five classes other than SERT, with SERT on its own row, as decided on 2026-12-02. A SERT pass is not described as
a gain unless it exceeds prevalence by the stated margin and its interval excludes the baseline.

## 7. Outputs

`results/drug_groups_multisplit_runs.csv` (one row per class and run), `results/drug_groups_multisplit_summary.csv`
(one row per class: counts, labels, spread), `results/drug_groups_multisplit_summary.json`, and a report
`docs/reports/drug_groups_multisplit.md` whose tables are generated from these files. Per-run JSON stays in
`.cache/drug_groups_multisplit/` (not committed). The fitted models are not saved.

## 8. Test required by the protocol

With the committed seeds (`s = m = 20261123`) the output equals the committed result: the S0/m0 rows of the runs file are
compared with `models/drug-groups-v1/evaluation.json` (selected family, gate, emitted count, selective precision, per class;
the committed rerun is identical to it). A second test shows that the injection leaves `E.SEED` restored, that varying `s`
changes the partition and varying `m` alone does not, and that `s = 20261123` reproduces the unpatched partition.

## 9. Not done / limits

No new classes or targets; no change to the gate; no XGBoost arm; no person review. Results are for this snapshot only.
Run time was not measured before the protocol was written; the estimate was 5 to 15 minutes per run.
