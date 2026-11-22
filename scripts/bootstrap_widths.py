"""Naive pair bootstrap versus clustered (drug) bootstrap, on real data.

The methods claim is that pairs sharing a drug are not independent, so a pair
bootstrap understates uncertainty and the harness resamples DRUGS instead. Until
now that rested on synthetic tests (tests/test_metrics.py). This measures it on
the committed run-1 evaluation: every cell P2 was scored in, for P2 and for the
B1/B2 baselines on the same pairs.

Inputs, and why nothing is retrained
    No per-pair predictions were ever written to disk; run 1 saved its boosters
    (models/, ddi.evalh.final._save_model). P2's scores are recomputed by
    RELOADING those boosters, exactly as run 2 does, and two gates must pass
    before anything is written:
      1. P2's AUROC in every cell equals run 1's (results/p2_results_v1.csv,
         6 dp), as run 2's gate;
      2. every seed-0 clustered interval (P2, B1, B2) equals the committed
         auroc_lo / auroc_hi in that file, to 6 dp. That file's intervals were
         computed with the same function, arguments and seed, so this checks
         that the clustered half of the comparison IS the committed one.
    B1 and B2 are deterministic functions of the split and the store (the
    "committed baseline scores"); they do not depend on the P2 seed, and the
    in-domain pair set is asserted identical across seeds, so each baseline
    cell is measured once.

Both bootstraps: AUROC (the preregistered decision metric), 1,000 resamples,
seed 0, 95% percentile interval -- the settings of the committed intervals.
A cell whose score is constant (B1 on S2, by construction) has zero width under
both and no ratio; it is reported as degenerate, never as "not wider".

Writes reports/bootstrap_widths.{md,json}. Reads only; nothing in results/.

    make bootstrap-widths
"""

from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ddi.data.labels import PRIMARY  # noqa: E402
from ddi.evalh import baselines as B  # noqa: E402
from ddi.evalh import final as F  # noqa: E402
from ddi.evalh import metrics as M  # noqa: E402
from ddi.evalh.runner import SEEDS, Data  # noqa: E402
from ddi.evalh.splits import GROUPINGS  # noqa: E402
from ddi.models import domain as DOM  # noqa: E402

OUT = ROOT / "reports"
N_BOOT = 1000
BOOT_SEED = 0
TOL = 1.5e-6          # both sides rounded to 6 dp


def _committed(label: str) -> dict:
    with (F.RESULTS / F.RUN1_RESULTS).open(encoding="utf-8") as fh:
        return {(r["model"], r["grouping"], r["setting"], r["stratum"], int(r["seed"])): r
                for r in csv.DictReader(fh) if r["label"] == label}


def _cell(name, grouping, setting, stratum, seed, y, s, pk, ids, committed) -> dict:
    t0 = time.time()
    c_lo, c_hi, n_d = M.clustered_bootstrap(y, s, pk, ids, "auroc", n_boot=N_BOOT,
                                            seed=BOOT_SEED)
    n_lo, n_hi = M.naive_pair_bootstrap(y, s, "auroc", n_boot=N_BOOT, seed=BOOT_SEED)
    cw, nw = c_hi - c_lo, n_hi - n_lo
    row = {"model": name, "grouping": grouping, "setting": setting, "stratum": stratum,
           "seed": seed, "n_pairs": int(len(y)), "n_drugs": int(n_d),
           "auroc": round(float(M.point_metrics(y, s)["auroc"]), 6),
           "naive_lo": round(n_lo, 6), "naive_hi": round(n_hi, 6),
           "clustered_lo": round(c_lo, 6), "clustered_hi": round(c_hi, 6),
           "naive_width": round(nw, 6), "clustered_width": round(cw, 6)}
    if nw == 0 and cw == 0:
        row.update(ratio=None, status="degenerate (constant score)")
    elif nw == 0:
        row.update(ratio=None, status="naive width zero")
    else:
        row.update(ratio=round(cw / nw, 4),
                   status="clustered wider" if cw > nw else "CLUSTERED NOT WIDER")
    # gate 2: seed-0 clustered interval is the committed one
    key = (name, grouping, setting, stratum, 0)
    if seed in (0, "all") and key in committed:
        lo, hi = float(committed[key]["auroc_lo"]), float(committed[key]["auroc_hi"])
        if abs(lo - row["clustered_lo"]) > TOL or abs(hi - row["clustered_hi"]) > TOL:
            raise RuntimeError(f"clustered interval does not reproduce the committed one at "
                               f"{key}: [{row['clustered_lo']}, {row['clustered_hi']}] vs "
                               f"[{lo}, {hi}]")
        row["committed_interval_reproduced"] = True
    print(f"  {name:3} {grouping:7} {setting} {stratum:15} seed {seed}: ratio "
          f"{row['ratio']}  ({time.time() - t0:.0f}s)", flush=True)
    return row


