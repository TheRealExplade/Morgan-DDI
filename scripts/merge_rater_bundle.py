"""Copy the filled bundle sheets back into the project's local sheets, by row order (row_id), then score.
    python scripts/merge_rater_bundle.py ../x3_rater_bundle
Writes data/x3_rater_sheet.filled.csv and data/handcheck_supplement_routes.filled.csv; runs x3_rater_agreement.py on the first.
"""
import csv, sys, subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
B = Path(sys.argv[1])
def rd(p): return list(csv.DictReader(open(p, encoding="utf-8")))
def wr(p, rows):
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
a = rd(ROOT/"data/x3_rater_sheet.csv"); fa = rd(B/"sheet_A.csv"); assert len(a) == len(fa)
col = [c for c in a[0] if c.startswith("RATER_verdict")][0]
for x, y in zip(a, fa):
    assert x["report"] == y["report"] and x["item"] == y["item"], y["row_id"]
    x[col] = y["verdict"]; x["rater_notes"] = y["notes"]
wr(ROOT/"data/x3_rater_sheet.filled.csv", a)
b = rd(ROOT/"data/handcheck_supplement_routes.csv"); fb = rd(B/"sheet_B.csv"); assert len(b) == len(fb)
for x, y in zip(b, fb):
    assert x["pair"] == y["pair"], y["row_id"]
    x["reviewer_perpetrator_action_correct(y/n)"] = y["perpetrator_action_correct"]
    x["reviewer_victim_is_substrate(y/n)"] = y["victim_is_substrate"]; x["notes"] = y["notes"]
wr(ROOT/"data/handcheck_supplement_routes.filled.csv", b)
subprocess.run([sys.executable, str(ROOT/"scripts/x3_rater_agreement.py"), str(ROOT/"data/x3_rater_sheet.filled.csv")])
