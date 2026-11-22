"""Gate 6: P2 features, applicability domain and output contract.

Model fitting itself is exercised by the real run (results/p2_results_v1.csv);
these tests pin the properties that must hold regardless of what it learns.
"""

import numpy as np
import pytest

from ddi.contracts.records import PairPrediction
from ddi.models import domain as D
from ddi.models import pairwise as P


# --------------------------------------------------- 1. symmetry (Gate 6.1)

def test_pair_features_are_identical_under_swap():
    """pair_features(a,b) == pair_features(b,a), element-wise. An unordered
    pair has no first and second drug."""
    rng = np.random.default_rng(0)
    for _ in range(25):
        fa = rng.integers(0, 2, 1024).astype(np.float32)
        fb = rng.integers(0, 2, 1024).astype(np.float32)
        da, db = rng.normal(size=10), rng.normal(size=10)
        assert np.array_equal(P.pair_features(fa, fb, da, db),
                              P.pair_features(fb, fa, db, da))


def test_pair_features_are_symmetric_in_batch_form():
    rng = np.random.default_rng(1)
    fa = rng.integers(0, 2, (64, 1024)).astype(np.float32)
    fb = rng.integers(0, 2, (64, 1024)).astype(np.float32)
    da, db = rng.normal(size=(64, 10)), rng.normal(size=(64, 10))
    assert np.array_equal(P.pair_features(fa, fb, da, db),
                          P.pair_features(fb, fa, db, da))


def test_raw_concatenation_would_not_be_symmetric():
    """Why the blocks are sums/absolute differences/products: the obvious
    [fa, fb] encoding fails this, and the model would learn an ordering."""
    rng = np.random.default_rng(2)
    fa, fb = rng.integers(0, 2, 8).astype(float), rng.integers(0, 2, 8).astype(float)
    assert not np.array_equal(np.concatenate([fa, fb]), np.concatenate([fb, fa]))


def test_feature_count_matches_the_contract():
    rng = np.random.default_rng(3)
    x = P.pair_features(rng.integers(0, 2, 1024).astype(np.float32),
                        rng.integers(0, 2, 1024).astype(np.float32),
                        rng.normal(size=10), rng.normal(size=10))
    assert len(x) == P.n_features() == 3 * 1024 + 2 * 10


def test_build_batch_is_symmetric_for_swapped_pair_rows():
    rng = np.random.default_rng(4)
    fps = rng.integers(0, 2, (10, 1024)).astype(np.uint8)
    desc = rng.normal(size=(10, 10)).astype(np.float32)
    fwd = P.build_batch(np.array([[2, 7]]), fps, desc)
    rev = P.build_batch(np.array([[7, 2]]), fps, desc)
    assert np.array_equal(fwd, rev)


# ----------------------------------------------- applicability domain

def test_training_drugs_are_in_their_own_domain():
    """A training drug scores 1.0: the model has seen it. (B2's analogue
    search excludes self -- a different question with a different rule.)"""
    rng = np.random.default_rng(5)
    fps = rng.integers(0, 2, (8, 256)).astype(np.uint8)
    train = np.array([0, 1, 2])
    dm = D.max_train_tanimoto(fps, train)
    assert np.allclose(dm[train], 1.0)


def test_pair_domain_is_governed_by_the_weaker_endpoint():
    dm = np.array([1.0, 0.9, 0.25, 0.05], dtype=np.float32)
    pairs = np.array([[0, 1], [0, 2], [2, 3]])
    got = D.pair_domain(dm, pairs)
    assert got == pytest.approx([0.9, 0.25, 0.05], abs=1e-6)   # float32
    assert list(D.in_domain(got)) == [True, False, False]


def test_a_novel_structure_falls_outside_the_domain():
    fps = np.zeros((4, 64), dtype=np.uint8)
    fps[0, :20] = 1
    fps[1, :18] = 1                      # close to drug 0
    fps[2, 20:40] = 1                    # unrelated
    fps[3, 40:44] = 1                    # tiny, unrelated: the novel compound
    dm = D.max_train_tanimoto(fps, np.array([0, 1]))
    assert dm[1] == 1.0
    assert dm[3] < D.MIN_TANIMOTO
    assert not D.in_domain(D.pair_domain(dm, np.array([[0, 3]])))[0]


def test_unscorable_drugs_are_outside_the_domain_by_definition():
    fps = np.zeros((3, 32), dtype=np.uint8)
    fps[0, :10] = 1
    fps[1, :10] = 1
    scorable = np.array([True, True, False])
    dm = D.max_train_tanimoto(fps, np.array([0, 1]), scorable)
    assert dm[2] == 0.0 and not D.in_domain(np.array([dm[2]]))[0]


