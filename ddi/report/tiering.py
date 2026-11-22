"""X1's tier function, alone in its own file.

``assign_tier`` sees ONE signal at a time, by design. It is given no list of
other signals, so there is no code path on which two agreeing signals could
produce a higher tier than either alone. Consensus promotion is prevented by
the signature, not by a rule someone has to remember.

Tiers (CLAUDE.md's four-path table):

1  D2 returned ``documented``.
2  A rule fired, every premise retrieved, ``evidence_class: mechanism``.
3  A rule fired with at least one predicted premise at or above TAU_RULE, OR
   ``evidence_class: group`` whatever the provenance.
4  Model positive at or above TAU_MODEL, in applicability domain, no rule
   supporting a claim.

Anything else returns ``None``: out of domain, incomplete premises, a rule
whose weakest predicted premise is below TAU_RULE, a model below TAU_MODEL,
nothing found. ``None`` is not a weak tier, it is the absence of one, and the
caller renders it with one of the four permitted phrasings.

TWO THRESHOLDS, NOT ONE. They gate different quantities and are never
compared with each other:

* ``TAU_RULE``  — floor on a rule finding's ``min_premise_confidence`` (the
  weakest predicted premise). Below it, the mechanistic structure is there and
  only the confidence is missing: no claim, but a note naming the rule.
* ``TAU_MODEL`` — floor on P2's calibrated probability for a tier-4 claim.
"""

from __future__ import annotations

from typing import Literal

Tier = Literal[1, 2, 3, 4]
Route = Literal["documented", "rule", "model"]

# Floor on the weakest predicted premise of a fully matched rule. Set equal to
# P1's own emission threshold (claims_for, 0.5), but applied here regardless:
# X1 does not trust that every predicted premise came through that filter.
TAU_RULE = 0.5

# P2's reporting threshold. A calibrated probability below this is "below the
# model's reporting threshold" — never "no interaction".
TAU_MODEL = 0.5

GROUP_CAP = 3          # evidence_class: group never exceeds this
BAND: dict[int, str] = {1: "high", 2: "moderate", 3: "low", 4: "low"}


def below_rule_threshold(premise_kind: str, min_confidence: float | None) -> bool:
    """True when a fully matched rule's weakest predicted premise is under TAU_RULE.

    A predicted premise with no confidence breaks invariant 4 upstream; it is
    refused rather than read as passing or failing.
    """
    if premise_kind != "predicted":
        return False
    if min_confidence is None:
        raise ValueError("a predicted premise must carry a confidence (invariant 4)")
    return min_confidence < TAU_RULE


def assign_tier(route: Route, *,
                premise_kind: Literal["retrieved", "predicted"] | None = None,
                evidence_class: Literal["mechanism", "group"] | None = None,
                min_confidence: float | None = None,
                in_domain: bool | None = None,
                positive: bool | None = None) -> Tier | None:
    """The tier for one signal, or ``None`` if it supports no claim."""
    if route == "documented":
        return 1

    if route == "rule":
        if premise_kind is None or evidence_class is None:
            raise ValueError("a rule signal needs premise_kind and evidence_class")
        if evidence_class not in ("mechanism", "group"):
            raise ValueError(f"unknown evidence_class {evidence_class!r}")
        # The threshold comes BEFORE the cap: the cap bounds a claim from
        # above, the threshold decides whether there is a claim at all. A
        # group rule on a sub-threshold premise supports nothing.
        if below_rule_threshold(premise_kind, min_confidence):
            return None
        if evidence_class == "group":
            # Unconditional: shared class membership is weaker than its
            # premises look, because class members can differ in the property
            # the rule depends on. Retrieved premises do not lift it.
            return GROUP_CAP
        return 3 if premise_kind == "predicted" else 2

    if route == "model":
        if in_domain is None or positive is None:
            raise ValueError("a model signal needs in_domain and positive")
        return 4 if (in_domain and positive) else None

    raise ValueError(f"unknown route {route!r}")


def confidence_band(tier: Tier | None) -> str:
    return BAND[tier] if tier is not None else "insufficient"
