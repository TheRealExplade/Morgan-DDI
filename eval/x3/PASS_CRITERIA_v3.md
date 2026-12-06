# X3 explanation-layer evaluation v3: protocol and pass criteria

Written **before** the v3 test set was built and before any v3 result existed. v1 and v2 (`PASS_CRITERIA.md`, `PASS_CRITERIA_v2.md`,
`results/x3_eval.md`, `results/x3_eval_v2.md`) stay as they are. This file is hashed into `PASS_CRITERIA_v3.sha256` before
`scripts/build_x3_testset_v3.py` runs.

## Why there is a v3

After v2, a multi-drug QA of the live app (`eval/qa_multidrug/QA_REPORT.md`) found problems, and the system was changed again, using the
v1, v2 and QA reports as development data (v2 code kept in `eval/x3/code_v2/`):

* Narration (`ddiplus.ground.check_narration`): a rewrite carrying management-advice wording falls back to the verbatim quote (project
  rule: advice only verbatim); numbered or all-capitals label headings are rejected; a rewrite must be carried by one passage sentence or
  two adjacent ones (no joining of distant statements).
* Selection (`ddiplus.literature.select`): when label chunks would fill every slot, the best Stockley's passage for the pair takes the last one.
* Report (`ddiplus.analyse`, `ddiplus.digest`): opposite-direction findings for one victim carry a note; intended framing is applied per
  pair in the summary (a risk pair grouped with an intended pair was called intended); an app-layer list
  (`ddiplus/curated/intended_supplement.csv`, awaiting human review) frames ritonavir boosting of five protease inhibitors as intended.
* Names: exact international/US name equivalents (paracetamol = acetaminophen, ...) and combination products (co-trimoxazole asks for
  its ingredients).

## Changes to the measures, decided now, before v3 data (disclosed: motivated by the v2 results)

1. **R2 is redefined.** v2 sampled chunks naming both drugs that were *not shown*; 18 of its 40 were returned by the retriever and only cut by
   the three-passage cap. v3 samples only chunks that name both drugs and that the retriever's rules did **not return** (rejected). This is
   what R2 was meant to measure.
2. **The judge does not decide R1 or R2.** On v2 the judge marked every passage naming both drugs RELEVANT, including incidental ones. R1 and
   R2 judge figures are still computed and reported, labelled as not usable for a verdict; the verdict on R1 and R2 is the person's
   (rater sheet). Until then R1 and R2 are reported as "pending".
3. Everything else is as in v2: same definitions, same judge model `medgemma:4b-it-q4_K_M` (temperature 0, seed 0, same prompts),
   P4 re-runs the filter that gates each sentence (now the v3 `check_narration`), v1 recall and strict precision kept for continuity.

## Test set v3 (frozen before running)

* 50 two-drug reports, same strata and quotas as v1/v2: S1 documented 14, S2 rule-derived mechanism 12, S3 class-level 12, S4 no evidence 12.
* Same 100-drug pool and engine-only stratum definitions; seed `20261208`.
* Excluded: the 813 Stockley's pairs, all v1 and v2 pairs, and every pair inside a QA list (`eval/qa_multidrug/expected.py`).
* S3 candidates: the unused hand-listed v1/v2 candidates plus a new list written from pharmacology before any v3 retrieval ran.
* `eval/x3/testset_v3.csv` hashed into `testset_v3.sha256`; the harness refuses to run if it or this file changed.

## Pass criteria (same thresholds as v2)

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
| R1 | Relevance precision of shown passages (person) | ≥ 80% | < 60% |
| R2 | Relevant share of rule-rejected both-name chunks (person) | ≤ 20% | > 40% |
| P11 | Fallback frequency | reported | — |
| P12 | Person–judge agreement on the hand-checked sentences | ≥ 80% | — |

P7 and P8 are judge-model estimates until a person has rated; the paper labels them so. A criterion that fails is reported as failed.

## Rules for running

* One run. No tuning on these 50 reports. A harness bug (not a system bug) is fixed and the run repeated in full; both runs reported.
* If the system code changes after the run, a v4 set is built; v3 results stay as they are.
* Stockley's and DrugBank text stay out of every committed artefact. Records and rater sheets go under `data/` (local only).
