# LITERATURE REVIEW AND NOVELTY ASSESSMENT — Morgan-DDI

**Date:** 2026-12-05
**Companion to:** `BASELINE_AUDIT.md`
**Scope:** independent literature review conducted for the Phase 1 baseline audit. Every paper listed here was located through live search during this audit. Where I could retrieve and read the source, that is stated. Where I could not, the claim is marked as unverified and is not used to support a conclusion.

---

## 0. Headline findings of this review

1. **The project's central claim was independently preprinted six weeks before this audit.** Wable & Chimbalkar (23 October 2026) make essentially the same claim with the same instrument class. Different authors; not the team's own work. §2.1.
2. **The project's split taxonomy is prior, peer-reviewed art.** DDI-Ben (*Bioinformatics*, 2025) defines S1/S2 and uses a cluster-based drug-disjoint split. §2.2.
3. **But the peer-reviewed benchmark literature does not control for degree.** DDI-Ben benchmarks ten methods and includes no degree, popularity or node-degree baseline. The gap Morgan-DDI addresses is genuinely open in the *reviewed* literature — it has been filled first by an *unreviewed* preprint. §2.2, §4.
4. **The foil is real but was never run.** DeepDDI's 92.4% is the archetype of the performance level at issue, and no published architecture was ever evaluated inside Morgan-DDI's harness. §2.3, §4 (dimension 6).
5. **Two of Morgan-DDI's findings appear genuinely novel** against everything located here: the structural degeneracy of the degree baseline on drug-disjoint splits, and the arithmetic unsatisfiability of degree-matched negative sampling in dense graphs. §5.

---

## 1. The project's research question

As stated in `CLAUDE.md`:

> **Research claim:** how much of reported structure-based DDI performance survives degree-matched negatives and drug-disjoint evaluation — and does predicting *mechanistic* properties extend rule-based reasoning to drugs no database documents?
>
> Publishable either way. If the mechanistic route helps, that is a measured gain under controls prior work omits. If structure-based prediction collapses under honest splits, that is a replication finding and the more interesting one.

**Assessment of the question itself.** This is a clear, falsifiable, two-part research question, and the "publishable either way" framing is methodologically healthy. It is better posed than most capstone research questions.

Three problems with it as it now stands:

- **Part 1 is a claim about *reported* performance.** Testing it requires evaluating reported methods. The project evaluates one in-house XGBoost model. The question as written cannot be answered by the experiments performed. (This is Finding E-1 in the main audit, and all three simulated reviewers converged on it.)
- **Part 1 has been independently answered.** §2.1.
- **Part 2's premise has been undercut by the project's own measurement.** The mechanistic route reaches 11.7% of pairs with 0.386 enzyme recall; DrugBank route *lookup* reaches 58.3% with 0.818 recall at equal precision (`results/supplement_eval.json`). "Does prediction extend rule-based reasoning to undocumented drugs" presupposes that rule-based reasoning has reach worth extending.

**A sharper question the project's own evidence better supports** — and which is not, as far as this review found, answered anywhere in the literature located here:

> If DDI benchmark negatives are *unrecorded* pairs drawn from a database assembled from the literature, how much of reported DDI prediction performance is documentation propensity rather than interaction propensity — and does the standard evaluation protocol have any way to tell?

Supporting evidence the project already holds: a no-chemistry degree baseline at AUROC 0.795 beating a structure model at 0.748; that baseline being structurally 0.500 under drug-disjoint splits; degree matching failing arithmetically above the 80th percentile; and 96% of mechanistically obvious pharmacodynamic pairs already documented. See §5 and the main audit's Scenario C.

---

## 2. The three decisive papers

### 2.1 Wable & Chimbalkar 2026 — the concurrent preprint

| Field | Value |
|---|---|
| **Title** | Structure-Based Drug–Drug Interaction Prediction from Morgan Fingerprints: A Degree-Controlled and Cold-Start Evaluation of a Random Forest Baseline |
| **Authors** | Shrinivas Wable, Sayali Chimbalkar |
| **Year / date** | Posted **23 October 2026**, version 1 |
| **Venue** | Research Square — **preprint, explicitly not peer reviewed** ("This is a preprint; it has not been peer reviewed by a journal") |
| **DOI** | `10.21203/rs.3.rs-11400981/v1` |
| **Licence** | CC BY 4.0 |
| **Link** | https://www.researchsquare.com/article/rs-11400981/v1 |
| **Engagement at audit time** | 57 views, 0 comments |
| **Retrieval status** | **Verified.** Title, authors, date, preprint status and full abstract read directly from the publisher page. Full text not read. |

**Objective (from the abstract, verbatim).** *"Drug–drug interaction (DDI) checkers can only look up combinations that have already been recorded, so they say nothing about pairs that were never studied together, such as those involving newly approved drugs. We ask how much of the apparent performance of a structure-only DDI model survives a careful evaluation."*

**Methodology.** Morgan (ECFP) fingerprints plus ten physicochemical descriptors from PubChem SMILES; order-invariant pair features; Random Forest. 1,688 of 1,701 drugs resolved from a DrugBank-derived list. Two balanced benchmarks of 17,522 pairs whose negatives exclude every recorded pair — one with random negatives, one with degree-matched negatives. Calibration, selective prediction, a ten-pair case panel, and a Streamlit prototype with an explicit "uncertain" output.

**Dataset.** DrugBank-derived drug list; PubChem SMILES.

**Results (verbatim from the abstract).**
- *"We first show that a common negative-sampling protocol, which screens random negatives only against the sampled positives, labels 20.9 ± 0.8% of its 'non-interacting' pairs with recorded interactions."*
- *"On the random-negative benchmark a control that uses only drug identity, with no chemistry, reaches ROC-AUC 0.758, comparable to Random Forests on fingerprints (0.753–0.768)."*
- *"On the degree-matched benchmark the control falls to or below chance, the original concatenated-fingerprint model drops to AUC 0.572, and the order-invariant feature set with descriptors reaches AUC 0.678 (accuracy 62.1%) on random pairs and 0.615 (accuracy 57.6%) when both drugs are unseen in training."*
- *"Calibration, selective prediction and a ten-pair case panel show that the model misses many recorded interactions (for example Sildenafil + Nitroglycerin) and is best used with an explicit 'uncertain' output."*

**Stated limitations.** From the abstract: *"This work is a research prototype and is not intended for clinical use."* Further limitations not assessed (full text not read).

**Relationship to Morgan-DDI.** **This is the same research question, asked the same way, answered compatibly, and posted first.** Same instrument class (Morgan/ECFP + descriptors), same two controls in spirit (a no-chemistry control and a both-drugs-unseen cold-start setting), same conclusion direction, and even the same framing move in the opening sentence (lookup tables say nothing about unstudied pairs).

