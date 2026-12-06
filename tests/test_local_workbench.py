"""Validate the new projections without replacing the existing inference checks."""

import base64
import sqlite3
from dataclasses import replace
from itertools import combinations

import pytest

from webapp.app import create_app
from webapp.config import Config


@pytest.fixture(scope="module")
def workbench():
    config = Config()
    if not all(p.is_file() for p in (config.store, config.p1_model, config.group_model)):
        pytest.skip("Requires the original local inference artifacts")
    return create_app(config).test_client()


def _store_has_stockley(client) -> bool:
    store = client.application.config.get("DDI_STORE") or Config().store
    with sqlite3.connect(f"file:{store}?mode=ro", uri=True) as db:
        return db.execute("select count(*) from property_claims "
                          "where prov_source like 'Stockley2010%'").fetchone()[0] > 0


def test_workbench_visualizes_the_runtime_outputs(workbench):
    names = ["econazole", "triazolam", "ondansetron", "meclizine"]
    response = workbench.post("/api/analyse", json={"drugs": names})
    assert response.status_code == 200
    data = response.json
    assert len(data["pairs"]) == len(data["similarities"]) == 6
    assert all(t["elapsed_s"] >= 0 for t in data["timeline"])
    drugs = {d["drug_key"]: d for d in data["drugs"]}
    for d in drugs.values():
        assert base64.b64decode(d["structure_png"]).startswith(b"\x89PNG\r\n\x1a\n")
        assert d["identity_route"] == "local SQLite identity index"
        assert {g["group"] for g in d["groups"]} >= {"sert", "maoa", "maob", "cox1", "cox2", "herg"}
    expected = {}
    for a, b in combinations(drugs, 2):
        aa, bb = [set(drugs[k]["fingerprint"]["set_bit_indices"]) for k in (a, b)]
        expected[tuple(sorted((a, b)))] = len(aa & bb) / len(aa | bb)
    assert {tuple(r["pair_key"]): r["tanimoto"] for r in data["similarities"]} == expected
    pair = next(p for p in data["pairs"] if set(p["names"]) == {"econazole", "triazolam"})
    r7 = next(r for r in pair["rule_audit"] if r["id"] == "R-007")
    matched = next(d for d in r7["directions"] if d["outcome"] == "emitted")
    assert matched["tiers"] == [3]
    assert matched["available"][0][0]["provenance"]["kind"] == "predicted"
    # P2 reads features from the store. The committed score was produced on a store that held the
    # Stockley's-derived claims; the book text is not in the repo, so a rebuilt store lacks them
    # and scores differently. Pin the exact score only where the inputs match.
    if _store_has_stockley(workbench):
        assert pair["p2"]["score"] == pytest.approx(0.16970387243735766)
    else:
        assert 0.0 <= pair["p2"]["score"] <= 1.0
    assert pair["p2"]["threshold"] == pytest.approx(0.25557011795543905)


def test_diagnostic_p1_stays_separate_from_pair_eligibility(workbench):
    response = workbench.post("/api/analyse", json={"drugs": ["itraconazole", "midazolam"]})
    assert response.status_code == 200
    pair = response.json["pairs"][0]
    assert pair["documented"]["status"] == "documented"
    assert pair["p1_assessments"] == []
    assert all(d["p1"] is None and d["p1_diagnostic"] is not None for d in response.json["drugs"])


def test_optional_models_fail_without_blocking_retrieval(tmp_path, monkeypatch):
    config = Config()
    if not config.store.is_file():
        pytest.skip("Requires the local store")
    app = create_app(replace(config, p1_model=tmp_path / "p1.joblib",
                             group_model=tmp_path / "groups.joblib", research_root=tmp_path))
    engine = app.config["ENGINE"]
    monkeypatch.setattr(engine.pairwise, "score", lambda _: {"status": "subsystem_unavailable"})
    response = app.test_client().post("/api/analyse", json={"drugs": ["itraconazole", "midazolam"]})
    assert response.status_code == 200
    assert response.json["pairs"][0]["documented"]["status"] == "documented"
    statuses = {r["name"]: r["status"] for r in response.json["subsystems"]}
    assert statuses["p1-diagnostic"] == statuses["drug-groups"] == statuses["human-pk-reference"] == "unavailable"
    assert not (tmp_path / "p1.joblib").exists()


