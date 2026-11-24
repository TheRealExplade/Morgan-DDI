# Direct Morgan-fingerprint DDI review

**Verdict.** The direct two-drug inference path and multi-drug demo work. P2 shows useful partner ranking with both drugs known under the matched benchmark. The controlled S1 and external tests provide no convincing evidence of an advantage for new drugs over recording propensity and simple chemical analogy. The demo includes independently checked hits, misses, and abstentions.

## Baseline and protocol

The backend and companion viewer were preserved separately as `eab3e54` and `285c257`. The combined local tag `v1.1-p1-validated` points to `cf21fce`. The follow-up is on `research/direct-ddi-generalization`. The [reproducibility manifest](P1_BASELINE_REPRODUCIBILITY.json) records exact artifact hashes and package versions. The frozen P1/P2 outputs, SQLite snapshots, and splits were retained. The follow-up [protocol](DIRECT_DDI_PROTOCOL.md) fixes the scoring model and external eligibility before evaluating new results.

### What the original P2 measured

- **Label.** The positive class is a frozen DDInter Moderate/Major record. Recorded pairs outside that category are excluded. Training uses reproducible nominal 1:1 degree-matched sampling of unrecorded pairs, with some filtering for missing features. Validation and test enumerate every eligible pair in each frozen fold. Counts of unrecorded pairs describe unlabeled comparators. Classification metrics measure recovery of the recorded label under this sampling scheme.
- **Splits.** Both Butina and fingerprint-identical grouping protect against feature overlap according to their respective chemical grouping policies. S0 keeps both drugs in the training drug set and holds out group-pairs. S1 holds out one drug. S2 holds out both. S1 and S2 share the training model. The primary historical comparison is S1, `controlled`, which restricts both endpoints to frozen degree deciles 0–7.
- **Features and training.** The saved XGBoost models use both 1,024-bit Morgan radius-2 fingerprints and ten standardized descriptors per molecule. Sum, absolute difference, bitwise product, and symmetric descriptor sum/difference make the representation invariant to input order. Hyperparameters were selected on validation. Isotonic calibration and the F1 reporting cutoff use exhaustive validation labels, and calibration performance is measured on test. The original descriptor scaling uses unlabeled structures across the frozen universe. The new inference path reconstructs that same scaling for arbitrary resolved structures.
- **Controls.** B0 is the prevalence floor, B1 sums training-only endpoint degrees, and B2 transfers a training-positive edge through nearest analogues. On S0, B2 falls back to a second analogue when both drugs transfer to themselves. The planned B3 did not appear in the evaluated P2 harness. The follow-up includes a labeled analogue-degree control to test chemical correlates of popularity in S2. The older `CLSDEG` class-degree analysis used a different population and cannot be compared as if it were paired. Set-bit count is a size control.

The controlled seed-0 rows below use the same in-domain pairs for each model. Cells give AUROC / average precision, with a 95% drug-cluster interval on P2 AUROC. All seeds, AP intervals, and paired differences are available in the [frozen metrics](../results/p2_results_v1.csv), [paired results](../results/p2_paired_v1.csv), and [calibration records](../results/p2_calibration_v1.json).

| Test | In-domain pairs | AP floor | P2 AUROC [95% CI] / AP | B1 AUROC / AP | B2 AUROC / AP |
| --- | ---: | ---: | ---: | ---: | ---: |
| Butina S0 | 48,743 | .08274 | .74772 [.72431, .76982] / .23521 | .79546 / .29421 | .55867 / .14763 |
| FP-identical S0 | 51,232 | .07962 | .77338 [.75250, .79370] / .25519 | .80718 / .30476 | .70167 / .32533 |
| Butina S1 | 92,874 | .06285 | .67408 [.63324, .71517] / .14849 | .72324 / .12210 | .75179 / .31579 |
| FP-identical S1 | 102,290 | .08118 | .73523 [.70302, .76594] / .23760 | .74942 / .17413 | .77702 / .41141 |
| Butina S2 | 6,540 | .04801 | .62502 [.55207, .70031] / .08429 | .50000 / .04801 | .66125 / .15186 |
| FP-identical S2 | 7,614 | .08537 | .68064 [.62120, .73817] / .19712 | .50000 / .08537 | .66683 / .21566 |

