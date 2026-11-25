"""How many usable measured SERT negatives exist, under several definitions?

Read-only feasibility study for DRUG_GROUP_NEXT_STEPS.md item 2 ("rebuild or
retire the SERT class"). The released SERT panel is 90.2% positive, so its .978
AP is close to what always-positive would score. This counts the measured
negatives available under each candidate definition, against the frozen split.

Option (a) reproduces the shipped snapshot exactly (127 negative / 948 positive),
which is what validates the rest of the counts.

Usage:
    python scripts/drug_group_sert_negatives.py \
        --parquet .cache/drug-group-classification/raw/chembl_v37_raw_activities.parquet \
        --split models/drug-groups-rerun/split_manifest.csv

Writes nothing. "Unmeasured" is treated as unknown, never as negative.
"""

from __future__ import annotations

import argparse
import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow.dataset as ds
from rdkit import rdBase

from ddi.data.chem.standardize import StandardizationError
from ddi.drug_groups.data import CLASSES, NEG, POS
from ddi.property_ml.curate import UNIT_NM, structure

TARGET = CLASSES["sert"][0]
COLUMNS = ["activity_id", "standard_type", "standard_relation", "standard_value", "standard_units",
           "assay_description", "target_organism", "assay_confidence_score", "potential_duplicate",
           "data_validity_comment", "canonical_smiles", "assay_chembl_id", "document_chembl_id"]
FOLDS = ("train", "calibration", "validation", "test")


def gates(row):
    """ddi/drug_groups/data.py's sert filters verbatim, minus the measurement rule.

    The snapshot carries no assay_type column, so that clause is vacuous here
    exactly as it is in data.records().
    """
    desc = row.get("assay_description") or ""
    return bool(re.search(r"uptake", desc, re.I)
                and re.search(r"inhibit|block|reduction", desc, re.I)
                and row.get("target_organism") == "Homo sapiens"
                and row.get("assay_confidence_score", 9) == 9
                and not re.search(r"mouse|murine|rat brain|rat liver|rabbit|sheep|ovine|mutant|in vivo",
                                  desc, re.I)
                and not re.search(r"displace|radioligand|binding affinity", desc, re.I)
                and not row.get("potential_duplicate")
                and not row.get("data_validity_comment")
                and row.get("canonical_smiles"))


def vote(relation, nm):
    """data.vote: <=1 uM is active, >=10 uM inactive, the gap is unknown."""
    if relation in {"=", "<", "<="} and nm <= POS:
        return 1
    if relation in {"=", ">", ">="} and nm >= NEG:
        return 0
    return None


def measured_rows(parquet):
    rows = ds.dataset(parquet, format="parquet").to_table(
        columns=COLUMNS, filter=ds.field("target_chembl_id") == TARGET).to_pylist()
    kept = []
    with rdBase.BlockLogs():
        for row in sorted(rows, key=lambda r: r["activity_id"]):
            if not gates(row):
                continue
            try:
                nm = float(row["standard_value"]) * UNIT_NM[row["standard_units"].lower()]
                relation = row["standard_relation"]
                if not nm > 0 or relation not in {"=", "<", "<=", ">", ">="}:
                    raise ValueError
                key, _ = structure(row["canonical_smiles"])
            except (AttributeError, KeyError, TypeError, ValueError, RuntimeError, StandardizationError):
                continue
            kept.append({**row, "nm": nm, "rel": relation, "key": key, "v": vote(relation, nm)})
    return kept


def read_split(manifest):
    with Path(manifest).open(encoding="utf-8-sig", newline="") as handle:
        return {r["structure_key"]: r["partition"] for r in csv.DictReader(handle)}


def options(kept):
    """Each option maps a measurement row to 0, 1 or None (unknown).

    (c) and (d) rescue censored '>' rows whose ceiling sits below 10 uM. Those
    are real measured inactives, but only where the assay or document is known
    to detect positives, so the absence of signal means something.
    """
    positive_assays = {r["assay_chembl_id"] for r in kept if r["v"] == 1}
    positive_docs = {r["document_chembl_id"] for r in kept if r["v"] == 1}

    def censored(row, scope):
        if row["v"] is not None or row["rel"] not in {">", ">="}:
            return False
        return (row["assay_chembl_id"] in positive_assays if scope == "assay"
                else row["document_chembl_id"] in positive_docs)

    return {
        "a_current_ic50": lambda r: r["v"] if r["standard_type"] == "IC50" else None,
        "b_all_types": lambda r: r["v"],
        "c_assay_matched": lambda r: 0 if censored(r, "assay") else r["v"],
        "d_document_matched": lambda r: 0 if censored(r, "doc") else r["v"],
    }, censored


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--parquet", required=True, type=Path)
    parser.add_argument("--split", required=True, type=Path)
    args = parser.parse_args()

    kept = measured_rows(args.parquet)
    print(f"rows passing gates with a usable measurement: {len(kept)} "
          f"(IC50 {sum(1 for r in kept if r['standard_type'] == 'IC50')})")
    rules, censored = options(kept)
    split = read_split(args.split)

    print(f"\n{'option':<20}{'neg':>6}{'pos':>6}{'pos_rate':>9}   "
          + "".join(f"{f[:5] + ' n/p':>13}" for f in FOLDS) + f"{'unsplit n/p':>13}")
    for name, rule in rules.items():
        votes = defaultdict(set)
        for row in kept:
            value = rule(row)
            if value is not None:
                votes[row["key"]].add(value)
        # A structure with both an active and an inactive measurement is a
        # conflict and is dropped, exactly as data.curate does.
        labels = {k: next(iter(v)) for k, v in votes.items() if len(v) == 1}
        negative = sum(1 for v in labels.values() if v == 0)
        positive = sum(1 for v in labels.values() if v == 1)
        per = Counter((split.get(k, "unsplit"), v) for k, v in labels.items())
        cells = "".join(f"{str(per[(f, 0)]) + '/' + str(per[(f, 1)]):>13}" for f in FOLDS)
        rate = positive / (positive + negative) if positive + negative else float("nan")
        print(f"{name:<20}{negative:>6}{positive:>6}{rate:>9.3f}   {cells}"
              f"{str(per[('unsplit', 0)]) + '/' + str(per[('unsplit', 1)]):>13}")

    print(f"\ncensored '>' rows rescued by assay match: {sum(1 for r in kept if censored(r, 'assay'))}"
          f" | by document match: {sum(1 for r in kept if censored(r, 'doc'))}"
          f" | total ambiguous '>' rows: "
          f"{sum(1 for r in kept if r['v'] is None and r['rel'] in {'>', '>='})}")
    print(f"non-IC50 rows contributing a definite vote: "
          f"{sum(1 for r in kept if r['standard_type'] != 'IC50' and r['v'] is not None)}")


if __name__ == "__main__":
    main()
