"""The opening summary of a report, written by BioMistral and checked against the findings.

The reader gets a short paragraph at the top of the report. It is built group by group from the digest
(ddiplus.digest): BioMistral rewrites one digest group into one plain sentence, ddiplus.ground checks that sentence
against that group's facts, and a sentence that fails is replaced by the deterministic template sentence for the group.
So the paragraph can never contain a drug, number, tier, mechanism, severity or piece of advice that is not in the digest,
and the report always has a summary even when the model is not running.

The "no evidence" group is never rewritten: its permitted phrasing must stay verbatim.
"""
from __future__ import annotations

import hashlib
import os
import json
import re
import time

from .ground import check_sentence, split_sentences, stem, tokens
from .narrate import MODEL as _BIO, RAW_MODELS, LLMUnavailable, generate

MODEL = os.environ.get("DDIPLUS_SUMMARY_MODEL", _BIO)

HEADER = (
    "Writing the opening summary of a drug interaction evidence report for a pharmacist.\n"
    "Each summary sentence is ONE short plain sentence that states only what the facts state: which drugs and pairs, which tier, "
    "which mechanism, which premise is model-predicted or retrieved, and what is missing. It copies names, numbers and tiers exactly. "
    "It never adds severity, advice, causes, doses or conclusions. A tier states the quality of the evidence, not severity.\n\n")

SHOTS = [
    ("4 drugs analysed (zorinavir, paxelol, quelomide, tarvisan), 6 pairs.",
     "4 drugs were analysed (zorinavir, paxelol, quelomide, tarvisan), giving 6 pairs."),
    ("2 derived mechanisms: paxelol → zorinavir via CYP3A4 (Tier 3, paxelol model-predicted p = 0.912); tarvisan → quelomide via CYP2C9 (Tier 2).",
     "2 mechanisms were derived: paxelol → zorinavir via CYP3A4 (Tier 3, with paxelol model-predicted, p = 0.912) and tarvisan → quelomide via CYP2C9 (Tier 2)."),
    ("Documented in DDInter (Tier 1): quelomide + brinazole, zorinavir + tarvisan (no mechanism derived).",
     "quelomide + brinazole and zorinavir + tarvisan are documented in DDInter (Tier 1), with no mechanism derived."),
    ("Documented in DDInter (Tier 1): quelomide + brinazole (no mechanism derived); paxelol + zorinavir (also with a derived mechanism).",
     "quelomide + brinazole is documented in DDInter (Tier 1), with no mechanism derived, and paxelol + zorinavir is documented in DDInter (Tier 1) and also has a derived mechanism."),
    ("CYP inhibition via CYP3A4: paxelol (inhibitor of CYP3A4, retrieved from FDA) → zorinavir, tarvisan (substrates, retrieved from FDA), Tier 2.",
     "Paxelol is an inhibitor of CYP3A4 (retrieved from FDA), and zorinavir and tarvisan are substrates of CYP3A4 (retrieved from FDA), which gives a CYP inhibition mechanism (Tier 2)."),
    ("No property data for brinazole: no record was found, not that a property is absent.",
     "No property data was found for brinazole, which means no record was found, not that a property is absent."),
]
_OK = frozenset("pairs pair drugs drug analysed analyzed found evidence route routes mechanism mechanisms literature documented tier tiers "
                "summary also only derived data record records sources source passages passage supplementary annotated annotated "
                "most several another remaining whether without".split())    # "without" only passes when the facts already carry a negation (check 3)
# "other" lists several pairs with different attributes: a lexical check cannot catch an attribute moved to the wrong pair,
# so that group always uses the template sentence.
_LLM_GROUPS = ("scope", "documented", "gaps", "literature")       # plus the per-mechanism groups "mech0".. (see _llm_ok)
PAIR_LLM = False                                                   # pair lines are no longer shown in the summary; the template form stays for the report


def _llm_ok(gid: str) -> bool:
    return gid in _LLM_GROUPS or (gid.startswith("mech") and gid != "mech_more" and gid[4:].isdigit())


PAIR_HEADER = (
    "Writing one line about one drug pair in a drug interaction evidence report for a pharmacist.\n"
    "The sentence names both drugs, which drug acts on which, the mechanism and enzyme, the tier, and whether each premise is retrieved or "
    "model-predicted. It copies names, numbers and tiers exactly, and names every drug the facts list. It never adds severity, advice, causes, doses or conclusions. "
    "A tier states the quality of the evidence, not severity.\n\n")
PAIR_SHOTS = [
    ("paxelol → zorinavir: CYP inhibition via CYP3A4 (Tier 3, paxelol model-predicted p = 0.912).",
     "Paxelol → zorinavir has a CYP inhibition mechanism via CYP3A4 (Tier 3), with paxelol model-predicted (p = 0.912)."),
    ("tarvisan → quelomide: CYP inhibition via CYP2C9 (Tier 2, every premise retrieved); also documented in DDInter (Tier 1).",
     "Tarvisan → quelomide has a CYP2C9 inhibition mechanism (Tier 2, every premise retrieved) and is also documented in DDInter (Tier 1)."),
]


def _pair_prompt(text: str) -> str:
    shots = "".join(f"Facts: {f}\nSummary sentence: {x}\n\n" for f, x in PAIR_SHOTS)
    return f"{PAIR_HEADER}{shots}Facts: {text[:500]}\nSummary sentence:"


def _retry(prompt: str, why: list[str], model: str) -> str:
    """A chat model gets told why its last sentence was rejected; the completion models (BioMistral, OpenBioLLM) do not, because
    extra instructions in a few-shot document only confuse them."""
    if not why or any(k in model.lower() for k in RAW_MODELS): return prompt
    head, last = prompt.rsplit("Facts: ", 1)
    return f"{head}Facts: {last.split(chr(10) + 'Summary sentence:')[0]}\nNote: the previous attempt was rejected ({'; '.join(why)[:160]}). Use only words that appear in the Facts and name every drug listed.\nSummary sentence:"


