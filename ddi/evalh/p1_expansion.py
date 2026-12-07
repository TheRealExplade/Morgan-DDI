"""P1 expansion (docs/protocols/P1_expansion.md): enzyme-parametrised wrappers.

    python -m ddi.evalh.p1_expansion e6            # CYP3A4 control: stage-1 gate + stage-4 cells

New code only. It calls the committed modules (``train.fit_setting``,
``ablation_v2.fit_setting_v2``, ``ablation_p1.gate``/``exclusion_mask``) without
editing them, writes under ``.cache/p1_expansion/`` and ``results/p1_expansion_*``,
and never touches a committed file. Gate, seeds, thresholds and outcome
definitions are the committed ones.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np

from ddi.evalh import ablation as A
from ddi.evalh import ablation_p1 as P1
from ddi.evalh import ablation_v2 as V
from ddi.evalh import baselines as B
from ddi.evalh.splits import GROUPINGS
from ddi.models.domain import tanimoto_matrix

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / ".cache" / "p1_expansion"
RESULTS = ROOT / "results"
PROGRESS = OUT / "progress.log"
REPEATS = 3                       # protocol 3.3: graph-dependent verdicts get 3 repeats
CELLS = V.CELLS


@dataclass(frozen=True)
class Enzyme:
    key: str
    chembl_csv: Path
    committed_dir: Path
    veith_csv: Path
    veith_sha256: str
    veith_rows: int
    veith_active: int


_TDC = Path("/home/banu/external-data/tdc_veith_expansion")
ENZYMES = {
    "cyp3a4": Enzyme("cyp3a4", P1.CSV_PATH, P1.COMMITTED, V.VEITH_CSV,
                     V.VEITH_SHA256, V.VEITH_ROWS, V.VEITH_ACTIVE),
    "cyp2d6": Enzyme("cyp2d6", ROOT / "data/raw/chembl/cyp2d6_v37_api_r2_activities_raw.csv",
                     ROOT / "models/p1-chembl-v37-api-r2-cyp2d6", _TDC / "cyp2d6_veith_tdc.csv",
                     "0db6dcb8a30d2961fd533cc69e910df1fde7b694d87a869f929e8bc725ca39c1", 13130, 2514),
    "cyp2c9": Enzyme("cyp2c9", ROOT / "data/raw/chembl/cyp2c9_v37_api_r2_activities_raw.csv",
                     ROOT / "models/p1-chembl-v37-api-r2-cyp2c9", _TDC / "cyp2c9_veith_tdc.csv",
                     "7a9e96c1f1040d00c435ca75a3cf808ade045d3b06fd2f7aafc735cc876e8735", 12092, 4045),
    "cyp2c19": Enzyme("cyp2c19", ROOT / "data/raw/chembl/cyp2c19_v37_api_r2_activities_raw.csv",
                      ROOT / "models/p1-chembl-v37-api-r2-cyp2c19", _TDC / "cyp2c19_veith_tdc.csv",
                      "53407bd5b4d126b26c5201ecceaf35b4fc4b43a3d31ee1f67f3629587d032d13", 12665, 5819),
    "cyp1a2": Enzyme("cyp1a2", ROOT / "data/raw/chembl/cyp1a2_v37_api_r2_activities_raw.csv",
                     ROOT / "models/p1-chembl-v37-api-r2-cyp1a2", _TDC / "cyp1a2_veith_tdc.csv",
                     "222c06b5503d88aac1f74765587035b93028299fc89d011923886abb27349a9b", 12579, 5829),
}
# Protocol 5: pooled when ChEMBL has >= 500 labelled structures with >= 75 positives and >= 75 negatives.
POOL_MIN = (500, 75, 75)
DOCS_DATA = ROOT / "docs" / "data"


# ----------------------------------------------------------------- bookkeeping

def progress(cell: str, note: str = "") -> None:
    """One line per finished cell: UTC time, cell name."""
    PROGRESS.parent.mkdir(parents=True, exist_ok=True)
    line = f"{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} {cell}" + (f" {note}" if note else "")
    with PROGRESS.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line, flush=True)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def environment() -> dict:
    import sklearn
    import torch
    import xgboost
    from ddi.property_ml import graph as G
    cpu = ""
    try:
        cpu = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name"))
    except (OSError, StopIteration):
        pass
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                                capture_output=True, text=True).stdout.strip())
    return {"cpu_model": cpu, "logical_cores": os.cpu_count(), "torch_threads": torch.get_num_threads(),
            "N_THREADS_constant": G.N_THREADS, "torch": torch.__version__,
            "torch_config": torch.__config__.show().splitlines()[:12],
            "python": platform.python_version(), "numpy": np.__version__, "sklearn": sklearn.__version__,
            "xgboost": xgboost.__version__, "git_sha": sha, "git_tracked_files_modified": dirty}


# --------------------------------------------------------------------- stage 1

def stage1(enz: Enzyme, seed: int = P1.P1_SEED) -> dict:
    """The committed ChEMBL-only scaffold gate (the call sequence of
    scripts/p1_gate_multiseed.py), returning the complete model report."""
    from ddi.property_ml import evaluate as E
    from ddi.property_ml import train as T
    from ddi.property_ml.endpoints_expansion import ENDPOINTS
    molecules, _, curation, arrays = T.dataset(enz.chembl_csv, None, ENDPOINTS[enz.key])
    meta = json.loads((enz.committed_dir / "metadata.json").read_text(encoding="utf-8"))
    if curation["sha256"] != meta["input_sha256"]:
        raise SystemExit("input data differs from the committed run")
    y = np.asarray([m["label"] for m in molecules])
    _, scaffold = E.groups_for(arrays["fps"], arrays["keys"].tolist(), arrays["scaffolds"].tolist())
    E.SEED = seed
    parts = E.partition(y, scaffold, None)
    report, _, winner, _ = T.fit_setting("scaffold", arrays, y, scaffold, parts)
    passed, cond = P1.gate(report[winner], report[winner]["test"])
    return {"models": json.loads(json.dumps(report, default=float)), "selection": winner,
            "gate_pass": bool(passed), "input_sha256": curation["sha256"]}


def diff_exact(new, old, path="") -> list[str]:
    """Every difference between two JSON-like values; floats compared for equality."""
    if isinstance(old, dict) and isinstance(new, dict):
        out = []
        for k in sorted(set(old) | set(new)):
            if k not in new or k not in old:
                out.append(f"{path}/{k}: present in only one")
            else:
                out += diff_exact(new[k], old[k], f"{path}/{k}")
        return out
    if isinstance(old, list) and isinstance(new, list):
        if len(old) != len(new):
            return [f"{path}: length {len(new)} vs {len(old)}"]
        return [d for i, (a, b) in enumerate(zip(new, old)) for d in diff_exact(a, b, f"{path}[{i}]")]
    return [] if new == old else [f"{path}: {new!r} vs {old!r}"]


def diff_close(new, old, tol: float = 1e-12) -> tuple[list[str], float]:
    """Differences between two JSON-like values, floats equal within ``tol`` (absolute).
    Returns the real differences and the largest float discrepancy tolerated."""
    worst = [0.0]

    def walk(a, b, path):
        if isinstance(a, dict) and isinstance(b, dict):
            return [d for k in sorted(set(a) | set(b))
                    for d in (walk(a[k], b[k], f"{path}/{k}") if k in a and k in b else [f"{path}/{k}: one side only"])]
        if isinstance(a, list) and isinstance(b, list):
            return ([f"{path}: length {len(a)} vs {len(b)}"] if len(a) != len(b)
                    else [d for i, (x, y) in enumerate(zip(a, b)) for d in walk(x, y, f"{path}[{i}]")])
        if isinstance(a, float) and isinstance(b, float):
            worst[0] = max(worst[0], abs(a - b))
            return [] if abs(a - b) <= tol else [f"{path}: {a!r} vs {b!r}"]
        return [] if a == b else [f"{path}: {a!r} vs {b!r}"]
    out = walk(new, old, "")
    return out, worst[0]


# --------------------------------------------------------------- pooled fitting

def pool_stage4(enz: Enzyme) -> dict:
    """The stage-4 builder, unchanged, for the E6 control (CYP3A4 only)."""
    cache = OUT / enz.key / "pooled.joblib"
    key = (enz.veith_sha256, sha256_file(enz.chembl_csv))
    if cache.exists():
        got = joblib.load(cache)
        if got["key"] == key and "pool_decision" not in got["pool"]["report"]:
            return got["pool"]
    saved = (V.VEITH_CSV, V.VEITH_SHA256, V.VEITH_ROWS, V.VEITH_ACTIVE, V.OUT, P1.CSV_PATH, P1.COMMITTED)
    V.VEITH_CSV, V.VEITH_SHA256, V.VEITH_ROWS, V.VEITH_ACTIVE = (
        enz.veith_csv, enz.veith_sha256, enz.veith_rows, enz.veith_active)
    V.OUT, P1.CSV_PATH, P1.COMMITTED = OUT / enz.key / "stage4_scratch", enz.chembl_csv, enz.committed_dir
    try:
        P = V._build_pool()
    finally:
        V.VEITH_CSV, V.VEITH_SHA256, V.VEITH_ROWS, V.VEITH_ACTIVE, V.OUT, P1.CSV_PATH, P1.COMMITTED = saved
    (OUT / enz.key).mkdir(parents=True, exist_ok=True)
    joblib.dump({"key": key, "pool": P}, cache, compress=3)
    return P


def pool_decision(labelled: int, positives: int, negatives: int) -> str:
    n, pos, neg = POOL_MIN
    return "pooled" if labelled >= n and positives >= pos and negatives >= neg else "veith_only"


def load_veith(enz: Enzyme) -> list[dict]:
    raw = enz.veith_csv.read_bytes()
    if hashlib.sha256(raw).hexdigest() != enz.veith_sha256:
        raise SystemExit(f"{enz.key}: the Veith file does not match the recorded hash")
    rows = list(csv.DictReader(raw.decode("utf-8").splitlines()))
    ones = sum(int(r["Y"]) for r in rows)
    if (len(rows), ones) != (enz.veith_rows, enz.veith_active):
        raise SystemExit(f"{enz.key}: Veith counts {len(rows)}/{ones} differ from {enz.veith_rows}/{enz.veith_active}")
    return rows


def pool(enz: Enzyme) -> dict:
    """The pooled labelled table (ChEMBL by the committed curation, plus Veith structures
    not already in ChEMBL; ChEMBL wins on overlap), or Veith only when ChEMBL is too small.
    Cached by the two input hashes. Counts and the invalid-SMILES log go in ``report``."""
    cache = OUT / enz.key / "pooled_v2.joblib"
    key = (enz.veith_sha256, sha256_file(enz.chembl_csv))
    if cache.exists():
        got = joblib.load(cache)
        if got["key"] == key:
            return got["pool"]
    P = _build_pool(enz)
    (OUT / enz.key).mkdir(parents=True, exist_ok=True)
    joblib.dump({"key": key, "pool": P}, cache, compress=3)
    return P


def _build_pool(enz: Enzyme) -> dict:
    from ddi.data.chem.features import feature_smiles_from
    from ddi.property_ml import train as T
    from ddi.property_ml.curate import fingerprint, structure
    from ddi.property_ml.endpoints_expansion import ENDPOINTS

    chembl, _, cur, _ = T.dataset(enz.chembl_csv, None, ENDPOINTS[enz.key])
    decision = pool_decision(cur["labelled_structures"], cur["positive"], cur["negative"])
    for m in chembl:
        m["origin"] = "chembl"
    chembl_label = {m["structure_key"]: m["label"] for m in chembl}
    rows = load_veith(enz)
    invalid, by_key = [], {}
    for r in rows:
        try:
            k, std = structure(r["Drug"])
            fingerprint(k, std)
        except (ValueError, RuntimeError) as exc:
            invalid.append({"Drug_ID": r["Drug_ID"], "Y": r["Y"], "smiles": r["Drug"],
                            "error": f"{type(exc).__name__}: {exc}"})
            continue
        by_key.setdefault(k, {"std": std, "labels": [], "cids": []})
        by_key[k]["labels"].append(int(r["Y"]))
        by_key[k]["cids"].append(r["Drug_ID"])
    veith, merged, conflict, overlap = [], 0, 0, Counter()
    disagree = {"chembl1_veith0": [], "chembl0_veith1": []}
    for k, e in sorted(by_key.items()):
        merged += len(e["labels"]) - 1
        if len(set(e["labels"])) != 1:
            conflict += 1
            continue
        label = e["labels"][0]
        if k in chembl_label:
            overlap[(chembl_label[k], label)] += 1
            if chembl_label[k] != label:
                disagree[f"chembl{chembl_label[k]}_veith{label}"].append(k)
            if decision == "pooled":
                continue                       # ChEMBL wins on overlap (stage-4 rule)
        veith.append({"structure_key": k, "smiles": e["std"], "label": label,
                      "compound_ids": sorted(set(e["cids"])), "assay_ids": ["AID1851"],
                      "document_ids": ["PMC2783980"], "sources": [V.VEITH_SOURCE],
                      "usable_rows": len(e["labels"]), "origin": "veith"})
    table = (chembl if decision == "pooled" else []) + veith
    arrays = T.feature_arrays(table)
    smiles = [feature_smiles_from(m["smiles"]) for m in table]
    report = {
        "enzyme": enz.key, "pool_decision": decision, "pool_rule_min_labelled_pos_neg": list(POOL_MIN),
        "chembl_input_sha256": cur["sha256"], "chembl_rows": cur["rows"],
        "chembl_distinct_compounds": cur["distinct_compounds"], "chembl_excluded_rows": cur["excluded_rows"],
        "chembl_eligible_assay_rows": cur["eligible_assay_rows"], "chembl_eligible_structures": cur["eligible_structures"],
        "chembl_ambiguous_structures": cur["ambiguous_structures"],
        "chembl_labelled": cur["labelled_structures"], "chembl_positive": cur["positive"],
        "chembl_negative": cur["negative"],
        "veith_file_sha256": enz.veith_sha256, "veith_rows": len(rows), "veith_active": enz.veith_active,
        "veith_invalid_smiles": len(invalid), "veith_rows_merged_same_inchikey": merged,
        "veith_conflicting_structures_dropped": conflict,
        "veith_structures_after_cleaning": len(by_key) - conflict,
        "overlap_with_chembl_full_inchikey": sum(overlap.values()),
        "overlap_label_agreement": {"chembl0_veith0": overlap[(0, 0)], "chembl1_veith1": overlap[(1, 1)],
                                    "chembl0_veith1": overlap[(0, 1)], "chembl1_veith0": overlap[(1, 0)]},
        "veith_rows_in_table": len(veith), "veith_positive_in_table": sum(m["label"] for m in veith),
        "table_structures": len(table), "table_positive": sum(m["label"] for m in table)}
    return {"molecules": table, "arrays": arrays, "smiles": smiles, "report": report, "invalid": invalid,
            "overlap_disagree": disagree, "chembl_seen": set(cur["structures_seen"])}


def without_structures(P: dict, drop_keys: set[str]) -> dict:
    """The pooled table with the given structures removed (both sources' rows for them).
    Used only by labelled exploratory checks."""
    keys = P["arrays"]["keys"].tolist()
    keep = np.array([k not in drop_keys for k in keys], dtype=bool)
    arrays = {k: (v[keep] if k != "names" else v) for k, v in P["arrays"].items()}
    return {**P, "arrays": arrays, "smiles": [s for s, kp in zip(P["smiles"], keep) if kp],
            "molecules": [m for m, kp in zip(P["molecules"], keep) if kp]}


def fit_cell(enz: Enzyme, cell: str, P: dict, run: str, seed: int = P1.P1_SEED, variant: str = "all",
             export: Path | None = None) -> dict:
    """One pooled P1 fit for ``cell``: stage-4 ``fit_cell`` logic with leakage asserted,
    plus the ChEMBL-row and screen-row diagnostics of protocol 7.4. Returns the audit,
    the model report and the gate verdict with and without the graph family."""
    from ddi.data.store import default_store
    from ddi.property_ml import evaluate as E

    store = default_store()
    mol, arrays, smiles = P["molecules"], P["arrays"], P["smiles"]
    keys = arrays["keys"].tolist()
    origin = np.array([m["origin"] for m in mol])
    held, held_skel, held_fp = [], set(), np.zeros((0, 1024), dtype=np.uint8)
    drop = by_skel = by_sim = np.zeros(len(keys), dtype=bool)
    if cell != "S0":
        held = P1.held_out_drugs(cell)
        bits = B.load_bits(store)
        fps_h = []
        for k in held:
            d = store.get_drug(k)
            if d is not None and d.inchikey_skeleton:
                held_skel.add(d.inchikey_skeleton)
            if k in bits:
                fps_h.append(bits[k])
        held_fp = np.asarray(fps_h, dtype=np.uint8)
        drop, by_skel, by_sim = P1.exclusion_mask(keys, arrays["fps"], held_skel, held_fp)
    keep = ~drop
    kept = {k: (v[keep] if k != "names" else v) for k, v in arrays.items()}
    kept_smiles = [s for s, kp in zip(smiles, keep) if kp]
    kept_mol = [m for m, kp in zip(mol, keep) if kp]
    k_origin = origin[keep]
    y = np.asarray([m["label"] for m in kept_mol])
    _, scaffold = E.groups_for(kept["fps"], kept["keys"].tolist(), kept["scaffolds"].tolist())
    E.SEED = seed
    parts = E.partition(y, scaffold, None)
    if variant == "split":              # only the split uses the run's seed (protocol 7.2)
        E.SEED = P1.P1_SEED
    graph_seed = seed if variant == "all" else P1.P1_SEED
    _seed_graph(graph_seed)

    kept_skel = {k.split("-", 1)[0] for k in kept["keys"].tolist()}
    max_sim = {"pooled": 0.0, "veith": 0.0}
    if len(held_fp):
        max_sim["pooled"] = float(tanimoto_matrix(held_fp, kept["fps"]).max())
        max_sim["veith"] = float(tanimoto_matrix(held_fp, kept["fps"][k_origin == "veith"]).max())
    v_skel = {k.split("-", 1)[0] for k, o in zip(kept["keys"].tolist(), k_origin) if o == "veith"}
    assert not (kept_skel & held_skel), "a held-out skeleton remains in the pooled training export"
    assert not (v_skel & held_skel), "a held-out skeleton remains among the Veith rows"
    assert max_sim["pooled"] < P1.NEAR and max_sim["veith"] < P1.NEAR, \
        "a held-out drug has a near-duplicate in the training export"

    t0 = time.time()
    try:
        report, fit, winner, scored, sim_test = V.fit_setting_v2(kept, kept_smiles, y, scaffold, parts)
    finally:
        _seed_graph(None)
    row = report[winner]
    passed, cond = P1.gate(row, row["test"])
    non_graph = max((k for k in fit if k not in ("descriptor", "graph")), key=lambda k: (
        report[k]["threshold"] is not None,
        report[k]["validation"]["in_domain"]["auprc"] or 0,
        -(report[k]["validation"]["in_domain"]["brier"] or 1)))
    # The winner rule over the same families without the graph model.
    passed_ng, _ = P1.gate(report[non_graph], report[non_graph]["test"])
    if export is not None:               # step 3 only: the fitted model in the stage-4 artifact format
        from ddi.evalh.p1_expansion_down import write_artifact
        write_artifact(enz, cell, P, export, fit[winner], winner, report, passed, kept, parts, kept_skel)
    ti = parts["test"]
    chembl = V.chembl_only(y[ti], scored[winner], sim_test, k_origin[ti], row["threshold"])
    screen = _subset(y[ti], scored[winner], sim_test, k_origin[ti] == "veith", row["threshold"])
    d_out = OUT / enz.key / run / cell
    d_out.mkdir(parents=True, exist_ok=True)
    graph_trials = report["graph"]["tuning"]
    audit = {
        "enzyme": enz.key, "cell": cell, "run": run, "n_heldout_drugs": len(held),
        "n_export_before": len(keys), "n_export_dropped": int(drop.sum()),
        "n_dropped_by_skeleton": int(by_skel.sum()),
        "n_dropped_by_similarity_only": int((by_sim & ~by_skel).sum()),
        "n_export_after": int(keep.sum()), "n_export_after_veith": int((k_origin == "veith").sum()),
        "max_tanimoto_heldout_to_export": round(max_sim["pooled"], 4),
        "max_tanimoto_heldout_to_veith_rows": round(max_sim["veith"], 4),
        "seed": seed, "variant": variant, "max_tanimoto_test_to_train": round(float(sim_test.max()), 4),
        "selected_family": winner, "selected_graph_depth": (
            [t["parameters"].get("depth") for t in graph_trials]
            [int(np.argmax([t["validation_auprc"] for t in graph_trials]))]),
        "graph_trials": [{"depth": t["parameters"].get("depth"), "validation_auprc": t["validation_auprc"],
                          "best_epoch": t["best_epoch"]} for t in graph_trials],
        "n_test": len(ti), "n_test_in_domain": row["test"]["in_domain"]["n"],
        "test_share_screen_rows": round(float((k_origin[ti] == "veith").mean()), 4),
        "emitted": row["test"]["emitted"], "precision": row["test"]["accepted_precision"],
        "precision_lower": cond["_prec_low"], "ap_gain_over_descriptor_lower": cond["_ap_low"],
        "gate_pass": bool(passed), "gate_pass_without_graph": bool(passed_ng),
        "best_non_graph_family": non_graph,
        "graph_dependent": winner == "graph" or bool(passed) != bool(passed_ng),
        "failed_conditions": ";".join(k for k, v in cond.items() if not k.startswith("_") and not v),
        "threshold": row["threshold"], "fit_seconds": round(time.time() - t0),
        "chembl_only_test": chembl, "screen_only_test": screen,
        "pooled_input_sha256": {"chembl": sha256_file(enz.chembl_csv), "veith": enz.veith_sha256}}
    (d_out / "audit.json").write_text(json.dumps(audit, indent=2, default=float))
    (d_out / "evaluation.json").write_text(json.dumps(
        {"scaffold": {"selection": winner, "models": report}}, indent=2, default=float))
    return {"audit": audit, "report": json.loads(json.dumps(report, default=float)), "winner": winner}


def _seed_graph(seed: int | None) -> None:
    """Give ``GraphClassifier`` a default seed for the duration of one fit (restored with
    ``None``). ``fit_setting_v2`` builds the graph with its default seed; a variant in which
    all seeds vary needs the graph's seed to vary too, without editing graph.py."""
    from ddi.property_ml import graph as G
    if not hasattr(G, "_ORIGINAL_CLASSIFIER"):
        G._ORIGINAL_CLASSIFIER = G.GraphClassifier
    base = G._ORIGINAL_CLASSIFIER
    if seed is None or seed == base().seed:
        G.GraphClassifier = base
        return

    class Seeded(base):
        def __init__(self, **kw):
            kw.setdefault("seed", seed)
            super().__init__(**kw)
    G.GraphClassifier = Seeded


def _subset(y, scores, sims, mask, threshold) -> dict:
    """``chembl_only`` for an arbitrary row mask (here: the screen rows)."""
    from ddi.property_ml import evaluate as E
    if mask.sum() < 2 or len(np.unique(y[mask])) < 2:
        return {"n": int(mask.sum())}
    r = E.operating_metrics(y[mask], scores[mask], sims[mask], threshold)
    return {"n": int(mask.sum()), "n_in_domain": r["in_domain"]["n"], "auroc_in_domain": r["in_domain"]["auroc"],
            "auprc_in_domain": r["in_domain"]["auprc"], "emitted": r["emitted"],
            "accepted_precision": r["accepted_precision"]}


# ------------------------------------------------------------ the E6 comparison

EXACT_FAMILIES = ("descriptor", "random_forest", "xgboost", "rbf_svm", "ensemble")
FAMILY_FIELDS = {"raw_validation_auprc": ("raw_validation_auprc",),
                 "val_in_domain_auprc": ("validation", "in_domain", "auprc"),
                 "emission_threshold": ("threshold",),
                 "test_in_domain_auroc": ("test", "in_domain", "auroc"),
                 "test_in_domain_auprc": ("test", "in_domain", "auprc"),
                 "test_emitted": ("test", "emitted"),
                 "test_accepted_precision": ("test", "accepted_precision")}


def _get(d, path):
    for p in path:
        d = d[p]
    return d


def committed_families() -> dict:
    out = {}
    for r in csv.DictReader((RESULTS / "ablation_stage4_p1_families_v2.csv").open(encoding="utf-8")):
        out[(r["cell"], r["family"])] = r
    return out


def committed_gate() -> dict:
    return {r["cell"]: r for r in csv.DictReader(
        (RESULTS / "ablation_stage4_p1_gate_v1v2.csv").open(encoding="utf-8")) if r["p1"] == "v2"}


def _same(csv_value: str, value) -> bool:
    if value is None:
        return csv_value == ""
    try:
        return float(csv_value) == float(value)
    except ValueError:
        return csv_value == str(value)


def compare_cell(cell: str, run: str, res: dict) -> list[dict]:
    """Protocol 3.3 tolerance, items 1 to 3, for one cell: field-by-field against the
    committed stage-4 CSV. Graph rows are exempt from equality and reported as such."""
    ref, rows = committed_families(), []
    for family, r in res["report"].items():
        for name, path in FAMILY_FIELDS.items():
            got = _get(r, path)
            want = ref[(cell, family)][name]
            rows.append({"cell": cell, "run": run, "family": family, "field": name, "committed": want,
                         "new": "" if got is None else repr(got),
                         "exact": _same(want, got),
                         "rule": "exact" if family in EXACT_FAMILIES else "exempt (depth-3 draw)"})
    return rows


def run_e6() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    enz = ENZYMES["cyp3a4"]
    env = environment()
    (OUT / "e6_environment.json").write_text(json.dumps(env, indent=2))
    progress("e6:start", f"git={env['git_sha'][:10]}")

    # (a) stage-1 ChEMBL-only gate against the committed evaluation.json
    t0 = time.time()
    s1 = stage1(enz)
    committed = json.loads((enz.committed_dir / "evaluation.json").read_text(encoding="utf-8"))["scaffold"]
    diffs = diff_exact(s1["models"], committed["models"])
    (OUT / "e6_stage1.json").write_text(json.dumps({"differences": diffs, "selection": s1["selection"],
                                                    "gate_pass": s1["gate_pass"]}, indent=2))
    progress("e6:stage1", f"selection={s1['selection']} differences={len(diffs)} gate={s1['gate_pass']} "
                          f"{time.time() - t0:.0f}s")

    # (b) pooled table; must equal the committed pooling report
    P = pool_stage4(enz)
    committed_pool = json.loads((RESULTS / "ablation_stage4_pooling_v2.json").read_text())
    pool_diffs = diff_exact(json.loads(json.dumps(P["report"])), committed_pool)
    progress("e6:pool", f"differences_vs_committed={len(pool_diffs)}")

    runs, cmp_rows, gate_ref = [], [], committed_gate()
    for cell in CELLS:
        res = fit_cell(enz, cell, P, "r0")
        progress(f"e6:{cell}:r0", f"family={res['winner']} gate={res['audit']['gate_pass']} "
                                  f"emitted={res['audit']['emitted']} {res['audit']['fit_seconds']}s")
        runs.append((cell, "r0", res))
        cmp_rows += compare_cell(cell, "r0", res)
        if res["audit"]["graph_dependent"]:
            for i in range(1, REPEATS + 1):
                rep = fit_cell(enz, cell, P, f"r{i}")
                progress(f"e6:{cell}:r{i}", f"family={rep['winner']} gate={rep['audit']['gate_pass']} "
                                            f"emitted={rep['audit']['emitted']} {rep['audit']['fit_seconds']}s")
                runs.append((cell, f"r{i}", rep))
                cmp_rows += compare_cell(cell, f"r{i}", rep)

    write_e6_results(s1, diffs, pool_diffs, runs, cmp_rows, gate_ref, env)
    progress("e6:done")


def write_e6_results(s1, diffs, pool_diffs, runs, cmp_rows, gate_ref, env) -> None:
    RESULTS.mkdir(exist_ok=True)
    cells = []
    for cell, run, res in runs:
        a = res["audit"]
        g = gate_ref[cell]
        cells.append({
            "cell": cell, "run": run, "selected_family": a["selected_family"],
            "selected_graph_depth": a["selected_graph_depth"],
            "depth3_validation_auprc": next(t["validation_auprc"] for t in a["graph_trials"] if t["depth"] == 3),
            "depth3_best_epoch": next(t["best_epoch"] for t in a["graph_trials"] if t["depth"] == 3),
            "depth5_validation_auprc": next(t["validation_auprc"] for t in a["graph_trials"] if t["depth"] == 5),
            "emitted": a["emitted"], "precision": a["precision"], "precision_lower": a["precision_lower"],
            "ap_gain_lower": a["ap_gain_over_descriptor_lower"], "gate_pass": a["gate_pass"],
            "gate_pass_without_graph": a["gate_pass_without_graph"], "graph_dependent": a["graph_dependent"],
            "committed_family": g["family"], "committed_emitted": g["emitted"],
            "committed_precision": g["precision"], "committed_precision_lower": g["precision_lower"],
            "committed_gate_pass": g["gate_pass"],
            "chembl_only_n": a["chembl_only_test"].get("n"), "chembl_only_emitted": a["chembl_only_test"].get("emitted"),
            "chembl_only_precision": a["chembl_only_test"].get("accepted_precision"),
            "screen_only_n": a["screen_only_test"].get("n"), "screen_only_emitted": a["screen_only_test"].get("emitted"),
            "screen_only_precision": a["screen_only_test"].get("accepted_precision"),
            "test_share_screen_rows": a["test_share_screen_rows"],
            "max_tanimoto_heldout_to_export": a["max_tanimoto_heldout_to_export"],
            "fit_seconds": a["fit_seconds"]})
    A._write(RESULTS / "p1_expansion_e6_cells.csv", cells)
    A._write(RESULTS / "p1_expansion_e6_reproduction.csv", cmp_rows)
    summary = {"stage1_differences_vs_committed": diffs, "stage1_selection": s1["selection"],
               "stage1_gate_pass": s1["gate_pass"], "pooling_differences_vs_committed": pool_diffs,
               "environment": env}
    (RESULTS / "p1_expansion_e6_summary.json").write_text(json.dumps(summary, indent=2))


def data_card(key: str) -> dict:
    """Phase 3 for one enzyme: build the table, write the counts, the invalid-SMILES log
    and the card under docs/data/. The data itself is never written there."""
    enz = ENZYMES[key]
    P = pool(enz)
    r = P["report"]
    DOCS_DATA.mkdir(parents=True, exist_ok=True)
    (DOCS_DATA / f"{key}_counts.json").write_text(json.dumps(r, indent=2, sort_keys=True) + "\n")
    with (DOCS_DATA / f"{key}_veith_invalid_smiles.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["Drug_ID", "Y", "smiles", "error"], lineterminator="\n")
        w.writeheader()
        w.writerows(P["invalid"])
    name = key.upper()
    ex = ", ".join(f"{k} {v}" for k, v in sorted(r["chembl_excluded_rows"].items(), key=lambda kv: -kv[1]))
    ov = r["overlap_label_agreement"]
    md = f"""# Data card: {name} (P1 expansion)

Research prototype, not for clinical use. Counts below are generated by
`python -m ddi.evalh.p1_expansion data {key}` and are also in `{key}_counts.json`.
The data files themselves are not in the repository.

## ChEMBL
* Release ChEMBL_37 (released 2026-05-01), human single-protein target, IC50, standard_flag=1
  (`scripts/fetch_chembl_activities.py`); curation by `ddi.property_ml.curate` with the endpoint in
  `ddi.property_ml.endpoints_expansion` (IC50 at or below 10,000 nM is an inhibitor; conflicting votes dropped).
* Input file SHA-256: `{r['chembl_input_sha256']}`
* Rows {r['chembl_rows']}; distinct compounds {r['chembl_distinct_compounds']}; eligible assay rows {r['chembl_eligible_assay_rows']};
  eligible structures {r['chembl_eligible_structures']}; ambiguous structures {sum(r['chembl_ambiguous_structures'].values())}
* **Labelled structures {r['chembl_labelled']}** (positive {r['chembl_positive']}, negative {r['chembl_negative']})
* Rows excluded, by reason: {ex}

## Veith screen (TDC `{name}_Veith`)
* Source assay PubChem AID 1851 (NCATS); Veith et al. 2009, Nat Biotechnol 27(11):1050-1055.
* Licence: CC BY 4.0, as listed on the TDC dataset page (https://tdcommons.ai/single_pred_tasks/adme/), accessed 4 December 2026.
* File SHA-256: `{r['veith_file_sha256']}`; rows {r['veith_rows']}; actives {r['veith_active']} (label as distributed; no potency in the file).
* The 10 uM equivalence of the TDC label cannot be verified and is not assumed (protocol 4.3).
* Invalid or unfeaturisable SMILES: {r['veith_invalid_smiles']} (listed in `{key}_veith_invalid_smiles.csv`)
* Rows merged because they share a full InChIKey: {r['veith_rows_merged_same_inchikey']}; structures dropped for conflicting labels: {r['veith_conflicting_structures_dropped']}
* Structures after cleaning: {r['veith_structures_after_cleaning']}

## Overlap with ChEMBL (full InChIKey)
* Shared structures {r['overlap_with_chembl_full_inchikey']}: both inactive {ov['chembl0_veith0']}, both active {ov['chembl1_veith1']}, ChEMBL inactive and screen active {ov['chembl0_veith1']}, ChEMBL active and screen inactive {ov['chembl1_veith0']}

## Pool decision (rule fixed in the protocol before any count: ChEMBL labelled >= 500, positives >= 75, negatives >= 75)
* **{r['pool_decision']}**
* Table for modelling: {r['table_structures']} structures ({r['table_positive']} positive); Veith rows in it {r['veith_rows_in_table']} ({r['veith_positive_in_table']} positive)
"""
    (DOCS_DATA / f"{key}.md").write_text(md, encoding="utf-8")
    return r


# ------------------------------------------------------------------------ E1 / E3-E5

SEEDS5 = tuple(range(20261123, 20261128))


def plan(seeds=SEEDS5) -> list[tuple[str, int]]:
    """Distinct scaffold-split fits. The split-only and all-vary variants coincide at the
    committed seed, so that fit is run once and counted in both."""
    base = seeds[0]
    return [("both", base)] + [(v, sd) for v in ("split", "all") for sd in seeds[1:]]


def result_path(key: str, variant: str, seed: int, rep: int) -> Path:
    return OUT / key / "runs" / f"{variant}_{seed}_r{rep}.json"


def worker(key: str, variant: str, seed: int, rep: int) -> None:
    enz = ENZYMES[key]
    path = result_path(key, variant, seed, rep)
    if path.exists():
        return
    P = pool(enz)
    res = fit_cell(enz, "S0", P, f"{variant}_{seed}_r{rep}", seed=seed,
                   variant="split" if variant == "split" else "all")
    a = res["audit"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"enzyme": key, "variant": variant, "seed": seed, "rep": rep, "audit": a,
                                "report": res["report"]}, default=float))
    progress(f"{key}:{variant}:{seed}:r{rep}", f"family={a['selected_family']} gate={a['gate_pass']} "
                                               f"emitted={a['emitted']} {a['fit_seconds']}s")


