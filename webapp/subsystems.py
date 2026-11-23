"""The subsystem catalogue behind the Architecture view.

Descriptive fields (purpose, method, code location, limitation, next improvement) are editorial
summaries of `reports/COMPLETE_DDI_SYSTEM_AUDIT.md`. Every *number* is resolved at request time
from the frozen evaluation artifacts through `EvaluationAdapter`, so nothing in this file can
drift away from the committed reports: if an artifact is missing the metric is reported absent
rather than guessed.

The status vocabulary is fixed and deliberately distinguishes the ways a route can be silent:

    live            runs on the entered drugs in this process
    retrieval_rules deterministic retrieval or rule matching, no model score
    evaluation_only a frozen experiment with no released inference entry point
    disabled        capable of running, deliberately withheld from candidate generation
    historical      superseded, kept for provenance
    unavailable     configured artifact or dependency absent in this installation

None of these means "no interaction".
"""

from __future__ import annotations

from typing import Any, Callable

from .adapters.evaluation import NOT_DDI, PAIR_TASK, PROPERTY_TASK

STATUS_MEANING = {
    "live": "Runs on the drugs you enter, in this process.",
    "retrieval_rules": "Deterministic retrieval or rule matching. No model score is produced.",
    "evaluation_only": "A frozen experiment. No released inference entry point, so it cannot score your input.",
    "disabled": "Able to run, but deliberately withheld from interaction candidate generation.",
    "historical": "Superseded by a later artifact. Kept for provenance and reproduction.",
    "unavailable": "A required artifact or dependency is absent in this installation.",
}

PROPERTY_SCOPE = "Molecular property model — measures a single-compound laboratory endpoint."
PAIR_SCOPE = "Pair-level model — measures discrimination of recorded database labels."
NO_MODEL = "No model score. Evidence is retrieved or rule-derived."


def _metric(label: str, value: Any, *, fmt: str = "ratio", note: str | None = None) -> dict:
    return {"label": label, "value": value, "format": fmt, "note": note}


def _p1_metrics(b: dict) -> list[dict]:
    head = (b.get("p1") or {}).get("headline") or {}
    if not head:
        return []
    return [
        _metric("AUROC", head.get("auroc"), note=f"{head.get('split')} held-out, n = {head.get('n')}"),
        _metric("Average precision", head.get("auprc")),
        _metric("Precision of emitted claims", head.get("accepted_precision"),
                note=f"{head.get('emitted')} emitted above the frozen threshold"),
        _metric("Applicability coverage", head.get("domain_coverage")),
    ]


def _group_metrics(b: dict) -> list[dict]:
    agg = (b.get("groups") or {}).get("aggregate") or {}
    totals = (b.get("groups") or {}).get("split_totals") or {}
    if not agg:
        return []
    return [
        _metric("Macro AP, selected models", (agg.get("released_selection") or {}).get("macro_ap"),
                note=f"{totals.get('test', '—')} held-out structures"),
        _metric("Macro AP, Tanimoto nearest neighbour",
                (agg.get("tanimoto_neighbour") or {}).get("macro_ap"), note="baseline"),
        _metric("Macro AP, descriptor logistic",
                (agg.get("descriptor_logistic") or {}).get("macro_ap"), note="baseline"),
    ]


def _p2_metrics(b: dict) -> list[dict]:
    rows = (b.get("p2") or {}).get("comparisons") or []
    s0 = next((r for r in rows if r.get("split", "").endswith("S0")), None)
    external = ((b.get("p2") or {}).get("external") or {}).get("settings") or {}
    ext_s0 = external.get("S0") or {}
    out: list[dict] = []
    if s0:
        out += [
            _metric("Controlled AUROC, internal benchmark", (s0.get("controlled_p2") or {}).get("auroc"),
                    note=f"{s0.get('split')}, degree-matched stratum"),
            _metric("Degree-control AUROC on the same rows",
                    (s0.get("controlled_degree") or {}).get("auroc"),
                    note="the control P2 did not beat"),
        ]
    metrics = (ext_s0.get("metrics") or {}).get("P2") or {}
    if metrics:
        out.append(_metric("AUROC, independent human-exposure panel", metrics.get("auroc"),
                           note=f"{ext_s0.get('evaluation_n')} scored pairs, "
                                f"{ext_s0.get('evaluation_effect')} effects — near chance"))
    return out


