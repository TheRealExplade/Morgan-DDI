# Drug groups over five splits and three seeds (Job A)

Research prototype, not for clinical use. Design: `docs/protocols/drug_groups_multisplit.md` (SHA-256 `8b661719a93faba14870c01bc716912f72664b68703dbcb051387e06bf332840`), committed before the first run. The committed code and release gate are unchanged; seeds are injected from outside (protocol section 3). Every table is generated from `results/drug_groups_multisplit_*`. The committed split is one of the five, and its cell with the committed seeds equals the committed result (test `test_committed_cell_equals_the_committed_result`).

## Per class (primary analysis: five splits, committed model seed)

| Class | Label | Passes (of 5) | Committed split | All 15 runs passing | Seed-unstable splits | Precision, mean (min to max) | Test prevalence, mean | Smallest precision minus prevalence | Smallest AP minus prevalence | Emitted, min to max |
|---|---|---|---|---|---|---|---|---|---|---|
| SERT (reported separately) | passes on all five splits | 5 | pass | 15 of 15 | none | 0.910 (0.875 to 0.931) | 0.877 | 0.008 | 0.074 | 150 to 224 |
| MAOA | split-dependent (2 of 5 pass) | 2 | fail | 7 of 15 | 20261123 | 0.801 (0.727 to 0.842) | 0.204 | 0.522 | 0.400 | 0 to 66 |
| MAOB | split-dependent (3 of 5 pass) | 3 | pass | 11 of 15 | 20261124 | 0.788 (0.702 to 0.857) | 0.562 | 0.164 | 0.240 | 378 to 453 |
| COX1 | fails on all five splits | 0 | fail | 0 of 15 | none | n/a | 0.269 |  | 0.380 | 0 to 0 |
| COX2 | split-dependent (3 of 5 pass) | 3 | pass | 9 of 15 | none | 0.802 (0.695 to 0.920) | 0.585 | 0.122 | 0.180 | 50 to 305 |
| HERG | passes on all five splits | 5 | pass | 15 of 15 | none | 0.889 (0.766 to 1.000) | 0.175 | 0.595 | 0.549 | 27 to 65 |

Split-dependent classes (passes on some splits, not on all five): MAOA, MAOB, COX2. Passes on all five splits: SERT, HERG. Fails on all five: COX1. A class that passes on the committed split but not on every split is called split-dependent, never a pass.

## Per class and split (committed model seed; the verdict column uses all three model seeds)

