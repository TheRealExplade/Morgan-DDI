"""Gate 3: D3 properties, offline against the committed FDA pages.

The two pages live in tests/data/http_cache (public domain), so every test
here runs with no network: ``Fetcher(..., None)`` raises on a cache miss.
"""

import os
import re
from datetime import date
from pathlib import Path

import pytest

from ddi.contracts.records import Drug, DrugProperties, PropertyClaim, Provenance
from ddi.data import interactions as I
from ddi.data import properties as P
from ddi.data import store as S
from ddi.data.cache import DEFAULT_LIMITS, DiskCache, Fetcher, httpx_transport
from ddi.data.registry import Registry, normalise
from ddi.data.sources import fda_table as F

DATA = Path(__file__).parent / "data"
RECORD = os.environ.get("DDI_RECORD") == "1"


@pytest.fixture(scope="module")
def fetcher():
    return Fetcher(DiskCache(DATA / "http_cache"),
                   httpx_transport(timeout=180) if RECORD else None, limits=DEFAULT_LIMITS)


@pytest.fixture(scope="module")
def pages(fetcher):
    return {F.SOURCE_EXAMPLES: fetcher.get(F.EXAMPLES_URL).text,
            F.SOURCE_DD_INDEX: fetcher.get(F.DD_URL).text}


@pytest.fixture(scope="module")
def rules():
    return P.load_rules()


# --------------------------------------------------------- 1. the parsers

def test_examples_parses_every_graded_column(pages):
    rows = F.parse_examples(pages[F.SOURCE_EXAMPLES])
    assert len(rows) > 350
    # every column of the page is represented, so a column silently dropped fails
    assert {r.field for r in rows} == {"cyp_substrate", "cyp_inhibitor", "cyp_inducer",
                                       "transporter_substrate", "transporter_inhibitor"}
    assert {r.strength for r in rows if r.field.startswith("cyp_")} == {"strong", "moderate",
                                                                       "weak"}
    assert {r.strength for r in rows if r.field.startswith("transporter_")} == {"unknown"}


def test_examples_known_statements(pages):
    rows = {(r.name, r.field, r.value): r for r in F.parse_examples(pages[F.SOURCE_EXAMPLES])}
    assert rows[("itraconazole", "cyp_inhibitor", "CYP3A")].strength == "strong"
    assert rows[("erythromycin", "cyp_inhibitor", "CYP3A")].strength == "moderate"
    assert rows[("warfarin", "cyp_substrate", "CYP2C9")].strength == "moderate"
    # "1A2; 2C19  strong  inhibitor" is ONE cell naming TWO enzymes
    assert rows[("fluvoxamine", "cyp_inhibitor", "CYP1A2")].strength == "strong"
    assert rows[("fluvoxamine", "cyp_inhibitor", "CYP2C19")].strength == "strong"
    assert rows[("fluvoxamine", "cyp_inhibitor", "CYP2D6")].strength == "weak"
    assert rows[("rifampin", "transporter_inhibitor", "OATP1B1")].strength == "unknown"


def test_footnote_markers_leave_the_name(pages):
    rows = F.parse_examples(pages[F.SOURCE_EXAMPLES])
    by_name = {r.name for r in rows}
    assert "adefovir" in by_name and "adefovir1" not in by_name
    assert "ritonavir" in by_name
    adefovir = next(r for r in rows if r.name == "adefovir")
    assert adefovir.footnotes == ("1",)       # kept, so the prodrug note is not lost


def test_dd_index_uses_only_the_clinical_index_tables(pages):
    rows = F.parse_dd_index(pages[F.SOURCE_DD_INDEX])
    assert {r.table for r in rows} == {"T2-1", "T2-2", "T2-3"}
    # in vitro tools from tables 1-x / 3-x must NOT appear: different evidence class
    names = {r.name.lower() for r in rows}
    assert not names & {"furafylline", "ko143", "elacridar (gf120918)", "thiotepa"}


