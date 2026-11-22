# Three groupings, one table

Label label_major. Harness test pairs, splits/v1, clustered bootstrap (1000 resamples, drugs resampled; Δ paired). Every scorer row shares its pairs with its controls. **B1 is 0.500 on S2 by construction** (held-out drugs have no training degree), so on S2 only CLSDEG can separate signal from popularity. *Beyond popularity* = the paired interval clears CLSDEG, and B1 too wherever B1 is defined.

## Primary: controlled stratum, butina

| setting | route | grouping kind | AUROC [95% CI] | B1 | CLSDEG | SETBIT | Δ vs B1 | Δ vs CLSDEG | beyond popularity? |
|---|---|---|---|---:|---:|---:|---|---|---|
| S0 | B2 | structural | 0.559 [0.545, 0.573] | 0.795 | 0.663 | 0.538 | -0.237 [-0.263, -0.211] | -0.105 [-0.135, -0.072] | no |
| S0 | ATC-L1 | therapeutic (L1) | 0.639 [0.610, 0.669] | 0.795 | 0.663 | 0.538 | -0.157 [-0.193, -0.122] | -0.025 [-0.056, 0.008] | no |
| S0 | ATC-L2 | therapeutic (L2) | 0.723 [0.698, 0.748] | 0.795 | 0.663 | 0.538 | -0.073 [-0.106, -0.036] | +0.060 [0.025, 0.093] | no |
| S0 | R2 | mechanistic | no AUROC — fires on 27 of 200 characterised pairs; degree-stratified OR 13.87 [1.905, 99.382] | 0.795 | 0.663 | 0.538 | (stratified by B1 deciles) | — | **yes** |
| S1 | B2 | structural | 0.698 [0.661, 0.735] | 0.734 | 0.644 | 0.513 | -0.035 [-0.078, 0.014] | +0.054 [0.008, 0.102] | no |
| S1 | ATC-L1 | therapeutic (L1) | 0.607 [0.576, 0.636] | 0.734 | 0.644 | 0.513 | -0.127 [-0.166, -0.090] | -0.038 [-0.080, 0.002] | no |
| S1 | ATC-L2 | therapeutic (L2) | 0.693 [0.660, 0.724] | 0.734 | 0.644 | 0.513 | -0.041 [-0.079, -0.002] | +0.048 [0.007, 0.089] | no |
| S1 | R2 | mechanistic | no AUROC — fires on 131 of 994 characterised pairs; degree-stratified OR 11.11 [3.943, 85.163] | 0.734 | 0.644 | 0.513 | (stratified by B1 deciles) | — | **yes** |
| S2 | B2 | structural | 0.591 [0.549, 0.644] | 0.500 | 0.648 | 0.482 | — | -0.057 [-0.131, 0.023] | no |
| S2 | ATC-L1 | therapeutic (L1) | 0.557 [0.507, 0.613] | 0.500 | 0.648 | 0.482 | — | -0.091 [-0.173, -0.014] | no |
| S2 | ATC-L2 | therapeutic (L2) | 0.644 [0.588, 0.704] | 0.500 | 0.648 | 0.482 | — | -0.003 [-0.082, 0.080] | no |
| S2 | R2 | mechanistic | no AUROC — fires on 17 of 169 characterised pairs; degree-stratified OR 18.06 [0.000, 78.565] | 0.500 | 0.648 | 0.482 | (stratified by CLSDEG deciles) | — | no |

## Why R2 has no AUROC

R2 is a rule system, not a scorer. It makes a claim only when both drugs carry retrieved properties, and its silence is not a negative: "no rule fired" means no mechanistic route was identified from the properties available, never "no interaction" (invariant 2). An AUROC would have to score every abstention as a negative, which is exactly the reading the system forbids. On the same test pairs it is reported instead by reach (pairs where both drugs are characterised, pairs where a risk rule fires) and by a **degree-stratified odds ratio**: among characterised pairs, the Mantel-Haenszel odds of being documented when a rule fires versus when it does not, within deciles of B1 (or CLSDEG on S2). An OR above 1 inside degree strata is signal that prescribing frequency does not explain.

R2's reach and concordance on the full characterised universe (reports/r2_reach.md, reports/r2_ddinter_concordance.md):

