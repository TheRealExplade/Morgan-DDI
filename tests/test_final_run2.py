"""Run 2 (set-bit comparator, Amendment 2): it may only ADD a comparator to
run 1's result set, never produce a P2 number of its own."""

import numpy as np
import pytest

from ddi.evalh import final as F


def test_run2_refuses_without_run1_results(tmp_path, monkeypatch):
    monkeypatch.setattr(F, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(F, "MODELS", tmp_path / "models")
    problems = F.run2_preconditions(radius=2)
    assert any("run 1 has not finished" in p for p in problems)
    assert any("missing" in p for p in problems)
    with pytest.raises(RuntimeError, match="run 2 refused"):
        F.run_setbit()


def test_run2_needs_every_saved_model(tmp_path, monkeypatch):
    res, mod = tmp_path / "results", tmp_path / "models"
    res.mkdir()
    mod.mkdir()
    (res / F.RUN1_RESULTS).write_text("model\n", encoding="utf-8")
    monkeypatch.setattr(F, "RESULTS", res)
    monkeypatch.setattr(F, "MODELS", mod)
    n_expected = len(F.GROUPINGS) * len(F.SEEDS) * 2 * 2      # x (S0,S1) x (json,pkl)
    assert len(F.run2_preconditions(radius=2)) == n_expected
    for g in F.GROUPINGS:
        for s in F.SEEDS:
            for ts in ("S0", "S1"):
                stem = F._model_stem(F.PRIMARY, g, ts, s, 2)
                (mod / f"{stem}.json").write_text("{}")
                (mod / f"{stem}.meta.pkl").write_bytes(b"")
    assert F.run2_preconditions(radius=2) == []


def test_run2_writes_only_its_own_files():
    names = {F.RUN2_ROWS, F.RUN2_PAIRED, F.RUN2_TABLE}
    assert F.RUN1_RESULTS not in names
    assert all("run2" in n for n in names)


def test_default_main_is_still_run1(monkeypatch):
    called = []
    monkeypatch.setattr(F, "run", lambda *a, **k: called.append("run1"))
    monkeypatch.setattr(F, "run_setbit", lambda *a, **k: called.append("run2"))
    monkeypatch.setattr("sys.argv", ["final"])
    F.main()
    monkeypatch.setattr("sys.argv", ["final", "setbit"])
    F.main()
    assert called == ["run1", "run2"]


def test_saved_model_reloads_to_identical_probabilities(tmp_path, monkeypatch):
    """Run 2 reproduces run 1's P2 only if save -> load is exact."""
    from ddi.models import pairwise as P
    monkeypatch.setattr(F, "MODELS", tmp_path)
    rng = np.random.default_rng(0)
    n, bits = 40, P.N_BITS
    fps = rng.integers(0, 2, size=(n, bits)).astype(np.uint8)
    desc = rng.normal(size=(n, 10))
    pairs = np.array([(i, j) for i in range(n) for j in range(i + 1, n)], np.int32)[:400]
    y = (rng.random(len(pairs)) < 0.4).astype(np.uint8)
    model = P.train(pairs[:300], y[:300], pairs[300:], y[300:], fps, desc,
                    np.ones(n), n_rounds=20, seed=0)
    F._save_model(model, "butina", "S0", 0, 2, "label_major")
    back = F._load_model("butina", "S0", 0, 2, "label_major")
    assert np.allclose(model.probabilities(pairs, fps, desc),
                       back.probabilities(pairs, fps, desc), atol=0, rtol=0)
    assert back.best_iteration == model.best_iteration


def test_every_reported_setbit_delta_carries_the_asymmetry_caveat():
    row = {"run": "run2_setbit", "model": "SETBIT", "setting": "S0", "grouping": "butina",
           "stratum": "controlled", "seed": F.SEEDS[0], "auroc": 0.5, "auroc_lo": 0.4,
           "auroc_hi": 0.6, "p2_auroc_run1": 0.8, "b1_auroc": 0.79}
    pd = {"grouping": "butina", "setting": "S0", "stratum": "controlled", "seed": F.SEEDS[0],
          "observed_delta": 0.3, "lo": 0.2, "hi": 0.4}
    table = F._run2_table([row], [{**pd, "metric": "auroc"}, {**pd, "metric": "auprc"}])
    assert F.SETBIT_ASYMMETRY in table
    assert "not an independent control" in F.SETBIT_ASYMMETRY.lower()
