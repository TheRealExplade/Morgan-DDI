"""R2 — the rule engine.

The test that matters most here is `test_matcher_is_not_enzyme_shaped`: the
same matcher must handle a class-level rule with no code change, because the
next batch's knowledge source is group-pair rules.
"""

import pytest
import yaml

from ddi.contracts.records import DrugProperties, PropertyClaim, Provenance
from ddi.reasoning import engine as E

RET = Provenance(kind="retrieved", source="FDA:examples")
PRED = Provenance(kind="predicted", source="model:p1-v1", confidence=0.62,
                  model_version="p1-v1")


def claim(field, value, strength="unknown", prov=RET):
    return PropertyClaim(field=field, value=value, strength=strength, provenance=prov)


def props(key, *claims):
    return DrugProperties(drug_key=key, claims=list(claims),
                          coverage={"cyp_inhibitor": "partial"})


def templates(**overrides):
    """One active, cited enzyme-level rule."""
    base = {
        "rule_id": "R-T01", "mechanism": "cyp_inhibition", "evidence_class": "mechanism",
        "premises": [{"field": "cyp_inhibitor", "var_drug": "A", "var_value": "E"},
                     {"field": "cyp_substrate", "var_drug": "B", "var_value": "E"}],
        "perpetrator": "A", "victim": "B", "direction": "exposure of {B} rises",
        "statement": "{A} inhibits {E}; {B} is a substrate of {E}.",
        "exceptions": [], "citation": "Stockley2010:T1.3", "status": "active",
    }
    base.update(overrides)
    return E.load_templates(_tmp_yaml([base]))


_TMP: list = []


def _tmp_yaml(tpls):
    import tempfile
    from pathlib import Path
    d = Path(tempfile.mkdtemp())
    p = d / "r.yaml"
    p.write_text(yaml.safe_dump({"version": "test", "templates": tpls}), encoding="utf-8")
    _TMP.append(d)
    return p


# ------------------------------------------------------------- 1. the schema

# The fields the FDA ingest populates: the only ones an active rule may bind.
from ddi.data.sources.fda_table import EXAMPLES_COLUMNS  # noqa: E402

FDA_FIELDS = {fld for fld, _ in EXAMPLES_COLUMNS.values()}


def test_shipped_rule_base_is_the_stockley_chapter_one_set():
    tpls = E.load_templates()
    ids = {t.rule_id for t in tpls}
    assert {f"R-{i:03d}" for i in range(1, 19)} <= ids       # R-019 is blocked
    assert {t.rule_id for t in tpls if t.can_fire} == {"R-004", "R-007", "R-008"}
    assert {t.evidence_class for t in tpls} == {"mechanism", "group"}
    for t in tpls:
        if t.rule_id != "R-900":
            assert "Stockley's Drug Interactions, 9th ed. (2010)" in t.citation, t.rule_id


def test_every_active_rule_binds_only_on_populated_fields():
    """Activation is earned: a rule fires only if every premise field has a
    source. R-010 is the case this guards: two of its three premises are
    populated, and that is not enough."""
    for t in E.load_templates():
        if t.can_fire:
            assert t.fields <= FDA_FIELDS, (t.rule_id, t.fields - FDA_FIELDS)
        elif t.fields <= FDA_FIELDS:
            raise AssertionError(f"{t.rule_id} binds only populated fields but is draft")


def test_every_draft_rule_says_why_it_never_fires():
    for t in E.load_templates():
        if not t.can_fire:
            assert (t.status == "draft" and t.draft_reason) or \
                   (t.status == "closed" and t.closed_reason), t.rule_id
    r010 = next(t for t in E.load_templates() if t.rule_id == "R-010")
    assert "renally_cleared" in r010.draft_reason and "in part" in r010.draft_reason


def test_group_shape_is_present_and_visibly_inert():
    """The class-level rule is in the file so the matcher is exercised against
    it, and `unknown_field_templates` makes "never fires" visible."""
    tpls = E.load_templates()
    unknown = E.unknown_field_templates(tpls)
    assert unknown["R-900"] == ["atc_group"]
    assert unknown["R-010"] == ["renally_cleared"]
    assert not {"R-004", "R-007", "R-008"} & set(unknown)
    assert E.evidence_class_of("R-900", tpls) == "group"
    assert E.evidence_class_of("R-001", tpls) == "mechanism"
    assert all(E.evidence_class_of(f"R-0{i}", tpls) == "group" for i in range(13, 19))


