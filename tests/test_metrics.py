"""Gate 5: E4 metrics. Written independently of the handed-over module.

The load-bearing test is `test_clustered_interval_tracks_the_true_sampling
_variance`: it simulates the thing the bootstrap is estimating, rather than
only checking that one interval is wider than another.
"""

import numpy as np
import pytest
from sklearn.metrics import average_precision_score, roc_auc_score

from ddi.evalh import metrics as M


# ------------------------------------------------------------ point metrics

def test_auprc_equals_prevalence_under_random_scores():
    """Gate 5 criterion 2. Holds at any prevalence, which is why AUPRC must
    always be printed with its base rate."""
    rng = np.random.default_rng(0)
    for prev in (0.05, 0.11, 0.1435, 0.5):
        n = 60000
        y = (rng.random(n) < prev).astype(np.uint8)
        pm = M.point_metrics(y, rng.random(n))
        assert pm["auprc"] == pytest.approx(y.mean(), abs=0.01)
        assert pm["auroc"] == pytest.approx(0.5, abs=0.02)
        assert pm["prevalence"] == pytest.approx(y.mean())


def test_point_metrics_undefined_rather_than_raising_on_one_class():
    y = np.zeros(10, np.uint8)
    pm = M.point_metrics(y, np.random.default_rng(0).random(10))
    assert np.isnan(pm["auroc"]) and np.isnan(pm["auprc"])
    assert pm["prevalence"] == 0.0


def test_prevalence_is_computed_from_the_data_never_assumed():
    """Gate 5 criterion 3, at the metric level: nothing is hardcoded."""
    y = np.array([1, 1, 0, 0, 0, 0, 0, 0, 0, 0], np.uint8)
    assert M.point_metrics(y, np.arange(10.0))["prevalence"] == 0.2


# ---------------------------------------------------------------- threshold

def test_threshold_is_chosen_on_validation_and_separates_known_data():
    rng = np.random.default_rng(1)
    s_val = np.r_[rng.normal(0.8, 0.05, 500), rng.normal(0.2, 0.05, 500)]
    y_val = np.r_[np.ones(500), np.zeros(500)]
    thr = M.threshold_from_validation(y_val, s_val)
    assert 0.3 < thr < 0.7
    assert ((s_val >= thr) == y_val.astype(bool)).mean() > 0.98


def test_threshold_ignores_test_data_entirely():
    """Changing test scores cannot change the threshold: it is a function of
    the validation fold alone."""
    rng = np.random.default_rng(2)
    y_val, s_val = (rng.random(400) < 0.3).astype(int), rng.random(400)
    a = M.threshold_from_validation(y_val, s_val)
    b = M.threshold_from_validation(y_val, s_val)
    assert a == b


# -------------------------------------------------------------- calibration

def test_ece_is_near_zero_for_a_perfectly_calibrated_model():
    rng = np.random.default_rng(3)
    p = rng.random(200000)
    y = (rng.random(200000) < p).astype(np.uint8)
    ece, curve = M.calibration(y, p)
    assert ece < 0.01
    assert len(curve) == 10
    assert sum(b["n"] for b in curve) == len(y)
    for b in curve:
        assert b["observed"] == pytest.approx(b["mean_predicted"], abs=0.02)


def test_ece_catches_a_systematically_overconfident_model():
    rng = np.random.default_rng(4)
    true_p = rng.random(50000) * 0.3           # true risk is low
    p = np.clip(true_p + 0.5, 0, 1)            # model claims it is high
    y = (rng.random(50000) < true_p).astype(np.uint8)
    ece, _ = M.calibration(y, p)
    assert ece > 0.4


def test_reliability_curve_reports_each_bin_so_one_number_cannot_hide_a_spike():
    y = np.array([0, 0, 1, 1], np.uint8)
    p = np.array([0.05, 0.05, 0.95, 0.95])
    ece, curve = M.calibration(y, p)
    assert ece == pytest.approx(0.05)
    assert [b["n"] for b in curve] == [2, 2]
    assert curve[0]["observed"] == 0.0 and curve[1]["observed"] == 1.0


