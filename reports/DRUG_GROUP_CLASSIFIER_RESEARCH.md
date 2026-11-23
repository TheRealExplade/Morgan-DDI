# Morgan-fingerprint drug-group classifier research

Research branch `research/drug-group-classification` · 23 November 2026

**Decision.** The classifier learned laboratory target-activity groups on held-out chemistry. Morgan random forest reached **0.821 macro AUPRC**, RBF SVM **0.813**, and descriptor logistic regression **0.619**. Four of six validation-selected assay models cleared the research gate. A parameter-free Tanimoto nearest-neighbour comparator, added after the fact and scored on the same frozen rows, reached **0.791** — so most of what the supervised families achieve is recoverable from structural similarity alone, and the supervised increment is demonstrable on only two of six classes. That increment is concentrated where it matters: **+0.038 AP over the neighbour baseline on the most distant chemistry and +0.001 on close analogues**. Applying the released scores in the separate group-rule prototype added **331 prediction-dependent candidate pairs** beyond frozen P1 plus rules. Curated triage then disqualified 31 and weakened 277, leaving **23 worth review** — all hERG pairs, resting on just **5 distinct premise claims**, with 281 of the original 331 depending on a SERT classifier whose own output falsifies it. No exact clinical pair was independently validated in the reviewed cases. Development should stay isolated until exposure and pair-level outcomes can be checked.

## Dataset and class design

