"""Audit the frozen CYP3A4 artifact without fitting a model or writing to SQLite."""

from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import os
from collections import Counter, defaultdict
from functools import cache
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score
from sqlalchemy import select
from threadpoolctl import threadpool_limits

from ddi import cli
from ddi.data import store as tables
from ddi.data.cache import NetworkDisabled
from ddi.data.chem.features import REPRESENTATION_VERSION, feature_smiles, representation_from_smiles
from ddi.data.interactions import _QUALIFIER, lookup
from ddi.data.registry import default_registry, normalise
from ddi.models.domain import tanimoto_matrix
from ddi.property_ml import evaluate as E
from ddi.property_ml.runtime import load, logit
from ddi.property_ml.study import check_case, load_study, read_only_store, run_check
from ddi.property_ml.train import DEFAULT_CSV, DEFAULT_OUT, dataset, write_csv, write_json
from ddi.reasoning.engine import fire
from ddi.report.reconcile import intended_for
from ddi.report.sections import _intended, _templates

DATA = Path("data/raw/chembl") / DEFAULT_OUT.name


def read_csv(path, **options):
    with path.open(newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh, **options))


def intersections(parts, values):
    per_fold = {label: {v for i in idx for v in values[i]} for label, idx in parts.items()}
    return {f"{a}/{b}": len(per_fold[a] & per_fold[b])
            for a, b in itertools.combinations(E.FOLDS, 2)}


def paired_bootstrap(y, first, second, groups):
    by_group = defaultdict(list)
    for i, group in enumerate(groups):
        by_group[group].append(i)
    blocks = list(by_group.values())
    out = {}
    for name, metric in (("auroc", roc_auc_score), ("auprc", average_precision_score)):
        values = []
        rng = np.random.default_rng(E.SEED)
        for _ in range(E.BOOTSTRAPS):
            i = np.concatenate([blocks[k] for k in rng.integers(0, len(blocks), len(blocks))])
            if np.unique(y[i]).size == 2:
                values.append(metric(y[i], first[i]) - metric(y[i], second[i]))
        out[name] = {"delta": float(metric(y, first) - metric(y, second)),
                     "ci95": np.percentile(values, [2.5, 97.5]).tolist()}
    return out


