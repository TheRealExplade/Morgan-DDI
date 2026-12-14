"""The report summary as short titled sections. Each section has the facts it may use, a deterministic paragraph, and the pairs behind it.

The same sections are shown whether or not a language model writes the paragraphs: the model only replaces a section's `template` text
(`explain.write_section`), and any section whose model text fails the checks keeps its template. So a failed model never changes the layout.
Everything here is built from the pair records the report already holds; nothing is looked up again and no tier is assigned.
"""
from __future__ import annotations

NO_RECORD = "No interaction record found in the sources searched"
MAX_LISTED = 10


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s else s


def _and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _label(p: dict) -> str:
    return f"{p['names'][0]} + {p['names'][1]}"


def _rec_text(p: dict) -> str | None:
    t = (p.get("documented") or {}).get("mechanism_text")
    if not t or "verbatim" in t: return None
    return str(t).replace("DDInter actions: ", "").strip()


def _sev(p: dict) -> str | None:
    sv = p.get("severity") or {}
    return sv["label"] if sv.get("graded") and sv.get("label") else None


def _cites(ps: list[dict]) -> list[int]:
    return sorted({n for p in ps for n in (p.get("cites") or [])})


def _sec(id_: str, heading: str, ps: list[dict], facts: list[str], template: str) -> dict:
    return dict(id=id_, heading=heading, facts=facts, template=template, idxs=[p["idx"] for p in ps],
                labels=[_label(p) for p in ps], cites=_cites(ps), tiers=sorted({t for p in ps for t in (p.get("tiers") or [])}))


def build(pairs: list[dict], names: list[str]) -> list[dict]:
    """Sections in reading order. Every section is always present; one with nothing to report says so in a permitted phrasing."""
    out: list[dict] = []
    n = len(pairs)
    doc = [p for p in pairs if 1 in (p.get("tiers") or [])]
    mech = [p for p in pairs if p.get("findings")]
    notier = [p for p in pairs if not (p.get("tiers") or [])]
    n_none = sum(1 for p in notier)
    # 1. overview ---------------------------------------------------------------------------------------------------------------
    facts = [f"Drugs analysed: {len(names)} drugs ({', '.join(names)}); {n} pair{'s' if n != 1 else ''}.",
             f"Pairs with a documented DDInter record (Tier 1): {len(doc)}.",
             f"Pairs with a derived mechanism (Tier 2 or 3): {len(mech)}.",
             f"Pairs with no tiered evidence: {n_none}."]
    tpl = (f"The report covers {len(names)} drugs ({', '.join(names)}), giving {n} pair{'s' if n != 1 else ''}. "
           f"{len(doc)} {'pair has' if len(doc) == 1 else 'pairs have'} a documented DDInter record (Tier 1) and {len(mech)} {'has' if len(mech) == 1 else 'have'} a mechanism "
           f"derived from properties (Tier 2 or 3); a pair can have both. {n_none} {'pair has' if n_none == 1 else 'pairs have'} no tiered evidence.")
    out.append(_sec("overview", "What was analysed", [], facts, tpl))
    # 2. documented ------------------------------------------------------------------------------------------------------------
    if doc:
        shown = doc[:MAX_LISTED]
        facts, sents = [], []
        for p in shown:
            rec, sev = _rec_text(p), _sev(p)
            f = f"{_label(p)}: documented in DDInter (Tier 1)" + (f", recorded as {rec}" if rec else "") + (f"; DDInter's own label for the record: {sev}" if sev else "") + "."
            facts.append(f)
            a, b = p["names"]
            sents.append(f"{_cap(a)} and {b} are documented in DDInter (Tier 1)" + (f" as {rec}" if rec else "") + (f", and DDInter labels the record {sev}" if sev else "") + ".")
        if len(doc) > MAX_LISTED: sents.append(f"{len(doc) - MAX_LISTED} more documented pairs are listed in the detailed report.")
        out.append(_sec("documented", "Documented in DDInter", shown, facts, " ".join(sents)))
    else:
        out.append(_sec("documented", "Documented in DDInter", [], ["No pair has a documented DDInter record (Tier 1)."], NO_RECORD + " (DDInter2) for any pair in this report."))
    # 3. derived mechanisms ---------------------------------------------------------------------------------------------------
    if mech:
        shown = mech[:MAX_LISTED]
        facts, sents = [], []
        for p in shown:
            for f in (p.get("findings") or [])[:2]:
                kinds = {pr.get("kind") for pr in f.get("premises") or []}
                pred = "predicted" in kinds
                via = f" via {f['gene']}" if f.get("gene") else ""
                mech_t = str(f.get("mechanism", "")).replace("_", " ")
                how = "one premise is model-predicted and unconfirmed" if pred else "every premise came from a source"
                d = f.get("direction")
                facts.append(f"{_label(p)}: Tier {f.get('tier')} mechanism: {f['perpetrator']} acts on {f['victim']} by {mech_t}{via} ({how})" + (f"; expected direction under the cited rule: {d}" if d else "") + ".")
                sents.append(f"{_cap(f['perpetrator'])} acts on {f['victim']} by {mech_t}{via} (Tier {f.get('tier')}; {how})" + (f". Under the cited rule, {d}" if d else "") + ".")
        out.append(_sec("mechanisms", "Derived mechanisms", shown, facts, " ".join(sents)))
    else:
        out.append(_sec("mechanisms", "Derived mechanisms", [], ["No pair has a derived mechanism (Tier 2 or 3)."], "No mechanistic route identified from the available properties."))
    # 4. no tiered record -------------------------------------------------------------------------------------------------------
    if notier:
        shown = notier[:MAX_LISTED]
        bare = [p for p in shown if not ((p.get("supplement") or {}).get("documented") or (p.get("supplement") or {}).get("routes") or (p.get("literature") or {}).get("passages"))]
        extra = [p for p in shown if p not in bare]
        absn = ((shown[0].get("absence") or [NO_RECORD + " (DDInter2)."])[0]).rstrip(".")
        facts = [f"{_label(p)}: {((p.get('absence') or [NO_RECORD + '.'])[0]).rstrip('.')}." + (" DrugBank annotation present (untiered)." if ((p.get("supplement") or {}).get("documented") or (p.get("supplement") or {}).get("routes")) else "")
                 + (" Literature passages matched (untiered)." if (p.get("literature") or {}).get("passages") else "") for p in shown]
        sents = []
        if bare: sents.append(f"{absn} for {_and([_label(p) for p in bare])}.")
        if extra: sents.append(f"{absn} for {_and([_label(p) for p in extra])}, although DrugBank annotations or literature passages exist for {'it' if len(extra) == 1 else 'them'}; neither carries a tier.")
        if len(notier) > MAX_LISTED: sents.append(f"{len(notier) - MAX_LISTED} more pairs without a tiered record are listed in the detailed report.")
        out.append(_sec("notier", "No tiered record", shown, facts, " ".join(sents)))
    else:
        out.append(_sec("notier", "No tiered record", [], ["Every pair has at least one tiered record."], "Every pair in this report has at least one tiered record, so none is listed here."))
    return out
