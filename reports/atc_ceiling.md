# ATC class-pair ceiling — true ATC codes, no classifier

Label label_major. Class-pair rates fit on the TRAINING fold only (E2 positives + degree-matched negatives), smoothed with M=10 pseudo-pairs. Scored on the harness's test pairs with B1 (degree sum) and SETBIT (endpoint ECFP4 set-bit sum) and CLSDEG (class-level training degree: the degree control that still works on S2, where B1 is 0.5 by construction) on the SAME pairs. CIs: clustered bootstrap, 1000 resamples, drugs resampled. Δ = paired clustered bootstrap of ATC-mean minus the baseline. `covered` = pairs with at least one class-pair seen in training; the rest abstain (rate in the abstain column). `all` scores abstentions at the training prior (point estimate only). **Baselines are recomputed on the pair set each row scores.** On a `/covered` row B1, SETBIT and CLSDEG cover the covered subset only -- required for the paired Δ to compare like with like, and therefore NOT the committed values in results/baselines_ci_v1.csv. That is correct, not a defect: a paired bootstrap needs both sides on identical pairs. The `B1 src` column says which each row is, decided by comparing pair count and B1 AUROC (6 dp) with the committed file: `committed` = matches results/baselines_ci_v1.csv; `recomputed` = B1 on this row's filtered (covered) subset, so it differs from the committed value by design; `MISMATCH` = same pairs, different value (a defect; none expected). SETBIT and CLSDEG are in no committed file and are always computed here. **Reproducibility bound:** two re-runs of this measurement on 2026-11-22 each reproduced every value of the run before except a few (eight, then three), each differing by exactly 0.000001 in the sixth decimal (floating-point nondeterminism), so exact reproduction is not claimed beyond ±0.000001.

