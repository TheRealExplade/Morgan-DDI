"""From one `ddi check --json` document to the ladder the page renders.

WHAT THIS MODULE MAY DO. Reorganise what the CLI printed, and add the inputs
the CLI computed with but does not print, by calling the CLI's own functions
on the same store:

* the drugs' property claims -- ``ddi.data.properties.properties``, the call
  the CLI's rules section makes;
* the premise-by-premise trace of every rule -- the engine's own matcher
  (``_match_premises``) and premise test (``_candidates``), the exact
  functions ``engine.fire`` uses.

WHAT IT MAY NOT DO. Decide anything. Tiers, findings, framing, notes, the
three-state marks, the summary line and every negative sentence come from the
CLI's JSON (or from the CLI's own helpers: ``cli.summary_line``,
``sections.data_gap_lines``, ``reconcile.intended_for``). The trace is then
CROSS-CHECKED against both the engine's ``EngineReport`` and the CLI's
record, and a disagreement raises ``LadderMismatch`` -- the page shows an
error rather than a ladder that could contradict `ddi check`.
"""

from __future__ import annotations

import re
from collections import Counter

from ddi import cli
from ddi.contracts.records import Claim, Drug, DrugProperties, PropertyClaim, RuleFinding
from ddi.reasoning import engine as E
from ddi.report import sections as SEC
from ddi.report.reconcile import intended_for
from ddi.report.render import TIER_LABEL, sourced
from ddi.report.tiering import TAU_RULE, below_rule_threshold


class LadderMismatch(RuntimeError):
    """The trace and the CLI disagree. Never rendered as a ladder."""


GRADES_PREFIX = "Premise grades"
INTENDED_EXCEPTIONS_LINE = "the rule's risk exceptions are not shown for an intended effect"
_STATE = re.compile(r"^\s*\[(?P<mark>[ x])\] (?P<n>[123])\. (?P<text>.*)$")


# ------------------------------------------------------------------ helpers

def _drug_of(output: dict, key: str) -> Drug | None:
    for inp in output["inputs"]:
        if inp["drug"]["drug_key"] == key:
            return Drug.model_validate(inp["drug"])
    return None


def _typed_for(output: dict, key: str) -> str:
    """The first name typed for a drug (the CLI keeps the first of merged names)."""
    return next(i["input"] for i in output["inputs"] if i["drug"]["drug_key"] == key)


def _prov(p: dict | object) -> dict:
    d = p if isinstance(p, dict) else p.model_dump(mode="json")
    return {"kind": d["kind"], "source": d["source"], "as_of": d.get("as_of"),
            "confidence": d.get("confidence"), "model_version": d.get("model_version")}


def _plain(line: str) -> str:
    """CLI lines carry terminal glyphs and indentation; the words are kept."""
    return line.strip().removeprefix("⚠").strip()


def _section(pair: dict, route: str) -> dict | None:
    return next((s for s in pair["sections"] if s["route"] == route), None)


def _rule_id(claim: dict) -> str | None:
    return next((p["source"].split(":", 1)[1] for p in claim["provenance"]
                 if p["source"].startswith("rule:")), None)


# --------------------------------------------------------------- 1 identity

def identity_row(svc, typed: str, d: Drug, merged_into: str | None = None) -> dict:
    row = {"typed": typed, "status": d.identity_status, "drug_key": d.drug_key,
           "name": d.canonical_name, "merged_into": merged_into,
           "modality": cli._modality(d), "structure": cli._structure(d),
           "structure_status": d.structure_status,
           "ids": [x for x in (("RxCUI", d.rxcui), ("PubChem CID", d.pubchem_cid),
                               ("ChEMBL", d.chembl_id), ("InChIKey", d.inchikey)) if x[1]],
           "smiles": d.smiles_std,
           "ingredients": [(svc.name(k), k) for k in d.ingredients],
           "provenance": [_prov(p) for p in d.provenance],
           "refusal": [], "warning": None, "listed_by": [], "counts": None}
    if d.identity_status != "verified":
        row["refusal"] = [ln.strip() for ln in cli._refusal_lines(svc, typed, d)]
        return row
    row["listed_by"] = sorted(svc.store.sources_covering(d.drug_key))
    row["counts"] = svc.record_counts(d)
    warn = cli._no_records_line(svc, d)
    row["warning"] = _plain(warn) if warn else None
    return row


