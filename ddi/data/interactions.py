"""D2 — documented interactions.

``not_documented`` is a statement about the sources we searched, never about
pharmacology. A missing row is NOT evidence of no interaction, anywhere:

* ``documented``          a source lists the pair.
* ``not_documented``      every source in ``sources_searched`` covers BOTH
                          drugs and none lists the pair.
* ``unavailable``         no ingested source covers both drugs, so their
                          silence means nothing.
* ``partial``             a mixture: some of its ingredient pairs are documented.
* ``identity_unresolved`` a ``dk_unresolved_`` key: not analysed (invariant 5).

Severity and DDInter's interaction "actions" are stored verbatim with their
citation. They are never parsed, graded or modelled.
"""

from __future__ import annotations

import itertools
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from ddi.contracts.records import UNRESOLVED_PREFIX, DocumentedInteraction, Drug, Provenance
from ddi.data.cache import DEFAULT_LIMITS, DiskCache, Fetcher, httpx_transport
from ddi.data.registry import Registry, normalise
from ddi.data.sources import ddinter
from ddi.data.store import Store, default_store


_QUALIFIER = re.compile(r"\([^()]*\)\s*$")   # trailing "(ophthalmic)", "(topical)", ...


@dataclass
class IngestReport:
    source_rows: int = 0                  # rows read: JSON + CSV
    source_pairs: int = 0                 # unordered pairs by DDInter id
    csv_pairs: int = 0
    json_pairs: int = 0
    csv_only_pairs: int = 0               # in the CSVs but not the JSON
    json_only_pairs: int = 0              # in the JSON but not the CSVs
    names: int = 0                        # distinct DDInter drugs
    resolution: Counter = field(default_factory=Counter)   # identity_status -> names
    resolution_detail: Counter = field(default_factory=Counter)  # e.g. verified:biologic
    dropped_pairs: Counter = field(default_factory=Counter)  # reason -> pairs
    collapsed_pairs: int = 0              # DDInter pairs merged into another drug_key pair
    stored_pairs: int = 0
    level_conflicts: int = 0              # stored pairs whose merged sources disagree on level
    route_variant_names: int = 0          # DDInter names dropped as variants of a plain entry
    as_of: date | None = None

    def resolution_rate(self) -> float:
        return self.resolution["verified"] / self.names if self.names else 0.0


def _mode(d: Drug) -> str:
    """Resolution outcome, by failure mode for the report."""
    if d.identity_status != "verified":
        return d.identity_status
    return "verified"


def _detail(d: Drug) -> str:
    if d.identity_status != "verified":
        return d.identity_status
    return f"verified:{d.modality}" + ("" if d.structure_status == "available"
                                       else f":{d.structure_status}")


