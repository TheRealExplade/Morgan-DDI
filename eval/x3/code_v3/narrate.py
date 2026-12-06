"""BioMistral narration of retrieved passages.

What was wrong: the community BioMistral build behind `cniongolo/biomistral` is a *base-style* model
that Ollama wraps in a ChatML template it was never trained on. Through /api/chat it returned an empty
reply for the explainer's report prompt (23 of 23 runs, 7 tokens each), and without the template it
rambled or echoed the system text.

What works: treat it as a completion model.
  * /api/generate with raw=True (no template), a few-shot "document" whose examples use invented drug
    names (no real pharmacology can leak from the examples),
  * ONE passage per call, one sentence out, greedy decoding, stop at the first newline,
  * every sentence goes through ddiplus.ground.check_sentence; a failing sentence is retried with a
    different seed, and if it still fails the verbatim sentence from the passage is shown, labelled
    "quoted" (never presented as a rewrite).

The model may rephrase; it cannot add a fact, a severity, advice, a drug or a negation the passage does not
contain, because such a sentence never reaches the reader.
"""
from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass, field

import requests

from .ground import check_narration, check_sentence, clean_passage, is_reference_text, prepare_passage, split_sentences, stems, tokens

MODEL = os.environ.get("DDIPLUS_MODEL", "cniongolo/biomistral:latest")
URL = os.environ.get("DDIPLUS_OLLAMA", "http://127.0.0.1:11434/api/generate")

HEADER = (
    "Rewriting passages from a drug interaction reference for a pharmacist.\n"
    "Each rewrite is ONE short sentence in plain words, shorter than the passage. It states only what the passage "
    "states about the two named drugs and does not copy the passage word for word.\n"
    "It copies numbers and units exactly as written and never computes a new number or percentage. It never adds advice "
    "(nothing is \"needed\" or \"recommended\" unless the passage says so), severity, other drugs, causes or conclusions. "
    "If the passage says something is unknown or unproven, the rewrite says so. It names BOTH drugs, keeps every \"not\", \"no\" and "
    "\"did not\" exactly as the passage uses it, and never joins statements from different sentences into one claim.\n\n")

SHOTS = [
    ("zorinavir + paxelol",
     "In a study of 12 healthy subjects, paxelol 200 mg daily increased the AUC of a single dose of zorinavir by "
     "about 3-fold. This is thought to be due to inhibition of CYP3A4 by paxelol. The clinical importance is unknown.",
     "Paxelol roughly tripled the AUC of zorinavir in 12 healthy subjects, probably through CYP3A4 inhibition, and the "
     "clinical importance is unknown."),
    ("quelomide + tarvisan",
     "Tarvisan did not alter the pharmacokinetics of quelomide in 8 patients.",
     "Tarvisan did not change the pharmacokinetics of quelomide in 8 patients."),
    ("virelan + tomazide",
     "Virelan, dosutan and keprolide do not appear to alter the effect of tomazide. However, isolated cases of raised "
     "levels have been described with virelan. A slight increase in effect has been seen with marzolan.",
     "Virelan did not appear to alter the effect of tomazide, though isolated cases of raised levels have been described."),
    ("brinazole + lumexine",
     "An isolated report describes a patient taking brinazole whose serum lumexine concentration rose after the "
     "antibacterial was started, and symptoms of toxicity developed. The mechanism is not understood.",
     "In one reported patient taking brinazole, serum lumexine rose and symptoms of toxicity developed; "
     "the mechanism is not understood."),
]


def _prompt(a: str, b: str, passage: str) -> str:
    shots = "".join(f"Drugs: {d}\nPassage: {p}\nOne-sentence rewrite: {r}\n\n" for d, p, r in SHOTS)
    return f"{HEADER}{shots}Drugs: {a} + {b}\nPassage: {clean_passage(passage)[:700]}\nOne-sentence rewrite:"


class LLMUnavailable(RuntimeError):
    pass


# Biomedical fine-tunes whose Ollama builds wrap the prompt in a system prompt / template they echo back (observed: OpenBioLLM
# repeats its own system text), so they are driven as plain few-shot completion models, like BioMistral.
RAW_MODELS = ("biomistral", "openbiollm")
CHAT_URL = URL.rsplit("/", 1)[0] + "/chat"


