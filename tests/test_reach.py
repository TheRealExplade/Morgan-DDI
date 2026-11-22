"""R2 reach on the real store: the denominators must reconcile with the card.

The point of these tests is that the two populations — documented (Path A)
and undocumented (Path B) — partition every pair of characterised drugs and
are never merged, and that Path A's size is the card's number, not a new one.
"""

from math import comb
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    not Path("data/ddi.sqlite").exists(),
    reason="needs the local store (make data); an environment gap, not a human blocker")


@pytest.fixture(scope="module")
def reach():
    from ddi.reasoning.reach import compute
    return compute()


def test_populations_partition_every_characterised_pair(reach):
    n = reach["characterised_drugs"]
    a = reach["path_a_documented"]["pairs"]
    b = (reach["path_b_undocumented_ddinter_covers_both"]["pairs"]
         + reach["path_b_undocumented_ddinter_does_not_cover_both"]["pairs"])
    assert a + b == comb(n, 2)


def test_path_a_is_the_cards_number(reach):
    from ddi.data.card import build_card
    card = build_card()
    assert reach["path_a_documented"]["pairs"] == \
        card["properties"]["reach"]["pairs_both_endpoints"]


POPS = ("path_a_documented", "path_b_undocumented_ddinter_covers_both",
        "path_b_undocumented_ddinter_does_not_cover_both")


def test_only_active_rules_are_counted(reach):
    assert reach["active_rules"] == ["R-004", "R-007", "R-008"]
    for key in POPS:
        assert set(reach[key]["risk_pairs_by_rule"]) <= set(reach["active_rules"])
        assert set(reach[key]["intended_pairs_by_rule"]) <= set(reach["active_rules"])


def test_a_pair_counts_once_per_rule(reach):
    for key in POPS:
        pop = reach[key]
        assert pop["pairs_with_risk_finding"] <= sum(pop["risk_pairs_by_rule"].values())
        for rid, n in pop["risk_pairs_by_rule"].items():
            # every counted pair has at least one directional finding
            assert pop["risk_findings_by_rule"][rid] >= n


def test_risk_and_intended_are_separate_and_cover_every_firing(reach):
    for key in POPS:
        pop = reach[key]
        assert pop["pairs_with_any_finding"] <= (pop["pairs_with_risk_finding"]
                                                 + pop["pairs_with_intended_effect_finding"])
        assert pop["pairs_with_intended_effect_finding"] == len(pop["intended_effect_pairs"])


def test_concordance_report_states_its_caveat_first(reach):
    from ddi.reasoning.reach import CONCORDANCE_CAVEAT, render_concordance
    md = render_concordance(reach)
    assert CONCORDANCE_CAVEAT in md.split("## Headline")[0]
    assert "not accuracy" in CONCORDANCE_CAVEAT and "gold standard" in CONCORDANCE_CAVEAT


def test_rendered_report_separates_the_populations(reach):
    from ddi.reasoning.reach import render
    md = render(reach)
    assert md.index("## Path B — undocumented") < md.index("## Path A — documented")
    assert "Not a reach." in md and "r2_ddinter_concordance.md" in md
    assert "never toward the risk totals" in md
