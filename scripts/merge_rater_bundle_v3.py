"""Merge the filled v3 rater sheet back and compute the human-rated v3 figures.

    python scripts/merge_rater_bundle_v3.py <folder with the filled sheet_v3.csv>

Reads data/x3_rater_sheet_v3.csv (same rows, same order, with the judge's verdicts) and data/x3_records_v3.jsonl.
Writes data/x3_rater_sheet_v3.filled.csv and results/x3_rater_v3.json (counts only, no source text). Reports:
  P12  person-judge agreement on sentences (SUPPORTED vs anything else) and Cohen's kappa, and per report;
  P7/P8 the person's unsupported-claim rate and narration support (LLM-written sentences only);
  R1   the person's relevance precision over every shown passage (pass >= 0.80, hard fail < 0.60);
  R2   the person's relevant share among the excluded sample (pass <= 0.20, hard fail > 0.40). In v3 every sampled chunk was
       rejected by the retriever's rules (PASS_CRITERIA_v3); the split is kept as a check and should show only rejected_by_rules.
"""
import csv, json, sys, collections
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
src = list(csv.DictReader(open(ROOT / "data" / "x3_rater_sheet_v3.csv", encoding="utf-8")))
fill = list(csv.DictReader(open(Path(sys.argv[1]) / "sheet_v3.csv", encoding="utf-8")))
assert len(src) == len(fill), (len(src), len(fill))
rc = [c for c in src[0] if c.startswith("RATER_verdict")][0]
for x, y in zip(src, fill):
    assert x["report"] == y["report"] and x["item"] == y["item"], y["row_id"]
    x[rc] = y["verdict"].strip().upper(); x["rater_notes"] = y["notes"]
with open(ROOT / "data" / "x3_rater_sheet_v3.filled.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(src[0])); w.writeheader(); w.writerows(src)
recs = {json.loads(l)["id"]: json.loads(l) for l in open(ROOT / "data" / "x3_records_v3.jsonl")}
def rate(n, d): return round(n / d, 3) if d else None
out = {}
sent = [x for x in src if x["item"].split(":")[0] in ("summary", "narration") and x[rc]]
if sent:
    a = [x[rc] == "SUPPORTED" for x in sent]; b = [x["judge_model_verdict"].strip().upper() == "SUPPORTED" for x in sent]
    n = len(sent); po = sum(p == q for p, q in zip(a, b)) / n; pa, pb = sum(a) / n, sum(b) / n; pe = pa * pb + (1 - pa) * (1 - pb)
    per = collections.defaultdict(list)
    for x, p, q in zip(sent, a, b): per[x["report"]].append(p == q)
    out["P12_agreement"] = dict(sentences=n, agreement=round(po, 3), kappa=round((po - pe) / (1 - pe), 3) if pe < 1 else None,
                                reports_all_agree=sum(all(v) for v in per.values()), reports=len(per), pass_threshold=0.80)
    out["P7_person_unsupported_or_partly"] = dict(bad=sum(not p for p in a), rated=n, rate=rate(sum(not p for p in a), n), pass_max=0.02, hard_fail_above=0.05)
    nar = [x for x in sent if x["item"].startswith("narration")]
    out["P8_person_narration_support"] = dict(supported=sum(x[rc] == "SUPPORTED" for x in nar), rated=len(nar),
                                              rate=rate(sum(x[rc] == "SUPPORTED" for x in nar), len(nar)), pass_min=0.95, hard_fail_below=0.90)
shown = [x for x in src if x["item"].startswith("shown_passage") and x[rc]]
if shown:
    rel = sum(x[rc] == "RELEVANT" for x in shown)
    out["R1_person_relevance_precision"] = dict(relevant=rel, rated=len(shown), rate=rate(rel, len(shown)), pass_min=0.80, hard_fail_below=0.60,
                                                judge_agreement=rate(sum(x[rc] == x["judge_model_verdict"].strip().upper() for x in shown), len(shown)))
excl = [x for x in src if x["item"] == "excluded_passage" and x[rc]]
if excl:
    def returned(x):
        r = recs[x["report"]]; ret = set(r["retrieval"]["returned"])
        for c in r["excluded_candidates"]:
            if c["citation"] == x["shown_text"] and c["text"] == x["evidence_to_check_against"]: return c["idx"] in ret
        return None
    split = collections.Counter((("returned_not_shown" if returned(x) else "rejected_by_rules"), x[rc]) for x in excl)
    rel = sum(x[rc] == "RELEVANT" for x in excl)
    out["R2_person_excluded_relevant_share"] = dict(relevant=rel, rated=len(excl), rate=rate(rel, len(excl)), pass_max=0.20, hard_fail_above=0.40,
                                                    split={f"{k[0]}:{k[1]}": v for k, v in split.items()})
out["unfilled_rows"] = sum(1 for x in src if not x[rc])
(ROOT / "results").mkdir(exist_ok=True)      # the handoff zip has no results/ folder
json.dump(out, open(ROOT / "results" / "x3_rater_v3.json", "w"), indent=1)
print(json.dumps(out, indent=1))
