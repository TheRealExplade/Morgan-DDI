"""Curated intended co-administration (data/curated/intended_coadministration.csv).

Read-only: this module never writes the file. Each row becomes an
``IntendedCoadministration`` with RETRIEVED provenance for its two citations,
an RxNorm fixed-dose MIN of exactly the two ingredients and the enhancer's
FDA Established Pharmacologic Class. A row that cannot be checked is refused,
not downgraded: a mislabelled "intended" would turn a real risk into a
designed effect, which is the worse error.
"""

from __future__ import annotations

import csv
import typing
from datetime import date
from pathlib import Path

from ddi.contracts.records import IntendedCoadministration, MechanismCode, Provenance

INTENDED_CSV = Path("data/curated/intended_coadministration.csv")
COLUMNS = ("drug_a", "drug_b", "drug_key_a", "drug_key_b", "enhancer", "mechanism",
           "target", "rationale", "fdc_rxcui", "fdc_name", "enhancer_rxcui",
           "enhancer_epc", "as_of", "curated_by")
_MECHANISMS = set(typing.get_args(MechanismCode))


def load_intended(path: Path = INTENDED_CSV) -> list[IntendedCoadministration]:
    path = Path(path)
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        lines = [ln for ln in fh if not ln.startswith("#")]
    reader = csv.DictReader(lines)
    if tuple(reader.fieldnames or ()) != COLUMNS:
        raise ValueError(f"{path}: columns must be {COLUMNS}, got {reader.fieldnames}")
    out, seen = [], set()
    for i, raw in enumerate(reader, start=2):
        r = {c: (raw[c] or "").strip() for c in COLUMNS}
        if not any(r.values()):
            continue
        where = f"{path} row {i} ({r['drug_a']} + {r['drug_b']})"
        if r["enhancer"] not in (r["drug_a"], r["drug_b"]):
            raise ValueError(f"{where}: enhancer must be drug_a or drug_b")
        if r["mechanism"] not in _MECHANISMS:
            raise ValueError(f"{where}: {r['mechanism']!r} is not a MechanismCode")
        for c in ("rationale", "fdc_rxcui", "fdc_name", "enhancer_rxcui", "enhancer_epc",
                  "as_of", "curated_by", "drug_key_a", "drug_key_b"):
            if not r[c]:
                raise ValueError(f"{where}: {c} is empty — both citations are required")
        # The FDC citation must name exactly this pair, and nothing else.
        parts = sorted(x.strip().lower() for x in r["fdc_name"].split("/"))
        if parts != sorted((r["drug_a"].lower(), r["drug_b"].lower())):
            raise ValueError(f"{where}: fdc_name {r['fdc_name']!r} is not a two-ingredient "
                             "concept of exactly these drugs")
        # The enhancer's labelled class must BE an inhibition.
        if "inhibitor" not in r["enhancer_epc"].lower():
            raise ValueError(f"{where}: enhancer_epc {r['enhancer_epc']!r} does not name an "
                             "inhibition, so it cannot show the interaction is the point")
        as_of = date.fromisoformat(r["as_of"])
        key_of = {r["drug_a"]: r["drug_key_a"], r["drug_b"]: r["drug_key_b"]}
        entry = IntendedCoadministration(
            pair_key=(r["drug_key_a"], r["drug_key_b"]), enhancer=key_of[r["enhancer"]],
            mechanism=r["mechanism"], target=r["target"] or None, rationale=r["rationale"],
            provenance=[
                Provenance(kind="retrieved", as_of=as_of,
                           source=f"RxNorm:MIN:{r['fdc_rxcui']} ({r['fdc_name']})"),
                Provenance(kind="retrieved", as_of=as_of,
                           source=f"FDA:EPC:{r['enhancer_epc']} "
                                  f"(RxClass FDASPL, rxcui {r['enhancer_rxcui']})")])
        if entry.pair_key in seen:
            raise ValueError(f"{where}: duplicate pair")
        seen.add(entry.pair_key)
        out.append(entry)
    return out

