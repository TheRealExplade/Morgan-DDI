# EXPERIMENTAL GAP ANALYSIS — Morgan-DDI

**Date:** 2026-12-05
**Companion to:** `BASELINE_AUDIT.md`, `LITERATURE_REVIEW.md`
**Purpose:** record the experimental evidence that exists today, state precisely what it does and does not establish, and specify the missing experiments that would decide the project's central hypothesis.

Every experiment below was located in the repository and, where stated, verified against the committed artifact. No result is inferred, predicted, or attributed to work not yet done.

---

## 1. Experiment inventory

**Status key:** COMPLETE = run, artifact committed, verified by me. REPORTED = artifact committed, not independently re-verified in this audit. PARTIAL = run but not reported in a results document. UNVERIFIED = claimed to exist but not confirmable from this machine.

### 1.1 Pairwise interaction prediction (P2)

| Experiment | Model | Dataset | Configuration | Metrics | Status |
|---|---|---|---|---|---|
| P2 main run (run 1) | XGBoost, ECFP4 bits+counts + descriptors, order-invariant | DDInter 2.0; `splits/v1`; 1,510 drugs, 203,414 documented pairs | radius 2, max_depth 6, lr 0.1, `hist`/`QuantileDMatrix`, early stopping on val AUPRC; 3 seeds; degree-matched training negatives; exhaustive test negatives | S0/controlled AUROC 0.748 (butina) / 0.773 (fpident); S1/controlled 0.674 / 0.735; S2/controlled 0.625 / 0.681. Marginal clustered CIs on every row | **COMPLETE** — verified `results/p2_results_v1.csv`, `p2_paired_v1.csv` |
| P2 paired deltas vs B1 | — | same | n_boot 1000, drug-level clustered paired bootstrap | **S0/controlled butina: −0.048 [−0.080, −0.017]; −0.056 [−0.087, −0.026]; −0.045 [−0.076, −0.015]** (seeds 0/1/2). Negative in all 18 S0 cells; interval below zero in all 12 `full`+`controlled` cells | **COMPLETE** — verified exactly against `results/p2_paired_v1.csv` |
| P2 paired deltas vs B2 | — | same | same | S1/controlled negative in all 6 cells, 5 of 6 excluding zero. S0: P2 *clears* B2 (+0.055 to +0.247, all 18 intervals exclude zero) | **REPORTED** — `results/p2_paired_v1.csv` |
| P2 vs SETBIT (run 2) | — | same | size control = sum of both drugs' ECFP4 set bits | P2 clears SETBIT in **all 108 cells**; smallest lower bound +0.0032; S0/controlled +0.210 / +0.234 | **REPORTED** — `results/p2_setbit_paired_run2_v1.csv` |
| P2 abstention | — | same | domain threshold: `min(max_train_tanimoto(a), max_train_tanimoto(b)) < 0.3` | **S0: 0.0000, min & median pair Tanimoto = 1.0.** S1 butina 0.3437 / fpident 0.2701. S2 butina 0.5731 / fpident 0.4689. Identical across 3 seeds | **COMPLETE** — verified `results/p2_abstention_v1.json` |
| P2 calibration | — | same | ECE, 10 equal-width bins + reliability curve | `results/p2_calibration_v1.json` | **REPORTED** |
| P2 hyperparameter sweep | — | validation fold only | radius ∈ {2,3}, max_depth ∈ {4,6}, lr ∈ {0.1,0.3}; bit length deliberately not swept | Chosen: radius 2, depth 6, lr 0.1, mean val AUPRC 0.387788 | **COMPLETE** — verified `results/p2_chosen_config.json`, `p2_sweep_v1.csv` |

### 1.2 Baselines and controls

| Experiment | Model | Dataset | Configuration | Metrics | Status |
|---|---|---|---|---|---|
| B1 degree baseline | sum of the two drugs' **training** degrees (no chemistry) | `splits/v1`, exhaustive test | per-label degree; `degree_train` only, never `degree_full` | **S0/controlled 0.795464 (butina) / 0.807179 (fpident); S1/controlled 0.733586 / 0.7494; S2 exactly 0.500 [0.500, 0.500] in all 6 rows** | **COMPLETE** — verified `results/baselines_ci_v1.csv` |
| B2 nearest-analogue transfer | label transferred from most similar training drug pair | same | second-best-analogue fallback on S0 | S1/fpident/full 0.776227; edges out B1's 0.768737 there | **REPORTED** — `results/baselines_ci_v1.csv` |
| SETBIT size control | sum of both drugs' ECFP4 set-bit counts | same | all settings | `results/p2_setbit_run2_v1.csv` | **REPORTED** |
| CLSDEG class-popularity control | mean training degree of drugs sharing each endpoint's ATC class; **no interaction labels** | RxClass ATC | S1/S2 only (redundant with B1 on S0) | S2 all-pairs 0.648–0.713 | **REPORTED** — `results/clsdeg_v1.csv`, `reports/group_routes_table.md` |
| E2 sampler diagnostic | B1 scoring training positives vs their matched negatives (chance = 0.5) | training folds | per degree decile | **deciles 1–6: 0.4905–0.5073; d7 0.524–0.548; d8 0.6149–0.6465; d9 0.7127–0.7828** | **COMPLETE** — printed by `tests/test_negatives.py` during my run; `results/b1_sampler_check_v1.csv` |
| Naive vs clustered bootstrap width | — | — | `assert_clustered_is_wider` + `make bootstrap-widths` | Clustered interval wider; assertion is a build gate | **REPORTED** — `reports/bootstrap_widths.md` |

