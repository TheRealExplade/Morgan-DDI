"""RxClass: FDA Established Pharmacologic Class (EPC) and Mechanism of Action
(MoA) for one RxNorm ingredient.

Same endpoint and HTTP cache as the ATC measurement (scripts/atc_ceiling.py):
``rxclass/class/byRxcui.json?rxcui=<rxcui>``, which returns every class
relation RxClass holds for the concept. Only three relations are read:

* FDASPL ``has_epc``  -> EPC (the FDA's own label indexing)
* FDASPL ``has_moa``  -> MoA
* MEDRT  ``has_moa``  -> MoA (MED-RT, the VA/NLM reference terminology)

DAILYMED rows repeat the FDASPL ones and are not read twice. Physiologic
effect (``has_pe``), disease and ATC relations are deliberately not read here.
"""

from __future__ import annotations

from dataclasses import dataclass

from ddi.data.sources import rxnorm as X

READ = {("FDASPL", "has_epc", "EPC"), ("FDASPL", "has_moa", "MOA"), ("MEDRT", "has_moa", "MOA")}


@dataclass(frozen=True)
class ClassFact:
    rela_source: str       # FDASPL | MEDRT
    class_type: str        # EPC | MOA
    class_id: str          # e.g. N0000175476
    class_name: str        # e.g. Vitamin K Antagonist

    @property
    def source(self) -> str:
        """Provenance source string: names the relation and the class id."""
        return f"RxClass:{self.rela_source}:{self.class_type}:{self.class_id}"


def classes_for(fetcher, rxcui: str | None) -> set[ClassFact]:
    if not rxcui:
        return set()
    r = fetcher.get(f"{X.BASE}/rxclass/class/byRxcui.json?rxcui={rxcui}")
    infos = (r.json().get("rxclassDrugInfoList") or {}).get("rxclassDrugInfo") or []
    out = set()
    for i in infos:
        item = i.get("rxclassMinConceptItem") or {}
        key = (i.get("relaSource"), i.get("rela"), item.get("classType"))
        if key in READ:
            out.add(ClassFact(key[0], key[2], item["classId"], item["className"]))
    return out
