"""X2 — rendering. The tests here are about what cannot be rendered."""

import json
import re
from datetime import date
from pathlib import Path

import pytest

from ddi import phrases
from ddi.contracts.records import (
    Claim,
    DocumentedInteraction,
    Drug,
    PairPrediction,
    Premise,
    PropertyClaim,
    Provenance,
    ReconciledPair,
    RuleFinding,
)
from ddi.report import reconcile as R
from ddi.report import render as X2

FIXTURES = Path(__file__).parent / "fixtures"
A, B = "dk_AAAAAAAAAAAAAA-UHFFFAOYSA-N", "dk_BBBBBBBBBBBBBB-UHFFFAOYSA-N"
PAIR = tuple(sorted((A, B)))
NAMES = {A: "alfa", B: "bravo"}
RET = Provenance(kind="retrieved", source="FDA:examples", as_of=date(2026, 5, 29))


def drug_fixture(name: str) -> Drug:
    return Drug.model_validate_json((FIXTURES / name).read_text(encoding="utf-8"))


def pclaim(conflict=None):
    return PropertyClaim(field="cyp_inhibitor", value="CYP3A", strength="strong",
                         provenance=RET, grade_conflict=conflict)


def finding(conflict=None, kind="retrieved"):
    return RuleFinding(
        rule_id="R-001", mechanism="cyp_inhibition", perpetrator=A, victim=B,
        direction="exposure of bravo expected to rise",
        premises=[Premise(statement="alfa: cyp_inhibitor = CYP3A (strong)",
                          claim=pclaim(conflict))],
        citation="Stockley2010:T1.3", exceptions=[], weakest_premise_kind=kind,
        min_premise_confidence=None)


def rule_result(conflict=None):
    f = finding(conflict)
    out = R.reconcile(PAIR, findings=[f], evidence_classes={"R-001": "mechanism"},
                      names=NAMES)
    X2.attach_premise_claims(out, [[p.claim for p in f.premises]])
    return out


# ------------------------------------------- 1. provenance is not optional

def test_a_claim_with_no_provenance_renders_as_withheld():
    """A missing sentence, never an unsourced one (X2's hard rule)."""
    bare = Claim(text="alfa raises bravo exposure.", mechanism="cyp_inhibition", tier=2,
                 confidence_band="moderate", provenance=[])
    assert X2.sourced(bare) == X2.MISSING_SOURCE
    assert "alfa raises" not in X2.sourced(bare)
    result = ReconciledPair(pair_key=PAIR, claims=[bare], disagreements=[], notes=[],
                            overall_status="predicted", abstained=False)
    out = X2.render(result, names=NAMES)
    assert X2.MISSING_SOURCE in out
    assert "alfa raises bravo exposure" not in out


def test_every_claim_line_carries_a_source():
    out = X2.render(rule_result(), names=NAMES)
    claim_lines = [ln for ln in out.splitlines() if "cyp_inhibitor = CYP3A" in ln]
    assert claim_lines
    for ln in claim_lines:
        assert re.search(r"\[[^\]]*FDA:examples[^\]]*\]", ln), ln
        assert "rule:R-001" in ln


def test_there_is_no_filter_that_emits_claim_text_alone():
    """If a second path to prose existed, the provenance rule would be a
    convention again."""
    env = X2.environment()
    assert set(env.filters) >= {"sourced", "grade_conflicts"}
    for name, tpl in X2.TEMPLATES.items():
        # every interpolation of a claim goes through `sourced`
        assert "c.text" not in tpl, name
        assert "| sourced" in tpl, name


def test_predicted_provenance_shows_its_confidence():
    pred = Claim(text="Model reports a positive signal.", mechanism=None, tier=4,
                 confidence_band="low",
                 provenance=[Provenance(kind="predicted", source="model:p2-v1",
                                        confidence=0.83, model_version="p2-v1")])
    assert "confidence 0.83" in X2.sourced(pred)


# ----------------------------------------------- 2. the phrase guard

def test_render_refuses_a_forbidden_phrasing():
    bad = Claim(text="This combination is safe.", mechanism=None, tier=1,
                confidence_band="high", provenance=[RET])
    result = ReconciledPair(pair_key=PAIR, claims=[bad], disagreements=[], notes=[],
                            overall_status="documented", abstained=False)
    with pytest.raises(AssertionError, match="forbidden phrasing"):
        X2.render(result, names=NAMES)


