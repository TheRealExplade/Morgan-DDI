"""Gate 0: the CLI, on the 11-drug DDInter fixture store, offline.

Every captured output (human and --json) is also run through the
forbidden-phrase guard at the end of the module.
"""

import itertools
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from ddi import cli, phrases
from ddi.data import interactions as I
from ddi.data import store as S
from ddi.data.cache import DEFAULT_LIMITS, DiskCache, Fetcher
from ddi.data.registry import Registry
from ddi.data.sources import ddinter

DATA = Path(__file__).parent / "data"
IDS = {"DDInter676", "DDInter1340", "DDInter20", "DDInter1951", "DDInter1841", "DDInter743",
       "DDInter1662", "DDInter413", "DDInter83", "DDInter394", "DDInter108"}

OUTPUTS: list[str] = []       # every CLI output, for the phrase guard


@pytest.fixture(scope="module")
def svc(tmp_path_factory):
    fetcher = Fetcher(DiskCache(DATA / "http_cache"), None,            # offline
                      limits={**DEFAULT_LIMITS, **ddinter.HOST_RATE})
    reg = Registry(fetcher)
    st = S.Store(f"sqlite:///{tmp_path_factory.mktemp('cli') / 'ddi.sqlite'}")
    I.ingest_ddinter(DATA / "ddinter_mini", store=st, registry=reg, fetcher=fetcher, ids=IDS)
    services = cli.Services(store=st, registry=reg)
    old = cli.services_factory
    cli.services_factory = lambda: services
    yield services
    cli.services_factory = old


def run(*args):
    res = CliRunner().invoke(cli.app, list(args))
    if res.exception and not isinstance(res.exception, SystemExit):
        raise res.exception
    OUTPUTS.append(res.output)
    return res


# ------------------------------------------------------------- resolve

def test_resolve_verified(svc):
    r = run("resolve", "warfarin")
    assert r.exit_code == 0
    assert "verified" in r.output and "dk_PJVWKTKQMONHTI-UHFFFAOYSA-N" in r.output
    assert "RxNorm" in r.output                     # evidence is shown


def test_resolve_ambiguous_lists_candidates_and_exits_nonzero(svc):
    r = run("resolve", "levo")
    assert r.exit_code == cli.EXIT_AMBIGUOUS != 0
    assert "Names we couldn't separate" in r.output
    assert "not a list of drugs you might mean" in r.output
    assert "levothyroxine" in r.output


def test_resolve_ambiguous_json_carries_candidates(svc):
    r = run("resolve", "levo", "--json")
    d = json.loads(r.output)
    assert r.exit_code != 0 and d["identity_status"] == "ambiguous" and d["candidates"]


def test_resolve_unresolved_is_a_prompt_not_not_found(svc):
    r = run("resolve", "metho")
    assert r.exit_code == cli.EXIT_UNRESOLVED
    assert "Give the full generic or brand name" in r.output
    assert "not found" not in r.output.lower()


# -------------------------------------------------------------- lookup

def test_lookup_documented_states_source_and_severity(svc):
    r = run("lookup", "warfarin", "fluconazole")
    assert r.exit_code == 0
    assert "Documented interaction (DDInter2, Major)" in r.output and "[tier 1]" in r.output
    assert "record: DDInter2:" in r.output


def test_lookup_not_documented_uses_permitted_phrase(svc):
    r = run("lookup", "apixaban", "amoxicillin")
    assert phrases.no_record(["DDInter2"]) in r.output
    assert "[tier" not in r.output


# --------------------------------------------------------------- check

FOUR = ["warfarin", "fluconazole", "apixaban", "amoxicillin"]
# Statuses from the fixture's DDInter excerpt (test_interactions.py checks the same pairs).
EXPECTED = {frozenset({"warfarin", "fluconazole"}): "documented",
            frozenset({"warfarin", "apixaban"}): "documented",
            frozenset({"warfarin", "amoxicillin"}): "documented",
            frozenset({"fluconazole", "apixaban"}): "documented",
            frozenset({"fluconazole", "amoxicillin"}): "documented",
            frozenset({"apixaban", "amoxicillin"}): "not_documented"}


def test_check_four_drugs_enumerates_six_pairs_with_correct_status(svc):
    r = run("check", *FOUR, "--json")
    assert r.exit_code == 0
    out = json.loads(r.output)
    assert len(out["pairs"]) == 6
    got = {frozenset(p["names"]): p["sections"][0]["record"]["documented_interaction"]["status"]
           for p in out["pairs"]}
    assert got == EXPECTED
    for p in out["pairs"]:
        assert p["pair_key"] == sorted(p["pair_key"])


def test_check_human_output_has_every_pair_and_evidence(svc):
    r = run("check", *FOUR)
    assert r.exit_code == 0
    for a, b in itertools.combinations(FOUR, 2):
        assert f"{a} + {b}" in r.output
    assert r.output.count("[tier 1]") == 5
    assert r.output.count(phrases.no_record(["DDInter2"])) == 1
    assert cli.PROTOTYPE in r.output


def test_check_analyses_what_it_can_and_says_so_first(svc):
    r = run("check", "warfarin", "levo", "fluconazole", "metho", "apixaban")
    assert r.exit_code == cli.EXIT_UNRESOLVED            # worst refusal; never 0
    head = r.output.split("Inputs")[0]
    assert "⚠ 2 of 5 drugs could not be identified. 3 of 10 pairs analysed." in head
    assert 'Not identified: "levo"' in head and "Names we couldn't separate" in head
    assert 'Not identified: "metho"' in head
    assert r.output.count(" + ") == 3                    # only identified pairs
    assert "levo +" not in r.output and "+ levo" not in r.output
    j = json.loads(run("check", "warfarin", "levo", "fluconazole", "--json").output)
    assert j["analysed"] == "partial" and j["pairs_analysed"] == 1 and j["pairs_total"] == 3
    assert [x["input"] for x in j["not_identified"]] == ["levo"]
    for p in j["pairs"]:                                  # invariant 5
        assert not any(k.startswith("dk_unresolved_") for k in p["pair_key"])


