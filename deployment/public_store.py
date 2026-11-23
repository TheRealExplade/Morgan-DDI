"""Build and recognize the read-only public inference snapshot."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path
from unicodedata import normalize

APPLICATION_ID = 0x44444931
SCHEMA_VERSION = 1
TABLES = (
    "drugs", "drug_provenance", "drug_synonyms", "fingerprints",
    "sources", "source_drugs", "property_claims", "property_coverage",
    "documented_interactions", "interaction_provenance", "sources_searched",
)
FDA_SOURCES = ("FDA:examples", "FDA:dd_index")


def check_snapshot(path: Path) -> None:
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        if (conn.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID
                or conn.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION):
            raise ValueError("Expected an exported public inference snapshot")
        if not all(conn.execute(f"SELECT 1 FROM {name} LIMIT 1").fetchone()
                   for name in ("drugs", "drug_synonyms", "property_claims")):
            raise ValueError("The public inference snapshot has no identities or FDA claims")
        for name in ("documented_interactions", "interaction_provenance", "sources_searched"):
            if conn.execute(f"SELECT 1 FROM {name} LIMIT 1").fetchone():
                raise ValueError("Unexpected pair data in the public inference snapshot")
        if {row[0] for row in conn.execute("SELECT source FROM sources")} != set(FDA_SOURCES):
            raise ValueError("Unexpected evidence sources in the public inference snapshot")


def build_snapshot(source: Path, output: Path) -> None:
    """Create a separate database from verified identity facts and FDA table claims."""
    if output.exists():
        raise FileExistsError(output)
    with closing(sqlite3.connect(output, uri=True)) as conn, conn:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("ATTACH DATABASE ? AS frozen", (source.resolve().as_uri() + "?mode=ro",))
        for name in TABLES:
            sql = conn.execute(
                "SELECT sql FROM frozen.sqlite_schema WHERE type='table' AND name=?", (name,)
            ).fetchone()
            conn.execute(sql[0])
        conn.execute("""
            INSERT INTO drugs
            SELECT drug_key, canonical_name, rxcui, pubchem_cid, NULL, smiles_raw, smiles_std,
                   inchikey, inchikey_skeleton, modality, identity_status, structure_status,
                   '[]', '[]'
            FROM frozen.drugs AS d
            WHERE identity_status = 'verified' AND modality IN ('small_molecule', 'biologic')
              AND rxcui IS NOT NULL
              AND EXISTS (SELECT 1 FROM frozen.drug_provenance AS p
                          WHERE p.drug_key = d.drug_key AND p.prov_source LIKE 'RxNorm:properties:%')
              AND ((smiles_raw IS NULL AND smiles_std IS NULL) OR
                   (pubchem_cid IS NOT NULL AND EXISTS (
                       SELECT 1 FROM frozen.drug_provenance AS p
                       WHERE p.drug_key = d.drug_key
                         AND p.prov_source LIKE 'PubChem:compound/name:%'
                   )))
        """)
        drugs = conn.execute("SELECT drug_key, canonical_name FROM drugs ORDER BY drug_key").fetchall()
        aliases = {}
        for key, name in drugs:
            name_norm = " ".join(normalize("NFKC", name).split()).casefold()
            aliases.setdefault(name_norm, []).append(key)
        conn.executemany(
            "INSERT INTO drug_synonyms VALUES (?, ?)",
            ((name, keys[0]) for name, keys in aliases.items() if len(keys) == 1),
        )
        # Reference only the upstream identifiers. The source database includes
        # local resolution traces and input aliases from other data collections.
        for pos, field, prefix in (
            (0, "rxcui", "RxNorm:properties:rxcui="),
            (1, "pubchem_cid", "PubChem:compound:cid="),
        ):
            conn.execute(f"""
                INSERT INTO drug_provenance
                SELECT drug_key, ?, 'retrieved', ? || {field}, NULL, NULL, NULL
                FROM drugs WHERE {field} IS NOT NULL
            """, (pos, prefix))
        conn.execute("""
            INSERT INTO sources
            SELECT * FROM frozen.sources WHERE source IN (?, ?) AND kind = 'properties'
        """, FDA_SOURCES)
        conn.execute("""
            INSERT INTO property_claims
            SELECT p.* FROM frozen.property_claims AS p JOIN drugs USING (drug_key)
            WHERE p.prov_kind = 'retrieved'
              AND p.prov_source IN ('FDA:examples', 'FDA:dd_index:T2-1',
                                    'FDA:dd_index:T2-2', 'FDA:dd_index:T2-3')
        """)
        conn.execute("""
            INSERT INTO property_coverage
            SELECT DISTINCT drug_key, field, 'partial' FROM property_claims
        """)
        conn.execute(f"PRAGMA application_id={APPLICATION_ID}")
        conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
    check_snapshot(output)