It is not a total scoop. The differences are substantive and they favour Morgan-DDI:

| Dimension | Wable & Chimbalkar | Morgan-DDI | Stronger |
|---|---|---|---|
| Test set | **Balanced**, 17,522 pairs (1:1) | **Exhaustive**, no sampling; natural prevalence 0.110–0.186; 6.5k–240k pairs per cell | **Morgan-DDI, decisively.** A balanced test set is precisely the error `ddi/evalh/negatives.py` was written to avoid: *"A 1:1 test set would sit at 50% prevalence and its AUPRC would look far better than the real ~13% base rate, comparable to nothing."* |
| No-chemistry control | drug identity only | **B1 training-degree**, plus B2 nearest-analogue transfer, SETBIT molecular-size, CLSDEG class-popularity | **Morgan-DDI** |
| Degree handling | degree-matched **in the test set** (so the signal is removed from evaluation) | degree-matched in **training only**; test negatives exhaustive, so the real degree signal remains and B1 is a live competitor | **Morgan-DDI** — and this produces a *different, sharper* finding |
| Headline relation established | structure model *weakens* under degree matching (0.753→0.572) | degree baseline **beats** structure model at natural prevalence (0.795 vs 0.748, interval excluding zero, 3 seeds) | **Morgan-DDI** — "loses to a no-chemistry baseline" is a stronger statement than "degrades" |
| Uncertainty quantification | not evident from abstract | drug-level clustered bootstrap with multiplicity weights; paired difference intervals; effective sample size on every row; 3 seeds | **Morgan-DDI** |
| Pre-registration | none evident | written before P2 trained; 3 dated amendments; one self-declared exploratory | **Morgan-DDI** |
| Negative-pool correctness | corrects it, and *quantifies the field's error at 20.9%* | correct by construction from the start | tie on correctness; **Wable & Chimbalkar on the diagnostic contribution** |
| Split granularity | random pairs; both-drugs-unseen | S0/S1/S2 × two groupings (Butina 0.5, fingerprint-identity), group-disjoint with machine-checked leakage audits and fingerprints | **Morgan-DDI** |
| S2 baseline degeneracy | not addressed | identified, proved, quantified | **Morgan-DDI only** |
| Degree-matching supply limit | not addressed | identified and quantified per decile | **Morgan-DDI only** |
| Model | Random Forest | XGBoost | equivalent; **both weak relative to the literature indicted** |
| Mechanistic rules, tiering, provenance | none | yes | Morgan-DDI only |
| Peer review | preprint | unpublished | tie |

**Consequence.** Morgan-DDI's headline can no longer be presented as a new finding. It must be presented as **independent concurrent confirmation under a materially stronger evaluation design**, citing this preprint. That is a legitimate and publishable posture — concurrent replication with a better protocol has real value, and the exhaustive-prevalence design answers a question the balanced design cannot — but it is a demotion from the framing in `CLAUDE.md`, and the team must make the change before a reviewer makes it for them. See `BASELINE_AUDIT.md` task P0-2.

**Note on the title coincidence.** Both works centre "Morgan fingerprints" and "degree-controlled / cold-start evaluation", and this project's repository is named `Morgan-DDI`. "Morgan fingerprint" is the standard RDKit name for ECFP, so convergent naming is unsurprising; I found no evidence of any relationship between the two efforts, and the author lists are disjoint.

---

### 2.2 DDI-Ben 2025 — the relevant peer-reviewed benchmark

| Field | Value |
|---|---|
| **Title** | Benchmarking drug–drug interaction prediction methods: a perspective of distribution changes |
| **Benchmark name** | DDI-Ben |
| **Authors** | Zhenqian Shen, Mingyang Zhou, Yongqi Zhang, Quanming Yao |
| **Venue** | ***Bioinformatics*** 41(11), article btaf569 — **peer reviewed** |
| **Dates** | Received 31 July 2025; accepted 6 October 2025; published online 14 October 2025 |
| **DOI** | `10.1093/bioinformatics/btaf569` |
| **Code** | https://github.com/LARS-research/DDI-Bench |
| **Retrieval status** | **Verified.** Full HTML article read (sections 1–7 and reference list); bibliographic metadata confirmed from the publisher PDF. Supplementary material not read. |

**Objective (abstract, verbatim).** *"we propose DDI-Ben, a benchmark for emerging DDI prediction under distribution changes."* Motivation: existing evaluations use an *"unrealistic i.i.d. split due to the absence of drug approval data."*

**Methodology.** Two task settings:
- **S1** — one drug unseen: training uses DDIs where both drugs are known; test pairs have one known and one new drug.
- **S2** — both drugs unseen: test pairs have two new drugs.
- Verbatim: *"In both S1 and S2 tasks, training set includes all DDI triplets (u,r,v), where u and v are both in known drug set Dk."*
- **No S0 setting is defined.** The terms transductive / semi-inductive / inductive do not appear.
- Distribution change is simulated by a **cluster-based split** (Algorithm 1): drugs linked when similarity exceeds threshold γ₀, connected components become clusters, clusters randomly assigned to known or new drug sets. The i.i.d. comparison *"randomly split[s] drugs"*.
- Table 1 compares eight split strategies: random, drug frequency, drug usage, scaffold, LoHi, SPECTRA, DataSAIL, and the paper's cluster-based split.

**Datasets.** DrugBank (multiclass, 86 interaction types, citing DrugBank 5.0 / Wishart et al. 2018) and TWOSIDES (multilabel; 209 DDI types retained, frequency 3,000–6,000). **DDInter is not used.**

**Methods benchmarked (ten).** MLP, MSTE, Decagon, SSI-DDI, MRCGNN, EmerGNN, SAGAN, TIGER, TextDDI, DDI-GPT.

**Results.**
- Abstract: *"most existing approaches suffer substantial performance degradation under distribution changes."*
- §5: *"LLM-based methods are the most robust type of method against this negative impact."*
- §5.1: GNN and graph-transformer methods beat feature-based and embedding-based methods in the *standard* setting because they *"better leverage structural information from DDI graphs."*
- §5.3: *"EmerGNN and TIGER have a significant performance drop on all of DDI types"* under distribution change.
- §5.4: for EmerGNN, TIGER and DDI-GPT, performance *"drops significantly"* as distribution change grows.

**Limitations.** No limitations section. Remark 1 calls the cluster-based measure *"a reasonable surrogate"* and notes *"Additional factors that may lead to distributional changes … could also be simulated and explored in future studies."* §3.1 explains the surrogate is needed because existing DDI datasets lack approval times.

