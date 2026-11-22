"""Gate 3 integration: L0 -> D1 -> D2 -> D3 -> D4 on one small drug list.

Each module is tested on its own elsewhere. What this test is for is the seam:
one ``drug_key``, produced by D1, used unchanged as the key of a fingerprint,
an interaction record and a property claim — and the four paths of CLAUDE.md
distinguished on real records rather than in prose.

Offline: tests/data/http_cache + tests/data/ddinter_mini.
"""

import itertools
import os
from pathlib import Path

import pytest

from ddi.data import interactions as I
from ddi.data import properties as P
from ddi.data import store as S
from ddi.data.cache import DEFAULT_LIMITS, DiskCache, Fetcher, httpx_transport
from ddi.data.chem.features import REPRESENTATION_VERSION, featurizable, featurize
from ddi.data.registry import Registry
from ddi.data.sources import ddinter
from ddi.data.sources import fda_table as F

DATA = Path(__file__).parent / "data"
MINI = DATA / "ddinter_mini"
RECORD = os.environ.get("DDI_RECORD") == "1"
IDS = {"DDInter676", "DDInter1340", "DDInter20", "DDInter1951", "DDInter1841", "DDInter743",
       "DDInter1662", "DDInter413", "DDInter83", "DDInter394", "DDInter108"}
# The drug list a user would hand the system. Every name is in the mini DDInter
# excerpt; some are on the FDA pages and some are deliberately not.
DRUG_LIST = ["warfarin", "fluconazole", "clopidogrel", "omeprazole", "amoxicillin",
             "acetylsalicylic acid"]


@pytest.fixture(scope="module")
def fetcher():
    return Fetcher(DiskCache(DATA / "http_cache"),
                   httpx_transport(timeout=180) if RECORD else None,
                   limits={**DEFAULT_LIMITS, **ddinter.HOST_RATE})


@pytest.fixture(scope="module")
def system(tmp_path_factory, fetcher):
    """One store carrying all four modules' output, built in dependency order."""
    st = S.Store(f"sqlite:///{tmp_path_factory.mktemp('int') / 'ddi.sqlite'}")
    reg = Registry(fetcher)
    drugs = {n: reg.resolve(n) for n in DRUG_LIST}                       # D1
    I.ingest_ddinter(MINI, store=st, registry=reg, fetcher=fetcher, ids=IDS)   # D2
    prep = P.ingest_properties(store=st, registry=reg, fetcher=fetcher,  # D3
                               pages={F.SOURCE_EXAMPLES: fetcher.get(F.EXAMPLES_URL).text,
                                      F.SOURCE_DD_INDEX: fetcher.get(F.DD_URL).text},
                               only=DRUG_LIST)
    reps = {n: featurize(d, store=st) for n, d in drugs.items()}         # D4
    return st, drugs, reps, prep


def test_one_drug_key_joins_every_module(system):
    """The integration claim: no module invents or rewrites an identity."""
    st, drugs, reps, _ = system
    w = drugs["warfarin"]
    assert st.get_drug(w.drug_key) is not None                   # D1 -> store
    assert reps["warfarin"].drug_key == w.drug_key               # D4 keyed by D1
    assert st.get_representation(w.inchikey, REPRESENTATION_VERSION).drug_key == w.drug_key
    assert st.get_claims(w.drug_key)                             # D3 keyed by D1
    rec = I.lookup((w.drug_key, drugs["fluconazole"].drug_key), store=st)
    assert set(rec.pair_key) == {w.drug_key, drugs["fluconazole"].drug_key}   # D2 keyed by D1
    for name, d in drugs.items():
        assert d.identity_status == "verified", name
        # D4 returns a Representation exactly when D1 says the drug has one
        assert (reps[name] is not None) == featurizable(d), name


def test_path_a_documented_pair(system):
    """Path A: the record is returned; nothing is predicted, no tier is set."""
    st, drugs, _, _ = system
    rec = I.lookup((drugs["warfarin"].drug_key, drugs["fluconazole"].drug_key), store=st)
    assert rec.status == "documented"
    assert rec.severity_text                      # verbatim from DDInter
    assert rec.sources_searched == [ddinter.SOURCE]
    assert all(p.kind == "retrieved" and p.confidence is None for p in rec.provenance)
    assert not hasattr(rec, "tier")               # only X1 assigns one (invariant 3)


