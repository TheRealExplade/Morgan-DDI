"""Mechanism Exploration: an optional, research-only second opinion for one drug pair.

WHY THIS EXISTS
---------------
The validated pipeline gives a retrieved record priority over prediction. In
`ddi.property_ml.runtime.Predictor.rule_inputs` that is one line:

    if doc_status not in {"not_documented", "unavailable"}:
        return properties, []

So when DDInter holds a record, P1 never runs for that pair and no predicted premise can
enter R2. That is correct for reporting: a source record outranks a model, and a model must
not be used to embroider evidence that already exists.

It is limiting for *research*, because DDInter records a pair without always recording why.
For atorvastatin + montelukast the source severity is "Unknown" and the mechanism text is
"DDInter actions: unknown". The baseline then has nothing mechanistic to say, not because the
pharmacology is absent but because the suppression is unconditional.

The scientific distinction this module exists to keep visible:

    "An interaction record exists, but its mechanism is unknown"
      is NOT
    "the interaction is confirmed to be mechanistically explained".

WHAT IT DOES, AND WHAT IT REFUSES TO DO
---------------------------------------
Exploration re-runs the mechanistic route with the documented-record suppression lifted, and
nothing else changed. Concretely it calls the SAME validated function, `rule_inputs`, with
`"not_documented"` in place of the real status. Every eligibility check inside it still
applies, unmodified:

  * `retrieved_inhibitor`  - a retrieved inhibitor premise still takes priority over P1.
  * `independent_substrate` - P1 may only supply a perpetrator premise when the PARTNER drug
    has an independently retrieved FDA substrate claim. A model may not supply both sides.
  * the applicability domain, the frozen threshold and the release gate inside `assess`.
  * TAU_RULE, applied by X1 when it tiers a finding resting on a predicted premise.

Nothing here changes model weights, features, thresholds, domains or the evidence gate. No
rule fires on a partial premise set: `fire` discards those exactly as it does in the baseline.
Abstention is a result, and is reported with the premise that was missing.

Outputs are research hypotheses. They never alter the documented record, its severity text,
its provenance or its tier, they are never merged into the baseline claim list, and no
severity or clinical probability is inferred from them anywhere.
"""

from __future__ import annotations

import time
from typing import Any

from ddi.data.cache import NetworkDisabled
from ddi.data.properties import properties as load_properties
from ddi.reasoning.engine import EngineReport, _candidates, _match_premises, fire
from ddi.report.reconcile import reconcile
from ddi.report.sections import _intended, _templates
from ddi.report.tiering import TAU_RULE, below_rule_threshold

from .adapters import baseline

class UnresolvedInput(ValueError):
    """A name the registry could not verify. Reported as a 400 with the name, not a 500."""


NAME = "mechanism-exploration"
ROLE = ("Optional research-only re-run of the mechanistic route with the documented-record "
        "suppression lifted")

# The statuses for which the validated pipeline already runs P1. For anything else the
# baseline suppressed it, which is the condition exploration exists to examine.
BASELINE_P1_STATUSES = {"not_documented", "unavailable"}

# A source record whose mechanism text is one of these says nothing about mechanism.
_UNKNOWN_MECHANISM_MARKERS = ("unknown", "not specified", "unspecified", "none", "n/a")

LIMITATIONS = (
    "Exploration output is a research hypothesis, not evidence. It does not confirm, explain "
    "or corroborate the retrieved record, and it never changes that record, its severity text "
    "or its evidence tier.",
    "A mechanism consistent with two drugs' properties is not the mechanism of a documented "
    "interaction. Other explanations, including ones outside this system's rule base, remain "
    "equally possible.",
    "No severity, magnitude, direction of clinical effect or probability of harm is inferred "
    "here. Severity is only ever quoted verbatim from the source that recorded it.",
    "P1 predicts a laboratory CYP3A4 inhibition endpoint. A predicted premise is weaker than a "
    "retrieved one, which is why any finding resting on it is tiered 3 by X1, not 2.",
    "Predicted SERT premises remain excluded from group-rule candidate generation, as in the "
    "baseline. Exploration does not re-enable them.",
)