def test_r900_is_closed_not_pending():
    """The ATC group route is a measured negative; its shape is kept on
    record, but 'draft' would read as pending work."""
    t = next(t for t in E.load_templates() if t.rule_id == "R-900")
    assert t.status == "closed" and not t.can_fire and t.draft_reason is None
    assert "reports/atc_ceiling.md" in t.closed_reason
    assert [x.rule_id for x in E.load_templates() if x.status == "closed"] == ["R-900"]


@pytest.mark.parametrize("raw, msg", [
    ({"status": "closed"}, "closed_reason"),
    ({"status": "draft", "draft_reason": "x", "closed_reason": "y"}, "only for a closed"),
    ({"status": "retired"}, "status must be one of"),
])
def test_closed_status_needs_its_reason(tmp_path, raw, msg):
    rule = {"rule_id": "R-X", "mechanism": "pd_additive", "evidence_class": "group",
            "premises": [{"field": "atc_group", "var_drug": "A", "var_value": "G"},
                         {"field": "atc_group", "var_drug": "B", "var_value": "G"}],
            "perpetrator": "A", "victim": "B", **raw}
    p = tmp_path / "r.yaml"
    p.write_text(yaml.safe_dump({"version": "t", "templates": [rule]}), encoding="utf-8")
    with pytest.raises(ValueError, match=msg):
        E.load_templates(p)


def test_blocked_rules_are_kept_with_a_reason_and_never_loaded():
    blocked = E.load_blocked()
    assert [b["rule_id"] for b in blocked] == ["R-019", "R-020", "R-021", "R-022", "R-023"]
    assert "const_direction" in blocked[0]["blocked_reason"]
    loaded = {t.rule_id for t in E.load_templates()}
    assert not {b["rule_id"] for b in blocked} & loaded


def test_additive_bleeding_rules_are_blocked_not_given_an_invented_direction():
    """R-020..R-023 are additive: the risk accrues to the patient, with no
    perpetrator or victim. The contract's findings are directional, so they are
    held under `blocked:` with that reason, never loaded with a made-up one."""
    for b in E.load_blocked()[1:]:
        reason = " ".join(b["blocked_reason"].split())
        assert "no perpetrator and no victim" in reason and "no direction is" in reason
        assert b["citation"].startswith("Stockley's Drug Interactions, 9th ed. (2010), ch.")


def test_rule_constants_use_d3_canonical_values():
    """The book names CYP3A4; D3 stores CYP3A4/5 as CYP3A. Without the same
    canonicalisation on both sides R-009 would never match, silently."""
    r009 = next(t for t in E.load_templates() if t.rule_id == "R-009")
    assert r009.premises[1].const == "CYP3A"


def test_shipped_exceptions_pass_the_phrase_guard():
    from ddi import phrases
    for t in E.load_templates():
        for text in (*t.exceptions, t.direction or "", t.draft_reason or ""):
            assert phrases.forbidden_hits(text) == [], (t.rule_id, text)


@pytest.mark.parametrize("bad,match", [
    ({"premises": []}, "fire on everything"),
    ({"mechanism": "magic"}, "MechanismCode"),
    ({"evidence_class": "vibes"}, "evidence_class"),
    ({"perpetrator": "B"}, "must differ"),
    ({"statement": "{A} does {Z} to {B}"}, "unbindable"),
    ({"premises": [{"field": "cyp_inhibitor", "var_drug": "C", "var_value": "E"},
                   {"field": "cyp_substrate", "var_drug": "B", "var_value": "E"}]},
     "var_drug must be A or B"),
    ({"premises": [{"field": "cyp_inhibitor", "var_drug": "A", "var_value": "E",
                    "const": "CYP3A"},
                   {"field": "cyp_substrate", "var_drug": "B", "var_value": "E"}]},
     "not both"),
    ({"premises": [{"field": "cyp_inhibitor", "var_drug": "A", "const": "CYP9Z9"},
                   {"field": "cyp_substrate", "var_drug": "B", "var_value": "E"}]},
     "vocabulary"),
    ({"strength_policy": "min_premise"}, "within a field only"),
    ({"citation": "Stockley's, somewhere"}, "page or table reference"),
    ({"citation": None}, "page or table reference"),
    ({"status": "draft"}, "draft_reason"),
    ({"perpetrator": None}, "perpetrator must be A or B"),
    ({"premises": [{"field": "cyp_inhibitor", "var_drug": "A", "var_value": "E"},
                   {"field": "cyp_substrate", "var_drug": "A", "var_value": "E"}]},
     "must bind both"),
    ({"requires_strength": {5: "strong"}}, "out of range"),
    ({"requires_strength": {0: "severe"}}, "not a strength"),
    ({"status": "maybe"}, "status must be one of"),
])
def test_malformed_template_is_refused(bad, match):
    with pytest.raises(ValueError, match=match):
        templates(**bad)


