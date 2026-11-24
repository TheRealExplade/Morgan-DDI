"""Audit FDA CiPA overlap before using its hERG measurements as an external test."""

import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path

from ddi.data.cache import NetworkDisabled
from ddi.data.chem.features import featurizable
from ddi.property_ml.curate import fingerprint
from ddi.property_ml.train import write_json

from .data import digest, vote
from .fit import bit_vector, closest, NEAR
from .runtime import Study


def run(snapshot, support, cipa, out):
    with snapshot.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    connectivities = {r["structure_key"].split("-")[0] for r in rows}
    frameworks = {r["scaffold"] for r in rows if r["scaffold"]}
    data = json.loads((snapshot.parent / "evaluation.json").read_bytes())
    if "herg" not in data["per_class"]:
        raise ValueError("hERG was not trained")
    external = []
    with cipa.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            name = row["drug"]
            ref = {"name": name, "raw_ic50_nm": row["hERGIC50"]}
            try:
                drug = support.services.resolve(name)
            except NetworkDisabled:
                external.append(ref | {"status": "unresolved_identity"})
                continue
            value = float(row["hERGIC50"])
            label = vote("=", value) if math.isfinite(value) and value > 0 else None
            details = ref | {"inchikey": drug.inchikey, "label": label}
            if not featurizable(drug):
                status = "unresolved_identity"
            elif drug.inchikey_skeleton in connectivities:
                status = "exact_connectivity_overlap"
            else:
                bits, _, scaffold = fingerprint(drug.inchikey, drug.smiles_std)
                similar = closest(bit_vector(bits), support.references["herg"])
                if scaffold and scaffold in frameworks:
                    status = "shared_scaffold"
                elif similar >= NEAR:
                    status = "near_training_analogue"
                else:
                    # Strict source acceptance also requires original assay provenance.
                    status = "original_assay_overlap_unresolved"
            external.append(details | {"status": status})
    write_json(out, {"data": "FDA CiPA Model-Validation-2018 newCiPA.csv", "input_sha256": digest(cipa),
                     "rows": external, "counts": dict(Counter(r["status"] for r in external)),
                     "verified_external_evaluation": None})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--cipa", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    run(args.model.with_name("split_manifest.csv"), Study(args.db, args.model), args.cipa, args.out)


if __name__ == "__main__":
    main()
