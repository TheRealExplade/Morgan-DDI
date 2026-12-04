# A-series ablation, stage 3: A7 and A10

Protocol: DECISIONS.md, "Stage 3 PROTOCOL", written before any number here existed. Generated from results/ablation_stage3_*.csv. Every comparison is drug-clustered (1000 draws), seeds 0/1/2; overlapping intervals are reported as overlapping, not as wins.

**The rules cover a small fraction of pairs: 9,198 of 39,903 characterised pairs (23.1%) receive a risk finding from the active rules; 283 of 1,510 universe drugs are characterised. Coverage and precision are reported separately and never combined.**

## Leakage audit (asserted in code for every A7 fit)

12 fits audited, 12 passed. No training pair contains a held-out drug (S1/S2 model) or a pair outside the S0 training fold (S0 model); the retrained property model has no held-out skeleton in its export and no held-out drug at Tanimoto 0.85 or above to its reference set. Maximum held-out similarity to the property model's reference: butina 0.7619, fpident 0.8387.

Property-model gate (stage 2, unchanged): p1-chembl-v37-api-r2-cyp3a4 pass; p1-stage2-butina-heldout-excluded pass; p1-stage2-fpident-heldout-excluded pass.

## A7 against A5, A6, A1 and CLSDEG-L2, paired, seed 0

