# CYP3A4 P1 validation audit

**Verdict.** P1 is a successful proof of concept for predicting one laboratory property from structure and using that prediction in a traceable rule. On the scaffold holdout, the deployed fingerprint random forest had higher AUROC and average precision than both comparators. It emitted an inhibitor premise for 262 of 1,286 test molecules, with 232 correct under the curated laboratory endpoint. On the BindingDB patent-source holdout, the fingerprint advantage did not carry over. The 737 additional pairs measure candidate coverage. Pair-level clinical accuracy, magnitude, and generalization to other properties remain unvalidated.

## Frozen inputs and verification

The audit used the saved [model](../models/p1-chembl-cyp3a4-v1/model.joblib), [metadata](../models/p1-chembl-cyp3a4-v1/metadata.json), [curation report](../models/p1-chembl-cyp3a4-v1/curation.json), [evaluation](../models/p1-chembl-cyp3a4-v1/evaluation.json), [coverage](../models/p1-chembl-cyp3a4-v1/coverage.json), [demo manifest](../models/p1-chembl-cyp3a4-v1/demo_cases.json), the local ChEMBL export and saved fold and score rows, and the read-only DDInter2/property database. The audit rebuilt features and groups, replayed the deployed estimator and calibrator, recomputed test metrics and candidate coverage, and exercised the offline Flask and Chromium demo. Frozen artifact and database SHA-256 checks passed. No model was trained, no threshold changed, and no frozen artifact or stored result was rewritten.

| Input | SHA-256 |
| --- | --- |
| `model.joblib` | `3e59e1ae600a63deb199ef83d5bf2647ba36034f1085113ee1141600f7b4b31d` |
| `evaluation.json` | `6bf756595286a3af799a6da545d604ec7776782826147dcc80bef38ad1af99ae` |
| `coverage.json` | `43603aa283e375cd04a94acbfafda99d67b4bc91054a6eaa655bbc84a7a1bdb7f` |
| `demo_cases.json` | `11929d9e832e38ff81463fac2bd93369840492bd58ba723534f4375b91f626ef` |
| `data/ddi.sqlite` | `200e6327d327b5a9760332630b0a9a12dc06cc955388d81dc2ea3f6f014f6e24` |

Run from the Morgan repository with the original snapshot and local raw exports. The [audit script](../scripts/p1_validation_audit.py) writes the grouped CSV and a full-precision local JSON file at `.cache/p1-chembl/validation-audit.json`. Supplying `--cache .cache/p1-chembl` reuses saved molecular features.

```powershell
python -B -m scripts.p1_validation_audit
```

## 1. Laboratory-property evaluation

`p1-chembl-cyp3a4-v1` uses a 250-tree random forest with balanced subsampling and leaf size one, followed by Platt calibration on a separate molecule partition. Inputs are chiral Morgan fingerprints with radius 2 and 1,024 bits from standardized structures (`std-v2/rdkit-2026.09.2+feat-v2`). The positive endpoint is human CYP3A4 inhibition at an experimental IC50 of at most 10 µM in the curated ChEMBL `CHEMBL340` snapshot. The descriptors baseline is logistic regression on ten physicochemical descriptors. XGBoost uses the same fingerprints as RF. P1 predicts the assay-derived class for a single molecule. R-007 provides the biological matching, direction and citation from an independent substrate premise and a fixed CYP inhibition rule.

### Partitions and leakage checks

| Evaluation | Training total (positive / negative) | Calibration total (positive / negative) | Validation total (positive / negative) | Test total (positive / negative) |
| --- | ---: | ---: | ---: | ---: |
| Compound groups | 3,874 (1,453 / 2,421) | 626 (224 / 402) | 671 (254 / 417) | 1,356 (540 / 816) |
| Scaffold groups, deployed model | 3,915 (1,505 / 2,410) | 695 (216 / 479) | 631 (216 / 415) | 1,286 (534 / 752) |
| BindingDB patent-source holdout | 4,710 (1,734 / 2,976) | 607 (218 / 389) | 602 (240 / 362) | 599 (273 / 326) |

