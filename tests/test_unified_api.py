"""Flask endpoints, input validation, read-only safety and the claims the UI must never make."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from ddi import phrases
from webapp.config import Config

CONFIG = Config()


def _populated(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        with sqlite3.connect("file:%s?mode=ro" % path.as_posix(), uri=True) as con:
            return con.execute("select count(*) from drugs").fetchone()[0] > 0
    except sqlite3.Error:
        return False


needs_store = pytest.mark.skipif(
    not _populated(CONFIG.store) or bool(CONFIG.missing()),
    reason="needs the populated read-only store and the configured model artifacts")


@pytest.fixture(scope="module")
def client():
    CONFIG.apply_environment()
    from webapp.app import create_app
    app = create_app(CONFIG)
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def analyse(client, drugs):
    response = client.post("/api/analyse", json={"drugs": drugs})
    return response.status_code, response.get_json()


# ------------------------------------------------------------------ plumbing

@needs_store
def test_health_reports_read_only_and_no_missing_artifacts(client):
    status, body = client.get("/api/health").status_code, client.get("/api/health").get_json()
    assert status == 200 and body["ok"] is True
    assert body["missing_artifacts"] == []
    assert "read-only" in body["store_mode"]


@needs_store
def test_index_and_presets_served(client):
    page = client.get("/")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert "Research prototype" in html and "not for clinical use" in html
    assert "Analyze" in html
    presets = client.get("/api/presets").get_json()
    assert len(presets) >= 6
    assert all(len(p["drugs"]) >= 2 for p in presets)


@needs_store
def test_there_are_no_write_endpoints(client):
    """Nothing may mutate the store.

    Both POSTs are read-only: they take a drug list in the body because it does not belong
    in a URL, and neither writes anything. `/api/explore` re-runs the mechanistic route over
    the same read-only store and model artifacts. The guarantee itself is enforced by SQLite
    in `test_the_store_really_refuses_writes`; this stays an exact set so that a genuinely
    new write endpoint still has to be justified here.
    """
    from webapp.app import create_app
    app = create_app(CONFIG)
    posts = {r.rule for r in app.url_map.iter_rules() if "POST" in r.methods}
    assert posts == {"/api/analyse", "/api/explore"}
    assert not any(m in r.methods for r in app.url_map.iter_rules()
                   for m in ("PUT", "PATCH", "DELETE"))


@needs_store
def test_the_store_really_refuses_writes():
    """SQLite itself refuses, not a convention in our code."""
    from ui.readonly import ReadOnlyStore
    store = ReadOnlyStore(CONFIG.store)
    with pytest.raises(Exception) as excinfo:
        with store.engine.connect() as con:
            con.exec_driver_sql("create table unified_probe (x int)")
    assert "readonly" in str(excinfo.value).lower()


def test_a_missing_store_is_never_created(tmp_path):
    """The app must not initialise a replacement database when the path is absent."""
    from ui.readonly import ReadOnlyStore
    absent = tmp_path / "nope.sqlite"
    with pytest.raises(FileNotFoundError):
        ReadOnlyStore(absent)
    assert not absent.exists()


# ------------------------------------------------------------------ input handling

@needs_store
@pytest.mark.parametrize("drugs,fragment", [
    ([], "at least two"),
    (["aspirin"], "at least two"),
    (["aspirin", "Aspirin"], "Duplicate"),
    (["a"] * 9, "At most"),
])
def test_input_validation_explains_the_problem(client, drugs, fragment):
    status, body = analyse(client, drugs)
    assert status == 400 and fragment in body["error"]


@needs_store
def test_a_bad_payload_is_rejected(client):
    assert client.post("/api/analyse", json={"drugs": "midazolam"}).status_code == 400
    assert client.post("/api/analyse", json={}).status_code == 400


@needs_store
def test_unknown_names_are_reported_not_invented(client):
    status, body = analyse(client, ["econazole", "triazolam", "zzzznotarealdrug"])
    assert status == 200
    refused = [u for u in body["unresolved"] if u["input"] == "zzzznotarealdrug"]
    assert refused and refused[0]["status"] == "not_in_offline_registry"
    assert len(body["pairs"]) == 1, "the resolvable pair must still be analysed"


# ------------------------------------------------------------------ result semantics

@pytest.fixture(scope="module")
def six(client):
    if not _populated(CONFIG.store) or CONFIG.missing():
        pytest.skip("needs the populated read-only store")
    status, body = analyse(client, ["fluoxetine", "imipramine", "apixaban", "caffeine",
                                    "ondansetron", "meclizine"])
    assert status == 200
    return body


@needs_store
def test_fifteen_pairs_and_ten_trace_steps(six):
    assert len(six["pairs"]) == 15
    assert all(len(p["trace"]) == 10 for p in six["pairs"])
    assert [e["step"] for e in six["pairs"][0]["trace"]] == list(range(1, 11))


@needs_store
def test_no_combined_interaction_probability_anywhere(six):
    """The one number this project must never produce."""
    banned = {"combined_probability", "overall_probability", "risk_score", "ddi_probability",
              "interaction_probability", "severity_score", "combined_score", "final_score"}

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                assert key not in banned, key
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(six)


@needs_store
def test_every_count_carries_the_statement_it_measures(six):
    values, labels = six["counts"]["values"], six["counts"]["labels"]
    assert set(values) <= set(labels)
    for key in values:
        assert labels[key] and not labels[key].lower().startswith("interaction")
    # A count of pairs is never a count of confirmed interactions.
    assert "documented" in labels["documented"].lower() or "record" in labels["documented"].lower()


@needs_store
def test_subsystem_roles_are_declared_including_the_disabled_and_evaluation_only(six):
    statuses = {s["name"]: s for s in six["subsystems"]}
    assert statuses["drug-groups-sert"]["status"] == "disabled_for_candidate_generation"
    assert statuses["cyp3a-substrate"]["status"] == "evaluation_only"
    note = statuses["drug-groups-sert"]["note"]
    assert "GATE-3" in note or "specificity" in note
    for entry in six["subsystems"]:
        assert entry["role"] and entry["note"]


@needs_store
def test_predicted_and_retrieved_premises_stay_distinguishable(six):
    kinds = {p["kind"] for pair in six["pairs"] for c in pair["group_candidates"]
             for p in c["premises"]}
    assert kinds <= {"predicted", "retrieved"}
    hypothesis = next((p for p in six["pairs"] if p["group_candidates"]), None)
    assert hypothesis is not None
    assert all(c["evidence_scope"] == "class_level_hypothesis"
               for c in hypothesis["group_candidates"])


@needs_store
def test_a_withheld_candidate_keeps_the_v1_finding_and_the_reason(six):
    withheld = [p for p in six["pairs"] if "group_withheld" in p["evidence_classes"]]
    assert withheld, "the six-drug preset must contain a withheld candidate"
    for pair in withheld:
        assert pair["group_candidates_v1"], "the v1 candidate must remain visible"
        gate = pair["group_gate"]
        assert gate["excluded_premises"]
        assert gate["candidates_withheld_by_gate"] >= 1


@needs_store
def test_an_insufficient_pair_is_never_called_safe(six):
    quiet = [p for p in six["pairs"] if p["headline"] == "insufficient_evidence"]
    assert quiet
    for pair in quiet:
        text = " ".join(pair["summary"] + pair["limitations"]).lower()
        assert "safe" not in text
        assert "not a finding" in text or "coverage" in text


@needs_store
def test_the_whole_response_passes_the_projects_phrase_guard(six):
    assert phrases.forbidden_hits(json.dumps(six)) == []


@needs_store
@pytest.mark.parametrize("preset_id", [p["id"] for p in __import__(
    "webapp.presets", fromlist=["PRESETS"]).PRESETS])
def test_every_preset_behaves_as_its_description_claims(client, preset_id):
    """A preset may only claim what a live run actually produces."""
    from webapp.presets import PRESETS
    preset = next(p for p in PRESETS if p["id"] == preset_id)
    status, body = analyse(client, preset["drugs"])
    assert status == 200, preset_id
    assert len(body["pairs"]) == len(preset["drugs"]) * (len(preset["drugs"]) - 1) // 2
    observed = {c for pair in body["pairs"] for c in pair["evidence_classes"]}
    for expected in preset["expect"]:
        assert expected in observed, (preset_id, expected, sorted(observed))
    assert preset["shows"].strip()


@needs_store
def test_evaluation_bundle_labels_every_task(client):
    bundle = client.get("/api/evaluation").get_json()
    for key in ("p1", "groups", "p2"):
        assert bundle[key]["task"], key
        assert "not DDI prediction accuracy" in bundle[key]["not_ddi"]
    assert bundle["groups"]["per_class"], "six-label table must be present"
    assert len(bundle["groups"]["per_class"]) == 6
    assert bundle["candidates"]["available"] is True
    assert bundle["substrate"]["live_inference"] is False
