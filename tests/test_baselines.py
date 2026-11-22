"""Gate 4: E3 baselines. Synthetic inputs, so every property is checked on a
case where the right answer is known in advance."""

import numpy as np
import pytest
from sklearn.metrics import average_precision_score, roc_auc_score

from ddi.evalh import baselines as B


def _inputs(setting="S1", *, degree=None, decile=None, fps=None, train=(0, 1, 2, 3),
            pairs=((0, 4), (1, 4), (2, 5), (3, 5)), y=(1, 0, 1, 0),
            train_pairs=((0, 1), (2, 3)), n=6):
    keys = [f"d{i}" for i in range(n)]
    if degree is None:
        degree = np.zeros(n, np.int32)
        for a, b in train_pairs:
            degree[a] += 1
            degree[b] += 1
    if fps is None:
        rng = np.random.default_rng(0)
        fps = rng.integers(0, 2, size=(n, 64)).astype(np.uint8)
    return B.BaselineInputs(
        pairs=np.array(pairs, np.int32), y=np.array(y, np.uint8), drug_keys=keys,
        fps=np.asarray(fps, np.uint8), train_drugs=np.array(train, np.int32),
        train_pairs=np.array(train_pairs, np.int32).reshape(-1, 2),
        degree_train=np.asarray(degree, np.int32),
        decile=np.asarray(decile if decile is not None else np.arange(n) % 10, np.int8),
        setting=setting, grouping="butina", label="label_major")


# --------------------------------------------------------------- S2 tripwire

def test_s2_tripwire_rejects_a_held_out_drug_with_training_degree():
    deg = np.array([1, 1, 1, 1, 0, 2], np.int32)        # d5 is held out but has degree
    with pytest.raises(ValueError, match="leakage tripwire"):
        _inputs("S2", degree=deg, pairs=((4, 5),), y=(1,))


def test_b1_on_s2_is_constant_and_auroc_exactly_half():
    inp = _inputs("S2", pairs=((4, 5), (4, 5), (4, 5), (4, 5)), y=(1, 0, 1, 0))
    s = B.b1_degree(inp)
    assert np.all(s == 0)
    assert roc_auc_score(inp.y, s) == 0.5


# --------------------------------------------------------- B1: sum, not product

def test_b1_on_s1_is_the_known_drugs_degree():
    deg = np.array([9, 1, 5, 2, 0, 0], np.int32)
    inp = _inputs("S1", degree=deg)
    s = B.b1_degree(inp)
    # every pair is (train drug, held-out drug): the score is the train drug's degree
    assert list(s) == [9, 1, 5, 2]


def test_a_product_would_carry_no_signal_on_s1_which_is_why_b1_is_a_sum():
    deg = np.array([9, 1, 5, 2, 0, 0], np.int32)
    inp = _inputs("S1", degree=deg)
    product = deg[inp.pairs[:, 0]] * deg[inp.pairs[:, 1]]
    assert np.all(product == 0)                       # identically zero
    assert roc_auc_score(inp.y, B.b1_degree(inp)) == 1.0   # the sum does rank


def test_b1_uses_no_chemistry():
    a = _inputs("S1", fps=np.zeros((6, 64), np.uint8))
    b = _inputs("S1", fps=np.ones((6, 64), np.uint8))
    assert np.array_equal(B.b1_degree(a), B.b1_degree(b))


# ------------------------------------------------------------------------ B0

def test_b0_auprc_is_prevalence_and_auroc_half():
    inp = _inputs("S1")
    s = B.b0_prevalence(inp)
    assert roc_auc_score(inp.y, s) == 0.5
    assert average_precision_score(inp.y, s) == pytest.approx(inp.y.mean())


# ------------------------------------------------------------------------ B2

def _analogue_case():
    """d4 (held out) is a near copy of d0 (train). d0 interacts with d1.
    So B2 should transfer: (d4, d1) scores sim(d4, d0)."""
    fps = np.zeros((6, 64), np.uint8)
    fps[0, :20] = 1
    fps[4, :19] = 1                                   # Tanimoto(d4, d0) = 19/20
    fps[1, 20:40] = 1
    fps[2, 40:50] = 1
    fps[3, 50:60] = 1
    fps[5, 60:64] = 1
    return fps


def test_b2_reproduces_a_known_analogue_transfer():
    inp = _inputs("S1", fps=_analogue_case(), pairs=((1, 4), (2, 4)), y=(1, 0),
                  train_pairs=((0, 1), (2, 3)))
    analogue, sim = B.nearest_train_analogue(inp)
    assert analogue[4] == 0 and sim[4] == pytest.approx(0.95)
    s = B.b2_similarity_transfer(inp)
    assert s[0] == pytest.approx(0.95)                # inherits d0's partner d1
    assert s[1] == 0.0                                # d0 has no record with d2