def test_empty_pair_uses_only_permitted_phrasings():
    rec = DocumentedInteraction(pair_key=PAIR, status="not_documented", description=None,
                                mechanism_text=None, severity_text=None,
                                management_text=None, sources_searched=["DDInter2"],
                                provenance=[])
    out = X2.render(R.reconcile(PAIR, documented=rec, evidence_classes={}), names=NAMES)
    assert phrases.forbidden_hits(out) == []
    assert "No interaction record found in the sources searched (DDInter2)." in out
    assert phrases.NO_MECHANISM in out
    assert "inconclusive" in out


def test_every_note_is_a_permitted_phrasing():
    """Notes are the only place a negative is stated, and they come from
    ddi.phrases rather than from prose written at the renderer."""
    permitted = (phrases.NO_MECHANISM, phrases.BELOW_THRESHOLD, phrases.OUTSIDE_DOMAIN)
    for pred in (PairPrediction(pair_key=PAIR, label="abstained",
                                calibrated_probability=None,
                                in_applicability_domain=False, max_train_tanimoto=0.1,
                                model_version="p2-v1"),
                 PairPrediction(pair_key=PAIR, label="no_positive_signal",
                                calibrated_probability=0.2,
                                in_applicability_domain=True, max_train_tanimoto=0.6,
                                model_version="p2-v1")):
        out = R.reconcile(PAIR, prediction=pred, evidence_classes={})
        for note in out.notes:
            assert note.startswith(("No interaction record", *permitted)), note
        assert phrases.forbidden_hits(X2.render(out, names=NAMES)) == []


# ------------------------------------------ 3. audience variants, same claims

@pytest.mark.parametrize("audience", X2.AUDIENCES)
def test_audience_variants_render_identical_claims(audience):
    result = rule_result()
    out = X2.render(result, names=NAMES, audience=audience)
    for c in result.claims:
        assert c.text.split(" [")[0] in out          # same science, both audiences
        assert f"tier {c.tier}" in out
    assert phrases.forbidden_hits(out) == []


def test_the_two_audiences_differ_only_in_presentation():
    result = rule_result()
    clinical = X2.render(result, names=NAMES, audience="clinical")
    research = X2.render(result, names=NAMES, audience="research")
    assert clinical != research
    assert "pair_key:" in research and "pair_key:" not in clinical
    assert "mechanism: cyp_inhibition" in research
    core = result.claims[0].text.split(" [")[0]
    assert core in clinical and core in research     # identical claim, both ways


def test_unknown_audience_is_refused():
    with pytest.raises(ValueError, match="unknown audience"):
        X2.render(rule_result(), names=NAMES, audience="marketing")


# --------------------------------------------------- 4. grade conflicts

def test_grade_conflict_is_surfaced_in_the_rendered_text():
    note = ('FDA:examples grades this two ways: "2D6 sensitive substrate"; '
            '"2D6 moderate sensitive substrate" — the stronger (strong) is used')
    out = X2.render(rule_result(conflict=note), names=NAMES)
    assert "grade conflict:" in out
    assert "2D6 moderate sensitive substrate" in out
    # and a claim with no conflict says nothing about one
    assert "grade conflict:" not in X2.render(rule_result(), names=NAMES)


# ------------------------------------------------------- 5. identity

def test_unresolved_is_a_prompt_not_a_not_found():
    lines = X2.identity_lines("metho", drug_fixture("drug.unresolved.json"))
    text = "\n".join(lines)
    assert "Please give the full drug name" in text
    assert phrases.forbidden_hits(text) == []        # "not found" is forbidden
    assert "statement about the name" in text


def test_ambiguous_renders_names_we_could_not_separate():
    d = drug_fixture("drug.ambiguous.json")
    refs = {}
    for path in FIXTURES.glob("drug.ref.*.json"):
        rec = json.loads(path.read_text(encoding="utf-8"))
        refs[rec["drug_key"]] = rec["canonical_name"]
    lines = X2.identity_lines("levo", d, name_of=lambda k: refs.get(k, k))
    assert any(refs.get(k) for k in d.candidates), "fixtures should name the rivals"
    text = "\n".join(lines)
    assert "Names we could not separate" in text
    assert "Nothing is analysed for this input" in text
    assert "drugs you might mean" not in text
    assert phrases.forbidden_hits(text) == []