P1_STATUS_PHRASES = {
    "retrieved_property": "A retrieved inhibitor claim already covers this drug, so P1 was not "
                          "needed; the retrieved premise takes priority exactly as in the baseline.",
    "missing_independent_substrate": "P1 was not admitted: the partner drug has no independently "
                                     "retrieved FDA substrate claim for this enzyme, and a model "
                                     "may not supply both sides of a rule.",
    "outside_domain": "P1 abstained: this structure lies outside the model's applicability "
                      "domain, so no score is reported and none is used.",
    "no_structure": "P1 could not run: no usable structure for this identity.",
    "seen_in_curated_export": "P1 withheld: this connectivity occurs in the curated activity "
                              "export, so a score here would not be an out-of-sample prediction.",
    "near_training_duplicate": "P1 withheld: the fingerprint lies in the near-duplicate region "
                               "reserved from evaluation.",
    "experimental_only": "P1 ran for inspection only; the release gate withheld mechanistic "
                         "emission for this endpoint.",
    "accepted": "P1 supplied an ungraded experimental premise, admitted only because the partner "
                "drug carries an independently retrieved FDA substrate claim.",
}


def _finding_key(finding: dict[str, Any]) -> tuple:
    """Identity of a directional finding, for comparing baseline against exploration."""
    return (finding.get("rule_id"), finding.get("mechanism"),
            finding.get("perpetrator"), finding.get("victim"))


def _has_record(record: dict | None) -> bool:
    """Is there a retrieved record at all? 'Unknown mechanism' is only meaningful if so."""
    return bool(record) and record.get("status") in {"documented", "partial"}


def mechanism_is_unknown(record: dict | None) -> bool:
    """Does a retrieved record leave the mechanism unstated?

    Read conservatively: only an explicitly empty or explicitly 'unknown' mechanism counts.
    Any other text is treated as a stated mechanism, so exploration never implies a source
    said less than it did. Where there is no record, this is False rather than True: an
    absent record states nothing about mechanism, and calling that "unknown mechanism" would
    conflate missing coverage with a source that looked and could not say.
    """
    if not _has_record(record):
        return False
    text = (record.get("mechanism_text") or "").strip().lower()
    if not text:
        return True
    tail = text.split(":", 1)[-1].strip() if ":" in text else text
    return tail in _UNKNOWN_MECHANISM_MARKERS


def severity_is_unknown(record: dict | None) -> bool:
    if not _has_record(record):
        return False
    text = (record.get("severity_text") or "").strip().lower()
    return text in ("", *_UNKNOWN_MECHANISM_MARKERS)


