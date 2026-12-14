# Branch `feat/ui-explain-severity`: what was asked, what is done, what else fits

Branch cut from `feat/ddiplus-x3-evaluation` on 2026-12-09, so the old branch keeps doing what it was doing. Nothing in `ddi/`, the splits,
the rules or the tiers was touched.

## Everything you asked for

| # | Request | State |
|---|---|---|
| 1 | Find the working UI with the 2-drug / 3-drug and AI on/off toggles in the capstone archive | Done. `capstone_archive/capstone-rgcn-old/web` (Next.js) with the FastAPI backend `webapi/main.py`. Not run, only read |
| 2 | Add "AI written text: on / off" when selecting drugs, without breaking the front end | Done (On/Off under the drug box; remembered; Off never calls the model) |
| 3 | List everything suggested in the meeting minutes and what is good or bad to add | Done: `SUGGESTIONS_REVIEW.md` |
| 4 | Find out why the old AI description was good and the new one is bad | Done (see "Why" below) |
| 5 | Better AI-written summaries; the template fallback is useless; the model "doesn't change anything" | Done in this branch: one explanation paragraph per pair, `ddiplus/explain.py` |
| 6 | A severity score | Done as a **quoted** score, not a computed one (see "Severity" below). Needs a team decision before it ships |
| 7 | A less monotonous, less confusing UI at first glance | First pass done: tier legend cards on the home page, tinted number chips, explanation and severity blocks. More possible |
| 8 | New branch so the old one is untouched | Done |
| 9 | Two versions of the writer: BioMistral that does not do badly, and the newest Google medical model (MedGemma 2) | Both wired in; choice on the home page. MedGemma 2 download was still running when this was written |
| 10 | Compare the two | `scripts/compare_explain.py` is written; run after MedGemma 2 finishes downloading |

## Why the old one read well and this one did not
The old narration gave the model the whole pair's facts in chat mode with three worked examples and asked for a 5-sentence explanation. The
current summary asks it to restate one template sentence at a time and accepts only words already in that sentence, so it can only echo the
template. `explain.py` goes back to the old approach but checks every sentence afterwards.

## Severity: what it is and is not
CLAUDE.md says severity is never modelled; a retrieved severity may be passed on verbatim with its citation. So the score is DDInter's own
label (Minor / Moderate / Major) shown as 1, 2 or 3 of 3. It is not computed from our evidence, it never changes a tier, and pairs with no
DDInter record say "Not graded" (not "mild"). If DDInter holds different labels for one pair (combination products) none is picked.
A score that combined all our evidence was not built: it would contradict "no combined risk score, by design" and has no ground truth to
validate against. **Decision needed from the team** because the old contract said "no severity anywhere". Test and README_PLUS need the
new wording if you keep it.

## Other things from the minutes that fit this branch without breaking anything
1. Record pharmacist/reviewer comments in a log file only (R2 "feedback"). Never feed it back into any model or tier. Small.
2. A "Print / PDF" friendly view of the explanation (reports already export HTML; the explanation is in the exported file once generated).
3. Show the two writers' paragraphs for the same pair side by side in the app (a compare mode), reusing `/api/explain`.
4. Finish the SVM comparison (R3): separate from this branch, scripts only.
5. Fix R3 slide wording ("fine-tuned LLM") and the missing FDA access date in the references: documents only.

## Still not worth adding (unchanged)
Agentic dose or alternative suggestions, patient-specific data, fine-tuning LLaMA-3, a combined 3+ drug risk score, an LLM verdict, live
clinical integration. Reasons are in `SUGGESTIONS_REVIEW.md`.

## What this branch changes
`ddiplus/explain.py` (new), `ddiplus/app.py` (+`/api/explain`, `/api/models`), `ddiplus/analyse.py` (+`severity` block per pair),
`ddiplus/templates/{app,_report_body}.html`, `ddiplus/static/{app.js,style.css}`, `tests/test_ddiplus.py`, `scripts/compare_explain.py`.
The old group-by-group summary rewrite (`summarise.py`, `/api/summary`) is still in the code; the page no longer calls it when AI is on.
