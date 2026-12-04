"""Stage-1 ablation helpers: bootstrap agreement, rule statistics, feature symmetry."""

import numpy as np

from ddi.evalh import ablation as A
from ddi.evalh import metrics as M


def _toy(n_drugs=30, seed=0):
    rng = np.random.default_rng(seed)
    pairs = np.array([(i, j) for i in range(n_drugs) for j in range(i + 1, n_drugs)])
    y = (rng.random(len(pairs)) < 0.2).astype(np.uint8)
    s1 = y + rng.normal(0, 1.0, len(pairs))
    s2 = y * 0.5 + rng.normal(0, 1.0, len(pairs))
    return pairs, y, s1, s2, np.arange(n_drugs)


def test_multi_bootstrap_matches_the_harness_paired_bootstrap():
    pairs, y, s1, s2, ids = _toy()
    ref = M.paired_clustered_bootstrap(y, s1, s2, pairs, ids, "auroc", n_boot=200, seed=0)
    got = A.multi_bootstrap(y, {"a": s1, "b": s2}, pairs, ids, [("a", "b")],
                            n_boot=200, seed=0)["paired"][("a", "b", "auroc")]
    assert abs(got["lo"] - ref["lo"]) < 1e-12 and abs(got["hi"] - ref["hi"]) < 1e-12
    assert abs(got["observed_delta"] - ref["observed_delta"]) < 1e-12


def test_multi_bootstrap_marginal_matches_clustered_bootstrap():
    pairs, y, s1, _, ids = _toy()
    lo, hi, _ = M.clustered_bootstrap(y, s1, pairs, ids, "auprc", n_boot=200, seed=0)
    got = A.multi_bootstrap(y, {"a": s1}, pairs, ids, [], n_boot=200, seed=0)["marginal"]["a"]["auprc"]
    assert abs(got["lo"] - lo) < 1e-12 and abs(got["hi"] - hi) < 1e-12


def test_ratio_bootstrap_keeps_coverage_and_precision_separate():
    pairs, y, _, _, ids = _toy()
    elig = np.zeros(len(y), bool)
    elig[:200] = True
    fire = elig & (np.arange(len(y)) % 3 == 0)
    r = A.ratio_bootstrap(y, fire, elig, pairs, ids, n_boot=200)
    assert set(r) >= {"coverage", "recall", "precision", "lift"}
    assert "combined" not in r and all(len(r[k]) == 2 for k in ("coverage", "precision"))
    assert r["coverage"][0] <= fire.sum() / elig.sum() + 0.2


def test_precision_at_k_constant_score_is_the_base_rate_not_storage_order():
    y = np.r_[np.ones(50), np.zeros(950)].astype(np.uint8)       # positives stored first
    p = A.precision_at_k(y, np.zeros(1000), 100)
    assert p < 0.2                                               # ~0.05, not 0.5


def test_coverage_banner_states_the_denominator():
    b = A.coverage_banner(25878, 5205, 227, 1510)
    assert "5,205 of 25,878" in b and "small fraction" in b


def test_blocked_rows_cover_every_cell_and_carry_the_status():
    rows = A.blocked_rows()
    assert {r["config"] for r in rows} == {"A7", "A9", "A10"}
    assert len(rows) == 3 * 2 * 3
    assert all(r["status"] == A.BLOCKED_STATUS for r in rows)


def test_property_features_are_symmetric_in_the_pair():
    rng = np.random.default_rng(1)
    D = 12
    mat = {k: rng.random((D, 4)) < 0.3 for k in A.METABOLIC_KINDS}
    t = A.PropertyTable(keys=[str(i) for i in range(D)], props=[None] * D,
                        char=rng.random(D) < 0.7, mat=mat, vocab={})
    pairs = np.array([(1, 5), (2, 9), (0, 11)])
    assert np.array_equal(t.feature_block(pairs), t.feature_block(pairs[:, ::-1]))
    assert np.array_equal(t.lookup_count(pairs), t.lookup_count(pairs[:, ::-1]))


