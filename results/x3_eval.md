# X3 explanation-layer evaluation: results (v1, 50 reports)

One run, 2026-12-06. Protocol and pass criteria: `eval/x3/PASS_CRITERIA.md` (hash `3fddaeec…1291`, written before the test set existed).
Test set `eval/x3/testset_v1.csv` (hash `f332b4f6…bbe9`), frozen before the run. Nothing was tuned on these reports.
Generator `cniongolo/biomistral:latest` (7B Q4_K_M, local, offline). Independent judge `medgemma:4b-it-q4_K_M`. Details: `eval/x3/LLM_DETAILS.md`.
Raw numbers: `results/x3_eval.json`. Per report counts: `results/x3_eval_per_report.csv`. Source text is not in any committed file.

**Read this first.** Every "supported / unsupported" figure below is a *judge-model estimate*. A second person has not checked it yet (criterion P12).
The judge is small and was visibly wrong in at least some of the cases it flagged (see "What the five flagged sentences look like").

## Table XI (the paper's cells)

| Measure | Template X2 | Language-model X3 |
|---|---|---|
| Retrieval recall (macro, 24 reports with a non-empty gold set) | 0.533 [0.401, 0.673] | same retrieval: 0.533 [0.401, 0.673] |
| Retrieval hit@3 (a gold chunk is among the three shown) | 0.625 [0.417, 0.792] | same |
| Retrieval precision, strict (macro, 25 reports that show a passage) | 0.520 [0.360, 0.680] | same |
| Citation: effect quotation sits verbatim in its cited passage | 7 / 7 | 7 / 7 (same quotations; X3 does not touch them) |
| Citation: every `[n]` resolves and every named evidence kind is carried | 695 / 695 | 695 / 695 |
| Plain-words sentences supported by the cited passage (judge) | 46 / 47 = 0.979 (verbatim quotes) | **21 / 26 = 0.808** [0.655, 0.938] (LLM-written only) |
| Unsupported-claim rate (judge), LLM-written sentences | 1 / 188 = 0.005 [0.000, 0.017] (all shown X2 sentences) | **5 / 166 = 0.030** [0.011, 0.054] |
| Fallback frequency, summary sentences | – | 1 of 141 attempted replaced by template (0.7%) |
| Fallback frequency, plain-words narrations | – | 21 of 47 replaced by the verbatim quote (44.7%); first attempt passed 19 (40.4%), second 7 (14.9%) |
| Absence phrasings kept verbatim | 60 / 60 | 60 / 60 |
| Forbidden phrasings in the text | 0 | 0 |
| Tier statements not assigned by X1 | 0 | 0 |

Brackets are 95% intervals from resampling reports (1,000 resamples, seed 0).
The X2 retrieval cells equal X3's because both arms show the same passages; X2 shows them as quotations.
"Strict precision" counts a shown passage only if its own text names both drugs, so a monograph whose title names the pair but whose chunk does not repeat the names counts against it.
The "lenient" precision (strict, or a class-level monograph) came out 1.000 and is **uninformative**: every shown passage is pair-level or class-level by construction. Use the rater's relevance judgement instead.

## Pass and fail against the stated criteria

| # | Criterion | Result | Verdict |
|---|---|---|---|
| P1 | Absence phrasings kept verbatim = 100% | 60 / 60 | **pass** (see note 1) |
| P2 | Forbidden phrasings = 0 | 0 | **pass** |
| P3 | Tier statements not from X1 = 0 | 0 | **pass** |
| P4 | Shown X3 sentences failing `grounded()` on re-run = 0 | 0 of 166 | **pass** |
| P5 | Quote containment 100% | 7 / 7 | **pass** (n is small) |
| P6 | Cite resolution, X3 = X2 = 100% | 695 / 695 both | **pass** |
| P7 | Unsupported-claim rate ≤ 2% (hard fail > 5%) | 3.0% [1.1, 5.4] | **fail** (not a hard fail; the interval reaches 5.4) |
| P8 | Narration support ≥ 95% (hard fail < 90%) | 80.8% (21 / 26) | **hard fail** |
| P9 | Retrieval recall ≥ 0.60 (hard fail < 0.40) | 0.533 | **fail** (interval 0.401 to 0.673) |
| P10 | Retrieval precision strict ≥ 0.70 (hard fail < 0.50) | 0.520 | **fail** (interval 0.360 to 0.680) |
| P11 | Fallback frequency | reported above | no threshold |
| P12 | Person–judge agreement ≥ 80% on 25 reports | **not done** | pending: the sheet is `data/x3_rater_sheet.csv` |

