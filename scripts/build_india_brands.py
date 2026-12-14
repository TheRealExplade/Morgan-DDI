"""Indian brand name -> one registry drug, from the Tata 1mg scrape on Kaggle (apkaayush/india-medicines-and-drug-info-dataset, CC BY-NC-SA 4.0).

Only single-ingredient products are kept, and only when that ingredient is a registry drug (name or synonym); a brand that maps to two different
drugs across rows is dropped. Combination brands are left out: the app resolves one name to one drug. Prices, images and makers are not kept.
Run: python scripts/build_india_brands.py ["../India Medicines and Drug Info Dataset.csv"]  ->  data/curated/india_brands.csv
"""
import csv, re, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "India Medicines and Drug Info Dataset.csv"
sys.path.insert(0, str(ROOT))
out = ROOT / "data" / "curated" / "india_brands.csv"
out.unlink(missing_ok=True)                                                 # the name index loads this file; rebuild from the registry alone
from ddiplus.names import norm  # noqa: E402

from ddiplus.names import get_index  # noqa: E402

by_name = get_index().name_key                                              # every name the app already resolves, incl. INN/BAN variants

FORM = re.compile(r"\s+(tablet|tablets|capsule|capsules|syrup|injection|cream|gel|ointment|lotion|drops?|suspension|solution|sachet|powder|inhaler|"
                  r"respules?|oral|sr|er|xr|cr|md|dt|od|mr|plus|forte|kid|junior)\b.*$", re.I)
STRENGTH = re.compile(r"\s+[\d.]+\s*(mg|mcg|gm|g|ml|iu|%)?(/[\d.]+\s*(mg|mcg|gm|g|ml|iu|%)?)*\b.*$", re.I)


def brand_of(med: str) -> str:
    b = STRENGTH.sub("", med.strip()); b = FORM.sub("", b)
    return norm(b)


single = re.compile(r"^\(([^()+]*)\)(ADD|not available)?$")                 # composition holds one strength only: "(500mg)"
found: dict[str, set[str]] = defaultdict(set)
count: dict[str, int] = defaultdict(int)
with SRC.open(encoding="utf-8-sig", errors="replace", newline="") as f:
    for r in csv.DictReader(f):
        if not single.match((r["Composition"] or "").strip()): continue      # a combination has more than one ingredient
        tail = (r["Type of Medicine"] or "").strip()                         # "strip of 10 tabletsAlpic Biotech LtdAspirin": maker and ingredient run together
        key = None
        for i in range(len(tail)):                                           # longest suffix that is a known drug name
            key = by_name.get(norm(tail[i:]))
            if key: break
        b = brand_of(r["Medicine Name"])
        if key and len(b) >= 4 and b not in by_name: found[b].add(key); count[b] += 1
rows = sorted((b, next(iter(k)), count[b]) for b, k in found.items() if len(k) == 1)
with out.open("w", newline="") as f:
    w = csv.writer(f); w.writerow(["brand", "drug_key", "products"]); w.writerows(rows)
print(len(rows), "brands ->", out)
