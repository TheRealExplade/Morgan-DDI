"""A-series ablation, stage 3: A7 (P2 + retrieved + predicted properties) and A10 (X1).

    python -m ddi.evalh.ablation_x1 fit       # 12 A7 fits, leakage audit per fit
    python -m ddi.evalh.ablation_x1 metrics   # A7 tables, A7-vs-A9, A10 -> results/ablation_stage3_*.csv
    python -m ddi.evalh.ablation_x1 report    # reports/ablation_stage3.md and figure

The protocol is in DECISIONS.md ("Stage 3 PROTOCOL"), written before any number
here was read. Nothing is tuned; no gate, threshold, seed, split or outcome
definition changes. Writes only new files; reads the committed artifacts.

A7 = A6's feature columns computed over retrieved claims plus the accepted
predicted CYP3A-inhibitor claims of the cell's property model, plus three
columns marking what is predicted. The S0 model uses the committed property
model; the S1/S2 model uses the stage-2 retrain that excludes the held-out
drugs. Every fit is audited in code.

A10 sends the A9 rule findings and the A7 prediction through X1's ``reconcile``
as it exists, with ``documented=None``: no label is read. The only label-derived
input is the reporting threshold from the validation fold, as in the P2/R2
overlap. No combined score; agreement never raises a tier.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass

import joblib
import numpy as np

from ddi.contracts.records import PairPrediction
from ddi.data.store import default_store
from ddi.evalh import ablation as A
from ddi.evalh import ablation_p1 as P1
from ddi.evalh import baselines as B
from ddi.evalh import metrics as M
from ddi.evalh.runner import RESULTS, SEEDS, Data
from ddi.evalh.splits import GROUPINGS, load
from ddi.models import domain as DOM
from ddi.report.reconcile import intended_for, reconcile
from ddi.report.tiering import TAU_MODEL

CACHE = A.CACHE
REPORTS = A.REPORTS
MODEL_VERSION = "p2-props-predicted-v1"
CELLS = (("controlled", "in_domain"), ("full", "characterised"), ("controlled", "characterised"))


# ------------------------------------------------------------ A7 feature table

@dataclass
class PredictedPropertyTable(A.PropertyTable):
    """PropertyTable with accepted predicted CYP3A-inhibitor claims merged into
    the inhibitor matrix, and the columns that say they are predicted."""
    pred_inh: np.ndarray | None = None
    sub_col: np.ndarray | None = None

    def feature_block(self, pairs: np.ndarray) -> np.ndarray:
        base = super().feature_block(pairs)
        a, b = pairs[:, 0], pairs[:, 1]
        pa, pb = self.pred_inh[a].astype(np.float32), self.pred_inh[b].astype(np.float32)
        route = (self.pred_inh[a] & self.sub_col[b]) | (self.pred_inh[b] & self.sub_col[a])
        extra = np.stack([pa + pb, np.abs(pa - pb), route.astype(np.float32)], axis=1)
        return np.concatenate([base, extra], axis=1)


def with_predicted(table: A.PropertyTable, claims: dict[int, object],
                   value: str = "CYP3A") -> PredictedPropertyTable:
    """Merge accepted predicted claims (index -> PropertyClaim) into a copy of
    the table. ``char`` is untouched: a predicted claim does not make a drug
    characterised."""
    vocab = table.vocab["inh"]
    if value not in vocab:
        raise ValueError(f"{value!r} is not in the shared enzyme vocabulary")
    col = vocab.index(value)
    mat = {k: v.copy() for k, v in table.mat.items()}
    pred = np.zeros(len(table.keys), dtype=bool)
    for i in claims:
        mat["inh"][i, col] = True
        pred[i] = True
    return PredictedPropertyTable(table.keys, table.props, table.char, mat, table.vocab,
                                  pred_inh=pred, sub_col=table.mat["sub"][:, col].copy())


# ----------------------------------------------------------------- the audit

def audit_fit(grouping: str, train_setting: str, keys: list[str], train_pairs: np.ndarray,
              prem: P1.P1Premises, art_path, store, bits: dict) -> dict:
    """Leakage audit for one A7 fit; raises on any violation.

    * no training pair contains a held-out drug (S1/S2 model), or a pair outside
      the S0 training fold (S0 model);
    * the property model behind the predicted features has no held-out skeleton
      in its export and no held-out drug at Tanimoto >= 0.85 to its reference set
      (S1/S2 model); the S0 model is the committed artifact and holds out nothing."""
    split = load(grouping)
    row = {"grouping": grouping, "train_setting": train_setting, "p1_model": prem.version,
           "n_train_pairs": int(len(train_pairs))}
    if train_setting == "S1":
        held = P1.held_out_drugs(grouping)
        held_set = set(held)
        heldidx = {i for i, k in enumerate(keys) if k in held_set}
        touched = np.isin(train_pairs, list(heldidx)).any(axis=1)
        assert not touched.any(), "a training pair contains a held-out drug"
        skel = set()
        fps = []
        for k in held:
            d = store.get_drug(k)
            if d is not None and d.inchikey_skeleton:
                skel.add(d.inchikey_skeleton)
            if k in bits:
                fps.append(bits[k])
        art = joblib.load(art_path)
        assert not (set(art["seen_skeletons"]) & skel), \
            "a held-out skeleton is in the property model's export"
        sim = float(DOM.tanimoto_matrix(np.asarray(fps, dtype=np.uint8),
                                        art["reference"]).max())
        assert sim < P1.NEAR, "a held-out drug is at Tanimoto >= 0.85 to the property model's reference"
        row.update(n_heldout_drugs=len(held), heldout_pairs_in_training=0,
                   heldout_skeletons_in_p1_export=0,
                   max_tanimoto_heldout_to_p1_reference=round(sim, 4))
    else:
        bad = sum(split.pair_fold("S0", keys[a], keys[b]) != "train" for a, b in train_pairs)
        assert bad == 0, "a non-training-fold pair is in the S0 training set"
        committed = joblib.load(P1.COMMITTED / "model.joblib")["version"]
        assert prem.version == committed, "S0 must use the committed property model"
        row.update(n_heldout_drugs=0, heldout_pairs_in_training=0,
                   heldout_skeletons_in_p1_export=0, max_tanimoto_heldout_to_p1_reference="")
    row["audit"] = "passed"
    return row


# --------------------------------------------------------------------- fit

def _premises(grouping: str, table: A.PropertyTable, store):
    return {"S0": (P1.P1Premises(None, table, store), None),
            "S1": (P1.P1Premises(P1.OUT / f"{grouping}.joblib", table, store),
                   P1.OUT / f"{grouping}.joblib")}


def phase_fit() -> None:
    import time
    from ddi.models import pairwise as P
    store = default_store()
    cfg = A._chosen()
    use_gpu = P.gpu_available()
    bits = B.load_bits(store)
    audits, thresholds = [], {}
    for grouping in GROUPINGS:
        d = Data(grouping, cfg["radius"], A.LABEL)
        base = A.PropertyTable.build(d.keys, store)
        prem = _premises(grouping, base, store)
        drug_max = d.drug_max("S0")
        for train_setting, serves in (("S0", ("S0",)), ("S1", ("S1", "S2"))):
            pm, art = prem[train_setting]
            if not pm.eligible:
                raise RuntimeError(f"the property-model gate failed for {train_setting}; "
                                   "A7 would equal A6 and must be reported as such, not fitted")
            table = with_predicted(base, pm.claim)
            vp, vy, _ = d.eval_pairs(train_setting, "val")
            v_in = DOM.in_domain(DOM.pair_domain(drug_max, vp))
            for seed in SEEDS:
                t0 = time.time()
                tp, ty = d.train_pairs(train_setting, seed)
                audits.append(audit_fit(grouping, train_setting, d.keys, tp, pm, art, store, bits)
                              | {"seed": seed})
                model = A.train_a6(table, tp, ty, vp, vy, d.fps, d.desc, drug_max,
                                   params=cfg["params"], seed=seed, use_gpu=use_gpu)
                pv = model.probabilities(vp[v_in], d.fps, d.desc)
                thr = float(M.threshold_from_validation(vy[v_in], pv))
                thresholds[f"{grouping}|{train_setting}|{seed}"] = thr
                print(f"A7 {grouping} seed{seed} {train_setting}: {len(ty)} pairs, "
                      f"{time.time() - t0:.0f}s, best_iter {model.best_iteration}, "
                      f"{len(pm.claim)} predicted claims", flush=True)
                for setting in serves:
                    z = np.load(A._npz(grouping, setting))
                    pairs, inside = z["pairs"], z["inside"]
                    probs = np.full(len(pairs), np.nan)
                    probs[inside] = model.probabilities(pairs[inside], d.fps, d.desc)
                    np.save(CACHE / f"a7_{grouping}_{setting}_seed{seed}.npy", probs)
    (CACHE / "a7_thresholds.json").write_text(json.dumps(thresholds, indent=2))
    A._write(RESULTS / "ablation_stage3_audit_v1.csv", audits)
    print(f"wrote {len(audits)} audit rows, all passed", flush=True)


# ---------------------------------------------------------- bootstrap helpers

def set_precision_bootstrap(y: np.ndarray, set_a: np.ndarray, set_b: np.ndarray,
                            pairs: np.ndarray, ids: np.ndarray, n_boot: int = A.N_BOOT,
                            alpha: float = 0.05, seed: int = 0) -> dict:
    """Interval on precision(set_a) - precision(set_b), both sets fixed, the same
    resampled drugs and pair weights for both (drug-clustered, as the harness)."""
    rng = np.random.default_rng(seed)
    n = len(ids)
    ai, bi = A._index(pairs, ids)
    fa, fb = set_a.astype(float), set_b.astype(float)
    ya, yb = fa * (y == 1), fb * (y == 1)
    pa_, pb_, d_ = [], [], []
    for _ in range(n_boot):
        w = A._weights(rng.integers(0, n, size=n), ai, bi, n)
        sa, sb = (w * fa).sum(), (w * fb).sum()
        if sa == 0 or sb == 0:
            continue
        pa_.append((w * ya).sum() / sa)
        pb_.append((w * yb).sum() / sb)
        d_.append(pa_[-1] - pb_[-1])
    ok = len(d_) >= n_boot // 4
    q = (lambda v: tuple(float(x) for x in np.quantile(v, [alpha / 2, 1 - alpha / 2]))
         if ok else (float("nan"), float("nan")))
    obs_a, obs_b = float(y[set_a].mean()), float(y[set_b].mean())
    lo, hi = q(d_)
    return {"n_a": int(set_a.sum()), "n_b": int(set_b.sum()), "precision_a": obs_a,
            "precision_b": obs_b, "ci_a": q(pa_), "ci_b": q(pb_), "delta": obs_a - obs_b,
            "lo": lo, "hi": hi, "excludes_zero": bool(ok and (lo > 0 or hi < 0)),
            "n_drugs": n}


def top_k(score: np.ndarray, k: int, seed: int = 0) -> np.ndarray:
    """Boolean mask of the k highest scores; ties broken by one fixed permutation."""
    perm = np.random.default_rng(seed).permutation(len(score))
    order = perm[np.argsort(-score[perm], kind="stable")]
    out = np.zeros(len(score), dtype=bool)
    out[order[:k]] = True
    return out


# ------------------------------------------------------------- A9 and X1 glue

class A9Findings:
    """A9 rule findings per pair: R2 over retrieved premises plus the accepted
    predicted premises, added under the stage-2 conditions (the drug lacks a
    retrieved CYP3A inhibitor claim, the partner has an independent retrieved
    FDA substrate premise). Cached; computed only where a rule could fire."""

    def __init__(self, table: A.PropertyTable, rules: A.RuleScorer, prem: P1.P1Premises) -> None:
        self.t, self.r, self.p = table, rules, prem
        self._c: dict[tuple[int, int], list] = {}

    def candidate(self, pairs: np.ndarray) -> np.ndarray:
        a, b = pairs[:, 0], pairs[:, 1]
        return (((~self.p.has_inh[a]) & self.p.indep_sub[b])
                | ((~self.p.has_inh[b]) & self.p.indep_sub[a]))

    def findings(self, i: int, j: int) -> list:
        from ddi.reasoning.engine import fire
        key = (i, j) if i < j else (j, i)
        if key not in self._c:
            x, y = key
            pa, pb = self.t.props[x], self.t.props[y]
            if x in self.p.claim and not self.p.has_inh[x] and self.p.indep_sub[y]:
                pa = pa.model_copy(update={"claims": [*pa.claims, self.p.claim[x]]})
            if y in self.p.claim and not self.p.has_inh[y] and self.p.indep_sub[x]:
                pb = pb.model_copy(update={"claims": [*pb.claims, self.p.claim[y]]})
            self._c[key] = fire(pa, pb, templates=self.r.templates)
        return self._c[key]

    def risk(self, i: int, j: int) -> bool:
        return any(intended_for(f, self.r.intended) is None for f in self.findings(i, j))

    def fire_mask(self, pairs: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(A9 risk-fire, P1-or-A8 eligible) for every pair."""
        cand = self.candidate(pairs)
        elig = self.t.eligible(pairs)
        fire_ = np.zeros(len(pairs), dtype=bool)
        for k in np.flatnonzero(cand | elig):
            fire_[k] = self.risk(int(pairs[k, 0]), int(pairs[k, 1]))
        return fire_, (cand | elig)


