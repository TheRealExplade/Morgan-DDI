"""Intended co-administration: an annotation, never a suppression.

What must hold: a covered finding keeps its mechanism, premises and tier and
changes only its framing; coverage is directional and mechanism-scoped; the
curated list refuses any row it cannot check; reach counts the two framings
separately and never adds intended effects to the risk totals.
"""

from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from ddi import phrases
from ddi.contracts.records import (
    IntendedCoadministration,
    Premise,
    PropertyClaim,
    Provenance,
    RuleFinding,
)
from ddi.data import intended as I
from ddi.report import reconcile as R
from ddi.report import render as X2
from ddi.report.tiering import assign_tier

BOOST, PI = "dk_BOOSTERAAAAAA-UHFFFAOYSA-N", "dk_PROTEASEBBBBB-UHFFFAOYSA-N"
PAIR = tuple(sorted((BOOST, PI)))
NAMES = {BOOST: "booster", PI: "protease"}
RET = Provenance(kind="retrieved", source="FDA:examples", as_of=date(2026, 5, 29))
CITE = [Provenance(kind="retrieved", source="RxNorm:MIN:1 (booster / protease)"),
        Provenance(kind="retrieved", source="FDA:EPC:Cytochrome P450 3A Inhibitor")]
DB = Path("data/ddi.sqlite")


def entry(**kw):
    base = dict(pair_key=PAIR, enhancer=BOOST, mechanism="cyp_inhibition", target="CYP3A",
                rationale="booster raises protease exposure (boosting)", provenance=CITE)
    base.update(kw)
    return IntendedCoadministration(**base)


def finding(perp=BOOST, vic=PI, mechanism="cyp_inhibition", value="CYP3A", rule="R-007"):
    field = "cyp_inhibitor" if mechanism.startswith("cyp") else "transporter_inhibitor"
    sub = "cyp_substrate" if mechanism.startswith("cyp") else "transporter_substrate"
    return RuleFinding(
        rule_id=rule, mechanism=mechanism, perpetrator=perp, victim=vic,
        direction="exposure to protease may increase, with risk of toxicity",
        premises=[Premise(statement=f"{NAMES[perp]}: {field} = {value} (strong)",
                          claim=PropertyClaim(field=field, value=value, strength="strong",
                                              provenance=RET)),
                  Premise(statement=f"{NAMES[vic]}: {sub} = {value} (strong)",
                          claim=PropertyClaim(field=sub, value=value, strength="strong",
                                              provenance=RET))],
        citation="Stockley's Drug Interactions, 9th ed. (2010), ch.1 pp.5, 7",
        exceptions=["Onset is fast."], weakest_premise_kind="retrieved",
        min_premise_confidence=None)


CLASSES = {"R-007": "mechanism", "R-004": "mechanism"}


# ------------------------------------------------------------- 1. contract

def test_enhancer_must_be_one_of_the_pair():
    with pytest.raises(ValidationError, match="enhancer"):
        entry(enhancer="dk_SOMEONEELSEXX-UHFFFAOYSA-N")


@pytest.mark.parametrize("prov", [
    [],
    [Provenance(kind="predicted", source="model:x", confidence=0.9, model_version="x")],
    [Provenance(kind="inferred", source="rule:R-007")],
])
def test_an_entry_needs_retrieved_provenance(prov):
    with pytest.raises(ValidationError, match="retrieved provenance"):
        entry(provenance=prov)


def test_pair_key_is_sorted_and_unresolved_is_refused():
    assert entry(pair_key=(PI, BOOST)).pair_key == PAIR
    with pytest.raises(ValidationError):
        entry(pair_key=("dk_unresolved_x", BOOST))


# ---------------------------------------------------------------- 2. X1

def test_covered_finding_keeps_mechanism_and_tier_and_changes_framing():
    out = R.reconcile(PAIR, findings=[finding()], evidence_classes=CLASSES, names=NAMES,
                      intended=[entry()])
    (c,) = out.claims
    assert c.framing == "intended_effect"
    assert c.mechanism == "cyp_inhibition"                       # mechanism intact
    assert c.tier == assign_tier("rule", premise_kind="retrieved",
                                 evidence_class="mechanism") == 2  # tier unchanged
    assert "booster: cyp_inhibitor = CYP3A" in c.text            # premises intact
    assert "INTENDED EFFECT" in c.text
    assert "risk of toxicity" not in c.text                      # risk framing replaced
    assert {p.source for p in CITE} <= {p.source for p in c.provenance}


def test_without_an_entry_the_same_finding_is_a_risk():
    out = R.reconcile(PAIR, findings=[finding()], evidence_classes=CLASSES, names=NAMES)
    assert out.claims[0].framing == "risk"
    assert "risk of toxicity" in out.claims[0].text


