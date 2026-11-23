# Capstone review · Morgan fingerprints and CYP3A4 inhibition

23 November 2026 · Review on 24 November 2026

**Research prototype — not for clinical use.** This experiment predicts an in vitro property defined by a ChEMBL activity cutoff. R-007 can use that property as one premise of an experimental pharmacokinetic hypothesis. Understanding the direction of that rule still requires a separately retrieved substrate claim. Clinical exposure, formulation, dosage, severity and patient-specific risk were outside this evaluation.

## What runs today

- `ddi/property_ml/` curates ChEMBL observations, applies Morgan fingerprints, trains and calibrates three model families, and loads the selected artifact for read-only inference.
- `ddi/cli.py` and `ddi/report/sections.py` expose an opt-in P1 path into the existing D3 → R2 → X1 → X2 code. R2 still matches complete premises and X1 still assigns tiers.
- The companion `Morgan-ui` worktree renders the same returned CLI records. The experimental launcher explicitly uses `Morgan/data/ddi.sqlite`, the Stockley-expanded snapshot. The original `Morgan-ui/data/ddi.sqlite` remains the separate measured baseline. Neither database is rewritten by the experimental launch.
- The saved P2 experiments, evaluation harness, frozen splits, and earlier model artifacts remain available with their original results.

## ChEMBL data and label policy

| Input observation | Count or value |
|---|---:|
| Actual export | `data/raw/chembl/cyp3a4_activities_raw.csv` |
| Activity rows | 12,359 |
| Distinct ChEMBL molecule IDs | 9,944 |
| Distinct assay IDs | 2,804 |
| Target | CHEMBL340, human CYP3A4, single protein |
| Standard type and units | IC50 in nM on every row |
| Raw assay categories | ADME (A) 10,889 / binding (B) 1,470 |
| Missing structure rows / molecule IDs | 2 / 0 |
| Missing standard values | 35 |
| Accepted assay rows / assay IDs | 8,118 / 1,981 |
| Eligible standardized structures | 6,909 |
| Labeled positive / negative structures | 2,471 / 4,056 |
| Ambiguous structures | 382, with 195 conflicting definite labels and 187 bounds-only |
| ChEMBL molecule IDs entirely excluded at the row-curation stage | 3,035 |

