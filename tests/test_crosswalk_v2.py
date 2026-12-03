"""Frozen crosswalk v2: the combination-product rule, the HIV-only class, the manifest.

The rule tests run the real `class_members` function and the rescue loop from
crosswalk/v2/scripts/build_xw.py against a tiny hand-written fixture of invented
entries, so nothing here needs the local working folder, book text or DrugBank data.
"""

import ast
import csv
import hashlib
import json
import re
from pathlib import Path

import pytest

V2 = Path(__file__).resolve().parents[1] / "crosswalk" / "v2"
BUILD = V2 / "scripts" / "build_xw.py"


# ---------------------------------------------------------------- the rule

def _top_level(name_func=None, name_assign=None, for_iter=None):
    tree = ast.parse(BUILD.read_text(encoding="utf-8"))
    for node in tree.body:
        if name_func and isinstance(node, ast.FunctionDef) and node.name == name_func:
            return node
        if name_assign and isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name_assign for t in node.targets):
            return node
        if for_iter and isinstance(node, ast.For) and isinstance(node.iter, ast.Name) \
                and node.iter.id == for_iter:
            return node
    raise AssertionError("not found in build_xw.py")


def _run(nodes, namespace):
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "build_xw", "exec"), namespace)
    return namespace


DRUGS = {k: {"name": n} for k, n in {
    "k_alpha": "alphadrug", "k_beta": "betadrug", "k_gamma": "gammadrug",
    "k_partner": "partnerdrug", "k_rescue": "rescuedrug"}.items()}
COMBO = ({"name": "alphadrug and partnerdrug"}, {"k_alpha", "k_partner"})
COMBO_NEW = ({"name": "gammadrug and partnerdrug"}, {"k_gamma", "k_partner"})


def _class_members(spec_table, specs, token="invented class"):
    """Run the frozen function with `spec_table[code] = (single, combos, n)`."""
    dropped = []
    ns = {"spec_members": lambda system, code: spec_table[code], "drugs": DRUGS,
          "COMBO_DROPPED": dropped}
    _run([_top_level(name_assign="COMBO_SPEC"), _top_level(name_func="class_members")], ns)
    members, n = ns["class_members"](token, specs)
    return members, n, dropped


def test_combination_entry_does_not_expand_to_every_ingredient():
    table = {"X01": ({"k_alpha", "k_beta"}, [COMBO, COMBO_NEW], 4)}
    members, n, dropped = _class_members(table, [("ATC", "X01")])
    # alpha is also a single-ingredient member, so it stays; gamma and partner appear
    # only inside combination products, so they are not members.
    assert members == {"k_alpha", "k_beta"}
    assert n == 4
    assert {(d["product"], d["ingredient"]) for d in dropped} == {
        ("alphadrug and partnerdrug", "partnerdrug"),
        ("gammadrug and partnerdrug", "gammadrug"),
        ("gammadrug and partnerdrug", "partnerdrug")}
    assert all(d["klass"] == "invented class" and d["rescued"] is False for d in dropped)


def test_combination_group_class_keeps_its_ingredients():
    # C09B is a combination group in the frozen COMBO_SPEC and has no plain sibling.
    table = {"C09B": (set(), [COMBO], 1)}
    members, _, dropped = _class_members(table, [("ATC", "C09B")])
    assert members == {"k_alpha", "k_partner"} and dropped == []


def test_combination_group_with_a_plain_sibling_is_not_exempt():
    table = {"C09B": (set(), [COMBO], 1), "X01": ({"k_beta"}, [], 1)}
    members, _, dropped = _class_members(table, [("ATC", "C09B"), ("ATC", "X01")])
    assert members == {"k_beta"}
    assert {d["ingredient"] for d in dropped} == {"alphadrug", "partnerdrug"}


def test_rescue_list_restores_a_drug_and_marks_the_drop_rescued():
    dropped = [dict(klass="invented class", spec="X01", product="rescuedrug and partnerdrug",
                    ingredient="rescuedrug", drug_key="k_rescue", rescued=False)]
    cl = {"invented class": {"members": ["k_alpha"]}}
    ns = {"RESCUE": [{"class": "invented class", "drug": "rescuedrug"}], "CL": cl,
          "COMBO_DROPPED": dropped, "drugs": DRUGS,
          "syn": {"rescuedrug": {"k_rescue"}}, "norm": lambda s: s.lower()}
    _run([_top_level(for_iter="RESCUE")], ns)
    assert cl["invented class"]["members"] == ["k_alpha", "k_rescue"]
    assert dropped[0]["rescued"] is True


@pytest.mark.parametrize("rescue, syn, classes", [
    ({"class": "invented class", "drug": "ghost"}, {}, {"invented class": {"members": []}}),
    ({"class": "other class", "drug": "rescuedrug"}, {"rescuedrug": {"k_rescue"}},
     {"invented class": {"members": []}})])