- Curation standardizes molecular identities and collapses measurements to one label per full InChIKey. Rows flagged as ChEMBL duplicates and molecules with conflicting definite labels were excluded. Indeterminate censored measurements contribute no label. Unflagged repeated measurements for a molecule stay with that molecule.
- Compound groups are transitive connected components linking any shared InChIKey connectivity block or fingerprint Tanimoto ≥0.85. Scaffold grouping adds identical, nonempty achiral Bemis–Murcko scaffolds. Acyclic structures use the connectivity and similarity policy. Stratified group splits (seed `20261123`) reserve one of ten folds each for calibration and validation, two for test, and six for training. The source comparison tests the 599 molecules whose eligible records come exclusively from the BindingDB patent source. It excludes mixed BindingDB-source molecules and any other members of test groups from all remaining partitions, leaving nine molecules unassigned and eight of the remaining ten folds for training.
- Across all six partition comparisons per evaluation there was zero overlap in the full InChIKey, the connectivity block, ChEMBL compound IDs, or the declared grouping identifiers. Maximum cross-partition fingerprint similarities were 0.849315, 0.849057, and 0.849315 for compound, scaffold and patent, respectively. Every nonempty exact scaffold stayed in one scaffold fold. This is a check of the declared identity and analogue policy. Different compounds from the same assay series can still be related under other definitions.
- The compound and scaffold tests are independent by their declared chemical groups and share experimental sources with training. Counting all eligible measurements on retained molecules, compound train and test shared 438 assay IDs and 403 document IDs. Scaffold train and test shared 343 and 314. The patent test shared neither with training, calibration, or validation. Consequently the compound and scaffold results cannot establish performance on a new assay or document.
- Hyperparameter choice used raw validation average precision. Platt fitting used only calibration rows for that evaluation. At the saved Platt coefficients, the maximum absolute per-row objective gradient was `1.48e-5` on calibration, within the fitting tolerance of `1e-4`. The same check on training, validation, and test gave `0.0824`, `0.0275`, and `0.0207`, consistent with the declared calibration split. For scaffold RF, the stored reference array exactly matched the rebuilt train rows, calibrated test scores matched within `1e-12`, and the validation cutoff replayed. The chosen family and threshold were fixed before scoring test. The test performance was then used for the existing release gate, making an independent locked external evaluation particularly important.
- One metadata export bug was verified and corrected for future exports. The original fold CSV used `scaffold` for both the scaffold SMILES and fold assignment. The fold label overwrote the SMILES column. Groups and partitions were computed before export and matched after regenerating all scaffold strings. The future exporter uses `murcko_scaffold` for the SMILES. The frozen CSV and evaluation remain intact.

### Model comparison

Full held-out tests, including molecules outside the inference domain. AUPRC is average precision (AP). Brackets are 95% chemical-group bootstrap intervals from 300 draws. Held-out positive prevalence is the no-information reference for AP.

| Evaluation (prevalence) | Model | AUROC [95% CI] | AUPRC [95% CI] | Brier | ECE |
| --- | --- | ---: | ---: | ---: | ---: |
| Compound (39.82%) | Descriptors | 0.66986 [0.63252, 0.70764] | 0.57606 [0.50937, 0.63250] | 0.21994 | 0.04287 |
| | RF | 0.84948 [0.82689, 0.87108] | 0.79663 [0.75658, 0.83568] | 0.15025 | 0.04043 |
| | XGBoost | 0.83372 [0.81164, 0.85378] | 0.78489 [0.74487, 0.81846] | 0.15890 | 0.02603 |
| Scaffold (41.52%) | Descriptors | 0.68855 [0.63572, 0.73539] | 0.59636 [0.49198, 0.68902] | 0.22882 | 0.10367 |
| | **RF, deployed** | **0.84492** [0.80409, 0.88059] | **0.81105** [0.74055, 0.86758] | **0.15802** | 0.04973 |
| | XGBoost | 0.82013 [0.77609, 0.85971] | 0.78248 [0.70508, 0.84376] | 0.17002 | 0.03666 |
| Patent (45.58%) | Descriptors | 0.70573 [0.63086, 0.76642] | 0.59202 [0.49910, 0.71735] | 0.22453 | **0.08714** |
| | RF | 0.65066 [0.59409, 0.70801] | 0.60713 [0.50610, 0.69615] | 0.24548 | 0.13783 |
| | XGBoost | 0.66501 [0.60022, 0.71805] | 0.64404 [0.53258, 0.73323] | 0.23764 | 0.09234 |