| setting | grouping | population | stratum | comparison | AUROC delta [95% CI] | AUPRC delta [95% CI] |
|---|---|---|---|---|---|---|
| S0 | butina | in_domain | controlled | A7-A5 | 0.003 [-0.006, 0.012] | 0.013 [-0.004, 0.031] |
| S0 | butina | in_domain | controlled | A7-A6 | -0.001 [-0.009, 0.007] | 0.004 [-0.009, 0.017] |
| S0 | butina | in_domain | controlled | A7-A1 | -0.045 [-0.075, -0.014] * | -0.046 [-0.087, -0.002] * |
| S0 | butina | in_domain | controlled | A7-CLSDEG-L2 | 0.087 [0.050, 0.121] * | 0.087 [0.046, 0.130] * |
| S0 | butina | characterised | full | A7-A5 | 0.042 [0.020, 0.064] * | 0.032 [0.009, 0.059] * |
| S0 | butina | characterised | full | A7-A6 | -0.001 [-0.009, 0.008] | -0.004 [-0.014, 0.007] |
| S0 | butina | characterised | full | A7-A1 | 0.076 [0.034, 0.120] * | 0.075 [0.033, 0.122] * |
| S0 | butina | characterised | full | A7-CLSDEG-L2 | 0.279 [0.216, 0.350] * | 0.243 [0.174, 0.306] * |
| S0 | butina | characterised | controlled | A7-A5 | 0.033 [-0.028, 0.094] | 0.078 [-0.021, 0.185] |
| S0 | butina | characterised | controlled | A7-A6 | -0.002 [-0.033, 0.030] | -0.013 [-0.065, 0.038] |
| S0 | butina | characterised | controlled | A7-A1 | 0.094 [-0.023, 0.222] | 0.162 [-0.028, 0.336] |
| S0 | butina | characterised | controlled | A7-CLSDEG-L2 | 0.296 [0.148, 0.426] * | 0.384 [0.186, 0.513] * |
| S0 | fpident | in_domain | controlled | A7-A5 | -0.000 [-0.009, 0.007] | 0.013 [-0.004, 0.030] |
| S0 | fpident | in_domain | controlled | A7-A6 | 0.002 [-0.005, 0.009] | 0.001 [-0.011, 0.014] |
| S0 | fpident | in_domain | controlled | A7-A1 | -0.034 [-0.062, -0.004] * | -0.037 [-0.080, 0.009] |
| S0 | fpident | in_domain | controlled | A7-CLSDEG-L2 | 0.107 [0.073, 0.140] * | 0.118 [0.070, 0.158] * |
| S0 | fpident | characterised | full | A7-A5 | 0.044 [0.021, 0.069] * | 0.048 [0.022, 0.078] * |
| S0 | fpident | characterised | full | A7-A6 | -0.003 [-0.012, 0.006] | -0.003 [-0.014, 0.008] |
| S0 | fpident | characterised | full | A7-A1 | 0.053 [0.010, 0.101] * | 0.070 [0.021, 0.122] * |
| S0 | fpident | characterised | full | A7-CLSDEG-L2 | 0.289 [0.225, 0.352] * | 0.289 [0.223, 0.348] * |
| S0 | fpident | characterised | controlled | A7-A5 | 0.028 [-0.027, 0.087] | 0.103 [0.013, 0.193] * |
| S0 | fpident | characterised | controlled | A7-A6 | -0.008 [-0.035, 0.022] | -0.008 [-0.049, 0.032] |
| S0 | fpident | characterised | controlled | A7-A1 | -0.005 [-0.112, 0.096] | 0.115 [-0.050, 0.236] |
| S0 | fpident | characterised | controlled | A7-CLSDEG-L2 | 0.289 [0.117, 0.440] * | 0.445 [0.270, 0.561] * |
| S1 | butina | in_domain | controlled | A7-A5 | 0.030 [0.016, 0.045] * | 0.029 [0.014, 0.044] * |
| S1 | butina | in_domain | controlled | A7-A6 | 0.005 [-0.007, 0.016] | 0.005 [-0.006, 0.016] |
| S1 | butina | in_domain | controlled | A7-A1 | -0.019 [-0.064, 0.023] | 0.056 [0.013, 0.107] * |
| S1 | butina | in_domain | controlled | A7-CLSDEG-L2 | 0.066 [0.009, 0.122] * | 0.066 [0.020, 0.114] * |
| S1 | butina | characterised | full | A7-A5 | 0.109 [0.059, 0.159] * | 0.175 [0.086, 0.250] * |
| S1 | butina | characterised | full | A7-A6 | -0.003 [-0.019, 0.014] | 0.000 [-0.020, 0.020] |
| S1 | butina | characterised | full | A7-A1 | 0.061 [0.009, 0.120] * | 0.137 [0.063, 0.213] * |
| S1 | butina | characterised | full | A7-CLSDEG-L2 | 0.213 [0.108, 0.317] * | 0.237 [0.116, 0.341] * |
| S1 | butina | characterised | controlled | A7-A5 | 0.150 [0.066, 0.238] * | 0.295 [0.129, 0.412] * |
| S1 | butina | characterised | controlled | A7-A6 | 0.015 [-0.024, 0.052] | 0.048 [-0.008, 0.094] |
| S1 | butina | characterised | controlled | A7-A1 | 0.030 [-0.095, 0.173] | 0.225 [0.062, 0.364] * |
| S1 | butina | characterised | controlled | A7-CLSDEG-L2 | 0.178 [-0.020, 0.359] | 0.294 [0.073, 0.460] * |
| S1 | fpident | in_domain | controlled | A7-A5 | -0.017 [-0.029, -0.005] * | 0.002 [-0.019, 0.023] |
| S1 | fpident | in_domain | controlled | A7-A6 | -0.013 [-0.021, -0.005] * | -0.010 [-0.020, 0.002] |
| S1 | fpident | in_domain | controlled | A7-A1 | -0.031 [-0.078, 0.010] | 0.065 [0.018, 0.113] * |
| S1 | fpident | in_domain | controlled | A7-CLSDEG-L2 | 0.050 [-0.001, 0.100] | 0.070 [0.016, 0.125] * |
| S1 | fpident | characterised | full | A7-A5 | 0.064 [0.034, 0.095] * | 0.070 [0.040, 0.106] * |
| S1 | fpident | characterised | full | A7-A6 | -0.002 [-0.015, 0.010] | -0.002 [-0.013, 0.010] |
| S1 | fpident | characterised | full | A7-A1 | 0.101 [0.056, 0.148] * | 0.142 [0.093, 0.199] * |
| S1 | fpident | characterised | full | A7-CLSDEG-L2 | 0.279 [0.218, 0.348] * | 0.266 [0.204, 0.328] * |
| S1 | fpident | characterised | controlled | A7-A5 | 0.108 [0.050, 0.176] * | 0.213 [0.104, 0.350] * |
| S1 | fpident | characterised | controlled | A7-A6 | -0.005 [-0.031, 0.021] | 0.001 [-0.038, 0.044] |
| S1 | fpident | characterised | controlled | A7-A1 | 0.083 [-0.026, 0.210] | 0.265 [0.087, 0.419] * |
| S1 | fpident | characterised | controlled | A7-CLSDEG-L2 | 0.289 [0.138, 0.430] * | 0.448 [0.252, 0.581] * |
| S2 | butina | in_domain | controlled | A7-A5 | 0.015 [-0.026, 0.058] | 0.000 [-0.018, 0.017] |
| S2 | butina | in_domain | controlled | A7-A6 | 0.010 [-0.027, 0.049] | 0.001 [-0.021, 0.017] |
| S2 | butina | in_domain | controlled | A7-A1 | 0.140 [0.069, 0.213] * | 0.037 [0.008, 0.113] * |
| S2 | butina | in_domain | controlled | A7-CLSDEG-L2 | -0.022 [-0.134, 0.097] | -0.002 [-0.053, 0.060] |
| S2 | butina | characterised | full | A7-A5 | 0.034 [-0.144, 0.235] | 0.097 [-0.102, 0.304] |
| S2 | butina | characterised | full | A7-A6 | -0.075 [-0.202, 0.033] | -0.060 [-0.201, 0.044] |
| S2 | butina | characterised | full | A7-A1 | 0.073 [-0.105, 0.276] | 0.145 [-0.004, 0.365] |
| S2 | butina | characterised | full | A7-CLSDEG-L2 | 0.065 [-0.270, 0.439] | 0.127 [-0.161, 0.415] |
| S2 | butina | characterised | controlled | A7-A5 | -0.103 [-0.490, 0.154] | -0.002 [-0.470, 0.203] |
| S2 | butina | characterised | controlled | A7-A6 | -0.113 [-0.500, 0.250] | -0.014 [-0.490, 0.143] |
| S2 | butina | characterised | controlled | A7-A1 | 0.088 [-0.312, 0.375] | 0.152 [-0.004, 0.529] |
| S2 | butina | characterised | controlled | A7-CLSDEG-L2 | 0.046 [-0.425, 0.387] | 0.129 [-0.230, 0.436] |
| S2 | fpident | in_domain | controlled | A7-A5 | -0.011 [-0.044, 0.022] | 0.008 [-0.033, 0.059] |
| S2 | fpident | in_domain | controlled | A7-A6 | 0.006 [-0.019, 0.031] | 0.007 [-0.020, 0.033] |
| S2 | fpident | in_domain | controlled | A7-A1 | 0.169 [0.104, 0.237] * | 0.120 [0.055, 0.211] * |
| S2 | fpident | in_domain | controlled | A7-CLSDEG-L2 | -0.007 [-0.096, 0.093] | 0.012 [-0.081, 0.119] |
| S2 | fpident | characterised | full | A7-A5 | 0.082 [-0.005, 0.174] | 0.075 [-0.008, 0.164] |
| S2 | fpident | characterised | full | A7-A6 | -0.003 [-0.045, 0.043] | 0.004 [-0.029, 0.044] |
| S2 | fpident | characterised | full | A7-A1 | 0.261 [0.181, 0.339] * | 0.261 [0.166, 0.353] * |
| S2 | fpident | characterised | full | A7-CLSDEG-L2 | 0.227 [0.040, 0.422] * | 0.206 [0.032, 0.351] * |

