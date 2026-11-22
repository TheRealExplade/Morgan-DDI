"""Pharmacodynamic flags from RxClass pharmacologic classes — a retrieved
property source of its own.

``pd_flag`` claims are derived from the FDA Established Pharmacologic Class and
Mechanism of Action that RxClass relates to each drug (ddi.data.sources.rxclass),
through the class -> flag map in config/pd_flag_map.v1.yaml. Each claim's
provenance is ``retrieved`` and names the exact class
(``RxClass:FDASPL:EPC:N0000175476``). Nothing is inferred from a drug's name,
indication, structure or adverse effects, and a flag that no class names is
left empty (the map's ``needs_curation``).

This is NOT data/curated/pd_flags.csv. That file is human-supplied and never
written by code (CLAUDE.md); its rows carry Stockley / FDA-label / PMID
citations. These claims carry RxClass provenance and live in the store under
the source ``RxClass``, kind ``properties``.

Refusals, all loud:
  * a map flag outside the contract's pd_flag vocabulary
    (config/property_rules.v1.yaml) — ``measurement_only`` flags are never
    ingested;
  * a class whose name in RxClass no longer matches the map (renamed or reused
    ids fail rather than silently change what a flag means).

Mixtures are skipped: their ingredients are drugs of their own and carry their
own flags. Biologics are included: the pharmacodynamic route needs no
structure.

ORDER: run after `make data`. The FDA ingest rewrites every family's coverage
for the drugs it touches, so re-running it resets pd_flag coverage to "none"
(claims survive, being upserts); re-run this ingest afterwards.

    make pd-flags
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml
from sqlalchemy import select

from ddi.contracts.records import PropertyClaim, Provenance
from ddi.data import store as S
from ddi.data.sources.rxclass import ClassFact, classes_for

MAP_PATH = Path("config") / "pd_flag_map.v1.yaml"
SOURCE = "RxClass"
URL = "https://rxnav.nlm.nih.gov/RxClassAPIs.html"
LICENSE = "NLM RxNav, free; FDA SPL EPC/MoA and MED-RT (public)"


@dataclass(frozen=True)
class FlagMap:
    version: str
    flags: dict[str, dict[tuple[str, str], str]]        # flag -> {(type, id): name}
    measurement_only: dict[str, dict[tuple[str, str], str]]

    def assign(self, facts: set[ClassFact], *, include_measurement_only: bool = False
               ) -> dict[str, list[ClassFact]]:
        """flag -> the facts that carry it, each fact name-checked against the map."""
        tables = dict(self.flags)
        if include_measurement_only:
            tables.update(self.measurement_only)
        out: dict[str, list[ClassFact]] = {}
        for x in sorted(facts, key=lambda f: (f.rela_source, f.class_type, f.class_id)):
            for flag, classes in tables.items():
                want = classes.get((x.class_type, x.class_id))
                if want is None:
                    continue
                if want != x.class_name:
                    raise ValueError(f"{MAP_PATH}: class {x.class_type} {x.class_id} is "
                                     f"{x.class_name!r} in RxClass, mapped as {want!r}")
                out.setdefault(flag, []).append(x)
        return out


def load_map(path: Path = MAP_PATH, vocabulary: tuple[str, ...] | None = None) -> FlagMap:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if vocabulary is None:
        from ddi.data.properties import load_rules
        vocabulary = load_rules().pd_flags

    def table(section):
        return {flag: {(c["type"], c["id"]): c["name"] for c in spec["classes"]}
                for flag, spec in (raw.get(section) or {}).items()}

    flags, extra = table("flags"), table("measurement_only")
    outside = sorted(set(flags) - set(vocabulary))
    if outside:
        raise ValueError(f"{path}: flags {outside} are not in the contract's pd_flag vocabulary; "
                         "list them under measurement_only or extend the vocabulary")
    clash = sorted(set(extra) & set(vocabulary))
    if clash:
        raise ValueError(f"{path}: {clash} are vocabulary flags; they belong under flags")
    for flag, spec in (raw.get("flags") or {}).items():
        if not spec.get("rationale"):
            raise ValueError(f"{path}: flag {flag} must state its rationale")
    return FlagMap(raw["version"], flags, extra)


def claims_for(assigned: dict[str, list[ClassFact]], as_of: date) -> list[PropertyClaim]:
    """One claim per (flag, class): a second class naming the same flag is a
    second source for it, shown as "also recorded by" in R2, never extra weight."""
    return [PropertyClaim(field="pd_flag", value=flag, strength="unknown",
                          provenance=Provenance(kind="retrieved", source=x.source, as_of=as_of))
            for flag, facts in sorted(assigned.items()) for x in facts]


@dataclass
class IngestReport:
    drugs_queried: int = 0
    drugs_flagged: int = 0
    claims: int = 0
    by_flag: dict = field(default_factory=dict)


def ingest(store: S.Store, fetcher, *, fmap: FlagMap | None = None,
           as_of: date | None = None) -> IngestReport:
    fmap = fmap or load_map()
    as_of = as_of or date.today()
    with store.engine.connect() as c:
        rows = c.execute(select(S.drugs.c.drug_key, S.drugs.c.rxcui, S.drugs.c.modality,
                                S.drugs.c.identity_status)).all()
    targets = [r for r in rows if r.identity_status == "verified" and r.modality != "mixture"
               and r.rxcui]
    rep = IngestReport(drugs_queried=len(targets))
    per_drug = {}
    for r in sorted(targets, key=lambda r: r.drug_key):
        assigned = fmap.assign(classes_for(fetcher, r.rxcui))
        if assigned:
            per_drug[r.drug_key] = claims_for(assigned, as_of)
    with store.tx() as c:
        store.register_source(SOURCE, version=fmap.version, as_of=as_of, url=URL,
                              license=LICENSE, kind="properties", conn=c)
        store.add_source_drugs(SOURCE, [r.drug_key for r in targets], c)
        for key, claims in per_drug.items():
            store.put_claims(key, claims, c)
            store.put_coverage(key, {"pd_flag": "partial"}, c)    # never "complete"
    rep.drugs_flagged = len(per_drug)
    rep.claims = sum(len(v) for v in per_drug.values())
    for claims in per_drug.values():
        for flag in {cl.value for cl in claims}:
            rep.by_flag[flag] = rep.by_flag.get(flag, 0) + 1
    return rep


def main() -> None:
    import json
    from ddi.data.registry import default_registry
    rep = ingest(S.default_store(), default_registry().f)
    print(json.dumps(rep.__dict__, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
