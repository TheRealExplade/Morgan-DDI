"""Exports must not carry text this project may not redistribute.

Stockley's is all-rights-reserved and DrugBank is not redistributable (CLAUDE.md, ddiplus/supplement.py). The app shows that text on screen for the
person running it, but every export (JSON, CSV, downloaded HTML) goes through `export_safe`, which replaces each such passage with a marker and
keeps what is safe to share: the grade, the headline, the citation and the source numbers. openFDA label text is public and stays.

The rule is applied by value: every restricted string found on a pair is replaced wherever it appears in the report (the digest, the summary
sentences, the effect lines), so a copy made for a summary cannot leak.
"""
from __future__ import annotations

import copy

from .effects import is_restricted

WITHHELD = "[text withheld from exports: source licence]"
HIDDEN_ON_SCREEN = "[quoted text not shown: source licence. See the cited source.]"


def _restricted_strings(data: dict) -> set[str]:
    out: set[str] = set()

    def add(s):
        if isinstance(s, str) and len(s.strip()) >= 20:
            out.add(s.strip()); out.add(s.strip().rstrip("."))

    for p in data.get("pairs", []):
        for e in p.get("effects", []):
            if is_restricted(e.get("citation")): add(e.get("quote"))
        for c in p.get("effect_grades", []):
            if c.get("restricted"): add(c.get("text"))
        add((p.get("supplement") or {}).get("documented"))
        lit = p.get("literature") or {}
        for ps in list(lit.get("passages", [])) + list(lit.get("related", [])):
            if is_restricted(ps.get("citation")): add(ps.get("excerpt"))
        for n in p.get("narrations", []):
            if is_restricted(n.get("citation")): add(n.get("text"))
    return out


def export_safe(data: dict, marker: str = WITHHELD, notice: str | None = None) -> dict:
    """A copy of the report with restricted text withheld. The original is untouched."""
    secrets = sorted(_restricted_strings(data), key=len, reverse=True)       # longest first, so a sentence is not left half-replaced
    if not secrets: return copy.deepcopy(data)

    def walk(x):
        if isinstance(x, str):
            for s in secrets:
                if s in x: x = x.replace(s, marker)
            return x
        if isinstance(x, list): return [walk(i) for i in x]
        if isinstance(x, dict): return {k: walk(v) for k, v in x.items()}
        return x

    out = walk(data)
    out["export_notice"] = notice or "Quoted text from Stockley's and DrugBank is withheld from exports for licence reasons. Grades, headlines and citations are kept."
    return out
