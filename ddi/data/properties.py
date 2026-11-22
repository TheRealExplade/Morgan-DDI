"""D3 — drug properties: retrieved `PropertyClaim`s, per drug.

What D3 is for: Path B. Both drugs characterised, the pair never studied —
R2 reasons over RETRIEVED premises and P1 never fires. P1 exists only where
this module finds nothing (Path C), so D3's coverage number is also the
measurement of how large Path C is.

Rules of this module:

* **A missing record is not an absence** (invariant 2). ``coverage`` is
  ``partial`` or ``none``, never ``complete``: both FDA pages state they are
  not exhaustive, so nothing here can license "does not inhibit CYP3A".
* **Nothing is inferred.** Every claim is ``kind="retrieved"`` with the page's
  own date. ``confidence`` stays unset (invariant 4).
* **No tier.** Only X1 assigns one (invariant 3).
* FDA's two pages have two roles: ``FDA:examples`` is training labels,
  ``FDA:dd_index`` (clinical index tables only) is the gold validation set.
  They are separate sources so a model can never be trained on its own
  validation labels, and ``validation`` in the report compares them.
* Stockley-derived claims carry source ``Stockley2010:<ref>`` so their age
  stays visible wherever they are rendered. Derived triples with page
  citations only — no verbatim text, ever (licence).

Curated input (``data/curated/``) is human-supplied and stays that way: the
loaders here validate and refuse, they never invent rows.
"""

from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Iterable

import yaml

from ddi.contracts.records import Drug, DrugProperties, PropertyClaim, Provenance
from ddi.data.cache import DEFAULT_LIMITS, DiskCache, Fetcher, httpx_transport
from ddi.data.registry import Registry
from ddi.data.sources import fda_table as F
from ddi.data.store import Store, default_store

RULES_PATH = Path("config/property_rules.v1.yaml")
CURATED = Path("data/curated")
PD_FLAGS_CSV = CURATED / "pd_flags.csv"
STOCKLEY_TAG = "Stockley2010"

STRENGTH_ORDER = {"unknown": 0, "weak": 1, "moderate": 2, "strong": 3}
FIELD_FAMILIES = ("cyp_substrate", "cyp_inhibitor", "cyp_inducer",
                  "transporter_substrate", "transporter_inhibitor", "pd_flag", "target", "moa")
CYP_FIELDS = ("cyp_substrate", "cyp_inhibitor", "cyp_inducer")

# Evidence families. A drug is "characterised" FOR A FAMILY when it carries a
# retrieved claim in that family's fields. Populations are always taken per
# family and never merged: the metabolic figures (`make reach`, the dataset
# card) are quoted on the metabolic population, and adding pharmacodynamic
# flags must not move their denominators.
EVIDENCE_FAMILIES: dict[str, tuple[str, ...]] = {
    "metabolic": CYP_FIELDS + ("transporter_substrate", "transporter_inhibitor"),
    "pharmacodynamic": ("pd_flag",),
}


def characterised_for(claims: Iterable[PropertyClaim], family: str) -> bool:
    """True when at least one RETRIEVED claim falls in the family's fields."""
    fields = EVIDENCE_FAMILIES[family]
    return any(c.field in fields and c.provenance.kind == "retrieved" for c in claims)


def rule_family(fields: Iterable[str]) -> str | None:
    """The evidence family a rule's premise fields belong to, or None when they
    span families or name a field in neither."""
    fs = set(fields)
    for fam, own in EVIDENCE_FAMILIES.items():
        if fs <= set(own):
            return fam
    return None

# "Stockley2010:T1.3", "Stockley2010:p.1142". A bare tag with no reference is
# refused: a citation that cannot be checked is not a citation.
_STOCKLEY_REF = re.compile(rf"^{STOCKLEY_TAG}:[A-Za-z0-9][\w.\-]*$")
_ALLOWED_CITATION = (_STOCKLEY_REF, re.compile(r"^FDA:label:[\w.\-]+$"),
                     re.compile(r"^PMID:\d+$"))


def stockley_source(ref: str) -> str:
    """The provenance source string for a Stockley-derived claim."""
    s = f"{STOCKLEY_TAG}:{ref}"
    if not _STOCKLEY_REF.match(s):
        raise ValueError(f"not a usable Stockley reference: {ref!r}")
    return s


