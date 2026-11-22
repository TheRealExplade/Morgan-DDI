"""Part 6 final evaluation: P2 against B1 and B2, on test.

Run only after ``runner sweep`` has chosen a config on validation.

    python -m ddi.evalh.runner final

Outputs
    results/p2_results_v1.csv        every row: P2, B0, B1, B2 x setting x
                                     grouping x stratum x seed, marginal
                                     clustered CIs, B1/B2 on the same row
    results/p2_paired_v1.csv         the paired-difference intervals the
                                     decision rule uses
    results/p2_calibration_v1.json   ECE and reliability curve, on TEST
    results/p2_abstention_v1.json    abstention rate per split
    reports/p2_table.txt             format_table output

S1 and S2 share their training pairs (both are "every pair between two
training drugs"), so ONE model serves both settings -- it is only the test set
that differs. S0 needs its own model, because its training pairs exclude the
held-out group pairs.
"""

from __future__ import annotations

import csv
import json
import time
from pathlib import Path

import numpy as np

from ddi.data.labels import PRIMARY
from ddi.evalh import baselines as B
from ddi.evalh import metrics as M
from ddi.evalh import negatives as N
from ddi.evalh.runner import PRIMARY_SETTING, PRIMARY_STRATUM, RESULTS, SEEDS, Data
from ddi.evalh.splits import GROUPINGS
from ddi.models import domain as DOM
from ddi.models import pairwise as P

REPORTS = Path("reports")
STRATA = ("full", "controlled", "controlled_p70")
N_BOOT = 1000      # paired deltas: the decision rule
M_BOOT = 1000      # marginal CIs, seed 0 only

# Emitted with every S0 abstention figure -- log line, JSON and CSV -- so the
# number cannot travel without it. See DECISIONS.md 2026-11-22 ("the domain
# check being inert on S0") and README's limitations.
S0_ABSTENTION_NOTE = (
    "S0's abstention rate is 0.0000 by construction, not by measurement: S0 holds "
    "out pairs, so every endpoint is a training drug and min/median pair Tanimoto "
    "are both exactly 1.0. The domain check provides no filtering in this setting.")


def abstention_note(setting: str, rep: dict) -> str:
    """The annotation an abstention figure must carry; "" when it is measured.

    On S0 the note is a claim about the numbers, so it is checked against them:
    if an S0 split ever abstains, or its pair Tanimoto is not exactly 1.0, the
    construction has changed and the note would be false, so this raises
    rather than print it."""
    if setting != "S0":
        return ""
    if not (rep["n_abstained"] == 0 and rep["min_pair_tanimoto"] == 1.0
            and rep["median_pair_tanimoto"] == 1.0):
        raise RuntimeError(
            "S0 abstention is no longer degenerate (n_abstained "
            f"{rep['n_abstained']}, min {rep['min_pair_tanimoto']}, median "
            f"{rep['median_pair_tanimoto']}): S0_ABSTENTION_NOTE would be false")
    return S0_ABSTENTION_NOTE


def _baseline_scores(d: Data, setting: str) -> tuple[dict, np.ndarray, np.ndarray, dict]:
    """B0/B1/B2 on the same test pairs P2 will see, in the same order."""
    inp = d.baseline_inputs(setting)
    an, asim, sec, secs = B.nearest_two_train_analogues(inp)
    scores = {"B0": B.b0_prevalence(inp), "B1": B.b1_degree(inp),
              "B2": B.b2_similarity_transfer(inp, an, asim, sec, secs)}
    return scores, inp.pairs, inp.y, {"inp": inp}