def _run_batch(key: str, jobs: list[tuple[str, int, int]], workers: int = 3) -> None:
    import subprocess as sp
    todo = [j for j in jobs if not result_path(key, *j).exists()]
    live: list = []
    while todo or live:
        while todo and len(live) < workers:
            v, sd, rep = todo.pop(0)
            live.append(sp.Popen([sys.executable, "-m", "ddi.evalh.p1_expansion", "worker", key, v, str(sd), str(rep)],
                                 cwd=ROOT, stdout=open(OUT / key / "worker.log", "a"), stderr=sp.STDOUT))
        time.sleep(15)
        for p in list(live):
            if p.poll() is not None:
                if p.returncode:
                    raise SystemExit(f"a worker failed (exit {p.returncode}); see {OUT / key / 'worker.log'}")
                live.remove(p)


def load_runs(key: str) -> list[dict]:
    return [json.loads(f.read_text()) for f in sorted((OUT / key / "runs").glob("*.json"))]


def verdicts(runs: list[dict]) -> dict:
    """Per (variant, seed): the r0 gate result, and, for graph-dependent runs, whether all
    four fits (r0 and three repeats) agree. Unstable counts as not passing (protocol 3.3)."""
    by: dict[tuple[str, int], list[dict]] = {}
    for r in runs:
        by.setdefault((r["variant"], r["seed"]), []).append(r)
    out = {}
    for k, rs in by.items():
        rs.sort(key=lambda r: r["rep"])
        r0 = rs[0]["audit"]
        dep = r0["graph_dependent"]
        need = REPEATS + 1 if dep else 1
        gates = [r["audit"]["gate_pass"] for r in rs]
        complete = len(rs) >= need
        stable = complete and len(set(gates)) == 1
        out[k] = {"gate_r0": bool(r0["gate_pass"]), "graph_dependent": dep, "complete": complete,
                  "stable": stable, "passes": bool(stable and gates[0]),
                  "status": ("pending" if not complete else "pass" if stable and gates[0]
                             else "fail" if stable else "graph-unstable")}
    return out


