"""E2: does training-set volume explain the CYP2D6 ChEMBL-only failure?

Design: docs/protocols/P1_expansion_E2.md (frozen before any E2 fit).

    python -m ddi.evalh.p1_expansion_e2 counts      # universe counts only (no model is fit)
    python -m ddi.evalh.p1_expansion_e2 run         # every fit, repeats, results, figure data
    python -m ddi.evalh.p1_expansion_e2 worker <arm> <label> <seed> <rep>

New code only. The committed gate, thresholds, seeds and the stage-4 fitting routine
(``ablation_v2.fit_setting_v2``) are called unchanged.
"""

from __future__ import annotations

import csv
import json
import subprocess
import sys
import time
from functools import cache
from pathlib import Path

import numpy as np

from ddi.evalh import ablation as A
from ddi.evalh import ablation_p1 as P1
from ddi.evalh import ablation_v2 as V
from ddi.evalh import p1_expansion as X
from ddi.models.domain import MIN_TANIMOTO

KEY = "cyp2d6"
OUT = X.OUT / "cyp2d6_e2"
RESULTS = X.RESULTS
FRACTIONS = (0.0625, 0.125, 0.1875, 0.25, 0.5, 1.0)      # of the pooled training fold
SUB_SEEDS = (20261123, 20261124, 20261125)
ARMS = ("pooled", "chembl", "screen")
FOLDS = ("pooled_test", "chembl_test")                    # T_P (E1 committed split), T_C (committed ChEMBL-only)
SD_FRACTIONS = (0.25, 0.5)
SD_SUB_SEED = 20261123
COMMITTED_CHEMBL_ONLY_LB = 0.5819541375872384            # models/p1-chembl-v37-api-r2-cyp2d6, for reference only

# Pre-stated label thresholds (docs/protocols/P1_expansion_E2.md section 6)
RISE = 0.05          # minimum rise of the ChEMBL-only arm's seed-mean lower bound, smallest to largest size
DROP_TOL = 0.02      # largest tolerated decrease between successive sizes
NEAR_TARGET = 0.60   # "toward 0.65": the ChEMBL-only arm must end at or above this
SOURCE_MARGIN = 0.05  # the matched screen-only arm may exceed the ChEMBL-only arm by less than this
SD_SHRINK = 2        # split-only passes at 100% must exceed those at 25% by at least this many


# ---------------------------------------------------------------- sampling

def sample_by_group(pool: np.ndarray, groups: np.ndarray, target: int, seed: int) -> np.ndarray:
    """A nested, group-respecting subsample of ``pool`` (row indices): the groups are put in
    a seeded random order and the prefix whose cumulative size is closest to ``target`` is
    taken, so no group is split and a smaller sample is a prefix of a larger one."""
    g = groups[pool]
    uniq, counts = np.unique(g, return_counts=True)
    order = np.random.default_rng(seed).permutation(len(uniq))
    cum = np.cumsum(counts[order])
    k = int(np.argmin(np.abs(cum - target)))
    chosen = set(uniq[order[:k + 1]].tolist())
    return pool[np.isin(g, list(chosen))]


# ---------------------------------------------------------------- universe

