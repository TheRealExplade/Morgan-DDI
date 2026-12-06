import sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ddiplus.literature import Literature
from ddiplus.narrate import narrate_passage

lit = Literature()
pairs = [("Topotecan", "Probenecid"), ("Metronidazole", "Amiodarone"), ("Probenecid", "Heparin"), ("Theophylline", "Ribavirin"),
         ("Fluorouracil", "Methotrexate"), ("Vasopressin", "Nicotine")]
for a, b in pairs:
    res = lit.retrieve(a, b)
    sel = lit.select(res, 2)
    A = lit.names.aliases(a); B = lit.names.aliases(b)
    print(f"\n=== {a} + {b}: {len(res.passages)} passages")
    for i, p in enumerate(sel, 1):
        t = time.time()
        n = narrate_passage(f"P{i}", a, b, p.text, [A, B])
        print(f"[{p.section}] {p.excerpt[:200]}")
        print(f"  -> ({n.mode}, attempts {n.attempts}, {n.seconds:.1f}s) {n.text}")
        if n.mode == "quoted" or n.first_reasons: print(f"     first raw: {n.first_raw[:140]!r} | reasons: {n.first_reasons}")
