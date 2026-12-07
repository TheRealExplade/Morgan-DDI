# X3 v4: what was done, raw numbers, config (unrounded values are in eval/x3_eval_v4.json)

Run 2026-12-07, ONE run (not repeated). 50 reports, 50 pairs, 4 strata: S1 documented 14, S2 mechanism 12, S3 class-level 12, S4 no evidence 12.
Pairs and their drugs: eval/testset_v4.csv (56 distinct drugs, listed there). None of the pairs is in the 813 Stockley's pairs or in v1-v3/QA (212 excluded pairs).

## Config
Generator cniongolo/biomistral:latest; judge medgemma:4b-it-q4_K_M (temperature 0, seed 0, same prompts as v3); narration attempt 1 temp 0 seed 0, attempt 2 temp 0.35 seed 1;
test-set seed 20261209; criteria sha256 c0a1f92e54d1...; testset sha256 6c097d3e5df5...; code hashes eval/code_v4/SHA256SUMS. Mean 22.3 s/report.

## Changed since run 3 (v3)
1. Narration guard for flattened label-table "Examples" cells (ground.py) - fixes the v3 row 162 failure type.
2. ddiplus/pipeline.py: one entry point, post-check that no LLM text adds a tier or forbidden phrasing. NOTE: the eval harness calls the same components as v3, so the wrapper itself is smoke-tested (tramadol + paroxetine: the 2D6/3A4 passage is now quoted) but not what produced these numbers.
3. Drug pool enlarged (v3 S2 stratum ran out); new S3 list written 2026-12-07 before retrieval.
Prompt, models, retrieval settings, tiers and rules: unchanged. No engine tier or rule touched.

## Pass / fail against the pre-registered v4 criteria (same thresholds as v3)
P1 65/65 pass | P2 0 pass | P3 0 pass | P4 0 of 149 pass | P5 6/6 pass (n small) | P6 637/637 both pass
P7 2/149 = 1.3% [0.0, 3.4] pass | P8 14/16 = 87.5% [69.2, 100] HARD FAIL (<90%; v3 82.6%, v1 80.8%)
R1, R2, P12: pending the person (judge figures 48/59 = 81.4% and 33/40 = 82.5% are not usable for a verdict).
P11 fallback: summaries 0 of 133 to template; narrations 23 of 39 (59%) to verbatim quote.
Continuity: recall 0.556 [0.411,0.703] (22 reports), hit@3 0.818, strict precision 0.710 [0.536,0.884] (23 reports), 23 of 50 reports show a passage. Absence verbatim 65/65.

## Not better than run 3 on: P8 still a hard fail; only 16 LLM-written narrations (n small). Reported as it is.