@cache
def universe() -> dict:
    """The fixed folds. T_P is the E1 committed-split test fold. T_C is the committed
    ChEMBL-only scaffold test fold. Training, calibration and validation rows are the E1
    committed split's, minus every row that is in T_C or shares an InChIKey skeleton with,
    or is at Tanimoto 0.85 or above to, a T_C structure (the leakage rule, asserted)."""
    from ddi.property_ml import evaluate as E
    from ddi.property_ml import train as T
    from ddi.property_ml.endpoints_expansion import ENDPOINTS
    from ddi.models.domain import tanimoto_matrix

    enz = X.ENZYMES[KEY]
    P = X.pool(enz)
    arr, smiles = P["arrays"], P["smiles"]
    keys, fps = arr["keys"].tolist(), arr["fps"]
    origin = np.array([m["origin"] for m in P["molecules"]])
    y = np.array([m["label"] for m in P["molecules"]])
    _, scaffold = E.groups_for(fps, keys, arr["scaffolds"].tolist())
    E.SEED = P1.P1_SEED
    parts = E.partition(y, scaffold, None)

    mols, _, cur, arr_c = T.dataset(enz.chembl_csv, None, ENDPOINTS[KEY])
    y_c = np.array([m["label"] for m in mols])
    _, sc_c = E.groups_for(arr_c["fps"], arr_c["keys"].tolist(), arr_c["scaffolds"].tolist())
    parts_c = E.partition(y_c, sc_c, None)
    row_of = {k: i for i, k in enumerate(keys)}
    t_c = np.array(sorted(row_of[k] for k in arr_c["keys"][parts_c["test"]].tolist()))
    assert len(t_c) == len(parts_c["test"]) == 790, "the committed ChEMBL-only test fold is not 790 structures"

    held_skel = {keys[i].split("-", 1)[0] for i in t_c}
    drop, by_skel, by_sim = P1.exclusion_mask(keys, fps, held_skel, fps[t_c])
    keep = lambda idx: np.array([i for i in idx if not drop[i]], dtype=int)
    train, cal, val = keep(parts["train"]), keep(parts["calibration"]), keep(parts["validation"])
    t_p = np.array(parts["test"], dtype=int)

    kept_skel = {keys[i].split("-", 1)[0] for i in np.concatenate([train, cal, val])}
    assert not (kept_skel & held_skel), "a T_C skeleton remains in training, calibration or validation"
    assert not set(t_c.tolist()) & set(np.concatenate([train, cal, val]).tolist())
    max_c = float(tanimoto_matrix(fps[t_c], fps[train]).max())
    max_p = float(tanimoto_matrix(fps[t_p], fps[train]).max())
    assert max_c < P1.NEAR and max_p < P1.NEAR, "a test structure has a near-duplicate in training"
    return {"P": P, "arrays": arr, "smiles": smiles, "keys": keys, "fps": fps, "origin": origin, "y": y,
            "groups": scaffold, "train": train, "cal": cal, "val": val, "tp": t_p, "tc": t_c,
            "counts": {
                "table_structures": len(keys), "e1_train": len(parts["train"]), "e1_cal": len(parts["calibration"]),
                "e1_val": len(parts["validation"]), "pooled_test_fold_T_P": len(t_p),
                "chembl_test_fold_T_C": len(t_c), "T_C_inside_T_P": int(len(set(t_c) & set(t_p))),
                "dropped_from_train_cal_val": int(sum(len(p) for p in (parts["train"], parts["calibration"], parts["validation"]))
                                                  - len(train) - len(cal) - len(val)),
                "dropped_by_skeleton_or_membership": int(by_skel.sum()), "dropped_by_similarity_only": int((by_sim & ~by_skel).sum()),
                "train": len(train), "train_chembl": int((origin[train] == "chembl").sum()),
                "train_screen": int((origin[train] == "veith").sum()),
                "cal": len(cal), "val": len(val),
                "max_tanimoto_T_C_to_train": round(max_c, 4), "max_tanimoto_T_P_to_train": round(max_p, 4),
                "T_P_screen_share": round(float((origin[t_p] == "veith").mean()), 4),
                "T_P_positives": int(y[t_p].sum()), "T_C_positives": int(y[t_c].sum())}}


def arm_pool(U: dict, arm: str) -> np.ndarray:
    o = U["origin"][U["train"]]
    return U["train"] if arm == "pooled" else U["train"][o == ("chembl" if arm == "chembl" else "veith")]


def arm_folds(U: dict, arm: str) -> tuple[np.ndarray, np.ndarray]:
    """Calibration and validation rows follow the arm's source, fixed across sizes."""
    if arm == "pooled":
        return U["cal"], U["val"]
    want = "chembl" if arm == "chembl" else "veith"
    return (U["cal"][U["origin"][U["cal"]] == want], U["val"][U["origin"][U["val"]] == want])


