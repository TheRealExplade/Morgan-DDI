"""The paper's centre table: three groupings, same pairs, same splits, same bootstrap.

    B2      similarity transfer     structural grouping
    ATC-L1  class-pair rate         therapeutic grouping (anatomical main group)
    ATC-L2  class-pair rate         therapeutic grouping (therapeutic subgroup)
    R2      mechanistic rules       CYP / transporter grouping

Nothing new is fitted. B2 is the harness's own (baselines.b2_similarity_transfer);
the ATC scores are scripts/atc_ceiling.py's, fit on the training fold only;
R2 is the shipped rule base over retrieved FDA properties.

Every scorer row is on the harness's FULL test pairs (B.load_inputs), so B2,
ATC, B1, class-degree and set-bit see identical pairs. ATC abstentions are
scored at the training prior; atc_ceiling.md has the covered-only figures.
Intervals: harness clustered bootstrap (drugs resampled, pairs weighted by
endpoint multiplicity), 1000 resamples, seed 0; Δ is the harness's paired
clustered bootstrap.

CONTROLS on every row:
  B1      degree sum on training pairs. 0.500 ON S2 BY CONSTRUCTION: held-out
          drugs have zero training degree, so a gain over B1 on S2 is
          uninterpretable as evidence against popularity.
  CLSDEG  class-level training degree (level-2 ATC; no interaction labels) —
          the popularity control that still works on S2.
  SETBIT  endpoint ECFP4 set-bit sum — molecular size, no chemistry.

R2 IS NOT GIVEN AN AUROC. It emits a claim only when both drugs carry
retrieved properties, and "no rule fired" is not a negative (invariant 2:
no record never means absence). An AUROC would score every abstention as
"no interaction". On the same test pairs R2 instead gets its reach and a
degree-stratified lift: the Mantel-Haenszel odds ratio of "documented" for
fired vs not-fired pairs among pairs whose drugs are both characterised,
stratified by deciles of B1 (S0/S1) or of CLSDEG (S2, where B1 is
constant), with the same drug-clustered bootstrap. An odds ratio above 1
WITHIN degree strata is signal that popularity does not explain.

Writes reports/group_routes_table.{md,json}. Reads only.
"""

from __future__ import annotations

import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import atc_ceiling as A  # noqa: E402

from ddi.data.labels import PRIMARY  # noqa: E402
from ddi.data.intended import load_intended  # noqa: E402
from ddi.evalh import baselines as B  # noqa: E402
from ddi.evalh import metrics as M  # noqa: E402
from ddi.evalh import negatives as N  # noqa: E402
from ddi.evalh.splits import GROUPINGS, load  # noqa: E402
from ddi.reasoning.engine import fire, load_templates  # noqa: E402
from ddi.reasoning.reach import universe  # noqa: E402
from ddi.report.reconcile import intended_for  # noqa: E402

OUT = ROOT / "reports"
SETTINGS = ("S0", "S1", "S2")
STRATA = ("controlled", "full")
N_BOOT = 1000
N_STRAT = 10


def _auc(y, s):
    return float(roc_auc_score(y, s)) if 0 < y.sum() < len(y) else float("nan")


def _deciles(x: np.ndarray) -> np.ndarray:
    """Rank-based deciles; ties share a bin."""
    if np.all(x == x[0]):
        return np.zeros(len(x), dtype=int)
    q = np.quantile(x, np.linspace(0, 1, N_STRAT + 1)[1:-1])
    return np.searchsorted(q, x, side="right")


def _mh_or(y, fired, strat, w):
    num = den = 0.0
    for s in np.unique(strat):
        m = strat == s
        n = w[m].sum()
        if n == 0:
            continue
        a = w[m & fired & (y == 1)].sum()
        b = w[m & fired & (y == 0)].sum()
        c = w[m & ~fired & (y == 1)].sum()
        d = w[m & ~fired & (y == 0)].sum()
        num += a * d / n
        den += b * c / n
    return num / den if den > 0 else float("nan")


