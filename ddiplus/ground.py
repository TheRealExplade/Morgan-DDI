"""Claim-level grounding for generated sentences.

A generated sentence is shown only if everything it asserts is in the passage it cites. The check is
lexical and deliberately conservative (adapted from ddi/explain/ground.py, which grounds on structured
claims; this one grounds on retrieved passages): a false drop costs a paraphrase, a false keep costs a
claim nobody made.

A sentence is kept only if ALL of these hold:
  1. it is one sentence of 6-60 words and contains none of the forbidden phrasings;
  2. every content word is in the passage, the pair's names, or is neutral glue / a hedge;
     tokens containing a digit (CYP3A4, 30 mg) must match exactly;
  3. a negation ("not", "no", "unlikely") appears only if the passage has a negation;
  4. advice or severity vocabulary ("should", "avoid", "severe", "contraindicated") appears only if the
     passage uses it, so the model cannot add management or severity of its own;
  5. it names at least one of the two drugs.
"""
from __future__ import annotations

import re

FORBIDDEN = ("no interaction", "safe", "no interaction expected", "overall risk", "risk score", "total risk",
             "combined risk", "risk level", "severity score", "cumulative", "aggregate", "interaction burden")
GLUE = frozenset(
    "a an the of to from and or is are was were be been being it its in on with by as that this these those for at "
    "which when so also both each their there than then into via drug drugs pair other either who whom whose while "
    "after before during between among over under up down out about against per can has have had do does did "
    "patients patient subjects study studies case cases".split())
HEDGES = frozenset("may might possible possibly could potentially".split())
NEGATIONS = frozenset("no not never without neither nor cannot unlikely none nothing n't".split())
STRONG = frozenset("should avoid avoided monitor monitoring recommend recommended advise advised consider discontinue "
                   "stop contraindicated severe serious dangerous fatal life-threatening major minor moderate mild "
                   "necessary essential important prudent".split())
# Harmless paraphrase only. Direction words stay in matching groups (increase never matches decrease) and
# causal, severity and advice words are deliberately absent: those must be in the passage.
_EQUIV_GROUPS = [
    "alter alters altered change changes changed affect affects affected influence influenced modify modified",
    "take takes taking taken given give receiving received administered using used use treated co-administered",
    "led lead leads leading result results resulting resulted",
    "increase increased increases raised raise elevated higher rose risen rise greater",
    "decrease decreased decreases reduced reduce lowered lower reduction fall fell",
    "occur occurred develop developed experienced experience",
    "patient patients subject subjects volunteer volunteers people",
    "level levels concentration concentrations",
    "inhibit inhibits inhibited inhibitor inhibition inhibiting",
    "unknown unclear uncertain not-established",
    "suggest suggests suggested indicate indicates indicated show shows showed shown report reports reported describe describes described found demonstrated",
    "reduces reduce reduced reducing",
    "effect effects",
    "significantly markedly substantially",
]
_EQUIV = {w: f"~{i}" for i, g in enumerate(_EQUIV_GROUPS) for w in g.split()}
_NUMWORDS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10"}
_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9\-']*|\d+(?:\.\d+)?")
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\[])")


def _norm(t: str) -> str:
    return re.sub(r"n['’]t\b", " not", t)


def tokens(text: str) -> list[str]:
    """Words, lower-cased. Hyphenated compounds are split ("steady-state" -> steady, state) and possessives
    dropped, so harmless typographic differences between a passage and its rewrite do not count as new words."""
    out = []
    for t in _TOKEN.findall(_norm(text).replace("’", "'")):
        t = re.sub(r"'s$", "", t.lower()).strip("'-")
        if not t: continue
        if "-" in t and not any(ch.isdigit() for ch in t):
            out.extend(part for part in t.split("-") if part)
        else:
            out.append(t)
    return out