def jobs() -> list[tuple[str, str, int]]:
    """(arm, size label, subsample seed). A size at or above the arm's pool is the full pool,
    run once. The 100% fraction is the pooled arm's full pool."""
    U = universe()
    n_p = len(U["train"])
    out = []
    for arm in ARMS:
        avail = len(arm_pool(U, arm))
        full_done = False
        for f in FRACTIONS:
            target = round(f * n_p)
            if target < 0.97 * avail:
                out += [(arm, f"f{f}", s) for s in SUB_SEEDS]
            elif not full_done:
                out.append((arm, "full", SUB_SEEDS[0]))
                full_done = True
    return out


def train_rows(U: dict, arm: str, label: str, seed: int) -> np.ndarray:
    pool = arm_pool(U, arm)
    if label == "full":
        return pool
    return np.sort(sample_by_group(pool, U["groups"], round(float(label[1:]) * len(U["train"])), seed))


# ------------------------------------------------------------------- one fit

def _score_fold(report, fit, arrays, smiles, y, groups, train, idx) -> dict:
    """The test block of ``fit_setting_v2``, applied to a second fixed fold with the frozen
    families, calibrators and thresholds."""
    from ddi.property_ml import evaluate as E
    from ddi.property_ml.runtime import logit
    feats = {"descriptor": arrays["desc"], "fps": arrays["fps"]}

    def raw(model, kind, ix):
        if kind == "smiles":
            return model.predict_proba([smiles[i] for i in ix])[:, 1]
        return model.predict_proba(feats[kind][ix])[:, 1]

    sims = E.nearest(arrays["fps"], idx, train)
    mask = sims >= MIN_TANIMOTO
    scored = {k: c.predict_proba(logit(raw(m, kind, idx)))[:, 1] for k, (m, c, kind) in fit.items()}
    out = {}
    for k, pp in scored.items():
        cutoff, diag = report[k]["threshold"], report[k]["classification_threshold"]
        met = E.operating_metrics(y[idx], pp, sims, cutoff)
        if cutoff is None:
            met["all"] = E.measurements(y[idx], pp, diag)
            met["in_domain"] = E.measurements(y[idx][mask], pp[mask], diag)
        met["all"]["ci95"] = E.intervals(y[idx], pp, groups[idx], diag,
                                         scored["descriptor"] if k != "descriptor" else None)
        met["in_domain"]["ci95"] = E.intervals(y[idx][mask], pp[mask], groups[idx][mask], diag,
                                               scored["descriptor"][mask] if k != "descriptor" else None)
        out[k] = met
    return out


def _fold_result(report, test_by_family, winner) -> dict:
    row = {**report[winner], "test": test_by_family[winner]}
    passed, cond = P1.gate(row, row["test"])
    non_graph = max((k for k in test_by_family if k not in ("descriptor", "graph")), key=lambda k: (
        report[k]["threshold"] is not None, report[k]["validation"]["in_domain"]["auprc"] or 0,
        -(report[k]["validation"]["in_domain"]["brier"] or 1)))
    passed_ng, _ = P1.gate({**report[non_graph], "test": test_by_family[non_graph]}, test_by_family[non_graph])
    t = test_by_family[winner]
    return {"n_test_in_domain": t["in_domain"]["n"], "emitted": t["emitted"], "precision": t["accepted_precision"],
            "precision_lower": cond["_prec_low"], "ap_gain_lower": cond["_ap_low"], "gate_pass": bool(passed),
            "gate_pass_without_graph": bool(passed_ng), "graph_dependent": winner == "graph" or bool(passed) != bool(passed_ng),
            "failed_conditions": ";".join(k for k, v in cond.items() if not k.startswith("_") and not v)}


