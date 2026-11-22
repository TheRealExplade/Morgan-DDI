"""The four permitted negative phrasings, and the guard for the forbidden ones.

Imports nothing. Every user-facing renderer (the CLI today, X2 later) builds
its negatives from these constants, and ``assert_no_forbidden`` runs over
everything rendered. A test greps CLI output with the same patterns.

SCOPE: the guard covers output that makes a statement about a drug or a pair
— `resolve`, `lookup`, `check`, and every report X2 will render. It does NOT
cover generated documentation such as the dataset card, whose methodology
prose has to be able to say "a recorded pair is never evidence of absence".
Scoping the guard is deliberate; weakening the patterns would not be.

Negatives are statements about the sources and models consulted, never about
pharmacology. "No interaction", "safe" and "no interaction expected" claim
knowledge the system does not have.
"""

from __future__ import annotations

import re


def no_record(sources: list[str]) -> str:
    """Permitted phrasing 1 — always names the sources."""
    listed = ", ".join(sources) if sources else "none"
    return f"No interaction record found in the sources searched ({listed})."


NO_MECHANISM = "No mechanistic route identified from the available properties."
BELOW_THRESHOLD = "Below the model's reporting threshold."
OUTSIDE_DOMAIN = "Outside the model's applicability domain — not assessed."

# Each pattern is matched case-insensitively against rendered text.
# "no interaction" is forbidden EXCEPT as the opening of permitted phrasing 1.
FORBIDDEN: tuple[str, ...] = (
    r"\bno interactions?\b(?! record found in the sources searched)",
    r"\bsafe(ly|ty)?\b",
    r"\bno interaction expected\b",
    r"\bdoes(n't| not) interact\b",
    r"\bdo(n't| not) interact\b",
    r"\bnon[- ]?interacting\b",
    r"\bno (known )?risk\b",
    r"\bno_interaction\b",
    r"\bnot found\b",          # unresolved identity is a prompt, never "not found"
)
_FORBIDDEN = [re.compile(p, re.IGNORECASE) for p in FORBIDDEN]


def forbidden_hits(text: str) -> list[str]:
    """Every forbidden phrase in ``text``, as matched."""
    return [m.group(0) for rx in _FORBIDDEN for m in rx.finditer(text)]


def assert_no_forbidden(text: str) -> str:
    hits = forbidden_hits(text)
    if hits:
        raise AssertionError(f"forbidden phrasing in rendered output: {hits}")
    return text
