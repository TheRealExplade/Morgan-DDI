"""D3: CYP properties from Stockley's Drug Interactions, 9th ed. (2010),
chapter 1 Tables 1.2 (CYP1A2), 1.3 (CYP2B6/2C8/2C9/2C19/2D6/2E1) and 1.4
(CYP3A4).

Input: data/curated/stockleys_ch1_cyp_properties.csv — human-transcribed
derived triples with table and printed-page citations. No text of the book
is in it or anywhere in the repository (licence: all rights reserved).

The file's own columns are respected, never second-guessed:

* ``entity_kind`` — only ``drug`` rows become claims. ``class`` and
  ``class_no_members`` rows are class headings (a class is not a drug), and
  ``food`` / ``herbal`` / ``environmental`` / ``other`` rows are out of scope
  (CLAUDE.md). None of them is resolved; all are counted in the report. A class
  row's claim is NEVER extended to drugs the table did not list under it.
* ``parent_class`` — kept on the claim (PropertyClaim.parent_class), so a
  future class-level rule can bind on the heading the table used.
* ``resolve_hint`` — resolved instead of ``entry_name`` (R-/S-warfarin ->
  warfarin, "Lidocaine, oral" -> lidocaine). No separate drug is created; the
  original entry name is reported.
* ``preferred_in_vivo_substrate`` — kept as PropertyClaim.probe_substrate.
* ``needs_review`` — kept as PropertyClaim.needs_review.

Every claim is ``retrieved``, sourced ``Stockley2010:T<table>`` so its age
stays visible (CLAUDE.md), strength ``unknown`` (the tables are ungraded),
enzyme names canonicalised through D3's vocabulary (CYP3A4 -> CYP3A). The
tables are not exhaustive and their lists are not mutually exclusive (p.7), so
coverage is at most ``partial`` and a missing row means NO RECORD FOUND.

Rows naming an enzyme outside D3's versioned vocabulary (CYP2E1, which the FDA
tables never use) are HELD and listed, not coerced: property_rules.v1 is frozen
and extending it is a new rules version, decided separately.

Identity goes through D1. A name D1 does not verify is refused and listed,
never guessed. Claims are upserted beside the FDA claims; nothing is deleted.

    make stockley
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from ddi.contracts.records import PropertyClaim, Provenance
from ddi.data.properties import STOCKLEY_TAG, load_rules, stockley_source
from ddi.data.store import Store

CSV_PATH = Path("data") / "curated" / "stockleys_ch1_cyp_properties.csv"
COLUMNS = ("entry_name", "resolve_hint", "entity_kind", "parent_class", "field", "value",
           "preferred_in_vivo_substrate", "provenance", "source", "source_table", "citation",
           "needs_review")
DRUG_KINDS = ("drug",)
CLASS_KINDS = ("class", "class_no_members")
OUT_OF_SCOPE_KINDS = ("food", "herbal", "environmental", "other")
FIELDS = ("cyp_substrate", "cyp_inhibitor", "cyp_inducer")
TABLES = {"1.2", "1.3", "1.4"}


def _bool(v: str, where: str) -> bool:
    v = (v or "").strip().lower()
    if v in ("", "false"):
        return False
    if v == "true":
        return True
    raise ValueError(f"{where}: expected true/false/empty, got {v!r}")


@dataclass(frozen=True)
class Row:
    line: int
    entry_name: str
    resolve_as: str
    entity_kind: str
    parent_class: str | None
    field: str
    value: str
    probe: bool
    table: str
    citation: str
    needs_review: bool


def load_rows(path: Path = CSV_PATH) -> list[Row]:
    """Parse and validate. A malformed row raises: the file is the record."""
    kinds = set(DRUG_KINDS) | set(CLASS_KINDS) | set(OUT_OF_SCOPE_KINDS)
    with Path(path).open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError(f"{path}: columns must be {COLUMNS}, got {reader.fieldnames}")
        out = []
        for i, r in enumerate(reader, start=2):
            where = f"{path} line {i}"
            if r["entity_kind"] not in kinds:
                raise ValueError(f"{where}: unknown entity_kind {r['entity_kind']!r}")
            if r["field"] not in FIELDS:
                raise ValueError(f"{where}: field {r['field']!r} is not a CYP field")
            if r["provenance"] != "retrieved":
                raise ValueError(f"{where}: a transcribed table row is retrieved, got "
                                 f"{r['provenance']!r}")
            if r["source_table"] not in TABLES:
                raise ValueError(f"{where}: source_table {r['source_table']!r} not in {TABLES}")
            if f"Table {r['source_table']}" not in r["citation"] or "p." not in r["citation"]:
                raise ValueError(f"{where}: citation must name its table and printed page")
            probe = _bool(r["preferred_in_vivo_substrate"], where)
            if probe and r["field"] != "cyp_substrate":
                raise ValueError(f"{where}: a probe substrate must be a cyp_substrate row")
            out.append(Row(i, r["entry_name"].strip(), (r["resolve_hint"] or r["entry_name"]).strip(),
                           r["entity_kind"], r["parent_class"].strip() or None, r["field"],
                           r["value"].strip(), probe, r["source_table"], r["citation"],
                           _bool(r["needs_review"], where)))
    return out


@dataclass
class IngestReport:
    rows: int = 0
    drug_rows: int = 0
    class_rows: list = field(default_factory=list)
    out_of_scope_rows: list = field(default_factory=list)
    drug_entries: int = 0               # distinct entry_name among drug rows
    drugs_resolved: int = 0             # distinct drug_keys
    resolved_in_store: list = field(default_factory=list)
    resolved_new: list = field(default_factory=list)
    refused: list = field(default_factory=list)
    hinted: list = field(default_factory=list)
    renamed: list = field(default_factory=list)   # entry name differs from D1's canonical
    held_outside_vocabulary: list = field(default_factory=list)
    claims: int = 0
    claims_by_field: dict = field(default_factory=dict)
    claims_by_table: dict = field(default_factory=dict)
    probe_substrates: list = field(default_factory=list)
    needs_review: int = 0


def ingest(store: Store, registry, *, path: Path = CSV_PATH) -> IngestReport:
    rules = load_rules()
    rows = load_rows(path)
    rep = IngestReport(rows=len(rows))
    rep.class_rows = sorted({f"{r.entry_name} ({r.entity_kind})" for r in rows
                             if r.entity_kind in CLASS_KINDS})
    rep.out_of_scope_rows = sorted({f"{r.entry_name} ({r.entity_kind})" for r in rows
                                    if r.entity_kind in OUT_OF_SCOPE_KINDS})
    drug_rows = [r for r in rows if r.entity_kind in DRUG_KINDS]
    rep.drug_rows = len(drug_rows)
    rep.drug_entries = len({r.entry_name for r in drug_rows})

    resolved = {}
    for name in sorted({r.resolve_as for r in drug_rows}):
        d = store.drug_for_name(_normalise(name)) or registry.resolve(name)
        if d.identity_status != "verified":
            rep.refused.append({"name": name, "status": d.identity_status})
            continue
        resolved[name] = d
    for r in drug_rows:
        if r.resolve_as != r.entry_name:
            rep.hinted.append(f"{r.entry_name} -> {r.resolve_as}")
    rep.hinted = sorted(set(rep.hinted))
    rep.renamed = sorted({f"{n} -> {d.canonical_name}" for n, d in resolved.items()
                          if n.lower() != d.canonical_name.lower()})

    by_drug: dict[str, list[PropertyClaim]] = defaultdict(list)
    for r in drug_rows:
        d = resolved.get(r.resolve_as)
        if d is None:
            continue
        if rules.cyp_aliases.get(r.value, r.value) not in rules.cyp:
            # The enzyme vocabulary is versioned (property_rules.v1 is frozen
            # since P1 trained on it); a row outside it is held, not coerced.
            rep.held_outside_vocabulary.append(
                f"{r.entry_name}: {r.field} {r.value} (Table {r.table})")
            continue
        value = rules.canonical(r.field, r.value)
        claim = PropertyClaim(
            field=r.field, value=value, strength="unknown",
            provenance=Provenance(kind="retrieved", source=stockley_source(f"T{r.table}")),
            needs_review=r.needs_review, parent_class=r.parent_class,
            probe_substrate=r.probe)
        if claim not in by_drug[d.drug_key]:        # R-/S-warfarin share a drug key
            by_drug[d.drug_key].append(claim)
        if r.probe:
            rep.probe_substrates.append(f"{d.canonical_name} ({value})")
    # Decided BEFORE anything is written, so "new" means new to this store.
    in_store = {d.drug_key: store.get_drug(d.drug_key) is not None for d in resolved.values()}
    rep.resolved_in_store = sorted({d.canonical_name for d in resolved.values()
                                    if in_store[d.drug_key]})
    rep.resolved_new = sorted({d.canonical_name for d in resolved.values()
                               if not in_store[d.drug_key]})
    rep.drugs_resolved = len(in_store)

    with store.tx() as c:
        store.register_source(STOCKLEY_TAG, version="9th ed. (2010), ch.1 Tables 1.2-1.4",
                              as_of=None, url=None,
                              license="All rights reserved; derived triples and page "
                                      "citations only", kind="properties", conn=c)
        for d in resolved.values():
            if store.get_drug(d.drug_key) is None:
                store.put_drug(d, c)
        for key, claims in sorted(by_drug.items()):
            store.put_claims(key, claims, c)
            have = store.get_coverage(key)
            # Only ever raise a family from none to partial; never "complete".
            store.put_coverage(key, {f: "partial" for f in {cl.field for cl in claims}
                                     if have.get(f) != "partial"}, c)
        store.add_source_drugs(STOCKLEY_TAG, list(by_drug), c)

    flat = [cl for v in by_drug.values() for cl in v]
    rep.claims = len(flat)
    rep.claims_by_field = dict(sorted(Counter(cl.field for cl in flat).items()))
    rep.claims_by_table = dict(sorted(Counter(cl.provenance.source for cl in flat).items()))
    rep.needs_review = sum(cl.needs_review for cl in flat)
    rep.probe_substrates = sorted(set(rep.probe_substrates))
    return rep


def _normalise(name: str) -> str:
    from ddi.data.registry import normalise
    return normalise(name)


def main() -> None:
    import json

    from ddi.data.registry import default_registry
    from ddi.data.store import default_store
    rep = ingest(default_store(), default_registry())
    print(json.dumps(rep.__dict__, indent=2))


if __name__ == "__main__":
    main()
