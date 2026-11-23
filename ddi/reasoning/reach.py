"""The mechanistic route's actual reach: how many pairs get a rule firing.

Two populations, never merged, because they answer different questions:

* **Path A, documented** — pairs DDInter already records, with both drugs
  characterised by D3 (the dataset card's 13,208). R2 here can only
  corroborate a record that exists; firing rates describe overlap with the
  source, not reach.
* **Path B, undocumented** — pairs of characterised drugs with NO documented
  record: the route's reach in the CLAUDE.md sense. Split by whether DDInter
  covers both drugs (D2 ``not_documented``) or not (``unavailable``).

Two kinds of finding, never merged either:

* **risk** — the rule's own framing.
* **intended effect** — covered by a curated ``IntendedCoadministration``
  (data/curated/intended_coadministration.csv): a deliberate combination
  whose interaction is the therapeutic point. Counted separately and never
  toward the risk totals; the mechanism is the same, the framing is not.

Counts are per UNORDERED pair: a pair counts once for a rule if the rule
fires in either direction. Directional findings are reported separately.

EVIDENCE FAMILIES, never merged (ddi.data.properties.EVIDENCE_FAMILIES):
"characterised" is always relative to a family. The metabolic population (a
retrieved CYP or transporter claim) is the one every metabolic figure is
quoted on, and it is the default for ``universe()``, so adding
pharmacodynamic flags cannot move those denominators. Metabolic rules fire on
the metabolic population, pharmacodynamic rules on the pharmacodynamic one,
and the populations and their intersection are reported side by side with no
combined total.

Writes reports/r2_reach.{json,md} and reports/r2_ddinter_concordance.md.
Never results/ (Part 6 owns it).
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import date
from itertools import combinations
from pathlib import Path

from sqlalchemy import select

from ddi.data import store as S
from ddi.data.card import _actions
from ddi.data.intended import load_intended
from ddi.data.properties import EVIDENCE_FAMILIES, characterised_for, properties, rule_family
from ddi.reasoning.engine import EngineReport, fire, load_templates
from ddi.report.reconcile import intended_for

OUT = Path("reports")
CONCORDANCE_CAVEAT = (
    "This is overlap with DDInter's labels, not accuracy, and those labels are not a "
    "mechanism gold standard.")


def _only_sources(props, prefixes):
    """A DrugProperties view keeping only claims from the given source prefixes."""
    return props.model_copy(update={"claims": [
        c for c in props.claims if c.provenance.source.startswith(tuple(prefixes))]})


def universe(store: S.Store | None = None, family: str = "metabolic",
             sources: tuple[str, ...] | None = None) -> dict:
    """The pairs every reach-style count is taken over, built once.

    ``family`` selects which evidence makes a drug "characterised"; the default
    is the metabolic population that `make reach`, coadmin_scan, the P2 x R2
    overlap and the dataset card all quote. Shared so they count the same pairs.
    """
    if family not in EVIDENCE_FAMILIES:
        raise ValueError(f"unknown evidence family {family!r}")
    # ``sources`` restricts which property sources count (by provenance prefix,
    # e.g. ("FDA:",)), so a figure quoted before a new source was ingested can
    # be reproduced exactly from the enlarged store. None = every source.
    store = store or S.default_store()
    with store.engine.connect() as c:
        rows = c.execute(select(S.documented_interactions.c.drug_key_a,
                                S.documented_interactions.c.drug_key_b,
                                S.documented_interactions.c.status,
                                S.documented_interactions.c.mechanism_text)).all()
        keys = sorted(set(c.execute(select(S.property_claims.c.drug_key)).scalars()))
        names = dict(c.execute(select(S.drugs.c.drug_key, S.drugs.c.canonical_name)).all())
        rxcuis = dict(c.execute(select(S.drugs.c.drug_key, S.drugs.c.rxcui)).all())
    docs = {tuple(sorted((r.drug_key_a, r.drug_key_b))): r.mechanism_text
            for r in rows if r.status == "documented"}
    graph = {k for pair in docs for k in pair}
    props = {k: properties(k, store=store) for k in keys}
    if sources is not None:
        props = {k: _only_sources(p, sources) for k, p in props.items()}
    characterised = sorted(k for k, p in props.items() if characterised_for(p.claims, family))
    all_pairs = list(combinations(characterised, 2))
    undoc = [p for p in all_pairs if p not in docs]
    return {"docs": docs, "graph": graph, "props": props, "names": names,
            "rxcuis": rxcuis, "characterised": characterised, "family": family,
            "populations": {
                "path_a_documented": [p for p in all_pairs if p in docs],
                "path_b_undocumented_ddinter_covers_both":
                    [p for p in undoc if p[0] in graph and p[1] in graph],
                "path_b_undocumented_ddinter_does_not_cover_both":
                    [p for p in undoc if not (p[0] in graph and p[1] in graph)]}}


def compute(store: S.Store | None = None, intended=None,
            sources: tuple[str, ...] | None = None) -> dict:
    store = store or S.default_store()
    intended = list(load_intended() if intended is None else intended)
    u = universe(store, "metabolic", sources)
    docs, graph, props, names = u["docs"], u["graph"], u["props"], u["names"]
    characterised = u["characterised"]
    fireable = [t for t in load_templates() if t.can_fire]
    # Each population is fired only with its own family's rules, so a
    # pharmacodynamic rule can never add to a metabolic total.
    templates = [t for t in fireable if rule_family(t.fields) == "metabolic"]
    pd_templates = [t for t in fireable if rule_family(t.fields) == "pharmacodynamic"]
    pd_u = universe(store, "pharmacodynamic", sources)
    props_of = dict(props)

    def run(pairs, tpls=None):
        tpls = templates if tpls is None else tpls
        risk_rule, intended_rule = Counter(), Counter()
        risk_dir, intended_dir, values = Counter(), Counter(), Counter()
        n_risk = n_intended = n_any = 0
        risk_fired, intended_pairs = {}, []
        rep = EngineReport()
        for a, b in pairs:
            found = fire(props_of[a], props_of[b], templates=tpls, report=rep)
            if not found:
                continue
            n_any += 1
            risk = [f for f in found if intended_for(f, intended) is None]
            designed = [f for f in found if intended_for(f, intended) is not None]
            if risk:
                n_risk += 1
                rules = {f.rule_id for f in risk}
                risk_fired[(a, b)] = rules
                risk_rule.update(rules)
                risk_dir.update(f.rule_id for f in risk)
            if designed:
                n_intended += 1
                intended_rule.update({f.rule_id for f in designed})
                intended_dir.update(f.rule_id for f in designed)
                intended_pairs.append(" + ".join(sorted(names.get(k, k) for k in (a, b))))
            values.update((f.rule_id, f.premises[0].claim.value) for f in risk)
        return {"pairs": len(pairs),
                "pairs_with_any_finding": n_any,
                "pairs_with_risk_finding": n_risk,
                "pairs_with_intended_effect_finding": n_intended,
                "risk_pairs_by_rule": dict(sorted(risk_rule.items())),
                "intended_pairs_by_rule": dict(sorted(intended_rule.items())),
                "risk_findings_by_rule": dict(sorted(risk_dir.items())),
                "intended_findings_by_rule": dict(sorted(intended_dir.items())),
                "intended_effect_pairs": sorted(intended_pairs),
                "risk_findings_by_rule_and_value": {
                    f"{r}:{v}": n for (r, v), n in values.most_common()},
                "_risk_fired": risk_fired}

    pops = u["populations"]
    doc_pairs = pops["path_a_documented"]
    a_res = run(doc_pairs)
    b_cov = run(pops["path_b_undocumented_ddinter_covers_both"])
    b_unc = run(pops["path_b_undocumented_ddinter_does_not_cover_both"])

    # Descriptive overlap with DDInter's action labels, on RISK findings.
    base = Counter(act for p in doc_pairs for act in (_actions(docs[p]) or ["(none)"]))
    by_rule: dict[str, dict] = {}
    for rid in sorted(a_res["risk_pairs_by_rule"]):
        fired = [p for p, rs in a_res["_risk_fired"].items() if rid in rs]
        cnt = Counter(act for p in fired for act in (_actions(docs[p]) or ["(none)"]))
        by_rule[rid] = {"pairs": len(fired),
                        "actions": {act: {"n": n, "share": round(n / len(fired), 3),
                                          "base_share": round(base[act] / len(doc_pairs), 3)}
                                    for act, n in cnt.most_common()}}

    for r in (a_res, b_cov, b_unc):
        r.pop("_risk_fired")

    def population(chars: list[str]) -> dict:
        allp = list(combinations(sorted(chars), 2))
        und = [p for p in allp if p not in docs]
        return {"drugs": len(chars), "drugs_in_ddinter_graph": len(set(chars) & graph),
                "pairs": len(allp), "documented": len(allp) - len(und),
                "undocumented_ddinter_covers_both":
                    sum(1 for p in und if p[0] in graph and p[1] in graph),
                "undocumented_ddinter_does_not_cover_both":
                    sum(1 for p in und if not (p[0] in graph and p[1] in graph))}

    both = sorted(set(characterised) & set(pd_u["characterised"]))
    pd_pops = pd_u["populations"]
    pd_res = {"active_rules": [t.rule_id for t in pd_templates]}
    if pd_templates:
        props_of.update(pd_u["props"])
        for k, v in pd_pops.items():
            pd_res[k] = run(v, pd_templates)
            pd_res[k].pop("_risk_fired", None)
    return {
        "property_sources_counted": list(sources) if sources else "all",
        "property_sources": sorted(s["source"] for s in store.source_info(kind="properties")
                                   if sources is None or s["source"].startswith(tuple(sources))),
        "evidence_populations": {
            "metabolic": population(characterised),
            "pharmacodynamic": population(pd_u["characterised"]),
            "intersection": population(both)},
        "pharmacodynamic_reach": pd_res,
        "as_of": str(date.today()),
        "active_rules": [t.rule_id for t in templates],
        "intended_entries": len(intended),
        "characterised_drugs": len(characterised),
        "characterised_drugs_in_ddinter_graph": len(set(characterised) & graph),
        "path_a_documented": a_res,
        "path_b_undocumented_ddinter_covers_both": b_cov,
        "path_b_undocumented_ddinter_does_not_cover_both": b_unc,
        "documented_ddinter_actions_where_risk_rule_fires": by_rule,
        "documented_ddinter_action_base_rate": {
            k: round(v / len(doc_pairs), 3) for k, v in base.most_common()},
        "documented_pairs_in_set": len(doc_pairs),
    }


def _pct(n, d):
    return f"{n:,} of {d:,} ({100 * n / d:.1f}%)" if d else f"{n} of 0"


def render(r: dict) -> str:
    A = r["path_a_documented"]
    Bc = r["path_b_undocumented_ddinter_covers_both"]
    Bu = r["path_b_undocumented_ddinter_does_not_cover_both"]
    rules = r["active_rules"]

    def pair_lines(pop, label):
        return [f"- {label}: risk findings on **{_pct(pop['pairs_with_risk_finding'], pop['pairs'])}**"
                f" pairs; intended-effect findings on "
                f"**{pop['pairs_with_intended_effect_finding']:,}** pairs"
                + (f" ({', '.join(pop['intended_effect_pairs'])})"
                   if pop["intended_effect_pairs"] else "")]

    L = ["# R2 reach — the mechanistic route over retrieved properties", "",
         f"Generated by `make reach` on {r['as_of']}. Active rules: {', '.join(rules)} "
         "(Stockley's 9th ed., ch.1). Retrieved premises only, from the property sources "
         f"{', '.join(r['property_sources'])}; P1 parked. "
         "A pair counts once per rule if the rule fires in either direction.", "",
         f"Characterised drugs: {r['characterised_drugs']} "
         f"({r['characterised_drugs_in_ddinter_graph']} in the DDInter graph). "
         f"Curated intended co-administrations: {r['intended_entries']}. Intended-effect "
         "findings (a deliberate combination whose interaction is the therapeutic point) "
         "are counted separately and never toward the risk totals.", "",
         "Every figure below is on the METABOLIC population: drugs with a retrieved CYP or "
         "transporter claim, fired with the metabolic rules only. Populations by evidence "
         "family, reported side by side and never summed:", "",
         "| population | drugs | in DDInter graph | pairs | documented | undocumented, "
         "DDInter covers both | undocumented, DDInter does not |",
         "|---|---:|---:|---:|---:|---:|---:|"]
    for fam, x in r["evidence_populations"].items():
        L.append(f"| {fam} | {x['drugs']:,} | {x['drugs_in_ddinter_graph']:,} | {x['pairs']:,} | "
                 f"{x['documented']:,} | {x['undocumented_ddinter_covers_both']:,} | "
                 f"{x['undocumented_ddinter_does_not_cover_both']:,} |")
    pdr = r["pharmacodynamic_reach"]
    L += ["", "Pharmacodynamic rules active: "
          + (", ".join(pdr["active_rules"]) if pdr["active_rules"] else
             "none, so no pharmacodynamic finding is counted anywhere in this report") + ".",
          "", "## Path B — undocumented pairs (the route's reach)", ""]
    B_pairs = Bc["pairs"] + Bu["pairs"]
    B_risk = Bc["pairs_with_risk_finding"] + Bu["pairs_with_risk_finding"]
    L += [f"- **All undocumented: risk findings on {_pct(B_risk, B_pairs)} pairs**"]
    L += pair_lines(Bc, "DDInter covers both (D2: not_documented)")
    L += pair_lines(Bu, "DDInter does not cover both (D2: unavailable)")
    L += ["", "| rule | risk pairs (not_documented) | risk pairs (unavailable) | "
          "intended-effect pairs (B) |", "|---|---:|---:|---:|"]
    for rid in rules:
        L.append(f"| {rid} | {Bc['risk_pairs_by_rule'].get(rid, 0):,} | "
                 f"{Bu['risk_pairs_by_rule'].get(rid, 0):,} | "
                 f"{Bc['intended_pairs_by_rule'].get(rid, 0) + Bu['intended_pairs_by_rule'].get(rid, 0):,} |")
    L += ["", "## Path A — documented pairs, both drugs characterised", "",
          "DDInter already records every one of these; R2 can only corroborate. "
          "Not a reach.", ""]
    L += pair_lines(A, "Documented")
    L += ["", "| rule | risk pairs | intended-effect pairs |", "|---|---:|---:|"]
    for rid in rules:
        L.append(f"| {rid} | {A['risk_pairs_by_rule'].get(rid, 0):,} | "
                 f"{A['intended_pairs_by_rule'].get(rid, 0):,} |")
    L += ["", "DDInter-label concordance on these pairs: reports/r2_ddinter_concordance.md.",
          "", "## Top bindings (risk findings, all populations, directional)", ""]
    allv = Counter()
    for pop in (A, Bc, Bu):
        allv.update(pop["risk_findings_by_rule_and_value"])
    L += [f"- {k}: {n:,}" for k, n in allv.most_common(12)]
    return "\n".join(L) + "\n"


def render_concordance(r: dict) -> str:
    by_rule = r["documented_ddinter_actions_where_risk_rule_fires"]
    base = r["documented_ddinter_action_base_rate"]
    L = ["# R2 vs DDInter action labels — concordance on documented pairs", "",
         f"Generated by `make reach` on {r['as_of']}. **Caveat, stated first:** "
         f"{CONCORDANCE_CAVEAT}", "",
         "What it is: among the documented pairs with both drugs characterised "
         f"({r['documented_pairs_in_set']:,}), the share of pairs labelled with each "
         "DDInter action, (a) where a rule produces a RISK finding and (b) across the whole "
         "set. It is the only signal independent of the rule base that the rules are not "
         "firing at random. It is not a precision or recall: DDInter's action labels were "
         "not assigned as mechanism ground truth, a pair may carry several, and absence of "
         "'metabolism' does not mean the pair lacks a metabolic route.", "",
         "## Headline: 'metabolism' among pairs where a CYP rule fires", "",
         "| rule | pairs | labelled metabolism | base rate (all pairs in set) |",
         "|---|---:|---:|---:|"]
    for rid in ("R-007", "R-008"):
        if rid in by_rule:
            m = by_rule[rid]["actions"].get("metabolism", {"share": 0.0})
            L.append(f"| {rid} | {by_rule[rid]['pairs']:,} | {m['share']:.1%} | "
                     f"{base.get('metabolism', 0):.1%} |")
    L += ["", "## All actions, by rule", "",
          "| rule | DDInter action | share of fired pairs | base rate |", "|---|---|---:|---:|"]
    for rid, v in by_rule.items():
        for act, a in v["actions"].items():
            L.append(f"| {rid} | {act} | {a['share']:.3f} | {a['base_share']:.3f} |")
    L += ["", "R-004 (transporter inhibition) is the useful contrast: where it fires, "
          "'absorption' and 'excretion' are over-represented against base rates, as a "
          "transporter route would predict, while 'metabolism' is under-represented. "
          "Read with the caveat above."]
    return "\n".join(L) + "\n"


def main() -> None:
    r = compute()
    OUT.mkdir(exist_ok=True)
    (OUT / "r2_reach.json").write_text(json.dumps(r, indent=2), encoding="utf-8")
    (OUT / "r2_reach.md").write_text(render(r), encoding="utf-8")
    (OUT / "r2_ddinter_concordance.md").write_text(render_concordance(r), encoding="utf-8")
    print(render(r))


if __name__ == "__main__":
    main()
