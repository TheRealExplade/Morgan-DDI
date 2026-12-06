"""v3 input names (after the multi-drug QA): exact INN/USAN equivalents resolve, combination products ask for ingredients."""
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
needs = pytest.mark.skipif(not (ROOT / "data" / "ddi.sqlite").is_file(), reason="needs data/ddi.sqlite")


@needs
@pytest.mark.parametrize("typed,expect", [("paracetamol", "acetaminophen"), ("frusemide", "furosemide"), ("glibenclamide", "glyburide"),
                                          ("albuterol", "albuterol"), ("pethidine", "meperidine")])
def test_international_and_us_names_resolve_to_the_same_drug(typed, expect):
    from ddiplus.analyse import resolve_inputs
    rows, usable = resolve_inputs([typed])
    assert rows[0]["status"] == "verified" and rows[0]["canonical"] == expect
    assert len(usable) == 1 and rows[0]["typed"] == typed


@needs
def test_combination_product_asks_for_its_ingredients_not_a_lookalike():
    from ddiplus.analyse import resolve_inputs
    rows, usable = resolve_inputs(["co-trimoxazole"])
    assert rows[0]["status"] == "unknown" and usable == []
    assert [s["name"] for s in rows[0]["suggestions"]] == ["trimethoprim", "sulfamethoxazole"]
    assert "clotrimazole" not in str(rows[0])


@needs
def test_unknown_name_is_still_never_guessed():
    from ddiplus.analyse import resolve_inputs
    rows, usable = resolve_inputs(["warfrin"])
    assert rows[0]["status"] == "unknown" and usable == []


@needs
def test_a_substituted_name_runs_through_the_whole_engine_offline():
    """Regression (live QA): the engine re-resolves names; the typed INN must not be passed on, or it tries the network and fails."""
    from ddiplus.analyse import analyse
    d = analyse(["paracetamol", "warfarin"])
    assert len(d["pairs"]) == 1 and set(d["pairs"][0]["names"]) == {"acetaminophen", "warfarin"}