- Path B (undocumented) risk findings: 586 of 9,583 DDInter-covered pairs and 540 of 3,087 uncovered; Path A: 4,077 of 13,208 documented pairs.
- DDInter labels the pair 'metabolism' where R-007 fires: 85.0%; R-008: 88.9%; base rate 55.4%. Overlap with DDInter's labels, not accuracy; those labels are not a mechanism gold standard.

## All rows

| grouping | setting | stratum | route | n pairs | prev | AUROC [95% CI] | B1 | CLSDEG | SETBIT | Δ vs B1 | Δ vs CLSDEG | beyond popularity? |
|---|---|---|---|---:|---:|---|---:|---:|---:|---|---|---|
| butina | S0 | controlled | B2 | 48,743 | 0.083 | 0.559 [0.545, 0.573] | 0.795 | 0.663 | 0.538 | -0.237 [-0.263, -0.211] | -0.105 [-0.135, -0.072] | no |
| butina | S0 | controlled | ATC-L1 | 48,743 | 0.083 | 0.639 [0.610, 0.669] | 0.795 | 0.663 | 0.538 | -0.157 [-0.193, -0.122] | -0.025 [-0.056, 0.008] | no |
| butina | S0 | controlled | ATC-L2 | 48,743 | 0.083 | 0.723 [0.698, 0.748] | 0.795 | 0.663 | 0.538 | -0.073 [-0.106, -0.036] | +0.060 [0.025, 0.093] | no |
| butina | S0 | full | B2 | 76,461 | 0.157 | 0.565 [0.553, 0.578] | 0.846 | 0.717 | 0.534 | -0.281 [-0.298, -0.263] | -0.152 [-0.177, -0.126] | no |
| butina | S0 | full | ATC-L1 | 76,461 | 0.157 | 0.635 [0.613, 0.656] | 0.846 | 0.717 | 0.534 | -0.211 [-0.238, -0.184] | -0.083 [-0.108, -0.055] | no |
| butina | S0 | full | ATC-L2 | 76,461 | 0.157 | 0.712 [0.692, 0.732] | 0.846 | 0.717 | 0.534 | -0.134 [-0.159, -0.109] | -0.005 [-0.028, 0.020] | no |
| butina | S1 | controlled | B2 | 145,954 | 0.068 | 0.698 [0.661, 0.735] | 0.734 | 0.644 | 0.513 | -0.035 [-0.078, 0.014] | +0.054 [0.008, 0.102] | no |
| butina | S1 | controlled | ATC-L1 | 145,954 | 0.068 | 0.607 [0.576, 0.636] | 0.734 | 0.644 | 0.513 | -0.127 [-0.166, -0.090] | -0.038 [-0.080, 0.002] | no |
| butina | S1 | controlled | ATC-L2 | 145,954 | 0.068 | 0.693 [0.660, 0.724] | 0.734 | 0.644 | 0.513 | -0.041 [-0.079, -0.002] | +0.048 [0.007, 0.089] | no |
| butina | S1 | full | B2 | 219,073 | 0.132 | 0.737 [0.706, 0.769] | 0.756 | 0.681 | 0.505 | -0.020 [-0.052, 0.015] | +0.055 [0.018, 0.094] | no |
| butina | S1 | full | ATC-L1 | 219,073 | 0.132 | 0.603 [0.580, 0.626] | 0.756 | 0.681 | 0.505 | -0.153 [-0.181, -0.125] | -0.078 [-0.108, -0.046] | no |
| butina | S1 | full | ATC-L2 | 219,073 | 0.132 | 0.680 [0.656, 0.703] | 0.756 | 0.681 | 0.505 | -0.077 [-0.105, -0.046] | -0.002 [-0.031, 0.030] | no |
| butina | S2 | controlled | B2 | 16,248 | 0.055 | 0.591 [0.549, 0.644] | 0.500 | 0.648 | 0.482 | — | -0.057 [-0.131, 0.023] | no |
| butina | S2 | controlled | ATC-L1 | 16,248 | 0.055 | 0.557 [0.507, 0.613] | 0.500 | 0.648 | 0.482 | — | -0.091 [-0.173, -0.014] | no |
| butina | S2 | controlled | ATC-L2 | 16,248 | 0.055 | 0.644 [0.588, 0.704] | 0.500 | 0.648 | 0.482 | — | -0.003 [-0.082, 0.080] | no |
| butina | S2 | full | B2 | 23,435 | 0.110 | 0.618 [0.577, 0.665] | 0.500 | 0.661 | 0.459 | — | -0.043 [-0.095, 0.017] | no |
| butina | S2 | full | ATC-L1 | 23,435 | 0.110 | 0.559 [0.517, 0.602] | 0.500 | 0.661 | 0.459 | — | -0.103 [-0.160, -0.041] | no |
| butina | S2 | full | ATC-L2 | 23,435 | 0.110 | 0.640 [0.596, 0.682] | 0.500 | 0.661 | 0.459 | — | -0.021 [-0.081, 0.036] | no |
| fpident | S0 | controlled | B2 | 51,232 | 0.080 | 0.702 [0.684, 0.721] | 0.807 | 0.666 | 0.540 | -0.106 [-0.130, -0.077] | +0.035 [0.003, 0.065] | no |
| fpident | S0 | controlled | ATC-L1 | 51,232 | 0.080 | 0.618 [0.590, 0.647] | 0.807 | 0.666 | 0.540 | -0.189 [-0.226, -0.152] | -0.048 [-0.084, -0.012] | no |
| fpident | S0 | controlled | ATC-L2 | 51,232 | 0.080 | 0.707 [0.679, 0.732] | 0.807 | 0.666 | 0.540 | -0.100 [-0.136, -0.066] | +0.040 [0.008, 0.072] | no |
| fpident | S0 | full | B2 | 78,264 | 0.149 | 0.714 [0.701, 0.727] | 0.847 | 0.713 | 0.531 | -0.133 [-0.151, -0.117] | +0.001 [-0.021, 0.025] | no |
| fpident | S0 | full | ATC-L1 | 78,264 | 0.149 | 0.612 [0.593, 0.633] | 0.847 | 0.713 | 0.531 | -0.235 [-0.259, -0.210] | -0.101 [-0.126, -0.072] | no |
| fpident | S0 | full | ATC-L2 | 78,264 | 0.149 | 0.696 [0.678, 0.718] | 0.847 | 0.713 | 0.531 | -0.151 [-0.174, -0.126] | -0.016 [-0.041, 0.010] | no |
| fpident | S1 | controlled | B2 | 145,914 | 0.074 | 0.741 [0.707, 0.776] | 0.749 | 0.676 | 0.534 | -0.009 [-0.047, 0.031] | +0.064 [0.019, 0.110] | no |
| fpident | S1 | controlled | ATC-L1 | 145,914 | 0.074 | 0.627 [0.602, 0.655] | 0.749 | 0.676 | 0.534 | -0.122 [-0.152, -0.088] | -0.049 [-0.081, -0.017] | no |
| fpident | S1 | controlled | ATC-L2 | 145,914 | 0.074 | 0.697 [0.671, 0.723] | 0.749 | 0.676 | 0.534 | -0.053 [-0.084, -0.020] | +0.020 [-0.014, 0.051] | no |
| fpident | S1 | full | B2 | 221,639 | 0.145 | 0.776 [0.743, 0.806] | 0.769 | 0.714 | 0.537 | +0.007 [-0.026, 0.038] | +0.062 [0.026, 0.098] | no |
| fpident | S1 | full | ATC-L1 | 221,639 | 0.145 | 0.626 [0.605, 0.646] | 0.769 | 0.714 | 0.537 | -0.143 [-0.168, -0.115] | -0.088 [-0.115, -0.061] | no |
| fpident | S1 | full | ATC-L2 | 221,639 | 0.145 | 0.697 [0.676, 0.720] | 0.769 | 0.714 | 0.537 | -0.071 [-0.096, -0.043] | -0.017 [-0.042, 0.010] | no |
| fpident | S2 | controlled | B2 | 15,545 | 0.070 | 0.623 [0.571, 0.674] | 0.500 | 0.678 | 0.539 | — | -0.055 [-0.128, 0.010] | no |
| fpident | S2 | controlled | ATC-L1 | 15,545 | 0.070 | 0.661 [0.597, 0.720] | 0.500 | 0.678 | 0.539 | — | -0.017 [-0.083, 0.044] | no |
| fpident | S2 | controlled | ATC-L2 | 15,545 | 0.070 | 0.712 [0.655, 0.769] | 0.500 | 0.678 | 0.539 | — | +0.034 [-0.024, 0.089] | no |
| fpident | S2 | full | B2 | 23,484 | 0.142 | 0.662 [0.619, 0.702] | 0.500 | 0.713 | 0.553 | — | -0.051 [-0.102, -0.000] | no |
| fpident | S2 | full | ATC-L1 | 23,484 | 0.142 | 0.649 [0.604, 0.695] | 0.500 | 0.713 | 0.553 | — | -0.064 [-0.116, -0.011] | no |
| fpident | S2 | full | ATC-L2 | 23,484 | 0.142 | 0.703 [0.661, 0.749] | 0.500 | 0.713 | 0.553 | — | -0.010 [-0.055, 0.038] | no |

