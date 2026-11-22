"""ATC class-pair ceiling: do TRUE ATC groups carry interaction information?

A measurement, not a model. No classifier is trained. Each drug gets its TRUE
ATC codes from RxClass (relaSource=ATC: the ingredient's own codes, not the
product-derived ATCPROD ones), truncated to level 1 (anatomical main group,
1 character) or level 2 (therapeutic subgroup, 3 characters). A pair yields
the SET of unordered class-pairs from its two drugs' codes (multi-label).

Statistics come from the TRAINING fold only: E2's training positives plus
E2's degree-matched training negatives (seed N.SEED, 1:1), as P2 trains on.
Sampled negatives whose fold under the setting is not "train" are dropped.
Before the 2026-11-21 sampler fix that filter removed ~30% of S0 negatives
(S0 val/test pairs); E2 now rejects them itself, so the filter is a guard and
its count, expected 0, is reported per cell (`sampled_negatives_dropped_not_train_fold`)
and as a total in Diagnostics. Under S1/S2 no held-out drug appears in a training pair
(asserted), so a test drug contributes nothing to the numbers that score it.
Under S0 test drugs are training drugs by design (S0 holds out PAIRS); the
held-out pairs themselves are excluded from training (asserted).

Per class-pair c, the fitted interaction rate is smoothed toward the training
prevalence p0 with M pseudo-pairs, fixed before any result was seen:
    rate(c) = (pos(c) + M * p0) / (n(c) + M),   M = 10
A test pair is scored by the MEAN rate over its class-pairs seen in training
(primary) and by the MAX (reported beside it). MEAN is primary because MAX
rewards a drug simply for carrying many ATC codes, and code count is itself a
proxy for how widely a drug is used, i.e. for degree. A pair none of whose
class-pairs was seen in training is an ABSTENTION.

Every row is scored on the harness's own test pairs (B.load_inputs: E2's
exhaustive test set, minus pairs with an unscorable drug), with B1 (degree
sum) and SETBIT (sum of the two endpoints' ECFP4 set-bit counts: the pair
version of P1's size-only control) on the SAME pairs, on the same line.
Intervals are the harness's clustered bootstrap (drugs resampled, pairs
weighted by endpoint multiplicity); the ATC-B1 comparison is the harness's
paired clustered bootstrap, as the preregistered decision rule uses.

Every baseline is recomputed on the pair set its own row scores. On a
`/covered` row that is the covered subset, NOT the full stratum. That is what
makes the paired delta valid -- both sides on identical pairs -- and it means
those B1/SETBIT/CLSDEG values are not the committed figures in
results/baselines_ci_v1.csv. The `/all` rows score the full stratum and are
expected to reproduce them. Every row says which it is, in `b1_source`,
decided by comparison with the committed file (read only), not by row type:
  committed   same pair count and B1 AUROC equal to 6 dp
  recomputed  a different pair set (the covered subset), so not comparable
  MISMATCH    same pair count, different value: a defect, never expected
The committed value and pair count sit beside it in the JSON. SETBIT and
CLSDEG are in no committed file; they are always this script's computation.

CLSDEG is the control B1 cannot be on S2. Held-out drugs have zero training
degree, so B1 is 0.5 there by construction and "clears B1" tests nothing. A
class-pair rate can still carry CLASS-LEVEL popularity to a held-out drug. So
each drug is scored by the mean training degree of the TRAINING drugs that
share each of its level-N codes (averaged over its codes), and a pair by the
sum: prescribing frequency at class resolution, no interaction labels used.
An ATC score that does not clear CLSDEG on S2 has learned which classes are
busy, not which classes interact.

Writes reports/atc_ceiling.{md,json}. Reads splits/v1 and the store; writes
neither, and nothing in results/.

    python scripts/atc_ceiling.py
"""

from __future__ import annotations

import csv
import json
import sys
import time
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ddi.data.labels import PRIMARY  # noqa: E402
from ddi.data.sources import rxnorm as X  # noqa: E402
from ddi.evalh import baselines as B  # noqa: E402
from ddi.evalh import metrics as M  # noqa: E402
from ddi.evalh import negatives as N  # noqa: E402
from ddi.evalh.splits import GROUPINGS, load  # noqa: E402