def identities(svc, output: dict, keys: set[str] | None = None) -> list[dict]:
    """Every input as the CLI resolved it; ``keys`` limits to one pair's drugs
    (refused inputs are always shown: they explain a missing pair)."""
    merged = {m["input"]: m["same_drug_as"] for m in output["merged_inputs"]}
    rows = []
    for inp in output["inputs"]:
        d = Drug.model_validate(inp["drug"])
        if keys is not None and d.identity_status == "verified" and d.drug_key not in keys:
            continue
        rows.append(identity_row(svc, inp["input"], d, merged.get(inp["input"])))
    return rows


def header(output: dict) -> dict:
    """The CLI's own completeness statement, before anything else."""
    n_ref = len(output["not_identified"])
    n_all = n_ref + len({i["drug"]["drug_key"] for i in output["inputs"]
                         if i["drug"]["identity_status"] == "verified"})
    return {"analysed": output["analysed"], "pairs_total": output["pairs_total"],
            "pairs_analysed": output["pairs_analysed"], "not_identified": n_ref,
            "inputs_distinct": n_all,
            "interaction_sources": [s for s in output["sources"] if s["kind"] == "interactions"],
            "property_sources": [s for s in output["sources"] if s["kind"] == "properties"]}


# ---------------------------------------------------------------- 2 lookup

def _documented(rec: dict) -> dict:
    return {"status": rec["status"], "sources_searched": rec["sources_searched"],
            "severity_text": rec["severity_text"], "mechanism_text": rec["mechanism_text"],
            "management_text": rec["management_text"], "description": rec["description"],
            "records": [_prov(p) for p in rec["provenance"]]}


def lookup_step(pair: dict, sources: list[dict]) -> dict:
    s = _section(pair, "documented")
    rec = s["record"]["documented_interaction"]
    out = {"tier": s["tier"], "lines": [_plain(x) for x in s["lines"]], **_documented(rec),
           "ingredient_pairs": [],
           "searched": [src for src in sources if src["source"] in rec["sources_searched"]]}
    for sub in s["record"].get("ingredient_pairs", []):
        out["ingredient_pairs"].append(_documented(sub) | {"pair_key": sub["pair_key"]})
    return out


# ------------------------------------------------------------ 3 properties

def _claim_row(c: PropertyClaim) -> dict:
    return {"field": c.field, "value": c.value, "strength": c.strength,
            "grade_conflict": c.grade_conflict, "needs_review": getattr(c, "needs_review", False),
            **_prov(c.provenance)}


# ------------------------------------------------------------- 4 rule trace

def _spec_text(spec: E.PremiseSpec, minimum: str | None) -> str:
    if spec.const is not None:
        want = f"{spec.field} = {spec.const}"
    elif spec.var_value is not None:
        want = f"{spec.field} = {{{spec.var_value}}}"
    else:
        want = f"any {spec.field} claim"
    return want + (f", strength at least {minimum}" if minimum else "")


def _direction(tpl: E.RuleTemplate, by_drug: dict, drugs: dict, name: dict) -> dict:
    """One ordered assignment (A, B) of one rule, premise by premise, using the
    engine's own matcher and premise test."""
    matches = E._match_premises(tpl, by_drug, drugs)
    premises = []
    for i, spec in enumerate(tpl.premises):
        minimum = tpl.requires_strength.get(i)
        pool = by_drug.get(drugs[spec.var_drug], [])
        cands = E._candidates(spec, pool, minimum)
        below = [c for c in E._candidates(spec, pool, None) if c not in cands]
        premises.append({"index": i + 1, "var_drug": spec.var_drug,
                         "drug": name[drugs[spec.var_drug]], "drug_key": drugs[spec.var_drug],
                         "wants": _spec_text(spec, minimum), "var": spec.var_value,
                         "candidates": [_claim_row(c) for c in cands],
                         "below_strength": [_claim_row(c) for c in below],
                         "drug_claims": len(pool), "bound": []})
    outcome = "matched" if matches else (
        "partial" if any(p["candidates"] for p in premises) else "none")
    bindings = []
    for m in matches:
        bindings.append({"values": dict(m.values),
                         "claims": [_claim_row(c) for c in m.claims], "also": m.also})
        for p, c in zip(premises, m.claims):
            p["bound"].append(_claim_row(c))
    # Why a partial match failed: a premise with no candidate, or premises
    # that each have candidates but share no value of the bound variable.
    conflicts = []
    if outcome == "partial" and all(p["candidates"] for p in premises):
        by_var: dict[str, list] = {}
        for p in premises:
            if p["var"]:
                by_var.setdefault(p["var"], []).append(
                    (p["index"], sorted({c["value"] for c in p["candidates"]})))
        conflicts = [{"var": v, "offers": offers} for v, offers in by_var.items()
                     if len(offers) > 1 and not set.intersection(
                         *(set(values) for _, values in offers))]
    return {"assignment": {v: name[k] for v, k in drugs.items()},
            "perpetrator": name[drugs[tpl.perpetrator]], "victim": name[drugs[tpl.victim]],
            "outcome": outcome, "n_matches": len(matches), "premises": premises,
            "bindings": bindings, "conflicts": conflicts}


