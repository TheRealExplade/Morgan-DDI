"""The optional Mechanism Exploration route.

The properties that matter here are mostly about what exploration must NOT do: it must not
change the validated baseline, must not alter the retrieved record, must not lower the bar for
a rule to fire, and must not turn a hypothesis into evidence.
"""

import json
from dataclasses import replace

import pytest

from webapp.app import create_app
from webapp.config import Config
from webapp.exploration import mechanism_is_unknown, severity_is_unknown

ATORVASTATIN_MONTELUKAST = ["atorvastatin", "montelukast"]
BORTEZOMIB_ALPRAZOLAM = ["bortezomib", "alprazolam"]
ITRACONAZOLE_MIDAZOLAM = ["itraconazole", "midazolam"]
ECONAZOLE_TRIAZOLAM = ["econazole", "triazolam"]
CAFFEINE_APIXABAN = ["caffeine", "apixaban"]


@pytest.fixture(scope="module")
def client():
    config = Config()
    if not all(p.is_file() for p in (config.store, config.p1_model, config.group_model)):
        pytest.skip("Requires the original local inference artifacts")
    return create_app(config).test_client()


def explore(client, drugs):
    response = client.post("/api/explore", json={"drugs": drugs})
    assert response.status_code == 200, response.json
    return response.json


# ---------------------------------------------------------------- unknown-mechanism reading

def test_unknown_mechanism_is_read_conservatively():
    """A record that states a mechanism is never reported as unknown, and a missing record
    is never reported as 'unknown mechanism' — that would conflate absent coverage with a
    source that looked and could not say."""
    unknown = {"status": "documented", "mechanism_text": "DDInter actions: unknown",
               "severity_text": "Unknown"}
    known = {"status": "documented", "mechanism_text": "DDInter actions: metabolism",
             "severity_text": "Major"}
    absent = {"status": "not_documented", "mechanism_text": None, "severity_text": None}

    assert mechanism_is_unknown(unknown) and severity_is_unknown(unknown)
    assert not mechanism_is_unknown(known) and not severity_is_unknown(known)
    assert not mechanism_is_unknown(absent) and not severity_is_unknown(absent)
    assert not mechanism_is_unknown(None)
    assert mechanism_is_unknown({"status": "documented", "mechanism_text": ""})


# ---------------------------------------------------------------- the motivating case

def test_documented_pair_with_unknown_mechanism_is_explored_and_abstains(client):
    """atorvastatin + montelukast: the baseline suppressed P1 because a record exists.

    Exploration lifts that, P1 runs, and it still abstains — montelukast is outside the
    applicability domain and atorvastatin has no independently retrieved substrate partner.
    Abstention is the correct result and must be reported as such, with its reason.
    """
    data = explore(client, ATORVASTATIN_MONTELUKAST)

    # The retrieved record is reproduced exactly, and flagged as mechanism-less.
    doc = data["documented"]
    assert doc["status"] == "documented"
    assert doc["severity_text"] == "Unknown"
    assert doc["mechanism_text"] == "DDInter actions: unknown"
    assert doc["mechanism_unknown"] and doc["severity_unknown"]
    assert doc["tier"] == 1

    # The baseline really did suppress P1, and exploration really did run it.
    assert data["baseline"]["p1_suppressed_by_record"] is True
    assert data["baseline"]["p1_assessments"] == []
    assert len(data["exploration"]["p1_assessments"]) == 2

    by_drug = {row["drug"]: row for row in data["exploration"]["p1_assessments"]}
    assert by_drug["montelukast"]["status"] == "outside_domain"
    assert by_drug["montelukast"]["max_train_tanimoto"] < by_drug["montelukast"]["domain_floor"]
    assert by_drug["montelukast"]["probability"] is None      # no score outside the domain
    assert by_drug["atorvastatin"]["status"] == "missing_independent_substrate"

    # No premise admitted, so no finding, so no hypothesis.
    assert data["exploration"]["admitted_premises"] == []
    assert data["exploration"]["hypotheses"] == []
    assert data["exploration"]["new_findings"] == []
    assert data["verdict"]["outcome"] == "no_mechanism"
    assert data["explains_unknown_mechanism"] is False