def test_path_b_both_endpoints_characterised(system):
    """Path B: both drugs characterised from retrieved sources, so R2 could
    reason with no prediction at all. This is the case people forget."""
    st, drugs, _, _ = system
    pairs = []
    for a, b in itertools.combinations(sorted(drugs, key=str), 2):
        ka, kb = drugs[a].drug_key, drugs[b].drug_key
        if st.get_claims(ka) and st.get_claims(kb):
            pairs.append((a, b, I.lookup((ka, kb), store=st)))
    assert pairs, "no pair in the list has properties for both endpoints"
    # at least one of them is a pair DDInter does document, and the properties
    # are retrieved either way
    for a, b, rec in pairs:
        for n in (a, b):
            claims = st.get_claims(drugs[n].drug_key)
            assert all(c.provenance.kind == "retrieved" for c in claims)
            assert all(c.provenance.confidence is None for c in claims)   # invariant 4
    assert any(rec.status == "documented" for _, _, rec in pairs)


def test_path_c_drug_with_no_retrieved_properties(system):
    """Path C: the drug is identified and has a structure, but no source
    documents its properties. ``none`` means NO RECORD FOUND — the test that
    catches the bug most likely to produce a confidently wrong report."""
    st, drugs, reps, _ = system
    amox = drugs["amoxicillin"]
    assert st.get_claims(amox.drug_key) == []
    props = P.properties(amox.drug_key, store=st)
    assert set(props.coverage.values()) == {"none"}
    assert props.claims == []
    assert props.masked_fields == []              # absent, not hidden
    assert reps["amoxicillin"] is not None        # structure available: P1 can fire here


def test_masking_turns_a_path_b_drug_into_a_path_c_drug(system):
    """The cold-start hook: what P1 will be asked to re-predict."""
    st, drugs, _, _ = system
    key = drugs["fluconazole"].drug_key
    full = P.properties(key, store=st)
    families = sorted({c.field for c in full.claims})
    assert families
    cold = P.properties(key, store=st, masked_fields=families)
    assert cold.claims == []
    assert cold.masked_fields == families
    assert all(cold.coverage[f] == "none" for f in families)
    # and the store is untouched: masking is a read-time view, never a write
    assert len(P.properties(key, store=st).claims) == len(full.claims)


def test_absence_of_a_pair_record_is_never_absence_of_interaction(system):
    """D2 + D3 together: the only honest statuses for an unrecorded pair."""
    st, drugs, _, _ = system
    statuses = set()
    for a, b in itertools.combinations(sorted(drugs, key=str), 2):
        rec = I.lookup((drugs[a].drug_key, drugs[b].drug_key), store=st)
        statuses.add(rec.status)
        if rec.status == "not_documented":
            assert rec.sources_searched, "not_documented with no source searched"
            assert ddinter.SOURCE in rec.sources_searched
        if rec.status == "unavailable":
            assert rec.description and "means nothing" in rec.description
    assert statuses <= {"documented", "not_documented", "unavailable"}


def test_property_sources_do_not_pose_as_interaction_sources(system):
    st, _, _, _ = system
    kinds = {s["source"]: s["kind"] for s in st.source_info()}
    assert kinds[ddinter.SOURCE] == "interactions"
    assert kinds[F.SOURCE_EXAMPLES] == "properties"
    assert kinds[F.SOURCE_DD_INDEX] == "properties"


def test_the_card_renders_from_this_store(system):
    """`make card` must work on any store, not just the full one."""
    from ddi.data.card import build_card, render_markdown
    st, _, _, _ = system
    card = build_card(st)
    md = render_markdown(card)
    pr = card["properties"]
    assert pr["claims"] > 0 and pr["drugs_with_any_claim"] > 0
    assert pr["reach"]["documented_pairs"] > 0
    assert "complete" not in {v for d in pr["coverage_by_family"].values() for v in d}
    assert "Path B" in md and "no record found" in md