**Two critical observations, verified by a verbatim search of the article body:**

1. **DDI-Ben performs no negative sampling.** Both datasets are framed as multiclass or multilabel interaction-*type* prediction, not binary interact/not-interact classification. The words *"negative"*, *"random negative"*, *"uniform"*, *"degree-matched"* and *"degree-controlled"* **do not appear** in sections 1–7. The closest sentence concerns drugs, not pairs: *"we randomly split drugs into known drug set Dk and new drug set Dn."*
2. **DDI-Ben includes no degree, popularity or node-degree baseline.** Drug-frequency and drug-usage appear only as *split strategies* in §3.4, never as controls. None of the ten benchmarked methods is a popularity heuristic.

**Relationship to Morgan-DDI.** This cuts both ways, sharply.

*Against novelty:*
- The **S1/S2 cold-start taxonomy is prior art**, peer-reviewed, and widely used. Morgan-DDI's S0/S1/S2 naming is not new. (Morgan-DDI's S0 — pairs held out, all drugs seen — corresponds to the conventional i.i.d. setting DDI-Ben uses as its comparison point.)
- The **cluster-based drug-disjoint split is prior art** and structurally the same device as Morgan-DDI's Butina grouping.
- The conclusion that **structure-based methods degrade under realistic splits is prior, peer-reviewed art**, demonstrated across ten methods including the GNNs Morgan-DDI does not run.

*For novelty:*
- Because DDI-Ben treats the problem as type prediction, **the negative-construction question it raises is entirely outside its scope.** The 20.9%-contaminated-negatives problem (Wable & Chimbalkar) and the degree-matching question are untouched.
- **No degree baseline anywhere.** The single most important control in Morgan-DDI's design is absent from the field's most relevant peer-reviewed benchmark.
- DDI-Ben explicitly flags the missing-approval-date problem as a limitation. Morgan-DDI could *supply* the temporal split DDI-Ben says it cannot build — a concrete, citable contribution (task P1-4).

**Net:** the gap Morgan-DDI targets is genuinely open in the *peer-reviewed* literature. It has been filled first by an *unreviewed* preprint. That is a meaningfully better position than being scooped by a journal paper, and it is the strongest argument for continuing.

**Practical note:** DDI-Ben's public code is the fastest route to closing Finding E-1. A method already packaged for benchmarking (EmerGNN, SSI-DDI, MRCGNN) run inside Morgan-DDI's harness against B1 would convert the project's central claim from unsupported to supported.

---

### 2.3 DeepDDI 2018 — the foil that was never run

| Field | Value |
|---|---|
| **Title** | Deep learning improves prediction of drug–drug and drug–food interactions |
| **Authors** | Jae Yong Ryu, Hyun Uk Kim, Sang Yup Lee |
| **Year / venue** | 2018, ***PNAS*** (Proceedings of the National Academy of Sciences) — peer reviewed |
| **PMID** | 29666228 |
| **Link** | https://pubmed.ncbi.nlm.nih.gov/29666228/ · https://pmc.ncbi.nlm.nih.gov/articles/PMC5939113 |
| **Retrieval status** | Bibliographic details and headline results verified via search of PubMed/PMC records. Full text not read; the evaluation-split details are therefore **unverified** and flagged below. |

**Objective.** Predict DDI type (and drug–food interaction) from molecular structure alone.

**Methodology.** A **structural similarity profile (SSP)** is computed for each drug from its SMILES — the vector of Tanimoto similarities to all drugs in the reference set — reduced by PCA, then fed to a feed-forward deep neural network. Later work by Lee, Park & Ahn (BMC Bioinformatics, 2019, `10.1186/s12859-019-3013-0`) adds target-gene (TSP) and Gene Ontology (GSP) profiles and reports that these raise accuracy over SSP alone, with an autoencoder outperforming PCA for dimensionality reduction.

**Dataset.** DrugBank gold-standard set: **192,284 DDIs over 191,878 drug pairs**, 86 DDI types. Also applied to 3,288,157 drug–food constituent pairs (2,159 approved drugs × 1,523 food constituents).

**Results.** **Mean accuracy 92.4%** across 86 DDI types.

**Limitations relevant here (my assessment, flagged as interpretation).** The 92.4% figure is a multiclass accuracy over *known* interaction types — i.e. conditioned on an interaction existing — not a detection AUROC against negatives. **I could not verify DeepDDI's evaluation split from the records retrieved**, and I therefore do not assert that it lacks a drug-disjoint split or a degree control. What I can say is that no source located in this review reports a degree or popularity baseline for DeepDDI, and DDI-Ben's finding that structure-based methods degrade substantially under cluster-based drug-disjoint splits applies to the method family DeepDDI belongs to.

**Relationship to Morgan-DDI.** DeepDDI is the archetype of the performance level Morgan-DDI argues is inflated by evaluation choices, and it is the natural comparator. **Morgan-DDI never ran DeepDDI, never computed SSP features, and never ran any published architecture.** This is Finding E-1 in the main audit — the gap all three simulated reviewers identified as decisive.

A specific and tractable consequence: **SSP is cheap.** It is a Tanimoto similarity profile against the reference drug set — computable from the fingerprints Morgan-DDI already has in `Representation`, with no new dependency and no GPU. Running SSP+PCA+MLP inside the existing harness against B1 under the existing pre-registered decision rule is likely a 3–5 day task and would address the single most damaging criticism of the project. This is the highest-leverage experiment available.

---

## 3. Supporting literature

Located during this review. Retrieval status is stated for each; where I did not read the source, nothing in this audit's conclusions rests on it.

### 3.1 Primary data source

**DDInter 2.0** — Verified. *Nucleic Acids Research* **53**(D1), D1356–D1362, 2024. DOI `10.1093/nar/gkae726`. https://academic.oup.com/nar/article/53/D1/D1356/7740584 · https://ddinter2.scbdd.com

A pharmacist-curated, professional-facing DDI resource from Central South University. Each entry carries mechanism description, risk level, management strategy and ATC codes. Beyond drug–drug pairs it adds 857 drug–food interactions, 8,359 drug–disease interactions and 6,033 therapeutic duplications. The site reports 302,516 DDI associations over 2,290 approved drugs. Licence: CC BY-NC-SA 4.0 (non-commercial) — correctly observed in the project's `.gitignore` and README.

