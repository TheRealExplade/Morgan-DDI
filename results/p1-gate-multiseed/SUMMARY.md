# P1 admission gate across five scaffold-split seeds

Robustness analysis. It changes no gate, threshold, model or committed admission decision.

Command (per isoform; scratch outputs outside the repo):

```
python scripts/p1_gate_multiseed.py --endpoint cyp3a4 --seeds 20261123 --check --out <scratch>
python scripts/p1_gate_multiseed.py --endpoint cyp3a4 --seeds 20261124 20261125 20261126 20261127 --out <scratch>
python scripts/p1_gate_multiseed.py --endpoint cyp2d6 --seeds 20261123 --check --out <scratch>
python scripts/p1_gate_multiseed.py --endpoint cyp2d6 --seeds 20261124 20261125 20261126 20261127 --out <scratch>
```

Seeds, fixed in advance: 20261123 (the committed run, a reproduction check), 20261124, 20261125, 20261126, 20261127. None dropped.

Data and code: `data/raw/chembl/cyp3a4_v37_api_r2_activities_raw.csv` and `cyp2d6_v37_api_r2_activities_raw.csv` (input SHA-256 equals the committed `metadata.json`). Reused unchanged: `ddi.property_ml.train.dataset`, `evaluate.groups_for`, `evaluate.partition`, `train.fit_setting` (default family grid: descriptor, random forest, XGBoost; selection, calibration, validation threshold, test scoring and the clustered bootstrap, 300 draws). The seed is `evaluate.SEED`, which the committed run uses for the split, the model random states, the calibrators and the bootstrap draws; it is set once per run. The gate is the one in `train()`: a validation threshold exists, at least 15 in-domain emissions, precision at least 0.75, bootstrap precision lower bound at least 0.65, and the paired AP gain over the descriptor model has a lower bound above 0.

Reproduction check (seed 20261123): both isoforms reproduce the committed numbers to full precision (CYP3A4 random forest, 262 emitted, precision 0.8855, lower 0.8159; CYP2D6 XGBoost, 71 emitted, precision 0.7606, lower 0.5820).

Test set is the scaffold-split test fold. Precision is the share of emitted in-domain predictions that are positive. AUROC, AUPRC and ECE are on the whole test fold; the in-domain values are in `per_seed.csv`.

## CYP3A4

| seed | family | test n (in domain) | emitted | precision | precision lower | AP gain lower | gate | failed | AUROC | AUPRC | ECE |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 20261123 (committed) | random_forest | 1286 (1146) | 262 | 0.885 | 0.816 | 0.129 | pass | — | 0.845 | 0.811 | 0.050 |
| 20261124 | random_forest | 1072 (935) | 227 | 0.762 | 0.694 | 0.153 | pass | — | 0.806 | 0.731 | 0.074 |
| 20261125 | random_forest | 1490 (1361) | 508 | 0.752 | 0.688 | 0.114 | pass | — | 0.797 | 0.769 | 0.049 |
| 20261126 | random_forest | 1414 (1267) | 361 | 0.756 | 0.703 | 0.053 | pass | — | 0.780 | 0.700 | 0.054 |
| 20261127 | random_forest | 1279 (1126) | 296 | 0.794 | 0.699 | 0.129 | pass | — | 0.817 | 0.760 | 0.048 |
| mean | | | | 0.790 (n=5) | 0.720 (n=5) | | 5 of 5 pass | | | | |
| range | | | | 0.752 to 0.885 | 0.688 to 0.816 | | | | | | |

## CYP2D6

| seed | family | test n (in domain) | emitted | precision | precision lower | AP gain lower | gate | failed | AUROC | AUPRC | ECE |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 20261123 (committed) | xgboost | 790 (628) | 71 | 0.761 | 0.582 | 0.077 | fail | precision_lower_ge_0.65 | 0.777 | 0.603 | 0.041 |
| 20261124 | xgboost | 844 (697) | 48 | 0.771 | 0.414 | 0.088 | fail | precision_lower_ge_0.65 | 0.797 | 0.603 | 0.038 |
| 20261125 | random_forest | 923 (792) | 190 | 0.832 | 0.759 | 0.098 | pass | — | 0.886 | 0.758 | 0.058 |
| 20261126 | xgboost | 785 (641) | 0 | — | 0.460 | 0.036 | fail | threshold_found, emitted_ge_15, precision_ge_0.75, precision_lower_ge_0.65 | 0.828 | 0.582 | 0.091 |
| 20261127 | xgboost | 868 (700) | 177 | 0.734 | 0.629 | 0.096 | fail | precision_ge_0.75, precision_lower_ge_0.65 | 0.851 | 0.737 | 0.046 |
| mean | | | | 0.774 (n=4) | 0.596 (n=4) | | 1 of 5 pass | | | | |
| range | | | | 0.734 to 0.832 | 0.414 to 0.759 | | | | | | |

Seed 20261126, CYP2D6: no validation threshold met the precision and support requirement, so nothing was emitted and precision is undefined. Its precision lower bound is computed at the diagnostic threshold the pipeline falls back to, so it is excluded from the CYP2D6 mean of lower bounds. Test folds differ in size between seeds (785 to 923 for CYP2D6, 1,072 to 1,490 for CYP3A4) because whole chemical groups are assigned to folds.

## Result

* CYP3A4: the gate passes on 5 of 5 seeds. Precision 0.752 to 0.885; lower bound 0.688 to 0.816 (0.65 threshold).
* CYP2D6: the gate passes on 1 of 5 seeds (20261125). It fails on 4 of 5: on the precision lower bound at 20261123, 20261124 and 20261127 (also precision below 0.75 at 20261127), and with no emission threshold at 20261126.
* The CYP2D6 decision is therefore split-sensitive. The committed not-admitted outcome is the result on 4 of 5 splits, and admission on one split is within the range these splits give.
