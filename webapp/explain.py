"""Project the frozen runtime's inputs and decisions into the local workbench."""

from __future__ import annotations

from itertools import combinations

from ddi.contracts.records import DrugProperties
from ddi.data.properties import properties
from ddi.reasoning.engine import _candidates, _match_premises, load_blocked
from ddi.report.sections import _templates
from ddi.report.tiering import assign_tier

from .adapters.baseline import rules_record
from .adapters.groups import drug_entry


def similarities(drugs) -> list[dict]:
    bits = {drug.drug_key: set(drug.fingerprint["set_bit_indices"])
            for drug in drugs if drug.resolved and drug.fingerprint}
    return [
        {"pair_key": sorted((a, b)), "tanimoto": len(bits[a] & bits[b]) / len(bits[a] | bits[b])}
        for a, b in combinations(bits, 2) if bits[a] | bits[b]
    ]


def r2_audit(pair, store) -> list[dict]:
    original = {"sections": pair.baseline_sections}
    record = rules_record(original)
    props = [DrugProperties.model_validate(item) for item in record.get("rule_inputs", [])]
    by_drug = {p.drug_key: p.claims for p in props}
    for key in pair.pair_key:
        if key not in by_drug:
            by_drug[key] = properties(key, store=store).claims
    audit = []
    for rule in _templates():
        spec = [
            {"role": p.var_drug, "field": p.field, "value": p.const,
             "binding": p.var_value, "minimum_strength": rule.requires_strength.get(i)}
            for i, p in enumerate(rule.premises)
        ]
        reason = rule.draft_reason or rule.closed_reason
        if rule.rule_id == "R-900":
            reason = "The ATC experiment did not establish an independent class-level signal."
        row = {"id": rule.rule_id, "mechanism": rule.mechanism, "status": rule.status,
               "source": rule.citation, "spec": spec, "direction": rule.direction,
               "limitations": list(rule.exceptions),
               "reason": reason, "directions": []}
        if rule.can_fire and len(pair.pair_key) == 2:
            a, b = pair.pair_key
            for assignment in ({"A": a, "B": b}, {"A": b, "B": a}):
                available = [
                    _candidates(p, by_drug[assignment[p.var_drug]], rule.requires_strength.get(i))
                    for i, p in enumerate(rule.premises)
                ]
                complete = _match_premises(rule, by_drug, assignment)
                observed = [f for f in pair.r2_findings if f["rule_id"] == rule.rule_id
                            and f["perpetrator"] == assignment[rule.perpetrator]]
                tiers = {assign_tier(
                    "rule", premise_kind=f["weakest_premise_kind"],
                    evidence_class=rule.evidence_class, min_confidence=f["min_premise_confidence"])
                    for f in observed}
                row["directions"].append({
                    "assignment": assignment, "complete_bindings": len(complete),
                    "outcome": "emitted" if tiers - {None} else "matched" if complete else
                               "partial" if any(available) else "unmatched",
                    "tiers": sorted(tiers - {None}),
                    "available": [[c.model_dump(mode="json") for c in items] for items in available],
                })
        audit.append(row)
    audit.extend({"id": item.get("rule_id") or item.get("id"), "status": "blocked",
                  "reason": item.get("reason") or item.get("blocked_reason"), "details": item,
                  "directions": []} for item in load_blocked())
    return audit


def group_audit(pair, document: dict) -> list[dict]:
    sides = [drug_entry(document["filtered"], key) or {} for key in pair.pair_key]
    if len(sides) != 2:
        return []
    live_ids = {row["id"] for row in pair.group_candidates}
    plain_ids = {row["id"] for row in pair.group_candidates_v1}
    results = []
    for rule in document["rules"]["rules"]:
        left, right = rule["groups"]
        combinations_to_check = [(left, right)] if left == right else [(left, right), (right, left)]
        directions = []
        for targets in combinations_to_check:
            premises = []
            for key, side, tag in zip(pair.pair_key, sides, targets, strict=True):
                retrieved = side.get("retrieved", {}).get(tag)
                prediction = side.get("predictions", {}).get(tag)
                gate = side.get("gate", {}).get(tag)
                premises.append({
                    "drug_key": key, "group": tag, "retrieved": retrieved, "prediction": prediction,
                    "gate": gate, "active_v1": bool(retrieved or
                                                 prediction and prediction["status"] == "accepted"),
                })
            directions.append(premises)
        rule_id = rule["id"]
        outcome = ("eligible" if rule_id in live_ids else "withheld" if rule_id in plain_ids else
                   "partial" if any(p["active_v1"] for sides in directions for p in sides) else "unmatched")
        results.append({**rule, "outcome": outcome, "premises_by_direction": directions})
    return results
