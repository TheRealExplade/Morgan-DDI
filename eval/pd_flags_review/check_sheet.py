"""Validate the filled PD flag review sheet and PRINT confirmed rows in data/curated/pd_flags.csv format (it never writes that file).

    python eval/pd_flags_review/check_sheet.py [path/to/pd_flags_review_sheet.csv]
"""
import csv, re, sys
from pathlib import Path
HERE = Path(__file__).parent
FLAGS = {"anticoagulant", "antiplatelet", "qt_prolonging", "serotonergic", "cns_depressant", "hyperkalaemic", "nephrotoxic"}
STRENGTH = {"strong", "moderate", "weak", "unknown"}
CITE = re.compile(r"^(Stockley2010:\S.*|FDA:label:[0-9a-fA-F-]{8,}|PMID:\d+)$")
path = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "pd_flags_review_sheet.csv"
rows = list(csv.DictReader(open(path, encoding="utf-8")))
col = {k.split(" ")[0].lower(): k for k in rows[0]}
errors, out, todo = [], [], 0
for i, r in enumerate(rows, 2):
    ok = r[col["confirm"]].strip().lower()
    if ok not in ("y", "n"): todo += 1; continue
    if ok == "n": continue
    flag, st, cite = r["pd_flag"].strip(), r[col["strength"]].strip().lower(), r[col["citation"]].strip()
    if flag not in FLAGS: errors.append(f"line {i}: unknown flag {flag!r}")
    if st not in STRENGTH: errors.append(f"line {i}: strength must be one of {sorted(STRENGTH)}")
    if not CITE.match(cite): errors.append(f"line {i}: citation {cite!r} is not Stockley2010:<ref> | FDA:label:<setid> | PMID:<n>")
    out.append([r["drug_name"].strip(), flag, st, cite, (r.get("note") or "").replace(",", ";")])
print(f"# {len(out)} confirmed, {todo} rows not yet decided, {len(errors)} errors", file=sys.stderr)
for e in errors: print("  " + e, file=sys.stderr)
if errors: sys.exit(1)
w = csv.writer(sys.stdout)
for o in out: w.writerow(o)
