"""Pin curation, chemical holdouts, calibrated inference and CLI evidence."""

import csv
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from ddi.contracts.records import DrugProperties, PropertyClaim, Provenance
from ddi.property_ml.curate import CYP3A4, FIELDS, activity_label, assay_exclusion, fingerprint, structure
from ddi.property_ml.evaluate import groups_for, selected_threshold
from ddi.property_ml.runtime import load
from ddi.property_ml.study import check_case, read_only_store, route, run_check

ART = Path("models/p1-chembl-cyp3a4-v1")
DB = Path("data/ddi.sqlite")
AUDIT = Path("data/raw/chembl") / ART.name


@pytest.mark.parametrize("relation,nm,expected", [
    ("=", 10_000, 1), ("=", 10_001, 0), ("<", 9_000, 1), ("<=", 10_000, 1),
    ("<", 12_000, None), (">", 10_000, 0), (">=", 10_000, None),
    (">=", 10_001, 0), (">", 100, None),
])
def test_censoring_boundaries(relation, nm, expected):
    assert activity_label(relation, nm, CYP3A4.cutoff_nm) == expected


def test_assay_policy_uses_target_and_description_with_adme_rows():
    row = dict.fromkeys(FIELDS, "") | {
        "Target ChEMBL ID":"CHEMBL340", "Target Organism":"Homo sapiens",
        "Target Type":"SINGLE PROTEIN", "Assay Organism":"Homo sapiens",
        "Assay Type":"A", "BAO Label":"microsome format",
        "Assay Description":"Inhibition of CYP3A4 using human liver microsomes"}
    assert assay_exclusion(row, CYP3A4) is None
    assert assay_exclusion(row | {"Assay Description": "Binding to a product"}, CYP3A4)
    assert assay_exclusion(row | {"Assay Organism": "Rattus norvegicus"}, CYP3A4) == "nonhuman_matrix"
    assert assay_exclusion(row | {"Assay Description":
        "Time-dependent inhibition of human CYP3A4"}, CYP3A4) == "time_dependent_endpoint"


RAW_CYP3A4 = Path("data/raw/chembl/cyp3a4_activities_raw.csv")


def _as_written(report):
    """Serialise exactly as train.write_json does, so the compare is byte-level."""
    return json.dumps(report, indent=2, allow_nan=False) + "\n"


@pytest.mark.skipif(
    not RAW_CYP3A4.is_file(),
    reason=f"{RAW_CYP3A4} is absent (gitignored). Restore the frozen ChEMBL CYP3A4 "
           "export to prove curation is unchanged; see reports/P1_VALIDATION_AUDIT.md.")
def test_recurating_cyp3a4_matches_the_frozen_curation_report():
    """Guards every CYP3A4 curation output against endpoint generalisation."""
    from ddi.property_ml.curate import curate

    committed = json.loads((ART / "curation.json").read_text(encoding="utf-8"))
    digest = hashlib.sha256(RAW_CYP3A4.read_bytes()).hexdigest()
    assert digest == committed["sha256"], (
        f"{RAW_CYP3A4} is not the frozen export: sha256 {digest} != {committed['sha256']}. "
        "This test can only compare against the exact input the artifact was built from.")
    _, _, report = curate(RAW_CYP3A4, CYP3A4)
    # train() pops structures_seen into the model artifact before writing the report.
    report.pop("structures_seen")
    # The frozen artifact was written on Windows, so its "input" holds backslashes.
    # Compare the filename, then every remaining key byte for byte, order included.
    assert (report.pop("input").replace("\\", "/").rsplit("/", 1)[-1]
            == committed.pop("input").replace("\\", "/").rsplit("/", 1)[-1])
    assert _as_written(report) == _as_written(committed)


def test_d4_features_deterministic_and_stereoisomers_preserved():
    a = structure("C[C@H](O)c1ccccc1")
    b = structure("C[C@@H](O)c1ccccc1")
    assert a[0] != b[0] and a[0].split("-")[0] == b[0].split("-")[0]
    assert fingerprint(*a) == fingerprint(*a)
    assert fingerprint(*a)[0] != fingerprint(*b)[0]


