"""Gate 1: D4 chemical representation."""

import csv
import os
from pathlib import Path

import pytest

from ddi.data.cache import DiskCache, Fetcher, httpx_transport
from ddi.data.chem import features as F
from ddi.data.chem.standardize import canonical_tautomer, standardize
from ddi.data.registry import Registry
from ddi.data.sources import pubchem
from ddi.data.store import Store

DATA = Path(__file__).parent / "data"
RECORD = os.environ.get("DDI_RECORD") == "1"
with open(DATA / "gold_200.csv", newline="", encoding="utf-8") as fh:
    GOLD = list(csv.DictReader(fh))
for r in GOLD:
    r["category"] = r["notes"].split(";")[0].removeprefix("category=")

STEREO_PAIRS = [("omeprazole", "esomeprazole"), ("citalopram", "escitalopram"),
                ("cetirizine", "levocetirizine"), ("albuterol", "levalbuterol"),
                ("ofloxacin", "levofloxacin")]
SALTS = [(r["input_name"], r["expected_ingredient"]) for r in GOLD if r["category"] == "salt"]


@pytest.fixture(scope="module")
def fetcher():
    return Fetcher(DiskCache(DATA / "http_cache"), httpx_transport() if RECORD else None)


@pytest.fixture(scope="module")
def registry(fetcher):
    return Registry(fetcher)


@pytest.fixture
def store(tmp_path):
    return Store(f"sqlite:///{tmp_path / 'ddi.sqlite'}")


def _fp(rep):
    return (rep.ecfp4_bits, rep.ecfp4_counts, rep.fcfp4_bits, rep.descriptors)


# ---------------------------------------------------------- 1. determinism

def test_determinism_byte_identical_across_runs(registry, tmp_path):
    drugs = [registry.resolve(r["input_name"]) for r in GOLD]
    drugs = [d for d in drugs if F.featurizable(d)]
    runs = []
    for i in range(2):   # two independent stores: no cache shared between runs
        st = Store(f"sqlite:///{tmp_path / f'run{i}.sqlite'}")
        runs.append([F.featurize(d, store=st).model_dump_json() for d in drugs])
    assert runs[0] == runs[1]


def test_cache_returns_what_was_computed(registry, store):
    d = registry.resolve("atorvastatin")
    first = F.featurize(d, store=store)
    assert store.get_representation(d.inchikey, F.REPRESENTATION_VERSION) == first
    assert F.featurize(d, store=store) == first


# ------------------------------------------------------- 2. salt invariance

@pytest.mark.parametrize("salt,parent", SALTS, ids=[s for s, _ in SALTS])
def test_salt_and_parent_featurise_identically(registry, fetcher, store, salt, parent):
    """The salt's OWN PubChem record (counter-ion included) must fingerprint
    exactly like the parent ingredient D1 resolves to."""
    (comp, *_), _ = pubchem.by_name(fetcher, salt)
    assert "." in comp.smiles, f"{salt}: PubChem record is not a salt, test would be vacuous"
    salt_rep = F.representation_from_smiles("x", F.feature_smiles_from(standardize(comp.smiles)))
    parent_rep = F.featurize(registry.resolve(parent), store=store)
    assert _fp(salt_rep) == _fp(parent_rep)


# ------------------------------------------------------ 3. stereo sensitivity

@pytest.mark.parametrize("racemate,enantiomer", STEREO_PAIRS)
def test_enantiomers_featurise_differently(registry, store, racemate, enantiomer):
    a = F.featurize(registry.resolve(racemate), store=store)
    b = F.featurize(registry.resolve(enantiomer), store=store)
    assert a.ecfp4_bits != b.ecfp4_bits
    assert a.fcfp4_bits != b.fcfp4_bits
    assert a.drug_key != b.drug_key


# -------------------------------------------------------------- 4. coverage

def test_coverage_of_gold_drugs_with_structure(registry, store, request):
    drugs = {}
    for r in GOLD:
        d = registry.resolve(r["input_name"])
        drugs[d.drug_key] = d
        for k in d.ingredients:                      # mixtures' ingredients count too
            drugs[k] = registry.lookup(k)
    available = [d for d in drugs.values() if d.structure_status == "available"]
    got = [d for d in available if F.featurize(d, store=store) is not None]
    missing = sorted(d.canonical_name for d in available if d not in got)
    request.config._ddi_d4_coverage = (
        f"D4 coverage: {len(got)}/{len(available)} gold-list drugs with "
        f"structure_status=available produce a Representation; missing: {missing or 'none'}")
    assert len(got) == len(available), missing


# ------------------------------------------ 5. None, not an exception

