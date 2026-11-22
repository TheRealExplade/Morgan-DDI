"""Structure standardisation: pure functions shared by D1 and D4.

Imports nothing from ``ddi.*``; RDKit only. D1 uses ``standardize`` to derive
``drug_key``; D4 featurises the same structure. Keeping this here, not inside
D4, is what breaks the D1 -> D4 -> D1 cycle.

``standardize`` (IDENTITY; feeds drug_key, inchikey, smiles_std):

    Cleanup -> Uncharger -> SMILES, isomericSmiles=True

No tautomer step (std-v1, DECISIONS.md 2026-11-20): RDKit's default
TautomerEnumerator deleted the stereochemistry of levodopa, levothyroxine,
clopidogrel and others, and standard InChI already normalises mobile H.

No fragment step either (std-v2, DECISIONS.md 2026-11-20): FragmentParent
keeps the largest ORGANIC fragment, so for a metal salt it discards the metal,
which IS the drug. Lithium carbonate became carbonic acid and shared a
drug_key with calcium carbonate and sodium bicarbonate; dimenhydrinate merged
into diphenhydramine. Identity keeps every component.

``salt_parent`` (Cleanup -> FragmentParent -> Uncharger) strips counter-ions
and solvents. It is for COMPARING structures (is this PIN just a salt of its
IN?) and for D4's feature path. Never for identity.

``canonical_tautomer`` is for D4's featurisation only, and keeps stereo.

Changing any pipeline changes keys or features: bump the version.
"""

from __future__ import annotations

from rdkit import Chem, rdBase
from rdkit.Chem.MolStandardize import rdMolStandardize

PIPELINE_VERSION = "std-v2"
STANDARDIZER_VERSION = f"{PIPELINE_VERSION}/rdkit-{rdBase.rdkitVersion}"


class StandardizationError(ValueError):
    """The input could not be parsed or standardised."""


def _mol(smiles: str) -> Chem.Mol:
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise StandardizationError(f"unparseable SMILES: {smiles!r}")
    return mol


def standardize(smiles: str) -> str:
    """IDENTITY standardisation. SMILES in, isomeric SMILES out. Deterministic.

    Neutralises charges where a proton can be added or removed; keeps every
    component, every stereocentre and the input tautomer.
    """
    _quiet = rdBase.BlockLogs()  # noqa: F841 — silences RDKit while alive
    try:
        mol = rdMolStandardize.Cleanup(_mol(smiles))
        mol = rdMolStandardize.Uncharger().uncharge(mol)
        return Chem.MolToSmiles(mol, isomericSmiles=True)
    except StandardizationError:
        raise
    except Exception as exc:  # RDKit raises assorted errors on odd inputs
        raise StandardizationError(f"{type(exc).__name__}: {exc}") from exc


def salt_parent(smiles: str) -> str:
    """Largest organic fragment, neutralised: counter-ions and solvents gone.
    For comparison and features only, NEVER identity (it turns lithium
    carbonate into carbonic acid)."""
    _quiet = rdBase.BlockLogs()  # noqa: F841
    try:
        mol = rdMolStandardize.Cleanup(_mol(smiles))
        mol = rdMolStandardize.FragmentParent(mol)
        mol = rdMolStandardize.Uncharger().uncharge(mol)
        return Chem.MolToSmiles(mol, isomericSmiles=True)
    except StandardizationError:
        raise
    except Exception as exc:
        raise StandardizationError(f"{type(exc).__name__}: {exc}") from exc


def _stereo_preserving_enumerator() -> rdMolStandardize.TautomerEnumerator:
    p = rdMolStandardize.CleanupParameters()
    p.tautomerRemoveSp3Stereo = False    # RDKit default True: deletes chirality
    p.tautomerRemoveBondStereo = False   # RDKit default True: deletes E/Z
    return rdMolStandardize.TautomerEnumerator(p)


def canonical_tautomer(smiles: str) -> str:
    """Canonical tautomer of an already-standardised SMILES, stereo kept.

    For D4 featurisation only. NEVER for identity: the canonical tautomer's
    InChIKey can differ from the community InChIKey (amlodipine, nifedipine,
    doxycycline, ...).
    """
    _quiet = rdBase.BlockLogs()  # noqa: F841
    try:
        mol = _stereo_preserving_enumerator().Canonicalize(_mol(smiles))
        return Chem.MolToSmiles(mol, isomericSmiles=True)
    except StandardizationError:
        raise
    except Exception as exc:
        raise StandardizationError(f"{type(exc).__name__}: {exc}") from exc


def inchikey(smiles: str) -> str:
    """Standard InChIKey of a SMILES."""
    _quiet = rdBase.BlockLogs()  # noqa: F841
    key = Chem.MolToInchiKey(_mol(smiles))
    if not key:
        raise StandardizationError(f"no InChIKey for {smiles!r}")
    return key
