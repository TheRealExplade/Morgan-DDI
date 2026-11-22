"""The four end-to-end smoke cases from the spec, plus the case that fires.

The rule base is cited now (Stockley's ch.1, R-004/R-007/R-008 active), so
the skips no longer say "blocked on citations". Each case runs the real
pipeline — D3 properties from the local store, R2, X1, X2 — and skips at
RUN TIME only if the data it needs is still missing, naming that blocker:

| case                    | expect                                   | state today |
|-------------------------|------------------------------------------|-------------|
| apixaban + fluconazole  | CYP3A/P-gp route, premises marked        | skip: no D3 claim for apixaban |
| warfarin + aspirin      | no CYP route claimed                     | runs        |
| warfarin + aspirin      | a PD conclusion                          | skip: pd_flags rows AND a bleeding rule |
| warfarin + fluconazole  | R-007 on CYP2C9, tier 2, retrieved       | runs        |
| two novel structures    | tiered claim or abstention               | runs        |
| pair with no evidence   | one of the four permitted phrasings      | runs        |

A skip whose reason names a blocker is a record; a deleted test is a silence.
"""

from datetime import date
from pathlib import Path

import pytest

from ddi import phrases
from ddi.contracts.records import (
    DocumentedInteraction,
    PairPrediction,
    Provenance,
)
from ddi.reasoning.engine import EngineReport, fire, load_templates
from ddi.report import reconcile as R
from ddi.report import render as X2

A = "dk_NOVELAAAAAAAAA-UHFFFAOYSA-N"
B = "dk_NOVELBBBBBBBBB-UHFFFAOYSA-N"
PAIR = tuple(sorted((A, B)))
NAMES = {A: "novel-a", B: "novel-b"}

DB = Path("data/ddi.sqlite")
needs_store = pytest.mark.skipif(
    not DB.exists(), reason="needs the local store (make data); an environment gap, "
                            "not a human blocker")

APIXABAN_BLOCKER = (
    "BLOCKED ON DATA: apixaban carries no property claim in any ingested source — the "
    "FDA tables do not list it — so no rule has a premise for it. Needs a D3 source "
    "that documents apixaban's CYP3A / P-gp substrate status (Stockley's Tables "
    "1.4/1.6 if they list it, ChEMBL, or the FDA label). The rule base is cited and "
    "R-004/R-007 are active: not a code gap.")
PD_BLOCKER = (
    "BLOCKED ON A HUMAN, twice: (1) data/curated/pd_flags.csv has no rows, and (2) no "
    "cited rule covers anticoagulant + antiplatelet — chapter 1 does not list bleeding, "
    "and R-013 binds one SHARED flag, which this pair does not have. Needs pd_flags "
    "rows and a bleeding rule cited from the anticoagulants chapter. Not a code gap.")


def _real(*names):
    """(drug_keys, names, DrugProperties), resolved exactly as `ddi check` does."""
    from ddi import cli
    from ddi.data.properties import properties
    svc = cli.default_services()
    drugs = [svc.resolve(n) for n in names]
    assert all(d.identity_status == "verified" for d in drugs), names
    return ([d.drug_key for d in drugs], {d.drug_key: d.canonical_name for d in drugs},
            [properties(d.drug_key, store=svc.store) for d in drugs])


def _mechanistic(*names):
    keys, label, props = _real(*names)
    tpls = [t for t in load_templates() if t.can_fire]
    rep = EngineReport()
    findings = fire(props[0], props[1], templates=tpls, names=label, report=rep)
    result = R.reconcile(tuple(sorted(keys)), findings=findings, names=label,
                         evidence_classes={t.rule_id: t.evidence_class for t in tpls},
                         premises_incomplete=len(+rep.discarded_incomplete))
    return keys, label, props, findings, result


@needs_store
def test_apixaban_fluconazole_shows_a_cyp3a_or_pgp_route():
    """Expected: a CYP3A / P-gp route, every premise marked with its kind."""
    keys, label, props, findings, result = _mechanistic("fluconazole", "apixaban")
    if not props[1].claims:
        pytest.skip(APIXABAN_BLOCKER)
    routes = {p.claim.value for f in findings for p in f.premises}
    assert routes & {"CYP3A", "P-gp"}, routes
    for f in findings:
        assert f.weakest_premise_kind in ("retrieved", "predicted")
        assert all(p.claim.provenance.kind in ("retrieved", "predicted") for p in f.premises)


