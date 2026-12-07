# P1 expansion protocol: CYP2C9, CYP2C19, CYP1A2 and a CYP2D6 re-test

Status: written and committed before any E1 to E6 run. It contains no result of
any experiment named below. The only measurements it quotes are (a) the Phase 0
reproduction check of already committed work, (b) the Phase 1 store counts, and
(c) the depth-3 graph repeat diagnostic that fixes the E6 tolerance. Each is
labelled as pre-result context.

Branch `research/p1-expansion`, created from `research/p1-cyp2d6` at
`d34b82784135b2ce22c65eec97d129fc7218c26f`. Research prototype, not for clinical use.

## 1. Question

The gated property model P1 admits an enzyme only if its scaffold-split gate
passes. CYP3A4 passes. CYP2D6 trained on ChEMBL alone fails (precision lower
bound 0.582 against 0.65 on the committed split). Three questions:

1. Does adding the public Veith screen change the CYP2D6 verdict (E1), and does
   training-set size explain the original failure (E2)?
2. Do CYP2C9, CYP2C19 and CYP1A2 pass the same gate (E3 to E5)?
3. For any enzyme that passes, what does it add downstream (Phase 5)?

Every result is reported, including failures.

## 2. Fixed, not negotiable

* Gate (unchanged, `ddi.evalh.ablation_p1.gate`): a validation threshold is
  found; at least 15 emitted in-domain predictions; accepted precision at least
  0.75; lower end of the 95% drug-clustered bootstrap (300 resamples) of
  precision at least 0.65; positive lower bound on the paired AP gain over the
  descriptor baseline.
* Seeds: splits 20261120 (DDI splits, read only), models 20261123, bootstrap and
  tag-sample 0. The five scaffold-split seeds are 20261123 to 20261127.
* The four outcome definitions and every threshold in `ddi.models.domain`
  (applicability floor 0.30, near-duplicate bound 0.85) are unchanged.
* Leakage rule, unchanged (`ablation_p1.exclusion_mask`): a training compound
  that shares a Bemis-Murcko-equivalent InChIKey skeleton with, or is at
  Tanimoto 0.85 or above to, a validation or test drug is removed. Asserted in
  code; a violation raises.
* Committed results, splits and models are never edited. Existing modules
  (`graph.py`, `ablation_p1.py`, `ablation_v2*.py`, `train.py`, `evaluate.py`,
  `curate.py`) are not modified. New enzyme support is new code that calls them.
* No tuning after a number is read. If something looks wrong the run stops and
  is described.

## 3. Pre-result context

### 3.1 Phase 0 reproduction (existing code, before any new code)

Test suite: 1112 passed, 120 skipped. CYP3A4 and CYP2D6 stage-1 gate at seed
20261123 reproduce the committed numbers exactly. Stage-4 v1 re-run reproduces
all seven committed tables with maximum difference 0. Stage-4 v2 butina and
fpident cells reproduce exactly. **Stage-4 v2 S0 does not reproduce**: see 3.3.

### 3.2 Phase 1 store counts (retrieved claims; 2,106 resolved drugs; 304
characterised; 302 characterised with a usable structure)

| Enzyme | Substrate claims (drugs) | Inhibitor claims (drugs) | Inducer claims (drugs) | FDA-independent substrate drugs | Structured characterised drugs without an inhibitor claim | R-007 reach upper bound, FDA-independent substrates | R-007 reach upper bound, any retrieved substrate |
|---|---|---|---|---|---|---|---|
| CYP2C9 | 22 (16) | 20 (13) | 11 (8) | 5 | 289 | 567 | 2,348 |
| CYP2C19 | 15 (11) | 16 (12) | 8 (7) | 6 | 290 | 692 | 1,588 |
| CYP1A2 | 32 (23) | 22 (15) | 4 (3) | 11 | 287 | 1,993 | 3,709 |
| CYP2D6 | 43 (30) | 38 (26) | 1 (1) | 16 | 276 | 2,050 | 3,799 |
| CYP3A4 (stored as `CYP3A`) | 141 (113) | 64 (48) | 40 (30) | 60 | 254 | 7,605 | 12,398 |

Reach upper bound: an unordered pair of structured, characterised drugs with no
documented-interaction record, where one drug has no retrieved inhibitor claim
for the enzyme and the other has a substrate premise for it. "Undocumented"
means no record in the store, not an absence of interaction. Of 45,451 such
pairs, 23,268 have no record. No enzyme has fewer than 5 substrate claims, so
none is flagged "reach near zero".

