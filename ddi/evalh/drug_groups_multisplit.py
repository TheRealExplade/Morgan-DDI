"""Drug-group release gate over several group splits and seeds (docs/protocols/drug_groups_multisplit.md).

    python -m ddi.evalh.drug_groups_multisplit cell <split_seed> <model_seed>
    python -m ddi.evalh.drug_groups_multisplit batch      # all 15 cells, at most 3 at once, resumable
    python -m ddi.evalh.drug_groups_multisplit summary

The committed ``ddi.drug_groups.fit`` is not edited. Seeds are injected from outside by ``inject`` (protocol section 3).
Research prototype, not for clinical use.
"""

from __future__ import annotations

import contextlib
import csv
import json
import shutil
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = ROOT / ".cache/drug-group-classification/snapshot"
CACHE = ROOT / ".cache/drug_groups_multisplit"
RESULTS = ROOT / "results"
COMMITTED = 20261123
SPLIT_SEEDS = (20261123, 20261124, 20261125, 20261126, 20261127)
MODEL_SEEDS = (20261123, 20261124, 20261125)
CLASSES = ("sert", "maoa", "maob", "cox1", "cox2", "herg")
PROGRESS = ROOT / ".cache/p1_expansion/progress.log"


def log(msg: str) -> None:
    PROGRESS.parent.mkdir(parents=True, exist_ok=True)
    with PROGRESS.open("a") as h:
        h.write(f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ} dgms:{msg}\n")


@contextlib.contextmanager
def inject(split_seed: int, model_seed: int):
    """Protocol section 3: E.SEED = model seed for the run; ``fit.partition`` sees the split seed."""
    from ddi.drug_groups import fit
    from ddi.property_ml import evaluate as E
    saved_seed, saved_partition = E.SEED, fit.partition

    def partition(y, groups):
        inner = E.SEED
        E.SEED = split_seed
        try:
            return saved_partition(y, groups)
        finally:
            E.SEED = inner

    E.SEED, fit.partition = model_seed, partition
    try:
        yield
    finally:
        E.SEED, fit.partition = saved_seed, saved_partition


def cell_path(s: int, m: int) -> Path:
    return CACHE / f"s{s}_m{m}.json"


def extract(ev: dict, s: int, m: int) -> list[dict]:
    rows = []
    for tag in CLASSES:
        base = {"split_seed": s, "model_seed": m, "class": tag}
        if not ev["supported"].get(tag):
            rows.append(base | {"assessable": False})
            continue
        c = ev["per_class"][tag]
        sel = c["selected"]
        t, p = c["test"][sel], c["test"]["prevalence"]
        ci = t["in_domain"]["ci95"]
        rows.append(base | {
            "assessable": True, "selected_family": sel, "gate_pass": bool(c["research_gate"]),
            "threshold": t.get("threshold"), "emitted": t["emitted"], "n_test": t["n"], "n_in_domain": t["n_in_domain"],
            "test_prevalence": t["prevalence"], "in_domain_prevalence": t["in_domain"]["prevalence"],
            "selective_precision": t["selective_precision"],
            "precision_lower": (ci.get("precision") or [None])[0],
            "precision_minus_prevalence": (None if t["selective_precision"] is None
                                           else t["selective_precision"] - t["in_domain"]["prevalence"]),
            "in_domain_ap": t["in_domain"]["auprc"], "prevalence_model_in_domain_ap": p["in_domain"]["auprc"],
            "ap_minus_prevalence": t["in_domain"]["auprc"] - p["in_domain"]["auprc"],
            "ap_gain_over_descriptor_lower": (ci.get("auprc_minus_descriptor") or [None])[0],
            "test_ap": t["auprc"], "prevalence_model_test_ap": p["auprc"],
            "train_n": ev["counts"][tag]["train"]["n"], "test_positive": t["positive"]})
    return rows


def run_cell(s: int, m: int) -> None:
    path = cell_path(s, m)
    if path.exists():
        return
    from ddi.drug_groups import fit
    CACHE.mkdir(parents=True, exist_ok=True)
    out = CACHE / f"tmp_s{s}_m{m}"
    shutil.rmtree(out, ignore_errors=True)
    t0 = time.time()
    log(f"cell:start s={s} m={m}")
    with inject(s, m):
        fit.run(SNAPSHOT, out)
    ev = json.loads((out / "evaluation.json").read_text())
    shutil.rmtree(out, ignore_errors=True)                 # protocol: fitted models are not saved
    rows = extract(ev, s, m)
    path.write_text(json.dumps({"split_seed": s, "model_seed": m, "seconds": time.time() - t0,
                                "split_totals": ev["split_totals"], "rows": rows}, indent=1))
    log(f"cell:done s={s} m={m} seconds={time.time() - t0:.0f} gates="
        + ",".join(f"{r['class']}={int(r['gate_pass'])}" for r in rows if r.get("assessable")))


