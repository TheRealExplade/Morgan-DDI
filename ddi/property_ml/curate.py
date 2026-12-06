"""Reproducible, endpoint-specific curation of ChEMBL activity exports."""

from __future__ import annotations

import csv
import hashlib
import math
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from functools import cache
from pathlib import Path

import numpy as np
from rdkit import Chem, rdBase
from rdkit.Chem import rdMolHash
from rdkit.Chem.Scaffolds import MurckoScaffold

from ddi.data.chem.features import feature_smiles_from, representation_from_smiles
from ddi.data.chem.standardize import StandardizationError, inchikey, standardize


@dataclass(frozen=True)
class Endpoint:
    target_id: str
    model_property: str
    rule_value: str
    field: str
    assay_target: str
    activity_type: str
    cutoff_nm: float


CYP3A4 = Endpoint("CHEMBL340", "experimental CYP3A4 inhibition", "CYP3A",
                   "cyp_inhibitor", r"\b(?:cyp\s*3a4|(?:cytochrome\s+)?p\s*450\s*3a4)\b",
                   "IC50", 10_000.0)
# rule_value is "CYP2D6", not folded: config/property_rules.v1.yaml lists CYP2D6
# in `cyp` and `cyp_aliases` collapses only CYP3A4/3A5 onto CYP3A.
CYP2D6 = Endpoint("CHEMBL289", "experimental CYP2D6 inhibition", "CYP2D6",
                   "cyp_inhibitor", r"\b(?:cyp\s*2d6|(?:cytochrome\s+)?p\s*450\s*2d6)\b",
                   "IC50", 10_000.0)
ENDPOINTS = {"cyp3a4": CYP3A4, "cyp2d6": CYP2D6}
FIELDS = ("Molecule ChEMBL ID", "Smiles", "Standard Type", "Standard Relation",
          "Standard Value", "Standard Units", "Data Validity Comment", "Potential Duplicate",
          "Assay ChEMBL ID", "Assay Description", "Assay Type", "BAO Label", "Assay Organism",
          "Assay Variant Accession", "Assay Variant Mutation", "Target ChEMBL ID",
          "Target Organism", "Target Type", "Document ChEMBL ID", "Source Name", "Action Type")
UNIT_NM = {"pm": .001, "nm": 1, "um": 1_000, "mm": 1_000_000, "m": 1_000_000_000}
INHIBITION = re.compile(r"\binhibit\w*|\breduction\s+in\s+(?:enzyme|activity)", re.I)
TDI = re.compile(r"\b(?:time[ -]*dependent|mechanism[ -]*based|irreversible)\s+"
                 r"(?:cyp\w*\s+)?inhib|\bic50\s*(?:fold[ -]*)?shift|\btdi\b", re.I)
SPECIES = re.compile(r"\b(?:pig|porcine|swine|canine|dog|rat|mouse|murine|rhesus|monkey|"
                     r"rabbit|guinea pig|beagle)s?\s+(?:liver|microsomes?|cyp\w*)\b", re.I)
# A multiplexed readout names no single isoform, so it is excluded for every
# endpoint. Kept as the literal prefix of the pre-generalisation regex.
SHARED_EXCLUDED_CONTEXT = (r"\b(?:cocktail|combined|total)\s+(?:cyp\w*|p450)\s+"
                           r"(?:activity|inhibition)\b")
# Isoforms a source routinely co-assays and reports as one number, so the row
# cannot be attributed to this target. CYP3A4/3A5 are the documented case; no
# equivalent pairing is claimed for CYP2D6, which therefore adds no clause.
# Keyed by target_id so Endpoint keeps its seven fields and asdict(endpoint) --
# written verbatim into curation.json and metadata.json -- is unchanged.
COASSAYED_ISOFORMS = {"CHEMBL340": r"\bcyp3a4\s*/\s*3a5\b"}


@cache
def excluded_context(target_id: str) -> re.Pattern:
    extra = COASSAYED_ISOFORMS.get(target_id)
    return re.compile(SHARED_EXCLUDED_CONTEXT + (f"|{extra}" if extra else ""), re.I)
FORMATS = {"single protein format", "microsome format", "assay format"}


def present(value: str) -> bool:
    return bool(value.strip()) and value.strip().lower() not in {"none", "null", "na", "n/a"}


