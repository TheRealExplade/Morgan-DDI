"""Read-only: why rows were excluded. Uses curate()'s own audit rows.

Writes nothing. Does not import or modify anything in curate.py beyond calling
the public curate() and reading its module constants.
"""
import csv
import json
import math
import sys
from collections import Counter
from pathlib import Path

from ddi.property_ml.curate import ENDPOINTS, UNIT_NM, curate, present, relation_of

TARGETS = [("cyp3a4", "data/raw/chembl/cyp3a4_api_activities_raw.csv"),
           ("cyp2d6", "data/raw/chembl/cyp2d6_api_activities_raw.csv")]


def value_problem(row):
    """Mirror curate()'s measurement parse to name the specific failure."""
    rel = relation_of(row["Standard Relation"])
    raw_unit = row["Standard Units"]
    unit = raw_unit.lower().replace("μ", "u").replace("µ", "u")
    problems = []
    if not present(row["Standard Value"]):
        problems.append("value_absent")
    else:
        try:
            value = float(row["Standard Value"])
        except ValueError:
            problems.append("value_not_numeric")
            value = None
        if value is not None:
            if unit not in UNIT_NM:
                problems.append(f"unit_unknown:{raw_unit.strip() or '<blank>'}")
            else:
                nm = value * UNIT_NM[unit]
                if not math.isfinite(nm):
                    problems.append("not_finite")
                elif nm <= 0:
                    problems.append("non_positive")
    if rel not in {"=", "<", ">", "<=", ">="}:
        problems.append(f"relation_unusable:{rel or '<blank>'}")
    return problems or ["(parses cleanly - excluded earlier)"]


def main():
    out = {}
    for name, path in TARGETS:
        p = Path(path)
        print(f"\n################ {name}  {p}", flush=True)
        endpoint = ENDPOINTS[name]
        _, audits, report = curate(p, endpoint)
        with p.open(encoding="utf-8-sig", newline="") as fh:
            raw = {i: r for i, r in enumerate(csv.DictReader(fh), 2)}

        by_reason = Counter(a["exclusion"] for a in audits)
        print("exclusion totals:", json.dumps(dict(by_reason.most_common()), indent=2))

        # --- 1. Action Type on other_action rows
        oa = [raw[a["record"]] for a in audits if a["exclusion"] == "other_action"]
        print(f"\n-- other_action rows: {len(oa)}")
        print("   Action Type value counts:")
        for v, n in Counter(r["Action Type"].strip() or "<blank>" for r in oa).most_common():
            print(f"     {n:6d}  {v}")
        print("   their Standard Relation:",
              dict(Counter(r["Standard Relation"].strip() or "<blank>" for r in oa).most_common(6)))
        print("   would they otherwise have been eligible? (Assay Type/BAO/organism ok):")
        print("     Assay Type:", dict(Counter(r["Assay Type"] for r in oa).most_common(5)))
        print("     BAO Label:", dict(Counter(r["BAO Label"] for r in oa).most_common(5)))

        # --- 2. invalid_measurement breakdown
        im = [raw[a["record"]] for a in audits if a["exclusion"] == "invalid_measurement"]
        print(f"\n-- invalid_measurement rows: {len(im)}")
        print("   by relation:",
              dict(Counter(relation_of(r["Standard Relation"]) or "<blank>" for r in im).most_common()))
        print("   by units:",
              dict(Counter(r["Standard Units"].strip() or "<blank>" for r in im).most_common(8)))
        probs = Counter()
        for r in im:
            for pr in value_problem(r):
                probs[pr] += 1
        print("   by problem:")
        for v, n in probs.most_common():
            print(f"     {n:6d}  {v}")

        out[name] = {"excluded_rows": report["excluded_rows"],
                     "rows": report["rows"],
                     "labelled": report["labelled_structures"],
                     "positive": report["positive"],
                     "action_type_counts": dict(Counter(
                         r["Action Type"].strip() or "<blank>" for r in oa).most_common()),
                     "invalid_problems": dict(probs.most_common())}

    # --- 3. compare with frozen
    frozen = json.loads(Path("models/p1-chembl-cyp3a4-v1/curation.json").read_text())
    print("\n\n################ exclusion comparison")
    cols = [("frozen 3A4 (web UI)", frozen["excluded_rows"]),
            ("v37-api 3A4", out["cyp3a4"]["excluded_rows"]),
            ("v37-api 2D6", out["cyp2d6"]["excluded_rows"])]
    keys = sorted({k for _, c in cols for k in c})
    print(f"{'exclusion':30s}" + "".join(f"{t:>22s}" for t, _ in cols))
    for k in keys:
        print(f"{k:30s}" + "".join(f"{c.get(k, 0):>22d}" for _, c in cols))
    print(f"{'TOTAL excluded':30s}" + "".join(f"{sum(c.values()):>22d}" for _, c in cols))
    print(f"{'raw rows':30s}{frozen['rows']:>22d}{out['cyp3a4']['rows']:>22d}{out['cyp2d6']['rows']:>22d}")


if __name__ == "__main__":
    sys.exit(main())