OUT = ROOT / "reports"
COMMITTED = ROOT / "results" / "baselines_ci_v1.csv"     # read only
LEVELS = {1: 1, 2: 3}               # ATC level -> code prefix length
SETTINGS = ("S0", "S1", "S2")
STRATA = ("full", "controlled")
SMOOTH_M = 10.0
SUPPORT = 50
N_BOOT = 1000
TOP_K = 20


# ------------------------------------------------------------- ATC codes

def _fetcher():
    from ddi.data.registry import default_registry
    return default_registry().f


def atc_level4(keys: list[str]) -> dict[str, set[str]]:
    """drug_key -> set of the ingredient's own ATC level-4 codes (RxClass)."""
    from sqlalchemy import select

    from ddi.data import store as S
    st = S.default_store()
    with st.engine.connect() as c:
        rows = c.execute(select(S.drugs.c.drug_key, S.drugs.c.rxcui,
                                S.drugs.c.ingredients)).all()
    rx = {r.drug_key: r.rxcui for r in rows}
    ingr = {r.drug_key: (json.loads(r.ingredients) if isinstance(r.ingredients, str)
                         else (r.ingredients or [])) for r in rows}
    f = _fetcher()

    def codes_for(rxcui: str | None) -> set[str]:
        if not rxcui:
            return set()
        r = f.get(f"{X.BASE}/rxclass/class/byRxcui.json?rxcui={rxcui}")
        infos = (r.json().get("rxclassDrugInfoList") or {}).get("rxclassDrugInfo") or []
        return {i["rxclassMinConceptItem"]["classId"] for i in infos
                if i.get("relaSource") == "ATC"}

    out = {}
    for k in keys:
        cs = codes_for(rx.get(k))
        if not cs and ingr.get(k):          # a mixture: union of its ingredients
            cs = set().union(*(codes_for(rx.get(i)) for i in ingr[k]))
        out[k] = cs
    return out


def class_names(codes: set[str]) -> dict[str, str]:
    f = _fetcher()
    out = {}
    for c in sorted(codes):
        r = f.get(f"{X.BASE}/rxclass/class/byId.json?classId={c}")
        lst = (r.json().get("rxclassMinConceptList") or {}).get("rxclassMinConcept") or []
        out[c] = lst[0]["className"] if lst else c
    return out


# --------------------------------------------------------- class-pair model

def pair_classes(ca: set[str], cb: set[str]) -> set[tuple[str, str]]:
    return {tuple(sorted(t)) for t in product(ca, cb)}


def fit(train_pairs: np.ndarray, train_y: np.ndarray, codes: list[set[str]]):
    pos, n = Counter(), Counter()
    for (a, b), y in zip(train_pairs, train_y):
        for cp in pair_classes(codes[a], codes[b]):
            n[cp] += 1
            pos[cp] += int(y)
    p0 = float(train_y.mean())
    rate = {cp: (pos[cp] + SMOOTH_M * p0) / (n[cp] + SMOOTH_M) for cp in n}
    return rate, n, pos, p0


def score(pairs: np.ndarray, codes: list[set[str]], rate: dict, n: Counter):
    mean = np.full(len(pairs), np.nan)
    mx = np.full(len(pairs), np.nan)
    supported = np.zeros(len(pairs), dtype=bool)        # >= SUPPORT train pairs
    no_atc = np.zeros(len(pairs), dtype=bool)
    for i, (a, b) in enumerate(pairs):
        if not codes[a] or not codes[b]:
            no_atc[i] = True
            continue
        seen = [rate[cp] for cp in pair_classes(codes[a], codes[b]) if cp in rate]
        if seen:
            mean[i], mx[i] = float(np.mean(seen)), float(np.max(seen))
            supported[i] = any(n[cp] >= SUPPORT for cp in pair_classes(codes[a], codes[b])
                               if cp in n)
    return mean, mx, supported, no_atc


# ------------------------------------------------- committed-vs-recomputed

