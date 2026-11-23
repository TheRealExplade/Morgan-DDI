"""Read-only drug identity, class scoring and deterministic group hypotheses."""

from __future__ import annotations

import json
import os
from collections import Counter
from functools import cache
from itertools import combinations
from pathlib import Path

import joblib
import numpy as np
from scipy.sparse import csr_matrix, hstack

from ddi import cli, phrases
from ddi.data.cache import NetworkDisabled
from ddi.data.chem.features import REPRESENTATION_VERSION, feature_smiles, featurizable, representation_from_smiles
from ddi.data.interactions import lookup
from ddi.data.registry import default_registry
from ddi.property_ml.runtime import load as load_p1
from ddi.property_ml.study import load_study, read_only_store
from ddi.reasoning.engine import fire
from ddi.report.sections import _templates

from . import gate as gate_mod
from .data import CLASSES
from .fit import FLOOR, NEAR, bit_vector, calibrated, closest

RULEBOOK = Path("config/drug_group_rules.v1.json")
ANCHORS = Path("config/drug_group_anchors.v1.json")
P1 = Path("models/p1-chembl-cyp3a4-v1/model.joblib")


def rules_for(a, b, rules, *, predicted_only=False):
    found = []
    for rule in rules:
        left, right = rule["groups"]
        direct = a.get(left), b.get(right)
        reverse = b.get(left), a.get(right)
        for x, y in (direct, reverse) if left != right else (direct,):
            if x is None or y is None or (predicted_only and "predicted" not in {x["kind"], y["kind"]}):
                continue
            found.append({**rule, "premises": [x, y],
                          "both_predicted": x["kind"] == y["kind"] == "predicted"})
    return found


def case_keys(drugs):
    return list(combinations(sorted(drugs), 2))


def representation(drug, store):
    return store.get_representation(drug.inchikey, REPRESENTATION_VERSION) or representation_from_smiles(
        drug.drug_key, feature_smiles(drug))


