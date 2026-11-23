"""The evidence gate for the filtered research inference mode.

Pure and deterministic: every function here is a function of its arguments and the two curated
config files, so each check is individually testable and no decision depends on call order.

Three outcomes, and the distinction between the last two is the point of the module:

  ELIGIBLE  -- may be used to match a group-interaction rule at research level.
  UNCERTAIN -- kept and reported, flagged for review. Unknown exposure lands here, because an
               unstated exposure is a gap in the sources rather than a pharmacological finding.
  EXCLUDED  -- a named criterion removed it from rule matching in this mode. The premise and
               the criterion are both still reported, and the v1 record is untouched.

Nothing here edits a v1 artifact, retrains anything, or moves a threshold.
"""

from __future__ import annotations

import json
from pathlib import Path

ELIGIBLE, UNCERTAIN, EXCLUDED = "eligible", "uncertain", "excluded"
RANK = {ELIGIBLE: 0, UNCERTAIN: 1, EXCLUDED: 2}
POLICY = Path("config/drug_group_gate.v1.json")


class Gate:
    """Applies the curated policy to one premise at a time."""

    def __init__(self, policy_path=POLICY, evidence_path=None):
        self.policy = json.loads(Path(policy_path).read_bytes())
        evidence = Path(evidence_path or self.policy["evidence_file"])
        self.evidence = json.loads(evidence.read_bytes())
        self.checks = {c["id"]: c for c in self.policy["checks"]}
        self.contradicted = {(e["drug"], e["group"]): e
                             for e in self.evidence["contradicted_premises"]}
        self.exposure = {e["drug"]: e for e in self.evidence["exposure_flags"]}
        self.routes = {e["group"]: e for e in self.evidence["premise_route_reliability"]}
        self.excluded_routes = set(self.checks["GATE-3"].get("excluded_routes", ()))
        self.hard_exposure = set(self.checks["GATE-5"]["exposure_categories"])
        self.soft_exposure = set(self.checks["GATE-6"]["exposure_categories"])

    # ---------------------------------------------------------------- individual checks

    def threshold_and_release(self, premise):
        """GATE-1: a predicted premise needs a validated threshold and a passed release gate."""
        if premise["kind"] != "predicted":
            return None
        if premise.get("threshold") is None:
            return self._verdict("GATE-1", EXCLUDED, premise,
                                 "no validated reporting threshold for this class")
        if premise.get("status") == "release_gate_withheld":
            return self._verdict("GATE-1", EXCLUDED, premise, "class did not clear the release gate")
        return None

    def applicability(self, premise):
        """GATE-2: outside the domain there is no probability to reason from."""
        if premise["kind"] != "predicted":
            return None
        if premise.get("status") == "outside_domain" or premise.get("probability") is None:
            return self._verdict("GATE-2", EXCLUDED, premise,
                                 "outside the model's applicability domain")
        if premise.get("status") == "below_threshold":
            return self._verdict("GATE-2", EXCLUDED, premise,
                                 "below the model's reporting threshold")
        if premise.get("status") == "seen_in_development":
            return self._verdict("GATE-2", EXCLUDED, premise,
                                 "connectivity seen during model development")
        return None

    def route_reliability(self, premise):
        """GATE-3: Improvement A. Predicted premises from an unreliable class cannot alert."""
        if premise["kind"] != "predicted" or premise["group"] not in self.excluded_routes:
            return None
        entry = self.routes.get(premise["group"], {})
        return self._verdict("GATE-3", EXCLUDED, premise,
                             "predicted %s premises are withheld from candidate generation in "
                             "this mode" % premise["group"].upper(),
                             basis=entry.get("basis"))

    def contradiction(self, premise):
        """GATE-4: an independent primary measurement that places the compound outside the class."""
        if premise["kind"] != "predicted":
            return None
        entry = self.contradicted.get((premise["name"], premise["group"]))
        if entry is None:
            return None
        return self._verdict("GATE-4", EXCLUDED, premise,
                             "independent assay evidence contradicts the predicted class",
                             basis=entry["basis"], url=entry["url"])

    def exposure_context(self, premise):
        """GATE-5 and GATE-6. Applies to retrieved premises too: it is a fact about the product."""
        entry = self.exposure.get(premise["name"])
        if entry is None:
            return None
        category = entry["category"]
        if category in self.hard_exposure:
            return self._verdict("GATE-5", EXCLUDED, premise,
                                 "no systemic therapeutic dose for a coadministration hypothesis "
                                 "to attach to (%s)" % category,
                                 basis=entry["basis"], url=entry["url"])
        if category in self.soft_exposure:
            return self._verdict("GATE-6", UNCERTAIN, premise,
                                 "route, formulation or systemic exposure is not established "
                                 "(%s)" % category, basis=entry["basis"], url=entry["url"])
        return None

    CHECKS = (threshold_and_release, applicability, route_reliability, contradiction,
              exposure_context)

    # ---------------------------------------------------------------- composition

    def assess(self, premise):
        """Every check that fires, plus the worst outcome among them."""
        hits = [h for check in self.CHECKS if (h := check(self, premise)) is not None]
        outcome = max((h["outcome"] for h in hits), key=lambda o: RANK[o], default=ELIGIBLE)
        return {"drug": premise["name"], "group": premise["group"], "kind": premise["kind"],
                "probability": premise.get("probability"), "outcome": outcome, "checks": hits}

    def partition(self, active):
        """Split a drug's active premises into the three outcomes, keeping every one of them."""
        decisions = {group: self.assess(premise) for group, premise in active.items()}
        eligible = {g: active[g] for g, d in decisions.items() if d["outcome"] == ELIGIBLE}
        uncertain = {g: active[g] for g, d in decisions.items() if d["outcome"] == UNCERTAIN}
        excluded = {g: active[g] for g, d in decisions.items() if d["outcome"] == EXCLUDED}
        return eligible, uncertain, excluded, decisions

    def rule_scope(self, rule):
        """GATE-7: what a matched rule may and may not be presented as."""
        return {"rule_id": rule["id"], "evidence_scope": rule.get("evidence_scope"),
                "pair_level_claim_permitted": False,
                "note": self.checks["GATE-7"]["basis"] if
                rule.get("evidence_scope") == "class_level_hypothesis" else
                "unrecognised evidence scope; treat as class level"}

    def _verdict(self, check_id, outcome, premise, reason, basis=None, url=None):
        out = {"check": check_id, "outcome": outcome, "reason": reason,
               "drug": premise["name"], "group": premise["group"], "kind": premise["kind"]}
        if basis:
            out["basis"] = basis
        if url:
            out["url"] = url
        return out


def summarise(decisions):
    """Non-overlapping outcome totals plus overlapping per-check flag counts."""
    outcomes, flags = {}, {}
    for d in decisions:
        outcomes[d["outcome"]] = outcomes.get(d["outcome"], 0) + 1
        for h in d["checks"]:
            flags[h["check"]] = flags.get(h["check"], 0) + 1
    return {"outcomes_non_overlapping": outcomes, "check_flags_overlapping": flags}