@pytest.mark.parametrize("name", ["Humira", "insulin glargine", "Percocet", "levo", "metho",
                                  "levo-methamphetamine"])
def test_no_structure_returns_none_without_raising(registry, store, name):
    d = registry.resolve(name)
    assert d.structure_status != "available"
    assert F.featurize(d, store=store) is None


@pytest.mark.parametrize("smi", ["CC(=O)Oc1ccccc1C(=O)O", "CC(C)Cc1ccc(C(C)C(=O)O)cc1",
                                 "CN1C(=O)CN=C(c2ccccc2)c2cc(Cl)ccc21"])
def test_achiral_molecules_get_textbook_ecfp4_fcfp4(smi):
    """The chirality fold changes nothing for molecules without stereocentres."""
    from rdkit import Chem
    from rdkit.Chem import rdFingerprintGenerator as G
    m = Chem.MolFromSmiles(smi)
    rep = F.representation_from_smiles("x", smi)
    ecfp = G.GetMorganGenerator(radius=2, fpSize=1024)
    fcfp = G.GetMorganGenerator(radius=2, fpSize=1024,
                                atomInvariantsGenerator=G.GetMorganFeatureAtomInvGen())
    assert rep.ecfp4_bits == list(ecfp.GetFingerprint(m))
    assert rep.fcfp4_bits == list(fcfp.GetFingerprint(m))
    assert rep.ecfp4_counts == [int(x) for x in ecfp.GetCountFingerprintAsNumPy(m)]


def test_identity_and_feature_paths_are_separate(registry):
    """The identity structure is never replaced by the feature structure."""
    d = registry.resolve("atorvastatin")
    assert F.feature_smiles(d) == canonical_tautomer(F.salt_parent(d.smiles_std))
    rep = F.featurize(d, store=Store("sqlite:///:memory:"))
    assert rep.drug_key == d.drug_key == f"dk_{d.inchikey}"


# ------------------------------------------------ feat-v2 regressions (store audit)

RETINOIDS = {   # found by the store-wide audit: identical bits under feat-v1
    "isotretinoin": r"CC1=C(/C=C/C(C)=C/C=C/C(C)=C\C(=O)O)C(C)(C)CCC1",
    "tretinoin": r"CC1=C(/C=C/C(C)=C/C=C/C(C)=C/C(=O)O)C(C)(C)CCC1",
    "alitretinoin": r"CC1=C(/C=C/C(C)=C\C=C\C(C)=C\C(=O)O)C(C)(C)CCC1",
}


def test_e_z_isomers_featurise_differently():
    reps = {n: F.representation_from_smiles(n, F.feature_smiles_from(s))
            for n, s in RETINOIDS.items()}
    for a, b in [("isotretinoin", "tretinoin"), ("isotretinoin", "alitretinoin"),
                 ("tretinoin", "alitretinoin")]:
        assert reps[a].ecfp4_bits != reps[b].ecfp4_bits, (a, b)
        assert reps[a].fcfp4_bits != reps[b].fcfp4_bits, (a, b)


def test_inorganic_drugs_keep_their_metal_on_the_feature_path():
    """FragmentParent reduced gallium nitrate and silver nitrate both to nitrate."""
    ga = F.feature_smiles_from(standardize("[Ga+3].[O-][N+](=O)[O-].[O-][N+](=O)[O-]"
                                           ".[O-][N+](=O)[O-]"))
    ag = F.feature_smiles_from(standardize("[Ag+].[O-][N+](=O)[O-]"))
    assert "Ga" in ga and "Ag" in ag
    assert (F.representation_from_smiles("a", ga).ecfp4_bits
            != F.representation_from_smiles("b", ag).ecfp4_bits)


def test_organic_drug_with_metal_counterion_is_still_stripped():
    salt = F.feature_smiles_from(standardize("[Na+].CC(=O)Oc1ccccc1C(=O)[O-]"))
    assert salt == F.feature_smiles_from("CC(=O)Oc1ccccc1C(=O)O")


def test_ring_size_collision_is_a_radius_limit_not_a_hash_collision():
    """trihexyphenidyl vs procyclidine (piperidine vs pyrrolidine) — the only
    true fingerprint collision in the store. Diagnosed 2026-11-20: radius 2
    cannot separate them at ANY bit length; radius 3 separates them at 1024.
    Ring membership is in the invariants, but ring SIZE is not visible within
    radius 2 of these atoms. Pins the diagnosis so a Part 6 sweep over radius
    and bit length starts from evidence."""
    from rdkit import Chem
    from rdkit.Chem import rdFingerprintGenerator as G
    smis = {"trihexyphenidyl": "OC(CCN1CCCCC1)(c1ccccc1)C1CCCCC1",
            "procyclidine": "OC(CCN1CCCC1)(c1ccccc1)C1CCCCC1"}

    def bits(smi, radius, nbits):
        m = Chem.MolFromSmiles(smi)
        gen = G.GetMorganGenerator(radius=radius, fpSize=nbits)
        return list(gen.GetFingerprint(m, customAtomInvariants=F._invariants(
            m, features=False)).ToList())

    for nbits in (1024, 2048, 4096):      # more bits does not help
        assert bits(smis["trihexyphenidyl"], 2, nbits) == bits(smis["procyclidine"], 2, nbits)
    for radius in (3, 4):                 # more radius does
        assert bits(smis["trihexyphenidyl"], radius, 1024) != bits(
            smis["procyclidine"], radius, 1024)


