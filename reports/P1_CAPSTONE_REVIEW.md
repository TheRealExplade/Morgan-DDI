# P1 capstone review

**Review claim.** The frozen Morgan-fingerprint model can predict one curated laboratory property well enough on a scaffold holdout to supply a missing premise to a transparent CYP rule. Its patent-source results limit transfer claims. The 737 new pair hypotheses measure coverage. Their clinical precision, including the precision of the 687 remaining in the sensitivity analysis, is unknown.

## What the alogliptin evidence says

The saved model scores the resolved alogliptin ingredient (`dk_ZSBOMTDTBDDKMP-OAHLLOKOSA-N`) at **0.8200213782003933** for the curated IC50 ≤10 µM CYP3A4 inhibition endpoint. Its nearest-training Tanimoto is **0.5757575631141663** and the saved reporting cutoff is **0.6443414492336824**. The score is for the binary laboratory label. It does not predict an individual IC50, exposure change, or clinical risk. The frozen store lacks a retrieved CYP3A inhibitor premise for this identity.

| Experimental evidence | What was measured |
| --- | --- |
| FDA pooled human liver microsomes, direct inhibition | CYP3A4/5 IC50 **>100 µM** with both midazolam 1′-hydroxylation and testosterone 6β-hydroxylation probes. At the highest usable concentration, inhibition was 1.2% and 0.9%, respectively. |
| Same FDA microsomal study, after pre-incubation | CYP3A4/5 IC50 **78 ± 11 µM** with the midazolam probe and **>100 µM** with testosterone. Maximum inhibition was 56% and 46%, respectively. |
| Local raw ChEMBL `CHEMBL1664414` | An IC50 bound **<10 µM**, described as CYP3A4 inhibition in single-protein format. Assay species could not be verified, so the row was excluded from the frozen curation. The export gives no assay parameters or probe. |
| Local raw ChEMBL `CHEMBL2429186` | An IC50 bound **>30 µM**, described as CYP3A inhibition of unknown origin. The target annotation is human and the assay format is single protein. The description does not establish the specific CYP3A4 endpoint, so the row was excluded. |

