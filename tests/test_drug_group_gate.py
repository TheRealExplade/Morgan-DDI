"""Each evidence-gate check, tested on its own, plus the properties the mode relies on."""

import json

import pytest

from ddi import phrases
from ddi.drug_groups.gate import ELIGIBLE, EXCLUDED, POLICY, UNCERTAIN, Gate, summarise


@pytest.fixture(scope="module")
def gate():
    return Gate()


def predicted(name="meclizine", group="herg", probability=.81, status="accepted", threshold=.65):
    return {"kind": "predicted", "name": name, "group": group, "probability": probability,
            "status": status, "threshold": threshold, "drug_key": "dk_x", "similarity": .4}


def retrieved(name="apixaban", group="anticoagulant"):
    return {"kind": "retrieved", "name": name, "group": group, "drug_key": "dk_y",
            "source": "FDA label"}


# ------------------------------------------------------------------ individual checks

def test_gate1_excludes_a_class_with_no_validated_threshold(gate):
    assert gate.assess(predicted(threshold=None))["outcome"] == EXCLUDED
    assert gate.threshold_and_release(predicted(status="release_gate_withheld"))["check"] == "GATE-1"
    assert gate.threshold_and_release(retrieved()) is None


def test_gate2_separates_outside_domain_from_below_threshold(gate):
    reasons = {}
    for status in ("outside_domain", "below_threshold", "seen_in_development"):
        hit = gate.applicability(predicted(status=status, probability=None if status == "outside_domain" else .4))
        assert hit["outcome"] == EXCLUDED
        reasons[status] = hit["reason"]
    # The three are distinct statements and must not collapse into one message.
    assert len(set(reasons.values())) == 3
    assert gate.applicability(predicted()) is None


def test_gate3_withholds_predicted_sert_but_never_retrieved_sert(gate):
    assert gate.assess(predicted(name="tamoxifen", group="sert"))["outcome"] == EXCLUDED
    assert gate.route_reliability(predicted(group="sert"))["check"] == "GATE-3"
    # Improvement A is scoped to ML predictions: documented assay evidence still counts.
    assert gate.route_reliability(retrieved(name="fluoxetine", group="sert")) is None
    assert gate.assess(retrieved(name="fluoxetine", group="sert"))["outcome"] == ELIGIBLE
    # hERG predictions are unaffected.
    assert gate.route_reliability(predicted(group="herg")) is None


def test_gate4_excludes_a_premise_an_independent_assay_contradicts(gate):
    hit = gate.contradiction(predicted(name="chlorpheniramine", group="herg", probability=.747))
    assert hit["outcome"] == EXCLUDED and hit["url"].startswith("https://")
    assert gate.contradiction(predicted(name="hydroxyzine", group="herg"))["check"] == "GATE-4"
    assert gate.contradiction(predicted(name="meclizine", group="herg")) is None
    # A contradiction is about the model's call, so a retrieved premise is not touched here.
    assert gate.contradiction(retrieved(name="chlorpheniramine", group="herg")) is None


def test_gate5_excludes_excipients_and_microdoses_whatever_the_premise_kind(gate):
    for name in ("benzalkonium", "ioflupane I-123"):
        for premise in (predicted(name=name, group="herg"), retrieved(name=name, group="herg")):
            hit = gate.exposure_context(premise)
            assert hit["check"] == "GATE-5" and hit["outcome"] == EXCLUDED, name


def test_gate6_flags_topical_and_inhaled_for_review_rather_than_excluding_them(gate):
    for name in ("naphazoline", "cyclopentolate", "tetracaine", "levonordefrin", "revefenacin"):
        hit = gate.exposure_context(predicted(name=name, group="herg"))
        assert hit["check"] == "GATE-6" and hit["outcome"] == UNCERTAIN, name
    # The requirement this encodes: an unknown exposure must not be treated as an exclusion.
    assert gate.assess(predicted(name="naphazoline", group="herg"))["outcome"] == UNCERTAIN


def test_gate7_never_permits_a_pair_level_claim(gate):
    rules = json.loads(open("config/drug_group_rules.v1.json", encoding="utf-8").read())["rules"]
    for rule in rules:
        scope = gate.rule_scope(rule)
        assert scope["pair_level_claim_permitted"] is False, rule["id"]
        assert scope["evidence_scope"] == "class_level_hypothesis"


# ------------------------------------------------------------------ composition properties

def test_a_clean_predicted_herg_premise_stays_eligible(gate):
    decision = gate.assess(predicted())
    assert decision["outcome"] == ELIGIBLE and decision["checks"] == []
    assert decision["probability"] == .81


def test_partition_keeps_every_premise_and_only_eligible_ones_match_rules(gate):
    active = {"herg": predicted(), "sert": predicted(name="tamoxifen", group="sert"),
              "anticoagulant": retrieved()}
    active["x"] = predicted(name="naphazoline", group="herg")
    eligible, uncertain, excluded, decisions = gate.partition(active)
    assert set(eligible) == {"herg", "anticoagulant"}
    assert set(uncertain) == {"x"} and set(excluded) == {"sert"}
    # Nothing is lost: the three buckets partition the input exactly.
    assert len(eligible) + len(uncertain) + len(excluded) == len(active) == len(decisions)


def test_worst_outcome_wins_when_several_checks_fire(gate):
    # Topical (uncertain) and contradicted (excluded) together must resolve to excluded.
    premise = predicted(name="chlorpheniramine", group="herg")
    assert gate.assess(premise)["outcome"] == EXCLUDED
    both = gate.assess(predicted(name="benzalkonium", group="sert"))
    assert both["outcome"] == EXCLUDED
    assert {h["check"] for h in both["checks"]} == {"GATE-3", "GATE-5"}


def test_gate_is_deterministic_and_order_independent(gate):
    premises = [predicted(), predicted(name="tamoxifen", group="sert"),
                predicted(name="naphazoline", group="herg"), retrieved()]
    first = [gate.assess(p) for p in premises]
    assert [gate.assess(p) for p in reversed(premises)][::-1] == first
    assert [gate.assess(p) for p in premises] == first


def test_summary_separates_non_overlapping_outcomes_from_overlapping_flags(gate):
    decisions = [gate.assess(p) for p in (
        predicted(), predicted(name="tamoxifen", group="sert"),
        predicted(name="benzalkonium", group="sert"), predicted(name="naphazoline", group="herg"))]
    out = summarise(decisions)
    assert sum(out["outcomes_non_overlapping"].values()) == 4
    # benzalkonium+sert trips two checks, so the flag tally exceeds the candidate count.
    assert sum(out["check_flags_overlapping"].values()) > out["outcomes_non_overlapping"][EXCLUDED]


def test_policy_text_that_reaches_output_passes_the_phrase_guard():
    assert phrases.forbidden_hits(POLICY.read_text(encoding="utf-8")) == []


def test_every_declared_check_is_implemented_and_documented(gate):
    declared = {c["id"] for c in gate.policy["checks"]}
    assert declared == {"GATE-1", "GATE-2", "GATE-3", "GATE-4", "GATE-5", "GATE-6", "GATE-7"}
    for check in gate.policy["checks"]:
        assert check["basis"].strip() and check["question"].strip()
        assert check["outcome_when_failing"] in {EXCLUDED, UNCERTAIN}
        assert check["applies_to"] in {"predicted", "retrieved", "both", "rule"}
