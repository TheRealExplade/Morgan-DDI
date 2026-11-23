import json
from itertools import combinations

import numpy as np

from ddi.drug_groups.data import CLASSES, vote
from ddi.drug_groups.fit import accepted_threshold, bit_vector, chemical_groups
from ddi.drug_groups.neighbour import STRATA, TanimotoNeighbours, band_metrics, ranked, strata, vote_score
from ddi.drug_groups.runtime import ANCHORS, RULEBOOK, case_keys, rules_for
from ddi.drug_groups.triage import flags_for, load
from ddi.drug_groups.triage import run as triage_run


def test_bounds_and_masked_labels_are_distinct():
    assert [vote(r, v) for r, v in (("=", 1000), ("=", 5000), (">", 10000),
                                    ("<", 10000), (">", 1000), ("=", 10000))] == [1, None, 0, None, None, 0]


def test_grouping_blocks_exact_stereo_and_close_analogues():
    fps = np.array([[1] * 10 + [0] * 2, [1] * 9 + [0] * 3, [0] * 10 + [1] * 2,
                    [0] * 9 + [1] * 3, [0, 0, 1] * 4])
    keys = ["AAAA-1", "BBBB-1", "CCCC-1", "CCCC-2", "DDDD-1"]
    groups, _ = chemical_groups(fps, keys, ["", "", "", "X", "X"])
    assert groups[0] == groups[1]
    assert groups[2] == groups[3] == groups[4]
    assert groups[0] != groups[2]


def test_threshold_ignores_outside_domain_values():
    y = np.array([1] * 8 + [0] * 8)
    p = np.array([.8] * 8 + [.9] * 8)
    assert accepted_threshold(y, p, np.array([True] * 8 + [False] * 8)) == .8
    assert accepted_threshold(y, p, np.ones(16, dtype=bool)) is None


def test_symmetric_matching_and_predicted_premise_provenance():
    rules = [{"id": "example", "groups": ["sert", "maoa"], "direction": "symmetric"}]
    a = {"sert": {"kind": "retrieved"}}
    b = {"maoa": {"kind": "predicted"}}
    assert rules_for(a, b, rules, predicted_only=True) == rules_for(b, a, rules)
    assert rules_for(a, {}, rules) == []
    assert rules_for(a, {"maoa": {"kind": "retrieved"}}, rules, predicted_only=True) == []


def test_multi_drug_pair_count():
    keys = list("ABCD")
    assert case_keys(keys) == list(combinations(keys, 2))


def test_every_rule_carries_the_declared_relationship_schema():
    book = json.loads(RULEBOOK.read_bytes())
    required = book["schema"]["required"]
    scopes = set(book["schema"]["evidence_scope"])
    groups = set(CLASSES) | {a["group"] for a in json.loads(ANCHORS.read_bytes()).values()}
    for rule in book["rules"]:
        assert not [f for f in required if not rule.get(f)], rule["id"]
        assert rule["evidence_scope"] in scopes
        assert set(rule["groups"]) <= groups, rule["id"]
        assert rule["direction"] in {"symmetric", "directional"}
        assert rule["qualifiers"] and all(q.strip() for q in rule["qualifiers"])
    assert len({r["id"] for r in book["rules"]}) == len(book["rules"])


def test_no_rule_claims_pair_specific_evidence_or_a_severity():
    book = json.loads(RULEBOOK.read_bytes())
    for rule in book["rules"]:
        # A class-level source cannot license a pair-level outcome claim.
        assert rule["evidence_scope"] == "class_level_hypothesis", rule["id"]
        text = " ".join([rule["mechanism"], rule["hypothesis"], rule["evidence_strength"]]).lower()
        for banned in ("severe", "contraindicated for this pair", "major interaction", "will cause"):
            assert banned not in text, (rule["id"], banned)


def test_neighbour_vote_weights_by_similarity_and_orders_by_distance():
    train = np.array([[1] * 8 + [0] * 4, [1] * 6 + [0] * 6, [0] * 8 + [1] * 4], dtype=np.float32)
    refs = [bit_vector(row) for row in train]
    query = [bit_vector(np.array([1] * 8 + [0] * 4, dtype=np.float32))]
    sims, votes = ranked(query, refs, np.array([1, 0, 0]), 3)
    assert sims[0][0] == 1.0 and list(sims[0]) == sorted(sims[0], reverse=True)
    assert votes[0][0] == 1
    # The exact match is the single nearest neighbour, so k=1 returns its label alone.
    assert vote_score(sims, votes, 1)[0] == 1.0
    # Adding dissimilar negatives dilutes the score without inverting it.
    assert 0.5 < vote_score(sims, votes, 3)[0] < 1.0


