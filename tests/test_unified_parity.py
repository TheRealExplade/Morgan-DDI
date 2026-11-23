"""Parity: the integration adapters must reproduce the original entry points exactly.

For each subsystem the original entry point is run, then the adapter is run on the identical
input, and the prediction semantics are compared: identity, SMILES, fingerprint metadata,
scores, thresholds, applicability decisions, rule IDs, gate outcomes, evidence sources and
abstentions. Serialisation differences are tolerated; a changed score or decision is not.

These tests need the populated read-only store. They gate on a store that actually has rows
rather than a file that exists, because a bare `pytest` run can leave an empty `data/ddi.sqlite`
behind (see reports/DRUG_GROUP_NEXT_STEPS.md) and that artefact must never be mistaken for a
fixture.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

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

PAIRS = {
    "documented": ["itraconazole", "midazolam"],
    "p1_candidate": ["econazole", "triazolam"],
    "group_candidate": ["ondansetron", "meclizine"],
    "withheld": ["imipramine", "apixaban"],
    "abstention": ["caffeine", "apixaban"],
}


@pytest.fixture(scope="module")
def engine():
    CONFIG.apply_environment()
    from webapp.analysis import Engine
    return Engine(CONFIG)


@pytest.fixture(scope="module")
def original_services():
    """Services built exactly as the integration builds them, for the original entry points."""
    CONFIG.apply_environment()
    from ddi import cli
    from ddi.data.cache import Fetcher
    from ddi.data.registry import Registry
    from ddi.property_ml.runtime import from_env
    from ui.readonly import ReadOnlyStore, ViewerCache
    return cli.Services(store=ReadOnlyStore(CONFIG.store),
                        registry=Registry(Fetcher(ViewerCache(CONFIG.http_cache), None)),
                        property_predictor=from_env())


# ------------------------------------------------------------------ baseline P1/R2

@needs_store
@pytest.mark.parametrize("case", sorted(PAIRS))
def test_baseline_adapter_returns_the_cli_document_unchanged(engine, original_services, case):
    """The adapter must not touch a single field of `ddi check --json`."""
    from ui import bridge
    names = PAIRS[case]
    original = bridge.run_check(original_services, names).output
    adapted = engine.baseline.check(names)["output"]
    assert adapted == original, case


@needs_store
@pytest.mark.parametrize("case", sorted(PAIRS))
def test_p1_scores_thresholds_and_domain_survive_the_adapter(engine, original_services, case):
    from ui import bridge
    from webapp.adapters import baseline
    names = PAIRS[case]
    original = bridge.run_check(original_services, names).output
    analysis = engine.analyse(names)
    want = {(a["drug_key"], a["status"], a.get("probability"), a.get("threshold"),
             a.get("in_domain"), a.get("max_train_tanimoto"))
            for pair in original["pairs"] for a in baseline.p1_assessments(pair)}
    got = {(a["drug_key"], a["status"], a.get("probability"), a.get("threshold"),
            a.get("in_domain"), a.get("max_train_tanimoto"))
           for pair in analysis.pairs for a in pair.p1_assessments}
    assert got == want, case


@needs_store
@pytest.mark.parametrize("case", sorted(PAIRS))
def test_rule_ids_and_tiers_survive_the_adapter(engine, original_services, case):
    from ui import bridge
    from webapp.adapters import baseline
    names = PAIRS[case]
    original = bridge.run_check(original_services, names).output
    analysis = engine.analyse(names)
    for pair, view in zip(original["pairs"], analysis.pairs, strict=True):
        assert [f.get("rule_id") for f in baseline.findings(pair)] == \
               [f.get("rule_id") for f in view.r2_findings]
        assert baseline.rules_record(pair).get("discarded_incomplete") == \
            baseline.rules_record({"sections": view.baseline_sections}).get("discarded_incomplete")
        assert baseline.documented_record(pair) == view.documented


@needs_store
def test_the_p1_candidate_pair_is_tier_three_and_directional(engine):
    """econazole + triazolam exists only because P1 supplied a premise. Semantics, not text."""
    from webapp.adapters import baseline
    analysis = engine.analyse(PAIRS["p1_candidate"])
    pair = analysis.pairs[0]
    assert baseline.tier_of({"sections": pair.baseline_sections}, "rules") == 3
    assert [f["rule_id"] for f in pair.r2_findings] == ["R-007"]
    finding = pair.r2_findings[0]
    assert finding["perpetrator"] != finding["victim"]
    assert finding["weakest_premise_kind"] == "predicted"
    accepted = [a for a in pair.p1_assessments if a["status"] == "accepted"]
    assert len(accepted) == 1 and accepted[0]["in_domain"] is True
    assert accepted[0]["probability"] > accepted[0]["threshold"]
    assert "mechanism_predicted" in pair.evidence_classes


# ------------------------------------------------------------------ drug groups

@needs_store
@pytest.mark.parametrize("case", sorted(PAIRS))
def test_group_adapter_matches_the_study_in_both_modes(engine, case):
    from pathlib import Path as P

    from ddi.drug_groups.gate import Gate
    from ddi.drug_groups.runtime import Study
    names = PAIRS[case]
    plain = Study(P(CONFIG.store), P(CONFIG.group_model)).demo(names)
    filtered = Study(P(CONFIG.store), P(CONFIG.group_model), gate=Gate()).demo(names)
    adapted = engine.groups.analyse(names)
    assert adapted["v1"] == plain, case
    assert adapted["filtered"] == filtered, case


@needs_store
@pytest.mark.parametrize("case", sorted(PAIRS))
def test_group_scores_thresholds_and_gate_outcomes_survive(engine, case):
    names = PAIRS[case]
    document = engine.groups.analyse(names)["filtered"]
    analysis = engine.analyse(names)
    for drug in document["drugs"]:
        view = next((d for d in analysis.drugs
                     if d.inchikey == drug["inchikey"]), None)
        assert view is not None, drug["name"]
        decisions = drug.get("gate") or {}
        for group, prediction in drug["predictions"].items():
            row = next(r for r in view.groups if r["group"] == group)
            assert row["probability"] == prediction["probability"]
            assert row["threshold"] == prediction["threshold"]
            assert row["similarity"] == prediction["similarity"]
            assert row["model_status"] == prediction["status"]
            # The gate judges only premises that would otherwise be used, so a prediction
            # the model never accepted (outside domain, below threshold) carries no verdict.
            if group in decisions:
                assert row["gate_outcome"] == decisions[group]["outcome"]
                assert prediction["status"] == "accepted" or group in (drug.get("retrieved") or {})
            else:
                assert row["gate_outcome"] is None
                assert prediction["status"] != "accepted"


@needs_store
def test_sert_is_reported_but_never_eligible_for_a_candidate(engine):
    """Improvement A, observed through the UI's own data: diagnostic yes, candidate no."""
    analysis = engine.analyse(PAIRS["withheld"])
    sert_rows = [r for d in analysis.drugs for r in d.groups
                 if r["group"] == "sert" and r["probability"] is not None]
    assert sert_rows, "SERT must still be shown as a diagnostic"
    assert all(r["gate_outcome"] == "excluded" for r in sert_rows)
    assert all(any(h["check"] == "GATE-3" for h in r["gate_checks"]) for r in sert_rows)
    pair = analysis.pairs[0]
    assert pair.group_candidates == []
    assert pair.group_candidates_v1, "the v1 candidate must stay visible for comparison"
    assert "group_withheld" in pair.evidence_classes


