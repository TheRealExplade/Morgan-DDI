# P1 r2 — exploratory diagnostics and the SVM comparison row

**EXPLORATORY. NOT GATE-CHANGING.** The gate, threshold rule and candidate
grid were not altered to produce anything here. The **primary** verdicts are
the default-grid runs committed in `models/p1-chembl-v37-api-r2-cyp3a4/` and
`models/p1-chembl-v37-api-r2-cyp2d6/`: **CYP3A4 PASSES**, **CYP2D6 FAILS** on
the bootstrap precision lower bound (0.582 < 0.65). Those are unchanged by
everything below, and were recorded before any of it was run.

Data: the validated r2 fetch (ChEMBL_37, 2026-11-25). Reproduce with
`scripts/p1_diagnostics/`.

## (a) CYP3A4 down-sampled to CYP2D6's size and prevalence

4,233 structures, 1,093 positives (prevalence 0.2582), 5 seeds, scaffold split.

| Seed | emitted | accepted precision | bootstrap lower | AUROC | Gate |
|---|---|---|---|---|---|
| 0 | 89 | 0.7303 | 0.6112 | 0.7657 | FAIL |
| 1 | 34 | 0.8529 | 0.7308 | 0.7639 | pass |
| 2 | 24 | 0.9583 | 0.5000 | 0.8123 | FAIL |
| 3 | 149 | 0.7852 | 0.7091 | 0.8349 | pass |
| 4 | 63 | 0.7778 | 0.6062 | 0.7809 | FAIL |
| median | 63 | 0.7852 | **0.6112** | 0.7809 | **3/5 FAIL** |

CYP3A4 passes the gate comfortably at full size (bootstrap lower 0.8159) and
fails it in 3 of 5 seeds at CYP2D6's size and prevalence. CYP2D6's observed
0.582 lies inside the range this produces (0.500–0.731). So CYP2D6's gate
failure is substantially a **power** effect of sample size and prevalence, not
evidence that CYP2D6 is an intrinsically harder endpoint. Five seeds is thin;
the direction is nonetheless consistent.

## (b) Restricted to a structured human assay organism

| Label | labelled → restricted | emitted | accepted precision | bootstrap lower | AUROC | AUPRC |
|---|---|---|---|---|---|---|
| CYP3A4 | 6,527 → 6,513 | 109 | 0.9541 | 0.9016 | 0.8386 | 0.8176 |
| CYP2D6 | 4,233 → 4,232 | 126 | 0.8095 | 0.7144 | 0.8447 | 0.7513 |

**This diagnostic does not support a conclusion, and the reason is the finding.**
The restriction removes 14 CYP3A4 structures and 1 CYP2D6 structure (0.2% and
0.02%), because `curate()`'s `assay_species_unverified` rule already enforces
human-organism evidence at row level. Yet the metrics move substantially
(CYP3A4 emitted 262 → 109). Removing even one structure changes the index
array and reshuffles `StratifiedGroupKFold` entirely, so the movement is
dominated by split reshuffling, not by the restriction. Taken literally
CYP2D6 would pass here; that reading is not defensible, and (a) independently
shows how volatile these metrics are to resampling.

## (c) Interval method on the CYP2D6 emitted set — descriptive

n = 71 emissions, 54 correct, precision 0.7606.

