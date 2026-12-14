"""Source registry: every claim in the report points at the data source it came from.

`build(report)` walks the finished report once and returns a numbered registry of the sources it actually used
(RxNorm / PubChem for identity, DDInter for documented records, FDA tables for retrieved properties, the property model for
predicted premises, Stockley's / openFDA for rules and passages, DrugBank for the supplement). It also writes, on every pair,
`cites_by` (which sources back the documented record, the mechanism, the supplement and the literature separately) and `cites`
(their union), so a sentence can cite only the sources of the facts it states. Nothing here changes a tier.
"""
from __future__ import annotations

_IDENTITY = {
    "RxNorm": ("RxNorm (US National Library of Medicine)", "drug identity and ingredient names", "https://rxnav.nlm.nih.gov"),
    "RxClass": ("RxClass (US National Library of Medicine)", "drug classes", "https://rxnav.nlm.nih.gov"),
    "PubChem": ("PubChem (NCBI)", "structure and compound identifier", "https://pubchem.ncbi.nlm.nih.gov"),
}


# Book entries have no free PDF, so they link to a catalogue / publisher page, never to the text.
STOCKLEY_URL = "https://openlibrary.org/isbn/9780853699149"                  # Stockley's Drug Interactions, 9th ed., ISBN 9780853699149
KDT_URL = "https://www.jaypeedigital.com/book/9789352704996"                 # KD Tripathi, Essentials of Medical Pharmacology, 8th ed.
OPENFDA_URL = "https://open.fda.gov/apis/drug/label/"
DRUGBANK_URL = "https://go.drugbank.com"
FDA_CYP_URL = "https://www.fda.gov/drugs/drug-interactions-labeling/drug-development-and-drug-interactions-table-substrates-inhibitors-and-inducers"


class _Reg:
    def __init__(self):
        self.items: dict[str, dict] = {}

    def cite(self, key: str, **meta) -> int:
        if key not in self.items:
            self.items[key] = dict(n=len(self.items) + 1, key=key, **meta)
        return self.items[key]["n"]


def _uniq(xs):
    seen, out = set(), []
    for x in xs:
        if x not in seen: seen.add(x); out.append(x)
    return out


def build(report: dict) -> dict:
    reg = _Reg()
    cov = report.get("coverage") or {}
    inter = {s["source"]: s for s in cov.get("interaction_sources", [])}
    props = {s["source"]: s for s in cov.get("property_sources", [])}

    def table(s: dict, what: str) -> dict:
        return dict(label=f"{s['source']} {s.get('version', '')}".strip(), detail=what, url=s.get("url"), license=s.get("license"), as_of=s.get("as_of"))

    ident = []
    for row in report.get("inputs", []):
        if row.get("status") != "verified": continue
        for fam in row.get("sources", []):
            if fam in _IDENTITY:
                lab, what, url = _IDENTITY[fam]
                ident.append(reg.cite("id:" + fam, label=lab, detail=what, url=url, license=None, as_of=None))
    inter_ids = [reg.cite("inter:" + k, **table(v, "documented interactions")) for k, v in inter.items()] or \
                [reg.cite("inter:DDInter2", label="DDInter 2.0", detail="documented interactions", url="https://ddinter2.scbdd.com", license="CC BY-NC-SA 4.0 (non-commercial)", as_of=None)]
    prop_ids = [reg.cite("prop:" + k, **table(v, "retrieved enzyme / transporter properties")) for k, v in props.items()]

    def premise_cite(src: str) -> int | None:
        if src.startswith("FDA:"):
            k = ":".join(src.split(":")[:2])
            if k in props: return reg.cite("prop:" + k, **table(props[k], "retrieved enzyme / transporter properties"))
            return reg.cite("prop:" + k, label=k, detail="retrieved properties", url=FDA_CYP_URL if k.startswith("FDA:") else None, license=None, as_of=None)
        if src.startswith("model:"):
            return reg.cite("model:" + src, label="Structure-based CYP3A4 property model (gated)", detail=src.replace("model:", "model "), url=None, license=None, as_of=None)
        if src.startswith("Stockley"):
            return reg.cite("stockley", label="Stockley's Drug Interactions, 9th ed. (2010)", detail="derived triples with page citations only", url=STOCKLEY_URL, license="All rights reserved; not redistributed", as_of=None)
        return reg.cite("src:" + src, label=src, detail="retrieved", url=None, license=None, as_of=None)

    for p in report.get("pairs", []):
        by = dict(doc=[], mech=[], sup=[], lit=[], litp=[])
        if 1 in p.get("tiers", []): by["doc"] = list(inter_ids)
        for f in p.get("findings", []):
            for pr in f.get("premises", []):
                c = premise_cite(pr.get("source", ""))
                if c: by["mech"].append(c)
            if f.get("citation"):
                by["mech"].append(reg.cite("rule:" + f["citation"], label=f["citation"], detail=f"mechanism rule {f['rule_id']}", url=STOCKLEY_URL, license="All rights reserved; derived rule only", as_of=None))
        sup = p.get("supplement") or {}
        if sup.get("documented") or sup.get("routes"):
            by["sup"].append(reg.cite("drugbank", label="DrugBank 5.1 annotation (academic export)", detail="enzyme / transporter annotations; potency not graded", url=DRUGBANK_URL, license="Local only; not redistributed", as_of=None))
        for ps in (p.get("literature") or {}).get("passages", []):
            n_ = reg.cite("lit:" + ps["citation"], label=ps["citation"], detail=("openFDA label text" if "openFDA" in ps["citation"] else "Stockley's monograph") + f" ({ps['level']}-level)", url=OPENFDA_URL if "openFDA" in ps["citation"] else STOCKLEY_URL, license=None, as_of=None)
            by["lit"].append(n_)
            if ps["level"] == "pair": by["litp"].append(n_)
        by["eff"] = []
        for e in p.get("effects", []):
            e["cite"] = reg.cite("lit:" + e["citation"], label=e["citation"], detail=("openFDA label text" if "openFDA" in e["citation"] else "Stockley's monograph") + f" ({e.get('level', 'pair')}-level)", url=OPENFDA_URL if "openFDA" in e["citation"] else STOCKLEY_URL, license=None, as_of=None)
            by["eff"].append(e["cite"]); by["lit"].append(e["cite"])
        by = {k: _uniq(v) for k, v in by.items()}
        p["cites_by"] = by
        p["cites"] = sorted(set(sum([v for k, v in by.items() if k not in ("eff", "litp")], [])))
    if any(ln.get("kdt") for d in report.get("drug_profiles", []) for ln in d.get("lines", [])):
        reg.cite("kdt", label="KD Tripathi, Essentials of Medical Pharmacology, 8th ed.", detail="drug class and mechanism, page-cited facts only",
                 url=KDT_URL, license="All rights reserved; facts and page numbers only", as_of=None)
    return dict(sources=sorted(reg.items.values(), key=lambda x: x["n"]), identity_cites=_uniq(ident), interaction_cites=inter_ids, property_cites=prop_ids)
