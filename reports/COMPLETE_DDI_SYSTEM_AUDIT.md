# Complete local DDI system audit

The Windows workbench combines the validated retrieval and inference system with separately labelled research replays. The live request uses the original 165,847,040-byte DDI SQLite snapshot, read-only. The Capstone's clinical prediction problem remains open. Distribution, runtime and model-version claims below describe the artifacts in these worktrees.

## Architecture and dependency graph

```mermaid
flowchart TD
  A["User enters 2–6 drug names"] --> B["D1 identity via SQLite index or RxNorm / PubChem cache"]
  B --> C["D4 standardised structures, Morgan bits and descriptors"]
  B --> D["D2 DDInter records and source coverage"]
  B --> E["D3 FDA and Stockley-derived property claims"]
  C --> F["P1 CYP3A4 assay scoring"]
  F --> G["Pair eligibility and independent FDA substrate premise"]
  D --> G
  E --> G
  E --> H["R2 matches, X1 reconciliation and X2 rendering"]
  G --> H
  C --> I["Six ChEMBL property classifiers"]
  E --> J["Retrieved group premises"]
  I --> K["v1.1 evidence gate and DG rules"]
  J --> K
  B --> L["Direct P2 frozen split / model"]
  C --> L
  B --> M["Audited human exposure reference lookup"]
  D & H & K & L & M --> N["Evidence-labelled pair views"]
  B --> O["Optional standalone replays"]
  O --> P["Original S0 P2 by grouping"]
  O --> Q["Curated FDA substrate extension"]
  F --> R["Molecular-only P1 diagnostic display"]
  N --> S["Architecture & subsystems catalogue"]
```

The interface presents this as eight views: input and overview, molecular processing, model inference, pairwise findings with the evidence network, pipeline trace, evidence and conflicts, research evaluation, and the architecture and subsystem catalogue. The catalogue is the only view that describes routes which never run on a given input, which is where evaluation-only, withheld and historical work stays visible.

Adapters call `ui.bridge.run_check`, `ddi.property_ml.runtime.Predictor`, `ddi.drug_groups.runtime.Study` and `ddi.direct_ddi.runtime.Scorer`. R2's audit reuses its existing candidate matcher and X1 tier function; no diagnostic output enters the pair rules. The host tests the same Python 3.12 environment for all four modules. The optional FDA replay uses the original research worktree and a separate Python subprocess, and the PK reference uses its existing hash-checking loader.

## Subsystem comparison