```
model         set group   stratum            nPairs  prev  AUROC          95% CI     B1     B1 src SETBIT CLSDEG         Δ vs B1 [95% CI]     Δ vs CLSDEG [95% CI] abstain nDrug
ATC-L1-mean   S0  butina  full/covered        68425 0.165  0.643   [0.621,0.664]  0.846 recomputed  0.528  0.675   -0.203 [-0.230,-0.176]   -0.033 [-0.060,-0.002]   0.105   977
ATC-L1-max    S0  butina  full/covered        68425 0.165  0.634   [0.611,0.655]  0.846 recomputed  0.528  0.675                        -                        -   0.105   977
ATC-L1-mean   S0  butina  full/all            76461 0.157  0.635               -  0.846  committed  0.534  0.674                        -                        -   0.105  1030
ATC-L1-mean   S0  butina  controlled/covered   42762 0.087  0.648   [0.617,0.679]  0.796 recomputed  0.535  0.615   -0.148 [-0.187,-0.112]   +0.032 [-0.004,+0.068]   0.123   761
ATC-L1-max    S0  butina  controlled/covered   42762 0.087  0.639   [0.607,0.670]  0.796 recomputed  0.535  0.615                        -                        -   0.123   761
ATC-L1-mean   S0  butina  controlled/all      48743 0.083  0.639               -  0.795  committed  0.538  0.617                        -                        -   0.123   812
ATC-L2-mean   S0  butina  full/covered        67817 0.166  0.723   [0.702,0.742]  0.845 recomputed  0.527  0.720   -0.122 [-0.148,-0.097]   +0.003 [-0.022,+0.029]   0.113   977
ATC-L2-max    S0  butina  full/covered        67817 0.166  0.707   [0.685,0.726]  0.845 recomputed  0.527  0.720                        -                        -   0.113   977
ATC-L2-mean   S0  butina  full/all            76461 0.157  0.712               -  0.846  committed  0.534  0.717                        -                        -   0.113  1030
ATC-L2-mean   S0  butina  controlled/covered   42257 0.087  0.736   [0.706,0.762]  0.795 recomputed  0.534  0.667   -0.060 [-0.096,-0.028]   +0.069 [+0.033,+0.103]   0.133   761
ATC-L2-max    S0  butina  controlled/covered   42257 0.087  0.719   [0.689,0.749]  0.795 recomputed  0.534  0.667                        -                        -   0.133   761
ATC-L2-mean   S0  butina  controlled/all      48743 0.083  0.723               -  0.795  committed  0.538  0.663                        -                        -   0.133   812
ATC-L1-mean   S1  butina  full/covered       198656 0.136  0.608   [0.585,0.633]  0.754 recomputed  0.501  0.635   -0.146 [-0.174,-0.116]   -0.027 [-0.061,+0.007]   0.093  1190
ATC-L1-max    S1  butina  full/covered       198656 0.136  0.611   [0.587,0.636]  0.754 recomputed  0.501  0.635                        -                        -   0.093  1190
ATC-L1-mean   S1  butina  full/all           219073 0.132  0.603               -  0.756  committed  0.505  0.636                        -                        -   0.093  1252
ATC-L1-mean   S1  butina  controlled/covered  130633 0.070  0.612   [0.581,0.641]  0.731 recomputed  0.504  0.576   -0.119 [-0.158,-0.082]   +0.036 [-0.011,+0.079]   0.105   935
ATC-L1-max    S1  butina  controlled/covered  130633 0.070  0.607   [0.575,0.637]  0.731 recomputed  0.504  0.576                        -                        -   0.105   935
ATC-L1-mean   S1  butina  controlled/all     145954 0.068  0.607               -  0.734  committed  0.513  0.578                        -                        -   0.105   994
ATC-L2-mean   S1  butina  full/covered       193536 0.138  0.691   [0.668,0.714]  0.754 recomputed  0.500  0.682   -0.063 [-0.092,-0.033]   +0.009 [-0.020,+0.039]   0.117  1189
ATC-L2-max    S1  butina  full/covered       193536 0.138  0.686   [0.661,0.710]  0.754 recomputed  0.500  0.682                        -                        -   0.117  1189
ATC-L2-mean   S1  butina  full/all           219073 0.132  0.680               -  0.756  committed  0.505  0.681                        -                        -   0.117  1252
ATC-L2-mean   S1  butina  controlled/covered  126882 0.072  0.705   [0.672,0.735]  0.731 recomputed  0.506  0.644   -0.026 [-0.066,+0.013]   +0.061 [+0.021,+0.103]   0.131   934
ATC-L2-max    S1  butina  controlled/covered  126882 0.072  0.694   [0.659,0.724]  0.731 recomputed  0.506  0.644                        -                        -   0.131   934
ATC-L2-mean   S1  butina  controlled/all     145954 0.068  0.693               -  0.734  committed  0.513  0.644                        -                        -   0.131   994
ATC-L1-mean   S2  butina  full/covered        21503 0.113  0.561   [0.518,0.603]  0.500 recomputed  0.454  0.611   +0.061 [+0.018,+0.103]   -0.050 [-0.118,+0.015]   0.082   213
ATC-L1-max    S2  butina  full/covered        21503 0.113  0.580   [0.536,0.620]  0.500 recomputed  0.454  0.611                        -                        -   0.082   213
ATC-L1-mean   S2  butina  full/all            23435 0.110  0.559               -  0.500  committed  0.459  0.612                        -                        -   0.082   222
ATC-L1-mean   S2  butina  controlled/covered   14833 0.056  0.559   [0.506,0.617]  0.500 recomputed  0.471  0.547   +0.059 [+0.006,+0.117]   +0.012 [-0.081,+0.105]   0.087   174
ATC-L1-max    S2  butina  controlled/covered   14833 0.056  0.552   [0.495,0.611]  0.500 recomputed  0.471  0.547                        -                        -   0.087   174
ATC-L1-mean   S2  butina  controlled/all      16248 0.055  0.557               -  0.500  committed  0.482  0.554                        -                        -   0.087   182
ATC-L2-mean   S2  butina  full/covered        20537 0.116  0.651   [0.606,0.697]  0.500 recomputed  0.452  0.657   +0.151 [+0.106,+0.197]   -0.005 [-0.066,+0.055]   0.124   212
ATC-L2-max    S2  butina  full/covered        20537 0.116  0.663   [0.617,0.709]  0.500 recomputed  0.452  0.657                        -                        -   0.124   212
ATC-L2-mean   S2  butina  full/all            23435 0.110  0.640               -  0.500  committed  0.459  0.661                        -                        -   0.124   222
ATC-L2-mean   S2  butina  controlled/covered   14075 0.059  0.656   [0.599,0.720]  0.500 recomputed  0.472  0.635   +0.156 [+0.099,+0.220]   +0.021 [-0.060,+0.105]   0.134   173
ATC-L2-max    S2  butina  controlled/covered   14075 0.059  0.645   [0.588,0.710]  0.500 recomputed  0.472  0.635                        -                        -   0.134   173
ATC-L2-mean   S2  butina  controlled/all      16248 0.055  0.644               -  0.500  committed  0.482  0.648                        -                        -   0.134   182
ATC-L1-mean   S0  fpident full/covered        69683 0.157  0.618   [0.598,0.638]  0.846 recomputed  0.524  0.665   -0.228 [-0.253,-0.203]   -0.047 [-0.076,-0.015]   0.110   986
ATC-L1-max    S0  fpident full/covered        69683 0.157  0.610   [0.589,0.630]  0.846 recomputed  0.524  0.665                        -                        -   0.110   986
ATC-L1-mean   S0  fpident full/all            78264 0.149  0.612               -  0.847  committed  0.531  0.667                        -                        -   0.110  1042
ATC-L1-mean   S0  fpident controlled/covered   44647 0.083  0.626   [0.597,0.655]  0.805 recomputed  0.535  0.614   -0.179 [-0.216,-0.141]   +0.011 [-0.029,+0.052]   0.129   776
ATC-L1-max    S0  fpident controlled/covered   44647 0.083  0.616   [0.587,0.646]  0.805 recomputed  0.535  0.614                        -                        -   0.129   776
ATC-L1-mean   S0  fpident controlled/all      51232 0.080  0.618               -  0.807  committed  0.540  0.611                        -                        -   0.129   830
ATC-L2-mean   S0  fpident full/covered        69128 0.158  0.706   [0.686,0.727]  0.845 recomputed  0.523  0.714   -0.139 [-0.165,-0.114]   -0.007 [-0.035,+0.021]   0.117   986
ATC-L2-max    S0  fpident full/covered        69128 0.158  0.693   [0.672,0.714]  0.845 recomputed  0.523  0.714                        -                        -   0.117   986
ATC-L2-mean   S0  fpident full/all            78264 0.149  0.696               -  0.847  committed  0.531  0.713                        -                        -   0.117  1042
ATC-L2-mean   S0  fpident controlled/covered   44172 0.084  0.720   [0.691,0.748]  0.804 recomputed  0.534  0.676   -0.084 [-0.121,-0.048]   +0.044 [+0.007,+0.078]   0.138   776
ATC-L2-max    S0  fpident controlled/covered   44172 0.084  0.706   [0.675,0.736]  0.804 recomputed  0.534  0.676                        -                        -   0.138   776
ATC-L2-mean   S0  fpident controlled/all      51232 0.080  0.707               -  0.807  committed  0.540  0.666                        -                        -   0.138   830
ATC-L1-mean   S1  fpident full/covered       198491 0.152  0.633   [0.609,0.655]  0.765 recomputed  0.526  0.666   -0.132 [-0.157,-0.105]   -0.034 [-0.068,-0.002]   0.104  1197
ATC-L1-max    S1  fpident full/covered       198491 0.152  0.625   [0.602,0.648]  0.765 recomputed  0.526  0.666                        -                        -   0.104  1197
ATC-L1-mean   S1  fpident full/all           221639 0.145  0.626               -  0.769  committed  0.537  0.665                        -                        -   0.104  1264
ATC-L1-mean   S1  fpident controlled/covered  128596 0.077  0.635   [0.609,0.661]  0.746 recomputed  0.521  0.622   -0.111 [-0.144,-0.077]   +0.012 [-0.025,+0.050]   0.119   944
ATC-L1-max    S1  fpident controlled/covered  128596 0.077  0.627   [0.600,0.655]  0.746 recomputed  0.521  0.622                        -                        -   0.119   944
ATC-L1-mean   S1  fpident controlled/all     145914 0.074  0.627               -  0.749  committed  0.534  0.621                        -                        -   0.119  1008
ATC-L2-mean   S1  fpident full/covered       196517 0.153  0.707   [0.684,0.730]  0.764 recomputed  0.523  0.716   -0.057 [-0.085,-0.031]   -0.009 [-0.035,+0.017]   0.113  1196
ATC-L2-max    S1  fpident full/covered       196517 0.153  0.698   [0.673,0.721]  0.764 recomputed  0.523  0.716                        -                        -   0.113  1196
ATC-L2-mean   S1  fpident full/all           221639 0.145  0.697               -  0.769  committed  0.537  0.714                        -                        -   0.113  1264
ATC-L2-mean   S1  fpident controlled/covered  126892 0.078  0.708   [0.681,0.738]  0.745 recomputed  0.519  0.680   -0.037 [-0.070,-0.001]   +0.028 [-0.006,+0.063]   0.130   943
ATC-L2-max    S1  fpident controlled/covered  126892 0.078  0.693   [0.666,0.725]  0.745 recomputed  0.519  0.680                        -                        -   0.130   943
ATC-L2-mean   S1  fpident controlled/all     145914 0.074  0.697               -  0.749  committed  0.534  0.676                        -                        -   0.130  1008
ATC-L1-mean   S2  fpident full/covered        21120 0.147  0.656   [0.611,0.701]  0.500 recomputed  0.539  0.676   +0.156 [+0.111,+0.201]   -0.019 [-0.075,+0.035]   0.101   211
ATC-L1-max    S2  fpident full/covered        21120 0.147  0.651   [0.603,0.698]  0.500 recomputed  0.539  0.676                        -                        -   0.101   211
ATC-L1-mean   S2  fpident full/all            23484 0.142  0.649               -  0.500  committed  0.553  0.668                        -                        -   0.101   222
ATC-L1-mean   S2  fpident controlled/covered   13826 0.073  0.668   [0.608,0.725]  0.500 recomputed  0.527  0.638   +0.168 [+0.108,+0.225]   +0.030 [-0.043,+0.099]   0.111   168
ATC-L1-max    S2  fpident controlled/covered   13826 0.073  0.665   [0.603,0.725]  0.500 recomputed  0.527  0.638                        -                        -   0.111   168
ATC-L1-mean   S2  fpident controlled/all      15545 0.070  0.661               -  0.500  committed  0.539  0.634                        -                        -   0.111   178
ATC-L2-mean   S2  fpident full/covered        20798 0.149  0.712   [0.666,0.757]  0.500 recomputed  0.534  0.719   +0.212 [+0.166,+0.257]   -0.007 [-0.061,+0.043]   0.114   210
ATC-L2-max    S2  fpident full/covered        20798 0.149  0.708   [0.658,0.757]  0.500 recomputed  0.534  0.719                        -                        -   0.114   210
ATC-L2-mean   S2  fpident full/all            23484 0.142  0.703               -  0.500  committed  0.553  0.713                        -                        -   0.114   222
ATC-L2-mean   S2  fpident controlled/covered   13552 0.075  0.722   [0.666,0.780]  0.500 recomputed  0.522  0.681   +0.222 [+0.166,+0.280]   +0.040 [-0.014,+0.103]   0.128   167
ATC-L2-max    S2  fpident controlled/covered   13552 0.075  0.713   [0.651,0.771]  0.500 recomputed  0.522  0.681                        -                        -   0.128   167
ATC-L2-mean   S2  fpident controlled/all      15545 0.070  0.712               -  0.500  committed  0.539  0.678                        -                        -   0.128   178
```

