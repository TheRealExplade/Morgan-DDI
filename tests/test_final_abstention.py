"""The S0 abstention annotation travels with the number at its emission point
(final.run's log line, p2_abstention JSON and p2_results CSV), and is only
ever emitted when the numbers it describes are true."""

import json
from pathlib import Path

import pytest

from ddi import phrases
from ddi.evalh import final as F

ABST = Path("results/p2_abstention_v1.json")


def _rep(n_abstained=0, lo=1.0, med=1.0):
    return {"n_abstained": n_abstained, "min_pair_tanimoto": lo,
            "median_pair_tanimoto": med}


def test_s0_note_is_the_agreed_text():
    assert F.S0_ABSTENTION_NOTE == (
        "S0's abstention rate is 0.0000 by construction, not by measurement: S0 holds "
        "out pairs, so every endpoint is a training drug and min/median pair Tanimoto "
        "are both exactly 1.0. The domain check provides no filtering in this setting.")
    assert F.abstention_note("S0", _rep()) == F.S0_ABSTENTION_NOTE


@pytest.mark.parametrize("setting", ["S1", "S2"])
def test_measured_settings_carry_no_note(setting):
    assert F.abstention_note(setting, _rep(n_abstained=10, lo=0.15, med=0.36)) == ""


@pytest.mark.parametrize("rep", [_rep(n_abstained=1), _rep(lo=0.9999), _rep(med=0.98)])
def test_s0_note_refuses_when_it_would_be_false(rep):
    with pytest.raises(RuntimeError, match="no longer degenerate"):
        F.abstention_note("S0", rep)


def test_note_passes_the_phrase_guard():
    assert phrases.forbidden_hits(F.S0_ABSTENTION_NOTE) == []


@pytest.mark.skipif(not ABST.exists(), reason="run 1 abstention file not on disk")
def test_committed_run1_abstention_is_consistent_with_the_note():
    """Run 1's committed figures are exactly the case the note describes:
    every S0 record satisfies its precondition, and S1/S2 are measured."""
    recs = json.loads(ABST.read_text(encoding="utf-8"))
    s0 = [r for r in recs if r["setting"] == "S0"]
    assert s0, "no S0 records"
    for r in recs:
        note = F.abstention_note(r["setting"], r)       # raises if S0 is not degenerate
        assert bool(note) == (r["setting"] == "S0")