def test_lookup_counts_both_directions():
    D = 3
    mat = {k: np.zeros((D, 2), bool) for k in A.METABOLIC_KINDS}
    mat["inh"][0, 0] = True          # drug 0 inhibits enzyme 0
    mat["sub"][1, 0] = True          # drug 1 is a substrate of enzyme 0
    mat["sub"][0, 1] = True
    mat["inh"][1, 1] = True          # and drug 1 inhibits enzyme 1, drug 0 depends on it
    t = A.PropertyTable(["a", "b", "c"], [None] * 3, np.ones(D, bool), mat, {})
    assert t.lookup_count(np.array([(0, 1)]))[0] == 2
    assert t.lookup_count(np.array([(0, 2)]))[0] == 0


def test_build_aligns_columns_across_kinds():
    from datetime import date
    from ddi.contracts.records import PropertyClaim, Provenance

    def claim(field, value):
        return PropertyClaim(field=field, value=value, provenance=Provenance(
            kind="retrieved", source="FDA:test", as_of=date(2026, 1, 1)))

    props = {"a": [claim("cyp_inhibitor", "CYP3A")],
             "b": [claim("cyp_substrate", "CYP3A"), claim("cyp_substrate", "CYP2D6")],
             "c": [claim("transporter_inhibitor", "P-gp")],
             "d": [claim("transporter_substrate", "P-gp")]}

    class Store:
        def get_claims(self, k):
            return props[k]

        def get_coverage(self, k):
            return None
    t = A.PropertyTable.build(list(props), Store())
    assert t.mat["inh"].shape[1] == t.mat["sub"].shape[1] == t.mat["ind"].shape[1]
    assert t.mat["tinh"].shape[1] == t.mat["tsub"].shape[1]
    assert t.lookup_count(np.array([(0, 1), (2, 3), (0, 3)])).tolist() == [1.0, 1.0, 0.0]


def test_exclusion_mask_drops_same_skeleton_and_near_duplicates():
    from ddi.evalh import ablation_p1 as P
    keys = ["AAAAAAAAAAAAAA-SSSSSSSSSS-N", "AAAAAAAAAAAAAA-TTTTTTTTTT-N",   # same skeleton as held
            "BBBBBBBBBBBBBB-SSSSSSSSSS-N", "CCCCCCCCCCCCCC-SSSSSSSSSS-N"]
    fps = np.zeros((4, 64), np.uint8)
    fps[0, :10] = 1
    fps[1, 20:30] = 1
    fps[2, :10] = 1            # identical fingerprint to row 0: near-duplicate by similarity
    fps[2, 10] = 1
    fps[3, 40:50] = 1          # unrelated
    held_fps = np.zeros((1, 64), np.uint8)
    held_fps[0, :10] = 1
    drop, by_skel, by_sim = P.exclusion_mask(keys, fps, {"AAAAAAAAAAAAAA"}, held_fps)
    assert drop.tolist() == [True, True, True, False]
    assert by_skel.tolist() == [True, True, False, False]
    assert by_sim[2] and not by_sim[3]


def test_gate_fails_on_any_single_condition():
    from ddi.evalh import ablation_p1 as P
    ok_test = {"emitted": 40, "accepted_precision": 0.8,
               "in_domain": {"ci95": {"precision": [0.7], "auprc_minus_descriptor": [0.05]}}}
    assert P.gate({"threshold": 0.6}, ok_test)[0]
    assert not P.gate({"threshold": None}, ok_test)[0]
    assert not P.gate({"threshold": 0.6}, {**ok_test, "emitted": 14})[0]
    low = {**ok_test, "in_domain": {"ci95": {"precision": [0.6], "auprc_minus_descriptor": [0.05]}}}
    assert not P.gate({"threshold": 0.6}, low)[0]
