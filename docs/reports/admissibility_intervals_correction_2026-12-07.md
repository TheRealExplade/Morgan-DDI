# Correction (2026-12-07) to the Job B admissibility-interval report

Research prototype, not for clinical use. Design: `docs/protocols/admissibility_correction.md` (SHA-256 `853ef87ac79ea74f9202ba5f049eebbbd4525b550f318e6e9dee713afcf907c2`), committed before the new result files were generated. The Job B files (`docs/reports/admissibility_intervals.md`, `results/admissibility_intervals_*`) are **not rewritten**; this report sits beside them. Every table below is generated from `results/admissibility_correction_*` and the Job B result files. No fit was run.

## a. The committed CYP2D6 ChEMBL-only model, condition by condition

Model `p1-chembl-v37-api-r2-cyp2d6` (family xgboost, target CHEMBL289), the scaffold gate from its stored evaluation.

| Condition | Value | Threshold | Result |
|---|---|---|---|
| threshold found | True | yes | pass |
| emitted | 71 | >= 15 | pass |
| accepted precision | 0.7606 | >= 0.75 | pass |
| precision lower bound, naive | 0.6613 | >= 0.65 | pass |
| precision lower bound, Wilson | 0.6496 | >= 0.65 | FAIL |
| precision lower bound, clustered | 0.5820 | >= 0.65 | FAIL |
| AP-gain lower bound (clustered) | 0.0770 | > 0 | pass |

The model meets every condition except the clustered precision bound (0.582, below 0.65). The naive bound (0.661) is at or above 0.65, so **under the naive interval this model would pass the gate**. The Wilson bound (0.6496) is just under 0.65, so Wilson and the clustered interval both reject it. The paper and the PES report describe this model (71 emitted, precision 0.761, clustered 0.582, naive 0.661) correctly against the stored file; their numbers are not wrong. The directory `p1-chembl-v37-api-r2-cyp2d6-svm` carries the identical result, so the two tracked directories are one model result.

## b. Is it one of the 5 near misses in the Job B fits file?

No. It is **not in `results/admissibility_intervals_fits.csv` at all** (match on emitted count and precision: none). The CYP2D6 fit that Job B called 'committed' is the pooled committed-split fit (258 emitted, precision 0.767, clustered 0.709), which passes under all three intervals. The 5 near misses are five pooled CYP2D6 split-only fits; each does fail another condition:

| Cell | Rep | Emitted | Precision | Also fails |
|---|---|---|---|---|
| CYP2D6 split:20261124 | 1 | 300 | 0.7233 | precision < 0.75 |
| CYP2D6 split:20261127 | 0 | 388 | 0.7139 | precision < 0.75 |
| CYP2D6 split:20261127 | 1 | 388 | 0.7139 | precision < 0.75 |
| CYP2D6 split:20261127 | 2 | 388 | 0.7139 | precision < 0.75 |
| CYP2D6 split:20261127 | 3 | 388 | 0.7139 | precision < 0.75 |

## c. Which statement was wrong

The Job B conclusion was wrong **in scope**. Its protocol excluded the CYP2D6 ChEMBL-only model, but the exclusion was not repeated in the report's own 'Not done and limits', and its headline ('zero models would have been wrongly admitted by the naive interval') was written as if every committed P1 model had been checked. The numbers inside Job B are right for the fits it covered. The paper and PES numbers match the stored evaluation file and are not wrong.

## d. Corrected counts

Across the git-tracked ChEMBL-only models and the pooled fits of Job B:

| Question | Job B reported | Corrected |
|---|---|---|
| Models wrongly admitted by the naive interval | 0 | 2 directories, 1 distinct result (p1-chembl-v37-api-r2-cyp2d6, p1-chembl-v37-api-r2-cyp2d6-svm) |
| Models wrongly admitted by Wilson | 0 | 0 (none) |
| Pooled fits where naive passes and clustered does not | 0 | 0 (unchanged) |
| Pooled enzymes admitted by naive but not clustered | 0 | 0 (unchanged) |

Where the verdict differs: only for the CYP2D6 ChEMBL-only model, between the naive interval (pass) and the other two (fail). Its stored `eligible_for_rule_hypotheses` is false, which agrees with the clustered interval.

## All tracked ChEMBL-only models

| Model | Tracked | Family | Emitted | Precision | Naive | Wilson | Clustered | AP-gain lower | Pass naive / Wilson / clustered | Stored eligible |
|---|---|---|---|---|---|---|---|---|---|---|
| p1-chembl-cyp2d6-v1 | False | random_forest | 102 | 0.6667 | 0.5752 | 0.5706 | 0.5586 | 0.0156 | False / False / False | False |
| p1-chembl-cyp3a4-v1 | True | random_forest | 262 | 0.8855 | 0.8469 | 0.8412 | 0.8159 | 0.1289 | True / True / True | True |
| p1-chembl-v37-api-cyp2d6 | False | random_forest | 102 | 0.6667 | 0.5752 | 0.5706 | 0.5586 | 0.0156 | False / False / False | False |
| p1-chembl-v37-api-cyp3a4 | False | xgboost | 189 | 0.7937 | 0.7360 | 0.7304 | 0.7444 | 0.1398 | True / True / True | True |
| p1-chembl-v37-api-r2-cyp2d6 | True | xgboost | 71 | 0.7606 | 0.6613 | 0.6496 | 0.5820 | 0.0770 | True / False / False | False |
| p1-chembl-v37-api-r2-cyp2d6-svm | True | xgboost | 71 | 0.7606 | 0.6613 | 0.6496 | 0.5820 | 0.0770 | True / False / False | False |
| p1-chembl-v37-api-r2-cyp3a4 | True | random_forest | 262 | 0.8855 | 0.8469 | 0.8412 | 0.8159 | 0.1289 | True / True / True | True |
| p1-chembl-v37-api-r2-cyp3a4-svm | True | rbf_svm | 293 | 0.8532 | 0.8127 | 0.8082 | 0.7890 | 0.1264 | True / True / True | True |

Untracked local directories are shown for information and are excluded from the counts above.

## Not done

* No fit. The AP-gain condition is left as stored. The paper and the PES report are not edited.
* The Job B report's own text is not changed; read it together with this correction.
* Whether a model is split-dependent or screen-driven is not assessed here (the ChEMBL-only models are not pooled).