## Support

| group | set | level | class-pairs (train) | with ≥50 train pairs | test covered | abstain | of which no ATC | test pairs with a ≥50 class-pair | positives covered |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| butina | S0 | L1 | 105 | 100 | 89.5% | 10.5% | 10.5% | 89.2% | 93.8% |
| butina | S0 | L2 | 2,916 | 705 | 88.7% | 11.3% | 10.5% | 67.0% | 93.7% |
| butina | S1 | L1 | 105 | 103 | 90.7% | 9.3% | 9.3% | 90.5% | 93.8% |
| butina | S1 | L2 | 2,998 | 927 | 88.3% | 11.7% | 9.3% | 67.8% | 92.8% |
| butina | S2 | L1 | 105 | 103 | 91.8% | 8.2% | 8.2% | 91.4% | 94.0% |
| butina | S2 | L2 | 2,982 | 933 | 87.6% | 12.4% | 8.2% | 64.5% | 92.5% |
| fpident | S0 | L1 | 105 | 104 | 89.0% | 11.0% | 11.0% | 89.0% | 93.7% |
| fpident | S0 | L2 | 2,955 | 700 | 88.3% | 11.7% | 11.0% | 66.6% | 93.7% |
| fpident | S1 | L1 | 105 | 104 | 89.6% | 10.4% | 10.4% | 89.5% | 93.7% |
| fpident | S1 | L2 | 3,057 | 917 | 88.7% | 11.3% | 10.4% | 69.6% | 93.6% |
| fpident | S2 | L1 | 105 | 104 | 89.9% | 10.1% | 10.1% | 89.8% | 93.2% |
| fpident | S2 | L2 | 3,043 | 917 | 88.6% | 11.4% | 10.1% | 67.7% | 93.0% |