`*` marks an interval that excludes zero. Seed 1 and 2 rows are in results/ablation_stage3_a7_paired_v1.csv; the sign across seeds is summarised below.

### Sign of A7 - A5 and A7 - A6 across seeds (controlled stratum, in domain, AUROC)

| setting | grouping | comparison | deltas, seeds 0 / 1 / 2 | intervals excluding zero |
|---|---|---|---|---|
| S0 | butina | A7-A5 | 0.003 / 0.006 / 0.004 | 0 of 3 |
| S0 | butina | A7-A6 | -0.001 / 0.001 / 0.003 | 0 of 3 |
| S0 | fpident | A7-A5 | -0.000 / 0.002 / 0.005 | 0 of 3 |
| S0 | fpident | A7-A6 | 0.002 / -0.001 / 0.001 | 0 of 3 |
| S1 | butina | A7-A5 | 0.030 / -0.042 / 0.017 | 3 of 3 |
| S1 | butina | A7-A6 | 0.005 / -0.041 / 0.003 | 1 of 3 |
| S1 | fpident | A7-A5 | -0.017 / 0.006 / -0.001 | 1 of 3 |
| S1 | fpident | A7-A6 | -0.013 / 0.020 / 0.009 | 2 of 3 |
| S2 | butina | A7-A5 | 0.015 / -0.024 / -0.001 | 0 of 3 |
| S2 | butina | A7-A6 | 0.010 / -0.022 / 0.001 | 0 of 3 |
| S2 | fpident | A7-A5 | -0.011 / 0.009 / 0.007 | 0 of 3 |
| S2 | fpident | A7-A6 | 0.006 / 0.010 / 0.021 | 0 of 3 |

