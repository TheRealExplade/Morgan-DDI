"""The shared standardiser. Pure: no network, no fixtures."""

import ast
from pathlib import Path

import pytest

from ddi.data.chem import standardize as S

# Single-enantiomer drugs whose stereochemistry RDKit's TautomerEnumerator
# (default parameters) deletes. Identity must keep it: see DECISIONS.md.
CHIRAL = {
    "levodopa": "N[C@@H](Cc1ccc(O)c(O)c1)C(=O)O",
    "clopidogrel": "COC(=O)[C@H](c1ccccc1Cl)N1CCc2sccc2C1",
    "levothyroxine": "N[C@@H](Cc1cc(I)c(Oc2cc(I)c(O)c(I)c2)c(I)c1)C(=O)O",
    "naproxen": "C[C@H](C(=O)O)c1ccc2cc(OC)ccc2c1",
    "levetiracetam": "CC[C@H](C(N)=O)N1CCCC1=O",
}


@pytest.mark.parametrize("name", CHIRAL)
def test_standardize_keeps_stereochemistry(name):
    raw = CHIRAL[name]
    key = S.inchikey(S.standardize(raw))
    assert key == S.inchikey(raw)
    assert key.split("-")[1] != "UHFFFAOYSA"  # stereo layer present


@pytest.mark.parametrize("name", CHIRAL)
def test_canonical_tautomer_keeps_stereochemistry(name):
    assert "@" in S.canonical_tautomer(S.standardize(CHIRAL[name]))


def test_enantiomers_stay_distinct():
    dopa = "N[C@H](Cc1ccc(O)c(O)c1)C(=O)O"  # D-DOPA
    assert S.inchikey(S.standardize(dopa)) != S.inchikey(S.standardize(CHIRAL["levodopa"]))


def test_charged_form_neutralises_to_parent():
    # RxNorm's IN is "valproate"; PubChem returns the anion.
    assert S.inchikey(S.standardize("CCCC(CCC)C(=O)[O-]")) == "NIJJYAXOARWZEE-UHFFFAOYSA-N"


def test_salt_parent_strips_counterions():
    assert S.salt_parent("CN(C)C(=N)N=C(N)N.Cl") == S.salt_parent("CN(C)C(=N)N=C(N)N")


@pytest.mark.parametrize("a,b", [
    ("[Li+].[Li+].[O-]C([O-])=O", "[Ca+2].[O-]C([O-])=O"),            # lithium vs calcium carbonate
    ("[Na+].OC([O-])=O", "[Ca+2].[O-]C([O-])=O"),                     # bicarbonate vs carbonate
    ("CN(C)CCOC(c1ccccc1)c1ccccc1.Cn1c(Cl)nc2c1c(=O)n(C)c(=O)n2C",  # dimenhydrinate
     "CN(C)CCOC(c1ccccc1)c1ccccc1"),                                  # vs diphenhydramine
])
def test_identity_keeps_every_component(a, b):
    """Identity must not strip fragments: for a metal salt the metal IS the
    drug (lithium carbonate is not carbonic acid)."""
    assert S.inchikey(S.standardize(a)) != S.inchikey(S.standardize(b))


def test_deterministic():
    smi = CHIRAL["clopidogrel"]
    assert len({S.standardize(smi) for _ in range(5)}) == 1


def test_unparseable_raises():
    with pytest.raises(S.StandardizationError):
        S.standardize("not a smiles")


def test_standardize_imports_nothing_from_ddi():
    tree = ast.parse(Path(S.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert not any(a.name.split(".")[0] == "ddi" for a in node.names)
        if isinstance(node, ast.ImportFrom):
            assert node.level == 0 and (node.module or "").split(".")[0] != "ddi"