def test_rescue_of_unknown_drug_or_class_fails_loudly(rescue, syn, classes):
    ns = {"RESCUE": [rescue], "CL": classes, "COMBO_DROPPED": [], "drugs": DRUGS,
          "syn": syn, "norm": lambda s: s.lower()}
    with pytest.raises(AssertionError):
        _run([_top_level(for_iter="RESCUE")], ns)


# ---------------------------------------------------------------- frozen data

CLASSES = json.loads((V2 / "class_members.json").read_text(encoding="utf-8"))


def _names(cls):
    return {m["name"].lower() for m in CLASSES[cls]["members"]}


def test_rescue_list_drugs_are_members_of_their_classes():
    rows = list(csv.DictReader((V2 / "rescue_list.csv").open(encoding="utf-8", newline="")))
    assert rows
    for r in rows:
        assert r["class"] in CLASSES, r
        assert r["drug"].lower() in _names(r["class"]), r


HIV_AGENTS = {
    "abacavir", "amprenavir", "atazanavir", "bictegravir", "cabotegravir", "darunavir",
    "delavirdine", "didanosine", "dolutegravir", "doravirine", "efavirenz", "elvitegravir",
    "emtricitabine", "enfuvirtide", "etravirine", "fosamprenavir", "fostemsavir",
    "ibalizumab", "indinavir", "lamivudine", "lenacapavir", "lopinavir", "maraviroc",
    "nelfinavir", "nevirapine", "raltegravir", "rilpivirine", "ritonavir", "saquinavir",
    "stavudine", "tenofovir alafenamide", "tenofovir disoproxil", "tipranavir",
    "zalcitabine", "zidovudine"}
NOT_HIV = {
    "acyclovir", "famciclovir", "valacyclovir", "ganciclovir", "valganciclovir",
    "oseltamivir", "zanamivir", "baloxavir marboxil", "ribavirin", "letermovir",
    "remdesivir", "boceprevir", "daclatasvir", "dasabuvir", "elbasvir", "grazoprevir",
    "simeprevir", "sofosbuvir", "telaprevir", "adefovir", "adefovir dipivoxil",
    "entecavir", "telbivudine", "brincidofovir", "cidofovir", "foscarnet", "maribavir",
    "penciclovir", "rimantadine", "tecovirimat", "cobicistat"}


def test_antiretroviral_class_is_hiv_only():
    names = _names("antiretrovirals")
    assert names <= HIV_AGENTS, sorted(names - HIV_AGENTS)
    assert not names & NOT_HIV, sorted(names & NOT_HIV)
    assert CLASSES["antiretrovirals"]["n_members"] == len(names) == 35
    # HIV and hepatitis B active agents named in the review stay; the booster is out.
    assert {"lamivudine", "emtricitabine", "tenofovir alafenamide",
            "tenofovir disoproxil", "ritonavir"} <= names
    assert "cobicistat" not in names


def test_open_classes_are_marked_open_and_their_held_edits_are_not_applied():
    for c in ("anthracyclines", "azoles", "barbiturates", "immunoglobulins"):
        assert CLASSES[c]["status"] == "open"
    assert "levoketoconazole" not in _names("azoles")
    assert "butalbital" not in _names("barbiturates")
    assert {"bezlotoxumab", "palivizumab", "sotrovimab"} <= _names("immunoglobulins")
    assert all(v["status"] == "closed" for k, v in CLASSES.items()
               if not k.startswith("_") and k not in (
                   "anthracyclines", "azoles", "barbiturates", "immunoglobulins"))


# ---------------------------------------------------------------- hygiene

def test_manifest_matches_the_files():
    lines = (V2 / "MANIFEST.sha256").read_text(encoding="utf-8").strip().splitlines()
    listed = {}
    for line in lines:
        digest, name = line.split("  ", 1)
        listed[name] = digest
    on_disk = {p.relative_to(V2).as_posix() for p in V2.rglob("*")
               if p.is_file() and p.name != "MANIFEST.sha256" and "__pycache__" not in p.parts}
    assert set(listed) == on_disk
    for name, digest in listed.items():
        assert hashlib.sha256((V2 / name).read_bytes()).hexdigest() == digest, name


def test_no_source_identifiers_or_heading_columns_in_the_frozen_folder():
    for p in V2.rglob("*"):
        if p.is_file() and "__pycache__" not in p.parts:
            text = p.read_text(encoding="utf-8")
            assert not re.search(r"\bDB\d{5}\b", text), p
    header = (V2 / "name_to_key.csv").read_text(encoding="utf-8").splitlines()[0].split(",")
    assert header == ["token", "kind", "store_keys", "class", "workbook_final_decision", "status"]