# ------------------------------------------------------------------- rules

_RULES_KEYS = {"version", "vocabulary", "strength", "coverage", "sources",
               "excluded_substances", "combination_separator", "chembl"}


@dataclass(frozen=True)
class Rules:
    """``config/property_rules.v1.yaml``, validated."""
    version: str
    cyp: tuple[str, ...]
    cyp_aliases: dict[str, str]
    transporters: tuple[str, ...]
    pd_flags: tuple[str, ...]
    substrate_strength: dict[str, str]
    excluded: dict[str, frozenset[str]]
    combination_separator: str
    families: tuple[str, ...]
    raw: dict

    def canonical(self, fld: str, value: str) -> str:
        """The vocabulary value for a source's spelling. Raises if unknown:
        a value silently kept out of the vocabulary would never match a rule."""
        v = self.cyp_aliases.get(value, value)
        allowed = (self.cyp if fld.startswith("cyp_") else
                   self.transporters if fld.startswith("transporter_") else
                   self.pd_flags if fld == "pd_flag" else None)
        if allowed is not None and v not in allowed:
            raise ValueError(f"{value!r} is not in the {fld} vocabulary of {self.version}")
        return v

    def is_excluded(self, name: str) -> str | None:
        n = name.strip().lower()
        for reason, names in self.excluded.items():
            if n in names:
                return reason
        return None


def load_rules(path: Path = RULES_PATH) -> Rules:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    unknown = set(raw) - _RULES_KEYS
    if unknown:
        raise ValueError(f"{path}: unknown keys {sorted(unknown)}")
    voc, cov = raw["vocabulary"], raw["coverage"]
    if raw["strength"].get("comparable_across_fields") is not False:
        raise ValueError(f"{path}: strength.comparable_across_fields must be false — "
                         "the scale means different quantities per field family")
    if not cov.get("complete_requires_exhaustive_source"):
        raise ValueError(f"{path}: coverage 'complete' may never be granted without an "
                         "exhaustive source (invariant 2)")
    if set(cov["families"]) != set(FIELD_FAMILIES):
        raise ValueError(f"{path}: coverage families must match the contract's fields")
    return Rules(
        version=raw["version"], cyp=tuple(voc["cyp"]), cyp_aliases=dict(voc["cyp_aliases"]),
        transporters=tuple(voc["transporters"]), pd_flags=tuple(voc["pd_flags"]),
        substrate_strength=dict(raw["strength"]["substrate"]),
        excluded={k: frozenset(n.lower() for n in v)
                  for k, v in raw["excluded_substances"].items()},
        combination_separator=raw["combination_separator"],
        families=tuple(cov["families"]), raw=raw)


# ------------------------------------------------------------- curated input

PD_FLAGS_COLUMNS = ("drug_name", "pd_flag", "strength", "citation", "note")
PD_FLAGS_HEADER_NOTE = (
    "# D3 curated pharmacodynamic flags. HUMAN-SUPPLIED: this file is never\n"
    "# written by code. One row per (drug, flag). Columns:\n"
    "#   drug_name  as you would type it into the CLI; resolved through D1\n"
    "#   pd_flag    one of config/property_rules.v1.yaml vocabulary.pd_flags\n"
    "#   strength   strong | moderate | weak | unknown  (unknown if unsure)\n"
    "#   citation   Stockley2010:<ref> | FDA:label:<setid> | PMID:<n>\n"
    "#   note       free text for the curator; never rendered to a user\n"
    "# A row with an uncheckable citation is refused by the loader, not\n"
    "# downgraded. Derived statements only: no verbatim Stockley text.\n")


@dataclass(frozen=True)
class CuratedFlag:
    drug_name: str
    pd_flag: str
    strength: str
    citation: str
    note: str = ""

    def claim(self, as_of: date | None = None) -> PropertyClaim:
        return PropertyClaim(field="pd_flag", value=self.pd_flag, strength=self.strength,
                             provenance=Provenance(kind="retrieved", source=self.citation,
                                                   as_of=as_of))


