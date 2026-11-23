"""The unified research presentation schema.

A presentation layer over existing subsystem outputs. It never computes a new score, never
averages subsystems, and never turns a missing output into a negative result. Each subsystem's
raw document is carried through verbatim under `raw` so the page can show exactly what the
original implementation said.

The one rule that matters: **evidence kind is preserved everywhere.** A claim is retrieved,
measured, predicted, rule-derived or hypothesis, and those five never blend.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

SCHEMA_VERSION = "unified-ddi-1"

# How a claim came to exist. Rendered with distinct styling and never merged.
RETRIEVED = "retrieved"          # read from a source document
MEASURED = "measured"            # an experimental assay value from a source
PREDICTED = "predicted"          # an ML model's output
RULE_DERIVED = "rule_derived"    # a deterministic rule over premises
HYPOTHESIS = "hypothesis"        # a candidate that no source confirms for this pair
KINDS = (RETRIEVED, MEASURED, PREDICTED, RULE_DERIVED, HYPOTHESIS)

# Subsystem availability. `unavailable` is a statement about this run, never about pharmacology.
AVAILABLE = "available"
UNAVAILABLE = "unavailable"
EVALUATION_ONLY = "evaluation_only"
DISABLED_FOR_CANDIDATES = "disabled_for_candidate_generation"


@dataclass
class TraceEvent:
    """One recorded pipeline decision. Assembled from what the subsystems reported."""

    step: int
    stage: str
    subsystem: str
    summary: str
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class SubsystemStatus:
    name: str
    version: str | None
    status: str
    role: str
    note: str
    error: str | None = None
    elapsed_s: float | None = None
    artifact: str | None = None


@dataclass
class DrugView:
    """One resolved input, with the molecular processing that actually happened."""

    input_name: str
    resolved: bool
    canonical_name: str | None = None
    drug_key: str | None = None
    inchikey: str | None = None
    smiles_std: str | None = None
    smiles_raw: str | None = None
    modality: str | None = None
    identity_status: str | None = None
    structure_status: str | None = None
    candidates: list[str] = field(default_factory=list)
    identity_sources: list[str] = field(default_factory=list)
    identity_route: str | None = None
    pubchem_cid: int | None = None
    rxcui: str | None = None
    fingerprint: dict[str, Any] | None = None
    structure_png: str | None = None
    descriptors: dict[str, float] = field(default_factory=dict)
    p1: dict[str, Any] | None = None
    p1_diagnostic: dict[str, Any] | None = None
    groups: list[dict[str, Any]] = field(default_factory=list)
    retrieved_claims: list[dict[str, Any]] = field(default_factory=list)
    group_scoring_status: str | None = None
    failure: str | None = None


@dataclass
class PairView:
    """One unordered pair, with every subsystem's contribution kept separate."""

    pair_key: list[str]
    names: list[str]
    documented: dict[str, Any] | None = None
    baseline_sections: list[dict[str, Any]] = field(default_factory=list)
    r2_findings: list[dict[str, Any]] = field(default_factory=list)
    p1_assessments: list[dict[str, Any]] = field(default_factory=list)
    group_candidates: list[dict[str, Any]] = field(default_factory=list)
    group_gate: dict[str, Any] | None = None
    group_candidates_v1: list[dict[str, Any]] = field(default_factory=list)
    p2: dict[str, Any] | None = None
    rule_audit: list[dict[str, Any]] = field(default_factory=list)
    group_rule_audit: list[dict[str, Any]] = field(default_factory=list)
    clinical_pk: dict[str, Any] | None = None
    contradictions: list[dict[str, Any]] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    evidence_classes: list[str] = field(default_factory=list)
    summary: list[str] = field(default_factory=list)
    headline: str = "insufficient_evidence"
    trace: list[TraceEvent] = field(default_factory=list)


@dataclass
class Analysis:
    """The whole response for one Analyze click."""

    request_id: str
    created_utc: str
    schema_version: str = SCHEMA_VERSION
    inputs: list[str] = field(default_factory=list)
    drugs: list[DrugView] = field(default_factory=list)
    pairs: list[PairView] = field(default_factory=list)
    unresolved: list[dict[str, Any]] = field(default_factory=list)
    subsystems: list[SubsystemStatus] = field(default_factory=list)
    counts: dict[str, Any] = field(default_factory=dict)
    notices: list[str] = field(default_factory=list)
    similarities: list[dict[str, Any]] = field(default_factory=list)
    timeline: list[dict[str, Any]] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# Every count the UI shows, with the statement it is actually about. The UI renders these
# labels verbatim so a number can never appear under a claim it does not support.
COUNT_LABELS = {
    "inputs": "drug names entered",
    "resolved": "identities resolved to a verified structure",
    "pairs_total": "unique unordered pairs, N(N−1)/2",
    "documented": "pairs with a retrieved DDInter record",
    "mechanism_retrieved": "pairs with a mechanism from retrieved premises (R2 tier 2)",
    "mechanism_predicted": "pairs with a mechanism needing an ML-predicted premise (R2 tier 3)",
    "group_candidates": "pairs with a group-rule hypothesis that passed the evidence gate",
    "group_withheld": "pairs where the evidence gate withheld a group hypothesis",
    "p2_signal": "pairs above the experimental P2 reporting threshold",
    "insufficient": "pairs where no route produced evidence",
}

NOTICES = (
    "Research prototype — not for clinical use.",
    "No number on this page is an interaction probability, a severity grade or a patient risk. "
    "Model scores are laboratory property predictions for single molecules.",
    "Subsystem scores are never combined into one score. A pair with no mechanism is a gap in "
    "the available evidence, not a finding about its pharmacology.",
)
