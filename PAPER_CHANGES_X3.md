# Paper changes for the X3 / explanation-layer work

Checked against `results/x3_eval.md`, `eval/x3/PASS_CRITERIA.md` and `Morgan-DDI_paper_pending_v13.pdf`.
All X3 numbers in the paper already match the results files. The edits below are wording, framing and gaps.

## A. What changed in the system since the last paper draft

1. Fake openFDA snippets removed from the retrieval index. Aspirin x warfarin now leads with the correct Stockley's monograph (p.443).
2. Thread-safety bug fixed. The live app's exact-name search silently returned nothing (web server runs each request on its own thread; the DB connection was not thread-safe). Effect: aspirin x warfarin showed 4 pair-level passages instead of 24. Regression test added. Earlier script-based evaluation numbers were not affected.
3. X3 built and tested once: BioMistral 7B Q4_K_M rewrites the opening summary groups and the literature narrations, with fallback to the X2 template or the verbatim quote. It does NOT rewrite the per-finding explanation template.
4. Effect grades renamed G1 to G3 (to avoid clashing with the modules E1 to E4).
5. Text-matching direction check added for DrugBank routes: flags 16 routes the monograph contradicts. It is a proxy, not a validation.
6. The earlier retrieval numbers (99.9% / 100%) re-run on the cleaned index: identical, but still circular (labelled from Stockley's titles). Do not cite them as independent.

## B. Fixes needed in the paper text (wrong or inconsistent)

1. **P8 threshold (Section IX).** Paper says narration support "80.8% against 90%". In PASS_CRITERIA, 90% is the hard-fail line and the pass bar is 95%. Rewrite as: "below the 90% hard-fail limit (pass was 95%)".
2. **`grounded()` is overclaimed (Section IX text and Fig. 5).** Text says it "requires every generated sentence to be supported by a retrieved passage"; Fig. 5 calls X3 "a safety mechanism". It is a lexical overlap check. It passed all 166 shown sentences while the judge rejected 5, one of which (R29) was a copied markdown heading, i.e. a filter defect. Describe it as lexical and state what it let through.
3. **"Safe but often inert" (paragraph under Table XI).** Contradicts the 3.0% unsupported rate. Use "protected by fallback" or drop "safe".
4. **Fig. 5 box.** It says "Retrieve rule citations and drug summaries -> LLM rewrites explanation". Section IX says the per-finding template is not rewritten. Change the figure to match.
5. **Rater count.** Paper says "at least 20 reports"; criterion P12 and the rater sheet use 25. Align (Section IX, Table XV, Section XIV).
6. **93.2% / 94.7% in Section X and Table XII.** Both messages say the held-back DrugBank figures are 94.4% / 93.2% / 89.1%. The paper prints 93.2% (68/73) and 94.7%. Confirm these are the Stockley tag-agreement numbers, not the DrugBank route check. If different quantities, no change; if not, remove.
7. **DrugBank in Table I.** It mentions enzyme routes but not that the app also shows DrugBank interaction descriptions as a supplementary row. Either say so or drop that row from the app.

## C. Additions to the paper (missing information)

1. **Judge details.** Name the judge model (medgemma 4b-it-q4_K_M, temperature 0, seed 0). State the judge is small and was visibly wrong on some cases.
2. **Judge-error evidence (exploratory, one reader).** Of the 5 flagged sentences: 2 real faithfulness failures (R33 overstatement, R29 heading copied through), 1 retrieval/selection problem (R30, off-pair passage), 2 where the judge looks too strict (R19, R27). The judge also marked 1 verbatim quote unsupported (about 2% floor). Keep 3.0% as the headline; do not replace it.
3. **Sample size.** Only 26 narrations are model-written (21 fell back to the quote). Half the reports (25 of 50) show no passage at all (6/14 documented, 9/12 mechanism, 0/12 class-level, 10/12 no-evidence). State this beside the 80.8%.
4. **Denominators in Table XI.** Narrations: 46/47 (X2) vs 21/26 (X3), because X3's 21 fallbacks are quotes counted in the X2 arm. Unsupported rate: 188 vs 166 sentences. Add a footnote.
5. **Structural checks.** 60/60 absence phrasings is near-structural (neither arm rewrites those lines); 7/7 quote containment is a tiny n; 695/695 cites is likewise easy. Say so.
6. **Retrieval misses.** Concentrated in label text: 30 of 47 label chunks missed (64%) vs 35 of 137 Stockley's chunks (26%). Strict-gold recall is pessimistic because some misses are deliberate. The "lenient" precision (1.000) is uninformative; do not report it.
7. **Reproducibility section.** Add the X3 artefacts: `eval/x3/MANIFEST.sha256`, `eval/x3/testset_v1.sha256`, `PASS_CRITERIA.md`, `LLM_DETAILS.md`. X3 work is not in the committed repo (no git), so say that or commit it first.
8. **Frozen-criteria evidence.** PASS_CRITERIA says the original is kept in `PASS_CRITERIA.v1.sha256`; that file was not in `eval/x3/`. Check MANIFEST covers it, or create it before claiming "frozen beforehand".

## D. Still open (keep marked pending)

- Second human rater on the 25-report sheet (`data/x3_rater_sheet.csv`), then `scripts/x3_rater_agreement.py`. All "supported" figures stay "judge-model estimates" until then.
- DrugBank 60-route hand-check, by someone with pharmacology.
- Improving X3 (narration step or retrieval) needs a NEW frozen test set (v2). Re-running the same 50 reports after tuning would be circular.

## E. Returned rater sheets (v1 sheet A and the DrugBank route sheet B)

Numbers: `results/x3_rater_v1_and_routes.json` (counts only, no source text). The sheets themselves hold Stockley's and DrugBank text
and stay local. **Who filled them is not stated.** Sheet B contains a hedge ("I believe ...") and no source citations, so if an AI filled
them the paper must say "second rater: AI model", and the human-confirmation row in Table XV stays pending. P12 and the route check name a person.

**Sheet A (X3 v1, 114 rows).**
* Person-judge agreement on sentences: 76 of 81 = 93.8%, kappa 0.42, 21 of 25 reports fully agree. This clears the 80% bar of P12 numerically.
* **The agreement is inflated by easy rows.** The 71 summary sentences were all judged supported by both. All 5 disagreements are narrations,
  so on narrations alone they agree on 5 of 10.
* **On the 10 sampled narrations the rater was stricter, not looser:** judge 8 supported and 2 unsupported; rater 3 supported, 2 partly, 5 unsupported.
  The v1 judged narration support (80.8%) is therefore likely optimistic. n is 10, so treat it as direction only.
* What the rater caught that the judge missed: a sentence about pethidine under a morphine pair (R08, twice), levofloxacin evidence worded as
  ciprofloxacin (R16), "appears not to" stated flatly (R39), and a condition dropped from a contraindication (R38). Three of these were checked
  against the evidence text and are right.
* Person's unsupported-or-partly rate over all 81 sentences: 7 of 81 = 8.6%.
* Passage relevance (33 shown passages): 23 relevant = 69.7%; pair-level 16 of 17, class-level 7 of 16. v1 had no R1 criterion, so this is context for v2 and v3.
* How to word it: the judge estimate and the second rater disagree mainly on narrations. Report both, with n.

**Sheet B (60 DrugBank enzyme routes).**
* Perpetrator action correct: 32 y, 15 n, 13 unsure. Victim is a substrate: 38 y, 11 n, 11 unsure. Both correct in 23 routes, at least one wrong in 22, unsure in 15.
* **Do not quote these as a precision.** The 60 routes are not a random sample: by the system's own automatic call, 33 were silent, 17 wrong, 10 right.
* **The automatic check does not establish correctness.** Of the 10 routes it called "right", the rater confirmed both claims in 4 and found an error in 4
  (2 unsure). So the 94.4% / 93.2% / 89.1% figures stay out of the paper: they measure agreement with a monograph that names the same enzyme, not whether the route is true.
* One reviewer standard is inconsistent: a minor-role victim is marked "y" in rows 19, 57 and 59 but "n" or "unsure" in rows 6, 11, 15, 20, 21, 23, 39, 41, 42 and 47.
  A reviewer should fix one rule and reapply it before any figure is quoted.
* The 13 and 11 "unsure" rows, and row 30 (hedged), need a person with pharmacology.
* A spot-check of all 60 rows against general pharmacology knowledge (one AI reader, no references consulted) found nearly every y/n plausible; it is not a validation.