def measure(label: str = PRIMARY) -> dict:
    problems = F.run2_preconditions(label)
    if problems:
        raise RuntimeError("refused, run 1 is not on disk:\n  " + "\n  ".join(problems))
    cfg = json.loads((F.RESULTS / "p2_chosen_config.json").read_text(encoding="utf-8"))
    radius = int(cfg["radius"])
    committed = _committed(label)
    rows = []
    for grouping in GROUPINGS:
        d = Data(grouping, radius, label)
        for setting in ("S0", "S1", "S2"):
            inp = d.baseline_inputs(setting)
            pairs, y = inp.pairs, inp.y
            an, asim, sec, secs = B.nearest_two_train_analogues(inp)
            base = {"B1": B.b1_degree(inp),
                    "B2": B.b2_similarity_transfer(inp, an, asim, sec, secs)}
            masks = B.strata(inp)
            inside0 = None
            for seed in SEEDS:
                model = F._load_model(grouping, "S0" if setting == "S0" else "S1", seed,
                                      radius, label)
                inside = DOM.in_domain(DOM.pair_domain(model.drug_max, pairs))
                if inside0 is None:
                    inside0 = inside
                assert np.array_equal(inside, inside0), "in-domain set differs across seeds"
                probs = np.full(len(pairs), np.nan)
                probs[inside] = model.probabilities(pairs[inside], d.fps, d.desc)
                for stratum in F.STRATA:
                    m = masks[stratum] & inside        # identical to run 1's scored pairs
                    if m.sum() < 50 or y[m].min() == y[m].max():
                        continue
                    yk, pk = y[m], pairs[m]
                    ids = np.unique(pk)
                    # gate 1: the reloaded P2 is run 1's P2
                    run1 = float(committed[("P2", grouping, setting, stratum, seed)]["auroc"])
                    got = round(float(M.point_metrics(yk, probs[m])["auroc"]), 6)
                    if abs(run1 - got) > TOL:
                        raise RuntimeError(f"P2 does not reproduce run 1 at "
                                           f"{(grouping, setting, stratum, seed)}: {got} vs {run1}")
                    rows.append(_cell("P2", grouping, setting, stratum, seed, yk, probs[m],
                                      pk, ids, committed))
                    if seed == SEEDS[0]:
                        for name, s in base.items():
                            rows.append(_cell(name, grouping, setting, stratum, "all",
                                              yk, s[m], pk, ids, committed))
    return {"label": label, "n_boot": N_BOOT, "bootstrap_seed": BOOT_SEED, "metric": "auroc",
            "rows": rows}


def summarise(rows: list[dict]) -> dict:
    scored = [r for r in rows if r["ratio"] is not None]
    not_wider = [r for r in scored if r["status"] != "clustered wider"]
    degenerate = [r for r in rows if r["ratio"] is None]
    ratios = [r["ratio"] for r in scored]
    return {"cells": len(rows), "cells_with_ratio": len(scored),
            "degenerate": len(degenerate), "clustered_wider": len(scored) - len(not_wider),
            "not_wider": not_wider, "ratio_min": min(ratios), "ratio_max": max(ratios),
            "ratio_median": round(float(np.median(ratios)), 4),
            "min_row": min(scored, key=lambda r: r["ratio"]),
            "max_row": max(scored, key=lambda r: r["ratio"]),
            "by_setting": {s: (min(x["ratio"] for x in scored if x["setting"] == s),
                               max(x["ratio"] for x in scored if x["setting"] == s))
                           for s in ("S0", "S1", "S2")},
            "committed_reproduced": sum(1 for r in rows if r.get("committed_interval_reproduced"))}


