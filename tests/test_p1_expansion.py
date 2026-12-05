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


def test_diff_close_tolerates_ulp_float_noise_but_not_real_changes():
    d, worst = X.diff_close({"a": 0.1 + 0.2, "b": [1, "x"]}, {"a": 0.3, "b": [1, "x"]})
    assert d == [] and 0 < worst < 1e-15
    assert X.diff_close({"a": 0.31}, {"a": 0.3})[0]
    assert X.diff_close({"a": 1}, {"a": 2})[0] and X.diff_close({"a": 1}, {})[0]


def _run(variant, seed, rep, gate, dep):
    return {"variant": variant, "seed": seed, "rep": rep,
            "audit": {"gate_pass": gate, "graph_dependent": dep}}


def _all_runs(split_pass, all_pass, dep=False):
    runs = [_run("both", 20261123, r, True, dep) for r in range(4 if dep else 1)]
    for sd, g in zip(range(20261124, 20261128), split_pass):
        runs += [_run("split", sd, r, g, dep) for r in range(4 if dep else 1)]
    for sd, g in zip(range(20261124, 20261128), all_pass):
        runs += [_run("all", sd, r, g, dep) for r in range(4 if dep else 1)]
    return runs


def test_plan_runs_the_committed_seed_once():
    p = X.plan()
    assert p[0] == ("both", 20261123) and len(p) == 9 and len(set(p)) == 9


def test_admission_follows_the_pre_registered_rule():
    f = lambda sp, al, **kw: X.admission(X.verdicts(_all_runs(sp, al, **kw)), 0.8, 100)
    assert f([1, 1, 1, 0], [0, 0, 0, 0])["label"] == "admitted"            # 4 of 5 split-only splits
    assert f([1, 1, 0, 0], [1, 1, 1, 1])["label"] == "split-dependent"
    out = f([1, 1, 1, 1], [1, 1, 1, 1], dep=True)
    assert out["label"] == "admitted" and out["splits_passed_all_vary"] == 5


def test_a_graph_dependent_verdict_that_disagrees_across_repeats_does_not_pass():
    runs = _all_runs([1, 1, 1, 1], [1, 1, 1, 1], dep=True)
    runs[1]["audit"]["gate_pass"] = False                                   # one repeat of the base fit fails
    v = X.verdicts(runs)
    assert v[("both", 20261123)]["status"] == "graph-unstable" and not v[("both", 20261123)]["passes"]
    assert X.admission(v, 0.8, 100)["label"] == "not admitted"


def test_missing_repeats_leave_the_verdict_pending_not_passing():
    runs = [r for r in _all_runs([1, 1, 1, 1], [1, 1, 1, 1], dep=True) if r["rep"] == 0]
    assert X.admission(X.verdicts(runs), 0.8, 100)["label"] == "pending"


def test_screen_driven_label_when_the_chembl_rows_fail_the_floor():
    v = X.verdicts(_all_runs([1, 1, 1, 1], [1, 1, 1, 1]))
    assert X.admission(v, 0.70, 100)["pass_driven_by_screen_rows"]
    assert X.admission(v, 0.80, 10)["pass_driven_by_screen_rows"]
    assert not X.admission(v, 0.80, 100)["pass_driven_by_screen_rows"]


def test_pool_decision_uses_the_500_75_75_rule():
    assert X.pool_decision(500, 75, 75) == "pooled"
    assert X.pool_decision(499, 100, 100) == "veith_only" and X.pool_decision(900, 74, 800) == "veith_only"


def test_without_structures_removes_rows_consistently_across_every_array():
    import numpy as np
    P = {"arrays": {"keys": np.array(["A-1", "B-1", "C-1"]), "fps": np.arange(6).reshape(3, 2), "names": np.array(["x"])},
         "smiles": ["a", "b", "c"], "molecules": [{"k": 1}, {"k": 2}, {"k": 3}], "report": {}}
    Q = X.without_structures(P, {"B-1"})
    assert Q["arrays"]["keys"].tolist() == ["A-1", "C-1"] and Q["arrays"]["fps"].tolist() == [[0, 1], [4, 5]]
    assert Q["smiles"] == ["a", "c"] and [m["k"] for m in Q["molecules"]] == [1, 3]
    assert Q["arrays"]["names"].tolist() == ["x"] and len(P["molecules"]) == 3