def test_abstention_report_is_a_rate_not_a_count_only():
    pm = np.array([0.1, 0.2, 0.5, 0.9])
    rep = D.abstention_report(pm)
    assert rep["n_abstained"] == 2 and rep["abstention_rate"] == 0.5
    assert rep["threshold"] == 0.3 and rep["median_pair_tanimoto"] == 0.35


def test_tanimoto_matrix_matches_rdkit_on_real_bits():
    from rdkit import DataStructs
    rng = np.random.default_rng(6)
    bits = rng.integers(0, 2, (5, 128))
    bv = []
    for row in bits:
        v = DataStructs.ExplicitBitVect(128)
        v.SetBitsFromList([int(i) for i in np.flatnonzero(row)])
        bv.append(v)
    mine = D.tanimoto_matrix(bits, bits)
    for i in range(5):
        for j in range(5):
            assert mine[i, j] == pytest.approx(
                DataStructs.TanimotoSimilarity(bv[i], bv[j]), abs=1e-5)


# ------------------------------------------------------- output contract

class _FakeP2(P.P2):
    """A P2 whose probabilities are fixed, so the labelling rules can be
    tested without fitting a booster."""

    def __init__(self, drug_max, prob):
        self.drug_max = np.asarray(drug_max, dtype=np.float32)
        self._prob = prob
        self.model_version = "p2-test"

    def probabilities(self, pairs, fps, desc):
        return np.full(len(pairs), self._prob)


def test_negative_class_is_no_positive_signal_never_no_interaction():
    keys = ["dk_a", "dk_b"]
    m = _FakeP2([1.0, 1.0], prob=0.01)
    out = P.predictions(m, np.array([[0, 1]]), keys, None, None, threshold=0.5)
    assert out[0].label == "no_positive_signal"
    assert "no_interaction" not in {p.label for p in out}


def test_above_threshold_is_potential_interaction_with_a_probability():
    m = _FakeP2([1.0, 1.0], prob=0.9)
    out = P.predictions(m, np.array([[0, 1]]), ["dk_a", "dk_b"], None, None,
                        threshold=0.5)
    assert out[0].label == "potential_interaction"
    assert out[0].calibrated_probability == pytest.approx(0.9)
    assert out[0].in_applicability_domain


def test_outside_the_domain_abstains_and_emits_no_probability():
    """A novel structure must produce an abstention, not a confident guess."""
    m = _FakeP2([1.0, 0.1], prob=0.99)
    out = P.predictions(m, np.array([[0, 1]]), ["dk_a", "dk_b"], None, None,
                        threshold=0.5)
    assert out[0].label == "abstained"
    assert out[0].calibrated_probability is None
    assert not out[0].in_applicability_domain
    assert out[0].max_train_tanimoto == pytest.approx(0.1)


def test_predictions_satisfy_the_contract_and_sort_the_pair_key():
    m = _FakeP2([1.0, 1.0], prob=0.9)
    out = P.predictions(m, np.array([[1, 0]]), ["dk_a", "dk_b"], None, None,
                        threshold=0.5)
    assert isinstance(out[0], PairPrediction)
    assert out[0].pair_key == ("dk_a", "dk_b")        # sorted by the contract


def test_unresolved_keys_are_rejected_by_the_contract():
    m = _FakeP2([1.0, 1.0], prob=0.9)
    with pytest.raises(Exception):
        P.predictions(m, np.array([[0, 1]]), ["dk_unresolved_x", "dk_b"],
                      None, None, threshold=0.5)


# ------------------------------------------------------------ memory shape

def test_quantile_matrix_streams_batches_rather_than_materialising():
    """The iterator must be asked for several batches, not one: the full
    training matrix at float32 is ~1.9 GB."""
    rng = np.random.default_rng(7)
    n = P.BATCH * 2 + 17
    fps = rng.integers(0, 2, (40, 1024)).astype(np.uint8)
    desc = rng.normal(size=(40, 10)).astype(np.float32)
    pairs = rng.integers(0, 40, (n, 2)).astype(np.int32)
    y = rng.integers(0, 2, n).astype(np.uint8)
    it = P._BatchIter(pairs, y, fps, desc)
    seen = []
    while it.next(lambda **kw: seen.append(len(kw["data"]))):
        pass
    assert len(seen) == 3 and seen[0] == P.BATCH and sum(seen) == n