def test_near_duplicate_and_scaffold_grouping():
    bits = np.zeros((4, 24), dtype=np.uint8)
    bits[0, :20] = 1
    bits[1, :19] = 1
    bits[2, :4] = 1
    bits[3, 20:] = 1
    near, scaffold = groups_for(bits, ["A-X", "B-X", "A-Y", "C-X"], ["", "", "s", "s"])
    assert len(set(near[:3])) == 1 and near[3] != near[0]
    assert len(set(scaffold)) == 1


def test_validation_threshold_uses_only_supported_in_domain_positives():
    y = np.array([1] * 15 + [0] * 16)
    p = np.array([.8] * 15 + [.59] * 15 + [.99])
    inside = np.array([True] * 30 + [False])
    assert selected_threshold(y, p, inside) == .8
    assert selected_threshold(y, p, np.zeros(len(y), bool)) is None


@pytest.mark.skipif(not (AUDIT / "folds.csv").is_file(), reason="reproduce local curation to get fold audit")
def test_saved_split_group_disjointness():
    with (AUDIT / "folds.csv").open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for scheme, group in (("compound", "near_group"), ("scaffold", "scaffold_group"),
                          ("patent_source", "near_group")):
        folds = {}
        for r in rows:
            if r[scheme] != "excluded":
                assert folds.setdefault(r[group], r[scheme]) == r[scheme]
    assert len({r["structure_key"] for r in rows}) == len(rows)


@pytest.fixture(scope="module")
def review():
    if not (DB.is_file() and (ART / "model.joblib").is_file() and (ART / "demo_cases.json").is_file()):
        pytest.skip("requires the saved experimental model and local demo store")
    manifest = json.loads((ART / "demo_cases.json").read_text(encoding="utf-8"))
    if hashlib.sha256(DB.read_bytes()).hexdigest() != manifest["snapshot_sha256"]:
        pytest.skip("local database differs from the saved demo snapshot")
    return read_only_store(DB), manifest


def test_release_gate_threshold_and_retrieved_priority(review):
    store, manifest = review
    model = load(ART / "model.joblib")
    case = next(c for c in manifest["cases"] if c["category"] == "tier3")
    actor = next(a for a in case["p1"] if a["status"] == "accepted")
    drug = store.get_drug(actor["drug_key"])
    a = model.assess([drug], store)[0]
    b = load(ART / "model.joblib").assess([drug], store)[0]
    assert a == b and a["status"] == "accepted"
    assert a["probability"] == pytest.approx(actor["probability"], abs=1e-12)
    c = model.claim(a)
    assert c.strength == "unknown" and c.provenance.kind == "predicted"
    assert c.provenance.confidence == a["probability"]
    assert model.claim(model._assessed_score(drug, .29, None)) is None
    assert model.claim(model._assessed_score(drug, .50, .60)) is None
    assert model.claim(model._assessed_score(drug, .90, None)) is None
    retrieved = PropertyClaim(field="cyp_inhibitor", value="CYP3A",
                              provenance=Provenance(kind="retrieved", source="FDA:examples"))
    own = DrugProperties(drug_key=drug.drug_key, claims=[retrieved], coverage={})
    other_key = next(p["drug_key"] for p in case["p1"] if p["drug_key"] != drug.drug_key)
    partner = store.get_drug(other_key)
    unreviewed = DrugProperties(drug_key=partner.drug_key, claims=[PropertyClaim(
        field="cyp_substrate", value="CYP3A", needs_review=True,
        provenance=Provenance(kind="retrieved", source="Stockley2010:T1.2"))], coverage={})
    props, assessments = model.rule_inputs("not_documented", [drug, partner],
                                            [own, unreviewed], store)
    assert assessments[0]["status"] == "retrieved_property" and props[0].claims == [retrieved]
    own.claims.clear()
    props, assessments = model.rule_inputs("not_documented", [drug, partner],
                                            [own, unreviewed], store)
    assert assessments[0]["status"] == "missing_independent_substrate" and not props[0].claims
    model.artifact["eligible_for_rule_hypotheses"] = False
    assert model.claim(model._assessed_score(drug, .50, .99)) is None


