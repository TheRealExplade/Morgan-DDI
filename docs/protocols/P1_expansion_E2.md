# P1 expansion, E2 design: does data volume explain the CYP2D6 failure?

Status: frozen and committed before any E2 fit. Subordinate to `docs/protocols/P1_expansion.md`
(SHA-256 `0350cb4582ba9aee8de16f0cd8800c49532cfbfdaeb78714213abdf0b9779a39`), which is binding.
Gate, thresholds, seeds, the leakage rule and the admission rule are unchanged. Research
prototype, not for clinical use. Code: `ddi/evalh/p1_expansion_e2.py`.

## 1. Questions

* **Q1.** Does training-set volume explain the CYP2D6 failure of the ChEMBL-only model
  (committed model `models/p1-chembl-v37-api-r2-cyp2d6`, clustered precision lower bound 0.582
  against the required 0.65, 71 emitted)?
* **Q2.** Does the pooled model's split-dependence shrink with more data? (E1 result, stated here
  as context: committed split passes; split-only passes are 3 of 5, one of them graph-unstable.)

## 2. Fixed test folds (they never vary; only training varies)

* **T_P**, the pooled committed-split test fold: the E1 committed split (seed 20261123) test fold of
  the pooled CYP2D6 table, 3,213 structures.
* **T_C**, the committed ChEMBL-only scaffold test fold: the 790 structures that are the test fold
  of the committed ChEMBL-only model, rebuilt by the committed procedure (`T.dataset`,
  `E.groups_for`, `E.partition`, seed 20261123; the count 790 is asserted). All 790 are in the
  pooled table. 139 of them also lie in T_P.
* Both folds are scored for every fit and **both are reported**. **T_C is the primary fold for
  Q1**, because it is the fold on which the committed model failed. T_P gets the same label rules,
  reported as secondary.
* **Leakage.** Training, calibration and validation rows are the E1 committed split's, minus every
  row that is in T_C or shares an InChIKey skeleton with, or is at Tanimoto 0.85 or above to, a T_C
  structure (`ablation_p1.exclusion_mask`, the committed rule). Asserted in code: no T_C skeleton
  remains; the highest T_C-to-training Tanimoto is below 0.85; the same for T_P. Pre-result
  counts: 653 rows dropped from training, calibration and validation, leaving training 9,619
  (2,140 ChEMBL, 7,479 screen), calibration 2,271, validation 1,579; highest T_C-to-training
  Tanimoto 0.8471, T_P-to-training 0.8491.

## 3. Arms and sizes

* **Arms.** `pooled` (all training rows), `chembl` (ChEMBL-origin training rows only) and
  `screen` (Veith-origin training rows only). Each arm's calibration and validation rows are the
  fixed calibration and validation rows of its own source (pooled: all; chembl: ChEMBL rows;
  screen: screen rows), so a source arm is calibrated and thresholded on its own source, as the
  committed ChEMBL-only model was. They are fixed across sizes.
* **Sizes.** Fractions of the pooled training fold (9,619): 6.25, 12.5, 18.75, 25, 50 and 100
  percent (601, 1,202, 1,804, 2,405, 4,810, 9,619). An arm whose pool is smaller than the
  target (97 percent of the pool or less is the cut) is run once on its full pool and labelled
  `full` (chembl: 2,140; screen: 7,479). The grid is therefore: pooled 6.25, 12.5, 18.75, 25, 50
  percent and full; chembl 6.25, 12.5, 18.75 percent and full; screen 6.25, 12.5, 18.75, 25, 50
  percent and full. The matched-size comparison is on the shared sizes 601, 1,202 and 1,804, and
  between the ChEMBL full pool (2,140) and the screen arm's nearest size (2,405).
* **Subsampling.** By scaffold group (the committed `groups_for` groups), so no group is split.
  For each subsample seed the groups of the arm's pool are put in a seeded random order and the
  prefix whose cumulative size is closest to the target is taken, so subsamples are **nested**
  (a smaller sample is a prefix of a larger one for the same seed). **Three subsample seeds
  (20261123, 20261124, 20261125)** per size; a `full` pool is one fit.
* **Fits.** Pooled 5 sizes x 3 + 1, chembl 3 x 3 + 1, screen 5 x 3 + 1 = **42 main fits**.
  Each fit refits the whole stage-4 family set (descriptor, random forest, XGBoost, RBF SVM,
  graph depths 3 and 5, ensemble) with the committed selection, calibrator and threshold rules,
  seed 20261123 throughout; the test folds are scored once after the winner, calibrator and
  threshold are frozen.

## 4. Metrics per fit and per fold

Emitted count, emitted (accepted) precision, drug-clustered precision lower bound (the committed
bootstrap, 300 resamples), lower bound of the paired AP gain over the descriptor baseline, the gate
verdict (`ablation_p1.gate`, unchanged), the selected family and graph depth, the gate verdict
without the graph model, and the training size. The curve for each arm is the mean over the
subsample seeds of the first fit's lower bound at that size, with min and max.

## 5. Graph-dependent verdicts

A verdict (a fit on a fold) is graph-dependent if the selected family is the graph model or the
verdict would change if the graph model were replaced by the best non-graph family. A fit with a
graph-dependent verdict on either fold is repeated three times (four fits in all). The verdict
stands only if all four agree; otherwise it is **graph-unstable and counts as not passing**. The
curve values use the first fit; the repeats decide only the verdict.

## 6. Pre-stated labels (fixed; not to be changed after a number is read)

