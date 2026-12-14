"""Filtered-mode properties, v1 reproducibility, candidate traceability and build smoke tests.

The store-dependent tests here gate on a store that actually has rows, not merely a file that
exists, because a bare `pytest` run can leave an empty `data/ddi.sqlite` behind (see
reports/DRUG_GROUP_NEXT_STEPS.md). They use an explicit read-only path and never write to it.
"""

import json
import os
import sqlite3
from pathlib import Path

import pytest

from ddi import phrases
from ddi.drug_groups.gate import EXCLUDED, Gate

V1 = Path("reports/drug_group_v1")
V11 = Path("reports/drug_group_v1_1")
REAL_STORE = Path(__file__).resolve().parents[1] / "data" / "ddi.sqlite"


def _populated(path):
    """A store counts only if it holds drugs; an auto-created empty schema does not."""
    if not path.exists():
        return False
    try:
        with sqlite3.connect("file:%s?mode=ro" % path.as_posix(), uri=True) as con:
            return con.execute("select count(*) from drugs").fetchone()[0] > 0
    except sqlite3.Error:
        return False


needs_real_store = pytest.mark.skipif(
    not _populated(REAL_STORE),
    reason="needs the populated read-only store at data/ddi.sqlite")


@pytest.fixture(scope="module")
def artifacts():
    return {name: json.loads(p.read_bytes()) for name, p in (
        ("v1", V1 / "coverage.json"), ("filtered", V11 / "coverage_filtered.json"),
        ("triage", V1 / "candidate_triage.json"))}


# ------------------------------------------------------------------ the frozen denominator

def test_filtered_run_used_the_identical_pair_universe(artifacts):
    v1, f = artifacts["v1"], artifacts["filtered"]
    assert v1["verified_small_molecules"] == f["verified_small_molecules"] == 1533
    assert v1["pairs_screened"] == f["pairs_screened"] == 1174278
    for bucket in ("documented_or_partial_excluded", "eligible_unordered_pairs",
                   "both_DDInter_indexed", "both_have_in_domain_group_scores",
                   "A_retrieved", "B_P1_retrieved"):
        assert v1["coverage"][bucket] == f["coverage"][bucket], bucket


def test_v1_artifacts_are_untouched_and_still_report_331(artifacts):
    assert artifacts["v1"]["coverage"]["new_prediction_dependent_beyond_B"] == 331
    assert len(artifacts["v1"]["new_candidates"]) == 331
    assert artifacts["v1"].get("mode", "v1_unfiltered") == "v1_unfiltered"
    assert artifacts["triage"]["candidates_in"] == 331


# ------------------------------------------------------------------ the gate only removes

def test_filtered_candidates_are_a_strict_subset_of_v1(artifacts):
    key = lambda d: {tuple(sorted(c["pair_key"])) for c in d["new_candidates"]}
    v1pairs, fpairs = key(artifacts["v1"]), key(artifacts["filtered"])
    assert fpairs <= v1pairs, "the gate must never invent a candidate"
    assert len(fpairs) == 23 and len(v1pairs - fpairs) == 308


def test_the_gate_cannot_create_a_premise():
    """Monotonicity, at the unit level: partition never returns more than it was given."""
    gate = Gate()
    active = {"herg": {"kind": "predicted", "name": "meclizine", "group": "herg",
                       "probability": .81, "status": "accepted", "threshold": .65},
              "sert": {"kind": "predicted", "name": "tamoxifen", "group": "sert",
                       "probability": .97, "status": "accepted", "threshold": .54}}
    eligible, uncertain, excluded, _ = gate.partition(active)
    assert set(eligible) | set(uncertain) | set(excluded) == set(active)
    assert len(eligible) <= len(active) and "sert" not in eligible


# ------------------------------------------------------------------ traceability

def test_every_retained_triage_candidate_survives_the_new_gate(artifacts):
    """The 23 from the curated triage and the 23 from the live filtered run are the same pairs."""
    retained = {tuple(sorted(a["names"])) for a in artifacts["triage"]["retained_candidates"]}
    filtered = {tuple(sorted(c["names"])) for c in artifacts["filtered"]["new_candidates"]}
    assert retained == filtered, retained ^ filtered


def test_every_v1_candidate_remains_traceable_to_a_verdict(artifacts):
    """No v1 candidate may vanish without a recorded reason."""
    annotated = {tuple(sorted(a["names"])) for a in artifacts["triage"]["all_candidates_annotated"]}
    v1 = {tuple(sorted(c["names"])) for c in artifacts["v1"]["new_candidates"]}
    assert v1 == annotated
    assert sum(artifacts["triage"]["verdicts"].values()) == 331


def test_filtered_premise_dependence_is_the_five_herg_claims(artifacts):
    rows = artifacts["filtered"]["premise_dependence"]
    assert {r["drug"] for r in rows} == {"phenyltoloxamine", "meclizine", "chlorcyclizine",
                                         "cyclizine", "nefazodone"}
    assert {r["group"] for r in rows} == {"herg"}
    assert artifacts["filtered"]["unique_predicted_premises"] == 5


