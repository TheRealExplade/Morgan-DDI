"""EXPLORATORY diagnostics (a), (b), (c) on r2 data. NOT gate-changing.

Reuses train.fit_setting unchanged, so the gate, threshold rule, candidate
grid, calibration and bootstrap are exactly the committed ones. Writes nothing
to models/; prints only.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

from ddi.property_ml import evaluate as E
from ddi.property_ml.curate import ENDPOINTS, curate, present
from ddi.property_ml.train import feature_arrays, fit_setting

R2 = {"cyp3a4": Path("data/raw/chembl/cyp3a4_v37_api_r2_activities_raw.csv"),
      "cyp2d6": Path("data/raw/chembl/cyp2d6_v37_api_r2_activities_raw.csv")}
# CYP2D6 r2 targets, from models/p1-chembl-v37-api-r2-cyp2d6/curation.json
TARGET_N, TARGET_POS = 4233, 1093


def prepare(name, keep=None):
    """Curate, optionally filter molecules, then featurise."""
    molecules, audits, report = curate(R2[name], ENDPOINTS[name])
    if keep is not None:
        molecules = [m for m in molecules if keep(m, audits)]
    arrays = feature_arrays(molecules)
    y = np.asarray([m["label"] for m in molecules])
    return molecules, arrays, y, report


def scaffold_row(arrays, y, seed_note=""):
    """Run the committed pipeline and read the scaffold setting's winner."""
    compound, scaffold = E.groups_for(arrays["fps"], arrays["keys"].tolist(),
                                      arrays["scaffolds"].tolist())
    parts = E.partition(y, scaffold)
    report, _, winner, _ = fit_setting("scaffold" + seed_note, arrays, y, scaffold, parts)
    row = report[winner]
    t = row["test"]
    ci = t["in_domain"]["ci95"]
    return {
        "winner": winner,
        "threshold": row["threshold"],
        "emitted": t["emitted"],
        "accepted_precision": t["accepted_precision"],
        "boot_prec_low": ci.get("precision", [None])[0],
        "ap_gain_low": ci.get("auprc_minus_descriptor", [None])[0],
        "auroc": t["in_domain"]["auroc"],
        "auprc": t["in_domain"]["auprc"],
        "n_test": t["in_domain"]["n"],
        "prevalence": t["in_domain"]["prevalence"],
    }


def show(tag, r):
    print(f"  {tag:14s} winner={r['winner']:14s} emitted={str(r['emitted']):>4s} "
          f"accPrec={r['accepted_precision'] if r['accepted_precision'] is None else round(r['accepted_precision'], 4)!s:>7s} "
          f"bootLow={r['boot_prec_low'] if r['boot_prec_low'] is None else round(r['boot_prec_low'], 4)!s:>7s} "
          f"AUROC={r['auroc']:.4f} AUPRC={r['auprc']:.4f} n={r['n_test']} prev={r['prevalence']:.4f}")


def diagnostic_a():
    print("\n" + "=" * 78)
    print("(a) EXPLORATORY: CYP3A4 down-sampled to CYP2D6's size and prevalence")
    print(f"    target {TARGET_N} structures, {TARGET_POS} positives "
          f"(prevalence {TARGET_POS / TARGET_N:.4f}); 5 seeds; gate unchanged")
    print("=" * 78)
    molecules, arrays, y, _ = prepare("cyp3a4")
    pos_idx = np.flatnonzero(y == 1)
    neg_idx = np.flatnonzero(y == 0)
    need_neg = TARGET_N - TARGET_POS
    print(f"    full CYP3A4 r2: {len(y)} structures, {int(y.sum())} positives")
    if len(pos_idx) < TARGET_POS or len(neg_idx) < need_neg:
        print(f"    CANNOT down-sample: need {TARGET_POS} pos / {need_neg} neg, "
              f"have {len(pos_idx)} / {len(neg_idx)}")
        return
    rows = []
    for seed in range(5):
        rng = np.random.default_rng(E.SEED + seed)
        take = np.concatenate([rng.choice(pos_idx, TARGET_POS, replace=False),
                               rng.choice(neg_idx, need_neg, replace=False)])
        take.sort()
        sub = {k: (v[take] if k in {"fps", "desc", "scaffolds", "keys"} else v)
               for k, v in arrays.items()}
        try:
            r = scaffold_row(sub, y[take], f"/a-seed{seed}")
        except Exception as exc:                      # noqa: BLE001
            print(f"  seed {seed}: FAILED {exc}")
            continue
        rows.append(r)
        show(f"seed {seed}", r)
    if rows:
        for k in ("accepted_precision", "boot_prec_low", "auroc"):
            vals = [r[k] for r in rows if r[k] is not None]
            if vals:
                print(f"    {k:20s} median {np.median(vals):.4f}  "
                      f"min {min(vals):.4f}  max {max(vals):.4f}")


