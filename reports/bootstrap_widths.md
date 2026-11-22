# Bootstrap widths — naive pair bootstrap vs clustered drug bootstrap

**The clustered interval is wider than the naive pair interval in every one of the 84 cells that have a ratio.**

Ratio clustered / naive width: **2.28× to 10.67×** (median 3.55×). Smallest: P2 S2/fpident/controlled_p70, seed 2 (5,391 pairs, 105 drugs). Largest: B2 S1/fpident/full, seed all (161,772 pairs, 1,205 drugs). By setting: S0 2.32×–3.87×; S1 3.89×–10.67×; S2 2.28×–4.30×.

6 further cell(s) are **degenerate**, not exceptions: the score is constant (B1 on S2, where every held-out drug has training degree 0), so both intervals have zero width and there is no ratio.

Label label_major, AUROC, 1,000 resamples, bootstrap seed 0, 95% percentile intervals. Cells are run 1's: every setting × grouping × stratum P2 was scored in, on P2's in-domain test pairs. P2 per seed (scores recomputed from run 1's saved boosters, never retrained; AUROC gated against results/p2_results_v1.csv); B1 and B2 once per cell (seed-independent, on the same pairs). The clustered interval is the harness's (drugs resampled, pairs weighted by endpoint multiplicity); 54 seed-0 clustered intervals were checked against the committed auroc_lo/auroc_hi in results/p2_results_v1.csv and reproduce them to 6 dp. The naive interval resamples pairs as if independent. 'Committed' here means a file on disk: the repository has no git commits yet.

```
model set group   stratum         seed  nPairs nDrug  AUROC    naive 95% CI clustered 95% CI naive w clust w  ratio
P2    S0  butina  full               0   76461  1030  0.810 [0.805,0.814] [0.794,0.825]  0.0083  0.0302   3.65
B1    S0  butina  full             all   76461  1030  0.846 [0.842,0.850] [0.831,0.859]  0.0078  0.0273   3.53
B2    S0  butina  full             all   76461  1030  0.565 [0.562,0.568] [0.553,0.578]  0.0065  0.0250   3.87
P2    S0  butina  controlled         0   48743   812  0.748 [0.740,0.755] [0.724,0.770]  0.0152  0.0455   2.99
B1    S0  butina  controlled       all   48743   812  0.795 [0.788,0.803] [0.773,0.817]  0.0143  0.0444   3.11
B2    S0  butina  controlled       all   48743   812  0.559 [0.553,0.564] [0.545,0.573]  0.0106  0.0284   2.69
P2    S0  butina  controlled_p70     0   36755   706  0.722 [0.711,0.733] [0.692,0.750]  0.0216  0.0580   2.69
B1    S0  butina  controlled_p70   all   36755   706  0.767 [0.756,0.776] [0.736,0.795]  0.0203  0.0596   2.94
B2    S0  butina  controlled_p70   all   36755   706  0.553 [0.546,0.560] [0.537,0.571]  0.0135  0.0340   2.52
P2    S0  butina  full               1   76461  1030  0.806 [0.802,0.811] [0.790,0.821]  0.0090  0.0312   3.47
P2    S0  butina  controlled         1   48743   812  0.740 [0.731,0.748] [0.715,0.763]  0.0162  0.0478   2.95
P2    S0  butina  controlled_p70     1   36755   706  0.712 [0.700,0.722] [0.682,0.742]  0.0220  0.0604   2.75
P2    S0  butina  full               2   76461  1030  0.812 [0.808,0.817] [0.797,0.827]  0.0083  0.0301   3.62
P2    S0  butina  controlled         2   48743   812  0.750 [0.743,0.759] [0.728,0.772]  0.0161  0.0444   2.77
P2    S0  butina  controlled_p70     2   36755   706  0.728 [0.717,0.738] [0.697,0.758]  0.0214  0.0613   2.87
P2    S1  butina  full               0  143769  1177  0.711 [0.707,0.715] [0.680,0.741]  0.0080  0.0610   7.64
B1    S1  butina  full             all  143769  1177  0.755 [0.752,0.759] [0.738,0.773]  0.0065  0.0341   5.26
B2    S1  butina  full             all  143769  1177  0.786 [0.782,0.790] [0.747,0.824]  0.0073  0.0773  10.65
P2    S1  butina  controlled         0   92874   928  0.674 [0.667,0.681] [0.633,0.715]  0.0138  0.0819   5.93
B1    S1  butina  controlled       all   92874   928  0.723 [0.718,0.729] [0.697,0.747]  0.0110  0.0493   4.47
B2    S1  butina  controlled       all   92874   928  0.752 [0.745,0.758] [0.700,0.799]  0.0127  0.0986   7.74
P2    S1  butina  controlled_p70     0   71990   809  0.681 [0.671,0.690] [0.640,0.718]  0.0196  0.0778   3.97
B1    S1  butina  controlled_p70   all   71990   809  0.711 [0.704,0.719] [0.679,0.742]  0.0151  0.0630   4.19
B2    S1  butina  controlled_p70   all   71990   809  0.747 [0.738,0.756] [0.695,0.797]  0.0179  0.1022   5.70
P2    S1  butina  full               1  143769  1177  0.731 [0.727,0.735] [0.703,0.759]  0.0076  0.0555   7.30
P2    S1  butina  controlled         1   92874   928  0.700 [0.693,0.706] [0.660,0.739]  0.0131  0.0782   5.95
P2    S1  butina  controlled_p70     1   71990   809  0.702 [0.692,0.711] [0.659,0.740]  0.0188  0.0809   4.30
P2    S1  butina  full               2  143769  1177  0.725 [0.721,0.729] [0.694,0.755]  0.0079  0.0607   7.65
P2    S1  butina  controlled         2   92874   928  0.683 [0.676,0.690] [0.641,0.723]  0.0139  0.0824   5.91
P2    S1  butina  controlled_p70     2   71990   809  0.680 [0.670,0.689] [0.634,0.724]  0.0192  0.0904   4.72
P2    S2  butina  full               0   10004   147  0.608 [0.592,0.625] [0.544,0.668]  0.0338  0.1240   3.67
B1    S2  butina  full             all   10004   147  0.500 [0.500,0.500] [0.500,0.500]  0.0000  0.0000      -
B2    S2  butina  full             all   10004   147  0.687 [0.671,0.702] [0.626,0.749]  0.0317  0.1228   3.87
P2    S2  butina  controlled         0    6540   116  0.625 [0.595,0.656] [0.552,0.700]  0.0608  0.1482   2.44
B1    S2  butina  controlled       all    6540   116  0.500 [0.500,0.500] [0.500,0.500]  0.0000  0.0000      -
B2    S2  butina  controlled       all    6540   116  0.661 [0.633,0.690] [0.586,0.748]  0.0566  0.1619   2.86
P2    S2  butina  controlled_p70     0    5179   103  0.640 [0.597,0.680] [0.538,0.730]  0.0837  0.1922   2.30
B1    S2  butina  controlled_p70   all    5179   103  0.500 [0.500,0.500] [0.500,0.500]  0.0000  0.0000      -
B2    S2  butina  controlled_p70   all    5179   103  0.652 [0.611,0.690] [0.556,0.748]  0.0786  0.1919   2.44
P2    S2  butina  full               1   10004   147  0.614 [0.597,0.631] [0.550,0.672]  0.0345  0.1222   3.54
P2    S2  butina  controlled         1    6540   116  0.629 [0.597,0.659] [0.555,0.708]  0.0618  0.1533   2.48
P2    S2  butina  controlled_p70     1    5179   103  0.667 [0.622,0.711] [0.555,0.763]  0.0881  0.2083   2.36
P2    S2  butina  full               2   10004   147  0.619 [0.601,0.636] [0.557,0.679]  0.0345  0.1217   3.52
P2    S2  butina  controlled         2    6540   116  0.626 [0.595,0.656] [0.548,0.699]  0.0613  0.1510   2.46
P2    S2  butina  controlled_p70     2    5179   103  0.618 [0.575,0.660] [0.506,0.713]  0.0851  0.2067   2.43
P2    S0  fpident full               0   78264  1042  0.826 [0.822,0.830] [0.811,0.840]  0.0078  0.0289   3.73
B1    S0  fpident full             all   78264  1042  0.847 [0.843,0.851] [0.835,0.860]  0.0074  0.0247   3.33
B2    S0  fpident full             all   78264  1042  0.714 [0.709,0.718] [0.701,0.727]  0.0090  0.0257   2.87
P2    S0  fpident controlled         0   51232   830  0.773 [0.765,0.780] [0.752,0.794]  0.0148  0.0412   2.78
B1    S0  fpident controlled       all   51232   830  0.807 [0.801,0.814] [0.787,0.825]  0.0132  0.0379   2.86
B2    S0  fpident controlled       all   51232   830  0.702 [0.694,0.710] [0.684,0.721]  0.0152  0.0372   2.46
P2    S0  fpident controlled_p70     0   39028   725  0.757 [0.747,0.768] [0.730,0.784]  0.0212  0.0537   2.53
B1    S0  fpident controlled_p70   all   39028   725  0.782 [0.772,0.792] [0.758,0.805]  0.0203  0.0473   2.33
B2    S0  fpident controlled_p70   all   39028   725  0.703 [0.691,0.713] [0.678,0.729]  0.0217  0.0502   2.32
P2    S0  fpident full               1   78264  1042  0.828 [0.824,0.832] [0.813,0.842]  0.0076  0.0284   3.74
P2    S0  fpident controlled         1   51232   830  0.776 [0.768,0.783] [0.754,0.796]  0.0145  0.0419   2.89
P2    S0  fpident controlled_p70     1   39028   725  0.762 [0.751,0.772] [0.732,0.788]  0.0204  0.0562   2.76
P2    S0  fpident full               2   78264  1042  0.825 [0.821,0.829] [0.810,0.838]  0.0078  0.0278   3.56
P2    S0  fpident controlled         2   51232   830  0.772 [0.764,0.779] [0.751,0.794]  0.0148  0.0428   2.89
P2    S0  fpident controlled_p70     2   39028   725  0.759 [0.749,0.769] [0.730,0.786]  0.0205  0.0560   2.73
P2    S1  fpident full               0  161772  1205  0.780 [0.777,0.783] [0.753,0.805]  0.0065  0.0524   8.02
B1    S1  fpident full             all  161772  1205  0.773 [0.770,0.776] [0.757,0.788]  0.0056  0.0307   5.52
B2    S1  fpident full             all  161772  1205  0.811 [0.808,0.814] [0.779,0.842]  0.0059  0.0632  10.67
P2    S1  fpident controlled         0  102290   955  0.735 [0.730,0.741] [0.703,0.766]  0.0106  0.0629   5.91
B1    S1  fpident controlled       all  102290   955  0.749 [0.745,0.754] [0.729,0.770]  0.0092  0.0410   4.44
B2    S1  fpident controlled       all  102290   955  0.777 [0.772,0.782] [0.736,0.817]  0.0100  0.0806   8.07
P2    S1  fpident controlled_p70     0   75412   830  0.729 [0.721,0.736] [0.687,0.765]  0.0152  0.0779   5.13
B1    S1  fpident controlled_p70   all   75412   830  0.725 [0.718,0.732] [0.696,0.749]  0.0138  0.0536   3.89
B2    S1  fpident controlled_p70   all   75412   830  0.777 [0.769,0.785] [0.731,0.819]  0.0153  0.0880   5.76
P2    S1  fpident full               1  161772  1205  0.776 [0.773,0.779] [0.751,0.800]  0.0064  0.0495   7.73
P2    S1  fpident controlled         1  102290   955  0.731 [0.725,0.737] [0.695,0.766]  0.0113  0.0710   6.31
P2    S1  fpident controlled_p70     1   75412   830  0.729 [0.721,0.737] [0.684,0.768]  0.0159  0.0843   5.31
P2    S1  fpident full               2  161772  1205  0.784 [0.781,0.787] [0.759,0.808]  0.0062  0.0489   7.91
P2    S1  fpident controlled         2  102290   955  0.738 [0.732,0.743] [0.703,0.771]  0.0113  0.0679   6.02
P2    S1  fpident controlled_p70     2   75412   830  0.732 [0.724,0.740] [0.690,0.768]  0.0161  0.0776   4.83
P2    S2  fpident full               0   12473   163  0.705 [0.693,0.717] [0.651,0.752]  0.0246  0.1013   4.12
B1    S2  fpident full             all   12473   163  0.500 [0.500,0.500] [0.500,0.500]  0.0000  0.0000      -
B2    S2  fpident full             all   12473   163  0.710 [0.699,0.721] [0.661,0.757]  0.0224  0.0958   4.28
P2    S2  fpident controlled         0    7614   125  0.681 [0.657,0.702] [0.621,0.738]  0.0454  0.1170   2.58
B1    S2  fpident controlled       all    7614   125  0.500 [0.500,0.500] [0.500,0.500]  0.0000  0.0000      -
B2    S2  fpident controlled       all    7614   125  0.667 [0.647,0.686] [0.610,0.733]  0.0389  0.1226   3.15
P2    S2  fpident controlled_p70     0    5391   105  0.684 [0.652,0.715] [0.613,0.759]  0.0628  0.1467   2.34
B1    S2  fpident controlled_p70   all    5391   105  0.500 [0.500,0.500] [0.500,0.500]  0.0000  0.0000      -
B2    S2  fpident controlled_p70   all    5391   105  0.660 [0.631,0.691] [0.590,0.734]  0.0601  0.1442   2.40
P2    S2  fpident full               1   12473   163  0.689 [0.677,0.701] [0.636,0.740]  0.0241  0.1036   4.30
P2    S2  fpident controlled         1    7614   125  0.657 [0.634,0.678] [0.595,0.722]  0.0436  0.1269   2.91
P2    S2  fpident controlled_p70     1    5391   105  0.663 [0.630,0.695] [0.589,0.742]  0.0653  0.1525   2.34
P2    S2  fpident full               2   12473   163  0.705 [0.693,0.717] [0.658,0.750]  0.0237  0.0918   3.87
P2    S2  fpident controlled         2    7614   125  0.669 [0.646,0.690] [0.610,0.728]  0.0436  0.1180   2.71
P2    S2  fpident controlled_p70     2    5391   105  0.668 [0.636,0.701] [0.598,0.747]  0.0655  0.1490   2.28
```