def mh_with_ci(y, fired, strat, pairs, seed=0):
    ids = np.unique(pairs)
    pos = {int(d): i for i, d in enumerate(ids)}
    a = np.fromiter((pos[int(x)] for x in pairs[:, 0]), int, len(pairs))
    b = np.fromiter((pos[int(x)] for x in pairs[:, 1]), int, len(pairs))
    obs = _mh_or(y, fired, strat, np.ones(len(y)))
    rng = np.random.default_rng(seed)
    stats = []
    for _ in range(N_BOOT):
        mult = np.bincount(rng.integers(0, len(ids), len(ids)), minlength=len(ids))
        w = (mult[a] * mult[b]).astype(float)
        v = _mh_or(y, fired, strat, w)
        if np.isfinite(v):
            stats.append(v)
    lo, hi = (np.quantile(stats, [0.025, 0.975]) if len(stats) >= N_BOOT // 4
              else (float("nan"), float("nan")))
    return float(obs), float(lo), float(hi), len(ids)


def measure() -> dict:
    rec, _ = N.load_eval()
    bits = B.load_bits()
    u = universe()
    characterised = set(u["characterised"])
    props = u["props"]
    templates = [t for t in load_templates() if t.can_fire]
    intended = load_intended()
    rows, r2rows = [], []
    level4 = None
    for grouping in GROUPINGS:
        split = load(grouping)
        if level4 is None:
            level4 = A.atc_level4(split.universe)
        for setting in SETTINGS:
            t0 = time.time()
            inp = B.load_inputs(split, rec, bits, setting, PRIMARY, "test")
            keys = inp.drug_keys
            idx = {k: i for i, k in enumerate(keys)}
            pairs, y = inp.pairs, inp.y
            b1 = B.b1_degree(inp)
            setbit = inp.fps.sum(axis=1).astype(float)
            sb = setbit[pairs[:, 0]] + setbit[pairs[:, 1]]
            an, asim, sec, secs = B.nearest_two_train_analogues(inp)
            b2 = B.b2_similarity_transfer(inp, an, asim, sec, secs)

            # training fold for the ATC statistics (fold-checked: see atc_ceiling)
            sampled = N.sample_train_negatives(split, rec, PRIMARY, setting=setting,
                                               seed=N.SEED)["negatives"]
            neg = [p for p in sampled if split.pair_fold(setting, p[0], p[1]) == "train"
                   and inp.scorable[idx[p[0]]] and inp.scorable[idx[p[1]]]]
            tn = np.array([(idx[a], idx[b]) for a, b in neg], dtype=np.int32).reshape(-1, 2)
            train_pairs = np.vstack([inp.train_pairs, tn])
            train_y = np.r_[np.ones(len(inp.train_pairs)), np.zeros(len(tn))]

            scores, cls = {"B2": b2}, {}
            for level, plen in A.LEVELS.items():
                codes = [{c[:plen] for c in level4.get(k, set())} for k in keys]
                rate, n, _pos, p0 = A.fit(train_pairs, train_y, codes)
                mean, _mx, _s, _na = A.score(pairs, codes, rate, n)
                scores[f"ATC-L{level}"] = np.where(np.isnan(mean), p0, mean)
                by_code = defaultdict(list)
                for t in inp.train_drugs:
                    for c in codes[t]:
                        by_code[c].append(inp.degree_train[t])
                cdeg = {c: float(np.mean(v)) for c, v in by_code.items()}
                dcd = np.array([np.mean([cdeg[c] for c in cs if c in cdeg])
                                if any(c in cdeg for c in cs) else 0.0 for cs in codes])
                cls[level] = dcd[pairs[:, 0]] + dcd[pairs[:, 1]]
            clsdeg = cls[2]

            masks = B.strata(inp)
            for stratum in STRATA:
                m = masks[stratum]
                ym, pm = y[m], pairs[m]
                ids = np.unique(pm)
                ctrl = {"b1": _auc(ym, b1[m]), "clsdeg": _auc(ym, clsdeg[m]),
                        "setbit": _auc(ym, sb[m])}
                for route, s in scores.items():
                    lo, hi, nd = M.clustered_bootstrap(ym, s[m], pm, ids, "auroc",
                                                       n_boot=N_BOOT, seed=0)
                    row = {"route": route, "grouping": grouping, "setting": setting,
                           "stratum": stratum, "n_pairs": int(m.sum()),
                           "prevalence": round(float(ym.mean()), 6),
                           "auroc": round(_auc(ym, s[m]), 6), "auroc_lo": round(lo, 6),
                           "auroc_hi": round(hi, 6), "n_drugs": nd,
                           **{k: round(v, 6) for k, v in ctrl.items()}}
                    constant = np.all(s[m] == s[m][0])
                    for base, bs in (("B1", b1[m]), ("CLSDEG", clsdeg[m])):
                        if constant or np.all(bs == bs[0]):
                            # a constant scorer has AUROC 0.5 exactly; the
                            # paired interval would be degenerate, not informative
                            row[f"d_{base}"] = None
                            continue
                        d = M.paired_clustered_bootstrap(ym, s[m], bs, pm, ids, "auroc",
                                                         n_boot=N_BOOT, seed=0)
                        row[f"d_{base}"] = [round(d["observed_delta"], 6),
                                            round(d["lo"], 6), round(d["hi"], 6)]
                    rows.append(row)

                # R2 on the same test pairs: reach and degree-stratified lift
                both = np.array([keys[a] in characterised and keys[b] in characterised
                                 for a, b in pm])
                fired = np.zeros(len(pm), dtype=bool)
                for i in np.flatnonzero(both):
                    ka, kb = keys[pm[i, 0]], keys[pm[i, 1]]
                    found = fire(props[ka], props[kb], templates=templates)
                    fired[i] = any(intended_for(f, intended) is None for f in found)
                strat_src = clsdeg[m] if setting == "S2" else b1[m]
                r2 = {"grouping": grouping, "setting": setting, "stratum": stratum,
                      "n_pairs": int(m.sum()), "both_characterised": int(both.sum()),
                      "fired": int(fired.sum()),
                      "stratified_by": "CLSDEG deciles" if setting == "S2" else "B1 deciles",
                      "prev_both": round(float(ym[both].mean()), 6) if both.any() else None,
                      "prev_fired": round(float(ym[fired].mean()), 6) if fired.any() else None,
                      "prev_not_fired": (round(float(ym[both & ~fired].mean()), 6)
                                         if (both & ~fired).any() else None),
                      **{k: round(v, 6) for k, v in ctrl.items()}}
                if fired.any() and (both & ~fired).any():
                    sub = both
                    st = _deciles(strat_src[sub])
                    o, lo, hi, nd = mh_with_ci(ym[sub], fired[sub], st, pm[sub])
                    r2.update({"mh_or": round(o, 4), "mh_or_lo": round(lo, 4),
                               "mh_or_hi": round(hi, 4), "n_drugs": nd,
                               "b1_auroc_on_both": round(_auc(ym[sub], b1[m][sub]), 6),
                               "clsdeg_auroc_on_both": round(_auc(ym[sub], clsdeg[m][sub]), 6),
                               "setbit_auroc_on_both": round(_auc(ym[sub], sb[m][sub]), 6)})
                r2rows.append(r2)
            print(f"{grouping} {setting}: {len(pairs):,} pairs, {time.time() - t0:.0f}s",
                  flush=True)
    reach = json.loads((OUT / "r2_reach.json").read_text(encoding="utf-8"))
    return {"rows": rows, "r2": r2rows, "reach": reach, "n_boot": N_BOOT, "label": PRIMARY}