def test_b2_training_drug_maps_to_itself():
    inp = _inputs("S1", fps=_analogue_case())
    analogue, sim = B.nearest_train_analogue(inp)
    for t in inp.train_drugs:
        assert analogue[t] == t and sim[t] == pytest.approx(1.0)


def test_b2_on_s0_falls_back_to_the_second_best_analogue():
    """Was identically zero on S0: both endpoints are training drugs, each
    maps to itself, so (a', b') was the query pair, never a train positive.
    Now one endpoint is swapped for its second-best analogue, so B2 asks
    "does A's closest cousin interact with B?" on S0 too."""
    fps = _analogue_case()                 # d4 ~ d0 at 0.95; d0-d1 is a train positive
    inp = _inputs("S0", fps=fps, train=(0, 1, 2, 3, 4, 5),
                  pairs=((1, 4), (2, 4)), y=(1, 0),
                  train_pairs=((0, 1), (2, 3)))
    s = B.b2_similarity_transfer(inp)
    assert s[0] == pytest.approx(0.95)     # d4 -> d0, and (d0, d1) is documented
    assert s[1] == 0.0                     # no train positive behind (d4, d2)


def test_b2_s0_fallback_leaves_s1_and_s2_untouched():
    """A held-out drug never maps to itself, so the collapse never fires
    there. Guards against the patch changing settings it must not."""
    fps = _analogue_case()
    for setting, pairs in (("S1", ((1, 4), (2, 4))), ("S2", ((4, 5),))):
        inp = _inputs(setting, fps=fps, pairs=pairs, y=tuple([1] * len(pairs)),
                      train_pairs=((0, 1), (2, 3)))
        an, asim, sec, secs = B.nearest_two_train_analogues(inp)
        pa, pb = inp.pairs[:, 0], inp.pairs[:, 1]
        collapsed = (np.minimum(an[pa], an[pb]) == np.minimum(pa, pb)) & \
                    (np.maximum(an[pa], an[pb]) == np.maximum(pa, pb))
        assert not collapsed.any(), setting


def test_best_analogue_is_the_same_from_both_helpers():
    """nearest_two_train_analogues must agree with nearest_train_analogue on
    the best analogue, including tie-breaking (stable sort vs argmax)."""
    fps = _analogue_case()
    fps[2] = fps[0]                                    # a tie: d0 and d2 identical
    inp = _inputs("S1", fps=fps)
    a1, s1 = B.nearest_train_analogue(inp)
    a2, s2, _, _ = B.nearest_two_train_analogues(inp)
    assert np.array_equal(a1, a2) and np.allclose(s1, s2)


def test_unscorable_drugs_are_excluded_from_the_analogue_pool():
    """A drug with no fingerprint cannot be anybody's chemical analogue."""
    fps = _analogue_case()
    inp = _inputs("S1", fps=fps, pairs=((1, 4),), y=(1,))
    assert B.nearest_train_analogue(inp)[0][4] == 0     # d0 is the analogue
    inp.scorable = np.array([False, True, True, True, True, True])
    assert 0 not in inp.analogue_pool()
    assert B.nearest_train_analogue(inp)[0][4] != 0     # d0 no longer eligible


def test_controlled_p70_is_a_subset_of_controlled():
    inp = _inputs("S1", decile=np.array([6, 7, 8, 0, 6, 2], np.int8))
    m = B.strata(inp)
    assert np.all(m["controlled_p70"] <= m["controlled"])
    assert m["controlled_p70"].sum() < m["controlled"].sum()


def test_b2_s2_transfers_through_both_analogues():
    fps = _analogue_case()
    fps[5, :] = 0
    fps[5, 20:39] = 1                                 # d5 is a near copy of d1
    inp = _inputs("S2", fps=fps, pairs=((4, 5),), y=(1,), train_pairs=((0, 1), (2, 3)))
    assert B.b2_similarity_transfer(inp)[0] == pytest.approx(0.95 * 0.95)


# -------------------------------------------------------------------- strata

def test_strata_use_e1_deciles_so_held_out_hubs_are_not_called_low_degree():
    """The handed-over version cut deciles on degree_train, which is 0 for
    every held-out drug: every S2 pair landed in decile 0 and in 'controlled'."""
    dec = np.array([0, 1, 2, 3, 9, 8], np.int8)        # held-out d4, d5 are hubs
    inp = _inputs("S2", pairs=((4, 5),), y=(1,), decile=dec)
    m = B.strata(inp)
    assert m["decile_9"][0] and not m["decile_0"][0]
    assert not m["controlled"][0]