def relation_of(value: str) -> str:
    return value.strip().strip("'\"").replace("≤", "<=").replace("≥", ">=")


def activity_label(relation: str, nm: float, cutoff: float) -> int | None:
    """Assign a class only when the whole censoring interval is on one side."""
    if relation == "=":
        return int(nm <= cutoff)
    if relation in {"<", "<="} and nm <= cutoff:
        return 1
    if (relation == ">" and nm >= cutoff) or (relation == ">=" and nm > cutoff):
        return 0
    return None


def assay_exclusion(row: dict, endpoint: Endpoint) -> str | None:
    desc = row["Assay Description"]
    organism = row["Assay Organism"]
    if (row["Target ChEMBL ID"] != endpoint.target_id or row["Target Organism"] != "Homo sapiens"
            or row["Target Type"] != "SINGLE PROTEIN"):
        return "wrong_target"
    if (present(organism) and organism != "Homo sapiens") or SPECIES.search(desc):
        return "nonhuman_matrix"
    if not present(organism) and not re.search(r"\bhuman\b", desc, re.I):
        return "assay_species_unverified"
    if present(row["Assay Variant Mutation"]) or present(row["Assay Variant Accession"]):
        return "variant"
    if (row["Assay Type"] not in {"A", "B"} or row["BAO Label"].lower() not in FORMATS
            or not re.search(endpoint.assay_target, desc, re.I) or not INHIBITION.search(desc)
            or excluded_context(endpoint.target_id).search(desc)):
        return "endpoint_not_explicit"
    if TDI.search(desc):
        return "time_dependent_endpoint"
    action = row["Action Type"]
    if present(action) and action != "INHIBITOR":
        return "other_action"
    return None


@cache
def structure(smiles: str) -> tuple[str, str]:
    std = standardize(smiles)
    key = inchikey(std)
    if not key:
        raise StandardizationError("structure has no InChIKey")
    return key, std


def murcko_framework(mol) -> str:
    """Achiral Murcko framework SMILES.

    RDKit 2026.09.2 builds raise "bad any cast" from MurckoDecompose on some platforms; the
    scaffold hash computes the same framework, so use it only when the standard call fails."""
    try:
        return MurckoScaffold.MurckoScaffoldSmiles(mol=mol, includeChirality=False)
    except RuntimeError:
        flat = Chem.Mol(mol)
        Chem.RemoveStereochemistry(flat)
        return rdMolHash.MolHash(flat, rdMolHash.HashFunction.MurckoScaffold)


def fingerprint(key: str, std: str):
    feature_smiles = feature_smiles_from(std)
    rep = representation_from_smiles(key, feature_smiles)
    mol = Chem.MolFromSmiles(feature_smiles)
    framework = murcko_framework(mol)
    return rep.ecfp4_bits, rep.descriptors, framework


def quantiles(values: list[float]) -> dict:
    if not values:
        return {}
    return dict(zip(("min", "p10", "p25", "median", "p75", "p90", "max"),
                    map(float, np.percentile(values, [0, 10, 25, 50, 75, 90, 100])), strict=True))


