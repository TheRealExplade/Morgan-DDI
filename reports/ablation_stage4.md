# A-series ablation, stage 4: P1-v2 (ChEMBL + public Veith CYP3A4 screen) and the A9, A7, A10 re-run

Protocol: DECISIONS.md, "Stage 4 PROTOCOL", written before any P1-v2 number existed. Generated from results/ablation_stage4_*.csv, the committed stage-2/3 CSVs (v1) and the P1-v2 audit files. v1 is the committed P1; v2 is reported beside it, never combined with it. Overlapping intervals are reported as overlapping, not as wins.

**The rules cover a small fraction of pairs: 9,198 of 39,903 characterised pairs (23.1%) receive a risk finding from the active rules; 283 of 1,510 universe drugs are characterised. Coverage and precision are reported separately and never combined.**

The v1 columns come from the committed CSVs. The v2 driver was first run on v1 and reproduced all 7 committed stage-2/3 tables (largest absolute difference 0.0e+00).

## Data

Veith et al. 2009 qHTS (PubChem AID 1851) via TDC `CYP3A4_Veith`, CC BY 4.0 as stated on the TDC page; kept outside the repository. SHA-256 `471c1f8c3462ec4109f05d53b956c8404c4d25f64880800a47eb4f8ce109ae87`. 12328 rows, 5110 labelled 1. Standardisation failures: {'standardisation_or_features': 1}; rows merged on the same InChIKey: 3; conflicting structures dropped: 0. Overlap with the ChEMBL export by full InChIKey: 24 structures (label agreement, ChEMBL/Veith: C0/V0 12, C1/V1 7, C0/V1 2, C1/V0 3); ChEMBL kept. Pooled table: 18827 structures, 7572 active (6527 ChEMBL, 12300 Veith-only).

**Label mapping, and why it is not the same definition.** ChEMBL: IC50 at or below 10,000 nM. Veith: the TDC label, with no potency in the file; the source assay tests to 57 µM, so a Veith active can lie between 10 and 57 µM, and the assay has no pre-incubation. The mapping is Y=1 to inhibitor, with no re-thresholding (none is possible). Treat the pooled label as noisier and biased toward 1 against the committed definition.

## P1 gate (the committed scaffold gate, unchanged), v1 beside v2

Test fold = the scaffold test fold of each artifact's own table. v2's table is about two thirds Veith rows, so its numbers are not the same measurement as v1's; the ChEMBL-only columns (non-gating) show the same fitted model on the ChEMBL rows of its fold.

| P1 | cell | family | test in-domain n | AUROC in-domain [95% CI] | AP in-domain [95% CI] | emitted | precision [lower] | AP gain lower | gate | ChEMBL-only AUROC / AP / emitted / precision | universe drugs in domain | accepted claims |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v1 | S0 | random_forest | 1146 | 0.851 [0.810, 0.884] | 0.827 [0.740, 0.881] | 262 | 0.885 [0.816] | 0.129 | pass | n/a | 507 of 1510 (0.336) | 19 |
| v1 | butina | random_forest | 1201 | 0.786 [0.735, 0.828] | 0.755 [0.650, 0.827] | 198 | 0.828 [0.701] | 0.005 | pass | n/a | 534 of 1510 (0.354) | 12 |
| v1 | fpident | random_forest | 1094 | 0.807 [0.762, 0.849] | 0.695 [0.655, 0.763] | 238 | 0.790 [0.734] | 0.116 | pass | n/a | 514 of 1510 (0.340) | 17 |
| v2 | S0 | graph | 3510 | 0.840 [0.821, 0.858] | 0.798 [0.760, 0.831] | 1181 | 0.765 [0.729] | 0.154 | pass | 0.781 / 0.715 / 335 / 0.719 | 791 of 1510 (0.524) | 81 |
| v2 | butina | graph | 3354 | 0.858 [0.837, 0.877] | 0.812 [0.769, 0.850] | 1087 | 0.790 [0.752] | 0.181 | pass | 0.826 / 0.751 / 256 / 0.746 | 860 of 1510 (0.570) | 80 |
| v2 | fpident | ensemble | 3418 | 0.851 [0.833, 0.871] | 0.822 [0.790, 0.858] | 1147 | 0.789 [0.754] | 0.166 | pass | 0.813 / 0.766 / 380 / 0.729 | 884 of 1510 (0.585) | 70 |

