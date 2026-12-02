"""Checkpoint 3: validate the r2 fetcher output against the frozen CYP3A4 CSV.

Read-only. Writes nothing. Joins on the agreed composite key, reports
uniqueness, one-sided rows, per-column agreement over every column curate()
reads, then curates both and compares exclusions and label sets.
"""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from ddi.property_ml.curate import CYP3A4, FIELDS, curate, present, relation_of

FROZEN = Path("data/raw/chembl/cyp3a4_activities_raw.csv")
R2 = Path("data/raw/chembl/cyp3a4_v37_api_r2_activities_raw.csv")

KEY = ["Molecule ChEMBL ID", "Assay ChEMBL ID", "Standard Type",
       "Standard Relation", "Standard Value"]
KEY_FALLBACK = KEY + ["Document ChEMBL ID", "Standard Units"]


def load(path):
    with path.open(encoding="utf-8-sig", newline="") as fh:
        dialect = csv.Sniffer().sniff(fh.readline(), delimiters=",;\t")
        fh.seek(0)
        return list(csv.DictReader(fh, dialect=dialect)), dialect


def norm_num(v):
    """Compare 11000 and 11000.0 as equal; leave non-numerics alone."""
    s = (v or "").strip()
    try:
        f = float(s)
        return f"{f:.6g}"
    except ValueError:
        return s


def cell(row, col):
    """Normalise the two cosmetic differences curate() itself normalises:
    the frozen export wraps relations as \'=\' and writes absent text as the
    literal string None (curate.relation_of strips quotes; curate.present
    treats 'none' as absent)."""
    v = (row.get(col) or "").strip()
    if col == "Standard Relation":
        return relation_of(v)
    if col == "Standard Value":
        return norm_num(v)
    return "" if not present(v) else v


def keyed(rows, fields):
    out = defaultdict(list)
    for r in rows:
        out[tuple(cell(r, f) for f in fields)].append(r)
    return out


def main():
    frozen, fdia = load(FROZEN)
    r2, rdia = load(R2)
    print(f"frozen: {len(frozen)} rows, delimiter={fdia.delimiter!r}")
    print(f"r2    : {len(r2)} rows, delimiter={rdia.delimiter!r}")

    # ---- uniqueness of the join key on both sides
    print("\n=== join-key uniqueness")
    chosen, fk, rk = None, None, None
    for name, fields in (("primary", KEY), ("fallback", KEY_FALLBACK)):
        fk_, rk_ = keyed(frozen, fields), keyed(r2, fields)
        fdup = sum(len(v) - 1 for v in fk_.values() if len(v) > 1)
        rdup = sum(len(v) - 1 for v in rk_.values() if len(v) > 1)
        print(f"  {name:9s} frozen: {len(fk_)} keys, {fdup} duplicate rows | "
              f"r2: {len(rk_)} keys, {rdup} duplicate rows")
        if chosen is None and fdup == 0 and rdup == 0:
            chosen, fk, rk = name, fk_, rk_
    if chosen is None:
        chosen = "fallback (duplicates remain -> multiset match)"
        fk, rk = keyed(frozen, KEY_FALLBACK), keyed(r2, KEY_FALLBACK)
    print(f"  using: {chosen}")
    multiset_rows = sum(min(len(fk[k]), len(rk[k])) for k in set(fk) & set(rk)
                        if len(fk[k]) > 1 or len(rk[k]) > 1)
    print(f"  shared keys with >1 row on either side: "
          f"{sum(1 for k in set(fk) & set(rk) if len(fk[k]) > 1 or len(rk[k]) > 1)}")
    print(f"  rows needing multiset fallback: {multiset_rows}")

    # ---- one-sided rows
    only_f = sorted(set(fk) - set(rk))
    only_r = sorted(set(rk) - set(fk))
    shared = sorted(set(fk) & set(rk))
    print("\n=== row membership")
    print(f"  shared keys        : {len(shared)}")
    print(f"  frozen-only keys   : {len(only_f)}  (rows {sum(len(fk[k]) for k in only_f)})")
    print(f"  r2-only keys       : {len(only_r)}  (rows {sum(len(rk[k]) for k in only_r)})")
    if only_f:
        print("  frozen-only sample units/relations:",
              dict(Counter((fk[k][0]["Standard Units"] or "<blank>",
                            fk[k][0]["Standard Relation"] or "<blank>")
                           for k in only_f).most_common(5)))
    if only_r:
        print("  r2-only sample units/relations:",
              dict(Counter((rk[k][0]["Standard Units"] or "<blank>",
                            rk[k][0]["Standard Relation"] or "<blank>")
                           for k in only_r).most_common(5)))

    # ---- per-column agreement over the columns curate() reads
    print("\n=== per-column agreement on shared keys (columns curate() reads)")
    agree, disagree_examples = {}, {}
    for col in sorted(FIELDS):
        same = diff = 0
        for k in shared:
            a, b = fk[k][0], rk[k][0]
            av, bv = cell(a, col), cell(b, col)
            if av == bv:
                same += 1
            else:
                diff += 1
                if col not in disagree_examples:
                    disagree_examples[col] = (av[:60], bv[:60])
        agree[col] = (same, diff)
    width = max(len(c) for c in agree)
    for col, (same, diff) in sorted(agree.items(), key=lambda kv: kv[1][1], reverse=True):
        pct = same / (same + diff) * 100 if same + diff else 0
        note = ""
        if diff and col in disagree_examples:
            note = f"   e.g. frozen={disagree_examples[col][0]!r} r2={disagree_examples[col][1]!r}"
        print(f"  {col:<{width}}  {same:6d} same  {diff:5d} diff  {pct:6.2f}%{note}")

    # ---- curate both
    print("\n=== curation, side by side")
    _, _, frep = curate(FROZEN, CYP3A4)
    fmols, _, _ = None, None, None
    fmols, _, frep2 = curate(FROZEN, CYP3A4)[0], None, frep
    rmols, _, rrep = curate(R2, CYP3A4)
    keys = sorted(set(frep["excluded_rows"]) | set(rrep["excluded_rows"]))
    print(f"  {'exclusion':32s}{'frozen':>12s}{'r2':>12s}")
    for k in keys:
        print(f"  {k:32s}{frep['excluded_rows'].get(k, 0):>12d}{rrep['excluded_rows'].get(k, 0):>12d}")
    for field in ("rows", "eligible_structures", "labelled_structures", "positive", "negative"):
        print(f"  {'-- ' + field:32s}{frep[field]:>12d}{rrep[field]:>12d}")

    # ---- label-set agreement
    fl = {m["structure_key"]: m["label"] for m in fmols}
    rl = {m["structure_key"]: m["label"] for m in rmols}
    inter, union = set(fl) & set(rl), set(fl) | set(rl)
    flips = [k for k in inter if fl[k] != rl[k]]
    print("\n=== labelled structure sets")
    print(f"  frozen labelled      : {len(fl)}")
    print(f"  r2 labelled          : {len(rl)}")
    print(f"  intersection         : {len(inter)}")
    print(f"  frozen-only          : {len(set(fl) - set(rl))}")
    print(f"  r2-only              : {len(set(rl) - set(fl))}")
    print(f"  Jaccard              : {len(inter) / len(union):.6f}")
    print(f"  label flips on shared: {len(flips)}")
    if flips:
        print("   flip direction:", dict(Counter((fl[k], rl[k]) for k in flips)))
    print(f"  positives frozen/r2 on shared: "
          f"{sum(fl[k] for k in inter)}/{sum(rl[k] for k in inter)}")


if __name__ == "__main__":
    main()
