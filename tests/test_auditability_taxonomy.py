import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("auditability_taxonomy", ROOT / "scripts/auditability_taxonomy.py")
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)


def test_page_parsing():
    assert A.pages("Stockley's Drug Interactions, 9th ed. (2010), ch.1 pp.5, 7") == [5, 7]
    assert A.pages("ch.1 Table 1.2, p.4") == [4]
    assert A.pages("no page here") == []


def test_committed_summary_is_internally_consistent():
    p = ROOT / "results/auditability_summary.json"
    if not p.exists():
        pytest.skip("Job C results not generated")
    s = json.loads(p.read_text())
    for m, d in s["modes"].items():
        assert d["pairs_resolved"] == 813 and d["unresolved_rows"] == 69
        assert sum(d["outcomes"].values()) == 813
        no_ev = d["outcomes"]["C"]
        in_c = sum(d["categories"].get(c, 0) for c in ("tag_cannot_express", "no_premise", "gate_held_back",
                                                      "premise_not_characterised"))
        assert in_c == no_ev, (m, in_c, no_ev)
        assert d["categories"].get("gate_held_back", 0) == 0 or m == "on"
    assert s["modes"]["on"]["code_branch"] == "research/p1-expansion-wired"
    assert s["x3_report_sets"].startswith("not done")