| Subsystem, code and dependencies | Input → output | Availability, measured scope and reliability | Next improvement |
| --- | --- | --- | --- |
| D1 identity · `ddi/data/registry.py`, `sources/rxnorm.py`, `sources/pubchem.py`, RxNav/RxClass, cached API and SQLite data | Name or synonym → canonical ingredient, RxCUI, CID, structure, ambiguity/refusal | Live local lookup and cache by default, configurable API fallback. Snapshot has 2,297 drug records, 2,106 verified, 121 ambiguous and 70 unresolved. Historical reviewed identity examples are separate from whole-store counts. Salt, isomer and mixture decisions can change downstream keys. | Add reviewed aliases and independent identity checks for novel APIs and mixtures. |
| D2 DDInter · `ddi/data/interactions.py`, `sources/ddinter.py` and original DDInter2 snapshot | Two resolved keys → documented, partial, not documented or unavailable, with citations | Live retrieval. 258,946 records, 1,984 indexed identities, snapshot 2026-11-20. A record establishes what the source reported. The unlabelled set contains unknown outcomes, and missing coverage cannot clear a pair. | Add auditable source coverage and study-specific corroboration. |
| D3 properties · `ddi/data/properties.py`, FDA parser, `ddi/data/stockley.py` and the original property claims | Ingredient → retrieved enzyme, transporter and other property claims with dates, coverage and review flags | Live retrieval. 655 claims, including 425 FDA table and 230 Stockley-derived claims. 304 metabolically characterised drugs in the reach report. FDA examples and index tables play different research roles. Sources can disagree, or share studies with DDInter. | Expand regulatory victim substrate and transporter roles using precise source locations and expert review. |
| D4 chemistry · `ddi/data/chem/standardize.py`, `features.py`, RDKit | Supported SMILES → standardized identity, ECFP4, feature counts and descriptors | Live. Radius 2, 1,024 bits and chirality under `std-v2/rdkit-2026.09.2+feat-v2`. Frozen D4 audit regenerated 1,538/1,538 supported structures deterministically. Identity and feature paths deliberately handle salts differently. Tanimoto measures shared bits. | Monitor representation changes across upgrades with a locked molecule panel. |
| R1/R2 · `rules/pk_rules.v1.yaml`, `ddi/reasoning/engine.py` | Directional evidence premises → transporter inhibition R-004, CYP inhibition R-007, CYP induction R-008 | Live rule matching and citation. 2,474 research findings among 23,569 unrecorded pairs with characterised endpoints. In documented pairs, the DDInter “metabolism” tag occurred for 79.6% of 5,145 R-007 and 87.5% of 2,763 R-008 firings against 49.7% overall. Concordance and reach measure coverage or agreement, with shared-source risk. | Independently verify premises and directional effects. |
| X1 reconciliation / X2 presentation · `ddi/report/reconcile.py`, `tiering.py`, `render.py`, `ddi/data/intended.py` | Retrieved and inferred signals → evidence tier, contradiction, source status and intended-effect annotation | Live. Eight curated intended combinations in the registry. Tier identifies evidence route rather than calibrated confidence. “Partial match” is discarded. Mechanical invariants are tested. | Preserve citation-level uncertainty and expand verified combination context. |
| ChEMBL P1 CYP3A4 · `ddi/property_ml/runtime.py`, `models/p1-chembl-cyp3a4-v1/` | Single molecular structure → calibrated assay inhibitor score, threshold, domain, and optional pair premise | Live. Stronger in the frozen scaffold assay scope than across patent sources. Requires independent FDA substrate support and a compatible DDInter status to enter R2. The separate molecular diagnostic has no pair authority. | Test prespecified independent lab panels and narrow poor cross-source transfer. |
| Six drug groups · `ddi/drug_groups/runtime.py`, `models/drug-groups-v1/model.joblib` | Structure → label-specific score, frozen cutoff, held-out identity check and assay/source support | Live diagnostic and selective laboratory-property inference. Requires domain [0.30, 0.85) and refuses development connectivity keys. ChEMBL retrieved assay evidence may share its training corpus family. | Compare prospective external assay performance against Tanimoto transfer. |
| DG-001–004 and evidence gate · `ddi/drug_groups/gate.py`, `config/drug_group_*.json` | Retrieved or qualifying group premises → eligible, uncertain, excluded, partial or withheld hypothesis | Live v1.1. v1 stays available for provenance. Predicted SERT stays visible and excluded from candidate generation. MAO-A and COX-1 have no released predictive cutoff. Curated citations, route, formulation and exposure are checked. | Independently test selected pair-level mechanisms and retain uncertainty where exposure is unknown. |
| Direct P2 · `ddi/direct_ddi/runtime.py`, `ddi/evalh/`, frozen XGBoost, split, domain and validation threshold | Two molecular patterns → association score for recorded Moderate/Major labels, setting, fold and abstention | Live experimental. Independent exposure discrimination is weak. The result stays alongside evidence and rules without overriding them. | Require a gain over degree and analogy and sufficient independent cohort coverage before promotion. |
| Original S0 P2 viewer · `ui/p2panel.py`, paired saved boosters and split artifacts | Two frozen-universe drug keys → two grouping scores and original development-fold status | Live on request through the existing viewer panel. Explicitly historical, with its own abstentions and cutoffs. | Maintain as a reproducibility reference. |
| Human PK reference v1 · `ddi/direct_ddi/clinical.py` and `clinical_web.py` in direct research worktree | Exact resolved pair → measured source AUC/regimen, intervals, stance and overlap flags | Operational retrieval for audited entries through the original hash-checked adapter. Matched records are study-specific. | Expand source-independent regimens and control coverage. |
| Curated CYP3A substrate overlay · `ddi/substrate_ml/coverage.py`, three regulatory dossier entries | Exact pair identities → original baseline and research ladder with referenced evidence | Operational read-only replay. Added sources are reported separately and attribute laboratory substrate evidence without estimating clinical sensitivity. | Expand independently checked substrate provenance and hold out regulatory source families. |
| CYP3A turnover predictor · `ddi/substrate_ml/experiment.py` and saved `reports/cyp3a_substrate_v1/model.joblib` | Standardised structure in frozen experiment → measured-model turnover diagnostics | Evaluation only. Saved artifact exists, but the experiment lacks a released inference entry point and failed its release gate. The overlay does not use it. | Retire this model as a candidate premise and address independent-assay definition shift before revisiting. |
| Expanded PK v2 · `ddi/direct_ddi/pk_expanded.py`, OSP v1.9 and regulatory intervals | Audited regimens and identity/source checks → frozen effect labels, direction and overlap audit | Evaluation only. No general serving estimator. 470 accepted regimens, 168 unordered pairs, 25 exact-pair holdout rows and 14 classifiable rows. R2/P1 recovered 0/11 directions, P2 outside domain on 10/14. | Add independent trials, support in multiple victims and distinct evidence sources. |
| Directional PK probe · `ddi/direct_ddi/pk_directional_probe.py` | Ordered, role/route-filtered nearest analogues → comparative transfer errors | Historical feasibility. On 14 classifiable v2 rows, fixed ratio 1 got 3 directions, plain role-aligned Morgan 5, route-matched 4. Mean absolute log-ratio error 0.966, 1.285, 1.485 respectively. | Retain as a comparator and retire as a serving proposal without stronger evidence. |
| Exposure-aware feasibility · `ddi/direct_ddi/exposure_feasibility.py` | Study evidence + potency/induction/PK features → independent availability/leakage assessment | Evaluation only. 530 audited rows, 14 nominal holdout, zero fully independent exposure-ready evaluation rows, three eligible development rows after blocking. No model fitted. FRDB adds exploratory source leads. | Obtain independently sourced regimen-matched unbound exposure and human victim pathway fractions. |
| Original P1 `p1-v1` · `ddi/models` and `reports/p1_cyp3a.*` | Sparse FDA property labels and Morgan descriptors → regularized binary property-model experiments | Historical. Small sparse substrate/inhibitor panels, restricted molecule overlap and wide intervals. The live P1 is the separately validated ChEMBL artifact. | Retain as provenance for method selection. |
| ATC ceiling, graph and chemical controls · `scripts/atc_ceiling.py`, `ddi/evalh/baselines.py`, reports and splits | True ATC codes, graph degree or nearest analogues → recorded-label validation controls | Historical evaluation. ATC L2 Butina S2 controlled covered AUROC .656, class degree .635, paired delta CI crosses zero. Constant/degree, chemical analogy, analogue degree, size and set-bit controls diagnose shortcut learning. No eligible ATC rule in the workbench. | Maintain as model controls; keep ATC R-900 closed. |
| Pharmacodynamic survey, rule reach, coadministration and CiPA · `ddi/data/pd_classes.py`, `scripts/pd_flag_survey.py`, `coadministration_scan.py`, group audit | RxClass MoA/EPC mappings and candidate references → coverage, collision and overlap audits | Research-only except the existing curated intended-effect annotations. PD survey examined 2,099 identities and showed 21 unrecorded of 496 cross-flag pairs. Draft PD rules stayed draft. CiPA had overlap or unresolved provenance throughout its candidate external panel. | Verify directional and nondirectional semantics with pharmacologists before activating new rules. |
| Data build/evaluation harness · `ddi/data/build.py`, `ddi/cli.py`, `ddi/evalh/splits.py`, `negatives.py`, `results/` | Frozen databases, label definitions, grouped folds → controlled evaluation, calibration and bootstrap artifacts | Reproduction tools only. DDI labels are positive–unlabelled. Two alternate chemical cluster definitions and S0/S1/S2 settings quantify different generalisation conditions. | Add preregistered independent outcome testing and retain immutable input hashes. |
| Source interfaces · validated viewer, unified dashboard, deployment profile, group dashboards | Inference and research readouts → local or deployment presentation | Earlier worktrees remain separate. The local app uses the full database, runs documented retrieval and direct P2, and leaves the Render artifacts alone. | Maintain the local workbench as the capstone demonstration. |
| Subsystem catalogue · `webapp/subsystems.py`, `/api/subsystems`, Architecture & subsystems view | — → every subsystem's status, scope, measured figures and limits | Live, local profile only. Descriptive fields summarise this audit; every displayed number is resolved at request time from the frozen evaluation artifacts, and a test asserts each equals the evaluation bundle. Absent from the public deployment profile. | Keep it the single place a reader learns which routes are silent and why. |
| Mechanism exploration · `webapp/exploration.py`, `/api/explore` | One pair → the mechanistic route re-run with the documented-record suppression lifted, beside the unchanged record | Live, optional, on request, local profile only. Calls the unmodified `Predictor.rule_inputs` with `"not_documented"`; every eligibility check, the applicability domain, the frozen threshold, TAU_RULE and the half-match discard still apply. Baseline parity verified on 7/7 requests. Output is labelled a hypothesis and never alters a record, severity or tier. For the motivating pair it correctly abstains. | Retrieve the missing perpetrator premises (OATP1B1, CYP3A inhibition) rather than widen any model's domain. |

