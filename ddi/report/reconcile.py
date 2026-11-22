"""X1 — the reconciler. Pure: no I/O, no network, no model, no LLM.

Signals in (D2's record, R2's findings, P2's prediction), one
``ReconciledPair`` out. Rules this module exists to enforce:

* **Signals are never averaged.** There is no combined score anywhere here.
* **A tier is never raised by agreement.** Tiers come from
  ``tiering.assign_tier``, which sees one signal at a time.
* **Disagreements are preserved**, listed verbatim, and set
  ``requires_review``.
* **Silence is explained.** A route that produced no claim leaves a note in
  one of the four permitted phrasings, so X2 renders a reason rather than a
  gap.

TIER 4 IS REACHED TWO WAYS and they are different states:

* ``no rule candidates`` — no rule's premises matched even partially. The
  properties at hand describe no route this rule base covers.
* ``premises incomplete`` — rules matched in part and were discarded. A route
  was attempted and could not be completed, which is a statement about
  missing properties rather than about the drugs.

Both render permitted phrasing 2, with the state named.

THE MECHANISTIC ROUTE HAS FIVE OUTCOMES:

====================================  =========================================
no premises matched                   note: phrasing 2, "No rule's premises matched."
matched in part, incomplete           note: phrasing 2, naming how many were discarded
matched, all premises retrieved       tier 2 (tier 3 if evidence_class: group)
matched, predicted premise >= TAU_RULE  tier 3
matched, predicted premise <  TAU_RULE  NO CLAIM; a note naming the rule and its
                                      confidence, ending in phrasing 3
====================================  =========================================

The fifth is not discarded silently the way a half-match is. Incomplete
premises are no evidence in any direction; a full match on a weak premise has
the mechanistic structure and lacks only confidence, which a pharmacist
should see. It is not tier 4 either: tier 4 is a statistical signal with no
mechanism, and this is neither.

``below TAU_MODEL`` is the model-side counterpart: P2 in domain under its
reporting threshold supports no claim (phrasing 3, its own reason).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from ddi import phrases
from ddi.contracts.records import (
    Claim,
    DocumentedInteraction,
    IntendedCoadministration,
    PairPrediction,
    Provenance,
    ReconciledPair,
    RuleFinding,
)
from ddi.report.tiering import (
    TAU_MODEL,
    TAU_RULE,
    assign_tier,
    below_rule_threshold,
    confidence_band,
)

# Mechanism pairs that cannot both be the headline route for one ordered
# perpetrator -> victim: they predict opposite directions of effect.
OPPOSING = (frozenset({"cyp_inhibition", "cyp_induction"}),
            frozenset({"pd_additive", "pd_antagonism"}))


def _documented_claim(rec: DocumentedInteraction) -> Claim:
    text = f"Documented interaction (severity as recorded: {rec.severity_text or 'none'})."
    if rec.mechanism_text:
        text += f" Source mechanism text, verbatim: {rec.mechanism_text}"
    return Claim(text=text, mechanism=None, tier=1,
                 confidence_band=confidence_band(1), provenance=list(rec.provenance))


def covers(entry: IntendedCoadministration, f: RuleFinding) -> bool:
    """Does a curated entry make finding ``f`` the intended effect?

    Directional and mechanism-scoped, never blanket: the enhancer must be the
    perpetrator, the mechanism must match, and a set ``target`` must be the
    value bound. Every other finding on the same pair stays a risk.
    """
    if tuple(sorted((f.perpetrator, f.victim))) != entry.pair_key:
        return False
    if f.perpetrator != entry.enhancer or f.mechanism != entry.mechanism:
        return False
    return entry.target is None or any(p.claim.value == entry.target for p in f.premises)


def intended_for(f: RuleFinding,
                 entries: Iterable[IntendedCoadministration]) -> IntendedCoadministration | None:
    return next((e for e in entries if covers(e, f)), None)


def _finding_claim(f: RuleFinding, evidence_class: str, name: Mapping[str, str],
                   intended: IntendedCoadministration | None = None) -> Claim:
    tier = assign_tier("rule", premise_kind=f.weakest_premise_kind,
                       evidence_class=evidence_class,
                       min_confidence=f.min_premise_confidence)
    if tier is None:          # callers partition first; never reached silently
        raise ValueError(f"{f.rule_id} supports no claim; route it to _sub_threshold_note")
    who = name.get(f.perpetrator, f.perpetrator)
    whom = name.get(f.victim, f.victim)
    premises = f"{who} → {whom}: " + "; ".join(p.statement for p in f.premises)
    cite = f" [{f.rule_id}, {evidence_class}; {f.citation}]"
    prov = [p.claim.provenance for p in f.premises]
    prov.append(Provenance(kind="inferred", source=f"rule:{f.rule_id}"))
    if intended is None:
        text = premises + (f". {f.direction}" if f.direction else "") + cite
        framing = "risk"
    else:
        # The mechanism is kept whole; only the framing changes. The rule's
        # conclusion is a risk statement, so it is replaced, not appended to.
        text = (premises + f". INTENDED EFFECT of a deliberate combination: "
                f"{intended.rationale}. The rule's risk conclusion does not apply." + cite)
        framing = "intended_effect"
        prov += list(intended.provenance)
    claim = Claim(text=text, mechanism=f.mechanism, tier=tier,
                  confidence_band=confidence_band(tier), provenance=prov, framing=framing)
    # Carried on the claim itself, here where the finding is in hand: pairing
    # claims with findings by position downstream breaks as soon as claims
    # are sorted by tier or a sub-threshold finding drops out.
    object.__setattr__(claim, "_premise_claims", [p.claim for p in f.premises])
    return claim


def _model_claim(p: PairPrediction, basis: str) -> Claim:
    text = (f"Model reports a positive signal (calibrated probability "
            f"{p.calibrated_probability:.2f}); {basis}")
    return Claim(text=text, mechanism=None, tier=4, confidence_band=confidence_band(4),
                 provenance=[Provenance(kind="predicted", source=f"model:{p.model_version}",
                                        confidence=p.calibrated_probability,
                                        model_version=p.model_version)])


def _sub_threshold_note(f: RuleFinding, name: Mapping[str, str]) -> str:
    """Outcome 5: a full match whose weakest predicted premise is under TAU_RULE.

    Names the rule, the direction and the confidence, then ends in permitted
    phrasing 3. The reason differs from the model's, so the note says which.
    """
    who = name.get(f.perpetrator, f.perpetrator)
    whom = name.get(f.victim, f.victim)
    return (f"A mechanism was identified ({f.rule_id}, {f.mechanism}: {who} → {whom}) "
            f"but its supporting property was predicted below the reporting threshold "
            f"(weakest predicted premise confidence {f.min_premise_confidence:.2f}, "
            f"threshold {TAU_RULE:.2f}). {phrases.BELOW_THRESHOLD}")


def _rule_notes(findings: list[RuleFinding], sub_threshold: list[RuleFinding],
                premises_incomplete: int,
                name: Mapping[str, str]) -> tuple[list[str], str]:
    """Notes for the rule route, and the tier-4 basis string.

    ``findings`` are those that support a claim; ``sub_threshold`` matched in
    full but rest on a predicted premise under TAU_RULE.
    """
    if findings:
        # Supported claims speak for the route; a sub-threshold sibling is
        # still named so the reader sees the weaker match was not hidden.
        return [_sub_threshold_note(f, name) for f in sub_threshold], ""
    if sub_threshold:
        # The tier-4 basis states the fact without phrasing 3: next to a
        # positive model claim, "below the reporting threshold" would read as
        # a statement about the model.
        ids = ", ".join(sorted({f.rule_id for f in sub_threshold}))
        basis = (f"{ids} matched in full but rest(s) on a predicted premise below the "
                 f"rule threshold ({TAU_RULE:.2f}), so no mechanistic claim is made.")
        return [_sub_threshold_note(f, name) for f in sub_threshold], basis
    if premises_incomplete:
        basis = (f"{phrases.NO_MECHANISM} "
                 f"{premises_incomplete} rule(s) matched in part and were discarded as "
                 "incomplete.")
    else:
        basis = f"{phrases.NO_MECHANISM} No rule's premises matched."
    return [basis], basis


def _disagreements(findings: list[RuleFinding], classes: Mapping[str, str],
                   prediction: PairPrediction | None, name: Mapping[str, str]) -> list[str]:
    out: list[str] = []
    by_direction: dict[tuple[str, str], set[str]] = {}
    for f in findings:
        by_direction.setdefault((f.perpetrator, f.victim), set()).add(f.mechanism)
    for (perp, vic), mechs in sorted(by_direction.items()):
        for pair in OPPOSING:
            if pair <= mechs:
                out.append(f"{name.get(perp, perp)} → {name.get(vic, vic)}: rules fired for "
                           f"both {' and '.join(sorted(pair))}; the directions of effect "
                           "oppose each other and are reported unreconciled.")
    if findings and prediction is not None and prediction.in_applicability_domain \
            and prediction.label == "no_positive_signal":
        out.append(f"A mechanistic route was identified ({', '.join(sorted({f.rule_id for f in findings}))}) "
                   "while the pairwise model, in domain, returned no positive signal. Both "
                   "are reported; neither is adjusted to fit the other.")
    return out


def reconcile(pair_key: tuple[str, str], *,
              documented: DocumentedInteraction | None = None,
              findings: Iterable[RuleFinding] = (),
              prediction: PairPrediction | None = None,
              evidence_classes: Mapping[str, str] | None = None,
              premises_incomplete: int = 0,
              names: Mapping[str, str] | None = None,
              intended: Iterable[IntendedCoadministration] = ()) -> ReconciledPair:
    """Reconcile every signal for one pair. Nothing is averaged or promoted."""
    findings = list(findings)
    classes = dict(evidence_classes or {})
    name = dict(names or {})
    missing = sorted({f.rule_id for f in findings} - set(classes))
    if missing:
        # Never defaulted: a rule whose evidence_class is unknown could be
        # capped wrongly in either direction.
        raise ValueError(f"evidence_class not supplied for rule(s) {missing}")

    claims: list[Claim] = []
    notes: list[str] = []

    is_documented = documented is not None and documented.status == "documented"
    if is_documented:
        claims.append(_documented_claim(documented))
    elif documented is not None and documented.status == "partial":
        claims.append(Claim(text=documented.description or "Documented for an ingredient pair.",
                            mechanism=None, tier=1, confidence_band=confidence_band(1),
                            provenance=list(documented.provenance)))
    elif documented is not None and documented.status in ("not_documented", "unavailable"):
        notes.append(phrases.no_record(documented.sources_searched))

    # Partition BEFORE building claims: a sub-threshold finding supports no
    # claim and takes no part in disagreements, but is never dropped.
    weak = [below_rule_threshold(f.weakest_premise_kind, f.min_premise_confidence)
            for f in findings]
    sub_threshold = [f for f, w in zip(findings, weak) if w]
    findings = [f for f, w in zip(findings, weak) if not w]
    intended = [e for e in intended if e.pair_key == tuple(pair_key)]
    for f in findings:
        claims.append(_finding_claim(f, classes[f.rule_id], name, intended_for(f, intended)))
    rule_notes, tier4_basis = _rule_notes(findings, sub_threshold, premises_incomplete, name)
    notes += rule_notes

    abstained_model = False
    if prediction is not None:
        if prediction.label == "abstained" or not prediction.in_applicability_domain:
            notes.append(phrases.OUTSIDE_DOMAIN)
            abstained_model = True
        elif prediction.label == "potential_interaction" and \
                (prediction.calibrated_probability or 0.0) >= TAU_MODEL:
            # Tier 4 is the MODEL-ONLY route: a rule finding outranks it, and
            # the model never adds to a tier it did not earn alone.
            if not findings:
                claims.append(_model_claim(prediction, tier4_basis))
        else:
            notes.append(phrases.BELOW_THRESHOLD)

    # Strongest evidence first, stably: a reader must not have to scan for the
    # best-supported claim, and ordering by tier is not the same as ranking
    # claims against each other (nothing is promoted or merged here).
    claims.sort(key=lambda c: c.tier)

    disagreements = _disagreements(findings, classes, prediction, name)

    if disagreements:
        status = "requires_review"
    elif is_documented or (documented is not None and documented.status == "partial"):
        status = "documented"
    elif claims:
        status = "predicted"
    elif documented is not None and documented.status == "not_documented" \
            and not abstained_model:
        # Both drugs were covered by a source and the properties were read:
        # assessed, nothing found.
        status = "inconclusive"
    else:
        status = "insufficient_information"

    return ReconciledPair(pair_key=pair_key, claims=claims, disagreements=disagreements,
                          notes=notes, overall_status=status, abstained=not claims)
