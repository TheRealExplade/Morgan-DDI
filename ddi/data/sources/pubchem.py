"""PubChem PUG REST client.

Verified against the live API on 2026-11-19: PubChem has renamed the SMILES
properties. Requesting ``IsomericSMILES,CanonicalSMILES`` now returns keys
``SMILES`` (full stereo; the old isomeric SMILES) and ``ConnectivitySMILES``
(no stereo; the old canonical SMILES). We request the new names directly.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote

from ddi.data.cache import Fetcher, Response

BASE = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
PROPS = "SMILES,ConnectivitySMILES,InChIKey,MolecularFormula"


@dataclass(frozen=True)
class Compound:
    cid: int
    smiles: str                  # isomeric (stereo-aware)
    connectivity_smiles: str | None
    inchikey: str
    formula: str | None


def by_name(f: Fetcher, name: str) -> tuple[list[Compound], Response]:
    """All compounds PubChem maps the name to. Empty list on "No CID found"."""
    r = f.get(f"{BASE}/compound/name/{quote(name, safe='')}/property/{PROPS}/JSON")
    if r.status != 200:
        return [], r
    rows = (r.json().get("PropertyTable") or {}).get("Properties") or []
    out = [
        Compound(int(p["CID"]), p["SMILES"], p.get("ConnectivitySMILES"),
                 p["InChIKey"], p.get("MolecularFormula"))
        for p in rows
        if p.get("InChIKey") and p.get("SMILES")
    ]
    return out, r