def human_organism(m, audits):
    """Keep a structure only if a labelling row carries a STRUCTURED human
    assay organism -- the Assay Organism column, not the description."""
    return m["structure_key"] in HUMAN_KEYS


def diagnostic_b():
    global HUMAN_KEYS
    print("\n" + "=" * 78)
    print("(b) EXPLORATORY: both labels restricted to a STRUCTURED human assay organism")
    print("=" * 78)
    import csv
    for name in ("cyp3a4", "cyp2d6"):
        with R2[name].open(encoding="utf-8-sig", newline="") as fh:
            dialect = csv.Sniffer().sniff(fh.readline(), delimiters=",;\t")
            fh.seek(0)
            raw = {i: r for i, r in enumerate(csv.DictReader(fh, dialect=dialect), 2)}
        molecules, audits, report = curate(R2[name], ENDPOINTS[name])
        ok_rows = {a["structure_key"] for a in audits
                   if a["exclusion"] is None and a["structure_key"]
                   and present(raw[a["record"]]["Assay Organism"])
                   and raw[a["record"]]["Assay Organism"].strip() == "Homo sapiens"}
        HUMAN_KEYS = ok_rows
        kept = [m for m in molecules if m["structure_key"] in ok_rows]
        print(f"  {name}: {len(molecules)} labelled -> {len(kept)} with structured human organism "
              f"({int(sum(m['label'] for m in kept))} positives)")
        if len(kept) < 200:
            print("    too few to split; skipped")
            continue
        arrays = feature_arrays(kept)
        y = np.asarray([m["label"] for m in kept])
        try:
            show(name, scaffold_row(arrays, y, f"/b-{name}"))
        except Exception as exc:                      # noqa: BLE001
            print(f"    FAILED: {exc}")


def diagnostic_c():
    print("\n" + "=" * 78)
    print("(c) DESCRIPTIVE: CYP2D6 r2 emitted set -- naive binomial vs Wilson vs clustered")
    print("=" * 78)
    ev = json.loads(Path("models/p1-chembl-v37-api-r2-cyp2d6/evaluation.json").read_text())
    block = ev["scaffold"]
    row = block["models"][block["selection"]]
    t = row["test"]
    n = t["emitted"]
    p = t["accepted_precision"]
    k = round(p * n)
    clustered = t["in_domain"]["ci95"]["precision"]
    se = math.sqrt(p * (1 - p) / n)
    naive = (p - 1.96 * se, p + 1.96 * se)
    z = 1.96
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    wilson = (centre - half, centre + half)
    print(f"  winner {block['selection']}, emitted n={n}, successes k={k}, precision {p:.6f}")
    print(f"  naive binomial 95%  [{naive[0]:.4f}, {naive[1]:.4f}]   lower {naive[0]:.4f}")
    print(f"  Wilson 95%          [{wilson[0]:.4f}, {wilson[1]:.4f}]   lower {wilson[0]:.4f}")
    print(f"  clustered bootstrap [{clustered[0]:.4f}, {clustered[1]:.4f}]   lower {clustered[0]:.4f}")
    print(f"  gate needs lower >= 0.65:")
    for tag, lo in (("naive", naive[0]), ("Wilson", wilson[0]), ("clustered", clustered[0])):
        print(f"    {tag:10s} lower {lo:.4f}  ->  {'PASS' if lo >= 0.65 else 'FAIL'}")
    print(f"  clustered lower is {naive[0] - clustered[0]:+.4f} vs naive, "
          f"{wilson[0] - clustered[0]:+.4f} vs Wilson (positive = clustered is more conservative)")


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "abc"
    if "c" in which:
        diagnostic_c()
    if "b" in which:
        diagnostic_b()
    if "a" in which:
        diagnostic_a()