def test_similarity_bands_split_rows_and_refuse_single_label_bands(tmp_path):
    header = "group,structure_key,label,nearest_train,neighbour,released_selection,descriptor\n"
    rows = [("herg", "A", 1, .31, .9, .8, .5), ("herg", "B", 0, .35, .2, .3, .6),
            # In this band the released model ranks the positive first and the neighbour does not.
            ("herg", "C", 1, .45, .7, .9, .4), ("herg", "D", 0, .45, .8, .2, .7),
            ("herg", "E", 1, .55, .8, .8, .5), ("herg", "F", 1, .60, .9, .9, .5),
            ("herg", "G", 1, .90, .9, .9, .5)]
    table = tmp_path / "rows.csv"
    table.write_text(header + "".join(
        "%s,%s,%d,%s,%s,%s,%s\n" % r for r in rows), encoding="utf-8")
    report = strata(table, tmp_path / "bands.json")
    assert [list(b) for b in STRATA] == report["bands"]
    assert report["pooled"]["[0.30,0.40)"]["n"] == 2
    assert report["pooled"]["[0.40,0.50)"]["n"] == 2
    # Both-positive band has no defined average precision, and says so instead of inventing one.
    assert "note" in report["pooled"]["[0.50,0.70)"] and "ap_neighbour" not in report["pooled"]["[0.50,0.70)"]
    # A row at .90 is outside every band: the domain stops at .85.
    assert sum(b["n"] for b in report["pooled"].values()) == len(rows) - 1
    assert report["pooled"]["[0.40,0.50)"]["released_minus_neighbour"] > 0


def _candidate(pred_name, pred_group, ret_name=None, ret_group=None, rule="DG-002"):
    premises = [{"kind": "predicted", "name": pred_name, "group": pred_group, "probability": .8}]
    if ret_name:
        premises.append({"kind": "retrieved", "name": ret_name, "group": ret_group})
    return {"names": [pred_name, ret_name or "other"], "pair_key": ["a", "b"],
            "both_DDInter_indexed": True,
            "findings": [{"id": rule, "premises": premises}]}


def test_triage_annotates_without_dropping_or_rewriting_any_candidate(tmp_path):
    coverage = {"new_candidates": [
        _candidate("benzalkonium", "herg", "cisapride", "herg"),       # excipient -> disqualified
        _candidate("chlorpheniramine", "herg", "dofetilide", "herg"),  # contradicted -> disqualified
        _candidate("meclizine", "herg", "ondansetron", "herg"),        # clean -> retained
        _candidate("tamoxifen", "sert", "apixaban", "anticoagulant", rule="DG-004"),  # sert -> weakened
    ]}
    cov = tmp_path / "coverage.json"
    cov.write_text(json.dumps(coverage), encoding="utf-8")
    report = triage_run(cov, RULEBOOK.with_name("drug_group_triage.v1.json"), tmp_path / "t.json")

    # Nothing is lost: every input candidate appears in the annotated output.
    assert report["candidates_in"] == 4 == len(report["all_candidates_annotated"])
    assert report["verdicts"] == {"disqualified": 2, "retained": 1, "weakened": 1}
    assert report["retained_after_flagging"] == 1
    assert report["retained_candidates"][0]["predicted_premises"] == [("meclizine", "herg")]
    # A flagged candidate keeps its premises so a reviewer can overrule the flag.
    flagged = [a for a in report["all_candidates_annotated"] if a["verdict"] == "disqualified"]
    assert all(a["predicted_premises"] for a in flagged)
    # The SERT route weakens but never disqualifies on its own.
    sert = [a for a in report["all_candidates_annotated"] if a["predicted_premises"] == [("tamoxifen", "sert")]]
    assert sert[0]["verdict"] == "weakened"
    assert {m["kind"] for m in sert[0]["flags"]} == {"unreliable_premise_route"}


def test_triage_flags_carry_a_basis_and_citation():
    book, contradicted, exposure, routes = load(RULEBOOK.with_name("drug_group_triage.v1.json"))
    assert book["needs_review"] is True
    for entry in list(contradicted.values()) + list(exposure.values()):
        assert entry["basis"].strip() and entry["url"].startswith("https://")
    # Every exposure flag declares how strongly it bears on the candidate.
    assert {e["severity"] for e in exposure.values()} <= {"disqualifying", "weakening"}
    hits = flags_for({"premises": [{"kind": "predicted", "name": "benzalkonium", "group": "herg"}]},
                     contradicted, exposure, routes)
    assert any(h["severity"] == "disqualifying" for h in hits)


def test_band_metrics_signs_follow_the_better_scorer():
    rows = [{"label": 1, "neighbour": .9, "released_selection": .1, "descriptor": .5},
            {"label": 0, "neighbour": .1, "released_selection": .9, "descriptor": .5}]
    out = band_metrics(rows)
    assert out["ap_neighbour"] > out["ap_released_selection"]
    assert out["released_minus_neighbour"] < 0
    assert out["prevalence"] == .5


def test_neighbour_baseline_has_no_supervised_parameters():
    train = np.array([[1] * 8 + [0] * 4, [0] * 8 + [1] * 4], dtype=np.float32)
    refs = [bit_vector(row) for row in train]
    model = TanimotoNeighbours(1).fit(refs, np.array([1, 0]))
    positive, negative = (model.decision_function([bit_vector(row)]) for row in train)
    assert positive[0] == 1.0 and negative[0] == 0.0
    assert not [a for a in vars(model) if a.endswith("_") and a not in {"references_", "labels_"}]
