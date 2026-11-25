"""Could any new ChEMBL target support a drug-group class?

Read-only feasibility study. For each candidate human single-protein target it
reports measurement counts, positives and negatives under the existing
thresholds both with and without data.py's functional-assay filter, Murcko
scaffold counts, and how the labels fall across the project's own 60/10/10/20
chemical-group split.

Every ChEMBL ID is verified against the parquet's own target metadata rather
than hard-coded from memory; --list prints what matched.

Two findings worth keeping in mind when reading the output:

* The split must be computed over the POOLED multi-label set, as fit.run does.
  Per-target splits fail outright: a single target's analogue series collapse
  into too few chemical groups and fit.partition finds no complete split.
* GPCR data is dominated by binding affinity (Ki), which data.py currently
  excludes, and mirror() fetches IC50 only. A Ki says a molecule BINDS, not
  whether it blocks or activates, so a binding-trained class cannot express
  "anticholinergic" or "antidopaminergic" -- only "binds M1". That is the same
  over-claim DRUG_GROUP_NEXT_STEPS.md documents for SERT.

Usage:
    python scripts/drug_group_target_feasibility.py \
        --parquet .cache/drug-group-classification/raw/chembl_v37_raw_activities.parquet

Writes nothing.
"""

from __future__ import annotations

import argparse
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pyarrow.dataset as ds
from rdkit import rdBase

from ddi.data.chem.standardize import StandardizationError
from ddi.drug_groups import fit as F
from ddi.drug_groups.data import NEG, POS
from ddi.property_ml.curate import UNIT_NM, fingerprint, structure

# Candidates, with the assay-description pattern each would need. The ChEMBL id
# is an expectation to be CONFIRMED against target metadata, never trusted.
CANDIDATES = {
    "d2":    ("CHEMBL217", r"D\(2\) dopamine receptor",
              r"D\(?2\)?[ -]?(?:dopamine)?|dopamine D2|DRD2"),
    "5ht2a": ("CHEMBL224", r"5-hydroxytryptamine receptor 2A",
              r"5-?HT2A|5-hydroxytryptamine.{0,12}2A|serotonin.{0,12}2A"),
    "h1":    ("CHEMBL231", r"Histamine H1 receptor", r"histamine H1|H1 receptor|HRH1"),
    "m1":    ("CHEMBL216", r"Muscarinic acetylcholine receptor M1",
              r"muscarinic.{0,20}M1|M1 (?:receptor|mAChR)|CHRM1"),
    "a1a":   ("CHEMBL229", r"Alpha-1A adrenergic receptor", r"alpha[ -]?1A|alpha\(1A\)|ADRA1A"),
    "net":   ("CHEMBL222", r"Sodium-dependent noradrenaline transporter",
              r"(?:noradrenaline|norepinephrine).{0,35}(?:uptake|transport)"
              r"|NET.{0,45}(?:uptake|transport)"),
}
# Interaction mechanism each class would represent -- a HYPOTHESIS, not a rule.
MECHANISM = {
    "d2": "antidopaminergic additive (EPS, prolactin); antagonism of dopamine agonists",
    "5ht2a": "sedation; antipsychotic additive",
    "h1": "sedation, CNS-depressant additive",
    "m1": "anticholinergic burden (additive)",
    "a1a": "orthostatic hypotension (additive)",
    "net": "noradrenergic; hypertensive risk with MAOIs",
}
COLUMNS = ["activity_id", "standard_type", "standard_relation", "standard_value", "standard_units",
           "assay_description", "target_organism", "assay_confidence_score", "potential_duplicate",
           "data_validity_comment", "canonical_smiles"]
# Your viability bars.
MIN_CLASS = 150
RATE_BAND = (0.10, 0.75)


def confirm_targets(dataset, candidates):
    """Resolve each candidate against the parquet's own target metadata."""
    table = dataset.to_table(columns=["target_chembl_id", "target_pref_name", "target_organism"]).to_pylist()
    seen = Counter()
    for row in table:
        name = row["target_pref_name"] or ""
        if row["target_organism"] == "Homo sapiens":
            seen[(row["target_chembl_id"], name)] += 1
    confirmed = {}
    for tag, (expected, name_pattern, assay_pattern) in candidates.items():
        hits = sorted(((cid, nm, n) for (cid, nm), n in seen.items()
                       if re.search(name_pattern, nm or "", re.I)), key=lambda r: -r[2])
        if not hits:
            print(f"{tag}: NO human target matches {name_pattern!r} -- skipped")
            continue
        cid, name, rows = hits[0]
        if cid != expected:
            print(f"{tag}: expected {expected}, metadata says {cid} ({name}) -- using {cid}")
        confirmed[tag] = (cid, name, assay_pattern)
    return confirmed


def common_gates(row):
    """data.py's filters that are not about the endpoint or the assay verb."""
    desc = row.get("assay_description") or ""
    return bool(row.get("target_organism") == "Homo sapiens"
                and row.get("assay_confidence_score") == 9
                and not re.search(r"mouse|murine|rat brain|rat liver|rabbit|sheep|ovine|mutant|in vivo",
                                  desc, re.I)
                and not row.get("potential_duplicate")
                and not row.get("data_validity_comment")
                and row.get("canonical_smiles"))


def vote(relation, nm):
    if relation in {"=", "<", "<="} and nm <= POS:
        return 1
    if relation in {"=", ">", ">="} and nm >= NEG:
        return 0
    return None