def batch(workers: int = 3) -> None:
    todo = [(s, m) for m in MODEL_SEEDS for s in SPLIT_SEEDS if not cell_path(s, m).exists()]
    running: list[tuple[subprocess.Popen, tuple]] = []
    while todo or running:
        running = [(p, c) for p, c in running if p.poll() is None]
        while todo and len(running) < workers:
            s, m = todo.pop(0)
            logf = open(CACHE / f"worker_s{s}_m{m}.log", "w")
            running.append((subprocess.Popen([sys.executable, "-m", "ddi.evalh.drug_groups_multisplit", "cell", str(s), str(m)],
                                             cwd=ROOT, stdout=logf, stderr=subprocess.STDOUT), (s, m)))
        time.sleep(5)
    log("batch:done")


# ------------------------------------------------------------------ summary

def split_verdict(rows: list[dict]) -> str:
    g = [r["gate_pass"] for r in rows]
    return "pass" if all(g) else "fail" if not any(g) else "seed-unstable"


def spread(values: list[float]) -> dict:
    v = [x for x in values if x is not None]
    if not v:
        return {"n": 0}
    return {"n": len(v), "mean": statistics.fmean(v), "min": min(v), "max": max(v),
            "sd": statistics.stdev(v) if len(v) > 1 else 0.0}


def label(passes: int, assessable: int) -> str:
    if assessable < len(SPLIT_SEEDS):
        return f"not assessable on all splits ({passes} of {assessable} assessable pass)"
    if passes == assessable:
        return "passes on all five splits"
    return f"split-dependent ({passes} of 5 pass)" if passes else "fails on all five splits"