## Level 1: highest fitted interaction rates (S1 butina training fold, ≥50 training pairs)

| class pair | rate | train pairs | train positives |
|---|---:|---:|---:|
| N NERVOUS SYSTEM × N NERVOUS SYSTEM | 0.807 | 12,700 | 10,254 |
| L ANTINEOPLASTIC AND IMMUNOMODULATING AGENTS × L ANTINEOPLASTIC AND IMMUNOMODULATING AGENTS | 0.781 | 6,322 | 4,939 |
| B BLOOD AND BLOOD FORMING ORGANS × B BLOOD AND BLOOD FORMING ORGANS | 0.753 | 213 | 163 |
| M MUSCULO-SKELETAL SYSTEM × M MUSCULO-SKELETAL SYSTEM | 0.689 | 350 | 243 |
| M MUSCULO-SKELETAL SYSTEM × S SENSORY ORGANS | 0.685 | 796 | 547 |
| C CARDIOVASCULAR SYSTEM × M MUSCULO-SKELETAL SYSTEM | 0.680 | 2,375 | 1,617 |
| L ANTINEOPLASTIC AND IMMUNOMODULATING AGENTS × P ANTIPARASITIC PRODUCTS, INSECTICIDES AND REPELLENTS | 0.672 | 904 | 609 |
| J ANTIINFECTIVES FOR SYSTEMIC USE × L ANTINEOPLASTIC AND IMMUNOMODULATING AGENTS | 0.667 | 5,874 | 3,921 |
| N NERVOUS SYSTEM × R RESPIRATORY SYSTEM | 0.654 | 7,116 | 4,659 |
| C CARDIOVASCULAR SYSTEM × H SYSTEMIC HORMONAL PREPARATIONS, EXCL. SEX HORMONES AND INSULINS | 0.652 | 998 | 652 |
| J ANTIINFECTIVES FOR SYSTEMIC USE × J ANTIINFECTIVES FOR SYSTEMIC USE | 0.635 | 1,794 | 1,140 |
| A ALIMENTARY TRACT AND METABOLISM × H SYSTEMIC HORMONAL PREPARATIONS, EXCL. SEX HORMONES AND INSULINS | 0.627 | 599 | 377 |
| B BLOOD AND BLOOD FORMING ORGANS × M MUSCULO-SKELETAL SYSTEM | 0.627 | 548 | 345 |
| S SENSORY ORGANS × S SENSORY ORGANS | 0.625 | 363 | 228 |
| H SYSTEMIC HORMONAL PREPARATIONS, EXCL. SEX HORMONES AND INSULINS × M MUSCULO-SKELETAL SYSTEM | 0.620 | 327 | 204 |
| J ANTIINFECTIVES FOR SYSTEMIC USE × P ANTIPARASITIC PRODUCTS, INSECTICIDES AND REPELLENTS | 0.594 | 505 | 301 |
| H SYSTEMIC HORMONAL PREPARATIONS, EXCL. SEX HORMONES AND INSULINS × J ANTIINFECTIVES FOR SYSTEMIC USE | 0.591 | 587 | 348 |
| H SYSTEMIC HORMONAL PREPARATIONS, EXCL. SEX HORMONES AND INSULINS × S SENSORY ORGANS | 0.584 | 269 | 158 |
| C CARDIOVASCULAR SYSTEM × C CARDIOVASCULAR SYSTEM | 0.584 | 3,586 | 2,094 |
| R RESPIRATORY SYSTEM × R RESPIRATORY SYSTEM | 0.578 | 1,034 | 598 |

