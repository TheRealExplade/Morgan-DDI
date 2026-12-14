# Morgan-DDI+

Morgan-DDI's evidence engine, plus four additions that were each **measured** before being kept
(full numbers and reasoning: [`docs/REPORT.md`](docs/REPORT.md)).

| Addition | Where | Why it earned its place |
|---|---|---|
| Alias-aware literature retrieval (name + title + class evidence gate, spell correction, class-level monographs) | `ddiplus/literature.py`, `names.py`, `corpus.py` | Stock pipeline handed context to 53.5% of pairs with no relevant passage; this build 4.5% pair-level (+7.7% legitimate class-level) |
| BioMistral narrator (raw few-shot completion + grounding filter + verbatim-quote fallback) | `ddiplus/narrate.py`, `ground.py` | BioMistral returned an empty reply for the explainer's prompt in 23 of 23 runs; now every shown sentence is grounded |
| DrugBank supplement (annotated enzyme/transporter routes, DrugBank statements), shown **beside** the tiers | `ddiplus/supplement.py` | Documented reach 76.4% → 89.1%; enzyme recall 38.6% → 82.6% at equal precision |
| Opening summary: a digest of the findings plus a BioMistral-written paragraph, checked for grounding and completeness | `ddiplus/digest.py`, `summarise.py` | 90% of sentences written by BioMistral, mean 66 words, 0 unsupported or incomplete sentences shown |
| Evidence report (web app + standalone HTML) | `ddiplus/app.py`, `render.py`, `templates/`, `static/` | Implements the UI spec: four tier badges, finding card, absence phrasings, filters, why-no-finding, export |

Morgan-DDI itself (D1–D4, rules, X1 tiering, gated P1, P2) is **unchanged**: Tier 1–4 are assigned only by X1,
exactly as in the paper. Nothing added here can change a tier.

## Run

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r webapp/requirements-local.txt chromadb langchain-chroma langchain-huggingface sentence-transformers \
            "numpy==1.26.4" "pandas<2.3" pytest requests
# local-only artefacts (not in git): data/ddi.sqlite (make data), data/literature/chroma_db, data/drugbank_supplement.sqlite
python scripts/build_drugbank_supplement.py                        # optional supplement (reads build/v1.0)
ollama pull cniongolo/biomistral                                    # optional plain-words rewrites

python -m ddiplus                                                    # web app on http://127.0.0.1:8100
python -m ddiplus report warfarin fluconazole aspirin --out report.html --narrate
```

## Reproduce the numbers

```bash
python scripts/eval_rag.py          # results/rag_eval.json
python scripts/eval_llm.py 40       # results/llm_eval.json           (needs Ollama + BioMistral)
python scripts/eval_supplement.py   # results/supplement_eval.json
python scripts/eval_summary.py      # results/summary_eval.json
pytest tests/test_ddiplus.py        # 28 tests for the additions
```

## Licences and what stays local

DDInter is CC BY-NC-SA 4.0 (non-commercial). The Stockley's passages in `data/literature` are verbatim text of an
all-rights-reserved book and `data/drugbank_supplement.sqlite` is DrugBank academic data: both are gitignored and must
not be pushed. Every excerpt shown is length-capped and carries its citation.

Research prototype, not for clinical use.