The same-row paired bootstrap distinguishes RF from both comparators on the scaffold test. Full-test RF minus descriptors is **+0.15637** AUROC [0.10838, 0.20750] and **+0.21470** AP [0.14459, 0.27905]. RF minus XGBoost is **+0.02479** AUROC [0.01137, 0.04256] and **+0.02858** AP [0.01333, 0.05051]. In-domain AP differences also exclude zero against descriptors (**+0.22018** [0.12888, 0.29619]) and XGBoost (**+0.02650** [0.00862, 0.04788]). On compound holdout, both RF–descriptor differences and the RF–XGBoost AUROC difference exclude zero. The RF–XGBoost AP interval includes zero (**+0.01174** [−0.00754, 0.03375]).

On patent holdout, the RF–descriptor full-test AUROC and AP intervals include zero. In-domain AUROC favors descriptors (RF minus descriptors **−0.10997** [−0.21913, −0.00520]). On the full patent test XGBoost leads RF on AP (RF minus XGBoost **−0.03691** [−0.06817, −0.00108]). The last two findings are exploratory. These paired estimates condition on a single split and fixed fitted models. They quantify test-group uncertainty, with no estimate of training or split variability and no multiple-comparison adjustment. [Saved comparison rows](../models/p1-chembl-cyp3a4-v1/model_comparison.csv)

### Actual scaffold RF operating point

The validation procedure selected **0.6443414492336824** with 88 correct inhibitor calls out of 108 and validation precision 81.48%. Runtime requires nearest-training Tanimoto in `[0.30, 0.85)`, no eligible curated-export connectivity match, and a probability at or above the selected cutoff to supply an otherwise missing inhibitor premise. The scaffold test is already separated below 0.85 by construction. The following test figures simulate new-compound scoring on held-out labels. The runtime check against the full curated export would withhold those already-measured molecules if entered in the UI.

| Scope at the saved cutoff | N | TN | FP | FN | TP | Precision | Recall | Specificity | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Diagnostic scores on the full test | 1,286 | 722 | 30 | 302 | 232 | 88.55% | 43.45% | 96.01% | 0.5829 |
| Conditional on applicability domain | 1,146 | 618 | 30 | 266 | 232 | 88.55% | 46.59% | 95.37% | 0.6105 |

Of 1,286 test compounds, **1,146 (89.11%)** passed the similarity filter and **262 (20.37%)** cleared both the filter and the cutoff, or 22.86% of the in-domain set. Thus 140 were outside the domain and 884 in-domain compounds were below the cutoff. The model withheld a positive premise for 1,024 (79.63%). Conditional precision was **232/262**, with group-bootstrap 95% CI **[81.59%, 93.43%]**. Conditional recall was **232/498**. The confusion matrices classify scores diagnostically. In use, a below-cutoff score yields abstention from the property claim.

For context, each comparator used its own validation-selected cutoff. Emission counts below are out of the whole test. The compound descriptor baseline had no cutoff that met the validation emission criteria.

| Evaluation | Test rows in domain | Descriptor emissions | RF emissions | XGBoost emissions |
| --- | ---: | ---: | ---: | ---: |
| Compound, 1,356 test | 1,235 (91.08%) | 0 | 449 (33.11%) | 445 (32.82%) |
| Scaffold, 1,286 test | 1,146 (89.11%) | 81 (6.30%) | 262 (20.37%) | 207 (16.10%) |
| Patent, 599 test | 272 (45.41%) | 22 (3.67%) | 41 (6.84%) | 49 (8.18%) |

On in-domain scaffold test rows, RF AUROC was **0.85130** [0.80962, 0.88407], AP **0.82740** [0.74015, 0.88142], Brier **0.15698**, and expected calibration error **0.05332**. ECE here uses ten equal-width probability bins. Reliability is uneven. In the 0.10–0.20 bin (213 compounds), mean probability was 0.1490 and observed positive fraction 0.0892. In 0.20–0.30 (194), they were 0.2468 and 0.3351. In 0.70–0.80 (53), they were 0.7465 and 0.8679. In 0.90–1.00 (114), they were 0.9687 and 0.9474. XGBoost had lower full-test scaffold ECE and higher Brier loss than RF, so the calibration metrics do not provide a uniform ranking. [Saved reliability plots](../models/p1-chembl-cyp3a4-v1/reliability.png)

