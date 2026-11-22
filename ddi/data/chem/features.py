"""D4 — chemical representation: fingerprints and descriptors.

TWO STRUCTURE PATHS, KEPT APART ON PURPOSE (DECISIONS.md, 2026-11-20):

* IDENTITY uses ``Drug.smiles_std`` (no tautomer step). D1 owns it; it gives
  ``inchikey`` and ``drug_key``. Nothing here ever changes it.
* FEATURES use ``canonical_tautomer(smiles_std)``, so two tautomers of one
  molecule get one fingerprint. That form is NEVER used for identity: its
  InChIKey can differ from the community one.

Do not "simplify" these into one path. Merging them either breaks identity
(tautomer InChIKeys no longer match PubChem/ChEMBL/DDInter) or features
(tautomers fingerprint differently).

FINGERPRINTS ARE CHIRALITY-AWARE, explicitly. Textbook ECFP4 is achiral, and
RDKit's own ``includeChirality=True`` (both APIs) proved unreliable here: it
left cetirizine/levocetirizine and omeprazole/esomeprazole with IDENTICAL
bits, and never affects FCFP. So each stereocentre's CIP label (R/S/r/s) is
folded into that atom's initial invariant with fixed constants, and (feat-v2)
each stereo double bond's E/Z label into both of its atoms. Atoms without a
label keep the standard invariant, so a molecule with no stereocentres and no
stereo double bonds gets exactly the textbook ECFP4/FCFP4 (tested).
"""

from __future__ import annotations

from rdkit import Chem, rdBase
from rdkit.Chem import (
    Crippen,
    Descriptors,
    rdCIPLabeler,
    rdFingerprintGenerator,
    rdMolDescriptors,
)

from ddi.contracts.records import Drug, Representation
from ddi.data.chem.standardize import (
    STANDARDIZER_VERSION,
    StandardizationError,
    canonical_tautomer,
    salt_parent,
)

FEATURES_VERSION = "feat-v2"   # v2: E/Z folded; inorganic drugs keep their metal
# The cache key's version covers BOTH pipelines: a change to either
# standardisation or featurisation must miss the cache.
REPRESENTATION_VERSION = f"{STANDARDIZER_VERSION}+{FEATURES_VERSION}"

N_BITS = 1024
RADIUS = 2   # ECFP4 / FCFP4: diameter 4

# One generator; ECFP vs FCFP differ only in the invariants passed in.
_MORGAN = rdFingerprintGenerator.GetMorganGenerator(radius=RADIUS, fpSize=N_BITS)
# Fixed constants, NOT hash(): str hashing is randomised per process.
_CIP_TAG = {"R": 0x52, "S": 0x53, "r": 0x72, "s": 0x73}
_BOND_TAG = {"E": 0x45, "Z": 0x5A}


def _fold(inv: int, tag: int) -> int:
    return ((inv * 1000003) ^ tag) & 0xFFFFFFFF


def _invariants(mol: Chem.Mol, *, features: bool) -> list[int]:
    """Standard ECFP (connectivity) or FCFP (feature) invariants, with each
    stereocentre's CIP label (R/S/r/s) and each stereo double bond's CIP label
    (E/Z, folded onto both of its atoms) mixed in.

    feat-v1 folded only atom labels, so the 13-cis / all-trans / 9-cis
    retinoids (isotretinoin, tretinoin, alitretinoin) got identical bits."""
    base = (rdMolDescriptors.GetFeatureInvariants(mol) if features
            else rdMolDescriptors.GetConnectivityInvariants(mol, includeRingMembership=True))
    rdCIPLabeler.AssignCIPLabels(mol)
    out = [int(v) for v in base]
    for atom in mol.GetAtoms():
        cip = atom.GetProp("_CIPCode") if atom.HasProp("_CIPCode") else None
        if cip in _CIP_TAG:
            out[atom.GetIdx()] = _fold(out[atom.GetIdx()], _CIP_TAG[cip])
    for bond in mol.GetBonds():   # bonds in index order: deterministic
        cip = bond.GetProp("_CIPCode") if bond.HasProp("_CIPCode") else None
        if cip in _BOND_TAG:
            for i in (bond.GetBeginAtomIdx(), bond.GetEndAtomIdx()):
                out[i] = _fold(out[i], _BOND_TAG[cip])
    return out

DESCRIPTORS = {
    "mw": Descriptors.MolWt,
    "clogp": Crippen.MolLogP,
    "tpsa": rdMolDescriptors.CalcTPSA,
    "hbd": rdMolDescriptors.CalcNumHBD,
    "hba": rdMolDescriptors.CalcNumHBA,
    "rotatable_bonds": rdMolDescriptors.CalcNumRotatableBonds,
    "fsp3": rdMolDescriptors.CalcFractionCSP3,
    "aromatic_rings": rdMolDescriptors.CalcNumAromaticRings,
    "heavy_atoms": lambda m: m.GetNumHeavyAtoms(),
    "formal_charge": Chem.GetFormalCharge,
}