@needs_store
def test_group_candidate_keeps_its_premise_kinds_and_citation(engine):
    analysis = engine.analyse(PAIRS["group_candidate"])
    candidates = analysis.pairs[0].group_candidates
    assert [c["id"] for c in candidates] == ["DG-002"]
    kinds = {p["kind"] for p in candidates[0]["premises"]}
    assert kinds == {"predicted", "retrieved"}
    assert candidates[0]["evidence_scope"] == "class_level_hypothesis"
    assert candidates[0]["url"].startswith("https://")


# ------------------------------------------------------------------ direct P2

@needs_store
@pytest.mark.parametrize("case", ["p1_candidate", "group_candidate", "abstention"])
def test_p2_adapter_matches_the_scorer(engine, original_services, case):
    from ddi.direct_ddi.runtime import Scorer
    names = PAIRS[case]
    original = Scorer(original_services).check(names)
    adapted = engine.pairwise.score(names)
    if adapted.get("status") in {"subsystem_unavailable", "subsystem_error"}:
        pytest.skip("P2 unavailable in this environment: %s" % adapted.get("error"))
    for field in ("status", "score", "threshold", "setting", "model_version", "frozen_fold"):
        assert adapted.get(field) == original.get(field), (case, field)
    assert adapted["domain"] == original["domain"]