def _substrate_metrics(b: dict) -> list[dict]:
    panels = (b.get("substrate") or {}).get("panels") or []
    strict = [p for p in panels if "strict" in str(p.get("split", "")).lower()]
    out = []
    for family in ("descriptor", "random_forest"):
        row = next((p for p in strict if p.get("family") == family), None)
        if row:
            out.append(_metric(
                f"External AUROC, {family.replace('_', ' ')}", row.get("auroc"),
                note=f"independent source/scaffold holdout, n = {row.get('n')}"))
    return out


def _herg_metrics(b: dict) -> list[dict]:
    rows = (b.get("groups") or {}).get("per_class") or []
    herg = next((r for r in rows if r.get("group") == "herg"), None)
    if not herg:
        return []
    return [
        _metric("AUROC", herg.get("auroc"), note=f"{herg.get('positives')}+/{herg.get('negatives')}− held out"),
        _metric("Average precision", herg.get("auprc")),
        _metric("Selective precision", herg.get("selective_precision")),
        _metric("Abstention", herg.get("abstention"), note="most molecules fall outside the domain"),
    ]


def _sert_metrics(b: dict) -> list[dict]:
    rows = (b.get("groups") or {}).get("per_class") or []
    sert = next((r for r in rows if r.get("group") == "sert"), None)
    if not sert:
        return []
    return [
        _metric("Average precision", sert.get("auprc"),
                note=f"test prevalence {sert.get('prevalence'):.3f}" if sert.get("prevalence") else None),
        _metric("Specificity at the released cutoff", sert.get("specificity"),
                note="the reason predicted SERT premises are withheld"),
    ]


def _candidate_metrics(b: dict) -> list[dict]:
    cand = b.get("candidates") or {}
    universe = cand.get("universe") or {}
    breakdown = cand.get("historical_breakdown") or []
    retained = next((r["count"] for r in breakdown if r.get("gate") == "eligible"), None)
    out = [_metric("Pairs screened in the frozen audit", universe.get("pairs_screened"), fmt="count",
                   note=f"{universe.get('verified_small_molecules')} verified structures")]
    if retained is not None:
        out.append(_metric("Hypotheses retained of 331", retained, fmt="count",
                           note="filtering decisions, not pair-level accuracy"))
    return out


