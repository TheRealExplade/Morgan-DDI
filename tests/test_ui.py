"""Web endpoint and read-only checks against the real CLI and matcher."""

import json
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy.exc import OperationalError
from typer.testing import CliRunner

from ddi import cli, phrases
from ddi.contracts.records import Claim, DocumentedInteraction, PropertyClaim, Provenance
from ddi.data.cache import Fetcher, Response
from ddi.data.registry import Registry
from ddi.data.store import Store
from ddi.report.render import sourced
from scripts.demo import CASES
from ui import ladder, p2panel
from ui.readonly import ReadOnlyStore, ViewerCache
from ui.server import create_app, guard_view

DATA = Path(__file__).with_name("data")
DATE = date(2026, 11, 20)
SOURCE = Provenance(kind="retrieved", source="FDA:examples", as_of=DATE)
PAIR = ("warfarin", "fluconazole")


@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    path = tmp_path_factory.mktemp("viewer") / "ddi.sqlite"
    store = Store(f"sqlite:///{path}")
    registry = Registry(Fetcher(ViewerCache(DATA / "http_cache"), None))
    by_name = {}
    for name in (*PAIR, "apixaban", "amoxicillin"):
        drug = registry.resolve(name)
        assert drug.identity_status == "verified"
        by_name[name] = drug.drug_key
        store.put_drug(drug)
        store.put_synonym(name, drug.drug_key)
    store.register_source("DDInter2", version="2.0", as_of=DATE, url=None, license=None)
    store.add_source_drugs("DDInter2", by_name.values())
    store.register_source("FDA:examples", version=None, as_of=DATE, url=None, license=None,
                          kind="properties")
    keys = tuple(sorted(by_name[name] for name in PAIR))
    store.put_interaction(DocumentedInteraction(
        pair_key=keys, status="documented", description=None, mechanism_text="metabolism",
        severity_text="Major", management_text=None, sources_searched=["DDInter2"],
        provenance=[Provenance(kind="retrieved", source="DDInter2:viewer-fixture", as_of=DATE)]))
    store.put_claims(by_name["warfarin"], [PropertyClaim(
        field="cyp_substrate", value="CYP2C9", strength="moderate", provenance=SOURCE)])
    store.put_claims(by_name["fluconazole"], [PropertyClaim(
        field="cyp_inhibitor", value="CYP2C9", strength="strong", provenance=SOURCE)])
    store.engine.dispose()
    svc = cli.Services(ReadOnlyStore(path), registry)
    yield svc, keys
    svc.store.engine.dispose()


@pytest.fixture
def client(sample):
    svc, _ = sample
    app = create_app(svc, score=lambda keys: {"pair_key": list(keys), "rows": []})
    app.testing = True
    return app.test_client()


def check(client, names, mode="pair"):
    return client.post("/api/check", json={"mode": mode, "names": list(names)})


def test_page_and_demo_presets(client):
    page = client.get("/")
    assert page.status_code == 200
    assert page.mimetype == "text/html"
    assert page.headers["Cache-Control"] == "no-store"
    html = page.get_data(as_text=True)
    assert cli.PROTOTYPE in html
    assert "List mode" in html and "Statistical model score (research only)" in html
    assert "innerHTML" not in html
    assert not phrases.forbidden_hits(html)

    result = client.get("/api/demo")
    assert result.status_code == 200
    presets = result.json["presets"]
    assert [p["names"] for p in presets] == [[case.a, case.b] for case in CASES]
    assert presets[1]["label"] == "The case the system exists for"
    assert presets[5]["label"] == "Intended therapy"
    report = Path("reports/RESULTS.md").read_text(encoding="utf-8")
    assert result.json["model"]["result"] == p2panel.MEASURED
    assert p2panel.MEASURED in " ".join(report.split())


def test_pair_rendering_matches_cli_json(client, sample):
    svc, _ = sample
    with patch.object(cli, "services_factory", return_value=svc):
        run = CliRunner().invoke(cli.app, ["check", "--json", "--", *PAIR], catch_exceptions=False)
    assert run.exit_code == 0
    cli_pair = json.loads(run.stdout)["pairs"][0]
    documented, rules = cli_pair["sections"]

    result = check(client, PAIR)
    assert result.status_code == 200
    assert result.json["model"]["result"] == p2panel.MEASURED
    view = result.json["pairs"][0]
    rendered = view["ladder"]
    assert rendered["pair_key"] == cli_pair["pair_key"]
    assert view["cell"]["best_tier"] == documented["tier"] == 1
    assert rendered["lookup"]["records"][0]["source"] == "DDInter2:viewer-fixture"
    assert rendered["lookup"]["severity_text"] == "Major"
    assert rendered["lookup"]["records"][0]["as_of"] == str(DATE)
    raw = rules["record"]["findings"]
    claims = [c for c in rules["record"]["reconciled"]["claims"] if c["mechanism"]]
    assert [(f["tier"], f["rule_id"], f["citation"]) for f in rendered["findings"]] == [
        (rules["tier"], f["rule_id"], f["citation"]) for f in raw]
    assert [f["claim_sentence"] for f in rendered["findings"]] == [
        sourced(Claim.model_validate(c)) for c in claims]
    assert rendered["drugs"][0]["rows"][0]["source"] == SOURCE.source
    assert rendered["drugs"][0]["rows"][0]["as_of"] == str(DATE)
    guard_view(result.json)