def run(label: str = PRIMARY) -> dict:
    cfg = json.loads((RESULTS / "p2_chosen_config.json").read_text(encoding="utf-8"))
    radius = int(cfg["radius"])
    params = {"max_depth": int(cfg["max_depth"]),
              "learning_rate": float(cfg["learning_rate"])}
    use_gpu = P.gpu_available()
    rows, paired, calib, abst = [], [], [], []
    peak_mb = 0.0

    for grouping in GROUPINGS:
        d = Data(grouping, radius, label)
        sk = d.man["groupings"][grouping]["degree_skew"]["test"]
        skew = {"ks": sk["ks_vs_train"], "median_train": sk["median_degree_train"],
                "median_test": sk["median_degree_test"]}

        for seed in SEEDS:
            # One model for S1/S2 (shared training pairs), one for S0.
            models: dict[str, P.P2] = {}
            for train_setting in ("S0", "S1"):
                tp, ty = d.train_pairs(train_setting, seed)
                vp, vy, _ = d.eval_pairs(train_setting, "val")
                t0 = time.time()
                models[train_setting] = P.train(
                    tp, ty, vp, vy, d.fps, d.desc, d.drug_max(train_setting),
                    params=params, seed=seed, use_gpu=use_gpu)
                peak_mb = max(peak_mb, _peak_mb())
                _save_model(models[train_setting], grouping, train_setting, seed,
                            radius, label)
                print(f"{grouping} seed{seed} {train_setting}: trained "
                      f"{len(ty)} pairs in {time.time() - t0:.0f}s "
                      f"(best_iter {models[train_setting].best_iteration})", flush=True)

            for setting in ("S0", "S1", "S2"):
                model = models["S0" if setting == "S0" else "S1"]
                bs, pairs, y, extra = _baseline_scores(d, setting)
                inp = extra["inp"]

                pm = DOM.pair_domain(model.drug_max, pairs)
                inside = DOM.in_domain(pm)
                rep = DOM.abstention_report(pm)
                rep.update({"grouping": grouping, "setting": setting, "seed": seed,
                            "label": label})
                note = abstention_note(setting, rep)
                rep["abstention_note"] = note or None
                abst.append(rep)

                probs = np.full(len(pairs), np.nan)
                if inside.any():
                    probs[inside] = model.probabilities(pairs[inside], d.fps, d.desc)
                peak_mb = max(peak_mb, _peak_mb())

                # Calibration on TEST (the calibrator was fit on validation).
                if inside.any():
                    ece, curve = M.calibration(y[inside], probs[inside])
                    calib.append({"grouping": grouping, "setting": setting, "seed": seed,
                                  "label": label, "ece": round(ece, 6),
                                  "n_pairs": int(inside.sum()),
                                  "prevalence": round(float(y[inside].mean()), 6),
                                  "reliability": curve})

                masks = B.strata(inp)
                for stratum in STRATA:
                    m = masks[stratum] & inside      # abstained pairs are not scored
                    if m.sum() < 50 or y[m].min() == y[m].max():
                        continue
                    ids = np.unique(pairs[m])
                    yk = y[m]
                    sc = {k: v[m] for k, v in bs.items()}
                    sc["P2"] = probs[m]
                    base_auroc = {k: M.point_metrics(yk, sc[k])["auroc"]
                                  for k in ("B1", "B2")}

                    # Marginal clustered CIs on seed 0 only: 1,000 iterations
                    # on a 220k-pair S1 cell costs ~45s per metric, and the
                    # decision rule is the PAIRED delta, which is computed for
                    # every seed below. Other seeds carry point estimates, which
                    # is what sign-consistency across seeds needs.
                    with_ci = seed == SEEDS[0]
                    for name in ("B0", "B1", "B2", "P2"):
                        r = M.build_row(
                            model=name, setting=setting, grouping=grouping,
                            stratum=stratum, label=label, y=yk, scores=sc[name],
                            pairs=pairs[m], drug_ids=ids, skew=skew,
                            b1_auroc=base_auroc["B1"], b2_auroc=base_auroc["B2"],
                            excluded_unscorable=inp.excluded_unscorable, seed=0,
                            n_boot=M_BOOT if with_ci else 0)
                        rows.append({
                            "model": name, "setting": setting, "grouping": grouping,
                            "stratum": stratum, "label": label, "seed": seed,
                            "n_pairs": r.n_pairs, "n_positive": r.n_positive,
                            "prevalence": round(r.prevalence, 6),
                            "auroc": round(r.auroc, 6),
                            "auroc_lo": round(r.auroc_ci[0], 6),
                            "auroc_hi": round(r.auroc_ci[1], 6),
                            "auprc": round(r.auprc, 6),
                            "auprc_lo": round(r.auprc_ci[0], 6),
                            "auprc_hi": round(r.auprc_ci[1], 6),
                            "n_drugs_effective": r.n_drugs_effective,
                            "b1_auroc": round(r.b1_auroc, 6),
                            "b2_auroc": round(r.b2_auroc, 6),
                            "ks_vs_train": r.ks_vs_train,
                            "median_degree_train": r.median_degree_train,
                            "median_degree_test": r.median_degree_test,
                            "abstention_rate": rep["abstention_rate"],
                            "abstention_note": note,
                            "excluded_unscorable": r.excluded_unscorable,
                            "radius": radius, "max_depth": params["max_depth"],
                            "learning_rate": params["learning_rate"]})

                    # The decision rule: paired difference, same resampled
                    # drugs and weights for both models in every iteration.
                    for base in ("B1", "B2"):
                        for metric in ("auroc", "auprc"):
                            dd = M.paired_clustered_bootstrap(
                                yk, sc["P2"], sc[base], pairs[m], ids,
                                metric=metric, n_boot=N_BOOT, seed=0)
                            dd.update({"grouping": grouping, "setting": setting,
                                       "stratum": stratum, "seed": seed,
                                       "label": label, "comparison": f"P2-{base}",
                                       "n_pairs": int(m.sum()),
                                       "primary": bool(setting == PRIMARY_SETTING
                                                       and stratum == PRIMARY_STRATUM)})
                            paired.append(dd)
                print(f"  {grouping} seed{seed} {setting}: scored "
                      f"{len(pairs)} pairs, abstained {rep['abstention_rate']:.4f}",
                      flush=True)
                if note:
                    print(f"    NOTE: {note}", flush=True)

    RESULTS.mkdir(exist_ok=True)
    REPORTS.mkdir(exist_ok=True)
    _write_csv(RESULTS / "p2_results_v1.csv", rows)
    _write_csv(RESULTS / "p2_paired_v1.csv", paired)
    (RESULTS / "p2_calibration_v1.json").write_text(
        json.dumps(calib, indent=2), encoding="utf-8")
    (RESULTS / "p2_abstention_v1.json").write_text(
        json.dumps(abst, indent=2), encoding="utf-8")
    (REPORTS / "p2_peak_memory.json").write_text(
        json.dumps({"peak_rss_mb": round(peak_mb, 1), "device":
                    "cuda" if use_gpu else "cpu", "config": cfg}, indent=2),
        encoding="utf-8")
    print(f"peak RSS {peak_mb:.0f} MB")
    return {"rows": rows, "paired": paired}


