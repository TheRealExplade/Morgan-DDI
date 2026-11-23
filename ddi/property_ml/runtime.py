"""Read-only inference for the separately versioned experimental P1 artifact."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from typing import Iterable

import joblib
import numpy as np
from threadpoolctl import threadpool_limits

from ddi import phrases
from ddi.contracts.records import Drug, DrugProperties, PropertyClaim, Provenance
from ddi.data.chem.features import (REPRESENTATION_VERSION, featurizable, feature_smiles,
                                    representation_from_smiles)
from ddi.models.domain import tanimoto_matrix
from ddi.reasoning.engine import _claim_rank
from ddi.report.tiering import TAU_RULE


def logit(prob):
    p = np.clip(prob, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p)).reshape(-1, 1)


class Predictor:
    def __init__(self, artifact: dict):
        if artifact["features"]["version"] != REPRESENTATION_VERSION:
            raise ValueError(f"Artifact requires {artifact['features']['version']}, "
                             f"this runtime has {REPRESENTATION_VERSION}")
        self.artifact = artifact
        self.endpoint = artifact["endpoint"]
        self.seen = set(artifact["seen_skeletons"])
        # Single-threaded serving avoids worker IPC and makes score replay stable.
        estimator = artifact["estimator"]
        if hasattr(estimator, "n_jobs"):
            estimator.set_params(n_jobs=1)
        self._scored: dict[str, dict] = {}

    def context(self, drug: Drug, status: str, **extra) -> dict:
        return {"drug_key": drug.drug_key, "drug": drug.canonical_name, "status": status,
                "property": self.endpoint["model_property"], "field": self.endpoint["field"],
                "target": self.endpoint["target_id"],
                "ic50_cutoff_nm": self.endpoint["cutoff_nm"],
                "model_version": self.artifact["version"], "as_of": self.artifact["as_of"],
                "training_source": f"ChEMBL:{self.endpoint['target_id']}",
                "probability": None, "max_train_tanimoto": None, "in_domain": None,
                "domain_floor": self.artifact["min_tanimoto"],
                "threshold": self.artifact["threshold"], **extra}

    def assess(self, drugs: Iterable[Drug], store) -> list[dict]:
        drugs = list(drugs)
        pending = {}
        for d in drugs:
            if d.drug_key in self._scored:
                continue
            if not featurizable(d):
                self._scored[d.drug_key] = self.context(d, "no_structure", phrase=phrases.OUTSIDE_DOMAIN)
                continue
            if d.inchikey_skeleton in self.seen:
                self._scored[d.drug_key] = self.context(d, "seen_in_curated_export")
                continue
            cached = store.get_representation(d.inchikey, REPRESENTATION_VERSION)
            rep = cached or representation_from_smiles(d.drug_key, feature_smiles(d))
            pending[d.drug_key] = (d, rep.ecfp4_bits)
        if pending:
            entries = list(pending.values())
            x = np.asarray([bits for _, bits in entries], dtype=np.uint8)
            with threadpool_limits(limits=4, user_api="blas"):
                sim = tanimoto_matrix(x, self.artifact["reference"]).max(axis=1)
            keep = (sim >= self.artifact["min_tanimoto"]) & (sim < self.artifact["near_duplicate_tanimoto"])
            scores = np.full(len(x), np.nan)
            if keep.any():
                raw = self.artifact["estimator"].predict_proba(x[keep])[:, 1]
                scores[keep] = self.artifact["calibrator"].predict_proba(logit(raw))[:, 1]
            for i, (drug, _) in enumerate(entries):
                prediction = self._assessed_score(drug, float(sim[i]), float(scores[i]) if keep[i] else None)
                self._scored[drug.drug_key] = prediction
        return [self._scored[d.drug_key] for d in drugs]

    def _assessed_score(self, drug: Drug, similarity: float, probability: float | None) -> dict:
        details = {"max_train_tanimoto": similarity, "probability": probability,
                   "in_domain": probability is not None}
        if probability is None:
            if similarity >= self.artifact["near_duplicate_tanimoto"]:
                return self.context(drug, "near_training_duplicate", **details)
            return self.context(drug, "outside_domain", phrase=phrases.OUTSIDE_DOMAIN, **details)
        limit = self.artifact["threshold"]
        if limit is None or not self.artifact["eligible_for_rule_hypotheses"]:
            return self.context(drug, "experimental_only", **details)
        if probability < max(limit, TAU_RULE):
            return self.context(drug, "below_threshold", phrase=phrases.BELOW_THRESHOLD, **details)
        return self.context(drug, "accepted", **details)

    def claim(self, assessment: dict) -> PropertyClaim | None:
        if assessment["status"] != "accepted":
            return None
        return PropertyClaim(field=self.endpoint["field"], value=self.endpoint["rule_value"],
                             strength="unknown", provenance=Provenance(
            kind="predicted", source=f"model:{self.artifact['version']}:ChEMBL:{self.endpoint['target_id']}",
            confidence=assessment["probability"], as_of=date.fromisoformat(self.artifact["as_of"]),
            model_version=self.artifact["version"]))

    def retrieved_inhibitor(self, props: DrugProperties):
        return any(c.field == self.endpoint["field"] and c.value == self.endpoint["rule_value"]
                   and c.provenance.kind == "retrieved" for c in props.claims)

    def independent_substrate(self, props: DrugProperties):
        candidates = [c for c in props.claims
                      if c.field == "cyp_substrate" and c.value == self.endpoint["rule_value"]]
        chosen = min(candidates, key=_claim_rank, default=None)
        return bool(chosen and chosen.provenance.kind == "retrieved" and not chosen.needs_review
                    and chosen.provenance.source.startswith("FDA:"))

    def rule_inputs(self, doc_status, drugs, properties, store):
        """Choose eligible missing inputs and add only an accepted experimental premise."""
        if doc_status not in {"not_documented", "unavailable"}:
            return properties, []
        out = list(properties)
        assessments = []
        for i, (d, own) in enumerate(zip(drugs, properties, strict=True)):
            if self.retrieved_inhibitor(own):
                assessments.append(self.context(d, "retrieved_property"))
                continue
            if not self.independent_substrate(properties[1 - i]):
                assessments.append(self.context(d, "missing_independent_substrate"))
                continue
            assessment = self.assess([d], store)[0]
            assessments.append(assessment)
            claim = self.claim(assessment)
            if claim is not None:
                out[i] = own.model_copy(update={"claims": [*own.claims, claim]})
        return out, assessments


def load(path: Path) -> Predictor:
    """Load trusted model artifacts produced locally by the training command."""
    return Predictor(joblib.load(path))


def from_env():
    path = os.environ.get("DDI_PROPERTY_MODEL")
    return load(Path(path)) if path else None


def assessment_lines(assessments) -> list[str]:
    statuses = {"retrieved_property": "Retrieved inhibitor evidence took priority.",
                "missing_independent_substrate": "The partner lacks an independently retrieved FDA substrate premise.",
                "seen_in_curated_export": "The molecular connectivity occurs in the curated activity export.",
                "near_training_duplicate": "The fingerprint lies in the near-duplicate region reserved from evaluation.",
                "experimental_only": "The model is available for inspection. The release gate withheld mechanistic emission.",
                "accepted": "Accepted as an ungraded experimental premise."}
    lines = []
    for row in assessments:
        detail = row.get("phrase") or statuses[row["status"]]
        if row["probability"] is not None:
            detail += (f" Calibrated property probability {row['probability']:.4f}. "
                       f"Nearest training Tanimoto {row['max_train_tanimoto']:.4f}.")
        lines.append(f"P1 {row['drug']} · {row['property']} (IC50 ≤ {row['ic50_cutoff_nm']:g} nM). "
                     f"{detail} [{row['model_version']}; {row['training_source']}; as of {row['as_of']}]")
    if assessments:
        lines.append("P1 measures a laboratory endpoint. Clinical interaction probability and severity remain unvalidated.")
    return lines
