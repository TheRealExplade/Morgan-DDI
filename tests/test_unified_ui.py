"""UI contract tests.

No browser automation is available in this environment, so instead of driving a page these
tests pin the contract a browser would exercise: the assets load, the tab panels the nav
targets exist, and **every field `app.js` reads is actually present in a real API response**.
That is the failure a click-through would catch — a renamed field rendering as "undefined".
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pytest

from webapp.config import Config

CONFIG = Config()
STATIC = Path(__file__).resolve().parent.parent / "webapp" / "static"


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


@pytest.fixture(scope="module")
def payload(client):
    if not _populated(CONFIG.store) or CONFIG.missing():
        pytest.skip("needs the populated read-only store")
    response = client.post("/api/analyse", json={
        "drugs": ["econazole", "triazolam", "ondansetron", "meclizine"]})
    assert response.status_code == 200
    return response.get_json()


# ------------------------------------------------------------------ assets and markup

@needs_store
def test_static_assets_are_served(client):
    for name in ("app.css", "app.js"):
        response = client.get("/static/" + name)
        assert response.status_code == 200
        assert len(response.get_data()) > 2000, name


@needs_store
def test_every_nav_tab_has_a_matching_panel(client):
    html = client.get("/").get_data(as_text=True)
    tabs = set(re.findall(r'data-tab="([a-z]+)"', html))
    panels = set(re.findall(r'id="tab-([a-z]+)"', html))
    assert tabs == panels
    # "architecture" is local-only: the public deployment profile omits both tab and panel,
    # which is covered by test_subsystem_catalogue_is_absent_from_the_public_profile.
    assert tabs == {"overview", "molecules", "models", "pairs", "trace", "sources",
                    "evaluation", "architecture"}


@needs_store
def test_the_page_carries_the_research_only_warning_and_the_input_controls(client):
    html = client.get("/").get_data(as_text=True)
    assert "not for clinical use" in html
    assert "never combined into one score" in html
    for element in ('id="drug-input"', 'id="analyse-btn"', 'id="chips"', 'class="btn ghost preset"'):
        assert element in html, element


def test_the_javascript_renders_no_severity_or_combined_score():
    source = (STATIC / "app.js").read_text(encoding="utf-8")
    # The browser must not compute anything epidemiological.
    for banned in ("combinedScore", "riskScore", "overallProbability", "severityScore"):
        assert banned not in source, banned
    # The only arithmetic helpers are formatters.
    assert "toFixed" in source
    assert "Math.max" not in source and "reduce((" not in source


# ------------------------------------------------------------------ the render contract

# Fields app.js reads. A rename on either side must fail a test, not render "undefined".
ANALYSIS_FIELDS = ("request_id", "created_utc", "schema_version", "counts", "subsystems",
                   "unresolved", "drugs", "pairs", "raw", "notices", "inputs")
DRUG_FIELDS = ("input_name", "resolved", "canonical_name", "drug_key", "inchikey", "smiles_std",
               "structure_status", "identity_status", "modality", "candidates",
               "identity_sources", "fingerprint", "descriptors", "p1", "groups",
               "group_scoring_status", "failure")
FINGERPRINT_FIELDS = ("type", "radius", "n_bits", "on_bits", "density", "set_bit_indices",
                      "preview", "preview_fold", "origin", "feature_version")
P1_FIELDS = ("drug_key", "status", "property", "field", "probability", "threshold",
             "max_train_tanimoto", "in_domain", "model_version", "training_source")
GROUP_ROW_FIELDS = ("group", "label", "training_target", "probability", "similarity", "threshold",
                    "model_status", "gate_outcome", "gate_checks", "retrieved", "retrieved_source")
PAIR_FIELDS = ("pair_key", "names", "documented", "baseline_sections", "r2_findings",
               "p1_assessments", "group_candidates", "group_candidates_v1", "group_gate", "p2",
               "contradictions", "limitations", "evidence_classes", "summary", "headline", "trace")
TRACE_FIELDS = ("step", "stage", "subsystem", "summary", "detail")
SUBSYSTEM_FIELDS = ("name", "version", "status", "role", "note", "error", "elapsed_s", "artifact")


@needs_store
def test_analysis_payload_matches_the_render_contract(payload):
    for field in ANALYSIS_FIELDS:
        assert field in payload, field
    assert set(payload["counts"]) == {"values", "labels"}
    assert set(payload["counts"]["values"]) <= set(payload["counts"]["labels"])
    for entry in payload["subsystems"]:
        for field in SUBSYSTEM_FIELDS:
            assert field in entry, field


@needs_store
def test_drug_payload_matches_the_render_contract(payload):
    assert payload["drugs"]
    for drug in payload["drugs"]:
        for field in DRUG_FIELDS:
            assert field in drug, field
        if drug["fingerprint"]:
            for field in FINGERPRINT_FIELDS:
                assert field in drug["fingerprint"], field
            assert drug["fingerprint"]["on_bits"] > 0
            assert len(drug["fingerprint"]["preview"]) > 0
        if drug["p1"]:
            for field in P1_FIELDS:
                assert field in drug["p1"], field
        for row in drug["groups"]:
            for field in GROUP_ROW_FIELDS:
                assert field in row, field


@needs_store
def test_pair_payload_matches_the_render_contract(payload):
    assert payload["pairs"]
    for pair in payload["pairs"]:
        for field in PAIR_FIELDS:
            assert field in pair, field
        assert len(pair["trace"]) == 10
        for event in pair["trace"]:
            for field in TRACE_FIELDS:
                assert field in event, field
        if pair["documented"]:
            assert "status" in pair["documented"]
            assert "sources_searched" in pair["documented"]
        for candidate in pair["group_candidates"]:
            for field in ("id", "mechanism", "hypothesis", "premises", "evidence_scope",
                          "evidence_strength", "qualifiers", "source", "url"):
                assert field in candidate, field
        if pair["group_gate"]:
            for field in ("excluded_premises", "uncertain_premises",
                          "candidates_withheld_by_gate", "note"):
                assert field in pair["group_gate"], field


@needs_store
def test_sources_tab_has_the_source_table_it_renders(payload):
    sources = payload["raw"]["check"]["output"]["sources"]
    assert sources
    for source in sources:
        for field in ("source", "kind", "license"):
            assert field in source, field


@needs_store
def test_r2_findings_carry_what_the_pair_card_draws(payload):
    findings = [f for p in payload["pairs"] for f in p["r2_findings"]]
    assert findings, "econazole + triazolam must produce an R2 finding"
    for finding in findings:
        for field in ("rule_id", "mechanism", "perpetrator", "victim", "premises", "citation",
                      "exceptions", "weakest_premise_kind"):
            assert field in finding, field
        for premise in finding["premises"]:
            assert "statement" in premise and "claim" in premise


@needs_store
def test_evaluation_payload_matches_the_render_contract(client):
    bundle = client.get("/api/evaluation").get_json()
    for row in bundle["groups"]["per_class"]:
        for field in ("label", "family", "research_gate", "positives", "negatives", "prevalence",
                      "auroc", "auprc", "threshold", "precision", "recall", "specificity", "f1",
                      "domain_coverage", "emitted", "abstention", "neighbour_auprc",
                      "released_minus_neighbour"):
            assert field in row, field
    assert bundle["groups"]["bands"], "similarity bands drive a rendered table"
    for band in bundle["groups"]["bands"].values():
        if "ap_neighbour" in band:
            assert "released_minus_neighbour" in band
    for rule in bundle["candidates"]["rules"]:
        for field in ("id", "groups", "direction", "mechanism", "evidence_scope",
                      "evidence_strength", "qualifiers", "source", "url"):
            assert field in rule, field