**One fact here is material to the audit.** The authors *"collected literature from PubMed for March 2021 through May 2023"* and *"extracted interaction data using NLP from the document library."* **DDInter's labels are NLP-extracted from the published literature.** Morgan-DDI's entire label set therefore inherits the literature's attention bias — which is the precise confound at issue in Finding E-4. A drug pair is labelled positive because somebody studied it and wrote it up, and an NLP pipeline found the write-up. This strengthens the documentation-propensity reading of B1's dominance considerably, and it is a citable, verified fact rather than a speculation.

### 3.2 Degree and popularity bias in interaction prediction

| Source | Status | Relevance |
|---|---|---|
| **Biases of network drug–target interaction data** (http://www.cs.ru.nl/~elenam/paper-bias.pdf) | **Unverified** — located by search, not read | Reported to describe a baseline ranking pairs by count of adjacent known interactions, to find that adding this bias significantly improved leave-one-out CV performance, and that 5/10-fold CV reduces but does not eliminate it. Closest located prior art for the *general* degree-bias phenomenon, in drug–**target** rather than drug–drug data. If accurate, this is important prior art for the phenomenon and should be read and cited before any draft. |
| **Negative examples in protein–protein and drug–target interaction prediction: a critical review of training strategies and evaluation practices** (researchsquare rs-11331994/v1) | **Unverified** preprint, not read | Reported to argue that negative-selection rules amplify degree-related shortcuts and make test sets misleading when the same rule defines the test set. Directly on point; read before drafting. |
| **ColdDDI: Evaluating Knowledge Utilization in Cold-Start Drug-Drug Interaction Prediction** (arXiv 2610.05590; repo `0217ljh/ColdDDI-NeurIPS2026` claims NeurIPS 2026) | **Unverified** — located by search, not read | Reported to use 1,900 drugs and 565,731 positive DDI pairs from DrugBank 5.1.13 with **drug-wise disjoint S0 / S1 / S2 splits (transductive / semi-inductive / fully inductive)** — i.e. **the same three-setting taxonomy Morgan-DDI uses, including S0.** Also reported to compare uniform, hard-negative and structure-matched sampling, finding hard-negative training lowered AUC by ~0.10 for four baselines while structure-matched stayed within ±0.06. **If this is accurate, it is the closest prior art to Morgan-DDI's evaluation design and a potential second, stronger scoop. It must be retrieved and read before any submission.** I flag it as the highest-priority outstanding literature task. |
| **GitHub `taniyasouza1/Medicine_interaction`** | **Unverified**, non-peer-reviewed repository README | Reported to claim a chemistry-free degree-only model reaches AUROC 0.894 under uniform negative sampling versus 0.720 for a structure-using model, and that no tested negative sampler removes the effect. A near-identical claim to Morgan-DDI's in an unreviewed repo. Not citable as evidence; relevant only as a signal that this observation is circulating independently in several places. |
| **A simplified similarity-based approach for drug-drug interaction prediction** (PLOS ONE, `10.1371/journal.pone.0293629`) | **Unverified**, not read | Simple-baseline-competitiveness evidence in DDI. Worth reading: a simple similarity baseline performing well is adjacent to Morgan-DDI's B2 nearest-analogue result. |
| **Hierarchical clustering split for low-bias evaluation of drug-target interaction prediction** (BIBM 2021) | **Unverified**, not read | Prior art for cluster-based low-bias splits — i.e. for Morgan-DDI's Butina grouping, in the drug–target setting. |

**Assessment of this cluster.** The *general* phenomenon — that degree/popularity leaks into biomedical interaction benchmarks and that negative-selection rules amplify it — is clearly established across drug–target, protein–protein and drug–drug settings, in at least one peer-reviewed venue and several preprints. **Morgan-DDI should not claim to have discovered that degree bias exists.** Its defensible claims are the two *specific structural results* in §5, which I did not find in any source located here.

### 3.3 Cold-start DDI prediction

| Source | Status | Relevance |
|---|---|---|
| **Predict multi-type drug–drug interactions in cold start scenario** (BMC Bioinformatics 2022, `10.1186/s12859-022-04610-4`) | **Unverified**, not read | Reported to define S1 as new-drug × existing-drug and S2 as new × new — the convention Morgan-DDI follows. Establishes the taxonomy as standard and prior. |
| **Cold-Start Problems in Data-Driven Prediction of Drug–Drug Interaction Effects** (PMC8147651) | **Unverified**, not read | Foundational cold-start framing for DDI. |
| **Emerging Drug Interaction Prediction Enabled by Flow-based Graph Neural Network with Biomedical Network** (EmerGNN, arXiv 2311.09261) | **Unverified**, not read | One of DDI-Ben's ten methods and a strong candidate comparator for task P0-3. |
| **Graph-Based Machine Learning for Predicting Drug–Drug Interactions: A Systematic Review** (MDPI *Pharmaceuticals* 19(8):1225, 2026) | **Unverified**, not read | Reported to argue for drug-disjoint/cold-start splits and class-wise reporting, and to note that degree- or similarity-based sampling details are *"often under-specified"* in the literature. If accurate, that last point is a citable systematic-review statement supporting Morgan-DDI's motivation — valuable, and worth retrieving for exactly that sentence. |

**Important label-convention warning.** Search surfaced a report that SSI-DDI's inductive settings use the **reverse** labelling — its "S1" being both-drugs-new (AUPRC 0.7283) and its "S2" one-drug-new (0.8080). Morgan-DDI uses S1 = one unseen, S2 = both unseen, consistent with DDI-Ben and the BMC 2022 convention. **Any paper must state its definitions explicitly and check each cited work's convention before comparing numbers.** This is a real and easy way to publish a wrong comparison.

### 3.4 Rule-based CYP prediction and mechanistic reasoning (the Path B/C literature)

| Source | Status | Relevance to Morgan-DDI's rule engine |
|---|---|---|
| **CypRules: a rule-based P450 inhibition prediction server** — *Bioinformatics* 31(11):1869, 2015; PMID 25617412. https://academic.oup.com/bioinformatics/article/31/11/1869/2365231 | **Verified** bibliographically | Rule-based inhibition prediction for CYP1A2, 2C9, 2C19, 2D6, 3A4 using C5.0-derived rules, with rulesets exposing the structural features tied to inhibition. **Directly prior art for structure→CYP-inhibition prediction with interpretable rules** — i.e. for Morgan-DDI's P1 + R1/R2 combination. Peer-reviewed, 2015. Morgan-DDI's P1 is not novel against this. |
| **Rule-Based Prediction Models of Cytochrome P450 Inhibition** — PMID 26108525 | **Verified** bibliographically | Same family. |
| **CYPlebrity: Machine learning models for the prediction of inhibitors of cytochrome P450 enzymes** (2021) | **Unverified**, not read | ML CYP-inhibition prediction. Establishes CYP inhibition QSAR as a mature field with established baselines. **Morgan-DDI's ChEMBL P1 (AUROC 0.849) should be compared against published CYP-inhibition models, not only against its own descriptor control.** Currently it is not — a real gap. |
| **Novel (Q)SAR models for prediction of reversible and time-dependent inhibition of cytochrome P450 enzymes** (PMC11860084) | **Unverified**, not read | As above; also relevant to the reversible/time-dependent distinction Morgan-DDI's single `cyp_inhibitor` field cannot express (see Finding T-6). |
| **A Rule-Based Inference Framework to Explore and Explain the Biological Related Mechanisms of Potential Drug-Drug Interactions** — Noor, *Computational and Mathematical Methods in Medicine*, 2022; `10.1155/2022/9093262` | **Unverified**, not read | Reported to use backward-chaining over a biomedical knowledge graph to identify and *explain* candidate DDI mechanisms, e.g. flagging CYP3A4 and ABCB1 for irinotecan + levofloxacin. **This is the closest located prior art to Morgan-DDI's R2 engine** — mechanistic explanation of undocumented pairs by rule-based inference over curated knowledge. Must be read and cited; Morgan-DDI's mechanistic contribution must be positioned against it explicitly. |
| **MARD: Mirror-Augmented Reasoning Distillation for Mechanism-Level Drug-Drug Interaction Prediction** (arXiv 2606.12578) | **Unverified** preprint, not read | Reported to include a *"lightweight rule-based mechanistic verifier"* with deterministic quality-control gates including evidence grounding and PK-flag consistency, exceeding the strongest greedy candidate by +1.32 pp macro-F1. Conceptually adjacent to both R2 and the `ddiplus` grounding filter. Recent and directly relevant. |
| **Application of mechanism-based CYP inhibition for predicting drug–drug interactions** — *Expert Opinion on Drug Metabolism & Toxicology* 5(6) | **Unverified**, not read | Pharmacology background: mechanism-based DDI prediction depends on in vitro parameters, and prediction uncertainty is dominated by variability in those parameter estimates. **Relevant to Finding T-6** — it is the domain literature's own warning about exactly the IC50-to-clinical-prediction leap Morgan-DDI's ChEMBL label makes. |
| **Pharmacogenomic Knowledge Graph Augmentation for GNN-Based DDI Prediction** (arXiv 2606.07698) | **Unverified**, not read | Contemporary KG-augmented GNN work; candidate comparator. |

**Assessment.** Structure→CYP-inhibition prediction with interpretable rules has been peer-reviewed since at least 2015 (CypRules), and rule-based mechanistic explanation of candidate DDIs since at least 2022 (Noor). **Neither Morgan-DDI's P1 nor its R2 is novel as a technique.** What the literature search did *not* find is a comparable **evidence-tier taxonomy** — a scheme in which provenance is embedded per claim, a single module is the sole assigner of tiers, and predicted premises are structurally prevented from being promoted to retrieved status. Prior work offers rule-level traceability and grounding checks; it does not offer this. That is modest, genuine design novelty, and it is engineering rather than science.

---

## 4. Direct novelty comparison matrix

| # | Research dimension | Existing literature | Morgan-DDI's implementation | Actual difference | Contribution significance |
|---|---|---|---|---|---|
| 1 | **Problem formulation** — route pairs by evidence availability; never equate absence of record with absence of risk | DDI work is overwhelmingly framed as pair classification or type prediction. Wable & Chimbalkar open with the same lookup-table motivation. | Four-path routing on two independent axes (pair documented? drug characterised?), with four permitted negative phrasings enforced by a CI grep | The two-axis separation and the enforced phrasing are not in the located literature | **Engineering / conceptual contribution.** Clarifying and operationally real, but organisational rather than scientific |
| 2 | **Methodology — evaluation** | DDI-Ben: cluster-based drug-disjoint splits, no negatives, no degree control. Wable & Chimbalkar: balanced benchmarks with degree-matched negatives | Exhaustive natural-prevalence test negatives; every recorded pair excluded regardless of grade; degree matching in training only; four controls (B1, B2, SETBIT, CLSDEG) | **Strictly stronger than both.** Exhaustive non-sampled evaluation at natural prevalence is, as far as this review found, not matched by any located work | **Meaningful methodological extension** |
| 3 | **Methodology — uncertainty** | Pair-resampled bootstraps or no intervals are the norm | Drug-level clustered bootstrap with `mult[a]·mult[b]` weighting; paired difference intervals; effective sample size on every row; build-failing self-check | Correct dyadic estimator where the field commonly uses an invalid one | **Meaningful methodological extension** (standard statistics, correctly applied to a setting that usually misapplies it) |
| 4 | **Methodology — pre-registration** | Not standard practice in this field | Written before P2 trained; 3 dated amendments; one self-declared exploratory; honest null declared live | Not found in any located DDI paper | **Meaningful methodological extension**; mainly a credibility asset |
| 5 | **Architecture** | Feature-based MLPs, GNNs, graph transformers, KG embeddings, LLM-based methods (DDI-Ben's ten) | XGBoost over ECFP4 + descriptors | **Behind the field.** This is 2015-era modelling | **Not a contribution.** Deliberately so — it is an instrument, not a proposal — but see dimension 6 |
| 6 | **Algorithms** | DeepDDI (SSP+PCA+DNN), SSI-DDI, EmerGNN, MRCGNN, TIGER, etc. | **None reimplemented** | The project's claim concerns these methods and evaluates none of them | **Not a contribution, and the decisive gap (E-1).** SSP is computable from existing fingerprints — the cheapest available fix |
| 7 | **Data representation** | ECFP/Morgan fingerprints are the field standard; SSP; molecular graphs; KG embeddings | ECFP4 bits + counts, FCFP4, descriptors; chirality-aware; `inchikey_skeleton` used for split grouping only, never identity | Standard representations, carefully versioned. The skeleton-for-grouping-only discipline (so stereoisomers cannot straddle a split while esomeprazole ≠ omeprazole) is a nice detail | **Not a contribution** (the discipline is good engineering) |
| 8 | **Experimental design — degree baseline degeneracy** | **Not found in any located source.** DDI-Ben has no degree baseline at all | B1 is exactly 0.500 with CI [0.500, 0.500] in all six S2 rows, proved structurally and verified in `baselines_ci_v1.csv` | Novel | **Genuinely novel (narrow).** The strongest single item in the project |
| 9 | **Experimental design — degree-matching supply limit** | **Not found in any located source** | Unrecorded within-decile pair supply falls short of demand from decile 4 up (415 vs 41,687 at decile 9); residual leakage measured per decile (0.49 at d1–6 → 0.78 at d9) | Novel | **Genuinely novel (narrow).** A constructive impossibility result with a diagnostic |
| 10 | **Dataset contribution** | DDI-Ben notes DDI datasets lack approval dates and calls its cluster split *"a reasonable surrogate"* | Frozen fingerprinted `splits/v1` over DDInter 2.0 with machine-checked leakage audits. **No temporal split** | A high-quality frozen split artifact, not released as a public benchmark; the temporal split DDI-Ben wants is not built | **Potential contribution, unrealised.** Building the temporal split would be a citable answer to DDI-Ben's stated limitation |
| 11 | **Empirical findings — structure vs degree** | Wable & Chimbalkar: structure degrades under degree matching (0.572). DDI-Ben: structure degrades under distribution change | Degree baseline **beats** structure at natural prevalence (0.795 vs 0.748; interval excludes zero; all 18 S0 cells; 3 seeds) | Same direction, stronger relation, stronger design, **six weeks later** | **Incremental / concurrent replication.** Real value in the protocol; no longer novel as a finding |
| 12 | **Empirical findings — PD interactions are pre-documented** | Not found in the located literature | 475 of 496 cross-flag PD pairs (96%) already documented; 0 undocumented pairs through an actual SSRI; flag source shown dirty (FDA EPC "Anti-coagulant" contains citric acid, EDTA, protein C) | Novel, and under-exploited | **Genuinely novel (narrow).** Direct evidence that documentation tracks mechanistic obviousness — the key supporting evidence for the E-4 reframing |
| 13 | **Empirical findings — property prediction scale** | CypRules (2015), CYPlebrity (2021) and a mature CYP QSAR literature | FDA universe (227 drugs): null, beaten by molecular size in 8/8 strata. ChEMBL universe (~9,900): CYP3A4 AUROC 0.849, descriptor control beaten, survives scaffold split, **collapses to 0.651 under source-disjoint split with AP gain [−0.110, +0.091]** | The sparsity diagnosis and remedy are well executed; **never compared against published CYP models** | **New application of existing techniques.** The admission gate is the distinctive part, not the model |
| 14 | **Experimental design — admission gate** | Not found in the located literature | Five pre-specified criteria; 5 seeds; CYP3A4 passes 5/5, CYP2D6 passes 1/5 and is **not admitted**, reported with the seed where it would have passed | Novel as a packaged practice | **Meaningful methodological extension** |
| 15 | **Practical application** | DDInter 2.0 and commercial checkers are lookup tools; Wable & Chimbalkar ship a Streamlit prototype with an "uncertain" output | CLI, research viewer, provenance-complete report, tiering, phrase guard, licence hygiene; `ddiplus` RAG/LLM layer | Comparable in kind; Morgan-DDI's provenance and tiering are more thorough. But 3 of 19 rules fire and no firing is clinically validated | **Engineering contribution** |
| 16 | **Evidence tiering / provenance** | Rule-level traceability (Noor 2022) and grounding checks (MARD) exist; **no comparable tier taxonomy found** | `Provenance` embedded per claim; only X1 assigns tiers; `confidence` set iff `kind=="predicted"` (DB CHECK + validator); predicted premises cannot be promoted | Modest genuine design novelty | **Engineering contribution** |

### Summary classification

| Classification | Items |
|---|---|
| **Genuinely novel** | #8 (S2 degree degeneracy), #9 (degree-matching supply limit), #12 (PD pairs pre-documented) |
| **Meaningful methodological extension** | #2 (exhaustive natural-prevalence evaluation), #3 (dyadic uncertainty), #4 (pre-registration), #14 (admission gate) |
| **Incremental improvement / concurrent replication** | #11 (the headline) |
| **New application of existing techniques** | #13 (ChEMBL-scale CYP property prediction) |
| **Engineering contribution** | #1 (four-path routing), #15 (the system), #16 (tiering and provenance) |
| **Not a meaningful contribution** | #5 (architecture), #6 (no published algorithm run), #7 (representations), #10 (dataset, as unrealised) |

**On the combination argument.** The project does not claim that assembling retrieval + rules + property prediction + pairwise ML + tiering constitutes novelty, and it should continue not to. That argument fails: each component is prior art, and integration is engineering. **Items #8, #9, #12 and the #2/#3/#4 cluster are the contribution.** Everything else is scaffolding — unusually well-built scaffolding, but scaffolding.

---

## 5. Research opportunities

Not manufactured; each follows from evidence the project already holds, and each is checkable against the located literature as currently open.

### 5.1 The two findings that are publishable now

**Opportunity A — "Beats the degree baseline" is vacuous under drug-disjoint evaluation.**

Under S2 both endpoints are held-out drugs, each has training degree 0, so the degree baseline is 0 for every pair and its AUROC is exactly 0.500 with interval [0.500, 0.500]. Verified in all six S2 rows of `results/baselines_ci_v1.csv`. **Consequence: in the drug-disjoint setting the field is converging on, any score with AUROC above 0.5 "beats the degree baseline" — so the claim carries no information, and a group-level popularity control is required in its place.**

Morgan-DDI demonstrates the trap concretely with its ATC experiment: class-pair transfer appears to gain +0.059 to +0.222 over B1 on S2, and **none of it survives the CLSDEG class-popularity control** — every S2 interval at either ATC level spans zero. That is the finding and its demonstration in one package.

Why it matters scientifically: it is a correctness condition on an evaluation protocol in active use, it is provable rather than empirical, it is cheap to verify, and DDI-Ben — the relevant peer-reviewed benchmark — includes no degree or popularity baseline at all, so the field has not yet confronted it.

**Opportunity B — Degree-matched negative sampling is arithmetically unsatisfiable in dense interaction graphs.**

The supply of unrecorded within-decile pairs falls short of the endpoint slots demanded from decile 4 upward; at decile 9 there are 415 available against 41,687 demanded. Samplers compensate by widening the degree window, and the residual leakage is measurable by scoring training positives against their matched negatives with the degree baseline: 0.4905–0.5073 at deciles 1–6 (matching holds), 0.6149–0.6465 at decile 8, 0.7127–0.7828 at decile 9 (matching fails).

Why it matters: degree-matched sampling is the standard proposed remedy for degree bias — Wable & Chimbalkar's central device, and the direction several of the §3.2 sources point. **This result shows the remedy cannot be fully applied where it is most needed, and supplies a diagnostic that tells you where it broke.** That is a necessary caveat on an emerging best practice, and it makes Morgan-DDI's work complementary to the preprint that scooped its headline rather than redundant with it.

**Both require no new experiments.** Together they are a short, sharp methods note — the highest expected value per day of effort available to the project, and the one submission the most hostile simulated reviewer said they would accept.

### 5.2 The reframing that subsumes the scoop

**Opportunity C — DDI benchmarks measure documentation propensity.**

**Hypothesis.** When negatives are *unrecorded* pairs drawn from a database assembled from the literature, the target variable is substantially "has this pair been studied and written up?" rather than "does this pair interact?" — and the standard protocol cannot distinguish them.

**Evidence already in hand:**
- A no-chemistry baseline that counts recorded partners reaches AUROC 0.795 and beats a structure model (0.748) in all 18 S0 cells.
- ~18% of all possible pairs in the universe are documented; median training degree 251 of ~1,509 possible partners.
- **DDInter's labels are NLP-extracted from PubMed, March 2021 – May 2023** (verified, §3.1). The label set *is* a literature-attention artifact by construction.
- **96% of mechanistically obvious pharmacodynamic pairs are already documented** (475/496), and 0 undocumented cross-flag pairs run through an actual SSRI. Documentation follows obviousness.
- The `patent_source` collapse in P1 (0.849 → 0.651, AP gain spanning zero) shows the same pattern at the property level: performance that survives scaffold splitting does not survive *source* splitting.

**The experiment (task P0-4).** Fit a recordedness model — predict whether a pair is documented from drug-level covariates with no interaction information: approval date/age, label section count, PubMed mention count, prescription volume, number of ATC classes. Then quantify how much of B1's and P2's AUROC survives conditioning on predicted recordedness. Report every DDI metric before and after.

**Why this is the right move.** It is the question the project's evidence actually supports; it is open in the literature located here; it subsumes Wable & Chimbalkar's degree-matched benchmark as a data point inside a larger argument rather than competing with it; and Morgan-DDI is unusually well equipped to run it, because it already has the degree baselines, the group-popularity control, the per-decile matching diagnostic and the exhaustive evaluation. **The outcome is informative either way:** if recordedness explains most of B1's performance, the field's benchmarks are measuring the wrong thing and that is a significant result; if it does not, "hubs really do interact more" is vindicated with evidence instead of assertion, and the P2-vs-B1 comparison becomes a clean pharmacological claim.

### 5.3 Opportunities that close the decisive gaps

**Opportunity D — Run SSP inside the harness.** DeepDDI's structural similarity profile is a Tanimoto profile against the reference drug set, computable from `Representation` fingerprints with no new dependency and no GPU. Running SSP+PCA+MLP against B1 under the existing pre-registered decision rule converts the central claim from unsupported to supported. Estimated 3–5 days. **The highest-leverage experiment in the project.** Follow with one DDI-Ben method (`LARS-research/DDI-Bench` has the code) for a GNN-class comparator.

**Opportunity E — Build the temporal split DDI-Ben says cannot be built.** DDI-Ben explicitly states existing DDI datasets lack approval times and calls its cluster split *"a reasonable surrogate"*. RxNorm and FDA label data can supply approval dates. A frozen, leakage-audited temporal split over DDInter 2.0 would be a direct, citable response to a named limitation in a peer-reviewed benchmark, and it is the only setting that matches the project's actual motivation (newly approved drugs). This is the clearest available route to a *dataset* contribution.

**Opportunity F — Compare the ChEMBL P1 against published CYP models.** The ChEMBL P1 (CYP3A4 AUROC 0.849) is currently benchmarked only against its own descriptor control. CypRules (2015) and CYPlebrity (2021) are established comparators in a mature field. Without that comparison the P1 result cannot be positioned, and the `patent_source` collapse to 0.651 suggests the honest comparison may be unflattering — which is worth knowing before a reviewer discovers it.

### 5.4 What not to pursue

| Don't | Why |
|---|---|
| Claim discovery of degree bias in DDI benchmarks | Established across drug–target, protein–protein and drug–drug settings (§3.2); concurrently preprinted for DDI specifically |
| Claim novelty for the S0/S1/S2 taxonomy | Prior peer-reviewed art (DDI-Ben; BMC Bioinformatics 2022), and ColdDDI reportedly uses the identical three-setting naming |
| Claim novelty for structure→CYP rule-based prediction | CypRules, *Bioinformatics* 2015 |
| Claim novelty for rule-based mechanistic DDI explanation | Noor, 2022 (backward chaining over a biomedical KG) |
| Build a new in-house GNN before reimplementing a published one | Adds a second unpublished model and answers nothing about E-1 |
| Race a preprint for priority | The date is gone. Compete on protocol quality |
| Any further RAG/LLM work | Out of the project's own declared scope; the binding constraint is capacity, and none of it addresses E-1 or Opportunity C |

---

## 6. Outstanding literature tasks before any submission

Ranked. Items 1–3 are **blocking**: each could materially change the novelty assessment in this document.

| # | Task | Why blocking |
|---|---|---|
| 1 | **Retrieve and read ColdDDI** (arXiv 2610.05590; repo claims NeurIPS 2026) | Reported to use drug-wise disjoint **S0/S1/S2** splits — the identical taxonomy — on 1,900 drugs / 565,731 pairs, *and* to compare uniform vs hard-negative vs structure-matched sampling. If accurate, this is closer prior art than DDI-Ben and a potential second scoop. **Highest-priority unknown in this review.** |
| 2 | **Read the full text of Wable & Chimbalkar** (rs-11400981) | Only the abstract was retrieved. The full text determines exactly how much of §2.1's difference table survives, and whether they address S2 degeneracy or the supply limit after all |
| 3 | **Read DeepDDI's evaluation methodology** (PNAS 2018, full text) | The project's claim is about papers like this one. I could not verify whether DeepDDI uses a drug-disjoint split or any popularity control, and this audit therefore makes no assertion about it. A paper that indicts it must get this right |
| 4 | Read the drug–target bias paper (cs.ru.nl/~elenam/paper-bias.pdf) | Likely the earliest peer-reviewed statement of the adjacent-interaction-count baseline. Must be cited |
| 5 | Read Noor 2022 (`10.1155/2022/9093262`) | Closest prior art to R2; the mechanistic contribution must be positioned against it |
| 6 | Read the MDPI 2026 systematic review | Reported to state that degree/similarity sampling details are *"often under-specified"* — a citable systematic-review sentence supporting the motivation |
| 7 | Read CypRules and CYPlebrity | Required comparators for the ChEMBL P1 (Opportunity F) |
| 8 | Read the negative-examples critical review (rs-11331994) | Directly on the negative-selection confound |
| 9 | Check each cited work's S1/S2 convention individually | SSI-DDI reportedly reverses the labels (§3.3). An easy way to publish a wrong comparison |

---

## 7. Bottom line on novelty

**Morgan-DDI's engineering and evaluation discipline exceed those of the literature it set out to examine.** Its research novelty, assessed against the sources located here, is narrow and partly pre-empted.

- The headline claim — structure-based DDI performance does not survive degree control — is **no longer novel**. It was independently preprinted on 23 October 2026 with the same instrument class, and its direction was already peer-reviewed in DDI-Ben for a broader method set.
- The split taxonomy, the cluster-based drug-disjoint split, structure→CYP rule-based prediction, and rule-based mechanistic DDI explanation are **all prior art**.
- **Three findings appear genuinely novel** against everything located: the structural degeneracy of the degree baseline on drug-disjoint splits; the arithmetic unsatisfiability of degree-matched negative sampling in dense graphs, with a per-decile diagnostic; and the observation that 96% of mechanistically obvious pharmacodynamic interactions are already documented.
- **Four methodological practices are meaningful extensions**: exhaustive natural-prevalence evaluation with grade-independent recorded-pair exclusion, correct dyadic uncertainty quantification, an honoured pre-registration, and a pre-specified model admission gate.
- **The decisive gap is that no published architecture was ever run** (Finding E-1). The claim is about reported performance; the evidence is one in-house XGBoost. DeepDDI's SSP is computable from fingerprints the project already has — the cheapest fix available to it.

**The constructive conclusion.** The scoop is survivable, and the route through it is not to race but to reframe. The deepest question the project's own evidence supports — *how much of reported DDI performance is documentation propensity, given that negatives are unrecorded pairs in a database NLP-extracted from the literature?* — is open in all the literature located here, is supported by five independent pieces of evidence the project already holds, and **subsumes the preprint that scooped the headline rather than competing with it**. That is the question worth the harness.

---

## Sources

Verified (retrieved and read during this audit):
- [Wable & Chimbalkar 2026 — Structure-Based DDI Prediction from Morgan Fingerprints: A Degree-Controlled and Cold-Start Evaluation of a Random Forest Baseline (Research Square preprint, 23 Oct 2026)](https://www.researchsquare.com/article/rs-11400981/v1)
- [Shen, Zhou, Zhang & Yao 2025 — Benchmarking drug–drug interaction prediction methods: a perspective of distribution changes (DDI-Ben), *Bioinformatics* 41(11) btaf569](https://academic.oup.com/bioinformatics/article/doi/10.1093/bioinformatics/btaf569/8285831) · [code](https://github.com/LARS-research/DDI-Bench)
- [DDInter 2.0, *Nucleic Acids Research* 53(D1):D1356–D1362](https://academic.oup.com/nar/article/53/D1/D1356/7740584) · [site](https://ddinter2.scbdd.com/)
- [Ryu, Kim & Lee 2018 — Deep learning improves prediction of drug-drug and drug-food interactions, PNAS (PMID 29666228)](https://pubmed.ncbi.nlm.nih.gov/29666228/) · [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC5939113)
- [CypRules: a rule-based P450 inhibition prediction server, *Bioinformatics* 31(11):1869](https://academic.oup.com/bioinformatics/article/31/11/1869/2365231) · [PubMed](https://pubmed.ncbi.nlm.nih.gov/25617412/)
- [Rule-Based Prediction Models of Cytochrome P450 Inhibition (PMID 26108525)](https://pubmed.ncbi.nlm.nih.gov/26108525/)

Located by search, **not retrieved — treat as unverified** (§3; must be read before citation):
- [ColdDDI: Evaluating Knowledge Utilization in Cold-Start DDI Prediction](https://arxiv.org/pdf/2610.05590) · [repo](https://github.com/0217ljh/ColdDDI-NeurIPS2026) — **blocking task #1**
- [Biases of network drug–target interaction data](http://www.cs.ru.nl/~elenam/paper-bias.pdf)
- [Negative examples in protein–protein and drug–target interaction prediction: a critical review](https://www.researchsquare.com/article/rs-11331994/v1)
- [Predict multi-type drug–drug interactions in cold start scenario, BMC Bioinformatics 2022](https://link.springer.com/article/10.1186/s12859-022-04610-4)
- [Cold-Start Problems in Data-Driven Prediction of Drug–Drug Interaction Effects](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8147651/)
- [EmerGNN: Emerging Drug Interaction Prediction Enabled by Flow-based Graph Neural Network](https://arxiv.org/pdf/2311.09261)
- [Graph-Based Machine Learning for Predicting Drug–Drug Interactions: A Systematic Review, *Pharmaceuticals* 19(8):1225](https://www.mdpi.com/1424-8247/19/8/1225)
- [Noor 2022 — A Rule-Based Inference Framework to Explore and Explain Biological Mechanisms of Potential DDIs](https://onlinelibrary.wiley.com/doi/full/10.1155/2022/9093262)
- [MARD: Mirror-Augmented Reasoning Distillation for Mechanism-Level DDI Prediction](https://arxiv.org/pdf/2606.12578)
- [CYPlebrity: Machine learning models for the prediction of inhibitors of cytochrome P450 enzymes](https://www.researchgate.net/publication/354201840_CYPlebrity_Machine_learning_models_for_the_prediction_of_inhibitors_of_cytochrome_P450_enzymes)
- [Novel (Q)SAR models for reversible and time-dependent CYP inhibition](https://pmc.ncbi.nlm.nih.gov/articles/PMC11860084/)
- [Application of mechanism-based CYP inhibition for predicting DDIs, *Expert Opin. Drug Metab. Toxicol.* 5(6)](https://www.tandfonline.com/doi/abs/10.1517/17425250902926099)
- [Pharmacogenomic Knowledge Graph Augmentation for GNN-Based DDI Prediction](https://arxiv.org/pdf/2606.07698)
- [A simplified similarity-based approach for drug-drug interaction prediction, PLOS ONE](https://journals.plos.org/plosone/article?id=10.1371%2Fjournal.pone.0293629)
- [Hierarchical clustering split for low-bias evaluation of drug-target interaction prediction, BIBM 2021](https://eprints.whiterose.ac.uk/181814/1/LowBiasDTI_BIBM2021.pdf)
- [Lee, Park & Ahn 2019 — target gene and GO similarity profiles for DDI, BMC Bioinformatics](https://bmcbioinformatics.biomedcentral.com/track/pdf/10.1186/s12859-019-3013-0)

Non-peer-reviewed, **not citable as evidence**, noted only as a signal that the degree observation is circulating independently:
- [GitHub: taniyasouza1/Medicine_interaction](https://github.com/taniyasouza1/Medicine_interaction)