def test_check_with_one_identified_drug_analyses_nothing_nonzero(svc):
    r = run("check", "warfarin", "levo")
    assert r.exit_code == cli.EXIT_AMBIGUOUS
    assert "0 of 1 pairs analysed" in r.output


def test_identity_with_no_clinical_records_is_flagged(svc):
    """Crocin (Indian paracetamol brand) resolves to the RxNorm carotenoid. The
    status stays verified; the CLI must not let that pass silently."""
    r = run("resolve", "crocin")
    assert r.exit_code == 0 and "verified" in r.output
    assert "no clinical records found for this identity" in r.output
    r = run("check", "crocin", "warfarin")
    assert "no clinical records found for this identity" in r.output
    assert run("check", "crocin", "warfarin", "--json").output.count(
        '"no_clinical_records": true') == 1
    assert "no clinical records" not in run("resolve", "warfarin").output


def test_check_same_drug_twice_is_counted_once(svc):
    r = run("check", "warfarin", "Warfarin", "fluconazole")
    assert r.exit_code == 0
    assert "same drug as" in r.output
    assert r.output.count("warfarin + fluconazole") == 1


def test_check_mixture_reads_through_ingredients(svc):
    r = run("check", "Augmentin", "warfarin")
    assert r.exit_code == 0
    assert "Ingredient pair amoxicillin + warfarin: documented interaction" in r.output
    assert "[tier 1]" in r.output


def test_check_drug_outside_sources_is_flagged_uninformative(svc):
    r = run("check", "levo-methamphetamine", "warfarin")
    assert r.exit_code == 0
    assert phrases.no_record(["DDInter2"]) in r.output
    assert "carries no information" in r.output


def test_card_runs_on_store(svc):
    r = run("card")
    assert r.exit_code == 0
    assert "Documented unordered pairs" in r.output and "base rate" in r.output.lower()
    card = json.loads(run("card", "--json").output)
    assert card["pairs"]["documented"] == 37


def test_new_route_is_one_more_section_builder(svc):
    """Adding a prediction route is appending a builder, not a rewrite."""
    extra = lambda s, a, b, prior: cli.Section("probe", ["probe line"])   # noqa: E731
    cli.SECTION_BUILDERS.append(extra)
    try:
        r = run("lookup", "warfarin", "fluconazole")
        assert "probe line" in r.output and "Documented interaction" in r.output
    finally:
        cli.SECTION_BUILDERS.remove(extra)


# ---------------------------------------------------------- phrase guard

@pytest.mark.parametrize("bad", [
    "No interaction.", "no interactions between these", "This combination is safe",
    "no interaction expected", "These drugs do not interact", "Drug not found",
    "label: no_interaction", "No known risk"])
def test_guard_rejects_forbidden(bad):
    assert phrases.forbidden_hits(bad)


@pytest.mark.parametrize("ok", [
    phrases.no_record(["DDInter2"]), phrases.NO_MECHANISM, phrases.BELOW_THRESHOLD,
    phrases.OUTSIDE_DOMAIN])
def test_guard_accepts_permitted(ok):
    assert not phrases.forbidden_hits(ok)


def test_zz_forbidden_phrases_absent_from_all_cli_output(svc):
    """Runs last in this module: greps everything the CLI printed above."""
    assert len(OUTPUTS) >= 15
    hits = {i: phrases.forbidden_hits(o) for i, o in enumerate(OUTPUTS)}
    assert not {i: h for i, h in hits.items() if h}


def test_property_sources_are_not_listed_as_interaction_sources(svc):
    """Regression: registering the FDA tables made the header credit them
    for pair coverage they never claim (DECISIONS.md 2026-11-21)."""
    from datetime import date

    from ddi.data.sources import fda_table as F
    svc.store.register_source(F.SOURCE_EXAMPLES, version="2026-05-29",
                              as_of=date(2026, 5, 29), url=F.EXAMPLES_URL,
                              license=F.LICENSE, kind="properties")
    line = cli._sources_line(svc)
    head, rest = line.split("\n", 1)
    assert "Interaction sources searched:" in head
    assert F.SOURCE_EXAMPLES not in head          # the whole point
    assert "DDInter2" in head
    assert "not a source of interaction records" in rest and F.SOURCE_EXAMPLES in rest
    from ddi import phrases
    assert phrases.forbidden_hits(line) == []      # the reworded line passes the guard


def test_rendered_check_output_passes_the_phrase_guard(svc):
    """The guard extended over the mechanistic section too (X2's rule)."""
    out = run("check", "warfarin", "fluconazole", "amoxicillin")
    assert phrases.forbidden_hits(out.stdout) == []
    # The rule base is cited now, so the R1-pending line is gone; this mini
    # store holds no property claims, so the mechanistic section stays silent
    # rather than inventing a route (real-data firing: tests/test_smoke.py).
    assert "rule template carries a citation" not in out.stdout


def test_mechanistic_section_is_registered_without_restructuring(svc):
    """Part 7 appends P2's builder to the same list; this one must not have
    moved documented_section or changed the registry's shape."""
    from ddi.report.sections import rules_section
    assert cli.SECTION_BUILDERS[0] is cli.documented_section
    assert rules_section.__name__ == "rules_section"
    assert len(cli.SECTION_BUILDERS) == 2