def fit_point(U: dict, arm: str, label: str, seed: int) -> dict:
    from ddi.property_ml import evaluate as E
    t0 = time.time()
    train = train_rows(U, arm, label, seed)
    cal, val = arm_folds(U, arm)
    arrays, smiles, y, groups = U["arrays"], U["smiles"], U["y"], U["groups"]
    E.SEED = P1.P1_SEED
    parts = {"train": train, "calibration": cal, "validation": val, "test": U["tp"]}
    report, fit, winner, _, _ = V.fit_setting_v2(arrays, smiles, y, groups, parts)
    folds = {"pooled_test": _fold_result(report, {k: v["test"] for k, v in report.items()}, winner)}
    tc = _score_fold(report, fit, arrays, smiles, y, groups, train, U["tc"])
    folds["chembl_test"] = _fold_result(report, tc, winner)
    trials = report["graph"]["tuning"]
    depth = trials[int(np.argmax([t["validation_auprc"] for t in trials]))]["parameters"]["depth"]
    return {"arm": arm, "label": label, "subsample_seed": seed, "n_train": int(len(train)),
            "n_train_positive": int(y[train].sum()), "n_cal": int(len(cal)), "n_val": int(len(val)),
            "selected_family": winner, "selected_graph_depth": depth, "folds": folds,
            "fit_seconds": round(time.time() - t0)}


# --------------------------------------------------------------- orchestration

def result_path(arm: str, label: str, seed: int, rep: int) -> Path:
    return OUT / "runs" / f"{arm}_{label}_{seed}_r{rep}.json"


HARD_STOP_S = 6 * 3600          # wall clock from the start of ``run``; unfinished fits are reported pending
NO_NEW_FITS_S = HARD_STOP_S - 25 * 60
_T0: list[float] = []


def _elapsed() -> float:
    return time.time() - _T0[0]


def _batch(todo: list[tuple[str, str, int, int]], workers: int = 3) -> bool:
    """Run fits, at most three at a time. Returns False if the hard stop cut the batch short."""
    todo = [j for j in todo if not result_path(*j).exists()]
    live: list = []
    skipped = False
    OUT.mkdir(parents=True, exist_ok=True)
    while todo or live:
        if _elapsed() > HARD_STOP_S:
            for p in live:
                p.kill()
            return False
        if todo and _elapsed() > NO_NEW_FITS_S:
            skipped, todo = True, []
        while todo and len(live) < workers:
            arm, label, seed, rep = todo.pop(0)
            live.append(subprocess.Popen(
                [sys.executable, "-m", "ddi.evalh.p1_expansion_e2", "worker", arm, label, str(seed), str(rep)],
                cwd=X.ROOT, stdout=open(OUT / "worker.log", "a"), stderr=subprocess.STDOUT))
        time.sleep(15)
        for p in list(live):
            if p.poll() is not None:
                if p.returncode:
                    raise SystemExit(f"a worker failed (exit {p.returncode}); see {OUT / 'worker.log'}")
                live.remove(p)
    return not skipped


def load_runs() -> list[dict]:
    return [json.loads(f.read_text()) for f in sorted((OUT / "runs").glob("*.json"))]


def verdict(rs: list[dict], fold: str) -> dict:
    """Four fits (r0 and three repeats) for a graph-dependent verdict; all must agree."""
    rs = sorted(rs, key=lambda r: r["rep"])
    dep = rs[0]["folds"][fold]["graph_dependent"]
    need = X.REPEATS + 1 if dep else 1
    gates = [r["folds"][fold]["gate_pass"] for r in rs]
    complete = len(rs) >= need
    stable = complete and len(set(gates)) == 1
    return {"graph_dependent": dep, "complete": complete, "stable": stable, "passes": bool(stable and gates[0]),
            "status": "pending" if not complete else "pass" if stable and gates[0] else "fail" if stable else "graph-unstable"}