def stem(tok: str) -> str:
    if tok in _NUMWORDS: return _NUMWORDS[tok]
    if tok in _EQUIV: return _EQUIV[tok]
    if any(ch.isdigit() for ch in tok): return tok
    return tok[:5] if tok.isalpha() and len(tok) >= 6 else tok


def stems(text: str) -> set[str]:
    return {stem(t) for t in tokens(text)}


def violates_phrase_guard(text: str) -> str | None:
    low = text.lower()
    for ph in FORBIDDEN:
        if re.search(r"\b" + re.escape(ph) + r"\b", low): return ph
    return None


def check_sentence(sentence: str, passage: str, names: set[str], extra_ok: frozenset = frozenset()) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    words = sentence.split()
    if not (6 <= len(words) <= 60): reasons.append("length")
    if len(_SENT.split(sentence.strip())) > 1: reasons.append("not one sentence")
    ph = violates_phrase_guard(sentence)
    if ph: reasons.append(f"forbidden phrasing '{ph}'")
    pst = stems(passage); nst = set()
    for n in names: nst |= stems(n)
    unsupported = []
    toks = tokens(sentence)
    for t in toks:
        if t in GLUE or t in HEDGES or t in extra_ok: continue
        s = stem(t)
        if s in pst or s in nst or t in pst: continue
        unsupported.append(t)
    if unsupported: reasons.append("unsupported words: " + ", ".join(unsupported[:5]))
    ptoks = set(tokens(passage))
    if any(t in NEGATIONS for t in toks) and not (ptoks & NEGATIONS): reasons.append("negation not in passage")
    for t in toks:
        if t in STRONG and t not in ptoks: reasons.append(f"added vocabulary '{t}'"); break
    low = sentence.lower()
    if not any(any(a in low for a in aliases) for aliases in ([n] for n in names)): reasons.append("names neither drug")
    return (not reasons, reasons)


def clean_passage(text: str) -> str:
    """Remove what the book's typesetting leaves in the text: footnote numbers after punctuation
    ("exposure.1 The"), list markers ("(a)"), and a leading sentence fragment."""
    t = " ".join(text.split())
    t = re.sub(r"(?<=[A-Za-z)])([.;:,])\d{1,3}(?=\s|$)", r"\1", t)
    t = re.sub(r"(?:^|(?<=\s))\([a-z]\)\s+", "", t)
    t = t.lstrip(" .;,")
    return t


def split_sentences(text: str) -> list[str]:
    out = []
    for block in re.split(r"\n+", text.strip()):
        out += [s.strip() for s in _SENT.split(block) if s.strip()]
    return out


# ----------------------------------------------------------------------------------------------------------------------
# v2 narration checks. Added after the v1 X3 evaluation (eval/x3/x3_eval.md); `check_sentence` above is UNCHANGED, because the
# summary path and the P4 re-run use it. These extra checks apply to narrations of retrieved literature passages only.
# Each one answers a failure the v1 run found (R29 heading and reference title, R30/R27 off-pair sentence, R33 polarity flip).
# ----------------------------------------------------------------------------------------------------------------------
_MARKUP = re.compile(r"[#*_|·]|openfda|api\.fda\.gov|stockley|\b9th ed\b|\bp\.\s*\d|\bsource:", re.I)
_VERB_CUES = frozenset(
    "is are was were be been has have had do does did may might can could will would should must appears appear appeared "
    "increase increased increases raise raised raises elevate elevated elevates decrease decreased decreases reduce reduced "
    "reduces lower lowered lowers inhibit inhibits inhibited induce induces induced alter alters altered affect affects "
    "affected change changed changes cause caused causes lead led leads result resulted results prolong prolonged prolongs "
    "enhance enhanced enhances potentiate potentiated report reported reports find found show showed shown suggest suggested "
    "suggests develop developed occur occurred metabolise metabolised metabolize metabolized require required requires "
    "recommend recommended displace displaced reach reached take took taken given give gave experienced note noted "
    "observed observe confirmed confirm remain remained remains unchanged".split())