def test_genuine_tier3_uses_independent_fda_premise_and_no_store_write(review, monkeypatch):
    monkeypatch.setenv("DDI_OFFLINE", "1")
    store, manifest = review
    model = load(ART / "model.joblib")
    for case in manifest["cases"]:
        observed = check_case(store, case["names"], model, case["category"])
        if case["category"] != "tier3":
            continue
        finding = next(f for f in observed["findings"] if f["rule_id"] == "R-007")
        inhibitor, substrate = [p["claim"] for p in finding["premises"]]
        assert inhibitor["provenance"]["kind"] == "predicted"
        assert substrate["provenance"]["source"].startswith("FDA:")
        assert not substrate["needs_review"]
        assert all(p.provenance.kind == "retrieved" for p in store.get_claims(finding["perpetrator"]))
    result = run_check(store, manifest["regimen"], model)
    assert result["pairs_analysed"] == manifest["pair_count"] == 15
    assert all("p1_assessments" not in route(p, "rules")["record"]
               for p in result["pairs"] if route(p, "documented")["tier"] == 1)
    assert hashlib.sha256(DB.read_bytes()).hexdigest() == manifest["snapshot_sha256"]


def test_review_ui_renders_cli_p1_inputs(review, monkeypatch):
    ui_checkout = Path("../Morgan-ui")
    page = ui_checkout / "ui/index.html"
    if not page.is_file() or 'id="p1-experiment"' not in page.read_text(encoding="utf-8"):
        pytest.skip("requires the companion UI worktree with the P1 display adapter")
    monkeypatch.setenv("DDI_OFFLINE", "1")
    from ddi.property_ml.web import create_app

    store, manifest = review
    browser = create_app(DB, ART / "model.joblib", ui_checkout).test_client()
    assert 'name="ddi-p1"' in browser.get("/").get_data(as_text=True)
    summary = browser.get("/api/experiment")
    assert summary.status_code == 200 and len(summary.json["rows"]) == 9
    example = next(c for c in manifest["cases"] if c["category"] == "tier3")
    check = browser.post("/api/check", json={"mode": "pair", "names": example["names"]})
    assert check.status_code == 200
    view = check.json["pairs"][0]["ladder"]
    record = route(run_check(store, example["names"], load(ART / "model.joblib"))["pairs"][0],
                   "rules")["record"]
    assert view["p1"] == record["p1_assessments"]
    assert 3 in view["tiers"]
    assert [(f["rule_id"], f["citation"]) for f in view["findings"]] == [
        (f["rule_id"], f["citation"]) for f in record["findings"]]
    grid = browser.post("/api/check", json={"mode": "list", "names": manifest["regimen"]},
                        headers={"Accept-Encoding": "gzip"})
    assert grid.status_code == 200 and grid.headers["Content-Encoding"] == "gzip"
    payload = json.loads(gzip.decompress(grid.data))
    assert payload["coverage"]["pairs_analysed"] == len(payload["pairs"]) == 15


def test_review_ui_keeps_alogliptin_prediction_and_scopes_conflicting_evidence(review, monkeypatch):
    ui_checkout = Path("../Morgan-ui")
    if not (ui_checkout / "ui/server.py").is_file():
        pytest.skip("requires the companion UI worktree")
    monkeypatch.setenv("DDI_OFFLINE", "1")
    from ddi.property_ml.web import create_app

    store, _ = review
    predictor = load(ART / "model.joblib")
    client = create_app(DB, ART / "model.joblib", ui_checkout).test_client()
    for partner, sources in (("alprazolam", ["table 3"]), ("midazolam", ["table 3", "table 38"]),
                             ("atorvastatin", ["table 3", "table 54"])):
        names = [partner, "alogliptin"]
        response = client.post("/api/check", json={"mode": "pair", "names": names})
        assert response.status_code == 200
        view = response.json["pairs"][0]["ladder"]
        frozen = route(run_check(store, names, predictor)["pairs"][0], "rules")["record"]
        assert view["tiers"] == [3]
        assert view["p1"] == frozen["p1_assessments"]
        finding, = view["findings"]
        assert (finding["rule_id"], finding["citation"]) == ("R-007", frozen["findings"][0]["citation"])
        assert [note["source"].rsplit(", ", 1)[-1] for note in finding["review_evidence"]] == sources
        assert all(note["url"].startswith("https://www.accessdata.fda.gov/")
                   for note in finding["review_evidence"])

    names = ["alogliptin", "econazole", "triazolam"]
    response = client.post("/api/check", json={"mode": "list", "names": names})
    assert response.status_code == 200
    ladders = [result["ladder"] for result in response.json["pairs"]]
    assert len(ladders) == 3
    assert {frozenset(pair["names"]) for pair in ladders if any(
        f.get("review_evidence") for f in pair["findings"])} == {frozenset(("alogliptin", "triazolam"))}