MODELS = Path("models")


def _save_model(model: P.P2, grouping: str, train_setting: str, seed: int,
                radius: int, label: str) -> None:
    """Persist the booster, its calibrator and its domain, so another module
    (e.g. the reasoning layer's P2-vs-R2 overlap) can score pairs without
    retraining. Gitignored: these are rebuildable, unlike splits and results."""
    import pickle
    MODELS.mkdir(exist_ok=True)
    stem = f"p2_{label}_{grouping}_{train_setting}_seed{seed}_r{radius}"
    model.booster.save_model(str(MODELS / f"{stem}.json"))
    with (MODELS / f"{stem}.meta.pkl").open("wb") as fh:
        pickle.dump({"calibrator": model.calibrator, "drug_max": model.drug_max,
                     "best_iteration": model.best_iteration, "params": model.params,
                     "model_version": model.model_version, "radius": radius,
                     "grouping": grouping, "train_setting": train_setting,
                     "seed": seed, "label": label}, fh)


def _model_stem(label: str, grouping: str, train_setting: str, seed: int, radius: int) -> str:
    return f"p2_{label}_{grouping}_{train_setting}_seed{seed}_r{radius}"


def _load_model(grouping: str, train_setting: str, seed: int, radius: int,
                label: str) -> P.P2:
    """The mirror of ``_save_model``: the exact booster, calibrator and domain
    run 1 scored with, so a later run reproduces its P2 scores bit for bit."""
    import pickle

    import xgboost as xgb
    stem = _model_stem(label, grouping, train_setting, seed, radius)
    booster = xgb.Booster()
    booster.load_model(str(MODELS / f"{stem}.json"))
    with (MODELS / f"{stem}.meta.pkl").open("rb") as fh:
        meta = pickle.load(fh)
    return P.P2(booster, meta["calibrator"], meta["drug_max"], meta["params"],
                meta["best_iteration"], meta["model_version"])


# ------------------------------------------------- run 2: set-bit comparator