## Level 1: lowest fitted interaction rates (S1 butina training fold, ≥50 training pairs)

| class pair | rate | train pairs | train positives |
|---|---:|---:|---:|
| G GENITO URINARY SYSTEM AND SEX HORMONES × M MUSCULO-SKELETAL SYSTEM | 0.312 | 509 | 157 |
| D DERMATOLOGICALS × H SYSTEMIC HORMONAL PREPARATIONS, EXCL. SEX HORMONES AND INSULINS | 0.307 | 221 | 66 |
| J ANTIINFECTIVES FOR SYSTEMIC USE × R RESPIRATORY SYSTEM | 0.297 | 2,194 | 649 |
| L ANTINEOPLASTIC AND IMMUNOMODULATING AGENTS × R RESPIRATORY SYSTEM | 0.294 | 4,131 | 1,214 |
| H SYSTEMIC HORMONAL PREPARATIONS, EXCL. SEX HORMONES AND INSULINS × N NERVOUS SYSTEM | 0.278 | 1,561 | 431 |
| B BLOOD AND BLOOD FORMING ORGANS × R RESPIRATORY SYSTEM | 0.264 | 668 | 174 |
| L ANTINEOPLASTIC AND IMMUNOMODULATING AGENTS × M MUSCULO-SKELETAL SYSTEM | 0.263 | 2,349 | 616 |
| H SYSTEMIC HORMONAL PREPARATIONS, EXCL. SEX HORMONES AND INSULINS × R RESPIRATORY SYSTEM | 0.254 | 419 | 104 |
| H SYSTEMIC HORMONAL PREPARATIONS, EXCL. SEX HORMONES AND INSULINS × H SYSTEMIC HORMONAL PREPARATIONS, EXCL. SEX HORMONES AND INSULINS | 0.238 | 53 | 10 |
| M MUSCULO-SKELETAL SYSTEM × P ANTIPARASITIC PRODUCTS, INSECTICIDES AND REPELLENTS | 0.179 | 174 | 28 |

