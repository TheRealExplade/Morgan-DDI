"""X1 — the tier truth table, enumerated exhaustively.

The input space is small, so it is enumerated rather than sampled: every
combination of (documented status x rule kind x evidence_class x model label x
in-domain) is generated and checked against the expected tier and
overall_status. A promotion bug would have to survive the whole cross product.

Rule kinds include the fifth mechanistic outcome: a full match whose weakest
predicted premise is below TAU_RULE ("predicted_low"), which supports no claim
but leaves a note naming the rule.
"""

import itertools
from datetime import date

import pytest

from ddi import phrases
from ddi.contracts.records import (
    DocumentedInteraction,
    PairPrediction,
    Premise,
    PropertyClaim,
    Provenance,
    RuleFinding,
)
from ddi.report import reconcile as R
from ddi.report.tiering import (
    GROUP_CAP,
    TAU_MODEL,
    TAU_RULE,
    assign_tier,
    confidence_band,
)

A, B = "dk_AAAAAAAAAAAAAA-UHFFFAOYSA-N", "dk_BBBBBBBBBBBBBB-UHFFFAOYSA-N"
PAIR = tuple(sorted((A, B)))
NAMES = {A: "alfa", B: "bravo"}
RET = Provenance(kind="retrieved", source="FDA:examples", as_of=date(2026, 5, 29))
PRED = Provenance(kind="predicted", source="model:p1-v1", confidence=0.7,
                  model_version="p1-v1")
LOW_CONF = 0.42                         # below TAU_RULE
PRED_LOW = Provenance(kind="predicted", source="model:p1-v1", confidence=LOW_CONF,
                      model_version="p1-v1")


def premise(prov):
    return Premise(statement="alfa: cyp_inhibitor = CYP3A (strong)",
                   claim=PropertyClaim(field="cyp_inhibitor", value="CYP3A",
                                       strength="strong", provenance=prov))


def finding(kind="retrieved", rule_id="R-001", mechanism="cyp_inhibition",
            perpetrator=A, victim=B):
    """``kind`` is retrieved | predicted (>= TAU_RULE) | predicted_low (< TAU_RULE)."""
    prov = {"retrieved": RET, "predicted": PRED, "predicted_low": PRED_LOW}[kind]
    return RuleFinding(rule_id=rule_id, mechanism=mechanism, perpetrator=perpetrator,
                       victim=victim, direction="exposure of bravo expected to rise",
                       premises=[premise(prov)],
                       citation="Stockley2010:T1.3", exceptions=[],
                       weakest_premise_kind="retrieved" if kind == "retrieved" else "predicted",
                       min_premise_confidence=prov.confidence)


def documented(status="documented", sources=("DDInter2",)):
    return DocumentedInteraction(
        pair_key=PAIR, status=status,
        description="Documented for ingredient pair(s): x + y" if status == "partial" else None,
        mechanism_text="DDInter actions: metabolism" if status == "documented" else None,
        severity_text="Major" if status == "documented" else None,
        management_text=None, sources_searched=list(sources),
        provenance=[Provenance(kind="retrieved", source="DDInter2:1-2",
                               as_of=date(2026, 11, 20))] if status != "unavailable" else [])


def prediction(label="potential_interaction", p=0.9, in_domain=True):
    return PairPrediction(pair_key=PAIR, label=label, calibrated_probability=p,
                          in_applicability_domain=in_domain, max_train_tanimoto=0.55,
                          model_version="p2-v1")


# ------------------------------------------------- 1. assign_tier, per signal

@pytest.mark.parametrize("kwargs,expected", [
    (dict(route="documented"), 1),
    (dict(route="rule", premise_kind="retrieved", evidence_class="mechanism"), 2),
    (dict(route="rule", premise_kind="predicted", evidence_class="mechanism",
          min_confidence=0.7), 3),
    (dict(route="rule", premise_kind="predicted", evidence_class="mechanism",
          min_confidence=TAU_RULE), 3),                       # at the floor: passes
    # outcome 5: full match, weakest predicted premise under TAU_RULE
    (dict(route="rule", premise_kind="predicted", evidence_class="mechanism",
          min_confidence=TAU_RULE - 0.01), None),
    # the group cap is unconditional: retrieved premises do NOT lift it
    (dict(route="rule", premise_kind="retrieved", evidence_class="group"), GROUP_CAP),
    (dict(route="rule", premise_kind="predicted", evidence_class="group",
          min_confidence=0.7), GROUP_CAP),
    # ...and the threshold comes before the cap: a weak group rule supports nothing
    (dict(route="rule", premise_kind="predicted", evidence_class="group",
          min_confidence=TAU_RULE - 0.01), None),
    (dict(route="model", in_domain=True, positive=True), 4),
    (dict(route="model", in_domain=True, positive=False), None),
    (dict(route="model", in_domain=False, positive=True), None),
    (dict(route="model", in_domain=False, positive=False), None),
])
def test_assign_tier_truth_table(kwargs, expected):
    assert assign_tier(**kwargs) == expected