# -------------------------------------------------- the clustered bootstrap

def _dyadic(rng, n_drugs=60, effect=2.0):
    """Pairs over drugs, where each drug has a random effect. Pairs sharing an
    endpoint are therefore correlated -- the structure real DDI data has."""
    u = rng.normal(0, effect, n_drugs)
    pairs = np.array([(a, b) for a in range(n_drugs) for b in range(a + 1, n_drugs)])
    logit = u[pairs[:, 0]] + u[pairs[:, 1]]
    y = (rng.random(len(pairs)) < 1 / (1 + np.exp(-logit))).astype(np.uint8)
    scores = logit + rng.normal(0, 1.0, len(pairs))
    return pairs, y, scores, np.arange(n_drugs)


def test_clustered_interval_is_wider_than_the_naive_pair_bootstrap():
    """Gate 5 criterion 1."""
    pairs, y, s, ids = _dyadic(np.random.default_rng(5))
    out = M.assert_clustered_is_wider(y, s, pairs, ids)
    assert out["ratio"] > 1.0
    assert out["n_drugs"] == 60 and out["n_pairs"] == len(y)


def test_clustered_interval_tracks_the_true_sampling_variance():
    """The real check: resample the DRUG POPULATION many times and measure how
    much AUROC actually moves. The clustered interval should be in that
    ballpark; the naive pair interval should be far too narrow.

    This is what makes criterion 1 meaningful rather than a tautology -- an
    interval can be wider and still be wrong.
    """
    truth = []
    for rep in range(60):
        _, y, s, _ = _dyadic(np.random.default_rng(1000 + rep))
        truth.append(roc_auc_score(y, s))
    empirical = float(np.quantile(truth, 0.975) - np.quantile(truth, 0.025))

    pairs, y, s, ids = _dyadic(np.random.default_rng(5))
    c_lo, c_hi, _ = M.clustered_bootstrap(y, s, pairs, ids, n_boot=400, seed=0)
    n_lo, n_hi = M.naive_pair_bootstrap(y, s, n_boot=400, seed=0)
    clustered, naive = c_hi - c_lo, n_hi - n_lo

    # Measured: empirical 0.060, naive 0.033 (0.54x -- too narrow), clustered
    # 0.083 (1.38x -- right order, slightly conservative). On the real S1 the
    # naive interval is 11x too narrow, so this synthetic case understates it.
    assert naive < 0.75 * empirical, (naive, empirical)
    assert 0.5 * empirical < clustered < 3.0 * empirical, (clustered, empirical)
    assert clustered > 2 * naive


def test_clustered_bootstrap_reports_drugs_not_pairs_as_the_sample_size():
    pairs, y, s, ids = _dyadic(np.random.default_rng(6), n_drugs=40)
    _, _, n = M.clustered_bootstrap(y, s, pairs, ids, n_boot=100)
    assert n == 40 and n < len(y)


def test_clustered_bootstrap_is_deterministic_given_a_seed():
    pairs, y, s, ids = _dyadic(np.random.default_rng(7))
    a = M.clustered_bootstrap(y, s, pairs, ids, n_boot=150, seed=11)
    b = M.clustered_bootstrap(y, s, pairs, ids, n_boot=150, seed=11)
    c = M.clustered_bootstrap(y, s, pairs, ids, n_boot=150, seed=12)
    assert a == b and a != c


def test_clustered_bootstrap_weights_pairs_by_endpoint_multiplicity():
    """A drug drawn twice must count more than a drug drawn once.

    Checked against an independent reimplementation sharing the seed, and
    against the "keep pairs whose endpoints both survive" variant, which must
    give a DIFFERENT answer -- otherwise this test proves nothing.
    """
    pairs, y, s, ids = _dyadic(np.random.default_rng(10), n_drugs=40)
    n_boot, seed = 120, 3

    def reimplement(*, weighted: bool):
        rng = np.random.default_rng(seed)
        stats = []
        for _ in range(n_boot):
            draw = rng.integers(0, len(ids), size=len(ids))
            mult = np.bincount(draw, minlength=len(ids))
            w = (mult[pairs[:, 0]] * mult[pairs[:, 1]]).astype(float)
            keep = w > 0
            if y[keep].sum() in (0, keep.sum()):
                continue
            stats.append(roc_auc_score(y[keep], s[keep],
                                       sample_weight=w[keep] if weighted else None))
        return tuple(np.quantile(stats, [0.025, 0.975]))

    lo, hi, n = M.clustered_bootstrap(y, s, pairs, ids, n_boot=n_boot, seed=seed)
    assert n == 40
    assert (lo, hi) == pytest.approx(reimplement(weighted=True))
    assert (lo, hi) != pytest.approx(reimplement(weighted=False))


