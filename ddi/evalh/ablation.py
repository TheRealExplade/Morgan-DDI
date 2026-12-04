"""A-series ablation, stage 1: A0-A6 and A8, CLSDEG, and the collapse data.

A7, A9 and A10 need predicted property claims. They are BLOCKED (see
BLOCKED_STATUS) and appear as blocked rows in every table rather than being run
as stand-ins that would equal A6 / A8.

    python -m ddi.evalh.ablation scores     # per-pair scores -> .cache/ablation/
    python -m ddi.evalh.ablation a6         # A6 fits (needs `scores`)
    python -m ddi.evalh.ablation metrics    # tables -> results/ablation_*.csv
    python -m ddi.evalh.ablation clsdeg     # results/clsdeg_v1.csv
    python -m ddi.evalh.ablation report     # reports/ablation_stage1.md

Nothing here edits a committed file: only new files under results/, reports/
and the gitignored .cache/ablation/ are written. Splits, models, seeds and
thresholds are read, never changed.

Configurations
    A0  random scores (seeded); AUROC 0.5, AUPRC = prevalence in expectation
    A1  degree: sum of training degrees (B1). Exactly 0.5 on S2 by construction.
    A2  similarity transfer (B2)
    A3  property overlap, retrieved claims only: number of (field, value)
        tokens the two drugs share. Defined on characterised pairs only.
    A4  property lookup only: number of directional perpetrator -> victim
        matches in the retrieved claims, with no rule template, strength policy
        or exception handling. Characterised pairs only.
    A5  P2, fingerprints and descriptors only (run-1 boosters, reloaded)
    A6  P2 plus retrieved-property features (new fits, same configuration)
    A8  R2 with retrieved premises: binary, characterised pairs only
    A7, A9, A10  blocked

Populations. Graded configurations are scored on the in-domain pairs of the
split (P2's applicability domain, as in the run-1 protocol), per stratum.
"characterised" rows restrict that to pairs whose both drugs carry a retrieved
metabolic claim. Rules fire on characterised pairs only, so A8 is reported as
coverage and precision in separate columns and never as one number.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score

from ddi.data.labels import PRIMARY
from ddi.evalh import baselines as B
from ddi.evalh import metrics as M
from ddi.evalh.runner import RESULTS, SEEDS, Data
from ddi.evalh.splits import GROUPINGS
from ddi.models import domain as DOM

REPORTS = Path("reports")
CACHE = Path(".cache/ablation")
LABEL = PRIMARY
SETTINGS = ("S0", "S1", "S2")
STRATA = ("full", "controlled", "controlled_p70")
SUBSET_STRATA = ("full", "controlled")
N_BOOT = 1000
MIN_PAIRS = 50

BLOCKED = ("A7", "A9", "A10")
BLOCKED_STATUS = "blocked: P1 admission gate and cold-start leakage"
CONFIG_NAMES = {
    "A0": "random scores", "A1": "degree only", "A2": "similarity transfer",
    "A3": "property overlap (retrieved)", "A4": "property lookup only",
    "A5": "P2 fingerprints only", "A6": "P2 + retrieved properties",
    "A7": "P2 + retrieved + predicted", "A8": "R2 rules, retrieved premises",
    "A9": "R2 rules + P1 premises", "A10": "A9 + A7 + X1 reconciliation",
    "CLSDEG-L1": "class-level degree, ATC level 1",
    "CLSDEG-L2": "class-level degree, ATC level 2"}
ATC_PREFIX = {"CLSDEG-L1": 1, "CLSDEG-L2": 3}
ROOT = Path(__file__).resolve().parents[2]

# (a, b): the interval on metric(a) - metric(b), both on the same resamples.
GRADED_COMPARISONS = [("A2", "A1"), ("A5", "A1"), ("A6", "A1"),
                      ("A2", "CLSDEG-L2"), ("A5", "CLSDEG-L2"), ("A6", "CLSDEG-L2"),
                      ("A6", "A5"), ("A5", "A2"), ("A6", "A2")]
SUBSET_COMPARISONS = GRADED_COMPARISONS + [("A3", "A1"), ("A4", "A1"), ("A3", "A4"),
                                           ("A3", "CLSDEG-L2"), ("A4", "CLSDEG-L2")]


def coverage_banner(n_pairs: int, n_fire: int, n_drugs: int, n_universe: int) -> str:
    """The sentence every output carries: the rules reach a small share of pairs."""
    return (f"The rules cover a small fraction of pairs: {n_fire:,} of {n_pairs:,} "
            f"characterised pairs ({100 * n_fire / n_pairs:.1f}%) receive a risk finding "
            f"from the active rules; {n_drugs} of {n_universe:,} universe drugs are "
            f"characterised. Coverage and precision are reported separately and never "
            f"combined.")


# ------------------------------------------------------------ bootstrapping

def _fn(metric: str):
    return roc_auc_score if metric == "auroc" else average_precision_score


def _weights(draw: np.ndarray, a_idx: np.ndarray, b_idx: np.ndarray, n: int) -> np.ndarray:
    mult = np.bincount(draw, minlength=n)
    return (mult[a_idx] * mult[b_idx]).astype(np.float64)


def _index(pairs: np.ndarray, ids: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    pos = {int(d): i for i, d in enumerate(ids)}
    a = np.fromiter((pos[int(x)] for x in pairs[:, 0]), int, len(pairs))
    b = np.fromiter((pos[int(x)] for x in pairs[:, 1]), int, len(pairs))
    return a, b


def multi_bootstrap(y: np.ndarray, scores: dict[str, np.ndarray], pairs: np.ndarray,
                    ids: np.ndarray, comparisons: list[tuple[str, str]],
                    n_boot: int = N_BOOT, alpha: float = 0.05, seed: int = 0) -> dict:
    """Drug-clustered bootstrap for several scores at once.

    Same procedure as ``metrics.clustered_bootstrap`` / ``paired_clustered_bootstrap``
    (drugs resampled, each pair weighted by the product of its endpoints'
    multiplicities, degenerate resamples skipped), but every score and every
    comparison shares the SAME resamples, so a delta is paired by construction
    and the weights are built once per draw."""
    rng = np.random.default_rng(seed)
    n = len(ids)
    a_idx, b_idx = _index(pairs, ids)
    vals = {m: {k: [] for k in scores} for m in ("auroc", "auprc")}
    used = 0
    for _ in range(n_boot):
        draw = rng.integers(0, n, size=n)
        w = _weights(draw, a_idx, b_idx, n)
        keep = w > 0
        yk = y[keep]
        if yk.sum() == 0 or yk.sum() == len(yk):
            continue
        wk = w[keep]
        used += 1
        for k, s in scores.items():
            sk = s[keep]
            vals["auroc"][k].append(float(roc_auc_score(yk, sk, sample_weight=wk)))
            vals["auprc"][k].append(float(average_precision_score(yk, sk, sample_weight=wk)))

    def q(x):
        return tuple(float(v) for v in np.quantile(x, [alpha / 2, 1 - alpha / 2]))

    ok = used >= n_boot // 4
    out: dict = {"n_drugs": n, "n_boot_used": used, "marginal": {}, "paired": {}}
    for k, s in scores.items():
        pm = M.point_metrics(y, s)
        out["marginal"][k] = {
            m: {"point": pm[m], "lo": q(vals[m][k])[0] if ok else float("nan"),
                "hi": q(vals[m][k])[1] if ok else float("nan")} for m in ("auroc", "auprc")}
    for ca, cb in comparisons:
        if ca not in scores or cb not in scores:
            continue
        for m in ("auroc", "auprc"):
            d = np.array(vals[m][ca]) - np.array(vals[m][cb])
            obs = (out["marginal"][ca][m]["point"] - out["marginal"][cb][m]["point"])
            lo, hi = q(d) if ok else (float("nan"), float("nan"))
            out["paired"][(ca, cb, m)] = {
                "observed_delta": obs, "lo": lo, "hi": hi,
                "excludes_zero": bool(ok and (lo > 0 or hi < 0)),
                "frac_a_better": float(np.mean(d > 0)) if ok else float("nan")}
    return out


def ratio_bootstrap(y: np.ndarray, fire: np.ndarray, elig: np.ndarray, pairs: np.ndarray,
                    ids: np.ndarray, n_boot: int = N_BOOT, alpha: float = 0.05,
                    seed: int = 0) -> dict:
    """Drug-clustered intervals for a binary score, each a ratio of weighted sums:

    coverage    fired / eligible            (how much the rule reaches)
    recall      fired positives / positives (how many documented pairs it reaches)
    precision   fired positives / fired     (how often a firing is documented)
    lift        precision / prevalence among eligible pairs

    These are never combined. ``fire`` and ``elig`` are boolean, same length as y."""
    rng = np.random.default_rng(seed)
    n = len(ids)
    a_idx, b_idx = _index(pairs, ids)
    fy = (fire & (y == 1)).astype(float)
    ey = (elig & (y == 1)).astype(float)
    f, e = fire.astype(float), elig.astype(float)
    acc: dict[str, list[float]] = defaultdict(list)
    for _ in range(n_boot):
        draw = rng.integers(0, n, size=n)
        w = _weights(draw, a_idx, b_idx, n)
        sf, se, sfy, sey = (w * f).sum(), (w * e).sum(), (w * fy).sum(), (w * ey).sum()
        sy = (w * (y == 1)).sum()
        if se == 0 or sf == 0 or sy == 0 or sey == 0:
            continue
        prec, prev = sfy / sf, sey / se
        acc["coverage"].append(sf / se)
        acc["recall"].append(sfy / sy)
        acc["precision"].append(prec)
        acc["prevalence_eligible"].append(prev)
        acc["lift"].append(prec / prev if prev > 0 else float("nan"))
    ok = len(acc["precision"]) >= n_boot // 4
    out = {"n_drugs": n, "n_boot_used": len(acc["precision"])}
    for k in ("coverage", "recall", "precision", "prevalence_eligible", "lift"):
        out[k] = (tuple(float(v) for v in np.nanquantile(acc[k], [alpha / 2, 1 - alpha / 2]))
                  if ok else (float("nan"), float("nan")))
    return out


def precision_at_k(y: np.ndarray, score: np.ndarray, k: int, seed: int = 0) -> float:
    """Precision among the k highest scores. Ties are broken by one fixed random
    permutation, so a constant score returns the base rate rather than the
    order the pairs happen to be stored in."""
    if k <= 0 or len(y) == 0:
        return float("nan")
    perm = np.random.default_rng(seed).permutation(len(y))
    order = perm[np.argsort(-score[perm], kind="stable")]
    return float(y[order[:k]].mean())


# ------------------------------------------------------ retrieved properties

METABOLIC_KINDS = ("sub", "inh", "ind", "tsub", "tinh")
_KIND_FIELD = {"sub": "cyp_substrate", "inh": "cyp_inhibitor", "ind": "cyp_inducer",
               "tsub": "transporter_substrate", "tinh": "transporter_inhibitor"}


@dataclass
class PropertyTable:
    """Retrieved claims as boolean matrices over the split universe.

    Predicted claims are excluded by construction (``provenance.kind ==
    'retrieved'``). A drug with no retrieved metabolic claim is uncharacterised:
    its all-False row means "no record found", never "does not"."""
    keys: list[str]
    props: list                         # DrugProperties, aligned to keys
    char: np.ndarray                    # (D,) bool
    mat: dict[str, np.ndarray]          # kind -> (D, V_kind) bool
    vocab: dict[str, list[str]]

    @classmethod
    def build(cls, keys: list[str], store=None) -> "PropertyTable":
        from ddi.data.properties import characterised_for, properties
        from ddi.data.store import default_store
        store = store or default_store()
        props = [properties(k, store=store) for k in keys]
        retrieved = [[c for c in p.claims if c.provenance.kind == "retrieved"] for p in props]
        # One vocabulary per group, shared by every kind in it: substrate,
        # inhibitor and inducer columns must refer to the same enzyme, and the two
        # transporter kinds to the same transporter, or routes cannot be matched.
        groups = {"cyp": ("sub", "inh", "ind"), "transporter": ("tsub", "tinh")}
        group_vocab = {g: sorted({c.value for cl in retrieved for c in cl
                                  if any(c.field == _KIND_FIELD[k] for k in kinds)})
                       for g, kinds in groups.items()}
        vocab = {k: group_vocab[g] for g, kinds in groups.items() for k in kinds}
        mat = {}
        for kind in METABOLIC_KINDS:
            col = {v: i for i, v in enumerate(vocab[kind])}
            m = np.zeros((len(keys), len(col)), dtype=bool)
            for i, cl in enumerate(retrieved):
                for c in cl:
                    if c.field == _KIND_FIELD[kind]:
                        m[i, col[c.value]] = True
            mat[kind] = m
        char = np.array([characterised_for(p.claims, "metabolic") for p in props])
        return cls(keys, props, char, mat, vocab)

    def eligible(self, pairs: np.ndarray) -> np.ndarray:
        return self.char[pairs[:, 0]] & self.char[pairs[:, 1]]

    def overlap(self, pairs: np.ndarray) -> np.ndarray:
        """A3: shared retrieved (field, value) tokens. Symmetric."""
        a, b = pairs[:, 0], pairs[:, 1]
        return sum((self.mat[k][a] & self.mat[k][b]).sum(axis=1)
                   for k in METABOLIC_KINDS).astype(np.float64)

    def routes(self, pairs: np.ndarray) -> dict[str, np.ndarray]:
        """Pair-level perpetrator -> victim routes, symmetric in (a, b): True
        where either drug is the perpetrator for that enzyme / transporter."""
        a, b = pairs[:, 0], pairs[:, 1]
        m = self.mat
        return {"inhibition": (m["inh"][a] & m["sub"][b]) | (m["inh"][b] & m["sub"][a]),
                "induction": (m["ind"][a] & m["sub"][b]) | (m["ind"][b] & m["sub"][a]),
                "transporter": (m["tinh"][a] & m["tsub"][b]) | (m["tinh"][b] & m["tsub"][a])}

    def lookup_count(self, pairs: np.ndarray) -> np.ndarray:
        """A4: directional matches, counted per (route, value, direction)."""
        a, b = pairs[:, 0], pairs[:, 1]
        m = self.mat
        n = ((m["inh"][a] & m["sub"][b]).sum(1) + (m["inh"][b] & m["sub"][a]).sum(1)
             + (m["ind"][a] & m["sub"][b]).sum(1) + (m["ind"][b] & m["sub"][a]).sum(1)
             + (m["tinh"][a] & m["tsub"][b]).sum(1) + (m["tinh"][b] & m["tsub"][a]).sum(1))
        return n.astype(np.float64)

    def feature_block(self, pairs: np.ndarray) -> np.ndarray:
        """A6's extra columns. Every block is symmetric in (a, b)."""
        a, b = pairs[:, 0], pairs[:, 1]
        r = self.routes(pairs)
        cols = [(self.char[a] & self.char[b])[:, None], (self.char[a].astype(np.float32)
                + self.char[b])[:, None],
                self.overlap(pairs)[:, None], self.lookup_count(pairs)[:, None],
                r["inhibition"], r["induction"], r["transporter"]]
        for k in METABOLIC_KINDS:
            x, y = self.mat[k][a].astype(np.float32), self.mat[k][b].astype(np.float32)
            cols += [x + y, np.abs(x - y)]
        return np.concatenate([c.astype(np.float32) for c in cols], axis=1)


