"""The skim layer: a deterministic digest of a report, written in plain facts.

`build_digest(report)` turns the structured findings into short fact sentences, grouped and ordered by how much a
reader needs them. It is always available (no model involved) and is the ONLY source the AI summary may draw on:
ddiplus.summarise rewrites each group and every rewritten sentence is checked against the group's text.

Groups, in reading order:
    scope        who was analysed, what could not be
    mechanism    derived mechanisms (Tier 2 / Tier 3), with which premise is retrieved and which is model-predicted
    documented   pairs documented in DDInter (Tier 1) that have no derived mechanism
    other        pairs with no tier but other evidence (DrugBank route, literature)
    absent       pairs with no evidence, in the permitted phrasing
    gaps         drugs with no property data ("coverage: none" means no record found, not absence)
    literature   pairs with pair-specific literature passages
Nothing here assigns a tier, a severity or a score.
"""
from __future__ import annotations

import re
from collections import Counter

from ddi import phrases

_FIELD = {"cyp_inhibitor": "an inhibitor of", "cyp_substrate": "a substrate of", "cyp_inducer": "an inducer of",
          "transporter_inhibitor": "an inhibitor of", "transporter_substrate": "a substrate of"}
_PREM = re.compile(r"^([^:]+):\s+(\w+)\s+=\s+([^\s;(]+)")
MECH = {"cyp_inhibition": "CYP inhibition", "cyp_induction": "CYP induction", "transporter_inhibition": "transporter inhibition",
        "transporter_induction": "transporter induction", "pd_additive": "additive pharmacodynamic effect", "pd_antagonism": "pharmacodynamic antagonism"}


def _join(items: list[str], limit: int = 6) -> str:
    shown = items[:limit]
    more = len(items) - len(shown)
    s = "; ".join(shown) if any("," in x for x in shown) else ", ".join(shown)
    return s + (f" and {more} more" if more > 0 else "")


def _and(items: list[str], limit: int = 6) -> str:
    """'a, b and c' (with 'and N more' past the limit): the reading form of a list, where _join is the compact fact form."""
    shown = items[:limit]
    more = len(items) - len(shown)
    if more > 0: return ", ".join(shown) + f" and {more} more"
    return shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + " and " + shown[-1]


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _lab(a: str) -> str:
    return f"the “{a}” category" if a == "others" else a


def _pair(p: dict) -> str:
    return f"{p['names'][0]} + {p['names'][1]}"


def _premise(pr: dict) -> str:
    m = _PREM.match(pr["statement"])
    if not m: return pr["statement"].split(";")[0]
    drug, field, value = m.groups()
    what = f"{drug} is {_FIELD.get(field, 'annotated for')} {value}"
    if pr["kind"] == "predicted":
        return what + f" (model-predicted" + (f", p = {pr['probability']}" if pr.get("probability") is not None else "") + ")"
    return what + f" (retrieved from {pr['source'].split(':')[0]})"


def _finding_text(f: dict) -> str:
    gene = ""
    for pr in f["premises"]:
        m = _PREM.match(pr["statement"])
        if m: gene = m.group(3); break
    head = f"{f['perpetrator']} → {f['victim']}: {MECH.get(f['mechanism'], f['mechanism'].replace('_', ' '))}"
    if gene: head += f" through {gene}"
    tier = f", Tier {f['tier']}" if f.get("tier") else ""
    return f"{head} (rule {f['rule_id']}{tier}): " + "; ".join(_premise(pr) for pr in f["premises"]) + "."


