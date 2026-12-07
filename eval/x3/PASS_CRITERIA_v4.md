# X3 explanation-layer evaluation v4: protocol and pass criteria

Written **before** the v4 test set was built and before any v4 result existed. v1-v3 stay as they are. Hashed into
`PASS_CRITERIA_v4.sha256` before `scripts/build_x3_testset_v4.py` runs. Thresholds are IDENTICAL to v3 (same P1-P12, R1, R2).

## What changed since run 3 (v3), disclosed up front
1. **Narration guard (`ddiplus.ground`).** A rewrite is refused (verbatim quote instead) when its passage contains a flattened
   label-table "Examples <drugs>" cell and the rewrite names a CYP enzyme or a drug from that cell. Cause: v3 row 162 (tramadol +
   paroxetine), where the CYP2D6 row's examples were glued to the next (CYP3A4) row by the openFDA table flattening. Affects 5 label
   files (alprazolam, estradiol, flibanserin, mycophenolate mofetil, tramadol; 11 cells).
2. **One pipeline (`ddiplus.pipeline.run`).** Engine -> retrieval -> LLM in one call, with a final `enforce_engine_only` pass. The
   eval harness still calls the same components as v3; the pipeline wrapper adds only the post-check. No engine tier or rule changed.
3. **One relevance rule for the person's R1/R2 ratings, both sheets:** RELEVANT only if the passage names both drugs or the exact
   class of both.
4. **Drug pool enlarged** (v3's S2 stratum ran out at 10/12): extra drugs listed in the builder. Disclosed as a design change.
5. Same models and prompts: generator `cniongolo/biomistral:latest`, judge `medgemma:4b-it-q4_K_M`, temperature 0, seed 0.
6. v3 harness bugs fixed earlier (set size not hard-coded) are kept.

## Test set v4 (frozen before running)

* about 50 two-drug reports, same strata and quotas as v1/v2: S1 documented 14, S2 rule-derived mechanism 12, S3 class-level 12, S4 no evidence 12.
* Same 100-drug pool and engine-only stratum definitions; seed `20261209`.
* Excluded: the 813 Stockley's pairs, all v1, v2 and v3 pairs, and every pair inside a QA list (`eval/qa_multidrug/expected.py`).
* S3 candidates: the unused hand-listed v1/v2 candidates plus a new list written from pharmacology before any v4 retrieval ran.
* `eval/x3/testset_v4.csv` hashed into `testset_v4.sha256`; the harness refuses to run if it or this file changed.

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
* If the system code changes after the run, a v4 set is built; v4 results stay as they are.
* Stockley's and DrugBank text stay out of every committed artefact. Records and rater sheets go under `data/` (local only).