@needs_store
def test_warfarin_aspirin_claims_no_cyp_route():
    """The half of the PD case that is checkable today: whatever the PD route
    says, R2 must not invent a CYP mechanism for this pair."""
    _, label, _, findings, result = _mechanistic("warfarin", "aspirin")
    assert not any(f.mechanism.startswith("cyp_") for f in findings)
    assert not any(c.mechanism and c.mechanism.startswith("cyp_") for c in result.claims)
    text = X2.render(result, names=label)
    assert phrases.NO_MECHANISM in text and phrases.forbidden_hits(text) == []


@needs_store
def test_warfarin_aspirin_reaches_a_pd_conclusion():
    """Expected: a pharmacodynamic finding (additive bleeding risk)."""
    from ddi.data.properties import load_pd_flags
    pd_rules = [t for t in load_templates() if t.can_fire and t.mechanism.startswith("pd_")]
    if not load_pd_flags() or not pd_rules:
        pytest.skip(PD_BLOCKER)
    _, _, _, findings, _ = _mechanistic("warfarin", "aspirin")
    assert any(f.mechanism.startswith("pd_") for f in findings)


@needs_store
def test_warfarin_fluconazole_fires_r007_on_cyp2c9_from_retrieved_premises():
    """Real rule output on real data: the case that runs end to end today."""
    keys, label, _, findings, result = _mechanistic("warfarin", "fluconazole")
    r007 = [f for f in findings if f.rule_id == "R-007"]
    assert len(r007) == 1
    f = r007[0]
    assert label[f.perpetrator] == "fluconazole" and label[f.victim] == "warfarin"
    assert {p.claim.value for p in f.premises} == {"CYP2C9"}
    assert f.weakest_premise_kind == "retrieved" and f.min_premise_confidence is None
    assert "ch.1 pp.5, 7" in f.citation
    assert f.exceptions                                   # rendered, never applied
    assert [c.tier for c in result.claims] == [2]
    text = X2.render(result, names=label)
    assert "[tier 2" in text and "FDA:" in text and "rule:R-007" in text
    assert phrases.forbidden_hits(text) == []


def test_two_novel_structures_abstain_rather_than_guess():
    """Nothing documented, no properties, model out of domain: the system
    abstains and says which route stayed silent and why."""
    pred = PairPrediction(pair_key=PAIR, label="abstained", calibrated_probability=None,
                          in_applicability_domain=False, max_train_tanimoto=0.12,
                          model_version="p2-v1")
    rec = DocumentedInteraction(
        pair_key=PAIR, status="unavailable",
        description="No ingested source covers both drugs; absence of a record means "
                    "nothing.",
        mechanism_text=None, severity_text=None, management_text=None,
        sources_searched=["DDInter2"], provenance=[])
    out = R.reconcile(PAIR, documented=rec, prediction=pred, evidence_classes={})

    assert out.claims == []
    assert out.abstained is True
    assert out.overall_status == "insufficient_information"
    assert phrases.OUTSIDE_DOMAIN in out.notes
    assert any(n.startswith("No interaction record found") for n in out.notes)

    text = X2.render(out, names=NAMES)
    assert phrases.forbidden_hits(text) == []
    assert "insufficient information" in text
    assert "Outside the model's applicability domain" in text


def test_a_pair_with_no_evidence_uses_a_permitted_phrasing():
    """Both drugs known to the interaction source, no record, no route, no
    model: assessed, nothing found — in the permitted words only."""
    rec = DocumentedInteraction(
        pair_key=PAIR, status="not_documented", description=None, mechanism_text=None,
        severity_text=None, management_text=None, sources_searched=["DDInter2"],
        provenance=[Provenance(kind="retrieved", source="DDInter2:no-record-for-pair",
                               as_of=date(2026, 11, 20))])
    out = R.reconcile(PAIR, documented=rec, evidence_classes={})
    assert out.overall_status == "inconclusive"
    assert out.claims == []

    text = X2.render(out, names=NAMES)
    assert phrases.forbidden_hits(text) == []
    permitted = ("No interaction record found in the sources searched (DDInter2).",
                 phrases.NO_MECHANISM)
    for p in permitted:
        assert p in text
    # nothing beyond the permitted negatives is asserted about the pair
    assert "no interaction" not in text.lower().replace(
        "no interaction record found in the sources searched", "")


def test_the_skip_reasons_name_a_blocker_not_a_code_gap():
    """Guards the honesty of the runtime skips above: if a reason stops saying
    what is blocked, this fails."""
    for reason in (APIXABAN_BLOCKER, PD_BLOCKER):
        assert reason.startswith("BLOCKED ON")
        assert "not a code gap" in reason.lower()