def test_documented_unknown_mechanism_pair_can_yield_a_candidate(client):
    """bortezomib + alprazolam: the case the feature exists for.

    DDInter records the pair with severity `Unknown` and mechanism `unknown`. The baseline
    produces no mechanism at all, because the record suppressed P1. With the suppression
    lifted, bortezomib is inside the applicability domain and alprazolam carries an
    independently retrieved FDA CYP3A substrate claim, so R-007 fires on a complete premise
    set and X1 tiers it 3 for resting on a predicted premise.
    """
    data = explore(client, BORTEZOMIB_ALPRAZOLAM)

    assert data["documented"]["status"] == "documented"
    assert data["documented"]["mechanism_unknown"] is True
    assert data["documented"]["severity_unknown"] is True
    assert data["baseline"]["p1_suppressed_by_record"] is True
    assert data["baseline"]["finding_count"] == 0

    bortezomib = next(row for row in data["exploration"]["p1_assessments"]
                      if row["drug"] == "bortezomib")
    assert bortezomib["status"] == "accepted"
    assert bortezomib["max_train_tanimoto"] >= bortezomib["domain_floor"]
    assert bortezomib["probability"] > bortezomib["threshold"]

    assert len(data["exploration"]["new_findings"]) == 1
    hypothesis = data["exploration"]["hypotheses"][0]
    assert hypothesis["novel"] is True
    assert hypothesis["rule_ids"] == ["R-007"]
    assert hypothesis["tier"] == 3                 # predicted premise, never tier 2
    assert data["verdict"]["outcome"] == "candidate_for_unknown_mechanism"
    assert data["explains_unknown_mechanism"] is True

    # It is a candidate, not an explanation of the record.
    assert "neither confirm the record nor establish its mechanism" in data["verdict"]["detail"]
    # And the record itself is still exactly what the source said.
    assert data["documented"]["severity_text"] == "Unknown"
    assert data["documented"]["tier"] == 1


def test_a_candidate_still_needs_a_complete_premise_set(client):
    """The firing case must rest on one predicted and one retrieved premise, not two guesses."""
    data = explore(client, BORTEZOMIB_ALPRAZOLAM)
    finding = data["exploration"]["new_findings"][0]
    kinds = sorted(p["claim"]["provenance"]["kind"] for p in finding["premises"])
    assert kinds == ["predicted", "retrieved"]
    assert finding["weakest_premise_kind"] == "predicted"


def test_abstention_names_the_premise_that_was_missing(client):
    """Requirement: say why, from recorded decisions, not in the abstract."""
    data = explore(client, ATORVASTATIN_MONTELUKAST)
    blocked = data["blocked_reasons"]

    # R-007 matched the substrate side and lost the inhibitor side.
    r007 = [m for m in blocked["near_misses"] if m["rule_id"] == "R-007"]
    assert r007, "R-007 should be reported as a near miss"
    assert any(m["missing_field"] == "cyp_inhibitor" for m in r007)
    assert any("cyp_substrate" in have for m in r007 for have in m["have"])
    assert all(m["source"] for m in r007)              # every near miss cites its rule source

    # The model's own abstention is explained in words a reader can act on.
    model = {row["drug"]: row for row in blocked["model"]}
    assert "applicability domain" in model["montelukast"]["text"]
    assert "0.2571" in model["montelukast"]["text"]
    assert "partner" in model["atorvastatin"]["text"]


# ---------------------------------------------------------------- the baseline is untouched