### 1.3 Property prediction (P1)

| Experiment | Model | Dataset | Configuration | Metrics | Status |
|---|---|---|---|---|---|
| P1 era 1 — FDA universe | fingerprint classifier | 227 FDA-characterised drugs (60 CYP3A substrates, 45 inhibitors) | 8 strata; domain filter on/off | **Size-only control equals or beats P1 in 8 of 8 strata** (beats 6, ties 2). No stratum beats nearest-analogue with a paired interval excluding zero. Median nearest neighbour Tanimoto 0.282; only 102/227 have any neighbour ≥ 0.3. Fixed 0.3 threshold abstains on 67% of test drugs | **REPORTED** — `reports/p1_cyp3a.md` |
| P1 era 2 — CYP3A4, ChEMBL | RF / XGBoost / descriptor-logistic | ChEMBL v37, target CHEMBL340; 12,326 rows, 9,921 compounds, 2,801 assays | IC50, cutoff 10,000 nM; grouped folds; train 3,874 / cal 626 / val 671 / test 1,356 | **compound split: RF AUROC 0.8495, AUPRC 0.7966, ECE 0.040; descriptor 0.6699/0.5761. AP gain [+0.157, +0.288]** | **COMPLETE** — verified `models/p1-chembl-v37-api-r2-cyp3a4/model_comparison.csv` |
| P1 era 2 — scaffold split | same | same | Bemis-Murcko scaffold-disjoint | RF AUROC **0.8449**, AUPRC 0.8111; AP gain [+0.145, +0.279] | **COMPLETE** — verified |
| **P1 era 2 — `patent_source` split** | same | same | **source-disjoint (hardest)** | **RF AUROC 0.6507 vs descriptor 0.7057; AP gain [−0.110, +0.091] — spans zero. In-domain RF 0.6130 vs descriptor 0.7229** | **PARTIAL — run and committed, but not reported in `reports/RESULTS.md` or `docs/REPORT.md`** |
| P1 era 2 — CYP2D6 | RF / XGBoost / descriptor | ChEMBL v37, 2,542/418/445/828 | as above | compound split: RF AUROC 0.8877, AUPRC 0.7995; descriptor 0.7476/0.4888 | **COMPLETE** — verified |
| P1 admission gate, multi-seed | — | same | 5 pre-specified criteria; seeds 20261123–27 fixed in advance, none dropped | **CYP3A4 passes 5/5** (precision 0.752–0.885, lower 0.688–0.816). **CYP2D6 passes 1/5** — 3 fail on precision lower bound, 1 emits nothing at all | **COMPLETE** — verified `results/p1-gate-multiseed/SUMMARY.md` |
| P1 gate AP-gain, 20 runs | — | same | 300 clustered bootstrap resamples of whole chemical groups | CYP3A4 AP gain 0.126–0.240, lower bound > 0 on 10/10. CYP2D6 0.152–0.235, lower bound > 0 on 10/10. **Determinism verified: all 20 runs reproduce committed `per_seed.csv`** | **COMPLETE** — verified `results/p1-gate-gain/SUMMARY.md` |
| SVM variants | SVM | same | — | `models/p1-chembl-v37-api-r2-{cyp3a4,cyp2d6}-svm/` | **REPORTED**, not in any results doc |

### 1.4 Rule engine and mechanistic route