def admission(v: dict, base_chembl_precision, base_chembl_emitted) -> dict:
    """Protocol section 9, applied to the output of ``verdicts``."""
    base = v.get(("both", SEEDS5[0]))
    split_only = [v.get(("both", SEEDS5[0]))] + [v.get(("split", sd)) for sd in SEEDS5[1:]]
    all_vary = [v.get(("both", SEEDS5[0]))] + [v.get(("all", sd)) for sd in SEEDS5[1:]]
    count = lambda xs: sum(1 for x in xs if x and x["passes"])
    pending = any(x is None or not x["complete"] for x in split_only + all_vary)
    n_split, n_all = count(split_only), count(all_vary)
    if pending:
        label = "pending"
    elif base["passes"] and n_split >= 4:
        label = "admitted"
    elif base["passes"]:
        label = "split-dependent"
    else:
        label = "not admitted"
    screen_driven = (label in ("admitted", "split-dependent") and
                     ((base_chembl_precision or 0) < 0.75 or (base_chembl_emitted or 0) < 15))
    return {"label": label, "committed_split_passes": bool(base and base["passes"]),
            "splits_passed_split_only": n_split, "splits_passed_all_vary": n_all,
            "pass_driven_by_screen_rows": bool(screen_driven)}


def run_e1(key: str = "cyp2d6") -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / key).mkdir(parents=True, exist_ok=True)
    (OUT / f"{key}_environment.json").write_text(json.dumps(environment(), indent=2))
    progress(f"{key}:start")
    pool(ENZYMES[key])
    _run_batch(key, [(v, sd, 0) for v, sd in plan()])
    progress(f"{key}:first-fits-done")
    while True:
        runs = load_runs(key)
        need = [(r["variant"], r["seed"], rep) for r in runs if r["rep"] == 0 and r["audit"]["graph_dependent"]
                for rep in range(1, REPEATS + 1)]
        todo = [j for j in need if not result_path(key, *j).exists()]
        if not todo:
            break
        _run_batch(key, todo)
    progress(f"{key}:repeats-done")
    write_e1_results(key)
    progress(f"{key}:done")