**Why the original result fell short.** In S0, degree beat P2's AUROC in all 18 setting-by-stratum-by-seed rows, with clear paired separation in the full and controlled rows. In S1, P2 trailed B1 in all six controlled rows and B2 in all six, with five of the six B2 differences excluding zero. Other S1 strata had modest positive P2–B1 point estimates with intervals spanning zero. In S2 both test endpoints have training degree zero, so beating its constant B1 score is uninformative. Every controlled S2 B2 interval spans zero. The original P2 did beat set-bit in all run-2 comparisons. Together these observations show some structure signal beyond size and insufficient incremental evidence beyond stronger controls.

Degree matching breaks down near the hubs because there are too few unrecorded pairs at comparable endpoint degrees. The archived S1/S2 sampler audit reports **21.7% Butina** and **19.8% fingerprint-identical** outside the 20% tolerance for `label_all`. Exhaustive test negatives are unrecorded pairs, so training matching leaves documentation and degree signal in test even inside the controlled stratum. B1 can exploit that signal directly and its causal components are unresolved. In addition, only familiar chemistry reaches the S1/S2 in-domain metrics. S0 has similarity one by construction, which explains its zero abstentions. [Benchmark source and limitations](RESULTS.md) · [Original protocol](../results/preregistration.md)

One additional limitation affects interpretation of the frozen benchmark. The sampler matches using endpoint degrees from **every fold's recorded graph**, and the controlled-stratum deciles are also full-graph quantities. These are label-derived inputs to sampling and stratification. The classifier features exclude them and B1 is computed strictly from training edges. The original benchmark therefore separates fitted pair rows and chemical groups, with some test-graph information present in its design. The new diagnostics retain that design for comparability. The external analysis removes any exact reference pair in the local record graph or scored fit/validation rows. A future fully inductive benchmark should derive the sampler and stratum cutoffs from its training graph alone.

## Follow-up experiment

The deployed model remains the frozen seed-0 Butina P2. The follow-up trains a fixed 24-tree random forest on Morgan pair-sum and per-bit co-occurrence and a regularized additive fingerprint classifier. The latter can express an additive contribution from each molecule but has no fragment co-occurrence terms. For binary bits, sum also determines absolute difference and co-occurrence per bit. Giving a tree explicit encodings can affect its splits. It supplies no extra chemical information. The same sampled training rows and exhaustive validation rows are used for the diagnostic models, with isotonic calibration and a validation-selected F1 cutoff. Their test results never change the deployed model. S2 uses the S1 cutoff to keep one cold-drug operating policy.

The endpoint-conditioned check fixes the unseen drug for S1 and compares recorded positive pairs to unlabelled partners in the same log2 training-degree band. It uses the lower sorted endpoint for S0/S2. These are reused pair comparisons, with half credit for ties. The analogue-degree control uses observed training degree for known endpoints and a similarity-weighted mean of log training degrees over ten known analogues for an unseen endpoint. Rank performance on these controls is exploratory. The original protocol and metrics remain the primary historical record.

### Exact split sizes

Each entry is total / recorded positive. Subtract positives from total to recover the unlabelled count. Rows are restricted to inputs with representations before domain filtering. `benchmark.json` also records unscorable counts. S2 reuses S1's fit and calibration.