def _where(r: dict) -> str:
    return (f"{r['model']} {r['setting']}/{r['grouping']}/{r['stratum']}, seed {r['seed']} "
            f"({r['n_pairs']:,} pairs, {r['n_drugs']:,} drugs)")


def render(r: dict) -> str:
    s = summarise(r["rows"])
    L = ["# Bootstrap widths — naive pair bootstrap vs clustered drug bootstrap", ""]
    if s["not_wider"]:
        L += [f"**The clustered interval is NOT wider in {len(s['not_wider'])} of "
              f"{s['cells_with_ratio']} cells:**", ""]
        L += [f"- {_where(x)}: clustered {x['clustered_width']:.4f} vs naive "
              f"{x['naive_width']:.4f} (ratio {x['ratio']:.4f})" for x in s["not_wider"]]
        L += [""]
    else:
        L += [f"**The clustered interval is wider than the naive pair interval in every one of "
              f"the {s['cells_with_ratio']} cells that have a ratio.**", ""]
    L += [f"Ratio clustered / naive width: **{s['ratio_min']:.2f}× to {s['ratio_max']:.2f}×** "
          f"(median {s['ratio_median']:.2f}×). Smallest: {_where(s['min_row'])}. Largest: "
          f"{_where(s['max_row'])}. By setting: "
          + "; ".join(f"{k} {lo:.2f}×–{hi:.2f}×" for k, (lo, hi) in s["by_setting"].items())
          + ".", "",
          f"{s['degenerate']} further cell(s) are **degenerate**, not exceptions: the score is "
          "constant (B1 on S2, where every held-out drug has training degree 0), so both "
          "intervals have zero width and there is no ratio.", "",
          f"Label {r['label']}, AUROC, {r['n_boot']:,} resamples, bootstrap seed "
          f"{r['bootstrap_seed']}, 95% percentile intervals. Cells are run 1's: every setting × "
          "grouping × stratum P2 was scored in, on P2's in-domain test pairs. P2 per seed (scores "
          "recomputed from run 1's saved boosters, never retrained; AUROC gated against "
          "results/p2_results_v1.csv); B1 and B2 once per cell (seed-independent, on the same "
          "pairs). The clustered interval is the harness's (drugs resampled, pairs weighted by "
          f"endpoint multiplicity); {s['committed_reproduced']} seed-0 clustered intervals were "
          "checked against the committed auroc_lo/auroc_hi in results/p2_results_v1.csv and "
          "reproduce them to 6 dp. The naive interval resamples pairs as if independent. "
          "'Committed' here means a file on disk: the repository has no git commits yet.", "",
          "```",
          f"{'model':5} {'set':3} {'group':7} {'stratum':15} {'seed':>4} {'nPairs':>7} "
          f"{'nDrug':>5} {'AUROC':>6} {'naive 95% CI':>15} {'clustered 95% CI':>15} "
          f"{'naive w':>7} {'clust w':>7} {'ratio':>6}"]
    for x in r["rows"]:
        ratio = f"{x['ratio']:6.2f}" if x["ratio"] is not None else "     -"
        L.append(f"{x['model']:5} {x['setting']:3} {x['grouping']:7} {x['stratum']:15} "
                 f"{str(x['seed']):>4} {x['n_pairs']:7d} {x['n_drugs']:5d} {x['auroc']:6.3f} "
                 f"[{x['naive_lo']:.3f},{x['naive_hi']:.3f}] "
                 f"[{x['clustered_lo']:.3f},{x['clustered_hi']:.3f}] "
                 f"{x['naive_width']:7.4f} {x['clustered_width']:7.4f} {ratio}")
    L += ["```", ""]
    return "\n".join(L) + "\n"


def main() -> None:
    r = measure()
    r["summary"] = {k: v for k, v in summarise(r["rows"]).items()}
    OUT.mkdir(exist_ok=True)
    (OUT / "bootstrap_widths.json").write_text(json.dumps(r, indent=2), encoding="utf-8")
    (OUT / "bootstrap_widths.md").write_text(render(r), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(render(r))


if __name__ == "__main__":
    main()