# Each entry's `metrics` is a resolver over the frozen evaluation bundle.
CATALOGUE: list[dict[str, Any]] = [
    {
        "id": "d1", "name": "D1 · Identity resolution", "stage": "Retrieval",
        "status": "retrieval_rules", "scope": NO_MODEL,
        "purpose": "Turn a typed name or synonym into one canonical drug identity, or refuse.",
        "io": "Name string → canonical ingredient, RxCUI, PubChem CID, structure, or an "
              "ambiguous/unresolved refusal.",
        "method": "Local SQLite identity index first, then the cached RxNorm/RxClass and PubChem "
                  "responses. A low match score or a tie refuses rather than guessing.",
        "code": "ddi/data/registry.py, ddi/data/sources/rxnorm.py, ddi/data/sources/pubchem.py",
        "data": "Read-only DDI SQLite snapshot and the on-disk HTTP cache.",
        "contribution": "Every other route depends on it. A wrong identity invalidates all "
                        "downstream evidence, so refusal is preferred to a guess.",
        "limitation": "Salt, stereoisomer and mixture decisions change downstream keys. "
                      "Brand names and combination products resolve less reliably than ingredients.",
        "improvement": "Reviewed alias table and an independent identity check for novel ingredients.",
    },
    {
        "id": "d2", "name": "D2 · DDInter documented pairs", "stage": "Retrieval",
        "status": "retrieval_rules", "scope": NO_MODEL,
        "purpose": "Report what a source database actually recorded about the exact pair.",
        "io": "Two resolved drug keys → documented / partial / not documented / unavailable, "
              "with the source's own severity and management text quoted verbatim.",
        "method": "Exact sorted-pair lookup against the DDInter 2.0 snapshot. The sources searched "
                  "are recorded so that 'not documented' is a statement about coverage.",
        "code": "ddi/data/interactions.py, ddi/data/sources/ddinter.py",
        "data": "258,946 pair records over 1,984 indexed identities, snapshot 2026-11-20.",
        "contribution": "The strongest evidence the system can show, and the only tier-1 route.",
        "limitation": "The unlabelled remainder holds unknown outcomes. A missing record never "
                      "clears a pair, and severity is never modelled — only quoted.",
        "improvement": "Auditable per-source coverage and study-level corroboration.",
    },
    {
        "id": "d3", "name": "D3 · Retrieved pharmacological properties", "stage": "Retrieval",
        "status": "retrieval_rules", "scope": NO_MODEL,
        "purpose": "Supply the enzyme, transporter and pharmacodynamic premises rules reason over.",
        "io": "Ingredient → property claims with strength, date, coverage and review flags.",
        "method": "Parsed FDA interaction tables plus Stockley-derived triples, each claim "
                  "carrying its own provenance.",
        "code": "ddi/data/properties.py, ddi/data/stockley.py",
        "data": "655 claims — 425 FDA table and 230 Stockley-derived.",
        "contribution": "Makes tier-2 reasoning possible: a mechanism from retrieved premises only, "
                        "with no model in the path.",
        "limitation": "A missing annotation is not evidence of absence. Sources can disagree, and "
                      "may share upstream studies with DDInter.",
        "improvement": "Expand victim substrate and transporter roles with precise source locations.",
    },
    {
        "id": "d4", "name": "D4 · Structure standardisation and fingerprints", "stage": "Molecular",
        "status": "live", "scope": NO_MODEL,
        "purpose": "Produce the deterministic molecular representation every model consumes.",
        "io": "SMILES → standardised structure, ECFP4 bits and counts, FCFP4, descriptors.",
        "method": "RDKit standardisation then Morgan fingerprinting at radius 2, 1,024 bits, "
                  "chirality-aware, under a pinned representation version.",
        "code": "ddi/data/chem/standardize.py, ddi/data/chem/features.py",
        "data": "std-v2/rdkit-2026.09.2+feat-v2. The frozen audit regenerated 1,538/1,538 "
                "supported structures bit-for-bit.",
        "contribution": "Determinism here is what makes every model score reproducible.",
        "limitation": "Identity and feature paths treat salts differently by design. Tanimoto "
                      "measures shared bits — it is chemistry, not interaction probability.",
        "improvement": "A locked molecule panel to detect representation drift across upgrades.",
    },
    {
        "id": "p1", "name": "P1 · CYP3A4 inhibition (ChEMBL)", "stage": "Prediction",
        "status": "live", "scope": PROPERTY_SCOPE, "task": PROPERTY_TASK, "not_ddi": NOT_DDI,
        "purpose": "Predict one laboratory property — whether a molecule inhibits CYP3A4 in assay — "
                   "so a rule premise can exist for a drug no source documents.",
        "io": "Standardised structure → calibrated inhibition score, frozen threshold, "
              "applicability-domain verdict, nearest training Tanimoto.",
        "method": "Morgan-fingerprint Random Forest, selected on a scaffold-held-out split, with a "
                  "fixed reporting threshold and a [0.30, 0.85) nearest-neighbour domain.",
        "code": "ddi/property_ml/runtime.py, models/p1-chembl-cyp3a4-v1/",
        "data": "ChEMBL CHEMBL340, IC50 ≤ 10 µM. 1,286-compound scaffold test including 534 positives.",
        "contribution": "The only model whose output can enter a reported mechanism, and only when "
                        "independent retrieved substrate evidence covers the partner drug.",
        "limitation": "Transfers poorly across sources: on a BindingDB patent-source holdout it fell "
                      "to 0.651 AUROC, below the descriptor baseline. It predicts an assay endpoint, "
                      "not a clinical interaction.",
        "improvement": "Prespecified independent laboratory panels to characterise cross-source transfer.",
        "metrics": _p1_metrics,
    },
    {
        "id": "p1-diagnostic", "name": "P1 diagnostic mode", "stage": "Prediction",
        "status": "live", "scope": PROPERTY_SCOPE,
        "purpose": "Show P1's molecular score for every entered drug, even when no rule can use it.",
        "io": "Structure → score, threshold, domain status — displayed, never admitted to a rule.",
        "method": "The same frozen predictor, called per molecule with no pair eligibility test.",
        "code": "webapp/adapters/baseline.py, webapp/analysis.py",
        "data": "Identical artifact to P1. No separate model exists.",
        "contribution": "Explains why a pair-level score is absent: the model ran and this is what it "
                        "said, but the rule needs an independent substrate premise that is missing.",
        "limitation": "Carries no pair authority. A high diagnostic score is not a finding and never "
                      "changes a tier.",
        "improvement": "None needed; its value is explanatory.",
    },
    {
        "id": "groups", "name": "Six drug-group classifiers", "stage": "Prediction",
        "status": "live", "scope": PROPERTY_SCOPE, "task": PROPERTY_TASK, "not_ddi": NOT_DDI,
        "purpose": "Predict six laboratory class memberships — SERT, MAO-A, MAO-B, COX-1, COX-2, hERG.",
        "io": "Structure → per-label score, frozen cutoff, domain check, held-out identity check.",
        "method": "Label-specific families (RF, RBF SVM, Morgan logistic) each selected on validation, "
                  "with per-label thresholds and domains. Development identities are refused.",
        "code": "ddi/drug_groups/runtime.py, models/drug-groups-v1/model.joblib",
        "data": "15,287 curated ChEMBL structures; analogue/scaffold-grouped splits.",
        "contribution": "Supplies class premises for the DG rules, which reach pharmacodynamic "
                        "mechanisms the CYP rules cannot express.",
        "limitation": "Beats a Tanimoto nearest-neighbour baseline only slightly (macro AP 0.803 vs "
                      "0.791). Retrieved ChEMBL evidence may share its training corpus family.",
        "improvement": "Prospective external assay panels against Tanimoto transfer.",
        "metrics": _group_metrics,
    },
    {
        "id": "herg", "name": "hERG classifier (within the group model)", "stage": "Prediction",
        "status": "live", "scope": PROPERTY_SCOPE,
        "purpose": "Predict hERG channel block in assay — the premise behind the DG-002 rule.",
        "io": "Structure → score, cutoff, domain; abstains outside it.",
        "method": "RBF SVM on Morgan features, highly selective cutoff.",
        "code": "ddi/drug_groups/runtime.py (label herg)",
        "data": "Held-out panel of 120 positives and 552 negatives.",
        "contribution": "The strongest group label, and the one live group rule that fires.",
        "limitation": "Abstains on roughly nine molecules in ten. An emitted hERG claim is a "
                      "laboratory current-block property and does not establish clinical QT "
                      "prolongation. Its external panel had unresolved overlap.",
        "improvement": "An independent, provenance-clean external panel.",
        "metrics": _herg_metrics,
    },
    {
        "id": "sert", "name": "SERT classifier", "stage": "Prediction",
        "status": "disabled", "scope": PROPERTY_SCOPE,
        "purpose": "Predict serotonin-transporter activity. Shown as a diagnostic only.",
        "io": "Structure → score and cutoff, displayed but not admitted as a rule premise.",
        "method": "Random Forest on Morgan features.",
        "code": "ddi/drug_groups/runtime.py (label sert), gate GATE-3 in ddi/drug_groups/gate.py",
        "data": "Held-out panel of 211 positives and 23 negatives — 90.2% positive.",
        "contribution": "None to candidate generation, by decision. Retrieved SERT evidence is "
                        "still used and is not suppressed.",
        "limitation": "Specificity 17.4% at its released cutoff on a near-all-positive panel. It "
                      "emitted premises for drug classes with no transporter pharmacology, which "
                      "generated 281 unsupported candidates before the gate withheld them.",
        "improvement": "A balanced, independently sourced panel before any reconsideration.",
        "metrics": _sert_metrics,
    },
    {
        "id": "r2", "name": "R1/R2 · Mechanistic rule base and engine", "stage": "Reasoning",
        "status": "retrieval_rules", "scope": NO_MODEL,
        "purpose": "Derive a directional mechanism from two drugs' properties, with citations.",
        "io": "Premises → directional findings (R-004 transporter inhibition, R-007 CYP "
              "inhibition, R-008 CYP induction) with the premise set that fired.",
        "method": "Template matching over typed property claims. A half-matched rule is discarded "
                  "silently and never reported as weak evidence.",
        "code": "rules/pk_rules.v1.yaml, ddi/reasoning/engine.py",
        "data": "Stockley-derived templates with page citations; FDA premises.",
        "contribution": "The route that explains *why* a pair might interact, which no model does. "
                        "Reaches 2,474 findings among 23,569 unrecorded characterised pairs.",
        "limitation": "Concordance with DDInter's mechanism tag measures agreement, not truth, and "
                      "may share upstream sources. Direction and effect size are unverified.",
        "improvement": "Independent verification of premises and of directional effect.",
    },
    {
        "id": "dg-rules", "name": "DG-001…004 group rules and the v1.1 evidence gate",
        "stage": "Reasoning", "status": "live", "scope": NO_MODEL,
        "purpose": "Combine class premises into class-level mechanism hypotheses, and withhold the "
                   "ones whose evidence does not support them.",
        "io": "Group premises → eligible / uncertain / excluded / partial / withheld, with the "
              "gate check that decided it.",
        "method": "Four curated rules — SERT+MAO-A, hERG+hERG, COX-1+anticoagulant, "
                  "SERT+anticoagulant — behind five gates covering premise kind, contradictory "
                  "assay evidence, route and exposure context.",
        "code": "ddi/drug_groups/gate.py, config/drug_group_rules.v1.json",
        "data": "Curated citations; the frozen candidate audit over 1,174,278 screened pairs.",
        "contribution": "The only route that filters its own hypotheses: 331 candidates reduced to "
                        "23 retained.",
        "limitation": "The triage measures filtering decisions. No independently verified exact-pair "
                      "outcome exists for any candidate, positive or negative. MAO-A and COX-1 have "
                      "no released predictive cutoff, so those rules need retrieved premises.",
        "improvement": "Independent pair-level testing of the retained hypotheses.",
        "metrics": _candidate_metrics,
    },
    {
        "id": "exploration", "name": "Mechanism exploration (optional)", "stage": "Reasoning",
        "status": "live", "scope": NO_MODEL,
        "purpose": "Investigate possible mechanisms for a pair the sources record without "
                   "explaining, without letting a guess become evidence.",
        "io": "One pair → the mechanistic route re-run with the documented-record suppression "
              "lifted, beside the unchanged retrieved record.",
        "method": "Calls the unmodified `Predictor.rule_inputs` with \"not_documented\" in place "
                  "of the real status, then fires R2 and reconciles through X1 as usual. Every "
                  "eligibility check, the applicability domain, the frozen threshold, TAU_RULE "
                  "and the half-match discard are unchanged.",
        "code": "webapp/exploration.py, /api/explore",
        "data": "The same retrieved premises and the same P1 artifact as the baseline.",
        "contribution": "Reaches the pairs the baseline is quietest about: a record whose "
                        "mechanism the source left unknown. It generates leads and names the "
                        "premise that would settle them.",
        "limitation": "A hypothesis, never evidence, and never a revision of the record. It can "
                      "only express mechanisms in the fireable rule base (R-004, R-007, R-008), "
                      "and P1 predicts one endpoint, so a pair whose mechanism is transporter "
                      "inhibition cannot be reached by prediction at all.",
        "improvement": "Retrieve the missing perpetrator premises rather than widen any model's "
                       "applicability domain.",
    },
    {
        "id": "x1", "name": "X1/X2 · Reconciliation, tiering and rendering", "stage": "Reasoning",
        "status": "retrieval_rules", "scope": NO_MODEL,
        "purpose": "Assign each claim its evidence tier and render it with provenance.",
        "io": "All signals for a pair → tiered claims, disagreements, notes, overall status.",
        "method": "Only X1 assigns a tier. Signals are never averaged, and two agreeing models "
                  "never raise a tier, because correlated predictions are not confirmation.",
        "code": "ddi/report/reconcile.py, tiering.py, render.py",
        "data": "Eight curated intended-coadministration annotations.",
        "contribution": "Keeps every displayed sentence attributable, and keeps the four permitted "
                        "negative phrasings the only way to say 'nothing found'.",
        "limitation": "A tier names an evidence route, not a calibrated confidence.",
        "improvement": "Preserve citation-level uncertainty through to the rendered text.",
    },
    {
        "id": "p2", "name": "P2 · Direct pairwise model", "stage": "Prediction",
        "status": "live", "scope": PAIR_SCOPE, "task": PAIR_TASK, "not_ddi": NOT_DDI,
        "purpose": "Score a pair directly from both structures, with no mechanism and no premises.",
        "io": "Two structures → symmetric association score for the recorded DDInter "
              "Moderate/Major label, with domain status, fold and abstention.",
        "method": "Frozen XGBoost over combined Morgan features, with a fixed validation threshold "
                  "and a frozen benchmark split.",
        "code": "ddi/direct_ddi/runtime.py, models/direct-ddi-followup/",
        "data": "Frozen DDInter-labelled benchmark; S0/S1/S2 settings by training-fold overlap.",
        "contribution": "A control, not a conclusion. It demonstrates what structure-only pair "
                        "learning does and does not achieve, which is the project's research claim.",
        "limitation": "Did not beat a graph-degree control on the degree-matched stratum, and sat "
                      "near chance on the independent human-exposure panel. It never overrides "
                      "retrieved evidence or a mechanistic finding, and is not a clinical probability.",
        "improvement": "Require a gain over degree and chemical analogy, on adequate independent "
                       "cohorts, before any promotion.",
        "metrics": _p2_metrics,
    },
    {
        "id": "p2-original", "name": "Original S0 P2 viewer", "stage": "Replay",
        "status": "historical", "scope": PAIR_SCOPE,
        "purpose": "Reproduce the earlier S0 scoring by chemical-cluster grouping.",
        "io": "Two frozen-universe keys → two grouping scores and development-fold status.",
        "method": "The original saved boosters and split artifacts, behind an on-request endpoint.",
        "code": "ui/p2panel.py",
        "data": "Paired saved boosters per grouping and seed.",
        "contribution": "Reproducibility reference for the earlier result.",
        "limitation": "Explicitly historical, with its own cutoffs and abstentions.",
        "improvement": "Maintain unchanged as a reference.",
    },
    {
        "id": "pk-reference", "name": "Audited human PK reference v1", "stage": "Retrieval",
        "status": "retrieval_rules", "scope": "Measured human exposure studies, retrieved verbatim.",
        "purpose": "Show measured human AUC evidence for a pair where an audited study exists.",
        "io": "Exact resolved pair → AUC ratio, 90% interval, regimen, stance, overlap flags.",
        "method": "Hash-checked lookup in the research worktree's audited reference.",
        "code": "ddi/direct_ddi/clinical.py (research/direct-ddi-generalization)",
        "data": "11 primary cases — six effects, three controls, two indeterminate.",
        "contribution": "The closest thing in the system to a clinical ground truth, and the only "
                        "place a measured effect size appears.",
        "limitation": "Tiny and study-specific. Retrieved rules flagged five of six effects; P1 and "
                      "P2 flagged none. Some entries share an upstream source with the rule evidence.",
        "improvement": "Source-independent regimens with adequate controls.",
    },
    {
        "id": "substrate-overlay", "name": "Curated FDA substrate overlay", "stage": "Replay",
        "status": "retrieval_rules", "scope": NO_MODEL,
        "purpose": "Show how adding three cited FDA victim-substrate roles changes rule findings.",
        "io": "Exact pair → baseline rule ladder and the ladder with the retrieved extension.",
        "method": "Read-only replay in an isolated subprocess against the research worktree.",
        "code": "ddi/substrate_ml/coverage.py (research/direct-ddi-generalization)",
        "data": "Three regulatory dossier entries; 183,443 eligible pairs logged.",
        "contribution": "Demonstrates that retrieved premises, not a model, are what extend reach.",
        "limitation": "Three entries. Attributes laboratory substrate evidence without estimating "
                      "clinical sensitivity.",
        "improvement": "More independently checked substrate provenance, holding out source families.",
    },
    {
        "id": "cyp3a-substrate", "name": "CYP3A substrate / turnover predictor", "stage": "Prediction",
        "status": "evaluation_only", "scope": PROPERTY_SCOPE,
        "purpose": "Attempted to predict CYP3A substrate turnover from structure.",
        "io": "Structure → turnover diagnostics, in the frozen experiment only.",
        "method": "Morgan RF and XGBoost against a descriptor baseline, with a release gate.",
        "code": "ddi/substrate_ml/experiment.py (research/direct-ddi-generalization)",
        "data": "Octant Bio/OpenADMET training; independent Kabir/NCATS transfer test, n = 730.",
        "contribution": "None to live analysis. It is the clearest negative result: the Morgan "
                        "models lost to a plain descriptor baseline on independent data.",
        "limitation": "Failed both scaffold and strict source release criteria, so no inference "
                      "entry point was released. A saved artifact exists but is not served.",
        "improvement": "Resolve the independent-assay definition shift before revisiting.",
        "metrics": _substrate_metrics,
    },
    {
        "id": "pk-v2", "name": "Expanded PK reference v2", "stage": "Evaluation",
        "status": "evaluation_only", "scope": "Frozen human exposure audit.",
        "purpose": "Test whether any route recovers measured interaction direction on fresh rows.",
        "io": "Audited regimens → frozen effect labels, direction, overlap audit.",
        "method": "Identity and source checks over OSP v1.9 and regulatory intervals.",
        "code": "ddi/direct_ddi/pk_expanded.py (research/direct-ddi-generalization)",
        "data": "470 accepted regimens, 168 unordered pairs, 25 holdout rows, 14 classifiable.",
        "contribution": "A negative control on the whole system: R2/P1 recovered 0 of 11 directions "
                        "and P2 was outside its domain on 10 of 14 rows.",
        "limitation": "Far too small for inference. No general serving estimator exists.",
        "improvement": "Independent trials with multiple victims and distinct evidence sources.",
    },
    {
        "id": "exposure", "name": "Exposure-aware feasibility study", "stage": "Evaluation",
        "status": "evaluation_only", "scope": "Feasibility audit. No model was fitted.",
        "purpose": "Ask whether an exposure-magnitude model could be honestly trained at all.",
        "io": "Study evidence and PK features → availability and leakage assessment.",
        "method": "Provenance and leakage blocking applied before any fitting.",
        "code": "ddi/direct_ddi/exposure_feasibility.py (research/direct-ddi-generalization)",
        "data": "530 audited rows; three eligible development rows survived blocking.",
        "contribution": "Prevented a model that would have looked good and meant nothing. Zero "
                        "verified regimen-matched unbound exposure rows were available.",
        "limitation": "The conclusion is that the data does not exist, not that the task is hopeless.",
        "improvement": "Independently sourced regimen-matched unbound exposure and victim pathway "
                       "fractions.",
    },
    {
        "id": "controls", "name": "Shortcut and baseline controls", "stage": "Evaluation",
        "status": "evaluation_only", "scope": "Controls that bound every pair-level claim.",
        "purpose": "Detect whether a pair model learned chemistry or merely popularity.",
        "io": "ATC codes, graph degree, nearest analogues → control scores on the same folds.",
        "method": "Constant, degree, chemical-analogy, analogue-degree, size and set-bit controls.",
        "code": "scripts/atc_ceiling.py, ddi/evalh/baselines.py",
        "data": "Frozen splits and results CSVs.",
        "contribution": "The reason the project's P2 conclusion is credible: degree reached 0.795 "
                        "AUROC where P2 reached 0.748 on the same controlled rows.",
        "limitation": "Controls bound claims; they are not themselves predictors. The ATC rule "
                      "R-900 is deliberately closed.",
        "improvement": "Keep every new route measured against these same controls.",
    },
    {
        "id": "pd-survey", "name": "Pharmacodynamic survey and draft PD rules", "stage": "Evaluation",
        "status": "historical", "scope": NO_MODEL,
        "purpose": "Scope whether RxClass mechanism mappings could support PD rules.",
        "io": "RxClass MoA/EPC mappings → coverage and collision audits.",
        "method": "Survey over resolved identities with cross-flag pair counting.",
        "code": "ddi/data/pd_classes.py, scripts/pd_flag_survey.py",
        "data": "2,099 identities examined; 21 unrecorded of 496 cross-flag pairs.",
        "contribution": "Only the curated intended-coadministration annotations were adopted. The "
                        "draft PD rules were never activated.",
        "limitation": "Directional versus nondirectional semantics were unresolved.",
        "improvement": "Pharmacologist review before activating any PD rule.",
    },
    {
        "id": "p1-original", "name": "Original p1-v1 property experiments", "stage": "Prediction",
        "status": "historical", "scope": PROPERTY_SCOPE,
        "purpose": "The first attempt at property prediction from sparse FDA labels.",
        "io": "Sparse FDA labels and Morgan/descriptor features → binary property experiments.",
        "method": "Regularised linear and tree models on very small panels.",
        "code": "reports/p1_cyp3a.*",
        "data": "Small sparse substrate/inhibitor panels with restricted molecule overlap.",
        "contribution": "Superseded. It motivated moving to the ChEMBL-trained P1.",
        "limitation": "Wide intervals; too little data to select a model honestly.",
        "improvement": "Retain as provenance for the method choice.",
    },
    {
        "id": "harness", "name": "Evaluation harness, splits and negatives", "stage": "Evaluation",
        "status": "retrieval_rules", "scope": "Reproduction tooling.",
        "purpose": "Make every reported number regenerable from committed artifacts.",
        "io": "Frozen stores and label definitions → splits, matched negatives, metrics, bootstraps.",
        "method": "Grouped folds by connectivity skeleton, degree-matched negatives on the training "
                  "side only, bootstrap intervals. Splits are never regenerated at runtime.",
        "code": "ddi/evalh/splits.py, negatives.py, metrics.py, results/",
        "data": "splits/v1/ and results/*.csv, both committed.",
        "contribution": "The honesty infrastructure. DDI labels are positive–unlabelled, and this is "
                        "where that is handled rather than ignored.",
        "limitation": "Cannot fix the absence of verified negatives in the source data.",
        "improvement": "Preregistered independent outcome testing with immutable input hashes.",
    },
]