Sources for the comparison table are the [dataset card](dataset_card.md), [D4 audit](d4_audit.json), [original measured results](RESULTS.md), [R2 reach](r2_reach.md), [P1 validation audit](P1_VALIDATION_AUDIT.md), [group classifier report](DRUG_GROUP_CLASSIFIER_RESEARCH.md), [filtered proof of concept](DRUG_GROUP_FILTERED_POC.md), [direct-P2 review](DIRECT_DDI_P2_REVIEW.md), [human PK reference v1](../../direct-ddi-generalization/reports/POORLY_DOCUMENTED_DDI_RESEARCH.md), [PK reference v2](../../direct-ddi-generalization/reports/NEXT_DDI_PREDICTION_DIRECTION.md), [substrate study](../../direct-ddi-generalization/reports/CYP3A_SUBSTRATE_GENERALIZATION.md) and [exposure audit](../../direct-ddi-generalization/reports/EXPOSURE_AWARE_DDI_FEASIBILITY.md).

## Frozen quantitative results and interpretation

### P1 single-molecule inhibition

ChEMBL CHEMBL340, IC50 ≤ 10 µM. Scaffold test has 1,286 compounds including 534 positives. Random Forest AUROC 0.84492 [0.80409–0.88059], AP 0.81105 [0.74055–0.86758]. Descriptor baseline AUROC/AP 0.68855/0.59636. Applicability covered 1,146/1,286 with nearest training Tanimoto [0.30, 0.85). Threshold 0.6443414492336824 yielded 262 laboratory-positive emissions, 232 true positives and 30 false positives, precision 88.55%, recall 43.45% on the full scaffold test. RF on the BindingDB patent-source holdout was 0.65066 AUROC / 0.60713 AP on 599 compounds, versus 0.70573 / 0.59202 for descriptors. The 737 extra rule candidates measure screening reach, with 50 traced to alogliptin in the sensitivity audit. [Frozen P1 audit](P1_VALIDATION_AUDIT.md)