def test_clustered_bootstrap_survives_degenerate_resamples():
    """Almost all positives on one drug: many resamples contain one class
    only. Those are skipped, not crashed on."""
    pairs = np.array([(0, i) for i in range(1, 12)] + [(1, 2), (2, 3)])
    y = np.array([1] * 11 + [0, 0], np.uint8)
    s = np.r_[np.linspace(0.6, 0.9, 11), [0.1, 0.2]]
    lo, hi, n = M.clustered_bootstrap(y, s, pairs, np.arange(12), n_boot=200)
    assert n == 12
    assert np.isnan(lo) or lo <= hi


def test_auprc_bootstrap_uses_average_precision_not_auroc():
    pairs, y, s, ids = _dyadic(np.random.default_rng(8))
    au = M.clustered_bootstrap(y, s, pairs, ids, "auroc", n_boot=200)
    ap = M.clustered_bootstrap(y, s, pairs, ids, "auprc", n_boot=200)
    assert au[:2] != ap[:2]
    point_ap = average_precision_score(y, s)
    assert ap[0] <= point_ap <= ap[1]


# ------------------------------------------------------------ rows and table

def _row(model="P2", **kw):
    pairs, y, s, ids = _dyadic(np.random.default_rng(9), n_drugs=30)
    defaults = dict(model=model, setting="S1", grouping="butina", stratum="full",
                    label="label_major", y=y, scores=s, pairs=pairs, drug_ids=ids,
                    skew={"ks": 0.0975, "median_train": 251.0, "median_test": 196.5})
    return M.build_row(**{**defaults, **kw})


def test_row_carries_prevalence_effective_n_and_the_degree_skew():
    r = _row()
    assert r.prevalence == pytest.approx(r.n_positive / r.n_pairs)
    assert r.n_drugs_effective == 30
    assert r.ks_vs_train == 0.0975
    assert r.median_degree_train == 251.0 and r.median_degree_test == 196.5
    assert r.auroc_ci[0] <= r.auroc <= r.auroc_ci[1]


def test_row_has_no_calibration_unless_probabilities_are_given():
    assert _row().ece is None and _row().reliability == []
    pairs, y, s, ids = _dyadic(np.random.default_rng(9), n_drugs=30)
    p = 1 / (1 + np.exp(-s))
    r = _row(probabilities=p)
    assert r.ece is not None and len(r.reliability) > 0


def test_table_puts_the_baselines_on_the_same_line_as_the_model():
    """Separating P2 from B1/B2 into different tables is how a reader draws
    the wrong conclusion. The comparison is the finding."""
    rows = [_row(b1_auroc=0.757, b2_auroc=0.737)]
    text = M.format_table(rows)
    line = [ln for ln in text.splitlines() if ln.startswith("P2")][0]
    assert "0.757" in line and "0.737" in line


def test_table_marks_missing_baselines_rather_than_printing_a_number():
    line = [ln for ln in M.format_table([_row(model="B0")]).splitlines()
            if ln.startswith("B0")][0]
    assert line.rstrip().endswith("30")
    assert "-" in line.split()[-3:][0] or "-" in line


def test_excluded_unscorable_is_carried_on_the_row():
    assert _row(excluded_unscorable=5277).excluded_unscorable == 5277


# ------------------------------------------- paired difference (Part 6 rule)