class ExplorationAdapter:
    """Runs the optional exploration route for exactly one pair, on request."""

    def __init__(self, config, baseline_adapter, groups_adapter=None):
        self.config = config
        self.baseline = baseline_adapter
        self.groups = groups_adapter

    def _group_route(self, pair_key, names) -> dict:
        """The group route is already independent of record presence; report that it is.

        Unlike P1, nothing suppresses the six-class route or the DG rules when a record
        exists — they run for every pair in the baseline. Exploration therefore has nothing
        to lift here, and says so rather than appearing to add a capability it did not.
        The gate, including the SERT exclusion, is reported exactly as the baseline applied it.
        """
        base = {
            "suppressed_by_record": False,
            "note": "The six-class route and the DG rules are not gated on a retrieved record; "
                    "they already ran for this pair in the baseline. Exploration changes "
                    "nothing here and does not re-enable predicted SERT premises.",
        }
        if self.groups is None:
            return {**base, "status": "unavailable"}
        # One try around the whole extraction: a problem in the group route must leave the
        # rest of the exploration result standing, exactly as a subsystem failure does in
        # the main analysis.
        try:
            document = self.groups.analyse(list(names))
            from .adapters.groups import pair_entry
            # `analyse` returns the unfiltered mode as "v1" and the gated mode as "filtered".
            filtered = pair_entry(document["filtered"], pair_key) or {}
            unfiltered = pair_entry(document["v1"], pair_key) or {}
            eligible = [c.get("id") for c in filtered.get("candidates", [])]
            withheld = [c.get("id") for c in unfiltered.get("candidates", [])
                        if c.get("id") not in eligible]
            return {**base, "status": "available",
                    "eligible_candidates": eligible, "withheld_by_gate": withheld}
        except Exception as exc:                                   # noqa: BLE001
            return {**base, "status": "unavailable", "error": f"{type(exc).__name__}: {exc}"}

    # ---------------------------------------------------------------- helpers

    def _rule_audit(self, pair_key, by_drug, findings) -> list[dict]:
        """Per-rule, per-direction premise availability under the exploration inputs.

        Uses the engine's own `_candidates` and `_match_premises`, so what is shown as
        available is what the matcher actually saw.
        """
        emitted = {_finding_key(f) for f in findings}
        audit = []
        for rule in _templates():
            if not rule.can_fire:
                continue
            a, b = pair_key
            directions = []
            for assignment in ({"A": a, "B": b}, {"A": b, "B": a}):
                # Keep each premise with the drug it binds to; a PropertyClaim does not
                # carry a drug_key, and without the role the gaps cannot be named.
                premises = []
                for i, p in enumerate(rule.premises):
                    found = _candidates(p, by_drug[assignment[p.var_drug]],
                                        rule.requires_strength.get(i))
                    premises.append({
                        "role": p.var_drug, "drug_key": assignment[p.var_drug],
                        "field": p.field, "value": p.const, "binding": p.var_value,
                        "minimum_strength": rule.requires_strength.get(i),
                        "available": [c.model_dump(mode="json") for c in found],
                    })
                complete = _match_premises(rule, by_drug, assignment)
                satisfied = [row for row in premises if row["available"]]
                fired = any(k[0] == rule.rule_id and k[2] == assignment[rule.perpetrator]
                            for k in emitted)
                directions.append({
                    "assignment": assignment,
                    "outcome": ("emitted" if fired else "matched" if complete
                                else "partial" if satisfied else "unmatched"),
                    "premises": premises,
                    "missing_premises": [row for row in premises if not row["available"]],
                })
            audit.append({"id": rule.rule_id, "mechanism": rule.mechanism,
                          "source": rule.citation, "directions": directions})
        return audit

    def _blocking_reasons(self, audit, assessments, names) -> dict:
        """Why no mechanism was produced, ordered by how close the route came.

        A rule that matched one side and lost the other is informative: it names the single
        premise that would change the answer. A rule that matched nothing is not, and
        listing every one of those at the same weight buries the useful sentence. So the
        near misses are reported in full, with the premises that WERE found, and the rest
        are summarised by rule id.

        Every statement here is tied to a decision a subsystem recorded: a premise the
        matcher did not find, or a P1 status. Nothing is inferred.
        """
        near_misses, unmatched = [], set()
        for row in audit:
            for direction in row["directions"]:
                if direction["outcome"] not in {"partial", "unmatched"}:
                    continue
                if direction["outcome"] == "unmatched":
                    unmatched.add(row["id"])
                    continue
                have = [
                    f"{names.get(premise['drug_key'], premise['drug_key'])}: "
                    f"{premise['field']} = {claim['value']} ({claim['provenance']['kind']})"
                    for premise in direction["premises"] for claim in premise["available"]
                ]
                for gap in direction["missing_premises"]:
                    who = names.get(gap["drug_key"], gap["drug_key"])
                    want = gap["value"] or (f"a shared {gap['binding']}" if gap["binding"] else "")
                    near_misses.append({
                        "rule_id": row["id"], "mechanism": row["mechanism"],
                        "source": row["source"],
                        "missing_drug": who, "missing_field": gap["field"],
                        "missing_value": want,
                        "minimum_strength": gap["minimum_strength"],
                        "have": sorted(set(have)),
                        "text": (
                            f"{row['id']} ({row['mechanism']}) matched in part and was "
                            f"discarded. It still needs {who} to have {gap['field']}"
                            f"{' = ' + want if want else ''}"
                            f"{', at least ' + gap['minimum_strength'] if gap['minimum_strength'] else ''}"
                            f". A half-matched rule is never reported as weak evidence."),
                    })
        model = []
        for row in assessments:
            phrase = P1_STATUS_PHRASES.get(row["status"])
            if not phrase or row["status"] == "accepted":
                continue
            detail = ""
            if row.get("max_train_tanimoto") is not None:
                detail = (f" Nearest training Tanimoto {row['max_train_tanimoto']:.4f}, "
                          f"against a floor of {row['domain_floor']:.2f}.")
            model.append({"drug": row["drug"], "status": row["status"],
                          "text": f"{phrase}{detail}"})
        return {
            "near_misses": near_misses,
            "model": model,
            "unmatched_rules": sorted(unmatched - {m["rule_id"] for m in near_misses}),
        }

    # ---------------------------------------------------------------- the route

    def explore(self, names: list[str]) -> dict:
        """Baseline and exploration for one pair, side by side.

        The baseline half is the real `ddi check --json` output, so the comparison is against
        the validated pipeline itself rather than a reconstruction of it.
        """
        started = time.perf_counter()
        trace: list[dict] = []

        def step(stage, summary, **detail):
            trace.append({"step": len(trace) + 1, "stage": stage, "summary": summary,
                          "detail": detail})

        svc = self.baseline.services()
        predictor = getattr(svc, "property_predictor", None)

        # Resolve each name on its own first. Offline, an unknown name raises NetworkDisabled
        # from deep inside the registry, which would surface as an opaque 500; the analysis
        # path screens names for the same reason. Say which name failed instead.
        unresolved = []
        for name in names:
            try:
                drug = svc.resolve(name)
            except NetworkDisabled:
                unresolved.append(name)
                continue
            except Exception:                                      # noqa: BLE001
                unresolved.append(name)
                continue
            if drug is None or drug.identity_status != "verified":
                unresolved.append(name)
        if unresolved:
            raise UnresolvedInput(
                "Exploration needs two verified identities. Not resolved here: "
                + ", ".join(sorted(set(unresolved)))
                + ". With network lookups disabled only names in the local snapshot resolve; "
                  "try the canonical ingredient name.")

        # 1. The validated baseline, unchanged and run first, so nothing below can affect it.
        check = self.baseline.check(names)
        pairs = check["output"].get("pairs", [])
        if len(pairs) != 1:
            raise ValueError("Exploration takes exactly one resolvable pair.")
        pair = pairs[0]
        pair_key = list(pair.get("pair_key", []))
        if any(key.startswith("dk_unresolved_") for key in pair_key):
            raise ValueError("An unresolved identity cannot be explored.")
        record = baseline.documented_record(pair)
        baseline_findings = baseline.findings(pair)
        baseline_assessments = baseline.p1_assessments(pair)
        doc_status = (record or {}).get("status")
        step("Validated baseline",
             f"`ddi check` returned status {doc_status!r} with "
             f"{len(baseline_findings)} R2 finding(s) and "
             f"{len(baseline_assessments)} P1 assessment(s).",
             documented_status=doc_status, argv=check.get("argv"))

        a, b = (svc.resolve(name) for name in names)
        drugs = (a, b) if [a.drug_key, b.drug_key] == pair_key else (b, a)
        names_by_key = {d.drug_key: d.canonical_name for d in drugs}

        retrieved = tuple(load_properties(d.drug_key, store=svc.store) for d in drugs)
        step("Retrieved properties",
             "; ".join(f"{d.canonical_name}: {len(p.claims)} retrieved claim(s)"
                       for d, p in zip(drugs, retrieved)),
             claims={d.drug_key: len(p.claims) for d, p in zip(drugs, retrieved)})

        suppressed = doc_status not in BASELINE_P1_STATUSES
        if predictor is None:
            step("P1", "The property model is unavailable in this process; exploration runs "
                       "the rule route over retrieved premises only.")
            explore_props, assessments = retrieved, []
        else:
            # The one and only difference from the baseline: the suppression is lifted by
            # passing the status that means "no record". The function itself is unchanged,
            # so every eligibility check inside it still applies.
            explore_props, assessments = predictor.rule_inputs(
                "not_documented", drugs, retrieved, svc.store)
            step("P1 with the documented-record suppression lifted",
                 "; ".join(f"{row['drug']}: {row['status']}" for row in assessments)
                 or "No assessment was produced.",
                 baseline_suppressed_p1=suppressed,
                 admitted=[row["drug"] for row in assessments if row["status"] == "accepted"])

        added = [
            {"drug_key": d.drug_key, "drug": d.canonical_name,
             "field": c.field, "value": c.value,
             "provenance": c.provenance.model_dump(mode="json")}
            for d, before, after in zip(drugs, retrieved, explore_props)
            for c in after.claims[len(before.claims):]
        ]
        step("Premises available to the rule engine",
             f"{len(added)} predicted premise(s) admitted on top of the retrieved claims."
             if added else "No predicted premise was admitted; the rule engine saw the "
                           "retrieved claims only.",
             added=added)

        # 2. R2 and X1, exactly as `rules_section` runs them.
        templates = list(_templates())
        fireable = [t for t in templates if t.can_fire]
        report = EngineReport()
        findings = fire(explore_props[0], explore_props[1], templates=fireable,
                        names=names_by_key, report=report)
        result = reconcile(tuple(sorted(pair_key)), findings=findings,
                           evidence_classes={t.rule_id: t.evidence_class for t in templates},
                           names=names_by_key,
                           premises_incomplete=len(+report.discarded_incomplete),
                           intended=_intended())
        claims = [c for c in result.claims if c.mechanism is not None]
        sub_threshold = [f for f in findings
                         if below_rule_threshold(f.weakest_premise_kind,
                                                 f.min_premise_confidence)]
        step("R2 and X1",
             f"{len(findings)} finding(s), {len(claims)} tiered claim(s), "
             f"{len(sub_threshold)} below TAU_RULE ({TAU_RULE:.2f}), "
             f"{len(report.discarded_incomplete)} rule(s) discarded as incomplete.",
             discarded_incomplete=dict(report.discarded_incomplete))

        serialised = [f.model_dump(mode="json") for f in findings]
        known = {_finding_key(f) for f in baseline_findings}
        new_findings = [f for f in serialised if _finding_key(f) not in known]
        step("Comparison with the baseline",
             f"{len(new_findings)} finding(s) appear only under exploration; "
             f"{len(serialised) - len(new_findings)} were already reported by the baseline.",
             baseline_count=len(baseline_findings), exploration_count=len(serialised))

        by_drug = {p.drug_key: p.claims for p in explore_props}
        audit = self._rule_audit(pair_key, by_drug, serialised)
        blocked = self._blocking_reasons(audit, assessments, names_by_key)

        new_keys = {_finding_key(f) for f in new_findings}
        hypotheses = []
        for claim in claims:
            # X1 records the rule that produced a claim in its provenance ("rule:R-007"),
            # which is an exact link. Matching on the rendered text would be guesswork.
            rule_ids = {p.source.split("rule:", 1)[1] for p in claim.provenance
                        if p.source.startswith("rule:")}
            supporting = [f for f in serialised if f["rule_id"] in rule_ids
                          and f["mechanism"] == claim.mechanism]
            hypotheses.append({
                "text": claim.text,
                "mechanism": claim.mechanism,
                "tier": claim.tier,
                "confidence_band": claim.confidence_band,
                "provenance": [p.model_dump(mode="json") for p in claim.provenance],
                "novel": any(_finding_key(f) in new_keys for f in supporting),
                "rule_ids": sorted({f["rule_id"] for f in supporting}),
            })

        explains_unknown = (mechanism_is_unknown(record) and bool(new_findings))
        return {
            "status": "available",
            "pair_key": pair_key,
            "names": [d.canonical_name for d in drugs],
            "elapsed_s": round(time.perf_counter() - started, 3),
            "documented": {
                # Reproduced verbatim. Exploration never edits any of this.
                "status": doc_status,
                "severity_text": (record or {}).get("severity_text"),
                "mechanism_text": (record or {}).get("mechanism_text"),
                "description": (record or {}).get("description"),
                "sources_searched": (record or {}).get("sources_searched") or [],
                "provenance": (record or {}).get("provenance") or [],
                "tier": baseline.tier_of(pair, "documented"),
                "mechanism_unknown": mechanism_is_unknown(record),
                "severity_unknown": severity_is_unknown(record),
            },
            "baseline": {
                "p1_suppressed_by_record": suppressed,
                "p1_assessments": baseline_assessments,
                "findings": baseline_findings,
                "finding_count": len(baseline_findings),
                "reason": (
                    "The retrieved record took priority, so P1 never ran for this pair and no "
                    "predicted premise could enter R2. That is the validated behaviour and it "
                    "is unchanged." if suppressed else
                    "No record was retrieved, so the baseline already ran the full mechanistic "
                    "route. Exploration therefore repeats it and should agree."),
            },
            "exploration": {
                "p1_assessments": assessments,
                "admitted_premises": added,
                "findings": serialised,
                "new_findings": new_findings,
                "hypotheses": hypotheses,
                "sub_threshold": [f.model_dump(mode="json") for f in sub_threshold],
                "discarded_incomplete": dict(report.discarded_incomplete),
                "notes": list(result.notes),
                "tau_rule": TAU_RULE,
            },
            "groups": self._group_route(pair_key, [d.canonical_name for d in drugs]),
            "rule_audit": audit,
            "blocked_reasons": blocked,
            "verdict": self._verdict(record, suppressed, hypotheses, new_findings),
            "explains_unknown_mechanism": explains_unknown,
            "trace": trace,
            "limitations": list(LIMITATIONS),
        }

    @staticmethod
    def _verdict(record, suppressed, hypotheses, new_findings) -> dict:
        """One sentence a reader can act on, without overclaiming."""
        if not hypotheses:
            return {
                "outcome": "no_mechanism",
                "headline": "No mechanistic route was found for this pair.",
                "detail": "Every rule either matched no premise or matched in part and was "
                          "discarded. That is a statement about the premises available here, "
                          "not evidence that the drugs do not interact.",
            }
        if not new_findings:
            return {
                "outcome": "agrees_with_baseline",
                "headline": "Exploration reproduced the baseline's mechanism and added nothing.",
                "detail": "Lifting the documented-record suppression changed no finding, so the "
                          "mechanistic route here rests on retrieved premises alone.",
            }
        if suppressed and mechanism_is_unknown(record):
            return {
                "outcome": "candidate_for_unknown_mechanism",
                "headline": f"{len(new_findings)} candidate mechanism(s) for a record whose "
                            f"source mechanism is unknown.",
                "detail": "The source recorded this interaction without stating a mechanism. "
                          "These are hypotheses consistent with the two drugs' properties, and "
                          "they neither confirm the record nor establish its mechanism.",
            }
        return {
            "outcome": "additional_hypothesis",
            "headline": f"{len(new_findings)} additional mechanistic hypothesis(es) beyond the "
                        f"baseline.",
            "detail": "The source already states a mechanism. These additional routes are "
                      "research hypotheses and do not revise the recorded one.",
        }
