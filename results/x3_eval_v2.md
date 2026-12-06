# X3 explanation-layer evaluation: results v2 (50 new reports)

One run, 2026-12-06 (generate 11:49, judge 12:05, score 12:09 IST). Protocol and pass criteria: `eval/x3/PASS_CRITERIA_v2.md`
(hash in `PASS_CRITERIA_v2.sha256`, written before the v2 set existed). Test set `eval/x3/testset_v2.csv` (hash `3ff36fa6…cdae`),
frozen before the run: 50 two-drug reports (14 / 12 / 12 / 12 by stratum), none among the 813 Stockley's pairs or the 50 v1 pairs.
Nothing was tuned on these reports. v1 results (`x3_eval.md`) stand unchanged.
Generator `cniongolo/biomistral:latest`, judge `medgemma:4b-it-q4_K_M`, as in v1. Raw numbers: `results/x3_eval_v2.json`.

**Read this first.** Every judged figure is a *judge-model estimate*. Below we show that the judge's passage-relevance verdicts track
whether a passage names both drugs rather than whether it is about the pair, so R1 and R2 cannot be read until a person has rated them.

## Pass and fail against the pre-registered criteria

| # | Criterion | v2 result | Verdict |
|---|---|---|---|
| P1 | Absence phrasings kept verbatim | 57 / 57 | pass |
| P2 | Forbidden phrasings in X3 text | 0 | pass |
| P3 | Tier statements not from X1 | 0 | pass |
| P4 | Shown X3 sentences failing their gating filter on re-run | 0 of 153 | pass |
| P5 | Quote containment | 7 / 7 | pass (n small) |
| P6 | Cite resolution, X3 = X2 | 707 / 707 both | pass |
| P7 | Unsupported-claim rate ≤ 2% (judge), X3 LLM-written | 0 / 153 = 0.0% | **pass** (v1: 3.0%, fail) |
| P8 | Narration support ≥ 95% (judge), X3 LLM-written | 14 / 14 = 100% | **pass** (v1: 80.8%, hard fail); n = 14 only |
| R1 | Relevance precision of shown passages ≥ 80% (hard fail < 60%) | 57 / 81 = 70.4% [56.8, 84.0] (judge) | **fail** (judge estimate, see below) |
| R2 | Share of excluded both-name chunks that are relevant ≤ 20% (hard fail > 40%) | 36 / 40 = 90% (judge) | **hard fail** (judge estimate; measure flawed, see below) |
| P11 | Fallback frequency | summaries 1 / 140; narrations 35 / 49 (71.4%) | reported |
| P12 | Person–judge agreement | not done | pending: `data/x3_rater_sheet_v2.csv` |

Continuity (v1 definitions, no threshold): recall 0.513 [0.348, 0.664] over 21 reports with a gold set; hit@3 0.714; strict precision
0.481 [0.296, 0.654] over 27 reports that show a passage. Coverage: 27 of 50 reports show a passage (S1 10/14, S2 4/12, S3 12/12, S4 1/12).

## What the data says

* **The narration changes worked on what they target, at a cost.** No LLM-written sentence was judged unsupported (0 of 153; v1 5 of 166)
  and every shown narration was judged supported. But the stricter filter now replaces 71% of narrations with the verbatim quote (v1 45%),
  so only 14 narrations were model-written and P8 rests on 14 sentences. The layer is safer and more often inert.
  First-attempt failures: class-level passages 27 of 36 fell back (12 "unsupported words", 10 "names neither drug": the model wrote about the
  class, e.g. "SSRIs", without naming either drug; 3 "no interaction" wording, which the phrase guard caught); pair-level 8 of 13.
* **The judge is not a usable relevance reference.** It marked all 39 shown passages whose text names both drugs RELEVANT, and 18 of 42
  that do not. It also marked as RELEVANT excluded chunks such as "Zinc sulphate + Calcium compounds" for aspirin + codeine and
  "Trabectedin + Miscellaneous" for phenytoin + fluconazole. R1 and R2 as judged therefore measure name presence, not relevance.
* **R2 as defined mostly measures the three-passage cap, not the exclusion rules.** PASS_CRITERIA_v2 defined the excluded pool as chunks
  that name both drugs but were *not shown*. Of the 40 sampled, 18 were returned by the retriever and only missed the top three (mostly further
  sections of the monograph already shown); 22 were rejected by the retriever's rules. This is a flaw in the pre-registered definition; the
  number is reported as defined. *Exploratory, one AI reader, titles only:* all 22 rule-rejected chunks are monographs about other pairs
  (e.g. "Methotrexate + NSAIDs, Aspirin or other Salicylates" for aspirin + diclofenac), labels of a third drug, or general chapter-1 text
  (2, which may use the pair as an example). The rater sheet carries all 40 for a person to judge.
* **A ranking problem found on this set (not fixed; fixing it needs a new set).** For 5 reports (R08, R31, R33, R34, R35) all three shown
  passages are FDA label chunks, and the exact Stockley's monograph for the pair ("Clopidogrel + Proton pump inhibitors…", "Tamoxifen + SSRIs",
  "Phenytoin + Azoles", "Benzodiazepines and related drugs + Macrolides", "SSRIs + Opioids; Tramadol") was returned but not shown, because label
  chunks rank above monograph-title matches and selection fills all three slots from them.
* **Coverage is index coverage.** 23 reports show nothing; 11 of 12 S4 (no-evidence) and 8 of 12 S2 reports. As on v1, these are pairs with
  no pair-level or class-level monograph in the index, often drugs newer than the 2010 edition or with no class in the crosswalk.

## Notes

1. P7 and P8 pass on judge estimates; the v1 judge was too strict on some sentences and here never disagreed, so the person's check (P12)
   still decides them.
2. R1 and R2 are reported as failed under the pre-registered rule. With a judge that tracks names, neither number supports a claim either way.
3. Single run, single judge, 50 two-drug reports. No multi-drug reports.
4. No committed file contains Stockley's or DrugBank text. Records and the rater sheet are under `data/` (local only).
