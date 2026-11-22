import ast
from datetime import date
from pathlib import Path

import pytest
from pydantic import BaseModel, ValidationError

from ddi.contracts import records as R

RETRIEVED = R.Provenance(kind="retrieved", source="DDInter", as_of=date(2026, 1, 1))
PREDICTED = R.Provenance(kind="predicted", source="model:p1-v1", confidence=0.7,
                         model_version="p1-v1")
CLAIM = R.PropertyClaim(field="cyp_inhibitor", value="CYP3A4", strength="strong",
                        provenance=RETRIEVED)


def _examples() -> dict[type[BaseModel], BaseModel]:
    return {
        R.Provenance: PREDICTED,
        R.Drug: R.Drug(
            drug_key="dk_SUBDBMMJDZJVOS-DEOSSOPVSA-N", canonical_name="esomeprazole",
            rxcui="283742", pubchem_cid=9568614, chembl_id=None,
            smiles_raw="CC1=CN=C(C(=C1OC)C)C[S@](=O)C2=NC3=C(N2)C=C(C=C3)OC",
            smiles_std="COc1ccc2[nH]c([S@@](=O)Cc3ncc(C)c(OC)c3C)nc2c1",
            inchikey="SUBDBMMJDZJVOS-DEOSSOPVSA-N", inchikey_skeleton="SUBDBMMJDZJVOS",
            modality="small_molecule", identity_status="verified",
            structure_status="available", provenance=[RETRIEVED]),
        R.Representation: R.Representation(drug_key="dk_x", ecfp4_bits=[0, 1] * 512,
                                           ecfp4_counts=[0, 2] * 512,
                                           fcfp4_bits=[1, 0] * 512,
                                           descriptors={"mw": 345.4},
                                           standardizer_version="s-v1"),
        R.PropertyClaim: CLAIM,
        R.DrugProperties: R.DrugProperties(drug_key="dk_x", claims=[CLAIM],
                                           coverage={"cyp_inhibitor": "partial",
                                                     "pd_flag": "none"}),
        R.DocumentedInteraction: R.DocumentedInteraction(
            pair_key=("dk_b", "dk_a"), status="not_documented", description=None,
            mechanism_text=None, severity_text=None, management_text=None,
            sources_searched=["DDInter"], provenance=[RETRIEVED]),
        R.Premise: R.Premise(statement="A inhibits CYP3A4", claim=CLAIM),
        R.RuleFinding: R.RuleFinding(
            rule_id="R-001", mechanism="cyp_inhibition", perpetrator="dk_a",
            victim="dk_b", direction="increase", premises=[R.Premise(statement="s", claim=CLAIM)],
            citation="Stockley2010:T1.3 p.4", exceptions=[],
            weakest_premise_kind="retrieved", min_premise_confidence=None),
        R.PairPrediction: R.PairPrediction(
            pair_key=("dk_b", "dk_a"), label="no_positive_signal",
            calibrated_probability=0.1, in_applicability_domain=True,
            max_train_tanimoto=0.55, model_version="p2-v1"),
        R.IntendedCoadministration: R.IntendedCoadministration(
            pair_key=("dk_b", "dk_a"), enhancer="dk_a", mechanism="cyp_inhibition",
            target="CYP3A", rationale="boosting", provenance=[RETRIEVED]),
        R.Claim: R.Claim(text="t", mechanism=None, tier=2, confidence_band="moderate",
                         provenance=[RETRIEVED, PREDICTED]),
        R.ReconciledPair: R.ReconciledPair(
            pair_key=("dk_b", "dk_a"),
            claims=[R.Claim(text="t", mechanism="pd_additive", tier=3,
                            confidence_band="low", provenance=[PREDICTED])],
            disagreements=[], overall_status="predicted", abstained=False),
    }


def test_every_record_has_an_example():
    models = {v for v in vars(R).values()
              if isinstance(v, type) and issubclass(v, BaseModel) and v is not BaseModel}
    assert models == set(_examples())


@pytest.mark.parametrize("model", [R.DocumentedInteraction, R.PairPrediction,
                                   R.ReconciledPair],
                         ids=lambda m: m.__name__)
# IntendedCoadministration's sorting is tested in test_intended.py: swapping in an
# unrelated pair here would (correctly) fail its enhancer-in-pair check first.
def test_pair_key_sorted_at_construction(model):
    rec = _examples()[model]
    assert rec.pair_key == ("dk_a", "dk_b")
    data = rec.model_dump()
    data["pair_key"] = ("b", "a")
    assert model.model_validate(data).pair_key == ("a", "b")