def rule_templates():
    """Active, citable, metabolic-family templates: the set `make reach` fires."""
    from ddi.data.properties import rule_family
    from ddi.reasoning.engine import load_templates
    return [t for t in load_templates()
            if t.can_fire and rule_family(t.fields) == "metabolic"]


class RuleScorer:
    """A8: fire the active rules on retrieved premises; cache by drug pair."""

    def __init__(self, table: PropertyTable) -> None:
        from ddi.data.intended import load_intended
        self.t = table
        self.templates = rule_templates()
        self.intended = list(load_intended())
        self._cache: dict[tuple[int, int], tuple[bool, bool]] = {}

    def _one(self, a: int, b: int) -> tuple[bool, bool]:
        from ddi.reasoning.engine import fire
        from ddi.report.reconcile import intended_for
        key = (a, b) if a < b else (b, a)
        if key not in self._cache:
            found = fire(self.t.props[key[0]], self.t.props[key[1]],
                         templates=self.templates)
            risk = any(intended_for(f, self.intended) is None for f in found)
            self._cache[key] = (risk, bool(found))
        return self._cache[key]

    def score(self, pairs: np.ndarray, elig: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(risk-fire, any-finding) as float arrays, NaN off the eligible pairs."""
        risk = np.full(len(pairs), np.nan)
        anyf = np.full(len(pairs), np.nan)
        for i in np.flatnonzero(elig):
            r, f = self._one(int(pairs[i, 0]), int(pairs[i, 1]))
            risk[i], anyf[i] = float(r), float(f)
        return risk, anyf

    def universe_counts(self) -> dict:
        idx = np.flatnonzero(self.t.char)
        pairs = np.array([(a, b) for k, a in enumerate(idx) for b in idx[k + 1:]], dtype=np.int64)
        risk, anyf = self.score(pairs, np.ones(len(pairs), dtype=bool))
        return {"characterised_drugs": int(len(idx)), "universe_drugs": len(self.t.keys),
                "characterised_pairs": int(len(pairs)),
                "risk_finding_pairs": int(np.nansum(risk)),
                "any_finding_pairs": int(np.nansum(anyf))}


# --------------------------------------------------------------------- CLSDEG

def atc_level4(keys: list[str]) -> dict[str, set[str]]:
    """drug_key -> ATC level-4 codes (RxClass, the ingredient's own), cached on disk.

    Reuses scripts/atc_ceiling.py's fetcher so the codes are the ones that
    script's CLSDEG used. A network call is made only for keys not yet cached."""
    path = CACHE / "atc_level4.json"
    CACHE.mkdir(parents=True, exist_ok=True)
    have = json.loads(path.read_text()) if path.exists() else {}
    need = [k for k in keys if k not in have]
    if need:
        spec = importlib.util.spec_from_file_location("atc_ceiling", ROOT / "scripts" / "atc_ceiling.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["atc_ceiling"] = mod
        spec.loader.exec_module(mod)
        for k, v in mod.atc_level4(need).items():
            have[k] = sorted(v)
        path.write_text(json.dumps(have))
    return {k: set(have.get(k, [])) for k in keys}


def clsdeg_scores(inp: B.BaselineInputs, level4: dict[str, set[str]],
                  prefix: int) -> tuple[np.ndarray, np.ndarray]:
    """Class-level training degree: per drug, the mean training degree of the
    TRAINING drugs sharing each of its ATC codes (averaged over its codes); per
    pair, the sum. No interaction label is used beyond the degree B1 already
    uses. Returns (pair scores, per-drug 'has a code' mask)."""
    codes = [{c[:prefix] for c in level4.get(k, set())} for k in inp.drug_keys]
    by_code: dict[str, list[float]] = defaultdict(list)
    for t in inp.train_drugs:
        for c in codes[t]:
            by_code[c].append(float(inp.degree_train[t]))
    code_deg = {c: float(np.mean(v)) for c, v in by_code.items()}
    drug = np.array([np.mean([code_deg[c] for c in cs if c in code_deg])
                     if any(c in code_deg for c in cs) else 0.0 for cs in codes])
    has = np.array([bool(cs) for cs in codes])
    return drug[inp.pairs[:, 0]] + drug[inp.pairs[:, 1]], has


# ----------------------------------------------------------------- A6 model

def _make_iter(feat, pairs, y, fps, desc):
    import xgboost as xgb
    from ddi.models import pairwise as P

    class It(xgb.core.DataIter):
        def __init__(self):
            self.i = 0
            super().__init__()

        def reset(self):
            self.i = 0

        def next(self, input_data):
            if self.i >= len(pairs):
                return 0
            lo, hi = self.i, min(self.i + P.BATCH, len(pairs))
            input_data(data=feat(pairs[lo:hi], fps, desc), label=y[lo:hi])
            self.i = hi
            return 1
    return It()


def a6_batch(table: PropertyTable):
    from ddi.models import pairwise as P

    def feat(pairs, fps, desc):
        return np.concatenate([P.build_batch(pairs, fps, desc),
                               table.feature_block(pairs)], axis=1).astype(np.float32)
    return feat


def train_a6(table, train_pairs, train_y, val_pairs, val_y, fps, desc, drug_max, *,
             params: dict, seed: int, use_gpu: bool):
    """P2's fit, unchanged except for the extra property columns: same
    objective, early stopping on validation AUPRC, isotonic calibration on the
    validation fold."""
    import xgboost as xgb
    from sklearn.isotonic import IsotonicRegression
    from ddi.models import pairwise as P

    feat = a6_batch(table)
    p = {**P.PARAMS, **params, "seed": seed}
    if use_gpu:
        p["device"] = "cuda"
    dtrain = xgb.QuantileDMatrix(_make_iter(feat, train_pairs, train_y, fps, desc))
    dval = xgb.QuantileDMatrix(_make_iter(feat, val_pairs, val_y, fps, desc), ref=dtrain)
    booster = xgb.train(p, dtrain, num_boost_round=P.N_ROUNDS,
                        evals=[(dtrain, "train"), (dval, "val")],
                        early_stopping_rounds=P.EARLY_STOPPING, verbose_eval=False)
    best = booster.best_iteration

    class A6Model(P.P2):
        def raw_scores(self, pairs, fps_, desc_):
            out = np.empty(len(pairs))
            for lo in range(0, len(pairs), P.BATCH):
                hi = min(lo + P.BATCH, len(pairs))
                out[lo:hi] = self.booster.predict(
                    xgb.DMatrix(feat(pairs[lo:hi], fps_, desc_)),
                    iteration_range=(0, self.best_iteration + 1))
            return out

    model = A6Model(booster, None, drug_max, p, best, "p2-props-v1")
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
    iso.fit(model.raw_scores(val_pairs, fps, desc), val_y)
    model.calibrator = iso
    return model


# --------------------------------------------------------------- scores phase

def _chosen() -> dict:
    cfg = json.loads((RESULTS / "p2_chosen_config.json").read_text(encoding="utf-8"))
    return {"radius": int(cfg["radius"]),
            "params": {"max_depth": int(cfg["max_depth"]),
                       "learning_rate": float(cfg["learning_rate"])}}


def _npz(grouping: str, setting: str) -> Path:
    return CACHE / f"scores_{grouping}_{setting}.npz"


def phase_scores() -> None:
    """Everything that does not need a new fit: baselines, CLSDEG, properties,
    rules, and P2's reloaded run-1 scores. Saved per (grouping, setting)."""
    from ddi.evalh import final as F
    CACHE.mkdir(parents=True, exist_ok=True)
    cfg = _chosen()
    for grouping in GROUPINGS:
        d = Data(grouping, cfg["radius"], LABEL)
        table = PropertyTable.build(d.keys)
        level4 = atc_level4(d.keys)
        rules = RuleScorer(table)
        if grouping == GROUPINGS[0]:
            uni = rules.universe_counts()
            (CACHE / "universe.json").write_text(json.dumps(uni, indent=2))
            print("universe:", uni, flush=True)
        drug_max = d.drug_max("S0")
        for setting in SETTINGS:
            inp = d.baseline_inputs(setting)
            pairs, y = inp.pairs, inp.y
            an, asim, sec, secs = B.nearest_two_train_analogues(inp)
            out = {"pairs": pairs, "y": y,
                   "A1": B.b1_degree(inp),
                   "A2": B.b2_similarity_transfer(inp, an, asim, sec, secs)}
            for name, pre in ATC_PREFIX.items():
                s, _ = clsdeg_scores(inp, level4, pre)
                out[name] = s
            for name, m in B.strata(inp).items():
                if name in STRATA:
                    out[f"mask_{name}"] = m
            pm = DOM.pair_domain(drug_max, pairs)
            inside = DOM.in_domain(pm)
            out["inside"] = inside
            elig = table.eligible(pairs)
            out["elig"] = elig
            out["A3"] = np.where(elig, table.overlap(pairs), np.nan)
            out["A4"] = np.where(elig, table.lookup_count(pairs), np.nan)
            out["A8"], out["A8_any"] = rules.score(pairs, elig)
            train_setting = "S0" if setting == "S0" else "S1"
            for seed in SEEDS:
                out[f"A0_seed{seed}"] = np.random.default_rng(seed).random(len(pairs))
                model = F._load_model(grouping, train_setting, seed, cfg["radius"], LABEL)
                probs = np.full(len(pairs), np.nan)
                if inside.any():
                    probs[inside] = model.probabilities(pairs[inside], d.fps, d.desc)
                out[f"A5_seed{seed}"] = probs
            np.savez_compressed(_npz(grouping, setting), **out)
            print(f"scores {grouping} {setting}: {len(pairs)} pairs, "
                  f"{int(elig.sum())} eligible, {int(np.nansum(out['A8']))} A8 fires", flush=True)


def phase_a6() -> None:
    import time
    from ddi.models import pairwise as P
    cfg = _chosen()
    use_gpu = P.gpu_available()
    for grouping in GROUPINGS:
        d = Data(grouping, cfg["radius"], LABEL)
        table = PropertyTable.build(d.keys)
        drug_max = d.drug_max("S0")
        for seed in SEEDS:
            for train_setting, serves in (("S0", ("S0",)), ("S1", ("S1", "S2"))):
                t0 = time.time()
                tp, ty = d.train_pairs(train_setting, seed)
                vp, vy, _ = d.eval_pairs(train_setting, "val")
                model = train_a6(table, tp, ty, vp, vy, d.fps, d.desc, drug_max,
                                 params=cfg["params"], seed=seed, use_gpu=use_gpu)
                print(f"A6 {grouping} seed{seed} {train_setting}: {len(ty)} pairs, "
                      f"{time.time() - t0:.0f}s, best_iter {model.best_iteration}", flush=True)
                for setting in serves:
                    z = np.load(_npz(grouping, setting))
                    pairs, inside = z["pairs"], z["inside"]
                    probs = np.full(len(pairs), np.nan)
                    if inside.any():
                        probs[inside] = model.probabilities(pairs[inside], d.fps, d.desc)
                    np.save(CACHE / f"a6_{grouping}_{setting}_seed{seed}.npy", probs)


# -------------------------------------------------------------- metrics phase

def _load(grouping: str, setting: str, seeds=SEEDS) -> dict:
    z = dict(np.load(_npz(grouping, setting)))
    for s in seeds:
        p = CACHE / f"a6_{grouping}_{setting}_seed{s}.npy"
        z[f"A6_seed{s}"] = np.load(p) if p.exists() else None
    return z


def _seed_scores(z: dict, seed: int, names) -> dict[str, np.ndarray]:
    out = {}
    for n in names:
        v = z.get(f"{n}_seed{seed}", z.get(n))
        if v is not None:
            out[n] = v
    return out


def _row(config, setting, grouping, stratum, population, seed, y, mres, name, **extra):
    mm = mres["marginal"][name]
    return {"config": config, "name": CONFIG_NAMES[config], "status": "run",
            "setting": setting, "grouping": grouping, "stratum": stratum,
            "population": population, "label": LABEL, "seed": seed,
            "n_pairs": len(y), "n_positive": int(y.sum()),
            "prevalence": round(float(y.mean()), 6),
            "auroc": round(mm["auroc"]["point"], 6),
            "auroc_lo": round(mm["auroc"]["lo"], 6), "auroc_hi": round(mm["auroc"]["hi"], 6),
            "auprc": round(mm["auprc"]["point"], 6),
            "auprc_lo": round(mm["auprc"]["lo"], 6), "auprc_hi": round(mm["auprc"]["hi"], 6),
            "n_drugs_effective": mres["n_drugs"], "n_boot": mres["n_boot_used"], **extra}


def blocked_rows(settings=SETTINGS, groupings=GROUPINGS) -> list[dict]:
    return [{"config": c, "name": CONFIG_NAMES[c], "status": BLOCKED_STATUS,
             "setting": s, "grouping": g, "label": LABEL}
            for c in BLOCKED for g in groupings for s in settings]


def phase_metrics(n_boot: int = N_BOOT) -> None:
    ref = {(r["model"], r["setting"], r["grouping"], r["stratum"], int(r["seed"])): r
           for r in csv.DictReader((RESULTS / "p2_results_v1.csv").open(encoding="utf-8"))}
    uni = json.loads((CACHE / "universe.json").read_text())
    banner = coverage_banner(uni["characterised_pairs"], uni["risk_finding_pairs"],
                             uni["characterised_drugs"], uni["universe_drugs"])
    rows, paired, rules_rows, repro = [], [], [], []

    for grouping in GROUPINGS:
        for setting in SETTINGS:
            z = _load(grouping, setting)
            pairs, y, inside, elig = z["pairs"], z["y"], z["inside"], z["elig"]
            for stratum in STRATA:
                base = z[f"mask_{stratum}"]
                m = base & inside
                if m.sum() < MIN_PAIRS or y[m].min() == y[m].max():
                    continue
                yk, pk = y[m], pairs[m]
                ids = np.unique(pk)
                abst = round(float(1 - inside[base].mean()), 4)
                for seed in SEEDS:
                    names = ("A0", "A1", "A2", "A5", "A6", "CLSDEG-L2")
                    sc = {n: v[m] for n, v in _seed_scores(z, seed, names).items()}
                    res = multi_bootstrap(yk, sc, pk, ids, GRADED_COMPARISONS,
                                          n_boot=n_boot, seed=0)
                    for n in sc:
                        rows.append(_row(n, setting, grouping, stratum, "in_domain", seed,
                                         yk, res, n, abstention_rate=abst))
                    for (ca, cb, met), v in res["paired"].items():
                        paired.append({"comparison": f"{ca}-{cb}", "metric": met,
                                       "setting": setting, "grouping": grouping,
                                       "stratum": stratum, "population": "in_domain",
                                       "seed": seed, "label": LABEL, "n_pairs": len(yk),
                                       "n_drugs": res["n_drugs"], **{k: (round(x, 6)
                                       if isinstance(x, float) else x) for k, x in v.items()}})
                    if stratum == "full":                     # reproduction guard
                        for cfg_, mod in (("A1", "B1"), ("A2", "B2"), ("A5", "P2")):
                            r = ref.get((mod, setting, grouping, "full", seed))
                            if r:
                                got = res["marginal"][cfg_]["auroc"]["point"]
                                repro.append((grouping, setting, seed, cfg_,
                                              float(r["auroc"]), got))
                    print(f"metrics {grouping} {setting} {stratum} seed{seed}: "
                          f"{len(yk)} pairs", flush=True)

                # characterised subset: both drugs carry a retrieved metabolic claim
                if stratum in SUBSET_STRATA:
                    ms = m & elig
                    if ms.sum() >= MIN_PAIRS and y[ms].min() != y[ms].max():
                        ys, ps = y[ms], pairs[ms]
                        ids_s = np.unique(ps)
                        for seed in SEEDS:
                            names = ("A1", "A2", "A3", "A4", "A5", "A6", "CLSDEG-L2")
                            sc = {n: v[ms] for n, v in _seed_scores(z, seed, names).items()}
                            res = multi_bootstrap(ys, sc, ps, ids_s, SUBSET_COMPARISONS,
                                                  n_boot=n_boot, seed=0)
                            for n in sc:
                                if n in ("A3", "A4") and seed > 0:
                                    continue
                                rows.append(_row(n, setting, grouping, stratum, "characterised",
                                                 seed, ys, res, n, abstention_rate=abst))
                            for (ca, cb, met), v in res["paired"].items():
                                if ca in ("A3", "A4") and seed > 0:
                                    continue
                                paired.append({"comparison": f"{ca}-{cb}", "metric": met,
                                               "setting": setting, "grouping": grouping,
                                               "stratum": stratum, "population": "characterised",
                                               "seed": seed, "label": LABEL, "n_pairs": len(ys),
                                               "n_drugs": res["n_drugs"],
                                               **{k: (round(x, 6) if isinstance(x, float) else x)
                                                  for k, x in v.items()}})

                # A8 / A4-binary: coverage and precision, separately
                for population, pm_ in (("all", base), ("in_domain", m)):
                    if pm_.sum() < MIN_PAIRS or y[pm_].min() == y[pm_].max():
                        continue
                    ids_p = np.unique(pairs[pm_])
                    el = elig[pm_]
                    yp = y[pm_]
                    for cfg_, fire in (("A8", z["A8"][pm_]),
                                       ("A4-binary", (z["A4"][pm_] > 0).astype(float))):
                        fired = np.nan_to_num(fire) > 0
                        if not fired.any():
                            continue
                        rb = ratio_bootstrap(yp, fired, el, pairs[pm_], ids_p, n_boot=n_boot)
                        k = int(fired.sum())
                        sub = el
                        row = {"config": cfg_, "name": CONFIG_NAMES.get(cfg_, "A4 lookup, any match"),
                               "status": "run", "setting": setting, "grouping": grouping,
                               "stratum": stratum, "population": population, "label": LABEL,
                               "n_pairs": int(pm_.sum()), "n_eligible": int(el.sum()),
                               "n_fired": k, "n_positive": int(yp.sum()),
                               "n_fired_positive": int(yp[fired].sum()),
                               "prevalence_all": round(float(yp.mean()), 6),
                               "prevalence_eligible": round(float(yp[el].mean()), 6),
                               "coverage_of_eligible": round(k / int(el.sum()), 6),
                               "coverage_of_eligible_lo": round(rb["coverage"][0], 6),
                               "coverage_of_eligible_hi": round(rb["coverage"][1], 6),
                               "share_of_all_pairs": round(k / len(yp), 6),
                               "recall_of_positives": round(float(yp[fired].sum() / yp.sum()), 6),
                               "recall_lo": round(rb["recall"][0], 6),
                               "recall_hi": round(rb["recall"][1], 6),
                               "precision": round(float(yp[fired].mean()), 6),
                               "precision_lo": round(rb["precision"][0], 6),
                               "precision_hi": round(rb["precision"][1], 6),
                               "lift": round(float(yp[fired].mean() / yp[el].mean()), 4),
                               "lift_lo": round(rb["lift"][0], 4),
                               "lift_hi": round(rb["lift"][1], 4),
                               "n_drugs_effective": rb["n_drugs"],
                               "coverage_note": banner}
                        # coverage-matched precision of the graded configs, same pairs
                        for ref_name in ("A1", "A2"):
                            row[f"precision_at_k_{ref_name}"] = round(
                                precision_at_k(yp[sub], z[ref_name][pm_][sub], k), 6)
                        for seed in SEEDS:
                            for ref_name in ("A5", "A6"):
                                s = _seed_scores(z, seed, (ref_name,)).get(ref_name)
                                if s is None:
                                    continue
                                ss = s[pm_][sub]
                                okk = ~np.isnan(ss)
                                row[f"precision_at_k_{ref_name}_seed{seed}"] = (
                                    round(precision_at_k(yp[sub][okk], ss[okk], k), 6)
                                    if okk.sum() >= k else None)
                        rules_rows.append(row)

    bad = [(g, s, sd, c, a, b) for g, s, sd, c, a, b in repro if abs(a - b) > 5e-4]
    (RESULTS / "ablation_reproduction_check_v1.csv").write_text(
        "grouping,setting,seed,config,committed_auroc,recomputed_auroc\n" + "\n".join(
            f"{g},{s},{sd},{c},{a:.6f},{b:.6f}" for g, s, sd, c, a, b in repro) + "\n",
        encoding="utf-8")
    if bad:
        raise RuntimeError(f"reproduction check failed for {len(bad)} cells: {bad[:3]}")

    rows += blocked_rows()
    for g in GROUPINGS:
        for s in SETTINGS:
            for c in BLOCKED:
                rules_rows.append({"config": c, "name": CONFIG_NAMES[c],
                                   "status": BLOCKED_STATUS, "setting": s, "grouping": g,
                                   "label": LABEL, "coverage_note": banner})
    _write(RESULTS / "ablation_stage1_v1.csv", rows)
    _write(RESULTS / "ablation_stage1_paired_v1.csv", paired)
    _write(RESULTS / "ablation_rules_v1.csv", rules_rows)
    print(f"wrote {len(rows)} rows, {len(paired)} paired, {len(rules_rows)} rule rows; "
          f"reproduction check passed on {len(repro)} cells", flush=True)


def phase_clsdeg(n_boot: int = N_BOOT) -> None:
    """results/clsdeg_v1.csv: the class-level degree control on every harness
    pair (the population of baselines_ci_v1.csv), with B1 on the same line."""
    rows = []
    for grouping in GROUPINGS:
        for setting in SETTINGS:
            z = _load(grouping, setting)
            pairs, y = z["pairs"], z["y"]
            for stratum in STRATA:
                m = z[f"mask_{stratum}"]
                if m.sum() < MIN_PAIRS or y[m].min() == y[m].max():
                    continue
                sc = {"B1": z["A1"][m], "CLSDEG-L1": z["CLSDEG-L1"][m],
                      "CLSDEG-L2": z["CLSDEG-L2"][m]}
                ids = np.unique(pairs[m])
                res = multi_bootstrap(y[m], sc, pairs[m], ids,
                                      [("CLSDEG-L1", "B1"), ("CLSDEG-L2", "B1")],
                                      n_boot=n_boot, seed=0)
                for name in ("CLSDEG-L1", "CLSDEG-L2"):
                    mm = res["marginal"][name]
                    row = {"model": name, "setting": setting, "grouping": grouping,
                           "stratum": stratum, "label": LABEL, "population": "all",
                           "n_pairs": int(m.sum()), "n_positive": int(y[m].sum()),
                           "prevalence": round(float(y[m].mean()), 6),
                           "auroc": round(mm["auroc"]["point"], 6),
                           "auroc_lo": round(mm["auroc"]["lo"], 6),
                           "auroc_hi": round(mm["auroc"]["hi"], 6),
                           "auprc": round(mm["auprc"]["point"], 6),
                           "auprc_lo": round(mm["auprc"]["lo"], 6),
                           "auprc_hi": round(mm["auprc"]["hi"], 6),
                           "b1_auroc": round(res["marginal"]["B1"]["auroc"]["point"], 6),
                           "n_drugs_effective": res["n_drugs"], "n_boot": res["n_boot_used"]}
                    for met in ("auroc", "auprc"):
                        v = res["paired"][(name, "B1", met)]
                        row[f"delta_vs_b1_{met}"] = round(v["observed_delta"], 6)
                        row[f"delta_vs_b1_{met}_lo"] = round(v["lo"], 6)
                        row[f"delta_vs_b1_{met}_hi"] = round(v["hi"], 6)
                    rows.append(row)
                print(f"clsdeg {grouping} {setting} {stratum}", flush=True)
    _write(RESULTS / "clsdeg_v1.csv", rows)


def _write(path: Path, rows: list[dict]) -> None:
    if path.exists():
        raise FileExistsError(f"{path} exists; refusing to overwrite (new files only)")
    cols: list[str] = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    cmd = args[0] if args else ""
    fns = {"scores": phase_scores, "a6": phase_a6, "metrics": phase_metrics,
           "clsdeg": phase_clsdeg, "report": phase_report}
    if cmd not in fns:
        raise SystemExit(f"usage: python -m ddi.evalh.ablation {{{'|'.join(fns)}}}")
    fns[cmd]()



# ------------------------------------------------------------ report / figure

SERIES = (("A5", "P2 (A5)", "#257de0"), ("A1", "Degree (A1)", "#f47230"),
          ("A2", "Similarity transfer (A2)", "#00b894"),
          ("CLSDEG-L2", "Class degree (CLSDEG)", "#ee7fac"))


def _f(v, n=3):
    try:
        return f"{float(v):.{n}f}"
    except (TypeError, ValueError):
        return "-"


def phase_report() -> None:
    """reports/ablation_stage1.md and reports/ablation_collapse_stage1.png,
    both generated from the results CSVs written by `metrics`."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rd = lambda n: list(csv.DictReader((RESULTS / n).open(encoding="utf-8")))  # noqa: E731
    main, rules, paired = rd("ablation_stage1_v1.csv"), rd("ablation_rules_v1.csv"), \
        rd("ablation_stage1_paired_v1.csv")
    uni = json.loads((CACHE / "universe.json").read_text())
    banner = coverage_banner(uni["characterised_pairs"], uni["risk_finding_pairs"],
                             uni["characterised_drugs"], uni["universe_drugs"])

    def pick(config, setting, grouping, stratum, population="in_domain", seed="0"):
        for r in main:
            if (r["config"], r["setting"], r["grouping"], r["stratum"], r.get("population"),
                    r.get("seed")) == (config, setting, grouping, stratum, population, seed):
                return r
        return None

    # ---- figure: AUROC by split (left), A8 coverage / precision (right)
    fig, axes = plt.subplots(2, 2, figsize=(11, 8), constrained_layout=True)
    ink, ink2 = "#191919", "#666666"
    for gi, grouping in enumerate(GROUPINGS):
        ax = axes[gi, 0]
        for config, label, colour in SERIES:
            xs, ys, lo, hi = [], [], [], []
            for si, s in enumerate(SETTINGS):
                r = pick(config, s, grouping, "controlled")
                if r and r["auroc"] != "":
                    xs.append(si); ys.append(float(r["auroc"]))
                    lo.append(float(r["auroc"]) - float(r["auroc_lo"]))
                    hi.append(float(r["auroc_hi"]) - float(r["auroc"]))
            if xs:
                ax.errorbar(xs, ys, yerr=[lo, hi], color=colour, marker="o", ms=7, lw=2,
                            capsize=3, label=label, mfc=colour, mec="white")
        ax.axhline(0.5, color="#bbbbbb", lw=1, ls=":")
        ax.set_xticks(range(3), ["S0 both seen", "S1 one unseen", "S2 both unseen"])
        ax.set_ylim(0.3, 1.0)
        ax.set_ylabel("AUROC, controlled stratum, in domain", color=ink2)
        ax.set_title(f"{grouping}: structure-based and degree controls", loc="left", color=ink)
        ax.annotate("A1 is 0.5 on S2 by construction", (2, 0.5), (1.15, 0.36), color=ink2,
                    fontsize=8, arrowprops={"arrowstyle": "-", "color": "#bbbbbb"})
        ax.legend(frameon=False, fontsize=8, loc="upper right")
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        ax = axes[gi, 1]
        for si, s in enumerate(SETTINGS):
            r = next((x for x in rules if x["config"] == "A8" and x["setting"] == s
                      and x["grouping"] == grouping and x["stratum"] == "full"
                      and x["population"] == "all"), None)
            if not r:
                continue
            p, lo_, hi_ = float(r["precision"]), float(r["precision_lo"]), float(r["precision_hi"])
            thin = int(r["n_fired"]) < 30
            ax.errorbar([si], [p], yerr=[[p - lo_], [hi_ - p]], color="#6a4ce2", marker="o",
                        ms=8, capsize=3, lw=2, mfc="white" if thin else "#6a4ce2",
                        label="A8 precision (hollow: under 30 firings)" if si == 0 else None)
            ax.plot([si - .25, si + .25], [float(r["prevalence_eligible"])] * 2, color="#999999",
                    lw=2, label="prevalence, characterised pairs" if si == 0 else None)
            ax.text(si, 0.1, f"covers {100 * float(r['coverage_of_eligible']):.0f}% of\n"
                    f"characterised pairs\n({int(r['n_fired'])} fired)", ha="center", fontsize=8,
                    color=ink2)
        ax.set_xticks(range(3), ["S0", "S1", "S2"])
        ax.set_ylim(0, 1.05)
        ax.set_ylabel("precision (documented share of firings)", color=ink2)
        ax.set_title(f"{grouping}: A8 rules, all pairs, full stratum", loc="left", color=ink)
        ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
        ax.set_ylim(0, 1.3)
        ax.legend(frameon=False, fontsize=8, loc="upper right")
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
    fig.suptitle("Collapse across splits, S0 to S2 (label_major, seed 0, 95% drug-clustered "
                 "intervals)", x=0.01, ha="left", color=ink)
    fig.text(0.01, -0.02, "A8 uses the held-out drugs' retrieved properties: a Path B series, "
             "not a cold-start test. A7, A9, A10: " + BLOCKED_STATUS + ". " + banner, fontsize=7, color=ink2, wrap=True)
    REPORTS.mkdir(exist_ok=True)
    out_png = REPORTS / "ablation_collapse_stage1.png"
    fig.savefig(out_png, dpi=160, bbox_inches="tight", facecolor="white")

    # ---- markdown
    L = ["# A-series ablation, stage 1", "",
         "A0-A6 and A8, CLSDEG, and the collapse data. **A7, A9, A10: " + BLOCKED_STATUS + ".** "
         "Generated by `python -m ddi.evalh.ablation report` from results/ablation_*.csv; every "
         "number below is read from those files.", "", f"**{banner}**", "",
         "Numbering: S0 both drugs seen (pair held out), S1 one unseen, S2 both unseen. "
         "Label `label_major`; evaluation negatives are every unrecorded pair (unrecorded, not "
         "established non-interacting). Seeds 0, 1, 2; intervals are drug-clustered, 1000 draws. "
         "Overlapping intervals are reported as overlapping.", "",
         "## Graded configurations, in-domain pairs, stratum `controlled`, seed 0", "",
         "| setting | grouping | config | AUROC [95% CI] | AUPRC [95% CI] | prevalence | n pairs |",
         "|---|---|---|---|---|---|---|"]
    for s in SETTINGS:
        for g in GROUPINGS:
            for c in ("A0", "A1", "A2", "A5", "A6", "CLSDEG-L2"):
                r = pick(c, s, g, "controlled")
                if r:
                    L.append(f"| {s} | {g} | {c} {CONFIG_NAMES[c]} | {_f(r['auroc'])} "
                             f"[{_f(r['auroc_lo'])}, {_f(r['auroc_hi'])}] | {_f(r['auprc'])} "
                             f"[{_f(r['auprc_lo'])}, {_f(r['auprc_hi'])}] | {_f(r['prevalence'])} "
                             f"| {r['n_pairs']} |")
    L += ["", "## Paired differences, seed 0, stratum `controlled`, in-domain", "",
          "| setting | grouping | comparison | metric | delta [95% CI] | interval excludes 0 |",
          "|---|---|---|---|---|---|"]
    for r in paired:
        if r["stratum"] == "controlled" and r["population"] == "in_domain" and r["seed"] == "0":
            L.append(f"| {r['setting']} | {r['grouping']} | {r['comparison']} | {r['metric']} | "
                     f"{_f(r['observed_delta'])} [{_f(r['lo'])}, {_f(r['hi'])}] | "
                     f"{'yes' if r['excludes_zero'] == 'True' else 'no'} |")
    L += ["", "## Characterised pairs (both drugs carry a retrieved metabolic claim), stratum `full`, seed 0",
          "", "| setting | grouping | config | AUROC [95% CI] | AUPRC | n pairs |", "|---|---|---|---|---|---|"]
    for s in SETTINGS:
        for g in GROUPINGS:
            for c in ("A1", "A2", "A3", "A4", "A5", "A6", "CLSDEG-L2"):
                r = pick(c, s, g, "full", "characterised")
                if r:
                    L.append(f"| {s} | {g} | {c} | {_f(r['auroc'])} [{_f(r['auroc_lo'])}, "
                             f"{_f(r['auroc_hi'])}] | {_f(r['auprc'])} | {r['n_pairs']} |")
    L += ["", "## A8 (and A4 any-match): coverage and precision, never combined", "",
          "| setting | grouping | config | stratum / population | fired | coverage of characterised | recall of positives | precision [95% CI] | prevalence (characterised) | lift [95% CI] |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rules:
        if r.get("status") == "run" and r["stratum"] in ("full", "controlled"):
            L.append(f"| {r['setting']} | {r['grouping']} | {r['config']} | {r['stratum']} / "
                     f"{r['population']} | {r['n_fired']} | {_f(r['coverage_of_eligible'])} | "
                     f"{_f(r['recall_of_positives'])} | {_f(r['precision'])} "
                     f"[{_f(r['precision_lo'])}, {_f(r['precision_hi'])}] | "
                     f"{_f(r['prevalence_eligible'])} | {_f(r['lift'], 2)} "
                     f"[{_f(r['lift_lo'], 2)}, {_f(r['lift_hi'], 2)}] |")
    L += ["", "## Blocked configurations", "",
          "| config | name | status |", "|---|---|---|"]
    L += [f"| {c} | {CONFIG_NAMES[c]} | {BLOCKED_STATUS} |" for c in BLOCKED]
    L += ["", f"![collapse](ablation_collapse_stage1.png)", ""]
    (REPORTS / "ablation_stage1.md").write_text("\n".join(L), encoding="utf-8")
    print("wrote reports/ablation_stage1.md and", out_png)


if __name__ == "__main__":
    main()