class Study:
    def __init__(self, db, model, gate=None):
        """`gate=None` is the v1 mode and is unchanged. A Gate enables the filtered mode."""
        self.gate = gate
        os.environ["DDI_OFFLINE"] = "1"
        self.store = read_only_store(db)
        self.services = cli.Services(self.store, default_registry())
        self.artifact = joblib.load(model)
        if self.artifact["representation"] != REPRESENTATION_VERSION:
            raise ValueError("Incompatible feature representation")
        self.version = self.artifact["version"]
        self.seen = set(self.artifact["seen"])
        self.rules = json.loads(RULEBOOK.read_bytes())["rules"]
        self.anchors = json.loads(ANCHORS.read_bytes())
        self.references = {k: [bit_vector(b) for b in meta["train_bits"]]
                           for k, meta in self.artifact["models"].items()}

    @cache
    def scores(self, key):
        d = self.services.drug(key)
        if d is None or d.identity_status != "verified" or not featurizable(d):
            return {}, "unresolved_or_no_structure"
        if d.inchikey_skeleton in self.seen:
            return {}, "seen_in_development"
        rep = representation(d, self.store)
        fps = np.asarray([rep.ecfp4_bits], dtype=np.float32)
        ref = bit_vector(fps[0])
        desc = np.asarray([[rep.descriptors[k] for k in self.artifact["descriptors"]]], dtype=np.float32)
        combined = hstack((csr_matrix(fps), csr_matrix(desc)), format="csr")
        rows = {}
        for k, meta in self.artifact["models"].items():
            similarity = closest(ref, self.references[k])
            domain = FLOOR <= similarity < NEAR
            x = combined if meta["family"] == "combined" else fps
            probability = float(calibrated(meta["model"], meta["calibrator"], x)[0]) if domain else None
            threshold = meta["threshold"]
            if not domain:
                status = "outside_domain"
            elif not meta["gate"] or threshold is None:
                status = "release_gate_withheld"
            elif probability < threshold:
                status = "below_threshold"
            else:
                status = "accepted"
            rows[k] = {"kind": "predicted", "drug_key": key, "name": d.canonical_name, "group": k,
                       "probability": probability, "similarity": similarity, "status": status,
                       "model": self.version, "threshold": threshold, "training_target": CLASSES[k][0],
                       "source": self.artifact["dataset_sha256"]}
        return rows, "scored"

    def evidence(self, drug, props=None):
        reported, assay = {}, self.artifact["known_labels"].get(drug.inchikey, {})
        for c in (props.claims if props is not None else self.store.get_claims(drug.drug_key)):
            if c.field == "pd_flag" and c.value == "anticoagulant" and c.provenance.kind == "retrieved":
                reported["anticoagulant"] = {"kind": "retrieved", "drug_key": drug.drug_key,
                    "name": drug.canonical_name, "group": "anticoagulant",
                    "source": c.provenance.source, "as_of": str(c.provenance.as_of or "")}
        if anchor := self.anchors.get(drug.inchikey):
            reported[anchor["group"]] = {**anchor, "kind": "retrieved", "drug_key": drug.drug_key,
                                         "name": drug.canonical_name}
        for k, label in assay.items():
            if label == 1:
                reported[k] = {"kind": "retrieved", "drug_key": drug.drug_key, "name": drug.canonical_name,
                               "group": k, "source": f"ChEMBL:{CLASSES[k][0]}", "as_of": "ChEMBL v37",
                               "evidence": self.artifact["assay_provenance"].get(drug.inchikey, {}).get(k)}
        predictions, status = self.scores(drug.drug_key)
        active = {k: r for k, r in predictions.items() if r["status"] == "accepted"} | reported
        if self.gate is None:
            return reported, predictions, active, status, {}
        eligible, uncertain, excluded, decisions = self.gate.partition(active)
        # Only eligible premises reach rule matching. Uncertain and excluded stay reported.
        return reported, predictions, eligible, status, {
            "decisions": decisions, "uncertain": uncertain, "excluded": excluded}

    def demo(self, names):
        resolved, refused = {}, []
        for name in names:
            try:
                drug = self.services.resolve(name)
            except NetworkDisabled:
                refused.append({"input": name, "status": "identity_missing_from_offline_sources"})
                continue
            if drug.identity_status != "verified":
                refused.append({"input": name, "status": drug.identity_status})
                continue
            resolved.setdefault(drug.drug_key, drug)
        assessments = {k: self.evidence(d) for k, d in resolved.items()}
        pairs = []
        for a, b in case_keys(resolved):
            drugs = [resolved[a], resolved[b]]
            record = lookup((a, b), store=self.store)
            findings = rules_for(assessments[a][2], assessments[b][2], self.rules)
            pair = {"names": [d.canonical_name for d in drugs], "pair_key": [a, b],
                    "documented_status": record.status,
                    "documented_source": [p.model_dump(mode="json") for p in record.provenance],
                    "sources_searched": record.sources_searched, "candidates": findings,
                    "status": "candidate" if findings else "insufficient_evidence_for_group_mechanism"}
            if self.gate is not None:
                pair["rule_scope"] = [self.gate.rule_scope(f) for f in findings]
                # What the gate stopped from reaching rule matching for this pair, and what it
                # kept but flagged. A withheld premise is reported, never silently dropped.
                blocked = {k: v for side in (a, b) for k, v in assessments[side][4]["excluded"].items()}
                review = {k: v for side in (a, b) for k, v in assessments[side][4]["uncertain"].items()}
                withheld = rules_for({**assessments[a][2], **assessments[a][4]["excluded"],
                                      **assessments[a][4]["uncertain"]},
                                     {**assessments[b][2], **assessments[b][4]["excluded"],
                                      **assessments[b][4]["uncertain"]}, self.rules)
                pair["gate"] = {
                    # Lists, not tuples, so in-process output matches the JSON round-trip.
                    "excluded_premises": sorted([v["name"], k] for k, v in blocked.items()),
                    "uncertain_premises": sorted([v["name"], k] for k, v in review.items()),
                    "candidates_withheld_by_gate": len(withheld) - len(findings),
                    "note": "A withheld candidate records that this mode did not use the "
                            "premise. It states nothing about the pair's pharmacology.",
                }

            pairs.append(pair)
        out = {"research_only": True, "model_version": self.version,
               "mode": "filtered" if self.gate is not None else "v1_unfiltered",
               "statement": "The probabilities estimate laboratory group membership. Clinical interaction probabilities and severity are unvalidated.",
               "drugs": [{"name": d.canonical_name, "inchikey": d.inchikey, "smiles": d.smiles_std,
                          "status": assessments[k][3], "retrieved": assessments[k][0],
                          "predictions": assessments[k][1],
                          **({"gate": assessments[k][4]["decisions"]} if self.gate is not None else {})}
                         for k, d in resolved.items()],
               "unresolved_inputs": refused, "distinct_resolved_drugs": len(resolved), "pairs": pairs}
        phrases.assert_no_forbidden(json.dumps(out))
        return out

    def coverage(self, db, p1_path=P1):
        drugs, props, docs, index = load_study(self.store)
        available = {k: d for k, d in drugs.items() if featurizable(d)}
        p1 = load_p1(p1_path)
        covers = {k: self.evidence(available[k], props[k]) for k in available}
        p1_predictions = {r["drug_key"]: c for r in p1.assess(
            [d for k, d in available.items() if not p1.retrieved_inhibitor(props[k])], self.store)
            if (c := p1.claim(r)) is not None}
        retrieved_sub = {k for k in available if p1.independent_substrate(props[k])}
        amended = {k: props[k].model_copy(update={"claims": [*props[k].claims, claim]})
                   for k, claim in p1_predictions.items()}
        templates = [t for t in _templates() if t.can_fire]
        buckets = Counter()
        cases, prop_counts = [], Counter()
        active = {k: details[2] for k, details in covers.items()}
        for a, b in combinations(sorted(available), 2):
            if (a, b) in docs:
                buckets["documented_or_partial_excluded"] += 1
                continue
            buckets["eligible_unordered_pairs"] += 1
            buckets["both_DDInter_indexed"] += a in index and b in index
            buckets["both_have_in_domain_group_scores"] += all(any(r["probability"] is not None for r in covers[k][1].values())
                                                              for k in (a, b))
            old = bool(props[a].claims and props[b].claims and fire(props[a], props[b], templates=templates))
            aa, bb = (amended.get(a, props[a]) if b in retrieved_sub else props[a],
                      amended.get(b, props[b]) if a in retrieved_sub else props[b])
            p1_found = old or ((aa is not props[a] or bb is not props[b]) and
                              bool(fire(aa, bb, templates=templates)))
            all_group = rules_for(active[a], active[b], self.rules)
            new = [r for r in all_group if any(p["kind"] == "predicted" for p in r["premises"])]
            independent_add = new and not p1_found and not rules_for(covers[a][0], covers[b][0], self.rules)
            buckets["A_retrieved"] += old
            buckets["B_P1_retrieved"] += p1_found
            buckets["C_all_group"] += bool(all_group)
            buckets["C_group_with_prediction"] += bool(new)
            buckets["D_B_or_group"] += p1_found or bool(all_group)
            buckets["D_B_or_predicted_group"] += p1_found or bool(new)
            buckets["new_prediction_dependent_beyond_B"] += bool(independent_add)
            if independent_add:
                for finding in new:
                    for p in finding["premises"]:
                        if p["kind"] == "predicted":
                            prop_counts[(p["name"], p["group"])] += 1
                cases.append({"names": [drugs[k].canonical_name for k in (a, b)], "pair_key": [a, b],
                              "both_DDInter_indexed": a in index and b in index, "findings": new})
        status = Counter(r["status"] for details in covers.values() for r in details[1].values())
        out = {"verified_small_molecules": len(available), "pairs_screened": len(available) * (len(available) - 1) // 2,
                "mode": "filtered" if self.gate is not None else "v1_unfiltered",
                "coverage": dict(buckets), "class_assessment_status": dict(status),
                "molecule_scoring_status": dict(Counter(x[3] for x in covers.values())),
                "unique_predicted_premises": len(prop_counts),
                "premise_dependence": [{"drug": k[0], "group": k[1], "findings": n}
                                       for k, n in prop_counts.most_common()],
                "new_candidates": cases, "pair_level_precision": None,
                "pair_validation_status": "Separate independent pair-level endpoints required"}
        if self.gate is not None:
            decisions = [d for details in covers.values() for d in details[4]["decisions"].values()]
            out["gate"] = {
                "policy": self.gate.policy["version"],
                "premise_level": gate_mod.summarise(decisions),
                "premises_excluded_by_check": dict(Counter(
                    h["check"] for d in decisions for h in d["checks"]
                    if h["outcome"] == gate_mod.EXCLUDED)),
                "premises_uncertain_by_check": dict(Counter(
                    h["check"] for d in decisions for h in d["checks"]
                    if h["outcome"] == gate_mod.UNCERTAIN)),
                "molecules_with_an_uncertain_premise": sum(
                    1 for details in covers.values() if details[4]["uncertain"]),
                "molecules_with_an_excluded_premise": sum(
                    1 for details in covers.values() if details[4]["excluded"]),
                "note": "Premise-level counts. A premise can trip several checks, so the "
                        "per-check tallies overlap while the outcome tallies do not. Fewer "
                        "candidates is not evidence of better pair-level precision.",
            }
        return out