### Patent-source sensitivity

This comparison re-estimated all model families with BindingDB patent-source compounds excluded from training, calibration and validation. It probes the modeling approach under a source shift. A future transfer test should additionally evaluate the exact frozen scaffold estimator on a new external source. The observed training and test differences are substantial.

| Patent-source evaluation | Train | Test |
| --- | ---: | ---: |
| Eligible measurement rows on retained molecules | 5,316 | 708 |
| ChEMBL assay type A / B | 5,287 / 29 | 0 / 708 |
| Single-protein / generic assay / microsome format | 3,322 / 483 / 1,511 | 460 / 248 / 0 |
| Exact / greater-than activity values | 2,673 / 2,549 | 461 / 235 |
| Positive molecule prevalence | 36.82% | 45.58% |

Domain coverage was 272/599 (45.41%), versus 89.11% on scaffold test. The patent-setting RF emitted 41/599 (6.84%), and its calibration degraded. The training pool did include some patent records from *SureChEMBL*, a different source from the held-out BindingDB export. Chemistry, assay annotations, censoring and source all shifted together, so assay/source shift and lower chemical support are plausible explanations. These results do not identify which shift caused the performance loss or establish that a ChEMBL assay-type label is itself a different biological endpoint. The differences limit the transfer claim.

## 2. Where the 737 candidates came from

The store held 2,099 verified individual drugs, of which 2,051 lacked a retrieved CYP3A inhibitor claim. P1 scored 508 in-domain and accepted 19 at the saved cutoff. The scan crossed those 19 with **60 drugs with independent FDA CYP3A substrate evidence**, producing 1,140 directed combinations before removing the two self-pairs and collapsing the duplicate unordered darunavir–indinavir combination. Both drugs occur in the two roles. Of the 1,137 unordered candidate pairs, 378 had a documented or partial pair record. The remaining 759 had a P1-supported direction. The audit reran the engine with only retrieved claims and excluded 22 pairs on which a retrieved-only active rule already produced a finding. The remaining **737 unordered pairs** each had exactly one P1-dependent directional R-007 mechanism. All were in the risk framing and none had a curated intended-effect rationale.

| DDInter2 status in the frozen scan | Unrecorded pairs considered | Retrieved-rule coverage | Coverage with P1 | Increment |
| --- | ---: | ---: | ---: | ---: |
| Both drug keys indexed | 82,188 | 405 | 1,076 | 671 |
| At least one drug key outside the source inventory | 14,433 | 421 | 487 | 66 |
| Total | 96,621 | 826 | 1,563 | 737 |

All 737 lacked a pair record in the frozen SQLite table. The **671** `not_documented` cases had both resolved drug keys present individually in DDInter2's source inventory. The **66** `unavailable` cases had incomplete source indexing. Both figures describe this snapshot. A cross-check of the eight bulk CSV exports yielded zero matches for the 737 after mapping names to drug keys with the frozen synonym table, including recognized route-qualified names. The same check found, for a different pair in the demo grid, the route-specific raw entry **warfarin + econazole (topical)** (`DDInter1951–DDInter617`). The default ingredient lookup omits that qualified identity. This is a concrete example of how normalization and formulation scope affect the meaning of a missing record.

The results represent **18 distinct perpetrators and 60 distinct victims**. Pexidartinib was the nineteenth accepted inhibitor and had zero new pairs because all 16 of its unrecorded P1-supported pairs already had a retrieved mechanism. Indinavir and darunavir each had three such exclusions. Four inhibitors tie for the largest contribution at 60 pairs each (8.14% each). The four account for 240/737 (32.56%), the top five for 299/737 (40.57%), and the top ten for 561/737 (76.12%). The [inhibitor audit table](P1_VALIDATION_AUDIT_INHIBITORS.csv) includes all 19 premise probabilities, closest-training similarities, unique victims, new mechanisms, source coverage counts and retrieved-only exclusions.

These are unvalidated candidate mechanisms. The effective number of distinct model premises is 18, and all findings reuse one rule. A false premise can produce dozens of candidate pairs. The denominator contains many pairs never co-administered, and there is no independent clinical truth set for the 737. The count measures incremental coverage and provides no estimate of precision, recall, or clinical risk for those pairs.

