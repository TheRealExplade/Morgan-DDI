"""P2 x R2 on the undocumented pairs between characterised drugs.

Population: the 12,670 unordered pairs of D3-characterised drugs with no
documented DDInter record (ddi.reasoning.reach.universe(), both path_b
populations). This is the population the project's claim now targets.

P2: run 1's saved S0 models (seed 0, both groupings), reloaded, never
retrained (ddi.evalh.final._load_model). The operating threshold is chosen ON
S0 VALIDATION ONLY, with the harness's rule (metrics.threshold_from_validation,
F1-maximising) applied to the calibrated probabilities of the S0 val fold.
Test is never read.

R2: the headline is RISK findings from the active rules (R-004, R-007,
R-008) -- a pair counts when at least one finding is not annotated as an
intended co-administration effect -- because a risk finding is what the system
claims. That is reports/r2_reach.md's definition (1,126 on this population).
The any-finding count (risk + intended effect, 1,127) is reported beside it so
the two figures reconcile, and intended-effect findings are flagged in the
listing. Every count in the report names which definition it uses.

Pairs P2 cannot score (a drug outside the split universe, or with no
fingerprint) are counted, never dropped. Because the S0 sampler drew some of
these pairs as TRAINING negatives that P2 saw labelled 0, every count is also
broken down by the pair's S0 fold.

Writes reports/p2_r2_overlap.{md,json}. Reads only.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ddi.data.intended import load_intended  # noqa: E402
from ddi.data.labels import PRIMARY  # noqa: E402
from ddi.evalh import final as F  # noqa: E402
from ddi.evalh import metrics as M  # noqa: E402
from ddi.evalh import negatives as N  # noqa: E402
from ddi.evalh.runner import Data  # noqa: E402
from ddi.models import domain as DOM  # noqa: E402
from ddi.reasoning.engine import fire, load_templates  # noqa: E402
from ddi.reasoning.reach import universe  # noqa: E402
from ddi.report.reconcile import intended_for  # noqa: E402

OUT = ROOT / "reports"
SEED = 0
TRAIN_SETTING = "S0"


def measure() -> dict:
    u = universe()
    pops = u["populations"]
    pairs = (pops["path_b_undocumented_ddinter_covers_both"]
             + pops["path_b_undocumented_ddinter_does_not_cover_both"])
    names, props = u["names"], u["props"]
    templates = [t for t in load_templates() if t.can_fire]
    intended = load_intended()

    # R2 on every pair: does any active rule fire, and what does it say
    r2 = {}
    for a, b in pairs:
        found = fire(props[a], props[b], templates=templates)
        if found:
            r2[(a, b)] = [{"rule": f.rule_id, "perpetrator": names.get(f.perpetrator),
                           "victim": names.get(f.victim),
                           "binding": f.premises[0].claim.value,
                           "intended": intended_for(f, intended) is not None}
                          for f in found]

    cfg = json.loads((F.RESULTS / "p2_chosen_config.json").read_text(encoding="utf-8"))
    radius = int(cfg["radius"])
    # risk = at least one finding not covered by an intended co-administration
    risk = {p for p, fs in r2.items() if any(not f["intended"] for f in fs)}
    out = {"population": len(pairs), "r2_fires_risk": len(risk),
           "r2_fires_any": len(r2), "r2_intended_only": len(r2) - len(risk),
           "r2_definition": "risk findings (pairs with at least one finding not "
                            "annotated as an intended co-administration effect)",
           "groupings": {},
           "model": f"run 1 S0 model, seed {SEED}, radius {radius}, reloaded",
           "threshold_rule": "metrics.threshold_from_validation (F1-max) on S0 val"}
    rec, _ = N.load_eval()
    for grouping in F.GROUPINGS:
        d = Data(grouping, radius, PRIMARY)
        model = F._load_model(grouping, TRAIN_SETTING, SEED, radius, PRIMARY)
        vp, vy, _ = d.eval_pairs(TRAIN_SETTING, "val")
        v_in = DOM.in_domain(DOM.pair_domain(model.drug_max, vp))
        thr = M.threshold_from_validation(vy[v_in], model.probabilities(vp[v_in], d.fps,
                                                                        d.desc))
        sampled = {tuple(sorted(p)) for p in N.sample_train_negatives(
            d.split, rec, PRIMARY, setting=TRAIN_SETTING, seed=N.SEED + SEED)["negatives"]}

        scorable = [p for p in pairs if p[0] in d.idx and p[1] in d.idx
                    and d.scorable[d.idx[p[0]]] and d.scorable[d.idx[p[1]]]]
        arr = np.array([(d.idx[a], d.idx[b]) for a, b in scorable], dtype=np.int32)
        inside = DOM.in_domain(DOM.pair_domain(model.drug_max, arr))
        probs = np.full(len(arr), np.nan)
        probs[inside] = model.probabilities(arr[inside], d.fps, d.desc)
        above = {p for p, pr in zip(scorable, probs) if not np.isnan(pr) and pr >= thr}
        prob_of = dict(zip(scorable, probs))
        fired = risk            # the headline definition: risk findings
        sc = set(scorable)
        cell = {"p2_above_and_r2_fires": len(above & fired),
                "p2_above_only": len(above - fired),
                "r2_fires_only": len((fired & sc) - above),
                "neither": len(sc - above - fired)}

        def fold(p):
            if p in sampled:
                return "S0 training negative (seen by P2, labelled 0)"
            return (d.split.pair_fold(TRAIN_SETTING, p[0], p[1])
                    or "involves a drug outside S0's training universe")
        folds = {k: dict(Counter(fold(p) for p in s)) for k, s in
                 (("p2_above", above), ("both", above & fired))}
        # ties in probability broken by drug names, so the listing is reproducible
        both = sorted(above & fired, key=lambda p: (-prob_of[p],
                                                    sorted((names[p[0]], names[p[1]]))))
        out["groupings"][grouping] = {
            "threshold": round(float(thr), 4),
            "unscorable": len(pairs) - len(scorable),
            "scorable": len(scorable), "out_of_domain": int((~inside).sum()),
            "p2_above_threshold": len(above),
            "r2_fires_among_scorable": len(fired & sc),
            "r2_fires_unscorable": len(fired - sc),
            "cells": cell,
            "p_above_given_fired": round(len(above & fired) / max(len(fired & sc), 1), 4),
            "p_above_given_not_fired": round(len(above - fired) / max(len(sc - fired), 1), 4),
            "folds": folds,
            "both_pairs": [{"pair": " + ".join(sorted((names[a], names[b]))),
                            "p2_probability": round(float(prob_of[(a, b)]), 4),
                            "findings": r2[(a, b)], "s0_fold": fold((a, b))}
                           for a, b in both]}
    return out


def render(r: dict) -> str:
    L = ["# P2 x R2 on undocumented pairs between characterised drugs", "",
         f"Population: **{r['population']:,}** undocumented pairs between D3-characterised "
         f"drugs. R2 (active rules R-004/R-007/R-008) produces a **risk finding** on "
         f"**{r['r2_fires_risk']:,}** of them — the headline definition, as in "
         f"reports/r2_reach.md. Counting any finding, intended co-administration effects "
         f"included, it is {r['r2_fires_any']:,} ({r['r2_intended_only']} pair(s) with an "
         "intended-effect finding only). Every R2 count below is risk findings. "
         f"P2: {r['model']}; threshold: {r['threshold_rule']} — test is never read.", ""]
    for g, v in r["groupings"].items():
        c = v["cells"]
        L += [f"## {g}", "",
              f"Threshold {v['threshold']:.4f}. Scorable {v['scorable']:,} "
              f"(unscorable {v['unscorable']:,}: a drug outside the split universe or with no "
              f"fingerprint; {v['r2_fires_unscorable']} pairs with an R2 risk finding among "
              f"them). Out of domain: "
              f"{v['out_of_domain']} (S0 model; training drugs are in domain by construction).",
              "", "| | R2 risk finding | no R2 risk finding | total |",
              "|---|---:|---:|---:|",
              f"| P2 above threshold | **{c['p2_above_and_r2_fires']:,}** | "
              f"{c['p2_above_only']:,} | {v['p2_above_threshold']:,} |",
              f"| P2 below threshold | {c['r2_fires_only']:,} | {c['neither']:,} | "
              f"{c['r2_fires_only'] + c['neither']:,} |",
              f"| total | {v['r2_fires_among_scorable']:,} | "
              f"{c['p2_above_only'] + c['neither']:,} | {v['scorable']:,} |", "",
              f"P(P2 above | R2 risk finding) = {v['p_above_given_fired']:.3f}; "
              f"P(P2 above | no R2 risk finding) = {v['p_above_given_not_fired']:.3f}.", "",
              "S0 fold of the pairs P2 puts above threshold: "
              + ", ".join(f"{k} {n}" for k, n in sorted(v["folds"]["p2_above"].items()))
              + ".", ""]
    g0 = next(iter(r["groupings"]))
    both_all = [set(x["pair"] for x in v["both_pairs"]) for v in r["groupings"].values()]
    common = set.intersection(*both_all)
    L += [f"## Ten pairs where P2 and an R2 risk finding agree (in both groupings; ranked "
          f"by {g0} P2 probability)", "",
          f"{len(common)} pairs agree under both groupings.", "",
          "| pair | P2 prob. | R2 finding(s) | S0 fold |", "|---|---:|---|---|"]
    shown = [x for x in r["groupings"][g0]["both_pairs"] if x["pair"] in common][:10]
    for x in shown:
        f = "; ".join(f"{y['rule']} {y['perpetrator']} → {y['victim']} ({y['binding']})"
                      + (" [intended effect]" if y["intended"] else "") for y in x["findings"])
        L.append(f"| {x['pair']} | {x['p2_probability']:.3f} | {f} | {x['s0_fold']} |")
    L += ["", "**Read with care.** (1) aprepitant + fosaprepitant is a prodrug and its active "
          "drug: both systems 'agree' on what is essentially one molecule, a shared failure "
          "mode, not confirmation. (2) In run 1, P2 is below B1 on the controlled stratum "
          "of S0 and S1 under both groupings and all three seeds, below it in every S0 "
          "cell, and never above it with an interval excluding zero where B1 is "
          "non-degenerate (results/p2_paired_v1.csv), so its score is largely a popularity "
          "signal, and R2 also "
          "fires more on well-characterised, busy drugs. Agreement is therefore not independent "
          "corroboration; the conditional rates above are its honest size. (3) Pairs whose S0 "
          "fold is 'test' or 'val' were never trained on; 'train' and 'S0 training negative' "
          "pairs were in P2's training pair space."]
    return "\n".join(L) + "\n"


def main() -> None:
    r = measure()
    OUT.mkdir(exist_ok=True)
    (OUT / "p2_r2_overlap.json").write_text(json.dumps(r, indent=2), encoding="utf-8")
    (OUT / "p2_r2_overlap.md").write_text(render(r), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")     # the table contains "→" and "—"
    print(render(r))


if __name__ == "__main__":
    main()