v1 S0 is the committed artifact; v1 butina and fpident are the stage-2 retrains, re-fitted here and asserted equal to the stage-2 audit. Cell `S0` holds out no drug; `butina` and `fpident` hold out every validation- and test-fold drug and serve S1 and S2. "Universe drugs in domain" counts drugs whose assessment is accepted, below threshold or withheld (similar enough, not in the export, not a near-duplicate). Status counts per cell are in results/ablation_stage4_p1_gate_v1v2.csv.

### P1-v2 families, selected on validation only (test shown for all, scored once)

| cell | family | selected | raw validation AUPRC | test in-domain AUROC | test in-domain AP | test emitted | test accepted precision |
|---|---|---|---|---|---|---|---|
| S0 | descriptor |  | 0.577 | 0.712 | 0.602 | 103 | 0.689 |
| S0 | random_forest |  | 0.762 | 0.821 | 0.787 | 823 | 0.829 |
| S0 | xgboost |  | 0.753 | 0.822 | 0.794 | 819 | 0.828 |
| S0 | rbf_svm |  | 0.786 | 0.824 | 0.796 | 981 | 0.808 |
| S0 | graph | **yes** | 0.802 | 0.840 | 0.798 | 1181 | 0.765 |
| S0 | ensemble |  | 0.788 | 0.832 | 0.806 | 913 | 0.825 |
| butina | descriptor |  | 0.524 | 0.706 | 0.591 | 0 | - |
| butina | random_forest |  | 0.726 | 0.863 | 0.835 | 853 | 0.859 |
| butina | xgboost |  | 0.739 | 0.857 | 0.825 | 1008 | 0.820 |
| butina | rbf_svm |  | 0.771 | 0.868 | 0.838 | 1066 | 0.824 |
| butina | graph | **yes** | 0.773 | 0.858 | 0.812 | 1087 | 0.790 |
| butina | ensemble |  | 0.769 | 0.871 | 0.841 | 1087 | 0.819 |
| fpident | descriptor |  | 0.607 | 0.715 | 0.612 | 48 | 0.667 |
| fpident | random_forest |  | 0.794 | 0.832 | 0.798 | 1020 | 0.787 |
| fpident | xgboost |  | 0.786 | 0.832 | 0.797 | 1091 | 0.773 |
| fpident | rbf_svm |  | 0.809 | 0.849 | 0.818 | 1123 | 0.795 |
| fpident | graph |  | 0.800 | 0.840 | 0.801 | 1169 | 0.759 |
| fpident | ensemble | **yes** | 0.817 | 0.851 | 0.822 | 1147 | 0.789 |

## Leakage audit (asserted in code; a violation raises)

| cell | held-out drugs | pooled export before / dropped / after | dropped: ChEMBL / Veith | by skeleton / by similarity only | max Tanimoto held-out to export | to Veith rows |
|---|---|---|---|---|---|---|
| S0 | 0 | 18827 / 0 / 18827 | 0 / 0 | 0 / 0 | 0.0000 | 0.0000 |
| butina | 456 | 18827 / 129 / 18698 | 24 / 105 | 117 / 12 | 0.8485 | 0.8125 |
| fpident | 453 | 18827 / 175 / 18652 | 47 / 128 | 156 / 19 | 0.8387 | 0.8163 |