def test_group_cap_holds_for_every_premise_kind():
    for kind in ("retrieved", "predicted"):
        assert assign_tier("rule", premise_kind=kind, evidence_class="group",
                           min_confidence=0.9) == 3


def test_assign_tier_cannot_see_other_signals():
    """Consensus promotion is prevented by the signature: there is no
    parameter through which a second agreeing signal could be passed."""
    import inspect
    params = set(inspect.signature(assign_tier).parameters)
    assert params == {"route", "premise_kind", "evidence_class", "min_confidence",
                      "in_domain", "positive"}
    assert not any("other" in p or "signals" in p or "count" in p for p in params)


@pytest.mark.parametrize("bad", [
    dict(route="rule"),                                    # missing both
    dict(route="rule", premise_kind="retrieved"),           # missing class
    dict(route="rule", premise_kind="retrieved", evidence_class="vibes"),
    dict(route="model"),                                    # missing domain/positive
    # a predicted premise with no confidence breaks invariant 4 upstream
    dict(route="rule", premise_kind="predicted", evidence_class="mechanism"),
    dict(route="guess"),
])
def test_assign_tier_refuses_incomplete_input(bad):
    with pytest.raises(ValueError):
        assign_tier(**bad)


def test_confidence_band_mapping():
    assert [confidence_band(t) for t in (1, 2, 3, 4, None)] == \
        ["high", "moderate", "low", "low", "insufficient"]


# ------------------------------------ 2. the full cross product, reconciled

DOC_STATES = (None, "documented", "partial", "not_documented", "unavailable")
RULE_STATES = (None, "retrieved", "predicted", "predicted_low")
SUPPORTING = ("retrieved", "predicted")          # rule states that support a claim
CLASS_STATES = ("mechanism", "group")
MODEL_STATES = (None, "positive_in", "positive_out", "negative_in", "abstained")


def _expected_top_tier(doc, rule, klass, model):
    if doc in ("documented", "partial"):
        return 1
    if rule in SUPPORTING:
        return 3 if (klass == "group" or rule == "predicted") else 2
    if model == "positive_in":
        return 4
    return None


def _expected_status(doc, rule, klass, model):
    if rule in SUPPORTING and model == "negative_in":
        return "requires_review"
    if doc in ("documented", "partial"):
        return "documented"
    if rule in SUPPORTING or model == "positive_in":
        return "predicted"
    if doc == "not_documented" and model not in ("positive_out", "abstained"):
        return "inconclusive"
    return "insufficient_information"


@pytest.mark.parametrize("doc,rule,klass,model", list(itertools.product(
    DOC_STATES, RULE_STATES, CLASS_STATES, MODEL_STATES)))
def test_reconcile_cross_product(doc, rule, klass, model):
    findings = [finding(rule)] if rule else []
    classes = {"R-001": klass}
    pred = {None: None,
            "positive_in": prediction(),
            "positive_out": prediction(in_domain=False),
            "negative_in": prediction(label="no_positive_signal", p=0.1),
            "abstained": prediction(label="abstained", p=None)}[model]
    out = R.reconcile(PAIR, documented=documented(doc) if doc else None,
                      findings=findings, prediction=pred, evidence_classes=classes,
                      names=NAMES)

    tiers = [c.tier for c in out.claims]
    assert tiers == sorted(tiers), "claims are ordered strongest-evidence first"
    top = min(tiers) if tiers else None
    assert top == _expected_top_tier(doc, rule, klass, model), (doc, rule, klass, model)
    assert out.overall_status == _expected_status(doc, rule, klass, model)
    assert out.abstained == (not out.claims)
    # a tier is never invented, and never raised: every claim's tier is one
    # assign_tier would give that signal alone
    for c in out.claims:
        assert c.tier in (1, 2, 3, 4)
    if rule and klass == "group":
        rule_tiers = [c.tier for c in out.claims if c.mechanism is not None]
        assert all(t >= GROUP_CAP for t in rule_tiers)
    # the model never contributes a claim when a rule supporting one fired
    if rule in SUPPORTING and model == "positive_in":
        assert not any("Model reports" in c.text for c in out.claims)
    # outcome 5: no rule claim, never silent, never tier 4 on the rule's account
    sub_notes = [n for n in out.notes if n.startswith("A mechanism was identified (R-001")]
    if rule == "predicted_low":
        assert not any(c.mechanism is not None for c in out.claims)
        assert len(sub_notes) == 1 and sub_notes[0].endswith(phrases.BELOW_THRESHOLD)
        assert phrases.NO_MECHANISM not in " ".join(out.notes)
        assert out.disagreements == []         # supports nothing, so opposes nothing
    else:
        assert sub_notes == []
    # pair_key stays sorted (invariant 1)
    assert out.pair_key == PAIR