The exact columns and raw value distributions are in [curation.json](../models/p1-chembl-cyp3a4-v1/curation.json). The curation uses the molecule ID and SMILES, standardized activity and relation, target and organism, assay ID, description, assay type, BAO format, species, variant fields, validity and duplicate fields, and document, source and action metadata. The ignored audit CSV preserves source IDs and the decision for every raw row. Both structure-missing rows on the export belong to CHEMBL6067487. Its official ChEMBL API record also supplies no single structure, so the two rows were excluded. [Official molecule record](https://www.ebi.ac.uk/chembl/api/data/molecule/CHEMBL6067487.json)

**Assay filter.** Require the assigned human single-protein target and explicit CYP3A4 inhibition wording. Admit compatible single-protein, microsome, and generic assay formats with human assay metadata or an explicit human description when the organism is missing. Exclude nonhuman matrices, named variants, non-inhibitory action metadata, incompatible or ambiguous assay descriptions, explicit time-dependent and shift readouts, potential duplicate rows and validity-flagged observations. Both assay types supply experimental observations. Description filtering is reproducible and heuristic. The export lacks the assay confidence-score column and protocol details vary across sources. The raw export included 2,335 rows excluded for unverified assay species and 1,022 for an insufficiently explicit endpoint. Full exclusion counts are in the curation artifact. [ChEMBL assay and activity documentation](https://chembl.gitbook.io/chembl-interface-documentation/frequently-asked-questions/chembl-data-questions)

**Labels.** The positive class is IC50 ≤ 10 µM. A measured value above 10 µM is a definite negative for this endpoint. A bound supplies a class only when its entire interval lies on that side. For example, `>10 µM` supports a negative label and `≥10 µM` straddles the chosen definition. Structural identity uses the full stereo-preserving standardization InChIKey. Exclude the whole structure if definite labels conflict or all bounds are inconclusive. Ambiguous bounds do not add votes when definite records agree. This laboratory cutoff follows published CYP inhibition modeling precedent and is separate from clinical inhibitor guidance. [Primary threshold precedent](https://pubs.rsc.org/en/content/articlehtml/2018/ra/c8ra06311g)

Eligible observations contain 4,203 exact values with median 5,000 nM and interquartile range 1,200–14,600 nM. The 3,755 strict greater-than rows have median reported **bound** 20,000 nM. There are also 131 strict less-than, 5 less-than-or-equal, and 24 greater-than-or-equal observations. The machine-readable report retains relation-wise quantiles, so censored values remain bounds in the distribution.

## Design and test results

D4 uses the existing salt-parent and stereo-preserving canonical-tautomer **feature** path, separate from full structural identity. Features are 1,024-bit chiral Morgan ECFP4, radius 2, `std-v2/rdkit-2026.09.2+feat-v2`. The control is class-balanced logistic regression on ten D4 descriptors. The RF uses class-balanced bootstrap samples and tests two leaf sizes. XGBoost uses a class-weight ratio and tests two depths. Calibration is sigmoid on a separate fold. Hyperparameters, model family and thresholds are selected on validation. The chemical domain requires nearest training fingerprint Tanimoto ≥ 0.30. At serving time connectivity observed in the curated export and fingerprints with similarity ≥ 0.85 are separately excluded as familiar structures.

The compound split groups full-connectivity families and all fingerprint neighbors with Tanimoto ≥ 0.85 by connected components. The scaffold split adds connected Bemis–Murcko scaffold groups. For the source check, test compounds are exclusively from BindingDB Patent Bioactivity Data, and their near-duplicate groups are excluded from the other folds. The three estimators are independently refit for this check. Maximum train-to-other-fold similarity was 0.84906 for the scaffold split and 0.84932 across all settings. This experiment uses its own splits.

Each cell below gives positive / negative structures.

| Setting | Train | Calibration | Validation | Test |
|---|---:|---:|---:|---:|
| Compound-disjoint | 1,453 / 2,421 | 224 / 402 | 254 / 417 | 540 / 816 |
| Scaffold-disjoint | 1,505 / 2,410 | 216 / 479 | 216 / 415 | 534 / 752 |
| Patent-source holdout | 1,734 / 2,976 | 218 / 389 | 240 / 362 | 273 / 326 |

### Test comparison

AUROC and AUPRC below are for the full held-out property sets. Domain coverage applies to all three models within each setting. A classifier receives an emission threshold only if validation provides at least 15 in-domain positive calls with observed precision ≥ 0.80. A comparator without such a threshold receives a validation-F1 diagnostic cutoff for its confusion metrics.

| Test set | Test prevalence | Model | AUROC | AUPRC | Brier | Domain coverage |
|---|---:|---|---:|---:|---:|---:|
| Compound | 0.398 | Descriptors | 0.670 | 0.576 | 0.220 | 91.1% |
| Compound | 0.398 | Random Forest | 0.849 | 0.797 | 0.150 | 91.1% |
| Compound | 0.398 | XGBoost | 0.834 | 0.785 | 0.159 | 91.1% |
| Scaffold | 0.415 | Descriptors | 0.689 | 0.596 | 0.229 | 89.1% |
| Scaffold | 0.415 | **Random Forest** | **0.845** | **0.811** | **0.158** | **89.1%** |
| Scaffold | 0.415 | XGBoost | 0.820 | 0.782 | 0.170 | 89.1% |
| Patent-source | 0.456 | Descriptors | 0.706 | 0.592 | 0.225 | 45.4% |
| Patent-source | 0.456 | Random Forest | 0.651 | 0.607 | 0.245 | 45.4% |
| Patent-source | 0.456 | XGBoost | 0.665 | 0.644 | 0.238 | 45.4% |

The selected RF met the prespecified scaffold gate with **262 emitted calls**, 232 true positives and 30 false positives. Its in-domain precision was **0.885** with group-bootstrap 95% CI **0.816–0.934**. In-domain recall was **0.466**, specificity **0.954**, F1 **0.611**, and in-domain AUPRC **0.827** versus prevalence **0.435**. The paired in-domain AUPRC gain over descriptors had a 95% CI of **0.129–0.296**. The fixed deployment threshold is **0.6443414492**, selected on validation. The 1,286 scaffold test molecules included 140 outside the domain. Only 262 passed both filters, leaving **79.6%** without an emitted positive property. The full test ECE was **0.050**.

The patent-source check is weaker. The 95% paired AUPRC-difference intervals against descriptors include zero for both fingerprint models, even though XGBoost has the higher point estimate there. Only 272 of 599 test molecules were in domain. This supports within-corpus chemical generalization and shows sensitivity to source and assay distribution shift. It does not establish generalization to new assays in clinical settings.

[Full metrics, confusion matrices and CIs](../models/p1-chembl-cyp3a4-v1/evaluation.json) · [Model comparison CSV](../models/p1-chembl-cyp3a4-v1/model_comparison.csv) · [AUPRC plot](../models/p1-chembl-cyp3a4-v1/comparison.png) · [Reliability curves](../models/p1-chembl-cyp3a4-v1/reliability.png) · [Model and dependency metadata](../models/p1-chembl-cyp3a4-v1/metadata.json)

## How P1 contributes to R2

D2 lookup runs first. P1 is considered only on pairs without a documented or ingredient-level record in the snapshot. A retrieved CYP3A inhibitor claim takes priority, including retrieved claims awaiting expert review. For an inhibitor premise that is genuinely missing, P1 requires the other endpoint's selected CYP3A substrate to be retrieved from FDA and free of the review flag. A model assessment can then supply an ungraded predicted CYP3A premise if the feature domain, validation threshold and release gate all pass. It carries the calibrated laboratory-property probability, ChEMBL target, model version and date. R2 binds the shared CYP value and X1 emits Tier 3. If a condition fails the experimental premise is withheld. The same CLI JSON gives the UI the actual R2 inputs.

### Coverage on the Stockley-expanded snapshot

The database SHA-256 is `200e6327d327b5a9760332630b0a9a12dc06cc955388d81dc2ea3f6f014f6e24`. Among 2,099 verified individual drugs, 48 have a retrieved CYP3A inhibitor property and 60 have an independently retrieved FDA CYP3A substrate premise supported under the existing ranking. Of 2,051 drugs missing the inhibitor property, 1,389 were eligible for a similarity check and 508 received an in-domain score. **19** produced a usable premise. The other 2,032 comprise 489 below threshold, 878 outside the domain, 566 without suitable structures, 96 from connectivity already in the curated export, and 3 near-duplicates of training fingerprints.

The comparison below considers unique pairs with at least one eligible **missing-role direction** and no pair record in this snapshot. It includes both risk and intended-effect mechanistic findings. A new result counts only if the retrieved-only engine was silent on the pair.

| DDInter coverage | Candidate pairs | Retrieved rules | Retrieved rules + P1 | Newly supported |
|---|---:|---:|---:|---:|
| Both drugs indexed | 82,188 | 405 | 1,076 | **671** |
| Incomplete source coverage | 14,433 | 421 | 487 | 66 |
| Total | 96,621 | 826 | 1,563 | **737** |

As a secondary cross-check, holding back the DDInter record in an offline analysis lets R2 ask what would have been suggested for documented pairs. Of 312 previously silent cases with a new experimental P1 mechanism, 212 (67.9%) had a DDInter metabolism action label. The rate was 9,643 of 25,164 (38.3%) across the eligible documented reference set. These action labels are descriptive, can share sources with the rules and cannot certify the hypothesized mechanisms. The 737 newly supported pairs still lack prospective or expert-adjudicated DDI validation. [Coverage artifact](../models/p1-chembl-cyp3a4-v1/coverage.json)

## Run the capstone demo

Run from **`C:\Users\amand\Desktop\CollegeStuff\Capstone\Morgan`** in PowerShell. The companion UI source stays in `Morgan-ui`.

```powershell
python -B -m ddi.property_ml web --db data/ddi.sqlite --ui-dir ../Morgan-ui
```

Open [http://127.0.0.1:8001](http://127.0.0.1:8001). Use the examples in **CYP3A4 property-model review**. Open the held-out metrics to show the experiment and leave the P2 panel collapsed until you want to compare it. `make ui` from `Morgan-ui` still serves the original retrieved-property viewer on port 8000.

| Case | Verified output on this snapshot |
|---|---|
| Warfarin + fluconazole | Tier 1 DDInter2 lookup, with a separate Tier 2 CYP2C9 mechanism. |
| Darunavir + posaconazole | Tier 2 R-007 from two retrieved FDA CYP3A premises. DDInter2 indexes both drugs and yielded no pair record. |
| Econazole + triazolam | Retrieved-only rules are silent. P1 supplies the econazole laboratory CYP3A4 inhibitor premise at probability **0.9609**, nearest training Tanimoto **0.7143**. R-007 binds FDA's triazolam substrate premise from `FDA:dd_index:T2-1` and emits Tier 3. The cited rule is Stockley's 9th ed., ch. 1, pp. 5, 7. |
| Erlotinib + ivabradine | P1 is in domain and below the reporting threshold at **0.1510**. The CLI and UI show abstention from a mechanistic claim. |
| Six-drug regimen | Click **Check the six-drug demo** to see all **15** unordered pairs. Each cell opens its own evidence ladder. |

For a direct comparison in the terminal, run these from Morgan. The experimental commands default to offline resolution. The selected demo names and model inputs are already in the local store or cache.

```powershell
python -B -m ddi.property_ml predict econazole
python -B -m ddi.property_ml check --retrieved-only econazole triazolam
python -B -m ddi.property_ml check --json econazole triazolam
python -B -m ddi.property_ml demo
```

The CLI accepts any number of input names and enumerates one pair per unique resolved combination. The browser keeps the existing list range of three to eight. The [manifest](../models/p1-chembl-cyp3a4-v1/demo_cases.json) records snapshot identity, verified citations and pair outputs, and the six-drug list.

## Existing direct fingerprint model

These are saved run-1, seed-0, full-stratum, `label_major` observations with baselines evaluated on the same scorable pairs. Each cell reports AUROC / AUPRC. B1 is training degree, and B2 is nearest-analogue transfer.

| Setting / grouping | Prevalence | P2 | B1 | B2 | P2 domain abstention |
|---|---:|---:|---:|---:|---:|
| S0 / Butina | 0.157 | 0.810 / 0.500 | 0.846 / 0.572 | 0.565 / 0.244 | 0.0% |
| S0 / exact fingerprints | 0.149 | 0.826 / 0.505 | 0.847 / 0.557 | 0.714 / 0.430 | 0.0% |
| S1 / Butina | 0.130 | 0.711 / 0.317 | 0.755 / 0.277 | 0.786 / 0.498 | 34.4% |
| S1 / exact fingerprints | 0.159 | 0.780 / 0.467 | 0.773 / 0.351 | 0.811 / 0.582 | 27.0% |
| S2 / Butina | 0.107 | 0.608 / 0.177 | 0.500 / 0.107 | 0.687 / 0.296 | 57.3% |
| S2 / exact fingerprints | 0.171 | 0.705 / 0.394 | 0.500 / 0.171 | 0.710 / 0.401 | 46.9% |

P2 clears analogue transfer on S0 in these rows, where degree is the stronger control. The full three-seed paired comparisons found no S0 or S1 cell where P2 reliably beats B1, and the controlled strata were below B1. On S2 the degree control collapses by design as both drugs are unseen. The measured P2 ranking signal remains an experimental comparison. The optional panel uses the saved model and validation thresholds. A model-only Tier 4 badge is possible where existing X1 model-only criteria pass and the ladder has no documented or mechanistic tier. P1 and P2 scores stay separate. [Frozen results](../results/p2_results_v1.csv) · [Paired comparisons](../results/p2_paired_v1.csv) · [Research findings](RESULTS.md#23-p2--pairwise-structure-model-killed-by-degree-p2-pd-ci)

## Reproduce and verify

The saved model is [model.joblib](../models/p1-chembl-cyp3a4-v1/model.joblib). SHA-256 `3e59e1ae600a63deb199ef83d5bf2647ba36034f1085113ee1141600f7b4b31d`. Historical P2 artifacts and split files are unchanged. The fresh retrain reproduced the labeled molecule and fold files, every test prediction CSV, all nine model/test comparison cells, and the Tier 3 example probability. Each tiered example was checked against real CLI JSON as well as text with the phrase guard enabled.

The complete Morgan suite finished with **1,018 passed and 2 existing skips**. The skips cover missing apixaban substrate evidence and the inactive bleeding-rule path. The 13 existing companion UI tests passed, and the 17 focused P1 tests passed on the final integration. Offline Chromium verified the Tier 3 citation and provenance, abstention, saved P2 panel, test-metrics table and 15-pair grid. The database hashes before and after the tests matched.

The working environment was Python 3.12.10, RDKit 2026.09.2, NumPy 1.26.4, SciPy 1.15.2, scikit-learn 1.6.1, XGBoost 3.4.1, joblib 1.4.2, matplotlib 3.10.3 and Flask 3.1.0. No packages were installed during implementation. To reproduce in a matching Python 3.12 environment, install the base package and test extra with `python -m pip install -e '.[test]'`, then install the pinned experimental dependencies.

```powershell
python -m pip install rdkit==2026.9.2 numpy==1.26.4 scipy==1.15.2 scikit-learn==1.6.1 xgboost==3.4.1 joblib==1.4.2 matplotlib==3.10.3 Flask==3.1.0 threadpoolctl==3.5.0
python -B -m ddi.property_ml train --csv data/raw/chembl/cyp3a4_activities_raw.csv --out models/p1-chembl-cyp3a4-replay
python -B -m ddi.property_ml study --model models/p1-chembl-cyp3a4-replay/model.joblib --db data/ddi.sqlite
python -B -m ddi.property_ml demo --model models/p1-chembl-cyp3a4-replay/model.joblib --db data/ddi.sqlite
python -B -m pytest -q
```

For a given output name, private row-level replicate audits, labeled molecules, folds and held-out predictions are placed under `data/raw/chembl/<output-name>/`. The training command refuses to replace a populated output directory. The study command recomputes the coverage and demo manifest for the explicitly selected snapshot and artifact.

CYP2D6, CYP2C9, CYP2C19, CYP1A2, substrates, transporters, and pharmacodynamic properties require their own endpoint definitions, comparable assays, splits, calibration and independent evidence. The trained endpoint here is CYP3A4 inhibition. Stronger direct pair models still need to beat degree, class popularity and chemical analogue controls. Higher-order regimen mechanisms require different evidence and evaluation from this pairwise screen.