The FDA protocol tested alogliptin at **0, 0.1, 0.3, 1, 3, 10, 30, and 100 µM** in liver microsomes pooled from nine donors. It used 3 µM midazolam or 100 µM testosterone as the probe under the specified assay conditions. Comparing zero and 30 minutes of pre-incubation shows that measured inhibition depends on the protocol. This microsomal assay measures combined CYP3A4/5. The frozen training policy targets explicit human CYP3A4 inhibition and excludes explicitly time-dependent endpoints. The FDA series included the 10 µM cutoff and challenges the predicted potency in the tested conditions, including the direct condition. The metadata on the low ChEMBL bound do not establish species, probe, pre-incubation, or a tested concentration series. Their absence prevents attributing the discrepancy to any one of those differences. Neither ChEMBL bound became an alogliptin training label. [FDA clinical pharmacology review, Table 3 and §4.2.24](https://www.accessdata.fda.gov/drugsatfda_docs/nda/2013/022271Orig1s000ClinPharmR.pdf) · [Frozen curation report](../models/p1-chembl-cyp3a4-v1/curation.json)

The FDA pharmacology review gives an approximate plasma Cmax of **0.4 µM** at the 25 mg dose, compared with the measured microsomal IC50 of **78 µM**. The approximately 195-fold concentration difference helps explain why high-concentration inhibition can coexist with small effects in the clinical probe study. Plasma Cmax and an in vitro IC50 measure different quantities and their ratio does not estimate the effect for other substrates or dosing conditions. [FDA pharmacology review, §2.6.4.7](https://www.accessdata.fda.gov/drugsatfda_docs/nda/2013/022271Orig1s000PharmR.pdf)

Two of the 50 candidates already have FDA-reviewed human coadministration data outside the indexed DDInter2 snapshot:

- **Midazolam.** Study SYR-322-015 used a probe cocktail in healthy adults after seven days of alogliptin 100 mg once daily. For 18 participants, midazolam AUC to infinity was **1.0705×** reference (90% CI **0.9716–1.1795**); Cmax was **1.1268×** (90% CI **1.0170–1.2484**). This bounds the exposure change for the study conditions. [FDA clinical pharmacology review, Table 38](https://www.accessdata.fda.gov/drugsatfda_docs/nda/2013/022271Orig1s000ClinPharmR.pdf)
- **Atorvastatin.** Study SYR-322-025 was a seven-day crossover with alogliptin 25 mg and atorvastatin 80 mg once daily. Atorvastatin AUC over 24 hours was **1.1417×** reference (90% CI **1.0136–1.2859**) and Cmax **1.1266×** (90% CI **0.9543–1.3300**). The observed AUC increase is in the rule's predicted direction. Its cause and clinical significance are separate questions. [FDA clinical pharmacology review, Table 54](https://www.accessdata.fda.gov/drugsatfda_docs/nda/2013/022271Orig1s000ClinPharmR.pdf)

The UI shows the assay challenge next to the affected Tier 3 finding, with a separate clinical note for each of these two pairs. For the other 48 the annotation concerns the shared inhibitor premise. This review did not adjudicate those 48 pairs individually. The two clinical studies constrain what can be said about their specific conditions and do not establish pair-level precision for the full set.

## Where the 50 candidates came from

The [50-row trace](P1_ALOGLIPTIN_CANDIDATES.csv) records resolved keys, the frozen probability and domain similarity, both premises and dates, source lookup status, rule, and tier. Each row binds a single predicted alogliptin `cyp_inhibitor=CYP3A` premise (`model:p1-chembl-cyp3a4-v1:ChEMBL:CHEMBL340`, 2026-11-23) to a distinct independently retrieved `cyp_substrate=CYP3A` premise. Forty-eight substrates use `FDA:examples` (2026-05-29) and two use `FDA:dd_index:T2-1` (2023-06-05). Each is one directional Tier 3 R-007 finding, citing *Stockley's Drug Interactions*, 9th ed., ch. 1, pp. 5, 7. None had a retrieved-only mechanism, and the DDInter2 snapshot has no pair record for any of the 50. The source indexed both drug keys for 46 pairs and had incomplete indexing for four.

### Coverage sensitivity

The comparison uses the same unordered pair universe and the same retrieved-rule baseline. The final column removes the 50 alogliptin-dependent additions in a separate calculation. It leaves the frozen scan and application outputs intact.

| Frozen pair universe | Eligible pairs | Retrieved-only | P1-augmented | P1-augmented excluding alogliptin |
| --- | ---: | ---: | ---: | ---: |
| All eligible pairs without a documented or partial record | 96,621 | 826 (0.855%) | 1,563 (1.618%) | 1,513 (1.566%) |
| Both drugs indexed by DDInter2 | 82,188 | 405 (0.493%) | 1,076 (1.309%) | 1,030 (1.253%) |
| Incomplete DDInter2 indexing | 14,433 | 421 (2.917%) | 487 (3.374%) | 483 (3.347%) |
| Increment over retrieved-only | | | **737** (671 both indexed, 66 incomplete) | **687** (625 both indexed, 62 incomplete) |
| Distinct accepted inhibitor premises in the comparison | | 0 P1 premises | **19** | **18** |
| Distinct inhibitor premises contributing incremental pairs | | 0 P1 premises | **18** | **17** |

Alogliptin ranks eighth by incremental pair count. It accounts for **6.78%** of the total increment, **6.86%** of the both-indexed increment and **6.06%** of the incomplete-indexing increment. Its 50 pairs contribute **3.20%** of all 1,563 P1-augmented covered pairs. It dominates none of these aggregates, even though the 50 outputs share one challenged premise. The original coverage scan and its exploratory analysis of masked documented pairs remain intact. [Frozen coverage artifact](../models/p1-chembl-cyp3a4-v1/coverage.json)

**Coverage** asks how many eligible pair ladders gain a mechanism. **Independently validated precision** requires a defined outcome and independent adjudication of the candidate pairs. The reported **88.55%** is conditional precision for the emitted scaffold-held-out laboratory-property calls, 232/262. It cannot be substituted for clinical precision, and excluding alogliptin gives a sensitivity result without supplying any clinical truth labels.

## Live demonstration

In PowerShell, run from Morgan and open [http://127.0.0.1:8001](http://127.0.0.1:8001). The sibling `Morgan-ui` contains the HTML and Flask viewer. These commands use the frozen model, default offline identity resolution, and a read-only database.

```powershell
Set-Location 'C:\Users\amand\Desktop\CollegeStuff\Capstone\Morgan'
python -X utf8 -B -m ddi.property_ml web --db data/ddi.sqlite --ui-dir ../Morgan-ui
```

Use a second PowerShell terminal in Morgan for the optional live CLI comparison:

```powershell
python -X utf8 -B -m ddi.property_ml check --retrieved-only econazole triazolam
python -X utf8 -B -m ddi.property_ml check --json econazole triazolam
python -X utf8 -B -m ddi.property_ml check --json alogliptin midazolam
python -X utf8 -B -m scripts.p1_alogliptin_review
```

The last command rebuilds only the separate 50-row trace. The JSON commands show the original engine result. The source-cited review annotation is supplied alongside it by the experimental viewer.

Verification passed in offline Chromium and in **18 P1 regression tests** and **13 viewer tests**. The browser checked the retained probability, FDA links, pair-specific note, evidence-conflict grid marker, all evidence classes, P2 separation, and the 15-pair demo. The original model, threshold, metrics, split files, coverage artifact, and database remain frozen.

| Time | Action and expected view |
| --- | --- |
| 0:00–0:25 | Click **Documented lookup**. Warfarin + fluconazole has a Tier 1 DDInter2 record. Point out that severity is the source's wording. |
| 0:25–0:50 | Click **Retrieved-premise mechanism**. Darunavir + posaconazole has Tier 2 with the **Retrieved properties** label and FDA premises. Lookup is shown separately. |
| 0:50–1:25 | Click **P1-supported mechanism**. Econazole → triazolam has Tier 3, **ML-predicted premise**, 0.9609 laboratory-property probability, one independently retrieved substrate and R-007. Explain that the fingerprint supplies the property while the rule determines direction. |
| 1:25–2:15 | Enter `alogliptin` and `midazolam` in Pair mode and submit. The original Tier 3 and 0.8200 remain visible. **Evidence conflict** leads to FDA Table 3 and a distinct pair-specific note from Table 38. Say that the assay challenges the property and that the study estimates exposure for this pair's tested protocol. |
| 2:15–2:35 | Click **P1 abstention**. Erlotinib + ivabradine shows **Inconclusive mechanism** and the below-threshold explanation. DDInter search scope is separate. |
| 2:35–3:00 | Click **Check the six-drug demo**, which yields 15 unordered pairs. If asked about reliability, point to the coverage table and say that removing alogliptin leaves 687 unvalidated candidate additions from 17 contributing premises. |

## Why this is a proof of concept

On the frozen scaffold holdout the fingerprint random forest achieved **0.84492 AUROC** and **0.81105 AUPRC**, with paired bootstrap intervals supporting a gain over the descriptor and XGBoost baselines. The model supplied a missing laboratory property from the standardized structure. The independent substrate evidence and fixed rule supplied the candidate direction and citation. The patent-source holdout and the alogliptin conflict show why a useful laboratory signal cannot guarantee assay transfer or clinical DDI accuracy. A locked external property benchmark and independent, stratified pair-level adjudication are still required. [Full frozen validation audit](P1_VALIDATION_AUDIT.md)