| Experiment | Dataset | Configuration | Metrics | Status |
|---|---|---|---|---|
| R1 rule inventory | Stockley's 9th ed. ch.1 (+ ch.12, ch.19) | 19 transcribed rules | **3 active** (R-004, R-007, R-008); 15 draft (premise fields unpopulated); 5 blocked (inexpressible in the contract); 1 closed | **COMPLETE** — `rules/pk_rules.v1.yaml`, `reports/RESULTS.md` §1.1 |
| R2 reach, Path B | 304 characterised drugs, 285 in the DDInter graph, 23,569 undocumented pairs | risk finding = ≥1 finding not annotated as intended | **1,525/17,983 (8.5%)** where DDInter covers both; **949/5,586 (17.0%)** where it does not; 2,474/23,569 (10.5%) overall | **REPORTED** — `reports/r2_reach.md` |
| R2 reach, Path A | 22,487 documented pairs | corroboration only | 7,852/22,487 (34.9%) | **REPORTED** |
| R2 odds ratios | harness test pairs, both drugs characterised | Mantel-Haenszel OR within B1 deciles (R2 has no AUROC — it makes no claim when silent) | All 8 S0/S1 intervals exclude 1: OR 4.88–8.41 on 83–1,820 fired pairs. S2 too small to read | **REPORTED** — `reports/group_routes_table.md` |
| R2 × DDInter mechanism concordance | 22,487 documented pairs | — | R-007: 79.6% labelled "metabolism" (base 49.7%) on 5,145 pairs. R-008: 87.5% on 2,763. R-004 contrast: absorption 0.297 vs 0.030, excretion 0.185 vs 0.009 | **REPORTED** — `reports/r2_ddinter_concordance.md`. Explicitly caveated as *"overlap with DDInter's labels, not accuracy"* |
| ATC class-pair ceiling | RxClass ATC; 1,431/1,510 drugs have a code | ceiling measurement, not a classifier; rates fit on training fold only | **S0/S1: never clears B1** — all ATC-mean Δ negative; 15/16 intervals exclude zero. **S2: appears to gain +0.059 to +0.222 over B1, but no interval lies above zero against CLSDEG** | **REPORTED** — `reports/atc_ceiling.md`. A cleanly killed negative result |
| PD route survey | every identified drug carrying PD flags | RxClass FDA EPC/MoA derived; measured, **never ingested** | **475 of 496 (96%) cross-flag pairs already documented.** Of the 21 undocumented, 13 run only through trazodone/nefazodone; **0 through an actual SSRI.** Flag source shown dirty: FDA EPC "Anti-coagulant" contains citric acid, EDTA, protein C | **REPORTED** — `reports/pd_flag_survey.md`. Route correctly closed |
| P2 × R2 overlap | undocumented pairs | — | P(P2 above threshold \| R2 risk finding) 0.241 / 0.199; P(… \| R2 silent) 0.129 / 0.142 | **REPORTED** — `reports/p2_r2_overlap.md` |
| Intended co-administration | curated, 8 rows | 2 citations required per row (RxNorm multi-ingredient concept + enhancer's FDA EPC); loader refuses incomplete rows | Applies to 2 undocumented and 1 documented pair. All 8 rows marked "assistant-seeded; awaiting human review" | **REPORTED** — `data/curated/intended_coadministration.csv` |
| A-series ablations, stages 1–4 | — | A0–A6, A8; A9 leakage-safe CYP3A4 property model; A7 predicted-property features; A10 X1 reconciliation; stage 4 adds P1-v2 + Veith screen + graph model + ensemble | 23 committed CSVs under `results/ablation_*` | **REPORTED**, mostly not surfaced in `RESULTS.md` |

### 1.5 Morgan-DDI+ (`ddiplus`) — out of declared core scope

| Experiment | Dataset | Metrics | Status |
|---|---|---|---|
| RAG retrieval | 813 documented pairs, 400 random, 250 typo, 600 class pairs; 55,593-chunk index | Right monograph 90.8% → **99.9%**; false context 53.5% → **4.5%** pair-level (+7.7% class); chunks naming neither drug 39.6% → 0%; typo recall 49.2% → **85.2%**; class reach 28.5% → **100%**; latency 15 ms median | **REPORTED** — `results/rag_eval.json`. **`docs/REPORT.md` itself warns the 99.9% is partly circular** (positives come from monograph titles; the retriever reads titles) |
| BioMistral narration | 40 pairs, 77 passages | Original prompt: **empty reply in 23/23 runs.** Shipped v3: 59.7% shown as rewrite, 40.3% as verbatim quote, **0 unsupported sentences shown**, 19.6% of rewrites verbatim copies. ~8.5 s/passage | **REPORTED** — `results/llm_eval.json` (+ 2 prior versions retained) |
| DrugBank supplement | 813 pairs, 132 CYP-checkable | Documented reach 0.764 → 0.891 (union). **Mechanism reach: rules 0.117 vs DrugBank routes 0.583. Enzyme recall: rules 0.386 (precision 0.944) vs DrugBank 0.818 (precision 0.931)** | **REPORTED** — `results/supplement_eval.json`. **Adjudicated against DrugBank's own annotations while DrugBank is the supplement's source — circular** |
| Opening summary | 8 lists, 31 sentences | 90.3% BioMistral-written, mean 66 words, **0 ungrounded, 0 incomplete shown** | **REPORTED** — `results/summary_eval.json` |

### 1.6 Unverifiable

| Item | Status |
|---|---|
| A ~25-hour model training reported to be underway | **UNVERIFIED.** No training process found on this machine (`ps aux` shows only a pytest run and the `ddiplus` web app). No growing training log located. Running on another machine, not started, or already finished — I cannot tell. **No credit attributed.** See `PHASE_2_AUDIT_CHECKLIST.md` §B/§C |

---

## 2. Evaluation methodology audit

| Dimension | State | Assessment |
|---|---|---|
| **Train/val/test splits** | `splits/v1`, seed 20261120, 70/15/15, frozen; `make splits` refuses to overwrite | **Excellent.** Grouping by chemical group (Butina 0.5 or fingerprint-identity), not by drug, so stereoisomers cannot straddle a fold |
| **Leakage auditing** | Per grouping and setting: `groups_spanning_a_split: 0`, `held_out_drugs_appearing_in_a_train_pair: {val:0, test:0}`, `held_out_drugs_leaked_examples: []`, `group_pairs_spanning_folds: 0`, plus `s0_audit_fingerprint` | **Excellent.** I could not construct a leakage path through E1/E2. Every path I looked for is explicitly closed |
| **Negative construction** | Evaluation: **no sampling** — every candidate pair minus every recorded pair. Training: degree-matched, resampleable | **Best-in-class.** Independently validated by Wable & Chimbalkar's finding that ~20.9% of conventional negatives are actually recorded interactions |
| **Recorded-pair exclusion** | Every recorded pair excluded from the negative pool **regardless of label grade** — under `label_major`, Minor/Unknown-only pairs are neither positive nor negative | **Correct, and the single most important design decision in the harness** |
| **Degree function discipline** | `degree_full` (sampler) and `degree_train` (B1) deliberately not interchangeable, named apart to prevent substitution | **Correct.** Using full degree for B1 would hand it test-set information |
| **Class distribution** | Realised test prevalence 0.1102–0.1864, verified in test output; AUPRC never reported without its prevalence | **Correct.** `MetricRow` structurally carries `prevalence` |
| **Baselines** | B1 degree, B2 nearest-analogue, SETBIT size, CLSDEG class-popularity; printed on the **same line** as the model | **Excellent.** `format_table`'s docstring: *"Separating P2 from its baselines into different tables is how a reader draws the wrong conclusion."* |
| **Hyperparameters** | Swept on validation only, before test was touched; bit length deliberately excluded with a stated reason | **Correct and pre-registered** |
| **Random seeds** | 3 for P2 (negative resampling + model seed); 5 for the P1 gate, fixed in advance, none dropped; split seed 20261120; `evaluate.SEED` set once per run | **Good.** 3 seeds is thin for a headline claim; 5 with a reproduction check is good practice |
| **Repeated runs** | P2: 3 seeds. P1 gate: 5 seeds + determinism check across 20 runs reproducing committed values | **Good within the gate, thin for P2** |
| **Statistical significance** | Drug-level clustered bootstrap, 1,000 draws; paired differences on identical test pairs; decision rule requires the paired interval to exclude zero under **both** groupings with sign consistency across all 3 seeds | **Excellent.** The paired-difference amendment was made *before* P2 was trained |
| **Confidence intervals** | On every row, with `n_drugs_effective` so a reader sees 222 drugs rather than 2,583 pairs | **Excellent** |
| **Overfitting control** | Early stopping on validation AUPRC; thresholds from validation only; separate calibration fold in P1 | **Correct** |
| **Data leakage** | Audited and machine-checked (above) | **No path found** |
| **Reproducibility** | Frozen fingerprinted splits; recorded seeds; input SHA-256s; verified determinism on 20 gate runs; tests reproduce the manifest from the live store | **Good within the harness.** Undermined by: no `v1.0-measured` tag; `ddiplus` unversioned; **P2 not reproducible from source by the project's own admission** |
| **Operating threshold** | `threshold_from_validation` maximises F1 | **Declared but wrong objective** for a safety screen — recall at fixed precision is the right loss |
| **Calibration** | ECE on 10 **equal-width** bins + reliability curve | **Weak at prevalence 0.11–0.19** — most bins near-empty. Mitigated by returning the per-bin curve |
| **Applicability domain** | Tanimoto < 0.3 → abstain | **Inert on the primary setting.** S0 abstention 0.0000 with pairwise Tanimoto identically 1.0 — a property of the split, not a coverage measurement. Disclosed in `README.md` |
| **External validation** | **None.** All evidence is DDInter 2.0 | **The largest single gap after E-1.** DDInter's labels were NLP-extracted from PubMed (verified), so the label set carries the literature's attention bias — the exact confound at issue |
| **Temporal validation** | **None** | Missing, and it is the setting that matches the project's stated motivation (newly approved drugs) |
| **Published comparators** | **None reimplemented** | **The decisive gap.** See G-1 |

---

## 3. What the current results establish — and do not

### 3.1 Established, with evidence I verified

1. **An XGBoost model over ECFP4 + descriptors, trained on degree-matched negatives, is outranked on this dataset by a baseline that counts recorded partners and sees no chemistry** — in all 18 S0 cells, with the paired interval entirely below zero in all 12 `full` and `controlled` cells, across 3 seeds and both groupings.
2. **The same model never clears that baseline with an interval excluding zero in any S0 or S1 cell.**
3. **The degree baseline is exactly 0.500 with interval [0.500, 0.500] on drug-disjoint (S2) splits, by construction.** Therefore "beats the degree baseline" is an uninformative claim in that setting, and a group-level popularity control is required instead.
4. **Degree-matched negative sampling cannot be satisfied above roughly the 80th degree percentile in this graph**, because within-decile unrecorded pairs run out (415 available vs 41,687 demanded at decile 9), and the residual leakage is measurable (0.49 at deciles 1–6 → 0.78 at decile 9).
5. **ATC class-pair transfer never clears the degree baseline on S0/S1, and its apparent S2 gain is entirely class-level popularity** — no S2 interval lies above zero against CLSDEG.
6. **On the 227-drug FDA universe, structure→CYP3A property prediction is reproduced by molecular size alone** in 8 of 8 strata. The universe is too sparse (median nearest-neighbour Tanimoto 0.282).
7. **On the ~9,900-compound ChEMBL universe the same task works** — CYP3A4 AUROC 0.8495 with the descriptor control decisively beaten (AP gain [+0.157, +0.288]) — **and survives scaffold-disjoint splitting** (0.8449).
8. **It does not survive source-disjoint splitting**: AUROC 0.6507, below the descriptor control's 0.7057, AP gain [−0.110, +0.091] spanning zero.
9. **The CYP2D6 property model fails a pre-specified admission gate on 4 of 5 splits** and was not admitted.
10. **96% of cross-flag pharmacodynamic pairs reachable by the rule set are already documented**, and 0 undocumented ones run through an actual SSRI.
11. **Where the CYP rules fire, DDInter's "metabolism" label is strongly over-represented** (79.6% / 87.5% vs 49.7% base), and the transporter rule shows the contrasting absorption/excretion pattern a transporter route predicts.
12. **Rule-based mechanism derivation is substantially outperformed by DrugBank route lookup** — 0.386 vs 0.818 enzyme recall at comparable precision (0.944 vs 0.931).
13. **The software is correct to the extent its contracts specify**: 1,107 tests pass, 0 fail, and the test suite independently reproduces the committed split manifest from the live store.

### 3.2 Not established — and important not to claim

1. **Nothing about published models' performance.** No published architecture was run. (G-1)
2. **That structure carries no DDI signal.** P2 clears the molecular-size control in all 108 cells and clears B2 on S0 in all 18. Some chemistry signal exists; it is simply dominated by degree on this target. **No error analysis has been run to characterise it.** (G-7)
3. **That the degree baseline's advantage is pharmacological rather than bibliometric.** `RESULTS.md` asserts *"hubs do interact more — that signal is real"* and offers no evidence separating this from "hubs are studied more". The project's own PD finding (#10 above) argues the other way. (G-4)
4. **Rule accuracy.** Concordance with DDInter's mechanism labels is overlap, not accuracy, as the project states. **No pharmacologist has validated a single firing.** (G-9)
5. **That the mechanistic route extends coverage usefully.** 3 of 19 rules fire; lookup beats derivation 2:1 on recall. (See `BASELINE_AUDIT.md` Findings S-1, E-3)
6. **Generalisation beyond DDInter 2.0.** No external label source; no temporal split. (G-3, G-5)
7. **That the applicability-domain check protects the headline result.** It provably cannot fire there. (G-8)
8. **That the ChEMBL P1 is competitive with published CYP-inhibition models.** It has only ever been compared to its own descriptor baseline. (G-6)
9. **That the ChEMBL P1's `cyp_inhibitor` claims mean what the rules consume.** The label is in-vitro IC50 < 10 µM over pooled assay formats with 43% right-censored observations; the FDA predicate is clinically graded in vivo. (G-10)
10. **That P2's committed results are regenerable.** `.gitignore` states retraining *"has not been shown to reproduce them bit for bit."* (G-2)

### 3.3 Is the evaluation invalid or insufficient?

**Not invalid.** I looked for invalidating errors — leakage, test-set tuning, balanced test sets, pair-resampled intervals, degree computed over test folds, post-hoc stratum selection — and found none. The evaluation is internally valid and its conclusions follow from its design.

**Insufficient for the claim being made.** The claim is about *reported* structure-based DDI performance. The evidence covers one unpublished model on one database with no external or temporal validation. A valid experiment on the wrong object cannot support a claim about a different object. That is the whole of the problem, and it is fixable.

---

## 4. Experimental gap matrix

Ordered by how much each would change the project's standing. "Why it matters scientifically" is stated for every row, as required.

| # | Experiment | Current status | What it would establish | What remains unknown without it | Required action | Priority | Est. |
|---|---|---|---|---|---|---|---|
| **G-1** | **Reimplement ≥1 published architecture in-harness** | **ABSENT** | Whether *published* structure-based performance survives degree control and drug-disjoint splits — **the project's actual claim** | Everything about the central hypothesis. Currently the project has shown only that *its own* model loses to counting | Start with **DeepDDI's SSP** (Tanimoto profile against the reference set + PCA + MLP) — computable from existing `Representation` fingerprints, no new dependency, no GPU. Then one DDI-Ben method (`LARS-research/DDI-Bench`). Score against B1/B2 under the existing frozen splits and pre-registered decision rule, 3 seeds | **P0** | 8–12 d (3–5 d for SSP alone) |
| | *Why it matters scientifically:* a claim about a literature must be tested on that literature's methods. Every one of the three simulated reviewers identified this independently as decisive. It is the difference between a rejectable paper and a publishable one. | | | | | | |
| **G-2** | **Documentation-propensity analysis** | **ABSENT** | How much of every reported AUROC on this benchmark is explained by propensity-to-have-been-studied rather than propensity-to-interact | Whether B1's 0.795 is pharmacology or bibliometrics — and therefore what the entire P2-vs-B1 comparison means | Fit a recordedness model from drug-level covariates carrying **no interaction information** (approval date/age, label section count, PubMed mention count, prescription volume, ATC class count). Report B1's and P2's AUROC/AUPRC before and after conditioning on predicted recordedness | **P0** | 5–7 d |
| | *Why it matters scientifically:* negatives are unrecorded pairs in a database whose labels were **NLP-extracted from PubMed** (verified, DDInter 2.0, NAR 2024). The target may substantially be "was this written up?". The project already holds five pieces of supporting evidence, including that 96% of mechanistically obvious PD pairs are pre-documented. **Informative either way:** it either reframes the paper around a larger finding or converts "hubs interact more" from assertion to evidence. | | | | | | |
| **G-3** | External validation on an independent label source | **ABSENT** | Whether any conclusion generalises beyond DDInter 2.0 | Whether the findings are properties of DDI pharmacology or of one NLP-extracted database | Evaluate on an independently curated set: FDA-label-derived interactions, DrugBank, or a temporal holdout of records added in DDInter 2.0. Note `models/direct-ddi-followup/external.json` + `external_pairs.csv` exist — verify their provenance first; they may be a partial start | **P1** | 5–8 d |
| | *Why it matters scientifically:* single-database findings in this field have a poor replication record, and this database's construction method is the confound under investigation. | | | | | | |
| **G-4** | **Temporal split** | **ABSENT** | Performance in the setting the project exists to serve — newly approved drugs | Whether cluster-based drug-disjoint splits are a good surrogate for temporal novelty | Build a frozen `splits/v2-temporal/` using approval/record dates (RxNorm + FDA labels), with the same leakage audits and fingerprints as v1 | **P1** | 4–6 d |
| | *Why it matters scientifically:* DDI-Ben explicitly states that existing DDI datasets lack approval dates and calls its cluster split *"a reasonable surrogate"*. **Supplying the real thing answers a named limitation in a peer-reviewed benchmark and is the project's clearest route to a dataset contribution.** A located preprint also cautions that a drug-disjoint random split is not a newly approved drug. | | | | | | |
| **G-5** | **Error analysis: what does P2 get right that B1 gets wrong?** | **ABSENT** | Whether any chemistry signal is *orthogonal* to degree, and on which pairs | Whether the structure model is useless or merely dominated — a completely different conclusion | Partition test pairs by (P2 correct, B1 wrong) / (both) / (neither); characterise the P2-only set by degree decile, chemical class, mechanism, and whether R2 fires there | **P1** | 2–3 d |
| | *Why it matters scientifically:* P2 clears the size control in 108/108 cells, so *some* signal exists. If it is concentrated in low-degree pairs — exactly the undocumented population the project cares about — then the headline "degree wins" understates a genuinely useful model, and the paper has a positive finding it has not yet looked for. **This is the cheapest experiment with real upside in the whole list.** | | | | | | |
| **G-6** | Benchmark ChEMBL P1 against published CYP models | **ABSENT** | Whether AUROC 0.849 is competitive or unremarkable | Whether the project's best positive result is actually good | Compare against CypRules (*Bioinformatics* 2015) and CYPlebrity (2021) on a shared endpoint and split | **P1** | 3–4 d |
| | *Why it matters scientifically:* CYP-inhibition QSAR is a mature field with established baselines. A result compared only to its own descriptor control is uninterpretable, and the `patent_source` collapse to 0.651 suggests the honest comparison may be unflattering — better to learn that internally. | | | | | | |
| **G-7** | Report the `patent_source` collapse | **PARTIAL — run, committed, unreported** | That the P1 gain does not survive source-disjoint splitting | Nothing — the result exists. The gap is in reporting | Promote AUROC 0.6507 and AP gain [−0.110, +0.091] into `reports/RESULTS.md` and `docs/REPORT.md` main tables | **P0** | 0.5 d |
| | *Why it matters scientifically:* reporting 0.849 without 0.651 is selective reporting, and the project's own standard (*"Where a file supports a narrower claim than the one we expected, the narrower claim is written and the gap is said out loud"*) forbids it. This is an integrity issue, not a research one. | | | | | | |
| **G-8** | Make the applicability domain testable, or demote it | **INERT on the primary setting** | Whether the domain check does anything where the headline claim lives | Whether abstention is a real safeguard or an artifact of split construction | Either adopt a primary setting where it can fire, or state plainly in the paper that it is a cold-start safeguard inapplicable to the primary (in-scope) population | **P1** | 1–2 d |
| | *Why it matters scientifically:* S0 pairwise Tanimoto is identically 1.0, so abstention is 0.0000 by construction. A selling point of the architecture is unexercised exactly where it is claimed. Already disclosed in `README.md`; must also be in the paper. | | | | | | |
| **G-9** | Pharmacologist validation of rule firings | **ABSENT** | Whether a fired rule is pharmacologically correct | The clinical validity of the entire tier system | Sample fired findings stratified by rule and tier; have a pharmacologist adjudicate; report agreement. `rules/pk_rules.v1.yaml`'s own header records that this has not happened | **P2** | 2 d + external |
| | *Why it matters scientifically:* concordance with DDInter's labels is overlap, not accuracy — the project says so. Without expert adjudication, "Tier 2, mechanism derived from retrieved premises" is an unvalidated claim about pharmacology, however well its provenance is tracked. | | | | | | |
| **G-10** | Fix and re-run the ChEMBL label definition | **DEFECTIVE** | Whether the P1 result holds under a defensible `cyp_inhibitor` predicate | Whether P1's claims mean what the rules that consume them assume | Restrict assay formats (currently pooling 2,348 microsome, 1,284 assay, 559 tissue, 297 cell-based, 24 membrane, 15 organism, 13 non-human, 2,431 unknown-organism rows); justify or lower the 10 µM cutoff; handle the 5,312/12,326 right-censored (`>`) observations; or introduce a distinct field name so the predicate mismatch is visible in the contract | **P0** | 3–4 d |
| | *Why it matters scientifically:* an in-vitro IC50 < 10 µM is a weak proxy for a clinically relevant CYP3A inhibitor. These claims enter `PropertyClaim.field = cyp_inhibitor` **alongside FDA clinical claims** and can feed R-007/R-008 premises. The tier system would then attach a calibrated confidence to a clinical-sounding claim that is actually certainty about a different predicate. The domain literature's own warning (*Expert Opin. Drug Metab. Toxicol.*) is that mechanism-based DDI prediction uncertainty is dominated by variability in exactly these in-vitro parameters. | | | | | | |
| **G-11** | Reproducible P2 retrain | **ABSENT by admission** | That the headline result is regenerable from code and data | Whether the committed boosters can be reproduced at all | Pin versions, thread seeds through XGBoost, demonstrate a metric-identical retrain within a stated tolerance | **P1** | 3–5 d |
| | *Why it matters scientifically:* a paper whose contribution is evaluation rigour cannot have an unreproducible headline model. The current conservatism (commit the pickles, don't retrain) is honest but is the wrong resolution for publication. | | | | | | |
| **G-12** | Butina-cutoff sensitivity | **PROFILED, NOT PROPAGATED** | That conclusions are not an artifact of cutoff 0.5 | Whether a reviewer can move the result by changing one number | `splits/v1/manifest.json` already profiles cutoffs 0.4–0.8 (groups 883→1,466; largest cluster 27→5 drugs). Propagate 2–3 of them through to results | **P2** | 2–3 d |
| | *Why it matters scientifically:* the grouping defines the splits, and the project reports two groupings precisely because neither is privileged. Extending that logic to the cutoff is cheap and forecloses an obvious objection. | | | | | | |
| **G-13** | More P2 seeds | 3 seeds | Tighter sign-consistency evidence | Little — the sign is consistent in all 18 S0 cells | Raise to 5+ **only if** cheap after G-11 | **P3** | 1–2 d |
| | *Why it matters scientifically:* marginal. The effect is consistent and the intervals already exclude zero; more seeds would not change the conclusion. Listed for completeness, and explicitly **not** recommended as a priority. | | | | | | |
| **G-14** | Quantile-binned ECE; `n_boot_used` on the marginal bootstrap | Equal-width ECE only | Trustworthy calibration numbers at low prevalence | Whether reported ECE is meaningful at prevalence 0.11–0.19 | Add quantile bins beside equal-width; report discarded-draw counts in `clustered_bootstrap` as `paired_clustered_bootstrap` already does | **P2** | 1 d |
| | *Why it matters scientifically:* at this prevalence most equal-width bins are near-empty and ECE is dominated by one or two bins. Calibration is a claim the system makes (`confidence` is set iff `kind=="predicted"`), so it should be measured properly. | | | | | | |
| **G-15** | CLSDEG as a standard comparator everywhere | S1/S2 only | A non-degenerate popularity floor in every setting | Nothing structural — it follows from the project's own S2 finding | Report CLSDEG beside B1 in all settings and strata | **P2** | 2 d |
| | *Why it matters scientifically:* the project proved that B1 degenerates on drug-disjoint splits and that a group-level control is required. Applying that conclusion uniformly is both consistency and the natural packaging of the project's most novel finding. | | | | | | |
| **G-16** | Integration tests that actually run | **124 SKIPPED** | That the end-to-end and parity surface works | Whether the unified API matches the CLI in the default configuration | Document the required env (`DDI_DB`, model artifact paths) beside `make test`; add a CI mode that **fails** if the integration tests skip | **P1** | 1 d |
| | *Why it matters scientifically:* skips invisible in the default invocation are functionally absent tests. `make test` currently shows green while ~10% of the suite — including the API/CLI parity checks — never executes. A reader reproducing the work would not know. | | | | | | |

---

## 5. Experiments deliberately NOT recommended

Recommending experiments to inflate a results section is its own failure mode. These are explicitly out.

| Don't run | Why not |
|---|---|
| **More P2 hyperparameter search** | The pre-registration swept what mattered and documented why bit length was excluded (the one true fingerprint collision in the store — trihexyphenidyl/procyclidine — was unchanged at 1,024/2,048/4,096 bits but resolved by radius 3). The gap to B1 is ~0.05 AUROC; this is not a tuning problem |
| **A new in-house GNN before G-1** | Adds a second *unpublished* model and answers nothing about the claim. G-1 needs a **published** comparator |
| **The 15 draft rules** | No ingested source populates their premise fields. Building a reasoner with no inputs produces no findings |
| **R-013–R-018, R-020–R-023 (PD rules)** | Already measured and correctly closed: 96% pre-documented, dirty flag source, 0 undocumented pairs through a real SSRI. The team reached the right answer; honour it |
| **Any further RAG/LLM/`ddiplus` experiments** | Out of the project's own declared scope (`CLAUDE.md`: *"X3 … is out of the core plan"*, and the RAG/LLM layer is listed under Out of scope). Capacity is the binding constraint (~45–50 person-days, *"no slack"*), and none of this addresses G-1 or G-2 |
| **Severity prediction, patient-specific risk, 3+-drug risk scores** | Correctly out of scope already, for good reasons. Leave them out |
| **Deeper ablations of the A-series** | 23 ablation CSVs are already committed and mostly unsurfaced in any results document. The marginal value is in *reporting* what exists, not generating more |
| **More seeds for anything whose sign is already consistent** | Does not change conclusions |

---

## 6. The minimum experimental programme for a publishable paper

### Option 1 — Methods note (no new experiments)

**Content:** G-7 (report the `patent_source` collapse) plus write-up of the two genuinely novel findings — the structural degeneracy of the degree baseline under drug-disjoint evaluation, and the arithmetic unsatisfiability of degree-matched negative sampling with its per-decile diagnostic.

Every number required is already committed and I verified the central ones. Add citations to Wable & Chimbalkar and DDI-Ben.

**Effort:** 5–7 person-days, essentially all writing.
**Outcome:** a short, correct, genuinely novel contribution. The most hostile simulated reviewer stated they would accept exactly this paper.
**Risk:** low. The main risk is the outstanding literature check on ColdDDI (see `LITERATURE_REVIEW.md` §6, blocking task #1), which could narrow the novelty claim.

### Option 2 — The repositioned benchmarking paper

**Minimum set:** G-1 (published comparator), G-2 (documentation propensity), G-7 (report the collapse), G-10 (fix the label), G-11 (reproducible retrain), G-16 (unskip the integration tests), plus G-5 (error analysis — cheap, with real upside).

**Effort:** 25–30 person-days.
**Constraint:** this **exceeds the project's stated remaining capacity**, so it requires freezing `ddiplus` and reallocating that effort. That is a reallocation, not an expansion.
**Outcome:** a defensible claim about published performance — what the project set out to make and currently cannot — with a reframing (G-2) that subsumes the preprint which scooped the headline rather than competing with it.
**Risk:** moderate and well-posed. If reimplemented models *also* lose to B1, the paper is stronger. If they *beat* it, the finding is more interesting and still publishable. If recordedness explains most of B1's performance, the paper becomes a larger claim about the field's benchmarks. **Every branch is publishable.** That is the signature of a well-designed experimental programme, and it is the strongest argument for funding it.

### Recommended sequence

1. **Today:** `git init` the `ddiplus` tree (~1,900 unversioned lines, actively edited); create and push the `v1.0-measured` tag; add the citations.
2. **Week 1:** G-7, G-16, and the three blocking literature retrievals — especially **ColdDDI**, which could change the novelty assessment.
3. **Weeks 2–3:** G-1 via DeepDDI's SSP (cheapest path to the decisive result) and G-5 in parallel.
4. **Weeks 3–5:** G-2.
5. **Then decide** between Option 1 and Option 2 on the evidence — and write Option 1 regardless, since it costs little and is independently publishable.

---

*All results in this document were read from committed artifacts in the repository. Items marked COMPLETE were independently re-verified during this audit against the named file. No experiment was run that modified project state; the only commands executed were read-only inspections and the test suite. No prediction is made about the outcome of the unverified in-flight training, and no credit is attributed to it.*
