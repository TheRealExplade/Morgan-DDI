# Correction of the Job B scope: ChEMBL-only P1 models (Job 1 design)

Research prototype, not for clinical use. Written and committed BEFORE the new result files of this job were generated. Honest
disclosure of order: the discrepancy was reported to me with numbers (71 emitted, accepted precision 0.761, clustered lower bound
0.582, naive 0.661 for the "committed CYP2D6 fit"), and before writing this file I read `models/p1-chembl-v37-api-r2-cyp2d6/` and
`models/p1-chembl-cyp2d6-v1/` enough to see that the numbers belong to a ChEMBL-only model, not to the pooled fit that Job B
covered. Nothing else of this job had been computed. No new fit is run; the P1 gate, thresholds and seeds are unchanged and no
committed code or committed file is edited (the Job B files stay as they are).

## 1. Question

Job B (`docs/reports/admissibility_intervals.md`) concluded that no admission verdict differs between the naive, Wilson and
drug-clustered intervals. Its inputs were the pooled E1 fits, the E6 CYP3A4 cells and one ChEMBL-only model (the committed
CYP3A4 `p1-chembl-v37-api-r2-cyp3a4`). It did not include the committed ChEMBL-only CYP2D6 model, which the paper and the PES
report describe. Is the Job B conclusion wrong in scope, and what are the corrected counts?

## 2. Models covered by the correction

Every **git-tracked** ChEMBL-only P1 model directory under `models/p1-chembl-*` (the committed models, as opposed to untracked
local experiments), read from its stored `evaluation.json` (scaffold split, selected family from `metadata.json`) and `metadata.json`:
`p1-chembl-cyp3a4-v1`, `p1-chembl-v37-api-r2-cyp3a4`, `p1-chembl-v37-api-r2-cyp3a4-svm`, `p1-chembl-v37-api-r2-cyp2d6`,
`p1-chembl-v37-api-r2-cyp2d6-svm`. Untracked local directories are listed and excluded, with their numbers shown for information.

## 3. Definitions (the same as the Job B protocol)

`n` = emitted count in the in-domain scaffold test panel, `p` = accepted precision, `z = 1.96`.
Naive (Wald) lower bound `p - z sqrt(p(1-p)/n)`; Wilson score lower bound; clustered lower bound = the stored drug-clustered
bootstrap (300 resamples). The gate has five conditions, evaluated as `ddi.evalh.admissibility_intervals.passes`: threshold found,
`n >= 15`, `p >= 0.75`, interval lower bound `>= 0.65`, stored clustered AP-gain lower bound `> 0`. Only the precision bound is
swapped between intervals. For each model the report lists every condition with its value, threshold and pass or fail.

## 4. Outputs

`results/admissibility_correction_models.csv` and `results/admissibility_correction_summary.json` (new files; the Job B files are
not rewritten), and a dated report `docs/reports/admissibility_intervals_correction_2026-12-07.md` that keeps the Job B numbers beside
the corrected ones and states which statement was wrong. Every table in it is generated from result files.

## 5. Not done

No model is fitted. The AP-gain condition is left as stored. The paper and the PES report are not edited; if their numbers are
wrong the report lists which, without editing them.
