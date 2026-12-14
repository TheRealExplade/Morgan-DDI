"""A short "about this drug" block: class, how it acts, what it is used for. Three lines, every one from a retrieved field, none written by a model.

Source: build/v1.0/drugs.jsonl (DrugBank 5.1 academic export, processed). Only short classification labels are read from it:
  * ATC classes (WHO ATC index, as carried by DrugBank)
  * MED-RT mechanism-of-action ("moa") and established-pharmacologic-class ("epc") terms (US National Library of Medicine, via RxClass)
  * MED-RT "may treat" terms
No narrative DrugBank text is used here. When a field is missing the line says "not stated in the sources loaded": a missing field is not
evidence that the drug has no class or mechanism (CLAUDE.md invariant 2). Nothing is inferred; a drug that cannot be linked to a record
gets one line saying so.

This module reads only. It never sets a tier and never feeds the explanation model.
"""
from __future__ import annotations

import json
import re
import threading
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "build" / "v1.0" / "drugs.jsonl"
SOURCE_LABEL = "DrugBank 5.1 export (ATC classes; NLM MED-RT terms)"
NOT_STATED = "not stated in the sources loaded"
_LOCK = threading.Lock()


def _drugbank_url(dbid: str) -> str:
    return f"https://go.drugbank.com/drugs/{dbid}"


def _atc_url(code: str) -> str:
    return f"https://atcddd.fhi.no/atc_ddd_index/?code={code}"


@lru_cache(maxsize=1)
def _load() -> dict[str, dict]:
    """drug_key -> the few label fields we show. Linked to our drug keys the same way scripts/build_drugbank_supplement.py links them."""
    import sqlite3

    from .names import get_index, norm
    if not SRC.is_file(): return {}
    names = get_index()
    store = sqlite3.connect(f"file:{ROOT / 'data' / 'ddi.sqlite'}?mode=ro", uri=True)
    skel: dict[str, set[str]] = {}
    for key, sk in store.execute("select drug_key, inchikey_skeleton from drugs where inchikey_skeleton is not null"):
        skel.setdefault(sk, set()).add(key)
    out: dict[str, dict] = {}
    with SRC.open() as f:
        for line in f:
            d = json.loads(line)
            nm = d.get("names") or {}
            keys = {names.name_key.get(norm(x)) for x in [d.get("name"), d.get("common_name"), nm.get("inn"), nm.get("us_generic"), nm.get("drugbank_name")] if x}
            keys.discard(None)
            key = keys.pop() if len(keys) == 1 else None
            if key is None:
                ik = (d.get("structure") or {}).get("inchikey")
                if ik and len(skel.get(ik[:14], ())) == 1: key = next(iter(skel[ik[:14]]))
            if key is None:
                keys = {names.name_key.get(norm(x)) for x in (d.get("synonyms") or [])}
                keys.discard(None)
                if len(keys) == 1: key = keys.pop()
            if key is None or key in out: continue                     # first record wins; ambiguous links are skipped, never guessed
            med = d.get("medrt") or {}
            out[key] = dict(dbid=d["drugbank_id"], name=d.get("name"),
                            atc=[(a.get("code"), (a.get("levels") or {}).get("l4") or (a.get("levels") or {}).get("l3"), (a.get("levels") or {}).get("l5")) for a in (d.get("atc") or [])],
                            moa=list(med.get("moa") or []), epc=list(med.get("epc") or []), may_treat=list(med.get("may_treat") or []),
                            pe=list(med.get("pe") or []), may_prevent=list(med.get("may_prevent") or []),
                            targets=[(t.get("protein_name") or t.get("gene"), t.get("actions") or []) for t in (d.get("targets") or []) if t.get("known_action") == "yes" and (t.get("organism") or "Humans") == "Humans"],
                            substrate_of=[e.get("gene") for e in (d.get("enzymes") or []) if "substrate" in (e.get("actions") or []) and e.get("gene")],
                            brands_us=list(nm.get("brands_us") or []), brands_intl=list(nm.get("brands_intl") or []),
                            groups=list(d.get("groups") or []),
                            as_of=(d.get("provenance") or {}).get("drugbank_exported_on"))
    return out


KDT_FIELDS = {"class": "Class (KD Tripathi)", "mechanism": "Mechanism (KD Tripathi)", "metabolism": "Metabolism (KD Tripathi)",
              "interaction_note": "Interaction note (KD Tripathi)"}   # adverse_effect rows stay in the CSV; the card does not show them


