"""Stockley's ch.1 CYP ingest: the file's own columns are respected, nothing is
inferred, and the FDA claims beside it are never disturbed."""

import csv
from types import SimpleNamespace as NS

import pytest

from ddi.contracts.records import Drug, PropertyClaim, Provenance
from ddi.data import stockley as SK
from ddi.data.store import Store

CITE = {"1.2": "Stockley's Drug Interactions, 9th ed. (2010), ch.1 Table 1.2, p.4",
        "1.3": "Stockley's Drug Interactions, 9th ed. (2010), ch.1 Table 1.3, p.6",
        "1.4": "Stockley's Drug Interactions, 9th ed. (2010), ch.1 Table 1.4, p.6"}


def _row(name, field, value, table="1.4", kind="drug", parent="", hint="", probe=""):
    return dict(entry_name=name, resolve_hint=hint, entity_kind=kind, parent_class=parent,
                field=field, value=value, preferred_in_vivo_substrate=probe,
                provenance="retrieved", source="stockleys_9e_ch1", source_table=table,
                citation=CITE[table], needs_review="true")


ROWS = [
    _row("Azoles", "cyp_inhibitor", "CYP3A4", kind="class"),
    _row("Itraconazole", "cyp_inhibitor", "CYP3A4", parent="Azoles"),
    _row("Protease inhibitors", "cyp_inhibitor", "CYP3A4", kind="class_no_members"),
    _row("Grapefruit juice", "cyp_inhibitor", "CYP3A4", kind="food"),
    _row("Midazolam", "cyp_substrate", "CYP3A4", parent="Benzodiazepines", probe="true"),
    _row("S-Warfarin", "cyp_substrate", "CYP2C9", table="1.3", hint="warfarin", probe="true"),
    _row("R-Warfarin", "cyp_substrate", "CYP1A2", table="1.2", hint="warfarin"),
    _row("Disulfiram", "cyp_inhibitor", "CYP2E1", table="1.3"),
]


def _write(tmp_path, rows):
    p = tmp_path / "s.csv"
    with p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=SK.COLUMNS)
        w.writeheader()
        w.writerows(rows)
    return p


def _drug(name):
    return Drug(drug_key=f"dk_{name}", canonical_name=name, rxcui=None, pubchem_cid=None,
                chembl_id=None, smiles_raw=None, smiles_std=None, inchikey=None,
                inchikey_skeleton=None, modality="small_molecule", identity_status="verified",
                structure_status="unavailable",
                provenance=[Provenance(kind="retrieved", source="test")])


class Registry:
    def __init__(self):
        self.asked = []

    def resolve(self, name):
        self.asked.append(name)
        return _drug(name.lower())


@pytest.fixture
def run(tmp_path):
    st = Store(f"sqlite:///{tmp_path / 't.sqlite'}")
    st.put_drug(_drug("midazolam"))
    fda = PropertyClaim(field="cyp_substrate", value="CYP3A", strength="strong",
                        provenance=Provenance(kind="retrieved", source="FDA:examples"))
    st.put_claims("dk_midazolam", [fda])
    reg = Registry()
    rep = SK.ingest(st, reg, path=_write(tmp_path, ROWS))
    return st, reg, rep


def test_only_drug_rows_are_resolved(run):
    _, reg, rep = run
    assert set(reg.asked) <= {"Disulfiram", "Itraconazole", "Midazolam", "warfarin"}
    assert not {"Azoles", "Protease inhibitors", "Grapefruit juice", "S-Warfarin",
                "R-Warfarin"} & set(reg.asked)
    assert "Azoles (class)" in rep.class_rows and "Protease inhibitors (class_no_members)" in rep.class_rows
    assert rep.out_of_scope_rows == ["Grapefruit juice (food)"]


def test_class_claims_are_never_extended_to_members(run):
    st, _, _ = run
    # Only the listed member carries the claim; the class row created nothing.
    assert {c.value for c in st.get_claims("dk_itraconazole")} == {"CYP3A"}
    assert st.get_drug("dk_azoles") is None and st.get_drug("dk_protease inhibitors") is None


def test_resolve_hint_merges_stereo_entries_onto_one_drug(run):
    st, _, rep = run
    assert {(c.value, c.provenance.source) for c in st.get_claims("dk_warfarin")} == \
        {("CYP2C9", "Stockley2010:T1.3"), ("CYP1A2", "Stockley2010:T1.2")}
    assert "S-Warfarin -> warfarin" in rep.hinted and st.get_drug("dk_s-warfarin") is None


def test_claims_keep_review_parent_and_probe_and_are_ungraded(run):
    st, _, rep = run
    m = [c for c in st.get_claims("dk_midazolam") if c.provenance.source.startswith("Stockley")]
    (c,) = m
    assert c.value == "CYP3A" and c.strength == "unknown" and c.provenance.kind == "retrieved"
    assert c.needs_review and c.probe_substrate and c.parent_class == "Benzodiazepines"
    assert rep.needs_review == rep.claims


def test_fda_claims_beside_it_are_untouched(run):
    st, _, _ = run
    fda = [c for c in st.get_claims("dk_midazolam") if c.provenance.source == "FDA:examples"]
    assert len(fda) == 1 and fda[0].strength == "strong" and not fda[0].needs_review


def test_enzyme_outside_the_frozen_vocabulary_is_held_not_coerced(run):
    st, _, rep = run
    assert rep.held_outside_vocabulary == ["Disulfiram: cyp_inhibitor CYP2E1 (Table 1.3)"]
    assert st.get_claims("dk_disulfiram") == []


@pytest.mark.parametrize("change, msg", [
    ({"entity_kind": "plant"}, "unknown entity_kind"),
    ({"provenance": "inferred"}, "retrieved"),
    ({"citation": "Stockley's, somewhere"}, "table and printed page"),
    ({"field": "cyp_inhibitor", "preferred_in_vivo_substrate": "true"}, "probe substrate"),
])
def test_malformed_rows_are_refused(tmp_path, change, msg):
    with pytest.raises(ValueError, match=msg):
        SK.load_rows(_write(tmp_path, [{**_row("Midazolam", "cyp_substrate", "CYP3A4"), **change}]))


def test_contract_probe_flag_is_substrate_only():
    with pytest.raises(ValueError, match="cyp_substrate"):
        PropertyClaim(field="cyp_inhibitor", value="CYP3A", probe_substrate=True,
                      provenance=Provenance(kind="retrieved", source="Stockley2010:T1.4"))


def test_shipped_file_parses_with_the_documented_shape():
    rows = SK.load_rows()
    assert len(rows) == 276 and sum(r.entity_kind == "drug" for r in rows) == 234
    assert all(r.needs_review for r in rows)
    assert len({r.entry_name for r in rows if r.entity_kind == "drug"}) == 178


def test_review_marker_reaches_the_rendered_premise():
    from ddi.reasoning.engine import PremiseSpec, _premise_sentence
    c = PropertyClaim(field="cyp_substrate", value="CYP3A", needs_review=True,
                      provenance=Provenance(kind="retrieved", source="Stockley2010:T1.4"))
    s = _premise_sentence(PremiseSpec(field="cyp_substrate", var_drug="B"), c, "midazolam")
    assert "awaiting pharmacologist review" in s
    assert NS  # keep import used