@needs_store
def test_p2_failure_does_not_become_a_negative_result(engine):
    """A broken P2 must report unavailability and leave the other subsystems intact."""
    from webapp.adapters.pairwise import PairwiseAdapter
    broken = PairwiseAdapter(CONFIG, lambda: (_ for _ in ()).throw(RuntimeError("induced")))
    document = broken.score(["econazole", "triazolam"])
    assert document["status"] == "subsystem_unavailable"
    assert document["score"] is None and document["threshold"] is None
    assert "induced" in document["error"]
    # The wording must not imply anything about the pair.
    assert "no interaction" not in document["note"].lower()


# ------------------------------------------------------------------ molecular features

@needs_store
def test_fingerprint_metadata_comes_from_the_projects_own_feature_code(engine):
    from ddi.data.chem.features import (REPRESENTATION_VERSION, feature_smiles,
                                        representation_from_smiles)
    analysis = engine.analyse(PAIRS["p1_candidate"])
    services = engine.baseline.services()
    for view in analysis.drugs:
        drug = services.drug(view.drug_key)
        expected = representation_from_smiles(drug.drug_key, feature_smiles(drug))
        bits = list(expected.ecfp4_bits)
        assert view.fingerprint["n_bits"] == len(bits) == 1024
        assert view.fingerprint["on_bits"] == sum(bits)
        assert view.fingerprint["set_bit_indices"] == [i for i, b in enumerate(bits) if b]
        assert view.fingerprint["radius"] == 2
        assert view.fingerprint["feature_version"] == REPRESENTATION_VERSION
        assert view.descriptors == dict(expected.descriptors)


@needs_store
def test_fingerprint_preview_is_a_fold_of_the_real_vector(engine):
    """The grid the page draws must be derived from the real bits, not decoration."""
    analysis = engine.analyse(PAIRS["p1_candidate"])
    fingerprint = analysis.drugs[0].fingerprint
    bits, fold = fingerprint["set_bit_indices"], fingerprint["preview_fold"]
    preview = fingerprint["preview"]
    assert sum(preview) <= len(bits)
    for index in bits:
        assert preview[index // fold] == 1
    assert sum(preview) > 0


# ------------------------------------------------------------------ multi-drug and unknown input

@needs_store
def test_six_drugs_make_fifteen_pairs_with_every_subsystem_represented(engine):
    names = ["fluoxetine", "imipramine", "apixaban", "caffeine", "ondansetron", "meclizine"]
    analysis = engine.analyse(names)
    assert analysis.counts["values"]["resolved"] == 6
    assert len(analysis.pairs) == 15 == analysis.counts["values"]["pairs_total"]
    assert len({tuple(sorted(p.pair_key)) for p in analysis.pairs}) == 15
    assert all(len(p.trace) == 10 for p in analysis.pairs)
    assert all(p.summary for p in analysis.pairs)
    statuses = {s.name: s.status for s in analysis.subsystems}
    assert statuses["baseline-p1-r2"] == "available"
    assert statuses["drug-groups"] == "available"
    assert statuses["drug-groups-sert"] == "disabled_for_candidate_generation"
    assert statuses["cyp3a-substrate"] == "evaluation_only"


@needs_store
def test_an_unknown_name_is_reported_and_the_rest_still_analysed(engine):
    analysis = engine.analyse(["econazole", "triazolam", "zzzznotarealdrug"])
    assert len(analysis.pairs) == 1
    refused = [u for u in analysis.unresolved if u["input"] == "zzzznotarealdrug"]
    assert refused and refused[0]["status"] == "not_in_offline_registry"
    assert "invented" in refused[0]["note"]


@needs_store
def test_too_few_resolved_inputs_raises_a_clear_input_error(engine):
    from webapp.analysis import InputError
    with pytest.raises(InputError, match="Fewer than two inputs resolved"):
        engine.analyse(["zzzznotarealdrug", "qqqalsonotadrug"])