def test_retrieved_provenance_with_confidence_raises():
    with pytest.raises(ValidationError, match="must not carry a confidence"):
        R.Provenance(kind="retrieved", source="DDInter", confidence=0.9)


def test_inferred_provenance_with_confidence_raises():
    with pytest.raises(ValidationError, match="must not carry a confidence"):
        R.Provenance(kind="inferred", source="rule:R-001", confidence=0.9)


def test_predicted_provenance_without_confidence_raises():
    with pytest.raises(ValidationError, match="must carry a confidence"):
        R.Provenance(kind="predicted", source="model:p1-v1")


def test_claim_tier_has_no_default():
    with pytest.raises(ValidationError, match="tier"):
        R.Claim(text="t", mechanism=None, confidence_band="low", provenance=[])


@pytest.mark.parametrize("model", list(_examples()), ids=lambda m: m.__name__)
def test_round_trip_json(model):
    rec = _examples()[model]
    again = model.model_validate_json(rec.model_dump_json())
    assert again == rec


def test_round_trip_does_not_bypass_invariant_4():
    bad = PREDICTED.model_dump_json().replace('"predicted"', '"retrieved"')
    with pytest.raises(ValidationError):
        R.Provenance.model_validate_json(bad)


def _drug(**kw):
    base = _examples()[R.Drug].model_dump()
    base.update(kw)
    return R.Drug.model_validate(base)


MIXTURE = dict(drug_key="dk_rx_214183", modality="mixture", structure_status="not_applicable",
               inchikey=None, inchikey_skeleton=None, smiles_raw=None, smiles_std=None,
               pubchem_cid=None,
               ingredients=["dk_RZVAJINKPMORJF-UHFFFAOYSA-N", "dk_BRUQQQPBMZOVGD-XFKAJCMBSA-N"])
AMBIGUOUS = dict(drug_key="dk_unresolved_levo", identity_status="ambiguous",
                 modality="unknown", structure_status="unavailable", rxcui=None,
                 inchikey=None, inchikey_skeleton=None, smiles_raw=None, smiles_std=None,
                 pubchem_cid=None,
                 candidates=["dk_XUIIKFGFIJCVMT-LBPRGKRZSA-N", "dk_GSDSWSVVBLHKDQ-JTQLQIEISA-N"])


@pytest.mark.parametrize("kw", [MIXTURE, AMBIGUOUS], ids=["mixture", "ambiguous"])
def test_drug_new_shapes_round_trip(kw):
    d = _drug(**kw)
    assert R.Drug.model_validate_json(d.model_dump_json()) == d


def test_mixture_requires_ingredients():
    with pytest.raises(ValidationError, match="ingredients are set iff"):
        _drug(**{**MIXTURE, "ingredients": []})


def test_ingredients_only_on_mixtures():
    with pytest.raises(ValidationError, match="ingredients are set iff"):
        _drug(ingredients=["dk_x"])


def test_ambiguous_must_list_candidates():
    with pytest.raises(ValidationError, match="must list the candidates"):
        _drug(**{**AMBIGUOUS, "candidates": []})


def test_unresolved_key_is_never_verified():
    with pytest.raises(ValidationError, match="unresolved key can never be verified"):
        _drug(drug_key="dk_unresolved_levo", identity_status="verified")


# Invariant 5: a dk_unresolved_ key never enters an analysed pair_key.

@pytest.mark.parametrize("model", [R.PairPrediction, R.ReconciledPair],
                         ids=lambda m: m.__name__)
def test_unresolved_key_never_in_analysed_pair(model):
    data = _examples()[model].model_dump()
    data["pair_key"] = ("dk_a", "dk_unresolved_levo")
    with pytest.raises(ValidationError, match="analysed pair_key"):
        model.model_validate(data)


def test_unresolved_key_in_interaction_only_as_stop_record():
    data = _examples()[R.DocumentedInteraction].model_dump()
    data["pair_key"] = ("dk_unresolved_levo", "dk_a")
    data["status"] = "not_documented"
    with pytest.raises(ValidationError, match="identity_unresolved"):
        R.DocumentedInteraction.model_validate(data)
    data["status"] = "identity_unresolved"
    assert R.DocumentedInteraction.model_validate(data).pair_key == ("dk_a", "dk_unresolved_levo")


def test_contracts_import_nothing_from_ddi():
    tree = ast.parse(Path(R.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert not any(a.name.split(".")[0] == "ddi" for a in node.names)
        if isinstance(node, ast.ImportFrom):
            assert node.level == 0 and (node.module or "").split(".")[0] != "ddi"