def rule_trace(a: Drug, b: Drug, props_a, props_b, rules_record: dict) -> tuple[dict, list]:
    templates = list(SEC._templates())
    fireable = [t for t in templates if t.can_fire]
    name = {a.drug_key: a.canonical_name, b.drug_key: b.canonical_name}
    by_drug = {a.drug_key: props_a.claims, b.drug_key: props_b.claims}

    # The engine's own verdict on the same inputs, to check the trace against.
    rep = E.EngineReport()
    findings = E.fire(props_a, props_b, templates=fireable, names=name, report=rep)

    rules, mine = [], {"matched": Counter(), "partial": Counter(), "none": Counter()}
    for t in templates:
        base = {"rule_id": t.rule_id, "mechanism": t.mechanism, "status": t.status,
                "evidence_class": t.evidence_class, "citation": t.citation,
                "premise_specs": [_spec_text(p, t.requires_strength.get(i))
                                  for i, p in enumerate(t.premises)],
                "premise_drugs": [p.var_drug for p in t.premises],
                "perpetrator_var": t.perpetrator, "victim_var": t.victim}
        if not t.can_fire:
            reason = ("Closed template. See the rule inventory in reports/RESULTS.md."
                      if t.status == "closed" else t.draft_reason or
                      "A printed-page citation is required before this rule can fire.")
            rules.append(base | {"group": "ineligible", "directions": [],
                                 "reason": reason})
            continue
        dirs = [_direction(t, by_drug, {"A": x, "B": y}, name)
                for x, y in ((a.drug_key, b.drug_key), (b.drug_key, a.drug_key))]
        for d in dirs:
            mine[d["outcome"]][t.rule_id] += d["n_matches"] if d["outcome"] == "matched" else 1
        outcomes = {d["outcome"] for d in dirs}
        group = ("matched" if "matched" in outcomes else
                 "partial" if "partial" in outcomes else "none")
        rules.append(base | {"group": group, "directions": dirs, "reason": None})

    # ---- cross-checks: the trace must say what the engine and the CLI said.
    problems = []
    if +mine["matched"] != +rep.rules_fired:
        problems.append(f"matched {dict(mine['matched'])} != engine {dict(rep.rules_fired)}")
    if +mine["partial"] != +rep.discarded_incomplete:
        problems.append(f"partial {dict(mine['partial'])} != engine "
                        f"{dict(rep.discarded_incomplete)}")
    if +mine["none"] != +rep.no_candidates:
        problems.append(f"none {dict(mine['none'])} != engine {dict(rep.no_candidates)}")
    if "findings" in rules_record:
        reported = [RuleFinding.model_validate(f) for f in rules_record["findings"]]
        if reported != findings:
            problems.append("the CLI's findings differ from the engine's on the same claims")
    elif any(not below_rule_threshold(f.weakest_premise_kind, f.min_premise_confidence)
             for f in findings):
        problems.append("the CLI omitted a finding above the reporting threshold")
    if "discarded_incomplete" in rules_record and \
            Counter(rules_record["discarded_incomplete"]) != +rep.discarded_incomplete:
        problems.append("the CLI's discarded-incomplete record differs from the trace")
    if problems:
        raise LadderMismatch("; ".join(problems))

    groups = {g: [r["rule_id"] for r in rules if r["group"] == g]
              for g in ("matched", "none", "ineligible")}
    groups["partial"] = sorted(rep.discarded_incomplete)
    return {"rules": rules, "considered": len(fireable), "groups": groups}, findings


