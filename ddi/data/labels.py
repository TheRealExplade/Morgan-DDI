"""What a "positive" pair is. Two definitions, carried through every result.

``label_all``    any DDInter record.
``label_major``  a record whose verbatim DDInter level is Moderate or Major.
                 PRIMARY. At 18% density with Minor and ungraded ("Unknown")
                 records included, "documented" drifts toward "studied
                 together" rather than "interacts".

A pair recorded at Minor/Unknown only is NOT a positive under
``label_major`` — and it is NOT a negative either. It is excluded: a
recorded pair is never sampled as a negative under any label (E2), because
"recorded, low or no grade" is not evidence of no interaction.

Severity is read here only to decide which records count as positive. It is
never predicted (CLAUDE.md, out of scope) and never re-graded: a stored
severity of "Unknown (A-B); Major (C-D)" — two DDInter entries that merged
onto one drug pair, each cited — is positive under ``label_major`` because one
source entry says Major.

Every result from E1 onward names the label it used.
"""

from __future__ import annotations

import re
from typing import Literal

Label = Literal["label_all", "label_major"]
LABELS: tuple[Label, ...] = ("label_all", "label_major")
PRIMARY: Label = "label_major"

MAJOR_LEVELS = frozenset({"Major", "Moderate"})
KNOWN_LEVELS = frozenset({"Major", "Moderate", "Minor", "Unknown"})

_CITED = re.compile(r"([A-Za-z/]+) \([^()]*\)")


def levels(severity_text: str | None) -> frozenset[str]:
    """The verbatim DDInter levels in a stored severity string.

    ``"Major"`` -> {Major}; ``"Unknown (DDInter1-DDInter2); Major (DDInter3-DDInter2)"``
    -> {Unknown, Major}; ``"Minor/Moderate (…)"`` -> {Minor, Moderate}.
    Anything unrecognised raises: a silent misparse would move pairs between
    positive and excluded.
    """
    if not severity_text:
        return frozenset()
    s = severity_text.strip()
    if s in KNOWN_LEVELS:
        return frozenset({s})
    found = {lv for grp in _CITED.findall(s) for lv in grp.split("/")}
    if not found or not found <= KNOWN_LEVELS:
        raise ValueError(f"unrecognised DDInter severity text: {severity_text!r}")
    return frozenset(found)


def is_positive(label: Label, status: str, severity_text: str | None) -> bool:
    if status != "documented":
        return False
    if label == "label_all":
        return True
    if label == "label_major":
        return bool(levels(severity_text) & MAJOR_LEVELS)
    raise ValueError(f"unknown label {label!r}")
