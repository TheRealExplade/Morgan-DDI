import csv, random, sys, collections
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ddiplus.corpus import get_corpus
from ddiplus.literature import Literature
from ddiplus.names import get_index
rows = [r for r in csv.DictReader(open(ROOT / "results" / "stockley-validation" / "pairs.csv")) if r["monograph"]]
c = get_corpus(); names = get_index(); lit = Literature(c, names)
random.seed(7)
known = {frozenset((r["name_a"].lower(), r["name_b"].lower())) for r in rows}
drugs = sorted({r["name_a"] for r in rows} | {r["name_b"] for r in rows})
neg = []
while len(neg) < 400:
    a, b = random.sample(drugs, 2)
    if frozenset((a.lower(), b.lower())) not in known: neg.append((a, b))
# --- negatives: which level / why
lv = collections.Counter(); why = collections.Counter(); ex = []
for a, b in neg:
    res = lit.retrieve(a, b)
    if not res.passages: lv["none"] += 1; continue
    p = res.passages[0]; lv[p.level] += 1; why[p.why] += 1
    if len(ex) < 8: ex.append((a, b, p.level, p.why, p.title, p.citation[:60]))
print("negatives top level:", dict(lv)); print("why:", dict(why))
for e in ex: print("  ", e)
# --- positive failures
fail = []
for r in rows:
    res = lit.retrieve(r["name_a"], r["name_b"])
    if not any(p.monograph_id == r["monograph"] for p in res.passages): fail.append((r, res))
print("failures:", len(fail))
kinds = collections.Counter()
for r, res in fail[:400]:
    mid = r["monograph"]; title = c.meta[c.mono[mid][0]].get("monograph_title")
    sides = lit.title_sides.get(mid)
    A = names.aliases(r["name_a"]); B = names.aliases(r["name_b"])
    ka, kb = names.key(r["name_a"]), names.key(r["name_b"])
    kinds["a_unkeyed" if not ka else "b_unkeyed" if not kb else "keyed"] += 1
for r, res in fail[:22]:
    mid = r["monograph"]; title = c.meta[c.mono[mid][0]].get("monograph_title")
    print(f"- {r['name_a']} + {r['name_b']} | title: {title} | sides {lit.title_sides.get(mid)} | A={sorted(names.aliases(r['name_a']))[:4]} B={sorted(names.aliases(r['name_b']))[:4]} | classesA={sorted(names.classes(r['name_a']))[:3]}")
print(kinds)