The training snapshot uses public **ChEMBL v37** human target IC50 records, from the [ChEMBL v37 parquet mirror](https://huggingface.co/datasets/lovingscience/chembl-raw-activities). The upstream accession and assay IDs are preserved per row. The direct API was intermittent and the full public mirror was pinned by SHA-256. Direct single-protein target confidence 9, a human target, and functional assay description evidence were required. Nonhuman-target indications, conflicting measurements, duplicate flags, invalid activity rows, and inappropriate assay contexts were screened. For SERT, the description must concern uptake. For hERG, it must indicate current inhibition or electrophysiology. The other groups are functional inhibition of the named enzymes. The measured substrate compound is identified by molecular structure. Only its structure-derived inputs enter the classifier. [ChEMBL API and data documentation](https://chembl.gitbook.io/chembl-interface-documentation/web-services/chembl-data-web-services) · [ChEMBL release archives](https://ftp.ebi.ac.uk/pub/databases/chembl/ChEMBLdb/releases/)

Therapeutic classes such as WHO ATC or FDA established pharmacological classes describe use or established drug action. The online ATC index is searchable, but bulk access and permitted reuse have separate terms. Neither catalogue provides a measured negative for every unannotated drug. IUPHAR and FDA labels are valuable for primary target context. The frozen local store covers metabolic properties and interaction lookups and has no usable `pd_flag` rows in this snapshot. The experiment therefore uses quantitative molecular **mechanism** groups, with a small, separately curated clinical anticoagulant anchor set. CYP metabolism and drug clearance remain outside this classifier. Neither a COX nor a SERT assay hit gives a therapeutic class label. [WHOCC searchable index and bulk options](https://atcddd.fhi.no/atc_ddd_index_and_guidelines/atc_ddd_index/) · [WHOCC order portal](https://orders.atcddd.fhi.no/) · [FDA pharmacologic class](https://www.fda.gov/industry/structured-product-labeling-resources/pharmacologic-class)

| Group | Human assay target | Intended DDI relevance | Positive | Low activity | Intermediate or QC ambiguity | Conflicting definite | Unmeasured |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| SERT | CHEMBL228, serotonin uptake | Serotonergic overlap and platelet serotonin uptake | 948 | 127 | 435 | 5 | 13,772 |
| MAO-A | CHEMBL1951, enzyme A inhibition | Reduced monoamine breakdown | 548 | 2,049 | 914 | 14 | 11,762 |
| MAO-B | CHEMBL2039, enzyme B inhibition | Compare isoform-specific activity. No standalone pair rule | 2,093 | 1,663 | 1,505 | 16 | 10,010 |
| COX-1 | CHEMBL221, prostaglandin G/H synthase 1 | Platelet or mucosal effects alongside anticoagulation | 228 | 684 | 272 | 18 | 14,085 |
| COX-2 | CHEMBL230, prostaglandin G/H synthase 2 | Compare isoform-specific activity. No standalone pair rule | 1,339 | 949 | 903 | 20 | 12,076 |
| hERG | CHEMBL240, KCNH2 current block | Potential shared repolarizing current block | 611 | 2,584 | 1,666 | 35 | 10,391 |

Positive labels require an assay value or censoring bound proving IC50 ≤1 µM. Low activity requires a value or bound proving IC50 ≥10 µM. These thresholds are shared laboratory operating definitions. The measured low-activity class does not establish absence of the pharmacology in other conditions. Intermediates, contradictory definite measurements, and molecules without an eligible assay for a class are masked. A molecule may have several positive labels. Exact standardized full InChIKeys collapse salts and replicate identities. The manifest records every included assay measurement with molecule, assay, activity, document and PubMed identifiers where supplied. Clinical target engagement, unbound exposure, route and marketed status were not inferred from these records.

The full snapshot has **15,287** curated structures. Five failed the existing tautomer/fingerprint pipeline and were excluded with their identities and reasons. The split contains **9,170 train, 1,530 calibration, 1,526 validation and 3,056 test molecules**. A split can contain many unmeasured label cells. The model evaluation masks them and uses the same measured cells for all comparators. The six test panels have 63 to 405 distinct nonempty Murcko scaffolds per target. [Dataset manifest](drug_group_v1/data_manifest.json) · [Split manifest](../models/drug-groups-v1/split_manifest.csv)

## Models and leakage controls

The prototype reuses the repository's salt/identity separation, feature tautomer and chiral **1,024-bit radius-2 Morgan fingerprint**, plus ten RDKit descriptors. Full connectivity, transitive Tanimoto ≥.85 neighbours and shared nonempty Murcko scaffolds stay in one common split across all targets. Development and test structures cannot enter each other's chemical groups. Sixty-four reproducible group assignments were considered by label support and balance before fitting. Model selection never uses the frozen test scores. Inference withholds scores for exact connectivity seen during development and requires nearest class training similarity in `[.30,.85)`.

Six independent supervised estimators handled the masked multi-label task. Every family tuned on three grouped inner training folds using AUPRC. The grid used C .1/1 for linear SVM and regularized logistic models, C 1/5 with scale gamma for RBF SVM, and 100 random-forest trees with minimum leaf size 2/6. The combined logistic model used Morgan and standardized descriptors. A constant baseline used per-class training prevalence. A seventh comparator, a parameter-free Tanimoto nearest-neighbour vote in the style of Vilar et al. (2012), was added afterwards and scored on the frozen split rather than a refit of it; its protocol and its result are in [the baseline section below](#structural-nearest-neighbour-baseline). Each nonconstant score was calibrated via a fitted sigmoid on held-out calibration data. Validation selected the family and the lowest qualifying threshold, requiring ≥80% selective precision and eight emissions. The research test gate then checked independent-group bootstrap bounds and minimum emission quality. The [protocol](drug_group_v1/PROTOCOL.md) records the exact criteria. The gate only authorizes displaying laboratory hypotheses in this experiment.

No compound names, target IDs, group labels, text, registry fields, or pair-lookup records entered training features. Exact assay positives from development can still appear as separate retrieved premises in the demo. The output preserves the evidence kind and underlying assay reference. The three FDA anticoagulant anchors are retrieved from single-agent pharmacology and were never training labels. Outputs requiring a predicted premise are compared against the fully retrieved group route to avoid counting retrieved-only coverage as ML lift. Group rule statements are based on labels and guidance. Consequently those same sources cannot independently validate their clinical translation.

### Shared test comparison

| Method | Macro AUROC | Macro AUPRC | Macro F1 | Micro AUROC | Micro AUPRC | Micro F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Linear Morgan SVM | .832 | .774 | .555 | .900 | .853 | .657 |
| RBF Morgan SVM | .873 | .813 | .601 | .923 | .887 | .708 |
| Morgan random forest | .872 | .821 | .617 | .919 | .889 | .720 |
| Morgan logistic | .831 | .759 | .531 | .901 | .859 | .681 |
| Descriptor logistic | .677 | .619 | .359 | .837 | .760 | .565 |
| Combined logistic | .805 | .752 | .631 | .890 | .836 | .703 |
| Tanimoto nearest neighbour | .831 | .791 | .611 | .905 | .857 | .725 |
| Class prevalence | .500 | .447 | .405 | .766 | .667 | .694 |
| Validation-selected per class | .856 | .803 | .612 | .915 | .878 | .714 |

There are **2,707** measured test label cells. Micro pooling gives weight to common groups and can reward class prevalence by itself. Macro AUPRC is the clearer comparison across tasks. The point estimate for forest AUPRC exceeds RBF SVM. RBF has slightly higher AUROC; there is no demonstration of overall SVM superiority. Paired 95% intervals in the evaluation bundle resample chemical groups and compare each family with descriptor logistic on the same rows. The nearest-neighbour row is not one of the six fitted families; it was produced later by the separate procedure in the [baseline section](#structural-nearest-neighbour-baseline) and belongs in this table only because it is scored on the same cells. Its macro F1 and micro F1 are within .002 and .011 of the validation-selected ensemble, which is the first sign that the supervised margin here is narrow.

| Class | Train +/− | Cal +/− | Val +/− | Test +/− | Test prevalence | Selected family | AUROC | AUPRC [95% CI] |
| --- | --- | --- | --- | --- | ---: | --- | ---: | --- |
| SERT | 623/79 | 32/13 | 82/12 | 211/23 | .902 | RF | .850 | .978 [.942,.996] |
| MAO-A | 373/1211 | 49/217 | 37/192 | 89/429 | .172 | RF | .871 | .684 [.517,.799] |
| MAO-B | 1309/1030 | 249/190 | 160/140 | 375/303 | .553 | RBF SVM | .892 | .887 [.818,.934] |
| COX-1 | 140/428 | 23/54 | 14/48 | 51/151 | .252 | RBF SVM | .845 | .659 [.473,.821] |
| COX-2 | 813/564 | 110/99 | 160/134 | 251/152 | .623 | Morgan logistic | .772 | .833 [.770,.910] |
| hERG | 358/1543 | 56/247 | 77/242 | 120/552 | .179 | RBF SVM | .908 | .777 [.666,.867] |

| Class | Threshold | Precision | Recall | Specificity | F1 | TN/FP/FN/TP | ECE / Brier | In domain | Emitted / abstained |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| SERT | .540714 | .914 | .957 | .174 | .935 | 4/19/9/202 | .029/.076 | 222/234 | 209 / 10.7% |
| MAO-A | .50 diagnostic | .838 | .348 | .986 | .492 | 423/6/58/31 | .045/.091 | 501/518 | 0 / 100% |
| MAO-B | .505547 | .820 | .848 | .769 | .834 | 233/70/57/318 | .082/.136 | 655/678 | 378 / 44.2% |
| COX-1 | .50 diagnostic | .792 | .373 | .967 | .507 | 146/5/32/19 | .075/.137 | 172/202 | 0 / 100% |
| COX-2 | .935349 | .920 | .183 | .974 | .306 | 148/4/205/46 | .047/.185 | 361/403 | 50 / 87.6% |
| hERG | .652415 | .885 | .450 | .987 | .597 | 545/7/66/54 | .052/.072 | 568/672 | 61 / 90.9% |

### All six labels at a glance

One row per label, every figure from `evaluation.json` and `nn_baseline.json`. Thresholds are
the calibrated probability cutoffs accepted on validation; MAO-A and COX-1 have none, so their
operating figures are diagnostic at .5 and they emit nothing.

| Label | Family | Gate | Test +/− | Prev. | AUROC | AUPRC [in-domain 95% CI] | Thresh. | Prec. | Rec. | Spec. | F1 | TN/FP/FN/TP | ECE/Brier | AD cover. | Emitted | Abst. | AP at Tanimoto <.50 | vs neighbour |
| --- | --- | --- | --- | ---: | ---: | --- | --- | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: | ---: | --- | --- |
| **SERT** | random forest | pass | 211/23 | .902 | .850 | .978 [.950,.995] | .540714 | .914 | .957 | **.174** | .935 | 4/19/9/202 | .029/.076 | .949 | 209 | .107 | .913 (n=79) | +.032 [+.004,+.072] |
| **MAO-A** | random forest | **fail** | 89/429 | .172 | .871 | .684 [.584,.830] | none | .838 | .348 | .986 | .492 | 423/6/58/31 | .045/.091 | .967 | **0** | 1.000 | .377 (n=202) | +.039 [−.108,+.198] |
| **MAO-B** | RBF SVM | pass | 375/303 | .553 | .892 | .887 [.821,.935] | .505547 | .820 | .848 | .769 | .834 | 233/70/57/318 | .082/.136 | .966 | 378 | .442 | .802 (n=234) | **+.045 [+.009,+.086]** |
| **COX-1** | RBF SVM | **fail** | 51/151 | .252 | .845 | .659 [.400,.842] | none | .792 | .373 | .967 | .507 | 146/5/32/19 | .075/.137 | .851 | **0** | 1.000 | .708 (n=95) | −.032 [−.143,+.137] |
| **COX-2** | Morgan logistic | pass | 251/152 | .623 | .772 | .833 [.783,.933] | .935349 | .920 | .183 | .974 | .306 | 148/4/205/46 | .047/.185 | .896 | 50 | .876 | .840 (n=184) | −.026 [−.065,+.020] |
| **hERG** | RBF SVM | pass | 120/552 | .179 | **.908** | .777 [.690,.902] | .652415 | .885 | .450 | .987 | .597 | 545/7/66/54 | .052/.072 | .845 | 61 | .909 | .645 (n=274) | +.016 [−.077,+.129] |

Training support, for reference: SERT 623/79, MAO-A 373/1211, MAO-B 1309/1030, COX-1 140/428,
COX-2 813/564, hERG 358/1543. Calibration and validation counts are in `evaluation.json`.

Read this table by column, not by headline. **SERT's .978 AUPRC sits beside .174 specificity on
a 90.2%-positive panel** — the two numbers together say the model rarely refuses anything, which
is exactly what the candidate triage above then demonstrates in the wild. **hERG has the best
AUROC (.908) and the most defensible operating point**, buying .885 precision at 90.9%
abstention. **COX-2 trades almost all recall (.183) for precision (.920)** at a .935 cutoff, and
is the one class a parameter-free similarity lookup scores higher on. **MAO-B is the only label
whose supervised advantage over that lookup has an interval clear of zero.** Every class loses
discrimination on distant chemistry, MAO-A catastrophically (.684 → .377).

Confusion matrices apply cutoffs on all measured test rows for comparability. Emission also requires the applicability domain and release gate. MAO-A and COX-1 had no qualifying validation cutoff. In-domain selective precision for SERT, MAO-B, COX-2 and hERG was .919, .823, .920 and .885. SERT's test set was **90.2% positive** and its specificity was only **17.4%**. Its apparent precision is sensitive to the assay data's class mix. The broad candidate output below illustrates that limitation. At nearest training Tanimoto <.50, SERT AP fell to .913 (79 cases), MAO-A to .377 (202) and hERG to .645 (274). The other distant panels, thresholds, reliability bins and confidence intervals are in [evaluation.json](../models/drug-groups-v1/evaluation.json).

### Structural nearest-neighbour baseline

The comparison the first pass omitted. Vilar et al. (2012) screen interactions by molecular
similarity alone, so the question a Morgan classifier has to answer is not whether it beats
descriptors but whether it beats *looking up the nearest labelled structure*. This comparator
has one hyperparameter and no fitted coefficients: a query's score is the similarity-weighted
vote of its k nearest training structures by Tanimoto on the same 1,024-bit chiral Morgan
fingerprint.

It was added after the model was frozen, so it was scored **on the released split rather than a
refit of it**. The frozen `split_manifest.csv` supplies every partition and chemical group, and
the frozen `test_predictions.csv` supplies the released and descriptor scores for the identical
rows. Reconstruction is checked rather than assumed: the nearest-training-similarity recomputed
for every test row matches the frozen `nearest_train` column to **0.00e+00** in all six classes.
The protocol is otherwise the one the fitted families used — k chosen from {1,3,5,9} on the same
three grouped inner training folds by AP, a sigmoid calibrated on the calibration partition, a
threshold accepted on validation under the same ≥80% precision and eight-emission rule, and the
same `[.30,.85)` applicability domain. Ties in similarity are broken by reference order and never
by label; an earlier draft broke them toward positives, which inflated this baseline by up to
.027 AP and is corrected here.

On validation — the only legitimate selection signal — the baseline would have been chosen for
three of six classes:

| Class | Best fitted family on validation AP | Neighbour validation AP | Would validation prefer the neighbour? |
| --- | --- | ---: | --- |
| SERT | random forest .984 | .950 | no |
| MAO-A | random forest .427 | **.430** | yes, by .003 |
| MAO-B | RBF SVM .829 | **.840** | yes, by .011 |
| COX-1 | RBF SVM .631 | .511 | no |
| COX-2 | Morgan logistic .668 | **.815** | yes, by .147 |
| hERG | RBF SVM .726 | .629 | no |

On the frozen test rows, with 95% intervals resampling whole chemical groups and paired on the
same rows, that preference turns out to have been right once and wrong once:

| Class | k | Neighbour AUROC | Neighbour AP | Released AP (family) | Released − neighbour AP [95% CI] | Neighbour − descriptor AP [95% CI] |
| --- | ---: | ---: | ---: | --- | --- | --- |
| SERT | 5 | .729 | .946 | .978 (RF) | **+.032 [+.004,+.072]** | +.064 [+.011,+.112] |
| MAO-A | 3 | .878 | .646 | .684 (RF) | +.039 [−.108,+.198] | +.418 [+.249,+.583] |
| MAO-B | 9 | .849 | .842 | .887 (RBF SVM) | **+.045 [+.009,+.086]** | +.106 [−.011,+.254] |
| COX-1 | 5 | .845 | .691 | .659 (RBF SVM) | −.032 [−.143,+.137] | +.203 [−.046,+.422] |
| COX-2 | 9 | .798 | .859 | .833 (Morgan logistic) | −.026 [−.065,+.020] | +.109 [+.028,+.201] |
| hERG | 9 | .889 | .761 | .777 (RBF SVM) | +.016 [−.077,+.129] | +.133 [+.033,+.231] |

**The released model is demonstrably better than structural similarity for SERT and MAO-B, and
indistinguishable from it for the other four.** No class favours the neighbour baseline with an
interval clear of zero. MAO-B is a direct validation/test disagreement: validation preferred the
baseline by .011 and the test rows then favoured the fitted RBF SVM by .045 [+.009,+.086], which
is a lesson about the size of these validation panels rather than a result about chemistry.
COX-2, where validation preferred the baseline by a wide .147, lands at −.026 [−.065,+.020] on
test — not a reversal, but no demonstrated supervised benefit either. Every class beats
descriptor-only logistic regression, four of them with intervals clear of zero, which locates the
signal in the fingerprint rather than in the choice of learner.

Stratifying the same rows by nearest-training similarity shows where the supervised increment
lives. These are point differences in average precision on a shared row set; the intervals above
are the inferential claim, and the per-class bands below hold as few as four positives.

| Nearest-training Tanimoto | n | Prevalence | Released AP | Neighbour AP | Descriptor AP | Released − neighbour | Released − descriptor |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [.30,.40) | 342 | .374 | .786 | .748 | .737 | **+.038** | +.049 |
| [.40,.50) | 498 | .402 | .873 | .860 | .744 | +.013 | +.128 |
| [.50,.70) | 1,124 | .427 | .891 | .862 | .780 | +.029 | +.112 |
| [.70,.85) | 515 | .398 | .952 | .951 | .780 | **+.001** | +.172 |

Three things read off this. **All three methods decay towards distant chemistry** — the released
model falls from .952 to .786 as the nearest training neighbour recedes, so the headline figures
describe close analogues more than genuinely unfamiliar structures. **The neighbour baseline
converges on the fitted models exactly where a lookup should work**, matching them to +.001 on
the closest band and trailing by +.038 on the most distant one. That is the honest case for
fitting a model at all: it buys discrimination in the regime the project cares about, drugs
unlike anything in the training set. **The descriptor gap widens on close analogues** (+.172),
because fingerprints carry the local structural detail that ten whole-molecule descriptors
average away. Per class, MAO-B shows the pattern most cleanly (+.153 at [.30,.40) decaying to
+.013 at [.70,.85)), with SERT (+.087) and hERG (+.089) behaving the same way on the distant
band; COX-1 and COX-2 run the other way there, on 7 and 36 positives respectively.

Two consequences for this experiment. The research gate required the selected family to beat
descriptor logistic regression inside the domain; **had it required beating the neighbour
baseline instead, only MAO-B would have cleared it**, and MAO-B carries no standalone pair rule
by design. And COX-2's released choice of Morgan logistic regression is the weakest of the six:
validation preferred the baseline by .147 and test gives the fitted family no advantage. The
frozen artifact is left as it is — COX-2 feeds no group rule, so nothing downstream changes — but
a v2 selection pool should include this comparator rather than only the supervised families.
[Baseline bundle](drug_group_v1/nn_baseline.json) · [Per-row baseline scores](drug_group_v1/nn_baseline_test_predictions.csv) · [Similarity bands](drug_group_v1/similarity_bands.json)

### External-source check

The FDA CiPA hERG comparator file has 29 rows. Ten had exact connectivity in the experimental dataset, seven shared scaffolds, four resolved incompletely, and eight remained without certified original-assay separation. Separately inspected integrated hERG data reused a ChEMBL development set and had mixed-source test records. I did not promote either to a strict external test. The experiment therefore establishes scaffold/analogue-held-out discrimination within the ChEMBL-derived source mix. Transfer to a new lab or drug population remains unmeasured. [FDA CiPA file](https://github.com/FDA/CiPA/blob/Model-Validation-2018/AP_simulation/data/newCiPA.csv) · [CiPA audit](drug_group_v1/cipa_audit.json) · [Integrated external hERG candidate](https://zenodo.org/records/5807719)

## Group mechanisms and pair coverage

| Rule | Symmetric groups | Mechanism and caveat |
| --- | --- | --- |
| DG-001 | SERT and MAO-A | Serotonin uptake and breakdown overlap. Relevant CNS exposure and MAO-A scope are required. |
| DG-002 | hERG and hERG | Potential shared current block. Individual target activity cannot establish joint QT effects; exposure and other channels matter. |
| DG-003 | COX-1 and anticoagulant | Possible platelet or mucosal effects during anticoagulation. COX-1 prediction did not clear the gate. |
| DG-004 | SERT and anticoagulant | Potential platelet serotonin/haemostasis overlap. Evidence for established therapeutic reuptake inhibitors cannot automatically be extrapolated to every assay hit. |

Each rule binds both premises, labels predicted and retrieved evidence distinctly, and retains citations and applicability qualifiers. Each also declares a relationship type, an `evidence_scope` and a prose statement of the strength and limits of its source; a test asserts the schema is complete, that every scope is `class_level_hypothesis` — **no rule in the table carries pair-specific evidence** — and that no rule text asserts a severity. Those fields travel into the CLI output with the finding. MAO-B and COX-2 were measured and evaluated without an inferred pair rule. The anticoagulant side comes from retrieved Eliquis, Xarelto and Coumadin pharmacology. The group CLI never assigns clinical severity. [Rule book](../config/drug_group_rules.v1.json) · [Retrieved anchors](../config/drug_group_anchors.v1.json) · [FDA sertraline label](https://www.accessdata.fda.gov/drugsatfda_docs/label/2023/019839s102%2C020990s059lbl.pdf) · [ICH hERG interpretation](https://database.ich.org/sites/default/files/E14-S7B_QAs_Step4_2022_0221.pdf) · [FDA apixaban label](https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=fd383ae7-1e34-44ef-b8f1-ca6906dfbcef)

The fixed universe consists of 1,533 verified featurizable drugs in the frozen SQLite snapshot. **1,174,278** unordered pairs were screened. Removing **200,562** documented or partial pairs leaves **973,716** candidates, of which both endpoints were DDInter-indexed for **910,233**. Both endpoints had at least one in-domain experimental group score for **144,517** of those pairs. This eligibility count allows withheld model gates and below-threshold probabilities. At molecule-class level, 7,285 assessments were outside domain, 369 were withheld by the model gate, 750 were below cutoff, and 188 were accepted. A further 101 molecule identities were withheld from prediction because their connectivity was seen during development.

| Route | Undocumented or partial-excluded pairs with a mechanism |
| --- | ---: |
| A · existing retrieved-only rules | 2,426 |
| B · frozen P1 plus existing rules | 3,163 |
| C · group rules, retrieved or predicted premises | 345 |
| C · group rules with at least one predicted premise | 333 |
| D · B union C | 3,505 |
| D · B union only prediction-bearing C | 3,494 |
| Prediction-dependent addition beyond B and retrieved-only C | **331** |

The 331 additions reuse **123** predicted drug–group premises. **327** have both drugs indexed and lacked a documented pair in the frozen snapshot. Four lack joint DDInter indexing. **17** additions have two predicted premises. DG-004 accounts for 254 additions, DG-002 for 50, and DG-001 for 27. Benzalkonium alone contributes a premise to 23 of the additions, and all 27 DG-001 additions share phenelzine as their MAO-A premise. Those are dependence and clinical-relevance concerns. Neither the number of pairs nor an index gap estimates correctness or scientific novelty. [Full candidate and dependence trace](drug_group_v1/coverage.json)

### Candidate triage — what survives scrutiny

The 331 were counted, not vetted. Curated flags in
[`config/drug_group_triage.v1.json`](../config/drug_group_triage.v1.json) are applied
afterwards by a separate pass that **annotates and never deletes**: every candidate keeps its
original premises and probabilities in
[candidate_triage.json](drug_group_v1/candidate_triage.json), so a reviewer who rejects a flag
recovers the original claim, and a test asserts no candidate is dropped or rewritten. Each flag
is a retrieved judgement about single-agent pharmacology or product context with its own
citation, marked `needs_review`. None is a measurement of any pair.

| Verdict | Candidates | DG-001 | DG-002 | DG-004 |
| --- | ---: | ---: | ---: | ---: |
| Disqualified — a premise the evidence removes | 31 | 1 | 27 | 3 |
| Weakened — a premise the evidence undercuts | 277 | 26 | 0 | 251 |
| **Retained for review** | **23** | 0 | 23 | 0 |

**Which premises produce the candidates.** 123 distinct predicted premises generate all 331,
and dependence is extreme: **281 of 331 (85%) rest on a predicted SERT premise**, all 254
DG-004 findings and all 27 DG-001 findings. Every DG-001 candidate pairs a predicted SERT
premise with the *same* retrieved MAO-A premise — phenelzine — because MAO-A never clears the
release gate. DG-004's retrieved side is rivaroxaban (97), apixaban (96) or warfarin (61). The
remaining 50 are DG-002 hERG pairs.

**The SERT route is the dominant finding here, and it is negative.** The class is scored as
unreliable for candidate generation, not adjudicated drug by drug, because its own emitted
premise list falsifies it: 5-HT₁ receptor *agonists* that are not uptake inhibitors
(sumatriptan .996, almotriptan .987, zolmitriptan .975), ACE inhibitors (enalapril .647,
ramipril .635), benzodiazepines (lorazepam .906, clorazepate .850), a carbonic anhydrase
inhibitor (dichlorphenamide .742), carbidopa (.634) whose peripheral restriction is the point
of the molecule, and oncology agents (tamoxifen .968, sorafenib .966, mitotane .938). Of 108
distinct emitted SERT premise drugs, only the tricyclics and close relatives — imipramine
(.906), desipramine (.899), nortriptyline (.923), doxepin (.907), trimipramine (.962),
amoxapine (.973) — have independently documented transporter activity. This is the predicted
consequence of a 90.2%-positive panel at 17.4% specificity, and it means the headline .978 AP
describes the panel's class balance more than the model's discrimination.

**The contradicted hERG premise.** Chlorpheniramine (predicted .747) touches **5** candidates;
published oocyte patch-clamp puts its IC50 at 15.6–25.5 µM, on the low-activity side of the
≤1 µM bound the positive class asserts. Review surfaced a **second** over-called premise the
first pass missed: hydroxyzine (predicted .836) has well-documented hERG block but at about
5.9 µM — real activity, roughly sixfold weaker than the predicted class claims — touching 1
candidate. Both are disqualifying for the affected candidates.

**Topical, excipient and microdose premises.** 31 candidates are disqualified or weakened on
product context. Benzalkonium is the single largest dependence in the whole audit, supplying a
premise to **23** candidates while being a preservative excipient with no systemic therapeutic
dose for a coadministration hypothesis to attach to. Ioflupane I-123 (4) is a diagnostic
microdose whose label states no pharmacologic effects are expected. Weakened rather than
disqualified, because systemic exposure is unquantified rather than absent: tetracaine (4),
cyclopentolate (4) — whose label directs lacrimal compression precisely *because* systemic
absorption occurs — naphazoline (3), levonordefrin (3) and revefenacin (4), inhaled with under
3% oral bioavailability.

**What remains.** **23 candidates**, every one a DG-002 hERG pair, all with both drugs
DDInter-indexed and no documented record in the frozen snapshot. They reduce to **5 distinct
predicted premises** — phenyltoloxamine (6), meclizine (6), chlorcyclizine (6), cyclizine (5),
nefazodone (3) — against five retrieved hERG partners, each appearing exactly four times:
cisapride, ondansetron, astemizole, dofetilide and verapamil. That concentration is itself the
finding: **23 candidates are 5 premise claims**, and refuting one antihistamine premise removes
five or six candidates at once.

### Independent checks and failure analysis

- **Imipramine plus apixaban** has supportive group-level evidence. Imipramine was held out and scored .90614 for functional SERT inhibition. Primary human-transporter uptake work supports that premise. The FDA establishes apixaban's anticoagulant role. An independent human DOAC/antidepressant study included imipramine in its cohort and reports drug-class results. It does not supply a separately identifiable imipramine–apixaban bleeding effect. This is a mechanistically plausible candidate with no verified exact-pair outcome. [Human SERT experiment](https://pmc.ncbi.nlm.nih.gov/articles/PMC2832986/) · [Clinical cohort](https://pmc.ncbi.nlm.nih.gov/articles/PMC8855103/)
- **Cisapride plus chlorpheniramine** shows a challenged premise. The model emitted chlorpheniramine hERG probability .74747, while a published experiment on human hERG expressed in oocytes reported IC50 of 15.6–25.5 µM across its voltage conditions. Those values are on the low-activity side of this experiment's cutoffs. Assay conditions affect potency, so this is concrete conflicting laboratory data, with no proof of pair-level noninteraction. Five candidate pairs reuse this hERG premise. [Primary current-block study](https://pmc.ncbi.nlm.nih.gov/articles/PMC2766741/)
- **Naphazoline with an anticoagulant** and **benzalkonium hERG combinations** show the missing exposure gate. The reviewed products are ophthalmic or commonly local formulations, and the classifier does not establish systemic target engagement. The three naphazoline and 23 benzalkonium outputs remain in the coverage count as unsupported clinical extrapolations. The source product context is specific; it does not disprove every possible route. [FDA naphazoline review](https://www.accessdata.fda.gov/drugsatfda_docs/nda/2025/218424Orig1s000MedR.pdf) · [EMA benzalkonium excipient review](https://www.ema.europa.eu/en/documents/scientific-guideline/questions-and-answers-benzalkonium-chloride-used-excipient-medicinal-products-human-use_en.pdf)

### The five candidates most worth validating

Drawn from the 23 retained, ranked by how much independent evidence stands behind them and how
plausible coadministration is. **Evidence type is separated deliberately**, because the three
kinds are not interchangeable:

- *Independent* — a primary measurement or regulatory action from outside this experiment's
  training source.
- *Shared-source* — a ChEMBL assay row from the same corpus family the model was fitted on.
  It corroborates nothing on its own.
- *Rule-derived / class-level* — a label or guidance statement about **classes**, which is what
  DG-002 already declares as `class_level_hypothesis`. It is not pair evidence.

| # | Pair | Predicted premise | Partner premise | Independent support for the premises | Pair-specific outcome evidence |
| --- | --- | --- | --- | --- | --- |
| 1 | **ondansetron + meclizine** | meclizine hERG .810 | ondansetron, shared-source ChEMBL | **Partner: independent.** FDA safety communication documents dose-dependent QT, mean +20 msec at 32 mg IV; that dose was withdrawn in Dec 2012 and single IV doses capped at 16 mg. **Predicted side: none found.** | none |
| 2 | **ondansetron + cyclizine** | cyclizine hERG .699 | as above | Same partner evidence. Predicted side: a cardiotoxicity review tabulates cyclizine and meclizine with "?" and no reported cases — absence of evidence, not evidence of absence. | none |
| 3 | **dofetilide + meclizine** | meclizine hERG .810 | dofetilide, shared-source | **Partner: independent.** A licensed pure IKr blocker with a boxed torsade risk; its label says concomitant use with QT-prolonging drugs "has not been studied and is not recommended". That example list names phenothiazines, cisapride, TCAs and macrolides — **not antihistamines**, so this is class-level guidance that does not reach this pair. | none |
| 4 | **nefazodone + meclizine** | **both predicted**: nefazodone .794, meclizine .810 | — | **Predicted side: independent and strong.** Primary patch-clamp in HEK-293 puts nefazodone hERG IC50 at **45.3 nM**, comfortably inside the ≤1 µM positive class, from a study outside the model's inputs; hiPSC-cardiomyocyte work adds multi-channel effects. This is the **only** independently corroborated predicted premise in the whole candidate set. | none |
| 5 | **astemizole + chlorcyclizine** | chlorcyclizine hERG .803 | astemizole, shared-source | **Partner: independent.** Astemizole was withdrawn from market over QT and torsade — regulatory action, not an assay row. Predicted side: none found. | none |

Three honest qualifications. **Clinical relevance is inverse to evidence strength here:**
candidate 4 has the best-corroborated premise but nefazodone was withdrawn in the US in 2004,
and candidates 3 and 5 involve a specialist-monitored antiarrhythmic and a withdrawn drug.
Candidates 1 and 2 are the ones that matter, because ondansetron and the piperazine
antiemetics are both marketed and are plausibly co-prescribed for nausea and vertigo.

**One retained candidate class is mechanistically weak despite a valid premise.** The four
verapamil pairs rest on genuine hERG block, but verapamil is the textbook "balanced blocker":
concurrent L-type calcium and sodium current block offsets the hERG effect, it does not alter
T-wave morphology where pure block does, and CiPA classifies it as low torsade risk. DG-002's
own caveats — that individual hERG block does not establish QT prolongation, and that
concurrent ion-channel effects matter — are vindicated by one of its own outputs. Those four
should be read as true-premise, low-consequence.

**No pair in the retained set has both premises independently corroborated.** For the 20
antihistamine pairs the partner side is independently supported and the predicted side is not;
for the 3 nefazodone pairs the reverse holds. That asymmetry, not the pair count, is what the
next experiment has to close.

[Sources: FDA ondansetron QT communication](https://www.fda.gov/drugs/drug-safety-and-availability/fda-drug-safety-communication-updated-information-32-mg-intravenous-ondansetron-zofran-dose-and-pre) · [Tikosyn label](https://www.accessdata.fda.gov/drugsatfda_docs/label/2016/020931s013lbl.pdf) · [Nefazodone hERG electrophysiology](https://www.osti.gov/biblio/22285588) · [Hydroxyzine hERG and pharmacovigilance](https://orbi.umons.ac.be/bitstream/20.500.12907/48853/1/Schlit%202017%20Hydroxyzine.pdf) · [Verapamil balanced block](https://pmc.ncbi.nlm.nih.gov/articles/PMC4579946) · [H1-antihistamine cardiotoxicity review](https://medcraveonline.com/JAPLR/cardiotoxicity-of-h1-antihistamines.html)

These purposive checks found **zero verified exact positive pair outcomes and zero verified exact negative pair outcomes**. There is one directly challenged predicted class premise and there are formulation/exposure gaps as above. No new candidate pair overlaps an exact v1 or v2 human PK reference pair. Those frozen references target AUC, whereas the new hypotheses are mostly pharmacodynamic. The result supports added coverage and selected group-level effects only. Pair precision, pair recall and a confidence interval for either cannot be estimated.

## Verified live cases

1. `fluoxetine` is a measured-positive test identity. The CLI emits SERT **.95165** at nearest training Tanimoto **.38776** and MAO-B **.71384** at **.35417**. The remaining four groups return no probability at all: MAO-A, COX-1, COX-2 and hERG are all below the .30 similarity floor. No pair is created from a single drug.
2. `imipramine apixaban` returns `not_documented` in the snapshot and one **DG-004** hypothesis. It binds the predicted imipramine SERT premise and retrieved apixaban anticoagulant evidence. Existing A and B routes were silent on that pair in the coverage run.
3. `caffeine apixaban` shows an abstention. Caffeine is a known development identity and its unseen-drug score is withheld. No group hypothesis fires for the pair.
4. `fluoxetine imipramine apixaban caffeine` resolves four distinct ingredients and outputs **six unordered pairs**. One has a novel hypothesis in the fixed candidate audit. Another already has a stored interaction and a group hypothesis. The sections carry separate provenance.
5. `cisapride chlorpheniramine` shows the hERG hypothesis alongside the independent conflicting assay discussed above. The saved output retains its original model probability.

These cases were selected after fitting to illustrate real outputs. They did not choose the thresholds or models. All five were re-run against the released artifact while this section was written and reproduced the probabilities quoted here; repeated runs of the same input are byte-identical. [Captured live results](drug_group_v1/demo_cases.json) · [Demonstration guide with exact commands](DRUG_GROUP_DEMO_GUIDE.md)

## Windows PowerShell reproduction

```powershell
Set-Location 'C:\Users\amand\Desktop\CollegeStuff\Capstone\Morgan\.cache\drug-group-classification'
$env:DDI_OFFLINE = '1'
$env:DDI_CACHE_DIR = '../http'
New-Item -ItemType Directory -Force data/raw/drug-groups,.cache | Out-Null
curl.exe -fLsS 'https://huggingface.co/datasets/lovingscience/chembl-raw-activities/resolve/main/chembl_v37_raw_activities.parquet?download=true' -o data/raw/drug-groups/chembl_v37_raw_activities.parquet
Get-FileHash data/raw/drug-groups/chembl_v37_raw_activities.parquet

python -X utf8 -m ddi.drug_groups prepare --parquet data/raw/drug-groups/chembl_v37_raw_activities.parquet --targets .cache/dg-targets-replay --out .cache/dg-data-replay
python -X utf8 -m ddi.drug_groups train --snapshot .cache/dg-data-replay --out .cache/dg-model-replay
python -X utf8 -m ddi.drug_groups coverage --db ../../data/ddi.sqlite --model .cache/dg-model-replay/model.joblib --out .cache/dg-coverage-replay.json
curl.exe -fLsS 'https://raw.githubusercontent.com/FDA/CiPA/Model-Validation-2018/AP_simulation/data/newCiPA.csv' -o data/raw/drug-groups/cipa-fda.csv
python -X utf8 -m ddi.drug_groups.external --db ../../data/ddi.sqlite --model .cache/dg-model-replay/model.joblib --cipa data/raw/drug-groups/cipa-fda.csv --out .cache/dg-cipa-replay.json

python -X utf8 -m ddi.drug_groups neighbour-baseline --snapshot .cache/dg-data-replay --model-dir models/drug-groups-v1 --out .cache/dg-nn-replay.json
python -X utf8 -m ddi.drug_groups similarity-bands --predictions .cache/dg-nn-replay_test_predictions.csv --out .cache/dg-bands-replay.json
python -X utf8 -m ddi.drug_groups triage --coverage reports/drug_group_v1/coverage.json --out .cache/dg-triage-replay.json

$common = @('--db','../../data/ddi.sqlite','--model','models/drug-groups-v1/model.joblib')
python -X utf8 -m ddi.drug_groups demo @common fluoxetine
python -X utf8 -m ddi.drug_groups demo @common imipramine apixaban
python -X utf8 -m ddi.drug_groups demo @common caffeine apixaban
$regimen = python -X utf8 -m ddi.drug_groups demo @common fluoxetine imipramine apixaban caffeine | ConvertFrom-Json
$regimen.pairs | Select-Object names, documented_status, status
python -m ddi.drug_groups.integrity verify reports/drug_group_v1/frozen_sha256.json
python -m pytest -q -p no:cacheprovider --basetemp .cache/pytest-dg-replay tests/test_drug_groups.py tests/test_ui.py
```

The parquet SHA-256 is `ffd621aa188d4e068447267160a3db75af64fbb605a4a99ce1ae0d4a0f6d3df1`. PyArrow is needed for preparation. The versioned artifact includes the RDKit feature schema, trained estimators, calibration, thresholds and assay provenance. ChEMBL-derived target extracts, full measurement ledger and masked molecular snapshot are kept locally under `data/raw/drug-groups/`; hashes are recorded in the report bundle. Tests and coverage open the unchanged production SQLite snapshot in read-only mode. The initial and final integrity manifests verified 369 protected files. [Model](../models/drug-groups-v1/model.joblib) · [Source manifest](drug_group_v1/data_manifest.json) · [Frozen integrity manifest](drug_group_v1/frozen_sha256.json)

## Recommendation

Keep the drug-group route research-only. The strongest finding is chemical generalization for selected **in vitro** targets. The limiting step is translation from assay activity to the exact coadministered drugs and regimen. Focus the next experiment on one mechanism, preferably hERG or a precisely scoped platelet interaction, and obtain a drug-like external assay with explicit weak controls plus independently studied pair-level outcomes and matched exposure. Add product/formulation and unbound exposure to the pair gate before comparing candidate precision. The existing UI and frozen P1/P2 routes do not need the experimental group classifier.

Two methodological changes should carry into any continuation. **Put the nearest-neighbour comparator in the selection pool and in the release gate**, not alongside them as an afterthought: it cost nothing to compute, it would have changed the COX-2 choice, and a gate phrased against descriptor-only regression sets a bar that structural similarity clears on its own. **Report the similarity-stratified figures as the headline rather than the pooled ones.** The pooled .803 macro AUPRC is dominated by test structures with a close training analogue, and the number that speaks to the project's actual claim — properties for drugs no source documents — is the .786 in the [.30,.40) band, against .748 for a similarity lookup. The honest summary of this experiment is that Morgan fingerprints carry real group signal, that fitting a model on them adds a measurable but modest increment concentrated on unfamiliar chemistry, and that neither result has yet been connected to a verified pair-level outcome.
