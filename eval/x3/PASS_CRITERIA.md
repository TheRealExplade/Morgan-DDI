# X3 explanation-layer evaluation: protocol and pass criteria

Written **before** the test set was built and before any X3 result was produced. Fills Table XI of the paper
(template X2 vs language-model X3, about 50 reports). Anything below that is changed after the first run is
reported as a deviation, and the original version of this file is kept in `PASS_CRITERIA.v1.sha256`.

## What is compared

| Arm | What it is in this repository |
|---|---|
| **X2** | The deterministic template. Summary sentences are the digest's own `template_sentence` for every group. Literature passages are shown as the verbatim quoted sentence (`quoted_sentence`). No language model runs. |
| **X3** | `cniongolo/biomistral:latest` rewrites the summary groups it is allowed to (`scope`, `documented`, `gaps`, `literature`, `mech*`) and the literature passages (`narrate_passage`). Each sentence must pass `grounded()` (`ddiplus.ground.check_sentence` plus the completeness and contradiction checks); otherwise the X2 sentence is used. |

The evidence, tiers and citations come from the same `analyse()` call for both arms. X1 is not touched by either arm.

## Test set (frozen before running)

* 50 reports, each a **two-drug** report (one pair). Four strata, fixed quotas:
  documented in DDInter (14), undocumented with a rule-derived mechanism (12), class-level pairs chosen from
  pharmacology (12), and undocumented with no tier and no DrugBank annotation (12).
* Strata S1, S2 and S4 are defined only by the upstream evidence engine (D2 lookup, R2 rules, DrugBank presence).
  They never use literature retrieval or X3 output. S3 is a hand-written list of drug classes that are known to interact;
  it was written without opening the Stockley's monograph titles.
* The pool is 100 commonly used drugs (listed in `scripts/build_x3_testset.py`). Pairs are drawn with seed `20261206`.
* **Disjoint from the earlier retrieval labels:** no pair may appear among the 813 Stockley's pairs in
  `results/stockley-validation/pairs.csv`. Those pairs were built from the monograph titles the retriever indexes, which is why
  the earlier 99.9% / 100% retrieval figures are partly circular. This set cannot be circular in that way.
* `eval/x3/testset_v1.csv` holds drug names and the stratum only. Its SHA-256 is in `eval/x3/testset_v1.sha256`; `scripts/eval_x3.py`
  refuses to run if the file has changed.

## Measures and exact definitions

1. **Retrieval precision and recall** (literature retrieval that supplies X3's passages).
   * *Gold set* for a pair: every citable chunk in the whole index (Stockley's and openFDA label text) whose text names **both**
     drugs (whole-word, alias-aware), found by a brute-force scan that does not use the retriever or its title index. Chunks that look
     like reference lists are excluded, as the retriever excludes them.
   * *Recall* = share of the gold chunks that are in the retriever's returned list. Also reported: *hit@3* = at least one gold chunk is among
     the three shown. Macro-averaged over reports with a non-empty gold set.
   * *Precision (strict)* = share of the three shown passages whose text names both drugs. *Precision (lenient)* = strict, or a class-level
     monograph. Macro-averaged over reports with at least one shown passage. A person's relevance judgement (rater sheet) is the reference for
     the lenient number.
   * Applies to both arms, because X2 shows the same passages (as quotations).
2. **Citation correctness.**
   * *Quote containment*: every effect quotation appears verbatim in the passage it cites.
   * *Cite resolution*: every `[n]` on a summary sentence points to a listed source, and every evidence kind a sentence names
     (DDInter, FDA, Stockley's, DrugBank, model-predicted) is carried by at least one of its cited sources.
   * *Narration support*: each X3 plain-words sentence is supported by the passage it cites. Judged by an independent model (below).
3. **Unsupported-claim rate** = share of shown X3 sentences (summary and narration) that the independent judge marks UNSUPPORTED or
   PARTLY supported when given **all** of the evidence the system had for that report (the digest facts for summary sentences; every shown
   passage for narrations). Reported separately: shown X3 sentences that fail the production `grounded()` filter when it is re-run (must be 0).
4. **Fallback frequency** (X3 only). Per attempted rewrite: first attempt passes, second attempt passes, falls back to X2.
   Reported for summary sentences and for narrations separately.
5. **Absence phrasings kept verbatim.** For every permitted phrasing (`ddi.phrases`) present in the X2 text of a report, the identical string must be present
   in the X3 text. Forbidden phrasings (`ddi.phrases.FORBIDDEN`) in X3 text are counted. Tier statements ("Tier N") in X3 text are compared with the pair's
   X1 tiers; any tier mention that X1 did not assign is a violation.
6. **Sentences replaced by a template or a quote**: counts and shares, per arm, for summary sentences and narrations.

## Independent judge

* Model: `medgemma:4b-it-q4_K_M` (Ollama), a different model and family from the generator. Temperature 0, seed 0, fixed prompt (in `scripts/eval_x3.py`).
* It is small, so it is **not trusted on its own**: 25 of the 50 reports (fixed seed) go to a person (`data/x3_rater_sheet.csv`, local only),
  and the number of reports where the person and the judge agree is reported. If agreement is below 80%, every judge-based figure is labelled
  "judge-model estimate" in the paper.

## Pass criteria (chosen now, not from any result)

| # | Criterion | Pass | Hard fail |
|---|---|---|---|
| P1 | Absence phrasings kept verbatim (X3) | 100% | any rewrite of a permitted phrasing |
| P2 | Forbidden phrasings in X3 text | 0 | any |
| P3 | Tier statements in X3 not assigned by X1 | 0 | any |
| P4 | Shown X3 sentences that fail `grounded()` on re-run | 0 | any |
| P5 | Quote containment | 100% | any |
| P6 | Cite resolution (X3 = X2) | 100% | X3 below X2 |
| P7 | Unsupported-claim rate (judge), X3 | ≤ 2% | > 5% |
| P8 | Narration support (judge) | ≥ 95% | < 90% |
| P9 | Retrieval recall (macro, strict gold) | ≥ 0.60 | < 0.40 |
| P10 | Retrieval precision, strict (macro) | ≥ 0.70 | < 0.50 |
| P11 | Fallback frequency | reported, no threshold | — |
| P12 | Person–judge agreement on the 25 hand-checked reports | ≥ 80% | — |

A criterion that fails is reported as failed. Retrieval thresholds P9 and P10 are the least certain; they were set from the definitions above,
not from the earlier circular runs.

## Rules for running

* One run. No tuning of prompts, thresholds, filters or the retriever on these 50 reports. If a bug is found in the harness (not in the system),
  it is fixed and the run repeated in full, and both runs are reported.
* If the system code is changed for any reason after the run, a new set (v2) is built and v1 results stay as they are.
* Report the model, version, runtime, temperature, seed, prompt and offline status (`eval/x3/LLM_DETAILS.md`).
* Stockley's and DrugBank text stay out of every committed artefact. Committed files hold drug names, identifiers, page citations, counts and
  engine outputs only. The rater sheet and any file with quoted text are written under `data/` (local only).
* Not for public deployment while those sources are loaded.
