"""Per-pair explanation: one readable paragraph about one drug pair, written by a local model and checked sentence by sentence.

Why this exists (2026-12-09): the summary rewrite in summarise.py asks the model to restate one template sentence at a time and accepts only
sentences whose every content word is already in that template. That design cannot consolidate anything, so its output reads like the
template. The archived capstone-rgcn-old narration read well because it gave the model the whole pair's facts in chat mode, with worked
examples, and asked for a paragraph. This module does the same, under this project's rules:

* The model sees only the pair's own facts (numbered F1, F2, ...): the DDInter record, the derived mechanisms with their tiers and premise
  kinds, the DrugBank annotation (untiered), verbatim effect quotes, and the permitted absence phrasings. Never source severity.
* Every sentence it writes is checked against those facts (`check`): no forbidden phrasing, no severity or advice word the facts do not
  use, no tier the pair does not have, no number, enzyme or drug-like name the facts do not contain. A sentence that fails is dropped,
  never repaired. If too little survives, one retry is made with the reasons; then the deterministic paragraph is used.
* The paragraph never assigns a tier (only X1 does) and never changes one. It is shown beside the evidence, not instead of it.

The check is narrower than ddiplus.ground (it does not demand that every word appear in the facts), so a real paraphrase can pass. That
also means it can miss a fact attached to the wrong drug; the evaluation (scripts/compare_explain.py) measures how often that happens.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path

import requests

from ddi import phrases

from .narrate import CHAT_URL

MODELS = {
    "biomistral": os.environ.get("DDIPLUS_MODEL", "cniongolo/biomistral:latest"),
    "medgemma2": os.environ.get("DDIPLUS_MEDGEMMA2", "medgemma2:e4b"),
}
DEFAULT_MODEL = "biomistral"
MIN_KEEP = 2                     # fewer surviving sentences than this -> deterministic paragraph

SYSTEM = (
    "You explain the evidence about one pair of drugs to a pharmacist, in one plain paragraph of 3 to 6 sentences.\n"
    "Use ONLY the numbered facts you are given. Combine them into a readable explanation: first what is documented, then the mechanism "
    "and its direction (which drug acts on which, through which enzyme or transporter), then any reported effect, then what is missing.\n"
    "Rules:\n"
    "- Keep each role on the right drug exactly as the facts state it. Never swap the two drugs.\n"
    "- Copy tiers, enzymes, numbers and drug names exactly. Never add a drug, number, enzyme, dose, severity, advice or cause that the facts "
    "do not state.\n"
    "- A tier describes how good the evidence is, not how serious the interaction is.\n"
    "- If a premise is model-predicted, say it is predicted and unconfirmed.\n"
    "- If the facts say no record was found, repeat that wording; never say the combination is safe or that the drugs do not interact.\n"
    "- Write plain prose. No lists, no headings, no fact numbers."
)

EXAMPLES = [
    ("Drugs: paxelol and zorinavir\n"
     "F1. DDInter documents an interaction between paxelol and zorinavir (Tier 1: a documented record). DDInter actions: increased exposure.\n"
     "F2. Mechanism (Tier 3): paxelol is an inhibitor of CYP3A4 (model-predicted, p = 0.912) and zorinavir is a substrate of CYP3A4 "
     "(retrieved from FDA). Expected direction under the cited rule: exposure to zorinavir may increase.\n"
     "F3. Reported effect, quoted from a cited monograph: \"Paxelol raised zorinavir levels in healthy subjects.\"",
     "DDInter documents an interaction between paxelol and zorinavir (Tier 1), recorded as increased exposure. A likely route is CYP3A4: "
     "zorinavir is a substrate of CYP3A4 according to FDA data, and paxelol is predicted by a model to inhibit CYP3A4 (p = 0.912), "
     "so one premise is unconfirmed and the mechanism is Tier 3. Under the cited rule, exposure to zorinavir may increase when paxelol is added. "
     "A cited monograph reports that paxelol raised zorinavir levels in healthy subjects."),
    ("Drugs: lumexine and brinazole\n"
     "F1. Mechanism (Tier 2): lumexine acts on brinazole by cyp inhibition via CYP2C9. Premises: lumexine: cyp_inhibitor = CYP2C9 "
     "(retrieved from FDA); brinazole: cyp_substrate = CYP2C9 (retrieved from FDA). Expected direction under the cited rule: exposure to "
     "brinazole may increase.\n"
     "F2. No interaction record found in the sources searched (DDInter2).",
     "No interaction record found in the sources searched (DDInter2) for lumexine and brinazole. A mechanism was still derived (Tier 2): "
     "lumexine is an inhibitor of CYP2C9 and brinazole is a substrate of CYP2C9, and both properties were retrieved from FDA. Under the cited "
     "rule, exposure to brinazole may increase when lumexine is added."),
    ("Drugs: quelomide and tarvisan\n"
     "F1. No interaction record found in the sources searched (DDInter2).\n"
     "F2. DrugBank (supplementary, no tier): \"The serum concentration of tarvisan can be increased when it is combined with quelomide.\"\n"
     "F3. No mechanistic route identified from the available properties.",
     "No interaction record found in the sources searched (DDInter2) for quelomide and tarvisan. DrugBank, a supplementary source that "
     "carries no tier, states that the serum concentration of tarvisan can be increased when it is combined with quelomide. "
     "No mechanistic route identified from the available properties, so the reason for this change is not explained by the evidence here."),
]

_SEV = re.compile(r"\b(severe|severity|serious|major|minor|moderate|mild|dangerous|life[- ]threatening|fatal|deadly|critical|harmful|"
                  r"significant(?:ly)?|clinically important)\b", re.I)
_ADVICE = re.compile(r"\b(avoid\w*|recommend\w*|should|must|monitor\w*|contraindicat\w*|adjust\w*|discontinu\w*|consult\w*|caution|"
                     r"prescrib\w*|titrat\w*)\b", re.I)
_TIER = re.compile(r"\btier\s*([1-4])\b", re.I)
_NUM = re.compile(r"(?<![A-Za-z])\d+(?:\.\d+)?")
_ENZ = re.compile(r"\b(CYP\s?\d[A-Z0-9]*|P-?gp|P-glycoprotein|OATP\w*|BCRP|UGT\w*|OCT\d|MATE\d?)\b", re.I)
_DRUGLIKE = re.compile(r"\b\w+(?:azole|navir|avir|statin|pril|sartan|olol|mab|tinib|cillin|mycin|cycline|floxacin|zepam|zolam|oxetine|"
                       r"triptan|parin|xaban|gatran|afil|dipine|tidine|prazole|caine|barbital|setron|lukast)\b", re.I)
_HEDGE = re.compile(r"\b(unconfirmed|predicted|model|hypothes\w+|theoretical|speculative|uncertain)\b", re.I)
_STRONG = re.compile(r"\b(confirm\w*|prove[nd]?|proves|establish\w*|demonstrat\w*|definitely|certainly|clearly)\b", re.I)
_BOTH_RETRIEVED = re.compile(r"\b(both|all)\b[^.]*\bretrieved\b", re.I)
_STRENGTH_ROLE = re.compile(r"\b(strong|moderate|weak)\s+(?:\w+\s+){0,2}?(substrate|inhibitor|inducer)\b", re.I)
_EXAMPLE_NAMES = re.compile(r"\b(paxelol|zorinavir|lumexine|brinazole|quelomide|tarvisan)\b", re.I)
_NEG = re.compile(r"\b(no|not|never|neither|nor|without)\b", re.I)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower().replace("‑", "-")).strip()


def facts(pair: dict) -> list[str]:
    """The pair's facts, in reading order. Built from the report's own pair record; nothing is looked up again."""
    a, b = pair["names"]
    out = []
    doc = pair.get("documented") or {}
    if 1 in (pair.get("tiers") or []) or doc.get("status") == "documented":
        line = f"DDInter documents an interaction between {a} and {b} (Tier 1: a documented record)."
        if doc.get("mechanism_text"): line += f" {doc['mechanism_text']}."
        out.append(line)
    for f in pair.get("findings") or []:
        prem = []
        for pr in f.get("premises") or []:
            kind = (f"model-predicted, p = {pr['probability']}" if pr.get("kind") == "predicted" and pr.get("probability") is not None
                    else "model-predicted" if pr.get("kind") == "predicted" else f"retrieved from {str(pr.get('source', '')).split(':')[0] or 'a source'}")
            prem.append(f"{pr['statement']} ({kind})")
        line = (f"Mechanism (Tier {f.get('tier')}): {f['perpetrator']} acts on {f['victim']} by {str(f.get('mechanism', '')).replace('_', ' ')}"
                f"{' via ' + f['gene'] if f.get('gene') else ''}. Premises: {'; '.join(prem)}.")
        if f.get("direction"): line += f" Expected direction under the cited rule: {f['direction']}."
        if f.get("framing") == "intended_effect": line += " This mechanism is the intended purpose of the combination."
        out.append(line)
    sup = pair.get("supplement") or {}
    if sup.get("documented"):
        out.append(f"DrugBank (supplementary, no tier): \"{sup['documented']}\"")
    for e in (pair.get("effects") or [])[:2]:
        if e.get("quote"): out.append(f"Reported effect, quoted from {e.get('citation') or 'a cited source'}: \"{e['quote']}\"")
    for n in pair.get("direction_notes") or []:
        out.append(n)
    for ab in pair.get("absence") or []:
        out.append(ab)
    return out


def _prompt_facts(pair: dict, fs: list[str]) -> str:
    return f"Drugs: {pair['names'][0]} and {pair['names'][1]}\n" + "\n".join(f"F{i}. {f}" for i, f in enumerate(fs, 1))


def check(sentence: str, pair: dict, fs: list[str]) -> list[str]:
    """Reasons a sentence may not be shown. Empty list = it passes."""
    src = _norm(" ".join(fs) + " " + " ".join(pair["names"]))
    s = sentence.strip()
    why = []
    n = len(s.split())
    if n < 5 or n > 70: why.append("length")
    if phrases.forbidden_hits(s): why.append("forbidden phrasing")
    why += [f"severity word '{w}'" for w in {m.group(1).lower() for m in _SEV.finditer(s)} if w not in src]
    why += [f"advice word '{w}'" for w in {m.group(1).lower() for m in _ADVICE.finditer(s)} if w not in src]
    tiers = {str(t) for t in (pair.get("tiers") or [])} | {str(f.get("tier")) for f in pair.get("findings") or []}
    why += [f"tier {t} not assigned" for t in {m.group(1) for m in _TIER.finditer(s)} if t not in tiers]
    s_no_tier = _TIER.sub(" ", s)
    why += [f"number {x} not in facts" for x in {m.group(0) for m in _NUM.finditer(s_no_tier)} if x not in src]
    why += [f"enzyme {e} not in facts" for e in {_norm(m.group(1)).replace(' ', '') for m in _ENZ.finditer(s)} if e not in src.replace(" ", "")]
    why += [f"drug '{d}' not in facts" for d in {m.group(0).lower() for m in _DRUGLIKE.finditer(s)} if d not in src]
    why += [f"'{w}' claim not in facts" for w in {m.group(1).lower() for m in _HEDGE.finditer(s)} if w not in src]
    why += [f"stronger wording '{w}' not in facts" for w in {m.group(1).lower() for m in _STRONG.finditer(s)} if w not in src]
    if re.search(r"\bdocumented\b[^.]*\btier\s*[234]\b|\btier\s*[234]\b[^.]*\bdocumented\b", s, re.I) and "1" not in {str(t) for t in (pair.get("tiers") or [])}:
        why.append("calls a derived mechanism 'documented' (only Tier 1 is a documented record)")
    if re.search(r"\b(both|each of the) drugs\b", s, re.I): why.append("merges the two drugs' roles (the facts give each drug its own role)")
    if _BOTH_RETRIEVED.search(s) and "model-predicted" in src: why.append("says both premises were retrieved, but one is model-predicted")
    if _NEG.search(s) and not _NEG.search(src): why.append("negation not in facts")
    why += [f"copied '{w}' from the worked example" for w in {m.group(0).lower() for m in _EXAMPLE_NAMES.finditer(s)} if w not in src]
    for m in _STRENGTH_ROLE.finditer(s):
        if not re.search(rf"\b{m.group(1).lower()}\s+(?:\w+\s+){{0,2}}?{m.group(2).lower()}\b", src):
            why.append(f"strength '{m.group(1).lower()}' given to a {m.group(2).lower()} but the facts do not say so")
    return why


def _split(text: str) -> list[str]:
    text = re.sub(r"<think>.*?</think>", " ", text, flags=re.S)
    text = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", text, flags=re.M)               # bullets or numbering
    text = re.sub(r"\[?F\d+\]?", "", text)                                            # stray fact numbers
    text = re.sub(r"\s+", " ", text).strip()
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z\"(])", text)
    return [p.strip() for p in parts if p.strip()]


def template(pair: dict) -> str:
    """The deterministic paragraph: the facts joined as prose. Always available; used when the model is off or fails."""
    return " ".join(f if f.endswith((".", '"')) else f + "." for f in facts(pair))


# ---- on-disk cache --------------------------------------------------------------------------------------------------------------
# The model output is a pure function of (model, exact prompt, the code that checks it): sampling is seeded and the temperature is low,
# so the same facts give the same paragraph. A hit returns the stored, already-checked result instead of calling the model again.
# The key includes a hash of this file, so any change to a prompt, a check or an example invalidates every stored result.
# Failures caused by the model being unreachable are never stored. Switch off with DDIPLUS_LLM_CACHE=0.
_CODE = hashlib.sha1(Path(__file__).read_bytes()).hexdigest()[:12]
_CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache" / "ddiplus_llm"


def _ckey(kind: str, model_key: str, *parts: str) -> str:
    return hashlib.sha256("\x1f".join([kind, MODELS[model_key], _CODE, *parts]).encode()).hexdigest()


def _cget(key: str) -> dict | None:
    if os.environ.get("DDIPLUS_LLM_CACHE", "1") == "0": return None
    f = _CACHE_DIR / f"{key}.json"
    try: return json.loads(f.read_text()) | dict(cached=True, seconds=0.0)
    except Exception: return None


def _cput(key: str, result: dict) -> None:
    if os.environ.get("DDIPLUS_LLM_CACHE", "1") == "0" or result.get("error"): return
    try:
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        (_CACHE_DIR / f"{key}.json").write_text(json.dumps(result))
    except Exception:
        pass


def warm(model_key: str = DEFAULT_MODEL) -> bool:
    """Load the model into memory ahead of the first real request (the first call otherwise pays the load time). Never raises."""
    try:
        requests.post(CHAT_URL, json=dict(model=MODELS.get(model_key, MODELS[DEFAULT_MODEL]), messages=[dict(role="user", content="ok")], stream=False,
                                          keep_alive="30m", options=dict(num_predict=1)), timeout=120)
        return True
    except Exception:
        return False


def _chat(model_key: str, messages: list[dict], attempt: int, timeout: float) -> str:
    model = MODELS[model_key]
    body = dict(model=model, messages=messages, stream=False, keep_alive="30m",
                options=dict(temperature=0.2 if attempt == 0 else 0.35, seed=attempt, num_predict=420, num_ctx=4096, repeat_penalty=1.1))
    if model_key != "biomistral": body["think"] = False
    r = requests.post(CHAT_URL, json=body, timeout=timeout)
    r.raise_for_status()
    return (r.json().get("message") or {}).get("content") or ""


def explain(pair: dict, model_key: str = DEFAULT_MODEL, *, timeout: float = 240) -> dict:
    """One checked paragraph for a pair. Returns the kept sentences, what was dropped and why, and which path produced it."""
    if model_key not in MODELS: model_key = DEFAULT_MODEL
    fs = facts(pair)
    base = dict(model=model_key, model_tag=MODELS[model_key], facts=fs, template=template(pair))
    if not fs:
        return base | dict(mode="template", sentences=[], dropped=[], attempts=0, seconds=0.0, error=None)
    msgs = [dict(role="system", content=SYSTEM)]
    for q, a in EXAMPLES:
        msgs += [dict(role="user", content=q), dict(role="assistant", content=a)]
    msgs.append(dict(role="user", content=_prompt_facts(pair, fs)))
    ck = _ckey("explain", model_key, _prompt_facts(pair, fs), "|".join(sorted({str(t) for t in (pair.get("tiers") or [])})))
    hit = _cget(ck)
    if hit: return hit
    t0, dropped, kept, raw = time.perf_counter(), [], [], ""
    try:
        for attempt in range(3):
            raw = _chat(model_key, msgs, attempt, timeout)
            sents = _split(raw)
            kept, dropped = [], []
            for s in sents:
                r = check(s, pair, fs)
                (dropped if r else kept).append(dict(text=s, reasons=r) if r else s)
            if len(kept) >= MIN_KEEP and len(kept) >= len(sents) / 2:
                break
            reasons = sorted({x for d in dropped for x in d["reasons"]})[:6] or ["it was too short"]
            fix = "Some sentences were rejected: " + "; ".join(reasons) + ". Rewrite the paragraph using only the numbered facts, without those problems."
            if attempt == 0: msgs = msgs + [dict(role="assistant", content=raw), dict(role="user", content=fix)]
            else: msgs = [dict(role="system", content=SYSTEM), dict(role="user", content=_prompt_facts(pair, fs) + "\n\n" + fix)]   # no worked example: it was being copied
    except Exception as e:                                       # model not running, not pulled, or timed out
        return base | dict(mode="template", sentences=[], dropped=[], attempts=0, seconds=round(time.perf_counter() - t0, 1),
                           error=f"{type(e).__name__}: {e}"[:200])
    mode = "model" if len(kept) >= MIN_KEEP else "template"
    res = base | dict(mode=mode, sentences=kept if mode == "model" else [], dropped=dropped, raw=raw, attempts=attempt + 1,
                      seconds=round(time.perf_counter() - t0, 1), error=None)
    _cput(ck, res)
    return res


# ---------------------------------------------------------------------------------------------------------------------------------
# Report summary: titled sections (ddiplus.sections), each written by the model from its own facts, under the same checks as `explain`.
# A section whose text fails keeps its deterministic paragraph, so the layout is the same whether or not the model works.
# ---------------------------------------------------------------------------------------------------------------------------------
_NUMWORDS = {w: str(i) for i, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)}

SEC_SYSTEM = (
    "You write one short paragraph of a drug-interaction evidence report for a pharmacist. The paragraph sits under the heading given. "
    "Write 2 to 4 plain sentences using ONLY the numbered facts.\n"
    "Rules:\n"
    "- Mention every pair listed in the facts, with each role on the right drug exactly as stated. Never swap drugs or move a finding to another pair.\n"
    "- Copy tiers, enzymes, numbers, drug names and any DDInter label exactly. Add no dose, advice, cause, opinion or severity of your own.\n"
    "- A tier says how good the evidence is, not how serious the interaction is. Say when a premise is model-predicted and unconfirmed.\n"
    "- Where the facts say no record was found, use that wording; never call a pair safe or say the drugs do not interact.\n"
    "- Plain prose: no lists, no heading, no fact numbers."
)
SEC_EXAMPLES = {
    "overview": ("Heading: What was analysed\nF1. Drugs analysed: 3 drugs (paxelol, zorinavir, lumexine); 3 pairs.\nF2. Pairs with a documented DDInter record (Tier 1): 1.\n"
                 "F3. Pairs with a derived mechanism (Tier 2 or 3): 1.\nF4. Pairs with no tiered evidence: 2.",
                 "The report covers three drugs (paxelol, zorinavir, lumexine), giving three pairs. One pair has a documented DDInter record (Tier 1) and one has a "
                 "mechanism derived from properties (Tier 2 or 3); a pair can have both. Two pairs have no tiered evidence."),
    "documented": ("Heading: Documented in DDInter\nF1. paxelol + zorinavir: documented in DDInter (Tier 1), recorded as increased exposure; DDInter's own label for the record: Moderate.\n"
                   "F2. paxelol + brinazole: documented in DDInter (Tier 1), recorded as increased exposure; DDInter's own label for the record: Moderate.",
                   "Paxelol and zorinavir are documented in DDInter (Tier 1) as increased exposure, and DDInter labels the record Moderate. Paxelol and brinazole "
                   "are documented in DDInter (Tier 1) as increased exposure, also labelled Moderate."),
    "mechanisms": ("Heading: Derived mechanisms\nF1. paxelol + zorinavir: Tier 2 mechanism: paxelol acts on zorinavir by cyp inhibition via CYP3A4 (every premise came from a source); "
                   "expected direction under the cited rule: exposure to zorinavir may increase.\n"
                   "F2. lumexine + brinazole: Tier 3 mechanism: lumexine acts on brinazole by cyp inhibition via CYP2C9 (one premise is model-predicted and unconfirmed); "
                   "expected direction under the cited rule: exposure to brinazole may increase.",
                   "Paxelol inhibits CYP3A4, so under the cited rule exposure to zorinavir may increase; this is Tier 2 because every premise came from a source. "
                   "Lumexine is predicted to act on brinazole through CYP2C9 (Tier 3), where one premise is model-predicted and unconfirmed, and exposure to brinazole may increase."),
    "notier": ("Heading: No tiered record\nF1. paxelol + lumexine: No interaction record found in the sources searched (DDInter2).\n"
               "F2. zorinavir + lumexine: No interaction record found in the sources searched (DDInter2). DrugBank annotation present (untiered).",
               "No interaction record found in the sources searched (DDInter2) for paxelol + lumexine or for zorinavir + lumexine. For zorinavir + lumexine "
               "DrugBank carries an annotation, but it has no tier."),
}


def write_section(sec: dict, names: list[str], model_key: str = DEFAULT_MODEL, *, timeout: float = 240) -> dict:
    """One section's paragraph from the model, checked. mode 'model' replaces the section's template text; 'template' keeps it."""
    if model_key not in MODELS: model_key = DEFAULT_MODEL
    fs = [str(f) for f in sec.get("facts") or []]
    base = dict(id=sec.get("id"), model=model_key)
    ex = SEC_EXAMPLES.get(sec.get("id"))
    if not fs or not ex: return base | dict(mode="template", text=None, dropped=[], seconds=0.0, error=None)
    flat0 = " ".join(fs)
    pseudo = dict(names=list(names), tiers=sorted({int(t) for t in re.findall(r"\bTier\s*([1-4])\b", flat0)} | {int(t) for t in re.findall(r"\bTier\s*\d or ([1-4])\b", flat0)}), findings=[])
    labels = [str(x) for x in sec.get("labels") or []]
    prompt = f"Heading: {sec.get('heading')}\n" + "\n".join(f"F{i}. {f}" for i, f in enumerate(fs, 1))
    msgs = [dict(role="system", content=SEC_SYSTEM), dict(role="user", content=ex[0]), dict(role="assistant", content=ex[1]), dict(role="user", content=prompt)]
    flat = " ".join(fs)

    def verdict(s: str) -> list[str]:
        r = check(s, pseudo, fs)
        for w, d in _NUMWORDS.items():
            if re.search(rf"\b{w}\b", s, re.I) and not re.search(rf"(?<![\w.]){d}(?!\w|\.\d)", flat) and not re.search(rf"\b{w}\b", flat, re.I): r.append(f"count '{w}' not in facts")
        named = [x for x in names if x.lower() in s.lower()]
        # a DDInter label or a tier belongs to one pair: it must appear in a fact line that names exactly the drugs this sentence names
        labs = {m.lower() for m in re.findall(r"\b(Major|Moderate|Minor)\b", s)}
        if labs and len(named) != 2: r.append("a DDInter label must sit in a sentence that names exactly one pair")
        if len(named) == 2:
            lines = [f for f in fs if all(x.lower() in f.lower() for x in named)]
            for w in labs:
                if not any(re.search(rf"\b{w}\b", f, re.I) for f in lines): r.append(f"label '{w}' is not recorded for this pair")
            for t in {m for m in re.findall(r"\bTier\s*([1-4])\b", s)}:
                if lines and not any(re.search(rf"\bTier\s*{t}\b", f) for f in lines): r.append(f"Tier {t} is not the tier of this pair")
        for e in {_norm(m.group(1)).replace(" ", "") for m in _ENZ.finditer(s)}:
            if not any(e in _norm(f).replace(" ", "") and all(x.lower() in f.lower() for x in named) for f in fs): r.append(f"enzyme {e} is not attached to the drugs named")
        return r

    ck = _ckey("section", model_key, prompt, ",".join(names), flat0)
    hit = _cget(ck)
    if hit: return hit
    t0, dropped, text, raw = time.perf_counter(), [], None, ""
    try:
        for attempt in range(3):
            raw = _chat(model_key, msgs, attempt, timeout)
            raw_ = re.sub(r"(?im)^\s*heading:.*$", "", raw)
            sents = _split(raw_)
            bad = [dict(text=x, reasons=verdict(x)) for x in sents]
            bad = [b for b in bad if b["reasons"]]
            ok = [x for x in sents if x not in {b["text"] for b in bad}]
            para = " ".join(ok)
            missing = [l for l in labels if not all(n.lower() in para.lower() for n in l.split(" + "))]
            if ok and not bad and not missing and 1 <= len(ok) <= 8:
                text, dropped = para, []
                break
            dropped = bad + ([dict(text="(paragraph)", reasons=[f"does not mention {', '.join(missing)}"])] if missing else [])
            why = sorted({x for d in dropped for x in d["reasons"]})[:6] or ["it was too short"]
            fix = "The paragraph was rejected: " + "; ".join(why) + ". Rewrite it using only the numbered facts and mention every pair."
            if attempt == 0: msgs = msgs + [dict(role="assistant", content=raw), dict(role="user", content=fix)]
            else: msgs = [dict(role="system", content=SEC_SYSTEM), dict(role="user", content=prompt + "\n\n" + fix)]       # no worked example: it was being copied
    except Exception as e:
        return base | dict(mode="template", text=None, dropped=[], seconds=round(time.perf_counter() - t0, 1), error=f"{type(e).__name__}: {e}"[:200])
    res = base | dict(mode="model" if text else "template", text=text, dropped=dropped, seconds=round(time.perf_counter() - t0, 1), error=None)
    _cput(ck, res)
    return res
