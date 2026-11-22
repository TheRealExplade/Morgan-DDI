"""Gate 0: the persistence layer."""

from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import insert, text
from sqlalchemy.exc import IntegrityError

from ddi.contracts.records import (
    DocumentedInteraction,
    Drug,
    DrugProperties,
    PropertyClaim,
    Provenance,
    Representation,
)
from ddi.data import store as S

FIXTURES = Path(__file__).parent / "fixtures"
DRUGS = [Drug.model_validate_json(p.read_text(encoding="utf-8"))
         for p in sorted(FIXTURES.glob("drug.*.json"))]
BY_SHAPE = {p.name: Drug.model_validate_json(p.read_text(encoding="utf-8"))
            for p in FIXTURES.glob("drug.*.json")}
A = BY_SHAPE["drug.stereo-racemate.json"].drug_key      # omeprazole
B = BY_SHAPE["drug.stereo-enantiomer.json"].drug_key    # esomeprazole
UNRES = BY_SHAPE["drug.unresolved.json"].drug_key
RET = Provenance(kind="retrieved", source="DDInter2", as_of=date(2026, 11, 20))
PRED = Provenance(kind="predicted", source="model:p1-v1", confidence=0.71,
                  model_version="p1-v1")


@pytest.fixture
def store(tmp_path):
    return S.Store(f"sqlite:///{tmp_path / 'ddi.sqlite'}")


def _records():
    rep = Representation(drug_key=A, ecfp4_bits=[1, 0, 0, 1] * 256,
                         ecfp4_counts=[3, 0, 0, 1] * 256, fcfp4_bits=[0, 1] * 512, descriptors={"mw": 345.42, "tpsa": 77.1},
                         standardizer_version="std-v1/rdkit-x")
    props = DrugProperties(
        drug_key=A,
        claims=[PropertyClaim(field="cyp_substrate", value="CYP2C19", strength="strong",
                              provenance=RET),
                PropertyClaim(field="cyp_inhibitor", value="CYP3A4", strength="weak",
                              provenance=PRED)],
        coverage={"cyp": "partial", "cyp_substrate": "partial", "pd_flag": "none"})
    documented = DocumentedInteraction(
        pair_key=(B, A), status="documented", description="d", mechanism_text=None,
        severity_text="Moderate", management_text="Monitor.", sources_searched=["DDInter2"],
        provenance=[RET])
    stop = DocumentedInteraction(
        pair_key=(UNRES, A), status="identity_unresolved", description=None,
        mechanism_text=None, severity_text=None, management_text=None,
        sources_searched=[], provenance=[])
    return rep, props, [documented, stop]


def _write_all(st):
    rep, props, inters = _records()
    for d in DRUGS:
        st.put_drug(d)
    st.put_synonym("prilosec", A)
    st.put_representation(rep, inchikey=BY_SHAPE["drug.stereo-racemate.json"].inchikey)
    st.put_properties(props)
    for r in inters:
        st.put_interaction(r)
    st.register_source("DDInter2", version="2.0", as_of=date(2026, 11, 20),
                       url="https://ddinter2.scbdd.com", license="CC BY-NC-SA 4.0")
    st.add_source_drugs("DDInter2", [A, B])


# ---------------------------------------------------------------- 1. round trip

def test_every_drug_shape_round_trips(store):
    _write_all(store)
    for d in DRUGS:
        assert store.get_drug(d.drug_key) == d, d.drug_key
    assert store.drug_for_name("prilosec").drug_key == A


def test_representation_round_trips(store):
    _write_all(store)
    rep, _, _ = _records()
    assert store.get_representation(BY_SHAPE["drug.stereo-racemate.json"].inchikey,
                                    rep.standardizer_version) == rep


def test_properties_round_trip(store):
    _write_all(store)
    _, props, _ = _records()
    assert store.get_claims(A) == props.claims
    assert store.get_coverage(A) == props.coverage


def test_interactions_round_trip(store):
    _write_all(store)
    _, _, inters = _records()
    for r in inters:
        assert store.get_interaction(r.pair_key) == r
        assert store.get_interaction(tuple(reversed(r.pair_key))) == r


# --------------------------------------------------------------- 2. idempotent

def test_rewriting_everything_is_idempotent(store):
    _write_all(store)
    first = store.counts()
    _write_all(store)
    assert store.counts() == first
    assert first["drugs"] == len(DRUGS) and first["documented_interactions"] == 2


# ------------------------------------------- 3. the database itself refuses


def _raw_pair(store, a, b, status="documented"):
    with store.tx() as c:
        c.execute(insert(S.documented_interactions).values(
            drug_key_a=a, drug_key_b=b, status=status))


def test_reversed_pair_rejected_by_database(store):
    _write_all(store)
    lo, hi = sorted((A, B))
    with pytest.raises(IntegrityError, match="ordered_pair"):
        _raw_pair(store, hi, lo)


def test_unresolved_key_in_analysed_pair_rejected_by_database(store):
    _write_all(store)
    lo, hi = sorted((A, UNRES))
    with pytest.raises(IntegrityError, match="no_unresolved_in_analysed_pair"):
        with store.tx() as c:
            c.execute(text("DELETE FROM documented_interactions"))
            c.execute(insert(S.documented_interactions).values(
                drug_key_a=lo, drug_key_b=hi, status="documented"))


@pytest.mark.parametrize("kind,conf", [("predicted", None), ("retrieved", 0.9),
                                       ("inferred", 0.5)])
def test_confidence_iff_predicted_enforced_by_database(store, kind, conf):
    _write_all(store)
    with pytest.raises(IntegrityError, match="conf_only_when_predicted"):
        with store.tx() as c:
            c.execute(insert(S.property_claims).values(
                drug_key=A, field="cyp_inhibitor", value="CYP2D6", strength="unknown",
                prov_kind=kind, prov_source="x", prov_conf=conf))


def test_unresolved_drug_never_verified_in_database(store):
    with pytest.raises(IntegrityError, match="unresolved_never_verified"):
        with store.tx() as c:
            c.execute(insert(S.drugs).values(
                drug_key="dk_unresolved_x", canonical_name="x", modality="unknown",
                identity_status="verified", structure_status="unavailable",
                ingredients="[]", candidates="[]"))


def test_foreign_keys_enforced(store):
    with pytest.raises(IntegrityError):
        _raw_pair(store, "dk_A", "dk_B")   # neither drug exists