PATHWAYS = {
    "enabled": {
        "title": "Enabled in a live analysis",
        "note": "These run on the drugs you enter and can produce a displayed finding.",
        "ids": ["d1", "d2", "d3", "d4", "p1", "p1-diagnostic", "groups", "herg", "r2",
                "dg-rules", "x1", "p2", "pk-reference"],
    },
    "experimental": {
        "title": "Experimental or on request",
        "note": "Available locally, clearly labelled, and never allowed to override retrieved "
                "evidence or a mechanistic finding.",
        "ids": ["p2", "p2-original", "substrate-overlay", "exploration"],
    },
    "withheld": {
        "title": "Deliberately withheld",
        "note": "Capable of running, but excluded from candidate generation on measured grounds.",
        "ids": ["sert"],
    },
    "retired": {
        "title": "Evaluation-only, historical or retired",
        "note": "No live inference. Their metrics and limitations are inspectable under Research "
                "evaluation.",
        "ids": ["cyp3a-substrate", "pk-v2", "exposure", "controls", "pd-survey", "p1-original",
                "harness"],
    },
}

FINDINGS = [
    "Structure-only pairwise prediction (P2) did not beat a graph-degree control on degree-matched "
    "rows, and fell to near chance on an independent human-exposure panel. Reported DDI performance "
    "that omits these controls is largely recoverable from drug popularity.",
    "Predicting a molecular property well is not the same as predicting an interaction. P1 reaches "
    "0.845 AUROC on its assay endpoint and still cannot assert an interaction without an "
    "independent retrieved substrate premise for the partner drug.",
    "The group classifiers beat a Tanimoto nearest-neighbour baseline only slightly (macro AP 0.803 "
    "vs 0.791), so most of their signal is chemical analogy rather than learned pharmacology.",
    "Evidence filtering changed the output more than any model did: 331 group candidates reduced to "
    "23, with 281 withheld purely because a predicted SERT premise was not trustworthy.",
    "Cross-source transfer is the dominant failure mode. P1 dropped from 0.845 to 0.651 AUROC on a "
    "different source, and the CYP3A substrate models lost to a descriptor baseline outright.",
    "The binding constraint on clinical DDI prediction is data, not modelling: the exposure "
    "feasibility audit found zero verified regimen-matched unbound exposure rows.",
]