def build_digest(report: dict) -> dict:
    pairs = report.get("pairs", [])
    inputs = report.get("inputs", [])
    ok = [i["canonical"] for i in inputs if i["status"] == "verified"]
    bad = [i for i in inputs if i["status"] not in ("verified", "merged")]
    groups: list[dict] = []

    def refs(plist: list[dict]) -> list[dict]:
        return [dict(idx=p["idx"], label=_pair(p)) for p in plist if p.get("idx") is not None]

    def cs(plist: list[dict], *fields: str) -> list[int]:
        out: list[int] = []
        for p in plist:
            for f in fields:
                for n in (p.get("cites_by") or {}).get(f, []):
                    if n not in out: out.append(n)
        return sorted(out)

    def add(gid: str, title: str, facts: list[str], brief: str | None = None, rel: list[dict] | None = None, cites: list[int] | None = None, **extra):
        facts = [f for f in facts if f]
        if facts: groups.append(dict(id=gid, title=title, facts=facts, text=" ".join(facts), brief=brief or facts[0], refs=refs(rel or []),
                                     cites=sorted(set(cites or [])), **extra))

    scope = [f"{len(ok)} drugs were analysed ({_join(ok, 8)}), giving {len(pairs)} pair{'s' if len(pairs) != 1 else ''}."]
    for i in bad:
        sug = f" (did you mean {i['suggestions'][0]['name']}?)" if i.get("suggestions") else ""
        scope.append(f"“{i['typed']}” was not analysed: its name is {i['status']}{sug}.")
    n_doc = sum(1 for p in pairs if 1 in p["tiers"])
    n_mech = sum(1 for p in pairs if any(t in p["tiers"] for t in (2, 3)))
    if pairs:
        docd = f"all {n_doc}" if n_doc == len(pairs) and n_doc > 1 else str(n_doc)
        if n_doc and n_mech: tally = f"Of these, {docd} {'is' if n_doc == 1 else 'are'} documented in DDInter and {n_mech} {'has' if n_mech == 1 else 'have'} a derived mechanism."
        elif n_doc: tally = f"Of these, {docd} {'is' if n_doc == 1 else 'are'} documented in DDInter, and none has a derived mechanism."
        elif n_mech: tally = f"None is documented in DDInter, and {n_mech} {'has' if n_mech == 1 else 'have'} a derived mechanism."
        else: tally = "None is documented in DDInter and none has a derived mechanism."
    brief = f"{len(ok)} drugs analysed ({_join(ok, 8)}), {len(pairs)} pair{'s' if len(pairs) != 1 else ''}."
    for i in bad:
        brief += f" “{i['typed']}” not analysed ({i['status']}" + (f"; did you mean {i['suggestions'][0]['name']}?" if i.get("suggestions") else "") + ")."
    add("scope", "Scope", scope, brief, cites=report.get("identity_cites"), prose=" ".join(scope))
    if pairs: add("tally", "Overview", [tally], tally, [p for p in pairs if 1 in p["tiers"] or any(t in p["tiers"] for t in (2, 3))], report.get("interaction_cites"), prose=tally)

    mech = []
    for p in sorted(pairs, key=lambda x: (0 if 3 in x["tiers"] else 1, _pair(x))):
        for f in p["findings"]:
            if f.get("tier") in (2, 3) or (f.get("tier") is None and any(t in p["tiers"] for t in (2, 3))):
                mech.append(_finding_text(f))
    mech_brief = mech_prose = None
    if mech:
        n3 = sum(1 for p in pairs if 3 in p["tiers"])
        mech.insert(0, f"{len(mech)} derived mechanism{'s' if len(mech) != 1 else ''} found" + (f", {n3} with a model-predicted premise." if n3 else "."))
        items, pitems = [], []
        for p in sorted(pairs, key=lambda x: (0 if 3 in x["tiers"] else 1, _pair(x))):
            for f in p["findings"]:
                if f.get("tier") in (2, 3) or (f.get("tier") is None and any(t in p["tiers"] for t in (2, 3))):
                    gene = next((m.group(3) for pr in f["premises"] for m in [_PREM.match(pr["statement"])] if m), "")
                    pred = [m.group(1) for pr in f["premises"] if pr["kind"] == "predicted" for m in [_PREM.match(pr["statement"])] if m]
                    prob = next((pr.get("probability") for pr in f["premises"] if pr["kind"] == "predicted"), None)
                    extra = f", {pred[0]} model-predicted" + (f" p = {prob}" if prob is not None else "") if pred else ""
                    tier = f.get("tier") or max(t for t in p["tiers"] if t in (2, 3))
                    items.append(f"{f['perpetrator']} → {f['victim']} via {gene} (Tier {tier}{extra})")
                    pitems.append(f"{f['perpetrator']} → {f['victim']} via {gene} (Tier {tier}" + (f", with {pred[0]} model-predicted" + (f", p = {prob}" if prob is not None else "") if pred else "") + ")")
        mech_brief = f"{len(items)} derived mechanism{'s' if len(items) != 1 else ''}: " + "; ".join(items[:4]) + (f"; and {len(items) - 4} more" if len(items) > 4 else "") + "."
        mech_prose = (f"{len(pitems)} mechanism{'s were' if len(pitems) != 1 else ' was'} derived: " + "; ".join(pitems[:4]) + (f"; and {len(pitems) - 4} more" if len(pitems) > 4 else "") + ".")
    add("mechanism", "Derived mechanisms", mech, mech_brief, [p for p in pairs if any(t in p["tiers"] for t in (2, 3))],
        cs([p for p in pairs if any(t in p["tiers"] for t in (2, 3))], "mech"), prose=mech_prose)

    # ---- mechanism clusters: one explanation per (perpetrator, mechanism, enzyme), then what the cited rule concludes from it ----
    _PL = {"an inhibitor of": "inhibitors of", "a substrate of": "substrates of", "an inducer of": "inducers of"}
    clusters: dict[tuple, dict] = {}
    for p in sorted(pairs, key=lambda x: (0 if 3 in x["tiers"] else 1, _pair(x))):
        for f in p["findings"]:
            if not (f.get("tier") in (2, 3) or (f.get("tier") is None and any(t in p["tiers"] for t in (2, 3)))): continue
            prem = {}
            for pr in f["premises"]:
                m = _PREM.match(pr["statement"])
                if m: prem[m.group(1)] = (m.group(2), m.group(3), pr)
            gene = next((v[1] for v in prem.values()), "") or f.get("gene") or ""
            tier = f.get("tier") or max(t for t in p["tiers"] if t in (2, 3))
            c = clusters.setdefault((f["perpetrator"], f["mechanism"], gene), dict(perp=f["perpetrator"], mech=f["mechanism"], gene=gene, prem=prem.get(f["perpetrator"]), victims=[], pairs=[]))
            c["victims"].append(dict(name=f["victim"], prem=prem.get(f["victim"]), tier=tier, direction=f.get("direction"), citation=f.get("citation"), framing=f.get("framing")))
            c["pairs"].append(p)

    def _prov(pr: dict) -> str:
        return "model-predicted" + (f", p = {pr['probability']}" if pr.get("probability") is not None else "") if pr["kind"] == "predicted" else f"retrieved from {pr['source'].split(':')[0]}"

    def _role(field: str, plural: bool = False) -> str:
        r = _FIELD.get(field, f"annotated for")
        return _PL.get(r, r) if plural else r

    shown = list(clusters.values())[:3]
    first_inf = next((i for i, c in enumerate(shown) if any(v.get("direction") and v.get("framing") != "intended_effect" for v in c["victims"])), -1)
    for ci, c in enumerate(shown):
        mech_name = MECH.get(c["mech"], c["mech"].replace("_", " "))
        perp_clause, perp_terse = None, None
        if c["prem"]:
            fld, val, pr = c["prem"]
            perp_clause = f"{_cap(c['perp'])} is {_role(fld)} {val} ({_prov(pr)})"
            perp_terse = f"{c['perp']} ({fld.split('_')[-1]} of {val}, {_prov(pr)})"
        by_g: dict[tuple, list[str]] = {}
        for v in c["victims"]:
            if v["prem"]: key = (v["tier"], v["prem"][0], v["prem"][2]["kind"], _prov(v["prem"][2]))
            else: key = (v["tier"], "", "", "")
            by_g.setdefault(key, []).append(v["name"])
        tiers = sorted({k[0] for k in by_g})
        one_tier = len(tiers) == 1
        vparts, vterse = [], []
        for (tier, fld, kind, prov), names_ in by_g.items():
            tail = "" if one_tier else f"; Tier {tier}"
            if fld:
                vparts.append(f"{_and(names_)} {'is' if len(names_) == 1 else 'are'} {_role(fld, len(names_) > 1)} {c['gene']} ({prov}{tail})")
                vterse.append(f"{', '.join(names_)} ({_role(fld, len(names_) > 1)} {c['gene']}, {prov}{tail})")
            else:
                vparts.append(f"{_and(names_)}{' (' + tail[2:] + ')' if tail else ''}"); vterse.append(", ".join(names_))
        n_v = len(c["victims"])
        suffix = (f", which gives a {mech_name} mechanism" if n_v == 1 else f", which gives each pair a {mech_name} mechanism") + (f" (Tier {tiers[0]})" if one_tier else "") + "."
        text = (perp_clause + ", and " if perp_clause else f"{_cap(c['perp'])}: ") + " and ".join(vparts) + suffix
        brief_c = (f"{mech_name} via {c['gene']}: " if c["gene"] else f"{mech_name}: ") + (perp_terse or c["perp"]) + " → " + "; ".join(vterse) + (f", Tier {tiers[0]}." if one_tier else ".")
        cl_cites = cs(c["pairs"], "mech")
        add(f"mech{ci}", "Mechanism", [text], brief_c, c["pairs"], cl_cites, prose=text)
        # what the cited rule concludes. Deterministic: the rule base's own conclusion, never the model's.
        # v3 fix: framing is per pair. A cluster can hold an intended pair (ritonavir -> darunavir, boosting) and a risk pair (ritonavir ->
        # simvastatin) together; before, the first victim's framing decided the sentence for all of them.
        risk = [(v, p) for v, p in zip(c["victims"], c["pairs"]) if v.get("direction") and v.get("framing") != "intended_effect"]
        meant = [(v, p) for v, p in zip(c["victims"], c["pairs"]) if v.get("framing") == "intended_effect"]
        if risk:
            vs = [v for v, _ in risk]; ps = [p for _, p in risk]
            norm = {v["direction"].replace(v["name"], "{V}") for v in vs}
            vn = [v["name"] for v in vs]
            cite = vs[0].get("citation") or "the rule base"
            concl = next(iter(norm)).replace("{V}", _and(vn)) if len(norm) == 1 else "; ".join(v["direction"] for v in vs)
            if ci == first_inf:
                inf = (f"The rule base derived from {cite} concludes that {concl}. This is an inference from the mechanism, not an observation (effect grade G3); "
                       f"the exceptions that go with the rule are listed under each pair in the report.")
            else:                                                          # later routes: the caveat has been given once, so keep these to the conclusion
                inf = f"The rule base ({cite.split('(2010), ')[-1]}) likewise concludes that {concl} (effect grade G3)."
            add(f"infer{ci}", "Inference", [inf], inf, ps, cs(ps, "mech"), prose=inf)
        if meant:
            ps = [p for _, p in meant]
            labels = [f"{c['perp']} + {v['name']}" for v, _ in meant]
            inf = (f"{_cap(_and(labels))} {'is' if len(labels) == 1 else 'are'} catalogued as intended, so the effect is the aim of the therapy "
                   f"rather than a hazard.")
            add(f"infer{ci}i", "Inference", [inf], inf, ps, cs(ps, "mech"), prose=inf)
    if len(clusters) > 3:
        extra = len(clusters) - 3
        mm = f"{extra} further mechanism group{'s are' if extra != 1 else ' is'} listed in the detailed report."
        add("mech_more", "More mechanisms", [mm], mm, prose=mm)

    doc_only = [_pair(p) for p in pairs if 1 in p["tiers"] and not any(t in p["tiers"] for t in (2, 3, 4))]
    doc_mech = [_pair(p) for p in pairs if 1 in p["tiers"] and any(t in p["tiers"] for t in (2, 3, 4))]
    docs = []
    if doc_only: docs.append(f"Documented in DDInter (Tier 1) with no derived mechanism: {_join(doc_only)}.")
    if doc_mech: docs.append(f"Documented in DDInter (Tier 1) and also with a derived mechanism: {_join(doc_mech)}.")
    db = []
    if doc_only: db.append(f"{_join(doc_only, 5)} (no mechanism derived)")
    if doc_mech: db.append(f"{_join(doc_mech, 5)} (also with a derived mechanism)")
    doc_prose = []
    def _who(lst: list[str]) -> str:
        return _and(lst) if len(lst) <= 3 else f"{len(lst)} pairs"          # names go in the action sentence; a long list here would repeat them
    if doc_only: doc_prose.append(f"{_who(doc_only)} {'is' if len(doc_only) == 1 else 'are'} documented in DDInter (Tier 1), with no mechanism derived.")
    if doc_mech: doc_prose.append(f"{_who(doc_mech)} {'is' if len(doc_mech) == 1 else 'are'} documented in DDInter (Tier 1) and also {'has' if len(doc_mech) == 1 else 'have'} a derived mechanism.")
    # DDInter records one action category per pair (metabolism, synergy, ...). Grouping by it keeps this one sentence per category however many pairs there are.
    by_act: dict[str, list[str]] = {}
    for p in pairs:
        if 1 not in p["tiers"]: continue
        m = re.match(r"\s*DDInter actions?:\s*(.+)", (p.get("documented") or {}).get("mechanism_text") or "", re.I)
        act = re.sub(r",\s*(?=[^,]+$)", " and ", m.group(1).strip().lower()) if m else "unknown"      # "metabolism, synergy" reads as "metabolism and synergy"
        by_act.setdefault(act, []).append(_pair(p))
    named = sorted(((a, v) for a, v in by_act.items() if a != "unknown"), key=lambda kv: -len(kv[1]))
    if "unknown" in by_act: named.append(("unknown", by_act["unknown"]))
    ndoc = sum(len(v) for v in by_act.values())
    act_prose = ""
    if named and not (len(named) == 1 and named[0][0] == "unknown" and ndoc > 1):
        if ndoc == 1:
            a0 = named[0][0]
            act_prose = "DDInter does not specify an action category for it." if a0 == "unknown" else f"DDInter records its action as {a0}."
        else:
            bits = [(f"{_and(v, 3)} {'falls' if len(v) == 1 else 'fall'} under {_lab(a)}" if a != "unknown" else f"{_and(v, 3)} {'has' if len(v) == 1 else 'have'} no action category specified") for a, v in named[:3]]
            rest = sum(len(v) for _, v in named[3:])
            if rest: bits.append(f"{rest} further pair{'s' if rest != 1 else ''} {'falls' if rest == 1 else 'fall'} under other actions or have none specified")
            act_prose = "By the action DDInter records, " + "; ".join(bits) + "."
    if act_prose:
        docs.append(act_prose)
    add("documented", "Documented", docs, ("Documented in DDInter (Tier 1): " + "; ".join(db) + "." + (" " + act_prose if act_prose else "")) if db else None, [p for p in pairs if 1 in p["tiers"]],
        cs([p for p in pairs if 1 in p["tiers"]], "doc"), has_mech=[_pair(p) for p in pairs if 1 in p["tiers"] and any(t in p["tiers"] for t in (2, 3, 4))],
        prose=(act_prose if ndoc > 1 and act_prose else " ".join(doc_prose + ([act_prose] if act_prose else []))))   # several pairs: the scope sentence already counts them, the action sentence names them

    # ---- effects: one headline per pair, graded; the full text sits behind each line and never goes into an export ----
    graded = [p for p in pairs if p.get("effect_grades") and p.get("idx") is not None]
    stated_pairs = [p for p in graded if any(c["grade"] in ("G1", "G2") for c in p["effect_grades"])]
    if stated_pairs:
        n1 = sum(1 for p in stated_pairs if any(c["grade"] == "G1" for c in p["effect_grades"]))
        n2 = len(stated_pairs) - n1
        where = []
        if n1: where.append(f"{n1} in a cited clinical text")
        if n2: where.append(f"{n2} only in DrugBank, a supplementary source with no tier")
        lead = (f"An effect is stated for {'the pair' if len(pairs) == 1 else 'all ' + str(len(pairs)) + ' pairs' if len(stated_pairs) == len(pairs) else str(len(stated_pairs)) + ' of the ' + str(len(pairs)) + ' pairs'}"
                f"{': ' + ' and '.join(where) if where else ''}. None of this changes a tier.")

        def best(p):
            return next(c for c in p["effect_grades"] if c["grade"] in ("G1", "G2"))      # grade_effects sorts G1 before G2

        ranked = sorted(stated_pairs, key=lambda x: (best(x)["grade"], 0 if any(t in x["tiers"] for t in (2, 3)) else 1, _pair(x)))
        lines = []
        for p in ranked[:3]:
            c = best(p)
            lines.append(dict(idx=p["idx"], label=_pair(p), headline=c["headline"], grade=c["grade"], source=c["source"], cites=c.get("cites", []), text=c["text"], restricted=c.get("restricted", False)))
        more = len(stated_pairs) - len(lines)
        if more > 0: lead += f" The strongest {len(lines)} are listed below; the other {more} are under each pair in the report."
        facts = [lead] + [f"{l['label']}: {l['headline']} (effect grade {l['grade']}, {l['source']})." for l in lines]
        add("effects", "Effects", facts, lead, stated_pairs, cs(stated_pairs, "sup", "eff"), prose=lead, lines=lines)

    other = []
    for p in pairs:
        if p["tiers"]: continue
        bits = []
        if p["supplement"]["routes"]:
            r = p["supplement"]["routes"][0]
            bits.append(f"a DrugBank-annotated route {r['perpetrator']} → {r['victim']} through {r['gene']} (supplementary, not tiered)")
        elif p["supplement"]["documented"]: bits.append("a DrugBank statement (supplementary, not tiered)")
        if p["literature"]["passages"]: bits.append("literature passages")
        if bits: other.append(f"{_pair(p)} has " + " and ".join(bits) + ".")
    ob, op = [], []
    for p in pairs:
        if p["tiers"]: continue
        bits, pb_ = [], []
        if p["supplement"]["routes"]: pb_.append(f"a DrugBank route via {p['supplement']['routes'][0]['gene']}")
        elif p["supplement"]["documented"]: pb_.append("a DrugBank statement")
        if p["literature"]["passages"]: pb_.append("literature passages")
        if pb_: op.append(f"{_pair(p)} ({' and '.join(pb_)})")
        if p["supplement"]["routes"]: bits.append(f"DrugBank route via {p['supplement']['routes'][0]['gene']}")
        elif p["supplement"]["documented"]: bits.append("DrugBank statement")
        if p["literature"]["passages"]: bits.append("literature")
        if bits: ob.append(f"{_pair(p)} ({' and '.join(bits)})")
    if other: other.insert(0, "Pairs without a tier but with other evidence:")
    other_prose = ("Some pairs have no tier but do have other evidence: " + "; ".join(op[:4]) + (f"; and {len(op) - 4} more" if len(op) > 4 else "") + ".") if op else None
    add("other", "Other evidence", other, ("Not tiered but with other evidence: " + "; ".join(ob[:4]) + (f"; and {len(ob) - 4} more" if len(ob) > 4 else "") + ".") if ob else None,
        [p for p in pairs if not p["tiers"] and (p["supplement"]["routes"] or p["supplement"]["documented"] or p["literature"]["passages"])],
        cs([p for p in pairs if not p["tiers"] and (p["supplement"]["routes"] or p["supplement"]["documented"] or p["literature"]["passages"])], "sup", "lit"),
        prose=other_prose)

    absent = [_pair(p) for p in pairs if p["category"] == "none"]
    if absent:
        srcs = (report.get("coverage") or {}).get("interaction_sources") or []
        add("absent", "No evidence", [f"{phrases.no_record([s['source'] for s in srcs] or ['DDInter2'])} Affects: {_join(absent)}."],
            f"{phrases.no_record([s['source'] for s in srcs] or ['DDInter2'])} Affects: {_join(absent, 5)}.",
            [p for p in pairs if p["category"] == "none"], report.get("interaction_cites"))

    gaps = sorted({n for p in pairs for n, c in p["coverage"].items() if c == "none"})
    if gaps:
        add("gaps", "Data gaps", [f"No property data (coverage: none) for {_join(gaps)}. This means no record was found, not that a property is absent."],
            f"No property data for {_join(gaps)}: no record was found, not that a property is absent.",
            cites=report.get("property_cites"),
            prose=f"No property data was found for {_and(gaps)}, which means no record was found, not that a property is absent.")

    lit = [_pair(p) for p in pairs if any(ps["level"] == "pair" for ps in p["literature"]["passages"])]
    if lit: add("literature", "Literature", [f"Pair-specific literature passages were found for {_join(lit)}."], f"Pair-specific literature found for {_join(lit, 5)}.",
                       [p for p in pairs if any(ps["level"] == "pair" for ps in p["literature"]["passages"])],
                       cs([p for p in pairs if any(ps["level"] == "pair" for ps in p["literature"]["passages"])], "litp"),
                       prose=f"Pair-specific literature was found for {_and(lit)}.")

    # pairs to look at first
    order = {"tier3": 0, "tier2": 1, "documented": 2, "tier4": 3, "supplementary": 4, "literature": 5, "none": 6}
    first = []
    for p in sorted(pairs, key=lambda x: (order.get(x["category"], 9), _pair(x)))[:8]:
        line = None
        if p["findings"]:
            f = p["findings"][0]; line = f"{f['perpetrator']} → {f['victim']}: {MECH.get(f['mechanism'], f['mechanism'])}"
        elif 1 in p["tiers"]: line = "documented in DDInter; no mechanism derived"
        elif p["supplement"]["routes"]: line = "supplementary DrugBank route only"
        elif p["literature"]["passages"]: line = "literature only"
        else: line = "no evidence found"
        first.append(dict(pair=_pair(p), tiers=p["tiers"], category=p["category"], line=line))
    pair_briefs = []
    for p in sorted(pairs, key=lambda x: (order.get(x["category"], 9), _pair(x))):
        if p["category"] == "none" or p.get("idx") is None: continue
        if p["findings"]:
            f = p["findings"][0]
            gene = next((m.group(3) for pr in f["premises"] for m in [_PREM.match(pr["statement"])] if m), "")
            pred = [(m.group(1), pr.get("probability")) for pr in f["premises"] if pr["kind"] == "predicted" for m in [_PREM.match(pr["statement"])] if m]
            tier = f.get("tier") or max((t for t in p["tiers"] if t in (2, 3, 4)), default=None)
            prem = (f"{pred[0][0]} model-predicted" + (f" p = {pred[0][1]}" if pred[0][1] is not None else "")) if pred else "every premise retrieved"
            brief = f"{f['perpetrator']} → {f['victim']}: {MECH.get(f['mechanism'], f['mechanism'].replace('_', ' '))}" + (f" via {gene}" if gene else "") + (f" (Tier {tier}, {prem})" if tier else "")
            if 1 in p["tiers"]: brief += "; also documented in DDInter (Tier 1)"
            brief += "."
            pred_ = pred[0] if pred else None
            prose = (f"{_cap(f['perpetrator'])} → {f['victim']} has a {MECH.get(f['mechanism'], f['mechanism'].replace('_', ' '))} mechanism" + (f" via {gene}" if gene else "")
                     + (f" (Tier {tier}, with {pred_[0]} model-predicted" + (f", p = {pred_[1]}" if pred_[1] is not None else "") + ")" if (tier and pred_) else f" (Tier {tier}, every premise retrieved)" if tier else "")
                     + (" and is also documented in DDInter (Tier 1)" if 1 in p["tiers"] else "") + ".")
            text = " ".join(_finding_text(x) for x in p["findings"][:2]) + (" Also documented in DDInter (Tier 1)." if 1 in p["tiers"] else "")
        else:
            continue
        pair_briefs.append(dict(idx=p["idx"], label=_pair(p), brief=brief, prose=prose, text=text, cites=sorted(set(cs([p], "mech") + (cs([p], "doc") if 1 in p["tiers"] else [])))))
    counts = Counter(p["category"] for p in pairs)
    return dict(sources=report.get("sources", []), groups=groups, pair_briefs=pair_briefs[:8], first=first, hidden=max(0, len(pairs) - 8), counts=dict(counts), drugs=sorted(set(ok)),
                standing="A tier states how good the evidence is, not how severe an interaction is. Research prototype, not for clinical use.")