A7 fits audited: 12, 12 passed (no training pair holds a held-out drug; no held-out skeleton in the property model's export; no held-out drug at Tanimoto 0.85 or above to its reference set).

## A9: extra firings P1 premises add to A8, v1 beside v2 (full stratum, all pairs)

Share and precision are of the extra firings only; A8 is never merged. Lift is against the prevalence among P1-eligible pairs.

| setting | grouping | P1 | gate | P1-eligible pairs | drugs with predicted claim | extra firings | share of all positives | precision of extra [95% CI] | lift [95% CI] | A8 precision (reference) |
|---|---|---|---|---|---|---|---|---|---|---|
| S0 | butina | v1 | pass | 4822 | 19 | 57 | 0.0015 | 0.316 [0.020, 0.625] | 1.22 [0.08, 2.44] | 0.840 |
| S0 | butina | v2 | pass | 4822 | 81 | 234 | 0.0070 | 0.359 [0.229, 0.498] | 1.39 [0.91, 1.91] | 0.840 |
| S0 | fpident | v1 | pass | 5420 | 19 | 76 | 0.0020 | 0.303 [0.055, 0.568] | 1.15 [0.20, 2.17] | 0.822 |
| S0 | fpident | v2 | pass | 5420 | 81 | 284 | 0.0077 | 0.317 [0.201, 0.438] | 1.20 [0.78, 1.65] | 0.822 |
| S1 | butina | v1 | pass | 14472 | 12 | 107 | 0.0007 | 0.187 [0.000, 0.397] | 0.87 [0.00, 1.82] | 0.779 |
| S1 | butina | v2 | pass | 14472 | 80 | 848 | 0.0090 | 0.307 [0.210, 0.411] | 1.43 [1.00, 1.92] | 0.779 |
| S1 | fpident | v1 | pass | 15900 | 17 | 151 | 0.0020 | 0.430 [0.093, 0.759] | 1.74 [0.37, 3.22] | 0.830 |
| S1 | fpident | v2 | pass | 15900 | 70 | 711 | 0.0085 | 0.383 [0.269, 0.503] | 1.54 [1.17, 1.98] | 0.830 |
| S2 | butina | v1 | pass | 1594 | 12 | 15 | 0.0008 | 0.133 [0.000, 0.500] | 0.81 [0.00, 3.24] | 0.670 |
| S2 | butina | v2 | pass | 1594 | 80 | 118 | 0.0085 | 0.186 [0.063, 0.346] | 1.13 [0.44, 2.20] | 0.670 |
| S2 | fpident | v1 | pass | 1786 | 17 | 17 | 0.0021 | 0.412 [0.000, 1.000] | 1.71 [0.00, 4.85] | 0.804 |
| S2 | fpident | v2 | pass | 1786 | 70 | 87 | 0.0129 | 0.494 [0.213, 0.750] | 2.05 [1.15, 2.91] | 0.804 |

The controlled stratum and the in-domain populations are in results/ablation_stage4_v2_a9.csv.

## A7 against A5 and A6, paired, controlled stratum, in domain, v1 beside v2

| setting | grouping | comparison | seed | v1 AUROC delta [95% CI] | v2 AUROC delta [95% CI] | v1 AUPRC delta [95% CI] | v2 AUPRC delta [95% CI] |
|---|---|---|---|---|---|---|---|
| S0 | butina | A7-A6 | 0 | -0.001 [-0.009, 0.007] | 0.001 [-0.006, 0.010] | 0.004 [-0.009, 0.017] | 0.007 [-0.004, 0.021] |
| S0 | butina | A7-A6 | 1 | 0.001 [-0.008, 0.009] | 0.005 [-0.003, 0.013] | -0.003 [-0.015, 0.009] | 0.005 [-0.008, 0.018] |
| S0 | butina | A7-A6 | 2 | 0.003 [-0.005, 0.011] | -0.001 [-0.009, 0.007] | 0.005 [-0.008, 0.018] | -0.002 [-0.014, 0.012] |
| S0 | butina | A7-A5 | 0 | 0.003 [-0.006, 0.012] | 0.005 [-0.004, 0.013] | 0.013 [-0.004, 0.031] | 0.017 [0.000, 0.032] * |
| S0 | butina | A7-A5 | 1 | 0.006 [-0.002, 0.015] | 0.011 [0.003, 0.019] * | 0.016 [0.002, 0.031] * | 0.024 [0.009, 0.039] * |
| S0 | butina | A7-A5 | 2 | 0.004 [-0.004, 0.012] | -0.000 [-0.009, 0.009] | 0.017 [0.001, 0.033] * | 0.010 [-0.005, 0.026] |
| S0 | fpident | A7-A6 | 0 | 0.002 [-0.005, 0.009] | 0.007 [0.000, 0.013] * | 0.001 [-0.011, 0.014] | 0.001 [-0.010, 0.012] |
| S0 | fpident | A7-A6 | 1 | -0.001 [-0.008, 0.006] | -0.002 [-0.009, 0.005] | 0.003 [-0.009, 0.016] | -0.000 [-0.014, 0.013] |
| S0 | fpident | A7-A6 | 2 | 0.001 [-0.005, 0.008] | 0.000 [-0.007, 0.007] | 0.011 [-0.001, 0.023] | 0.002 [-0.011, 0.014] |
| S0 | fpident | A7-A5 | 0 | -0.000 [-0.009, 0.007] | 0.004 [-0.004, 0.012] | 0.013 [-0.004, 0.030] | 0.012 [-0.002, 0.026] |
| S0 | fpident | A7-A5 | 1 | 0.002 [-0.006, 0.010] | 0.001 [-0.007, 0.009] | 0.019 [0.003, 0.036] * | 0.016 [-0.003, 0.034] |
| S0 | fpident | A7-A5 | 2 | 0.005 [-0.003, 0.012] | 0.003 [-0.004, 0.011] | 0.022 [0.006, 0.038] * | 0.014 [-0.003, 0.028] |
| S1 | butina | A7-A6 | 0 | 0.005 [-0.007, 0.016] | 0.008 [-0.002, 0.018] | 0.005 [-0.006, 0.016] | 0.003 [-0.009, 0.013] |
| S1 | butina | A7-A6 | 1 | -0.041 [-0.057, -0.026] * | -0.024 [-0.039, -0.009] * | -0.018 [-0.032, -0.005] * | -0.012 [-0.025, 0.003] |
| S1 | butina | A7-A6 | 2 | 0.003 [-0.009, 0.015] | -0.016 [-0.030, 0.003] | 0.001 [-0.009, 0.010] | -0.008 [-0.019, 0.003] |
| S1 | butina | A7-A5 | 0 | 0.030 [0.016, 0.045] * | 0.034 [0.021, 0.046] * | 0.029 [0.014, 0.044] * | 0.027 [0.011, 0.041] * |
| S1 | butina | A7-A5 | 1 | -0.042 [-0.062, -0.024] * | -0.025 [-0.043, -0.009] * | -0.016 [-0.035, 0.004] | -0.009 [-0.027, 0.011] |
| S1 | butina | A7-A5 | 2 | 0.017 [0.002, 0.029] * | -0.002 [-0.019, 0.015] | 0.017 [0.002, 0.030] * | 0.008 [-0.007, 0.024] |
| S1 | fpident | A7-A6 | 0 | -0.013 [-0.021, -0.005] * | 0.011 [0.003, 0.019] * | -0.010 [-0.020, 0.002] | 0.000 [-0.013, 0.014] |
| S1 | fpident | A7-A6 | 1 | 0.020 [0.012, 0.029] * | 0.020 [0.010, 0.030] * | 0.021 [0.008, 0.036] * | 0.014 [-0.002, 0.030] |
| S1 | fpident | A7-A6 | 2 | 0.009 [-0.000, 0.019] | -0.007 [-0.017, 0.004] | 0.018 [-0.001, 0.037] | -0.008 [-0.026, 0.009] |
| S1 | fpident | A7-A5 | 0 | -0.017 [-0.029, -0.005] * | 0.007 [-0.004, 0.019] | 0.002 [-0.019, 0.023] | 0.012 [-0.011, 0.035] |
| S1 | fpident | A7-A5 | 1 | 0.006 [-0.005, 0.018] | 0.005 [-0.006, 0.017] | 0.014 [-0.006, 0.034] | 0.006 [-0.015, 0.025] |
| S1 | fpident | A7-A5 | 2 | -0.001 [-0.011, 0.009] | -0.017 [-0.029, -0.005] * | 0.016 [-0.002, 0.033] | -0.009 [-0.028, 0.009] |
| S2 | butina | A7-A6 | 0 | 0.010 [-0.027, 0.049] | 0.018 [-0.019, 0.056] | 0.001 [-0.021, 0.017] | 0.002 [-0.020, 0.019] |
| S2 | butina | A7-A6 | 1 | -0.022 [-0.065, 0.021] | 0.014 [-0.028, 0.055] | 0.005 [-0.018, 0.026] | 0.005 [-0.015, 0.024] |
| S2 | butina | A7-A6 | 2 | 0.001 [-0.042, 0.040] | 0.000 [-0.045, 0.046] | -0.001 [-0.022, 0.014] | 0.008 [-0.011, 0.024] |
| S2 | butina | A7-A5 | 0 | 0.015 [-0.026, 0.058] | 0.023 [-0.021, 0.065] | 0.000 [-0.018, 0.017] | 0.001 [-0.017, 0.022] |
| S2 | butina | A7-A5 | 1 | -0.024 [-0.066, 0.023] | 0.013 [-0.035, 0.059] | -0.003 [-0.023, 0.010] | -0.004 [-0.025, 0.012] |
| S2 | butina | A7-A5 | 2 | -0.001 [-0.040, 0.039] | -0.001 [-0.038, 0.043] | -0.001 [-0.024, 0.014] | 0.008 [-0.010, 0.022] |
| S2 | fpident | A7-A6 | 0 | 0.006 [-0.019, 0.031] | 0.015 [-0.014, 0.041] | 0.007 [-0.020, 0.033] | 0.006 [-0.027, 0.036] |
| S2 | fpident | A7-A6 | 1 | 0.010 [-0.014, 0.034] | 0.014 [-0.012, 0.041] | 0.014 [-0.014, 0.043] | 0.003 [-0.024, 0.030] |
| S2 | fpident | A7-A6 | 2 | 0.021 [-0.005, 0.046] | 0.008 [-0.025, 0.039] | 0.024 [-0.008, 0.055] | -0.003 [-0.038, 0.023] |
| S2 | fpident | A7-A5 | 0 | -0.011 [-0.044, 0.022] | -0.002 [-0.036, 0.033] | 0.008 [-0.033, 0.059] | 0.007 [-0.040, 0.059] |
| S2 | fpident | A7-A5 | 1 | 0.009 [-0.026, 0.042] | 0.013 [-0.019, 0.046] | 0.020 [-0.016, 0.064] | 0.009 [-0.029, 0.049] |
| S2 | fpident | A7-A5 | 2 | 0.007 [-0.023, 0.039] | -0.007 [-0.043, 0.027] | 0.022 [-0.017, 0.065] | -0.004 [-0.043, 0.033] |

`*` marks an interval that excludes zero.

## A7 against A9: precision at matched count (seed 0), v1 beside v2

| setting | grouping | stratum / population | P1 | A9 fired | A9 precision [95% CI] | A7 top-k precision [95% CI] | delta A9 - A7 [95% CI] |
|---|---|---|---|---|---|---|---|
| S0 | butina | controlled / in_domain | v1 | 101 | 0.614 [0.415, 0.776] | 0.703 [0.473, 0.857] | -0.089 [-0.273, 0.124] |
| S0 | butina | full / characterised | v1 | 711 | 0.842 [0.778, 0.901] | 0.924 [0.886, 0.957] | -0.082 [-0.134, -0.037] * |
| S0 | butina | controlled / characterised | v1 | 85 | 0.694 [0.500, 0.869] | 0.753 [0.573, 0.910] | -0.059 [-0.253, 0.122] |
| S1 | butina | controlled / in_domain | v1 | 107 | 0.654 [0.471, 0.825] | 0.673 [0.387, 0.866] | -0.019 [-0.267, 0.301] |
| S1 | butina | full / characterised | v1 | 639 | 0.887 [0.822, 0.942] | 0.833 [0.722, 0.914] | 0.055 [-0.025, 0.159] |
| S1 | butina | controlled / characterised | v1 | 84 | 0.798 [0.600, 0.951] | 0.750 [0.482, 0.926] | 0.048 [-0.153, 0.323] |
| S2 | butina | controlled / in_domain | v1 | 2 | 0.000 [0.000, 0.000] | 0.500 [0.000, 1.000] | -0.500 [-1.000, 0.000] |
| S2 | butina | full / characterised | v1 | 10 | 0.900 [0.667, 1.000] | 0.800 [0.481, 1.000] | 0.100 [-0.023, 0.400] |
| S0 | fpident | controlled / in_domain | v1 | 140 | 0.564 [0.366, 0.740] | 0.764 [0.606, 0.895] | -0.200 [-0.373, -0.031] * |
| S0 | fpident | full / characterised | v1 | 664 | 0.824 [0.742, 0.890] | 0.926 [0.880, 0.963] | -0.102 [-0.177, -0.043] * |
| S0 | fpident | controlled / characterised | v1 | 107 | 0.673 [0.468, 0.851] | 0.701 [0.500, 0.862] | -0.028 [-0.160, 0.120] |
| S1 | fpident | controlled / in_domain | v1 | 181 | 0.707 [0.507, 0.884] | 0.790 [0.644, 0.888] | -0.083 [-0.271, 0.130] |
| S1 | fpident | full / characterised | v1 | 1309 | 0.876 [0.817, 0.925] | 0.928 [0.890, 0.958] | -0.052 [-0.105, -0.009] * |
| S1 | fpident | controlled / characterised | v1 | 141 | 0.787 [0.653, 0.923] | 0.830 [0.717, 0.932] | -0.043 [-0.148, 0.090] |
| S2 | fpident | controlled / in_domain | v1 | 9 | 0.889 [0.500, 1.000] | 0.889 [0.000, 1.000] | 0.000 [-0.250, 0.500] |
| S2 | fpident | full / characterised | v1 | 73 | 0.890 [0.714, 1.000] | 0.918 [0.750, 1.000] | -0.027 [-0.138, 0.033] |
| S0 | butina | controlled / in_domain | v2 | 158 | 0.500 [0.348, 0.647] | 0.671 [0.511, 0.801] | -0.171 [-0.330, -0.015] * |
| S0 | butina | full / characterised | v2 | 741 | 0.825 [0.762, 0.884] | 0.911 [0.867, 0.946] | -0.086 [-0.138, -0.039] * |
| S0 | butina | controlled / characterised | v2 | 97 | 0.670 [0.493, 0.837] | 0.722 [0.527, 0.873] | -0.052 [-0.224, 0.132] |
| S1 | butina | controlled / in_domain | v2 | 267 | 0.416 [0.264, 0.555] | 0.468 [0.301, 0.594] | -0.052 [-0.205, 0.118] |
| S1 | butina | full / characterised | v2 | 746 | 0.850 [0.768, 0.915] | 0.816 [0.710, 0.894] | 0.034 [-0.056, 0.143] |
| S1 | butina | controlled / characterised | v2 | 105 | 0.724 [0.504, 0.923] | 0.657 [0.389, 0.855] | 0.067 [-0.157, 0.381] |
| S2 | butina | controlled / in_domain | v2 | 16 | 0.062 [0.000, 0.333] | 0.062 [0.000, 0.474] | 0.000 [-0.369, 0.286] |
| S2 | butina | full / characterised | v2 | 23 | 0.609 [0.000, 1.000] | 0.739 [0.250, 1.000] | -0.130 [-0.554, 0.160] |
| S2 | butina | controlled / characterised | v2 | 2 | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| S0 | fpident | controlled / in_domain | v2 | 226 | 0.460 [0.308, 0.596] | 0.633 [0.491, 0.752] | -0.173 [-0.310, -0.033] * |
| S0 | fpident | full / characterised | v2 | 695 | 0.803 [0.722, 0.868] | 0.917 [0.868, 0.954] | -0.114 [-0.188, -0.055] * |
| S0 | fpident | controlled / characterised | v2 | 125 | 0.640 [0.463, 0.803] | 0.648 [0.449, 0.807] | -0.008 [-0.140, 0.132] |
| S1 | fpident | controlled / in_domain | v2 | 279 | 0.505 [0.339, 0.676] | 0.581 [0.448, 0.709] | -0.075 [-0.226, 0.076] |
| S1 | fpident | full / characterised | v2 | 1559 | 0.797 [0.714, 0.869] | 0.879 [0.825, 0.922] | -0.081 [-0.140, -0.030] * |
| S1 | fpident | controlled / characterised | v2 | 187 | 0.642 [0.491, 0.797] | 0.658 [0.476, 0.811] | -0.016 [-0.141, 0.111] |
| S2 | fpident | controlled / in_domain | v2 | 13 | 0.538 [0.000, 1.000] | 0.615 [0.000, 1.000] | -0.077 [-0.571, 0.667] |
| S2 | fpident | full / characterised | v2 | 107 | 0.813 [0.607, 0.954] | 0.897 [0.764, 0.980] | -0.084 [-0.244, 0.040] |

## A10: the routes through X1, controlled stratum, seed 0, v1 beside v2

| setting | grouping | partition | P1 | pairs | documented | precision [95% CI] | share of all positives |
|---|---|---|---|---|---|---|---|
| S0 | butina | rule_route | v1 | 101 | 62 | 0.614 [0.419, 0.779] | 0.015 |
| S0 | butina | rule_route | v2 | 158 | 79 | 0.500 [0.345, 0.646] | 0.020 |
| S0 | butina | model_route | v1 | 1301 | 549 | 0.422 [0.351, 0.498] | 0.136 |
| S0 | butina | model_route | v2 | 915 | 429 | 0.469 [0.383, 0.552] | 0.106 |
| S0 | butina | both_routes | v1 | 60 | 49 | 0.817 [0.586, 0.963] | 0.012 |
| S0 | butina | both_routes | v2 | 59 | 47 | 0.797 [0.567, 0.951] | 0.012 |
| S0 | butina | rule_route_only | v1 | 41 | 13 | 0.317 [0.080, 0.593] | 0.003 |
| S0 | butina | rule_route_only | v2 | 99 | 32 | 0.323 [0.171, 0.500] | 0.008 |
| S0 | butina | model_route_only | v1 | 1241 | 500 | 0.403 [0.331, 0.475] | 0.124 |
| S0 | butina | model_route_only | v2 | 856 | 382 | 0.446 [0.362, 0.531] | 0.095 |
| S0 | butina | union | v1 | 1342 | 562 | 0.419 [0.350, 0.491] | 0.139 |
| S0 | butina | union | v2 | 1014 | 461 | 0.455 [0.379, 0.532] | 0.114 |
| S0 | fpident | rule_route | v1 | 140 | 79 | 0.564 [0.358, 0.740] | 0.019 |
| S0 | fpident | rule_route | v2 | 226 | 104 | 0.460 [0.324, 0.595] | 0.025 |
| S0 | fpident | model_route | v1 | 1369 | 615 | 0.449 [0.375, 0.520] | 0.151 |
| S0 | fpident | model_route | v2 | 1349 | 597 | 0.443 [0.373, 0.512] | 0.146 |
| S0 | fpident | both_routes | v1 | 81 | 68 | 0.840 [0.637, 0.966] | 0.017 |
| S0 | fpident | both_routes | v2 | 87 | 70 | 0.805 [0.602, 0.937] | 0.017 |
| S0 | fpident | rule_route_only | v1 | 59 | 11 | 0.186 [0.039, 0.390] | 0.003 |
| S0 | fpident | rule_route_only | v2 | 139 | 34 | 0.245 [0.122, 0.387] | 0.008 |
| S0 | fpident | model_route_only | v1 | 1288 | 547 | 0.425 [0.350, 0.497] | 0.134 |
| S0 | fpident | model_route_only | v2 | 1262 | 527 | 0.418 [0.349, 0.485] | 0.129 |
| S0 | fpident | union | v1 | 1428 | 626 | 0.438 [0.367, 0.508] | 0.153 |
| S0 | fpident | union | v2 | 1488 | 631 | 0.424 [0.360, 0.488] | 0.155 |
| S1 | butina | rule_route | v1 | 107 | 70 | 0.654 [0.471, 0.825] | 0.012 |
| S1 | butina | rule_route | v2 | 267 | 111 | 0.416 [0.264, 0.555] | 0.019 |
| S1 | butina | model_route | v1 | 1214 | 491 | 0.404 [0.300, 0.489] | 0.084 |
| S1 | butina | model_route | v2 | 1274 | 489 | 0.384 [0.271, 0.473] | 0.084 |
| S1 | butina | both_routes | v1 | 56 | 50 | 0.893 [0.661, 1.000] | 0.009 |
| S1 | butina | both_routes | v2 | 64 | 52 | 0.812 [0.524, 0.970] | 0.009 |
| S1 | butina | rule_route_only | v1 | 51 | 20 | 0.392 [0.178, 0.694] | 0.003 |
| S1 | butina | rule_route_only | v2 | 203 | 59 | 0.291 [0.182, 0.429] | 0.010 |
| S1 | butina | model_route_only | v1 | 1158 | 441 | 0.381 [0.263, 0.470] | 0.076 |
| S1 | butina | model_route_only | v2 | 1210 | 437 | 0.361 [0.242, 0.459] | 0.075 |
| S1 | butina | union | v1 | 1265 | 511 | 0.404 [0.306, 0.487] | 0.088 |
| S1 | butina | union | v2 | 1477 | 548 | 0.371 [0.271, 0.454] | 0.094 |
| S1 | fpident | rule_route | v1 | 181 | 128 | 0.707 [0.488, 0.886] | 0.015 |
| S1 | fpident | rule_route | v2 | 279 | 141 | 0.505 [0.329, 0.673] | 0.017 |
| S1 | fpident | model_route | v1 | 1308 | 683 | 0.522 [0.408, 0.624] | 0.082 |
| S1 | fpident | model_route | v2 | 1643 | 798 | 0.486 [0.387, 0.575] | 0.096 |
| S1 | fpident | both_routes | v1 | 129 | 116 | 0.899 [0.787, 0.989] | 0.014 |
| S1 | fpident | both_routes | v2 | 130 | 99 | 0.762 [0.615, 0.876] | 0.012 |
| S1 | fpident | rule_route_only | v1 | 52 | 12 | 0.231 [0.015, 0.678] | 0.001 |
| S1 | fpident | rule_route_only | v2 | 149 | 42 | 0.282 [0.130, 0.462] | 0.005 |
| S1 | fpident | model_route_only | v1 | 1179 | 567 | 0.481 [0.367, 0.591] | 0.068 |
| S1 | fpident | model_route_only | v2 | 1513 | 699 | 0.462 [0.363, 0.555] | 0.084 |
| S1 | fpident | union | v1 | 1360 | 695 | 0.511 [0.403, 0.609] | 0.084 |
| S1 | fpident | union | v2 | 1792 | 840 | 0.469 [0.376, 0.554] | 0.101 |
| S2 | butina | rule_route | v1 | 2 | 0 | 0.000 [0.000, 0.000] | 0.000 |
| S2 | butina | rule_route | v2 | 16 | 1 | 0.062 [0.000, 0.333] | 0.003 |
| S2 | butina | model_route | v1 | 149 | 15 | 0.101 [0.013, 0.227] | 0.048 |
| S2 | butina | model_route | v2 | 138 | 13 | 0.094 [0.000, 0.236] | 0.041 |
| S2 | butina | both_routes | v1 | 0 | 0 | - | - |
| S2 | butina | both_routes | v2 | 0 | 0 | - | - |
| S2 | butina | rule_route_only | v1 | 2 | 0 | 0.000 [0.000, 0.000] | 0.000 |
| S2 | butina | rule_route_only | v2 | 16 | 1 | 0.062 [0.000, 0.333] | 0.003 |
| S2 | butina | model_route_only | v1 | 149 | 15 | 0.101 [0.013, 0.227] | 0.048 |
| S2 | butina | model_route_only | v2 | 138 | 13 | 0.094 [0.000, 0.236] | 0.041 |
| S2 | butina | union | v1 | 151 | 15 | 0.099 [0.013, 0.225] | 0.048 |
| S2 | butina | union | v2 | 154 | 14 | 0.091 [0.000, 0.222] | 0.045 |
| S2 | fpident | rule_route | v1 | 9 | 8 | 0.889 [0.250, 1.000] | 0.012 |
| S2 | fpident | rule_route | v2 | 13 | 7 | 0.538 [0.000, 1.000] | 0.011 |
| S2 | fpident | model_route | v1 | 86 | 42 | 0.488 [0.224, 0.735] | 0.065 |
| S2 | fpident | model_route | v2 | 106 | 46 | 0.434 [0.205, 0.648] | 0.071 |
| S2 | fpident | both_routes | v1 | 6 | 6 | 1.000 [1.000, 1.000] | 0.009 |
| S2 | fpident | both_routes | v2 | 5 | 5 | 1.000 [1.000, 1.000] | 0.008 |
| S2 | fpident | rule_route_only | v1 | 3 | 2 | 0.667 [0.000, 1.000] | 0.003 |
| S2 | fpident | rule_route_only | v2 | 8 | 2 | 0.250 [0.000, 0.600] | 0.003 |
| S2 | fpident | model_route_only | v1 | 80 | 36 | 0.450 [0.200, 0.705] | 0.055 |
| S2 | fpident | model_route_only | v2 | 101 | 41 | 0.406 [0.200, 0.615] | 0.063 |
| S2 | fpident | union | v1 | 89 | 44 | 0.494 [0.241, 0.737] | 0.068 |
| S2 | fpident | union | v2 | 114 | 48 | 0.421 [0.186, 0.630] | 0.074 |

![stage 4](ablation_collapse_stage4.png)