def load_pd_flags(path: Path = PD_FLAGS_CSV, rules: Rules | None = None) -> list[CuratedFlag]:
    """Read the curated flag table. Missing file -> no rows (not an error: the
    rows are a human's job). A row that is present but unusable raises."""
    path = Path(path)
    if not path.exists():
        return []
    rules = rules or load_rules()
    with open(path, newline="", encoding="utf-8") as fh:
        lines = [ln for ln in fh if not ln.startswith("#")]
    reader = csv.DictReader(lines)
    if tuple(reader.fieldnames or ()) != PD_FLAGS_COLUMNS:
        raise ValueError(f"{path}: columns must be {PD_FLAGS_COLUMNS}, got {reader.fieldnames}")
    out = []
    for i, r in enumerate(reader, start=2):
        if not any((r.get(c) or "").strip() for c in PD_FLAGS_COLUMNS):
            continue
        row = {c: (r[c] or "").strip() for c in PD_FLAGS_COLUMNS}
        if row["pd_flag"] not in rules.pd_flags:
            raise ValueError(f"{path} line {i}: pd_flag {row['pd_flag']!r} not in vocabulary")
        if row["strength"] not in STRENGTH_ORDER:
            raise ValueError(f"{path} line {i}: strength {row['strength']!r} is not on the scale")
        if not any(p.match(row["citation"]) for p in _ALLOWED_CITATION):
            raise ValueError(f"{path} line {i}: citation {row['citation']!r} is not checkable "
                             "(Stockley2010:<ref> | FDA:label:<setid> | PMID:<n>)")
        if not row["drug_name"]:
            raise ValueError(f"{path} line {i}: drug_name is empty")
        out.append(CuratedFlag(**row))
    return out


def scaffold_pd_flags(path: Path = PD_FLAGS_CSV) -> Path:
    """Create the empty curated file (header only). Never overwrites."""
    path = Path(path)
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(PD_FLAGS_HEADER_NOTE + ",".join(PD_FLAGS_COLUMNS) + "\n", encoding="utf-8")
    return path


# ------------------------------------------------------------------ masking

def mask(props: DrugProperties, fields: Iterable[str]) -> DrugProperties:
    """Cold-start simulation: hide whole field families from a drug, as if no
    source documented them, and SAY SO in ``masked_fields``.

    This is the hook the cold-start evaluation uses to turn a Path B drug into
    a Path C one: P1 must then predict what was hidden, and R2 must reason from
    predicted premises. A masked family reads as ``coverage: "none"``, which
    is why ``masked_fields`` has to be carried with it — "no record found" and
    "we hid it" are the same thing to a reader otherwise.
    """
    hide = {f for f in fields}
    bad = hide - set(FIELD_FAMILIES)
    if bad:
        raise ValueError(f"not field families: {sorted(bad)}")
    return DrugProperties(
        drug_key=props.drug_key,
        claims=[c for c in props.claims if c.field not in hide],
        coverage={f: ("none" if f in hide else v) for f, v in props.coverage.items()},
        masked_fields=sorted(set(props.masked_fields) | hide))


# ------------------------------------------------------------- claim assembly

def coverage_of(claims: Iterable[PropertyClaim], rules: Rules) -> dict[str, str]:
    """Per family: ``partial`` with at least one claim, else ``none``.

    Never ``complete``. No ingested source asserts exhaustive profiling, so
    "complete" would be a claim about pharmacology we cannot support."""
    have = {c.field for c in claims}
    return {f: ("partial" if f in have else "none") for f in rules.families}


def _strongest(rows: list[F.FdaRow]) -> F.FdaRow:
    return max(rows, key=lambda r: STRENGTH_ORDER[r.strength])


class CrossFieldStrengthError(TypeError):
    """Raised when two claims' strengths are compared across field families."""


