"""Step 3 driver: the context managers point the committed stage-2/3 code at the new enzyme
and restore everything afterwards."""
import json

from ddi.evalh import ablation as A
from ddi.evalh import ablation_p1 as P1
from ddi.evalh import ablation_x1 as X1
from ddi.evalh import p1_expansion_down as Dn


def test_use_enzyme_swaps_paths_and_rule_value_and_restores(monkeypatch, tmp_path):
    for c in Dn.CELLS:
        (tmp_path / "cyp2c9" / c).mkdir(parents=True)
        (tmp_path / "cyp2c9" / c / "model.joblib").write_bytes(b"x")
        (tmp_path / "cyp2c9" / c / "audit.json").write_text(json.dumps({"gate_pass": True}))
    monkeypatch.setattr(Dn, "EXPORT", tmp_path)
    seen = {}
    saved = (P1.OUT, P1.COMMITTED, X1.with_predicted)
    monkeypatch.setattr(X1, "with_predicted", lambda table, claims, value="CYP3A": seen.setdefault("v", value))
    with Dn.use_enzyme("cyp2c9"):
        assert P1.COMMITTED == tmp_path / "cyp2c9" / "S0" and P1.OUT == tmp_path / "cyp2c9" / "view"
        X1.with_predicted(None, {})
        assert seen["v"] == "CYP2C9"
    assert (P1.OUT, P1.COMMITTED) == saved[:2]


def test_redirect_renames_stage_outputs_and_restores(monkeypatch, tmp_path):
    written = []
    monkeypatch.setattr(A, "_write", lambda path, rows: written.append(path))
    monkeypatch.setattr(Dn, "RESULTS", tmp_path)
    cache = X1.CACHE
    with Dn.redirect("cyp1a2"):
        A._write(tmp_path / "ablation_stage2_a9_v1.csv", [])
        assert X1.CACHE != cache
    assert written == [tmp_path / "p1_expansion_step3_cyp1a2_a9.csv"] and X1.CACHE == cache


def test_rule_values_are_the_stored_enzyme_names():
    assert Dn._rule_value("cyp2c9") == "CYP2C9" and Dn._rule_value("cyp1a2") == "CYP1A2"