## A7 against A9: precision at matched count, seed 0

A9's fired set (A8 firings plus the extra firings from predicted premises) against A7's highest-scored pairs, same count, among pairs a rule could fire on. Both sets fixed on the point estimate; same resampled drugs.

| setting | grouping | stratum / population | candidate pairs | A9 fired | A9 precision [95% CI] | A7 top-k precision [95% CI] | delta A9 - A7 [95% CI] |
|---|---|---|---|---|---|---|---|
| S0 | butina | controlled / in_domain | 1886 | 101 | 0.614 [0.415, 0.776] | 0.703 [0.473, 0.857] | -0.089 [-0.273, 0.124] |
| S0 | butina | full / characterised | 2418 | 711 | 0.842 [0.778, 0.901] | 0.924 [0.886, 0.957] | -0.082 [-0.134, -0.037] * |
| S0 | butina | controlled / characterised | 465 | 85 | 0.694 [0.500, 0.869] | 0.753 [0.573, 0.910] | -0.059 [-0.253, 0.122] |
| S1 | butina | controlled / in_domain | 3689 | 107 | 0.654 [0.471, 0.825] | 0.673 [0.387, 0.866] | -0.019 [-0.267, 0.301] |
| S1 | butina | full / characterised | 3415 | 639 | 0.887 [0.822, 0.942] | 0.833 [0.722, 0.914] | 0.055 [-0.025, 0.159] |
| S1 | butina | controlled / characterised | 869 | 84 | 0.798 [0.600, 0.951] | 0.750 [0.482, 0.926] | 0.048 [-0.153, 0.323] |
| S2 | butina | controlled / in_domain | 265 | 2 | 0.000 [0.000, 0.000] | 0.500 [0.000, 1.000] | -0.500 [-1.000, 0.000] |
| S2 | butina | full / characterised | 166 | 10 | 0.900 [0.667, 1.000] | 0.800 [0.481, 1.000] | 0.100 [-0.023, 0.400] |
| S0 | fpident | controlled / in_domain | 2529 | 140 | 0.564 [0.366, 0.740] | 0.764 [0.606, 0.895] | -0.200 [-0.373, -0.031] * |
| S0 | fpident | full / characterised | 2420 | 664 | 0.824 [0.742, 0.890] | 0.926 [0.880, 0.963] | -0.102 [-0.177, -0.043] * |
| S0 | fpident | controlled / characterised | 540 | 107 | 0.673 [0.468, 0.851] | 0.701 [0.500, 0.862] | -0.028 [-0.160, 0.120] |
| S1 | fpident | controlled / in_domain | 3492 | 181 | 0.707 [0.507, 0.884] | 0.790 [0.644, 0.888] | -0.083 [-0.271, 0.130] |
| S1 | fpident | full / characterised | 5655 | 1309 | 0.876 [0.817, 0.925] | 0.928 [0.890, 0.958] | -0.052 [-0.105, -0.009] * |
| S1 | fpident | controlled / characterised | 834 | 141 | 0.787 [0.653, 0.923] | 0.830 [0.717, 0.932] | -0.043 [-0.148, 0.090] |
| S2 | fpident | controlled / in_domain | 154 | 9 | 0.889 [0.500, 1.000] | 0.889 [0.000, 1.000] | 0.000 [-0.250, 0.500] |
| S2 | fpident | full / characterised | 462 | 73 | 0.890 [0.714, 1.000] | 0.918 [0.750, 1.000] | -0.027 [-0.138, 0.033] |

## A10: A9 rule findings and the A7 prediction through X1, seed 0

X1 is called as it exists with `documented=None`. The model route fires when the A7 probability reaches both the validation-fold reporting threshold and X1's TAU_MODEL (0.5). Partitions and the two net changes are reported separately; there is no combined score.

