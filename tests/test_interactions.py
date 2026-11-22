"""Gate 2: D2 interaction store, on an 11-drug DDInter excerpt."""

import csv
import os
from pathlib import Path

import pytest
from sqlalchemy import select

from ddi.data import interactions as I
from ddi.data import store as S
from ddi.data.cache import DEFAULT_LIMITS, DiskCache, Fetcher, httpx_transport
from ddi.data.registry import Registry
from ddi.data.sources import ddinter

DATA = Path(__file__).parent / "data"
MINI = DATA / "ddinter_mini"
RECORD = os.environ.get("DDI_RECORD") == "1"
IDS = {"DDInter676", "DDInter1340", "DDInter20", "DDInter1951", "DDInter1841", "DDInter743",
       "DDInter1662", "DDInter413", "DDInter83", "DDInter394", "DDInter108"}


@pytest.fixture(scope="module")
def fetcher():
    return Fetcher(DiskCache(DATA / "http_cache"), httpx_transport(timeout=180) if RECORD else None,
                   limits={**DEFAULT_LIMITS, **ddinter.HOST_RATE})


@pytest.fixture(scope="module")
def registry(fetcher):
    return Registry(fetcher)


@pytest.fixture(scope="module")
def ingested(tmp_path_factory, fetcher, registry):
    st = S.Store(f"sqlite:///{tmp_path_factory.mktemp('d2') / 'ddi.sqlite'}")
    rep = I.ingest_ddinter(MINI, store=st, registry=registry, fetcher=fetcher, ids=IDS)
    return st, rep


def key(registry, name):
    return registry.resolve(name).drug_key


def pair(registry, a, b):
    return tuple(sorted((key(registry, a), key(registry, b))))


# ------------------------------------------------------- 1. resolution rate

def test_resolution_rate_reported(ingested, request):
    _, rep = ingested
    assert rep.names == len(IDS)
    assert sum(rep.resolution.values()) == rep.names
    request.config._ddi_d2_mini = (
        f"D2 mini ingest: {rep.resolution['verified']}/{rep.names} names verified "
        f"({rep.resolution_rate():.0%}); {dict(rep.resolution_detail)}; "
        f"pairs: source {rep.source_pairs} (csv {rep.csv_pairs}, json {rep.json_pairs}, "
        f"json-only {rep.json_only_pairs}) -> stored {rep.stored_pairs}; "
        f"dropped {dict(rep.dropped_pairs)}")


# ---------------------------------------------- 2. nothing unresolved stored

def test_zero_unresolved_keys_in_documented_interactions(ingested):
    st, _ = ingested
    with st.engine.connect() as c:
        rows = c.execute(select(S.documented_interactions.c.drug_key_a,
                                S.documented_interactions.c.drug_key_b)).all()
    assert rows
    assert not [r for r in rows if any(k.startswith("dk_unresolved_") for k in r)]


# -------------------------------------- 3. documented / not_documented / ...

def test_known_interacting_pair_is_documented(ingested, registry):
    st, _ = ingested
    rec = I.lookup(pair(registry, "warfarin", "fluconazole"), store=st)
    assert rec.status == "documented"
    assert rec.severity_text == "Major"            # verbatim DDInter Level
    assert rec.sources_searched == ["DDInter2"]
    assert all(p.kind == "retrieved" and p.source.startswith("DDInter2:") for p in rec.provenance)


def test_pair_missing_from_bulk_csvs_is_documented_from_json(ingested, registry):
    """Sertraline + tramadol (serotonin syndrome) is absent from DDInter's bulk
    CSVs. It must not come back not_documented."""
    st, _ = ingested
    with open(next(MINI.glob("*.csv")), encoding="utf-8"):
        pass
    in_csv = any({r["Drug_A"], r["Drug_B"]} == {"Sertraline", "Tramadol"}
                 for f in MINI.glob("*.csv")
                 for r in csv.DictReader(open(f, encoding="utf-8")))
    assert not in_csv
    rec = I.lookup(pair(registry, "sertraline", "tramadol"), store=st)
    assert rec.status == "documented" and rec.severity_text == "Major"
    assert "synergy" in rec.mechanism_text
    assert any(p.source.endswith(":json") for p in rec.provenance)


def test_known_absent_pair_is_not_documented_with_sources(ingested, registry):
    st, _ = ingested
    rec = I.lookup(pair(registry, *ABSENT), store=st)
    assert rec.status == "not_documented"
    assert rec.sources_searched == ["DDInter2"]
    assert rec.provenance and rec.provenance[0].source == "DDInter2:no-record-for-pair"


def test_drug_outside_every_source_is_unavailable_not_negative(ingested, registry):
    st, _ = ingested
    outsider = registry.resolve("levo-methamphetamine")   # not in the excerpt
    st.put_drug(outsider)
    rec = I.lookup(tuple(sorted((outsider.drug_key, key(registry, "warfarin")))), store=st)
    assert rec.status == "unavailable"


def test_mixture_reads_through_its_ingredients(ingested, registry):
    st, _ = ingested
    aug = registry.resolve("Augmentin")
    st.put_drug(aug)
    rec = I.lookup(tuple(sorted((aug.drug_key, key(registry, "warfarin")))), store=st)
    assert rec.status == "partial"          # amoxicillin + warfarin is documented
    assert rec.provenance