def weakest_strength(claims: Iterable[PropertyClaim]) -> str:
    """The weakest grade among claims **of one field family**.

    R2's `strength_policy: min_premise` must call this, and it refuses a mixed
    bag on purpose. "strong" on an inhibitor claim is an AUC-fold inhibition
    potency; "strong" on a substrate claim is sensitivity to inhibition —
    metabolic dependence. ``min(strong_inhibitor, strong_substrate)`` reads as
    a confident conclusion while actually combining two different quantities,
    and a chain built that way looks strongest exactly where it is least
    meaningful. A rule that needs both must report them side by side, each
    with its own field named.
    """
    claims = list(claims)
    fields = {c.field for c in claims}
    if len(fields) > 1:
        raise CrossFieldStrengthError(
            f"strength is a within-field scale; cannot rank across {sorted(fields)}. "
            "Report each field's grade separately (config/property_rules.v1.yaml, "
            "strength.comparable_across_fields: false)")
    return min((c.strength for c in claims), key=lambda s: STRENGTH_ORDER[s],
               default="unknown")


@dataclass
class PropertiesReport:
    as_of: dict[str, str] = field(default_factory=dict)
    source_rows: Counter = field(default_factory=Counter)        # source -> parsed rows
    names: Counter = field(default_factory=Counter)              # source -> distinct names
    skipped_names: Counter = field(default_factory=Counter)      # reason -> names
    skipped_examples: dict = field(default_factory=dict)         # reason -> up to 8 names
    resolution: Counter = field(default_factory=Counter)         # identity_status -> names
    unresolved_names: list = field(default_factory=list)
    strength_conflicts: list = field(default_factory=list)       # same source, two grades
    drugs_with_claims: int = 0
    claims_stored: int = 0
    claims_by_field: Counter = field(default_factory=Counter)
    cyp_labels: dict = field(default_factory=dict)               # the go/no-go table
    transporter_labels: dict = field(default_factory=dict)
    coverage_by_family: Counter = field(default_factory=Counter)  # family -> drugs partial
    validation: dict = field(default_factory=dict)               # examples vs dd_index
    curated: dict = field(default_factory=dict)                  # pd_flags status


def _label_table(claims: list[tuple[str, PropertyClaim]], fields: tuple[str, ...],
                 values: Iterable[str]) -> dict:
    """{value: {field: {strength: distinct drugs}}} — counted in DRUGS, not
    claims: a drug listed twice for one enzyme is one labelled example."""
    seen: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    for key, c in claims:
        if c.field in fields:
            seen[(c.value, c.field, c.strength)].add(key)
    out: dict[str, dict] = {}
    for v in values:
        per = {f: {s: len(seen[(v, f, s)]) for s in ("strong", "moderate", "weak", "unknown")
                   if seen[(v, f, s)]} for f in fields}
        per = {f: d for f, d in per.items() if d}
        if per:
            out[v] = {"by_field": per,
                      "total_drugs": {f: len({k for s in STRENGTH_ORDER
                                              for k in seen[(v, f, s)]}) for f in per}}
    return out


