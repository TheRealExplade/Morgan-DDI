# Naive, Wilson and drug-clustered intervals in the P1 admission verdicts (Job B)

Research prototype, not for clinical use. Design: `docs/protocols/admissibility_intervals.md`, committed before any number was computed (SHA-256 `fe12f7e5d7eeea0e876292f47c4a1b88e245dd4c1dfcfeb3b75edfc742d70d95`). Re-analysis of committed fits only; no model was fitted. Every table below is generated from `results/admissibility_intervals_*`.

## Per enzyme

| Enzyme | Fits | Cells | Fits passing: naive / Wilson / clustered | Cells passing: naive / Wilson / clustered | Cells passing under naive or Wilson, not clustered | Label: naive / Wilson / clustered |
|---|---|---|---|---|---|---|
| CYP3A4 | 10 | 4 | 10 / 10 / 10 | 4 / 4 / 4 | 0 / 0 | not applicable (no repeats; not done) |
| CYP2D6 | 24 | 9 | 19 / 19 / 19 | 7 / 7 / 7 | 0 / 0 | split-dependent / split-dependent / split-dependent |
| CYP2C9 | 30 | 9 | 26 / 26 / 26 | 8 / 8 / 8 | 0 / 0 | admitted / admitted / admitted |
| CYP2C19 | 36 | 9 | 31 / 31 / 31 | 7 / 7 / 7 | 0 / 0 | admitted / admitted / admitted |
| CYP1A2 | 24 | 9 | 24 / 24 / 24 | 9 / 9 / 9 | 0 / 0 | admitted / admitted / admitted |

## Where the verdict differs

* Fits that pass under the naive interval and not under the clustered one: **0**; under Wilson: **0**.
* Cells (graph repeats included): naive **0**, Wilson **0**.
* Enzymes admitted by the naive interval but not by the clustered one: **0** (none); by Wilson: **0**. Admitted under all three: CYP2C9, CYP2C19, CYP1A2.
* The clustered verdict reproduces the stored gate for every one of the 124 fits (checked).

## How the bounds relate

| Comparison | Smallest | Median | Largest |
|---|---|---|---|
| clustered lower bound minus naive lower bound | -0.0416 | -0.0103 | -0.0007 |
| clustered lower bound minus wilson lower bound | -0.0387 | -0.0086 | 0.0010 |

The fits closest to the 0.65 precision bound among those that meet every other condition:

| Enzyme | Cell | Rep | Emitted | Precision | Naive lower | Wilson lower | Clustered lower | Clustered minus 0.65 |
|---|---|---|---|---|---|---|---|---|
| CYP2D6 | split:20261124 | 0 | 313 | 0.751 | 0.703 | 0.700 | 0.661 | 0.011 |
| CYP2D6 | all:20261124 | 3 | 308 | 0.782 | 0.736 | 0.733 | 0.702 | 0.052 |
| CYP2D6 | both:20261123 | 0 | 258 | 0.767 | 0.716 | 0.712 | 0.709 | 0.059 |
| CYP2C9 | split:20261124 | 0 | 330 | 0.779 | 0.734 | 0.731 | 0.713 | 0.063 |
| CYP2C9 | split:20261124 | 1 | 330 | 0.779 | 0.734 | 0.731 | 0.713 | 0.063 |
| CYP2C9 | split:20261124 | 2 | 330 | 0.779 | 0.734 | 0.731 | 0.713 | 0.063 |

## What this shows

* In these 124 fits the choice of precision interval changed no fit, cell or enzyme verdict.
* The interval matters for the single precision-bound condition: 5 of the 14 failing fits have a clustered lower bound under 0.65 where the naive bound is at or above 0.65. Each of them also fails another condition (the 0.75 precision floor, the 15-emission floor or the AP-gain bound), so no verdict flips.
* The naive bound is more lenient than the clustered one by 0.001 to 0.042 here, and the tightest passing fit is within 0.011 of the 0.65 bound under the clustered interval, so a slightly different fold could flip it. This is a statement about these fits, not a claim that the interval does not matter.

## Not done and limits

* CYP3A4: no split-only or all-vary repeats exist, so those cells are not done. Its three control cells and its committed ChEMBL-only model are included.
* The AP-gain condition was left as stored (it has no binomial counterpart).
* The 300-resample bootstrap noise of the clustered bound is not quantified.
* Graph-dependent verdicts keep the four-fit agreement rule; graph-unstable cells count as not passing under every interval.
* Split-dependent, graph-unstable and screen-driven labels are carried from the P1 expansion report unchanged; this job does not alter them.
