"""Frozen crosswalk v3: the seven decisions of a medical student, AI-assisted, applied to v2 and nothing else."""

import csv
import hashlib
import json
import re
from pathlib import Path

V2 = Path(__file__).resolve().parents[1] / "crosswalk" / "v2"
V3 = Path(__file__).resolve().parents[1] / "crosswalk" / "v3"
CM2 = json.loads((V2 / "class_members.json").read_text(encoding="utf-8"))
CM3 = json.loads((V3 / "class_members.json").read_text(encoding="utf-8"))
ROWS2 = {r["token"]: r for r in csv.DictReader((V2 / "name_to_key.csv").open(encoding="utf-8", newline=""))}
ROWS3 = {r["token"]: r for r in csv.DictReader((V3 / "name_to_key.csv").open(encoding="utf-8", newline=""))}
EDITED = {"anthracyclines", "azoles", "barbiturates", "immunoglobulins"}


def names(cm, c):
    return {m["name"] for m in cm[c]["members"]}


def test_only_the_four_classes_differ_from_v2():
    for c in set(CM2) - {"_notes"}:
        if c not in EDITED:
            assert CM3[c] == CM2[c], c
    assert set(CM3) == set(CM2)


def test_class_edits():
    assert names(CM3, "anthracyclines") == names(CM2, "anthracyclines") and "mitoxantrone" in names(CM3, "anthracyclines")
    assert names(CM3, "azoles") == names(CM2, "azoles") and "miconazole" in names(CM3, "azoles")
    assert names(CM3, "barbiturates") - names(CM2, "barbiturates") == {"butalbital", "butabarbital"}
    assert names(CM2, "barbiturates") <= names(CM3, "barbiturates")
    assert names(CM2, "immunoglobulins") - names(CM3, "immunoglobulins") == {
        "bezlotoxumab", "palivizumab", "sotrovimab", "diphtheria antitoxin"}
    assert len(CM3["immunoglobulins"]["members"]) == 7
    for c in EDITED:
        assert CM3[c]["status"] == "closed" and CM3[c]["held"] == []
        assert CM3[c]["n_members"] == len(CM3[c]["members"])
    assert set(CM3["barbiturates"]["decision_adds"]) == {
        m["key"] for m in CM3["barbiturates"]["members"] if m["name"] in ("butalbital", "butabarbital")}
    assert CM3["azoles"]["decision_adds"] == []


def test_name_mappings():
    for t in ("diclofenac topical", "diclofenac topical nsaids"):
        assert ROWS3[t]["store_keys"] == "" and ROWS3[t]["status"].startswith("closed")
    assert ROWS3["sodium edetate"]["store_keys"] == ROWS2["sodium edetate"]["store_keys"]
    assert "dk_rx_1368950" not in ROWS3["sodium edetate"]["store_keys"]      # calcium edetate, never
    assert ROWS3["topical minoxidil"]["store_keys"] == ROWS2["topical minoxidil"]["store_keys"]
    assert ROWS3["topical minoxidil"]["route_caveat"] == "topical"
    assert [t for t, r in ROWS3.items() if r["route_caveat"]] == ["topical minoxidil"]
    changed = {t for t in ROWS2 if {k: v for k, v in ROWS2[t].items()} !=
               {k: v for k, v in ROWS3[t].items() if k != "route_caveat"}}
    assert changed == EDITED | {"diclofenac topical", "diclofenac topical nsaids", "sodium edetate",
                                "topical minoxidil"}


def test_decisions_file_has_id_choice_and_one_line_reason_only():
    rows = list(csv.DictReader((V3 / "medical_student_ai_assisted_decisions.csv").open(encoding="utf-8", newline="")))
    assert [r["id"] for r in rows] == ["C1", "C2", "C3", "C4", "N1", "N2", "N3"]
    assert list(rows[0]) == ["id", "item", "choice", "reason"]
    assert all(r["choice"] and 0 < len(r["reason"]) < 300 and "\n" not in r["reason"] for r in rows)
    assert not any(re.search(r"\bp\.?\s?\d{2,4}\b|\bpage\b", r["reason"], re.I) for r in rows)


def test_manifest_matches_the_files():
    listed = dict(reversed(line.split("  ", 1)) for line in
                  (V3 / "MANIFEST.sha256").read_text(encoding="utf-8").strip().splitlines())
    on_disk = {p.relative_to(V3).as_posix() for p in V3.rglob("*")
               if p.is_file() and p.name != "MANIFEST.sha256" and "__pycache__" not in p.parts}
    assert set(listed) == on_disk
    for name, digest in listed.items():
        assert hashlib.sha256((V3 / name).read_bytes()).hexdigest() == digest, name


def test_no_source_identifiers_in_the_frozen_folder():
    for p in V3.rglob("*"):
        if p.is_file() and "__pycache__" not in p.parts:
            assert not re.search(r"\bDB\d{5}\b", p.read_text(encoding="utf-8")), p
