"""Re-measure the supplement's gain with the shipped module (not with ddi/'s own run).

Same 813 Stockley's pairs, same enzyme check as eval_channels.py:
  right  = the monograph text names an enzyme the route names; wrong = it names only other CYPs;
  silent = no CYP named by that system. Population = pairs whose monograph names a CYP.
Morgan's side comes from results/stockley-validation/pairs.csv (its committed outputs).
"""
import collections, csv, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ddiplus.corpus import get_corpus
from ddiplus.names import get_index
from ddiplus.supplement import get_supplement

c, names, sup = get_corpus(), get_index(), get_supplement()
rows = [r for r in csv.DictReader(open(ROOT / "results" / "stockley-validation" / "pairs.csv")) if r["monograph"]]
CYP = re.compile(r"\bCYP\s?([0-9][A-Z]?[0-9]*)\b", re.I)
cyps = lambda t: {"CYP" + m.upper() for m in CYP.findall(t)}
match = lambda a, b: a == b or a.startswith(b) or b.startswith(a)
judge = lambda enz, te: "silent" if not enz else ("right" if any(match(e, x) for e in enz for x in te) else "wrong")

cnt = {s: collections.Counter() for s in ("morgan", "supplement", "union")}
# Direction check (lexical proxy). The enzyme check above does not look at what the route says the perpetrator does. For every route whose enzyme the
# monograph names, ask whether the monograph's wording supports the route's verb: "inhibit*" for an inhibitor route, "induc*" for an inducer route.
# agree = only the matching verb appears; conflict = only the opposite verb appears; unclear = neither or both. A reviewer's hand check (see
# scripts/handcheck_supplement_routes.py) is still the real test of whether the claim is true; this only catches routes the text contradicts.
VERB = {"inhibitor": re.compile(r"inhibit", re.I), "inducer": re.compile(r"\binduc(?:e|er|es|ed|ing|tion)\b|enzyme.induc", re.I)}
dirn = {a: collections.Counter() for a in ("inhibitor", "inducer")}
chk = 0; doc_m = doc_s = doc_u = linked = 0; mech_m = mech_s = 0
for r in rows:
    ka, kb = names.key(r["name_a"]), names.key(r["name_b"])
    m_doc = r["outcome"] in ("A", "D"); m_mech = r["outcome"] in ("B", "D")
    s_doc = bool(ka and kb and sup.documented(ka, kb))
    routes = sup.routes(ka, kb) if ka and kb else []
    doc_m += m_doc; doc_s += s_doc; doc_u += (m_doc or s_doc); mech_m += m_mech; mech_s += bool(routes)
    mono = " ".join(c.text[i] for i in c.mono.get(r["monograph"], []))
    te = cyps(mono)
    if not te: continue
    chk += 1
    me = {"CYP" + m.upper() for m in CYP.findall(r.get("enzymes") or "")}
    se = {x.gene for x in routes if x.kind == "enzyme" and x.gene.startswith("CYP")}
    for k, enz in (("morgan", me), ("supplement", se), ("union", me | se)): cnt[k][judge(enz, te)] += 1
    for x in routes:
        if x.kind != "enzyme" or not any(match(x.gene, t) for t in te): continue
        own, other = VERB[x.action], VERB["inducer" if x.action == "inhibitor" else "inhibitor"]
        has_own, has_other = bool(own.search(mono)), bool(other.search(mono))
        dirn[x.action]["agree" if has_own and not has_other else "conflict" if has_other and not has_own else "unclear"] += 1
n = len(rows)
out = {"pairs": n, "cyp_checkable_pairs": chk,
       "documented_reach": dict(morgan_ddinter=round(doc_m / n, 3), supplement_drugbank=round(doc_s / n, 3), union=round(doc_u / n, 3)),
       "mechanism_reach_all_pairs": dict(morgan_rules=round(mech_m / n, 3), supplement_routes=round(mech_s / n, 3))}
for k, cn in cnt.items():
    out[k] = dict(right=cn["right"], wrong=cn["wrong"], silent=cn["silent"], recall=round(cn["right"] / chk, 3),
                  precision=round(cn["right"] / max(1, cn["right"] + cn["wrong"]), 3))
out["supplement_direction_lexical_proxy"] = {a: dict(c, precision=round(c["agree"] / max(1, c["agree"] + c["conflict"]), 3)) for a, c in dirn.items()}
json.dump(out, open(ROOT / "results" / "supplement_eval.json", "w"), indent=1)
print(json.dumps(out, indent=1))
