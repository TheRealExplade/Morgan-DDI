"""The mechanistic section's silent states, data gaps and the pair summary.

The three ways the route can stay silent are different statements about what
we know, so each is marked from the engine's own counts, never inferred."""

from collections import Counter
from types import SimpleNamespace as NS

from ddi import cli, phrases
from ddi.report import sections as SX


def _props(*kinds):
    return NS(claims=[NS(provenance=NS(kind=k)) for k in kinds])


def _marks(lines):
    return [ln.strip()[:3] for ln in lines if ln.strip()[:3] in ("[x]", "[ ]")]


def test_state_1_when_nothing_matched():
    rep = NS(discarded_incomplete=Counter())
    lines = SX.why_no_mechanism(rep, [], (_props("retrieved"), _props()))
    assert _marks(lines) == ["[x]", "[ ]", "[ ]"]


def test_state_2_names_the_discarded_rules_in_order():
    rep = NS(discarded_incomplete=Counter({"R-008": 1, "R-007": 2}))
    lines = SX.why_no_mechanism(rep, [], (_props("retrieved"), _props()))
    assert _marks(lines) == ["[ ]", "[x]", "[ ]"]
    assert lines[2].endswith(": R-007, R-008")


def test_state_3_marked_from_sub_threshold_findings():
    rep = NS(discarded_incomplete=Counter())
    lines = SX.why_no_mechanism(rep, [NS(rule_id="R-007")],
                                (_props("predicted"), _props("retrieved")))
    assert _marks(lines) == ["[ ]", "[ ]", "[x]"]
    assert lines[3].endswith(": R-007")


def test_state_3_says_when_it_cannot_apply_and_only_then():
    rep = NS(discarded_incomplete=Counter({"R-007": 1}))
    retrieved_only = SX.why_no_mechanism(rep, [], (_props("retrieved"), _props()))
    assert "cannot apply here" in retrieved_only[3]
    with_predicted = SX.why_no_mechanism(rep, [], (_props("predicted"), _props()))
    assert "cannot apply here" not in with_predicted[3]


def test_data_gap_is_stated_per_uncharacterised_drug_and_passes_the_guard():
    svc = NS(store=NS(source_info=lambda kind: [{"source": "FDA:examples"}]))
    drugs = (NS(canonical_name="apixaban"), NS(canonical_name="fluconazole"))
    lines = SX.data_gap_lines(svc, drugs, (_props(), _props("retrieved")))
    assert len(lines) == 1 and "Data gap: apixaban has 0 property claims" in lines[0]
    assert "not shown to be absent" in lines[0]
    assert phrases.forbidden_hits("\n".join(lines)) == []


def _report(documented: bool, claims: list[dict], searched=("DDInter2",)):
    doc = cli.Section("documented", ["x"], tier=1 if documented else None,
                      record={"documented_interaction": {"sources_searched": list(searched)}})
    rules = cli.Section("rules", ["y"], record={"reconciled": {"claims": claims}})
    return NS(sections=[doc, rules])


def _claim(rule, tier=2, framing="risk"):
    return {"mechanism": "cyp_inhibition", "tier": tier, "framing": framing,
            "provenance": [{"source": "FDA:examples"}, {"source": f"rule:{rule}"}]}


def test_summary_stars_a_derived_mechanism_on_an_undocumented_pair():
    s = cli.summary_line(_report(False, [_claim("R-007")]))
    assert "★ DERIVED ONLY" in s and "R-007 (tier 2)" in s
    assert phrases.no_record(["DDInter2"]) in s          # permitted phrasing 1, verbatim
    assert phrases.forbidden_hits(s) == []


def test_summary_keeps_routes_apart_and_never_combines_tiers():
    s = cli.summary_line(_report(True, [_claim("R-007")]))
    assert "RETRIEVED record (tier 1)" in s and "R-007 (tier 2)" in s and "★" not in s
    assert "neither raises the other's tier" in s


def test_summary_marks_intended_effect_and_silent_cases():
    s = cli.summary_line(_report(False, [_claim("R-007", framing="intended_effect")]))
    assert "intended effect" in s
    assert cli.summary_line(_report(True, [])).startswith("Summary: RETRIEVED record only")
    for documented in (True, False):
        assert phrases.forbidden_hits(cli.summary_line(_report(documented, []))) == []