def feature_smiles_from(smiles: str) -> str:
    """FEATURE path: strip counter-ions/solvents, then canonical tautomer.

    Unless stripping leaves no carbon: then the drug is inorganic and the
    "counter-ion" is the drug (FragmentParent turns gallium nitrate and silver
    nitrate both into nitrate, magnesium oxide into a bare cation). Those keep
    their whole identity structure. Organic drugs with a metal counter-ion
    (atorvastatin calcium, silver sulfadiazine) are still stripped."""
    parent = salt_parent(smiles)
    mol = Chem.MolFromSmiles(parent)
    if mol is not None and not any(a.GetAtomicNum() == 6 for a in mol.GetAtoms()):
        return canonical_tautomer(smiles)
    return canonical_tautomer(parent)


def feature_smiles(drug: Drug) -> str:
    """The FEATURE structure of a drug, derived from its identity structure."""
    assert drug.smiles_std is not None
    return feature_smiles_from(drug.smiles_std)


def representation_from_smiles(drug_key: str, smiles: str) -> Representation:
    """Featurise a feature-path SMILES. Pure and deterministic."""
    _quiet = rdBase.BlockLogs()  # noqa: F841
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise StandardizationError(f"unparseable feature SMILES: {smiles!r}")
    ecfp_inv = _invariants(mol, features=False)
    fcfp_inv = _invariants(mol, features=True)
    return Representation(
        drug_key=drug_key,
        ecfp4_bits=list(_MORGAN.GetFingerprint(mol, customAtomInvariants=ecfp_inv).ToList()),
        ecfp4_counts=[int(x) for x in _MORGAN.GetCountFingerprintAsNumPy(
            mol, customAtomInvariants=ecfp_inv)],
        fcfp4_bits=list(_MORGAN.GetFingerprint(mol, customAtomInvariants=fcfp_inv).ToList()),
        descriptors={k: round(float(f(mol)), 6) for k, f in DESCRIPTORS.items()},
        standardizer_version=REPRESENTATION_VERSION,
    )


PEPTIDE_MW_CUTOFF = 2000.0          # cyclosporine ~1202 Da sits safely below
# An amide-count rule was specified as an alternative and MEASURED, then not
# used: at >= 8 amides it removes 31 further drugs under 2000 Da, cyclosporine
# (1202 Da, 11 amides) among them. Cyclosporine is chemically a cyclic
# undecapeptide, so no amide threshold spares it, and it is both a major
# CYP3A4/P-gp interaction hub and a drug ECFP describes perfectly well. The
# mass cut is what the "conventional small molecules top out well below this"
# argument actually rests on, so the guard is mass only. Raised for the lead.
PEPTIDE_AMIDE_RULE_MEASURED = {"threshold": 8, "extra_drugs_removed": 31,
                               "would_remove_cyclosporine": True}


def _is_peptide_like(mol: Chem.Mol) -> bool:
    """Too large for ECFP to describe: exenatide (39 residues), desirudin (65)
    and friends are classed as small molecules by RxNorm, but ECFP on a 39-mer
    returns mostly backbone bits -- noise that also pollutes B2's analogue
    list. Also catches non-peptide macromolecules (mipomersen, an antisense
    oligonucleotide; sugammadex, a cyclodextrin), which is correct for the
    same reason.

    D1 stays frozen (DECISIONS.md): the guard lives here, so these drugs come
    back ``None`` exactly as biologics and mixtures do, and the pipeline
    treats them as having no structure-based score (Path D).
    """
    return Descriptors.MolWt(mol) > PEPTIDE_MW_CUTOFF


def peptide_like(drug: Drug) -> bool:
    """``_is_peptide_like`` on a drug's FEATURE structure, or False if it has
    no parseable structure (that case is already caught by featurizable)."""
    if drug.smiles_std is None:
        return False
    _quiet = rdBase.BlockLogs()  # noqa: F841
    mol = Chem.MolFromSmiles(drug.smiles_std)
    return False if mol is None else _is_peptide_like(mol)


def featurizable(drug: Drug) -> bool:
    return (drug.modality == "small_molecule" and drug.structure_status == "available"
            and drug.smiles_std is not None and drug.inchikey is not None
            and not peptide_like(drug))


def featurize(drug: Drug, *, store=None) -> Representation | None:
    """A ``Representation``, or ``None`` for biologics, mixtures, unknown
    modality or no structure. ``None`` is the normal case for those, not an
    error: this never raises on them.

    Cached in the store keyed by (inchikey, REPRESENTATION_VERSION).
    """
    if not featurizable(drug):
        return None
    if store is None:
        from ddi.data.store import default_store
        store = default_store()
    cached = store.get_representation(drug.inchikey, REPRESENTATION_VERSION)
    if cached is not None and cached.drug_key == drug.drug_key:
        return cached
    rep = representation_from_smiles(drug.drug_key, feature_smiles(drug))
    missing = store.get_drug(drug.drug_key) is None   # fingerprints reference drugs
    with store.tx() as c:
        if missing:
            store.put_drug(drug, c)
        store.put_representation(rep, drug.inchikey, c)
    return rep