def x1_reconcile(keys: list[str], names: dict, classes: dict, a9: A9Findings,
                 pairs: np.ndarray, idx: np.ndarray, probs: np.ndarray, threshold: float,
                 pair_max: np.ndarray) -> dict[int, dict]:
    """Run X1 on the given pair indices. Returns, per index, the X1 result and
    the two route flags read from the SAME predicates X1 uses; asserts that X1's
    output agrees with the flags."""
    out = {}
    for k in idx:
        i, j = int(pairs[k, 0]), int(pairs[k, 1])
        key = tuple(sorted((keys[i], keys[j])))
        findings = a9.findings(i, j)
        p = float(probs[k])
        label = "potential_interaction" if p >= threshold else "no_positive_signal"
        pred = PairPrediction(pair_key=key, label=label, calibrated_probability=p,
                              in_applicability_domain=True, max_train_tanimoto=float(pair_max[k]),
                              model_version=MODEL_VERSION)
        rp = reconcile(key, documented=None, findings=findings, prediction=pred,
                       evidence_classes=classes, premises_incomplete=0,
                       names={keys[i]: names.get(keys[i], keys[i]),
                              keys[j]: names.get(keys[j], keys[j])},
                       intended=a9.r.intended)
        rule_tiers = [c.tier for c in rp.claims if c.tier in (2, 3) and c.framing != "intended_effect"]
        rule_fire = bool(rule_tiers)
        model_fire = bool(label == "potential_interaction" and p >= TAU_MODEL)
        assert rule_fire == a9.risk(i, j), "X1 and the rule route disagree on a rule firing"
        if not findings:
            assert any(c.tier == 4 for c in rp.claims) == model_fire, \
                "X1 and the model route disagree on a tier-4 claim"
        else:
            assert not any(c.tier == 4 for c in rp.claims), \
                "X1 gave a model claim although a rule finding stands"
        out[int(k)] = {"rule": rule_fire, "model": model_fire,
                       "tier": min([c.tier for c in rp.claims], default=None),
                       "status": rp.overall_status, "disagreements": len(rp.disagreements)}
    return out