# ------------------------------------------------ macromolecule guard (Part 5)

CYCLOSPORINE = ("CC[C@H]1NC(=O)[C@@H]([C@@H](O)[C@H](C)C/C=C/C)N(C)C(=O)[C@H](C(C)C)"
                "N(C)C(=O)[C@@H](CC(C)C)N(C)C(=O)[C@@H](CC(C)C)N(C)C(=O)[C@@H](C)"
                "NC(=O)[C@H](C)NC(=O)[C@@H](CC(C)C)N(C)C(=O)[C@@H](NC(=O)[C@H](CC(C)C)"
                "N(C)C(=O)CN(C)C1=O)C(C)C")


def _glycine_mer(n: int) -> str:
    """A glycine n-mer: a peptide of any size, with no fixture needed."""
    return "NCC(=O)" + "NCC(=O)" * (n - 2) + "NCC(=O)O"


@pytest.mark.parametrize("n,expect_blocked", [(5, False), (25, False), (35, True), (60, True)])
def test_guard_blocks_large_peptides_by_mass(n, expect_blocked):
    """ECFP on a 35-mer is mostly backbone bits. The cut is at 2000 Da.

    Glycine is the lightest residue (57 Da), so these n-mers are the most
    favourable case for passing: a glycine 30-mer is only 1730 Da, while a
    30-mer of average residues (~110 Da) is ~3300 Da. Exenatide's 39 real
    residues come to 4187 Da.
    """
    from rdkit import Chem
    from rdkit.Chem import Descriptors
    mol = Chem.MolFromSmiles(_glycine_mer(n))
    assert F._is_peptide_like(mol) is expect_blocked, Descriptors.MolWt(mol)


def test_guard_is_mass_not_amide_count_so_cyclosporine_survives():
    """Cyclosporine (~1202 Da, 11 amides) is the stated safety margin for the
    2000 Da cut. An amide-count rule at >= 8 would remove it, and it is both a
    major CYP3A4/P-gp hub and a molecule ECFP describes well."""
    from rdkit import Chem
    mol = Chem.MolFromSmiles(CYCLOSPORINE)
    assert len(mol.GetSubstructMatches(Chem.MolFromSmarts("C(=O)N"))) >= 8
    assert not F._is_peptide_like(mol)
    assert F.PEPTIDE_AMIDE_RULE_MEASURED["would_remove_cyclosporine"] is True


def test_guard_returns_none_rather_than_raising(store):
    """None is the normal answer for an unfeaturisable drug, as for biologics."""
    from ddi.contracts.records import Drug, Provenance
    from ddi.data.chem.standardize import inchikey, standardize
    smi = standardize(_glycine_mer(40))
    d = Drug(drug_key=f"dk_{inchikey(smi)}", canonical_name="test 40-mer", rxcui=None,
             pubchem_cid=None, chembl_id=None, smiles_raw=smi, smiles_std=smi,
             inchikey=inchikey(smi), inchikey_skeleton=inchikey(smi)[:14],
             modality="small_molecule", identity_status="verified",
             structure_status="available",
             provenance=[Provenance(kind="retrieved", source="test")])
    assert F.peptide_like(d)
    assert not F.featurizable(d)
    assert F.featurize(d, store=store) is None


@pytest.mark.skipif(not Path("data/ddi.sqlite").exists(), reason="no local store")
def test_real_macromolecules_are_excluded_from_the_store():
    """The four peptides that surfaced via B2's analogue list, plus the
    non-peptide macromolecules the same cut catches."""
    from ddi.data.chem.audit import all_drugs
    from ddi.data.store import default_store
    st = default_store()
    blocked = {d.canonical_name for d in all_drugs(st)
               if d.smiles_std and F.peptide_like(d)}
    assert {"exenatide", "lixisenatide", "desirudin", "lepirudin"} <= blocked
    assert {"mipomersen", "sugammadex"} <= blocked      # not peptides, same reason
    assert "cyclosporine" not in blocked
    assert len(blocked) == 24