# --------------------------------------------- 3. the two roads to tier 4

def test_tier_four_distinguishes_no_candidates_from_incomplete_premises():
    no_cand = R.reconcile(PAIR, prediction=prediction(), evidence_classes={}, names=NAMES,
                          premises_incomplete=0)
    incomplete = R.reconcile(PAIR, prediction=prediction(), evidence_classes={}, names=NAMES,
                             premises_incomplete=3)
    assert [c.tier for c in no_cand.claims] == [4]
    assert [c.tier for c in incomplete.claims] == [4]
    assert no_cand.claims[0].text != incomplete.claims[0].text
    assert "No rule's premises matched" in no_cand.claims[0].text
    assert "3 rule(s) matched in part" in incomplete.claims[0].text
    # both states are also carried as notes, in the permitted phrasing
    for out in (no_cand, incomplete):
        assert any("No mechanistic route identified" in n for n in out.notes)


def test_below_threshold_is_its_own_state_and_supports_no_claim():
    out = R.reconcile(PAIR, documented=documented("not_documented"),
                      prediction=prediction(label="no_positive_signal", p=0.2),
                      evidence_classes={}, names=NAMES)
    assert out.claims == []
    assert out.overall_status == "inconclusive"
    assert "Below the model's reporting threshold." in out.notes
    assert out.abstained is True


def test_out_of_domain_is_not_below_threshold():
    out = R.reconcile(PAIR, prediction=prediction(in_domain=False), evidence_classes={})
    assert out.claims == []
    assert "Outside the model's applicability domain — not assessed." in out.notes
    assert out.overall_status == "insufficient_information"


# ------------------------------------------------- 4. no promotion, ever

def test_claims_are_ordered_strongest_first_whatever_the_input_order():
    """A predicted-premise finding passed first must not outrank a retrieved
    one in the rendered order."""
    out = R.reconcile(PAIR, findings=[finding("predicted", rule_id="R-002"),
                                      finding("retrieved", rule_id="R-001")],
                      evidence_classes={"R-001": "mechanism", "R-002": "mechanism"},
                      names=NAMES)
    assert [c.tier for c in out.claims] == [2, 3]
    assert "R-001" in out.claims[0].text


def test_two_agreeing_tier_three_signals_stay_tier_three():
    """Correlated predictions are not independent confirmation."""
    f1 = finding("predicted", rule_id="R-001")
    f2 = finding("predicted", rule_id="R-002", mechanism="transporter_inhibition")
    out = R.reconcile(PAIR, findings=[f1, f2],
                      evidence_classes={"R-001": "mechanism", "R-002": "mechanism"},
                      names=NAMES)
    assert [c.tier for c in out.claims] == [3, 3]
    assert out.overall_status == "predicted"


def test_two_agreeing_group_rules_stay_capped():
    f1 = finding("retrieved", rule_id="R-900", mechanism="pd_additive")
    f2 = finding("retrieved", rule_id="R-901", mechanism="pd_additive")
    out = R.reconcile(PAIR, findings=[f1, f2],
                      evidence_classes={"R-900": "group", "R-901": "group"}, names=NAMES)
    assert {c.tier for c in out.claims} == {3}


def test_documented_plus_rule_does_not_lift_the_rule():
    out = R.reconcile(PAIR, documented=documented(), findings=[finding("retrieved")],
                      evidence_classes={"R-001": "mechanism"}, names=NAMES)
    assert sorted(c.tier for c in out.claims) == [1, 2]
    assert out.overall_status == "documented"


def test_no_combined_score_is_synthesised():
    out = R.reconcile(PAIR, documented=documented(), findings=[finding("predicted")],
                      prediction=prediction(), evidence_classes={"R-001": "mechanism"},
                      names=NAMES)
    dumped = out.model_dump()
    assert "score" not in str(dumped)
    assert "combined" not in str(dumped)
    # each claim keeps its own provenance; none is merged into an aggregate
    for c in out.claims:
        assert c.provenance