SETBIT_ASYMMETRY = (
    "READ ASYMMETRICALLY: set-bit is NOT an independent control. P2's descriptor block "
    "already carries size (mw, heavy_atoms, as sums and absolute differences), so set-bit "
    "is close to a sub-feature of P2's own input. P2 > SETBIT is therefore a weak claim; "
    "P2 failing to beat SETBIT would be strongly damning (the model losing to a crude "
    "version of information it already has).")
RUN1_RESULTS = "p2_results_v1.csv"
RUN2_ROWS = "p2_setbit_run2_v1.csv"
RUN2_PAIRED = "p2_setbit_paired_run2_v1.csv"
RUN2_TABLE = "p2_setbit_run2_table.txt"


def run2_preconditions(label: str = PRIMARY, radius: int | None = None) -> list[str]:
    """Why run 2 may not start yet; empty when it may.

    Run 2 adds a comparator to run 1's result set; it must never produce a P2
    number of its own. So it needs run 1's results on disk and every model run
    1 saved."""
    problems = []
    if not (RESULTS / RUN1_RESULTS).exists():
        problems.append(f"{RESULTS / RUN1_RESULTS} does not exist: run 1 has not finished")
    if radius is None:
        cfg = RESULTS / "p2_chosen_config.json"
        if not cfg.exists():
            return problems + [f"{cfg} does not exist"]
        radius = int(json.loads(cfg.read_text(encoding="utf-8"))["radius"])
    for grouping in GROUPINGS:
        for seed in SEEDS:
            for ts in ("S0", "S1"):
                stem = _model_stem(label, grouping, ts, seed, radius)
                for ext in (".json", ".meta.pkl"):
                    if not (MODELS / f"{stem}{ext}").exists():
                        problems.append(f"missing {MODELS / (stem + ext)}")
    return problems


def run_setbit(label: str = PRIMARY) -> dict:
    """Amendment 2's labelled SECOND run: set-bit beside run 1's P2, same pairs.

    P2 is RELOADED, never retrained, and its AUROC in every cell is checked
    against run 1's file before anything is written: this run cannot create a
    second P2 result set. It adds SETBIT rows (marginal CIs on seed 0, as run
    1) and the paired P2-SETBIT delta for AUROC and AUPRC on every seed.
    Outputs go to their own files; run 1's files are never touched.
    """
    problems = run2_preconditions(label)
    if problems:
        raise RuntimeError("run 2 refused:\n  " + "\n  ".join(problems))
    cfg = json.loads((RESULTS / "p2_chosen_config.json").read_text(encoding="utf-8"))
    radius = int(cfg["radius"])
    with (RESULTS / RUN1_RESULTS).open(encoding="utf-8") as fh:
        run1 = {(r["grouping"], r["setting"], r["stratum"], int(r["seed"])): float(r["auroc"])
                for r in csv.DictReader(fh) if r["model"] == "P2" and r["label"] == label}

    rows, paired = [], []
    for grouping in GROUPINGS:
        d = Data(grouping, radius, label)
        for seed in SEEDS:
            models = {ts: _load_model(grouping, ts, seed, radius, label) for ts in ("S0", "S1")}
            for setting in ("S0", "S1", "S2"):
                model = models["S0" if setting == "S0" else "S1"]
                inp = d.baseline_inputs(setting)
                pairs, y = inp.pairs, inp.y
                setbit = B.b_setbit(inp)
                b1 = B.b1_degree(inp)
                inside = DOM.in_domain(DOM.pair_domain(model.drug_max, pairs))
                probs = np.full(len(pairs), np.nan)
                if inside.any():
                    probs[inside] = model.probabilities(pairs[inside], d.fps, d.desc)
                masks = B.strata(inp)
                for stratum in STRATA:
                    m = masks[stratum] & inside      # identical to run 1's scored pairs
                    if m.sum() < 50 or y[m].min() == y[m].max():
                        continue
                    yk, pk, ids = y[m], pairs[m], np.unique(pairs[m])
                    p2_auroc = M.point_metrics(yk, probs[m])["auroc"]
                    key = (grouping, setting, stratum, seed)
                    # run 1 stores AUROC rounded to 6 dp; compare like with like
                    if key not in run1 or abs(run1[key] - round(p2_auroc, 6)) > 1.5e-6:
                        raise RuntimeError(f"run 2 does not reproduce run 1's P2 at {key}: "
                                           f"{p2_auroc:.6f} vs {run1.get(key)}")
                    r = M.build_row(model="SETBIT", setting=setting, grouping=grouping,
                                    stratum=stratum, label=label, y=yk, scores=setbit[m],
                                    pairs=pk, drug_ids=ids, seed=0,
                                    n_boot=M_BOOT if seed == SEEDS[0] else 0)
                    rows.append({"run": "run2_setbit", "model": "SETBIT", "setting": setting,
                                 "grouping": grouping, "stratum": stratum, "label": label,
                                 "seed": seed, "n_pairs": r.n_pairs,
                                 "prevalence": round(r.prevalence, 6),
                                 "auroc": round(r.auroc, 6),
                                 "auroc_lo": round(r.auroc_ci[0], 6),
                                 "auroc_hi": round(r.auroc_ci[1], 6),
                                 "auprc": round(r.auprc, 6),
                                 "auprc_lo": round(r.auprc_ci[0], 6),
                                 "auprc_hi": round(r.auprc_ci[1], 6),
                                 "p2_auroc_run1": round(run1[key], 6),
                                 "b1_auroc": round(M.point_metrics(yk, b1[m])["auroc"], 6),
                                 "n_drugs_effective": r.n_drugs_effective})
                    for metric in ("auroc", "auprc"):
                        dd = M.paired_clustered_bootstrap(yk, probs[m], setbit[m], pk, ids,
                                                          metric=metric, n_boot=N_BOOT, seed=0)
                        # n_boot=1000, seed 0: comparable with run 1's paired deltas
                        dd.update({"run": "run2_setbit", "note": SETBIT_ASYMMETRY,
                                   "grouping": grouping,
                                   "setting": setting, "stratum": stratum, "seed": seed,
                                   "label": label, "comparison": "P2-SETBIT",
                                   "n_pairs": int(m.sum())})
                        paired.append(dd)
                print(f"run2 {grouping} seed{seed} {setting}: done", flush=True)

    _write_csv(RESULTS / RUN2_ROWS, rows)
    _write_csv(RESULTS / RUN2_PAIRED, paired)
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / RUN2_TABLE).write_text(_run2_table(rows, paired), encoding="utf-8")
    return {"rows": rows, "paired": paired}


