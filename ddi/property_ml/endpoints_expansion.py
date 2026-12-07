"""Endpoints for the P1 expansion (docs/protocols/P1_expansion.md, section 4.1).

New module: ``curate.py`` is not edited. Each endpoint is the committed CYP2D6
construction with the isoform swapped (IC50, 10,000 nM cut-off, the same assay
context rules). No co-assayed-isoform exclusion is claimed for the new isoforms
(``curate.COASSAYED_ISOFORMS`` is specific to CHEMBL340). ``rule_value`` is the
isoform name, as for CYP2D6 (not folded).
"""

from __future__ import annotations

from ddi.property_ml.curate import CYP2D6, CYP3A4, Endpoint


def _isoform(target_id: str, name: str, digits: str) -> Endpoint:
    return Endpoint(target_id, f"experimental {name} inhibition", name, "cyp_inhibitor",
                    rf"\b(?:cyp\s*{digits}|(?:cytochrome\s+)?p\s*450\s*{digits})\b", "IC50", 10_000.0)


CYP2C9 = _isoform("CHEMBL3397", "CYP2C9", "2c9")
CYP2C19 = _isoform("CHEMBL3622", "CYP2C19", "2c19")
CYP1A2 = _isoform("CHEMBL3356", "CYP1A2", "1a2")

UNIPROT = {"cyp2c9": "P11712", "cyp2c19": "P33261", "cyp1a2": "P05177", "cyp2d6": "P10635", "cyp3a4": "P08684"}
ENDPOINTS = {"cyp3a4": CYP3A4, "cyp2d6": CYP2D6, "cyp2c9": CYP2C9, "cyp2c19": CYP2C19, "cyp1a2": CYP1A2}