def test_sert_filter_accounts_for_the_bulk_of_the_reduction(artifacts):
    gate = artifacts["filtered"]["gate"]
    assert gate["premises_excluded_by_check"]["GATE-3"] == 114
    # Outcome totals do not overlap; per-check flags may.
    outcomes = gate["premise_level"]["outcomes_non_overlapping"]
    flags = gate["premise_level"]["check_flags_overlapping"]
    assert sum(flags.values()) >= sum(v for k, v in outcomes.items() if k != "eligible")


def test_no_rule_gained_candidates_under_filtering(artifacts):
    count = lambda d: {f["id"] for c in d["new_candidates"] for f in c["findings"]}
    assert count(artifacts["filtered"]) <= count(artifacts["v1"]) == {"DG-001", "DG-002", "DG-004"}
    assert count(artifacts["filtered"]) == {"DG-002"}


# ------------------------------------------------------------------ live inference

@pytest.fixture(scope="module")
def studies():
    if not _populated(REAL_STORE):
        pytest.skip("needs the populated read-only store at data/ddi.sqlite")
    from ddi.drug_groups.runtime import Study
    model = Path("models/drug-groups-v1/model.joblib")
    os.environ["DDI_OFFLINE"] = "1"
    return Study(REAL_STORE, model), Study(REAL_STORE, model, gate=Gate())


@needs_real_store
def test_v1_mode_still_fires_dg004_and_filtered_mode_withholds_it(studies):
    plain, filtered = studies
    before = plain.demo(["imipramine", "apixaban"])
    after = filtered.demo(["imipramine", "apixaban"])
    assert [c["id"] for c in before["pairs"][0]["candidates"]] == ["DG-004"]
    assert after["pairs"][0]["candidates"] == []
    assert after["pairs"][0]["status"] == "insufficient_evidence_for_group_mechanism"
    assert after["pairs"][0]["gate"]["excluded_premises"] == [["imipramine", "sert"]]
    assert before["mode"] == "v1_unfiltered" and after["mode"] == "filtered"


@needs_real_store
def test_the_herg_candidate_survives_filtering_with_a_predicted_premise(studies):
    _, filtered = studies
    out = filtered.demo(["ondansetron", "meclizine"])
    pair = out["pairs"][0]
    assert [c["id"] for c in pair["candidates"]] == ["DG-002"]
    kinds = {p["kind"]: p for c in pair["candidates"] for p in c["premises"]}
    assert kinds["predicted"]["name"] == "meclizine" and kinds["predicted"]["group"] == "herg"
    assert kinds["retrieved"]["name"] == "ondansetron"
    # The gate is selective: meclizine's SERT premise goes, its hERG premise stays.
    assert ["meclizine", "sert"] in pair["gate"]["excluded_premises"]
    # No rule may be presented as pair-level evidence.
    assert all(s["pair_level_claim_permitted"] is False for s in pair["rule_scope"])


@needs_real_store
def test_multi_drug_enumeration_is_n_choose_2_in_both_modes(studies):
    plain, filtered = studies
    names = ["fluoxetine", "imipramine", "apixaban", "caffeine"]
    for study in (plain, filtered):
        out = study.demo(names)
        assert out["distinct_resolved_drugs"] == 4
        assert len(out["pairs"]) == 6
        assert len({tuple(sorted(p["pair_key"])) for p in out["pairs"]}) == 6


@needs_real_store
def test_abstention_is_reported_rather_than_scored(studies):
    _, filtered = studies
    out = filtered.demo(["caffeine", "apixaban"])
    caffeine = next(d for d in out["drugs"] if d["name"] == "caffeine")
    assert caffeine["status"] == "seen_in_development"
    assert all(r["probability"] is None for r in caffeine["predictions"].values())
    assert out["pairs"][0]["candidates"] == []


@needs_real_store
def test_filtered_output_passes_the_phrase_guard(studies):
    _, filtered = studies
    for names in (["fluoxetine"], ["ondansetron", "meclizine"], ["imipramine", "apixaban"]):
        assert phrases.forbidden_hits(json.dumps(filtered.demo(names))) == []


# ------------------------------------------------------------------ dashboard smoke

def test_dashboard_renders_four_panels_from_the_cached_demo_runs(tmp_path):
    from ddi.drug_groups import dashboard
    cached = V11 / "demo_cases_v2.json"
    if not cached.exists():
        pytest.skip("needs the captured demo runs; build the dashboard first")
    page = dashboard.run(tmp_path / "d.html", demos_path=cached)
    for marker in ("Panel 1", "Panel 2", "Panel 3", "Panel 4", "Not for clinical use"):
        assert marker in page, marker
    assert page.count("<table>") == page.count("</table>")
    assert phrases.forbidden_hits(page) == []
    # The banner must survive any future edit to the builder.
    assert "Research prototype" in page
