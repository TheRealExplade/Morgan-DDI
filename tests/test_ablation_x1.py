"""Stage-3 helpers: A7 features, the leakage audit, A7-vs-A9 sets, and X1 glue."""

from datetime import date

import numpy as np
import pytest

from ddi.contracts.records import DrugProperties, PropertyClaim, Provenance
from ddi.evalh import ablation as A
from ddi.evalh import ablation_x1 as X


def _table(D=8, seed=0):
    rng = np.random.default_rng(seed)
    mat = {"sub": rng.random((D, 3)) < 0.3, "inh": rng.random((D, 3)) < 0.3,
           "ind": rng.random((D, 3)) < 0.2, "tsub": rng.random((D, 2)) < 0.2,
           "tinh": rng.random((D, 2)) < 0.2}
    vocab = {"sub": ["CYP1A2", "CYP2D6", "CYP3A"], "inh": ["CYP1A2", "CYP2D6", "CYP3A"],
             "ind": ["CYP1A2", "CYP2D6", "CYP3A"], "tsub": ["P-gp", "BCRP"], "tinh": ["P-gp", "BCRP"]}
    return A.PropertyTable([f"k{i}" for i in range(D)], [None] * D, rng.random(D) < 0.6, mat, vocab)


def _claim(field, value, kind="retrieved", conf=None):
    return PropertyClaim(field=field, value=value, provenance=Provenance(
        kind=kind, source="FDA:test" if kind == "retrieved" else "model:test",
        confidence=conf, as_of=date(2026, 1, 1)))


def test_with_predicted_merges_but_does_not_characterise():
    t = _table()
    t.mat["inh"][:, 2] = False
    before = t.char.copy()
    p = X.with_predicted(t, {1: object(), 4: object()})
    assert p.mat["inh"][1, 2] and p.mat["inh"][4, 2] and not t.mat["inh"][1, 2]
    assert p.pred_inh.tolist() == [False, True, False, False, True, False, False, False]
    assert np.array_equal(p.char, before)
    pairs = np.array([(1, 2), (4, 5)])
    fb = p.feature_block(pairs)
    assert fb.shape[1] == t.feature_block(pairs).shape[1] + 3
    assert np.array_equal(fb, p.feature_block(pairs[:, ::-1]))          # symmetric


def test_with_predicted_requires_the_value_in_the_shared_vocabulary():
    t = _table()
    with pytest.raises(ValueError):
        X.with_predicted(t, {0: object()}, value="CYP9Z9")


def test_top_k_picks_the_highest_and_is_reproducible():
    s = np.array([0.1, 0.9, 0.5, 0.9, 0.2])
    m = X.top_k(s, 2)
    assert m.sum() == 2 and m[1] and m[3]
    assert np.array_equal(X.top_k(np.zeros(50), 10), X.top_k(np.zeros(50), 10))


def test_set_precision_bootstrap_identical_sets_have_zero_delta():
    rng = np.random.default_rng(2)
    pairs = np.array([(i, j) for i in range(25) for j in range(i + 1, 25)])
    y = (rng.random(len(pairs)) < 0.3).astype(np.uint8)
    s = rng.random(len(pairs)) < 0.2
    r = X.set_precision_bootstrap(y, s, s, pairs, np.arange(25), n_boot=100)
    assert r["delta"] == 0 and r["lo"] == 0 and r["hi"] == 0
    other = ~s
    r2 = X.set_precision_bootstrap(y, s, other, pairs, np.arange(25), n_boot=100)
    assert abs(r2["delta"] - (y[s].mean() - y[other].mean())) < 1e-12


def test_audit_raises_when_a_heldout_drug_is_in_a_training_pair():
    from ddi.evalh.splits import load
    split = load("butina")
    keys = split.universe
    held = sorted(set(split.drugs_in("test")))[0]
    train = sorted(split.drugs_in("train"))[0]
    pairs = np.array([(keys.index(train), keys.index(held))])

    class Prem:
        version = "x"
    with pytest.raises(AssertionError, match="held-out"):
        X.audit_fit("butina", "S1", keys, pairs, Prem(), None, None, {})


class _Stub:
    """Stands in for A9Findings with one fixed pair, built on the real engine."""

    def __init__(self, findings):
        self._f = findings

        class R:
            intended = []
        self.r = R()

    def findings(self, i, j):
        return self._f

    def risk(self, i, j):
        return bool(self._f)


def _findings(kind_a="retrieved", conf=None):
    from ddi.reasoning.engine import fire, load_templates
    a = DrugProperties(drug_key="dk_a", claims=[_claim("cyp_inhibitor", "CYP3A", kind_a, conf)],
                       coverage={})
    b = DrugProperties(drug_key="dk_b", claims=[_claim("cyp_substrate", "CYP3A")], coverage={})
    tpls = [t for t in load_templates() if t.can_fire and t.rule_id == "R-007"]
    return fire(a, b, templates=tpls), {t.rule_id: t.evidence_class for t in tpls}


def test_x1_glue_agreement_never_raises_a_tier_and_reads_no_label():
    findings, classes = _findings()
    assert findings
    pairs = np.array([(0, 1)])
    keys = ["dk_a", "dk_b"]
    both = X.x1_reconcile(keys, {}, classes, _Stub(findings), pairs, np.array([0]),
                          np.array([0.9]), 0.3, np.array([1.0]))[0]
    assert both["rule"] and both["model"] and both["tier"] == 2     # rule tier, not promoted
    rule_only = X.x1_reconcile(keys, {}, classes, _Stub(findings), pairs, np.array([0]),
                               np.array([0.2]), 0.3, np.array([1.0]))[0]
    assert rule_only["rule"] and not rule_only["model"] and rule_only["tier"] == 2
    model_only = X.x1_reconcile(keys, {}, classes, _Stub([]), pairs, np.array([0]),
                                np.array([0.9]), 0.3, np.array([1.0]))[0]
    assert not model_only["rule"] and model_only["model"] and model_only["tier"] == 4
    below_tau = X.x1_reconcile(keys, {}, classes, _Stub([]), pairs, np.array([0]),
                               np.array([0.4]), 0.3, np.array([1.0]))[0]
    assert not below_tau["model"] and below_tau["tier"] is None      # TAU_MODEL applies on top


def test_a_predicted_premise_gives_tier_three():
    findings, classes = _findings("predicted", 0.8)
    out = X.x1_reconcile(["dk_a", "dk_b"], {}, classes, _Stub(findings), np.array([(0, 1)]),
                         np.array([0]), np.array([0.1]), 0.3, np.array([1.0]))[0]
    assert out["rule"] and out["tier"] == 3