def ingest_ddinter(path: Path, *, store: Store | None = None, registry: Registry | None = None,
                   fetcher: Fetcher | None = None, ids: set[str] | None = None,
                   workers: int = 6) -> IngestReport:
    """Ingest DDInter: per-drug JSON (primary) + bulk CSVs in ``path`` (cross-check).

    ``ids`` restricts the drug universe (tests); otherwise every drug reachable
    from the CSV seeds is crawled. Idempotent: upserts on the natural key.
    """
    store = store or default_store()
    if fetcher is None:
        fetcher = Fetcher(DiskCache(".cache/http"), httpx_transport(timeout=180),
                          limits={**DEFAULT_LIMITS, **ddinter.HOST_RATE})
    injected = registry is not None
    rep = IngestReport()

    csv_rows = ddinter.read_csvs(Path(path))
    seeds = {x for p in csv_rows for x in (p.id_a, p.id_b)}
    if ids is not None:
        seeds = set(ids)   # every requested drug, even one with no CSV row
        csv_rows = [p for p in csv_rows if p.id_a in ids and p.id_b in ids]
    names, json_rows = _crawl(fetcher, seeds, ids)
    for p in csv_rows:
        names.setdefault(p.id_a, p.name_a)
        names.setdefault(p.id_b, p.name_b)
    rep.source_rows = len(csv_rows) + len(json_rows)
    as_of = max((fetcher.get(ddinter.drug_json_url(i)).fetched_on for i in seeds), default=None)
    rep.as_of = as_of

    # Merge every row about one unordered DDInter-id pair: JSON lists each pair
    # from both drugs' pages (a directed duplicate); the CSVs repeat pairs
    # across ATC files.
    merged: dict[tuple[str, str], dict] = {}
    for p in json_rows + csv_rows:
        k = tuple(sorted((p.id_a, p.id_b)))
        m = merged.setdefault(k, {"levels": set(), "actions": set(), "origins": set()})
        m["levels"].update(p.levels)
        m["actions"].update(p.actions)
        m["origins"].add("csv" if p.origin.startswith("csv") else "json")
    rep.source_pairs = len(merged)
    rep.csv_pairs = sum("csv" in m["origins"] for m in merged.values())
    rep.json_pairs = sum("json" in m["origins"] for m in merged.values())
    rep.csv_only_pairs = sum(m["origins"] == {"csv"} for m in merged.values())
    rep.json_only_pairs = sum(m["origins"] == {"json"} for m in merged.values())

    # Identity: every DDInter name through D1.
    key_of: dict[str, str] = {}
    to_store: dict[str, Drug] = {}
    # Concurrency only WARMS the HTTP cache (the work is latency-bound). What
    # gets stored comes from a fresh registry resolving in a fixed order, so
    # the result never depends on thread timing (an ingredient reached by two
    # resolution paths carries different provenance; the first one wins).
    if not injected:
        from concurrent.futures import ThreadPoolExecutor
        if workers > 1:
            with ThreadPoolExecutor(workers) as ex:
                list(ex.map(Registry(fetcher).resolve, names.values()))
        registry = Registry(fetcher)
    resolved = {did: registry.resolve(names[did]) for did in sorted(names, key=_id_order)}
    for did, d in resolved.items():
        key_of[did] = d.drug_key
        rep.resolution[_mode(d)] += 1
        rep.resolution_detail[_detail(d)] += 1
        for x in [d] + [registry.lookup(k) for k in d.ingredients + d.candidates]:
            if x is not None:
                to_store[x.drug_key] = x
    rep.names = len(names)

    # Route/form variants. DDInter keeps "dexamethasone (ophthalmic)" apart
    # from "dexamethasone"; RxNorm (rightly) maps both to the ingredient. Where
    # a plain entry exists, only its pairs are kept: a topical-route record
    # must not be attributed to the systemic drug. Variants with no plain
    # sibling stay (merged, every severity cited).
    ids_by_key: dict[str, list[str]] = defaultdict(list)
    for did, k in key_of.items():
        ids_by_key[k].append(did)
    variant_ids: set[str] = set()
    for k, dids in ids_by_key.items():
        if len(dids) > 1 and not k.startswith(UNRESOLVED_PREFIX):
            plain = {d for d in dids if not _QUALIFIER.search(names[d])}
            if plain:
                variant_ids |= set(dids) - plain
    rep.route_variant_names = len(variant_ids)

    # drug_key pairs.
    by_keys: dict[tuple[str, str], list[tuple[tuple[str, str], dict]]] = defaultdict(list)
    for (ia, ib), m in merged.items():
        ka, kb = key_of[ia], key_of[ib]
        if ka.startswith(UNRESOLVED_PREFIX) or kb.startswith(UNRESOLVED_PREFIX):
            rep.dropped_pairs["unresolved_or_ambiguous_drug"] += 1   # invariant 5
            continue
        if ia in variant_ids or ib in variant_ids:
            rep.dropped_pairs["route_or_form_variant_of_plain_entry"] += 1
            continue
        if ka == kb:
            rep.dropped_pairs["both_names_resolve_to_one_drug"] += 1
            continue
        by_keys[tuple(sorted((ka, kb)))].append(((ia, ib), m))
    rep.collapsed_pairs = sum(len(v) - 1 for v in by_keys.values())

    covered = {k for k in key_of.values() if not k.startswith(UNRESOLVED_PREFIX)}
    with store.tx() as c:
        store.register_source(ddinter.SOURCE, version="2.0", as_of=as_of, url=ddinter.BASE,
                              license=ddinter.LICENSE, conn=c)
        for d in to_store.values():
            store.put_drug(d, c)
        for name_id, did in ((names[i], i) for i in names):
            store.put_synonym(normalise(name_id), key_of[did], c)
        store.add_source_drugs(ddinter.SOURCE, covered, c)
        for pk, members in by_keys.items():
            rec = _record(pk, members, as_of)
            if len({lv for _, m in members for lv in m["levels"]}) > 1:
                rep.level_conflicts += 1
            store.put_interaction(rec, c)
    rep.stored_pairs = len(by_keys)
    return rep


def _crawl(fetcher: Fetcher, seeds: set[str], ids: set[str] | None):
    if ids is None:
        return ddinter.crawl(fetcher, sorted(seeds, key=_id_order))
    names, rows = {}, []
    for did in sorted(seeds, key=_id_order):      # restricted universe: no BFS
        name, ps = ddinter.drug_pairs(fetcher, did)
        if name:
            names[did] = name
        rows += [p for p in ps if p.id_b in ids]
    return names, rows


