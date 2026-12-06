"""Multi-drug QA run against the LIVE app (POST /api/report and /api/narrate on 127.0.0.1:8100).

    .venv/bin/python eval/qa_multidrug/run_qa.py      -> data/qa_multidrug/raw.json (local: holds source text)
                                                        -> eval/qa_multidrug/qa_results.json (no source text)
Exploratory QA, not a paper evaluation. Expected interactions are in expected.py (hash in expected.sha256, written before any run).
"""
import hashlib, itertools, json, random, re, sys, time
from math import comb
from pathlib import Path
import requests
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(Path(__file__).parent))
want = (Path(__file__).parent / "expected.sha256").read_text().split()[0]
assert hashlib.sha256((Path(__file__).parent / "expected.py").read_bytes()).hexdigest() == want, "expected.py changed after it was frozen"
from expected import LISTS, E
from ddi import phrases
URL = "http://127.0.0.1:8100"
PERMITTED = [phrases.NO_MECHANISM, phrases.BELOW_THRESHOLD, phrases.OUTSIDE_DOMAIN]
NO_REC = re.compile(r"^No interaction record found in the sources searched \(.+\)\.$")

def call(names):
    t = time.time(); r = requests.post(URL + "/api/report", json={"names": names}, timeout=900)
    return r.status_code, (r.json() if r.headers.get("content-type", "").startswith("application/json") else {"raw": r.text[:300]}), round(time.time() - t, 1)

def short_pair(p):
    lit = p.get("literature") or {}
    return dict(names=p["names"], keys=p["keys"], tiers=p["tiers"], category=p["category"], absence=p["absence"],
                findings=[dict(rule=f.get("rule_id"), mech=f.get("mechanism"), perp=f.get("perpetrator"), victim=f.get("victim"), gene=f.get("gene"),
                               direction=f.get("direction"), tier=f.get("tier"), framing=f.get("framing"), weakest=f.get("weakest")) for f in p.get("findings", [])],
                documented_mech=(p.get("documented") or {}).get("mechanism_text"),
                lit=[dict(level=x.get("level"), cite=x["citation"], section=x.get("section")) for x in lit.get("passages", [])],
                drugbank=bool((p.get("supplement") or {}).get("documented")), effect_best=p.get("effect_best"))

def invariants(names, status, d):
    out = []
    if status != 200: return [f"HTTP {status}"]
    D = d["data"]; html = d.get("html", "")
    ps = D["pairs"]; uniq = len({n.lower() for n in names})
    resolved = len(D.get("inputs") or []) if isinstance(D.get("inputs"), list) else None
    out_n = len(ps)
    for p in ps:
        if list(p["keys"]) != sorted(p["keys"]): out.append(f"unsorted pair key {p['names']}")
        if not set(p["tiers"]) <= {1, 2, 3, 4}: out.append(f"bad tier {p['tiers']}")
        for a in p["absence"]:
            if a not in PERMITTED and not NO_REC.match(a): out.append(f"non-permitted absence phrase: {a[:80]}")
    hits = phrases.forbidden_hits(html)
    if hits: out.append(f"forbidden phrasing in html: {hits[:3]}")
    if not D.get("prototype"): out.append("no prototype label in data")
    keys = [tuple(p["keys"]) for p in ps]
    if len(set(keys)) != len(keys): out.append("duplicate pair records")
    return out, out_n, uniq

def judge_expected(sp, exp):
    a, b, imp, kind, det = exp
    r = dict(pair=f"{a} + {b}", importance=imp, kind=kind, tiers=sp["tiers"], category=sp["category"])
    r["detected"] = bool(sp["tiers"])
    fs = sp["findings"]
    if kind in ("pk_up", "pk_down", "prodrug_down"):
        perp, vic, enz = det
        right = [f for f in fs if f["perp"] == perp and f["victim"] == vic]
        swapped = [f for f in fs if f["perp"] == vic and f["victim"] == perp]
        up = lambda f: bool(re.search(r"increase", f["direction"] or "", re.I)); down = lambda f: bool(re.search(r"decrease|reduc|lower", f["direction"] or "", re.I))
        if kind == "pk_up": r["mechanism"] = "right" if any(up(f) for f in right) else ("wrong direction" if right else ("swapped roles only" if swapped else "no mechanism finding"))
        if kind == "pk_down": r["mechanism"] = "right" if any(down(f) for f in right) else ("wrong direction" if right else ("swapped roles only" if swapped else "no mechanism finding"))
        if kind == "prodrug_down":
            r["mechanism"] = ("MISLEADING: says victim exposure increases (prodrug: activation falls)" if any(up(f) for f in right)
                              else "right" if any(down(f) for f in right) else "no mechanism finding")
        if swapped: r["swapped_findings"] = [f"{f['perp']}->{f['victim']} {f['gene']} {f['direction']}" for f in swapped]
    elif kind == "intended":
        r["mechanism"] = "framed as intended" if any(f["framing"] == "intended_effect" for f in fs) else ("findings present, not framed intended" if fs else "no mechanism finding")
    else:
        r["mechanism"] = "pd (rules for PD inactive by design)"
    r["findings"] = [f"{f['perp']}->{f['victim']} {f['mech']} {f['gene']} T{f['tier']} [{f['framing']}] {f['direction']}" for f in fs]
    r["lit_top"] = [x["cite"][-70:] for x in sp["lit"][:3]]
    return r

