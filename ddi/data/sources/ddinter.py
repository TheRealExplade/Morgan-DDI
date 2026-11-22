"""DDInter 2.0 — https://ddinter2.scbdd.com. CC BY-NC-SA 4.0: NON-COMMERCIAL.

Verified 2026-11-20 (DECISIONS.md):

* The bulk downloads are 8 CSVs, one per ATC top-level code (A B D H L P R V),
  last modified 2024-05-21, columns ``DDInterID_A, Drug_A, DDInterID_B,
  Drug_B, Level``. No mechanism text, no management text.
* They OMIT every pair where neither drug has one of those 8 ATC codes:
  sertraline has 395 pairs in the CSVs but 909 on DDInter's own per-drug JSON,
  and sertraline+tramadol is absent from the CSVs. So the per-drug JSON
  (``/server/grapher-datasource/<id>/``) is the primary source, and the CSVs
  are a cross-check.
* JSON per drug: ``{"info": {"id", "Name"}, "interactions": [{"id", "name",
  "level": [...], "actions": [...]}]}``.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from ddi.data.cache import Fetcher

SOURCE = "DDInter2"
BASE = "https://ddinter2.scbdd.com"
LICENSE = "CC BY-NC-SA 4.0 (non-commercial)"
ATC_FILES = "ABDHLPRV"
HOST_RATE = {"ddinter2.scbdd.com": 1}   # requests/second: be polite


@dataclass(frozen=True)
class Pair:
    id_a: str
    name_a: str
    id_b: str
    name_b: str
    levels: tuple[str, ...]      # verbatim, e.g. ("Major",)
    actions: tuple[str, ...]     # verbatim, e.g. ("synergy", "metabolism"); () from CSV
    origin: str                  # "json" | "csv:<code>"


def csv_url(code: str) -> str:
    return f"{BASE}/static/media/download/ddinter_downloads_code_{code}.csv"


def read_csvs(directory: Path) -> list[Pair]:
    out = []
    for code in ATC_FILES:
        p = directory / f"ddinter_downloads_code_{code}.csv"
        with open(p, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                out.append(Pair(r["DDInterID_A"], r["Drug_A"], r["DDInterID_B"], r["Drug_B"],
                                (r["Level"],), (), f"csv:{code}"))
    return out


def drug_json_url(ddinter_id: str) -> str:
    return f"{BASE}/server/grapher-datasource/{ddinter_id}/"


def drug_pairs(f: Fetcher, ddinter_id: str) -> tuple[str | None, list[Pair]]:
    """(drug name, its interactions) from DDInter's per-drug JSON."""
    r = f.get(drug_json_url(ddinter_id))
    if r.status != 200:
        return None, []
    d = r.json()
    info = d.get("info") or {}
    name = info.get("Name")
    pairs = [Pair(ddinter_id, name, i["id"], i["name"], tuple(i.get("level") or ()),
                  tuple(i.get("actions") or ()), "json")
             for i in d.get("interactions") or []]
    return name, pairs


def crawl(f: Fetcher, seed_ids: Iterable[str], progress=None) -> tuple[dict[str, str],
                                                                       list[Pair]]:
    """Every drug reachable from the seeds, and every pair they list.
    Partners are followed, so drugs absent from the CSVs are found too."""
    names: dict[str, str] = {}
    pairs: list[Pair] = []
    todo = list(dict.fromkeys(seed_ids))
    seen = set(todo)
    while todo:
        did = todo.pop(0)
        name, ps = drug_pairs(f, did)
        if name:
            names[did] = name
        pairs += ps
        for p in ps:
            if p.id_b not in seen:
                seen.add(p.id_b)
                todo.append(p.id_b)
            names.setdefault(p.id_b, p.name_b)
        if progress:
            progress(len(seen) - len(todo), len(seen))
    return names, pairs