| setting | grouping | stratum | partition | pairs | documented | precision [95% CI] | share of all positives | share of pairs |
|---|---|---|---|---|---|---|---|---|
| S0 | butina | controlled | rule_route | 101 | 62 | 0.614 [0.419, 0.779] | 0.015 | 0.0021 |
| S0 | butina | controlled | model_route | 1301 | 549 | 0.422 [0.351, 0.498] | 0.136 | 0.0267 |
| S0 | butina | controlled | both_routes | 60 | 49 | 0.817 [0.586, 0.963] | 0.012 | 0.0012 |
| S0 | butina | controlled | rule_route_only | 41 | 13 | 0.317 [0.080, 0.593] | 0.003 | 0.0008 |
| S0 | butina | controlled | model_route_only | 1241 | 500 | 0.403 [0.331, 0.475] | 0.124 | 0.0255 |
| S0 | butina | controlled | union | 1342 | 562 | 0.419 [0.350, 0.491] | 0.139 | 0.0275 |
| S0 | fpident | controlled | rule_route | 140 | 79 | 0.564 [0.358, 0.740] | 0.019 | 0.0027 |
| S0 | fpident | controlled | model_route | 1369 | 615 | 0.449 [0.375, 0.520] | 0.151 | 0.0267 |
| S0 | fpident | controlled | both_routes | 81 | 68 | 0.840 [0.637, 0.966] | 0.017 | 0.0016 |
| S0 | fpident | controlled | rule_route_only | 59 | 11 | 0.186 [0.039, 0.390] | 0.003 | 0.0012 |
| S0 | fpident | controlled | model_route_only | 1288 | 547 | 0.425 [0.350, 0.497] | 0.134 | 0.0251 |
| S0 | fpident | controlled | union | 1428 | 626 | 0.438 [0.367, 0.508] | 0.153 | 0.0279 |
| S1 | butina | controlled | rule_route | 107 | 70 | 0.654 [0.471, 0.825] | 0.012 | 0.0012 |
| S1 | butina | controlled | model_route | 1214 | 491 | 0.404 [0.300, 0.489] | 0.084 | 0.0131 |
| S1 | butina | controlled | both_routes | 56 | 50 | 0.893 [0.661, 1.000] | 0.009 | 0.0006 |
| S1 | butina | controlled | rule_route_only | 51 | 20 | 0.392 [0.178, 0.694] | 0.003 | 0.0005 |
| S1 | butina | controlled | model_route_only | 1158 | 441 | 0.381 [0.263, 0.470] | 0.076 | 0.0125 |
| S1 | butina | controlled | union | 1265 | 511 | 0.404 [0.306, 0.487] | 0.088 | 0.0136 |
| S1 | fpident | controlled | rule_route | 181 | 128 | 0.707 [0.488, 0.886] | 0.015 | 0.0018 |
| S1 | fpident | controlled | model_route | 1308 | 683 | 0.522 [0.408, 0.624] | 0.082 | 0.0128 |
| S1 | fpident | controlled | both_routes | 129 | 116 | 0.899 [0.787, 0.989] | 0.014 | 0.0013 |
| S1 | fpident | controlled | rule_route_only | 52 | 12 | 0.231 [0.015, 0.678] | 0.001 | 0.0005 |
| S1 | fpident | controlled | model_route_only | 1179 | 567 | 0.481 [0.367, 0.591] | 0.068 | 0.0115 |
| S1 | fpident | controlled | union | 1360 | 695 | 0.511 [0.403, 0.609] | 0.084 | 0.0133 |
| S2 | butina | controlled | rule_route | 2 | 0 | 0.000 [0.000, 0.000] | 0.000 | 0.0003 |
| S2 | butina | controlled | model_route | 149 | 15 | 0.101 [0.013, 0.227] | 0.048 | 0.0228 |
| S2 | butina | controlled | both_routes | 0 | 0 | - | - | - |
| S2 | butina | controlled | rule_route_only | 2 | 0 | 0.000 [0.000, 0.000] | 0.000 | 0.0003 |
| S2 | butina | controlled | model_route_only | 149 | 15 | 0.101 [0.013, 0.227] | 0.048 | 0.0228 |
| S2 | butina | controlled | union | 151 | 15 | 0.099 [0.013, 0.225] | 0.048 | 0.0231 |
| S2 | fpident | controlled | rule_route | 9 | 8 | 0.889 [0.250, 1.000] | 0.012 | 0.0012 |
| S2 | fpident | controlled | model_route | 86 | 42 | 0.488 [0.224, 0.735] | 0.065 | 0.0113 |
| S2 | fpident | controlled | both_routes | 6 | 6 | 1.000 [1.000, 1.000] | 0.009 | 0.0008 |
| S2 | fpident | controlled | rule_route_only | 3 | 2 | 0.667 [0.000, 1.000] | 0.003 | 0.0004 |
| S2 | fpident | controlled | model_route_only | 80 | 36 | 0.450 [0.200, 0.705] | 0.055 | 0.0105 |
| S2 | fpident | controlled | union | 89 | 44 | 0.494 [0.241, 0.737] | 0.068 | 0.0117 |