def write_e1_results(key: str) -> dict:
    runs = load_runs(key)
    v = verdicts(runs)
    rows = []
    for r in sorted(runs, key=lambda r: (r["variant"], r["seed"], r["rep"])):
        a = r["audit"]
        g = {t["depth"]: t for t in a["graph_trials"]}
        rows.append({
            "enzyme": key, "variant": r["variant"], "seed": r["seed"], "rep": r["rep"],
            "selected_family": a["selected_family"], "selected_graph_depth": a["selected_graph_depth"],
            "n_test": a["n_test"], "n_test_in_domain": a["n_test_in_domain"],
            "emitted": a["emitted"], "precision": a["precision"], "precision_lower": a["precision_lower"],
            "ap_gain_lower": a["ap_gain_over_descriptor_lower"], "gate_pass": a["gate_pass"],
            "gate_pass_without_graph": a["gate_pass_without_graph"], "graph_dependent": a["graph_dependent"],
            "failed_conditions": a["failed_conditions"], "threshold": a["threshold"],
            "depth3_validation_auprc": g[3]["validation_auprc"], "depth5_validation_auprc": g[5]["validation_auprc"],
            "chembl_only_n": a["chembl_only_test"].get("n"), "chembl_only_emitted": a["chembl_only_test"].get("emitted"),
            "chembl_only_precision": a["chembl_only_test"].get("accepted_precision"),
            "screen_only_n": a["screen_only_test"].get("n"), "screen_only_emitted": a["screen_only_test"].get("emitted"),
            "screen_only_precision": a["screen_only_test"].get("accepted_precision"),
            "test_share_screen_rows": a["test_share_screen_rows"],
            "max_tanimoto_test_to_train": a["max_tanimoto_test_to_train"], "fit_seconds": a["fit_seconds"]})
    RESULTS.mkdir(exist_ok=True)
    A._write(RESULTS / f"p1_expansion_e1_{key}_runs.csv", rows)
    base = next((r for r in runs if r["variant"] == "both" and r["rep"] == 0), None)
    co = base["audit"]["chembl_only_test"] if base else {}
    summary = {"enzyme": key, "verdicts": {f"{k[0]}:{k[1]}": x for k, x in sorted(v.items())},
               "admission": admission(v, co.get("accepted_precision"), co.get("emitted"))}
    (RESULTS / f"p1_expansion_e1_{key}_summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def run_exploratory_drop(key: str) -> dict:
    """EXPLORATORY (not part of the pre-registered admission rule): does the committed-split
    gate verdict change if the structures on which ChEMBL and the screen disagree are
    dropped from the pooled table? Committed split (seed 20261123), three repeats if
    graph-dependent. The partition is rebuilt on the smaller table."""
    enz = ENZYMES[key]
    P = pool(enz)
    drop = set(P["overlap_disagree"]["chembl1_veith0"]) | set(P["overlap_disagree"]["chembl0_veith1"])
    P2 = without_structures(P, drop)
    runs = []
    for rep in range(REPEATS + 1):
        res = fit_cell(enz, "S0", P2, f"explore_drop_r{rep}")
        a = res["audit"]
        runs.append({"rep": rep, "selected_family": a["selected_family"], "emitted": a["emitted"],
                     "precision": a["precision"], "precision_lower": a["precision_lower"],
                     "ap_gain_lower": a["ap_gain_over_descriptor_lower"], "gate_pass": a["gate_pass"],
                     "graph_dependent": a["graph_dependent"], "n_test": a["n_test"]})
        progress(f"{key}:explore-drop:r{rep}", f"gate={a['gate_pass']} emitted={a['emitted']} dep={a['graph_dependent']}")
        if not a["graph_dependent"]:
            break
    out = {"label": "EXPLORATORY", "enzyme": key, "dropped_structures": len(drop),
           "dropped_chembl_active_screen_inactive": len(P["overlap_disagree"]["chembl1_veith0"]),
           "dropped_chembl_inactive_screen_active": len(P["overlap_disagree"]["chembl0_veith1"]),
           "table_structures_after": len(P2["molecules"]), "runs": runs,
           "verdict": ("pass" if all(r["gate_pass"] for r in runs) else "fail" if not any(r["gate_pass"] for r in runs)
                       else "graph-unstable")}
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"p1_expansion_e1_{key}_exploratory_drop_conflicts.json").write_text(json.dumps(out, indent=2, default=float))
    return out