def test_t21_footnote_c_means_moderately_sensitive(pages):
    rows = {(r.name, r.value): r for r in F.parse_dd_index(pages[F.SOURCE_DD_INDEX])
            if r.table == "T2-1"}
    assert rows[("omeprazole", "CYP2C19")].strength == "strong"      # unannotated: sensitive
    assert rows[("tolbutamide", "CYP2C9")].strength == "moderate"    # footnote (c)
    assert rows[("lansoprazole", "CYP2C19")].strength == "moderate"


def test_content_as_of_is_the_pages_own_date(pages):
    assert F.content_as_of(pages[F.SOURCE_EXAMPLES]) == date(2026, 5, 29)
    assert F.content_as_of(pages[F.SOURCE_DD_INDEX]) == date(2023, 6, 5)


@pytest.mark.parametrize("cell,fld,strength", [
    ("3A  strong  inhibitor", "cyp_inhibitor", "moderate"),    # grade disagrees with column
    ("2D6 sensitive substrate", "cyp_inhibitor", "strong"),    # kind word missing
    ("CYP4F2 strong inhibitor", "cyp_inhibitor", "strong"),    # token outside the vocabulary
    ("3A strong inhibitor of something", "cyp_inhibitor", "strong"),   # unexplained words
])
def test_unparseable_cell_raises_rather_than_dropping_a_label(cell, fld, strength):
    with pytest.raises(ValueError):
        F.parse_cell(cell, fld, strength)


def test_page_redesign_fails_loudly(pages):
    broken = pages[F.SOURCE_EXAMPLES].replace(">CYP Strg INH<", ">CYP Strong Inhibitor<", 1)
    with pytest.raises(ValueError, match="unexpected header"):
        F.parse_examples(broken)
    # the wrong page, and a page whose footnote no longer carries the grade
    with pytest.raises(ValueError):
        F.parse_dd_index(pages[F.SOURCE_EXAMPLES])
    with pytest.raises(ValueError, match="no table captioned"):
        F.parse_dd_index(pages[F.SOURCE_DD_INDEX].replace("Table 2-1", "Table 9-9", 1))


# ------------------------------------------------------------- 2. the rules

def test_rules_vocabulary_and_aliases(rules):
    assert rules.version == "property_rules.v1"
    assert rules.canonical("cyp_inhibitor", "CYP3A4") == "CYP3A"   # isoform folds onto family
    assert rules.canonical("transporter_substrate", "P-gp") == "P-gp"
    with pytest.raises(ValueError):
        rules.canonical("cyp_inhibitor", "CYP4F2")
    with pytest.raises(ValueError):
        rules.canonical("pd_flag", "vasodilator")


def test_rules_reject_unknown_keys_and_complete_coverage(tmp_path, rules):
    p = tmp_path / "r.yaml"
    p.write_text(P.RULES_PATH.read_text(encoding="utf-8") + "\nsomething_new: 1\n",
                 encoding="utf-8")
    with pytest.raises(ValueError, match="unknown keys"):
        P.load_rules(p)
    p.write_text(P.RULES_PATH.read_text(encoding="utf-8")
                 .replace("complete_requires_exhaustive_source: true",
                          "complete_requires_exhaustive_source: false"), encoding="utf-8")
    with pytest.raises(ValueError, match="invariant 2"):
        P.load_rules(p)


def test_excluded_substances_are_named_in_the_rules(rules):
    assert rules.is_excluded("Grapefruit Juice") == "out_of_scope"
    assert rules.is_excluded("oral contraceptives") == "drug_class"
    assert rules.is_excluded("midazolam") is None


# ------------------------------------------------- 3. curated input + Stockley

def test_stockley_tag_needs_a_real_reference():
    assert P.stockley_source("T1.3") == "Stockley2010:T1.3"
    for bad in ("", ":", "  "):
        with pytest.raises(ValueError):
            P.stockley_source(bad)


