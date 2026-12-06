"""Draw a fixed, stratified sample of DrugBank routes for a person to hand-check.

The 'precision' in results/supplement_eval.json is NOT a correctness check of direction: a route counts as "right" when the monograph names the same
CYP enzyme, whatever the route says the perpetrator does to it (inhibit or induce). This sheet is for a reviewer to judge the claim itself:
does perpetrator P really inhibit/induce enzyme E, and is V really a substrate of E? Columns are DrugBank's raw annotations; the monograph is
represented only by the CYP names it mentions (no Stockley's text). Local file: it holds DrugBank-derived annotations, so it stays out of git.

    python scripts/handcheck_supplement_routes.py   ->   data/handcheck_supplement_routes.csv
"""
import csv, random, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ddiplus.corpus import get_corpus
from ddiplus.names import get_index
from ddiplus.supplement import get_supplement

c, names, sup = get_corpus(), get_index(), get_supplement()
CYP = re.compile(r"\bCYP\s?([0-9][A-Z]?[0-9]*)\b", re.I)
rows = [r for r in csv.DictReader(open(ROOT / "results" / "stockley-validation" / "pairs.csv")) if r["monograph"]]
pool = {"cyp_inhibition": [], "cyp_induction": []}
for r in rows:
    ka, kb = names.key(r["name_a"]), names.key(r["name_b"])
    if not (ka and kb): continue
    mono = " ".join(c.text[i] for i in c.mono.get(r["monograph"], []))
    named = sorted({"CYP" + m.upper() for m in CYP.findall(mono)})
    for rt in sup.routes(ka, kb):
        if rt.kind == "enzyme" and rt.mechanism in pool:
            pool[rt.mechanism].append((r["name_a"], r["name_b"], rt, ka, named, sup.pk[rt.perpetrator][("enzyme", rt.gene)], sup.pk[rt.victim][("enzyme", rt.gene)]))
rng = random.Random(7)
out = ROOT / "data" / "handcheck_supplement_routes.csv"
with open(out, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["pair", "route_as_reported", "perpetrator_raw_actions", "victim_raw_actions", "monograph_names_cyps", "eval_would_call_it", "reviewer_perpetrator_action_correct(y/n)", "reviewer_victim_is_substrate(y/n)", "notes"])
    for mech, items in pool.items():
        for a, b, rt, ka, named, pa, va in rng.sample(items, min(30, len(items))):
            w.writerow([f"{a} + {b}", f"{(a if rt.perpetrator == ka else b)} {rt.action} of {rt.gene} -> {(b if rt.perpetrator == ka else a)}",
                        "|".join(sorted(pa)), "|".join(sorted(va)), " ".join(named), "right" if rt.gene in named else ("wrong" if named else "silent"), "", "", ""])
print(f"wrote {out}; pool sizes {({k: len(v) for k, v in pool.items()})}")