## R2 on the harness test pairs, all rows

| grouping | setting | stratum | n pairs | both characterised | fired | prev (characterised) | prev (fired) | prev (not fired) | stratified OR [95% CI] | B1 / CLSDEG / SETBIT AUROC on characterised pairs |
|---|---|---|---:|---:|---:|---:|---:|---:|---|---|
| butina | S0 | controlled | 48,743 | 200 | 27 | 0.325 | 0.889 | 0.237 | 13.87 [1.905, 99.382] | 0.770 / 0.534 / 0.731 |
| butina | S0 | full | 76,461 | 1,294 | 324 | 0.597 | 0.889 | 0.499 | 4.94 [2.383, 12.394] | 0.815 / 0.601 / 0.633 |
| butina | S1 | controlled | 145,954 | 994 | 131 | 0.217 | 0.710 | 0.143 | 11.11 [3.943, 85.163] | 0.717 / 0.593 / 0.635 |
| butina | S1 | full | 219,073 | 3,655 | 716 | 0.410 | 0.797 | 0.316 | 7.51 [3.536, 19.323] | 0.683 / 0.606 / 0.559 |
| butina | S2 | controlled | 16,248 | 169 | 17 | 0.112 | 0.471 | 0.072 | 18.06 [0.000, 78.565] | 0.500 / 0.672 / 0.621 |
| butina | S2 | full | 23,435 | 371 | 53 | 0.259 | 0.660 | 0.192 | 9.05 [1.980, 85.782] | 0.500 / 0.613 / 0.475 |
| fpident | S0 | controlled | 51,232 | 265 | 51 | 0.317 | 0.843 | 0.192 | 13.07 [1.949, 140.116] | 0.831 / 0.538 / 0.707 |
| fpident | S0 | full | 78,264 | 1,421 | 354 | 0.549 | 0.893 | 0.435 | 9.51 [5.138, 23.001] | 0.822 / 0.584 / 0.582 |
| fpident | S1 | controlled | 145,914 | 713 | 100 | 0.208 | 0.660 | 0.134 | 10.96 [3.242, 174.381] | 0.692 / 0.522 / 0.620 |
| fpident | S1 | full | 221,639 | 4,172 | 880 | 0.506 | 0.861 | 0.411 | 7.96 [4.054, 20.697] | 0.704 / 0.567 / 0.602 |
| fpident | S2 | controlled | 15,545 | 64 | 6 | 0.109 | 0.333 | 0.086 | 9.43 [nan, nan] | 0.500 / 0.629 / 0.531 |
| fpident | S2 | full | 23,484 | 428 | 67 | 0.439 | 0.761 | 0.380 | 5.95 [1.564, 58.002] | 0.500 / 0.586 / 0.637 |

S0 is the primary setting and S1/S2 are pre-stated secondaries (lead's decision, 2026-11-21). Comparators: B1 and SETBIT everywhere, CLSDEG on S1/S2; CLSDEG is still printed on S0 for reference but not used for its verdict. SETBIT is a point AUROC on the line (no paired Δ). B2 is non-zero on S0 through the second-best-analogue fallback in baselines.py. R2 is not fitted on any fold (its premises are external FDA tables), so its S0/S1/S2 rows differ only in which test pairs they cover; its odds ratios rest on few fired pairs (6–131 in controlled strata) and their intervals are correspondingly wide. ATC abstentions are scored at the training prior here so every route shares pairs; covered-only ATC figures are in reports/atc_ceiling.md. CLSDEG is level-2 class degree throughout (the stronger of the two levels); ATC-L1 against its own level is in atc_ceiling.md.
