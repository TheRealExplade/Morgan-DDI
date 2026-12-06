"""Evaluation of the opening summary.   python scripts/eval_summary.py   → results/summary_eval.json

For each drug list the full report is built, then the summary is written by BioMistral and checked. We report how much of
the summary BioMistral wrote, its length, and two guarantees re-verified independently of the filter that enforces them:
nothing in a shown sentence is missing from the digest (grounding) and nothing the digest requires is missing from a
shown sentence (completeness).
"""
import json, statistics as st, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ddiplus import analyse as A
from ddiplus.ground import check_sentence
from ddiplus.summarise import _OK, incomplete, summarise

LISTS = [
    ["warfarin", "fluconazole", "aspirin"],
    ["econazole", "triazolam"],
    ["apixaban", "fluconazole"],
    ["darunavir", "posaconazole"],
    ["warfarin", "fluconazole", "triazolam", "econazole", "apixaban"],
    ["clozapine", "mexiletine", "sildenafil", "posaconazole"],
    ["tacrolimus", "zanubrutinib", "cobicistat", "darunavir"],
    ["warfarn", "adrenaline", "warfarin", "fluconazole"],
]
rows = []
for names in LISTS:
    rep = A.analyse(names)
    d = rep["digest"]
    t = time.time(); s = summarise(d); secs = time.time() - t
    drug_names = {x.lower() for x in d["drugs"]}
    shown_bad = comp_bad = 0
    for x in s["sentences"]:
        g = next(g for g in d["groups"] if g["id"] == x["group"])
        if x["mode"] == "biomistral":
            ok, _ = check_sentence(x["text"], g["text"] + " " + g["brief"], drug_names, _OK); shown_bad += (not ok)
            comp_bad += bool(incomplete(x["text"], g["brief"], drug_names))
    rows.append(dict(drugs=names, pairs=rep["counts"]["pairs"], sentences=s["total"], rewritten=s["rewritten"],
                     words=sum(len(x["text"].split()) for x in s["sentences"]), seconds=round(secs, 1),
                     ungrounded_shown=shown_bad, incomplete_shown=comp_bad,
                     rejected={x["group"]: x["rejected"][:2] for x in s["sentences"] if x["rejected"]},
                     summary=" ".join(x["text"] for x in s["sentences"])))
    print(names, f"{s['rewritten']}/{s['total']} by BioMistral, {rows[-1]['words']} words, {secs:.0f}s", flush=True)
tot = sum(r["sentences"] for r in rows); rw = sum(r["rewritten"] for r in rows)
out = dict(lists=len(rows), sentences=tot, rewritten_by_biomistral=round(rw / tot, 3), mean_words=round(st.mean(r["words"] for r in rows), 1),
           max_words=max(r["words"] for r in rows), mean_seconds=round(st.mean(r["seconds"] for r in rows), 1),
           ungrounded_sentences_shown=sum(r["ungrounded_shown"] for r in rows), incomplete_sentences_shown=sum(r["incomplete_shown"] for r in rows),
           rows=rows)
json.dump(out, open(ROOT / "results" / "summary_eval.json", "w"), indent=1)
print(json.dumps({k: v for k, v in out.items() if k != "rows"}, indent=1))