def test_controlled_requires_both_endpoints_below_the_80th_percentile():
    dec = np.array([7, 7, 8, 0, 7, 2], np.int8)
    inp = _inputs("S1", pairs=((0, 4), (2, 5), (3, 5)), y=(1, 0, 1), decile=dec)
    assert list(B.strata(inp)["controlled"]) == [True, False, True]


def test_decile_strata_partition_the_pairs():
    inp = _inputs("S1", decile=np.array([0, 3, 9, 5, 2, 2], np.int8))
    m = B.strata(inp)
    total = sum(m[f"decile_{d}"].astype(int) for d in range(10))
    assert np.all(total == 1)


def test_neighbour_strata_are_per_held_out_endpoint():
    fps = _analogue_case()                             # d4 ~ d0 (0.95); d5 has no analogue
    inp = _inputs("S2", fps=fps, pairs=((4, 5),), y=(1,))
    _, sim = B.nearest_train_analogue(inp)
    m = B.b2_neighbour_strata(inp, sim)
    assert set(m) == {"b2_both_nn", "b2_one_nn", "b2_no_nn"}
    assert m["b2_one_nn"][0] and not m["b2_both_nn"][0]


def test_s1_neighbour_strata_partition_and_s0_has_none():
    inp = _inputs("S1", fps=_analogue_case())
    _, sim = B.nearest_train_analogue(inp)
    m = B.b2_neighbour_strata(inp, sim)
    assert np.all(m["b2_has_nn"] ^ m["b2_no_nn"])
    s0 = _inputs("S0", train=(0, 1, 2, 3, 4, 5), pairs=((0, 2),), y=(1,))
    assert B.b2_neighbour_strata(s0, B.nearest_train_analogue(s0)[1]) == {}


# ---------------------------------------------------- sampler diagnostic

def test_sampler_diagnostic_buckets_by_the_positives_decile():
    """A hub positive whose matched negative drifted to a lower decile must be
    compared in the HUB's decile, where the mismatch is."""
    rng = np.random.default_rng(1)
    n = 200
    degree = np.r_[np.full(100, 500), np.full(100, 50)].astype(np.int32)
    decile = np.r_[np.full(100, 9), np.full(100, 3)].astype(np.int8)
    pos = np.stack([rng.integers(0, 100, n), rng.integers(0, 100, n)], 1)      # hub-hub
    neg = np.stack([rng.integers(0, 100, n), rng.integers(100, 200, n)], 1)    # drifted
    out = B.b1_sampler_diagnostic(pos, neg, degree, decile)
    assert 9 in out and out[9]["auroc"] > 0.95     # the mismatch is visible
    assert 3 not in out                            # no positive lives in decile 3


