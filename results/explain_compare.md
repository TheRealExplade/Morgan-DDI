# Explanation comparison (2026-12-09, 12 pairs, judge qwen3.5:4b)

One run. The drop counts come from the generator's own checker; the judge is a different model family. Human rating is still needed.

| model | pairs | model-written (not fallback) | sentences kept | sentences dropped | judged | judge UNSUPPORTED | mean s/pair | mean words kept/pair |
|---|---|---|---|---|---|---|---|---|
| biomistral | 12 | 12 (100%) | 34 | 2 | 34 | 3 | 10.8 | 47 |
| medgemma2 | 12 | 12 (100%) | 33 | 0 | 33 | 5 | 10.0 | 49 |

biomistral model-written by stratum: S1_documented 3/3, S2_mechanism 3/3, S3_class_level 3/3, S4_no_evidence 3/3

medgemma2 model-written by stratum: S1_documented 3/3, S2_mechanism 3/3, S3_class_level 3/3, S4_no_evidence 3/3
