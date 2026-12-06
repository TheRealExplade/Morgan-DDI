"""The brief demo can never silently drop a case, and both renderings are
deterministic. The brief is a view of the same run as the full output."""

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FULL = ROOT / "reports" / "demo_output.txt"
BRIEF = ROOT / "reports" / "demo_brief.txt"
PAIR_FULL = re.compile(r"^Pair (\d+) of \d+: (.+)$", re.M)
PAIR_BRIEF = re.compile(r"^(\d+)\. (.+?)(?: ★)?  \[", re.M)


def _pairs(full: str, brief: str):
    return (sorted((int(i), p) for i, p in PAIR_FULL.findall(full)),
            sorted((int(i), p) for i, p in PAIR_BRIEF.findall(brief)))


def test_every_pair_in_the_committed_full_output_is_in_the_brief():
    f, b = _pairs(FULL.read_text(encoding="utf-8"), BRIEF.read_text(encoding="utf-8"))
    assert f and f == b


def test_brief_keeps_boilerplate_once_and_ends_with_the_tally():
    brief = BRIEF.read_text(encoding="utf-8")
    assert brief.count("Research prototype — not for clinical use.") == 1
    assert "not a source of interaction records" in brief
    assert re.search(r"^\d+ pairs: .*documented and derived", brief, re.M)
    assert "dk_" not in brief and "Inputs" not in brief      # those stay in the full output


@pytest.mark.skipif(not (ROOT / "data" / "ddi.sqlite").exists(),
                    reason="needs the local store (make data)")
def test_one_run_renders_both_and_is_byte_identical_across_runs():
    sys.path.insert(0, str(ROOT / "scripts"))
    import demo
    full1, brief1 = demo.build()
    full2, brief2 = demo.build()
    assert (full1, brief1) == (full2, brief2)
    f, b = _pairs(full1, brief1)
    assert f == b == [(i, f"{c.a} + {c.b}") for i, c in enumerate(demo.CASES, 1)]
    committed = FULL.read_text(encoding="utf-8")
    if "Stockley2010" in committed and "Stockley2010" not in full1:
        # The committed artifact was built on a store holding the Stockley's-derived property
        # claims; the book text is not in the repo, so a rebuilt store lacks them. The run above
        # is deterministic and complete, but cannot be compared byte for byte.
        pytest.skip("local store lacks the Stockley2010 property claims the committed demo used")
    assert full1 == committed                              # committed artifact is current
    assert brief1 == BRIEF.read_text(encoding="utf-8")