raw, res = {}, dict(lists={}, robustness={}, narration=[])
exp_by = {frozenset((a, b)): e for e in E for a, b in [e[:2]]}
for lid, names in LISTS.items():
    st, d, secs = call(names); raw[lid] = d
    inv, n_out, uniq = invariants(names, st, d)
    sps = {frozenset(p["names"]): short_pair(p) for p in d["data"]["pairs"]} if st == 200 else {}
    exp_rows = [judge_expected(sps[k], e) for k, e in exp_by.items() if k <= set(names) and k in sps]
    missing_pairs = [f"{a} + {b}" for a, b in itertools.combinations(names, 2) if frozenset((a, b)) not in sps]
    unexpected = [dict(pair=" + ".join(sp["names"]), tiers=sp["tiers"], category=sp["category"],
                       findings=[f"{f['perp']}->{f['victim']} {f['mech']} {f['gene']} T{f['tier']} {f['direction']}" for f in sp["findings"]],
                       lit_top=[x["cite"][-70:] for x in sp["lit"][:3]]) for k, sp in sps.items() if k not in exp_by]
    res["lists"][lid] = dict(drugs=names, n=len(names), seconds=secs, pairs_expected=comb(len(names), 2), pairs_returned=n_out,
                             missing_pairs=missing_pairs, invariant_violations=inv, expected=exp_rows, other_pairs=unexpected)
    print(lid, len(names), "drugs", secs, "s", "pairs", n_out, "violations", len(inv), flush=True)

def tier_map(d): return {frozenset(p["names"]): (tuple(p["tiers"]), p["category"], tuple(sorted((f["perp"], f["victim"], f["gene"]) for f in short_pair(p)["findings"]))) for p in d["data"]["pairs"]}
rng = random.Random(7)
for lid in ("L5a", "L7"):
    sh = LISTS[lid][:]; rng.shuffle(sh); st, d, secs = call(sh); raw[lid + "_shuffled"] = d
    a, b = tier_map(raw[lid]), tier_map(d)
    res["robustness"][f"order:{lid}"] = dict(order=sh, identical=a == b, diffs=[" + ".join(sorted(k)) for k in a if a.get(k) != b.get(k)])
probes = {
 "duplicate": ["warfarin", "warfarin", "aspirin"],
 "case": ["WARFARIN", "Aspirin"],
 "typo": ["warfrin", "fluconazol"],
 "synonym_acetaminophen": ["acetaminophen", "warfarin"],
 "synonym_cyclosporin": ["cyclosporine", "rosuvastatin"],
 "unknown_drug": ["notadrugxyz", "warfarin", "aspirin"],
 "biologic": ["insulin", "metformin", "warfarin"],
 "mixture": ["co-trimoxazole", "warfarin", "methotrexate"],
 "eight": ["warfarin", "aspirin", "fluconazole", "simvastatin", "clarithromycin", "digoxin", "amiodarone", "omeprazole"],
 "nine_over_limit": ["warfarin", "aspirin", "fluconazole", "simvastatin", "clarithromycin", "digoxin", "amiodarone", "omeprazole", "sertraline"],
 "one_drug": ["warfarin"],
}
for k, names in probes.items():
    st, d, secs = call(names); raw["probe_" + k] = d
    row = dict(input=names, status=st, seconds=secs)
    if st == 200:
        D = d["data"]; row["pairs"] = len(D["pairs"]); row["pair_names"] = [" + ".join(p["names"]) for p in D["pairs"]][:12]
        row["inputs"] = json.dumps(D.get("inputs"), default=str)[:600]
        row["violations"] = invariants(names, st, d)[0]
        row["tiers"] = {" + ".join(p["names"]): p["tiers"] for p in D["pairs"]}
    else:
        row["body"] = json.dumps(d)[:300]
    res["robustness"][k] = row
    print("probe", k, st, secs, flush=True)
# narration on the major expected pairs that show literature
for e in [e for e in E if e[2] == "major"]:
    a, b = e[0], e[1]
    t = time.time(); r = requests.post(URL + "/api/narrate", json={"a": a, "b": b}, timeout=900)
    ns = r.json().get("narrations", []) if r.status_code == 200 else []
    res["narration"].append(dict(pair=f"{a} + {b}", status=r.status_code, seconds=round(time.time() - t, 1),
                                 items=[dict(mode=n["mode"], attempts=n.get("attempts"), cite=n["citation"][-70:]) for n in ns]))   # text stays in data/ (source-derived)
    print("narrate", a, b, r.status_code, flush=True)
    raw.setdefault("narrations", {})[f"{a}+{b}"] = ns
json.dump(raw, open(ROOT / "data" / "qa_multidrug" / "raw.json", "w"), default=str)
json.dump(res, open(Path(__file__).parent / "qa_results.json", "w"), indent=1, default=str)
print("done")