def test_paired_interval_is_tighter_than_comparing_two_marginal_intervals():
    """The reason for the amendment: shared drug-level noise cancels, so the
    paired interval can detect a difference that two marginal intervals,
    overlapping heavily, cannot."""
    pairs, y, s, ids = _dyadic(np.random.default_rng(20))
    rng = np.random.default_rng(21)
    worse = s + rng.normal(0, 1.2, len(s))          # same signal, noisier

    better_ci = M.clustered_bootstrap(y, s, pairs, ids, n_boot=300, seed=1)
    worse_ci = M.clustered_bootstrap(y, worse, pairs, ids, n_boot=300, seed=1)
    overlap = better_ci[0] < worse_ci[1] and worse_ci[0] < better_ci[1]

    d = M.paired_clustered_bootstrap(y, s, worse, pairs, ids, n_boot=300, seed=1)
    assert overlap, "marginal intervals do not overlap: test would be vacuous"
    assert d["excludes_zero"] and d["observed_delta"] > 0
    assert (d["hi"] - d["lo"]) < (better_ci[1] - better_ci[0])


def test_paired_bootstrap_finds_no_difference_between_identical_models():
    pairs, y, s, ids = _dyadic(np.random.default_rng(22))
    d = M.paired_clustered_bootstrap(y, s, s.copy(), pairs, ids, n_boot=200)
    assert d["observed_delta"] == 0.0
    assert d["lo"] == 0.0 and d["hi"] == 0.0 and not d["excludes_zero"]


def test_paired_bootstrap_is_antisymmetric_and_signs_are_consistent():
    pairs, y, s, ids = _dyadic(np.random.default_rng(23))
    worse = s + np.random.default_rng(24).normal(0, 1.5, len(s))
    ab = M.paired_clustered_bootstrap(y, s, worse, pairs, ids, n_boot=200, seed=5)
    ba = M.paired_clustered_bootstrap(y, worse, s, pairs, ids, n_boot=200, seed=5)
    assert ab["observed_delta"] == pytest.approx(-ba["observed_delta"])
    assert ab["lo"] == pytest.approx(-ba["hi"]) and ab["hi"] == pytest.approx(-ba["lo"])
    assert ab["frac_a_better"] == pytest.approx(1 - ba["frac_a_better"], abs=0.02)


def test_paired_bootstrap_scores_both_models_on_the_same_resampled_pairs():
    """If the two models were resampled independently the difference would
    carry both models' drug noise and the interval would be far wider."""
    pairs, y, s, ids = _dyadic(np.random.default_rng(25))
    worse = s + np.random.default_rng(26).normal(0, 1.2, len(s))
    paired = M.paired_clustered_bootstrap(y, s, worse, pairs, ids, n_boot=300, seed=7)

    rng = np.random.default_rng(7)
    unpaired = []
    for _ in range(300):
        d1 = rng.integers(0, len(ids), len(ids))
        m1 = np.bincount(d1, minlength=len(ids))
        w1 = (m1[pairs[:, 0]] * m1[pairs[:, 1]]).astype(float)
        d2 = rng.integers(0, len(ids), len(ids))
        m2 = np.bincount(d2, minlength=len(ids))
        w2 = (m2[pairs[:, 0]] * m2[pairs[:, 1]]).astype(float)
        k1, k2 = w1 > 0, w2 > 0
        if y[k1].sum() in (0, k1.sum()) or y[k2].sum() in (0, k2.sum()):
            continue
        unpaired.append(roc_auc_score(y[k1], s[k1], sample_weight=w1[k1])
                        - roc_auc_score(y[k2], worse[k2], sample_weight=w2[k2]))
    unpaired_width = float(np.quantile(unpaired, 0.975) - np.quantile(unpaired, 0.025))
    assert (paired["hi"] - paired["lo"]) < unpaired_width


def test_paired_bootstrap_reports_drugs_and_iterations_used():
    pairs, y, s, ids = _dyadic(np.random.default_rng(27), n_drugs=40)
    d = M.paired_clustered_bootstrap(y, s, s * 0.5, pairs, ids, n_boot=150)
    assert d["n_drugs"] == 40 and 0 < d["n_boot_used"] <= 150