def committed_b1(label: str, path: Path = COMMITTED) -> dict:
    """(setting, grouping, stratum) -> (B1 AUROC, n_pairs) from the committed file."""
    with path.open(encoding="utf-8") as fh:
        return {(r["setting"], r["grouping"], r["stratum"]): (float(r["auroc"]), int(r["n_pairs"]))
                for r in csv.DictReader(fh) if r["model"] == "B1" and r["label"] == label}


def annotate_b1(row: dict, committed: dict) -> None:
    """Set row['b1_source'] by comparison with the committed B1, never by row type."""
    key = (row["setting"], row["grouping"], row["stratum"].split("/")[0])
    if key not in committed:
        row.update(b1_source="not_in_committed", b1_committed_auroc=None,
                   b1_committed_n_pairs=None)
        return
    auc, n = committed[key]
    if row["n_pairs"] != n:
        src = "recomputed"
    elif abs(row["b1_auroc"] - auc) <= 1.5e-6:      # both sides rounded to 6 dp
        src = "committed"
    else:
        src = "MISMATCH"
    row.update(b1_source=src, b1_committed_auroc=auc, b1_committed_n_pairs=n)


# ---------------------------------------------------------------- measure

def _auc(y, s):
    return float(roc_auc_score(y, s)) if 0 < y.sum() < len(y) else float("nan")


