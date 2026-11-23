"""Frozen evaluation figures, read from committed artifacts. Nothing is recomputed.

Every metric carries the exact task it measures, because the single most likely way to mislead
an audience with this project is to show a property-classification AUPRC under a label that
sounds like DDI accuracy.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..config import Config
from .research import ResearchAdapter

NAME = "frozen-evaluation"

PROPERTY_TASK = "single-molecule laboratory property classification, scaffold/analogue-held-out"
PAIR_TASK = "recorded DDInter Moderate/Major pair-label discrimination on a frozen benchmark"
NOT_DDI = ("This is not DDI prediction accuracy. Small human-exposure "
           "reference studies have separate endpoints, sampling and source-overlap limits.")

GROUP_LABELS = {"sert": "SERT", "maoa": "MAO-A", "maob": "MAO-B",
                "cox1": "COX-1", "cox2": "COX-2", "herg": "hERG"}


def _load(path: Path):
    try:
        return json.loads(path.read_bytes())
    except (OSError, json.JSONDecodeError):
        return None


class EvaluationAdapter:
    """Read-only view over the committed evaluation artifacts."""

    def __init__(self, config: Config):
        self.config = config
        self.research = ResearchAdapter(config)

    def p1(self) -> dict:
        root = self.config.worktree / "models" / "p1-chembl-cyp3a4-v1"
        metadata, evaluation = _load(root / "metadata.json"), _load(root / "evaluation.json")
        out = {"subsystem": "CYP3A4 P1", "task": PROPERTY_TASK, "not_ddi": NOT_DDI,
               "available": evaluation is not None, "metadata": metadata}
        if evaluation:
            split = (metadata or {}).get("selection_split")
            selection = evaluation.get(split, {})
            family = selection.get("selection")
            test = selection.get("models", {}).get(family, {}).get("test", {})
            if test:
                out["headline"] = {
                    "split": split, "model": family,
                    **{k: test["all"][k] for k in ("n", "auroc", "auprc")},
                    **{k: test[k] for k in ("domain_coverage", "emitted", "accepted_precision")},
                }
            out["raw_keys"] = sorted(evaluation)
        return out

    def groups(self) -> dict:
        evaluation = _load(self.config.worktree / "models" / "drug-groups-v1" / "evaluation.json")
        neighbour = _load(self.config.group_reports / "nn_baseline.json")
        bands = _load(self.config.group_reports / "similarity_bands.json")
        rows = []
        if evaluation:
            for tag, entry in evaluation.get("per_class", {}).items():
                family = entry["selected"]
                test = entry["test"][family]
                nn = (neighbour or {}).get("per_class", {}).get(tag, {})
                rows.append({
                    "group": tag, "label": GROUP_LABELS.get(tag, tag), "family": family,
                    "research_gate": entry.get("research_gate"),
                    "positives": test.get("positive"), "negatives": test.get("negative"),
                    "prevalence": test.get("prevalence"), "auroc": test.get("auroc"),
                    "auprc": test.get("auprc"), "threshold": test.get("threshold"),
                    "precision": test.get("precision"), "recall": test.get("recall"),
                    "specificity": test.get("specificity"), "f1": test.get("f1"),
                    "confusion": test.get("confusion"), "ece": test.get("ece"),
                    "brier": test.get("brier"),
                    "domain_coverage": test.get("domain_coverage"),
                    "emitted": test.get("emitted"), "abstention": test.get("abstention"),
                    "selective_precision": test.get("selective_precision"),
                    "neighbour_auprc": (nn.get("test") or {}).get("auprc"),
                    "released_minus_neighbour": (
                        -nn["versus_released_selection"]["point"]
                        if nn.get("versus_released_selection") else None),
                })
        return {"subsystem": "Drug groups", "task": PROPERTY_TASK, "not_ddi": NOT_DDI,
                "available": evaluation is not None, "per_class": rows,
                "aggregate": (neighbour or {}).get("masked_macro_micro"),
                "bands": (bands or {}).get("pooled"),
                "split_totals": (evaluation or {}).get("split_totals"),
                "version": (evaluation or {}).get("version")}

    def p2(self) -> dict:
        root = self.config.worktree / "models" / "direct-ddi-followup"
        manifest, benchmark = _load(root / "manifest.json"), _load(root / "benchmark.json")
        external = _load(root / "external.json")
        rows = []
        for split, entry in (benchmark or {}).get("test", {}).items():
            controlled = entry["strata"].get("controlled", {})
            full = entry["strata"]["full"]
            rows.append({"split": split, "full": full.get("counts"),
                         "full_p2": full.get("models", {}).get("P2"),
                         "controlled": controlled.get("counts"),
                         "controlled_p2": controlled.get("models", {}).get("P2"),
                         "controlled_degree": controlled.get("models", {}).get("B1")})
        return {"subsystem": "Direct P2", "task": PAIR_TASK, "not_ddi": NOT_DDI,
                "available": manifest is not None, "manifest": manifest,
                "external": external,
                "benchmark_present": benchmark is not None, "comparisons": rows,
                "limitation": "No gain over degree was established in S0 or S1; superiority over "
                              "chemical analogy was unestablished on the controlled stratum."}

    def candidates(self) -> dict:
        """v1 versus filtered group-candidate counts, and the curated triage."""
        v1 = _load(self.config.group_reports / "coverage.json")
        filtered = _load(self.config.group_reports_v11 / "coverage_filtered.json")
        triage = _load(self.config.group_reports / "candidate_triage.json")
        rules = _load(self.config.worktree / "config" / "drug_group_rules.v1.json")
        per_rule = {}
        for name, document in (("v1", v1), ("filtered", filtered)):
            if document:
                counts = {}
                for candidate in document.get("new_candidates", []):
                    for finding in candidate.get("findings", []):
                        counts[finding["id"]] = counts.get(finding["id"], 0) + 1
                per_rule[name] = counts
        result = {
            "available": v1 is not None and filtered is not None,
            "universe": {k: (v1 or {}).get(k) for k in
                         ("verified_small_molecules", "pairs_screened")},
            "coverage_v1": (v1 or {}).get("coverage"),
            "coverage_filtered": (filtered or {}).get("coverage"),
            "gate": (filtered or {}).get("gate"),
            "per_rule": per_rule,
            "triage_verdicts": (triage or {}).get("verdicts"),
            "flagged_premises": (triage or {}).get("disqualified_by_premise"),
            "retained": (triage or {}).get("retained_candidates"),
            "premise_dependence_filtered": (filtered or {}).get("premise_dependence"),
            "rules": (rules or {}).get("rules"),
            "pair_validation": "No independently verified exact-pair outcome exists, positive "
                               "or negative, for any candidate in either mode.",
        }
        if not self.config.public_demo and (self.config.reports / "DRUG_GROUP_FILTERED_POC.md").is_file():
            result["historical_breakdown"] = [
                {"label": "Predicted SERT withheld", "count": 281, "gate": "GATE-3"},
                {"label": "Specified exposure or context exclusions", "count": 21, "gate": "GATE-5"},
                {"label": "Independent assay contradictions", "count": 6, "gate": "GATE-4"},
                {"label": "Research hypotheses retained", "count": 23, "gate": "eligible"},
            ]
        return result

    def substrate_experiment(self) -> dict:
        """Evaluation-only: the CYP3A substrate experiment lives in another worktree."""
        other = self.config.research_root
        present = not self.config.public_demo and (other / "ddi" / "substrate_ml").is_dir()
        report = self.research.report("cyp3a_substrate_v1/evaluation.json") or {}
        panels = []
        for split, families in (
            ("Octant scaffold holdout", report.get("scaffold_test", {})),
            ("NCATS strict scaffold/source holdout",
             report.get("external_tests", {}).get("scaffold_disjoint", {})),
        ):
            for family, row in families.items():
                panels.append({"split": split, "family": family,
                               **{k: row["all"][k] for k in ("n", "auroc", "auprc")},
                               "domain_coverage": row.get("domain_coverage")})
        return {
            "subsystem": "CYP3A substrate model", "status": "evaluation_only",
            "live_inference": False, "code_present_in_this_worktree": False,
            "code_present_elsewhere": present,
            "location": str(other / "ddi" / "substrate_ml") if present else None,
            "gate": report.get("gate"), "panels": panels,
            "finding": "Trained on Octant Bio/OpenADMET data and tested on independent "
                       "Kabir/NCATS data, the Morgan models underperformed a descriptor "
                       "baseline. It was not promoted, so no live inference is offered here.",
        }

    def pk_studies(self) -> dict:
        v1 = self.research.report("poorly_documented_ddi/summary.json") or {}
        v2 = self.research.report("pk_reference_v2/summary.json") or {}
        exposure = self.research.report("exposure_aware_v1/summary.json") or {}
        overlay = self.research.report("cyp3a_substrate_v1/coverage/coverage.json") or {}
        return {
            "reference_v1": v1.get("primary_ci"),
            "reference_v2": {k: v2[k] for k in (
                "all_accepted", "fresh_holdout", "fresh_classifiable", "fresh_p2_states",
                "effect_direction_recovery") if k in v2},
            "exposure": {k: exposure[k] for k in (
                "fitting_performed", "development", "reference") if k in exposure},
            "substrate_overlay": {k: overlay[k] for k in (
                "eligible_pairs", "modes", "substrate_model_premises", "D_status") if k in overlay},
        }

    def bundle(self) -> dict:
        return {"p1": self.p1(), "groups": self.groups(), "p2": self.p2(),
                "candidates": self.candidates(), "substrate": self.substrate_experiment(),
                "pk_studies": self.pk_studies()}