# ----------------------------------------------------------------- render

def _ci(lo, hi):
    return f"[{lo:.3f}, {hi:.3f}]"


def _d(v):
    return "—" if v is None else f"{v[0]:+.3f} {_ci(v[1], v[2])}"


def _beyond(row) -> str:
    """Beyond popularity, per the lead's comparator decision (DECISIONS
    2026-11-21): S0 against B1 (both drugs are training drugs, so B1 is the
    degree control); S1 against B1 and CLSDEG; S2 against CLSDEG (B1 is 0.500
    by construction)."""
    dc, db = row.get("d_CLSDEG"), row.get("d_B1")
    beats_c = dc is not None and dc[1] > 0
    beats_b = db is not None and db[1] > 0
    if row["setting"] == "S0":
        return "**yes**" if beats_b else "no"
    if row["setting"] == "S2":
        return "**yes**" if beats_c else "no"
    return "**yes**" if beats_c and beats_b else "no"


def render(r: dict) -> str:
    reach = r["reach"]
    pb = reach["path_b_undocumented_ddinter_covers_both"]
    pu = reach["path_b_undocumented_ddinter_does_not_cover_both"]
    pa = reach["path_a_documented"]
    conc = reach["documented_ddinter_actions_where_risk_rule_fires"]
    base_met = reach["documented_ddinter_action_base_rate"].get("metabolism", 0)
    L = ["# Three groupings, one table", "",
         f"Label {r['label']}. Harness test pairs, splits/v1, clustered bootstrap "
         f"({r['n_boot']} resamples, drugs resampled; Δ paired). Every scorer row shares its "
         "pairs with its controls. **B1 is 0.500 on S2 by construction** (held-out drugs have "
         "no training degree), so on S2 only CLSDEG can separate signal from popularity. "
         "*Beyond popularity* = the paired interval clears CLSDEG, and B1 too wherever B1 is "
         "defined.", "",
         "## Primary: controlled stratum, butina", "",
         "| setting | route | grouping kind | AUROC [95% CI] | B1 | CLSDEG | SETBIT | "
         "Δ vs B1 | Δ vs CLSDEG | beyond popularity? |",
         "|---|---|---|---|---:|---:|---:|---|---|---|"]
    kind = {"B2": "structural", "ATC-L1": "therapeutic (L1)", "ATC-L2": "therapeutic (L2)"}
    r2 = {(x["grouping"], x["setting"], x["stratum"]): x for x in r["r2"]}

    def r2_line(g, s, st):
        x = r2[(g, s, st)]
        if "mh_or" not in x:
            return (f"| {s} | R2 | mechanistic | no AUROC (see below) | {x['b1']:.3f} | "
                    f"{x['clsdeg']:.3f} | {x['setbit']:.3f} | — | — | "
                    f"fires on {x['fired']} pairs: too few to stratify |")
        flag = "**yes**" if x["mh_or_lo"] > 1 else "no"
        return (f"| {s} | R2 | mechanistic | no AUROC — fires on {x['fired']:,} of "
                f"{x['both_characterised']:,} characterised pairs; degree-stratified OR "
                f"{x['mh_or']:.2f} {_ci(x['mh_or_lo'], x['mh_or_hi'])} | {x['b1']:.3f} | "
                f"{x['clsdeg']:.3f} | {x['setbit']:.3f} | (stratified by "
                f"{x['stratified_by']}) | — | {flag} |")

    for s in SETTINGS:
        for row in r["rows"]:
            if (row["grouping"], row["setting"], row["stratum"]) == ("butina", s, "controlled"):
                L.append(f"| {s} | {row['route']} | {kind[row['route']]} | "
                         f"{row['auroc']:.3f} {_ci(row['auroc_lo'], row['auroc_hi'])} | "
                         f"{row['b1']:.3f} | {row['clsdeg']:.3f} | {row['setbit']:.3f} | "
                         f"{_d(row['d_B1'])} | {_d(row['d_CLSDEG'])} | {_beyond(row)} |")
        L.append(r2_line("butina", s, "controlled"))
    L += ["", "## Why R2 has no AUROC", "",
          "R2 is a rule system, not a scorer. It makes a claim only when both drugs carry "
          "retrieved properties, and its silence is not a negative: \"no rule fired\" means "
          "no mechanistic route was identified from the properties available, never \"no "
          "interaction\" (invariant 2). An AUROC would have to score every abstention as a "
          "negative, which is exactly the reading the system forbids. On the same test pairs "
          "it is reported instead by reach (pairs where both drugs are characterised, pairs "
          "where a risk rule fires) and by a **degree-stratified odds ratio**: among "
          "characterised pairs, the Mantel-Haenszel odds of being documented when a rule fires "
          "versus when it does not, within deciles of B1 (or CLSDEG on S2). An OR above 1 "
          "inside degree strata is signal that prescribing frequency does not explain.", "",
          "R2's reach and concordance on the full characterised universe (reports/r2_reach.md, "
          "reports/r2_ddinter_concordance.md):", "",
          f"- Path B (undocumented) risk findings: {pb['pairs_with_risk_finding']:,} of "
          f"{pb['pairs']:,} DDInter-covered pairs and {pu['pairs_with_risk_finding']:,} of "
          f"{pu['pairs']:,} uncovered; Path A: {pa['pairs_with_risk_finding']:,} of "
          f"{pa['pairs']:,} documented pairs.",
          "- DDInter labels the pair 'metabolism' where R-007 fires: "
          f"{conc['R-007']['actions']['metabolism']['share']:.1%}; R-008: "
          f"{conc['R-008']['actions']['metabolism']['share']:.1%}; base rate {base_met:.1%}. "
          "Overlap with DDInter's labels, not accuracy; those labels are not a mechanism gold "
          "standard.", "",
          "## All rows", "",
          "| grouping | setting | stratum | route | n pairs | prev | AUROC [95% CI] | B1 | "
          "CLSDEG | SETBIT | Δ vs B1 | Δ vs CLSDEG | beyond popularity? |",
          "|---|---|---|---|---:|---:|---|---:|---:|---:|---|---|---|"]
    for row in r["rows"]:
        L.append(f"| {row['grouping']} | {row['setting']} | {row['stratum']} | {row['route']} | "
                 f"{row['n_pairs']:,} | {row['prevalence']:.3f} | "
                 f"{row['auroc']:.3f} {_ci(row['auroc_lo'], row['auroc_hi'])} | "
                 f"{row['b1']:.3f} | {row['clsdeg']:.3f} | {row['setbit']:.3f} | "
                 f"{_d(row['d_B1'])} | {_d(row['d_CLSDEG'])} | {_beyond(row)} |")
    L += ["", "## R2 on the harness test pairs, all rows", "",
          "| grouping | setting | stratum | n pairs | both characterised | fired | "
          "prev (characterised) | prev (fired) | prev (not fired) | stratified OR [95% CI] | "
          "B1 / CLSDEG / SETBIT AUROC on characterised pairs |",
          "|---|---|---|---:|---:|---:|---:|---:|---:|---|---|"]
    for x in r["r2"]:
        orr = (f"{x['mh_or']:.2f} {_ci(x['mh_or_lo'], x['mh_or_hi'])}" if "mh_or" in x else "—")
        ctl = (f"{x['b1_auroc_on_both']:.3f} / {x['clsdeg_auroc_on_both']:.3f} / "
               f"{x['setbit_auroc_on_both']:.3f}" if "mh_or" in x else "—")
        f3 = lambda v: "—" if v is None else f"{v:.3f}"  # noqa: E731
        L.append(f"| {x['grouping']} | {x['setting']} | {x['stratum']} | {x['n_pairs']:,} | "
                 f"{x['both_characterised']:,} | {x['fired']:,} | {f3(x['prev_both'])} | "
                 f"{f3(x['prev_fired'])} | {f3(x['prev_not_fired'])} | {orr} | {ctl} |")
    L += ["", "S0 is the primary setting and S1/S2 are pre-stated secondaries (lead's "
          "decision, 2026-11-21). Comparators: B1 and SETBIT everywhere, CLSDEG on S1/S2; "
          "CLSDEG is still printed on S0 for reference but not used for its verdict. SETBIT "
          "is a point AUROC on the line (no paired Δ). B2 is non-zero on S0 through the "
          "second-best-analogue fallback in baselines.py. R2 is not fitted on any fold (its "
          "premises are external FDA tables), so its S0/S1/S2 rows differ only in which test "
          "pairs they cover; its odds ratios rest on few fired pairs (6–131 in controlled "
          "strata) and their intervals are correspondingly wide. ATC abstentions are scored "
          "at the training prior here so every route shares pairs; covered-only ATC figures "
          "are in reports/atc_ceiling.md. CLSDEG is level-2 class degree throughout (the "
          "stronger of the two levels); ATC-L1 against its own level is in atc_ceiling.md."]
    return "\n".join(L) + "\n"


def main() -> None:
    if "--render" in sys.argv:          # re-render the saved measurement, no recompute
        r = json.loads((OUT / "group_routes_table.json").read_text(encoding="utf-8"))
        (OUT / "group_routes_table.md").write_text(render(r), encoding="utf-8")
        return
    r = measure()
    OUT.mkdir(exist_ok=True)
    (OUT / "group_routes_table.json").write_text(json.dumps(r, indent=2), encoding="utf-8")
    (OUT / "group_routes_table.md").write_text(render(r), encoding="utf-8")
    print(render(r)[:6000])


if __name__ == "__main__":
    main()
