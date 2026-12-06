# Multi-drug QA of the live app (2026-12-06)

Exploratory QA, not a paper evaluation. All calls went to the running app (`python -m ddiplus`, port 8100, models loaded) through
`POST /api/report` and `/api/narrate`, the same calls the browser UI makes, plus two runs in the browser UI itself.
Expected interactions were written down and hashed **before** any list was run (`expected.py`, `expected.sha256`).
They come from standard clinical pharmacology written by an AI assistant and **have not been checked by a pharmacist**. All verdicts
on narration text below are one AI reader's. Raw responses (with source text) are in `data/qa_multidrug/` (local only).
Harness: `run_qa.py`. Scored pairs: `expected_scored.json`. Machine results: `qa_results.json`.

## What was run

| List | Drugs | Pairs | Time |
|---|---|---|---|
| L3a | warfarin, fluconazole, aspirin | 3 | 0.7 s |
| L3b | simvastatin, clarithromycin, amlodipine | 3 | 0.5 s |
| L3c | fluoxetine, tramadol, metoprolol | 3 | 0.4 s |
| L4a | digoxin, amiodarone, verapamil, furosemide | 6 | 0.8 s |
| L4b | lisinopril, spironolactone, ibuprofen, metformin | 6 | 0.9 s |
| L5a | clopidogrel, omeprazole, aspirin, warfarin, atorvastatin | 10 | 1.4 s |
| L5b | carbamazepine, clarithromycin, simvastatin, midazolam, phenytoin | 10 | 1.4 s |
| L6 | ritonavir, darunavir, simvastatin, sildenafil, midazolam, rifampicin | 15 | 2.2 s |
| L7 | warfarin, amiodarone, fluconazole, ciprofloxacin, paracetamol, omeprazole, sertraline | 15 of 21 (paracetamol not resolved) | 2.1 s |
| 8 drugs | warfarin … omeprazole | 28 | 3.7 s |

Plus 11 robustness probes, 26 plain-words narrations of the major pairs, and two UI runs (5 and 7 drugs).

## Structural checks: all passed

* Every list returned exactly n(n−1)/2 pairs for the drugs that resolved; no duplicate pair records; every pair key sorted.
* No tier outside 1–4; every absence line is one of the four permitted phrasings; no forbidden phrasing in any rendered report
  (checked on the HTML and on the page text in the browser); the "Research prototype — not for clinical use" label is on screen.
* Order does not matter: L5a and L7 shuffled gave identical tiers, categories and findings for every pair.
* Browser UI: 5-drug and 7-drug reports rendered with all pair cards and no console errors.

## Clinical checks against the expected interactions (50 pairs)

| Result | Count |
|---|---|
| Expected interaction flagged | **49 of 49 analysed** (48 documented in DDInter, Tier 1; ritonavir + darunavir by a rule only, Tier 2) |
| Not analysed | 1 (warfarin + paracetamol: "paracetamol" not resolved, see below) |
| PK pairs with a mechanism finding | 21 of 32, **all with the correct direction** (no wrong direction, no swapped roles) |
| PK pairs with no mechanism finding | 11 (property data missing, not an error: no premise, no rule) |
| Pharmacodynamic pairs (bleeding, QT, hyperkalaemia, serotonin) | 17, all flagged by DDInter; no mechanism by design (the PD rules wait for group flags) |
| Mechanism findings on pairs NOT in the expected list | 0 |

Correct mechanism findings include fluconazole → warfarin (CYP2C9), clarithromycin → simvastatin (CYP3A and OATP1B1/1B3),
amiodarone and verapamil → digoxin (P-gp), fluoxetine → metoprolol (CYP2D6), carbamazepine and phenytoin → simvastatin, midazolam
(CYP3A induction, exposure falls), rifampin → darunavir, sildenafil, midazolam (induction), fluconazole → omeprazole (CYP2C19).

No mechanism found (data gaps): simvastatin + amlodipine, clarithromycin + amlodipine, clopidogrel + omeprazole, warfarin + omeprazole,
carbamazepine + clarithromycin, phenytoin + clarithromycin, ritonavir + rifampin, darunavir + simvastatin / sildenafil / midazolam
(darunavir is not recorded as a CYP3A inhibitor), warfarin + ciprofloxacin.

## Problems found

1. **Boosting framed as risk.** Ritonavir + darunavir is shown as "exposure to darunavir may increase, with risk of toxicity". Boosting
   is the purpose of that combination. The curated `data/curated/intended_coadministration.csv` has no ritonavir + darunavir row, so
   this is a curation gap. Adding the row is a human decision.
2. **Opposite findings side by side.** Simvastatin + rifampin shows OATP1B1/1B3 inhibition (exposure up) and CYP3A induction
   (exposure down) as two Tier 2 findings. Both mechanisms are real (acute versus chronic), but a reader sees two contradictory
   directions with no note. The clinical net effect is a fall.
3. **"paracetamol" is not resolved.** The app refuses it and suggests acetaminophen. That is safe, because it asks instead of guessing, but
   paracetamol is the international name. "acetaminophen" works. The name index needs the synonym (D1).
4. **Wrong-drug suggestion.** For "co-trimoxazole" the app suggests "clotrimazole", a different drug. It is only a suggestion and nothing
   runs until the user picks it, but it should not be offered.
5. **Silent truncation in the API.** A 9-drug request to `/api/report` drops the ninth drug without saying so. The UI itself caps entry at
   eight and says "Eight is the maximum", so this only affects direct API use.