**CYP2C9 has only 5 FDA-independent substrate drugs.** The runtime accepts only
an independent retrieved FDA substrate as the partner premise, so CYP2C9's
reach is expected to be the lowest of the five (upper bound 567 pairs, about 7%
of CYP3A4's) whatever the gate says. It is included to complete the gate table,
and its limited reach is stated here as the expectation, before any run.

### 3.3 Graph-model nondeterminism and the E6 tolerance

The stage-4 v2 S0 graph fit (D-MPNN, `graph.py`) is not repeatable in this
environment. Validation AP of the depth-3 trial, same seed 20261123, same code:

| Run | How | Depth-3 validation AP | Best epoch | Emitted when depth 3 was the selected graph | Gate |
|---|---|---|---|---|---|
| committed | stage-4 `fit` | 0.80219 | 23 | 1181 | pass |
| diagnostic 1 | full v2 S0 fit, depths 3 and 5 | 0.79382 | 23 | depth 5 won | pass |
| diagnostic 2 | full v2 S0 fit, depths 3 and 5 | 0.79325 | 30 | depth 5 won | pass |
| repeat 1 | depth 3 only (runtime override of `GRAPH_DEPTHS`, no source change) | 0.79472 | 23 | 1072 | pass |
| repeat 2 | depth 3 only | 0.79472 | 23 | 1072 | pass |
| repeat 3 | depth 3 only | 0.79543 | 23 | 1047 | pass |

Across all six depth-3 fits the validation AP runs from 0.79325 to 0.80219
(range 0.0089); the five new fits span 0.79325 to 0.79543 (range 0.0022), and
the committed value lies above all five. Where depth 3 was the selected graph
the emitted count was 1181 (committed), 1072, 1072 and 1047, and the gate
passed every time. Two of the three depth-3-only repeats were identical to each
other and the third differed, so the fit is not repeatable even run to run.
Whether the committed value reflects an earlier environment or is one draw from
this spread cannot be told from these runs.

The depth-5 trial reproduces bit for bit (validation AP 0.7950586832404841,
epoch 26) in every run. Depth 3 differs from run to run, so the committed S0
winner (depth 3) was one draw from a spread, and in all new runs depth 5 won.
The cause is not established; `index_add_` on CPU is a suspect and is not
verified. The committed numbers remain the record and are not replaced.

**E6 tolerance (fixed here, before E1 to E5):**

1. Random forest, XGBoost, RBF SVM, the descriptor baseline, the
   fingerprint ensemble and the depth-5 graph model must reproduce the committed
   CYP3A4 numbers exactly (equality of every reported field in the evaluation
   JSON, floats to full precision).
2. The depth-3 graph model is exempt from exact match. Its validation AP and the
   downstream selected-model numbers are reported with the observed minimum and
   maximum across all runs (committed plus every repeat), never as a single
   value.
3. The gate verdict (pass or fail) of each E6 cell must agree with the committed
   verdict.
4. Where the selected family differs from the committed one only because a
   depth-3 draw differed, the cell is reported as "reproduced under the
   tolerance, selection moved", with both selections shown.

**Graph-dependent verdicts.** Any gate verdict, in any experiment, whose
selected family is the graph model, or whose pass or fail would change if the
graph model were replaced by the best fingerprint family, is confirmed by 3
repeats of the same cell before it is reported. All four fits (the original
plus 3 repeats) are shown. The verdict stands only if all four agree; otherwise
it is reported as "graph-unstable" with the range, and counts as not passing
for the admission rule in section 9.

## 4. Data

### 4.1 ChEMBL

Release ChEMBL_37 (released 2026-05-01), read from the public API status
endpoint on 2026-12-04. Targets resolved through the ChEMBL API (human, single
protein), not assumed:

| Enzyme | ChEMBL target | UniProt |
|---|---|---|
| CYP2C9 | CHEMBL3397 | P11712 |
| CYP2C19 | CHEMBL3622 | P33261 |
| CYP1A2 | CHEMBL3356 | P05177 |
| CYP2D6 | CHEMBL289 | P10635 |
| CYP3A4 | CHEMBL340 | P08684 |

IC50 rows are fetched by the same fetcher (`scripts/fetch_chembl_activities.py`)
with the same standard-flag filtering as the validated r2 export, then curated
by the committed chain (`curate.assay_exclusion`, IC50 at or below 10,000 nM is
inhibitor, conflicting votes dropped). New endpoints are defined in a new module
and leave `curate.py` unchanged. No co-assayed-isoform exclusion is claimed for
the new isoforms (the committed one is specific to CHEMBL340). Row counts are
logged at every curation step: rows, accepted, eligible, labelled, positives,
negatives.

### 4.2 Veith screen

TDC `ADME` names `CYP2C9_Veith`, `CYP2C19_Veith`, `CYP1A2_Veith`,
`CYP2D6_Veith`, `CYP3A4_Veith`. Licence: the TDC dataset page lists "Dataset
License: CC BY 4.0" for all five (page accessed 4 December 2026). The files stay
outside the repository. Expected compound counts from the TDC page: CYP3A4
12,328; CYP2D6 13,130; CYP2C9 12,092; CYP2C19 12,665; CYP1A2 12,579. Source
assay: PubChem AID 1851 (NCATS), Veith et al. 2009, Nat Biotechnol
27(11):1050-1055. Each file's SHA-256 and compound count are recorded. Structures
go through the same standardiser as stage 4 (`curate.structure`,
`curate.fingerprint`); rows that fail are dropped and counted; rows sharing a
full InChIKey are merged and dropped if labels conflict; overlap with ChEMBL is
reported per enzyme and ChEMBL wins on overlap (stage-4 rule).

### 4.3 How the Veith label is derived (checked before writing this)

Looked for: whether TDC's binary label equals "AC50 at or below 10 uM". Found:
the TDC page text and the PyTDC source describe the task only as binary
inhibition classification; neither states a cut-off, a curve class rule or the
treatment of inconclusives, and the distributed file holds only `Drug_ID`,
`Drug`, `Y` with no potency. The 10 uM equivalence therefore **cannot be verified
and is not assumed.** What the primary paper reports is a qHTS to a top
concentration of about 57 uM with curve-class categories, so a Y=1 compound can
have potency between 10 and 57 uM, which the ChEMBL label calls inactive.
Empirical cross-check on the stage-4 CYP3A4 overlap: 24 structures, 5 label
disagreements (2 ChEMBL-inactive and screen-active, 3 the reverse).

### 4.4 Labelling and the mismatch risk

ChEMBL rows: committed curation and the 10 uM cut-off. Veith rows: the screen's
own binary label, no re-thresholding (none is possible). Mismatch risk, stated
in advance: the screen label is noisier against the ChEMBL definition and is
biased toward 1; time-dependent inhibitors are missed by the assay; the two
sources may differ in what an "active" compound is. This is why every pooled
model gets the source-composition check in section 7.

Data cards go under `docs/data/` (counts, hashes, licences, access dates). The
data itself is not committed.

## 5. Experiments

Pooled data means ChEMBL plus Veith-only structures, built as in stage 4.

* **E6, CYP3A4 control (first).** The new generalised code on CYP3A4: (a) the
  stage-1 ChEMBL-only gate at seed 20261123, which must match the committed
  numbers; (b) the stage-4 pooled cells S0, butina, fpident. Judged by the
  tolerance in 3.3. If it fails, stop.
* **E1, CYP2D6 pooled** (ChEMBL plus Veith) against the committed ChEMBL-only
  model (`models/p1-chembl-v37-api-r2-cyp2d6`).
* **E2, CYP2D6 data-volume curve.** The pooled table is partitioned once, with
  the committed construction and seed 20261123, so calibration, validation and
  test folds are fixed. Training-fold structures are then subsampled uniformly
  at random, without stratification, at 25, 50, 75 and 100 percent; subsample
  seeds 20261123 to 20261127 (the 100 percent point is one fit, since every seed
  gives the same set). 16 fits. The full family set is refit at each size.
  Emitted count, precision, clustered lower bound, AP gain and its lower bound,
  AUROC, AUPRC and ECE are plotted against training size. The curve is reported
  as observed; no extrapolation beyond the largest size; no threshold or gate
  change.
* **E3 CYP2C9, E4 CYP2C19, E5 CYP1A2.** Pooled if ChEMBL has at least 500
  labelled structures with at least 75 positives and 75 negatives (fixed here,
  before any count is read, so that a ChEMBL-only slice of the test fold can be
  scored at all); otherwise Veith only, and the report says so. A
  Veith-only enzyme has no ChEMBL slice, so the source-composition check reduces
  to the screen alone and any pass is labelled "screen-only".
* **Order.** E6, then CYP2D6 (E1, E2), then CYP1A2 (E5), then CYP2C19 (E4), then
  CYP2C9 (E3) last.

## 6. Model families and selection

Exactly the stage-4 set, code unchanged: descriptor logistic baseline (never a
winner, kept as the paired-AP baseline), random forest, XGBoost, RBF SVM, the
directed message-passing network (`GraphClassifier`, depths 3 and 5), and the
mean ensemble of the two best fingerprint families. Hyperparameters as
committed; no new tuning. Within a family and across families the choice is made
on validation data only (raw validation AUPRC within a family; in-domain
validation AUPRC for the winner, with the committed tie rules). Calibration and
threshold are the committed ones. Test scores are computed once, after the
winner, calibrator and threshold are frozen.

## 7. Evaluation per enzyme

1. The committed gate on the scaffold test fold at seed 20261123.
2. Five scaffold splits, seeds 20261123 to 20261127, in two variants: **all
   seeds varying together**, and **split only** (model, calibrator and bootstrap
   seeds fixed at 20261123).
3. Reported for every run: emitted count, accepted precision, clustered lower
   bound, paired AP gain and its lower bound, AUROC, AUPRC, ECE, selected family,
   validation threshold, hashes of inputs.
4. **Source-composition check for every pooled model:** metrics on ChEMBL rows
   alone and on screen rows alone (same frozen family, calibrator and
   threshold), and the share of the test fold that is screen data. A pass that
   does not hold on the ChEMBL rows alone (ChEMBL-row emitted precision under
   0.75, or fewer than 15 ChEMBL-row emissions) is labelled "pass driven by screen
   rows".
5. Highest remaining held-out similarity is recorded wherever the leakage rule
   is applied.
6. Figures: gate intervals per enzyme and split; the E2 volume curve;
   ChEMBL-only against screen-only precision.

Per-run metadata records the CPU model, logical core count, `torch` thread count
and the `N_THREADS` constant, the `torch` version and build configuration,
Python and package versions, the git SHA, input and output hashes, every seed,
and wall time. Hardware was not recorded for the committed runs.

## 8. Downstream checks (admitted enzymes only)

Accepted predicted claims; applicability-domain share; reach (undocumented pairs
a rule can act on) before and after; the A9-against-A8 comparison with the same
leakage-safe retraining per cold-start grouping (butina, fpident), three seeds,
lift intervals against base rate. Same stage-2 and stage-3 code, generalised
without changing CYP3A4 behaviour. Output is artefacts and a dry-run report. No
new premise is activated in the production store without a separate instruction.

## 9. Decision rules, written in advance

* **Admitted**: the committed gate passes on the committed split (seed
  20261123) and on at least 4 of the 5 splits in the split-only variant, with
  every graph-dependent verdict stable under section 3.3.
* **Split-dependent**: passes on the committed split only.
* **Not admitted**: anything else, reported with the exact numbers.
* A pooled pass that fails the ChEMBL-row check in section 7 item 4 is reported
  as admitted-by-gate and labelled "pass driven by screen rows".

These words describe how the result is worded. They do not change the gate.

## 10. Time estimates and stop rules

Estimates from the stage-4 CYP3A4 fits (S0 1,164 s, butina 794 s, fpident 691 s
for 18,827 structures):

| Phase | Estimate |
|---|---|
| 3 data (fetch, pooling, cards) | 3 h |
| E6 | 4 h |
| E1 | 3 h |
| E2 (16 fits) | 6 h |
| E3, E4, E5 (each: 1 + 5 + 5 fits, plus graph repeats) | 5 h each |
| 5 downstream, per admitted enzyme | 3 h |
| 6 regression and tests | 2 h |

If any phase exceeds 2 times its estimate, work stops and the finished part is
reported. Unfinished enzymes are reported as pending, not rushed.

## 11. Commit hygiene

Commits are made as the repository's existing identity with no co-author,
generated-by or session lines. Not pushed. Not committed: DrugBank, Stockley's
text, raw ChEMBL dumps, the Veith files. Model weights and evaluation JSON for
new enzymes follow the CYP3A4 and CYP2D6 convention exactly: the repository
commits `model.joblib`, `evaluation.json`, `metadata.json`, `curation.json`,
`model_comparison.csv` and the two PNGs under `models/p1-chembl-v37-api-r2-*`,
and gitignores `data/raw/`. Training arrays are not committed.