# --------------------------------------------------------------- metrics phase

def _z(grouping: str, setting: str) -> dict:
    z = A._load(grouping, setting)
    for s in SEEDS:
        z[f"A7_seed{s}"] = np.load(CACHE / f"a7_{grouping}_{setting}_seed{s}.npy")
    return z


A.CONFIG_NAMES.setdefault("A10-lex", "A10 declared lexicographic ranking (X1 tier, then A7 probability)")


def _row(cfg, setting, grouping, stratum, population, seed, y, res, name, **extra):
    return A._row(cfg, setting, grouping, stratum, population, seed, y, res, name, **extra)


def phase_metrics(n_boot: int = A.N_BOOT) -> None:
    import csv
    store = default_store()
    cfg = A._chosen()
    thresholds = json.loads((CACHE / "a7_thresholds.json").read_text())
    stage1 = {(r["config"], r["setting"], r["grouping"], r["stratum"], r["population"], r["seed"]): r
              for r in csv.DictReader((RESULTS / "ablation_stage1_v1.csv").open(encoding="utf-8"))
              if r.get("population")}
    rows, paired, vs9, parts, tiers, repro = [], [], [], [], [], []
    for grouping in GROUPINGS:
        d = Data(grouping, cfg["radius"], A.LABEL)
        base = A.PropertyTable.build(d.keys, store)
        rules = A.RuleScorer(base)
        prem = _premises(grouping, base, store)
        names = {k: (store.get_drug(k).canonical_name if store.get_drug(k) else k) for k in d.keys}
        classes = {t.rule_id: t.evidence_class for t in rules.templates}
        drug_max = d.drug_max("S0")
        for setting in A.SETTINGS:
            train_setting = "S0" if setting == "S0" else "S1"
            a9 = A9Findings(base, rules, prem[train_setting][0])
            z = _z(grouping, setting)
            pairs, y, inside, elig = z["pairs"], z["y"], z["inside"], z["elig"]
            fire9, can9 = a9.fire_mask(pairs)
            assert (fire9 | ~np.nan_to_num(z["A8"]).astype(bool)).all(), \
                "an A8 firing is missing from A9"
            pair_max = DOM.pair_domain(drug_max, pairs)
            for seed in SEEDS:
                s7 = z[f"A7_seed{seed}"]
                thr = thresholds[f"{grouping}|{train_setting}|{seed}"]
                union_idx = np.flatnonzero(inside & (fire9 | (np.nan_to_num(s7) >= max(thr, TAU_MODEL))))
                x1 = x1_reconcile(d.keys, names, classes, a9, pairs, union_idx, s7, thr, pair_max)
                rule = np.zeros(len(pairs), bool)
                model = np.zeros(len(pairs), bool)
                tier = np.zeros(len(pairs), np.int8)       # 0 = X1 supports no claim
                for k, v in x1.items():
                    rule[k], model[k] = v["rule"], v["model"]
                    tier[k] = v["tier"] or 0
                tmap = np.array([0, 0, 3, 2, 1])            # tier 2 -> 3, 3 -> 2, 4 -> 1
                lex = np.where(inside, tmap[tier] + 0.999999 * np.nan_to_num(s7), np.nan)

                for stratum, population in CELLS:
                    m = z[f"mask_{stratum}"] & inside
                    if population == "characterised":
                        m = m & elig
                    if m.sum() < A.MIN_PAIRS or y[m].min() == y[m].max():
                        continue
                    yk, pk = y[m], pairs[m]
                    ids = np.unique(pk)
                    names_ = ("A7", "A5", "A6", "A1", "CLSDEG-L2") + (("A10-lex",) if population == "in_domain" else ())
                    sc = {n: v[m] for n, v in {**A._seed_scores(z, seed, ("A5", "A6", "A1", "CLSDEG-L2")),
                                               "A7": s7, "A10-lex": lex}.items() if n in names_}
                    comps = [("A7", "A5"), ("A7", "A6"), ("A7", "A1"), ("A7", "CLSDEG-L2")]
                    if "A10-lex" in sc:
                        comps += [("A10-lex", "A7"), ("A10-lex", "A5"), ("A10-lex", "A6")]
                    res = A.multi_bootstrap(yk, sc, pk, ids, comps, n_boot=n_boot, seed=0)
                    for n in sc:
                        rows.append(_row(n, setting, grouping, stratum, population, seed, yk, res, n))
                    for (ca, cb, met), v in res["paired"].items():
                        paired.append({"comparison": f"{ca}-{cb}", "metric": met, "setting": setting,
                                       "grouping": grouping, "stratum": stratum,
                                       "population": population, "seed": seed, "label": A.LABEL,
                                       "n_pairs": len(yk), "n_drugs": res["n_drugs"],
                                       **{k: (round(x, 6) if isinstance(x, float) else x)
                                          for k, x in v.items()}})
                    if population == "in_domain" and stratum == "controlled":
                        for n in ("A5", "A6"):
                            r1 = stage1.get((n, setting, grouping, "controlled", "in_domain", str(seed)))
                            if r1:
                                repro.append(abs(float(r1["auroc"]) - res["marginal"][n]["auroc"]["point"]))

                    # A7 against A9: precision at matched count, among pairs a rule could fire on
                    mm = m & can9
                    f9 = fire9 & mm
                    if f9.sum() >= 1 and y[mm].min() != y[mm].max():
                        ids2 = np.unique(pairs[mm])
                        topk = top_k(np.where(mm, s7, -np.inf), int(f9.sum()))
                        r = set_precision_bootstrap(y[mm], f9[mm], topk[mm], pairs[mm], ids2, n_boot)
                        vs9.append({"setting": setting, "grouping": grouping, "stratum": stratum,
                                    "population": population, "seed": seed, "label": A.LABEL,
                                    "n_candidate_pairs": int(mm.sum()),
                                    "prevalence_candidate": round(float(y[mm].mean()), 6),
                                    "n_a9_fired": r["n_a"], "a9_precision": round(r["precision_a"], 6),
                                    "a9_precision_lo": round(r["ci_a"][0], 6),
                                    "a9_precision_hi": round(r["ci_a"][1], 6),
                                    "a7_topk_precision": round(r["precision_b"], 6),
                                    "a7_topk_lo": round(r["ci_b"][0], 6),
                                    "a7_topk_hi": round(r["ci_b"][1], 6),
                                    "delta_a9_minus_a7": round(r["delta"], 6),
                                    "delta_lo": round(r["lo"], 6), "delta_hi": round(r["hi"], 6),
                                    "excludes_zero": r["excludes_zero"], "n_drugs": r["n_drugs"]})

                    # A10: partitions of the routes, in-domain pairs of the stratum
                    if population != "in_domain":
                        continue
                    both, only_r, only_m = rule & model, rule & ~model, model & ~rule
                    union = rule | model
                    ones = np.ones(m.sum(), dtype=bool)
                    sets = {"both_routes": both, "rule_route_only": only_r,
                            "model_route_only": only_m, "union": union, "rule_route": rule,
                            "model_route": model}
                    for name, st in sets.items():
                        sm = st[m]
                        if sm.sum() == 0:
                            parts.append({"setting": setting, "grouping": grouping,
                                          "stratum": stratum, "seed": seed, "partition": name,
                                          "n_pairs_in_cell": int(m.sum()), "n": 0,
                                          "label": A.LABEL})
                            continue
                        rb = A.ratio_bootstrap(yk, sm, ones, pk, ids, n_boot=n_boot)
                        parts.append({
                            "setting": setting, "grouping": grouping, "stratum": stratum,
                            "seed": seed, "partition": name, "label": A.LABEL,
                            "n_pairs_in_cell": int(m.sum()), "n": int(sm.sum()),
                            "n_positive_in_cell": int(yk.sum()),
                            "n_documented_in_partition": int(yk[sm].sum()),
                            "n_false_firings": int(sm.sum() - yk[sm].sum()),
                            "share_of_pairs": round(float(sm.mean()), 6),
                            "share_of_positives": round(float(yk[sm].sum() / yk.sum()), 6),
                            "share_of_positives_lo": round(rb["recall"][0], 6),
                            "share_of_positives_hi": round(rb["recall"][1], 6),
                            "precision": round(float(yk[sm].mean()), 6),
                            "precision_lo": round(rb["precision"][0], 6),
                            "precision_hi": round(rb["precision"][1], 6),
                            "prevalence": round(float(yk.mean()), 6),
                            "lift": round(float(yk[sm].mean() / yk.mean()), 4),
                            "a7_threshold_val": round(thr, 6), "effective_model_cut": round(max(thr, TAU_MODEL), 6),
                            "n_drugs_effective": rb["n_drugs"]})
                    for t in (0, 2, 3, 4):
                        sm = (tier == t)[m]
                        tiers.append({"setting": setting, "grouping": grouping, "stratum": stratum,
                                      "seed": seed, "x1_tier": "none" if t == 0 else t,
                                      "n": int(sm.sum()),
                                      "n_documented": int(yk[sm].sum()) if sm.any() else 0,
                                      "precision": round(float(yk[sm].mean()), 6) if sm.any() else "",
                                      "n_x1_requires_review": int(sum(1 for k, v in x1.items()
                                                                      if m[k] and v["tier"] == t
                                                                      and v["status"] == "requires_review"))})
                print(f"stage3 {grouping} {setting} seed{seed}: rule {int(rule.sum())}, "
                      f"model {int(model.sum())}, both {int((rule & model).sum())}", flush=True)
    if repro and max(repro) > 1e-6:
        raise RuntimeError(f"A5/A6 do not reproduce stage 1 (max diff {max(repro):.2e})")
    for fname, data in (("ablation_stage3_a7_v1.csv", rows), ("ablation_stage3_a7_paired_v1.csv", paired),
                        ("ablation_stage3_a7_vs_a9_v1.csv", vs9), ("ablation_stage3_a10_v1.csv", parts),
                        ("ablation_stage3_a10_tiers_v1.csv", tiers)):
        A._write(RESULTS / fname, data)
    print(f"wrote stage-3 tables; A5/A6 reproduce stage 1 on {len(repro)} cells", flush=True)


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    fns = {"fit": phase_fit, "metrics": phase_metrics}
    if not args or args[0] not in ("fit", "metrics", "report"):
        raise SystemExit("usage: python -m ddi.evalh.ablation_x1 {fit|metrics|report}")
    if args[0] == "report":
        from ddi.evalh import ablation_x1_report
        ablation_x1_report.phase_report()
    else:
        fns[args[0]]()


if __name__ == "__main__":
    main()
