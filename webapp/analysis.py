"""Orchestrator: run every available subsystem on one input list and assemble the result.

Assembly only. This module computes no score of its own, averages nothing, and derives no
combined probability. Where a subsystem is silent, that silence is recorded with its reason.
Where a subsystem fails, the failure is recorded and the remaining results stand.
"""

from __future__ import annotations

import time
import uuid

from ddi.data.cache import NetworkDisabled
from ddi.data.chem.features import featurizable

from . import schema
from .adapters import baseline, evaluation, groups, molecules, pairwise
from .adapters.research import ResearchAdapter
from .config import Config
from .explain import group_audit, r2_audit, similarities
from .exploration import ExplorationAdapter
from .schema import (AVAILABLE, DISABLED_FOR_CANDIDATES, EVALUATION_ONLY, UNAVAILABLE, Analysis,
                     DrugView, PairView, SubsystemStatus, TraceEvent)


class InputError(ValueError):
    """A problem with what the user typed, reported back rather than guessed around."""

    def __init__(self, message: str, unresolved: list[dict] | None = None):
        super().__init__(message)
        self.unresolved = unresolved


def validate(names: list[str], config: Config) -> list[str]:
    cleaned = [n.strip() for n in names if n and n.strip()]
    if len(cleaned) < 2:
        raise InputError("Enter at least two drug names: a pair is the smallest unit analysed.")
    if len(cleaned) > config.max_drugs:
        raise InputError("At most %d drugs per run (%d entered). %d drugs make %d pairs."
                         % (config.max_drugs, len(cleaned), len(cleaned),
                            len(cleaned) * (len(cleaned) - 1) // 2))
    seen, duplicates, unique = set(), [], []
    for name in cleaned:
        key = name.casefold()
        if key in seen:
            duplicates.append(name)
            continue
        seen.add(key)
        unique.append(name)
    if duplicates:
        raise InputError("Duplicate input(s): %s. Each drug is analysed once."
                         % ", ".join(sorted(set(duplicates))))
    for name in unique:
        if len(name) > 100:
            raise InputError("Drug name too long: %r" % name[:40])
    return unique


class Engine:
    """Holds the adapters for the process. Subsystems load lazily on first use."""

    def __init__(self, config: Config):
        self.config = config
        self.baseline = baseline.BaselineAdapter(config)
        self.groups = groups.GroupsAdapter(config, self.baseline.services)
        self.pairwise = pairwise.PairwiseAdapter(config, self.baseline.services)
        self.evaluation = evaluation.EvaluationAdapter(config)
        self.research = ResearchAdapter(config)
        # Optional and on request only. It never runs during `analyse`, so the baseline
        # result a user sees is produced by exactly the code path it always was.
        self.exploration = ExplorationAdapter(config, self.baseline, self.groups)

    # ---------------------------------------------------------------- per-drug

    def _drug_views(self, check: dict, group_doc: dict | None,
                    statuses: dict[str, str], identity_routes: dict[str, str]
                    ) -> tuple[list[DrugView], dict[str, DrugView]]:
        store = self.baseline.services().store
        views, by_key = [], {}
        for entry in check["output"].get("inputs", []):
            record = entry.get("drug") or {}
            view = DrugView(
                input_name=entry.get("input", ""),
                resolved=record.get("identity_status") == "verified",
                canonical_name=record.get("canonical_name"),
                drug_key=record.get("drug_key"), inchikey=record.get("inchikey"),
                smiles_std=record.get("smiles_std"), smiles_raw=record.get("smiles_raw"),
                modality=record.get("modality"),
                identity_status=record.get("identity_status"),
                structure_status=record.get("structure_status"),
                candidates=list(record.get("candidates") or []),
                identity_sources=[p.get("source", "") for p in record.get("provenance") or []],
                identity_route=identity_routes.get(entry.get("input")), pubchem_cid=record.get("pubchem_cid"),
                rxcui=record.get("rxcui"))
            drug = (self.baseline.services().drug(view.drug_key) if view.drug_key else None)
            if drug is not None and featurizable(drug):
                fingerprint = molecules.fingerprint_view(drug, store)
                if fingerprint and "error" not in fingerprint:
                    view.fingerprint = {k: v for k, v in fingerprint.items() if k != "descriptors"}
                    view.descriptors = fingerprint["descriptors"]
                elif fingerprint:
                    view.failure = fingerprint["error"]
            elif view.resolved:
                view.failure = "no usable structure for fingerprinting (%s)" % view.structure_status
            if not self.config.public_demo and view.smiles_std and view.resolved:
                try:
                    view.structure_png = molecules.depiction(view.smiles_std)
                except (ValueError, RuntimeError):
                    pass
            if group_doc and statuses.get(groups.NAME) == AVAILABLE and view.drug_key:
                filtered_drug = groups.drug_entry(group_doc["filtered"], view.drug_key)
                plain_drug = groups.drug_entry(group_doc["v1"], view.drug_key)
                view.groups = groups.group_rows(filtered_drug, plain_drug, group_doc["models"])
                view.group_scoring_status = (filtered_drug or {}).get("status")
            views.append(view)
            if view.drug_key:
                by_key[view.drug_key] = view
        return views, by_key

    def _attach_p1(self, drug_by_key: dict[str, DrugView], check: dict) -> None:
        """P1 assessments are reported per pair by the CLI; surface them on the drug too."""
        for pair in check["output"].get("pairs", []):
            for assessment in baseline.p1_assessments(pair):
                view = drug_by_key.get(assessment.get("drug_key"))
                if view is None:
                    continue
                if view.p1 is None or (view.p1.get("probability") is None
                                       and assessment.get("probability") is not None):
                    view.p1 = assessment

    # ---------------------------------------------------------------- per-pair

    def _pair_view(self, pair: dict, group_doc: dict | None, p2_doc: dict | None,
                   drug_by_key: dict[str, DrugView], statuses: dict[str, str]) -> PairView:
        view = PairView(pair_key=list(pair.get("pair_key", [])), names=list(pair.get("names", [])))
        view.baseline_sections = pair.get("sections", [])
        view.documented = baseline.documented_record(pair)
        view.r2_findings = baseline.findings(pair)
        view.p1_assessments = baseline.p1_assessments(pair)

        if group_doc and statuses.get(groups.NAME) == AVAILABLE:
            filtered_pair = groups.pair_entry(group_doc["filtered"], view.pair_key)
            plain_pair = groups.pair_entry(group_doc["v1"], view.pair_key)
            if filtered_pair:
                view.group_candidates = filtered_pair.get("candidates", [])
                view.group_gate = filtered_pair.get("gate")
            if plain_pair:
                view.group_candidates_v1 = plain_pair.get("candidates", [])
        view.p2 = p2_doc

        self._classify(view, pair, drug_by_key, statuses)
        view.trace = self._trace(view, pair, drug_by_key, statuses)
        if not self.config.public_demo:
            view.rule_audit = r2_audit(view, self.baseline.services().store)
            if group_doc:
                view.group_rule_audit = group_audit(view, group_doc)
        return view

    def _classify(self, view: PairView, pair: dict, drug_by_key: dict[str, DrugView],
                  statuses: dict[str, str]) -> None:
        """Evidence classes, contradictions, limitations and a templated summary.

        Deterministic text assembled from recorded decisions. No model is consulted here and
        no severity is assigned; a documented severity is quoted with its source or not at all.
        """
        documented = (view.documented or {}).get("status")
        rule_tier = baseline.tier_of(pair, "rules")
        classes, summary, limits = [], [], []

        if documented in {"documented", "partial"}:
            classes.append("documented")
            severity = (view.documented or {}).get("severity_text")
            source = next((p.get("source") for p in (view.documented or {}).get("provenance") or []), None)
            summary.append("A DDInter record was retrieved for this pair%s. Severity text is "
                           "quoted verbatim from the source, never modelled."
                           % (" (source severity: %s)" % severity if severity else ""))
            if source:
                summary.append("Record: %s." % source)
        elif self.config.public_demo:
            summary.append("Documented pair retrieval is unavailable in this deployment.")
        else:
            searched = ", ".join((view.documented or {}).get("sources_searched") or []) or "none"
            summary.append("No interaction record found in the sources searched (%s). That is a "
                           "statement about coverage of those sources, not about pharmacology."
                           % searched)

        if view.r2_findings:
            predicted = any(p.get("provenance", {}).get("kind") == "predicted"
                            for finding in view.r2_findings
                            for p in finding.get("premises", []))
            classes.append("mechanism_predicted" if rule_tier == 3 or predicted
                           else "mechanism_retrieved")
            label = lambda key: (drug_by_key[key].canonical_name
                                 if key in drug_by_key and drug_by_key[key].canonical_name else key)
            for finding in view.r2_findings:
                summary.append("R2 rule %s derived a directional mechanism: %s → %s (%s)."
                               % (finding.get("rule_id"), label(finding.get("perpetrator")),
                                  label(finding.get("victim")), finding.get("mechanism")))
            if rule_tier == 3:
                limits.append("The mechanism needs an ML-predicted premise, so it is tier 3: the "
                              "weakest premise is a model output, not a retrieved fact.")
        elif (record := baseline.rules_record(pair)).get("discarded_incomplete"):
            limits.append("Rules matched only in part and were discarded as incomplete: %s. A "
                          "half-matched rule is never reported as weak evidence."
                          % ", ".join(sorted(record["discarded_incomplete"])))

        if view.group_candidates:
            classes.append("group_hypothesis")
            for candidate in view.group_candidates:
                kinds = {p.get("kind") for p in candidate.get("premises", [])}
                summary.append("Group rule %s matched (%s): %s. Evidence scope: %s — a "
                               "class-level hypothesis, not pair-specific evidence."
                               % (candidate.get("id"), "+".join(sorted(kinds)),
                                  candidate.get("mechanism"), candidate.get("evidence_scope")))
            limits.append("No group-rule candidate in this project has an independently verified "
                          "exact-pair outcome, positive or negative.")
        withheld = (view.group_gate or {}).get("candidates_withheld_by_gate") or 0
        if withheld:
            classes.append("group_withheld")
            excluded = (view.group_gate or {}).get("excluded_premises") or []
            summary.append("The evidence gate withheld %d group hypothes%s for this pair. "
                           "Premises not used: %s."
                           % (withheld, "is" if withheld == 1 else "es",
                              ", ".join("%s %s" % (d, g) for d, g in excluded) or "none"))
        for drug, group in ((view.group_gate or {}).get("uncertain_premises") or []):
            limits.append("Premise %s %s is flagged uncertain: route, formulation or systemic "
                          "exposure is not established in the sources." % (drug, group))

        if view.p2 and view.p2.get("status") == "experimental_signal":
            classes.append("p2_signal")
            summary.append("Experimental P2 reported %.5f against its frozen threshold %.5f. "
                           "This is DDInter-label discrimination on a benchmark, kept separate "
                           "from the mechanistic routes and never combined with them."
                           % (view.p2["score"], view.p2["threshold"]))
        elif view.p2 and view.p2.get("status") in {"subsystem_unavailable", "subsystem_error"}:
            limits.append("P2 was unavailable for this run (%s). Its absence is not evidence."
                          % (view.p2.get("error") or "not loaded"))

        for key in view.pair_key:
            drug_view = drug_by_key.get(key)
            if drug_view and drug_view.group_scoring_status == "seen_in_development":
                limits.append("%s was a development identity for the group model, so its group "
                              "scores are withheld rather than reported as generalization."
                              % (drug_view.canonical_name or key))
            for row in (drug_view.groups if drug_view else []):
                for check_hit in row.get("gate_checks", []):
                    if check_hit.get("check") == "GATE-4":
                        view.contradictions.append({
                            "drug": row.get("label"), "group": row["group"],
                            "predicted_probability": row.get("probability"),
                            "check": "GATE-4", "reason": check_hit.get("reason"),
                            "basis": check_hit.get("basis"), "url": check_hit.get("url")})

        if not classes:
            classes.append("insufficient_evidence")
            summary.append("No route produced evidence for this pair. Missing evidence is not a "
                           "finding about the pair's pharmacology.")
        view.evidence_classes = classes
        view.headline = classes[0]
        view.limitations = limits
        view.summary = summary

    def _trace(self, view: PairView, pair: dict, drug_by_key: dict[str, DrugView],
               statuses: dict[str, str]) -> list[TraceEvent]:
        """The ten recorded stages, built only from decisions the subsystems reported."""
        drugs = [drug_by_key.get(k) for k in view.pair_key]
        named = [d for d in drugs if d is not None]
        events = [
            TraceEvent(1, "Identity resolution", baseline.NAME,
                       "; ".join("%s → %s (%s)" % (d.input_name, d.canonical_name,
                                                   d.identity_status) for d in named),
                       {"sources": {d.canonical_name: d.identity_sources[:4] for d in named}}),
            TraceEvent(2, "Molecular structure", molecules.NAME,
                       "; ".join("%s: %s" % (d.canonical_name, d.smiles_std or "no structure")
                                 for d in named),
                       {"structure_status": {d.canonical_name: d.structure_status for d in named}}),
            TraceEvent(3, "Fingerprint generation", molecules.NAME,
                       "; ".join("%s: %d/%d bits on" % (d.canonical_name, d.fingerprint["on_bits"],
                                                        d.fingerprint["n_bits"])
                                 for d in named if d.fingerprint) or "no fingerprint generated",
                       {"spec": next((d.fingerprint for d in named if d.fingerprint), None)}),
            TraceEvent(4, "Models executed", "orchestrator",
                       ", ".join("%s=%s" % (k, v) for k, v in statuses.items()), dict(statuses)),
            TraceEvent(5, "Property predictions and thresholds", "p1+drug-groups",
                       self._describe_predictions(named), {
                           "p1": [d.p1 for d in named if d.p1],
                           "groups": {d.canonical_name: d.groups for d in named if d.groups}}),
            TraceEvent(6, "Retrieved properties available", baseline.NAME,
                       self._describe_retrieved(pair, named),
                       {"rule_inputs": baseline.rules_record(pair).get("rule_inputs")}),
            TraceEvent(7, "Rule premises matched", "r2+drug-groups",
                       self._describe_rules(view, pair), {
                           "r2_findings": view.r2_findings,
                           "discarded_incomplete": baseline.rules_record(pair).get(
                               "discarded_incomplete"),
                           "group_candidates": view.group_candidates}),
            TraceEvent(8, "Evidence gates", "drug-groups gate",
                       self._describe_gate(view, named), {"gate": view.group_gate}),
            TraceEvent(9, "Subsystem conclusions", "orchestrator",
                       "; ".join(view.evidence_classes), {
                           "documented": (view.documented or {}).get("status"),
                           "r2_tier": baseline.tier_of(pair, "rules"),
                           "group_candidates": len(view.group_candidates),
                           "p2_status": (view.p2 or {}).get("status")}),
            TraceEvent(10, "Research summary assembled", "orchestrator",
                       "Deterministic template over the recorded decisions above. No LLM, no "
                       "combined probability, no severity assigned.",
                       {"summary": view.summary, "limitations": view.limitations}),
        ]
        return events

    @staticmethod
    def _describe_predictions(drugs: list[DrugView]) -> str:
        parts = []
        for d in drugs:
            if d.p1 and d.p1.get("probability") is not None:
                parts.append("P1 %s: %.4f vs threshold %.4f (%s)" % (
                    d.canonical_name, d.p1["probability"], d.p1["threshold"], d.p1["status"]))
            elif d.p1:
                parts.append("P1 %s: not scored (%s)" % (d.canonical_name, d.p1.get("status")))
            emitted = [r["label"] for r in d.groups if r.get("gate_outcome") == "eligible"
                       and r.get("probability") is not None]
            withheld = [r["label"] for r in d.groups if r.get("gate_outcome") == "excluded"]
            if emitted or withheld:
                parts.append("groups %s: eligible %s; withheld %s" % (
                    d.canonical_name, emitted or "none", withheld or "none"))
        return "; ".join(parts) or "no model produced a score for this pair"

    @staticmethod
    def _describe_retrieved(pair: dict, drugs: list[DrugView]) -> str:
        inputs = baseline.rules_record(pair).get("rule_inputs") or []
        counts = []
        for document in inputs:
            retrieved = sum(1 for c in document.get("claims", [])
                            if (c.get("provenance") or {}).get("kind") == "retrieved")
            counts.append("%s: %d retrieved claim(s) of %d" % (
                document.get("drug_key", "?")[:18], retrieved, len(document.get("claims", []))))
        groups_retrieved = ["%s %s" % (d.canonical_name, r["label"])
                            for d in drugs for r in d.groups if r.get("retrieved")]
        return "; ".join(counts + (["retrieved group memberships: " + ", ".join(groups_retrieved)]
                                   if groups_retrieved else [])) or "no retrieved properties"

    @staticmethod
    def _describe_rules(view: PairView, pair: dict) -> str:
        parts = []
        if view.r2_findings:
            parts.append("R2 fired: " + ", ".join(f.get("rule_id", "?") for f in view.r2_findings))
        if discarded := baseline.rules_record(pair).get("discarded_incomplete"):
            parts.append("R2 discarded as incomplete: " + ", ".join(sorted(discarded)))
        if view.group_candidates:
            parts.append("group rules matched: " + ", ".join(
                c.get("id", "?") for c in view.group_candidates))
        if view.group_candidates_v1 and not view.group_candidates:
            parts.append("group rules matched in v1 but not after the gate: " + ", ".join(
                c.get("id", "?") for c in view.group_candidates_v1))
        return "; ".join(parts) or "no rule bound a complete premise set"

    @staticmethod
    def _describe_gate(view: PairView, drugs: list[DrugView]) -> str:
        gate = view.group_gate or {}
        if not gate:
            return "the evidence gate did not run for this pair"
        checks = sorted({h["check"] for d in drugs for r in d.groups
                         for h in r.get("gate_checks", [])})
        return ("withheld %s candidate(s); excluded premises %s; uncertain %s; checks fired %s"
                % (gate.get("candidates_withheld_by_gate", 0),
                   gate.get("excluded_premises") or "none",
                   gate.get("uncertain_premises") or "none", checks or "none"))

    # ---------------------------------------------------------------- entry point

    def _prescreen(self, names: list[str]) -> tuple[list[str], list[dict], dict[str, str]]:
        """Resolve each name on its own so one unknown name cannot fail the whole request.

        With the network disabled a name absent from the cached registry raises
        `NetworkDisabled`. That is a gap in the offline registry, so it is reported as such
        rather than guessed at or allowed to surface as a server error.
        """
        services = self.baseline.services()
        from ddi.data.registry import normalise

        usable, refused, routes = [], [], {}
        for name in names:
            try:
                drug = services.store.drug_for_name(normalise(name))
                if drug is None:
                    drug = services.resolve(name)
                    routes[name] = ("offline API cache" if self.config.offline else
                                    "RxNorm/PubChem resolver (network permitted)")
                else:
                    routes[name] = "local SQLite identity index"
            except NetworkDisabled:
                refused.append({
                    "input": name, "status": "not_in_offline_registry", "candidates": [],
                    "note": "Not in the cached offline registry, and network lookups are "
                            "disabled for this run, so no identity was invented for it."})
                continue
            except Exception as exc:                           # noqa: BLE001
                refused.append({"input": name, "status": "resolution_failed", "candidates": [],
                                "note": "%s: %s" % (type(exc).__name__, exc)})
                continue
            if drug.identity_status != "verified":
                refused.append({"input": name, "status": drug.identity_status,
                                "candidates": list(drug.candidates or []),
                                "note": "Identity is %s, so the pipeline stops for this input "
                                        "rather than choosing between rivals."
                                        % drug.identity_status})
                continue
            usable.append(name)
        return usable, refused, routes

    def analyse(self, names: list[str]) -> Analysis:
        names = validate(names, self.config)
        analysis = Analysis(request_id=uuid.uuid4().hex[:12], created_utc=schema.now_utc(),
                            inputs=list(names), notices=list(schema.NOTICES))
        statuses: dict[str, str] = {}
        timings: dict[str, float] = {}
        phases = analysis.timeline

        started = time.perf_counter()
        names, refused, routes = self._prescreen(names)
        phases.append({"stage": "Identity resolution and service initialization",
                       "elapsed_s": time.perf_counter() - started, "status": "complete"})
        if len(names) < 2:
            detail = "; ".join("%s (%s)" % (r["input"], r["status"]) for r in refused)
            raise InputError(
                "Fewer than two inputs resolved to a verified identity, so no pair can be "
                "analysed. Unresolved: %s." % (detail or "none"), unresolved=refused)
        check = self.baseline.check(names)
        statuses[baseline.NAME] = AVAILABLE
        timings[baseline.NAME] = check["elapsed_s"]
        analysis.raw["check"] = check
        phases.append({"stage": "DDInter lookup, pair-eligible P1 and R2",
                       "elapsed_s": check["elapsed_s"], "status": "complete"})

        group_doc, group_error = None, None
        t = time.perf_counter()
        try:
            group_doc = self.groups.analyse(names)
            statuses[groups.NAME] = AVAILABLE
            timings[groups.NAME] = group_doc["elapsed_s"]
            analysis.raw["drug_groups"] = {k: group_doc[k] for k in ("v1", "filtered")}
            analysis.raw["gate_policy"] = group_doc.get("gate_policy")
        except Exception as exc:                               # noqa: BLE001
            group_error = "%s: %s" % (type(exc).__name__, exc)
            statuses[groups.NAME] = UNAVAILABLE
        phases.append({"stage": "Six drug groups and v1.1 gate",
                       "elapsed_s": time.perf_counter() - t, "status": statuses[groups.NAME]})

        t = time.perf_counter()
        drugs, drug_by_key = self._drug_views(check, group_doc, statuses, routes)
        self._attach_p1(drug_by_key, check)
        svc = self.baseline.services()
        diagnostic_error = None
        if not self.config.public_demo and svc.property_predictor:
            try:
                entries = [svc.drug(key) for key in drug_by_key]
                scores = svc.property_predictor.assess(
                    [d for d in entries if d is not None], svc.store)
                for row in scores:
                    drug_by_key[row["drug_key"]].p1_diagnostic = row
            except Exception as exc:
                diagnostic_error = f"{type(exc).__name__}: {exc}"
        phases.append({"stage": "Molecular views and diagnostic P1",
                       "elapsed_s": time.perf_counter() - t,
                       "status": "partial" if diagnostic_error or self.baseline.p1_error else "complete"})
        analysis.drugs = drugs
        analysis.unresolved = list(refused) + [
            {"input": e.get("input"),
             "status": (e.get("drug") or {}).get("identity_status", "unresolved"),
             "candidates": (e.get("drug") or {}).get("candidates") or [], "note": ""}
            for e in check["output"].get("inputs", [])
            if (e.get("drug") or {}).get("identity_status") != "verified"]
        for entry in check["output"].get("not_identified", []):
            analysis.unresolved.append({"input": entry, "status": "not_identified",
                                        "candidates": [], "note": ""})

        t = time.perf_counter()
        p2_docs = {}
        pairs = check["output"].get("pairs", [])
        for pair in pairs:
            key = tuple(pair["pair_key"])
            if time.perf_counter() - started >= self.config.subsystem_timeout_s:
                p2_docs[key] = {"status": "subsystem_unavailable", "score": None, "threshold": None,
                                "error": "Analysis time budget was reached before this pair."}
                continue
            p2_docs[key] = self.pairwise.score([drug_by_key[k].input_name for k in key])
        if p2_docs:
            ok = any(d.get("status") not in {"subsystem_unavailable", "subsystem_error"}
                     for d in p2_docs.values())
            statuses[pairwise.NAME] = AVAILABLE if ok else UNAVAILABLE
            timings[pairwise.NAME] = time.perf_counter() - t
        else:
            statuses[pairwise.NAME] = UNAVAILABLE

        phases.append({"stage": "Experimental direct P2",
                       "elapsed_s": timings.get(pairwise.NAME), "status": statuses[pairwise.NAME]})
        t = time.perf_counter()
        reference, reference_error = (None, None) if self.config.public_demo else self.research.reference
        phases.append({"stage": "Audited human PK reference",
                       "elapsed_s": None if self.config.public_demo else time.perf_counter() - t,
                       "status": "available" if reference else "unavailable"})

        t = time.perf_counter()
        for pair in pairs:
            view = self._pair_view(pair, group_doc, p2_docs.get(tuple(pair["pair_key"])),
                                   drug_by_key, statuses)
            if not self.config.public_demo:
                view.clinical_pk = self.research.clinical_pair(view.pair_key)
            analysis.pairs.append(view)
        analysis.similarities = similarities(drugs)
        phases.append({"stage": "Rule audit, pair explanations and similarities",
                       "elapsed_s": time.perf_counter() - t, "status": "complete"})
        analysis.subsystems = self._statuses(statuses, timings, group_error)
        if not self.config.public_demo:
            p1_error = self.baseline.p1_error or diagnostic_error
            analysis.subsystems.extend([
                SubsystemStatus("p1-diagnostic", self.baseline.p1_version,
                                UNAVAILABLE if p1_error else AVAILABLE, "Molecular P1 diagnostic",
                                "Uses Predictor.assess outside pair eligibility. Display only.", error=p1_error),
                SubsystemStatus("human-pk-reference", "v1", AVAILABLE if reference else UNAVAILABLE,
                                "Measured human exposure evidence for audited pairs",
                                "Study-specific retrieval. Source overlap is shown.", error=reference_error),
                SubsystemStatus("cyp3a-retrieved-overlay", "v1", "on_demand",
                                "Separate FDA substrate evidence replay",
                                "Uses original exact-identity replay and keeps the baseline unchanged."),
            ])
        if self.config.public_demo:
            analysis.notices.append(
                "Public evidence coverage includes FDA property tables and cited group evidence. "
                "DDInter pair retrieval, Stockley-derived claims and live direct P2 are unavailable."
            )
            for drug in analysis.unresolved:
                if drug["status"] == "resolution_failed":
                    drug["note"] = "Identity resolution failed for this input."
        analysis.counts = self._counts(analysis, check)
        analysis.raw["elapsed_s"] = round(time.perf_counter() - started, 3)
        return analysis

    def _statuses(self, statuses: dict[str, str], timings: dict[str, float],
                  group_error: str | None) -> list[SubsystemStatus]:
        out = [
            SubsystemStatus(baseline.NAME, self.baseline.p1_version, statuses.get(baseline.NAME),
                            baseline.ROLE,
                            "Runs the real `ddi check --json` command in-process, including the "
                            "CLI's own forbidden-phrase guard.",
                            elapsed_s=timings.get(baseline.NAME),
                            artifact=None if self.config.public_demo else str(self.config.p1_model)),
            SubsystemStatus(groups.NAME,
                            self.groups.version() if statuses.get(groups.NAME) == AVAILABLE else None,
                            statuses.get(groups.NAME), groups.ROLE,
                            "Both modes are run: v1 unfiltered and v1.1 with the evidence gate. "
                            "Predicted SERT premises are withheld from candidate generation.",
                            error=("Drug-group artifacts could not be loaded." if group_error
                                   and self.config.public_demo else group_error),
                            elapsed_s=timings.get(groups.NAME),
                            artifact=None if self.config.public_demo else str(self.config.group_model)),
            SubsystemStatus(pairwise.NAME, self.pairwise.version(),
                            statuses.get(pairwise.NAME), pairwise.ROLE,
                            ("Frozen evaluation is available in the Research evaluation tab."
                             if self.config.public_demo else
                             "Experimental and isolated. First load reads the frozen benchmark split."),
                            error=self.pairwise.error, elapsed_s=timings.get(pairwise.NAME),
                            artifact=None if self.config.public_demo else
                            str(self.config.worktree / "models" / "direct-ddi-followup")),
            SubsystemStatus("drug-groups-sert", self.groups.version()
                            if statuses.get(groups.NAME) == AVAILABLE else None,
                            DISABLED_FOR_CANDIDATES,
                            "SERT group prediction",
                            "Shown as a diagnostic only. Specificity .174 on a 90.2%-positive "
                            "panel, and its emitted premises include drug classes with no "
                            "transporter pharmacology, so GATE-3 withholds predicted SERT "
                            "premises from interaction candidates. Retrieved SERT evidence is "
                            "not suppressed."),
            SubsystemStatus("cyp3a-substrate", None, EVALUATION_ONLY,
                            "CYP3A substrate property model",
                            self.evaluation.substrate_experiment()["finding"]),
        ]
        return out

    @staticmethod
    def _counts(analysis: Analysis, check: dict) -> dict:
        pairs = analysis.pairs
        has = lambda name: sum(1 for p in pairs if name in p.evidence_classes)
        return {"values": {
            "inputs": len(analysis.inputs),
            "resolved": sum(1 for d in analysis.drugs if d.resolved),
            "pairs_total": check["output"].get("pairs_total", len(pairs)),
            "documented": has("documented"),
            "mechanism_retrieved": has("mechanism_retrieved"),
            "mechanism_predicted": has("mechanism_predicted"),
            "group_candidates": has("group_hypothesis"),
            "group_withheld": has("group_withheld"),
            "p2_signal": has("p2_signal"),
            "insufficient": has("insufficient_evidence"),
        }, "labels": schema.COUNT_LABELS}