def _pending_repeats(arm_prefix_sd: bool) -> list[tuple[str, str, int, int]]:
    by: dict[tuple, list[dict]] = {}
    for r in load_runs():
        if r["arm"].startswith("sd") == arm_prefix_sd:
            by.setdefault((r["arm"], r["label"], r["subsample_seed"]), []).append(r)
    todo = []
    for k, rs in by.items():
        r0 = next((r for r in rs if r["rep"] == 0), None)
        if r0 and any(r0["folds"][f]["graph_dependent"] for f in FOLDS if f in r0["folds"]):
            todo += [(*k, rep) for rep in range(1, X.REPEATS + 1)]
    return [j for j in todo if not result_path(*j).exists()]


def run() -> None:
    """Order (fixed in the design): main grid r0, main-grid repeats, split-dependence r0,
    split-dependence repeats. A hard stop at six hours reports whatever is unfinished as pending."""
    _T0[:] = [time.time()]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "environment.json").write_text(json.dumps(X.environment(), indent=2))
    U = universe()
    (OUT / "universe_counts.json").write_text(json.dumps(U["counts"], indent=2))
    X.progress("e2:start", f"train={U['counts']['train']}")
    ok = _batch([(a, l, s, 0) for a, l, s in jobs()])
    X.progress("e2:main-first-fits-done")
    while ok and (todo := _pending_repeats(False)):
        ok = _batch(todo)
    X.progress("e2:main-repeats-done")
    ok = ok and _batch([(a, l, s, 0) for a, l, s in sd_jobs()])
    X.progress("e2:sd-first-fits-done")
    while ok and (todo := _pending_repeats(True)):
        ok = _batch(todo)
    X.progress("e2:all-fits-done" if ok else f"e2:HARD-STOP after {_elapsed() / 3600:.2f} h; unfinished fits are pending")
    summarise()
    X.progress("e2:done")


def run_late() -> None:
    """Amendment 1: only the split-dependence fits that did not finish (first fits, then the
    repeats of graph-dependent verdicts); nothing already on disk is recomputed or overwritten.
    Writes ``*_late`` result files."""
    _T0[:] = [time.time()]
    X.progress("e2late:start")
    ok = _batch([(a, l, s, 0) for a, l, s in sd_jobs()])
    while ok and (todo := _pending_repeats(True)):
        ok = _batch(todo)
    X.progress("e2late:all-fits-done" if ok else "e2late:HARD-STOP")
    summarise("_late")
    X.progress("e2late:done")


# --------------------------------------------------------- split-dependence sub-study

def sd_jobs() -> list[tuple[str, str, int]]:
    """Pooled arm at 25% and 50% of the training fold on each of the five split-only splits
    (subsample seed 20261123). Arm name ``sd:<split seed>``."""
    return [(f"sd{sd}", f"f{f}", SD_SUB_SEED) for f in SD_FRACTIONS for sd in X.SEEDS5]


def fit_sd(arm: str, label: str, seed: int) -> dict:
    """One split of the split-only variant (partition with the split seed, everything else
    fixed), the pooled training fold subsampled by group, scored on that split's test fold."""
    from ddi.property_ml import evaluate as E
    t0 = time.time()
    split_seed = int(arm[2:])
    enz = X.ENZYMES[KEY]
    P = X.pool(enz)
    arr, smiles = P["arrays"], P["smiles"]
    keys, y = arr["keys"].tolist(), np.array([m["label"] for m in P["molecules"]])
    origin = np.array([m["origin"] for m in P["molecules"]])
    _, groups = E.groups_for(arr["fps"], keys, arr["scaffolds"].tolist())
    E.SEED = split_seed
    parts = E.partition(y, groups, None)
    E.SEED = P1.P1_SEED
    train = np.sort(sample_by_group(np.array(parts["train"]), groups, round(float(label[1:]) * len(parts["train"])), seed))
    p = {**parts, "train": train}
    report, fit, winner, _, sim = V.fit_setting_v2(arr, smiles, y, groups, p)
    fold = _fold_result(report, {k: v["test"] for k, v in report.items()}, winner)
    trials = report["graph"]["tuning"]
    depth = trials[int(np.argmax([t["validation_auprc"] for t in trials]))]["parameters"]["depth"]
    t = report[winner]["test"]
    screen = (origin[parts["test"]] == "veith")
    return {"arm": arm, "label": label, "subsample_seed": seed, "n_train": int(len(train)),
            "n_train_positive": int(y[train].sum()), "selected_family": winner, "selected_graph_depth": depth,
            "folds": {"pooled_test": fold}, "max_tanimoto_test_to_train": round(float(sim.max()), 4),
            "test_share_screen_rows": round(float(screen.mean()), 4), "fit_seconds": round(time.time() - t0)}