@lru_cache(maxsize=1)
def _kdt() -> dict[str, list[dict]]:
    """drug_key -> KD Tripathi fact lines, from the hand-extracted data/curated/kdt_drug_facts.csv (facts and printed page numbers only)."""
    import csv

    from .names import get_index, norm
    from .sources import KDT_URL
    f = ROOT / "data" / "curated" / "kdt_drug_facts.csv"
    if not f.is_file(): return {}
    names, out = get_index(), {}
    for r in csv.DictReader(f.open()):
        key = names.name_key.get(norm(r["drug"]))
        if key and r["field"] in KDT_FIELDS:
            out.setdefault(key, []).append(dict(label=KDT_FIELDS[r["field"]], text=f"{r['fact']} (p. {r['kdt_page']})", kdt=True,
                                                source="KD Tripathi, Essentials of Medical Pharmacology, 8th ed.", url=KDT_URL))
    return out


@lru_cache(maxsize=1)
def _rxclass_fetcher():
    from ddi.data.cache import DiskCache, Fetcher
    return Fetcher(DiskCache(ROOT / ".cache" / "http"), None)          # cache only: a miss is "not stated", never a live call


@lru_cache(maxsize=1)
def _store_rows() -> tuple[dict, dict, dict]:
    """(drug_key -> (rxcui, name), drug_key -> [brands, best-known first], drug_key -> FDA CYP substrate genes)."""
    import csv
    import sqlite3
    con = sqlite3.connect(f"file:{ROOT / 'data' / 'ddi.sqlite'}?mode=ro", uri=True)
    ids = {k: (r, n) for k, r, n in con.execute("select drug_key, rxcui, canonical_name from drugs")}
    sub: dict[str, list[str]] = {}
    for k, v in con.execute("select drug_key, value from property_claims where field = 'cyp_substrate' and prov_kind = 'retrieved'"):
        sub.setdefault(k, [])
        if v not in sub[k]: sub[k].append(v)
    con.close()
    brands: dict[str, list] = {}
    f = ROOT / "data" / "curated" / "india_brands.csv"
    if f.is_file():
        for r in csv.DictReader(f.open(encoding="utf-8")): brands.setdefault(r["drug_key"], []).append((int(r.get("products") or 0), r["brand"]))
    return ids, {k: [b.title() for _, b in sorted(v, reverse=True)[:4]] for k, v in brands.items()}, sub


@lru_cache(maxsize=4096)
def _rxclass_rec(drug_key: str) -> dict | None:
    """The same label fields as the DrugBank record, from the RxClass answer already in the disk cache (NLM; MED-RT and ATC terms)."""
    ids, _, _ = _store_rows()
    rxcui = (ids.get(drug_key) or (None, None))[0]
    if not rxcui: return None
    try:
        r = _rxclass_fetcher().get(f"https://rxnav.nlm.nih.gov/REST/rxclass/class/byRxcui.json?rxcui={rxcui}")
        infos = (r.json().get("rxclassDrugInfoList") or {}).get("rxclassDrugInfo") or []
    except Exception:                                                  # noqa: BLE001  (NetworkDisabled on a cache miss, bad JSON)
        return None
    by: dict[tuple, list] = {}
    for i in infos:
        it = i.get("rxclassMinConceptItem") or {}
        k = (i.get("relaSource"), i.get("rela") or "", it.get("classType"))
        if it.get("className") and it["className"] not in by.setdefault(k, []): by[k].append(it["className"])
        if k == ("ATC", "", "ATC1-4"): by.setdefault("atc_code", []).append(it.get("classId"))
    atc = [(c, n, None) for c, n in zip(by.get("atc_code", []), by.get(("ATC", "", "ATC1-4"), []))]
    return dict(dbid=None, name=ids[drug_key][1], atc=atc, epc=by.get(("FDASPL", "has_epc", "EPC"), []), moa=by.get(("MEDRT", "has_moa", "MOA"), []),
                pe=by.get(("MEDRT", "has_pe", "PE"), []), may_treat=by.get(("MEDRT", "may_treat", "DISEASE"), []),
                may_prevent=by.get(("MEDRT", "may_prevent", "DISEASE"), []), targets=[], substrate_of=[], brands_us=[], brands_intl=[], groups=[], as_of=None,
                url=f"https://rxnav.nlm.nih.gov/REST/rxclass/class/byRxcui.json?rxcui={rxcui}", src="NLM RxClass (MED-RT, FDA label and ATC terms)")


def _clean_atc(label: str | None) -> str | None:
    return re.sub(r"\s+", " ", label).strip() if label else None