def evaluation_audit(predictor, features_cache, split_reports):
    molecules, audits, curation, arrays = dataset(DEFAULT_CSV, features_cache)
    saved_curation = json.loads((DEFAULT_OUT / "curation.json").read_text(encoding="utf-8"))
    assert {k: v for k, v in curation.items() if k != "structures_seen"} == saved_curation
    assert set(predictor.artifact["seen_skeletons"]) == {
        k.split("-", 1)[0] for k in curation["structures_seen"]}
    frozen = read_csv(DATA / "folds.csv")
    saved_keys = [r["structure_key"] for r in frozen]
    assert saved_keys == arrays["keys"].tolist() and len(set(saved_keys)) == len(saved_keys)
    y = np.array([m["label"] for m in molecules])
    assert y.tolist() == [int(r["label"]) for r in frozen]
    fps = arrays["fps"]
    near, scaff = E.groups_for(fps, saved_keys, arrays["scaffolds"].tolist())
    assert near.tolist() == [int(r["near_group"]) for r in frozen]
    assert scaff.tolist() == [int(r["scaffold_group"]) for r in frozen]
    # The original fold CSV used "scaffold" for both SMILES and the fold.
    # Rebuild the scaffold strings instead of treating the fold label as chemistry.
    if "murcko_scaffold" in frozen[0]:
        assert arrays["scaffolds"].tolist() == [r["murcko_scaffold"] for r in frozen]

    sources = [m["sources"] for m in molecules]
    index = {k: i for i, k in enumerate(saved_keys)}
    audit_rows = defaultdict(list)
    for audit in audits:
        if audit["exclusion"] is None and (idx := index.get(audit["structure_key"])) is not None:
            assert audit["vote"] in {None, int(y[idx])}
            audit_rows[idx].append(audit)
    with DEFAULT_CSV.open(encoding="utf-8-sig") as fh:
        raw = read_csv(DEFAULT_CSV, dialect=csv.Sniffer().sniff(fh.readline(), delimiters=",;\t"))

    summaries, reference_molecules = {}, []
    for name, groups in (("compound", near), ("scaffold", scaff), ("patent_source", near)):
        parts = E.partition(y, groups, sources if name == "patent_source" else None)
        assert all(set(idx) == {i for i, r in enumerate(frozen) if r[name] == fold}
                   for fold, idx in parts.items())
        keys = ["compound_ids", "assay_ids", "document_ids"]
        overlaps = {field: intersections(parts, [m[field] for m in molecules]) for field in keys}
        for raw_field, title in (("assay_id", "all_eligible_assays"),
                                 ("document_id", "all_eligible_documents")):
            overlaps[title] = intersections(parts, [
                [r[raw_field] for r in audit_rows[i]] for i in range(len(y))])
        overlaps["identity_skeletons"] = intersections(parts, [[k.split("-", 1)[0]] for k in saved_keys])
        overlaps["nonempty_scaffolds"] = intersections(
            parts, [[s] if s else [] for s in arrays["scaffolds"]])
        maxima = {}
        with threadpool_limits(limits=4, user_api="blas"):
            for a, b in itertools.combinations(E.FOLDS, 2):
                maxima[f"{a}/{b}"] = max(float(tanimoto_matrix(
                    fps[parts[a][j:j + 256]], fps[parts[b]]).max()) for j in range(0, len(parts[a]), 256))
        assert max(maxima.values()) < E.NEAR
        assert not any(overlaps["identity_skeletons"].values())
        calibration_gradients = None
        if name == "scaffold":
            assert not any(overlaps["nonempty_scaffolds"].values())
        if name == "patent_source":
            assert all(sources[i] == [E.EXTERNAL_SOURCE] for i in parts["test"])
            assert all(E.EXTERNAL_SOURCE not in sources[i] for fold in E.FOLDS
                       if fold != "test" for i in parts[fold])
        frozen_test = read_csv(DATA / f"test_predictions_{name}.csv")
        test = np.array([index[r["structure_key"]] for r in frozen_test])
        assert test.tolist() == parts["test"].tolist()
        yy = np.array([int(r["actual"]) for r in frozen_test])
        assert np.array_equal(yy, y[test])
        sim = np.array([float(r["nearest_train_tanimoto"]) for r in frozen_test])
        np.testing.assert_allclose(E.nearest(fps, test, parts["train"]), sim, atol=1e-7, rtol=0)
        mask = sim >= predictor.artifact["min_tanimoto"]
        probabilities = {key: np.array([float(r[key]) for r in frozen_test])
                         for key in ("descriptor", "random_forest", "xgboost")}
        comparisons, domain = {}, {}
        for key, scores in probabilities.items():
            artifact_row = split_reports[name]["models"][key]
            diagnostic = artifact_row["classification_threshold"]
            for scope, ix in (("all", np.ones(len(test), dtype=bool)), ("in_domain", mask)):
                got = E.measurements(yy[ix], scores[ix], diagnostic)
                assert all(got[k] == artifact_row["test"][scope][k] for k in got)
            domain[key] = E.operating_metrics(yy, scores, sim, artifact_row["threshold"])
        for comparator in ("descriptor", "xgboost"):
            comparisons[comparator] = {scope: paired_bootstrap(yy[ix],
                 probabilities["random_forest"][ix], probabilities[comparator][ix], groups[test][ix])
                 for scope, ix in (("all", np.ones(len(test), dtype=bool)), ("in_domain", mask))}
        if name == "scaffold":
            artifact = predictor.artifact
            assert np.array_equal(artifact["reference"], fps[parts["train"]])
            reference_molecules = [molecules[i] for i in parts["train"]]
            calibrator = artifact["calibrator"]

            def replay(idx):
                x = logit(artifact["estimator"].predict_proba(fps[idx])[:, 1])
                return x[:, 0], calibrator.predict_proba(x)[:, 1]

            calibration_gradients = {}
            replayed = {}
            for fold, idx in parts.items():
                x, p = replay(idx)
                replayed[fold] = p
                residual = p - y[idx]
                slope = np.dot(x, residual) + calibrator.coef_[0, 0] / calibrator.C
                calibration_gradients[fold] = [float(slope / len(idx)), float(residual.mean())]
            assert max(map(abs, calibration_gradients["calibration"])) <= calibrator.tol
            assert all(max(map(abs, calibration_gradients[fold])) > calibrator.tol
                       for fold in ("train", "validation", "test"))
            np.testing.assert_allclose(replayed["test"], probabilities["random_forest"], atol=1e-12, rtol=0)
            val = parts["validation"]
            val_scope = E.nearest(fps, val, parts["train"]) >= artifact["min_tanimoto"]
            np.testing.assert_allclose(E.selected_threshold(y[val], replayed["validation"], val_scope),
                                       artifact["threshold"], atol=1e-12, rtol=0)
        assay_mix = {}
        for fold in ("train", "test"):
            records = [r for i in parts[fold] for r in audit_rows[i]]
            assay_mix[fold] = {
                "eligible_measurement_rows": len(records),
                "sources": dict(Counter(r["source"] for r in records)),
                "assay_type": dict(Counter(raw[r["record"] - 2]["Assay Type"] for r in records)),
                "bao_format": dict(Counter(raw[r["record"] - 2]["BAO Label"] for r in records)),
                "activity_relation": dict(Counter(r["relation"] for r in records))}
        summaries[name] = {"folds": split_reports[name]["folds"], "overlaps": overlaps,
                           "calibrator_fit_gradients": calibration_gradients,
                           "maximum_cross_fold_similarity": maxima, "assay_mix": assay_mix,
                           "paired_rf_differences": comparisons, "emissions": {
                               k: {f: r[f] for f in ("emitted", "domain_coverage",
                                                     "emission_abstention_rate", "accepted_precision")}
                               for k, r in domain.items()}}
    return summaries, molecules, reference_molecules