# ----------------------------------------------------- 5. disagreements

def test_opposing_mechanisms_require_review_and_are_not_reconciled():
    f1 = finding("retrieved", rule_id="R-001", mechanism="cyp_inhibition")
    f2 = finding("retrieved", rule_id="R-002", mechanism="cyp_induction")
    out = R.reconcile(PAIR, findings=[f1, f2],
                      evidence_classes={"R-001": "mechanism", "R-002": "mechanism"},
                      names=NAMES)
    assert out.overall_status == "requires_review"
    assert len(out.disagreements) == 1
    assert "oppose each other" in out.disagreements[0]
    assert len(out.claims) == 2          # both kept, neither dropped or averaged


def test_opposite_directions_are_not_a_disagreement():
    """A → B inhibition and B → A inhibition are two findings, not a conflict."""
    out = R.reconcile(PAIR, findings=[finding("retrieved", perpetrator=A, victim=B),
                                      finding("retrieved", rule_id="R-002",
                                              perpetrator=B, victim=A)],
                      evidence_classes={"R-001": "mechanism", "R-002": "mechanism"},
                      names=NAMES)
    assert out.disagreements == []


def test_rule_versus_in_domain_negative_model_requires_review():
    out = R.reconcile(PAIR, findings=[finding("retrieved")],
                      prediction=prediction(label="no_positive_signal", p=0.05),
                      evidence_classes={"R-001": "mechanism"}, names=NAMES)
    assert out.overall_status == "requires_review"
    assert "neither is adjusted to fit the other" in out.disagreements[0]


def test_documented_with_a_negative_model_is_not_a_disagreement():
    """P2 runs on documented pairs for benchmarking only (Path A)."""
    out = R.reconcile(PAIR, documented=documented(),
                      prediction=prediction(label="no_positive_signal", p=0.05),
                      evidence_classes={}, names=NAMES)
    assert out.disagreements == []
    assert out.overall_status == "documented"


# ----------------------------------------------------- 6. input hygiene

def test_unknown_evidence_class_is_refused_not_defaulted():
    with pytest.raises(ValueError, match="evidence_class not supplied"):
        R.reconcile(PAIR, findings=[finding("retrieved")], evidence_classes={})


def test_tau_model_is_the_documented_threshold():
    assert TAU_MODEL == 0.5
    just_under = R.reconcile(PAIR, prediction=prediction(p=TAU_MODEL - 0.01),
                             evidence_classes={})
    at_tau = R.reconcile(PAIR, prediction=prediction(p=TAU_MODEL), evidence_classes={})
    assert just_under.claims == [] and "Below the model's" in just_under.notes[-1]
    assert [c.tier for c in at_tau.claims] == [4]


# ------------------------------- 7. the five outcomes of the mechanistic route

def _rule_only(findings=(), incomplete=0, classes=None):
    return R.reconcile(PAIR, documented=documented("not_documented"), findings=list(findings),
                       evidence_classes=classes or {"R-001": "mechanism"}, names=NAMES,
                       premises_incomplete=incomplete)


@pytest.mark.parametrize("outcome,kwargs,tier,note_start", [
    ("no premises matched", dict(), None, phrases.NO_MECHANISM + " No rule's premises"),
    ("matched in part", dict(incomplete=2), None, phrases.NO_MECHANISM + " 2 rule(s)"),
    ("all retrieved", dict(findings=[finding("retrieved")]), 2, None),
    ("predicted >= TAU_RULE", dict(findings=[finding("predicted")]), 3, None),
    ("predicted < TAU_RULE", dict(findings=[finding("predicted_low")]), None,
     "A mechanism was identified (R-001"),
])
def test_the_five_mechanistic_outcomes(outcome, kwargs, tier, note_start):
    out = _rule_only(**kwargs)
    rule_tiers = [c.tier for c in out.claims if c.mechanism is not None]
    assert rule_tiers == ([tier] if tier else []), outcome
    if note_start:
        assert any(n.startswith(note_start) for n in out.notes), (outcome, out.notes)
    else:
        assert not any(n.startswith(("A mechanism was identified", phrases.NO_MECHANISM))
                       for n in out.notes), outcome
    if tier is None:
        assert out.overall_status == "inconclusive"    # assessed, nothing claimed