def measure() -> dict:
    rec, _ = N.load_eval()
    bits = B.load_bits()
    rows, support, tops, diag = [], [], {}, {}
    level4 = None
    for grouping in GROUPINGS:
        split = load(grouping)
        keys = split.universe
        if level4 is None:
            level4 = atc_level4(keys)
        for setting in SETTINGS:
            t0 = time.time()
            inp = B.load_inputs(split, rec, bits, setting, PRIMARY, "test")
            idx = {k: i for i, k in enumerate(inp.drug_keys)}
            pairs, y = inp.pairs, inp.y
            b1 = B.b1_degree(inp)
            setbit = inp.fps.sum(axis=1).astype(float)
            sb = setbit[pairs[:, 0]] + setbit[pairs[:, 1]]

            # training fold: positives + E2's degree-matched negatives, scorable only
            scor = inp.scorable
            sampled = N.sample_train_negatives(split, rec, PRIMARY, setting=setting,
                                               seed=N.SEED)["negatives"]
            # Only pairs whose fold under THIS setting is "train" may enter the
            # statistics. E2 enforces this itself since the 2026-11-21 fix;
            # the filter stays as a guard and its count (expected 0) is reported.
            in_train = [p for p in sampled if split.pair_fold(setting, p[0], p[1]) == "train"]
            dropped_not_train = len(sampled) - len(in_train)
            neg = [p for p in in_train if scor[idx[p[0]]] and scor[idx[p[1]]]]
            tn = np.array([(idx[a], idx[b]) for a, b in neg], dtype=np.int32).reshape(-1, 2)
            tp = inp.train_pairs
            train_pairs = np.vstack([tp, tn])
            train_y = np.r_[np.ones(len(tp)), np.zeros(len(tn))]

            # leakage guards
            if setting in ("S1", "S2"):
                held = np.zeros(len(keys), dtype=bool)
                held[inp.held_out_drugs()] = True
                assert not held[train_pairs].any(), "held-out drug in a training pair"
            test_set = {tuple(sorted(p)) for p in map(tuple, pairs.tolist())}
            assert not test_set & {tuple(sorted(p)) for p in map(tuple, train_pairs.tolist())}, \
                "a test pair is in the training statistics"

            masks = B.strata(inp)
            for level, plen in LEVELS.items():
                codes = [{c[:plen] for c in level4.get(k, set())} for k in inp.drug_keys]
                rate, n, pos, p0 = fit(train_pairs, train_y, codes)
                # CLSDEG: class-level training degree, training drugs only
                by_code = defaultdict(list)
                for t in inp.train_drugs:
                    for c in codes[t]:
                        by_code[c].append(inp.degree_train[t])
                code_deg = {c: float(np.mean(v)) for c, v in by_code.items()}
                drug_cd = np.array([np.mean([code_deg[c] for c in cs if c in code_deg])
                                    if any(c in code_deg for c in cs) else 0.0
                                    for cs in codes])
                cd = drug_cd[pairs[:, 0]] + drug_cd[pairs[:, 1]]
                mean, mx, supported, no_atc = score(pairs, codes, rate, n)
                covered = ~np.isnan(mean)

                all_cp = set()
                for a, b in pairs:
                    all_cp |= pair_classes(codes[a], codes[b])
                support.append({
                    "grouping": grouping, "setting": setting, "level": level,
                    "distinct_class_pairs_train": len(n),
                    "distinct_class_pairs_test": len(all_cp),
                    "class_pairs_with_ge50_train": sum(1 for v in n.values() if v >= SUPPORT),
                    "test_pairs": int(len(pairs)),
                    "frac_test_covered": round(float(covered.mean()), 4),
                    "frac_test_abstain": round(float(1 - covered.mean()), 4),
                    "frac_test_abstain_no_atc": round(float(no_atc.mean()), 4),
                    "frac_test_with_ge50_class_pair": round(float(supported.mean()), 4),
                    "frac_test_positives_covered": round(float(covered[y == 1].mean()), 4),
                    "train_pairs": int(len(train_y)), "train_prevalence": round(p0, 4),
                    "sampled_negatives_dropped_not_train_fold": dropped_not_train})

                for stratum in STRATA:
                    m = masks[stratum] & covered
                    if m.sum() < 50 or y[m].min() == y[m].max():
                        continue
                    ym, pm = y[m], pairs[m]
                    ids = np.unique(pm)
                    b1a, sba, cda = _auc(ym, b1[m]), _auc(ym, sb[m]), _auc(ym, cd[m])
                    for agg, s in (("mean", mean), ("max", mx)):
                        lo, hi, nd = M.clustered_bootstrap(ym, s[m], pm, ids, "auroc",
                                                           n_boot=N_BOOT, seed=0)
                        row = {"model": f"ATC-L{level}-{agg}", "setting": setting,
                               "grouping": grouping, "stratum": f"{stratum}/covered",
                               "n_pairs": int(m.sum()), "n_positive": int(ym.sum()),
                               "prevalence": round(float(ym.mean()), 6),
                               "auroc": round(_auc(ym, s[m]), 6), "auroc_lo": round(lo, 6),
                               "auroc_hi": round(hi, 6), "b1_auroc": round(b1a, 6),
                               "setbit_auroc": round(sba, 6), "clsdeg_auroc": round(cda, 6),
                               "n_drugs_effective": nd,
                               "abstention_rate": round(float(1 - covered[masks[stratum]].mean()), 4)}
                        if agg == "mean":
                            for base, bs in (("B1", b1[m]), ("CLSDEG", cd[m])):
                                d = M.paired_clustered_bootstrap(ym, s[m], bs, pm, ids,
                                                                 "auroc", n_boot=N_BOOT, seed=0)
                                row[f"delta_vs_{base}"] = round(d["observed_delta"], 6)
                                row[f"delta_vs_{base}_lo"] = round(d["lo"], 6)
                                row[f"delta_vs_{base}_hi"] = round(d["hi"], 6)
                        rows.append(row)
                    # all pairs, abstentions scored at the training prior (point only)
                    full = masks[stratum]
                    filled = np.where(covered, mean, p0)
                    rows.append({"model": f"ATC-L{level}-mean", "setting": setting,
                                 "grouping": grouping, "stratum": f"{stratum}/all",
                                 "n_pairs": int(full.sum()), "n_positive": int(y[full].sum()),
                                 "prevalence": round(float(y[full].mean()), 6),
                                 "auroc": round(_auc(y[full], filled[full]), 6),
                                 "auroc_lo": None, "auroc_hi": None,
                                 "b1_auroc": round(_auc(y[full], b1[full]), 6),
                                 "setbit_auroc": round(_auc(y[full], sb[full]), 6),
                                 "clsdeg_auroc": round(_auc(y[full], cd[full]), 6),
                                 "n_drugs_effective": int(len(np.unique(pairs[full]))),
                                 "abstention_rate": round(float(1 - covered[full].mean()), 4)})

                # diagnostics on the primary setting
                if setting == "S1" and grouping == "butina":
                    ranked = sorted(((r, cp) for cp, r in rate.items() if n[cp] >= SUPPORT),
                                    reverse=True)
                    tops[level] = [{"class_pair": list(cp), "rate": round(r, 4),
                                    "train_pairs": n[cp], "train_positives": pos[cp]}
                                   for r, cp in ranked[:TOP_K]]
                    tops[f"{level}_bottom"] = [{"class_pair": list(cp), "rate": round(r, 4),
                                                "train_pairs": n[cp],
                                                "train_positives": pos[cp]}
                                               for r, cp in ranked[-10:]]
                    ncodes = np.array([len(c) for c in codes])
                    tr = inp.train_drugs
                    rho = spearmanr(ncodes[tr], inp.degree_train[tr]).correlation
                    diag[f"L{level}_spearman_codecount_vs_train_degree"] = round(float(rho), 4)
            print(f"{grouping} {setting}: {len(pairs):,} test pairs, "
                  f"{time.time() - t0:.0f}s", flush=True)
    committed = committed_b1(PRIMARY)
    for row in rows:
        annotate_b1(row, committed)
    codes_used = {c for t in tops.values() for row in t for c in row["class_pair"]}
    diag["drugs_with_atc"] = sum(1 for v in level4.values() if v)
    diag["drugs_total"] = len(level4)
    diag["sampled_negatives_dropped_not_train_fold_total"] = sum(
        s["sampled_negatives_dropped_not_train_fold"] for s in support)
    diag["b1_source_counts"] = dict(Counter(r["b1_source"] for r in rows))
    return {"rows": rows, "support": support, "top_class_pairs": tops,
            "class_names": class_names(codes_used), "diagnostics": diag,
            "smoothing_m": SMOOTH_M, "support_threshold": SUPPORT, "n_boot": N_BOOT,
            "label": PRIMARY}