def test_sampler_diagnostic_is_half_when_matching_holds():
    rng = np.random.default_rng(2)
    degree = rng.integers(10, 1000, 300).astype(np.int32)
    decile = (np.argsort(np.argsort(degree)) * 10 // 300).astype(np.int8)
    pos = rng.integers(0, 300, (2000, 2))
    neg = pos.copy()                               # perfect degree match
    for d, v in B.b1_sampler_diagnostic(pos, neg, degree, decile).items():
        assert v["auroc"] == pytest.approx(0.5), d


def test_sampler_diagnostic_requires_matched_pairs():
    with pytest.raises(ValueError):
        B.b1_sampler_diagnostic(np.zeros((3, 2), int), np.zeros((2, 2), int),
                                np.zeros(5, int), np.zeros(5, np.int8))


# ---------------------------------------------------------------- harness

def test_run_baselines_attaches_prevalence_and_skips_b2_strata_for_others():
    inp = _inputs("S1", fps=_analogue_case())
    res = B.run_baselines(inp)
    assert {r.name for r in res} == {"B0", "B1", "B2"}
    for r in res:
        assert r.prevalence == pytest.approx(r.n_positive / r.n_pairs)
        if r.stratum.startswith("b2_"):
            assert r.name == "B2"


# --------------------------------------------- gate 4 on the real results

from pathlib import Path  # noqa: E402

RESULTS = Path(__file__).resolve().parents[1] / "results" / "baselines_v1.csv"
real = pytest.mark.skipif(not RESULTS.exists(), reason="make eval not run")


@pytest.fixture(scope="module")
def results():
    import pandas as pd
    return pd.read_csv(RESULTS)


@real
def test_gate4_b1_is_exactly_half_on_every_s2_stratum(results):
    s2 = results[(results.baseline == "B1") & (results.setting == "S2")]
    # A stratum with no positives (S2 decile_0) has no defined AUROC; it is
    # not a tripwire event. Every DEFINED value must be exactly 0.5.
    defined = s2[s2.auroc.notna()]
    assert len(defined) >= 40 and (defined.auroc == 0.5).all(), defined[defined.auroc != 0.5]
    undefined = s2[s2.auroc.isna()]
    assert (undefined.n_positive == 0).all() or (undefined.n_positive == undefined.n_pairs).all()


@real
def test_gate4_every_baseline_reports_on_every_setting_grouping_and_label(results):
    full = results[results.stratum == "full"]
    got = set(zip(full.baseline, full.setting, full.grouping, full.label))
    from itertools import product
    want = set(product(["B0", "B1", "B2"], ["S0", "S1", "S2"],
                       ["butina", "fpident"], ["label_all", "label_major"]))
    assert want <= got, sorted(want - got)


@real
def test_gate4_every_row_carries_prevalence_and_degree_skew(results):
    for col in ("prevalence", "skew_ks_vs_train", "median_degree_train",
                "median_degree_test"):
        assert results[col].notna().all(), col


@real
def test_gate4_b0_auprc_equals_realised_prevalence(results):
    b0 = results[(results.baseline == "B0") & results.auprc.notna()]
    assert ((b0.auprc - b0.prevalence).abs() < 1e-6).all()


@real
def test_gate4_b1_reported_per_decile_on_every_split(results):
    b1 = results[(results.baseline == "B1") & results.stratum.str.startswith("decile_")]
    for g in ("butina", "fpident"):
        for s in ("S0", "S1", "S2"):
            assert b1[(b1.grouping == g) & (b1.setting == s)].stratum.nunique() >= 9, (g, s)


@real
def test_gate4_b2_reported_by_neighbour_availability(results):
    b2 = results[results.baseline == "B2"]
    assert {"b2_has_nn", "b2_no_nn"} <= set(b2[b2.setting == "S1"].stratum)
    assert {"b2_both_nn", "b2_one_nn", "b2_no_nn"} <= set(b2[b2.setting == "S2"].stratum)


@real
def test_gate5_b2_has_real_signal_on_s0_after_the_fallback(results):
    """Was 0.500 everywhere on S0 before the second-best fallback."""
    b2 = results[(results.baseline == "B2") & (results.setting == "S0")
                 & (results.stratum == "full") & results.auroc.notna()]
    assert len(b2) and (b2.auroc > 0.52).all(), b2[["grouping", "label", "auroc"]]


@real
def test_gate5_sensitivity_stratum_is_reported(results):
    for g in ("butina", "fpident"):
        for s in ("S0", "S1", "S2"):
            rows = results[(results.grouping == g) & (results.setting == s)
                           & (results.stratum == "controlled_p70")]
            assert len(rows) >= 3, (g, s)


@real
def test_gate5_unscorable_exclusions_are_reported_per_row(results):
    assert results.excluded_unscorable.notna().all()
    assert (results.unscorable_drugs == 24).all()
    # prevalence is recomputed after exclusion, not inherited from Gate 3
    s1 = results[(results.grouping == "butina") & (results.setting == "S1")
                 & (results.stratum == "full") & (results.label == "label_major")]
    assert s1.excluded_unscorable.iloc[0] > 0
    assert abs(s1.prevalence.iloc[0] - 0.130287) > 1e-6


# ------------------------------------------- set-bit comparator (Amendment 2)

def test_setbit_is_the_sum_of_endpoint_set_bits():
    inp = _inputs()
    bits = inp.fps.sum(axis=1)
    expect = bits[inp.pairs[:, 0]] + bits[inp.pairs[:, 1]]
    assert np.array_equal(B.b_setbit(inp), expect.astype(np.float32))


def test_setbit_uses_no_degree_and_no_labels():
    """Size only: changing degree or labels must not change a single score."""
    a = _inputs()
    b = _inputs(degree=np.full(6, 99, np.int32), y=(0, 1, 0, 1))
    assert np.array_equal(B.b_setbit(a), B.b_setbit(b))


def test_setbit_is_symmetric_in_the_pair():
    a = _inputs(pairs=((0, 4), (1, 5)), y=(1, 0))
    b = _inputs(pairs=((4, 0), (5, 1)), y=(1, 0))
    assert np.array_equal(B.b_setbit(a), B.b_setbit(b))


def test_setbit_is_not_in_the_committed_baseline_run():
    """baselines_v1.csv predates Amendment 2 and must stay reproducible:
    set-bit is scored only in final.py's labelled run 2."""
    import inspect
    assert "b_setbit" not in inspect.getsource(B.run_baselines)