### Six property classes and the historical gate

The curated ChEMBL universe has 15,287 distinct structures. Missing, intermediate, conflicting and QC-failed measurements are masked. Shared splits group connected close analogues and scaffolds. Macro AP of validation-selected models is 0.803, Tanimoto nearest neighbour is 0.791, and descriptor logistic is 0.619. Macro AUROC is 0.856, 0.831 and 0.677 respectively. All figures below describe held-out laboratory labels.

| Class and family | Test +/− | AUROC | AP | Domain coverage | Selective precision / abstention |
| --- | ---: | ---: | ---: | ---: | --- |
| SERT, RF | 211/23 | .850 | .978 | 222/234 | .914 / .107, candidate route excluded in v1.1 |
| MAO-A, RF | 89/429 | .871 | .684 | 501/518 | Withheld / 1.000 |
| MAO-B, RBF SVM | 375/303 | .892 | .887 | 655/678 | .820 / .442 |
| COX-1, RBF SVM | 51/151 | .845 | .659 | 172/202 | Withheld / 1.000 |
| COX-2, Morgan logistic | 251/152 | .772 | .833 | 361/403 | .920 / .876 |
| hERG, RBF SVM | 120/552 | .908 | .777 | 568/672 | .885 / .909 |

The SERT test prevalence was 90.2%, and specificity at its frozen cutoff was 17.4%. hERG is a selective current-block assay with substantial abstention. Its emitted class does not establish clinical QT prolongation. The CiPA review found exact connectivity overlap for 10 compounds, assay-source overlap unresolved for 8, shared scaffold for 7 and unresolved identity for 4. This panel did not establish independent validation. The 331 original hypotheses partition into 281 predicted SERT exclusions, 21 context exclusions, 6 independent assay contradictions and 23 retained hypotheses. These are mutually exclusive counts from the candidate audit. Gate-event totals can overlap. The four implemented group rules are SERT + MAO-A (DG-001), hERG + hERG (DG-002), COX-1 + anticoagulant (DG-003) and SERT + anticoagulant (DG-004). These are class-level mechanism hypotheses. [Group evaluation](DRUG_GROUP_CLASSIFIER_RESEARCH.md) · [Gate audit](DRUG_GROUP_FILTERED_POC.md)

### Direct pair association and human PK