6. **Label chunks crowd out the book.** In many pairs all three shown passages are FDA label chunks, and the Stockley's monograph for the pair
   is returned but not shown. Examples: clarithromycin + simvastatin, clopidogrel + aspirin, ritonavir + sildenafil. The labels are usually
   on topic, but the book's monograph is lost. This is the ranking issue already noted in `results/x3_eval_v2.md`.
7. **"Documented" is not selective.** DDInter has a record for 19 of the 20 pairs where no clinically important interaction was expected,
   for example fluconazole + aspirin and metformin + lisinopril. Tier 1 is correct as retrieval, but the reader must look at the source's
   own severity text to tell minor from major. The system deliberately does not model severity.

## Plain-words narration (26 major pairs, 26 model-written sentences, one AI reader)

| Verdict | Sentences |
|---|---|
| Correct and about the pair | 16 |
| Management advice rewritten by the model | 3 |
| Label heading leaked into the sentence | 1 |
| Garbled merge, wrong | 1 |
| Slightly inaccurate wording | 1 |
| Class-level passage about other members of the class | 3 |
| Could not verify (number not checked against the source) | 1 |

* **Advice:** "warfarin plus aspirin is recommended for 3 months" (twice) and "reduce warfarin dose by one-third to one-half and monitor
  prothrombin times" (FDA label text). The project rule is that management text appears only verbatim. The filter lets the model rephrase
  advice when the passage uses the advice words. **This breaks a project rule and should be fixed:** advice sentences should always fall
  back to the verbatim quote.
* **Heading leak:** label section headings ("7.5 Warfarin (CYP2C9 Substrates)", "7 DRUG INTERACTIONS:") pass the heading check, which only
  catches markup and citation lines.
* **Wrong:** for clopidogrel + warfarin, the model merged a label's list into "increase bleeding risk with opioids, NSAIDs, warfarin…".
  Opioids are listed in the label for a different reason. The lexical filter cannot see this.
* **Class-level:** for darunavir + midazolam and darunavir + sildenafil, sentences name other protease inhibitors (ritonavir, saquinavir),
  and for ritonavir + darunavir they name atazanavir and indinavir. The sentences are faithful to the passage but not about the pair.
* Narration latency: 7 to 54 s per pair (median about 22 s). Of 48 narrated passages, 26 were model-written and 22 fell back to the quote.

## Not checked

* Severity correctness (not modelled by design); the DrugBank supplement rows; multi-drug combined effects (out of scope by design).
* The expected list itself has not been reviewed by a pharmacist.

## Full repository test suite (project `.venv`, 2026-12-06)

**1193 passed, 0 failed, 88 skipped** (10 min 50 s; run twice, same result). Every skip is a missing local data file or a decision waiting
on a person; none is a code failure:

| Skipped | Reason |
|---|---|
| 72 | `test_unified_api` / `_ui` / `_parity`: need the populated read-only store and model artifacts of the unified web app (not present in this checkout) |
| 5 | `test_drug_group_filtered`: expects the store at `../../data/ddi.sqlite` (different folder layout) |
| 6 | `test_chembl_property_ml`: local DB differs from the saved demo snapshot (4); fold audit needs local curation (1); frozen ChEMBL CYP3A4 export absent (1) |
| 2 | `test_direct_ddi_review`: needs the local P1 review database |
| 1 | `test_demo`: local store lacks the Stockley2010 property claims the committed demo used |
| 1 | `test_smoke`: apixaban has no property claim in any ingested source (data gap) |
| 1 | `test_smoke`: `data/curated/pd_flags.csv` has no rows and no cited bleeding rule exists. This waits on a person, and it is why no pharmacodynamic mechanism fires in the QA above |

Includes the new tests for this work (`tests/test_narration_v2.py`, `tests/test_retrieval_v2.py`), all passing.

## Run 2, after the v3 fixes (same lists, same expected file, live app restarted on the final code)

Earlier results are kept in `qa_results_run1.json`, `expected_scored_run1.json` and `data/qa_multidrug/raw_run1.json`.

| Check | Run 1 | Run 2 |
|---|---|---|
| Expected interactions flagged | 49 of 49 analysed (paracetamol not resolved) | **50 of 50** (paracetamol now resolves to acetaminophen) |
| PK pairs with a correct-direction mechanism | 21 of 32, none wrong | 21 of 32, none wrong |
| Ritonavir + darunavir framing | risk | **intended effect** (app-layer list, awaiting review) |
| Simvastatin + rifampin opposite findings | no note | **note shown** |
| Pairs whose three passages were all FDA label chunks | 24 of 86 | **2 of 92** |
| Model narrations with rewritten advice | 6 | **0** |
| Model narrations with a label heading | 2 | **0** |
| "co-trimoxazole" | suggested clotrimazole | **asks for trimethoprim and sulfamethoxazole** |
| Structural checks, order invariance, probes | all passed | all passed |

Narrations on the final code (26 major pairs, `data/qa_multidrug/narr_run3.json`): 15 model-written sentences; each names the pair or a
class that contains it; no advice, heading or merged sentence; one could not be verified against its source, one is about a third drug
added to the pair. This is development data, so it is not a test of the fixes; the frozen v3 set is (`results/x3_eval_v3.md`), and it
found new narration failures (a swapped drug name, a flattened label table, an overstatement).

Full test suite on the final code: **1211 passed, 0 failed, 88 skipped** (same data-only skips as above).