**Q1 label**, computed from the ChEMBL-only arm's seed-mean lower bound on T_C at its sizes
(601, 1,202, 1,804, 2,140) and the matched screen-only arm:

> **"Volume explains it"** if and only if all four hold:
> (a) the ChEMBL-only seed-mean lower bound at its largest size exceeds that at its smallest size
> by at least 0.05;
> (b) no step between successive ChEMBL-only sizes falls by more than 0.02;
> (c) the ChEMBL-only seed-mean lower bound at its largest size is at least 0.60 ("toward 0.65");
> (d) at the screen-only size nearest the ChEMBL-only largest size, the screen-only seed-mean
> lower bound exceeds the ChEMBL-only one by less than 0.05 (the screen alone does not account
> for the gain at equal volume).
>
> Anything else is reported as **"not explained by volume"**. No third label is used. Which
> conditions failed is reported alongside.

The same rules applied to T_P give a secondary label, reported as such. The pooled arm and the
larger screen sizes are reported descriptively and do not enter the label. Interpretation noted in
advance: condition (d) reads "the matched-size screen-only arm does not explain the gain by itself"
as "the screen data alone, at the same number of structures, does not do materially better than
ChEMBL data", which would indicate a source effect and not a volume effect.

**Q2 label** (split-dependence sub-study, section 7): with `p25`, `p50` and `p100` the numbers of the
five split-only splits that pass (a graph-unstable verdict counts as not passing), the label is
**"split-dependence shrinks with volume"** if and only if `p100 >= p50 >= p25` and
`p100 - p25 >= 2`; anything else is **"not shown to shrink with volume"**. `p100` is taken from E1
(committed split plus split-only seeds 20261124 to 20261127: 3 of 5).

## 7. Split-dependence sub-study (Q2)

The pooled arm at 25 and 50 percent of each split's training fold, on each of the five split-only
splits of E1 (split seed varies, all other seeds fixed at 20261123), one subsample seed
(20261123), by scaffold group, scored on that split's own test fold. 10 fits, with the same
repeat rule. No T_C fold, no extra leakage drop (these are E1's splits).

## 8. Order, time estimate, hard stop

Order: main-grid first fits, main-grid repeats, sub-study first fits, sub-study repeats, so that
if time runs out the sub-study is the part left pending. Three fits run in parallel at most;
thread settings are unchanged.

**Timing-only dry run (no result read or recorded; throwaway subsample seed 99; excluded from
every table):** with three fits in parallel, 1,804 structures took 335 s, 2,402 took 349 s and
4,809 took 518 s. The E1 full-size fits took about 1,450 s.

**Estimate.** First fits: pooled about 6,500 s serial, chembl about 3,100 s, screen about 6,200 s,
sub-study about 4,400 s, 20,000 s in all, about 1.9 h with three in parallel. Repeats add three
fits for each graph-dependent verdict; if about 60 percent of fits are graph-dependent (E1 had 5
of 9) they add about 3.5 h. **Estimate 5.4 h, plausible range 4.5 to 6.5 h.** This is close to the
limit, and the 6 h hard stop is real.

**Hard stop at 6 h wall clock from the start of the run.** No fit is started after 5 h 35 min;
at 6 h any fit still running is killed. Every fit not finished is reported as pending and any
verdict that lacks its repeats is reported pending. The grid is not reduced, and no label is
computed from incomplete data except as "pending". A machine stall counts as elapsed time.

## 9. Outputs

`results/p1_expansion_e2_cyp2d6_runs.csv` (every fit, both folds), `results/p1_expansion_e2_cyp2d6_summary.json`
(universe counts, the Q1 labels with the failed conditions, the Q2 counts and label) and
`results/p1_expansion_e2_cyp2d6_figure_data.csv` (training size on x, lower bound on y, one line
per arm and fold, with min and max). The data files, joblib caches and per-fit JSON stay local.

## 10. Amendment 1 (written 6 December 2026, after the E2 results were committed and before any late fit)

**Why.** Four split-dependence fits did not run (section 8): the first fit for split seed 20261127 at 50 percent of
training, and the three graph repeats for split seed 20261124 at 50 percent. A machine stall of about two hours counted
as elapsed time, so the 6-hour hard stop and the 5 h 35 min no-new-fits cutoff were reached first. The Q2 label was
therefore reported as pending, as section 8 requires.

**What is done.** These fits are run late, as a recorded deviation, with the existing runner and the unchanged fit
code, seeds, arms, folds and graph-dependence rule. If the first fit for split seed 20261127 at 50 percent is
graph-dependent, its three repeats are run too, as section 5 requires. Nothing else changes: no other fit is run or
repeated, the gate, thresholds, leakage rule, labels (section 6) and the Q2 rule are unchanged, and the Q1 labels are not
recomputed from any new data (the late fits belong to the sub-study only).

**Outputs.** New files only, with the suffix `_late`: `results/p1_expansion_e2_cyp2d6_runs_late.csv`,
`results/p1_expansion_e2_cyp2d6_summary_late.json`, `results/p1_expansion_e2_cyp2d6_figure_data_late.csv`. The earlier
E2 files are not overwritten. The Q2 label is recomputed by the rule in section 6 and reported without a replacement
label if the rule cannot be satisfied.

**Hashes.** Design: `076f3b22e1e1a5426d7ba19964c7fa23964bffbffe47d7596ff23f509c50ead0` (sections 1 to 9, before this
amendment). Protocol: `0350cb4582ba9aee8de16f0cd8800c49532cfbfdaeb78714213abdf0b9779a39`.
