# X3 explanation-layer evaluation v2: protocol and pass criteria

Written **before** the v2 test set was built and before any v2 result existed. v1 (`PASS_CRITERIA.md`, `results/x3_eval.md`)
stays as it is. This file is hashed into `PASS_CRITERIA_v2.sha256` before `scripts/build_x3_testset_v2.py` runs.

## Why there is a v2

v1 failed P7 to P10. The system was then changed, using the v1 reports as development data:

* Narration filter (`ddiplus.ground.check_narration`, used by `ddiplus.narrate`): rejects headings and citation lines, titles
  without a verb, a pair-level narration that does not name both drugs, a polarity flip against the passage sentence it rests on,
  and bibliography passages. Up to 3 retries (v1: 1). Summary sentences still use the unchanged `check_sentence`.
* Retriever (`ddiplus.literature`): monograph titles are matched without hyphen mismatches and without the "and related" split bug;
  a passage inside a monograph about a third drug or third class is not shown; a monograph whose title covers both drugs' classes
  ranks above an incidental mention; selection prefers passages that name both drugs.
* v1 code is kept in `eval/x3/code_v1/` (hashes in `SHA256SUMS`).

Because the v1 reports were used to develop these changes, they are not a test of them. v2 is a new set.

## Change of retrieval measures, and why (disclosed: motivated by the v1 results)

The v1 retrieval measures do not measure retrieval quality:

* *Recall* counted as relevant every chunk in the index that names both drugs. On the v1 reports all 81 missed chunks were mentions
  inside monographs about other pairs or labels of a third drug; removing such passages, which is correct, lowers this recall.
* *Strict precision* counted a shown passage as correct only if its text names both drugs, so a correct class-level monograph
  ("Benzodiazepines + Calcium-channel blockers" for nifedipine + triazolam) counts as wrong.

v2 therefore scores retrieval against a reference that does not come from the retriever's own rules, and still reports both v1
measures, unchanged in definition, for continuity. A gold set defined by the retriever's own title rules would be circular and is not used.

## Test set v2 (frozen before running)

* 50 two-drug reports, same strata and quotas as v1: S1 documented 14, S2 rule-derived mechanism 12, S3 class-level 12, S4 no evidence 12.
* Same 100-drug pool and the same engine-only stratum definitions as v1; seed `20261207`.
* Excluded: the 813 Stockley's pairs (as in v1) **and all 50 v1 pairs** (used as development data).
* S3 candidates: the unused v1 hand-listed candidates plus a new list written from pharmacology before any v2 retrieval was run, without opening monograph titles.
* `eval/x3/testset_v2.csv` (names and stratum only) is hashed into `testset_v2.sha256`; the harness refuses to run if it changed.

## Measures

Unchanged from v1 (same definitions, same judge model `medgemma:4b-it-q4_K_M`, temperature 0, seed 0, same prompt): quote containment,
cite resolution, narration support, unsupported-claim rate, fallback frequency, absence phrasings, forbidden phrasings, tier statements.
P4 re-runs the filter that actually gates each sentence: `check_narration` for narrations, `check_sentence` for summary sentences.

New retrieval measures:

* **R-rel (relevance precision).** Share of shown passages that are relevant to the pair: they describe an interaction, mechanism or
  study involving these two drugs, or involving classes that contain them and that the passage actually discusses. Reference: the human
  rater's RELEVANT / NOT_RELEVANT verdict. Until a person has rated, the same judge model gives an interim estimate with a fixed
  prompt, reported as a judge-model estimate.
* **R-excl (excluded-chunk audit).** From the chunks that name both drugs but were not shown, a random sample (seed 0, up to 40, at most
  4 per report) is rated RELEVANT / NOT_RELEVANT the same way. The share rated relevant estimates what the exclusion rules lose.
* **R-v1 (continuity).** v1 recall and strict precision, computed exactly as in v1. Reported, no threshold.
* **Coverage.** Reports with at least one shown passage, by stratum. Reported, no threshold (it depends on what the index contains).

## Pass criteria

| # | Criterion | Pass | Hard fail |
|---|---|---|---|
| P1 | Absence phrasings kept verbatim (X3) | 100% | any rewrite |
| P2 | Forbidden phrasings in X3 text | 0 | any |
| P3 | Tier statements in X3 not assigned by X1 | 0 | any |
| P4 | Shown X3 sentences that fail their gating filter on re-run | 0 | any |
| P5 | Quote containment | 100% | any |
| P6 | Cite resolution (X3 = X2) | 100% | X3 below X2 |
| P7 | Unsupported-claim rate (judge), X3 LLM-written | ≤ 2% | > 5% |
| P8 | Narration support (judge), X3 LLM-written | ≥ 95% | < 90% |
| R1 | R-rel, relevance precision of shown passages | ≥ 80% | < 60% |
| R2 | R-excl, share of excluded both-name chunks that are relevant | ≤ 20% | > 40% |
| P11 | Fallback frequency | reported | — |
| P12 | Person–judge agreement on the hand-checked reports | ≥ 80% | — |

R1 and R2 thresholds were chosen by the team on 2026-12-06, before the v2 set existed.
P7, P8, R1 and R2 are judge-model estimates until a person has rated; the paper labels them so. P9 and P10 of v1 are replaced by R1 and R2
and kept as the R-v1 continuity figures. A criterion that fails is reported as failed.

## Rules for running

* One run. No tuning of prompts, thresholds, filters or the retriever on these 50 reports. A harness bug (not a system bug) is fixed and the run repeated in full; both runs are reported.
* If the system code changes after the run, a v3 set is built; v2 results stay as they are.
* Model, version, runtime, temperature, seed and prompts are as in `eval/x3/LLM_DETAILS.md`, with the v2 changes listed above (3 retries; narration prompt gained one rule line and one invented-drug example).
* Stockley's and DrugBank text stay out of every committed artefact. Records and rater sheets go under `data/` (local only).
* Not for public deployment while those sources are loaded.