def generate(prompt: str, *, seed: int = 0, temperature: float = 0.0, model: str = MODEL, timeout: float = 120) -> str:
    """BioMistral is a base model (raw completion). Any other model name is treated as an instruction/chat model: the same
    few-shot prompt goes in as one user turn and only the first line of the reply is used. The grounding check is identical."""
    if not any(k in model.lower() for k in RAW_MODELS):
        body = {"model": model, "stream": False, "think": False, "keep_alive": "30m",
                "messages": [{"role": "user", "content": prompt + "\n\n(Reply with the one sentence only.)"}],
                "options": {"temperature": temperature, "seed": seed, "num_predict": 140, "num_ctx": 4096}}
        try:
            r = requests.post(CHAT_URL, json=body, timeout=timeout); r.raise_for_status()
        except requests.RequestException as exc:
            raise LLMUnavailable(str(exc)) from exc
        txt = (r.json().get("message") or {}).get("content", "").strip()
        return re.sub(r"^(Summary sentence|One-sentence rewrite):\s*", "", txt.splitlines()[0].strip()) if txt else ""
    body = {"model": model, "prompt": prompt, "raw": True, "stream": False, "keep_alive": "30m",
            "options": {"temperature": temperature, "seed": seed, "num_predict": 110, "num_ctx": 4096,
                        "stop": ["\n", "Drugs:", "Passage:"]}}
    try:
        r = requests.post(URL, json=body, timeout=timeout); r.raise_for_status()
    except requests.RequestException as exc:
        raise LLMUnavailable(str(exc)) from exc
    return r.json().get("response", "").strip()


@dataclass
class Narration:
    pid: str
    text: str
    mode: str                         # "biomistral" | "quoted"
    attempts: int = 0
    first_raw: str = ""
    first_reasons: list[str] = field(default_factory=list)
    seconds: float = 0.0


_OUTCOME = re.compile(r"\b(increas|decreas|reduc|rais|lower|alter|affect|chang|inhibit|induc|level|concentration|clearance|auc|"
                      r"toxicity|bleeding|prolong|no effect|did not|not alter|not affect|unknown|reported)", re.I)


def quoted_sentence(passage: str, aliases: list[set[str]]) -> str:
    """Verbatim fallback: the sentence that names the drugs, plus the following sentence when that one carries the
    outcome (levels, effect, "did not affect" ...). At most 60 words; never reworded."""
    sents = [s for s in split_sentences(clean_passage(passage)) if len(s.split()) >= 4]
    if not sents: return clean_passage(passage)[:260]
    def names_hit(s): return sum(any(a in s.lower() for a in al) for al in aliases)
    lead = max(range(len(sents)), key=lambda i: (names_hit(sents[i]), bool(_OUTCOME.search(sents[i])), -i))
    pick = [sents[lead]]
    if not _OUTCOME.search(sents[lead]) and lead + 1 < len(sents) and _OUTCOME.search(sents[lead + 1]):
        pick.append(sents[lead + 1])
    elif names_hit(sents[lead]) < len(aliases) and lead + 1 < len(sents) and names_hit(sents[lead + 1]):
        pick.append(sents[lead + 1])
    words = " ".join(pick).split()
    return " ".join(words[:60]) + (" ..." if len(words) > 60 else "")


def narrate_passage(pid: str, a: str, b: str, passage: str, aliases: list[set[str]], *, retries: int = 3,
                    model: str = MODEL, level: str = "pair", classes: list[set[str]] | None = None) -> Narration:
    alias_sets = [set(al) | {n.lower()} for al, n in zip(aliases, (a, b))]
    names = {x for al in alias_sets for x in al}
    passage = prepare_passage(passage)
    t0 = time.time()
    first_raw, first_reasons = "", []
    if is_reference_text(passage):      # a bibliography block says nothing about the pair: never rewritten
        return Narration(pid, quoted_sentence(passage, aliases), "quoted", 0, "", ["reference list"], time.time() - t0)
    prompt = _prompt(a, b, passage)
    for attempt in range(retries + 1):
        try:
            raw = generate(prompt, seed=attempt, temperature=0.0 if attempt == 0 else 0.35, model=model)
        except LLMUnavailable:
            return Narration(pid, quoted_sentence(passage, aliases), "quoted", attempt, "", ["llm unavailable"], time.time() - t0)
        sent = (split_sentences(raw) or [raw])[0] if raw else ""
        ok, reasons = check_narration(sent, passage, names, alias_sets, level, classes) if sent else (False, ["empty output"])
        if attempt == 0: first_raw, first_reasons = raw, reasons
        if ok:
            return Narration(pid, sent, "biomistral", attempt + 1, first_raw, first_reasons, time.time() - t0)
    return Narration(pid, quoted_sentence(passage, aliases), "quoted", retries + 1, first_raw, first_reasons, time.time() - t0)
