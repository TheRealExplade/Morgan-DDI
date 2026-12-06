"""Retrieval evaluation. Same labelled pairs and negatives as the audit that exposed the weaknesses.

    python scripts/eval_rag.py            # writes results/rag_eval.json

Labels: results/stockley-validation/pairs.csv gives, for 813 documented pairs, the Stockley's
monograph that documents each. A retrieval *succeeds* when that monograph is among the returned
passages. Negatives are random pairs of the same drugs that no monograph in the label set covers; any
passage returned for them is counted as false context.
"""
import csv, json, random, re, statistics as st, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ddiplus.corpus import get_corpus
from ddiplus.literature import Literature
from ddiplus.names import get_index, norm

OUT = ROOT / "results" / "rag_eval.json"
rows = [r for r in csv.DictReader(open(ROOT / "results" / "stockley-validation" / "pairs.csv")) if r["monograph"]]
c = get_corpus(); names = get_index(); lit = Literature(c, names)

random.seed(7)
known = {frozenset((r["name_a"].lower(), r["name_b"].lower())) for r in rows}
drugs = sorted({r["name_a"] for r in rows} | {r["name_b"] for r in rows})
neg = []
while len(neg) < 400:
    a, b = random.sample(drugs, 2)
    if frozenset((a.lower(), b.lower())) not in known: neg.append((a, b))

def pct(x, n): return round(x / n, 3)

# ------------------------------------------------------------- baseline: the explainer's logic
tmpl = lambda a, b: f"{a} {b} drug interaction clinical significance"
def baseline(a, b, th=0.70):
    (res,) = c.dense([tmpl(a, b)], k=5)
    return [(i, d) for i, d in res if d <= th]
b_ok = sum(1 for r in rows if any(c.meta[i].get("monograph_id") == r["monograph"] for i, _ in baseline(r["name_a"], r["name_b"])))
b_false = sum(1 for a, b in neg if baseline(a, b))
b_irrel = []
for r in rows:
    for i, d in baseline(r["name_a"], r["name_b"]):
        t = c.text[i].lower()
        b_irrel.append(not (r["name_a"].lower() in t and r["name_b"].lower() in t) and c.meta[i].get("monograph_id") != r["monograph"])
base = dict(useful_evidence=pct(b_ok, len(rows)), negatives_given_context=pct(b_false, len(neg)),
            irrelevant_chunk_share=round(sum(b_irrel) / max(1, len(b_irrel)), 3))
print("baseline (dense top-5, L2<=0.70):", base, flush=True)

# ------------------------------------------------------------- new retriever
t0 = time.time(); lat = []
ok = any_ev = 0; levels = {"pair": 0, "class": 0}; per_outcome = {}
n_pass = []
for r in rows:
    t = time.time(); res = lit.retrieve(r["name_a"], r["name_b"]); lat.append(time.time() - t)
    sel = lit.select(res, 3)
    hit = any(p.monograph_id == r["monograph"] for p in res.passages)
    ok += hit; any_ev += bool(res.passages)
    per_outcome.setdefault(r["outcome"], [0, 0]); per_outcome[r["outcome"]][0] += hit; per_outcome[r["outcome"]][1] += 1
    n_pass.append(len(res.passages))
    if res.passages: levels[res.passages[0].level] += 1
neg_levels = {"none": 0, "pair": 0, "class": 0}
for a, b in neg:
    r_ = lit.retrieve(a, b)
    lv_ = "none" if not r_.passages else ("pair" if any(p.level == "pair" for p in r_.passages) else "class")
    neg_levels[lv_] += 1
false_ctx = neg_levels["pair"] + neg_levels["class"]
new = dict(negatives_pair_level=pct(neg_levels["pair"], len(neg)), negatives_class_level=pct(neg_levels["class"], len(neg)), useful_evidence=pct(ok, len(rows)), any_evidence=pct(any_ev, len(rows)), negatives_given_context=pct(false_ctx, len(neg)),
           top_level_counts=levels, by_outcome={o: pct(h, n) for o, (h, n) in sorted(per_outcome.items())},
           median_passages=st.median(n_pass), latency_ms=dict(p50=round(1000 * st.median(lat)), p95=round(1000 * sorted(lat)[int(.95 * len(lat))])))
print("new retriever:", new, flush=True)

# ------------------------------------------------------------- typo + swap robustness
random.seed(5)
def typo(s):
    if len(s) < 5: return s
    i = random.randrange(1, len(s) - 2); return s[:i] + s[i + 1] + s[i] + s[i + 2:]
sub = random.sample(rows, 250); rob = {"baseline": 0, "typo_dense_baseline": 0, "typo_new": 0, "swapped_new": 0, "unperturbed_new": 0}
for r in sub:
    a, b, m = r["name_a"], r["name_b"], r["monograph"]
    rob["baseline"] += any(c.meta[i].get("monograph_id") == m for i, _ in baseline(a, b, 9.0))
    rob["typo_dense_baseline"] += any(c.meta[i].get("monograph_id") == m for i, _ in baseline(typo(a), typo(b), 9.0))
    rob["typo_new"] += any(p.monograph_id == m for p in lit.retrieve(typo(a), typo(b)).passages)
    rob["unperturbed_new"] += any(p.monograph_id == m for p in lit.retrieve(a, b).passages)
    rob["swapped_new"] += any(p.monograph_id == m for p in lit.retrieve(b, a).passages)
rob = {k: pct(v, len(sub)) for k, v in rob.items()}
print("robustness (250 pairs):", rob, flush=True)

# ------------------------------------------------------------- class-level set from the titles
random.seed(11)
cls_pairs = []
for mid, sides in lit.title_sides.items():
    if len(sides) != 2: continue
    def members(tokens):
        ks = set()
        for t in tokens:
            if t in names.class_members: ks |= names.class_members[t]
            elif t in names.name_key: ks.add(names.name_key[t])
        return ks
    is_class = [any(t in names.class_members for t in s) for s in sides]
    if not any(is_class): continue
    A, B = members(sides[0]), members(sides[1])
    if not A or not B: continue
    ka, kb = random.choice(sorted(A)), random.choice(sorted(B))
    if ka == kb: continue
    cls_pairs.append((names.key_name[ka], names.key_name[kb], mid, "both classes" if all(is_class) else "drug + class"))
random.shuffle(cls_pairs); cls_pairs = cls_pairs[:600]
cb = {"n": len(cls_pairs), "new_hit": 0, "baseline_hit": 0}
for a, b, mid, kind in cls_pairs:
    cb["new_hit"] += any(p.monograph_id == mid for p in lit.retrieve(a, b).passages)
    cb["baseline_hit"] += any(c.meta[i].get("monograph_id") == mid for i, _ in baseline(a, b, 0.70))
cb["new_hit"] = pct(cb["new_hit"], cb["n"]); cb["baseline_hit"] = pct(cb["baseline_hit"], cb["n"])
print("class-level expanded pairs:", cb, flush=True)

json.dump(dict(baseline=base, new=new, robustness=rob, class_level=cb, n_pos=len(rows), n_neg=len(neg)), open(OUT, "w"), indent=1)
print("wrote", OUT, round(time.time() - t0), "s")