def test_duplicate_rule_id_is_refused():
    t = {"rule_id": "R-X", "mechanism": "other_unknown", "evidence_class": "mechanism",
         "premises": [{"field": "moa", "var_drug": "A", "var_value": "M"},
                      {"field": "moa", "var_drug": "B", "var_value": "M"}],
         "perpetrator": "A", "victim": "B", "direction": None, "statement": "{A}/{B}",
         "exceptions": [], "citation": "Stockley2010:T1.3", "status": "active"}
    with pytest.raises(ValueError, match="duplicate rule_id"):
        E.load_templates(_tmp_yaml([t, dict(t)]))


# ------------------------------------------------------------ 2. matching

def test_fires_directionally_on_a_shared_enzyme():
    tpls = templates()
    a = props("dk_a", claim("cyp_inhibitor", "CYP3A", "strong"))
    b = props("dk_b", claim("cyp_substrate", "CYP3A", "strong"))
    rep = E.EngineReport()
    found = E.fire(a, b, templates=tpls, names={"dk_a": "alfa", "dk_b": "bravo"},
                   report=rep)
    assert len(found) == 1
    f = found[0]
    assert f.perpetrator == "dk_a" and f.victim == "dk_b"      # DIRECTIONAL
    assert f.rule_id == "R-T01" and f.mechanism == "cyp_inhibition"
    assert f.citation == "Stockley2010:T1.3"
    assert f.direction == "exposure of bravo rises"
    assert [p.claim.value for p in f.premises] == ["CYP3A", "CYP3A"]
    assert f.weakest_premise_kind == "retrieved"
    assert f.min_premise_confidence is None
    assert rep.rules_fired["R-T01"] == 1
    # the reverse direction matched nothing at all (b inhibits nothing, a is
    # no substrate), which is counted apart from a partial match
    assert rep.no_candidates["R-T01"] == 1
    assert rep.discarded_incomplete["R-T01"] == 0


def test_half_matched_rule_is_discarded_silently():
    """Both drugs characterised, no shared enzyme: no finding at all, not a
    weak one."""
    tpls = templates()
    a = props("dk_a", claim("cyp_inhibitor", "CYP3A"))
    b = props("dk_b", claim("cyp_substrate", "CYP2D6"))
    rep = E.EngineReport()
    assert E.fire(a, b, templates=tpls, report=rep) == []
    # a -> b: both premises have candidates, the enzymes differ: in part.
    # b -> a: neither premise has a candidate: nothing matched.
    assert rep.discarded_incomplete["R-T01"] == 1
    assert rep.no_candidates["R-T01"] == 1
    assert rep.findings == 0


def test_existence_premise_needs_a_claim_in_the_field():
    """A premise with neither var_value nor const is satisfied by any claim in
    its field, and never by absence (invariant 2)."""
    tpls = templates(premises=[
        {"field": "cyp_inhibitor", "var_drug": "A", "var_value": "E"},
        {"field": "cyp_substrate", "var_drug": "B", "var_value": "E"},
        {"field": "transporter_substrate", "var_drug": "B"}])
    a = props("dk_a", claim("cyp_inhibitor", "CYP3A"))
    b_without = props("dk_b", claim("cyp_substrate", "CYP3A"))
    b_with = props("dk_b", claim("cyp_substrate", "CYP3A"),
                   claim("transporter_substrate", "OAT3"))
    rep = E.EngineReport()
    assert E.fire(a, b_without, templates=tpls, report=rep) == []
    assert rep.discarded_incomplete["R-T01"] == 1      # two of three: in part
    assert len(E.fire(a, b_with, templates=tpls)) == 1