def test_annotation_never_suppresses():
    plain = R.reconcile(PAIR, findings=[finding()], evidence_classes=CLASSES, names=NAMES)
    marked = R.reconcile(PAIR, findings=[finding()], evidence_classes=CLASSES, names=NAMES,
                         intended=[entry()])
    assert len(plain.claims) == len(marked.claims) == 1
    assert plain.overall_status == marked.overall_status
    assert [c.tier for c in plain.claims] == [c.tier for c in marked.claims]


@pytest.mark.parametrize("f,why", [
    (finding(perp=PI, vic=BOOST), "reverse direction: the victim is not the enhancer"),
    (finding(mechanism="transporter_inhibition", value="P-gp", rule="R-004"),
     "a different mechanism"),
    (finding(value="CYP2D6"), "a different binding from the entry's target"),
])
def test_coverage_is_scoped(f, why):
    out = R.reconcile(PAIR, findings=[f], evidence_classes=CLASSES, names=NAMES,
                      intended=[entry()])
    assert out.claims[0].framing == "risk", why


def test_target_none_covers_any_binding_of_the_mechanism():
    out = R.reconcile(PAIR, findings=[finding(value="CYP2D6")], evidence_classes=CLASSES,
                      names=NAMES, intended=[entry(target=None)])
    assert out.claims[0].framing == "intended_effect"


def test_an_entry_for_another_pair_does_nothing():
    other = entry(pair_key=(BOOST, "dk_ZZZZZZZZZZZZZZ-UHFFFAOYSA-N"))
    out = R.reconcile(PAIR, findings=[finding()], evidence_classes=CLASSES, names=NAMES,
                      intended=[other])
    assert out.claims[0].framing == "risk"


def test_non_rule_claims_carry_no_framing():
    from ddi.contracts.records import DocumentedInteraction
    rec = DocumentedInteraction(pair_key=PAIR, status="documented", description=None,
                                mechanism_text="metabolism", severity_text="Major",
                                management_text=None, sources_searched=["DDInter2"],
                                provenance=[RET])
    out = R.reconcile(PAIR, documented=rec, evidence_classes={}, intended=[entry()])
    assert out.claims[0].framing is None


def test_mixed_pair_keeps_each_finding_s_own_framing():
    out = R.reconcile(PAIR, findings=[finding(), finding(perp=PI, vic=BOOST)],
                      evidence_classes=CLASSES, names=NAMES, intended=[entry()])
    assert sorted(c.framing for c in out.claims) == ["intended_effect", "risk"]


# ---------------------------------------------------------------- 3. X2

def test_rendered_intended_effect_is_labelled_and_sourced():
    out = R.reconcile(PAIR, findings=[finding()], evidence_classes=CLASSES, names=NAMES,
                      intended=[entry()])
    for audience in X2.AUDIENCES:
        text = X2.render(out, names=NAMES, audience=audience)
        assert "INTENDED EFFECT of a deliberate combination, not a risk" in text
        assert "RxNorm:MIN:1" in text and "FDA:EPC:" in text
        assert "tier 2" in text
        assert phrases.forbidden_hits(text) == []


# ------------------------------------------------------- 4. the curated file

def test_shipped_seed_loads_and_every_row_is_doubly_cited():
    rows = I.load_intended()
    assert len(rows) == 8
    for e in rows:
        sources = [p.source for p in e.provenance]
        assert any(s.startswith("RxNorm:MIN:") for s in sources)
        assert any(s.startswith("FDA:EPC:") and "Inhibitor" in s for s in sources)


def test_shipped_seed_names_the_boosters_and_not_the_uncitable():
    text = I.INTENDED_CSV.read_text(encoding="utf-8")
    body = [ln for ln in text.splitlines() if not ln.startswith("#")]
    pairs = {tuple(sorted(ln.split(",")[:2])) for ln in body[1:]}
    assert ("cobicistat", "darunavir") in pairs and ("lopinavir", "ritonavir") in pairs
    assert ("darunavir", "ritonavir") not in pairs        # no citation in the ingest
    assert "ritonavir + darunavir" in text                 # ...and listed as needing one


def _write(tmp_path, row):
    p = tmp_path / "i.csv"
    p.write_text(",".join(I.COLUMNS) + "\n" + ",".join(row) + "\n", encoding="utf-8")
    return p


GOOD = ["booster", "protease", BOOST, PI, "booster", "cyp_inhibition", "CYP3A", "boosting",
        "1", "booster / protease", "2", "Cytochrome P450 3A Inhibitor", "2026-11-21", "me"]


@pytest.mark.parametrize("i,value,match", [
    (4, "nobody", "enhancer must be"),
    (5, "magic", "MechanismCode"),
    (9, "booster / protease / extra", "two-ingredient"),
    (9, "amlodipine / atorvastatin", "two-ingredient"),
    (11, "Calcium Channel Blocker", "does not name an inhibition"),
    (8, "", "both citations are required"),
    (13, "", "both citations are required"),
])
def test_loader_refuses_an_uncheckable_row(tmp_path, i, value, match):
    row = list(GOOD)
    row[i] = value
    with pytest.raises(ValueError, match=match):
        I.load_intended(_write(tmp_path, row))


