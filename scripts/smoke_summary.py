import json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ddiplus.digest import build_digest
from ddiplus.summarise import summarise

src = sys.argv[1] if len(sys.argv) > 1 else None
if src:
    data = json.load(open(src))
    data = data.get("data", data)
else:
    from ddiplus import analyse as A
    data = A.analyse(["warfarin", "fluconazole", "triazolam", "econazole", "apixaban", "warfarn"])
d = build_digest(data)
print("=== DIGEST GROUPS")
for g in d["groups"]:
    print(f"[{g['id']}]", g["text"][:600])
print("\n=== FIRST", json.dumps(d["first"][:4]))
t = time.time(); s = summarise(d)
print(f"\n=== SUMMARY ({s['rewritten']}/{s['total']} rewritten by BioMistral, {s['seconds']}s)")
for x in s["sentences"]:
    print(f"- [{x['mode']}] {x['text']}" + (f"   (rejected: {x['rejected']})" if x["rejected"] else ""))
