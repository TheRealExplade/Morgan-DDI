"""BioMistral narration evaluation.

    python scripts/eval_llm.py [n_pairs]      # writes results/llm_eval.json

For a random sample of documented pairs the retriever supplies passages; BioMistral rewrites each one;
the grounding filter decides what may be shown. We report what BioMistral does *unaided* (first attempt,
before the filter) and what the reader finally sees.
"""
import collections, json, random, statistics as st, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import csv
from ddiplus.ground import check_sentence, clean_passage
from ddiplus.literature import Literature
from ddiplus.narrate import narrate_passage, MODEL

N = int(sys.argv[1]) if len(sys.argv) > 1 else 40
rows = [r for r in csv.DictReader(open(ROOT / "results" / "stockley-validation" / "pairs.csv")) if r["monograph"]]
random.seed(21); random.shuffle(rows)
lit = Literature()
recs = []; t_start = time.time()
for r in rows[:N]:
    a, b = r["name_a"], r["name_b"]
    res = lit.retrieve(a, b); sel = lit.select(res, 2)
    A, B = lit.names.aliases(a), lit.names.aliases(b)
    for i, p in enumerate(sel, 1):
        n = narrate_passage(f"P{i}", a, b, p.text, [A, B])
        recs.append(dict(a=a, b=b, section=p.section, passage=clean_passage(p.text), mode=n.mode, attempts=n.attempts,
                         text=n.text, first_raw=n.first_raw, first_reasons=n.first_reasons, secs=round(n.seconds, 1)))
    print(len(recs), round(time.time() - t_start), "s", flush=True)

n = len(recs)
first_ok = sum(1 for x in recs if not x["first_reasons"])
final_llm = sum(1 for x in recs if x["mode"] == "biomistral")
# double-check: every shown LLM sentence re-passes the filter
recheck_fail = 0
for x in recs:
    if x["mode"] == "biomistral":
        ok, _ = check_sentence(x["text"], x["passage"], {x["a"].lower(), x["b"].lower()} | lit.names.aliases(x["a"]) | lit.names.aliases(x["b"]))
        recheck_fail += (not ok)
reasons = collections.Counter()
for x in recs:
    for rs in x["first_reasons"]:
        reasons[rs.split(":")[0].split("'")[0].strip()] += 1
copy_like = sum(1 for x in recs if x["mode"] == "biomistral" and x["text"].lower() in x["passage"].lower())
out = dict(model=MODEL, pairs=N, narrations=n,
           unaided_first_attempt_passes_filter=round(first_ok / n, 3),
           final_rewritten_by_biomistral=round(final_llm / n, 3), final_quoted_fallback=round(1 - final_llm / n, 3),
           shipped_llm_sentences_failing_recheck=recheck_fail,
           llm_sentences_that_are_verbatim_copies=round(copy_like / max(1, final_llm), 3),
           mean_attempts=round(st.mean(x["attempts"] for x in recs), 2),
           secs_per_passage=dict(mean=round(st.mean(x["secs"] for x in recs), 1), p95=sorted(x["secs"] for x in recs)[int(.95 * n)]),
           first_attempt_rejection_reasons=dict(reasons.most_common(8)),
           examples=random.Random(4).sample(recs, min(12, n)))
json.dump(out, open(ROOT / "results" / "llm_eval.json", "w"), indent=1)
print(json.dumps({k: v for k, v in out.items() if k != "examples"}, indent=1))
