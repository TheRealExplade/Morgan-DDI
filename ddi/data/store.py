"""Persistence for the data layer: SQLite through SQLAlchemy Core.

The connection URL is the only thing that would change to move to another
database (DECISIONS.md, 2026-11-20). Tables mirror the contracts. Invariants
that matter too much to live only in Pydantic are also database CHECKs:

* ``ordered_pair``: ``drug_key_a < drug_key_b`` (invariant 1)
* ``conf_only_when_predicted`` on EVERY provenance row (invariant 4). This is
  why provenance lives in rows, not JSON: SQLite cannot CHECK inside JSON.
* no ``dk_unresolved_`` key in an interaction unless its status is
  ``identity_unresolved`` (invariant 5)
* a ``dk_unresolved_`` drug is never ``verified``

Every write is an upsert on the natural key, so re-running an ingest never
duplicates rows. A record's child rows (provenance, coverage) are replaced
wholesale inside the same transaction.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from sqlalchemy import (
    CheckConstraint,
    Column,
    Connection,
    Date,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    MetaData,
    PrimaryKeyConstraint,
    String,
    Table,
    Text,
    UniqueConstraint,
    create_engine,
    delete,
    event,
    func,
    select,
)
from sqlalchemy.dialects.sqlite import insert

from ddi.contracts.records import (
    UNRESOLVED_PREFIX,
    DocumentedInteraction,
    Drug,
    DrugProperties,
    PropertyClaim,
    Provenance,
    Representation,
)

DEFAULT_URL = "sqlite:///data/ddi.sqlite"

md = MetaData()


def _prov_columns() -> list[Column]:
    return [
        Column("pos", Integer, nullable=False),
        Column("prov_kind", String, nullable=False),
        Column("prov_source", Text, nullable=False),
        Column("prov_conf", Float),
        Column("prov_as_of", Date),
        Column("prov_model_version", String),
    ]


def _prov_checks(prefix: str) -> list[CheckConstraint]:
    return [
        CheckConstraint("prov_kind IN ('retrieved','predicted','inferred')",
                        name=f"{prefix}_prov_kind"),
        CheckConstraint("(prov_kind = 'predicted') = (prov_conf IS NOT NULL)",
                        name=f"{prefix}_conf_only_when_predicted"),
    ]


def _in(col: str, values: Iterable[str]) -> str:
    return f"{col} IN ({','.join(repr(v) for v in values)})"


drugs = Table(
    "drugs", md,
    Column("drug_key", String, primary_key=True),
    Column("canonical_name", Text, nullable=False),
    Column("rxcui", String),
    Column("pubchem_cid", Integer),
    Column("chembl_id", String),
    Column("smiles_raw", Text),
    Column("smiles_std", Text),
    Column("inchikey", String),
    Column("inchikey_skeleton", String),
    Column("modality", String, nullable=False),
    Column("identity_status", String, nullable=False),
    Column("structure_status", String, nullable=False),
    Column("ingredients", Text, nullable=False),      # JSON list of drug_keys
    Column("candidates", Text, nullable=False),       # JSON list of drug_keys
    CheckConstraint(_in("modality", ["small_molecule", "biologic", "mixture", "unknown"]),
                    name="drug_modality"),
    CheckConstraint(_in("identity_status", ["verified", "ambiguous", "unresolved"]),
                    name="drug_identity_status"),
    CheckConstraint(_in("structure_status", ["available", "unavailable", "not_applicable"]),
                    name="drug_structure_status"),
    CheckConstraint(f"NOT (drug_key LIKE '{UNRESOLVED_PREFIX}%' "
                    f"AND identity_status = 'verified')", name="unresolved_never_verified"),
)

drug_provenance = Table(
    "drug_provenance", md,
    Column("drug_key", String, ForeignKey("drugs.drug_key", ondelete="CASCADE"),
           nullable=False),
    *_prov_columns(),
    PrimaryKeyConstraint("drug_key", "pos"),
    *_prov_checks("drug"),
)

drug_synonyms = Table(
    "drug_synonyms", md,
    Column("name_norm", Text, primary_key=True),      # D1-normalised input name
    Column("drug_key", String, ForeignKey("drugs.drug_key"), nullable=False),
)

fingerprints = Table(
    "fingerprints", md,
    Column("inchikey", String, nullable=False),
    Column("standardizer_version", String, nullable=False),
    Column("drug_key", String, ForeignKey("drugs.drug_key"), nullable=False),
    Column("ecfp4_bits", Text, nullable=False),       # "0101..." 1024 chars
    Column("ecfp4_counts", Text, nullable=False),     # JSON list of 1024 ints
    Column("fcfp4_bits", Text, nullable=False),
    Column("descriptors", Text, nullable=False),      # JSON object
    PrimaryKeyConstraint("inchikey", "standardizer_version"),
)

property_claims = Table(
    "property_claims", md,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("drug_key", String, ForeignKey("drugs.drug_key"), nullable=False),
    Column("field", String, nullable=False),
    Column("value", Text, nullable=False),
    Column("strength", String, nullable=False),
    Column("grade_conflict", Text),      # verbatim rival wording, or NULL
    Column("needs_review", Integer, nullable=False, server_default="0"),
    Column("parent_class", Text),
    Column("probe_substrate", Integer, nullable=False, server_default="0"),
    *[c for c in _prov_columns() if c.name != "pos"],
    UniqueConstraint("drug_key", "field", "value", "prov_source", name="claim_natural_key"),
    CheckConstraint(_in("strength", ["strong", "moderate", "weak", "unknown"]),
                    name="claim_strength"),
    *_prov_checks("claim"),
)

property_coverage = Table(
    "property_coverage", md,
    Column("drug_key", String, ForeignKey("drugs.drug_key"), nullable=False),
    Column("field", String, nullable=False),
    Column("coverage", String, nullable=False),
    PrimaryKeyConstraint("drug_key", "field"),
    CheckConstraint(_in("coverage", ["complete", "partial", "none"]), name="coverage_value"),
)

documented_interactions = Table(
    "documented_interactions", md,
    Column("drug_key_a", String, ForeignKey("drugs.drug_key"), nullable=False),
    Column("drug_key_b", String, ForeignKey("drugs.drug_key"), nullable=False),
    Column("status", String, nullable=False),
    Column("description", Text),
    Column("mechanism_text", Text),
    Column("severity_text", Text),     # verbatim from source; NEVER modelled
    Column("management_text", Text),   # verbatim from source
    PrimaryKeyConstraint("drug_key_a", "drug_key_b"),
    CheckConstraint("drug_key_a < drug_key_b", name="ordered_pair"),
    CheckConstraint(_in("status", ["documented", "not_documented", "partial", "unavailable",
                                   "identity_unresolved"]), name="interaction_status"),
    CheckConstraint(f"status = 'identity_unresolved' OR (drug_key_a NOT LIKE "
                    f"'{UNRESOLVED_PREFIX}%' AND drug_key_b NOT LIKE '{UNRESOLVED_PREFIX}%')",
                    name="no_unresolved_in_analysed_pair"),
)

interaction_provenance = Table(
    "interaction_provenance", md,
    Column("drug_key_a", String, nullable=False),
    Column("drug_key_b", String, nullable=False),
    *_prov_columns(),
    PrimaryKeyConstraint("drug_key_a", "drug_key_b", "pos"),
    ForeignKeyConstraint(["drug_key_a", "drug_key_b"],
                         ["documented_interactions.drug_key_a",
                          "documented_interactions.drug_key_b"], ondelete="CASCADE"),
    *_prov_checks("interaction"),
)

sources_searched = Table(
    "sources_searched", md,
    Column("drug_key_a", String, nullable=False),
    Column("drug_key_b", String, nullable=False),
    Column("source", String, nullable=False),
    PrimaryKeyConstraint("drug_key_a", "drug_key_b", "source"),
    ForeignKeyConstraint(["drug_key_a", "drug_key_b"],
                         ["documented_interactions.drug_key_a",
                          "documented_interactions.drug_key_b"], ondelete="CASCADE"),
)

# Which sources were ingested, and which drugs each one covers. This is what
# lets "not_documented" mean "both drugs are in the source and no record was
# found" — as opposed to "the source does not know one of these drugs".
#
# ``kind`` exists because that reasoning is only valid for a source that
# documents PAIRS. A property source (the FDA CYP tables) knows thousands of
# drugs and nothing about any pair, so counting it would turn "both drugs are
# in a source" into "not_documented" on evidence that cannot support it. D2
# filters on this column; D3 registers with kind="properties".
sources = Table(
    "sources", md,
    Column("source", String, primary_key=True),       # e.g. "DDInter2"
    Column("version", String),
    Column("as_of", Date),
    Column("url", Text),
    Column("license", Text),
    Column("kind", String, nullable=False, server_default="interactions"),
    CheckConstraint(_in("kind", ["interactions", "properties"]), name="source_kind"),
)

source_drugs = Table(
    "source_drugs", md,
    Column("source", String, ForeignKey("sources.source"), nullable=False),
    Column("drug_key", String, ForeignKey("drugs.drug_key"), nullable=False),
    PrimaryKeyConstraint("source", "drug_key"),
)


def claim_from_row(r) -> PropertyClaim:
    """One property_claims row as a contract record: the single row -> claim
    mapping, shared by every reader so no reader drops a column."""
    return PropertyClaim(field=r.field, value=r.value, strength=r.strength,
                         grade_conflict=r.grade_conflict, provenance=_prov(r),
                         needs_review=bool(r.needs_review), parent_class=r.parent_class,
                         probe_substrate=bool(r.probe_substrate))


def _bits(v: list[int]) -> str:
    return "".join("1" if b else "0" for b in v)


def _unbits(s: str) -> list[int]:
    return [1 if c == "1" else 0 for c in s]


def _prov_rows(provs: list[Provenance], **key: object) -> list[dict]:
    return [dict(key, pos=i, prov_kind=p.kind, prov_source=p.source, prov_conf=p.confidence,
                 prov_as_of=p.as_of, prov_model_version=p.model_version)
            for i, p in enumerate(provs)]


def _prov(row) -> Provenance:
    return Provenance(kind=row.prov_kind, source=row.prov_source, confidence=row.prov_conf,
                      as_of=row.prov_as_of, model_version=row.prov_model_version)


class Store:
    def __init__(self, url: str = DEFAULT_URL) -> None:
        if url.startswith("sqlite:///") and not url.startswith("sqlite:///:memory:"):
            Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(url)
        if self.engine.dialect.name == "sqlite":
            @event.listens_for(self.engine, "connect")
            def _fk_on(dbapi_conn, _):  # SQLite ignores FKs unless asked
                dbapi_conn.execute("PRAGMA foreign_keys=ON")
        md.create_all(self.engine)
        self._migrate()

    def _migrate(self) -> None:
        """Columns added after a store was first written. SQLite only; each
        step is idempotent and leaves existing rows at the column's default.
        A CHECK added by ALTER is not retrofitted, which is why every writer
        also validates (``register_source``)."""
        with self.engine.begin() as c:
            have = {r[1] for r in c.exec_driver_sql("PRAGMA table_info(sources)")}
            if have and "kind" not in have:    # pre-D3 store: DDInter only
                c.exec_driver_sql("ALTER TABLE sources ADD COLUMN kind TEXT NOT NULL "
                                  "DEFAULT 'interactions'")
            have = {r[1] for r in c.exec_driver_sql("PRAGMA table_info(property_claims)")}
            if have and "grade_conflict" not in have:
                c.exec_driver_sql("ALTER TABLE property_claims ADD COLUMN grade_conflict TEXT")
            for col, ddl in (("needs_review", "INTEGER NOT NULL DEFAULT 0"),
                             ("parent_class", "TEXT"),
                             ("probe_substrate", "INTEGER NOT NULL DEFAULT 0")):
                if have and col not in have:
                    c.exec_driver_sql(f"ALTER TABLE property_claims ADD COLUMN {col} {ddl}")

    @contextmanager
    def tx(self) -> Iterator[Connection]:
        with self.engine.begin() as conn:
            yield conn

    # ---------------------------------------------------------------- drugs

    def put_drug(self, d: Drug, conn: Connection | None = None) -> None:
        with (self._same(conn)) as c:
            row = d.model_dump(exclude={"provenance", "ingredients", "candidates"})
            row["ingredients"] = json.dumps(d.ingredients)
            row["candidates"] = json.dumps(d.candidates)
            c.execute(insert(drugs).values(row).on_conflict_do_update(
                index_elements=["drug_key"], set_={k: v for k, v in row.items()
                                                   if k != "drug_key"}))
            c.execute(delete(drug_provenance).where(drug_provenance.c.drug_key == d.drug_key))
            if d.provenance:
                c.execute(insert(drug_provenance), _prov_rows(d.provenance, drug_key=d.drug_key))

    def get_drug(self, drug_key: str) -> Drug | None:
        with self.engine.connect() as c:
            row = c.execute(select(drugs).where(drugs.c.drug_key == drug_key)).first()
            if row is None:
                return None
            provs = c.execute(select(drug_provenance)
                              .where(drug_provenance.c.drug_key == drug_key)
                              .order_by(drug_provenance.c.pos)).all()
        data = dict(row._mapping)
        data["ingredients"] = json.loads(data["ingredients"])
        data["candidates"] = json.loads(data["candidates"])
        data["provenance"] = [_prov(p) for p in provs]
        return Drug.model_validate(data)

    def put_synonym(self, name_norm: str, drug_key: str, conn: Connection | None = None) -> None:
        with self._same(conn) as c:
            c.execute(insert(drug_synonyms).values(name_norm=name_norm, drug_key=drug_key)
                      .on_conflict_do_update(index_elements=["name_norm"],
                                             set_={"drug_key": drug_key}))

    def drug_for_name(self, name_norm: str) -> Drug | None:
        with self.engine.connect() as c:
            key = c.execute(select(drug_synonyms.c.drug_key)
                            .where(drug_synonyms.c.name_norm == name_norm)).scalar()
        return self.get_drug(key) if key else None

    # --------------------------------------------------------- fingerprints

    def put_representation(self, rep: Representation, inchikey: str,
                           conn: Connection | None = None) -> None:
        row = dict(inchikey=inchikey, standardizer_version=rep.standardizer_version,
                   drug_key=rep.drug_key, ecfp4_bits=_bits(rep.ecfp4_bits),
                   ecfp4_counts=json.dumps(rep.ecfp4_counts),
                   fcfp4_bits=_bits(rep.fcfp4_bits),
                   descriptors=json.dumps(rep.descriptors, sort_keys=True))
        with self._same(conn) as c:
            c.execute(insert(fingerprints).values(row).on_conflict_do_update(
                index_elements=["inchikey", "standardizer_version"],
                set_={k: v for k, v in row.items()
                      if k not in ("inchikey", "standardizer_version")}))

    def get_representation(self, inchikey: str, standardizer_version: str
                           ) -> Representation | None:
        with self.engine.connect() as c:
            row = c.execute(select(fingerprints).where(
                fingerprints.c.inchikey == inchikey,
                fingerprints.c.standardizer_version == standardizer_version)).first()
        if row is None:
            return None
        return Representation(drug_key=row.drug_key, ecfp4_bits=_unbits(row.ecfp4_bits),
                              ecfp4_counts=json.loads(row.ecfp4_counts),
                              fcfp4_bits=_unbits(row.fcfp4_bits),
                              descriptors=json.loads(row.descriptors),
                              standardizer_version=row.standardizer_version)

    # ----------------------------------------------------------- properties

    def put_claims(self, drug_key: str, claims: Iterable[PropertyClaim],
                   conn: Connection | None = None) -> None:
        with self._same(conn) as c:
            for cl in claims:
                p = cl.provenance
                row = dict(drug_key=drug_key, field=cl.field, value=cl.value,
                           strength=cl.strength, grade_conflict=cl.grade_conflict,
                           needs_review=int(cl.needs_review), parent_class=cl.parent_class,
                           probe_substrate=int(cl.probe_substrate),
                           prov_kind=p.kind, prov_source=p.source,
                           prov_conf=p.confidence, prov_as_of=p.as_of,
                           prov_model_version=p.model_version)
                c.execute(insert(property_claims).values(row).on_conflict_do_update(
                    index_elements=["drug_key", "field", "value", "prov_source"],
                    set_={k: row[k] for k in ("strength", "grade_conflict", "needs_review",
                                              "parent_class", "probe_substrate", "prov_kind",
                                              "prov_conf", "prov_as_of",
                                              "prov_model_version")}))

    def put_coverage(self, drug_key: str, coverage: dict[str, str],
                     conn: Connection | None = None) -> None:
        with self._same(conn) as c:
            for f, v in coverage.items():
                c.execute(insert(property_coverage).values(drug_key=drug_key, field=f,
                                                           coverage=v)
                          .on_conflict_do_update(index_elements=["drug_key", "field"],
                                                 set_={"coverage": v}))

    def put_properties(self, props: DrugProperties, conn: Connection | None = None) -> None:
        """Replace this drug's claims and coverage with exactly these."""
        with self._same(conn) as c:
            c.execute(delete(property_claims).where(property_claims.c.drug_key == props.drug_key))
            c.execute(delete(property_coverage)
                      .where(property_coverage.c.drug_key == props.drug_key))
            self.put_claims(props.drug_key, props.claims, c)
            self.put_coverage(props.drug_key, props.coverage, c)

    def get_claims(self, drug_key: str) -> list[PropertyClaim]:
        with self.engine.connect() as c:
            rows = c.execute(select(property_claims)
                             .where(property_claims.c.drug_key == drug_key)
                             .order_by(property_claims.c.id)).all()
        return [claim_from_row(r) for r in rows]

    def get_coverage(self, drug_key: str) -> dict[str, str]:
        with self.engine.connect() as c:
            rows = c.execute(select(property_coverage)
                             .where(property_coverage.c.drug_key == drug_key)).all()
        return {r.field: r.coverage for r in rows}

    # --------------------------------------------------------- interactions

    def put_interaction(self, rec: DocumentedInteraction, conn: Connection | None = None
                        ) -> None:
        a, b = rec.pair_key
        row = dict(drug_key_a=a, drug_key_b=b, status=rec.status, description=rec.description,
                   mechanism_text=rec.mechanism_text, severity_text=rec.severity_text,
                   management_text=rec.management_text)
        with self._same(conn) as c:
            c.execute(insert(documented_interactions).values(row).on_conflict_do_update(
                index_elements=["drug_key_a", "drug_key_b"],
                set_={k: v for k, v in row.items() if k not in ("drug_key_a", "drug_key_b")}))
            for t in (interaction_provenance, sources_searched):
                c.execute(delete(t).where(t.c.drug_key_a == a, t.c.drug_key_b == b))
            if rec.provenance:
                c.execute(insert(interaction_provenance),
                          _prov_rows(rec.provenance, drug_key_a=a, drug_key_b=b))
            if rec.sources_searched:
                c.execute(insert(sources_searched),
                          [dict(drug_key_a=a, drug_key_b=b, source=s)
                           for s in rec.sources_searched])

    def get_interaction(self, pair_key: tuple[str, str]) -> DocumentedInteraction | None:
        a, b = sorted(pair_key)
        with self.engine.connect() as c:
            row = c.execute(select(documented_interactions).where(
                documented_interactions.c.drug_key_a == a,
                documented_interactions.c.drug_key_b == b)).first()
            if row is None:
                return None
            provs = c.execute(select(interaction_provenance).where(
                interaction_provenance.c.drug_key_a == a,
                interaction_provenance.c.drug_key_b == b)
                .order_by(interaction_provenance.c.pos)).all()
            srcs = c.execute(select(sources_searched.c.source).where(
                sources_searched.c.drug_key_a == a, sources_searched.c.drug_key_b == b)
                .order_by(sources_searched.c.source)).scalars().all()
        return DocumentedInteraction(
            pair_key=(a, b), status=row.status, description=row.description,
            mechanism_text=row.mechanism_text, severity_text=row.severity_text,
            management_text=row.management_text, sources_searched=list(srcs),
            provenance=[_prov(p) for p in provs])

    # -------------------------------------------------------------- sources

    def register_source(self, source: str, *, version: str | None, as_of: date | None,
                        url: str | None, license: str | None,
                        kind: str = "interactions", conn: Connection | None = None) -> None:
        if kind not in ("interactions", "properties"):
            raise ValueError(f"source kind must be interactions|properties, got {kind!r}")
        row = dict(source=source, version=version, as_of=as_of, url=url, license=license,
                   kind=kind)
        with self._same(conn) as c:
            c.execute(insert(sources).values(row).on_conflict_do_update(
                index_elements=["source"], set_={k: v for k, v in row.items() if k != "source"}))

    def add_source_drugs(self, source: str, drug_keys: Iterable[str],
                         conn: Connection | None = None) -> None:
        rows = [dict(source=source, drug_key=k) for k in set(drug_keys)]
        if rows:
            with self._same(conn) as c:
                c.execute(insert(source_drugs).on_conflict_do_nothing(), rows)

    def sources_covering(self, drug_key: str) -> set[str]:
        with self.engine.connect() as c:
            return set(c.execute(select(source_drugs.c.source)
                                 .where(source_drugs.c.drug_key == drug_key)).scalars())

    def source_info(self, kind: str | None = None) -> list[dict]:
        """Registered sources, optionally only those of one kind. D2 passes
        kind="interactions": a property source documents no pair, so its
        silence about a pair says nothing."""
        q = select(sources).order_by(sources.c.source)
        if kind is not None:
            q = q.where(sources.c.kind == kind)
        with self.engine.connect() as c:
            return [dict(r._mapping) for r in c.execute(q)]

    # ----------------------------------------------------------------- misc

    def counts(self) -> dict[str, int]:
        with self.engine.connect() as c:
            return {t.name: c.execute(select(func.count()).select_from(t)).scalar_one()
                    for t in md.sorted_tables}

    @contextmanager
    def _same(self, conn: Connection | None) -> Iterator[Connection]:
        """Join the caller's transaction, or open one."""
        if conn is not None:
            yield conn
        else:
            with self.engine.begin() as c:
                yield c


_default: Store | None = None


def default_store() -> Store:
    global _default
    if _default is None:
        _default = Store(os.environ.get("DDI_DB", DEFAULT_URL))
    return _default
