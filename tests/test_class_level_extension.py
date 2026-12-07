"""Class-level extension: the side-expansion rule and the committed v3 results' internal consistency."""

import csv
import gzip
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cl_ext", ROOT / "scripts" / "class_level_extension.py")
cl = importlib.util.module_from_spec(spec)
sys.modules["cl_ext"] = cl
spec.loader.exec_module(cl)

MEMBERS = {"cls": {"k1", "k2"}}
TOKS = {
    "cls": dict(kind="class", cls="cls", keys=set(), caveat=""),
    "drug": dict(kind="drug", cls="", keys={"k3"}, caveat=""),
    "unmapped drug": dict(kind="drug", cls="", keys=set(), caveat=""),     # unmapped by decision
    "topical": dict(kind="drug", cls="", keys={"k4"}, caveat="topical"),
}


def test_class_and_drug_sides_expand():
    assert cl.side(["cls"], MEMBERS, TOKS) == ("class", {"cls"}, {"k1", "k2"}, "")
    assert cl.side(["drug"], MEMBERS, TOKS)[2] == {"k3"}


def test_mixed_unknown_and_unmapped_sides_are_not_expanded():
    assert cl.side(["cls", "drug"], MEMBERS, TOKS) is None
    assert cl.side(["not a token"], MEMBERS, TOKS) is None
    assert cl.side(["unmapped drug"], MEMBERS, TOKS) is None


def test_route_caveat_is_carried():
    assert cl.side(["topical"], MEMBERS, TOKS)[3] == "topical"


def test_book_only_drops_exactly_the_c2_c3_additions():
    full, _ = cl.load_crosswalk(ROOT / "crosswalk" / "v3", book_only=False)
    book, _ = cl.load_crosswalk(ROOT / "crosswalk" / "v3", book_only=True)
    assert full["barbiturates"] - book["barbiturates"] == {
        "dk_UZVHFVZFNXBMQJ-UHFFFAOYSA-N", "dk_ZRIHAIZYIMGOAB-UHFFFAOYSA-N"}
    assert {c for c in full if full[c] != book[c]} == {"barbiturates"}


@pytest.mark.parametrize("d", ["class-level-v3", "class-level-v3-book-only"])
def test_committed_results_are_consistent(d):
    s = json.loads((ROOT / "results" / d / "summary.json").read_text())
    rows = list(csv.DictReader(gzip.open(ROOT / "results" / d / "pairs.csv.gz", "rt")))
    assert len(rows) == s["counts"]["final"]
    for key in ("drug_clustered", "heading_clustered"):
        assert sum(v["k"] for v in s[key].values()) == len(rows)
        assert abs(sum(v["p"] for v in s[key].values()) - 1) < 1e-9
        assert all(v["lo"] <= v["p"] <= v["hi"] for v in s[key].values())
    assert all(r["drug_key_a"] < r["drug_key_b"] for r in rows)          # pair_key sorted
    assert not any("dk_unresolved_" in r["drug_key_a"] + r["drug_key_b"] for r in rows)
    assert s["diff_vs_before"]["common_outcome_changed"] == 0 and s["diff_vs_before"]["removed"] == 0