def _prompt(text: str) -> str:
    shots = "".join(f"Facts: {f}\nSummary sentence: {s}\n\n" for f, s in SHOTS)
    return f"{HEADER}{shots}Facts: {text[:700]}\nSummary sentence:"


def template_sentence(group: dict) -> str:
    """The always-available sentence: the group's reading-form `prose` when the digest wrote one, else its terse brief. The brief stays
    the model's input and the yardstick for the completeness check."""
    return group.get("prose") or group["brief"]


def _count(text: str, name: str) -> int:
    return len(re.findall(r"(?<![a-z0-9])" + re.escape(name) + r"(?![a-z0-9])", text.lower()))


def incomplete(sentence: str, brief: str, names: set[str]) -> list[str]:
    """What the sentence dropped from the brief: a number, or a mention of a drug (so a listed pair cannot vanish).
    Grounding checks that nothing was added; this checks that nothing required was left out."""
    missing = []
    stoks = set(stem(t) for t in tokens(sentence))
    for t in tokens(brief):
        if any(ch.isdigit() for ch in t) and stem(t) not in stoks and t not in {"1"} | set():
            missing.append(f"number {t}")
    for n in names:
        if _count(brief, n) > _count(sentence, n): missing.append(f"mention of {n}")
    return missing


def contradicts(sentence: str, has_mech: list[str]) -> list[str]:
    """A clause that says "no mechanism" / "without a mechanism" must not name a pair that has one."""
    bad = []
    for clause in re.split(r"[.;]|\bwhile\b|\bbut\b|\bwhereas\b", sentence.lower()):
        if re.search(r"\b(no|without)\b[^,]*\bmechanism", clause):
            bad += [f"says no mechanism for {lab}" for lab in has_mech if lab.lower() in clause or " + ".join(reversed(lab.lower().split(" + "))) in clause]
    return bad


def _names(digest: dict) -> set[str]:
    return {d.lower() for d in digest["drugs"]}


def summarise(digest: dict, *, use_llm: bool = True, model: str = MODEL) -> dict:
    names = _names(digest); t0 = time.time(); out = []
    for g in digest["groups"]:
        tmpl = template_sentence(g)
        sent, mode, why, trace = tmpl, "template", [], []
        if use_llm and _llm_ok(g["id"]):
            for attempt in range(2):
                try:
                    raw = generate(_retry(_prompt(g["brief"]), why if attempt else [], model), seed=attempt, temperature=0.0 if attempt == 0 else 0.35, model=model)
                except LLMUnavailable:
                    why = ["llm unavailable"]; break
                cand = (split_sentences(raw) or [raw])[0] if raw else ""
                ok, reasons = check_sentence(cand, g["text"] + " " + g["brief"], names, _OK) if cand else (False, ["empty output"])
                if ok:
                    gone = incomplete(cand, g["brief"], names)
                    if gone: ok, reasons = False, ["incomplete: " + ", ".join(gone[:3])]
                    bad = contradicts(cand, g.get("has_mech", []))
                    if bad: ok, reasons = False, ["contradicts the findings: " + "; ".join(bad[:2])]
                trace.append(dict(raw=raw, reasons=[] if ok else reasons))
                if ok: sent, mode = cand, "biomistral"; break
                why = reasons
        out.append(dict(group=g["id"], title=g["title"], refs=g.get("refs", []), cites=g.get("cites", []), has_mech=g.get("has_mech", []), text=sent, mode=mode, template=tmpl, rejected=why if mode == "template" else [], trace=trace))
    pairs_out = []
    for pb in digest.get("pair_briefs", []):
        tmpl_pair = pb.get("prose") or pb["brief"]
        sent, mode, why, trace = tmpl_pair, "template", [], []
        if PAIR_LLM and use_llm and "→" in pb["brief"]:   # documented-only pairs are already a one-line fact
            for attempt in range(2):
                try:
                    raw = generate(_retry(_pair_prompt(pb["brief"]), why if attempt else [], model), seed=attempt, temperature=0.0 if attempt == 0 else 0.35, model=model)
                except LLMUnavailable:
                    why = ["llm unavailable"]; break
                cand = (split_sentences(raw) or [raw])[0] if raw else ""
                ok, reasons = check_sentence(cand, pb["text"] + " " + pb["brief"], names, _OK) if cand else (False, ["empty output"])
                if ok:
                    gone = incomplete(cand, pb["brief"], names)
                    if gone: ok, reasons = False, ["incomplete: " + ", ".join(gone[:3])]
                trace.append(dict(raw=raw, reasons=[] if ok else reasons))
                if ok: sent, mode = cand, "biomistral"; break
                why = reasons
        pairs_out.append(dict(idx=pb["idx"], label=pb["label"], cites=pb.get("cites", []), text=sent, mode=mode, template=tmpl_pair, rejected=why if mode == "template" else [], trace=trace))
    n_llm = sum(1 for s in out + pairs_out if s["mode"] == "biomistral")
    return dict(sentences=out, pair_sentences=pairs_out, model=model if use_llm else None, seconds=round(time.time() - t0, 1), rewritten=n_llm, total=len(out) + len(pairs_out))


_CACHE: dict[str, dict] = {}


def summarise_cached(digest: dict) -> dict:
    key = hashlib.sha1(json.dumps([digest["groups"], digest.get("pair_briefs")], sort_keys=True).encode()).hexdigest()
    if key not in _CACHE: _CACHE[key] = summarise(digest)
    return _CACHE[key]
