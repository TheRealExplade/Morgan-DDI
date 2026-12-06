"""Stage-4 helpers: the graph model, the ensemble, the Veith loader's hash guard, the
output redirect, the v2 predictor and the gate that must stay the committed one."""

import subprocess
import sys
from pathlib import Path

import joblib
import numpy as np
import pytest

from ddi.evalh import ablation as A
from ddi.evalh import ablation_p1 as P1
from ddi.evalh import ablation_v2 as V
from ddi.evalh import ablation_v2_down as D
from ddi.property_ml.ensemble import MeanEnsemble
from ddi.property_ml.graph import GraphClassifier, featurize

SMILES = ["CCO", "c1ccccc1", "CC(=O)Oc1ccccc1C(=O)O", "CCN(CC)CC", "c1ccc2ncccc2c1",
          "CC(C)Cc1ccc(cc1)C(C)C(=O)O", "O=C(O)c1ccccc1O", "CCCCCC", "c1ccncc1", "CN1CCCC1",
          "OC1CCCCC1", "ClC(Cl)Cl", "CC(=O)N", "c1ccsc1", "C1CCNCC1", "CCOC(=O)C"] * 4


def _y():
    return np.array([int(("c1" in s) or ("N" in s)) for s in SMILES])


def test_featurize_reverse_edges_are_adjacent_pairs():
    x, src, dst, ef = featurize("CC(=O)O")
    assert len(src) == len(dst) == len(ef) == 6 and len(x) == 4
    assert (src[0::2] == dst[1::2]).all() and (src[1::2] == dst[0::2]).all()


def test_featurize_handles_a_molecule_without_bonds():
    x, src, dst, ef = featurize("[Na+]")
    assert len(x) == 1 and len(src) == 0 and ef.shape == (0, ef.shape[1])


# torch and xgboost each bundle an OpenMP runtime; on macOS, whichever loads second crashes the
# interpreter (in either order). The graph-model tests therefore run in a fresh process that
# never imports xgboost, with the same assertions as before.
_GRAPH_CHECKS = """
import io, sys
import joblib, numpy as np
sys.path.insert(0, ".")
from ddi.property_ml.graph import GraphClassifier
SMILES = %r
y = np.array([int(("c1" in s) or ("N" in s)) for s in SMILES])
kw = dict(depth=3, hidden=32, max_epochs=3, patience=3)
a = GraphClassifier(**kw).fit(SMILES[:48], y[:48], (SMILES[48:], y[48:]))
b = GraphClassifier(**kw).fit(SMILES[:48], y[:48], (SMILES[48:], y[48:]))
pa = a.predict_proba(SMILES[48:])
assert np.array_equal(pa, b.predict_proba(SMILES[48:]))
buf = io.BytesIO()
joblib.dump(a, buf)
buf.seek(0)
assert np.array_equal(joblib.load(buf).predict_proba(SMILES[48:]), pa)
assert np.allclose(pa.sum(axis=1), 1) and ((pa >= 0) & (pa <= 1)).all()
m = GraphClassifier(depth=3, hidden=16, max_epochs=4, patience=4).fit(
    SMILES[:48], y[:48], (SMILES[48:], y[48:]))
assert len(m.history) == 4 and m.best_epoch == int(np.argmax(m.history))
print("graph-ok")
"""


def test_graph_model_is_deterministic_pickles_and_selects_its_epoch_on_validation_only():
    pytest.importorskip("torch")
    root = Path(__file__).resolve().parents[1]
    done = subprocess.run([sys.executable, "-I", "-c", _GRAPH_CHECKS % (SMILES,)], cwd=root,
                          capture_output=True, text=True, timeout=300)
    assert done.returncode == 0 and "graph-ok" in done.stdout, done.stdout + done.stderr


def test_mean_ensemble_is_the_unweighted_mean():
    class Fixed:
        def __init__(self, p):
            self.p = np.asarray(p)

        def predict_proba(self, x):
            return np.column_stack([1 - self.p, self.p])

    e = MeanEnsemble([Fixed([.2, .8]), Fixed([.6, .4])], ["a", "b"])
    assert np.allclose(e.predict_proba(None)[:, 1], [.4, .6])


def test_veith_loader_refuses_a_file_with_a_different_hash(tmp_path, monkeypatch):
    f = tmp_path / "veith.csv"
    f.write_text("Drug_ID,Drug,Y\n1,CCO,0\n")
    monkeypatch.setattr(V, "VEITH_CSV", f)
    with pytest.raises(SystemExit, match="hash"):
        V.load_veith()