# ----------------------------------------------------------------- render

def _f(v, fmt="{:.3f}"):
    return "-" if v is None or (isinstance(v, float) and np.isnan(v)) else fmt.format(v)


def render(r: dict) -> str:
    L = ["# ATC class-pair ceiling — true ATC codes, no classifier", "",
         f"Label {r['label']}. Class-pair rates fit on the TRAINING fold only (E2 positives + "
         f"degree-matched negatives), smoothed with M={r['smoothing_m']:.0f} pseudo-pairs. "
         "Scored on the harness's test pairs with B1 (degree sum) and SETBIT (endpoint "
         "ECFP4 set-bit sum) and CLSDEG (class-level training degree: the degree control "
         "that still works on S2, where B1 is 0.5 by construction) on the SAME pairs. CIs: clustered bootstrap, "
         f"{r['n_boot']} resamples, drugs resampled. Δ = paired clustered bootstrap of "
         "ATC-mean minus the baseline. `covered` = pairs with at least one class-pair "
         "seen in training; the rest abstain (rate in the abstain column). "
         "`all` scores abstentions at the training prior (point estimate only). "
         "**Baselines are recomputed on the pair set each row scores.** On a `/covered` "
         "row B1, SETBIT and CLSDEG cover the covered subset only -- required for the "
         "paired Δ to compare like with like, and therefore NOT the committed values in "
         "results/baselines_ci_v1.csv. That is correct, not a defect: a paired bootstrap "
         "needs both sides on identical pairs. The `B1 src` column says which each row is, "
         "decided by comparing pair count and B1 AUROC (6 dp) with the committed file: "
         "`committed` = matches results/baselines_ci_v1.csv; `recomputed` = B1 on this "
         "row's filtered (covered) subset, so it differs from the committed value by "
         "design; `MISMATCH` = same pairs, different value (a defect; none expected). "
         "SETBIT and CLSDEG are in no committed file and are always computed here. "
         "**Reproducibility bound:** two re-runs of this measurement on 2026-11-22 each "
         "reproduced every value of the run before except a few (eight, then three), each "
         "differing by exactly 0.000001 in the sixth decimal (floating-point "
         "nondeterminism), so exact reproduction is not claimed beyond ±0.000001.", "",
         "```",
         f"{'model':13} {'set':3} {'group':7} {'stratum':17} {'nPairs':>7} {'prev':>5} "
         f"{'AUROC':>6} {'95% CI':>15} {'B1':>6} {'B1 src':>10} {'SETBIT':>6} {'CLSDEG':>6} "
         f"{'Δ vs B1 [95% CI]':>24} {'Δ vs CLSDEG [95% CI]':>24} {'abstain':>7} {'nDrug':>5}"]
    for x in r["rows"]:
        ci = (f"[{x['auroc_lo']:.3f},{x['auroc_hi']:.3f}]"
              if x.get("auroc_lo") is not None else "-")
        d = (f"{x['delta_vs_B1']:+.3f} [{x['delta_vs_B1_lo']:+.3f},{x['delta_vs_B1_hi']:+.3f}]"
             if "delta_vs_B1" in x else "-")
        dc = (f"{x['delta_vs_CLSDEG']:+.3f} [{x['delta_vs_CLSDEG_lo']:+.3f},"
              f"{x['delta_vs_CLSDEG_hi']:+.3f}]" if "delta_vs_CLSDEG" in x else "-")
        L.append(f"{x['model']:13} {x['setting']:3} {x['grouping']:7} {x['stratum']:17} "
                 f"{x['n_pairs']:7d} {x['prevalence']:5.3f} {_f(x['auroc']):>6} {ci:>15} "
                 f"{_f(x['b1_auroc']):>6} {x['b1_source']:>10} {_f(x['setbit_auroc']):>6} "
                 f"{_f(x.get('clsdeg_auroc')):>6} {d:>24} {dc:>24} "
                 f"{x['abstention_rate']:7.3f} {x['n_drugs_effective']:5d}")
    L += ["```", "", "## Support", "",
          "| group | set | level | class-pairs (train) | with ≥50 train pairs | "
          "test covered | abstain | of which no ATC | test pairs with a ≥50 class-pair | "
          "positives covered |", "|---|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for s in r["support"]:
        L.append(f"| {s['grouping']} | {s['setting']} | L{s['level']} | "
                 f"{s['distinct_class_pairs_train']:,} | {s['class_pairs_with_ge50_train']:,} | "
                 f"{s['frac_test_covered']:.1%} | {s['frac_test_abstain']:.1%} | "
                 f"{s['frac_test_abstain_no_atc']:.1%} | "
                 f"{s['frac_test_with_ge50_class_pair']:.1%} | "
                 f"{s['frac_test_positives_covered']:.1%} |")
    names = r["class_names"]
    for level in (1, 2):
        for key, title in ((level, "highest"), (f"{level}_bottom", "lowest")):
            rows = r["top_class_pairs"].get(key) or r["top_class_pairs"].get(str(key)) or []
            L += ["", f"## Level {level}: {title} fitted interaction rates "
                  f"(S1 butina training fold, ≥{r['support_threshold']} training pairs)", "",
                  "| class pair | rate | train pairs | train positives |",
                  "|---|---:|---:|---:|"]
            for t in rows:
                a, b = t["class_pair"]
                L.append(f"| {a} {names.get(a, '')} × {b} {names.get(b, '')} | "
                         f"{t['rate']:.3f} | {t['train_pairs']:,} | {t['train_positives']:,} |")
    L += ["", "## Diagnostics", ""]
    L += [f"- {k}: {v}" for k, v in r["diagnostics"].items()]
    return "\n".join(L) + "\n"


def main() -> None:
    r = measure()
    OUT.mkdir(exist_ok=True)
    (OUT / "atc_ceiling.json").write_text(json.dumps(r, indent=2), encoding="utf-8")
    (OUT / "atc_ceiling.md").write_text(render(r), encoding="utf-8")
    # The table contains "Δ"; a Windows console defaults to cp1252 and would
    # raise after both files are written, failing `make` on a complete run.
    sys.stdout.reconfigure(encoding="utf-8")
    print(render(r))


if __name__ == "__main__":
    main()