_REF_ENTRY = re.compile(r"\(\s*(?:19|20)\d\d\s*\)\s*\d+\s*[,:]\s*\d+")
_NEG_PHRASES = re.compile(r"\b(?:do(?:es)? not|did not|no|not|never|without|unlikely|none|nor|cannot|unaltered|unchanged)\b", re.I)
_QUALIFIERS = frozenset("isolated case cases reported report reports described anecdotal single patient".split())
# v3 (after the multi-drug QA, eval/qa_multidrug/QA_REPORT.md):
# * management advice is shown only verbatim (CLAUDE.md), so a rewrite that carries advice wording falls back to the quote;
# * numbered or all-capitals label headings ("7.5 Warfarin (CYP2C9 Substrates)", "7 DRUG INTERACTIONS:") are not claims;
# * a rewrite must be carried by one passage sentence or two adjacent ones, so it cannot join statements from different places.
_ADVICE = re.compile(r"\b(?:should|must|avoid\w*|recommend\w*|monitor\w*|contraindicat\w*|discontinu\w*|do not exceed|not exceed|"
                     r"reduce (?:the )?dose|dose (?:reduction|adjustment)|adjust\w* (?:the )?dos\w*|caution|consider\w*|advis\w*|"
                     r"titrat\w*|withh[eo]ld\w*|stop(?:ped|ping)?)\b", re.I)
# any statement about changing a dose is advice-shaped (QA run 2: "reduces warfarin dose by one-third", turned from advice into a claim)
_DOSE_CHANGE = re.compile(r"\b(?:reduc\w*|lower\w*|increas\w*|rais\w*|halv\w*|adjust\w*|decreas\w*)\b[^.;]{0,40}\bdos(?:e|es|age|ing)\b|"
                          r"\bdos(?:e|es|age|ing)\b[^.;]{0,25}\b(?:reduc\w*|lower\w*|increas\w*|adjust\w*|decreas\w*)\b", re.I)
_LABEL_HEADING = re.compile(r"^\s*\d+(?:\.\d+)*\s+[A-Z]|\b[A-Z]{3,}(?:\s+[A-Z]{3,})+\b")
SUPPORT_MIN = 0.8


def is_reference_text(passage: str) -> bool:
    """A reference list or bibliography block (two or more journal citations) is not a statement about the pair."""
    return len(_REF_ENTRY.findall(passage)) >= 2


def prepare_passage(passage: str) -> str:
    """clean_passage plus removal of the markdown heading and source line that the label chunks carry."""
    t = re.sub(r"(?m)^\s*#.*$", " ", passage)
    t = re.sub(r"_?Source:[^_\n]*_?", " ", t, flags=re.I)
    t = re.sub(r"(?i)\bopenFDA \(api\.fda\.gov\)[^.]*\.[^.]*\.", " ", t)
    return clean_passage(t)


def _mentions(text_low: str, aliases: set[str]) -> bool:
    return any(re.search(r"(?<![a-z0-9])" + re.escape(a.lower()) + r"(?![a-z0-9])", text_low) for a in aliases if a)


def _plural_forms(classes: set[str]) -> set[str]:
    """Class names as books write them: "statins" also as "statin", "protease inhibitors" also as "protease inhibitor"."""
    out = set()
    for c in classes:
        if c.endswith("s") and len(c) > 4: out.add(c[:-1])
        out.add(c.replace("-", " "))
    return out


def _negated(sentence: str) -> bool:
    return bool(_NEG_PHRASES.search(_norm(sentence)))


# v4 (rater review of v3 row 162): openFDA label tables are flattened with a row's "Examples ..." cell AFTER that row's own text, so
# "Examples Quinidine, fluoxetine, paroxetine and bupropion Inhibitors of CYP3A4 Clinical Impact: ..." reads as if the examples belong to
# the next row. A rewrite that uses a drug from such a cell, or an enzyme, cannot be trusted to keep the right row: quote instead.
_EXAMPLES_CELL = re.compile(r"\bExamples?\s+((?:[A-Z][\w-]+)(?:(?:,\s*|\s+and\s+)[A-Za-z][\w-]+)*)")


