# X3: language-model details

Everything needed to reproduce the X3 arm. Values were read from the running system on 2026-12-06.

| Item | Value |
|---|---|
| Generator | `cniongolo/biomistral:latest` (BioMistral 7B community GGUF build) |
| Weights | 7B parameters, `Q4_K_M` quantisation, Ollama digest `e0733a4eee80969eb8b55332377eb350ee675153387273c3b6424501872103af` |
| Runtime | Ollama 0.40.16, local, on the evaluation laptop (RTX 4050, 6 GB; 16 GB RAM) |
| Offline | **Yes.** Requests go to `127.0.0.1:11434`. Nothing is sent to an external service. The retrieval embedder (`all-MiniLM-L6-v2`) is also used from the local cache (`HF_HUB_OFFLINE`). |
| Mode | Raw completion (`raw: true`), few-shot prompt; the model's own chat template is bypassed. Stop strings: newline, `Drugs:`, `Passage:`. |
| Temperature | `0.0` on the first attempt, `0.35` on the one retry |
| Seed | `seed = attempt index` (0 for the first attempt, 1 for the retry), so a run is repeatable |
| Max new tokens | 110 for plain-words narrations and for summary sentences (`num_predict`) |
| Context | `num_ctx = 4096` |
| Retries | One. A sentence that fails `grounded()` twice is replaced by the X2 sentence (summary) or by the verbatim quoted sentence (narration) |
| Code | `ddiplus/narrate.py` (`generate`, `narrate_passage`), `ddiplus/summarise.py` (`summarise`), `ddiplus/ground.py` (`check_sentence`) |

## What `grounded()` is

`ddiplus.ground.check_sentence`, plus two summary-only checks (`incomplete`: nothing required was dropped; `contradicts`: "no mechanism"
is not said for a pair that has one). A sentence is shown only if all hold: one sentence of 6 to 60 words; no forbidden phrasing; every content
word is in the source text, the pair's names or a short neutral-glue list; tokens with a digit match exactly; a negation appears only if the source has one; advice or severity words
appear only if the source uses them; it names at least one of the two drugs. It is lexical and deliberately conservative.

## Prompts

Both prompts are few-shot **completion** prompts. The worked examples use invented drug names (zorinavir, paxelol, quelomide, tarvisan, brinazole, lumexine) so
that no real claim can leak from an example. The full text is in the source files named above.

*Plain-words narration (`narrate.py`, `HEADER`)*

> Rewriting passages from a drug interaction reference for a pharmacist. Each rewrite is ONE short sentence in plain words, shorter than the passage. It states only what
> the passage states about the two named drugs and does not copy the passage word for word. It copies numbers and units exactly as written and never computes a new number or
> percentage. It never adds advice (nothing is "needed" or "recommended" unless the passage says so), severity, other drugs, causes or conclusions. If the passage says
> something is unknown or unproven, the rewrite says so.

*Summary sentence (`summarise.py`, `HEADER`)*

> Writing the opening summary of a drug interaction evidence report for a pharmacist. Each summary sentence is ONE short plain sentence that states only what the facts
> state: which drugs and pairs, which tier, which mechanism, which premise is model-predicted or retrieved, and what is missing. It copies names, numbers and tiers
> exactly. It never adds severity, advice, causes, doses or conclusions. A tier states the quality of the evidence, not severity.

The summary groups the model may rewrite are `scope`, `documented`, `gaps`, `literature` and the per-mechanism groups (`mech0`, `mech1`, ...). Groups `tally`, `mechanism`, `effects`, `other`, `absent`,
`infer*` and `mech_more` are always the X2 template, as are all absence phrasings and all tier statements.

## What the model can and cannot do (from the paper's Intended Use and Section IX)

* It may rephrase. It may not add facts, assign tiers or soften an absence phrasing. X1 assigns tiers; the evaluation counts any tier mention X1 did not assign.
* Tiers, effect grades (G1 to G3), the DrugBank row and literature passages are shown **beside** the tiers and never inside one.
* Stockley's and DrugBank text stay local. Nothing from either source is in a committed file.

## Independent judge (evaluation only, not part of the product)

| Item | Value |
|---|---|
| Model | `medgemma:4b-it-q4_K_M` (Google MedGemma 4B, instruction tuned), Ollama digest `9fe4e9a6c9bda2d007bb595515550eafbc8e226622adff9257f3241eba334c4d` |
| Settings | chat endpoint, temperature 0, seed 0, 12 new tokens, `num_ctx` 4096 |
| Prompt | in `scripts/eval_x3.py` (`JUDGE_PROMPT`); answers one word: SUPPORTED, PARTLY or UNSUPPORTED |
| Licence note | MedGemma is under the Health AI Developer Foundations Terms of Use. It is used here only to score outputs. |
| Validation | 25 of the 50 reports are checked by a person; agreement is reported with the results |

## Known limits

* The first-attempt pass rate of a 7B base model under a conservative lexical filter is expected to be modest. The system is designed so that this costs a paraphrase, not a claim.
* The generator and the grounded() filter share a lexical view of "supported". That is why an independent judge and a person are used for the unsupported-claim rate.
* One run, one seed per attempt. Run-to-run variation (other seeds) was not measured.