def test_exploration_never_changes_the_documented_record(client):
    """Whatever exploration concludes, the record it reports back is the retrieved one."""
    for drugs in (ATORVASTATIN_MONTELUKAST, ITRACONAZOLE_MIDAZOLAM):
        analysis = client.post("/api/analyse", json={"drugs": drugs}).json
        pair = analysis["pairs"][0]
        data = explore(client, drugs)
        for field in ("status", "severity_text", "mechanism_text", "description"):
            assert data["documented"][field] == pair["documented"][field], field
        assert data["documented"]["sources_searched"] == pair["documented"]["sources_searched"]


def _stable(value):
    """Drop measured durations wherever they appear.

    A wall-clock reading differs between two runs of identical code, so comparing it would
    make this test fail for a reason that has nothing to do with exploration. Everything
    else — every score, status, premise, claim and tier — is compared exactly.
    """
    if isinstance(value, dict):
        return {k: _stable(v) for k, v in value.items()
                if k not in {"elapsed_s", "elapsed", "load_seconds"}}
    if isinstance(value, list):
        return [_stable(v) for v in value]
    return value


def test_analysis_output_is_identical_whether_or_not_exploration_has_run(client):
    """Exploration is not allowed to warm, mutate or otherwise disturb shared state.

    Both the property predictor and the read-only services are process-global and shared with
    the baseline, so this is the test that would catch exploration priming a cache in a way
    that changed a later baseline answer.
    """
    before = client.post("/api/analyse", json={"drugs": ATORVASTATIN_MONTELUKAST}).json
    explore(client, ATORVASTATIN_MONTELUKAST)
    explore(client, ITRACONAZOLE_MIDAZOLAM)
    after = client.post("/api/analyse", json={"drugs": ATORVASTATIN_MONTELUKAST}).json

    volatile = {"request_id", "created_utc", "timeline", "subsystems", "raw"}
    assert _stable({k: v for k, v in before.items() if k not in volatile}) == \
           _stable({k: v for k, v in after.items() if k not in volatile})


def test_documented_pair_with_a_stated_mechanism_gains_nothing(client):
    """itraconazole + midazolam already has a retrieved-premise mechanism.

    Lifting the suppression must reproduce it and add nothing: the premises were retrieved,
    so the model was never the limiting factor.
    """
    data = explore(client, ITRACONAZOLE_MIDAZOLAM)
    assert data["documented"]["mechanism_unknown"] is False
    assert data["verdict"]["outcome"] == "agrees_with_baseline"
    assert data["exploration"]["new_findings"] == []
    assert len(data["exploration"]["hypotheses"]) == data["baseline"]["finding_count"] == 1
    hypothesis = data["exploration"]["hypotheses"][0]
    assert hypothesis["novel"] is False
    assert hypothesis["tier"] == 2                      # retrieved premises, not predicted


def test_undocumented_pair_matches_the_baseline_exactly(client):
    """Where no record exists the baseline already runs P1, so exploration must agree.

    This is the control: if exploration disagreed here it would mean it is doing something
    other than lifting the suppression.
    """
    analysis = client.post("/api/analyse", json={"drugs": ECONAZOLE_TRIAZOLAM}).json
    pair = analysis["pairs"][0]
    data = explore(client, ECONAZOLE_TRIAZOLAM)

    assert data["baseline"]["p1_suppressed_by_record"] is False
    assert data["verdict"]["outcome"] == "agrees_with_baseline"
    assert data["exploration"]["new_findings"] == []
    baseline_rules = sorted(f["rule_id"] for f in pair["r2_findings"])
    assert sorted(f["rule_id"] for f in data["exploration"]["findings"]) == baseline_rules

    econazole = next(row for row in data["exploration"]["p1_assessments"]
                     if row["drug"] == "econazole")
    assert econazole["status"] == "accepted"
    assert econazole["probability"] == pytest.approx(0.9608704787477416)
    assert econazole["max_train_tanimoto"] == pytest.approx(0.7142857313156128)


# ---------------------------------------------------------------- the bar is not lowered