## Level 2: highest fitted interaction rates (S1 butina training fold, ≥50 training pairs)

| class pair | rate | train pairs | train positives |
|---|---:|---:|---:|
| C09 AGENTS ACTING ON THE RENIN-ANGIOTENSIN SYSTEM × M01 ANTIINFLAMMATORY AND ANTIRHEUMATIC PRODUCTS | 0.973 | 321 | 317 |
| C09 AGENTS ACTING ON THE RENIN-ANGIOTENSIN SYSTEM × M02 TOPICAL PRODUCTS FOR JOINT AND MUSCULAR PAIN | 0.955 | 145 | 143 |
| A10 DRUGS USED IN DIABETES × H02 CORTICOSTEROIDS FOR SYSTEMIC USE | 0.954 | 120 | 119 |
| A10 DRUGS USED IN DIABETES × G03 SEX HORMONES AND MODULATORS OF THE GENITAL SYSTEM | 0.948 | 123 | 121 |
| N04 ANTI-PARKINSON DRUGS × N05 PSYCHOLEPTICS | 0.945 | 684 | 651 |
| N03 ANTIEPILEPTICS × N05 PSYCHOLEPTICS | 0.941 | 1,234 | 1,166 |
| N03 ANTIEPILEPTICS × N04 ANTI-PARKINSON DRUGS | 0.938 | 346 | 329 |
| C07 BETA BLOCKING AGENTS × M01 ANTIINFLAMMATORY AND ANTIRHEUMATIC PRODUCTS | 0.937 | 258 | 246 |
| M01 ANTIINFLAMMATORY AND ANTIRHEUMATIC PRODUCTS × M05 DRUGS FOR TREATMENT OF BONE DISEASES | 0.936 | 68 | 68 |
| H02 CORTICOSTEROIDS FOR SYSTEMIC USE × L04 IMMUNOSUPPRESSANTS | 0.936 | 99 | 97 |
| N04 ANTI-PARKINSON DRUGS × R06 ANTIHISTAMINES FOR SYSTEMIC USE | 0.931 | 325 | 307 |
| R06 ANTIHISTAMINES FOR SYSTEMIC USE × R06 ANTIHISTAMINES FOR SYSTEMIC USE | 0.931 | 250 | 237 |
| B01 ANTITHROMBOTIC AGENTS × B01 ANTITHROMBOTIC AGENTS | 0.929 | 116 | 112 |
| C07 BETA BLOCKING AGENTS × M02 TOPICAL PRODUCTS FOR JOINT AND MUSCULAR PAIN | 0.929 | 130 | 125 |
| N05 PSYCHOLEPTICS × R06 ANTIHISTAMINES FOR SYSTEMIC USE | 0.927 | 1,093 | 1,017 |
| B01 ANTITHROMBOTIC AGENTS × M02 TOPICAL PRODUCTS FOR JOINT AND MUSCULAR PAIN | 0.925 | 137 | 131 |
| N03 ANTIEPILEPTICS × R05 COUGH AND COLD PREPARATIONS | 0.924 | 82 | 80 |
| B01 ANTITHROMBOTIC AGENTS × M01 ANTIINFLAMMATORY AND ANTIRHEUMATIC PRODUCTS | 0.923 | 290 | 272 |
| N05 PSYCHOLEPTICS × N05 PSYCHOLEPTICS | 0.921 | 1,111 | 1,028 |
| L02 ENDOCRINE THERAPY × P01 ANTIPROTOZOALS | 0.916 | 73 | 71 |

