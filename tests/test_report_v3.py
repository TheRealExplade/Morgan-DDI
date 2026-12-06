"""v3 report fixes from the multi-drug QA: boosting framed as intended per pair, opposite-direction note, book passage kept."""
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
needs = pytest.mark.skipif(not ((ROOT / "data" / "ddi.sqlite").is_file() and (ROOT / "data" / "literature" / "chroma_db" / "chroma.sqlite3").is_file()),
                           reason="needs data/ddi.sqlite and data/literature")


@pytest.fixture(scope="module")
def report():
    from ddiplus.analyse import analyse
    return analyse(["ritonavir", "darunavir", "simvastatin", "rifampicin"])


def _pair(d, a, b):
    return next(p for p in d["pairs"] if set(p["names"]) == {a, b})


@needs
def test_boosting_is_framed_as_intended_and_keeps_its_tier(report):
    p = _pair(report, "ritonavir", "darunavir")
    f = next(f for f in p["findings"] if f["perpetrator"] == "ritonavir" and f["victim"] == "darunavir")
    assert f["framing"] == "intended_effect" and f["tier"] == 2 and "awaiting human review" in f["intended"]["curated_by"]
    other = next(f for f in _pair(report, "ritonavir", "simvastatin")["findings"] if f["victim"] == "simvastatin")
    assert other["framing"] != "intended_effect"


@needs
def test_summary_does_not_call_a_risk_pair_intended(report):
    sents = report["summary"]["sentences"]
    meant = [s for s in sents if "catalogued as intended" in s["template"]]
    assert meant and all({r["label"] for r in s["refs"]} == {"ritonavir + darunavir"} for s in meant)
    risk = [s for s in sents if s["group"].startswith("infer") and "simvastatin" in s["template"] and "may increase" in s["template"]]
    assert risk, [s["template"] for s in sents if s["group"].startswith("infer")]


@needs
def test_opposite_direction_findings_carry_a_note(report):
    p = _pair(report, "rifampin", "simvastatin")
    assert p["direction_notes"] and "opposite directions" in p["direction_notes"][0]
    from ddi import phrases
    assert not phrases.forbidden_hits(" ".join(p["direction_notes"]))
