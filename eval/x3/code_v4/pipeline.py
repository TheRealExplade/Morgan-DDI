"""One pipeline: engine (D1-D3, rules, X1 tiers) -> literature retrieval -> LLM rephrasing, in a single call.

    from ddiplus.pipeline import run
    report = run(["warfarin", "fluconazole", "aspirin"])          # engine + RAG + LLM; falls back to template text

The language model sits at the END and only rephrases what the engine and the retriever already decided (tier, mechanism, source).
It never adds a claim of its own:

  * every rewritten sentence must pass the grounding filters in `ground.py` / `summarise.py` (words, numbers, negation, advice
    vocabulary, forbidden phrasings, both drugs named); a passage from a flattened label table is always quoted;
  * `enforce_engine_only` re-checks the finished report: a rewrite that states a tier the engine did not assign, or uses a forbidden
    phrasing, is replaced by its template text (summaries) or dropped back to the verbatim quote (passages);
  * if Ollama is down or a rewrite cannot be grounded, the template text or verbatim quote is used.

Tiers, mechanisms and rules are only READ here (`pairs[*].tiers`, `digest`); nothing in this module can change them.
"""
from __future__ import annotations

import re

from . import analyse as A
from .ground import violates_phrase_guard
from .narrate import quoted_sentence  # noqa: F401  (verbatim fallback lives in narrate_passage)
from .summarise import summarise

_TIER = re.compile(r"\bTier\s*(\d)\b", re.I)


def _engine_tiers(report: dict) -> set[int]:
    return {int(t) for p in report.get("pairs", []) for t in p.get("tiers", [])}


def _bad(text: str, allowed_tiers: set[int]) -> str | None:
    ph = violates_phrase_guard(text)
    if ph:
        return f"forbidden phrasing '{ph}'"
    for m in _TIER.finditer(text):
        if int(m.group(1)) not in allowed_tiers:
            return f"states Tier {m.group(1)}, which the engine did not assign"
    return None


def enforce_engine_only(report: dict) -> list[str]:
    """Replace any LLM-written text that adds a tier or a forbidden phrasing with its template; return what was replaced."""
    allowed, replaced = _engine_tiers(report), []
    summ = report.get("summary") or {}
    for s in summ.get("sentences", []) + summ.get("pair_sentences", []):
        if s.get("mode") == "biomistral" and (why := _bad(s["text"], allowed)):
            s["text"], s["mode"] = s["template"], "template"
            replaced.append(f"summary:{s.get('group', s.get('idx'))}: {why}")
    for p in report.get("pairs", []):
        for n in p.get("narrations", []):
            if n.get("mode") == "biomistral" and (why := _bad(n["text"], allowed)):
                n["mode"] = "quote"
                replaced.append(f"narration:{n.get('pid')}: {why} (flagged; verbatim quote available via the passage)")
    return replaced


def run(typed: list[str], *, narrate: bool = True, narrate_pairs: int = 6) -> dict:
    """Engine + retrieval always; LLM rephrasing when `narrate` and Ollama is reachable (otherwise template/verbatim text)."""
    report = A.analyse(typed)
    if report.get("error") or not report.get("pairs"):
        return report
    llm = {"requested": narrate, "replaced_by_template": []}
    if narrate:
        report["summary"] = summarise(report["digest"])               # unreachable LLM -> template text per sentence
        done = 0
        for p in report["pairs"]:
            if done >= narrate_pairs:
                break
            if p["literature"]["passages"]:
                p["narrations"] = A.narrate_pair(*p["names"]); done += 1
        llm["replaced_by_template"] = enforce_engine_only(report)
    report["pipeline"] = llm
    return report