def test_missing_or_empty_db_is_unhealthy_without_initialization(tmp_path):
    missing = tmp_path / "none.sqlite"
    client = create_app(replace(Config(), store=missing)).test_client()
    assert client.get("/api/health").status_code == 503
    assert not missing.exists()
    empty = tmp_path / "empty.sqlite"
    with sqlite3.connect(empty) as conn:
        conn.execute("CREATE TABLE drugs (drug_key TEXT PRIMARY KEY)")
    assert create_app(replace(Config(), store=empty)).test_client().get("/api/health").status_code == 503


def test_frozen_evaluation_and_replay_input(workbench):
    data = workbench.get("/api/evaluation").json
    assert [r["count"] for r in data["candidates"]["historical_breakdown"]] == [281, 21, 6, 23]
    assert data["p1"]["headline"]["auroc"] == pytest.approx(0.84492, abs=1e-5)
    assert data["p2"]["external"]["settings"]["S0"]["metrics"]["P2"]["auroc"] == pytest.approx(0.4941667)
    assert workbench.get("/api/local-replay?mode=substrate&drug=one").status_code == 400


def test_subsystem_catalogue_reports_every_route_and_its_status(workbench):
    """The architecture view must list every subsystem, including the silent ones."""
    data = workbench.get("/api/subsystems").json
    entries = {s["id"]: s for s in data["subsystems"]}
    # The routes a viewer is most likely to misread must each be present and correctly labelled.
    assert entries["p1"]["status"] == "live"
    assert entries["p2"]["status"] == "live"
    assert entries["sert"]["status"] == "disabled"
    assert entries["cyp3a-substrate"]["status"] == "evaluation_only"
    assert entries["p1-original"]["status"] == "historical"
    # Every entry carries the fields the audit requires, and a plain-language status meaning.
    for entry in data["subsystems"]:
        assert entry["status"] in data["status_meaning"]
        assert entry["status_meaning"]
        for field in ("purpose", "io", "method", "contribution", "limitation", "improvement",
                      "code", "stage"):
            assert entry[field], (entry["id"], field)
    # Pathway groupings may only name subsystems that exist.
    for group in data["pathways"].values():
        assert set(group["ids"]) <= set(entries)
    assert data["findings"] and data["limitations"] and data["recommendations"]


def test_subsystem_metrics_come_from_the_frozen_artifacts(workbench):
    """No metric in the catalogue may be a literal: each must equal the evaluation bundle."""
    catalogue = {s["id"]: s for s in workbench.get("/api/subsystems").json["subsystems"]}
    frozen = workbench.get("/api/evaluation").json
    value = lambda entry, label: next(  # noqa: E731
        m["value"] for m in catalogue[entry]["metrics"] if m["label"] == label)

    assert value("p1", "AUROC") == frozen["p1"]["headline"]["auroc"]
    assert value("p1", "Average precision") == frozen["p1"]["headline"]["auprc"]
    assert (value("groups", "Macro AP, selected models")
            == frozen["groups"]["aggregate"]["released_selection"]["macro_ap"])
    assert (value("groups", "Macro AP, Tanimoto nearest neighbour")
            == frozen["groups"]["aggregate"]["tanimoto_neighbour"]["macro_ap"])
    s0 = next(r for r in frozen["p2"]["comparisons"] if r["split"].endswith("S0"))
    assert value("p2", "Controlled AUROC, internal benchmark") == s0["controlled_p2"]["auroc"]
    assert value("p2", "Degree-control AUROC on the same rows") == s0["controlled_degree"]["auroc"]
    assert (value("p2", "AUROC, independent human-exposure panel")
            == frozen["p2"]["external"]["settings"]["S0"]["metrics"]["P2"]["auroc"])
    herg = next(r for r in frozen["groups"]["per_class"] if r["group"] == "herg")
    assert value("herg", "AUROC") == herg["auroc"]
    sert = next(r for r in frozen["groups"]["per_class"] if r["group"] == "sert")
    assert value("sert", "Specificity at the released cutoff") == sert["specificity"]
    # The P2 pair-level route must never be presented as a property model, or vice versa.
    assert catalogue["p2"]["task"] != catalogue["p1"]["task"]
    assert catalogue["p1"]["not_ddi"] and catalogue["p2"]["not_ddi"]


def test_subsystem_catalogue_is_absent_from_the_public_profile():
    """The deployment profile keeps its own surface; the catalogue is local-only."""
    config = Config()
    if not config.store.is_file():
        pytest.skip("Requires the local store")
    client = create_app(replace(config, public_demo=True)).test_client()
    assert client.get("/api/subsystems").status_code == 404