def regress_cyp2d6() -> dict:
    """Regression check before any new enzyme: the committed CYP2D6 curation and stage-1
    gate must reproduce through the new endpoint module. Raises if either differs."""
    from ddi.property_ml import train as T
    from ddi.property_ml.endpoints_expansion import ENDPOINTS
    enz = ENZYMES["cyp2d6"]
    molecules, _, curation, _ = T.dataset(enz.chembl_csv, None, ENDPOINTS["cyp2d6"])
    got = {"labelled": len(molecules), "positives": sum(m["label"] for m in molecules)}
    if got != {"labelled": 4233, "positives": 1093}:
        raise SystemExit(f"CYP2D6 curation differs from the committed 4233/1093: {got}")
    s1 = stage1(enz)
    row = s1["models"][s1["selection"]]
    summary = {**got, "selection": s1["selection"], "emitted": row["test"]["emitted"],
               "precision": row["test"]["accepted_precision"],
               "precision_lower": row["test"]["in_domain"]["ci95"]["precision"][0],
               "gate_pass": s1["gate_pass"], "input_sha256": s1["input_sha256"]}
    committed = json.loads((enz.committed_dir / "evaluation.json").read_text(encoding="utf-8"))["scaffold"]
    diffs, worst = diff_close(s1["models"], committed["models"])
    summary["differences_vs_committed_evaluation"] = diffs
    summary["largest_float_difference_tolerated"] = worst
    summary["exactly_equal"] = not diff_exact(s1["models"], committed["models"])
    ok = (summary["selection"] == "xgboost" and summary["emitted"] == 71 and not summary["gate_pass"]
          and round(summary["precision"], 4) == 0.7606 and round(summary["precision_lower"], 4) == 0.5820
          and not summary["differences_vs_committed_evaluation"])
    (OUT / "regress_cyp2d6.json").write_text(json.dumps(summary, indent=2))
    if not ok:
        raise SystemExit(f"CYP2D6 stage-1 gate does not reproduce: {summary}")
    return summary


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["regress"]:
        OUT.mkdir(parents=True, exist_ok=True)
        print(json.dumps(regress_cyp2d6(), indent=2), flush=True)
        progress("regress:cyp2d6", "reproduced")
    elif len(args) == 2 and args[0] == "data" and args[1] in ENZYMES:
        OUT.mkdir(parents=True, exist_ok=True)
        r = data_card(args[1])
        progress(f"data:{args[1]}", f"decision={r['pool_decision']} table={r['table_structures']}")
    elif len(args) == 2 and args[0] == "explore" and args[1] in ENZYMES:
        run_exploratory_drop(args[1])
    elif len(args) == 2 and args[0] == "e1" and args[1] in ENZYMES:
        run_e1(args[1])
    elif len(args) == 5 and args[0] == "worker":
        worker(args[1], args[2], int(args[3]), int(args[4]))
    elif args == ["e6"]:
        run_e6()
    else:
        raise SystemExit("usage: python -m ddi.evalh.p1_expansion {regress|e6|data <enzyme>|e1 <enzyme>}")


if __name__ == "__main__":
    main()
