# A-series ablation, stage 2: A9 with a leakage-safe CYP3A4 P1

A7 and A10 remain blocked: P1 admission gate and cold-start leakage (stage 2 was approved for A9 only). Generated from results/ablation_stage2_*.csv.

**The rules cover a small fraction of pairs: 9,198 of 39,903 characterised pairs (23.1%) receive a risk finding from the active rules; 283 of 1,510 universe drugs are characterised. Coverage and precision are reported separately and never combined.**

## P1 gate (the committed scaffold gate, applied to every artifact)

| model | held-out drugs | export before / dropped / after | max Tanimoto held-out to export | family | emitted | precision [lower] | AP gain lower | gate | failed |
|---|---|---|---|---|---|---|---|---|---|
| p1-chembl-v37-api-r2-cyp3a4 | 0 |  /  /  | - | random_forest | 262 | 0.885 [0.816] | 0.129 | pass |  |
| p1-stage2-butina-heldout-excluded | 456 | 6527 / 24 / 6503 | 0.849 | random_forest | 198 | 0.828 [0.701] | 0.005 | pass |  |
| p1-stage2-fpident-heldout-excluded | 453 | 6527 / 47 / 6480 | 0.839 | random_forest | 238 | 0.790 [0.734] | 0.116 | pass |  |

## A9: the extra firings P1 premises add to A8 (reported separately, never combined)

Share and precision are of the extra firings only; prevalence is among P1-eligible pairs (a drug lacks a retrieved CYP3A inhibitor claim and the partner has an independent retrieved FDA substrate premise).

| setting | grouping | stratum / population | P1 gate | P1-eligible pairs | extra firings | share of eligible | share of all positives | precision of extra [95% CI] | prevalence (eligible) | lift [95% CI] | A8 precision (reference) | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S0 | butina | full / all | pass | 4822 | 57 | 0.012 | 0.001 | 0.316 [0.020, 0.625] | 0.258 | 1.22 [0.08, 2.44] | 0.840 | run |
| S0 | butina | full / in_domain | pass | 4822 | 57 | 0.012 | 0.001 | 0.316 [0.020, 0.625] | 0.258 | 1.22 [0.08, 2.44] | 0.840 | run |
| S0 | butina | controlled / all | pass | 1557 | 18 | 0.012 | 0.001 | 0.278 [0.000, 0.739] | 0.162 | 1.71 [0.00, 4.50] | 0.687 | run |
| S0 | butina | controlled / in_domain | pass | 1557 | 18 | 0.012 | 0.001 | 0.278 [0.000, 0.739] | 0.162 | 1.71 [0.00, 4.50] | 0.687 | run |
| S1 | butina | full / all | pass | 14472 | 107 | 0.007 | 0.001 | 0.187 [0.000, 0.397] | 0.214 | 0.87 [0.00, 1.82] | 0.779 | run |
| S1 | butina | full / in_domain | pass | 8280 | 53 | 0.006 | 0.001 | 0.264 [0.000, 0.500] | 0.207 | 1.28 [0.00, 2.37] | 0.887 | run |
| S1 | butina | controlled / all | pass | 6206 | 52 | 0.008 | 0.000 | 0.077 [0.000, 0.239] | 0.120 | 0.64 [0.00, 1.93] | 0.642 | run |
| S1 | butina | controlled / in_domain | pass | 3078 | 23 | 0.007 | 0.001 | 0.130 [0.000, 0.418] | 0.120 | 1.09 [0.00, 4.01] | 0.798 | run |
| S2 | butina | full / all | pass | 1594 | 15 | 0.009 | 0.001 | 0.133 [0.000, 0.500] | 0.165 | 0.81 [0.00, 3.24] | 0.670 | run |
| S2 | butina | full / in_domain | pass | 492 | 4 | 0.008 | 0.002 | 0.500 [0.000, 1.000] | 0.138 | 3.62 [0.00, 11.62] | 0.900 | run |
| S2 | butina | controlled / all | pass | 880 | 9 | 0.010 | 0.000 | 0.000 [0.000, 0.000] | 0.094 | 0.00 [0.00, 0.00] | 0.520 | run |
| S2 | butina | controlled / in_domain | pass | 229 | 2 | 0.009 | 0.000 | 0.000 [0.000, 0.000] | 0.079 | 0.00 [0.00, 0.00] | - | run |
| S0 | fpident | full / all | pass | 5420 | 76 | 0.014 | 0.002 | 0.303 [0.055, 0.568] | 0.264 | 1.15 [0.20, 2.17] | 0.822 | run |
| S0 | fpident | full / in_domain | pass | 5420 | 76 | 0.014 | 0.002 | 0.303 [0.055, 0.568] | 0.264 | 1.15 [0.20, 2.17] | 0.822 | run |
| S0 | fpident | controlled / all | pass | 2160 | 36 | 0.017 | 0.002 | 0.278 [0.000, 0.643] | 0.156 | 1.78 [0.00, 4.09] | 0.663 | run |
| S0 | fpident | controlled / in_domain | pass | 2160 | 36 | 0.017 | 0.002 | 0.278 [0.000, 0.643] | 0.156 | 1.78 [0.00, 4.09] | 0.663 | run |
| S1 | fpident | full / all | pass | 15900 | 151 | 0.009 | 0.002 | 0.430 [0.093, 0.759] | 0.248 | 1.74 [0.37, 3.22] | 0.830 | run |
| S1 | fpident | full / in_domain | pass | 10954 | 122 | 0.011 | 0.002 | 0.451 [0.063, 0.836] | 0.258 | 1.75 [0.26, 3.37] | 0.875 | run |
| S1 | fpident | controlled / all | pass | 5331 | 58 | 0.011 | 0.002 | 0.345 [0.000, 0.846] | 0.125 | 2.77 [0.00, 6.60] | 0.641 | run |
| S1 | fpident | controlled / in_domain | pass | 2866 | 40 | 0.014 | 0.002 | 0.425 [0.000, 1.000] | 0.115 | 3.69 [0.00, 8.59] | 0.787 | run |
| S2 | fpident | full / all | pass | 1786 | 17 | 0.010 | 0.002 | 0.412 [0.000, 1.000] | 0.241 | 1.71 [0.00, 4.85] | 0.804 | run |
| S2 | fpident | full / in_domain | pass | 843 | 11 | 0.013 | 0.002 | 0.455 [0.000, 1.000] | 0.263 | 1.73 [0.00, 5.32] | 0.890 | run |
| S2 | fpident | controlled / all | pass | 507 | 6 | 0.012 | 0.002 | 0.333 [0.000, 1.000] | 0.097 | 3.45 [0.00, 20.55] | 0.652 | run |
| S2 | fpident | controlled / in_domain | pass | 117 | 2 | 0.017 | 0.002 | 0.500 [0.000, 1.000] | 0.034 | 14.62 [0.00, 57.06] | 1.000 | run |

## Blocked

| config | status |
|---|---|
| A7 P2 + retrieved + predicted | blocked: P1 admission gate and cold-start leakage |
| A10 A9 + A7 + X1 reconciliation | blocked: P1 admission gate and cold-start leakage |

![collapse](ablation_collapse_stage2.png)