# ----------------------------------------------------------------------- summary

def label_q1(curves: dict, fold: str) -> dict:
    """Pre-stated label for 'does volume explain the ChEMBL-only failure'. ``curves[arm]`` is a
    list of (size, seed-mean lower bound) in increasing size, for ``fold``."""
    c = curves.get("chembl", [])
    s = {n: lb for n, lb in curves.get("screen", [])}
    if len(c) < 2:
        return {"label": "pending", "reason": "fewer than two ChEMBL-only sizes"}
    lbs = [lb for _, lb in c]
    rise = lbs[-1] - lbs[0]
    steps_ok = all(b - a >= -DROP_TOL for a, b in zip(lbs, lbs[1:]))
    # the matched screen-only size nearest the ChEMBL-only arm's largest size
    n_big = c[-1][0]
    near = min(s, key=lambda n: abs(n - n_big)) if s else None
    screen_margin = (s[near] - lbs[-1]) if near is not None else None
    conds = {"rise_at_least_0.05": rise >= RISE, "no_step_drop_over_0.02": steps_ok,
             "largest_size_lb_at_least_0.60": lbs[-1] >= NEAR_TARGET,
             "matched_screen_only_margin_below_0.05": screen_margin is not None and screen_margin < SOURCE_MARGIN}
    return {"label": "volume explains it" if all(conds.values()) else "not explained by volume",
            "conditions": conds, "chembl_rise": rise, "chembl_largest_lb": lbs[-1],
            "screen_minus_chembl_at_matched_size": screen_margin, "matched_screen_size": near}


def label_q2(p25: int, p50: int, p100: int) -> str:
    return ("split-dependence shrinks with volume" if p100 >= p50 >= p25 and p100 - p25 >= SD_SHRINK
            else "not shown to shrink with volume")


