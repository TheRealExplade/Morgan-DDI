"""Pair-specific literature retrieval.

What was wrong with the stock pipeline (measured, see docs/REPORT.md):
  * a fixed L2 cut-off (0.70) handed context to 53% of pairs that had no relevant passage;
  * one typo in a drug name halved recall;
  * 31% of monographs are class-level, so a literal name join cannot reach them.

What this module does instead. Candidates come from three independent routes (dense similarity in
both name orders, an exact alias join, and class-level monograph titles). Each candidate is then
*classified by evidence level*, and only classified candidates are ever shown or narrated:

    pair     the monograph title names both drugs (any alias), or a label about one drug names the
             other, or the chunk text names both drugs
    class    the monograph title names the classes the two drugs belong to
    related  dense-similar but with no name evidence: shown as "related reading", never narrated

A passage that merely *names both drugs* is not a finding of this system and does not by itself show
the passages document an interaction (see ddi.evidence.retrieve, whose bibliography filter and
label-ownership rule are reused here).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .corpus import SOURCE_KIND, Corpus, get_corpus, looks_like_references
from .ground import clean_passage
from .names import NameIndex, get_index, norm, phrase_in

RELATED_MAX_DIST = 0.55
EXCERPT_CHARS = 380
SECTION_ORDER = ("summary", "Mechanism", "Clinical evidence and mechanism", "Clinical evidence",
                 "Clinical evidence, mechanism, importance and management",
                 "Mechanism, importance and management", "Importance and management", "lead_in")


def _tmpl(a: str, b: str) -> str:
    return f"{a} {b} drug interaction clinical significance"


@dataclass
class Passage:
    idx: int
    level: str                      # pair | class | related
    kind: str                       # Stockley9thEd | openFDA | other
    citation: str
    section: str | None
    text: str
    distance: float | None
    why: str
    monograph_id: str | None = None
    title: str | None = None
    page: int | str | None = None
    file: str | None = None

    @property
    def excerpt(self) -> str:
        t = clean_passage(self.text)
        if len(t) <= EXCERPT_CHARS: return t
        return t[:EXCERPT_CHARS].rsplit(" ", 1)[0] + " ..."


@dataclass
class Result:
    a: str
    b: str
    a_in: str                       # what the user typed
    b_in: str
    corrected: dict = field(default_factory=dict)       # typed -> corrected
    passages: list[Passage] = field(default_factory=list)   # pair + class level only
    related: list[Passage] = field(default_factory=list)
    diag: dict = field(default_factory=dict)

    @property
    def has_evidence(self) -> bool:
        return bool(self.passages)


def _label_files(m: dict) -> str:
    """The label file(s) a chunk came from. The index stores one file as `file` and a chunk shared by several labels as `files` (comma-separated)."""
    return m.get("file") or m.get("files") or ""


def _split_side(side: str) -> list[str]:
    """Tokens of one side of a monograph title ("Calcium-channel blockers; Nifedipine" -> calcium-channel blockers, nifedipine).
    v2 fixes two bugs that kept class titles from ever matching:
      * "X and related drugs" / "X and related Y" are rewritten BEFORE the split on " and " (before, the split ran first, so
        "Tricyclic and related antidepressants" became the unmatched tokens "tricyclic" and "related antidepressants");
      * every hyphenated token is also kept without its hyphen ("calcium-channel blockers" -> "calcium channel blockers"), because
        the class index spells classes without hyphens; the hyphenated form is kept too, so nothing that matched before is lost."""
    side = side.lower()
    side = re.sub(r"\s+and related drugs\b", "", side)
    side = re.sub(r"\b([\w-]+) and related ([\w-]+)", r"\1 \2", side)
    inner = re.findall(r"\(([^)]*)\)", side)
    side = re.sub(r"\([^)]*\)", " ", side) + " ; " + " ; ".join(inner)
    parts = re.split(r";| or | and ", side)
    out = []
    for p in parts:
        p = norm(re.sub(r"\b(and related drugs|and related)\b", "", p))
        if not p: continue
        out.append(p)
        if "-" in p:
            d = re.sub(r"\s+", " ", p.replace("-", " ")).strip()
            if d and d not in out: out.append(d)
    return out


class Literature:
    def __init__(self, corpus: Corpus | None = None, names: NameIndex | None = None):
        self.c = corpus or get_corpus()
        self.names = names or get_index()
        self.names.extend_vocab({m.get("drug_name") for m in self.c.meta if m.get("drug_name")})
        self.title_sides: dict[str, list[list[str]]] = {}
        self.by_side: dict[str, set[str]] = {}
        for mid, idxs in self.c.mono.items():
            title = self.c.meta[idxs[0]].get("monograph_title") or ""
            sides = [_split_side(s) for s in title.split(" + ")]
            self.title_sides[mid] = sides
            for side in sides:
                for tok in side:
                    self.by_side.setdefault(tok, set()).add(mid)
                    self.names.extend_vocab([tok])

    # ---- helpers ------------------------------------------------------------------
    def _side_match(self, side: list[str], aliases: set[str], classes: set[str]) -> str | None:
        for tok in side:
            if tok in aliases: return "drug"
        for tok in side:
            if tok in classes: return "class"
        return None

    def _title_touches(self, mid: str | None, one: set[str], other: set[str]) -> bool:
        sides = self.title_sides.get(mid or "") or []
        for side in sides:
            if any(t in one or t in other for t in side): return True
        return False

    def _title_has_other_drug(self, mid: str | None, A: set[str], B: set[str], CA: set[str], CB: set[str]) -> bool:
        """True if a side of the monograph title is a specific third drug: a side that touches neither of the pair's drugs nor
        their classes, yet names a drug the name index knows ("Ciclosporin + Opioids" for diazepam + morphine). A passage in
        such a monograph that merely mentions both drugs is about the other drug's pair, not this one."""
        for side in self.title_sides.get(mid or "") or []:
            if any(t in A or t in B or t in CA or t in CB for t in side): continue
            if any(self.names.key(t) for t in side): return True
            # v2: a side that is a known drug CLASS neither drug belongs to ("SNRIs + SSRIs" for fluoxetine + amitriptyline) is
            # likewise about another pair. Generic sides ("Miscellaneous", "Food") are not classes and stay allowed.
            if any(t in self.names.class_tokens or t in self.names.class_members for t in side): return True
        return False

    def _title_level(self, mid: str, A: set[str], B: set[str], CA: set[str], CB: set[str]) -> str | None:
        sides = self.title_sides.get(mid) or []
        if len(sides) != 2: return None
        best = None
        for s1, s2 in (sides, sides[::-1]):
            m1 = self._side_match(s1, A, CA); m2 = self._side_match(s2, B, CB)
            if m1 and m2:
                lvl = "pair" if (m1 == "drug" and m2 == "drug") else "drug-class" if "drug" in (m1, m2) else "class"
                if best != "pair" and not (best == "drug-class" and lvl == "class"): best = lvl
        return best

    def _ctx(self, name: str):
        corrected, changed = self.names.correct(name)
        key = self.names.key(corrected)
        aliases = self.names.aliases(key) if key else self.names.aliases(corrected)
        return corrected, changed, key, aliases, (self.names.classes(key) if key else set())

    # ---- main ---------------------------------------------------------------------
    def retrieve(self, a_in: str, b_in: str, *, k_dense: int = 40, related_n: int = 2) -> Result:
        a, ca, ka, A, CA = self._ctx(a_in)
        b, cb, kb, B, CB = self._ctx(b_in)
        res = Result(a=a, b=b, a_in=a_in, b_in=b_in)
        if ca: res.corrected[a_in] = a
        if cb: res.corrected[b_in] = b
        c = self.c
        dist: dict[int, float] = {}
        for lst in c.dense([_tmpl(a, b), _tmpl(b, a)], k=k_dense):
            for i, d in lst: dist[i] = min(d, dist.get(i, 9.0))
        fts = c.fts_both(A, B)
        fts_rank = {i: r for r, i in enumerate(fts)}
        cand = set(dist) | set(fts)
        # class / drug monograph routes through the title index
        mono_ids: set[str] = set()
        for ta in A | CA:
            for tb in B | CB:
                mono_ids |= (self.by_side.get(ta, set()) & self.by_side.get(tb, set()))
        for mid in mono_ids: cand.update(c.mono[mid])
        res.diag.update(candidates=len(cand), dense=len(dist), fts=len(fts), title_monographs=len(mono_ids),
                        aliases_a=sorted(A)[:6], aliases_b=sorted(B)[:6])

        graded: list[tuple[tuple, Passage]] = []
        related: list[Passage] = []
        for i in cand:
            m = c.meta[i]; src = m.get("source"); text = c.text[i]
            kind = SOURCE_KIND.get(src or "")
            if kind is None:
                continue                       # single-drug DrugBank narrative can never name a pair
            lvl = why = None
            mid = m.get("monograph_id")
            if kind == "Stockley9thEd":
                tl = self._title_level(mid, A, B, CA, CB) if mid else None
                if tl == "pair": lvl, why = "pair", "title-both: monograph title names both drugs"
                elif tl == "drug-class": lvl, why = "class", "title-drug-class: monograph title names one drug and the other's class"
                elif tl == "class": lvl, why = "class", "title-class: monograph title names the drugs' classes"
                else:
                    low = text.lower()
                    if (phrase_in(low, A) and phrase_in(low, B) and not looks_like_references(text)
                            and self._title_touches(mid, A | CA, B | CB)
                            and not self._title_has_other_drug(mid, A, B, CA, CB)):
                        lvl, why = "pair", "text-both: passage names both drugs; monograph title names one of them"
            else:   # openFDA label: label must belong to one of the two drugs, and name the other
                stems = [norm(re.sub(r"[_\-]", " ", f.rsplit(".", 1)[0])) for f in _label_files(m).split(",") if f]
                low = text.lower()
                if any(st in A and phrase_in(low, B) or st in B and phrase_in(low, A) for st in stems):
                    if not looks_like_references(text): lvl, why = "pair", "label: label of one drug names the other"
            d = dist.get(i)
            if lvl is None:
                if d is not None and d <= RELATED_MAX_DIST and kind in ("Stockley9thEd", "openFDA"):
                    related.append(self._passage(i, "related", kind, d, "dense-similar; no name evidence"))
                continue
            if looks_like_references(text) and (lvl == "pair" and "title" not in why or text.count("(") > 12):
                continue
            # Pair-level before class-level, except that a monograph naming one drug and the other's class ("Coumarins ... + Aspirin or other Salicylates")
            # outranks a passage that merely mentions both drugs inside a monograph about something else.
            # v2: a monograph whose title covers both drugs' classes is the book's own statement about this pair's classes, so it ranks
            # above a chunk that merely mentions both drugs inside a monograph about something else (v1 ranked it last).
            order = {"title-both": 0, "label": 1, "title-drug-class": 2, "title-class": 3, "text-both": 4}[why.split(":")[0]]
            rank = (order,
                    d if d is not None else 5.0,
                    fts_rank.get(i, 9999))
            graded.append((rank, self._passage(i, lvl, kind, d, why)))
        graded.sort(key=lambda t: t[0])
        res.passages = [p for _, p in graded]
        related.sort(key=lambda p: p.distance)
        res.related = related[:related_n]
        return res

    def _passage(self, i: int, level: str, kind: str, d: float | None, why: str) -> Passage:
        m = self.c.meta[i]
        if kind == "Stockley9thEd":
            page = m.get("page")
            cite = f"Stockley's Drug Interactions 9th ed., {'p.' + str(page) if page is not None else 'page not recorded'}, \"{m.get('monograph_title')}\""
        else:
            cite = f"openFDA label text ({_label_files(m) or 'file not recorded'})"
        return Passage(idx=i, level=level, kind=kind, citation=cite, section=m.get("section"), text=self.c.text[i],
                       distance=d, why=why, monograph_id=m.get("monograph_id"), title=m.get("monograph_title"),
                       page=m.get("page"), file=_label_files(m) or None)

    # ---- selection for narration --------------------------------------------------
    def _names_both(self, p: Passage, A: set[str], B: set[str]) -> bool:
        low = p.text.lower()
        return phrase_in(low, A) and phrase_in(low, B)

    def select(self, res: Result, n: int = 3) -> list[Passage]:
        """The passages to narrate: the best monograph's sections, those that name BOTH drugs first and each group in reading
        order, topped up with the next best passage from another monograph or label (again naming both drugs first)."""
        if not res.passages: return []
        A, B = self.names.aliases(res.a), self.names.aliases(res.b)
        first = res.passages[0]
        out: list[Passage] = []
        def reading(p: Passage):
            return (SECTION_ORDER.index(p.section) if p.section in SECTION_ORDER else 99, self.c.meta[p.idx].get("chunk", 0))
        if first.monograph_id:
            same = [p for p in res.passages if p.monograph_id == first.monograph_id]
            same.sort(key=lambda p: (not self._names_both(p, A, B), *reading(p)))
            out.extend(same[:n])
            out.sort(key=reading)            # shown in reading order, but chosen with the both-names ones first
        else:
            out.append(first)
        rest = [p for p in res.passages if p not in out and (p.monograph_id is None or p.monograph_id != first.monograph_id)]
        rest.sort(key=lambda p: not self._names_both(p, A, B))     # stable: the retriever's own order within each group
        for p in rest:
            if len(out) >= n: break
            out.append(p)
        out = out[:n]
        # v3: label chunks rank first, so three label chunks could push out the book's monograph for the pair (QA: clopidogrel +
        # omeprazole, clarithromycin + simvastatin). If the book has a passage for this pair and none is shown, the best one takes
        # the last slot.
        if out and not any(p.kind == "Stockley9thEd" for p in out):
            book = next((p for p in res.passages if p.kind == "Stockley9thEd"), None)
            if book is not None:
                if len(out) >= n: out[-1] = book
                else: out.append(book)
        return out
