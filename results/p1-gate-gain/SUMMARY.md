# Point AP gain of the P1 gate across five seeds

Adds the point AP gain to `results/p1-gate-multiseed/` and `results/p1-gate-split-only/`, which are unchanged. It changes no gate, threshold, seed or committed model.

Command (scratch output outside the repo; both variants, both isoforms, seeds 20261123 to 20261127, 20 runs):

```
python scripts/p1_gate_gain.py --out <scratch>
```

Definitions. In-domain AUPRC is the area under the precision-recall curve on the scaffold test fold, restricted to molecules whose nearest training neighbour has Tanimoto similarity of at least 0.3. Descriptor AUPRC is the descriptor-only baseline on the same molecules; model AUPRC is the selected family. AP gain is model minus descriptor. The 95% interval is the one the gate's AP-gain condition uses: the 2.5th and 97.5th percentiles of the paired difference over 300 clustered bootstrap resamples of whole chemical groups (`evaluate.intervals`). The gate requires its lower bound to be above 0.

Determinism check: for all 20 runs, emitted count, accepted precision, precision lower bound, AP-gain lower bound and the gate decision equal the committed `per_seed.csv` of the variant (precision and bounds compared at the 4 decimals the CSVs store).

Files: `multiseed.csv`, `split_only.csv` (one row per isoform and seed).

## Results

### multi-seed (one seed for the split, models, calibrators and bootstrap)

| isoform | seed | family | descriptor AUPRC | model AUPRC | AP gain | 95% interval | gate |
|---|---|---|---|---|---|---|---|
| CYP3A4 | 20261123 (committed) | random_forest | 0.607 | 0.827 | 0.220 | [0.129, 0.296] | pass |
| CYP3A4 | 20261124 | random_forest | 0.528 | 0.760 | 0.232 | [0.153, 0.304] | pass |
| CYP3A4 | 20261125 | random_forest | 0.581 | 0.782 | 0.201 | [0.114, 0.275] | pass |
| CYP3A4 | 20261126 | random_forest | 0.595 | 0.721 | 0.126 | [0.053, 0.225] | pass |
| CYP3A4 | 20261127 | random_forest | 0.573 | 0.779 | 0.206 | [0.129, 0.286] | pass |
| CYP2D6 | 20261123 (committed) | xgboost | 0.466 | 0.639 | 0.173 | [0.077, 0.266] | fail |
| CYP2D6 | 20261124 | xgboost | 0.409 | 0.635 | 0.226 | [0.087, 0.318] | fail |
| CYP2D6 | 20261125 | random_forest | 0.569 | 0.773 | 0.204 | [0.098, 0.316] | pass |
| CYP2D6 | 20261126 | xgboost | 0.479 | 0.631 | 0.152 | [0.036, 0.282] | fail |
| CYP2D6 | 20261127 | xgboost | 0.564 | 0.763 | 0.198 | [0.096, 0.318] | fail |

### split-only (the seed varies the split only)

| isoform | seed | family | descriptor AUPRC | model AUPRC | AP gain | 95% interval | gate |
|---|---|---|---|---|---|---|---|
| CYP3A4 | 20261123 (committed) | random_forest | 0.607 | 0.827 | 0.220 | [0.129, 0.296] | pass |
| CYP3A4 | 20261124 | random_forest | 0.528 | 0.768 | 0.240 | [0.165, 0.302] | pass |
| CYP3A4 | 20261125 | random_forest | 0.581 | 0.783 | 0.202 | [0.092, 0.298] | pass |
| CYP3A4 | 20261126 | xgboost | 0.595 | 0.732 | 0.137 | [0.070, 0.208] | pass |
| CYP3A4 | 20261127 | random_forest | 0.573 | 0.784 | 0.211 | [0.132, 0.294] | pass |
| CYP2D6 | 20261123 (committed) | xgboost | 0.466 | 0.639 | 0.173 | [0.077, 0.266] | fail |
| CYP2D6 | 20261124 | xgboost | 0.409 | 0.644 | 0.235 | [0.113, 0.324] | fail |
| CYP2D6 | 20261125 | random_forest | 0.569 | 0.778 | 0.209 | [0.114, 0.311] | pass |
| CYP2D6 | 20261126 | random_forest | 0.479 | 0.692 | 0.213 | [0.095, 0.351] | fail |
| CYP2D6 | 20261127 | random_forest | 0.564 | 0.791 | 0.227 | [0.124, 0.344] | pass |

## Range

* CYP3A4: point AP gain 0.126 to 0.240; lower bound 0.053 to 0.165 across the 10 runs; the lower bound is above 0 on 10 of 10.
* CYP2D6: point AP gain 0.152 to 0.235; lower bound 0.036 to 0.124 across the 10 runs; the lower bound is above 0 on 10 of 10.
