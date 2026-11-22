"""The two label definitions (DECISIONS.md 2026-11-20)."""

import pytest

from ddi.data.labels import LABELS, PRIMARY, is_positive, levels


def test_primary_is_major():
    assert PRIMARY == "label_major" and set(LABELS) == {"label_all", "label_major"}


@pytest.mark.parametrize("sev,want", [
    ("Major", {"Major"}), ("Minor", {"Minor"}), ("Unknown", {"Unknown"}),
    ("Unknown (DDInter1008-DDInter995); Major (DDInter2007-DDInter995)", {"Unknown", "Major"}),
    ("Minor/Moderate (DDInter1-DDInter2); Minor (DDInter3-DDInter2)", {"Minor", "Moderate"}),
    (None, set())])
def test_levels_parse_verbatim_severity(sev, want):
    assert levels(sev) == want


def test_unrecognised_severity_raises_rather_than_misfiling():
    with pytest.raises(ValueError):
        levels("Severe")


@pytest.mark.parametrize("sev,all_,major", [
    ("Major", True, True), ("Moderate", True, True), ("Minor", True, False),
    ("Unknown", True, False),
    ("Unknown (DDInter1-DDInter2); Major (DDInter3-DDInter2)", True, True)])
def test_positive_under_each_label(sev, all_, major):
    assert is_positive("label_all", "documented", sev) is all_
    assert is_positive("label_major", "documented", sev) is major


@pytest.mark.parametrize("status", ["not_documented", "unavailable", "partial"])
def test_only_documented_records_can_be_positive(status):
    assert not any(is_positive(lab, status, "Major") for lab in LABELS)
