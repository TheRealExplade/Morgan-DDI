"""The mechanistic route as a CLI section, so cli.py's diff stays to an
import and one registry line (Part 7 adds P2's section to the same list).

The builder reads retrieved properties, fires R2, reconciles through X1 and
renders each claim with X2's ``sourced`` filter. No tier is invented here:
every tier comes from ``assign_tier``.
"""

from __future__ import annotations

from functools import lru_cache

from ddi import phrases
from ddi.report import render as X2
from ddi.report.reconcile import intended_for, reconcile
from ddi.report.tiering import below_rule_threshold

RULE_BASE_PENDING = ("Mechanistic reasoning unavailable: no rule template carries a "
                     "citation yet, so no rule can fire (R1 pending).")


@lru_cache(maxsize=1)
def _templates():
    from ddi.reasoning.engine import load_templates
    return tuple(load_templates())


@lru_cache(maxsize=1)
def _intended():
    from ddi.data.intended import load_intended
    return tuple(load_intended())


def _properties(svc, drug_key):
    from ddi.data.properties import properties
    return properties(drug_key, store=svc.store)


def _property_sources(svc) -> str:
    return ", ".join(s["source"] for s in svc.store.source_info(kind="properties")) or "none"


def data_gap_lines(svc, drugs, props) -> list[str]:
    """A drug with no property claim is UNCHARACTERISED, never "has none of
    these properties" (invariant 2). Said per drug, so a reader sees that the
    route was blocked by coverage, not by pharmacology."""
    return [f"  Data gap: {d.canonical_name} has 0 property claims in the property sources "
            f"({_property_sources(svc)}). Its enzyme and transporter properties are "
            "uncharacterised here, not shown to be absent, so no rule can bind on its side."
            for d, p in zip(drugs, props) if not p.claims]


def why_no_mechanism(report, sub_threshold: list, props) -> list[str]:
    """The three silent states of the mechanistic route, each marked or not.

    They are different statements about what we know: (1) the properties
    describe no part of any rule; (2) a rule was partly matched and the
    properties ran out, so it was discarded (never reported as weak
    evidence); (3) a rule matched fully but rests on a predicted premise below
    TAU_RULE. Marked from the engine's own counts, never inferred."""
    from ddi.report.tiering import TAU_RULE
    partial = sorted(report.discarded_incomplete)
    predicted = sum(1 for p in props for c in p.claims if c.provenance.kind == "predicted")
    s1 = not partial and not sub_threshold
    out = ["  Why no mechanism — the state that applies is marked [x]:",
           f"    [{'x' if s1 else ' '}] 1. no rule matched any part of these drugs' properties",
           f"    [{'x' if partial else ' '}] 2. matched in part, then discarded as incomplete"
           + (f": {', '.join(partial)}" if partial else "")]
    s3 = (f"    [{'x' if sub_threshold else ' '}] 3. matched fully, but the weakest predicted "
          f"premise is below TAU_RULE ({TAU_RULE:.2f})")
    if sub_threshold:
        s3 += ": " + ", ".join(sorted({f.rule_id for f in sub_threshold}))
    elif not predicted:
        s3 += " — cannot apply here: every property claim on this pair is retrieved, " \
              "and TAU_RULE gates predicted premises only"
    return out + [s3]


