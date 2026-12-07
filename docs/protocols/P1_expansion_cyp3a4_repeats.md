# CYP3A4 split-only and all-vary repeats: protocol (Job 2 design)

Research prototype, not for clinical use. Written and committed BEFORE any fit of this job and before any result of it was seen.
If a definition changes after results are seen, the report says so and keeps both versions. The P1 gate, its thresholds, the seeds
and the admission rule of `docs/protocols/P1_expansion.md` (SHA-256 `0350cb4582ba9aee8de16f0cd8800c49532cfbfdaeb78714213abdf0b9779a39`)
are unchanged, and no committed code is edited.

## 1. Question

For CYP2D6, CYP1A2, CYP2C9 and CYP2C19 the pooled P1 gate was run on the committed split, four split-only splits and four
all-vary splits, with three graph repeats for every graph-dependent verdict (E1, E3 to E5). CYP3A4 had only the committed split
and the three E6 control cells. This job runs the same cells for CYP3A4 so that its admission can be stated under the same rule.

## 2. Same runner, same data, same repeats

* Runner: `python -m ddi.evalh.p1_expansion e1 cyp3a4` (the committed E1 runner; `ENZYMES["cyp3a4"]` already exists). No code is edited.
* Cells (`plan()`): the committed split (variant `both`, seed 20261123), split-only seeds 20261124 to 20261127 (variant `split`) and
  all-vary seeds 20261124 to 20261127 (variant `all`): nine distinct fits.
* Repeats: every graph-dependent verdict gets `REPEATS = 3` further fits (four fits must agree, otherwise graph-unstable, which
  counts as not passing). A fit is graph-dependent if the selected family is the graph model or the verdict changes without it
  (`audit.graph_dependent`).
* Data: `pool(ENZYMES["cyp3a4"])`. The pooled table was checked, before this protocol, to be identical to the committed stage-4
  pooled table that E6 reproduced (`pool_stage4`): same 18,827 structures, labels, origins, order and fingerprints.
  ChEMBL input and Veith file hashes are those of `ENZYMES["cyp3a4"]` and are recorded in every fit.
* At most three fits at once (the runner's own cap), no change of thread settings. Per-fit JSON files are resumable under
  `.cache/p1_expansion/cyp3a4/runs/`.

## 3. How each seed is injected (exactly, as in the committed `fit_cell`)

`ddi.evalh.p1_expansion.fit_cell(enz, "S0", P, run, seed=s, variant=v)` sets the module constant `ddi.property_ml.evaluate.SEED = s`
before `E.partition` (the scaffold split uses `s`). Then:

* variant `split`: `E.SEED` is reset to 20261123 after the partition, so the model, calibrator and inner-CV seeds stay at the
  committed value, and the graph model's seed stays at its default;
* variant `all`: `E.SEED` stays `s` (estimators, calibrator, inner CV, bootstrap) and `_seed_graph(s)` gives the graph model seed
  `s`, by subclassing `GraphClassifier` for the duration of the fit and restoring it afterwards;
* variant `both` is the committed seed for everything (the two variants coincide at 20261123, so it is run once and counted in both).
* Graph repeats of a cell re-run the same call with the same seeds; the depth-3 graph model is not bit-for-bit repeatable, which is what
  they measure.

## 4. Test required by the protocol

With the committed seed the runner reproduces the committed CYP3A4 result: the `both:20261123` fit and the E6 `S0` fit (same call) agree in
selected family, gate verdict and, for non-graph families, emitted count; for a graph-selected cell the emitted count is not required
to be identical, because the depth-3 graph model is not bit-for-bit repeatable (E6 documented 1,187 against the committed 1,181), so the
difference is reported and bounded by 1 percent of the committed emitted count. The committed ChEMBL-only CYP3A4 result is reproduced
exactly by the E6 stage-1 re-run (`differences = []` in `results/p1_expansion_e6_summary.json`), and the test asserts that too.

## 5. What is reported, per cell

Emitted count, precision, drug-clustered lower bound (the stored 300-resample bootstrap), the naive (Wald) and Wilson lower bounds
(definitions of `docs/protocols/admissibility_intervals.md`), the gate verdict with the failed conditions, graph-dependence and the
four-fit stability, the ChEMBL-row and screen-row precision of the emitted structures, and baselines beside the headline numbers:
the in-domain test prevalence (the precision of an always-positive rule), the descriptor family's in-domain AP, accepted precision
and emitted count at its own threshold, and the selected family's in-domain AP minus the descriptor's.

Labels, by the committed admission rule (`admission`): **admitted** / **split-dependent** / **not admitted**; a cell that is
graph-dependent and whose four fits disagree is **graph-unstable** (not passing); a pass is **driven by screen rows** if the ChEMBL rows
alone are under precision 0.75 or under 15 emitted on the committed fold (in the control re-run they were: 0.696 on 372 emitted).

## 6. Admissibility table

`results/admissibility_intervals_v2_*` (new files; the Job B and correction files are not rewritten): the Job B analysis re-run with the
CYP3A4 E1 cells added, so that CYP3A4 has three kinds of cell (committed, split-only, all-vary), plus the control cells and the
committed ChEMBL-only model.

## 7. Not done / limits

No other enzyme is re-run. Graph repeats are three per graph-dependent cell. CYP3A4's earlier admission in the capstone review was by
the stage-4 pooled result and not by this rule; both are reported, not merged. Per-run JSON files stay local (not committed); the
numbers in the report come from the committed CSV and from a baseline CSV generated from them.
