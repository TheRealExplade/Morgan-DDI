"""Evaluate the frozen P2 score on a separate published AUC workbook."""

import argparse
import csv
import hashlib
import json
import re
import zipfile
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
from sqlalchemy import select

from ddi.data import store as schema
from ddi.evalh import metrics
from ddi.models import domain
from ui.readonly import ReadOnlyStore

from .benchmark import score_baselines
from .runtime import frozen_data, model_for, threshold_for

XML = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
WORKBOOK_SHA256 = "471dba4e3f6fc925a323ebaf200a6983ed6c0ae4ae4a327bf3f1bc1693792707"


def workbook(path):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == WORKBOOK_SHA256
    with zipfile.ZipFile(path) as xlsx:
        strings = ["".join(t.text or "" for t in cell.iter(XML + "t"))
                   for cell in ElementTree.fromstring(xlsx.read("xl/sharedStrings.xml"))]
        sheet = ElementTree.fromstring(xlsx.read("xl/worksheets/sheet1.xml"))
    rows = []
    for row in sheet.iter(XML + "row"):
        values = {cell.attrib["r"][0]: (strings[int(value.text)] if cell.get("t") == "s" else value.text)
                  for cell in row if (value := cell.find(XML + "v")) is not None}
        rows.append(values)
    assert rows[0] == {"A": "d1Code", "B": "d2Code", "C": "AUC FC"}
    return rows[1:]


def crosswalk(store, path):
    with store.engine.connect() as connection:
        drugs = connection.execute(select(schema.drugs.c.pubchem_cid, schema.drugs.c.drug_key,
                                           schema.drugs.c.canonical_name)).all()
    by_cid = defaultdict(set)
    names = {}
    for cid, key, name in drugs:
        if cid is not None:
            by_cid[int(cid)].add(key)
            names[key] = name
    by_id = defaultdict(set)
    with path.open(encoding="utf-8-sig", newline="") as fh:
        version = next(fh).strip().strip('"')
        for row in csv.DictReader(fh):
            cid = row["PubChem CID"].strip()
            if cid.isdigit():
                for drugbank in re.findall(r"\bDB\d+\b", row["DrugBank ID"]):
                    by_id[drugbank].add(int(cid))
    mapping = {}
    for dbid, candidates in by_id.items():
        if len(candidates) == 1:
            keys = by_cid[next(iter(candidates))]
            if len(keys) == 1:
                mapping[dbid] = next(iter(keys))
    return mapping, names, version


def auc_class(ratios):
    if all(p >= 1.25 for p in ratios) or all(p <= .8 for p in ratios):
        return "effect"
    if all(.8 < p < 1.25 for p in ratios):
        return "exposure_control"
    return "mixed"


def run(db, source, map_csv, out):
    store = ReadOnlyStore(db)
    mapping, names, mapping_version = crosswalk(store, map_csv)
    rows = workbook(source)
    data = frozen_data(store)
    counts = Counter()
    grouped = defaultdict(list)
    with store.engine.connect() as connection:
        recorded = set(connection.execute(select(schema.documented_interactions.c.drug_key_a,
                                                 schema.documented_interactions.c.drug_key_b)).all())
    for row in rows:
        counts["workbook_rows"] += 1
        a, b = mapping.get(row.get("A")), mapping.get(row.get("B"))
        if a is None or b is None or a == b:
            counts["unmapped_or_self_rows"] += 1
            continue
        try:
            ratio = float(row["C"])
        except (ValueError, KeyError):
            counts["invalid_auc_rows"] += 1
            continue
        if not np.isfinite(ratio) or ratio <= 0:
            counts["invalid_auc_rows"] += 1
            continue
        grouped[tuple(sorted((a, b)))].append(ratio)
        counts["mapped_rows"] += 1
    training_drugs = set(data.split.drugs_in("train"))
    used = set()
    for fit in ("S0", "S1"):
        train, _ = data.train_pairs(fit, seed=0)
        val, _, _ = data.eval_pairs(fit, "val")
        used.update(tuple(sorted(pair)) for pair in np.concatenate((train, val)).tolist())
    by_setting = defaultdict(list)
    for keys, values in sorted(grouped.items()):
        counts["mapped_pairs"] += 1
        if keys in recorded:
            counts["in_ddinter"] += 1
            continue
        if any(key not in data.idx or not data.scorable[data.idx[key]] for key in keys):
            counts["outside_crosswalk_scorable_universe"] += 1
            continue
        indices = tuple(data.idx[key] for key in keys)
        if tuple(sorted(indices)) in used:
            counts["used_for_fit_or_validation"] += 1
            continue
        setting = f"S{sum(key not in training_drugs for key in keys)}"
        by_setting[setting].append((keys, indices, values, auc_class(values)))
    profile, trace = {}, []
    for setting, cases in sorted(by_setting.items()):
        pairs = np.array([case[1] for case in cases], dtype=np.int32)
        y = np.array([case[3] == "effect" for case in cases], dtype=np.uint8)
        model = model_for(data, setting)
        fit = "S0" if setting == "S0" else "S1"
        cutoff = threshold_for(data, model, fit)
        similarity = domain.pair_domain(model.drug_max, pairs)
        inside = domain.in_domain(similarity)
        valid = inside & np.array([case[3] != "mixed" for case in cases])
        found = np.zeros(len(cases))
        found[inside] = model.probabilities(pairs[inside], data.fps, data.desc)
        baselines = score_baselines(replace(data.baseline_inputs(setting), pairs=pairs, y=y))
        profile[setting] = {
            "eligible": len(cases), "classes": dict(Counter(case[3] for case in cases)),
            "in_domain": int(inside.sum()), "evaluation_n": int(valid.sum()),
            "evaluation_effect": int(y[valid].sum()),
            "metrics": ({name: metrics.point_metrics(y[valid], s[valid])
                         for name, s in {**baselines, "P2": found}.items()}
                        if y[valid].any() and not y[valid].all() else {}),
        }
        for i, (keys, _, values, kind) in enumerate(cases):
            trace.append({
                "setting": setting, "drug_a": names[keys[0]], "drug_b": names[keys[1]],
                "key_a": keys[0], "key_b": keys[1], "measurements": len(values),
                "min_auc_ratio": min(values), "max_auc_ratio": max(values), "auc_class": kind,
                "in_domain": bool(inside[i]), "similarity": float(similarity[i]),
                "p2": float(found[i]) if inside[i] else None, "threshold": cutoff,
                "b1": float(baselines["B1"][i]), "b2": float(baselines["B2"][i]),
                "analogue_degree": float(baselines["analogue_degree"][i]),
            })
    out.mkdir(parents=True, exist_ok=True)
    report = {"counts": dict(counts), "settings": profile, "crosswalk_version": mapping_version,
              "workbook_sha256": WORKBOOK_SHA256, "crosswalk_sha256": hashlib.sha256(map_csv.read_bytes()).hexdigest()}
    (out / "external.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    if trace:
        with (out / "external_pairs.csv").open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(trace[0]))
            writer.writeheader()
            writer.writerows(trace)
    print(json.dumps(report, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--workbook", type=Path, required=True)
    parser.add_argument("--crosswalk", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("models/direct-ddi-followup"))
    args = parser.parse_args()
    run(args.db, args.workbook, args.crosswalk, args.out)


if __name__ == "__main__":
    main()
