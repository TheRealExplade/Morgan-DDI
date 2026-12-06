"""Score the second person's check of the X3 evaluation.

    python scripts/x3_rater_agreement.py [data/x3_rater_sheet.csv]

The sheet (made by `eval_x3.py ratersheet`) has one row per LLM-written sentence and per shown passage. The rater fills the RATER_verdict column:
SUPPORTED / PARTLY / UNSUPPORTED for a sentence, RELEVANT / NOT_RELEVANT for a passage. We report:
  * sentence-level agreement with the judge model (binary: SUPPORTED vs anything else) and Cohen's kappa;
  * report-level agreement: the share of the rater's reports where every sentence verdict agrees with the judge;
  * the rater's own unsupported-claim rate and passage precision (the human reference for the paper's table).
Single rater is fine if the paper says so.
"""
import csv, collections, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "x3_rater_sheet.csv"
rows = list(csv.DictReader(open(path)))
col = [c for c in rows[0] if c.startswith("RATER_verdict")][0]
sent = [r for r in rows if not r["item"].startswith("shown_passage") and r[col].strip()]
psg = [r for r in rows if r["item"].startswith("shown_passage") and r[col].strip()]
bin_ = lambda v: v.strip().upper() == "SUPPORTED"
if sent:
    a = [bin_(r[col]) for r in sent]; b = [bin_(r["judge_model_verdict"]) for r in sent]
    n = len(sent); agree = sum(x == y for x, y in zip(a, b)); po = agree / n
    pa, pb = sum(a) / n, sum(b) / n; pe = pa * pb + (1 - pa) * (1 - pb)
    kappa = (po - pe) / (1 - pe) if pe < 1 else float("nan")
    reports = collections.defaultdict(list)
    for r, x, y in zip(sent, a, b): reports[r["report"]].append(x == y)
    full = sum(all(v) for v in reports.values())
    print(f"sentences rated: {n}; agreement with judge: {agree}/{n} = {po:.3f}; Cohen's kappa = {kappa:.3f}")
    print(f"reports where every sentence agrees: {full}/{len(reports)}")
    print(f"rater's unsupported-or-partly rate: {sum(1 for x in a if not x)}/{n} = {sum(1 for x in a if not x) / n:.3f}")
    print("rater verdicts:", dict(collections.Counter(r[col].strip().upper() for r in sent)))
if psg:
    rel = sum(r[col].strip().upper() == "RELEVANT" for r in psg)
    print(f"passages rated: {len(psg)}; relevant: {rel} = {rel / len(psg):.3f}")
    by = collections.defaultdict(lambda: [0, 0])
    for r in psg: by[r["item"]][0] += r[col].strip().upper() == "RELEVANT"; by[r["item"]][1] += 1
    print({k: f"{a}/{b}" for k, (a, b) in by.items()})
if not sent and not psg: print("no rater verdicts filled in yet")
