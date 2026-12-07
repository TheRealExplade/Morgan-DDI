"""E2 helpers: group-nested subsampling, the pre-stated labels, repeat verdicts."""

import numpy as np

from ddi.evalh import p1_expansion_e2 as E2


def _groups():
    rng = np.random.default_rng(0)
    return rng.integers(0, 120, size=1500)


def test_subsample_never_splits_a_group_and_is_nested():
    g = _groups()
    pool = np.arange(len(g))
    small = E2.sample_by_group(pool, g, 300, 7)
    big = E2.sample_by_group(pool, g, 900, 7)
    for s in (small, big):
        chosen = set(g[s].tolist())
        assert set(pool[np.isin(g, list(chosen))].tolist()) == set(s.tolist())       # whole groups only
    assert set(small.tolist()) <= set(big.tolist())                                   # nested
    assert abs(len(small) - 300) < 40 and abs(len(big) - 900) < 40


def test_subsample_is_deterministic_per_seed_and_differs_across_seeds():
    g = _groups()
    pool = np.arange(len(g))
    a = E2.sample_by_group(pool, g, 400, 1)
    assert np.array_equal(a, E2.sample_by_group(pool, g, 400, 1))
    assert not np.array_equal(a, E2.sample_by_group(pool, g, 400, 2))


def test_subsample_draws_only_from_the_given_pool():
    g = _groups()
    pool = np.arange(0, len(g), 2)
    assert set(E2.sample_by_group(pool, g, 200, 3).tolist()) <= set(pool.tolist())


def test_q1_label_requires_all_four_pre_stated_conditions():
    chembl = [(600, .50), (1200, .55), (1800, .60), (2140, .64)]
    screen = [(600, .55), (1200, .58), (1800, .62), (2140, .66)]
    assert E2.label_q1({"chembl": chembl, "screen": screen}, "chembl_test")["label"] == "volume explains it"
    flat = [(n, .58) for n, _ in chembl]
    assert E2.label_q1({"chembl": flat, "screen": screen}, "chembl_test")["label"] == "not explained by volume"
    low = [(600, .30), (1200, .40), (1800, .48), (2140, .56)]                          # rises but ends under 0.60
    assert E2.label_q1({"chembl": low, "screen": screen}, "chembl_test")["label"] == "not explained by volume"
    source = [(n, lb + .20) for n, lb in screen]                                       # the screen alone does far better
    assert E2.label_q1({"chembl": chembl, "screen": source}, "chembl_test")["label"] == "not explained by volume"
    dip = [(600, .50), (1200, .60), (1800, .55), (2140, .64)]                          # a drop of 0.05 between steps
    assert E2.label_q1({"chembl": dip, "screen": screen}, "chembl_test")["label"] == "not explained by volume"
    assert E2.label_q1({"chembl": chembl[:1], "screen": screen}, "chembl_test")["label"] == "pending"


def test_q2_label_needs_a_monotone_rise_of_at_least_two_splits():
    assert E2.label_q2(1, 2, 3) == "split-dependence shrinks with volume"              # rise of exactly 2
    assert E2.label_q2(2, 2, 3) == "not shown to shrink with volume"                   # rise of only 1
    assert E2.label_q2(1, 2, 4) == "split-dependence shrinks with volume"
    assert E2.label_q2(2, 1, 4) == "not shown to shrink with volume"                   # not monotone
    assert E2.label_q2(3, 3, 3) == "not shown to shrink with volume"
    assert E2.RISE == .05 and E2.DROP_TOL == .02 and E2.NEAR_TARGET == .60 and E2.SOURCE_MARGIN == .05


def _run(rep, gate, dep=True):
    return {"rep": rep, "folds": {"chembl_test": {"gate_pass": gate, "graph_dependent": dep}}}


def test_a_graph_dependent_verdict_needs_four_agreeing_fits():
    assert E2.verdict([_run(0, True)], "chembl_test")["status"] == "pending"
    assert E2.verdict([_run(i, True) for i in range(4)], "chembl_test")["status"] == "pass"
    mixed = [_run(0, True), _run(1, True), _run(2, False), _run(3, True)]
    v = E2.verdict(mixed, "chembl_test")
    assert v["status"] == "graph-unstable" and not v["passes"]
    assert E2.verdict([_run(0, False, dep=False)], "chembl_test")["status"] == "fail"


def test_the_batch_reports_a_skipped_fit_after_the_cutoff_and_does_not_start_it(monkeypatch, tmp_path):
    import time
    started = []
    monkeypatch.setattr(E2.subprocess, "Popen", lambda *a, **k: started.append(a))
    monkeypatch.setattr(E2, "OUT", tmp_path)
    monkeypatch.setattr(E2, "_T0", [time.time() - E2.NO_NEW_FITS_S - 5])
    assert E2._batch([("pooled", "f0.25", 1, 0)]) is False and not started
    monkeypatch.setattr(E2, "_T0", [time.time() - E2.HARD_STOP_S - 5])
    assert E2._batch([("pooled", "f0.25", 1, 0)]) is False
    monkeypatch.setattr(E2, "_T0", [time.time()])
    assert E2._batch([]) is True                    # nothing to run is not a failure