# ------------------------------------------------------------- 5 findings

def _match_claim(f: RuleFinding, claims: list[dict], name: dict) -> dict | None:
    """The X1 claim built from this finding: same rule, same direction, every
    premise sentence present. Read off the CLI's claims, never rebuilt."""
    arrow = f"{name.get(f.perpetrator, f.perpetrator)} → {name.get(f.victim, f.victim)}: "
    hits = [c for c in claims if _rule_id(c) == f.rule_id and c["text"].startswith(arrow)
            and all(p.statement in c["text"] for p in f.premises)]
    return hits[0] if hits else None


def finding_cards(findings: list[RuleFinding], claims: list[dict], name: dict) -> list[dict]:
    intended_entries = SEC._intended()
    rule_claims = [c for c in claims if c["mechanism"] is not None]
    cards, used = [], []
    for f in findings:
        entry = intended_for(f, intended_entries)
        sub = below_rule_threshold(f.weakest_premise_kind, f.min_premise_confidence)
        claim = None if sub else _match_claim(f, rule_claims, name)
        if not sub and claim is None:
            raise LadderMismatch(f"{f.rule_id}: no reconciled claim for a supported finding")
        if claim is not None:
            used.append(id(claim))
        source_exc = [e for e in f.exceptions if not e.startswith(GRADES_PREFIX)]
        grades = [e for e in f.exceptions if e.startswith(GRADES_PREFIX)]
        cards.append({
            "rule_id": f.rule_id, "mechanism": f.mechanism,
            "perpetrator": name.get(f.perpetrator, f.perpetrator), "perpetrator_key": f.perpetrator,
            "victim": name.get(f.victim, f.victim), "victim_key": f.victim,
            "citation": f.citation,
            "premises": [{"statement": p.statement, **_claim_row(p.claim)} for p in f.premises],
            "tier": claim["tier"] if claim else None,
            "tier_label": TIER_LABEL[claim["tier"]] if claim else None,
            "confidence_band": claim["confidence_band"] if claim else None,
            "framing": claim["framing"] if claim else None,
            "claim_sentence": sourced(Claim.model_validate(claim)) if claim else None,
            "claim_provenance": [_prov(p) for p in claim["provenance"]] if claim else [],
            "intended": None if entry is None else {
                "rationale": entry.rationale, "enhancer": name.get(entry.enhancer),
                "provenance": [_prov(p) for p in entry.provenance]},
            # Exactly as the CLI: an intended effect shows no risk exceptions,
            # only the line saying so, and keeps the grade note.
            "exceptions": [] if entry is not None else source_exc,
            "exceptions_withheld_line": f"{f.rule_id}: {INTENDED_EXCEPTIONS_LINE}"
            if entry is not None else None,
            "grades": grades})
    if Counter(used) != Counter(map(id, rule_claims)):
        raise LadderMismatch("the reconciled rule claims do not correspond one-to-one with findings")
    return cards


# ------------------------------------------------------- 6 three-state

def three_states(rules_section: dict, trace: dict) -> dict | None:
    """Read the CLI's marks; add, for each unmarked state, why it does not apply.
    The reason is read off the same trace the marks were checked against."""
    if rules_section["tier"] is not None:
        return None
    states = {}
    for ln in rules_section["lines"]:
        m = _STATE.match(ln)
        if m:
            states[int(m["n"])] = {"n": int(m["n"]), "applies": m["mark"] == "x",
                                   "text": m["text"]}
    if set(states) != {1, 2, 3}:
        raise LadderMismatch("the CLI's three-state block is not where the ladder expects it")
    partial = trace["groups"]["partial"]
    fully = trace["groups"]["matched"]
    for n, s in states.items():
        if s["applies"]:
            s["reason"] = None
            continue
        if n == 1:
            s["reason"] = ("Some rule matched at least one premise "
                           f"({', '.join(partial or fully)}), so the properties do describe "
                           "part of a rule.")
        elif n == 2:
            s["reason"] = ("Every rule considered matched either none of its premises or all "
                           "of them; none was left half-matched." if not partial else None)
        else:
            text, _, why = s["text"].partition(" — ")
            s["text"] = text
            s["reason"] = (why[:1].upper() + why[1:] + ".") if why else (
                f"No rule matched in full, so there is no predicted premise to compare "
                f"against TAU_RULE ({TAU_RULE:.2f}).")
    notes = [ln for ln in rules_section["lines"] if not ln.startswith(" ")]
    return {"states": [states[i] for i in (1, 2, 3)], "lead": [_plain(x) for x in notes]}