def test_loader_accepts_a_good_row_and_refuses_duplicates(tmp_path):
    assert len(I.load_intended(_write(tmp_path, GOOD))) == 1
    p = tmp_path / "d.csv"
    p.write_text(",".join(I.COLUMNS) + "\n" + ",".join(GOOD) + "\n" + ",".join(GOOD) + "\n",
                 encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        I.load_intended(p)


def test_missing_file_means_no_entries(tmp_path):
    assert I.load_intended(tmp_path / "absent.csv") == []


# ---------------------------------------------------- 5. reach and the scan

@pytest.mark.skipif(not DB.exists(), reason="needs the local store (make data); an "
                    "environment gap, not a human blocker")
def test_intended_effects_never_count_toward_risk_totals():
    from ddi.reasoning.reach import compute
    plain, marked = compute(intended=[]), compute()
    for pop in ("path_a_documented", "path_b_undocumented_ddinter_covers_both",
                "path_b_undocumented_ddinter_does_not_cover_both"):
        p, m = plain[pop], marked[pop]
        assert p["pairs_with_intended_effect_finding"] == 0
        assert p["pairs_with_any_finding"] == m["pairs_with_any_finding"]   # nothing hidden
        # a pair leaves the risk total only if ALL its findings became intended
        assert m["pairs_with_risk_finding"] <= p["pairs_with_risk_finding"]
        assert (p["pairs_with_risk_finding"] - m["pairs_with_risk_finding"]
                <= m["pairs_with_intended_effect_finding"])
    assert "cobicistat + darunavir" in \
        marked["path_b_undocumented_ddinter_covers_both"]["intended_effect_pairs"]
    assert "dextromethorphan + quinidine" in marked["path_a_documented"]["intended_effect_pairs"]


def test_labelled_targets_reads_only_inhibition_classes():
    from ddi.reasoning.coadmin_scan import labelled_targets
    assert labelled_targets(["Cytochrome P450 3A Inhibitor", "Protease Inhibitor"]) == \
        {"CYP3A": "Cytochrome P450 3A Inhibitor"}
    assert labelled_targets(["Cytochrome P450 2D6 Inhibitor"]) == \
        {"CYP2D6": "Cytochrome P450 2D6 Inhibitor"}
    assert labelled_targets(["Macrolide Antimicrobial", "Calcium Channel Blocker"]) == {}
    assert labelled_targets(["P-Glycoprotein Inhibitor"]) == {"P-gp": "P-Glycoprotein Inhibitor"}


class _FakeEvidence:
    """RxNorm/RxClass answers keyed by drug NAME, mapped through the store."""

    def __init__(self, names, rxcuis, mins, epcs):
        by_name = {n: k for k, n in names.items()}
        self._rx = {rxcuis.get(by_name.get(n)): n for n in set(mins) | set(epcs)}
        self.mins_by, self.epc_by = mins, epcs

    def mins(self, rxcui):
        return self.mins_by.get(self._rx.get(rxcui), {})

    def epc(self, rxcui):
        return self.epc_by.get(self._rx.get(rxcui), [])


@pytest.mark.skipif(not DB.exists(), reason="needs the local store (make data); an "
                    "environment gap, not a human blocker")
def test_scan_categories_follow_the_signals_not_a_judgement():
    from ddi.reasoning import coadmin_scan as C
    from ddi.reasoning.reach import universe
    u = universe()
    min_ = {"99": "cobicistat / darunavir"}
    ev = _FakeEvidence(u["names"], u["rxcuis"],
                       mins={"cobicistat": min_, "darunavir": min_},
                       epcs={"cobicistat": ["Cytochrome P450 3A Inhibitor"]})
    r = C.scan(evidence=ev)
    rows = {row["pair"]: row for pop in r["populations"].values()
            for row in pop["candidates"]}
    assert rows["cobicistat + darunavir"]["category"] == "A"
    assert any("RxNorm fixed-dose" in x for x in rows["cobicistat + darunavir"]["reasons"])
    # without the class signal the same pair is only a fixed-dose combination
    ev2 = _FakeEvidence(u["names"], u["rxcuis"],
                        mins={"cobicistat": min_, "darunavir": min_}, epcs={})
    rows2 = {row["pair"]: row for pop in C.scan(evidence=ev2)["populations"].values()
             for row in pop["candidates"]}
    assert rows2["cobicistat + darunavir"]["category"] == "C"
    # probenecid has no class to cite: a named blind spot (E), never silently absent
    assert any(row["category"] == "E" and "probenecid" in row["pair"]
               for row in rows2.values())