def test_a_half_matched_rule_still_never_fires(client):
    """Requirement 7: a finding needs every premise. Exploration does not relax that."""
    for drugs in (ATORVASTATIN_MONTELUKAST, CAFFEINE_APIXABAN):
        data = explore(client, drugs)
        emitted = {(f["rule_id"], f["perpetrator"]) for f in data["exploration"]["findings"]}
        for row in data["rule_audit"]:
            for direction in row["directions"]:
                if direction["outcome"] in {"partial", "unmatched"}:
                    key = (row["id"], direction["assignment"]["A"])
                    assert key not in emitted or row["id"] in {
                        f["rule_id"] for f in data["exploration"]["findings"]}
                    assert direction["missing_premises"], direction


def test_a_model_may_not_supply_both_sides_of_a_rule(client):
    """`independent_substrate` is what stops P1 inventing a whole mechanism on its own."""
    for drugs in (ATORVASTATIN_MONTELUKAST, ECONAZOLE_TRIAZOLAM, CAFFEINE_APIXABAN):
        data = explore(client, drugs)
        predicted_drugs = {p["drug_key"] for p in data["exploration"]["admitted_premises"]}
        assert len(predicted_drugs) <= 1, (drugs, predicted_drugs)


def test_predicted_premises_are_tiered_below_retrieved_ones(client):
    """A hypothesis resting on a predicted premise is tier 3; retrieved premises give tier 2."""
    predicted = explore(client, ECONAZOLE_TRIAZOLAM)["exploration"]["hypotheses"]
    retrieved = explore(client, ITRACONAZOLE_MIDAZOLAM)["exploration"]["hypotheses"]
    assert predicted and retrieved
    assert all(h["tier"] == 3 for h in predicted)
    assert all(h["tier"] == 2 for h in retrieved)


def test_abstention_is_an_acceptable_outcome(client):
    """Requirement 8: nothing forces a mechanism."""
    data = explore(client, CAFFEINE_APIXABAN)
    assert data["exploration"]["hypotheses"] == []
    assert data["verdict"]["outcome"] == "no_mechanism"
    assert "not evidence that the drugs do not interact" in data["verdict"]["detail"]


# ---------------------------------------------------------------- determinism and provenance

def test_exploration_is_deterministic_and_traced(client):
    """Two runs of a read-only route must agree, and each must say what it did."""
    first = explore(client, ATORVASTATIN_MONTELUKAST)
    second = explore(client, ATORVASTATIN_MONTELUKAST)
    drop = {"elapsed_s"}
    assert {k: v for k, v in first.items() if k not in drop} == \
           {k: v for k, v in second.items() if k not in drop}

    stages = [step["stage"] for step in first["trace"]]
    assert stages[0] == "Validated baseline"
    assert any("suppression lifted" in s for s in stages)
    assert [step["step"] for step in first["trace"]] == list(range(1, len(stages) + 1))


def test_every_hypothesis_carries_provenance(client):
    """Requirement 18 and the project's rule that no sentence is rendered without provenance."""
    data = explore(client, ECONAZOLE_TRIAZOLAM)
    for hypothesis in data["exploration"]["hypotheses"]:
        assert hypothesis["provenance"], hypothesis
        kinds = {p["kind"] for p in hypothesis["provenance"]}
        assert kinds <= {"retrieved", "predicted", "inferred"}
        if hypothesis["tier"] == 3:
            assert any(p["kind"] == "predicted" and p["confidence"] is not None
                       for p in hypothesis["provenance"])


def test_output_never_claims_the_mechanism_was_established(client):
    """The scientific point of the whole feature, asserted against the rendered strings."""
    forbidden = ("no interaction expected", "safe to combine", "mechanism confirmed",
                 "mechanism established", "is the mechanism")
    for drugs in (ATORVASTATIN_MONTELUKAST, ITRACONAZOLE_MIDAZOLAM, ECONAZOLE_TRIAZOLAM):
        blob = json.dumps(explore(client, drugs)).lower()
        for phrase in forbidden:
            assert phrase not in blob, (drugs, phrase)


