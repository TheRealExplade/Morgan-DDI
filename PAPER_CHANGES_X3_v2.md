# Paper changes for X3 v2 (adds to PAPER_CHANGES_X3.md)

v1 stays in the paper as run. v2 is a second, separate test of a changed system on 50 new reports. Report both.
Sources: `results/x3_eval_v2.md`, `results/x3_eval_v2.json`, `eval/x3/PASS_CRITERIA_v2.md`.

## 1. What changed in the system between v1 and v2 (Section IX)

Developed on the v1 reports, so v1 is not a test of these changes:

* **Narration filter.** On top of the lexical check, a narration is rejected if it:
  - is a heading, citation line or title with no verb;
  - is a pair-level narration that does not name both drugs;
  - flips the negation of the passage sentence it rests on.
* **Narration attempts.** Bibliography passages are never narrated, and the model gets 3 attempts instead of 1.
* **Retriever bugs fixed.** Class monograph titles with hyphens never matched ("Calcium-channel blockers"), and "X and related Y" titles were split wrongly.
* **Off-pair monographs removed.** A monograph about a third drug or class is no longer shown just because it mentions both drugs.
* **Ranking and selection.** Class monographs that cover both drugs rank above incidental mentions, and passages that name both drugs are preferred when choosing what to show.

## 2. v2 protocol (Section IX)

* **Test set.** 50 new two-drug reports, frozen and hashed before the run, with the same strata and quotas as v1. None of them is among the 813 Stockley's pairs or the 50 v1 pairs.
* **Criteria.** Written and hashed before the set existed. The narration and safety criteria are the same as v1.
* **Retrieval measures replaced. The paper must disclose that this change was motivated by the v1 results.**
  - v1 recall counted every chunk naming both drugs as relevant. On v1, all 81 misses were mentions inside monographs about other pairs, so a more correct retriever scores lower.
  - v1 strict precision counted correct class-level monographs as wrong.
  - v2 uses R1, the relevance precision of shown passages (pass ≥80%, hard fail <60%), and R2, the share of excluded chunks that are relevant (pass ≤20%, hard fail >40%). Both are judged by a person.
  - The v1 measures are still reported for continuity.

## 3. v2 results (Table XI, new column or new table)

| Measure | v1 | v2 |
|---|---|---|
| Unsupported-claim rate, LLM-written (judge) | 5/166 = 3.0% (fail) | 0/153 = 0.0% (pass) |
| Narration support, LLM-written (judge) | 21/26 = 80.8% (hard fail) | 14/14 = 100% (pass; n = 14) |
| Narrations falling back to the quote | 21/47 = 44.7% | 35/49 = 71.4% |
| Absence phrasings verbatim / forbidden / tier violations | 60/60, 0, 0 | 57/57, 0, 0 |
| Quote containment; cite resolution | 7/7; 695/695 | 7/7; 707/707 |
| R1 relevance precision of shown passages (judge) | – | 57/81 = 70.4% (fail) — judge not valid, see below |
| R2 relevant share of excluded chunks (judge) | – | 36/40 = 90% (hard fail) — judge not valid; measure flawed |
| v1 recall; strict precision (continuity) | 0.533; 0.520 | 0.513; 0.481 |
| Reports with a shown passage | 25/50 | 27/50 |

## 4. How to word the v2 result (honest version)

* **Unsupported claims are down.** The narration changes removed the judged unsupported claims, 0 of 153 against 5 of 166.
* **Most narrations now fall back to the verbatim quote.** 71% did, so P8 rests on only 14 model-written sentences. Say so: the layer is safer and more often inert.
* **R1 and R2 cannot be read from the judge.** It marked every passage naming both drugs as relevant, including incidental ones such as "Zinc sulphate + Calcium compounds" for aspirin + codeine. Report them as failed under the pre-registered rule, and say the person's ratings decide them.
* **R2's definition was flawed. State it as a limitation.** It sampled chunks not *shown*, so 18 of the 40 sampled chunks are just further sections cut by the 3-passage cap, not exclusions by the rules.
* **A ranking problem was found on the v2 set and not fixed.** In 5 reports, FDA label chunks filled all three slots and pushed out the exact Stockley's monograph. Fixing it would need a v3 set.
* **Coverage is still limited.** 23 of 50 reports show no passage, because there is no pair-level or class-level monograph in the index.

## 5. Still pending

* **Person's ratings of the v2 sheet.** The bundle is `x3_rater_bundle_v2/`; merge with `scripts/merge_rater_bundle_v2.py`. These replace the judge figures for P7, P8, R1 and R2 and give P12.
* **Earlier pending items** from PAPER_CHANGES_X3.md are unchanged: the v1 rater sheet and the DrugBank 60-route check.
