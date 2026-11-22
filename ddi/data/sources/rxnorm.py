"""RxNav REST client. Thin: builds URLs, parses responses, nothing else.

Response shapes verified against the live API on 2026-11-19. Notes that differ
from what the task brief assumed:

* ``approximateTerm`` scores are unnormalised relevance scores (e.g. 11.9 for an
  exact spelling, 7.9 for one dropped letter), not 0-100, and each rxcui appears
  once per source vocabulary. Callers must group by rxcui and must not threshold
  the raw score.
* ``related?tty=IN+PIN`` returns precise ingredients (salts) next to the base
  ingredient. Counting IN+PIN would make every salted drug look like a
  combination; only ``IN`` counts ingredients.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote

from ddi.data.cache import Fetcher, Response

BASE = "https://rxnav.nlm.nih.gov/REST"


@dataclass(frozen=True)
class Concept:
    rxcui: str
    name: str
    tty: str


@dataclass(frozen=True)
class ApproxCandidate:
    rxcui: str
    rank: int
    raw_score: float
    names: tuple[str, ...]      # every name RxNav attached to this rxcui


def _q(s: str) -> str:
    return quote(s, safe="")


def exact(f: Fetcher, name: str) -> tuple[list[str], Response]:
    """Exact-or-normalised match (``search=2``) against current RxNorm concepts."""
    r = f.get(f"{BASE}/rxcui.json?name={_q(name)}&search=2")
    ids = (r.json().get("idGroup") or {}).get("rxnormId") or []
    return list(ids), r


def approximate(f: Fetcher, term: str, max_entries: int) -> tuple[list[ApproxCandidate], Response]:
    """Approximate match, grouped by rxcui, in RxNav rank order."""
    r = f.get(f"{BASE}/approximateTerm.json?term={_q(term)}&maxEntries={max_entries}")
    rows = (r.json().get("approximateGroup") or {}).get("candidate") or []
    grouped: dict[str, ApproxCandidate] = {}
    for row in rows:
        cui = row["rxcui"]
        name = row.get("name")
        prev = grouped.get(cui)
        names = (prev.names if prev else ()) + ((name,) if name else ())
        grouped[cui] = ApproxCandidate(
            rxcui=cui,
            rank=min(int(row["rank"]), prev.rank) if prev else int(row["rank"]),
            raw_score=max(float(row["score"]), prev.raw_score) if prev else float(row["score"]),
            names=names,
        )
    return sorted(grouped.values(), key=lambda c: c.rank), r


def properties(f: Fetcher, rxcui: str) -> tuple[Concept | None, Response]:
    """Current properties; ``None`` for an obsolete or unknown rxcui."""
    r = f.get(f"{BASE}/rxcui/{_q(rxcui)}/properties.json")
    p = r.json().get("properties") if r.status == 200 else None
    if not p:
        return None, r
    return Concept(p["rxcui"], p["name"], p["tty"]), r


def related(f: Fetcher, rxcui: str, ttys: tuple[str, ...]) -> tuple[dict[str, list[Concept]], Response]:
    r = f.get(f"{BASE}/rxcui/{_q(rxcui)}/related.json?tty={'+'.join(ttys)}")
    out: dict[str, list[Concept]] = {t: [] for t in ttys}
    groups = (r.json().get("relatedGroup") or {}).get("conceptGroup") or []
    for g in groups:
        for c in g.get("conceptProperties") or []:
            out.setdefault(c["tty"], []).append(Concept(c["rxcui"], c["name"], c["tty"]))
    return out, r


@dataclass(frozen=True)
class History:
    status: str                       # "Active" | "Obsolete" | "Remapped" | ...
    name: str | None
    ingredients: tuple[tuple[str, str], ...]   # (rxcui, name)
    remapped_to: tuple[str, ...]


def history(f: Fetcher, rxcui: str) -> tuple[History | None, Response]:
    """Status history. For an obsolete concept (e.g. a discontinued brand) this
    still lists the ingredients it was made of."""
    r = f.get(f"{BASE}/rxcui/{_q(rxcui)}/historystatus.json")
    h = r.json().get("rxcuiStatusHistory") if r.status == 200 else None
    if not h:
        return None, r
    meta = h.get("metaData") or {}
    derived = h.get("derivedConcepts") or {}
    ings = tuple((i["ingredientRxcui"], i["ingredientName"])
                 for i in derived.get("ingredientConcept") or [])
    remap = tuple(c["remappedRxCui"] for c in derived.get("remappedConcept") or []
                  if c.get("remappedRxCui"))
    return History(meta.get("status", ""), (h.get("attributes") or {}).get("name"),
                   ings, remap), r


# (relaSource, rela) pairs that describe chemical STRUCTURE, as opposed to
# mechanism or use. RxNorm term types do not distinguish biologics from small
# molecules; these classes are the positive signal for a biologic.
STRUCTURE_RELAS = frozenset({
    ("FDASPL", "has_chemical_structure"),    # MeSH, e.g. "Antibodies, Monoclonal"
    ("SNOMEDCT", "isa_structure"),           # e.g. "Monoclonal antibody-containing product"
})


def structure_classes(f: Fetcher, rxcui: str) -> tuple[list[str], Response]:
    """Structural class names for an ingredient from RxClass.

    FDA SPL alone misses most antibodies (infliximab, rituximab have no
    has_chemical_structure class); SNOMED CT isa_structure covers them.
    """
    r = f.get(f"{BASE}/rxclass/class/byRxcui.json?rxcui={_q(rxcui)}")
    infos = (r.json().get("rxclassDrugInfoList") or {}).get("rxclassDrugInfo") or []
    names = sorted({i["rxclassMinConceptItem"]["className"] for i in infos
                    if (i.get("relaSource"), i.get("rela")) in STRUCTURE_RELAS})
    return names, r