def coverage_audit(store, predictor):
    drugs, props, records, indexed = load_study(store)
    missing = [k for k in drugs if not predictor.retrieved_inhibitor(props[k])]
    assessments = {r["drug_key"]: r for r in predictor.assess([drugs[k] for k in missing], store)}
    inhibitors = {k: predictor.claim(r) for k, r in assessments.items() if r["status"] == "accepted"}
    substrates = [k for k in drugs if predictor.independent_substrate(props[k])]
    enriched = {k: props[k].model_copy(update={"claims": [*props[k].claims, c]})
                for k, c in inhibitors.items()}
    options = {tuple(sorted((a, b))) for a in inhibitors for b in substrates if a != b}
    templates = [t for t in _templates() if t.can_fire]
    intended = _intended()
    before, after, added = {}, {}, []
    for a, b in sorted(options - records.keys()):
        key = a, b
        before[key] = fire(props[a], props[b], templates=templates)
        after[key] = [f for f in fire(enriched[a] if a in inhibitors and b in substrates else props[a],
                                      enriched[b] if b in inhibitors and a in substrates else props[b],
                                      templates=templates) if f.weakest_premise_kind == "predicted"]
        if before[key] or not after[key]:
            continue
        actual = lookup(key, store=store)
        assert actual.status in {"not_documented", "unavailable"}
        for f in after[key]:
            assert f.rule_id == "R-007" and f.mechanism == "cyp_inhibition"
            sub = f.premises[1].claim
            assert sub.field == "cyp_substrate" and sub.value == "CYP3A"
            assert sub.provenance.kind == "retrieved" and sub.provenance.source.startswith("FDA:") and not sub.needs_review
            added.append({"pair": key, "perpetrator": f.perpetrator, "victim": f.victim,
                          "lookup": actual.status, "indexed": a in indexed and b in indexed,
                          "sources": actual.sources_searched, "rule": f.rule_id,
                          "victim_source": sub.provenance.source,
                          "framing": "intended" if intended_for(f, intended) else "risk"})
    grouped = []
    for k in inhibitors:
        rows = [r for r in added if r["perpetrator"] == k]
        overlaps = [key for key in after if before[key] and any(f.perpetrator == k for f in after[key])]
        grouped.append({"predicted_inhibitor": drugs[k].canonical_name, "drug_key": k,
                        "probability": assessments[k]["probability"],
                        "nearest_training_tanimoto": assessments[k]["max_train_tanimoto"],
                        "new_unordered_pairs": len({r["pair"] for r in rows}),
                        "new_distinct_victims": len({r["victim"] for r in rows}),
                        "new_pairs_both_indexed": sum(r["indexed"] for r in rows),
                        "new_pairs_incomplete_indexing": sum(not r["indexed"] for r in rows),
                        "new_r007_directions": len(rows), "risk_framing": sum(r["framing"] == "risk" for r in rows),
                        "intended_framing": sum(r["framing"] == "intended" for r in rows),
                        "excluded_retrieved_supported_pairs": len(overlaps)})
    grouped.sort(key=lambda row: (-row["new_unordered_pairs"], row["predicted_inhibitor"]))
    pairs = {r["pair"] for r in added}
    frozen = json.loads((DEFAULT_OUT / "coverage.json").read_text(encoding="utf-8"))
    frozen_counts = frozen["undocumented_candidate_pairs"]
    assert len(inhibitors) == frozen["hypothesis_perpetrators"]
    assert len(pairs) == sum(p["newly_supported"] for p in frozen_counts.values())
    assert sum(bool(v) for v in after.values()) == sum(p["pairs_with_p1_direction"] for p in frozen_counts.values())
    assert len({r["pair"] for r in added if r["indexed"]}) == frozen_counts["DDInter covers both"]["newly_supported"]
    with store.engine.connect() as connection:
        stored_rows = {(a, b) for a, b in connection.execute(select(
            tables.documented_interactions.c.drug_key_a, tables.documented_interactions.c.drug_key_b))}
    return grouped, added, drugs, assessments, {
        "candidate_pairs_after_accepting_inhibitor": len(options),
        "excluded_documented_or_partial": len(options & records.keys()),
        "predicted_directions_on_unrecorded_pairs": sum(map(len, after.values())),
        "unrecorded_pairs_with_any_p1_direction": sum(bool(v) for v in after.values()),
        "excluded_with_retrieved_rules": sum(bool(before[k] and after[k]) for k in before),
        "new_unique_pairs": len(pairs), "new_directional_mechanisms": len(added),
        "perpetrators": len({r["perpetrator"] for r in added}), "victims": len({r["victim"] for r in added}),
        "stored_pair_rows_any_status": len(pairs & stored_rows),
        "lookup": dict(Counter(r["lookup"] for r in added)),
        "scope": dict(Counter(str(r["indexed"]) for r in added)),
        "framings": dict(Counter(r["framing"] for r in added)),
    }