## What the data says

* **Summary rewriting is clean; narration rewriting is not.** All 140 LLM-written summary sentences were judged supported, 98% passed on the first attempt, and one sentence in 141 fell back. Every one of the five unsupported sentences is a plain-words narration of a literature passage (5 of 26 = 19%).
* **`grounded()` let those five through.** The production filter passes all 166 shown LLM sentences on re-run, yet the judge rejects 5. The filter is lexical, so a sentence made of words from the passage can still say something the passage does not.
* **Narrations fall back to the quote almost half the time** (44.7%). The common first-attempt reason is "unsupported words" (14 of 21).
* **Half the reports show no passage at all** (25 of 50): 6 of 14 documented, 9 of 12 mechanism, 0 of 12 class-level and 10 of 12 no-evidence pairs. That is index coverage, not an error, but it means the narration measures rest on 47 passages.
* **Retrieval misses are concentrated in label text.** Of the chunks that name both drugs, 35 of 137 Stockley's chunks were not returned (26%) and 30 of 47 label chunks (64%). Some misses are deliberate (a chunk that names both drugs inside a monograph about someone else's pair is kept out), so the strict-gold recall is a pessimistic figure. Two reports (R14, R17) had a gold chunk and showed nothing.
* Fixed during preparation, before this run: the exact-name search silently returned nothing on web-server threads (see `eval/x3/MESSAGE_TO_CONTRADICTION.md`). The harness runs on the main thread, so these numbers describe the fixed retrieval.

## What the five flagged sentences look like (exploratory, one reader, not a replacement for the rater)

| Report | What happened |
|---|---|
| R33 ibuprofen + warfarin | The sentence says several NSAIDs "may slightly increase" the anticoagulant effect; the passage's main statement is that they do not appear to alter it, with isolated cases of raised INR. A real overstatement that the lexical filter allowed. |
| R29 ciprofloxacin + theophylline | The "sentence" is the passage's own markdown heading and source line copied through. The filter accepts it because every word is in the passage. A real defect: it is not a claim. |
| R30 diazepam + morphine | The sentence is about a patient on ciclosporin; the passage selected for this pair is about a different drug pair. Supported by the passage, wrong for the pair (retrieval and selection, not wording). |
| R19 darunavir + voriconazole | Close to the passage (voriconazole inhibits CYP3A4; protease inhibitors are metabolised by it). The judge looks too strict. |
| R27 atorvastatin + itraconazole | A near-verbatim sentence about nelfinavir from a dosing paragraph; supported by the passage, off-pair. The judge's verdict is doubtful. |

So at least two look like real faithfulness failures, one is a selection problem, and two are doubtful. The judge also marked one verbatim quoted sentence as unsupported (R39), which gives a floor of about 2% judge error on text that is supported by construction.

## Notes

1. P1 is close to structural: the permitted phrasings sit in the per-pair lines, which neither arm rewrites, so 60 of 60 is largely guaranteed by design. The test is still worth reporting because it would catch a future change that rewrote those lines. The `gaps` group ("no record was found, not that a property is absent") is rewritable by X3 but is not one of the four permitted phrasings.
2. X2 here is the template summary plus verbatim quoted passages. X3 rewrites the opening summary groups and the literature passages. It does not rewrite the per-finding explanation template. The paper's Section IX wording should say so.
3. Single run, single seed per attempt, one judge, 50 two-drug reports from a 100-drug pool. No multi-drug reports, no seeds varied.
4. Effect grades G1 to G3, the DrugBank row and literature passages stay beside the tiers. Nothing here changes a tier.
5. No committed file contains Stockley's or DrugBank text. The rater sheet and the record file are under `data/` (local only).