## Level 2: lowest fitted interaction rates (S1 butina training fold, ≥50 training pairs)

| class pair | rate | train pairs | train positives |
|---|---:|---:|---:|
| J05 ANTIVIRALS FOR SYSTEMIC USE × R06 ANTIHISTAMINES FOR SYSTEMIC USE | 0.070 | 465 | 28 |
| A10 DRUGS USED IN DIABETES × M03 MUSCLE RELAXANTS | 0.064 | 68 | 0 |
| H02 CORTICOSTEROIDS FOR SYSTEMIC USE × N04 ANTI-PARKINSON DRUGS | 0.062 | 71 | 0 |
| D07 CORTICOSTEROIDS, DERMATOLOGICAL PREPARATIONS × R06 ANTIHISTAMINES FOR SYSTEMIC USE | 0.061 | 72 | 0 |
| M02 TOPICAL PRODUCTS FOR JOINT AND MUSCULAR PAIN × R06 ANTIHISTAMINES FOR SYSTEMIC USE | 0.060 | 123 | 3 |
| R06 ANTIHISTAMINES FOR SYSTEMIC USE × S02 OTOLOGICALS | 0.055 | 81 | 0 |
| L01 ANTINEOPLASTIC AGENTS × M03 MUSCLE RELAXANTS | 0.055 | 429 | 19 |
| J05 ANTIVIRALS FOR SYSTEMIC USE × M03 MUSCLE RELAXANTS | 0.041 | 136 | 1 |
| B01 ANTITHROMBOTIC AGENTS × R06 ANTIHISTAMINES FOR SYSTEMIC USE | 0.040 | 164 | 2 |
| H02 CORTICOSTEROIDS FOR SYSTEMIC USE × R06 ANTIHISTAMINES FOR SYSTEMIC USE | 0.037 | 127 | 0 |

## Diagnostics

- L1_spearman_codecount_vs_train_degree: -0.0711
- L2_spearman_codecount_vs_train_degree: -0.0476
- drugs_with_atc: 1431
- drugs_total: 1510
- sampled_negatives_dropped_not_train_fold_total: 0
- b1_source_counts: {'recomputed': 48, 'committed': 24}