| Method | 95% interval | lower | vs gate ≥ 0.65 |
|---|---|---|---|
| Naive binomial | [0.6613, 0.8598] | 0.6613 | PASS |
| Wilson | [0.6496, 0.8448] | 0.6496 | FAIL (by 0.0004) |
| Clustered bootstrap (the gate's) | [0.5820, 0.8849] | 0.5820 | FAIL |

The clustered lower bound sits 0.0793 below naive and 0.0676 below Wilson.
The verdict therefore turns on the clustering correction: treating the 71
emissions as independent would have passed, and Wilson is a rounding error
from the threshold. Accounting for chemical-group correlation — correct, since
near-duplicate scaffolds are not independent evidence — costs about 0.08 and
decides the outcome. With (a), the picture is coherent: a power failure driven
by few emissions clustered in chemical space, not evidence that the accepted
calls are wrong.

## SVM comparison row

Fourth family via `--families`, into `-svm` directories. Validation-only
selection, gate unchanged, `probability=False` with `decision_function` routed
through the existing sigmoid calibration.

### CYP3A4 — winner `rbf_svm`, gate PASS

| Family | emitted | acc. prec. | boot. lower | AP-gain lower | AUROC | AUPRC | ECE |
|---|---|---|---|---|---|---|---|
| descriptor | 81 | 0.7654 | 0.5170 | — | 0.6833 | 0.6072 | 0.1182 |
| random_forest | 262 | 0.8855 | 0.8159 | 0.1289 | 0.8513 | 0.8274 | 0.0533 |
| xgboost | 234 | 0.8846 | 0.8203 | 0.1080 | 0.8301 | 0.8044 | 0.0456 |
| rbf_svm | 293 | 0.8532 | 0.7890 | 0.1264 | 0.8477 | 0.8247 | 0.0401 |

### CYP2D6 — winner `xgboost`, gate FAIL

| Family | emitted | acc. prec. | boot. lower | AP-gain lower | AUROC | AUPRC | ECE |
|---|---|---|---|---|---|---|---|
| descriptor | 0 | — | 0.2677 | — | 0.7321 | 0.4657 | 0.0661 |
| random_forest | 84 | 0.7381 | 0.5866 | 0.0952 | 0.8258 | 0.6625 | 0.0519 |
| xgboost | 71 | 0.7606 | 0.5820 | 0.0770 | 0.8001 | 0.6390 | 0.0552 |
| rbf_svm | 88 | 0.7614 | **0.6302** | 0.0844 | 0.8303 | 0.6579 | 0.0498 |

SVM has the best bootstrap lower bound of any CYP2D6 family (0.6302), still
short of 0.65, and did not win selection (validation AUPRC 0.7604 against
xgboost's 0.7710), so the gate is read off xgboost and still fails. Adding
SVM does not rescue CYP2D6.

### SVM across all three settings, both labels

| setting | label | scope | AUROC | AUPRC | accepted precision | emitted |
|---|---|---|---|---|---|---|
| compound | cyp3a4 | all | 0.8522 | 0.7744 | 0.7778 | 459 |
| compound | cyp3a4 | in_domain | 0.8575 | 0.7849 | 0.7778 | 459 |
| scaffold | cyp3a4 | all | 0.8389 | 0.8068 | 0.8532 | 293 |
| scaffold | cyp3a4 | in_domain | 0.8477 | 0.8247 | 0.8532 | 293 |
| patent_source | cyp3a4 | all | 0.6583 | 0.6016 | 0.5156 | 64 |
| patent_source | cyp3a4 | in_domain | 0.5640 | 0.4440 | 0.5156 | 64 |
| compound | cyp2d6 | all | 0.8598 | 0.7656 | 0.8169 | 142 |
| compound | cyp2d6 | in_domain | 0.8670 | 0.7813 | 0.8169 | 142 |
| scaffold | cyp2d6 | all | 0.8099 | 0.6221 | 0.7614 | 88 |
| scaffold | cyp2d6 | in_domain | 0.8303 | 0.6579 | 0.7614 | 88 |
| patent_source | cyp2d6 | all | 0.5131 | 0.2258 | 0.3333 | 3 |
| patent_source | cyp2d6 | in_domain | 0.5528 | 0.2454 | 0.3333 | 3 |

`patent_source` collapses for both labels, as it does for the other families:
CYP3A4 in-domain AUROC 0.5640, CYP2D6 0.5528 on a 3-emission test fold. No
transfer claim is supportable from it.

### Paired in-domain AP against each run's winner, 300 clustered draws

| Comparison | Δ AP 95% CI | |
|---|---|---|
| CYP3A4: random_forest − rbf_svm | [−0.0157, +0.0215] | spans 0 |
| CYP3A4: xgboost − rbf_svm | [−0.0462, +0.0033] | spans 0 |
| CYP3A4: descriptor − rbf_svm | [−0.2878, −0.1264] | excludes 0 |
| CYP2D6: random_forest − xgboost | [−0.0150, +0.0675] | spans 0 |
| CYP2D6: rbf_svm − xgboost | [−0.0300, +0.0822] | spans 0 |
| CYP2D6: descriptor − xgboost | [−0.2658, −0.0770] | excludes 0 |

**No ranking claim among the three fingerprint families.** Every pairwise CI
spans zero on both labels: random forest, XGBoost and RBF SVM are
statistically indistinguishable here, and which one wins selection is decided
by validation-AUPRC margins near 0.01 that the test CIs cannot resolve. The
only separation that survives is all three beating the descriptor baseline,
which is clear on both labels.