def curate(path: Path, endpoint: Endpoint = CYP3A4) -> tuple[list[dict], list[dict], dict]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        dialect = csv.Sniffer().sniff(fh.readline(), delimiters=",;\t")
        fh.seek(0)
        reader = csv.DictReader(fh, dialect=dialect)
        columns = reader.fieldnames or []
        missing = sorted(set(FIELDS) - set(columns))
        if missing:
            raise ValueError(f"Required ChEMBL columns missing: {', '.join(missing)}")
        rows = list(reader)
    compound_rows, audits = defaultdict(list), []
    excluded, bounds = Counter(), defaultdict(list)
    raw_ids = {r["Molecule ChEMBL ID"] for r in rows if present(r["Molecule ChEMBL ID"])}
    accepted_ids = set()
    cache_policy = {}
    with rdBase.BlockLogs():
        for line, row in enumerate(rows, 2):
            mid, smiles = row["Molecule ChEMBL ID"], row["Smiles"]
            assay = row["Assay ChEMBL ID"]
            signature = tuple(row[k] for k in (
                "Assay ChEMBL ID", "Assay Description", "Assay Organism", "Assay Type",
                "BAO Label", "Assay Variant Mutation", "Assay Variant Accession",
                "Target ChEMBL ID", "Target Organism", "Target Type", "Action Type"))
            if signature not in cache_policy:
                cache_policy[signature] = assay_exclusion(row, endpoint)
            reason = cache_policy[signature]
            rel = relation_of(row["Standard Relation"])
            label, key, std, nm = None, None, None, None
            if not present(mid) or not present(assay):
                reason = "missing_identifier"
            elif not present(smiles):
                reason = "missing_structure"
            elif row["Potential Duplicate"] == "1":
                reason = "chembl_duplicate"
            elif present(row["Data Validity Comment"]):
                reason = "validity_flag"
            elif row["Standard Type"] != endpoint.activity_type:
                reason = "other_standard_type"
            if reason is None:
                unit = row["Standard Units"].lower().replace("μ", "u").replace("µ", "u")
                try:
                    nm = float(row["Standard Value"]) * UNIT_NM[unit]
                    if not math.isfinite(nm) or nm <= 0 or rel not in {"=", "<", ">", "<=", ">="}:
                        raise ValueError
                except (ValueError, KeyError):
                    reason = "invalid_measurement"
                    nm = None
            if reason is None:
                try:
                    key, std = structure(smiles)
                except (ValueError, RuntimeError):
                    reason = "invalid_structure"
            if reason is None:
                bounds[rel].append(nm)
                label = activity_label(rel, nm, endpoint.cutoff_nm)
                accepted_ids.add(mid)
            audit = {"record": line, "compound_id": mid, "assay_id": assay,
                     "document_id": row["Document ChEMBL ID"], "source": row["Source Name"],
                     "structure_key": key, "relation": rel, "value_nm": nm, "vote": label,
                     "exclusion": reason}
            audits.append(audit)
            if reason:
                excluded[reason] += 1
            else:
                compound_rows[key].append((std, audit))

    molecules, ambiguous = [], Counter()
    seen_ids = set()
    for key, entries in sorted(compound_rows.items()):
        definite = {r["vote"] for _, r in entries if r["vote"] is not None}
        ids = {r["compound_id"] for _, r in entries}
        seen_ids.update(ids)
        if len(definite) != 1:
            ambiguous["conflicting_definite_votes" if definite else "only_undetermined_bounds"] += 1
            continue
        label = definite.pop()
        labelled_rows = [r for _, r in entries if r["vote"] == label]
        molecules.append({"structure_key": key, "smiles": entries[0][0], "label": label,
                          "compound_ids": sorted(ids),
                          "assay_ids": sorted({r["assay_id"] for r in labelled_rows}),
                          "document_ids": sorted({r["document_id"] for r in labelled_rows}),
                          "sources": sorted({r["source"] for _, r in entries}),
                          "usable_rows": len(entries)})
    report = {
        "input": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "endpoint": asdict(endpoint), "columns": columns, "rows": len(rows),
        "distinct_compounds": len(raw_ids), "distinct_assays": len({r["Assay ChEMBL ID"] for r in rows}),
        "raw_values": {k: dict(Counter(r[k] for r in rows)) for k in (
            "Target ChEMBL ID", "Standard Type", "Standard Units", "Standard Relation",
            "Assay Type", "BAO Label", "Assay Organism", "Source Name")},
        "missing_structures": sum(not present(r["Smiles"]) for r in rows),
        "missing_compound_ids": sum(not present(r["Molecule ChEMBL ID"]) for r in rows),
        "missing_standard_values": sum(not present(r["Standard Value"]) for r in rows),
        "missing_structure_ids": sorted({r["Molecule ChEMBL ID"] for r in rows if not present(r["Smiles"])}),
        "excluded_rows": dict(excluded), "eligible_assay_rows": sum(map(len, bounds.values())),
        "eligible_assay_ids": len({r["assay_id"] for r in audits if r["exclusion"] is None}),
        "eligible_compound_ids": len(accepted_ids), "excluded_compound_ids": len(raw_ids - seen_ids),
        "measurement_distribution_nm": {op: {"n": len(v), "quantiles": quantiles(v)}
                                        for op, v in sorted(bounds.items())},
        "eligible_structures": len(compound_rows), "ambiguous_structures": dict(ambiguous),
        "labelled_structures": len(molecules), "positive": sum(m["label"] for m in molecules),
        "negative": sum(1 - m["label"] for m in molecules),
        "structures_seen": sorted(compound_rows),
    }
    return molecules, audits, report