def rules_section(svc, a, b, prior):
    """R2 + X1 + X2 for one pair. Always returns a section once the rule base
    can fire, so a silent route says why it is silent."""
    from ddi.reasoning.engine import EngineReport, fire
    from ddi.report.tiering import below_rule_threshold

    templates = list(_templates())
    fireable = [t for t in templates if t.can_fire]
    props_a, props_b = _properties(svc, a.drug_key), _properties(svc, b.drug_key)
    extra_lines, extra_record = [], {}
    predictor = getattr(svc, "property_predictor", None)
    if predictor is not None and fireable:
        doc = next((s for s in prior if s.route == "documented"), None)
        status = ((doc.record or {}).get("documented_interaction") or {}).get("status") if doc else None
        (props_a, props_b), assessments = predictor.rule_inputs(
            status, (a, b), (props_a, props_b), svc.store)
        if assessments:
            from ddi.property_ml.runtime import assessment_lines
            extra_lines = ["  " + line for line in assessment_lines(assessments)]
            extra_record = {
                "p1_assessments": assessments,
                "rule_inputs": [p.model_dump(mode="json") for p in (props_a, props_b)]}
    have_properties = bool(props_a.claims or props_b.claims)

    if not fireable:
        # A statement about the rule base, not about these drugs. Said once
        # rather than silently skipping the route.
        return _Section("rules", [RULE_BASE_PENDING],
                        record={"templates": len(templates), "fireable": 0})
    gaps = data_gap_lines(svc, (a, b), (props_a, props_b))
    if not have_properties:
        report = EngineReport()
        return _Section("rules", [phrases.NO_MECHANISM, *gaps, *extra_lines,
                                  *why_no_mechanism(report, [], (props_a, props_b))],
                        record={"discarded_incomplete": {}, "property_claims": [0, 0],
                                **extra_record})

    report = EngineReport()
    names = {a.drug_key: a.canonical_name, b.drug_key: b.canonical_name}
    findings = fire(props_a, props_b, templates=fireable, names=names, report=report)
    classes = {t.rule_id: t.evidence_class for t in templates}
    result = reconcile(tuple(sorted((a.drug_key, b.drug_key))), findings=findings,
                       evidence_classes=classes, names=names,
                       premises_incomplete=len(+report.discarded_incomplete),
                       intended=_intended())

    rule_claims = [c for c in result.claims if c.mechanism is not None]
    # X1's notes say WHY the route stayed silent (no match, incomplete, or a
    # full match below TAU_RULE). Rendering a fixed phrase here would hide the
    # sub-threshold case, which must be visible.
    rule_notes = list(result.notes) or [phrases.NO_MECHANISM]
    if not rule_claims:
        sub = [f for f in findings
               if below_rule_threshold(f.weakest_premise_kind, f.min_premise_confidence)]
        return _Section("rules", rule_notes + gaps + extra_lines
                        + why_no_mechanism(report, sub, (props_a, props_b)),
                        record={"discarded_incomplete": dict(report.discarded_incomplete),
                                "reconciled": result.model_dump(mode="json"), **extra_record})
    k = len(rule_claims)
    lines = [f"Mechanism derived by the rule engine (R2): {k} finding{'s' if k > 1 else ''}"]
    for c in rule_claims:
        framing = ("; INTENDED EFFECT of a deliberate combination, not a risk"
                   if c.framing == "intended_effect" else "")
        lines += [f"  [tier {c.tier} — {X2.TIER_LABEL[c.tier]}; confidence "
                  f"{c.confidence_band}{framing}]", f"    {X2.sourced(c)}"]
    lines += [f"  {n}" for n in result.notes]
    lines += gaps
    lines += extra_lines
    for c in rule_claims:
        lines += [f"  grade conflict: {n}" for n in X2.grade_conflicts(c)]
    for f in findings:
        if below_rule_threshold(f.weakest_premise_kind, f.min_premise_confidence):
            continue              # supports no claim; its note is already above
        if intended_for(f, _intended()) is not None:
            # The source's exceptions describe the risk reading of this
            # mechanism; shown under an intended effect they would mislead.
            lines.append(f"  {f.rule_id}: the rule's risk exceptions are not shown for an "
                         "intended effect")
            lines += [f"  grades: {e}" for e in f.exceptions if e.startswith("Premise grades")]
            continue
        # R2 appends its within-field grade summary to the exceptions list;
        # it is not one of the source's exceptions and is labelled as what it is.
        lines += [f"  {'grades' if e.startswith('Premise grades') else f'exception ({f.rule_id})'}"
                  f": {e}" for e in f.exceptions]
    return _Section("rules", lines, tier=min(c.tier for c in rule_claims),
                    record={"findings": [f.model_dump(mode="json") for f in findings],
                            "reconciled": result.model_dump(mode="json"), **extra_record})


def _Section(route, lines, tier=None, record=None):
    """Built lazily so this module does not import the CLI at module scope."""
    from ddi.cli import Section
    return Section(route, lines, tier=tier, record=record)