| Setting | Training | Validation / calibration | Test | In-domain test | Test label prevalence |
| --- | ---: | ---: | ---: | ---: | ---: |
| Butina S0 | 111,703 / 56,174 | 76,725 / 12,177 | 76,461 / 12,014 | 76,461 / 12,014 | 15.71% |
| Butina S1 | 160,298 / 80,582 | 230,011 / 32,963 | 219,073 / 28,839 | 143,769 / 18,692 | 13.16% |
| Butina S2 | S1 | S1 | 23,435 / 2,583 | 10,004 / 1,074 | 11.02% |
| FP-identical S0 | 106,324 / 53,241 | 78,230 / 11,692 | 78,264 / 11,689 | 78,264 / 11,689 | 14.94% |
| FP-identical S1 | 153,017 / 76,623 | 221,370 / 31,988 | 221,639 / 32,144 | 161,772 / 25,703 | 14.50% |
| FP-identical S2 | S1 | S1 | 23,484 / 3,334 | 12,473 / 2,130 | 14.20% |

### Performance with the new controls

Each cell is AUROC / AP on the same in-domain controlled pairs as the archived comparison. The archived P2 full and controlled row counts replayed exactly, and AUROC and AP agreed within 0.0000014. The [follow-up benchmark artifact](../models/direct-ddi-followup/benchmark.json) carries the full-stratum ranking and operating metrics, all model settings, paired intervals, counts and reliability bins.

| Setting | Frozen XGBoost P2 | New RF | Additive fingerprint | Analogue degree | Size |
| --- | ---: | ---: | ---: | ---: | ---: |
| Butina S0 | .7477 / .2352 | .5815 / .1316 | .4899 / .0798 | .8244 / .3046 | .5377 / .0916 |
| FP-identical S0 | .7734 / .2552 | .5761 / .1312 | .4468 / .0713 | .8341 / .3163 | .5396 / .0907 |
| Butina S1 | .6741 / .1485 | .5812 / .1045 | .4633 / .0612 | .7461 / .1722 | .4627 / .0581 |
| FP-identical S1 | .7352 / .2376 | .6039 / .1480 | .4937 / .0821 | .7833 / .2363 | .5114 / .0870 |
| Butina S2 | .6250 / .0843 | .5662 / .0909 | .4848 / .0515 | .6746 / .1018 | .3229 / .0357 |
| FP-identical S2 | .6806 / .1971 | .6001 / .1638 | .5520 / .1151 | .7209 / .2298 | .5043 / .0916 |

With 150 paired drug-cluster resamples for this follow-up, the S1 controlled AUROC difference between P2 and analogue degree is **−.0720 [−.1261, −.0260]** for Butina and **−.0480 [−.0940, −.0140]** for fingerprint-identical. In S2 it is **−.0496 [−.1787, +.0258]** and **−.0402 [−.1099, +.0473]**, respectively. Both S2 intervals include zero. RF trails P2 and B2 on the S1 controlled comparison in both groupings, with the paired intervals below zero. The weaker additive and RF configurations diagnose the feature/control choice. They do not establish what a broader model family could achieve.

Endpoint-conditioned concordance shows a narrower **closed-world** signal. In controlled S0, P2 ranked an observed positive above a matched unlabelled alternative **78.58%** (Butina, 4,017 positives, 62,270 comparisons) and **81.19%** (FP-identical, 4,059 positives, 61,566 comparisons) of the time, with ties at half credit. B1 scored **56.16%** and **55.75%**, and B2 **54.90%** and **69.34%**. This is evidence that pair features add ranking information under these approximate popularity controls when both drugs are known. The fixed anchor and coarse degree bin do not control all recording effects. Repeated partners make these descriptive comparisons dependent. In S1, P2's **70.12% / 75.88%** trailed B2's **73.41% / 76.29%**. In S2, P2 was below analogue degree for Butina and above it for fingerprint-identical on this check. There is no consistent cold-drug advantage.

### Calibration and abstention

At the saved validation cutoff, P2 gives the following values on the full in-domain test. Precision, recall, specificity, F1, and confusion entries refer to the recorded label. False positives in this table are unlabelled candidates above threshold. They have no assigned clinical outcome.