def ingest_properties(*, store: Store | None = None, registry: Registry | None = None,
                      fetcher: Fetcher | None = None, rules: Rules | None = None,
                      pages: dict[str, str] | None = None,
                      only: Iterable[str] | None = None) -> PropertiesReport:
    """Ingest the FDA tables into `property_claims` / `property_coverage`.

    ``pages`` injects already-fetched HTML and ``only`` restricts the drug
    universe to those names (both for tests). Idempotent: claims are replaced
    per drug, so a re-run of the same pages is a no-op.
    """
    store = store or default_store()
    rules = rules or load_rules()
    if fetcher is None and pages is None:
        fetcher = Fetcher(DiskCache(".cache/http"), httpx_transport(timeout=180),
                          limits=DEFAULT_LIMITS)
    rep = PropertiesReport()

    html: dict[str, str] = {}
    for src, url in ((F.SOURCE_EXAMPLES, F.EXAMPLES_URL), (F.SOURCE_DD_INDEX, F.DD_URL)):
        if pages is not None and src in pages:
            html[src] = pages[src]
        else:
            html[src] = fetcher.get(url).text
    rows = {F.SOURCE_EXAMPLES: F.parse_examples(html[F.SOURCE_EXAMPLES]),
            F.SOURCE_DD_INDEX: F.parse_dd_index(html[F.SOURCE_DD_INDEX])}
    as_of = {src: F.content_as_of(h) for src, h in html.items()}
    rep.as_of = {k: str(v) for k, v in as_of.items()}
    for src, rs in rows.items():
        rep.source_rows[src] = len(rs)
        rep.names[src] = len({r.name for r in rs})

    # Which names are drugs at all. A regimen row states the COMBINATION's
    # behaviour and is never attributed to one ingredient; food, herbs and
    # drug classes are out of scope (CLAUDE.md).
    wanted = {n.strip().lower() for n in only} if only is not None else None
    usable: dict[str, list[F.FdaRow]] = defaultdict(list)
    examples: dict[str, list[str]] = defaultdict(list)
    for src, rs in rows.items():
        for r in rs:
            if wanted is not None and r.name.strip().lower() not in wanted:
                continue
            reason = rules.is_excluded(r.name) or (
                "combination_regimen" if rules.combination_separator in f" {r.name} ".lower()
                else None)
            if reason:
                if r.name not in examples[reason]:
                    examples[reason].append(r.name)
                continue
            usable[r.name].append(r)
    rep.skipped_names = Counter({k: len(v) for k, v in examples.items()})
    rep.skipped_examples = {k: v[:8] for k, v in examples.items()}

    # Identity through D1, in a fixed order (deterministic provenance).
    if registry is None:
        registry = Registry(fetcher or Fetcher(DiskCache(".cache/http"),
                                               httpx_transport(timeout=180)))
    resolved: dict[str, Drug] = {n: registry.resolve(n) for n in sorted(usable)}
    for n, d in resolved.items():
        rep.resolution[d.identity_status] += 1
        if d.identity_status != "verified":
            rep.unresolved_names.append({"name": n, "status": d.identity_status,
                                         "drug_key": d.drug_key})

    # (drug_key, field, canonical value, source) -> the rows that said it.
    grouped: dict[tuple[str, str, str, str], list[F.FdaRow]] = defaultdict(list)
    for name, rs in usable.items():
        d = resolved[name]
        if d.identity_status != "verified":
            continue                     # never a claim about an unidentified drug
        for r in rs:
            src = (F.SOURCE_EXAMPLES if r.table == "examples"
                   else f"{F.SOURCE_DD_INDEX}:{r.table}")
            grouped[(d.drug_key, r.field, rules.canonical(r.field, r.value), src)].append(r)

    claims_by_drug: dict[str, list[PropertyClaim]] = defaultdict(list)
    flat: list[tuple[str, PropertyClaim]] = []
    for (key, fld, value, src), rs in sorted(grouped.items()):
        conflict = None
        if len({r.strength for r in rs}) > 1:
            # Carried ON THE CLAIM, not only in this report: X2 has to be able
            # to say "the source graded this two ways" wherever a rule fires
            # on it, and an ingest log is not in the reader's hands.
            conflict = (f"{src} grades this two ways: "
                        + "; ".join(f'"{c}"' for c in sorted({r.cell for r in rs}))
                        + f" — the stronger ({_strongest(rs).strength}) is used")
            rep.strength_conflicts.append(
                {"drug_key": key, "field": fld, "value": value, "source": src,
                 "grades": sorted({r.strength for r in rs}), "kept": _strongest(rs).strength,
                 "cells": sorted({r.cell for r in rs})})
        r = _strongest(rs)
        page = F.SOURCE_EXAMPLES if r.table == "examples" else F.SOURCE_DD_INDEX
        claim = PropertyClaim(field=fld, value=value, strength=r.strength,
                              grade_conflict=conflict,
                              provenance=Provenance(kind="retrieved", source=src,
                                                    as_of=as_of[page]))
        claims_by_drug[key].append(claim)
        flat.append((key, claim))

    # Gold validation: where both pages speak about the same (drug, field,
    # value), do they agree on the grade?
    by_triple: dict[tuple[str, str, str], dict[str, str]] = defaultdict(dict)
    for (key, fld, value, src), rs in grouped.items():
        by_triple[(key, fld, value)][
            "gold" if src.startswith(F.SOURCE_DD_INDEX) else "train"] = _strongest(rs).strength
    both = {t: v for t, v in by_triple.items() if len(v) == 2}
    gold_only = [t for t, v in by_triple.items() if set(v) == {"gold"}]
    rep.validation = {
        "gold_statements": sum(1 for v in by_triple.values() if "gold" in v),
        "in_both_pages": len(both),
        "grade_agrees": sum(v["gold"] == v["train"] for v in both.values()),
        "grade_differs": [{"drug_key": k, "field": f, "value": val, **v}
                          for (k, f, val), v in sorted(both.items())
                          if v["gold"] != v["train"]],
        "gold_only": [{"drug_key": k, "field": f, "value": v} for k, f, v in sorted(gold_only)],
    }

    with store.tx() as c:
        for src, url in ((F.SOURCE_EXAMPLES, F.EXAMPLES_URL), (F.SOURCE_DD_INDEX, F.DD_URL)):
            store.register_source(src, version=str(as_of[src]), as_of=as_of[src], url=url,
                                  license=F.LICENSE, kind="properties", conn=c)
        for name, d in resolved.items():
            if store.get_drug(d.drug_key) is None:
                store.put_drug(d, c)
            for k in d.ingredients + d.candidates:
                sub = registry.lookup(k)
                if sub is not None and store.get_drug(k) is None:
                    store.put_drug(sub, c)
        for key, claims in sorted(claims_by_drug.items()):
            props = DrugProperties(drug_key=key, claims=claims,
                                   coverage=coverage_of(claims, rules))
            store.put_properties(props, c)
            for f, v in props.coverage.items():
                if v != "none":
                    rep.coverage_by_family[f] += 1
        # Which drugs each page covers. Registered as kind="properties", so D2
        # can never read this as pair coverage.
        for src in (F.SOURCE_EXAMPLES, F.SOURCE_DD_INDEX):
            keys = {k for (k, _, _, s) in grouped if s == src or s.startswith(f"{src}:")}
            store.add_source_drugs(src, keys, c)

    rep.drugs_with_claims = len(claims_by_drug)
    rep.claims_stored = len(flat)
    rep.claims_by_field = Counter(c.field for _, c in flat)
    rep.cyp_labels = _label_table(flat, CYP_FIELDS, rules.cyp)
    rep.transporter_labels = _label_table(
        flat, ("transporter_substrate", "transporter_inhibitor"), rules.transporters)

    curated = load_pd_flags(rules=rules)
    rep.curated = {"pd_flags_csv": str(PD_FLAGS_CSV), "rows": len(curated),
                   "status": "awaiting_curation" if not curated else "curated"}
    return rep