def labels_for(rows, pattern, functional):
    """Per-structure labels. functional=True keeps data.py's current rule."""
    votes, smiles = defaultdict(set), {}
    with rdBase.BlockLogs():
        for row in rows:
            desc = row.get("assay_description") or ""
            if not common_gates(row) or not re.search(pattern, desc, re.I):
                continue
            if functional and not (re.search(r"inhibit|block|reduction|antagonis", desc, re.I)
                                   and not re.search(r"displace|radioligand|binding affinity", desc, re.I)):
                continue
            try:
                nm = float(row["standard_value"]) * UNIT_NM[row["standard_units"].lower()]
                relation = row["standard_relation"]
                if not nm > 0 or relation not in {"=", "<", "<=", ">", ">="}:
                    raise ValueError
                key, std = structure(row["canonical_smiles"])
            except (AttributeError, KeyError, TypeError, ValueError, RuntimeError, StandardizationError):
                continue
            value = vote(relation, nm)
            if value is not None:
                votes[key].add(value)
                smiles[key] = std
    labels = {k: next(iter(v)) for k, v in votes.items() if len(v) == 1}
    return labels, {k: smiles[k] for k in labels}


def featurize(keys, smiles):
    bits, scaffolds, usable = [], [], []
    with rdBase.BlockLogs():
        for key in keys:
            try:
                fp, _, framework = fingerprint(key, smiles[key])
            except (StandardizationError, ValueError, RuntimeError):
                continue
            bits.append(fp)
            scaffolds.append(framework)
            usable.append(key)
    return np.asarray(bits, dtype=np.float32), np.asarray(scaffolds), usable


def verdict(negative, positive):
    if not negative or not positive:
        return "not viable - a class is empty"
    rate = positive / (negative + positive)
    reasons = []
    if not RATE_BAND[0] <= rate <= RATE_BAND[1]:
        reasons.append(f"rate {rate:.2f}")
    if negative < MIN_CLASS:
        reasons.append(f"neg {negative}")
    if positive < MIN_CLASS:
        reasons.append(f"pos {positive}")
    return "not viable - " + ", ".join(reasons) if reasons else "VIABLE"


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--parquet", required=True, type=Path)
    parser.add_argument("--list", action="store_true", help="only confirm the target ids")
    args = parser.parse_args()

    dataset = ds.dataset(args.parquet, format="parquet")
    targets = confirm_targets(dataset, CANDIDATES)
    for tag, (cid, name, _) in targets.items():
        print(f"confirmed {tag:<6} {cid:<11} {name}")
    if args.list:
        return

    rows_by_tag, both, pooled_smiles = {}, {}, {}
    for tag, (cid, name, pattern) in targets.items():
        rows = sorted(dataset.to_table(columns=COLUMNS,
                      filter=ds.field("target_chembl_id") == cid).to_pylist(),
                      key=lambda r: r["activity_id"])
        rows_by_tag[tag] = rows
        both[tag] = {mode: labels_for(rows, pattern, functional)
                     for mode, functional in (("func", True), ("bind", False))}
        pooled_smiles.update(both[tag]["bind"][1])

    # One split over the pooled multi-label set, as fit.run does.
    keys = sorted(pooled_smiles)
    bits, scaffolds, usable = featurize(keys, pooled_smiles)
    tags = list(targets)
    y = np.asarray([[-1 if k not in both[t]["bind"][0] else both[t]["bind"][0][k] for t in tags]
                    for k in usable])
    groups, _ = F.chemical_groups(bits, np.asarray(usable), scaffolds)
    sizes = Counter(groups.tolist())
    print(f"\npooled structures {len(usable)} | chemical groups {len(sizes)} "
          f"| largest {max(sizes.values())} | singletons {sum(1 for n in sizes.values() if n == 1)}")
    parts, _ = F.partition(y, groups)
    print(f"split totals {({k: len(v) for k, v in parts.items()})}")

    print(f"\n{'class':<7}{'IC50':>7}{'Ki':>7}{'func n/p':>14}{'bind n/p':>14}{'rate':>7}{'scaf':>6} | "
          + " ".join(f"{f[:5]:>11}" for f in F.FOLDS) + " | verdict")
    for j, tag in enumerate(tags):
        column = y[:, j]
        negative, positive = int((column == 0).sum()), int((column == 1).sum())
        fn, fp = (sum(1 for v in both[tag]["func"][0].values() if v == 0),
                  sum(1 for v in both[tag]["func"][0].values() if v == 1))
        scaf = len({scaffolds[i] for i in range(len(usable)) if column[i] >= 0 and scaffolds[i]})
        cells = " ".join(f"{int((column[parts[f]] == 0).sum()):>5}/{int((column[parts[f]] == 1).sum()):<5}"
                         for f in F.FOLDS)
        print(f"{tag:<7}"
              f"{sum(1 for r in rows_by_tag[tag] if r['standard_type'] == 'IC50'):>7}"
              f"{sum(1 for r in rows_by_tag[tag] if r['standard_type'] == 'Ki'):>7}"
              f"{f'{fn}/{fp}':>14}{f'{negative}/{positive}':>14}"
              f"{positive / (negative + positive):>7.2f}{scaf:>6} | {cells} | {verdict(negative, positive)}")
    print("\nmechanism hypotheses (not validated rules):")
    for tag in tags:
        print(f"  {tag:<6} {MECHANISM[tag]}")


if __name__ == "__main__":
    main()