def _run2_table(rows: list[dict], paired: list[dict]) -> str:
    """One line per cell, seed 0, P2 (run 1) beside SETBIT, with the paired delta."""
    head = (f"RUN 2 (set-bit comparator, Amendment 2). P2 reloaded from run 1, not retrained.\n"
            f"{SETBIT_ASYMMETRY}\n"
            f"{'set':4} {'group':8} {'stratum':15} {'P2':>6} {'SETBIT':>6} {'95% CI':>15} "
            f"{'B1':>6} {'P2-SETBIT AUROC [95% CI]':>27} {'P2-SETBIT AUPRC [95% CI]':>27}")
    out = [head, "-" * len(head.splitlines()[-1])]
    d = {(p["grouping"], p["setting"], p["stratum"], int(p["seed"]), p["metric"]): p
         for p in paired}
    for r in rows:
        if int(r["seed"]) != SEEDS[0]:
            continue
        k = (r["grouping"], r["setting"], r["stratum"], int(r["seed"]))
        da, dp = d[k + ("auroc",)], d[k + ("auprc",)]
        out.append(
            f"{r['setting']:4} {r['grouping']:8} {r['stratum']:15} {r['p2_auroc_run1']:6.3f} "
            f"{r['auroc']:6.3f} [{r['auroc_lo']:.3f},{r['auroc_hi']:.3f}] {r['b1_auroc']:6.3f} "
            f"{da['observed_delta']:+.3f} [{da['lo']:+.3f},{da['hi']:+.3f}]"
            f"   {dp['observed_delta']:+.3f} [{dp['lo']:+.3f},{dp['hi']:+.3f}]")
    return "\n".join(out) + "\n"


def _peak_mb() -> float:
    try:
        import psutil
        return psutil.Process().memory_info().rss / 1e6
    except Exception:
        return 0.0


def _write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    fields: list[str] = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "setbit":
        run_setbit()          # run 2: refuses unless run 1 is complete on disk
    else:
        run()                 # run 1, unchanged


if __name__ == "__main__":
    main()
