# Message to send (X3 evaluation, v1)

Results are in. Short version first, then what is where, then what is not done.

**Bottom line.** Summary rewriting is clean. Plain-words narration of literature passages is not good enough, and it fails the pass criteria we stated beforehand.

| Measure (50 reports) | Template X2 | Language-model X3 |
|---|---|---|
| Retrieval recall (strict gold), macro | 0.533 [0.40, 0.67] | same passages |
| Retrieval precision (strict), macro | 0.520 [0.36, 0.68] | same passages |
| Citation correctness: quotes verbatim in the passage | 7 / 7 | 7 / 7 |
| Citation correctness: every `[n]` resolves, kinds match | 695 / 695 | 695 / 695 |
| Plain-words sentences supported by the cited passage (judge) | 46 / 47 (quotes) | **21 / 26 = 80.8%** |
| Unsupported-claim rate (judge) | 1 / 188 = 0.5% | **5 / 166 = 3.0%** [1.1, 5.4] |
| Fallback, summary sentences | – | 1 of 141 replaced by template (0.7%) |
| Fallback, plain-words narrations | – | 21 of 47 replaced by the verbatim quote (44.7%) |
| Absence phrasings kept verbatim | 60 / 60 | 60 / 60 |
| Forbidden phrasings / tier statements not from X1 | 0 / 0 | 0 / 0 |

Against the criteria in `eval/x3/PASS_CRITERIA.md`: pass on P1 to P6 (absence, forbidden, tiers, grounded() re-run, quotes, cites). **Fail** on P7 (unsupported 3.0% vs 2%), P9 (recall 0.53 vs 0.60), P10 (precision 0.52 vs 0.70). **Hard fail** on P8 (narration support 80.8%, limit 90%). P12 (second rater) is not done.

**Please read these caveats before using any number in the paper.**
1. Every supported / unsupported figure is a **judge-model estimate** (MedGemma 4B, a different model from the generator). It has not been checked by a person. The judge looks too strict on at least two of the five sentences it flagged, and it marked one verbatim quote as unsupported, so it has a false-negative floor of about 2%.
2. In my own reading, of the 5 flagged sentences: 2 are real faithfulness failures that the lexical `grounded()` filter let through (a sentence that turns "do not appear to alter" into "may slightly increase", and a copied markdown heading that is not a claim), 1 is a passage-selection problem (a sentence about the wrong pair), 2 are doubtful. That reading is one person's and is not a rater.
3. 25 of the 50 reports show no literature passage at all (index coverage), so the narration measures rest on 47 passages, and only 26 of those were rewritten by the model. Intervals are wide.
4. Retrieval recall uses a strict gold set: any chunk in the whole index that names both drugs. That counts incidental mentions the retriever excludes on purpose, so it is pessimistic. The "lenient" precision came out 1.000 and means nothing (every shown passage is pair-level or class-level by construction). The reference for precision is the person's relevance column in the rater sheet.
5. X2 in this code is the template summary plus verbatim quoted passages. X3 rewrites the opening summary groups and the literature passages. It does **not** rewrite the per-finding explanation template. Section IX of the paper says X3 rewrites "the explanation over rule citations and drug summaries", so please check that wording.

**How it was run (so it is trustworthy).**
- `PASS_CRITERIA.md` (hash `3fddaeec…1291`) was written before the test set existed. `testset_v1.csv` (hash `f332b4f6…bbe9`) was frozen before any result, and the script refuses to run if it changes. No tuning on the 50. One run.
- The 50 are two-drug reports from a 100-drug pool: 14 documented, 12 with a rule-derived mechanism, 12 class-level (hand-listed from pharmacology without opening monograph titles), 12 with no tier and no DrugBank annotation. None of the pairs is among the 813 Stockley's pairs, which removes the monograph-title circularity.
- LLM: `cniongolo/biomistral:latest`, 7B Q4_K_M, Ollama 0.40.16, local and offline, temperature 0 then 0.35 on the one retry, seed = attempt number, prompts in `LLM_DETAILS.md`.
- Re-run of the earlier retrieval numbers on the cleaned index: **identical**, because the fake snippets were never in those labels. They are still labelled by Stockley's monograph titles, so they are still circular. Do not cite them as independent.

**Fixed along the way.**
- In the live app, the exact-name search silently returned nothing, because the web server runs each request on its own thread and the database connection was not thread-safe. Retrieval was degraded in the app (for aspirin × warfarin: 4 pair-level passages and no label text, instead of 24). Scripts ran on the main thread, so earlier evaluation numbers were not affected. Fixed, with a regression test.
- Your context notes: the swapped-gene question is answered in the earlier message (raw DrugBank says aspirin induces CYP2C19 and warfarin induces CYP2C9; the report matches the raw file). Aspirin × warfarin is regenerated with the correct Stockley's monograph (p.443) first and no fake snippets. The 94.4% / 93.2% and 89.1% figures stay out of the paper until the 60-route sheet is hand-filled; the new text-matching direction check flags 16 routes the monograph contradicts, which is a proxy, not a validation.

**What is not done.**
- **Second rater (P12).** `data/x3_rater_sheet.csv` has 25 reports (114 rows: 71 summary sentences, 10 narrations, 33 shown passages). The person fills the RATER column, then `python scripts/x3_rater_agreement.py` reports agreement and kappa. Single rater is fine if the paper says so. The sheet holds Stockley's and DrugBank text, so it is local only.
- **Branch and commit hash.** The working folder is not a git repository, so I cannot push a branch. Files and hashes are in `MANIFEST.sha256`. If you want a branch, copy these files into the real repo (or I can `git init` here).
- **Multi-drug reports and other seeds** were not run.

**Files.** `eval/x3/PASS_CRITERIA.md`, `eval/x3/testset_v1.csv` + `.sha256`, `eval/x3/LLM_DETAILS.md`, `results/x3_eval.md`, `results/x3_eval.json`, `results/x3_eval_per_report.csv`, `scripts/build_x3_testset.py`, `scripts/eval_x3.py`, `scripts/x3_rater_agreement.py`, `eval/x3/MANIFEST.sha256`. Not for committing (local only): `data/x3_records.jsonl`, `data/x3_rater_sheet.csv`, `data/local_reports/`, `data/handcheck_supplement_routes.csv`.