def summarise(suffix: str = "") -> dict:
    runs = load_runs()
    by: dict[tuple, list[dict]] = {}
    for r in runs:
        by.setdefault((r["arm"], r["label"], r["subsample_seed"]), []).append(r)
    rows, point = [], {}
    for (arm, label, seed), rs in sorted(by.items()):
        for fold in FOLDS:
            if fold not in rs[0]["folds"]:
                continue
            v = verdict(rs, fold)
            for r in sorted(rs, key=lambda r: r["rep"]):
                f = r["folds"][fold]
                rows.append({"arm": arm, "size_label": label, "subsample_seed": seed, "rep": r["rep"], "fold": fold,
                             "n_train": r["n_train"], "n_train_positive": r["n_train_positive"],
                             "selected_family": r["selected_family"], "selected_graph_depth": r["selected_graph_depth"],
                             "emitted": f["emitted"], "precision": f["precision"], "precision_lower": f["precision_lower"],
                             "ap_gain_lower": f["ap_gain_lower"], "gate_pass": f["gate_pass"],
                             "gate_pass_without_graph": f["gate_pass_without_graph"], "graph_dependent": f["graph_dependent"],
                             "failed_conditions": f["failed_conditions"], "verdict_status": v["status"],
                             "fit_seconds": r["fit_seconds"]})
            r0 = next(r for r in rs if r["rep"] == 0)
            point.setdefault((arm, label, fold), []).append((r0["n_train"], r0["folds"][fold]["precision_lower"], v))
    RESULTS.mkdir(exist_ok=True)
    A._write(RESULTS / f"p1_expansion_e2_cyp2d6_runs{suffix}.csv", rows)
    fig, curves = [], {f: {} for f in FOLDS}
    for (arm, label, fold), pts in sorted(point.items()):
        if arm.startswith("sd"):
            continue
        ns, lbs = [p[0] for p in pts], [p[1] for p in pts]
        passes = sum(p[2]["passes"] for p in pts)
        fig.append({"arm": arm, "fold": fold, "size_label": label, "train_size_mean": round(float(np.mean(ns)), 1),
                    "lower_bound_mean": float(np.mean(lbs)), "lower_bound_min": float(min(lbs)),
                    "lower_bound_max": float(max(lbs)), "n_subsamples": len(pts), "subsamples_passing_gate": passes})
        curves[fold].setdefault(arm, []).append((float(np.mean(ns)), float(np.mean(lbs))))
    for f in FOLDS:
        for a in curves[f]:
            curves[f][a].sort()
    fig.sort(key=lambda r: (r["fold"], r["arm"], r["train_size_mean"]))
    A._write(RESULTS / f"p1_expansion_e2_cyp2d6_figure_data{suffix}.csv", fig)

    sd_pass, sd_pending = {}, 0
    for (arm, label, fold), pts in point.items():
        if arm.startswith("sd") and fold == "pooled_test":
            sd_pass.setdefault(label, 0)
            sd_pass[label] += int(pts[0][2]["passes"])
            sd_pending += int(pts[0][2]["status"] == "pending")
    sd_pending += max(0, len(SD_FRACTIONS) * len(X.SEEDS5) - sum(
        1 for k in point if k[0].startswith("sd") and k[2] == "pooled_test"))
    e1 = json.loads((RESULTS / "p1_expansion_e1_cyp2d6_summary.json").read_text())
    p100 = sum(1 for k, v in e1["verdicts"].items() if k.split(":")[0] in ("both", "split") and v["passes"])
    p25, p50 = sd_pass.get("f0.25", 0), sd_pass.get("f0.5", 0)
    summary = {"universe": universe()["counts"],
               "q1_primary_fold_chembl_test": label_q1(curves["chembl_test"], "chembl_test"),
               "q1_secondary_fold_pooled_test": label_q1(curves["pooled_test"], "pooled_test"),
               "q2_split_only_passes": {"25pct": p25, "50pct": p50, "100pct_from_E1": p100},
               "q2_label": "pending" if sd_pending else label_q2(p25, p50, p100),
               "q2_pending_fits": sd_pending,
               "committed_chembl_only_lower_bound": COMMITTED_CHEMBL_ONLY_LB}
    (RESULTS / f"p1_expansion_e2_cyp2d6_summary{suffix}.json").write_text(json.dumps(summary, indent=2, default=float))
    return summary


def main(argv: list[str] | None = None) -> None:
    a = list(sys.argv[1:] if argv is None else argv)
    if a == ["counts"]:
        print(json.dumps(universe()["counts"], indent=2))
        print("jobs:", len(jobs()), "main fits;", len(sd_jobs()), "split-dependence fits")
        from collections import Counter
        print(Counter((x[0], x[1]) for x in jobs()))
    elif a == ["run"]:
        run()
    elif a == ["late"]:
        run_late()
    elif len(a) == 5 and a[0] == "worker":
        arm, label, seed, rep = a[1], a[2], int(a[3]), int(a[4])
        path = result_path(arm, label, seed, rep)
        if path.exists():
            return
        res = fit_sd(arm, label, seed) if arm.startswith("sd") else fit_point(universe(), arm, label, seed)
        res["rep"] = rep
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(res, default=float))
        f = res["folds"]["pooled_test"]
        X.progress(f"e2:{arm}:{label}:{seed}:r{rep}", f"n={res['n_train']} fam={res['selected_family']} "
                   f"T_P gate={f['gate_pass']} {res['fit_seconds']}s")
    else:
        raise SystemExit("usage: python -m ddi.evalh.p1_expansion_e2 {counts|run|worker ...}")


if __name__ == "__main__":
    main()
