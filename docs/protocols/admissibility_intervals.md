# Naive, Wilson and drug-clustered intervals in the P1 admission verdicts: protocol (Job B)

Research prototype, not for clinical use. Written and committed BEFORE any number of this job was computed and before any result
of it was seen. If a definition changes after results are seen, the report says so and keeps both versions. The gate, its
thresholds, the seeds and the admission rule of `docs/protocols/P1_expansion.md` are not changed. No model is fitted: this is a
re-analysis of fits that already exist.

## 1. Question

The committed P1 gate requires, among other things, that the lower bound of the precision interval is at least 0.65. That bound
is a drug-clustered bootstrap (300 resamples, `BOOTSTRAPS = 300`). If a naive binomial interval, or a Wilson interval, had been
used instead, would the verdict differ for any fit, any cell, or any enzyme, and how many models would have been admitted by
the naive interval that the clustered interval does not admit?

## 2. Inputs (all committed; nothing re-fitted)

1. `results/p1_expansion_e1_<enzyme>_runs.csv` for CYP2D6, CYP2C9, CYP2C19, CYP1A2: one row per fit, with `variant`
   (`both` = committed split; `split` = split-only; `all` = all-vary), `seed`, `rep` (0 = first fit, 1 to 3 = graph repeats),
   `emitted`, `precision`, `precision_lower` (the clustered bound, 300 resamples), `ap_gain_lower`, `gate_pass`,
   `graph_dependent`, `threshold`.
2. `results/p1_expansion_e6_cells.csv`: the CYP3A4 control cells S0, butina and fpident, each with its repeats, same fields.
3. The committed CYP3A4 ChEMBL-only model's scaffold gate (`models/p1-chembl-v37-api-r2-cyp3a4/evaluation.json`, the family it
   selected): emitted count, precision, clustered precision bound, AP-gain bound, from the stored in-domain test panel.

"Every cell that has a gate verdict" means every row of these three sources: the committed split, the four split-only splits and
the four all-vary splits for each of the four expansion enzymes, with every graph repeat, and the three CYP3A4 control cells,
plus the committed CYP3A4 model. CYP3A4 has no split-only or all-vary repeats; those cells are reported as **not done**, not
imputed.

## 3. Definitions

Let `n` = emitted count, `p` = precision, `k = round(p * n)`, `z = 1.96` (95 percent, two-sided).

* **Naive binomial interval** (normal approximation, Wald): lower bound `p - z * sqrt(p * (1 - p) / n)`. When `p = 1` it is
  degenerate (`lower = 1`); this is reported and counted as the interval gives it.
* **Wilson score interval**: lower bound `(p + z^2/(2n) - z * sqrt(p(1-p)/n + z^2/(4 n^2))) / (1 + z^2/n)`.
* **Drug-clustered bootstrap**: the stored `precision_lower` (whole chemical groups resampled, 300 resamples), unchanged.
* **Fit verdict under an interval**: pass iff all of: a threshold was found (`n > 0`), `n >= 15`, `p >= 0.75`,
  `lower(interval) >= 0.65`, and the stored clustered AP-gain lower bound is above 0. Only the precision bound is swapped; the
  AP-gain condition has no binomial counterpart and is left as stored. For the clustered interval this must reproduce every
  stored `gate_pass`; the job stops and reports if any fit does not reproduce (a check, not an assumption).
* **Cell verdict**: as in `ddi.evalh.p1_expansion.verdicts`: the first fit's verdict, and for graph-dependent cells all four fits
  must agree (otherwise `graph-unstable`, counted as not passing).
* **Enzyme label**: `ddi.evalh.p1_expansion.admission` applied to the recomputed cell verdicts (admitted / split-dependent /
  not admitted), with the screen-row wording unchanged.
* **Wrongly admitted by the naive interval**: a fit, cell or enzyme that passes (or is admitted) under the naive interval and
  does not under the clustered one. The same count is given for Wilson, and the reverse direction (passes under clustered, not
  under the other interval) is reported too.

## 4. Outputs

`results/admissibility_intervals_fits.csv` (one row per fit: the three lower bounds and three verdicts),
`results/admissibility_intervals_cells.csv`, `results/admissibility_intervals_summary.json` (counts per enzyme and overall) and the
report `docs/reports/admissibility_intervals.md`, whose tables are generated from those files.

## 5. Not done / limits

The naive and Wilson intervals ignore that structures of one chemical group are not independent; that is the point of the
comparison, and it is stated, not corrected. The clustered bound is a bootstrap and carries its own simulation noise (300
resamples), which is not quantified here. The AP-gain condition is not re-derived under a binomial interval. CYP2D6's
ChEMBL-only model and the E2 sub-study fits are not part of this job. No new fit is run.
