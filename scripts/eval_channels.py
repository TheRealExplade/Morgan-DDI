"""Does the ddi/ channel-overlap route add to Morgan's mechanism numbers?

Inputs (read-only): results/ddi_channels_813.json  (the ddi/ pipeline run on the 813 Stockley's pairs),
                    results/stockley-validation/pairs.csv (Morgan's engine outcome + enzymes on the same pairs),
                    the Stockley's monograph text (to check named enzymes).

Population: pairs whose monograph text names at least one CYP enzyme ("CYP-checkable"). For those, a system
is RIGHT when an enzyme it names is also named in the monograph, WRONG when the monograph names only other
CYPs, and silent when it names no CYP. Reported: recall = right / checkable pairs, precision = right /
(right + wrong). A route is only worth importing if the union beats Morgan alone on recall without
costing precision.
"""
import collections, csv, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ddiplus.corpus import get_corpus

c = get_corpus()
K = {(r["a"], r["b"]): r for r in json.load(open(ROOT / "results" / "ddi_channels_813.json"))}
rows = [r for r in csv.DictReader(open(ROOT / "results" / "stockley-validation" / "pairs.csv")) if r["monograph"]]
CYP = re.compile(r"\bCYP\s?([0-9][A-Z]?[0-9]*)\b", re.I)
cyps = lambda t: {"CYP" + m.upper() for m in CYP.findall(t)}
match = lambda a, b: a == b or a.startswith(b) or b.startswith(a)

def judge(enz, text_enz):
    if not enz: return "silent"
    return "right" if any(match(e, x) for e in enz for x in text_enz) else "wrong"

cnt = {s: collections.Counter() for s in ("morgan", "ddi_channels", "union")}
checkable = 0; per_outcome = collections.defaultdict(lambda: collections.Counter())
for r in rows:
    mono = " ".join(c.text[i] for i in c.mono.get(r["monograph"], []))
    te = cyps(mono)
    if not te: continue
    checkable += 1
    me = {"CYP" + m.upper() for m in CYP.findall(r.get("enzymes") or "")}
    k = K.get((r["name_a"], r["name_b"])) or {}
    ke = {e for e in (k.get("kalyan_enzymes") or []) if e.startswith("CYP")}
    for name, enz in (("morgan", me), ("ddi_channels", ke), ("union", me | ke)):
        cnt[name][judge(enz, te)] += 1
out = {"checkable_pairs": checkable}
for name, cn in cnt.items():
    right, wrong = cn["right"], cn["wrong"]
    out[name] = dict(right=right, wrong=wrong, silent=cn["silent"], recall=round(right / checkable, 3),
                     precision=round(right / max(1, right + wrong), 3))
out["gain_union_vs_morgan"] = dict(extra_right=out["union"]["right"] - out["morgan"]["right"],
                                   extra_wrong=out["union"]["wrong"] - out["morgan"]["wrong"],
                                   recall_delta=round(out["union"]["recall"] - out["morgan"]["recall"], 3))
# overall (not only CYP-checkable) reach, for context
mo = collections.Counter(r["outcome"] for r in rows)
dd = [k for k in K.values() if not k.get("error")]
out["overall_reach_813"] = dict(
    morgan_documented=round((mo["A"] + mo["D"]) / len(rows), 3), morgan_mechanism=round((mo["D"] + mo["B"]) / len(rows), 3),
    ddi_documented=round(sum(1 for k in dd if any(cl["tier"] == 1 for cl in k.get("claims", []))) / len(dd), 3),
    ddi_mechanism=round(sum(1 for k in dd if any(cl["tier"] and cl["tier"] >= 2 for cl in k.get("claims", []))) / len(dd), 3))
json.dump(out, open(ROOT / "results" / "channels_eval.json", "w"), indent=1)
print(json.dumps(out, indent=1))
