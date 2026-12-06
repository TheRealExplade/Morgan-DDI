# Paper changes for X3 v3 (adds to PAPER_CHANGES_X3.md and PAPER_CHANGES_X3_v2.md)

**This file supersedes the wording section (§4) of PAPER_CHANGES_X3_v2.md**: v2's "the narration changes removed the judged unsupported claims" did not replicate on v3.

v1 and v2 stay in the paper as run. v3 is a third, separate test, of a system changed again after a multi-drug QA, on 48 new reports.
Sources: `results/x3_eval_v3.md`, `results/x3_eval_v3.json`, `eval/x3/PASS_CRITERIA_v3.md`, `eval/qa_multidrug/QA_REPORT.md`.

## 1. What changed between v2 and v3 (Section IX)

The changes were developed on the v1, v2 and QA reports.

* **Narration.**
  - Advice and dose-change wording always falls back to the verbatim quote.
  - Numbered and all-capitals label headings are rejected.
  - A rewrite must be carried by one passage sentence or two adjacent ones.
  - A class-level rewrite must name both drugs, the other by name or by a class that contains it.
* **Passage selection.** When label chunks would fill every slot, the book's passage for the pair takes the last slot.
* **Report.**
  - Opposite-direction findings for one drug carry a note.
  - Intended framing is now applied per pair. Before, a risk pair grouped with an intended pair was called intended in the summary.
  - Ritonavir boosting of five protease inhibitors is framed as intended, from an app-layer list that cites Stockley's p.987. That list is awaiting human review; the paper's curated file is unchanged.
* **Names.**
  - International and US names of the same drug are treated as one (paracetamol = acetaminophen, etc.).
  - Combination products ask for their ingredients.

## 2. v3 protocol (Section IX)

* **Criteria.** Written and hashed before the set existed, with the same thresholds as v2. Two corrections were decided before any v3 data and must be disclosed as motivated by v2:
  - R2 now samples only chunks the retriever's rules rejected. v2's definition also counted chunks cut by the 3-passage cap.
  - The judge no longer decides R1 or R2, because on v2 it tracked drug-name presence. The person's ratings decide them.
* **Test set.** 48 two-drug reports, none among the 813 Stockley's pairs, the v1 or v2 pairs, or any QA pair.
* **Deviations, both to report.**
  - The S2 stratum reached 10 of 12 because the drug pool ran out.
  - A harness bug (a check hard-coded to 50 reports) stopped scoring, so the whole run was repeated. Both runs gave identical outputs.

## 3. v3 results (Table XI: add a column, or a v1/v2/v3 table)

| Measure | v1 | v2 | v3 |
|---|---|---|---|
| Unsupported claims, LLM-written (judge) | 5/166 = 3.0% fail | 0/153 = 0.0% pass | 4/152 = 2.6% fail |
| Narration support, LLM-written (judge) | 21/26 = 80.8% hard fail | 14/14 = 100% pass | 19/23 = 82.6% hard fail |
| Summary sentences judged supported | 140/140 | 139/139 | 129/129 |
| Narrations falling back to the quote | 44.7% | 71.4% | 57.4% |
| Absence verbatim / forbidden / tier violations | 60/60, 0, 0 | 57/57, 0, 0 | 56/56, 0, 0 |
| Quote containment; cite resolution | 7/7; 695/695 | 7/7; 707/707 | 8/8; 665/665 |
| Strict precision (continuity) | 0.520 | 0.481 | 0.644 |
| Recall (continuity) | 0.533 | 0.513 | 0.442 |
| Reports with a shown passage | 25/50 | 27/50 | 29/48 |
| R1 / R2 (person) | – | pending | pending |

## 4. How to word it (honest version)

* **Safety checks held in all three runs.** No tier was invented, no absence phrasing was rewritten, and no forbidden wording appeared.
* **Summary rewrites were judged supported in all three runs**, 408 of 408 sentences in total.
* **Passage narrations did not reach the faithfulness criteria.**
  - Each round of fixes removed the failure types it targeted.
  - Each new frozen set showed new ones. On v3 these were a swapped drug name (the passage said midazolam, the rewrite said triazolam), a flattened label table that made paroxetine a "CYP3A4 inhibitor", and an overstated case count.
  - The v2 pass did not replicate. It rested on 14 sentences.
* **Main conclusion for Section IX.** A 7B generator behind a lexical filter keeps the tiers and absence phrasings safe, but it does not make passage narrations faithful enough. The verbatim quote (X2) remains the reliable option.
* **R1 and R2 cannot be read from the judge**, which tracks drug names. They wait for the person's ratings.

## 5. Still pending

* **Person's ratings, in this order of priority:**
  1. the v3 sheet (213 rows; it describes the current system);
  2. the v1 sheet (114 rows; the original commitment, P12);
  3. the v2 sheet (206 rows; optional).

  Use `for_rater/` in `x3_handoff_v3.zip` and merge with `scripts/merge_rater_bundle_v3.py`.
* **Known bug, not fixed.** Sentence splitting breaks at abbreviations such as "St." (St John's wort). It affects narrations and verbatim quotes alike.
* **Pharmacology review of the PD flag sheet and the boosting list.** These are in `for_pharmacology_reviewer/`.
* **Earlier pending items** are unchanged: the v1 and v2 rater sheets and the DrugBank 60-route check.
