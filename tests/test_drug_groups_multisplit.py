"""Seed injection for the drug-group multi-split job (protocol section 8)."""
import csv
import json
from pathlib import Path

import numpy as np
import pytest

from ddi.drug_groups import fit
from ddi.evalh import drug_groups_multisplit as M
from ddi.property_ml import evaluate as E

ROOT = Path(__file__).resolve().parents[1]


def _toy():
    rng = np.random.default_rng(0)
    n = 600
    groups = np.repeat(np.arange(n // 3), 3)
    y = rng.integers(0, 2, size=(n, 6))
    return y, groups


def _folds(p):
    return {k: sorted(v.tolist()) for k, v in p[0].items()}


def test_inject_restores_state_and_committed_seed_is_the_identity():
    y, g = _toy()
    plain = _folds(fit.partition(y, g))
    before, orig = E.SEED, fit.partition
    with M.inject(M.COMMITTED, M.COMMITTED):
        assert E.SEED == M.COMMITTED and _folds(fit.partition(y, g)) == plain
    assert E.SEED == before and fit.partition is orig


def test_split_seed_changes_the_partition_and_model_seed_alone_does_not():
    y, g = _toy()
    plain = _folds(fit.partition(y, g))
    with M.inject(20261124, M.COMMITTED):
        assert _folds(fit.partition(y, g)) != plain
        assert E.SEED == M.COMMITTED              # the model seed is back outside the partition call
    with M.inject(M.COMMITTED, 20261125):
        assert _folds(fit.partition(y, g)) == plain
        assert E.SEED == 20261125
    with pytest.raises(RuntimeError):
        with M.inject(20261124, 20261125):
            raise RuntimeError
    assert E.SEED == 20261123


def test_committed_cell_equals_the_committed_result():
    runs = ROOT / "results/drug_groups_multisplit_runs.csv"
    committed = ROOT / "models/drug-groups-v1/evaluation.json"
    if not (runs.exists() and committed.exists()):
        pytest.skip("needs the Job A runs file and the committed model evaluation")
    ev = json.loads(committed.read_text())
    rows = {r["class"]: r for r in csv.DictReader(runs.open()) if r["split_seed"] == "20261123" and r["model_seed"] == "20261123"}
    for tag, supported in ev["supported"].items():
        c = ev["per_class"][tag] if supported else None
        if c is None:
            continue
        t, r = c["test"][c["selected"]], rows[tag]
        assert r["selected_family"] == c["selected"] and (r["gate_pass"] == "True") == c["research_gate"]
        assert int(r["emitted"]) == t["emitted"] and int(r["n_test"]) == t["n"]
        if t["selective_precision"] is not None:
            assert float(r["selective_precision"]) == pytest.approx(t["selective_precision"], abs=1e-12)