def test_historical_formulation_provenance_is_shown():
    d = drug_fixture("drug.mixture-historical.json")
    assert any(p.source.startswith("RxNav:historystatus") for p in d.provenance)
    text = "\n".join(X2.identity_lines("vicodin", d))
    assert "historical formulation" in text


def test_verified_identity_is_plain():
    text = "\n".join(X2.identity_lines("atorvastatin", drug_fixture("drug.verified.json")))
    assert text.startswith('"atorvastatin" → atorvastatin')
    assert "historical" not in text


# ------------------------------------------------- 6. no combined score

def test_render_many_keeps_pairs_separate():
    a = rule_result()
    b = R.reconcile(PAIR, documented=DocumentedInteraction(
        pair_key=PAIR, status="not_documented", description=None, mechanism_text=None,
        severity_text=None, management_text=None, sources_searched=["DDInter2"],
        provenance=[]), evidence_classes={})
    out = X2.render_many([a, b], names=NAMES)
    assert out.count("Research prototype") == 2      # each pair stands alone
    assert "overall risk" not in out.lower() and "combined" not in out.lower()
    assert phrases.forbidden_hits(out) == []


# ---------------------------------------- 7. sub-threshold rule, rendered

def test_sub_threshold_rule_renders_its_note_not_a_claim():
    low = Provenance(kind="predicted", source="model:p1-v1", confidence=0.41,
                     model_version="p1-v1")
    f = RuleFinding(
        rule_id="R-001", mechanism="cyp_inhibition", perpetrator=A, victim=B,
        direction="exposure of bravo expected to rise",
        premises=[Premise(statement="alfa: cyp_inhibitor = CYP3A (strong)",
                          claim=PropertyClaim(field="cyp_inhibitor", value="CYP3A",
                                              strength="strong", provenance=low))],
        citation="Stockley2010:T1.3", exceptions=["not with x"],
        weakest_premise_kind="predicted", min_premise_confidence=0.41)
    rec = DocumentedInteraction(pair_key=PAIR, status="not_documented", description=None,
                                mechanism_text=None, severity_text=None,
                                management_text=None, sources_searched=["DDInter2"],
                                provenance=[])
    out = R.reconcile(PAIR, documented=rec, findings=[f],
                      evidence_classes={"R-001": "mechanism"}, names=NAMES)
    for audience in X2.AUDIENCES:
        text = X2.render(out, names=NAMES, audience=audience)
        assert "[tier" not in text                       # no claim rendered
        assert "A mechanism was identified (R-001, cyp_inhibition: alfa → bravo)" in text
        assert "confidence 0.41" in text
        assert phrases.BELOW_THRESHOLD in text
        assert phrases.forbidden_hits(text) == []


def test_grade_conflict_attaches_to_the_right_claim_after_sorting():
    """The conflict sits on the tier-3 finding passed first; after X1 orders
    claims by tier it must still render under that claim, not the tier-2 one."""
    note = 'FDA:examples grades this two ways: "a"; "b" — the stronger (strong) is used'
    pred = Provenance(kind="predicted", source="model:p1-v1", confidence=0.8,
                      model_version="p1-v1")
    weak = RuleFinding(
        rule_id="R-002", mechanism="transporter_inhibition", perpetrator=A, victim=B,
        direction=None,
        premises=[Premise(statement="alfa: transporter_inhibitor = P-gp",
                          claim=PropertyClaim(field="transporter_inhibitor", value="P-gp",
                                              provenance=pred, grade_conflict=note))],
        citation="Stockley2010:T1.4", exceptions=[], weakest_premise_kind="predicted",
        min_premise_confidence=0.8)
    out = R.reconcile(PAIR, findings=[weak, finding()],
                      evidence_classes={"R-001": "mechanism", "R-002": "mechanism"},
                      names=NAMES)
    text = X2.render(out, names=NAMES)
    tier2, tier3 = text.index("[tier 2"), text.index("[tier 3")
    conflict = text.index("grade conflict:")
    assert tier2 < tier3 < conflict