def test_pd_flags_scaffold_is_empty_and_never_overwritten(tmp_path):
    p = tmp_path / "pd_flags.csv"
    P.scaffold_pd_flags(p)
    assert P.load_pd_flags(p) == []            # rows are a human's job, not code's
    assert tuple(p.read_text(encoding="utf-8").strip().splitlines()[-1].split(",")) \
        == P.PD_FLAGS_COLUMNS
    p.write_text(p.read_text(encoding="utf-8")
                 + "warfarin,anticoagulant,strong,Stockley2010:T1.3,lead-checked\n",
                 encoding="utf-8")
    P.scaffold_pd_flags(p)                     # must not clobber curated rows
    rows = P.load_pd_flags(p)
    assert len(rows) == 1 and rows[0].drug_name == "warfarin"
    claim = rows[0].claim()
    assert claim.field == "pd_flag" and claim.provenance.source == "Stockley2010:T1.3"
    assert claim.provenance.kind == "retrieved" and claim.provenance.confidence is None


def test_missing_curated_file_is_not_an_error(tmp_path):
    assert P.load_pd_flags(tmp_path / "nope.csv") == []


@pytest.mark.parametrize("row,match", [
    ("warfarin,anticoagulant,strong,Stockley2010,x", "not checkable"),  # tag with no reference
    ("warfarin,anticoagulant,strong,Stockley 9th ed p.1142,x", "not checkable"),
    ("warfarin,vasodilator,strong,PMID:123,x", "not in vocabulary"),
    ("warfarin,anticoagulant,severe,PMID:123,x", "not on the scale"),
    (",anticoagulant,strong,PMID:123,x", "drug_name is empty"),
])
def test_unusable_curated_row_raises(tmp_path, row, match):
    p = tmp_path / "pd_flags.csv"
    P.scaffold_pd_flags(p)
    p.write_text(p.read_text(encoding="utf-8") + row + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match=match):
        P.load_pd_flags(p)


# ----------------------------------------------------- 4. coverage + masking

def _claim(fld, value, src="FDA:examples"):
    return PropertyClaim(field=fld, value=value, strength="strong",
                         provenance=Provenance(kind="retrieved", source=src))


def test_coverage_is_never_complete(rules):
    cov = P.coverage_of([_claim("cyp_inhibitor", "CYP3A")], rules)
    assert cov["cyp_inhibitor"] == "partial"
    assert cov["cyp_substrate"] == "none"          # no record found, NOT "is not a substrate"
    assert "complete" not in set(cov.values())
    assert set(cov) == set(P.FIELD_FAMILIES)


def test_mask_hides_a_family_and_says_so(rules):
    props = DrugProperties(drug_key="dk_x", claims=[_claim("cyp_inhibitor", "CYP3A"),
                                                    _claim("cyp_substrate", "CYP2D6")],
                           coverage=P.coverage_of([_claim("cyp_inhibitor", "CYP3A"),
                                                   _claim("cyp_substrate", "CYP2D6")], rules))
    m = P.mask(props, ["cyp_inhibitor"])
    assert [c.field for c in m.claims] == ["cyp_substrate"]
    assert m.coverage["cyp_inhibitor"] == "none"
    assert m.masked_fields == ["cyp_inhibitor"]        # the reader can tell hidden from absent
    assert props.masked_fields == []                  # original untouched
    assert P.mask(m, ["cyp_substrate"]).masked_fields == ["cyp_inhibitor", "cyp_substrate"]
    with pytest.raises(ValueError):
        P.mask(props, ["cyp_inhibitor", "not_a_family"])


# --------------------------------------------------------------- 5. ingest

class FakeRegistry:
    """Names -> drug_keys with no network. "unknownium" never resolves.

    An "R-"/"S-" prefix is dropped, as RxNorm does: both single enantiomers of
    venlafaxine map to the racemate's ingredient, which is what produces the
    one same-source strength collapse on this page."""

    def __init__(self):
        self.seen = []

    def resolve(self, name):
        self.seen.append(name)
        slug = re.sub(r"^[rs]-", "", normalise(name).replace(" ", "-"))
        unresolved = slug.startswith("unknownium")
        return Drug(drug_key=(f"dk_unresolved_{slug}" if unresolved else f"dk_rx_{slug}"),
                    canonical_name=name, rxcui=None if unresolved else "1", pubchem_cid=None,
                    chembl_id=None, smiles_raw=None, smiles_std=None, inchikey=None,
                    inchikey_skeleton=None, modality="unknown",
                    identity_status="unresolved" if unresolved else "verified",
                    structure_status="unavailable", provenance=[])

    def lookup(self, key):
        return None


