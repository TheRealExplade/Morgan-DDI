"""v2 retrieval: a monograph about a third drug's pair is not shown for this pair just because its text mentions both drugs."""
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
HAS = (ROOT / "data" / "literature" / "chroma_db" / "chroma.sqlite3").is_file() and (ROOT / "data" / "ddi.sqlite").is_file()
needs = pytest.mark.skipif(not HAS, reason="needs data/literature")


@needs
def test_third_drug_monograph_is_not_a_pair_level_passage():
    from ddiplus.literature import Literature
    lit = Literature()
    res = lit.retrieve("diazepam", "morphine")
    assert not any("Ciclosporin + Opioids" in (p.citation or "") for p in res.passages)


@needs
def test_class_monograph_with_unlisted_class_side_is_still_reached():
    from ddiplus.literature import Literature
    lit = Literature()
    res = lit.retrieve("simvastatin", "sitagliptin")
    assert any("Statins + Dipeptidylpeptidase-4" in (p.citation or "") for p in res.passages)


@needs
def test_selection_puts_passages_naming_both_drugs_first_when_available():
    from ddiplus.literature import Literature
    from ddiplus.names import phrase_in
    lit = Literature()
    res = lit.retrieve("warfarin", "aspirin")
    A, B = lit.names.aliases(res.a), lit.names.aliases(res.b)
    sel = lit.select(res, 3)
    both = [phrase_in(p.text.lower(), A) and phrase_in(p.text.lower(), B) for p in sel]
    avail = sum(1 for p in res.passages if phrase_in(p.text.lower(), A) and phrase_in(p.text.lower(), B))
    assert sum(both) >= min(len(sel), avail, 1)


@needs
def test_book_monograph_is_kept_when_labels_would_fill_every_slot():
    from ddiplus.literature import Literature
    lit = Literature()
    for a, b in (("omeprazole", "clopidogrel"), ("clarithromycin", "simvastatin")):
        res = lit.retrieve(a, b)
        sel = lit.select(res, 3)
        assert any(p.kind == "Stockley9thEd" for p in sel), (a, b, [p.citation for p in sel])
        assert any(p.kind == "openFDA" for p in sel)          # the label is still shown beside it