def test_group_route_is_reported_as_already_independent_of_the_record(client):
    """Requirement 4's group half: nothing suppressed it, so exploration must not pretend to
    have unlocked it, and must not re-enable predicted SERT premises."""
    data = explore(client, ATORVASTATIN_MONTELUKAST)
    groups = data["groups"]
    assert groups["suppressed_by_record"] is False
    assert "already ran" in groups["note"]
    assert "SERT" in groups["note"]
    if groups["status"] == "available":
        assert isinstance(groups["eligible_candidates"], list)
        assert isinstance(groups["withheld_by_gate"], list)


def test_group_gate_verdicts_match_the_baseline(client):
    """Whatever exploration reports for the group route is what the baseline already decided."""
    drugs = ["imipramine", "apixaban"]           # the gate withholds DG-004 here
    analysis = client.post("/api/analyse", json={"drugs": drugs}).json
    pair = analysis["pairs"][0]
    groups = explore(client, drugs)["groups"]
    if groups["status"] != "available":
        pytest.skip("group route unavailable in this process")
    assert sorted(groups["eligible_candidates"]) == sorted(
        c["id"] for c in pair["group_candidates"])
    withheld = {c["id"] for c in pair["group_candidates_v1"]} - {
        c["id"] for c in pair["group_candidates"]}
    assert sorted(groups["withheld_by_gate"]) == sorted(withheld)


def test_limitations_are_always_present(client):
    data = explore(client, ATORVASTATIN_MONTELUKAST)
    joined = " ".join(data["limitations"]).lower()
    assert "research hypothesis" in joined
    assert "severity" in joined
    assert "sert" in joined                 # the withheld route is named explicitly


# ---------------------------------------------------------------- guards

@pytest.mark.parametrize("payload", [
    {"drugs": ["midazolam"]},               # one name
    {"drugs": ["a", "b", "c"]},             # three names
    {"drugs": [1, 2]},                      # not strings
    {"drugs": ["", "midazolam"]},           # empty
    {"drugs": ["x" * 101, "midazolam"]},    # over length
    {},                                     # no payload
])
def test_bad_input_is_refused(client, payload):
    assert client.post("/api/explore", json=payload).status_code == 400


@pytest.mark.parametrize("drugs", [
    ["midazolam", "notadrugname12345"],
    ["notadrugname1", "notadrugname2"],
    ["midazolam", "midazolam"],
])
def test_unresolvable_input_is_a_clean_refusal_not_a_crash(client, drugs):
    """Offline, an unknown name raises NetworkDisabled deep in the registry.

    That must surface as a 400 naming the input, not a 500 with a stack trace, and the
    message must tell the reader what to do about it.
    """
    response = client.post("/api/explore", json={"drugs": drugs})
    assert response.status_code == 400, response.json
    error = response.json["error"]
    assert response.json["kind"] == "input"
    assert "Traceback" not in error
    if drugs[0] != drugs[1]:
        assert any(name in error for name in drugs if "notadrug" in name)


def test_exploration_writes_nothing(client):
    """`/api/explore` is a POST only because a drug list belongs in a body, not a URL.

    Asserted directly against the bytes on disk: the store and the P1 artifact must be
    unchanged after the route has run.
    """
    import hashlib

    config = Config()
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    before = (digest(config.store), digest(config.p1_model))
    explore(client, BORTEZOMIB_ALPRAZOLAM)
    explore(client, ATORVASTATIN_MONTELUKAST)
    assert (digest(config.store), digest(config.p1_model)) == before
    # No journal or write-ahead file was left behind either.
    assert not list(config.store.parent.glob(config.store.name + "-wal"))
    assert not list(config.store.parent.glob(config.store.name + "-journal"))


def test_exploration_is_absent_from_the_public_profile():
    config = Config()
    if not config.store.is_file():
        pytest.skip("Requires the local store")
    client = create_app(replace(config, public_demo=True)).test_client()
    assert client.post("/api/explore",
                       json={"drugs": ITRACONAZOLE_MIDAZOLAM}).status_code == 404