@pytest.fixture(scope="module")
def ingested(tmp_path_factory, pages, rules):
    st = S.Store(f"sqlite:///{tmp_path_factory.mktemp('d3') / 'ddi.sqlite'}")
    reg = FakeRegistry()
    rep = P.ingest_properties(store=st, registry=reg, rules=rules, pages=pages)
    return st, rep, reg


def test_every_claim_is_retrieved_and_dated(ingested):
    st, rep, _ = ingested
    assert rep.claims_stored > 300 and rep.drugs_with_claims > 200
    claims = st.get_claims("dk_rx_itraconazole")
    assert claims and all(c.provenance.kind == "retrieved" for c in claims)
    assert all(c.provenance.confidence is None for c in claims)      # invariant 4
    assert all(c.provenance.as_of is not None for c in claims)
    assert {c.provenance.source for c in claims} <= {"FDA:examples", "FDA:dd_index:T2-1",
                                                     "FDA:dd_index:T2-2", "FDA:dd_index:T2-3"}


def test_the_two_pages_stay_separate_sources(ingested):
    """The gold page must never be indistinguishable from the training page."""
    _, rep, _ = ingested
    v = rep.validation
    assert v["gold_statements"] > 25
    assert v["in_both_pages"] + len(v["gold_only"]) == v["gold_statements"]
    assert v["grade_agrees"] == v["in_both_pages"] and v["grade_differs"] == []


def test_non_drugs_are_skipped_not_resolved(ingested):
    _, rep, reg = ingested
    assert rep.skipped_names["out_of_scope"] >= 4      # food / herb / tobacco
    assert rep.skipped_names["drug_class"] >= 1        # "oral contraceptives"
    assert rep.skipped_names["combination_regimen"] >= 8
    tried = {normalise(n) for n in reg.seen}
    assert "grapefruit juice" not in tried
    assert "atazanavir and ritonavir" not in tried     # a regimen is not one drug


def test_unresolved_drug_gets_no_claims(tmp_path, rules, pages):
    st = S.Store(f"sqlite:///{tmp_path / 'u.sqlite'}")
    broken = pages[F.SOURCE_EXAMPLES].replace(">itraconazole<", ">unknownium<", 1)
    rep = P.ingest_properties(store=st, registry=FakeRegistry(), rules=rules,
                              pages={**pages, F.SOURCE_EXAMPLES: broken})
    assert rep.resolution["unresolved"] == 1
    assert st.get_claims("dk_unresolved_unknownium") == []
    assert [u["name"] for u in rep.unresolved_names] == ["unknownium"]


def test_strength_conflict_keeps_the_stronger_and_reports_it(ingested):
    _, rep, _ = ingested
    # R-venlafaxine (sensitive) and S-venlafaxine (moderately sensitive) are one
    # drug_key, so one claim survives -- and the collapse is never silent.
    conflicts = {(c["field"], c["value"]): c for c in rep.strength_conflicts}
    assert ("cyp_substrate", "CYP2D6") in conflicts
    c = conflicts[("cyp_substrate", "CYP2D6")]
    assert c["kept"] == "strong" and sorted(c["grades"]) == ["moderate", "strong"]
    assert len(c["cells"]) == 2


def test_ingest_is_idempotent(tmp_path, rules, pages):
    st = S.Store(f"sqlite:///{tmp_path / 'i.sqlite'}")
    first = P.ingest_properties(store=st, registry=FakeRegistry(), rules=rules, pages=pages)
    before = st.counts()
    second = P.ingest_properties(store=st, registry=FakeRegistry(), rules=rules, pages=pages)
    assert st.counts() == before
    assert second.claims_stored == first.claims_stored
    assert second.cyp_labels == first.cyp_labels