def test_unresolved_key_is_a_stop_record(ingested, registry):
    st, _ = ingested
    rec = I.lookup(("dk_unresolved_metho", key(registry, "warfarin")), store=st)
    assert rec.status == "identity_unresolved" and rec.sources_searched == []


# --------------------------------------------------- 4. directed duplicates

def test_directed_duplicates_collapse_to_one_row(ingested, registry):
    st, rep = ingested
    # JSON lists sertraline+tramadol on both drugs' pages: one stored row.
    assert st.get_interaction(pair(registry, "tramadol", "sertraline")) is not None
    assert st.counts()["documented_interactions"] == rep.stored_pairs
    assert rep.source_rows > rep.source_pairs     # duplicates existed and were merged


def test_reversed_csv_rows_produce_one_row(tmp_path, fetcher, registry):
    d = tmp_path / "dd"
    d.mkdir()
    rows = [("DDInter1951", "Warfarin", "DDInter743", "Fluconazole", "Major"),
            ("DDInter743", "Fluconazole", "DDInter1951", "Warfarin", "Major")]
    for code in ddinter.ATC_FILES:
        with open(d / f"ddinter_downloads_code_{code}.csv", "w", newline="",
                  encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["DDInterID_A", "Drug_A", "DDInterID_B", "Drug_B", "Level"])
            if code == "B":
                w.writerows(rows)
    st = S.Store(f"sqlite:///{tmp_path / 'x.sqlite'}")
    rep = I.ingest_ddinter(d, store=st, registry=registry, fetcher=fetcher,
                           ids={"DDInter1951", "DDInter743"})
    assert rep.stored_pairs == 1 and st.counts()["documented_interactions"] == 1


# ------------------------------------------------------------ 5. idempotent

def test_ingest_is_idempotent(tmp_path, fetcher, registry):
    st = S.Store(f"sqlite:///{tmp_path / 'ddi.sqlite'}")
    I.ingest_ddinter(MINI, store=st, registry=registry, fetcher=fetcher, ids=IDS)
    first = st.counts()
    I.ingest_ddinter(MINI, store=st, registry=registry, fetcher=fetcher, ids=IDS)
    assert st.counts() == first


def test_route_variant_pairs_are_not_attributed_to_the_systemic_drug(tmp_path):
    """DDInter's "Dexamethasone (ophthalmic)" and "Dexamethasone" resolve to
    one drug. Only the plain entry's pairs are kept."""
    import json as _json
    from datetime import date as _date

    from ddi.contracts.records import Drug
    from ddi.data.cache import Response

    pages = {"DDInter1": ("Dexamethasone", [("DDInter3", "Warfarin", "Moderate")]),
             "DDInter2": ("Dexamethasone (ophthalmic)", [("DDInter3", "Warfarin", "Minor"),
                                                        ("DDInter4", "Ritonavir", "Major")]),
             "DDInter3": ("Warfarin", [("DDInter1", "Dexamethasone", "Moderate")]),
             "DDInter4": ("Ritonavir", [])}

    class FakeFetcher:
        def get(self, url):
            did = url.rstrip("/").rsplit("/", 1)[1]
            name, inter = pages[did]
            body = {"info": {"id": did, "Name": name},
                    "interactions": [{"id": i, "name": n, "level": [lv], "actions": []}
                                     for i, n, lv in inter]}
            return Response(url, 200, _json.dumps(body), _date(2026, 11, 20))

    def drug(key, name):
        return Drug(drug_key=key, canonical_name=name, rxcui="1", pubchem_cid=None,
                    chembl_id=None, smiles_raw=None, smiles_std=None, inchikey=None,
                    inchikey_skeleton=None, modality="unknown", identity_status="verified",
                    structure_status="unavailable", provenance=[])

    class FakeRegistry:
        def resolve(self, name):
            base = name.split(" (")[0].lower()
            return drug(f"dk_rx_{base}", base)

        def lookup(self, key):
            return None

    d = tmp_path / "dd"
    d.mkdir()
    for code in ddinter.ATC_FILES:
        (d / f"ddinter_downloads_code_{code}.csv").write_text(
            "DDInterID_A,Drug_A,DDInterID_B,Drug_B,Level\n", encoding="utf-8")
    st = S.Store(f"sqlite:///{tmp_path / 'x.sqlite'}")
    rep = I.ingest_ddinter(d, store=st, registry=FakeRegistry(), fetcher=FakeFetcher(),
                           ids=set(pages))
    rec = st.get_interaction(("dk_rx_dexamethasone", "dk_rx_warfarin"))
    assert rec.severity_text == "Moderate"                       # the plain entry's, alone
    assert st.get_interaction(("dk_rx_dexamethasone", "dk_rx_ritonavir")) is None
    assert rep.dropped_pairs["route_or_form_variant_of_plain_entry"] == 2
    assert rep.route_variant_names == 1


ABSENT = ("apixaban", "amoxicillin")   # checked against both drugs' DDInter JSON