def _id_order(s: str) -> int:
    return int(s.removeprefix("DDInter")) if s.removeprefix("DDInter").isdigit() else 0


def _record(pk: tuple[str, str], members: list, as_of: date | None) -> DocumentedInteraction:
    """One stored record from every DDInter pair that maps onto this drug pair.
    Severity and actions verbatim; each piece cites its DDInter ids."""
    levels = sorted({lv for _, m in members for lv in m["levels"]})
    if len(levels) == 1:
        severity = levels[0]
    else:   # keep every verbatim value, each with its citation; never pick one
        severity = "; ".join(f"{'/'.join(sorted(m['levels']))} ({a}-{b})"
                             for (a, b), m in sorted(members))
    actions = sorted({x for _, m in members for x in m["actions"]})
    return DocumentedInteraction(
        pair_key=pk, status="documented", description=None,
        mechanism_text=(f"DDInter actions: {', '.join(actions)}" if actions else None),
        severity_text=severity, management_text=None,   # DDInter exports no management text
        sources_searched=[ddinter.SOURCE],
        provenance=[Provenance(kind="retrieved",
                               source=f"{ddinter.SOURCE}:{a}-{b}:{'+'.join(sorted(m['origins']))}",
                               as_of=as_of)
                    for (a, b), m in sorted(members)])


# ---------------------------------------------------------------- lookup

def lookup(pair_key: tuple[str, str], *, store: Store | None = None) -> DocumentedInteraction:
    store = store or default_store()
    a, b = sorted(pair_key)
    if a.startswith(UNRESOLVED_PREFIX) or b.startswith(UNRESOLVED_PREFIX):
        # Constructed as a stop record: never analysed, never not_documented.
        # The sorted key below keeps the unresolved key out of anything analysed.
        return DocumentedInteraction(
            pair_key=(a, b), status="identity_unresolved", description=None,
            mechanism_text=None, severity_text=None, management_text=None,
            sources_searched=[], provenance=[])
    rec = store.get_interaction((a, b))
    if rec is not None:
        return rec

    da, db = store.get_drug(a), store.get_drug(b)
    if (da and da.modality == "mixture") or (db and db.modality == "mixture"):
        return _mixture_lookup(a, b, da, db, store)

    # Interaction sources only. A property source (D3's FDA tables) covers the
    # drug but documents no pair, so it can neither support not_documented nor
    # be listed as searched for a pair.
    info = {s["source"]: s for s in store.source_info(kind="interactions")}
    both = sorted(store.sources_covering(a) & store.sources_covering(b) & set(info))
    if both:
        return DocumentedInteraction(
            pair_key=(a, b), status="not_documented", description=None, mechanism_text=None,
            severity_text=None, management_text=None, sources_searched=both,
            provenance=[Provenance(kind="retrieved", source=f"{s}:no-record-for-pair",
                                   as_of=info[s]["as_of"]) for s in both])
    return DocumentedInteraction(
        pair_key=(a, b), status="unavailable",
        description="No ingested source covers both drugs; absence of a record means nothing.",
        mechanism_text=None, severity_text=None, management_text=None,
        sources_searched=sorted(info), provenance=[])


def _mixture_lookup(a, b, da, db, store) -> DocumentedInteraction:
    """A mixture interacts through its ingredients. D2 does not enumerate pairs,
    but a mixture must never read as not_documented when an ingredient pair
    is documented."""
    parts_a = (da.ingredients if da and da.modality == "mixture" else [a])
    parts_b = (db.ingredients if db and db.modality == "mixture" else [b])
    subs = [lookup((x, y), store=store) for x, y in itertools.product(parts_a, parts_b)
            if x != y]
    documented = [s for s in subs if s.status == "documented"]
    searched = sorted({src for s in subs for src in s.sources_searched})
    if documented:
        return DocumentedInteraction(
            pair_key=(a, b), status="partial",
            description="Documented for ingredient pair(s): "
                        + "; ".join(f"{s.pair_key[0]} + {s.pair_key[1]}" for s in documented),
            mechanism_text=None, severity_text=None, management_text=None,
            sources_searched=searched, provenance=[p for s in documented for p in s.provenance])
    if subs and all(s.status == "not_documented" for s in subs):
        return DocumentedInteraction(
            pair_key=(a, b), status="not_documented", description=None, mechanism_text=None,
            severity_text=None, management_text=None, sources_searched=searched,
            provenance=[p for s in subs for p in s.provenance])
    return DocumentedInteraction(
        pair_key=(a, b), status="unavailable",
        description="Not every ingredient pair is covered by an ingested source.",
        mechanism_text=None, severity_text=None, management_text=None,
        sources_searched=searched, provenance=[])
