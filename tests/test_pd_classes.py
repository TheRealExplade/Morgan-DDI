"""PD flags from RxClass, and the evidence-family split that keeps them from
moving any metabolic denominator.

These run without the local store: the split is tested on a throwaway SQLite
store, and the ingest's map logic on hand-built class facts."""

from datetime import date

import pytest

from ddi.contracts.records import Drug, PropertyClaim, Provenance
from ddi.data import pd_classes as PD
from ddi.data import properties as P
from ddi.data.sources.rxclass import ClassFact

VOCAB = ("anticoagulant", "antiplatelet", "qt_prolonging", "serotonergic",
         "cns_depressant", "hyperkalaemic", "nephrotoxic")


def _write_map(tmp_path, flags, measurement_only=None, rationale="x"):
    import yaml
    doc = {"version": "t",
           "flags": {f: {"rationale": rationale, "classes": cs} for f, cs in flags.items()}}
    if measurement_only:
        doc["measurement_only"] = {f: {"rationale": "m", "classes": cs}
                                   for f, cs in measurement_only.items()}
    p = tmp_path / "map.yaml"
    p.write_text(yaml.safe_dump(doc), encoding="utf-8")
    return p


VKA = {"type": "EPC", "id": "N0000175476", "name": "Vitamin K Antagonist"}
NSAID = {"type": "EPC", "id": "N0000175722", "name": "Nonsteroidal Anti-inflammatory Drug"}


def test_shipped_map_loads_and_keeps_out_of_vocabulary_flags_measurement_only():
    m = PD.load_map(vocabulary=VOCAB)
    assert set(m.flags) <= set(VOCAB)
    assert {"thrombolytic", "nsaid", "ssri"} <= set(m.measurement_only)
    assert not set(m.measurement_only) & set(VOCAB)


def test_map_refuses_a_flag_outside_the_contract_vocabulary(tmp_path):
    p = _write_map(tmp_path, {"nsaid": [NSAID]})
    with pytest.raises(ValueError, match="not in the contract's pd_flag vocabulary"):
        PD.load_map(p, vocabulary=VOCAB)


def test_map_requires_a_rationale(tmp_path):
    p = _write_map(tmp_path, {"anticoagulant": [VKA]}, rationale="")
    with pytest.raises(ValueError, match="rationale"):
        PD.load_map(p, vocabulary=VOCAB)


def test_a_renamed_class_fails_loudly(tmp_path):
    m = PD.load_map(_write_map(tmp_path, {"anticoagulant": [VKA]}), vocabulary=VOCAB)
    renamed = ClassFact("FDASPL", "EPC", "N0000175476", "Something Else")
    with pytest.raises(ValueError, match="mapped as"):
        m.assign({renamed})


def test_measurement_only_flags_are_never_assigned_for_ingest(tmp_path):
    m = PD.load_map(_write_map(tmp_path, {"anticoagulant": [VKA]}, {"nsaid": [NSAID]}),
                    vocabulary=VOCAB)
    fact = ClassFact("FDASPL", "EPC", "N0000175722", "Nonsteroidal Anti-inflammatory Drug")
    assert m.assign({fact}) == {}
    assert set(m.assign({fact}, include_measurement_only=True)) == {"nsaid"}


def test_claims_are_retrieved_and_name_their_class():
    fact = ClassFact("FDASPL", "EPC", "N0000175476", "Vitamin K Antagonist")
    (c,) = PD.claims_for({"anticoagulant": [fact]}, date(2026, 11, 22))
    assert c.field == "pd_flag" and c.value == "anticoagulant" and c.strength == "unknown"
    assert c.provenance.kind == "retrieved" and c.provenance.confidence is None
    assert c.provenance.source == "RxClass:FDASPL:EPC:N0000175476"


def test_rule_family_and_characterised_for():
    assert P.rule_family({"cyp_inhibitor", "cyp_substrate"}) == "metabolic"
    assert P.rule_family({"pd_flag"}) == "pharmacodynamic"
    assert P.rule_family({"pd_flag", "cyp_substrate"}) is None
    pd = PropertyClaim(field="pd_flag", value="anticoagulant",
                       provenance=Provenance(kind="retrieved", source="RxClass:x"))
    assert P.characterised_for([pd], "pharmacodynamic")
    assert not P.characterised_for([pd], "metabolic")


def _drug(key, name):
    return Drug(drug_key=key, canonical_name=name, rxcui=None, pubchem_cid=None,
                chembl_id=None, smiles_raw=None, smiles_std=None, inchikey=None,
                inchikey_skeleton=None, modality="small_molecule", identity_status="verified",
                structure_status="unavailable",
                provenance=[Provenance(kind="retrieved", source="test")])


def test_pd_flags_do_not_move_the_metabolic_population(tmp_path):
    """The invariant the split exists for: ingesting pharmacodynamic flags adds a
    pharmacodynamic population and leaves the metabolic one exactly as it was."""
    from ddi.data.store import Store
    from ddi.reasoning.reach import universe
    st = Store(f"sqlite:///{tmp_path / 't.sqlite'}")
    for k, n in (("dk_a", "a"), ("dk_b", "b"), ("dk_c", "c"), ("dk_d", "d")):
        st.put_drug(_drug(k, n))

    def claim(field, value, src):
        return PropertyClaim(field=field, value=value,
                             provenance=Provenance(kind="retrieved", source=src))
    st.put_claims("dk_a", [claim("cyp_inhibitor", "CYP3A", "FDA:examples")])
    st.put_claims("dk_b", [claim("cyp_substrate", "CYP3A", "FDA:examples")])
    before = universe(st, "metabolic")["characterised"]
    st.put_claims("dk_b", [claim("pd_flag", "anticoagulant", "RxClass:FDASPL:EPC:N1")])
    st.put_claims("dk_c", [claim("pd_flag", "antiplatelet", "RxClass:FDASPL:EPC:N2")])
    st.put_claims("dk_d", [claim("pd_flag", "antiplatelet", "RxClass:FDASPL:EPC:N2")])
    assert universe(st, "metabolic")["characterised"] == before == ["dk_a", "dk_b"]
    assert universe(st, "pharmacodynamic")["characterised"] == ["dk_b", "dk_c", "dk_d"]
    with pytest.raises(ValueError, match="unknown evidence family"):
        universe(st, "everything")