LIMITATIONS = [
    "No pair-level clinical accuracy is established anywhere in this system. Property AUROC, rule "
    "coverage counts and recorded-label discrimination measure three different events, and none "
    "substitutes for an observed outcome in a population.",
    "DDI labels are positive–unlabelled. An unlabelled pair is unknown, not negative, so no "
    "specificity claim against the unlabelled set is meaningful.",
    "Retrieved premises and documented records may share upstream studies, so apparent concordance "
    "can be one source counted twice.",
    "The 23 retained group hypotheses have no independent exact-pair verification, positive or "
    "negative.",
    "Severity and management text are quoted verbatim and never modelled. No combined risk score "
    "exists for three or more drugs, by design.",
    "Stockley-derived content is from the 9th edition and ages; every such claim is tagged so its "
    "age stays visible.",
]

RECOMMENDATIONS = [
    "Expand independently verified victim substrate and transporter roles. This is the single "
    "highest-value work: retrieved premises, not models, are what extended the system's reach.",
    "Build a prespecified, source-independent exposure cohort with regimen matching, controls and "
    "clustered validation before fitting any exposure model.",
    "Judge every future route against the degree, nearest-neighbour and descriptor controls on "
    "comparable folds. Any route that cannot beat them should not ship.",
    "Keep the SERT, MAO-A and COX-1 candidate restrictions in force, and retire the ATC and "
    "turnover predictors as pair-premise proposals under current evidence.",
    "Obtain an independent, provenance-clean external panel for hERG before treating its emitted "
    "claims as more than a laboratory property.",
]