def test_the_recorded_veith_counts_are_the_protocols():
    assert (V.VEITH_ROWS, V.VEITH_ACTIVE) == (12328, 5110)
    assert V.VEITH_SHA256 == "471c1f8c3462ec4109f05d53b956c8404c4d25f64880800a47eb4f8ce109ae87"
    assert V.GRAPH_DEPTHS == (3, 5) and V.FINGERPRINT_FAMILIES == ("random_forest", "xgboost", "rbf_svm")


def test_the_gate_is_the_committed_one_and_unchanged():
    ok = {"threshold": .7, "test": {"emitted": 40, "accepted_precision": .9,
                                     "in_domain": {"ci95": {"precision": [.8, .95],
                                                            "auprc_minus_descriptor": [.01, .2]}}}}
    assert P1.gate(ok, ok["test"])[0]
    for k, v in (("emitted", 14), ("accepted_precision", .74)):
        bad = {**ok, "test": {**ok["test"], k: v}}
        assert not P1.gate(bad, bad["test"])[0]
    low = {**ok, "test": {**ok["test"], "in_domain": {"ci95": {"precision": [.64, .95],
                                                               "auprc_minus_descriptor": [.01, .2]}}}}
    assert not P1.gate(low, low["test"])[0]
    zero = {**ok, "test": {**ok["test"], "in_domain": {"ci95": {"precision": [.8, .95],
                                                                "auprc_minus_descriptor": [0.0, .2]}}}}
    assert not P1.gate(zero, zero["test"])[0]
    assert not P1.gate({**ok, "threshold": None}, ok["test"])[0]
    assert P1.NEAR == 0.85 and P1.P1_SEED == 20261123


def test_redirect_renames_outputs_and_never_touches_the_committed_names(tmp_path, monkeypatch):
    monkeypatch.setattr(D, "SCRATCH", tmp_path / "scratch")
    monkeypatch.setattr(D, "RESULTS", tmp_path / "results")
    seen = {}
    monkeypatch.setattr(A, "_write", lambda p, rows: seen.setdefault(Path(p), rows))
    with D.redirect("v2"):
        A._write(Path("results/ablation_stage3_a7_paired_v1.csv"), [{"a": 1}])
        A._write(Path("results/ablation_stage2_a9_v1.csv"), [{"a": 1}])
        with pytest.raises(RuntimeError):
            A._write(Path("results/other.csv"), [])
    assert {p.name for p in seen} == {"ablation_stage4_v2_a7_paired.csv", "ablation_stage4_v2_a9.csv"}
    assert A._write.__name__ == "<lambda>"          # restored on exit


def test_exclusion_drops_skeleton_and_near_duplicates_and_keeps_the_rest():
    keys = ["AAAAAAAAAAAAAA-X", "AAAAAAAAAAAAAA-Y", "BBBBBBBBBBBBBB-X", "CCCCCCCCCCCCCC-X"]
    fps = np.zeros((4, 64), dtype=np.uint8)
    fps[2, :10] = 1
    fps[3, 40:50] = 1
    held = np.zeros((1, 64), dtype=np.uint8)
    held[0, :10] = 1                                # identical to row 2
    drop, by_skel, by_sim = P1.exclusion_mask(keys, fps, {"AAAAAAAAAAAAAA"}, held)
    assert drop.tolist() == [True, True, True, False]
    assert by_skel.tolist() == [True, True, False, False] and by_sim.tolist() == [False, False, True, False]


def test_v2_predictor_agrees_with_the_base_predictor_on_the_committed_artifact():
    from ddi.data.store import default_store
    from ddi.property_ml import runtime as R
    path = P1.COMMITTED / "model.joblib"
    if not path.exists():
        pytest.skip("committed P1 artifact not present")
    from ddi.evalh.runner import Data
    store = default_store()
    try:
        keys = Data("butina", A._chosen()["radius"], A.LABEL).keys[:80]
    except Exception:                                # noqa: BLE001 - no committed split in this checkout
        pytest.skip("universe not available")
    drugs = [d for d in (store.get_drug(k) for k in keys) if d is not None]
    base = R.Predictor(joblib.load(path)).assess(drugs, store)
    new = D.V2Predictor(joblib.load(path)).assess(drugs, store)
    assert base == new
