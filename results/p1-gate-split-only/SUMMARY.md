# P1 admission gate across five scaffold-split seeds, split seed only

Robustness analysis, a variant of `results/p1-gate-multiseed/` (unchanged). It changes no gate, threshold, model or committed admission decision.

Here only the scaffold split uses the run's seed. The model random states, the calibrators and the bootstrap draws stay at the committed 20261123. In `results/p1-gate-multiseed/` one seed drove all of them.

Command (per isoform; scratch outputs outside the repo):

```
python scripts/p1_gate_split_only.py --endpoint cyp3a4 --seeds 20261123 --check --out <scratch>
python scripts/p1_gate_split_only.py --endpoint cyp3a4 --seeds 20261124 20261125 20261126 20261127 --out <scratch>
python scripts/p1_gate_split_only.py --endpoint cyp2d6 --seeds 20261123 --check --out <scratch>
python scripts/p1_gate_split_only.py --endpoint cyp2d6 --seeds 20261124 20261125 20261126 20261127 --out <scratch>
```

Split seeds, fixed in advance: 20261123 (the committed run, a reproduction check), 20261124, 20261125, 20261126, 20261127. None dropped.

Data and code: the same as `results/p1-gate-multiseed/SUMMARY.md`. The script imports the gate and the committed-run reader from `scripts/p1_gate_multiseed.py`, switches `evaluate.SEED` to the run's seed for the single call to `evaluate.partition` (the only place the split reads it), and restores 20261123 before `train.fit_setting`. Gate: a validation threshold exists, at least 15 in-domain emissions, precision at least 0.75, bootstrap precision lower bound at least 0.65 (300 draws), and the lower bound of the paired AP gain over the descriptor model above 0. All five were evaluated on every run.

Reproduction check (seed 20261123): both isoforms reproduce the committed numbers to full precision (CYP3A4 random forest, 262 emitted, precision 0.8855, lower 0.8159; CYP2D6 XGBoost, 71 emitted, precision 0.7606, lower 0.5820). The test folds are the same as in the multi-seed run, since the split is the same.

## CYP3A4

| seed | family | test n (in domain) | emitted | precision | precision lower | AP gain lower | gate | failed | AUROC | AUPRC | ECE |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 20261123 (committed) | random_forest | 1286 (1146) | 262 | 0.885 | 0.816 | 0.129 | pass | — | 0.845 | 0.811 | 0.050 |
| 20261124 | random_forest | 1072 (935) | 261 | 0.759 | 0.696 | 0.165 | pass | — | 0.802 | 0.734 | 0.073 |
| 20261125 | random_forest | 1490 (1361) | 481 | 0.790 | 0.739 | 0.092 | pass | — | 0.799 | 0.769 | 0.052 |
| 20261126 | xgboost | 1414 (1267) | 306 | 0.752 | 0.698 | 0.070 | pass | — | 0.775 | 0.710 | 0.045 |
| 20261127 | random_forest | 1279 (1126) | 294 | 0.813 | 0.717 | 0.132 | pass | — | 0.813 | 0.765 | 0.044 |
| mean | | | | 0.800 (n=5) | 0.733 (n=5) | | 5 of 5 pass | | | | |
| range | | | | 0.752 to 0.885 | 0.696 to 0.816 | | | | | | |

## CYP2D6

| seed | family | test n (in domain) | emitted | precision | precision lower | AP gain lower | gate | failed | AUROC | AUPRC | ECE |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 20261123 (committed) | xgboost | 790 (628) | 71 | 0.761 | 0.582 | 0.077 | fail | precision_lower_ge_0.65 | 0.777 | 0.603 | 0.041 |
| 20261124 | xgboost | 844 (697) | 44 | 0.750 | 0.460 | 0.113 | fail | precision_lower_ge_0.65 | 0.809 | 0.614 | 0.039 |
| 20261125 | random_forest | 923 (792) | 185 | 0.827 | 0.744 | 0.114 | pass | — | 0.885 | 0.761 | 0.048 |
| 20261126 | random_forest | 785 (641) | 27 | 0.815 | 0.598 | 0.095 | fail | precision_lower_ge_0.65 | 0.861 | 0.653 | 0.096 |
| 20261127 | random_forest | 868 (700) | 169 | 0.787 | 0.702 | 0.124 | pass | — | 0.863 | 0.767 | 0.061 |
| mean | | | | 0.788 (n=5) | 0.617 (n=5) | | 2 of 5 pass | | | | |
| range | | | | 0.750 to 0.827 | 0.460 to 0.744 | | | | | | |

## Result

* CYP3A4: the gate passes on 5 of 5 split seeds. Precision 0.752 to 0.885; lower bound 0.696 to 0.816 (0.65 threshold).
* CYP2D6: the gate passes on 2 of 5 split seeds (20261125 and 20261127). It fails on the precision lower bound at 20261123, 20261124 and 20261126.
* Against `results/p1-gate-multiseed/`: CYP2D6 outcomes agree on four seeds and differ on 20261127 (fail there, pass here). CYP3A4 outcomes agree on all five.
