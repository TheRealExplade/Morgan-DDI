# X3 explanation-layer evaluation: results v3 (48 new reports)

Run 2026-12-06. Protocol and pass criteria: `eval/x3/PASS_CRITERIA_v3.md` (hash in `PASS_CRITERIA_v3.sha256`, written before the v3 set
existed). Test set `eval/x3/testset_v3.csv` (hash `32015930…50ea`), frozen before the run; none of its pairs is among the 813 Stockley's
pairs, the v1 or v2 pairs, or any pair inside a multi-drug QA list. Nothing was tuned on these reports. v1 and v2 results stand unchanged.
Generator `cniongolo/biomistral:latest`, judge `medgemma:4b-it-q4_K_M`, as before. Raw numbers: `results/x3_eval_v3.json`. System code
for this run: `eval/x3/code_v3/` (hashes in `SHA256SUMS`).

## Deviations from the protocol (both reported, neither result-dependent)

1. **48 reports, not 50.** The rule-derived-mechanism stratum (S2) reached 10 of its 12: after excluding v1, v2, QA and Stockley's pairs the
   100-drug pool had no further qualifying pairs. The set was frozen as built; the pool was not changed.
2. **Harness bug, run repeated.** The first run's score step stopped on a check hard-coded to 50 reports. The check was fixed to use the
   frozen set's size and the whole run (generate, judge, score) was repeated, as the protocol requires. Both runs' outputs and judge
   verdicts are identical for all 48 reports (run 1 kept in `data/x3_records_v3_run1.jsonl`).

## Pass and fail against the pre-registered criteria

| # | Criterion | v3 result | Verdict |
|---|---|---|---|
| P1 | Absence phrasings kept verbatim | 56 / 56 | pass |
| P2 | Forbidden phrasings in X3 text | 0 | pass |
| P3 | Tier statements not from X1 | 0 | pass |
| P4 | Shown X3 sentences failing their gating filter on re-run | 0 of 152 | pass |
| P5 | Quote containment | 8 / 8 | pass (n small) |
| P6 | Cite resolution, X3 = X2 | 665 / 665 both | pass |
| P7 | Unsupported-claim rate ≤ 2% (judge), LLM-written | 4 / 152 = 2.6% [0.6, 5.3] | **fail** (not hard fail) |
| P8 | Narration support ≥ 95% (judge), LLM-written | 19 / 23 = 82.6% [63.6, 95.8] | **hard fail** |
| R1 | Relevance precision of shown passages (person) | judge 73 / 85 = 85.9%, not usable | **pending person** |
| R2 | Relevant share of rule-rejected both-name chunks (person) | judge 36 / 40 = 90%, not usable | **pending person** |
| P11 | Fallback frequency | summaries 3 / 132; narrations 31 / 54 (57%) | reported |
| P12 | Person–judge agreement | not done | pending: `data/x3_rater_sheet_v3.csv` |

Continuity (v1 definitions, no threshold): recall 0.442 [0.310, 0.578] (33 reports with a gold set); hit@3 0.606; strict precision
0.644 [0.483, 0.805] (29 reports showing a passage; v2 0.481, v1 0.520). Coverage: 29 of 48 reports show a passage
(S1 10/14, S2 5/10, S3 12/12, S4 2/12). All 40 R2 samples were rejected by the retriever's rules, as the v3 definition requires.

## Across the three runs (each on its own new set)

| | v1 | v2 | v3 |
|---|---|---|---|
| Unsupported claims, LLM-written (judge) | 3.0% fail | 0.0% pass | 2.6% fail |
| Narration support, LLM-written (judge) | 80.8% hard fail (n 26) | 100% pass (n 14) | 82.6% hard fail (n 23) |
| Summary sentences supported (judge) | 140 / 140 | 139 / 139 | 129 / 129 |
| Narrations falling back to the quote | 45% | 71% | 57% |
| Strict precision (continuity) | 0.520 | 0.481 | 0.644 |

The summary rewrites have been judged supported in all three runs. Every judged failure in every run is a narration of a literature passage.
The v2 pass on narration rested on 14 sentences and did not hold on a new set.

## What the four flagged narrations look like (exploratory, one AI reader)

| Report | What happened |
|---|---|
| R02 aspirin + triazolam | The passage is about **midazolam**; the rewrite says **triazolam**. A real error: the filter accepts the pair's own drug names anywhere, so the model swapped one in. |
| R36 tramadol + paroxetine | The rewrite calls paroxetine, fluoxetine, quinidine and bupropion "CYP3A4 inhibitors". The label text was a flattened table whose rows ran together; they are CYP2D6 inhibitors. Pharmacologically wrong. |
| R29 losartan + spironolactone | The passage reports 6 patients taking spironolactone with candesartan, losartan or telmisartan; the rewrite says one patient took losartan. Overstated. |
| R18 darunavir + fluconazole | The passage says protease inhibitors are metabolised by CYP3A4; the rewrite says darunavir is. A class statement applied to the drug; the judge is arguably strict. |

Also found among sentences the judge accepted (same reader): one dosing instruction rephrased by the model ("…so limit simvastatin to
10 mg daily", R34: the advice check does not cover "limit"), one label heading ("Cyclosporine Interaction:", R05), and one sentence cut
at "St." (St John's wort, R32). So about 16 of 23 model-written narrations are clean.

## Reading

* The layer protects what the paper's design protects: tiers, absence phrasings and forbidden wording passed in every run.
* Faithfulness of passage narrations is not reached by this generator with a lexical filter. Each round of fixes removed the failure
  types it targeted, and a new set showed new ones (a swapped drug name, flattened label tables).
* R1 and R2 cannot be decided until the person has rated the sheet.
