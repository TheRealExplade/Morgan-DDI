# Morgan-DDI+ — what was built, what it measured, and what it cost

Research prototype, not for clinical use. Every number below is read from a file in `results/` and the script that
wrote it is named. Where a test is weaker than it looks, that is said next to the number.

## 1. In one paragraph

Morgan-DDI's tiered evidence engine is kept exactly as the paper describes it (only X1 assigns Tier 1–4). Four things
were added around it, each only after a measurement showed it helped: an **alias-aware literature retriever** (the stock
RAG handed context to 53.5% of pairs that had no relevant passage; this one 4.5% pair-level), a **BioMistral narrator**
that now works (it returned an empty reply in 23 of 23 runs with the explainer's prompt) and whose output can never
contain an unsupported sentence, a **DrugBank supplement** taken from your `ddi/` repo (documented reach 76.4% → 89.1%;
CYP-enzyme recall 38.6% → 82.6% at equal precision), and an **evidence report** (web app + standalone HTML) that
implements the UI spec.

## 2. The RAG

### What was wrong (measured on the 55,593-chunk index, before any change)

| Problem | Measurement |
|---|---|
| A fixed L2 ≤ 0.70 cut-off hands context to pairs with nothing relevant | **53.5%** of 400 non-documented pairs got context; 39.6% of returned chunks named neither drug |
| One typo halves recall | 96.8% → **49.2%** after a one-letter typo in both names |
| Book names ≠ store names ("Alcohol"/ethanol, "Lithium"/lithium cation, "Valproate"/valproic acid, "Paracetamol (Acetaminophen)") | 97 of 813 documented pairs missed by the first version of the matcher (names only) |
| 31% of monographs are class-level ("Coumarins + Azoles") | a name join can reach only ~69% of documented pairs |
| The cut-off was calibrated at ~27k chunks; the index now has ~55k | threshold drifted: relevant and irrelevant distances overlap |

### What was built (`ddiplus/literature.py`, `names.py`, `corpus.py`)

* **Three candidate routes**: dense similarity (both name orders), an exact alias join over Chroma's own full-text table,
  and monograph *titles* (a title index that matches drug names and class members from Morgan's `crosswalk/v2`).
* **Evidence levels instead of a distance cut-off.** A passage is `pair` (title names both drugs, or a label about one
  drug names the other, or the text names both and the title names one), `class` (title names the drugs' classes), or
  `related` (similar text, no name evidence: shown collapsed, never narrated). Unclassified text is never shown.
* **Alias map** from the store, the Stockley's crosswalk and a short list of generic-name differences; spell correction
  only for names unknown *everywhere* (store and literature) — a bug found on the way: "Reboxetine" was being
  "corrected" to "paroxetine". It now has a regression test.
* Single-drug DrugBank narrative text can never name a pair and is never returned; bibliography chunks are dropped.

### Result (`scripts/eval_rag.py` → `results/rag_eval.json`; 813 documented pairs, 400 random pairs, 250 typo pairs, 600 class pairs)

| Measure | Stock pipeline | This build |
|---|---|---|
| Right Stockley's monograph found (813 pairs) | 90.8% | **99.9%** |
| Non-documented pairs that still got context (400) | 53.5% | **4.5%** pair-level + 7.7% class-level |
| Returned chunks naming neither drug | 39.6% | 0% by construction |
| Recall after a one-letter typo in both names (250) | 49.2% | **85.2%** |
| Recall with the pair order swapped | n/a | 99.6% (same as unswapped, 99.6%) |
| Class-level pairs reached (600) | 28.5% | 100% |
| Query latency, warm | 7 ms (dense only) | 15 ms median, 36 ms p95 |

**How much to trust these.** (a) The 813 positives come from Stockley's monograph titles, and the new retriever reads
titles, so the 99.9% partly measures "finds the monograph whose title it just read" — the robust parts are the alias
bridge, the false-context drop and the typo recovery. (b) The 600 class pairs are also built from titles, so 100%
shows the mechanism works, not that it generalises. (c) The 400 "negatives" are pairs absent from the label set, not
proven non-interacting; the 7.7% class-level hits are legitimate evidence (a class monograph does cover them) and the
4.5% pair-level hits are mostly a class monograph that names one of the drugs and lists the other. (d) 14.8% of typos are
still not recovered. (e) A cross-encoder reranker was not tested (it needs a ~90 MB model download that was not approved).

## 3. BioMistral

### Diagnosis

`cniongolo/biomistral` is a base-style model in a ChatML template it was never trained on. Through `/api/chat`, with
the explainer's own call, it returned **an empty reply (7 tokens) in 23 of 23 runs**. Raw mode with the bare prompt
rambled or echoed the system text. qwen3.5:4b did follow instructions, but BioMistral was required.

### What works (`ddiplus/narrate.py`, `ground.py`)

1. **Raw completion** (`/api/generate`, `raw=True`), a few-shot document whose examples use **invented** drug names, so no
   real pharmacology can leak from the examples; greedy decoding; stop at the first newline.
2. **One passage per call, one sentence out**; numbers copied exactly, no advice, no new numbers.
3. **Grounding filter on every sentence**: all content words must be in the passage (digits exact), a negation only if
   the passage has one, advice/severity vocabulary only if the passage uses it, no forbidden phrasing, names a drug of
   the pair. Harmless paraphrase (taking/given, alter/change, suggests/indicates, steady-state/steady state) is
   allowed; causal, directional and numeric changes are not.
4. **One retry** with a different seed; then the **verbatim sentence** (and its outcome sentence) is shown, labelled
   "Quoted from the passage" and never presented as a rewrite. If Ollama is down the same fallback is used.

### Result (`scripts/eval_llm.py` → `results/llm_eval.json`, 40 pairs, 77 passages)

| Run | Unaided first attempt passes the filter | Shown as BioMistral rewrite | Shown as quote | Unsupported sentences shown | Rewrites that are verbatim copies |
|---|---|---|---|---|---|
| Explainer prompt, `/api/chat` (earlier audit, 23 runs) | — | **0 of 23 (empty)** | — | — | — |
| v1 raw few-shot, strict token check | 45.5% | 54.5% | 45.5% | 1 (a truncation artefact in my re-check) | 26.2% |
| v2 + hyphen/possessive/paraphrase handling | 51.9% | 59.7% | 40.3% | 0 | 23.9% |
| **v3 (shipped)** + "copy numbers, add no advice" | 46.8% | **59.7%** | 40.3% | **0** | **19.6%** |

About 8.5 s per passage (p95 17 s). The filter is doing real work: it rejected a computed "33% rise" (the passage said
"one-third"), an invented "aspirin reversed the effect", and "no dose adjustments are needed". It also rejects some good
paraphrases, which is the price of never showing an unsupported sentence.

**Limits.** The check is lexical: it cannot see a sentence that reuses only passage words but binds them wrongly (for
example merging two studies), so every rewrite sits directly under the passages it came from, and a reader can compare.
The prompt change in v3 did not raise yield over v2; it only made the model copy less. 77 passages is a small sample.

## 4. What was taken from your `ddi/` repo, and why

Rule applied: take a component only if it adds to a measured number.

| Component of `ddi/` | Decision | Evidence |
|---|---|---|
| Channel-overlap route (DrugBank enzyme/transporter annotations) | **Taken**, as a labelled *supplement*, not a tier | On the 132 Stockley's pairs whose monograph names a CYP enzyme: recall of a supported enzyme **38.6% → 82.6%**, precision 94.4% → 93.2% (`results/supplement_eval.json`). Documented reach 76.4% → **89.1%** (`scripts/eval_supplement.py`) |
| "Names both drugs" retriever + bibliography filter | **Folded in** (its ideas, not its code) | Alone: 76.8% returned, 68.4% exact monograph, 6 ms. The new retriever contains the same join plus titles, classes and aliases |
| Claim-level grounding filter | **Folded in**, rewritten to ground on passages | See section 3: 0 unsupported sentences shown |
| Evaluation tools (abstention, strata, partition) | **Not taken** | Nothing here needed them; Morgan's own harness (clustered bootstrap) already covers the paper's claims |
| 155 channel heads, M1 composition, B3 XGBoost, M2 fusion, Arm B, Hetionet GCN | **Not taken** | Weaker than Morgan's P1 on the same job (CYP3A4 inhibition AUROC 0.652 vs 0.845); all at chance on pairs DrugBank missed (0.51–0.53); no number to add |
| Conformal assertion gate | **Not taken** | The supplement is unranked and untiered, so there is nothing to gate |

**The cost, stated plainly.** The supplement's source is DrugBank (academic export). Morgan-DDI's paper lists DrugBank
as restricted and "for naming only", so the supplement is kept local, gitignored, and always shown under its own
"Supplementary — not assigned a tier" label. If the paper must keep its data statement unchanged, delete
`data/drugbank_supplement.sqlite`: the app then runs on the paper's sources alone. The supplement's extra reach is
unvalidated in one respect: 79% of the extra enzyme findings sit in pairs whose monograph names no CYP at all, so
their precision cannot be checked with the text available.

## 5. The report and UI

Built on Morgan's own pipeline (`BaselineAdapter.check` + `ui/ladder.py`, which includes the gated P1 model), with layout
ideas from `capstone-main`'s report (editorial header, status shown without a red/green danger scale, evidence grouped by
authority, accordions) and from the workbench (evidence network, tier legend, pipeline trace, predicted-vs-retrieved
premise tags).

| Spec item | Status |
|---|---|
| Multi-drug box with autocomplete; resolved drug beside each name ("adrenaline → epinephrine") | Done. Autocomplete covers names the store can resolve; brands not in the store (e.g. Lasix) are not offered |
| Ambiguous/unknown names say so instead of guessing | Done: status badge + "did you mean" buttons; nothing is substituted silently |
| Pair rows with four distinct tier badges + grey "no evidence"; no red-to-green, no score | Done (blue/teal/violet/amber; dashed slate for Supplementary) |
| Finding card: tier + meaning, mechanism, premises (retrieved with source / predicted with probability), rule id + citation, explanation labelled template or LLM | Done; verified in the browser on a Tier 3 pair (econazole p = 0.961) |
| Absence state with the four permitted phrasings verbatim, "coverage: none" note, never "safe" | Done; the project's own phrase guard runs over the rendered text and a test enforces it |
| Persistent banner | Done (sticky, every view and in downloaded reports) |
| Filter by tier and drug; "why no finding?" panel; export with provenance | Done (verified: Tier 3 → 1 pair, Tier 1 → 6, drug filter → 4). Export: JSON, CSV, standalone HTML, print/PDF |
| Leave out: single score per pair, severity, dose/patient fields | Done: severity text is stripped from the lookup; P2 is not shown; no dose or patient fields |
| Side-by-side "tiered output vs a single score" view | **Not built**: it contradicts "no single score per pair" and was meant as a reader-study device |

## 5b. The opening summary (new)

A short summary now opens every report, above the names and the pairs, so a reader can skim it in about ten seconds.

**How it is built** (`ddiplus/digest.py`, `ddiplus/summarise.py`):
1. A deterministic **digest** turns the findings into fact sentences in reading order: scope (who was analysed, which names were
   not), derived mechanisms (with which premise is model-predicted and which retrieved), documented pairs, other evidence
   (DrugBank route, literature), pairs with no evidence (permitted phrasing), data gaps, pair-specific literature. It also
   lists "Look at these first" (Tier 3, then Tier 2, then documented, then the rest) with their tier badges.
2. **BioMistral rewrites each group into one sentence.** Every sentence is checked twice: *grounding* (nothing in it that is
   not in the group's facts: no added severity, advice, cause, number or drug) and *completeness* (nothing required is left
   out: every number and every drug mention in the facts survives, so a listed pair cannot vanish).
3. A sentence that fails either check is replaced by the template sentence for that group, so the summary is always correct and
   complete, with or without the model. The "no evidence" group is never rewritten (its phrasing must stay verbatim), and
   the "other evidence" group always uses the template (a lexical check cannot catch an attribute moved to the wrong pair, which
   happened in testing).
4. In the app the template summary appears instantly and BioMistral's version replaces it a few seconds later. Each sentence
   carries a dot: filled = BioMistral, hollow = template. Everything it draws on is under "Every fact the summary draws on".

**Measured** (`scripts/eval_summary.py` → `results/summary_eval.json`; 8 drug lists, 31 sentences, including a typo and an alias):

| Measure | Result |
|---|---|
| Sentences written by BioMistral (the rest are template) | **90.3%** (28 of 31) |
| Length of the summary | mean **66 words**, longest 146 (five drugs, ten pairs) |
| Time to write it | mean 14 s (it appears instantly as a template meanwhile) |
| Ungrounded sentences shown | **0** (re-checked independently of the filter) |
| Sentences shown that drop a required number or drug | **0** |

Two problems were found and fixed while building it: the first version let BioMistral drop one of four listed pairs
(the completeness check now rejects that), and it attached "literature passages" to the wrong pair in the list-style
group (that group now always uses the template).

## 6. What was verified

* **28 new tests** (`tests/test_ddiplus.py`) pass (including 5 for the digest and summary): grounding accepts paraphrase and rejects invented cause, severity,
  direction, numbers, negation and advice; the reboxetine regression; alias gaps; symmetry; excerpt phrase-guard; the
  fallback when the model is down or produces an unsupported sentence; and a full report contract (no severity, no
  forbidden phrasing, unknown name not guessed).
* **Morgan's original suite from the new folder**: 1,212 passed, 3 failed, 15 skipped (the same 3 failures documented
  earlier: an RDKit 2026.9.2 scaffold bug on this Mac, a stale committed demo artefact, and a P2 score of 0.133 against the
  committed 0.1697 on a rebuilt store). The store was byte-identical afterwards.
* **Browser checks** of the app on real data: five-drug report, Tier 3 card, absence state, filters, autocomplete,
  BioMistral button (rewrite and quote labels).

## 7. Known limits and what was not done

* The P2 score on a rebuilt store (0.133) differs from the committed run (0.1697); the original snapshot is not available.
* 230 Stockley's-derived property claims are absent from the rebuilt store (the book text is not in the repo), so rule
  coverage is slightly below the paper's.
* RDKit 2026.9.2 fails `MurckoScaffold` on this Mac, so scaffold-split curation cannot be re-run here; torch's graph
  model segfaults here (2 tests set aside). Neither affects the report.
* Not tested: a cross-encoder reranker, live alias resolution through RxNorm (network), expert review of any claim, and
  reaction (ADR) prediction — out of scope by decision, as the paper states.
* BioMistral latency is about 8.5 s per passage, so rewriting is on demand per pair, not automatic.
* Stockley's text and DrugBank data must not be pushed or redistributed.

## 8. Layout

```
ddiplus/            names.py corpus.py literature.py ground.py narrate.py digest.py summarise.py supplement.py analyse.py render.py app.py cli.py
ddiplus/templates/  app.html  standalone.html  _report_body.html        ddiplus/static/  style.css  app.js
scripts/            eval_rag.py eval_llm.py eval_summary.py eval_supplement.py eval_channels.py build_drugbank_supplement.py diag_rag.py
results/            rag_eval.json  llm_eval*.json  supplement_eval.json  channels_eval.json  ddi_channels_813.json
reports/            sample_report.html      docs/REPORT.md      README_PLUS.md      tests/test_ddiplus.py
```
