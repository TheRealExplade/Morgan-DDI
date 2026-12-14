"""Compare the per-pair explanation written by BioMistral and by MedGemma 2 on the frozen v4 test pairs.

    .venv/bin/python scripts/compare_explain.py [--per-stratum 3] [--judge qwen3.5:4b] [--out results/explain_compare]

For each pair the same facts go to both models (ddiplus.explain.explain). Per model it records what the generator's own checker could see:
sentences written, kept, dropped (and why), whether the paragraph fell back to the deterministic text, seconds. That checker is also the
generator's filter, so it is NOT an independent measure of faithfulness. The independent measure is an optional judge from a different
model family (default qwen3.5:4b, not Gemma and not Mistral) that rules each kept sentence SUPPORTED / UNSUPPORTED against the facts.
The two paragraphs are also written side by side to a CSV for a human to rate; that rating, not these counts, should carry the claim.

One run, one seed per attempt; nothing here is a pre-registered result. Licensed text (Stockley's, DrugBank) appears in the paragraphs
and facts, so keep the output files out of public channels.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ddiplus import analyse as A          # noqa: E402
from ddiplus import explain as EX         # noqa: E402

JUDGE_PROMPT = (
    "Facts about a drug pair:\n{facts}\n\nSentence to check:\n{sentence}\n\n"
    "Is every claim in the sentence stated by the facts, with each fact attached to the right drug? Answer with one word: "
    "SUPPORTED if every claim is stated, UNSUPPORTED if any claim is added, changed or attached to the wrong drug."
)


def judge(model: str, facts: list[str], sentence: str) -> str:
    body = dict(model=model, stream=False, think=False,
                messages=[dict(role="user", content=JUDGE_PROMPT.format(facts="\n".join(f"- {f}" for f in facts), sentence=sentence))],
                options=dict(temperature=0, seed=0, num_predict=12, num_ctx=4096))
    try:
        r = requests.post(EX.CHAT_URL, json=body, timeout=180); r.raise_for_status()
        t = ((r.json().get("message") or {}).get("content") or "").upper()
    except Exception:
        return "ERROR"
    return "UNSUPPORTED" if "UNSUPPORTED" in t else "SUPPORTED" if "SUPPORTED" in t else "UNCLEAR"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-stratum", type=int, default=3)
    ap.add_argument("--judge", default="qwen3.5:4b")
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "results" / "explain_compare"))
    ap.add_argument("--models", nargs="+", default=["biomistral", "medgemma2"])
    a = ap.parse_args()

    rows = list(csv.DictReader((ROOT / "eval" / "x3" / "testset_v4.csv").open()))
    seen, pick = defaultdict(int), []
    for r in rows:
        if seen[r["stratum"]] < a.per_stratum: pick.append(r); seen[r["stratum"]] += 1
    A.warm_up()

    per, side = [], []
    for r in pick:
        rep = A.analyse([r["drug_a"], r["drug_b"]])
        if not rep.get("pairs"):
            print("skip (not analysable):", r["id"]); continue
        pair = rep["pairs"][0]
        row = dict(id=r["id"], stratum=r["stratum"], pair=f"{r['drug_a']} + {r['drug_b']}", facts=" | ".join(EX.facts(pair)))
        for m in a.models:
            x = EX.explain(pair, m)
            kept = x["sentences"] if x["mode"] == "model" else []
            verdicts = [judge(a.judge, x["facts"], s) for s in kept] if (kept and not a.no_judge) else []
            per.append(dict(id=r["id"], stratum=r["stratum"], model=m, mode=x["mode"], error=x.get("error") or "", seconds=x["seconds"], attempts=x["attempts"],
                            written=len(kept) + len(x["dropped"]) if x["mode"] == "model" else len(x["dropped"]), kept=len(kept), dropped=len(x["dropped"]),
                            drop_reasons="; ".join(sorted({q for d in x["dropped"] for q in d["reasons"]})),
                            judged=len(verdicts), judge_unsupported=sum(v == "UNSUPPORTED" for v in verdicts),
                            words=sum(len(s.split()) for s in kept)))
            row[f"{m}_mode"] = x["mode"]
            row[f"{m}_text"] = " ".join(kept) if kept else ""
            print(f"{r['id']} {m:10s} {x['mode']:8s} kept={len(kept)} dropped={len(x['dropped'])} {x['seconds']}s", flush=True)
        side.append(row)

    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    if per:
        with out.with_suffix(".csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(per[0])); w.writeheader(); w.writerows(per)
    if side:
        keys = list(side[0]) + [k for k in ("rating_biomistral(1-5)", "rating_medgemma2(1-5)", "rater_notes")]
        with out.with_name(out.name + "_side_by_side.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore"); w.writeheader(); w.writerows(side)

    lines = [f"# Explanation comparison ({time.strftime('%Y-%m-%d')}, {len(side)} pairs, judge {'off' if a.no_judge else a.judge})", "",
             "One run. The drop counts come from the generator's own checker; the judge is a different model family. Human rating is still needed.", "",
             "| model | pairs | model-written (not fallback) | sentences kept | sentences dropped | judged | judge UNSUPPORTED | mean s/pair | mean words kept/pair |", "|---|---|---|---|---|---|---|---|---|"]
    for m in a.models:
        q = [p for p in per if p["model"] == m]
        if not q: continue
        mw = sum(p["mode"] == "model" for p in q)
        lines.append(f"| {m} | {len(q)} | {mw} ({100*mw/len(q):.0f}%) | {sum(p['kept'] for p in q)} | {sum(p['dropped'] for p in q)} | {sum(p['judged'] for p in q)} | "
                     f"{sum(p['judge_unsupported'] for p in q)} | {sum(p['seconds'] for p in q)/len(q):.1f} | {sum(p['words'] for p in q)/len(q):.0f} |")
    for m in a.models:
        by = defaultdict(list)
        for p in per:
            if p["model"] == m: by[p["stratum"]].append(p["mode"] == "model")
        lines += ["", f"{m} model-written by stratum: " + ", ".join(f"{k} {sum(v)}/{len(v)}" for k, v in sorted(by.items()))]
    out.with_suffix(".md").write_text("\n".join(lines) + "\n")
    out.with_suffix(".json").write_text(json.dumps(per, indent=1))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