## 3. Demo verification

### Econazole → triazolam

Both input names resolve offline to the verified ingredients below. Rebuilt fingerprints exactly matched the stored features, with 42 bits set each. The hashes cover the 1,024 bits packed in big-endian bit order.

| Drug | Resolution | Feature SMILES and packed fingerprint SHA-256 |
| --- | --- | --- |
| Econazole | RxCUI `3743`, PubChem CID `3198`, `dk_LEZWWPYKPKIXLL-UHFFFAOYSA-N` | `Clc1ccc(COC(Cn2ccnc2)c2ccc(Cl)cc2Cl)cc1` <br> `4a7e29d5301fbd6c3acd430ef051271e19d856e1d31d380180c06e2b6c6a499c` |
| Triazolam | RxCUI `10767`, PubChem CID `5556`, `dk_JOFWLTCLBGQGBO-UHFFFAOYSA-N` | `Cc1nnc2n1-c1ccc(Cl)cc1C(c1ccccc1Cl)=NC2` <br> `175f961a9305eaa0e017bba0a761ec61dce7d258802076c3a9e098bd050b17d4` |

1. Econazole has no retrieved CYP3A inhibitor claim in the snapshot and no matching connectivity among eligible curated ChEMBL structures. Three raw `CHEMBL808` rows are present. Assays `CHEMBL1063294` (430.53 nM) and `CHEMBL1909138` (50 nM) were excluded because human assay species could not be verified by the curation policy. The 430 nM row for `CHEMBL4434391` was flagged as a duplicate. The scope of the gap is the retrieved store and the curated training input.
2. The saved RF returned **0.868** before calibration and **0.9608704787477416** after calibration. The maximum Tanimoto was **0.7142857313156128**, to a positive training molecule `CHEMBL5423031` / `VKWSRUWNMWEHHA-UHFFFAOYSA-N`. The drug passed the similarity and score gates.
3. R-007 bound the predicted econazole `cyp_inhibitor = CYP3A` premise, with unknown strength and model provenance `model:p1-chembl-cyp3a4-v1:ChEMBL:CHEMBL340` (2026-11-23). It bound the retrieved triazolam `cyp_substrate = CYP3A` premise from `FDA:dd_index:T2-1` (2023-06-05), also present in the FDA examples and Stockley property evidence. The internal grade `strong` represents the FDA's sensitive-substrate designation. Both premises use the same enzyme family. [FDA index table](https://www.fda.gov/drugs/drug-interactions-labeling/drug-development-and-drug-interactions-table-substrates-inhibitors-and-inducers)
4. The retrieved-only engine produced zero findings. With P1, R-007 emitted a **Tier 3** conditional exposure-increase finding from econazole to triazolam, with *Stockley's Drug Interactions*, 9th ed. (2010), ch. 1, pp. 5, 7. The weakest premise is predicted. Its probability refers to the laboratory endpoint. The rule does not estimate exposure change or severity.
5. Actual pair lookup was `not_documented` in DDInter2 as of 2026-11-20, with both identities indexed and no matching bulk CSV entry. There is no Tier 1 record in the demo.