def profile(drug_key: str, name: str) -> dict:
    """{drug, linked, lines: [{label, text, source, url}]}. Always three lines for a linked drug; one line for an unlinked drug."""
    with _LOCK:
        rec = _load().get(drug_key) or _rxclass_rec(drug_key)
    if not rec:
        return dict(drug=name, key=drug_key, linked=False,
                    lines=[dict(label="About", text=f"No class or mechanism record found for {name} in the sources loaded.", source=SOURCE_LABEL, url=None)] + _kdt().get(drug_key, []), more=[])
    url = rec.get("url") or _drugbank_url(rec["dbid"])
    ids, brand_map, cyp_sub = _store_rows()
    via = rec.get("src") or "NLM MED-RT terms, as carried by DrugBank 5.1"
    kdt = _kdt().get(drug_key, [])
    own = [(c, _clean_atc(l)) for c, l, l5 in rec["atc"] if l and l5 and l5.split(" - ", 1)[-1].strip().lower() == (rec["name"] or "").lower() and "combination" not in l.lower()]
    atc = own or [(c, _clean_atc(l)) for c, l, l5 in rec["atc"] if l and "combination" not in l.lower()] or [(c, _clean_atc(l)) for c, l, l5 in rec["atc"] if l]
    cls = [(f"{l.split(' - ', 1)[1]} (ATC {l.split(' - ', 1)[0]})" if ' - ' in l else f"{l} (ATC {c})") for c, l in atc[:2]]
    cls += rec["epc"][:2]
    first_atc = atc[0][0] if atc else None
    SRC_MEDRT = via
    lines = [
        dict(label="Class", text="; ".join(cls) if cls else NOT_STATED, source=via if rec["dbid"] is None else "WHO ATC index and NLM MED-RT, as carried by DrugBank 5.1",
             url=_atc_url(first_atc) if first_atc else url),
        dict(label="How it acts", text="; ".join(rec["moa"][:3]) if rec["moa"] else NOT_STATED, source=SRC_MEDRT, url=url),
        dict(label="Effect on the body", text="; ".join(rec["pe"][:3]) if rec["pe"] else NOT_STATED, source=SRC_MEDRT, url=url),
        dict(label="May be used for", text="; ".join(rec["may_treat"][:4]) if rec["may_treat"] else NOT_STATED, source=SRC_MEDRT, url=url),
    ]
    if rec["may_prevent"]:
        lines.append(dict(label="May prevent", text="; ".join(rec["may_prevent"][:3]), source=SRC_MEDRT, url=url))
    brands = []
    if brand_map.get(drug_key): brands.append(", ".join(brand_map[drug_key]) + " (India)")
    if rec["brands_us"]: brands.append(", ".join(rec["brands_us"][:4]) + " (US)")
    if rec["brands_intl"]: brands.append(", ".join(rec["brands_intl"][:4]) + " (international)")
    lines.append(dict(label="Brand names", text="; ".join(brands) if brands else NOT_STATED,
                      source="; ".join(x for x in ("Tata 1mg product list (Kaggle, CC BY-NC-SA 4.0), single-ingredient products" if brand_map.get(drug_key) else "Indian brands are not loaded for this drug",
                                                 "DrugBank 5.1 product names" if rec["dbid"] else "") if x),
                      url="https://www.kaggle.com/datasets/apkaayush/india-medicines-and-drug-info-dataset"))
    # Molecular detail sits behind a toggle on the card: a pharmacist can ask for it, the first read stays at class and use.
    more = []
    tg = [f"{n} ({', '.join(a)})" if a else n for n, a in rec["targets"][:3]]
    more.append(dict(label="Acts on", text="; ".join(tg) if tg else NOT_STATED, source="DrugBank 5.1 target annotations marked as known pharmacological action" if rec["dbid"] else "Needs the DrugBank export, which is not loaded; RxClass carries no target list",
                     url=url if rec["dbid"] else None))
    sub = list(dict.fromkeys(rec["substrate_of"] or cyp_sub.get(drug_key, [])))[:6]
    more.append(dict(label="Processed by", text=", ".join(sub) if sub else NOT_STATED,
                     source=("DrugBank 5.1 enzyme annotations (substrate)" if rec["substrate_of"] else "FDA CYP substrate tables (retrieved)") + ". A listing, not a measured share of clearance.",
                     url=url if rec["substrate_of"] else "https://www.fda.gov/drugs/drug-interactions-labeling/drug-development-and-drug-interactions-table-substrates-inhibitors-and-inducers"))
    return dict(drug=name, key=drug_key, linked=True, drugbank_id=rec["dbid"], as_of=rec["as_of"], lines=lines + kdt, more=more)


def profiles_for(pairs: list[dict]) -> list[dict]:
    """One profile per distinct drug in the report, in order of first appearance."""
    seen, out = set(), []
    for p in pairs:
        for name, key in zip(p["names"], p["keys"]):
            if key in seen: continue
            seen.add(key); out.append(profile(key, name))
    return out