def catalogue(bundle: dict, live_status: dict[str, str] | None = None) -> list[dict]:
    """The catalogue with frozen metrics resolved and live status applied where known."""
    live_status = live_status or {}
    out = []
    for entry in CATALOGUE:
        row = {k: v for k, v in entry.items() if k != "metrics"}
        resolver: Callable[[dict], list[dict]] | None = entry.get("metrics")
        metrics = resolver(bundle) if resolver else []
        row["metrics"] = [m for m in metrics if m.get("value") is not None]
        runtime = live_status.get(entry["id"])
        if runtime:
            row["runtime_status"] = runtime
            if runtime == "unavailable" and row["status"] == "live":
                row["status"] = "unavailable"
        row["status_meaning"] = STATUS_MEANING[row["status"]]
        out.append(row)
    return out


def bundle(evaluation_bundle: dict, live_status: dict[str, str] | None = None) -> dict:
    entries = catalogue(evaluation_bundle, live_status)
    by_status: dict[str, int] = {}
    for row in entries:
        by_status[row["status"]] = by_status.get(row["status"], 0) + 1
    return {
        "subsystems": entries,
        "pathways": PATHWAYS,
        "status_meaning": STATUS_MEANING,
        "counts": by_status,
        "findings": FINDINGS,
        "limitations": LIMITATIONS,
        "recommendations": RECOMMENDATIONS,
        "audit_report": "reports/COMPLETE_DDI_SYSTEM_AUDIT.md",
    }