def summarise() -> dict:
    cells = {(s, m): json.loads(cell_path(s, m).read_text()) for s in SPLIT_SEEDS for m in MODEL_SEEDS}
    runs = [r for c in cells.values() for r in c["rows"]]
    runs.sort(key=lambda r: (CLASSES.index(r["class"]), r["split_seed"], r["model_seed"]))
    cols = ["class", "split_seed", "model_seed", "assessable", "selected_family", "gate_pass", "threshold", "emitted", "n_test",
            "n_in_domain", "test_prevalence", "in_domain_prevalence", "selective_precision", "precision_lower",
            "precision_minus_prevalence", "in_domain_ap", "prevalence_model_in_domain_ap", "ap_minus_prevalence",
            "ap_gain_over_descriptor_lower", "test_ap", "prevalence_model_test_ap", "train_n", "test_positive"]
    with (RESULTS / "drug_groups_multisplit_runs.csv").open("w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(runs)
    out = {"protocol": "docs/protocols/drug_groups_multisplit.md", "split_seeds": SPLIT_SEEDS, "model_seeds": MODEL_SEEDS,
           "classes": {}}
    for tag in CLASSES:
        per_split, primary = {}, []
        for s in SPLIT_SEEDS:
            rs = [r for r in runs if r["class"] == tag and r["split_seed"] == s]
            if not rs[0]["assessable"]:
                per_split[s] = {"assessable": False}
                continue
            m0 = next(r for r in rs if r["model_seed"] == COMMITTED)
            primary.append(m0)
            per_split[s] = {"assessable": True, "verdict": split_verdict(rs), "gate_m0": m0["gate_pass"],
                            "passes_over_model_seeds": sum(r["gate_pass"] for r in rs),
                            "emitted": spread([r["emitted"] for r in rs]),
                            "selective_precision": spread([r["selective_precision"] for r in rs]),
                            "test_prevalence": m0["test_prevalence"]}
        allrun = [r for r in runs if r["class"] == tag and r["assessable"]]
        n_pass = sum(r["gate_pass"] for r in primary)
        out["classes"][tag] = {
            "assessable_splits": len(primary), "primary_passes_split_only": n_pass,
            "primary_label": label(n_pass, len(primary)),
            "committed_split_pass": next((r["gate_pass"] for r in primary if r["split_seed"] == COMMITTED), None),
            "all_vary_run_passes": f"{sum(r['gate_pass'] for r in allrun)} of {len(allrun)}",
            "split_verdicts_all_vary": {str(s): v.get("verdict") for s, v in per_split.items()},
            "split_seed_unstable": [str(s) for s, v in per_split.items() if v.get("verdict") == "seed-unstable"],
            "primary_spread": {k: spread([r[k] for r in primary]) for k in (
                "emitted", "selective_precision", "precision_lower", "precision_minus_prevalence", "in_domain_ap",
                "ap_minus_prevalence", "ap_gain_over_descriptor_lower", "test_prevalence")},
            "all_vary_spread": {k: spread([r[k] for r in allrun]) for k in (
                "emitted", "selective_precision", "precision_lower", "ap_minus_prevalence")},
            "per_split": per_split}
    out["headline_five_classes_without_sert"] = {t: out["classes"][t]["primary_label"] for t in CLASSES if t != "sert"}
    out["split_dependent"] = [t for t in CLASSES if out["classes"][t]["primary_label"].startswith("split-dependent")]
    (RESULTS / "drug_groups_multisplit_summary.json").write_text(json.dumps(out, indent=1, default=float) + "\n")
    cols2 = ["class", "assessable_splits", "primary_passes_split_only", "primary_label", "committed_split_pass",
             "all_vary_run_passes", "seed_unstable_splits", "precision_mean", "precision_min", "precision_max",
             "prevalence_mean", "precision_minus_prevalence_min", "ap_minus_prevalence_min", "emitted_min", "emitted_max"]
    with (RESULTS / "drug_groups_multisplit_summary.csv").open("w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=cols2, lineterminator="\n")
        w.writeheader()
        for t in CLASSES:
            c = out["classes"][t]
            sp = c["primary_spread"]
            w.writerow({"class": t, "assessable_splits": c["assessable_splits"],
                        "primary_passes_split_only": c["primary_passes_split_only"], "primary_label": c["primary_label"],
                        "committed_split_pass": c["committed_split_pass"], "all_vary_run_passes": c["all_vary_run_passes"],
                        "seed_unstable_splits": ";".join(c["split_seed_unstable"]),
                        "precision_mean": sp["selective_precision"].get("mean"), "precision_min": sp["selective_precision"].get("min"),
                        "precision_max": sp["selective_precision"].get("max"), "prevalence_mean": sp["test_prevalence"].get("mean"),
                        "precision_minus_prevalence_min": sp["precision_minus_prevalence"].get("min"),
                        "ap_minus_prevalence_min": sp["ap_minus_prevalence"].get("min"),
                        "emitted_min": sp["emitted"].get("min"), "emitted_max": sp["emitted"].get("max")})
    return out


def main(argv=None) -> None:
    a = list(sys.argv[1:] if argv is None else argv)
    if a[:1] == ["cell"] and len(a) == 3:
        run_cell(int(a[1]), int(a[2]))
    elif a == ["batch"]:
        batch()
    elif a == ["summary"]:
        print(json.dumps(summarise()["headline_five_classes_without_sert"], indent=1))
    elif a == ["report"]:
        (ROOT / "docs/reports/drug_groups_multisplit.md").write_text(report())
    else:
        raise SystemExit(__doc__)



def report() -> str:
    """docs/reports/drug_groups_multisplit.md; every table is generated from the result files."""
    s = json.loads((RESULTS / "drug_groups_multisplit_summary.json").read_text())
    runs = list(csv.DictReader((RESULTS / "drug_groups_multisplit_runs.csv").open()))
    f = lambda x, d=3: "" if x in ("", None) else f"{float(x):.{d}f}"
    fm = lambda d: "n/a" if not d.get("n") else f"{d['mean']:.3f} ({d['min']:.3f} to {d['max']:.3f})"
    L = ["# Drug groups over five splits and three seeds (Job A)", "",
         "Research prototype, not for clinical use. Design: `docs/protocols/drug_groups_multisplit.md` (SHA-256 "
         "`8b661719a93faba14870c01bc716912f72664b68703dbcb051387e06bf332840`), committed before the first run. The committed code and "
         "release gate are unchanged; seeds are injected from outside (protocol section 3). Every table is generated from "
         "`results/drug_groups_multisplit_*`. The committed split is one of the five, and its cell with the committed seeds equals the "
         "committed result (test `test_committed_cell_equals_the_committed_result`).", "",
         "## Per class (primary analysis: five splits, committed model seed)", "",
         "| Class | Label | Passes (of 5) | Committed split | All 15 runs passing | Seed-unstable splits | Precision, mean (min to max) | Test prevalence, mean | Smallest precision minus prevalence | Smallest AP minus prevalence | Emitted, min to max |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for t in CLASSES:
        c = s["classes"][t]
        sp = c["primary_spread"]
        L.append(f"| {t.upper()}{' (reported separately)' if t == 'sert' else ''} | {c['primary_label']} | {c['primary_passes_split_only']} | "
                 f"{'pass' if c['committed_split_pass'] else 'fail'} | {c['all_vary_run_passes']} | {', '.join(c['split_seed_unstable']) or 'none'} | "
                 f"{fm(sp['selective_precision'])} | {f(sp['test_prevalence'].get('mean'))} | "
                 f"{f(sp['precision_minus_prevalence'].get('min'))} | {f(sp['ap_minus_prevalence'].get('min'))} | "
                 f"{f(sp['emitted'].get('min'), 0)} to {f(sp['emitted'].get('max'), 0)} |")
    L += ["", "Split-dependent classes (passes on some splits, not on all five): "
          + (", ".join(x.upper() for x in s["split_dependent"]) or "none") + ". Passes on all five splits: "
          + ", ".join(t.upper() for t in CLASSES if s["classes"][t]["primary_label"] == "passes on all five splits")
          + ". Fails on all five: " + (", ".join(t.upper() for t in CLASSES if s["classes"][t]["primary_label"] == "fails on all five splits") or "none")
          + ". A class that passes on the committed split but not on every split is called split-dependent, never a pass.", "",
          "## Per class and split (committed model seed; the verdict column uses all three model seeds)", "",
          "| Class | Split seed | Gate | Split verdict (3 seeds) | Passes over 3 seeds | Family | Emitted | Precision | Precision lower | Test prevalence | In-domain AP | AP minus prevalence |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for t in CLASSES:
        for sd in SPLIT_SEEDS:
            r = next(x for x in runs if x["class"] == t and x["split_seed"] == str(sd) and x["model_seed"] == str(COMMITTED))
            v = s["classes"][t]["per_split"][str(sd)]
            L.append(f"| {t.upper()} | {sd}{' (committed)' if sd == COMMITTED else ''} | {'pass' if r['gate_pass'] == 'True' else 'fail'} | "
                     f"{v['verdict']} | {v['passes_over_model_seeds']} of {len(MODEL_SEEDS)} | {r['selected_family']} | {r['emitted']} | "
                     f"{f(r['selective_precision'])} | {f(r['precision_lower'])} | {f(r['test_prevalence'])} | {f(r['in_domain_ap'])} | {f(r['ap_minus_prevalence'])} |")
    sert = [x for x in runs if x["class"] == "sert" and x["model_seed"] == str(COMMITTED)]
    above = sum(float(x["precision_lower"]) > float(x["in_domain_prevalence"]) for x in sert)
    L += ["", "## SERT prevalence audit", "",
          f"SERT's test fold is {min(float(x['test_prevalence']) for x in sert):.3f} to {max(float(x['test_prevalence']) for x in sert):.3f} positive "
          "across the five splits, so an always-positive rule has that precision and that AP. SERT passes the gate on every split, but "
          f"its precision exceeds the prevalence by only {min(float(x['precision_minus_prevalence']) for x in sert):.3f} to "
          f"{max(float(x['precision_minus_prevalence']) for x in sert):.3f}, and its precision lower bound is above the in-domain prevalence "
          f"in {above} of 5 splits. The protocol mentioned a 'stated margin' without defining one; none was defined, so no SERT pass is "
          "called a gain here. SERT stays on its own row and out of the five-class headline, as decided on 2026-12-02.", "",
          "For every other class the table above gives the prevalence beside the precision and the AP, per split.", "",
          "## What this shows", "",
          "* HERG passes on all five splits and all 15 runs, with a precision far above its prevalence. SERT passes on all five and "
          f"all 15 runs, but its precision is only {min(float(x['precision_minus_prevalence']) for x in sert):.3f} to "
          f"{max(float(x['precision_minus_prevalence']) for x in sert):.3f} above the prevalence and its AP is "
          f"{min(float(x['ap_minus_prevalence']) for x in sert):.3f} to {max(float(x['ap_minus_prevalence']) for x in sert):.3f} above it "
          "(audit above): the precision gain over an always-positive rule is small.",
          "* MAOA, MAOB and COX2 are **split-dependent**. MAOA fails on the committed split and passes on two others; MAOB and COX2 pass "
          "on the committed split and fail on two others each. Model seed alone also changes verdicts for MAOA (committed split) and "
          "MAOB (one split): those splits are seed-unstable and count as not passing.",
          "* COX1 fails on every split and every seed, and in the five committed-seed runs it emits no structure at all.",
          "* The committed result is therefore one draw from a spread. The single-split release gate shows MAOA as a failure although "
          "MAOA passes on two other splits, and shows MAOB and COX2 as passes although each fails on two others.", "",
          "## Not done and limits", "",
          "* No new classes, no change to the gate, no XGBoost arm, no person review.",
          "* One snapshot (data manifest `1b59bbff3c30eacd2277586d36094358fecfe372fcfc9b55b480aa6502039f2c`); fitted models were not saved.",
          "* Five splits and three model seeds are a small sample; the spread (min, max, sd) is descriptive and has no interval.",
          "* The split seed and the model seed are the only things varied; the group definition and fold targets are as committed."]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
