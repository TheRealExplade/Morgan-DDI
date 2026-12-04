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


ENZYMES = {
    "cyp3a4": Enzyme("cyp3a4", P1.CSV_PATH, P1.COMMITTED, V.VEITH_CSV,
                     V.VEITH_SHA256, V.VEITH_ROWS, V.VEITH_ACTIVE),
}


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
    from ddi.property_ml.curate import ENDPOINTS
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


# --------------------------------------------------------------- pooled fitting

def pool(enz: Enzyme) -> dict:
    """Stage-4 pooling, parametrised. The stage-4 builder is called with this enzyme's
    paths; for CYP3A4 the result must equal the committed pooling report."""
    cache = OUT / enz.key / "pooled.joblib"
    key = (enz.veith_sha256, sha256_file(enz.chembl_csv))
    if cache.exists():
        got = joblib.load(cache)
        if got["key"] == key:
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


def fit_cell(enz: Enzyme, cell: str, P: dict, run: str) -> dict:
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
    E.SEED = P1.P1_SEED
    parts = E.partition(y, scaffold, None)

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
    report, fit, winner, scored, sim_test = V.fit_setting_v2(kept, kept_smiles, y, scaffold, parts)
    row = report[winner]
    passed, cond = P1.gate(row, row["test"])
    non_graph = max((k for k in fit if k not in ("descriptor", "graph")), key=lambda k: (
        report[k]["threshold"] is not None,
        report[k]["validation"]["in_domain"]["auprc"] or 0,
        -(report[k]["validation"]["in_domain"]["brier"] or 1)))
    # The winner rule over the same families without the graph model.
    passed_ng, _ = P1.gate(report[non_graph], report[non_graph]["test"])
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
        "threshold": row["threshold"], "seed": P1.P1_SEED, "fit_seconds": round(time.time() - t0),
        "chembl_only_test": chembl, "screen_only_test": screen,
        "pooled_input_sha256": {"chembl": sha256_file(enz.chembl_csv), "veith": enz.veith_sha256}}
    (d_out / "audit.json").write_text(json.dumps(audit, indent=2, default=float))
    (d_out / "evaluation.json").write_text(json.dumps(
        {"scaffold": {"selection": winner, "models": report}}, indent=2, default=float))
    return {"audit": audit, "report": json.loads(json.dumps(report, default=float)), "winner": winner}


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
    P = pool(enz)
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


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if args != ["e6"]:
        raise SystemExit("usage: python -m ddi.evalh.p1_expansion e6")
    run_e6()


if __name__ == "__main__":
    main()