| Test | Cutoff | Emitted | TN / FP / FN / TP | Precision / recall | Specificity / F1 | Brier / ECE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Butina S0 | .25557 | 15,372 | 55,767 / 8,680 / 5,322 / 6,692 | .43534 / .55702 | .86532 / .48872 | .10335 / .00344 |
| FP-identical S0 | .25714 | 14,877 | 58,403 / 8,172 / 4,984 / 6,705 | .45070 / .57362 | .87725 / .50478 | .09715 / .00244 |
| Butina S1 | .20000 | 24,505 | 108,233 / 16,844 / 11,031 / 7,661 | .31263 / .40985 | .86533 / .35470 | .10275 / .01031 |
| FP-identical S1 | .21277 | 35,498 | 114,721 / 21,348 / 11,553 / 14,150 | .39861 / .55052 | .84311 / .46241 | .10920 / .00839 |
| Butina S2 | .20000 | 1,564 | 7,643 / 1,287 / 797 / 277 | .17711 / .25791 | .85588 / .21001 | .09838 / .03275 |
| FP-identical S2 | .21277 | 2,612 | 8,659 / 1,684 / 1,202 / 928 | .35528 / .43568 | .83718 / .39140 | .12632 / .02780 |

The domain rule requires both molecules to reach a maximum training Tanimoto of at least .30. On Butina, 75,304 S1 pairs and 13,431 S2 pairs had fingerprints and failed that filter. On fingerprint-identical, the same counts were 59,867 and 11,011. A higher reporting cutoff trades coverage for recorded-label precision. For Butina S1, .20 yields 24,505 emissions (31.26% recorded), .50 yields 4,161 (55.13%), and .75 yields 770 (71.04%). S2's highest-cutoff tails are tiny. For example, four pairs clear .90 in Butina S2. Good calibration or high precision on a tiny high-score subset cannot validate that cutoff for clinical outcomes.

## Independent exposure evidence