def flattened_example_terms(passage: str) -> set[str]:
    """Lower-case words in any flattened 'Examples <drug list>' cell of the passage (empty set if none)."""
    out: set[str] = set()
    for m in _EXAMPLES_CELL.finditer(passage):
        out |= {w.lower() for w in re.findall(r"[A-Za-z][\w-]+", m.group(1))} - {"and", "examples", "example"}
    return out


def check_narration(sentence: str, passage: str, names: set[str], alias_sets: list[set[str]], level: str = "pair",
                    class_sets: list[set[str]] | None = None) -> tuple[bool, list[str]]:
    """check_sentence plus the v2 checks. `alias_sets` holds one set of lower-case names per drug of the pair.
    `level` is the passage's evidence level: a pair-level passage must be narrated with BOTH drugs named; a class-level passage
    speaks of drug classes, so one named pair drug is enough (as in v1)."""
    ok, reasons = check_sentence(sentence, passage, names)
    reasons = list(reasons)
    toks = set(tokens(sentence))
    if _MARKUP.search(sentence) or not sentence.rstrip().endswith("."):
        reasons.append("heading or citation text")
    if not (toks & _VERB_CUES):
        reasons.append("no verb: a title or fragment, not a claim")
    if _ADVICE.search(sentence) or _DOSE_CHANGE.search(sentence):
        reasons.append("management advice: shown verbatim only")
    if _LABEL_HEADING.search(sentence):
        reasons.append("label heading text")
    low = sentence.lower()
    ex = flattened_example_terms(passage)
    if ex and (re.search(r"\bcyp\w*", low) or any(re.search(rf"\b{re.escape(w)}\b", low) for w in ex)):
        reasons.append("flattened label table: the row an example cell belongs to is ambiguous; shown verbatim only")
    missing = [i for i, al in enumerate(alias_sets) if not _mentions(low, al)]
    if level == "pair":
        if missing: reasons.append("does not name both drugs")
    else:
        # v3 (QA run 2): a class-level rewrite must still be about THIS pair: each drug named, by its own name or by a class it belongs to
        # ("clarithromycin increased the AUC of pravastatin" for simvastatin + clarithromycin names neither simvastatin nor statins).
        cls = class_sets or [set() for _ in alias_sets]
        unnamed = [i for i in missing if not _mentions(low, cls[i] | _plural_forms(cls[i]))]
        if len(missing) == len(alias_sets): reasons.append("names neither drug")
        elif unnamed: reasons.append("does not name the other drug or its class")
    # anchor: the passage sentence that carries the rewrite, chosen among those naming a pair drug
    psents = split_sentences(passage)
    pair_sents = [s for s in psents if any(_mentions(s.lower(), al) for al in alias_sets)]
    if not pair_sents:
        reasons.append("no passage sentence names a pair drug")
    else:
        sst = {stem(t) for t in tokens(sentence) if t not in GLUE and t not in HEDGES}
        best = max(pair_sents, key=lambda s: (len(sst & stems(s)), -len(s)))
        if _negated(best) and not _negated(sentence):
            reasons.append("passage sentence is negated, rewrite is not")
        elif _negated(sentence) and not _negated(best):
            reasons.append("rewrite is negated, passage sentence is not")
    if psents:
        name_st = set()
        for al in alias_sets:
            for a in al: name_st |= stems(a)
        content = {stem(t) for t in tokens(sentence) if t not in GLUE and t not in HEDGES} - name_st
        if content:
            wins = [stems(x) for x in psents] + [stems(x + " " + y) for x, y in zip(psents, psents[1:])]
            cover = max(len(content & w) / len(content) for w in wins)
            if cover < SUPPORT_MIN:
                reasons.append(f"not carried by one passage sentence ({cover:.0%})")
    return (not reasons, reasons)