def test_list_checks_each_pair_and_keeps_the_partial_trace(client):
    result = check(client, [*PAIR, "apixaban"], "list")
    assert result.status_code == 200
    assert result.json["coverage"]["pairs_analysed"] == 3
    views = {tuple(pair["cell"]["names"]): pair for pair in result.json["pairs"]}
    assert set(views) == {PAIR, ("warfarin", "apixaban"), ("fluconazole", "apixaban")}
    cell, rendered = (views["fluconazole", "apixaban"][k] for k in ("cell", "ladder"))
    assert not cell["derived"] and cell["best_tier"] is None
    assert "uncharacterised" in rendered["drugs"][1]["gap"]
    assert phrases.no_record(["DDInter2"]) in rendered["lookup"]["lines"]
    assert "R-007" in rendered["trace"]["groups"]["partial"]
    r007 = next(r for r in rendered["trace"]["rules"] if r["rule_id"] == "R-007")
    partial = next(d for d in r007["directions"] if d["outcome"] == "partial")
    assert any(not p["candidates"] for p in partial["premises"])
    states = rendered["three_states"]["states"]
    assert [s["n"] for s in states if s["applies"]] == [2]
    assert all(s["reason"] for s in states if not s["applies"])
    guard_view(result.json)


def test_refused_identity_and_duplicate_follow_cli(client):
    refused = check(client, [*PAIR, "levo"], "list").json
    assert refused["exit_code"] == cli.EXIT_AMBIGUOUS
    assert refused["coverage"]["analysed"] == "partial"
    assert refused["coverage"]["pairs_analysed"] == 1
    assert refused["identities"][2]["refusal"]
    duplicate = check(client, ["warfarin", "warfarin"]).json
    assert duplicate["exit_code"] == cli.EXIT_SAME_DRUG and not duplicate["pairs"]


@pytest.mark.parametrize("body", [
    {"mode": "pair", "names": ["warfarin"]},
    {"mode": "list", "names": ["warfarin"] * 9},
    {"mode": "list", "names": ["warfarin", "fluconazole", 1]},
    {"mode": "pair", "names": ["warfarin", " "]},
    {"mode": ["pair"], "names": list(PAIR)},
])
def test_check_rejects_invalid_input(client, body):
    assert client.post("/api/check", json=body).status_code == 400


def test_score_endpoint_is_separate(client, sample):
    _, keys = sample
    score = client.post("/api/score", json={"pair_key": list(reversed(keys))})
    assert score.status_code == 200
    assert score.json == {"pair_key": list(keys), "rows": []}
    bad = client.post("/api/score", json={"pair_key": [keys[0], "dk_unresolved_unknown"]})
    assert bad.status_code == 400


def test_read_only_store_and_cache(sample, tmp_path):
    svc, _ = sample
    with svc.store.engine.begin() as conn:
        with pytest.raises(OperationalError, match="readonly"):
            conn.exec_driver_sql("CREATE TABLE write_probe (id INTEGER)")
    cache_dir = tmp_path / "cache"
    cache = ViewerCache(cache_dir)
    response = Response("https://example.invalid/query", 200, "{}", DATE)
    cache.put(response)
    assert cache.get(response.url) == response
    assert not cache_dir.exists()


@pytest.mark.parametrize("endpoint", ["/api/check", "/api/score"])
def test_forbidden_phrase_cannot_reach_the_page(sample, monkeypatch, endpoint):
    svc, keys = sample
    view = ladder.pair_ladder

    def tainted(*args):
        return view(*args) | {"summary": "No interaction expected"}

    monkeypatch.setattr(ladder, "pair_ladder", tainted)
    app = create_app(svc, score=lambda keys: {"rows": [{"phrase": "No known risk"}]})
    client = app.test_client()
    payload = {"mode": "pair", "names": list(PAIR), "pair_key": list(keys)}
    result = client.post(endpoint, json=payload)
    assert result.status_code == 500
    assert not phrases.forbidden_hits(result.get_data(as_text=True))