# ------------------------------------------------------------------- lookup

def properties(drug_key: str, *, store: Store | None = None,
               masked_fields: Iterable[str] = ()) -> DrugProperties:
    """Everything retrieved about one drug. A drug with no record comes back
    with every family ``none`` and no claims — which means NO RECORD FOUND."""
    store = store or default_store()
    claims = store.get_claims(drug_key)
    cov = store.get_coverage(drug_key) or {f: "none" for f in FIELD_FAMILIES}
    props = DrugProperties(drug_key=drug_key, claims=claims, coverage=cov)
    return mask(props, masked_fields) if masked_fields else props


def label_tables(flat: list[tuple[str, PropertyClaim]], rules: Rules | None = None) -> dict:
    """Label support per enzyme / transporter, counted in distinct drugs.

    This is the number that says whether a label can be learned at all: a
    (field, value) pair with a handful of positive drugs cannot be, and saying
    so from this table is cheaper than discovering it from a bad AUROC."""
    rules = rules or load_rules()
    return {"cyp": _label_table(flat, CYP_FIELDS, rules.cyp),
            "transporter": _label_table(
                flat, ("transporter_substrate", "transporter_inhibitor"), rules.transporters)}


def stored_claims(store: Store | None = None) -> list[tuple[str, PropertyClaim]]:
    """Every stored claim as (drug_key, claim). Cheap enough at this size."""
    store = store or default_store()
    from ddi.data.store import property_claims
    with store.engine.connect() as c:
        rows = c.execute(property_claims.select()).all()
    return [(r.drug_key, PropertyClaim(field=r.field, value=r.value, strength=r.strength,
                                       provenance=Provenance(kind=r.prov_kind,
                                                             source=r.prov_source,
                                                             confidence=r.prov_conf)))
            for r in rows]


def cyp_label_counts(store: Store | None = None) -> dict:
    """The per-CYP label table straight from the store, for `make card`."""
    return label_tables(stored_claims(store))