Net change over A7 alone = `rule_route_only` (pairs A9 adds); net change over A9 alone = `model_route_only` (pairs A7 adds). Seeds 1 and 2 are in results/ablation_stage3_a10_v1.csv.

### X1 tiers (controlled stratum, seed 0)

| setting | grouping | X1 tier | pairs | documented | precision | X1 requires_review |
|---|---|---|---|---|---|---|
| S0 | butina | none | 47401 | 3471 | 0.073 | 0 |
| S0 | butina | 2 | 83 | 57 | 0.687 | 17 |
| S0 | butina | 3 | 18 | 5 | 0.278 | 10 |
| S0 | butina | 4 | 1241 | 500 | 0.403 | 0 |
| S1 | butina | none | 91609 | 5326 | 0.058 | 0 |
| S1 | butina | 2 | 84 | 67 | 0.798 | 3 |
| S1 | butina | 3 | 23 | 3 | 0.130 | 18 |
| S1 | butina | 4 | 1158 | 441 | 0.381 | 0 |
| S2 | butina | none | 6389 | 299 | 0.047 | 0 |
| S2 | butina | 2 | 0 | 0 | - | 0 |
| S2 | butina | 3 | 2 | 0 | 0.000 | 2 |
| S2 | butina | 4 | 149 | 15 | 0.101 | 0 |
| S0 | fpident | none | 49804 | 3453 | 0.069 | 0 |
| S0 | fpident | 2 | 104 | 69 | 0.663 | 18 |
| S0 | fpident | 3 | 36 | 10 | 0.278 | 24 |
| S0 | fpident | 4 | 1288 | 547 | 0.425 | 0 |
| S1 | fpident | none | 100930 | 7609 | 0.075 | 0 |
| S1 | fpident | 2 | 141 | 111 | 0.787 | 9 |
| S1 | fpident | 3 | 40 | 17 | 0.425 | 17 |
| S1 | fpident | 4 | 1179 | 567 | 0.481 | 0 |
| S2 | fpident | none | 7525 | 606 | 0.081 | 0 |
| S2 | fpident | 2 | 7 | 7 | 1.000 | 0 |
| S2 | fpident | 3 | 2 | 1 | 0.500 | 1 |
| S2 | fpident | 4 | 80 | 36 | 0.450 | 0 |

### Declared lexicographic ranking (X1 tier first, then A7 probability), controlled stratum, seed 0

A declared choice, not an average. Compared with A7 alone on identical pairs.

| setting | grouping | A10-lex - A7, AUROC [95% CI] | A10-lex - A7, AUPRC [95% CI] |
|---|---|---|---|
| S0 | butina | -0.000 [-0.001, 0.001] | 0.002 [-0.005, 0.009] |
| S0 | fpident | -0.000 [-0.001, 0.000] | -0.003 [-0.011, 0.005] |
| S1 | butina | 0.000 [-0.000, 0.000] | 0.003 [-0.003, 0.012] |
| S1 | fpident | -0.000 [-0.000, 0.000] | -0.001 [-0.007, 0.004] |
| S2 | butina | -0.000 [-0.001, 0.000] | -0.004 [-0.014, 0.000] |
| S2 | fpident | 0.000 [-0.000, 0.001] | 0.004 [-0.002, 0.017] |

## Not done

The Stockley seed-1 hand-check sample: it needs ddi_data_package/stockley_validation_pairs_cuefix_v2_scoped.csv, which is not in the repository (DECISIONS.md).

![collapse](ablation_collapse_stage3.png)
