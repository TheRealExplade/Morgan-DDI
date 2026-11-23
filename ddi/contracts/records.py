"""L0 data contracts — the dependency root of the project.

This module imports nothing from ``ddi.*``. Everything else imports it.

The records below are transcribed from CLAUDE.md. Three of the project's four
invariants are enforced here, in code:

1. ``pair_key`` is always sorted. Every model that carries one sorts it at
   construction, so ("b", "a") and ("a", "b") are the same record.
3. Only X1 (the reconciler) assigns ``tier``. ``Claim.tier`` has no default and
   must be passed explicitly. No retrieval or prediction module may construct a
   ``Claim``; only the reconciler may set ``tier``.
4. ``Provenance.confidence`` is set if and only if ``kind == "predicted"``.
5. A ``dk_unresolved_`` key never enters an analysed ``pair_key``.
   ``PairPrediction`` and ``ReconciledPair`` reject one outright;
   ``DocumentedInteraction`` accepts one only with status
   ``"identity_unresolved"``, the record that says the pair was not analysed.

``Drug`` is also checked for coherence: ``ingredients`` iff mixture,
``candidates`` whenever ambiguous, and an unresolved key is never verified.

Invariant 2 (``coverage: "none"`` never means absence) is a reading rule for
consumers of ``DrugProperties`` and cannot be enforced by a validator.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, field_validator, model_validator

MechanismCode = Literal[
    "cyp_inhibition", "cyp_induction", "transporter_inhibition",
    "absorption", "protein_binding", "renal_excretion",
    "pd_additive", "pd_antagonism", "other_unknown",
]


UNRESOLVED_PREFIX = "dk_unresolved_"


def _sorted_pair(v: tuple[str, str]) -> tuple[str, str]:
    a, b = v
    return (a, b) if a <= b else (b, a)


def _analysable_pair(v: tuple[str, str]) -> tuple[str, str]:
    """Invariant 5: an unresolved drug never enters an analysed pair. The
    pipeline stops and asks instead."""
    v = _sorted_pair(v)
    if any(k.startswith(UNRESOLVED_PREFIX) for k in v):
        raise ValueError(f"{UNRESOLVED_PREFIX} key in an analysed pair_key: {v}")
    return v


class Provenance(BaseModel):
    kind: Literal["retrieved", "predicted", "inferred"]
    source: str            # "FDA:cyp_table" | "DDInter" | "Stockley2010:T1.3"
                           # | "model:p1-v1" | "rule:R-001"
    confidence: float | None = None    # set iff kind == "predicted"
    as_of: date | None = None
    model_version: str | None = None

    @model_validator(mode="after")
    def _confidence_iff_predicted(self) -> Provenance:
        # Invariant 4. This is what keeps retrieved and predicted evidence
        # distinguishable downstream.
        if self.kind == "predicted" and self.confidence is None:
            raise ValueError("predicted provenance must carry a confidence")
        if self.kind != "predicted" and self.confidence is not None:
            raise ValueError(
                f"{self.kind} provenance must not carry a confidence"
            )
        return self


class Drug(BaseModel):
    drug_key: str          # "dk_<full inchikey>" or "dk_rx_<rxcui>" if no structure
    canonical_name: str
    rxcui: str | None; pubchem_cid: int | None; chembl_id: str | None
    smiles_raw: str | None             # as the source returned it (PubChem)
    smiles_std: str | None             # standardize(smiles_raw); drug_key and
    inchikey: str | None               # inchikey are derived from THIS
    inchikey_skeleton: str | None      # first 14 chars — connectivity only.
                                       # Used ONLY for split grouping, so that
                                       # stereoisomers cannot straddle a split.
                                       # NEVER as identity: esomeprazole and
                                       # omeprazole share a skeleton and differ
                                       # pharmacologically.
    modality: Literal["small_molecule", "biologic", "mixture", "unknown"]
    identity_status: Literal["verified", "ambiguous", "unresolved"]
    structure_status: Literal["available", "unavailable", "not_applicable"]

    ingredients: list[str] = []     # drug_keys of constituents.
                                    # Non-empty iff modality == "mixture".
                                    # Each ingredient persisted as its own Drug.
    candidates: list[str] = []      # when identity_status == "ambiguous":
                                    # the rivals we refused to choose between.

    provenance: list[Provenance]

    @model_validator(mode="after")
    def _identity_coherent(self) -> Drug:
        if (self.modality == "mixture") != bool(self.ingredients):
            raise ValueError("ingredients are set iff modality is 'mixture'")
        if self.identity_status == "ambiguous" and not self.candidates:
            raise ValueError("ambiguous must list the candidates it refused")
        if self.drug_key.startswith(UNRESOLVED_PREFIX) \
                and self.identity_status == "verified":
            raise ValueError("an unresolved key can never be verified")
        return self


class Representation(BaseModel):
    drug_key: str
    ecfp4_bits: list[int]              # 1024
    ecfp4_counts: list[int]            # 1024, hashed counts (same folding)
    fcfp4_bits: list[int]              # 1024, pharmacophoric
    descriptors: dict[str, float]
    standardizer_version: str


class PropertyClaim(BaseModel):
    field: Literal[
        "cyp_substrate", "cyp_inhibitor", "cyp_inducer",
        "transporter_substrate", "transporter_inhibitor",
        "pd_flag",   # anticoagulant | antiplatelet | qt_prolonging | serotonergic
                     # | cns_depressant | hyperkalaemic | nephrotoxic
        "target", "moa",
    ]
    value: str
    # WITHIN-FIELD SCALE. "strong" means "strong inhibitor" on an inhibitor
    # claim and "sensitive substrate" on a substrate claim: inhibition potency
    # and metabolic dependence are different quantities that happen to share
    # these four words. Never compare, min() or rank strengths across two
    # different `field`s — see `ddi.data.properties.weakest_strength`, which
    # refuses to.
    strength: Literal["strong", "moderate", "weak", "unknown"] = "unknown"
    # Set when the sources this claim was built from disagreed on the grade
    # and one was kept. Verbatim rival wording, so X2 can say so wherever a
    # rule fires on this claim instead of burying it in an ingest log.
    grade_conflict: str | None = None
    provenance: Provenance
    # Curated-source annotations (added 2026-11-23 for the Stockley ch.1 ingest).
    # needs_review: the row awaits expert sign-off. It never changes a tier; X2
    #   says so wherever a finding rests on such a claim.
    # parent_class: the source's class heading the drug was listed under
    #   ("Azoles"), kept so a future class-level rule can bind on it. Never used
    #   to extend a claim to a class member the source did not list.
    # probe_substrate: the source footnotes this drug as a preferred in vivo
    #   probe substrate for the enzyme. Substrate claims only.
    needs_review: bool = False
    parent_class: str | None = None
    probe_substrate: bool = False

    @model_validator(mode="after")
    def _probe_only_on_substrates(self) -> "PropertyClaim":
        if self.probe_substrate and self.field != "cyp_substrate":
            raise ValueError("probe_substrate is meaningful on cyp_substrate claims only")
        return self


class DrugProperties(BaseModel):
    drug_key: str
    claims: list[PropertyClaim]
    coverage: dict[str, Literal["complete", "partial", "none"]]
    masked_fields: list[str] = []      # set during cold-start eval runs only


class DocumentedInteraction(BaseModel):
    pair_key: tuple[str, str]
    status: Literal["documented", "not_documented", "partial",
                    "unavailable", "identity_unresolved"]
    description: str | None
    mechanism_text: str | None
    severity_text: str | None          # verbatim from source; NEVER modelled
    management_text: str | None        # verbatim from source
    sources_searched: list[str]        # makes not_documented meaningful
    provenance: list[Provenance]

    sort_pair_key = field_validator("pair_key")(_sorted_pair)

    @model_validator(mode="after")
    def _unresolved_only_as_stop(self) -> DocumentedInteraction:
        # The one place an unresolved key may appear: the record that says
        # "identity unresolved, not analysed".
        if any(k.startswith(UNRESOLVED_PREFIX) for k in self.pair_key) \
                and self.status != "identity_unresolved":
            raise ValueError(f"{UNRESOLVED_PREFIX} key requires status 'identity_unresolved'")
        return self


class Premise(BaseModel):
    statement: str
    claim: PropertyClaim               # carries its own provenance


class RuleFinding(BaseModel):
    rule_id: str
    mechanism: MechanismCode
    perpetrator: str                   # findings are DIRECTIONAL
    victim: str
    direction: str | None
    premises: list[Premise]
    citation: str                      # real page refs, never placeholders
    exceptions: list[str]
    weakest_premise_kind: Literal["retrieved", "predicted"]
    min_premise_confidence: float | None


class PairPrediction(BaseModel):
    pair_key: tuple[str, str]          # sorted; the model is SYMMETRIC
    label: Literal["potential_interaction", "no_positive_signal", "abstained"]
    calibrated_probability: float | None
    in_applicability_domain: bool
    max_train_tanimoto: float
    model_version: str

    sort_pair_key = field_validator("pair_key")(_analysable_pair)


class IntendedCoadministration(BaseModel):
    """CURATED: two drugs deliberately co-administered, where one specific
    interaction between them is the therapeutic point (pharmacokinetic
    boosting — cobicistat raising darunavir exposure through CYP3A).

    Never inferred by code: each entry comes from data/curated/ with retrieved
    provenance for its citation. It ANNOTATES a rule finding; it never
    suppresses one and never changes a tier. Scoped, not blanket: only a
    finding whose perpetrator is ``enhancer``, whose mechanism is
    ``mechanism`` and (if ``target`` is set) whose binding names ``target``
    is the intended effect. Every other finding on the same pair stays a risk.
    """
    pair_key: tuple[str, str]
    enhancer: str                      # drug_key whose action is the point
    mechanism: MechanismCode
    target: str | None = None          # e.g. "CYP3A"; None = any binding
    rationale: str
    provenance: list[Provenance]

    sort_pair_key = field_validator("pair_key")(_analysable_pair)

    @model_validator(mode="after")
    def _scoped_and_cited(self) -> IntendedCoadministration:
        if self.enhancer not in self.pair_key:
            raise ValueError("enhancer must be one of the pair")
        if not self.provenance or any(p.kind != "retrieved" for p in self.provenance):
            raise ValueError("an intended co-administration needs retrieved provenance "
                             "(a citation), never a predicted or inferred one")
        return self


class Claim(BaseModel):
    text: str
    mechanism: MechanismCode | None
    tier: Literal[1, 2, 3, 4]          # NO default. Only X1 may set this.
    confidence_band: Literal["high", "moderate", "low", "insufficient"]
    provenance: list[Provenance]
    # Set by X1 on rule claims only: "risk" by default, "intended_effect" when a
    # curated IntendedCoadministration covers the finding. None on documented
    # and model claims, which carry their source's own framing. Framing never
    # changes the tier: the mechanism is just as well supported either way.
    framing: Literal["risk", "intended_effect"] | None = None


class ReconciledPair(BaseModel):
    pair_key: tuple[str, str]
    claims: list[Claim]
    disagreements: list[str]
    # Why a route produced no claim, in the permitted phrasings (ddi.phrases).
    # X1 is the only module that knows which routes were tried and why each
    # stayed silent, and X2 must render that rather than leaving a gap, so it
    # travels on the record instead of being recomputed downstream.
    notes: list[str] = []
    overall_status: Literal[
        "documented", "predicted", "requires_review",
        "inconclusive", "insufficient_information",
    ]
    abstained: bool

    sort_pair_key = field_validator("pair_key")(_analysable_pair)