def test_label_support_is_counted_in_drugs(ingested, request):
    _, rep, _ = ingested
    request.config._ddi_d3_labels = "; ".join(
        f"{enz} sub/inh/ind "
        + "/".join(str(d["total_drugs"].get(f, 0))
                   for f in ("cyp_substrate", "cyp_inhibitor", "cyp_inducer"))
        for enz, d in rep.cyp_labels.items()) + (
        f" | {rep.drugs_with_claims} drugs, {rep.claims_stored} claims from FDA alone"
        f" | curated pd_flags: {rep.curated['status']}")
    cyp3a = rep.cyp_labels["CYP3A"]
    assert cyp3a["total_drugs"]["cyp_substrate"] > 40
    # a drug named twice for one enzyme is ONE labelled example
    assert sum(cyp3a["by_field"]["cyp_substrate"].values()) == \
        cyp3a["total_drugs"]["cyp_substrate"]
    assert "cyp_inducer" not in rep.cyp_labels["CYP2D6"]["by_field"]   # genuinely zero
    assert set(rep.transporter_labels) <= set(P.load_rules().transporters)


def test_properties_lookup_of_an_undocumented_drug_is_all_none(ingested):
    st, _, _ = ingested
    props = P.properties("dk_rx_nothing_known", store=st)
    assert props.claims == []
    assert set(props.coverage.values()) == {"none"}       # NO RECORD FOUND
    assert props.masked_fields == []
    masked = P.properties("dk_rx_itraconazole", store=st, masked_fields=["cyp_inhibitor"])
    assert masked.masked_fields == ["cyp_inhibitor"]
    assert all(c.field != "cyp_inhibitor" for c in masked.claims)


# ------------------------------------------- 6. D3 must not corrupt D2 (regression)

def test_a_property_source_never_makes_a_pair_not_documented(tmp_path, rules, pages):
    """FDA knows both drugs and nothing about any pair. If D3's source counted
    as searched, every uncharted FDA pair would read 'not_documented'."""
    st = S.Store(f"sqlite:///{tmp_path / 'd2.sqlite'}")
    P.ingest_properties(store=st, registry=FakeRegistry(), rules=rules, pages=pages)
    rec = I.lookup(("dk_rx_itraconazole", "dk_rx_midazolam"), store=st)
    assert rec.status == "unavailable"
    assert rec.sources_searched == []
    assert all(s["kind"] == "properties" for s in st.source_info())
    assert st.source_info(kind="interactions") == []


# ------------------------------- 7. the strength scale is within-field only

def test_strength_never_ranks_across_field_families():
    """`min(strong inhibitor, strong substrate)` is a category error: the
    words are shared, the quantities are not."""
    inh = [_claim("cyp_inhibitor", "CYP3A"),
           PropertyClaim(field="cyp_inhibitor", value="CYP2D6", strength="weak",
                         provenance=Provenance(kind="retrieved", source="FDA:examples"))]
    assert P.weakest_strength(inh) == "weak"
    assert P.weakest_strength([]) == "unknown"
    with pytest.raises(P.CrossFieldStrengthError):
        P.weakest_strength(inh + [_claim("cyp_substrate", "CYP3A")])


def test_rules_refuse_a_cross_field_strength_policy(tmp_path):
    p = tmp_path / "r.yaml"
    p.write_text(P.RULES_PATH.read_text(encoding="utf-8")
                 .replace("comparable_across_fields: false",
                          "comparable_across_fields: true"), encoding="utf-8")
    with pytest.raises(ValueError, match="different quantities per field"):
        P.load_rules(p)


def test_grade_conflict_travels_on_the_claim(ingested):
    """Not only in the ingest log: X2 renders this wherever a rule fires."""
    st, rep, _ = ingested
    key = next(c["drug_key"] for c in rep.strength_conflicts)
    claims = [c for c in st.get_claims(key) if c.grade_conflict]
    assert claims, "the conflict was reported but not stored on the claim"
    note = claims[0].grade_conflict
    assert "grades this two ways" in note and "the stronger" in note
    assert note.count('"') == 4                       # both verbatim cells, quoted
    # and a claim with no conflict carries none
    assert all(c.grade_conflict is None for c in st.get_claims("dk_rx_itraconazole"))