The [PK-DDIP publication](https://pmc.ncbi.nlm.nih.gov/articles/PMC9273620/) curates FDA-label AUC changes and accepts clinical and PBPK evidence. Its [published workbook](https://github.com/harryscpt/pk-ddip) exposes DrugBank IDs and AUC ratios, with no per-row evidence type, study ID, dose, or uncertainty. The downloadable file contains 4,277 data rows. The paper reports 3,627 selected development records. The analysis uses the actual downloadable data and does not equate those two populations. The [IUPHAR crosswalk](https://www.guidetopharmacology.org/download.jsp) was used solely for identity mapping through a unique PubChem CID, with no name-guessing or interaction features.

Of 4,277 rows, 1,963 map strictly to distinct local ingredient identities and collapse to 1,552 unordered pairs. The audit excluded 1,145 with any stored DDInter pair row, 20 outside the scorable split universe, and 219 that appeared in either seed-0 Butina fit or its validation rows. **168 pairs** remain. A pair is an exposure effect only when all available ratios are ≥1.25 or all are ≤0.80. Pairs entirely inside those cutoffs are protocol-scoped exposure controls. Three mixed pairs were kept in the trace and excluded from the binary comparison. Pair roles and doses are unavailable for most rows. The aggregate is an external exposure-endpoint sensitivity analysis. It is neither a clinically adjudicated broadly representative DDI set nor a trustworthy source of clinical negatives. The pairing also does not rule out shared underlying biological evidence across related molecules.

| Setting | Eligible | In-domain and classifiable (effect / control) | P2 AUROC / AP | B1 AUROC / AP | B2 AUROC / AP | Size AUROC / AP |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| S0 | 83 | 8 / 75 | .494 / .235 | .733 / .345 | .647 / .310 | .772 / .312 |
| S1 | 50 | 5 / 29 | .448 / .180 | .555 / .191 | .483 / .147 | .628 / .232 |
| S2 | 35 | 1 / 7 | .857 / .500 | .500 / .125 | .500 / .125 | .286 / .167 |

The two largest cells show no external AUROC advantage for P2 over the degree, analogy, or size controls. The S2 point estimate depends on one effect example. We report it descriptively. The [external results](../models/direct-ddi-followup/external.json) contain hashes, both loss-rate denominators and all comparator scores. The [pair trace](../models/direct-ddi-followup/external_pairs.csv) retains abstentions and the three mixed cases.

Independently checked human studies provide three concrete examples inside that audited external population. All lack a stored DDInter pair row and were absent from training and validation of both seed-0 Butina models. The clinical sources corroborate the exposure measurements and may be the underlying studies represented in the external workbook. The sources establish provenance for these examples.

| Demo input | Genuine output | Human evidence |
| --- | --- | --- |
| `velpatasvir`, `pravastatin` | S1, P2 **0.5140** above .20, minimum similarity .4264. | AUC increase about 1.4-fold with isolated velpatasvir in the human study. The workbook records 1.35. [EMA assessment](https://www.ema.europa.eu/en/documents/assessment-report/epclusa-epar-public-assessment-report_en.pdf) |
| `linagliptin`, `simvastatin` | S1, P2 **0.0910** below .20, minimum similarity .3218. | Simvastatin AUC ratio **1.342** (90% CI 1.194–1.507) in 20 healthy men. It is a miss against the prespecified point-estimate cutoff. Its interval includes 1.25. [Human study](https://pubmed.ncbi.nlm.nih.gov/20497745/) |
| `alogliptin`, `midazolam` | S0, P2 **0.0525** below .25557. The P1 ladder independently retains Tier 3 and the FDA conflict annotation. | Midazolam AUC ratio **1.0705** (90% CI .9716–1.1795) in FDA study SYR-322-015 at the tested exposure. [FDA clinical review](https://www.accessdata.fda.gov/drugsatfda_docs/nda/2013/022271Orig1s000ClinPharmR.pdf) |

The clinical evidence is displayed adjacent to the model output with its own original source. Model scores and evidence were kept separate. The model was locked before the external evaluation. Examples were selected afterwards to illustrate success, failure, and a studied control, and are unsuitable as an accuracy sample.

## Run the demo

In PowerShell, start from the original Morgan repository, enter the research checkout, and point to its original offline cache. Both CLI and Flask connect to the original SQLite snapshot in read-only mode.

```powershell
Set-Location 'C:\Users\amand\Desktop\CollegeStuff\Capstone\Morgan\.cache\direct-ddi-generalization'
$env:DDI_CACHE_DIR = '../http'
python -X utf8 -B -m ddi.direct_ddi --db ../../data/ddi.sqlite web
```

Open [http://127.0.0.1:8002](http://127.0.0.1:8002). In Pair mode enter the two names and expand **Experimental direct DDI signal** below the evidence ladder. In List mode open any unordered pair cell to obtain the same panel. The six-drug preset yields 15 cells. **P1-supported mechanism** shows the existing econazole → triazolam Tier 3 and the separate P2 score of **0.1697**, below its .25557 benchmark cutoff. That pair is assigned to the original S0 training fold and serves as an interface demonstration.

| Example from the frozen S1 test | Expected result |
| --- | --- |
| `methsuximide`, `clomipramine` | Archived DDInter Moderate record. P2 score **1.0000** at an endpoint of its isotonic calibration. This is a benchmark score. |
| `dacomitinib`, `chlorpheniramine` | A documented positive with score **0.0142**, below the .20 cutoff. |
| `omacetaxine mepesuccinate`, `acetohydroxamic acid` | A held-out documented pair for which the model abstains on similarity and emits no score. |

The [example manifest](../models/direct-ddi-followup/examples.json) was generated from exact S1 test rows and verified with live resolution and the store lookup. These cases were not used to choose thresholds. For a three-minute run, spend 40 seconds on the six-drug P1/P2 distinction, 70 seconds on velpatasvir + pravastatin and linagliptin + simvastatin, 30 seconds on the abstained pair, and finish with the benchmark and external results. State that P2 adds ranking information in the matched closed-world comparison and that external transfer remains unreliable.

The inference interface recomputes Morgan fingerprints for the two resolved structures. It also supports new resolvable structures outside the frozen universe through the same feature standardization and similarity gate. The displayed S0/S1/S2 scope derives from how many drug keys were in the frozen training-drug set. A frozen fold is displayed when it exists. For a new pair outside that universe the scope describes model routing. Unverified identities or unsupported structures yield a structured explanation. The optional CLI `--online` flag enables uncached identity lookup through the registry without writes to the store.

```powershell
python -X utf8 -B -m ddi.direct_ddi --db ../../data/ddi.sqlite check velpatasvir pravastatin
python -X utf8 -B -m ddi.direct_ddi --db ../../data/ddi.sqlite check pravastatin velpatasvir
python -X utf8 -B -m ddi.direct_ddi --db ../../data/ddi.sqlite check linagliptin simvastatin
python -X utf8 -B -m ddi.direct_ddi --db ../../data/ddi.sqlite check 'omacetaxine mepesuccinate' 'acetohydroxamic acid'
```

The two reversed inputs in the first two commands produce the same JSON. The panel reports the model version, threshold, similarity, and benchmark limitation separately from Tier 1 lookup and P1/other rule findings. The original P2 viewer remains available in the original UI worktree. Sixteen direct-DDI and viewer regression tests and all eighteen original P1 regression tests passed. Offline Chromium checked the live score, independent human study note, applicability abstention, retained P1 finding, and six-drug grid.

### Reproduction

The benchmark command fits the two diagnostic families and scores the frozen XGBoost P2. It writes into a new output directory. The external command uses a separately downloaded workbook and identifier crosswalk. It reuses the original XGBoost. It performs no model fitting or external threshold selection.

```powershell
python -X utf8 -B -m ddi.direct_ddi.benchmark --db ../../data/ddi.sqlite-v1.0-measured
Invoke-WebRequest -Uri 'https://raw.githubusercontent.com/harryscpt/pk-ddip/main/PK-DDI%20DB.xlsx' -OutFile ../pk-ddip-reference.xlsx
Invoke-WebRequest -Uri 'https://www.guidetopharmacology.org/DATA/ligand_id_mapping.csv' -OutFile ../gtopdb-ligand-map.csv
python -X utf8 -B -m ddi.direct_ddi.external --db ../../data/ddi.sqlite --workbook ../pk-ddip-reference.xlsx --crosswalk ../gtopdb-ligand-map.csv
python -X utf8 -B -m ddi.direct_ddi.examples --db ../../data/ddi.sqlite
python -X utf8 -B -m pytest -q tests/test_direct_ddi_review.py tests/test_ui.py
```

The workbook parser verifies the exact source hash. The crosswalk release can change. The pinned evaluation used 2026.3.1, SHA-256 `f3c4f271d05e8778401c2a48d9bafa01229d9fad148593e6d934100d582817ce`. Retain that download to reproduce the exact mapping. The new model artifacts are under `models/direct-ddi-followup/`, with hashes in the [follow-up manifest](../models/direct-ddi-followup/manifest.json). No original result is regenerated.

## What can be claimed

The molecular pipeline can score and abstain on pairs absent from training records. It expresses useful partner-ranking information within the tested closed-world setting. The controlled S1 comparison and the independent exposure comparison show that the evidence falls short of a reliable new-drug DDI predictor. The P1 route is currently more defensible for explaining a candidate CYP mechanism because its modeled input has an explicit lab endpoint, a held-out property benchmark, and a cited rule with an independently retrieved substrate. The P1 hypothesis remains subject to assay shift, route and exposure limitations, and unvalidated pair-level accuracy.

For the broader project, prioritize a protocol-defined, source-separated clinical reference set with verified structure identities, exposure controls, and enough independent compounds to measure cold-drug transfer. Hold out entire study and chemical groups, control popularity on the same pairs, and compare direct molecular inference to the evidence-backed mechanistic route. Keep the benchmark score distinct from any clinical decision.
