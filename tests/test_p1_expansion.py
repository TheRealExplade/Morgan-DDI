"""P1 expansion wrappers: progress log, exact-diff helper, tolerance comparison, pinned inputs."""

import re

from ddi.evalh import ablation_v2 as V
from ddi.evalh import p1_expansion as X


def test_progress_writes_one_timestamped_line_per_cell(tmp_path, monkeypatch):
    monkeypatch.setattr(X, "PROGRESS", tmp_path / "sub" / "progress.log")
    X.progress("e6:S0:r0", "family=graph")
    X.progress("e6:butina:r0")
    lines = X.PROGRESS.read_text().splitlines()
    assert len(lines) == 2
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ e6:S0:r0 family=graph", lines[0])
    assert lines[1].endswith(" e6:butina:r0")


def test_diff_exact_reports_every_difference_and_nothing_else():
    a = {"x": 1.0, "y": [1, 2, {"z": 0.1}], "w": None}
    assert X.diff_exact(a, {"x": 1.0, "y": [1, 2, {"z": 0.1}], "w": None}) == []
    d = X.diff_exact({**a, "x": 1.0000000001}, a)
    assert d == ["/x: 1.0000000001 vs 1.0"]
    assert X.diff_exact({"k": 1}, {"j": 1})            # a missing key on either side is a difference
    assert X.diff_exact({"y": [1]}, {"y": [1, 2]})


def _report(auprc, thr=0.5):
    z = {"auroc": .8, "auprc": .7}
    return {"raw_validation_auprc": auprc, "threshold": thr,
            "validation": {"in_domain": z}, "test": {"in_domain": z, "emitted": 10, "accepted_precision": .9}}


def test_graph_rows_are_exempt_and_other_families_are_exact(monkeypatch):
    ref = {("S0", f): {"raw_validation_auprc": "0.5", "val_in_domain_auprc": "0.7", "emission_threshold": "0.5",
                       "test_in_domain_auroc": "0.8", "test_in_domain_auprc": "0.7", "test_emitted": "10",
                       "test_accepted_precision": "0.9"} for f in ("random_forest", "graph")}
    monkeypatch.setattr(X, "committed_families", lambda: ref)
    rows = X.compare_cell("S0", "r0", {"report": {"random_forest": _report(0.5), "graph": _report(0.6)}})
    by = {(r["family"], r["field"]): r for r in rows}
    assert by[("random_forest", "raw_validation_auprc")]["exact"] and by[("random_forest", "raw_validation_auprc")]["rule"] == "exact"
    g = by[("graph", "raw_validation_auprc")]
    assert not g["exact"] and g["rule"].startswith("exempt")
    assert all(r["run"] == "r0" for r in rows)


def test_a_none_threshold_matches_an_empty_csv_cell():
    assert X._same("", None) and not X._same("0.5", None)


def test_the_cyp3a4_enzyme_is_pinned_to_the_stage4_inputs():
    e = X.ENZYMES["cyp3a4"]
    assert (e.veith_rows, e.veith_active, e.veith_sha256) == (V.VEITH_ROWS, V.VEITH_ACTIVE, V.VEITH_SHA256)
    assert X.REPEATS == 3 and X.CELLS == ("S0", "butina", "fpident")