def test_absence_never_satisfies_a_premise():
    """Invariant 2 at the reasoning layer: "no record" is not "does not"."""
    tpls = templates()
    a = props("dk_a", claim("cyp_inhibitor", "CYP3A"))
    b = props("dk_b")                                    # no claims at all
    assert E.fire(a, b, templates=tpls) == []


def test_two_shared_values_give_two_findings():
    tpls = templates()
    a = props("dk_a", claim("cyp_inhibitor", "CYP3A"), claim("cyp_inhibitor", "CYP2D6"))
    b = props("dk_b", claim("cyp_substrate", "CYP3A"), claim("cyp_substrate", "CYP2D6"))
    found = E.fire(a, b, templates=tpls)
    assert len(found) == 2
    assert {p.claim.value for f in found for p in f.premises} == {"CYP3A", "CYP2D6"}
    # each finding is internally consistent: one enzyme, not a mix
    for f in found:
        assert len({p.claim.value for p in f.premises}) == 1


def test_var_value_must_agree_across_premises():
    """The whole point of binding: inhibiting SOME enzyme the other drug does
    not depend on is not a finding."""
    tpls = templates()
    a = props("dk_a", claim("cyp_inhibitor", "CYP1A2"))
    b = props("dk_b", claim("cyp_substrate", "CYP3A"), claim("cyp_substrate", "CYP2C9"))
    assert E.fire(a, b, templates=tpls) == []


def test_const_premise_pins_one_value():
    tpls = templates(premises=[
        {"field": "cyp_inhibitor", "var_drug": "A", "const": "CYP3A"},
        {"field": "cyp_substrate", "var_drug": "B", "const": "CYP3A"}],
        statement="{A} inhibits CYP3A; {B} depends on it.")
    a = props("dk_a", claim("cyp_inhibitor", "CYP2D6"))
    b = props("dk_b", claim("cyp_substrate", "CYP2D6"))
    assert E.fire(a, b, templates=tpls) == []
    a2 = props("dk_a", claim("cyp_inhibitor", "CYP3A"))
    assert len(E.fire(a2, b_with := props("dk_b", claim("cyp_substrate", "CYP3A")),
                      templates=tpls)) == 1


def test_matcher_is_not_enzyme_shaped():
    """A class-level rule is the same shape with a different field. If this
    needs engine changes, the engine was written wrong."""
    tpls = templates(
        rule_id="R-G01", mechanism="pd_additive", evidence_class="group",
        premises=[{"field": "pd_flag", "var_drug": "A", "var_value": "G"},
                  {"field": "pd_flag", "var_drug": "B", "var_value": "G"}],
        direction=None, statement="{A} and {B} are both {G}.")
    a = props("dk_a", claim("pd_flag", "anticoagulant"))
    b = props("dk_b", claim("pd_flag", "anticoagulant"))
    found = E.fire(a, b, templates=tpls, names={"dk_a": "alfa", "dk_b": "bravo"})
    assert len(found) == 2                       # symmetric rule: both directions match
    assert found[0].mechanism == "pd_additive"
    assert E.evidence_class_of("R-G01", tpls) == "group"
    assert found[0].direction is None


# -------------------------------------------------- 3. citations and strength

def test_a_draft_or_uncited_rule_never_fires():
    """A draft rule loads and is refused at fire time; an active rule with no
    page reference is refused earlier, at load."""
    a = props("dk_a", claim("cyp_inhibitor", "CYP3A"))
    b = props("dk_b", claim("cyp_substrate", "CYP3A"))
    for overrides in ({"status": "draft", "draft_reason": "awaiting review"},
                      {"status": "draft", "draft_reason": "uncited", "citation": None}):
        rep = E.EngineReport()
        assert E.fire(a, b, templates=templates(**overrides), report=rep) == []
        assert rep.refused_no_citation["R-T01"] == 1      # matched, then refused
        assert rep.rules_fired == {}
    for citation in (None, ""):
        with pytest.raises(ValueError, match="page or table reference"):
            templates(citation=citation)


def test_unknown_top_level_key_is_refused():
    p = _tmp_yaml([])
    p.write_text("version: t\ntemplates: []\nrules_extra: []\n", encoding="utf-8")
    with pytest.raises(ValueError, match="top-level"):
        E.load_templates(p)


