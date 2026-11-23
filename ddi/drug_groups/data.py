"""Acquire and curate measured human target inhibition for the group experiment."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from rdkit import rdBase

from ddi.data.chem.standardize import StandardizationError
from ddi.property_ml.curate import UNIT_NM, structure
from ddi.property_ml.train import write_json

API = "https://www.ebi.ac.uk/chembl/api/data"
CLASSES = {
    "sert": ("CHEMBL228", "Sodium-dependent serotonin transporter",
             r"(?:serotonin|5-HT).{0,35}(?:uptake|transport)|SERT.{0,45}(?:uptake|transport)"),
    "maoa": ("CHEMBL1951", "Monoamine oxidase A", r"MAO[ -]?A|monoamine oxidase[ -]?A"),
    "maob": ("CHEMBL2039", "Monoamine oxidase B", r"MAO[ -]?B|monoamine oxidase[ -]?B"),
    "cox1": ("CHEMBL221", "Cyclooxygenase-1", r"COX[ -]?1|cyclooxygenase[ -]?1|PTGS1|prostaglandin G/H synthase 1"),
    "cox2": ("CHEMBL230", "Cyclooxygenase-2", r"COX[ -]?2|cyclooxygenase[ -]?2|PTGS2|prostaglandin G/H synthase 2"),
    "herg": ("CHEMBL240", "hERG", r"patch.clamp|electrophysiolog|(?:tail |outward |potassium )current|IKr"),
}
POS = 1000.0
NEG = 10000.0


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def request(directory, name, url):
    path = directory / name
    if not path.exists():
        with urlopen(url, timeout=100) as response:
            body = response.read()
        json.loads(body)
        path.write_bytes(body)
    return json.loads(path.read_bytes())


def fetch_target(tag, directory):
    target = CLASSES[tag][0]
    info = request(directory, f"{target}-target.json", f"{API}/target/{target}.json")
    if info["organism"] != "Homo sapiens" or info["target_type"] != "SINGLE PROTEIN":
        raise ValueError(f"Wrong target for {tag}: {info['pref_name']}")
    url = f"{API}/activity.json?" + urlencode(dict(
        target_chembl_id=target, standard_type="IC50", limit=1000, order_by="activity_id"))
    records = []
    page = 0
    while url:
        block = request(directory, f"{target}-activity-{page}.json", url)
        records.extend(block["activities"])
        next_url = block["page_meta"]["next"]
        url = ("https://www.ebi.ac.uk" + next_url) if next_url else None
        page += 1
    if len(records) != block["page_meta"]["total_count"] or len({r["activity_id"] for r in records}) != len(records):
        raise ValueError(f"Incomplete or duplicate pagination for {target}")
    return tag, records


def fetch(directory):
    directory.mkdir(parents=True, exist_ok=True)
    status = request(directory, "status.json", f"{API}/status.json")
    with ThreadPoolExecutor(max_workers=3) as pool:
        tasks = [pool.submit(fetch_target, k, directory) for k in CLASSES]
        for task in tasks:
            tag, rows = task.result()
            print(tag, len(rows), flush=True)
    print(status, flush=True)


def mirror(path, directory):
    """Write compact target snapshots from the pinned ChEMBL v37 mirror."""
    import pyarrow.dataset as ds
    directory.mkdir(parents=True, exist_ok=False)
    dataset = ds.dataset(path, format="parquet")
    columns = ["activity_id", "assay_chembl_id", "assay_description", "canonical_smiles",
               "data_validity_comment", "document_chembl_id", "molecule_chembl_id", "potential_duplicate",
               "standard_relation", "standard_type", "standard_units", "standard_value",
               "target_chembl_id", "target_organism", "target_pref_name", "assay_confidence_score", "pubmed_id"]
    for tag, (target, _, _) in CLASSES.items():
        match = (ds.field("target_chembl_id") == target) & (ds.field("standard_type") == "IC50")
        records = dataset.to_table(columns=columns, filter=match).to_pylist()
        names = sorted({r["target_pref_name"] for r in records})
        print(tag, target, names, len(records), flush=True)
        write_json(directory / f"{target}-activity-0.json",
                   {"page_meta": {"total_count": len(records)}, "activities": records})
    write_json(directory / "source.json", {"version": "ChEMBL v37",
        "location": "https://huggingface.co/datasets/lovingscience/chembl-raw-activities",
        "sha256": digest(path), "upstream": "EMBL-EBI ChEMBL", "retrieved": "2026-11-23"})

def vote(rel, nm):
    if rel in {"=", "<", "<="} and nm <= POS:
        return 1
    if rel in {"=", ">", ">="} and nm >= NEG:
        return 0
    return None


def records(directory, tag):
    target, _, pattern = CLASSES[tag]
    files = list(directory.glob(f"{target}-activity-*.json"))
    if not files:
        raise FileNotFoundError(f"No ChEMBL snapshot for {tag}")
    pages = [json.loads(p.read_bytes()) for p in files]
    raw = sorted((r for p in pages for r in p["activities"]), key=lambda r: r["activity_id"])
    if len(raw) != pages[0]["page_meta"]["total_count"] or len({r["activity_id"] for r in raw}) != len(raw):
        raise ValueError(f"Incomplete or duplicate {tag} snapshot")
    rejected = Counter()
    for r in raw:
        desc = r.get("assay_description") or ""
        context = re.search(pattern, desc, re.I)
        if tag == "sert":
            context = re.search(r"uptake", desc, re.I)
        functional = re.search(r"inhibit|block|reduction", desc, re.I)
        if (not context or not functional or r.get("assay_type") not in {None, "B", "F", "A"}
                or r.get("target_organism") != "Homo sapiens"
                or r.get("assay_confidence_score", 9) != 9
                or re.search(r"mouse|murine|rat brain|rat liver|rabbit|sheep|ovine|mutant|in vivo", desc, re.I)
                or (tag in {"sert", "herg"} and re.search(r"displace|radioligand|binding affinity", desc, re.I))):
            rejected["assay_context"] += 1
            continue
        if r.get("potential_duplicate") or r.get("data_validity_comment") or not r.get("canonical_smiles"):
            rejected["duplicate_invalid_or_no_structure"] += 1
            continue
        try:
            nm = float(r["standard_value"]) * UNIT_NM[r["standard_units"].lower()]
            rel = r["standard_relation"]
            if not math.isfinite(nm) or nm <= 0 or rel not in {"=", "<", "<=", ">", ">="}:
                raise ValueError
            key, smiles = structure(r["canonical_smiles"])
        except (AttributeError, KeyError, TypeError, ValueError, RuntimeError, StandardizationError):
            rejected["measurement_or_structure"] += 1
            continue
        yield {"tag": tag, "structure_key": key, "smiles": smiles, "vote": vote(rel, nm),
               "relation": rel, "nm": nm, "activity": r["activity_id"], "assay": r["assay_chembl_id"],
               "document": r.get("document_chembl_id"), "year": r.get("document_year"),
               "source_id": r.get("src_id"), "pubmed_id": r.get("pubmed_id"), "compound": r["molecule_chembl_id"]}
    yield {"tag": tag, "raw_rows": len(raw), "rejected": dict(rejected)}


def curate(directory, out):
    gathered = defaultdict(lambda: defaultdict(list))
    audit = {}
    measurements = []
    with rdBase.BlockLogs():
        for tag in CLASSES:
            for r in records(directory, tag):
                if "raw_rows" in r:
                    audit[tag] = r
                else:
                    gathered[r["structure_key"]][tag].append(r)
                    measurements.append(r)
    molecules = []
    counts = {tag: Counter() for tag in CLASSES}
    for key, by_class in sorted(gathered.items()):
        labels = {}
        for tag in CLASSES:
            obs = by_class[tag]
            definite = {r["vote"] for r in obs if r["vote"] is not None}
            if len(definite) == 1:
                label = next(iter(definite))
                counts[tag]["positive" if label else "negative"] += 1
            else:
                label = None
                status = "conflict" if len(definite) > 1 else "ambiguous" if obs else "unmeasured"
                counts[tag][status] += 1
            labels[tag] = label
        first = next(r for obs in by_class.values() for r in obs)
        molecules.append({"structure_key": key, "smiles": first["smiles"], "labels": labels})
    snapshot = {"source_api": API, "raw_hashes": {p.name: digest(p) for p in sorted(directory.glob("*.json"))},
                "positive_nm_max": POS, "negative_nm_min": NEG, "audit": audit,
                "counts": {k: dict(v) for k, v in counts.items()}, "distinct": len(molecules)}
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / "data_manifest.json", snapshot)
    write_json(out / "molecules.json", molecules)
    with (out / "measurements.jsonl").open("w", encoding="utf-8") as handle:
        for r in measurements:
            handle.write(json.dumps(r, separators=(",", ":")) + "\n")
    print(snapshot["counts"], flush=True)
    return molecules