def test_sub_threshold_note_names_rule_direction_confidence_and_reason():
    note = _rule_only([finding("predicted_low")]).notes[-1]
    assert "R-001" in note and "cyp_inhibition" in note and "alfa → bravo" in note
    assert f"confidence {LOW_CONF:.2f}" in note and f"threshold {TAU_RULE:.2f}" in note
    assert "supporting property was predicted below the reporting threshold" in note
    assert note.endswith(phrases.BELOW_THRESHOLD)     # permitted phrasing 3
    assert phrases.forbidden_hits(note) == []


def test_sub_threshold_rule_and_sub_threshold_model_give_different_reasons():
    """Both end in phrasing 3; the reader is told which route it was."""
    out = R.reconcile(PAIR, documented=documented("not_documented"),
                      findings=[finding("predicted_low")],
                      prediction=prediction(label="no_positive_signal", p=0.2),
                      evidence_classes={"R-001": "mechanism"}, names=NAMES)
    assert out.claims == []
    assert phrases.BELOW_THRESHOLD in out.notes                       # the model's
    rule_note = [n for n in out.notes if n.startswith("A mechanism was identified")]
    assert len(rule_note) == 1 and rule_note[0] != phrases.BELOW_THRESHOLD
    # a sub-threshold rule supports nothing, so a negative model is no disagreement
    assert out.disagreements == [] and out.overall_status == "inconclusive"


def test_threshold_uses_the_weakest_predicted_premise():
    """One strong predicted premise does not carry a weak one over the line."""
    f = RuleFinding(rule_id="R-001", mechanism="cyp_inhibition", perpetrator=A, victim=B,
                    direction=None,
                    premises=[premise(RET), premise(PRED), premise(PRED_LOW)],
                    citation="Stockley2010:T1.3", exceptions=[],
                    weakest_premise_kind="predicted", min_premise_confidence=LOW_CONF)
    out = _rule_only([f])
    assert not any(c.mechanism for c in out.claims)


def test_sub_threshold_rule_does_not_block_a_model_only_tier_four():
    """It supports no claim, so the model's signal is still model-only; the
    tier-4 basis says why no mechanism is claimed, without phrasing 3 (which
    beside a positive model claim would read as a statement about the model)."""
    out = R.reconcile(PAIR, findings=[finding("predicted_low")], prediction=prediction(),
                      evidence_classes={"R-001": "mechanism"}, names=NAMES)
    assert [c.tier for c in out.claims] == [4]
    assert ("R-001 matched in full but rest(s) on a predicted premise below the rule "
            "threshold") in out.claims[0].text
    assert phrases.BELOW_THRESHOLD not in out.claims[0].text
    assert any(n.startswith("A mechanism was identified (R-001") for n in out.notes)


def test_a_supported_claim_and_a_sub_threshold_sibling_are_both_visible():
    out = _rule_only([finding("retrieved", rule_id="R-001"),
                      finding("predicted_low", rule_id="R-002",
                              mechanism="transporter_inhibition")],
                     classes={"R-001": "mechanism", "R-002": "mechanism"})
    assert [c.tier for c in out.claims] == [2]
    assert "R-002" not in out.claims[0].text
    assert any(n.startswith("A mechanism was identified (R-002") for n in out.notes)
    assert out.overall_status == "predicted"


def test_sub_threshold_opposing_mechanism_is_not_a_disagreement():
    """Disagreement is between claims; a finding that supports none opposes none."""
    out = _rule_only([finding("retrieved", mechanism="cyp_inhibition"),
                      finding("predicted_low", rule_id="R-002", mechanism="cyp_induction")],
                     classes={"R-001": "mechanism", "R-002": "mechanism"})
    assert out.disagreements == []
    assert any("R-002" in n for n in out.notes)


def test_sub_threshold_still_needs_its_evidence_class():
    """Refused, not defaulted, even though it will support no claim."""
    with pytest.raises(ValueError, match="evidence_class not supplied"):
        R.reconcile(PAIR, findings=[finding("predicted_low")], evidence_classes={})


def test_premise_claims_travel_with_their_claim_after_sorting():
    """Regression: premises were paired with claims by position, which broke
    once claims were sorted by tier. They are now attached where X1 builds
    each claim."""
    weak = finding("predicted", rule_id="R-002")
    strong = finding("retrieved", rule_id="R-001")
    out = R.reconcile(PAIR, findings=[weak, strong],
                      evidence_classes={"R-001": "mechanism", "R-002": "mechanism"},
                      names=NAMES)
    assert [c.tier for c in out.claims] == [2, 3]
    assert [p.provenance.kind for p in out.claims[0]._premise_claims] == ["retrieved"]
    assert [p.provenance.kind for p in out.claims[1]._premise_claims] == ["predicted"]