def raw_bulk_check(store, keys):
    with store.engine.connect() as connection:
        synonyms = dict(connection.execute(select(tables.drug_synonyms.c.name_norm,
                                                  tables.drug_synonyms.c.drug_key)).all())
    rows = defaultdict(dict)
    paths = sorted(Path("data/raw/ddinter").glob("ddinter_downloads_code_*.csv"))
    for path in paths:
        for row in read_csv(path):
            a, b = row["Drug_A"], row["Drug_B"]
            ka, kb = synonyms.get(normalise(a)), synonyms.get(normalise(b))
            if not ka or not kb:
                continue
            key = tuple(sorted((ka, kb)))
            if key in keys:
                ids = tuple(sorted((row["DDInterID_A"], row["DDInterID_B"])))
                rows[key][ids] = {"names": [a, b], "ids": ids, "level": row["Level"],
                                  "qualified_name": bool(_QUALIFIER.search(a) or _QUALIFIER.search(b))}
    return paths, rows


def verified_cases(store, predictor, molecules, reference_molecules, added, drugs, assessments):
    manifest = json.loads((DEFAULT_OUT / "demo_cases.json").read_text(encoding="utf-8"))
    cases = [check_case(store, c["names"], predictor, c["category"]) for c in manifest["cases"]]
    assert run_check(store, manifest["regimen"], predictor)["pairs_analysed"] == manifest["pair_count"]
    current = next(c for c in cases if c["category"] == "tier3")
    incumbent = next(a["drug_key"] for a in current["p1"] if a["status"] == "accepted")
    used = {incumbent}
    seen_victims = {f["victim"] for f in current["findings"]}
    services = cli.Services(store, default_registry())

    @cache
    def resolves_offline(key):
        try:
            return services.resolve(drugs[key].canonical_name).drug_key == key
        except NetworkDisabled:
            return False

    for row in sorted(added, key=lambda r: (-assessments[r["perpetrator"]]["probability"],
                                           drugs[r["victim"]].canonical_name)):
        a, b = row["perpetrator"], row["victim"]
        if (a in used or b in seen_victims or not row["indexed"]
                or not resolves_offline(a) or not resolves_offline(b)):
            continue
        selected = check_case(store, [drugs[a].canonical_name, drugs[b].canonical_name], predictor, "tier3")
        cases.append(selected)
        used.add(a)
        seen_victims.add(b)
        if len(used) == 3:
            break
    assert len(used) == 3, "Fewer than two additional offline Tier 3 examples"
    identities = {}
    demo_regimen = run_check(store, manifest["regimen"], predictor)
    for drug in (drugs[incumbent], *(drugs[k] for k in {f["victim"] for f in current["findings"]})):
        key = drug.drug_key
        fp = representation_from_smiles(key, feature_smiles(drug))
        saved = store.get_representation(drug.inchikey, REPRESENTATION_VERSION)
        assert saved and fp.ecfp4_bits == saved.ecfp4_bits
        identities[drug.canonical_name] = {
            "drug": drug.model_dump(mode="json"), "feature_smiles": feature_smiles(drug),
            "bit_count": sum(fp.ecfp4_bits), "fingerprint_sha256_packed_big_endian":
                hashlib.sha256(np.packbits(fp.ecfp4_bits).tobytes()).hexdigest(),
            "curated_connectivity_matches": sum(m["structure_key"].startswith(drug.inchikey_skeleton)
                                               for m in molecules)}
        if key == incumbent:
            model = predictor.artifact
            bits = np.asarray([fp.ecfp4_bits], dtype=np.uint8)
            raw = model["estimator"].predict_proba(bits)[:, 1]
            calibrated = model["calibrator"].predict_proba(logit(raw))[:, 1]
            sims = tanimoto_matrix(bits, model["reference"])[0]
            assert np.isclose(calibrated[0], assessments[key]["probability"], atol=1e-12, rtol=0)
            assert np.isclose(sims.max(), assessments[key]["max_train_tanimoto"], atol=1e-7, rtol=0)
            identities[drug.canonical_name]["inference"] = {
                "raw_rf_probability": float(raw[0]), "calibrated_probability": float(calibrated[0]),
                "nearest_training_tanimoto": float(sims.max()),
                "nearest_training_molecules": [reference_molecules[i] for i in np.flatnonzero(sims == sims.max())]}
    new_keys = {r["pair"] for r in added}
    regimen_keys = {tuple(p["pair_key"]) for p in demo_regimen["pairs"]}
    paths, raw = raw_bulk_check(store, new_keys | regimen_keys)
    bulk = {
        "files": [p.name for p in paths],
        "new_pair_bulk_matches": sum(k in raw for k in new_keys),
        "new_pair_bulk_matches_without_qualified_name": sum(
            any(not r["qualified_name"] for r in raw[k].values()) for k in new_keys if k in raw),
        "matched_pairs": [{"names": [drugs[d].canonical_name for d in k], "is_new": k in new_keys,
                           "records": list(raw[k].values())} for k in sorted(raw)],
    }
    return {"cases": cases, "identities": identities, "regimen": manifest["regimen"],
            "regimen_count": manifest["pair_count"], "raw_bulk": bulk}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path)
    args = parser.parse_args()
    os.environ.setdefault("DDI_OFFLINE", "1")
    committed = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in DEFAULT_OUT.iterdir() if p.is_file()}
    snapshot = Path("data/ddi.sqlite")
    coverage = json.loads((DEFAULT_OUT / "coverage.json").read_text(encoding="utf-8"))
    assert hashlib.sha256(snapshot.read_bytes()).hexdigest() == coverage["snapshot_sha256"]
    predictor = load(DEFAULT_OUT / "model.joblib")
    evaluation, molecules, reference_molecules = evaluation_audit(predictor, args.cache,
        json.loads((DEFAULT_OUT / "evaluation.json").read_text(encoding="utf-8")))
    print("Evaluation replay and partition checks passed", flush=True)
    store = read_only_store(snapshot)
    grouped, added, drugs, assessments, totals = coverage_audit(store, predictor)
    cases = verified_cases(store, predictor, molecules, reference_molecules, added, drugs, assessments)
    out = Path(".cache/p1-chembl")
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "validation-audit.json", {
        "evaluation": evaluation, "coverage": totals, "demos": cases, "artifact_sha256": {
            p.name: h for p, h in committed.items()}})
    write_csv(Path("reports/P1_VALIDATION_AUDIT_INHIBITORS.csv"), grouped)
    assert hashlib.sha256(snapshot.read_bytes()).hexdigest() == coverage["snapshot_sha256"]
    assert all(hashlib.sha256(p.read_bytes()).hexdigest() == h for p, h in committed.items())
    print(json.dumps(totals, indent=2))
    print([(c["category"], c["names"]) for c in cases["cases"]])


if __name__ == "__main__":
    main()