S0 means two training-fold identities in new pairs, S1 has one, S2 has neither. The controlled S0 P2 AUROC/AP are 0.74772/0.23521 on 48,743 Butina pairs and 0.77338/0.25519 on 51,232 fingerprint-identical pairs. The corresponding B1 degree AUROCs are 0.79546 and 0.80718. Full-stratum AUROCs are higher and are reported separately by the UI. S1 controlled P2 AUROC is 0.67408 Butina and 0.73523 fingerprint-identical; S2 is 0.62502 and 0.68064. PK-DDIP's independent S0 had 83 scorable classifiable pairs, 8 effects, P2 AUROC/AP 0.49417/0.23461; S1 had 34/5 and 0.44828/0.18050. S2 had one effect in eight and is statistically unstable. The frozen reference v1's 11 primary cases include six effects, three controls and two indeterminate. Retrieved rules flagged five effects, P1 added zero and frozen P2 flagged zero; retrieved rule precision interval was 48–100%, recall interval 36–100%. Exposure magnitude and regimen safety remain unestablished. [P2 benchmarks and controls](DIRECT_DDI_P2_REVIEW.md) · [Reference v1](../../direct-ddi-generalization/reports/POORLY_DOCUMENTED_DDI_RESEARCH.md)

### CYP3A substrate and exposure experiments

The Octant internal scaffold test had 135 compounds and the NCATS strict source/scaffold transfer test had 730, with shared applicability coverage 115/135 and 239/730 respectively. External AUROC/AP were .747/.788 for descriptors, .626/.689 for Morgan RF and .633/.678 for Morgan XGBoost. Release failed both scaffold and strict source criteria. The curated substrate replay adds three FDA-sourced victim roles without a turnover prediction, and its coverage study logs 183,443 eligible pairs. The PK feasibility report found zero verified regimen-matched unbound exposure rows or human victim pathway fractions. [CYP3A substrate study](../../direct-ddi-generalization/reports/CYP3A_SUBSTRATE_GENERALIZATION.md) · [Exposure feature audit](../../direct-ddi-generalization/reports/EXPOSURE_AWARE_DDI_FEASIBILITY.md)

## Supported strengths and priority work

- **Maintain** D1/D2 read-only retrieval, curated premises, and deterministic R2/X1 provenance. Preserve distinctions between source silence, actual abstention and a contradicted premise.
- **Expand first** independently verified victim substrate and transporter roles. Record regimen, source group and publication chronology before constructing test sets.
- **Expand next** a prespecified, source-independent exposure and outcome cohort with adequate controls, uncertainty intervals and clustered validation. Judge every prediction route against degree, nearest-neighbour, descriptor and zero-change controls on comparable folds.
- **Maintain selectively** the validated ChEMBL P1 and hERG laboratory outputs and compare them to stronger baselines on external assay panels. Keep SERT, MAO-A and COX-1 candidate restrictions in force.
- **Retain as research** P2 and the alternate S0 viewer, the curated overlay and the expansion audits. Retire the ATC and turnover predictors as live pair-premise proposals under current evidence.

A molecular model learns whether one compound meets a specified assay endpoint. A clinical DDI needs two drugs, their roles and exposure under a regimen, and an observed outcome in an appropriate population. A high property AUROC, a large rule-coverage count and discrimination of recorded DDInter labels each measure different events. None substitutes for clinical pair accuracy or establishes the direction or size of an individual's effect.

## What was implemented versus what was scientifically validated

The distinction this project most needs to keep visible:

- **Implemented and validated.** Deterministic retrieval (D1–D4), the rule engine and tiering, and the P1 and drug-group property models against their own held-out laboratory endpoints, each with a frozen threshold, an applicability domain and a stated baseline. The D4 representation regenerates bit-for-bit. These claims are supported by the committed artifacts.
- **Implemented, measured, and found wanting.** Direct P2 runs live and is honest about failing its own controls: it did not beat graph degree on the degree-matched stratum and sat near chance on the independent exposure panel. The CYP3A substrate predictor was built, failed its release gate against a descriptor baseline, and was never given an inference entry point. Both are kept visible because a negative result that is hidden stops being a result.
- **Implemented and deliberately withheld.** The SERT classifier scores well on a 90.2%-positive panel and has 17.4% specificity, so its predicted premises are excluded from candidate generation. Retrieved SERT evidence is unaffected.
- **Implemented, not validated at the level people will assume.** The four DG rules, the 23 retained hypotheses, and every R2 mechanism are class- or mechanism-level hypotheses with citations. No independently verified exact-pair outcome exists for any of them, positive or negative.
- **Not implemented, and the audit explains why.** Exposure magnitude and severity prediction. The feasibility study found zero verified regimen-matched unbound exposure rows, so no model was fitted. That is a data finding, not a modelling shortcut.

Nowhere in this system is there a measured pair-level clinical accuracy figure, and no number in the interface should be read as one.