def test_a_blocked_rule_must_say_why():
    p = _tmp_yaml([])
    p.write_text("version: t\ntemplates: []\nblocked:\n  - {rule_id: R-X}\n",
                 encoding="utf-8")
    with pytest.raises(ValueError, match="must say why"):
        E.load_blocked(p)


def test_requires_strength_filters_premises():
    tpls = templates(requires_strength={0: "moderate"})
    a = props("dk_a", claim("cyp_inhibitor", "CYP3A", "weak"))
    b = props("dk_b", claim("cyp_substrate", "CYP3A", "strong"))
    assert E.fire(a, b, templates=tpls) == []
    a2 = props("dk_a", claim("cyp_inhibitor", "CYP3A", "moderate"))
    assert len(E.fire(a2, b, templates=tpls)) == 1


def test_grades_are_reported_per_field_never_minimised_across():
    tpls = templates()
    a = props("dk_a", claim("cyp_inhibitor", "CYP3A", "moderate"))
    b = props("dk_b", claim("cyp_substrate", "CYP3A", "strong"))
    f = E.fire(a, b, templates=tpls)[0]
    note = [e for e in f.exceptions if "Premise grades" in e]
    assert len(note) == 1
    assert "cyp_inhibitor moderate" in note[0] and "cyp_substrate strong" in note[0]
    assert "not comparable" in note[0]


def test_predicted_premise_is_flagged_as_the_weakest_kind():
    tpls = templates()
    a = props("dk_a", claim("cyp_inhibitor", "CYP3A", "strong"))
    b = props("dk_b", claim("cyp_substrate", "CYP3A", prov=PRED))
    f = E.fire(a, b, templates=tpls)[0]
    assert f.weakest_premise_kind == "predicted"
    assert f.min_premise_confidence == pytest.approx(0.62)
    # R2 assigns no tier: that is X1's only job (invariant 3)
    assert not hasattr(f, "tier")


def test_every_premise_carries_its_own_provenance():
    tpls = templates()
    a = props("dk_a", claim("cyp_inhibitor", "CYP3A"))
    b = props("dk_b", claim("cyp_substrate", "CYP3A"))
    f = E.fire(a, b, templates=tpls)[0]
    assert len(f.premises) == 2
    for p in f.premises:
        assert p.claim.provenance.source
        assert p.statement and p.claim.value in p.statement


def test_rules_file_documents_the_general_premise_shape():
    text = E.RULES_PATH.read_text(encoding="utf-8")
    assert "var_drug" in text and "var_value" in text
    assert "evidence_class" in text and "atc_group" in text


def test_two_sources_for_one_premise_give_one_finding():
    """Regression: a pair documented by both FDA pages produced four
    identical findings (the source cross-product). Corroboration is one
    premise with two sources, not two findings — and it must not strengthen
    anything, because correlated sources are not independent confirmation."""
    tpls = templates()
    gold = Provenance(kind="retrieved", source="FDA:dd_index:T2-2")
    a = props("dk_a", claim("cyp_inhibitor", "CYP3A", "strong"),
              claim("cyp_inhibitor", "CYP3A", "strong", prov=gold))
    b = props("dk_b", claim("cyp_substrate", "CYP3A", "strong"),
              claim("cyp_substrate", "CYP3A", "strong", prov=gold))
    found = E.fire(a, b, templates=tpls, names={"dk_a": "alfa", "dk_b": "bravo"})
    assert len(found) == 1
    f = found[0]
    assert len(f.premises) == 2
    assert any("also recorded by" in p.statement for p in f.premises)
    assert f.weakest_premise_kind == "retrieved"
    assert f.min_premise_confidence is None       # corroboration adds no confidence


def test_a_retrieved_claim_is_preferred_over_a_predicted_duplicate():
    tpls = templates()
    a = props("dk_a", claim("cyp_inhibitor", "CYP3A", "strong"),
              claim("cyp_inhibitor", "CYP3A", prov=PRED))
    b = props("dk_b", claim("cyp_substrate", "CYP3A", "strong"))
    found = E.fire(a, b, templates=tpls)
    assert len(found) == 1
    assert found[0].weakest_premise_kind == "retrieved"
    assert found[0].premises[0].claim.provenance.kind == "retrieved"