| Class | Split seed | Gate | Split verdict (3 seeds) | Passes over 3 seeds | Family | Emitted | Precision | Precision lower | Test prevalence | In-domain AP | AP minus prevalence |
|---|---|---|---|---|---|---|---|---|---|---|---|
| SERT | 20261123 (committed) | pass | pass | 3 of 3 | random_forest | 209 | 0.919 | 0.850 | 0.902 | 0.980 | 0.074 |
| SERT | 20261124 | pass | pass | 3 of 3 | random_forest | 224 | 0.911 | 0.817 | 0.877 | 0.977 | 0.075 |
| SERT | 20261125 | pass | pass | 3 of 3 | rbf_svm | 174 | 0.931 | 0.868 | 0.899 | 0.989 | 0.076 |
| SERT | 20261126 | pass | pass | 3 of 3 | morgan_logistic | 224 | 0.875 | 0.768 | 0.843 | 0.962 | 0.114 |
| SERT | 20261127 | pass | pass | 3 of 3 | random_forest | 150 | 0.913 | 0.824 | 0.862 | 0.975 | 0.105 |
| MAOA | 20261123 (committed) | fail | seed-unstable | 1 of 3 | random_forest | 0 |  | 0.559 | 0.172 | 0.722 | 0.561 |
| MAOA | 20261124 | fail | fail | 0 of 3 | random_forest | 0 |  | 0.441 | 0.258 | 0.657 | 0.407 |
| MAOA | 20261125 | fail | fail | 0 of 3 | rbf_svm | 66 | 0.727 | 0.434 | 0.219 | 0.733 | 0.528 |
| MAOA | 20261126 | pass | pass | 3 of 3 | rbf_svm | 38 | 0.842 | 0.651 | 0.181 | 0.671 | 0.489 |
| MAOA | 20261127 | pass | pass | 3 of 3 | rbf_svm | 24 | 0.833 | 0.639 | 0.188 | 0.587 | 0.400 |
| MAOB | 20261123 (committed) | pass | pass | 3 of 3 | rbf_svm | 378 | 0.823 | 0.695 | 0.553 | 0.890 | 0.338 |
| MAOB | 20261124 | fail | seed-unstable | 2 of 3 | combined | 378 | 0.767 | 0.687 | 0.552 | 0.806 | 0.246 |
| MAOB | 20261125 | fail | fail | 0 of 3 | random_forest | 453 | 0.702 | 0.603 | 0.534 | 0.838 | 0.300 |
| MAOB | 20261126 | pass | pass | 3 of 3 | random_forest | 395 | 0.790 | 0.670 | 0.559 | 0.835 | 0.269 |
| MAOB | 20261127 | pass | pass | 3 of 3 | linear_svm | 391 | 0.857 | 0.793 | 0.612 | 0.864 | 0.240 |
| COX1 | 20261123 (committed) | fail | fail | 0 of 3 | rbf_svm | 0 |  | 0.500 | 0.252 | 0.620 | 0.423 |
| COX1 | 20261124 | fail | fail | 0 of 3 | random_forest | 0 |  | 0.654 | 0.328 | 0.747 | 0.416 |
| COX1 | 20261125 | fail | fail | 0 of 3 | rbf_svm | 0 |  | 0.394 | 0.228 | 0.593 | 0.389 |
| COX1 | 20261126 | fail | fail | 0 of 3 | rbf_svm | 0 |  | 1.000 | 0.350 | 0.692 | 0.380 |
| COX1 | 20261127 | fail | fail | 0 of 3 | random_forest | 0 |  | 0.257 | 0.186 | 0.602 | 0.427 |
| COX2 | 20261123 (committed) | pass | pass | 3 of 3 | morgan_logistic | 50 | 0.920 | 0.829 | 0.623 | 0.849 | 0.231 |
| COX2 | 20261124 | fail | fail | 0 of 3 | rbf_svm | 146 | 0.767 | 0.650 | 0.525 | 0.718 | 0.186 |
| COX2 | 20261125 | fail | fail | 0 of 3 | rbf_svm | 305 | 0.695 | 0.560 | 0.581 | 0.753 | 0.180 |
| COX2 | 20261126 | pass | pass | 3 of 3 | rbf_svm | 217 | 0.857 | 0.783 | 0.629 | 0.880 | 0.249 |
| COX2 | 20261127 | pass | pass | 3 of 3 | rbf_svm | 201 | 0.771 | 0.679 | 0.566 | 0.779 | 0.212 |
| HERG | 20261123 (committed) | pass | pass | 3 of 3 | rbf_svm | 61 | 0.885 | 0.787 | 0.179 | 0.798 | 0.601 |
| HERG | 20261124 | pass | pass | 3 of 3 | random_forest | 65 | 0.831 | 0.692 | 0.189 | 0.743 | 0.549 |
| HERG | 20261125 | pass | pass | 3 of 3 | rbf_svm | 27 | 0.963 | 0.880 | 0.167 | 0.763 | 0.587 |
| HERG | 20261126 | pass | pass | 3 of 3 | random_forest | 38 | 1.000 | 1.000 | 0.173 | 0.878 | 0.711 |
| HERG | 20261127 | pass | pass | 3 of 3 | random_forest | 64 | 0.766 | 0.633 | 0.170 | 0.740 | 0.570 |

## SERT prevalence audit

SERT's test fold is 0.843 to 0.902 positive across the five splits, so an always-positive rule has that precision and that AP. SERT passes the gate on every split, but its precision exceeds the prevalence by only 0.008 to 0.043, and its precision lower bound is above the in-domain prevalence in 0 of 5 splits. The protocol mentioned a 'stated margin' without defining one; none was defined, so no SERT pass is called a gain here. SERT stays on its own row and out of the five-class headline, as decided on 2026-12-02.

For every other class the table above gives the prevalence beside the precision and the AP, per split.

## What this shows

* HERG passes on all five splits and all 15 runs, with a precision far above its prevalence. SERT passes on all five and all 15 runs, but its precision is only 0.008 to 0.043 above the prevalence and its AP is 0.074 to 0.114 above it (audit above): the precision gain over an always-positive rule is small.
* MAOA, MAOB and COX2 are **split-dependent**. MAOA fails on the committed split and passes on two others; MAOB and COX2 pass on the committed split and fail on two others each. Model seed alone also changes verdicts for MAOA (committed split) and MAOB (one split): those splits are seed-unstable and count as not passing.
* COX1 fails on every split and every seed, and in the five committed-seed runs it emits no structure at all.
* The committed result is therefore one draw from a spread. The single-split release gate shows MAOA as a failure although MAOA passes on two other splits, and shows MAOB and COX2 as passes although each fails on two others.

## Not done and limits

* No new classes, no change to the gate, no XGBoost arm, no person review.
* One snapshot (data manifest `1b59bbff3c30eacd2277586d36094358fecfe372fcfc9b55b480aa6502039f2c`); fitted models were not saved.
* Five splits and three model seeds are a small sample; the spread (min, max, sd) is descriptive and has no interval.
* The split seed and the model seed are the only things varied; the group definition and fold targets are as committed.