**Published evidence outside DDInter.** The searches for the exact pair and the econazole nitrate naming variant in publication indexes, trial records and drug labels located no published pair-specific coadministration or pharmacokinetic experiment. DrugBank's biointeraction listing does already associate triazolam with econazole under CYP3A4 substrates, establishing an existing database-level mechanistic association. Independent laboratory evidence supports the econazole premise. Godamudunage et al. reported **0.55 ± 0.01 µM** against recombinant human CYP3A4 with luciferin isopropyl alcohol as the probe. Clinical triazolam studies with ketoconazole and itraconazole and azole-class labeling cautions concern broader evidence. The topical econazole foam label has its own systemic exposure data and discusses warfarin. Actual route, dose, exposure and observed outcome for econazole plus triazolam remain undetermined. The demo shows how this snapshot's system constructed a hypothesis, and the external evidence limits any novelty claim. [Primary econazole assay](https://pmc.ncbi.nlm.nih.gov/articles/PMC6081698/#T1) · [DrugBank biointeraction entry](https://go.drugbank.com/drugs/DB01127/biointeractions) · [Triazolam study](https://doi.org/10.1038/clpt.1994.184) · [Triazolam label](https://dailymed.nlm.nih.gov/dailymed/fda/fdaDrugXsl.cfm?setid=ce6ddb53-89ca-4edf-a519-553d34ce7938&type=display) · [Topical econazole label](https://dailymed.nlm.nih.gov/dailymed/fda/fdaDrugXsl.cfm?setid=0bb5fa27-32ed-ed13-e063-6394a90a1577&type=display)

### Two additional real Tier 3 outputs

Both pairs were found by the bulk audit and rerun using the offline CLI and frozen model. The Flask endpoint independently returned the same Tier 3, R-007 citation and P1 assessment for each. Both had no retrieved-only mechanism and returned `not_documented` with both ingredients indexed. Enter either pair manually using the two lowercase names in pair mode.

| Input and observed R-007 direction | P1 probability | Closest training Tanimoto | Retrieved substrate |
| --- | ---: | ---: | --- |
| Tioconazole → alfentanil | 0.8982250199686562 | 0.6111111044883728 | `CYP3A`, strong, `FDA:examples` (2026-05-29) |
| Alogliptin → alprazolam | 0.8200213782003933 | 0.5757575631141663 | `CYP3A`, moderate, `FDA:examples` (2026-05-29) |

The same published human-enzyme study supports the tioconazole property (IC50 **1.00 ± 0.06 µM**), without pair-level validation. Alogliptin is a useful counterexample. The FDA review gives CYP3A4/5 IC50 **78 µM** in pooled human liver microsomes, above P1's 10 µM cutoff. The local raw ChEMBL export also contains two alogliptin results, **<10 µM** and **>30 µM**, excluded respectively for unverified assay species and lack of an explicit CYP3A4 endpoint. The different assay conditions and target definitions preclude treating those values as identical measurements. They challenge the high-scoring premise and motivate adjudication of the **50** derived alogliptin candidates before treating them as credible leads. [Primary tioconazole assay](https://pmc.ncbi.nlm.nih.gov/articles/PMC6081698/#T1) · [FDA alogliptin pharmacology review](https://www.accessdata.fda.gov/drugsatfda_docs/nda/2013/022271Orig1s000PharmR.pdf)

## 4. What the UI actually showed

The real Flask UI in the companion worktree was run against the frozen artifacts with network resolution disabled and a read-only SQLite connection. Chromium exercised the same preset and list controls a viewer uses. The CLI and browser agreed on the Tier 3 result, rule ID and complete citation. The pair ladder exposed source identifiers and as-of dates on the Tier 1 record, premises and P1 assessment. The negative-phrasing guard passed on the rendered output. The full Morgan test suite finished with **1,018 passed and 2 skipped**, including all 17 focused P1 tests.

| Action | Observed output |
| --- | --- |
| **Documented lookup**, warfarin + fluconazole | Tier 1 DDInter2 record `DDInter2:DDInter1951-DDInter743:csv+json`, as of 2026-11-20. Its severity is passed through as “Major”. A separate Tier 2 CYP2C9 mechanism is available. |
| **Retrieved-premise mechanism**, darunavir + posaconazole | Tier 2 R-007, posaconazole → darunavir, with both premises retrieved from FDA evidence. The DDInter2 ladder separately reports no record found. |
| **P1-supported mechanism**, triazolam + econazole | Tier 3 R-007 from the predicted inhibitor and FDA substrate, P1 property probability 0.9609 and similarity 0.7143. The UI explicitly gives the 10 µM laboratory endpoint and states that clinical probability and severity remain unvalidated. |
| **P1 abstention**, erlotinib + ivabradine | Erlotinib property probability 0.1510 falls below 0.6443. No mechanism emitted. |
| **Check the six-drug demo** | Six resolved drugs, 15 unordered grid cells. Opening a Tier 3 cell returned the underlying ladder. |
| **Statistical model score (research only)** | P2 began collapsed and rendered its own experimental scores when expanded. The econazole–triazolam rows were 0.1697 (Butina, S0 training fold) and 0.5443 (fingerprint-identical grouping, outside S0 folds). The panel states that P2 failed to beat the degree-only baseline with a confidence interval excluding zero in any S0 or S1 cell. P2 stays separate from P1 and the mechanism. [Measured P2 result](RESULTS.md) |

The research prototype label stayed visible and the source-scoped “No interaction record found in the sources searched (DDInter2)” appeared independently of the mechanism. The initial lookup retains the store's ingredient and formulation scope, as illustrated by the route-qualified bulk row above. One UI provenance gap remains. The separate P2 rows identify the saved `p2-v1` model and benchmark, and their display reports “As-of date unavailable”.

## 5. Three-minute live demo

Before presenting, run from `C:\Users\amand\Desktop\CollegeStuff\Capstone\Morgan` and open the experimental page at [127.0.0.1:8001](http://127.0.0.1:8001). The companion UI source is in `../Morgan-ui`. Open the P2 panel once before the demo if you plan to show it live, then collapse it. This lets the local P2 models finish loading.

```powershell
python -B -m ddi.property_ml web --db data/ddi.sqlite --ui-dir ../Morgan-ui
```

| Time | Exact action | Expected output and what to say |
| --- | --- | --- |
| 0:00–0:25 | In **CYP3A4 property-model review**, click **Documented lookup**. Point to the source and date. | Warfarin + fluconazole shows Tier 1 and verbatim severity. “This line is a retrieved DDInter record. The evidence badge describes how the result was obtained.” |
| 0:25–0:50 | Click **Retrieved-premise mechanism**. Open R-007 in the rule ladder. | Darunavir + posaconazole shows the two FDA premises and Tier 2. “The rule can fire from two independently retrieved drug properties even when the pair search yields no record.” |
| 0:50–1:40 | Click **P1-supported mechanism**. Point to the property table, econazole model assessment, both R-007 premises, and citation. | Econazole + triazolam shows 0.9609, similarity 0.7143, and Tier 3. “The structure model fills one drug-property gap. The probability describes the laboratory inhibition endpoint. The FDA substrate and the fixed rule determine the candidate direction. Published econazole enzyme data supports that premise. Pair-level validation remains open.” |
| 1:40–2:00 | Click **P1 abstention**. | Erlotinib + ivabradine shows 0.1510 and no finding. “The cutoff withholds the inhibitor premise, and the engine has no complete rule for this case.” |
| 2:00–2:25 | Click **Check the six-drug demo** or enter `warfarin, fluconazole, darunavir, posaconazole, triazolam, econazole` in list mode. Click the econazole–triazolam cell. | Fifteen unordered cells, with the same Tier 3 ladder for that pair. “These are individual pair checks. The grid has no regimen-level risk score.” |
| 2:25–3:00 | Open the held-out metrics. Point to scaffold and patent RF rows. Leave P2 collapsed or briefly point to its separate label. | “The scaffold test shows useful lab-property discrimination. We report 262 positive premises from 1,286 test molecules, with 232 correct. Patent-source performance fell. The 737 figure is a count of candidates generated by 18 inhibitor premises.” |

## Decision and next work

The structure model learned a reproducible association between molecular substructures and the curated CYP3A4 activity label within this benchmark. The descriptor comparison supports incremental signal from the fingerprint representation. The model neither estimates the effect of coadministration nor establishes which substructures cause inhibition. Substrate identity, matching enzyme, direction, and citation come from retrieved evidence and fixed rules. Assigning a CYP3A4 assay prediction to the broader CYP3A rule also leaves isoform, route, concentrations, competing clearance pathways, and exposure unresolved.

1. **Validate transfer with an external laboratory panel.** Lock this estimator and cutoff. Use compound-, scaffold-, source- and protocol-separated human CYP3A4 assays with verified species, probe and matrix. Include known negatives, difficult and abstained chemotypes, and the divergent alogliptin evidence. Report conditional precision and recall, calibration, coverage and uncertainty by assay. Use new data for development only after the fixed-model evaluation is recorded.
2. **Validate a stratified sample of candidate pairs.** Adjudicate independent PK and regulatory evidence, accounting for formulation, route, exposure and alternative clearance. Sample candidates and controls across perpetrators, scores and domain proximity. Estimate uncertainty at the perpetrator level. Evaluate both successful and rejected hypotheses, including known enzyme activity with negligible clinical exposure.
3. **Expand properties only after those gates are in place.** Use the same evidence contract for one additional, well-supported endpoint first. Build source-separated labels, applicability and calibration tests, make rule prerequisites explicit, and keep drug-property metrics and pair-level clinical validation separate across properties.