# --------------------------------------------------------------- the pair

def pair_ladder(svc, output: dict, pair: dict) -> dict:
    # The CLI's (a, b) order is the order of first appearance in the input.
    keys = set(pair["pair_key"])
    ordered = list(dict.fromkeys(i["drug"]["drug_key"] for i in output["inputs"]
                                 if i["drug"]["drug_key"] in keys))
    a, b = [_drug_of(output, k) for k in ordered]
    name = {a.drug_key: a.canonical_name, b.drug_key: b.canonical_name}

    rules_s = _section(pair, "rules")
    record = rules_s["record"] if rules_s else {}
    reconciled = record.get("reconciled") or {}
    claims = reconciled.get("claims", [])

    if "rule_inputs" in record:
        props_a, props_b = [DrugProperties.model_validate(p) for p in record["rule_inputs"]]
        if (props_a.drug_key, props_b.drug_key) != (a.drug_key, b.drug_key):
            raise LadderMismatch("The rule inputs are not ordered like the CLI pair")
    else:
        props_a = SEC._properties(svc, a.drug_key)
        props_b = SEC._properties(svc, b.drug_key)
    trace, findings = rule_trace(a, b, props_a, props_b, record)
    cards = finding_cards(findings, claims, name)

    drugs = []
    for d, pr in ((a, props_a), (b, props_b)):
        rows = [_claim_row(c) for c in pr.claims]
        gap = SEC.data_gap_lines(svc, [d], [pr])
        drugs.append({"name": d.canonical_name, "drug_key": d.drug_key, "rows": rows,
                      "coverage": pr.coverage, "gap": _plain(gap[0]) if gap else None})

    sections = [cli.Section(s["route"], s["lines"], s["tier"], s["record"])
                for s in pair["sections"]]
    summary = cli.summary_line(cli.PairReport(a, b, sections)).removeprefix("Summary: ")
    tiers = sorted({s["tier"] for s in pair["sections"] if s["tier"] is not None}
                   | {c["tier"] for c in claims})
    return {
        "pair_key": pair["pair_key"], "names": pair["names"],
        "typed": [_typed_for(output, a.drug_key), _typed_for(output, b.drug_key)],
        "summary": summary, "overall_status": reconciled.get("overall_status"),
        "best_tier": tiers[0] if tiers else None, "tiers": tiers,
        "identities": identities(svc, output, {a.drug_key, b.drug_key}),
        "lookup": lookup_step(pair, output["sources"]),
        "drugs": drugs, "trace": trace, "findings": cards,
        "p1": record.get("p1_assessments", []),
        "rule_lines": [_plain(x) for x in (rules_s["lines"] if rules_s else [])],
        "three_states": three_states(rules_s, trace) if rules_s and trace["considered"] else None,
        "disagreements": reconciled.get("disagreements", []),
        "notes": reconciled.get("notes", [])}


def cell(pair: dict) -> dict:
    """One grid cell, read off the CLI's sections: best tier, and the rules
    that derived a mechanism (with intended-effect framing marked)."""
    tiers = sorted({s["tier"] for s in pair["sections"] if s["tier"] is not None})
    rules = _section(pair, "rules") or {}
    claims = [c for c in ((rules.get("record") or {}).get("reconciled") or {}).get("claims", [])
              if c["mechanism"]]
    derived = list(dict.fromkeys((_rule_id(c), c["tier"], c["framing"]) for c in claims))
    doc = _section(pair, "documented")
    return {"pair_key": pair["pair_key"], "names": pair["names"],
            "best_tier": tiers[0] if tiers else None,
            "documented": bool(doc and doc["tier"] == 1),
            "derived": [{"rule_id": r, "tier": t, "framing": fr} for r, t, fr in derived]}
