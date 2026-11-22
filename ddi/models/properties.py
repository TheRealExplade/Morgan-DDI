"""P1 — property prediction, scoped to CYP3A.

THE NEGATIVE CLASS IS THE WHOLE PROBLEM, and it is why this model is small.

Both FDA pages state they are not exhaustive, so absence from them is not
evidence of absence (invariant 2): the 1,749 drugs in the graph that FDA never
mentions are *uncharacterised*, not negative. Training on them would measure
"is this drug famous enough for FDA to have listed it", which fingerprints
predict quite well and which is not pharmacology.

So the training universe is the 228 drugs that carry at least one retrieved
claim. Within that set a drug that FDA graded for other enzymes but did not
place among CYP3A substrates was looked at by the curators and left out. That
is weak negative evidence — it is not a measurement, and a reader must be told
so — but it is real, and it is the honest version of this experiment:

    among drugs FDA has characterised, does structure predict CYP3A status?

Two negative pools are reported, never averaged:

* ``any_claim``   (primary) a drug with any retrieved claim at all.
* ``same_field``  (stricter) a drug graded for the SAME field on another
                  enzyme — e.g. a known CYP2D6 substrate is a CYP3A-substrate
                  negative. Fewer drugs, stronger evidence of consideration.

The effective sample size is in the dozens of drugs, so intervals are wide by
construction and are reported as such. A result that only looks good because
its interval is wide is not a result.

Splits are READ from ``splits/v1`` and never written: P1's held-out drugs are
the same drugs P2 holds out, so the two models' claims are comparable and
neither can be flattered by its own split.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

from ddi.contracts.records import PropertyClaim, Provenance, Representation
from ddi.data.properties import STRENGTH_ORDER
from ddi.data.store import Store, default_store, property_claims
from ddi.evalh.splits import GROUPINGS, load as load_split
from ddi.models.domain import MIN_TANIMOTO, max_train_tanimoto, tanimoto_matrix

P1_VERSION = "p1-v1"
REPORTS = Path("reports")

# Scoped to CYP3A: the only enzyme with label support in the tens
# (60 substrates, 45 inhibitors). Every other FDA label has 1-21 drugs, and
# CYP2D6 induction has none -- see reports/dataset_card.md. Adding them would
# add rows to a table, not evidence.
TARGETS = (("cyp_substrate", "CYP3A"), ("cyp_inhibitor", "CYP3A"))
NEGATIVE_POOLS = ("any_claim", "same_field")
C_GRID = (0.01, 0.1, 1.0)          # chosen on validation, by AUPRC
# ONE seed, deliberately. P2 runs three because its negatives are resampled;
# nothing in P1's training is stochastic -- lbfgs on a fixed design matrix with
# a fixed split is deterministic, and three seeds produced three identical rows
# when this was first run. The seed here only drives the bootstrap.
SEEDS = (0,)

# THREE APPLICABILITY-DOMAIN MODES, all reported side by side, because
# "cannot be assessed" and "has no signal" are different findings and a
# filtered-only table cannot tell them apart.
#
# off         score every test drug. Measures whether the model learned
#             anything at all. Claims are NOT emitted this way — it is an
#             evaluation mode, not an operating mode.
# fixed       Tanimoto 0.3, P2's convention. A borrowed constant.
# percentile  the 10th percentile of the TRAINING drugs' own nearest-neighbour
#             similarities. Adapts to how dense this space actually is rather
#             than importing a threshold from a denser dataset.
AD_MODES = ("off", "fixed", "percentile")
AD_PERCENTILE = 10.0


# --------------------------------------------------------------- the dataset

@dataclass
class Dataset:
    """One (field, value) label over the characterised universe."""
    field: str
    value: str
    negative_pool: str
    keys: list[str]                  # drug_keys, aligned to X and y
    names: list[str]
    X: np.ndarray                    # (D, 1024) ECFP4 bits
    y: np.ndarray                    # (D,) 1 positive, 0 negative
    strength: list[str]              # the positive's grade, "" for negatives
    in_split: np.ndarray             # bool: present in splits/v1

    def __len__(self) -> int:
        return len(self.keys)


def characterised(store: Store) -> dict[str, list[tuple[str, str]]]:
    """drug_key -> its retrieved (field, value) claims. The universe.

    Only ``retrieved`` claims count. A predicted claim in the store (P1's own
    output, once it is written back) must never become P1's training label.
    """
    out: dict[str, list[tuple[str, str]]] = {}
    with store.engine.connect() as c:
        rows = c.execute(property_claims.select()).all()
    for r in rows:
        if r.prov_kind == "retrieved":
            out.setdefault(r.drug_key, []).append((r.field, r.value))
    return out


def build_dataset(store: Store, field_name: str, value: str, *,
                  negative_pool: str = "any_claim") -> Dataset:
    if negative_pool not in NEGATIVE_POOLS:
        raise ValueError(f"negative_pool must be one of {NEGATIVE_POOLS}")
    claims = characterised(store)
    split_keys = set(load_split("butina").universe)
    keys, names, rows, y, strengths, in_split = [], [], [], [], [], []
    with store.engine.connect() as c:
        graded = {(r.drug_key, r.field, r.value): r.strength
                  for r in c.execute(property_claims.select()).all()}
    for key in sorted(claims):
        drug = store.get_drug(key)
        if drug is None or drug.inchikey is None:
            continue
        rep = _representation(store, drug)
        if rep is None:
            continue                      # no structure: Path D, not P1's business
        positive = (field_name, value) in claims[key]
        if not positive and negative_pool == "same_field" \
                and not any(f == field_name for f, _ in claims[key]):
            continue                      # never graded on this field: not a negative
        keys.append(key)
        names.append(drug.canonical_name)
        rows.append(rep.ecfp4_bits)
        y.append(int(positive))
        strengths.append(graded.get((key, field_name, value), "") if positive else "")
        in_split.append(key in split_keys)
    return Dataset(field=field_name, value=value, negative_pool=negative_pool, keys=keys,
                   names=names, X=np.array(rows, dtype=np.float32),
                   y=np.array(y, dtype=int), strength=strengths,
                   in_split=np.array(in_split, dtype=bool))


def _representation(store: Store, drug) -> Representation | None:
    from ddi.data.chem.features import REPRESENTATION_VERSION, featurize
    rep = store.get_representation(drug.inchikey, REPRESENTATION_VERSION)
    return rep if rep is not None else featurize(drug, store=store)


def fold_assignment(ds: Dataset, grouping: str) -> np.ndarray:
    """Each drug's fold, read from splits/v1. A characterised drug that is not
    in the split (it has no documented interaction, so E1 never saw it) can
    only be used for TRAINING: it was never held out, so scoring it would be
    scoring a drug whose absence from the test set was not a decision."""
    split = load_split(grouping)
    return np.array([split.fold.get(k, "train") for k in ds.keys], dtype=object)


# ------------------------------------------------------------------- model

@dataclass
class P1Model:
    """L2 logistic regression on ECFP4 bits. Deliberately the simplest thing
    that can work: with ~150 training drugs, a boosted ensemble would fit the
    split, not the chemistry."""
    field: str
    value: str
    coef: list[float]
    intercept: float
    C: float
    train_keys: list[str]
    train_fps: list[list[int]] = field(default_factory=list, repr=False)
    model_version: str = P1_VERSION

    @classmethod
    def fit(cls, ds: Dataset, train: np.ndarray, C: float, seed: int = 0) -> P1Model:
        clf = LogisticRegression(C=C, max_iter=5000, class_weight="balanced",
                                 random_state=seed)
        clf.fit(ds.X[train], ds.y[train])
        return cls(field=ds.field, value=ds.value, coef=clf.coef_[0].tolist(),
                   intercept=float(clf.intercept_[0]), C=C,
                   train_keys=[ds.keys[i] for i in np.flatnonzero(train)],
                   train_fps=[[int(b) for b in row] for row in ds.X[train]])

    def probability(self, X: np.ndarray) -> np.ndarray:
        z = X @ np.asarray(self.coef, dtype=np.float64) + self.intercept
        return 1.0 / (1.0 + np.exp(-z))

    def max_train_tanimoto(self, X: np.ndarray) -> np.ndarray:
        ref = np.asarray(self.train_fps, dtype=np.float32)
        return tanimoto_matrix(np.asarray(X, dtype=np.float32), ref).max(axis=1)

    def claims_for(self, drug_key: str, rep: Representation, *,
                   threshold: float = 0.5) -> list[PropertyClaim]:
        """P1's contract: a Representation in, PropertyClaims out.

        Outside the applicability domain it emits NOTHING — not a weak claim,
        not a low-confidence one. A fingerprint model asked about a molecule
        unlike anything it trained on answers confidently from nowhere, and
        the honest report of that is "outside the model's applicability
        domain — not assessed", which only exists if no claim was made.
        """
        X = np.array([rep.ecfp4_bits], dtype=np.float32)
        if float(self.max_train_tanimoto(X)[0]) < MIN_TANIMOTO:
            return []
        p = float(self.probability(X)[0])
        if p < threshold:
            return []                   # below the reporting threshold
        return [PropertyClaim(
            field=self.field, value=self.value, strength="unknown",
            provenance=Provenance(kind="predicted", source=f"model:{self.model_version}",
                                  confidence=round(p, 4),
                                  model_version=self.model_version))]

    def to_json(self) -> dict:
        d = asdict(self)
        d.pop("train_fps")              # the reference set is rebuilt from the store
        return d


# ------------------------------------------------------------- comparators

def training_density(X: np.ndarray, train: np.ndarray) -> np.ndarray:
    """Each training drug's nearest-neighbour similarity to the rest of the
    training set, self excluded. The empirical density of the space the model
    was actually fitted in."""
    sim = tanimoto_matrix(X[train], X[train])
    np.fill_diagonal(sim, 0.0)
    return sim.max(axis=1)


def domain_threshold(mode: str, X: np.ndarray, train: np.ndarray) -> float:
    """The similarity a test drug must reach to be assessed."""
    if mode == "off":
        return float("-inf")
    if mode == "fixed":
        return MIN_TANIMOTO
    if mode == "percentile":
        return float(np.percentile(training_density(X, train), AD_PERCENTILE))
    raise ValueError(f"unknown applicability-domain mode {mode!r}")


def nearest_analogue_scores(ds: Dataset, train: np.ndarray, test: np.ndarray) -> np.ndarray:
    """B2 for properties: score a drug by its similarity to the most similar
    POSITIVE training drug. If structure-based prediction cannot beat "it
    looks like a known CYP3A substrate", it has not earned its complexity."""
    pos = train[ds.y[train] == 1]
    if len(pos) == 0:
        return np.zeros(len(test))
    return tanimoto_matrix(ds.X[test], ds.X[pos]).max(axis=1)


def heaviest_atom_count_scores(ds: Dataset, test: np.ndarray) -> np.ndarray:
    """A deliberately stupid comparator: number of set bits, a proxy for
    molecular size. CYP3A prefers large lipophilic molecules, so this is the
    "did we learn anything beyond size" check."""
    return ds.X[test].sum(axis=1)


# ------------------------------------------------------------- evaluation

def bootstrap_ci(y: np.ndarray, s: np.ndarray, metric, n_boot: int = 2000,
                 seed: int = 0, alpha: float = 0.05) -> tuple[float, float]:
    """Resample DRUGS with replacement. The unit of analysis is the drug, so
    no clustering is needed here — unlike the pair models, where it is."""
    rng = np.random.default_rng(seed)
    stats = []
    for _ in range(n_boot):
        idx = rng.integers(0, len(y), len(y))
        yi = y[idx]
        if yi.sum() in (0, len(yi)):
            continue
        stats.append(metric(yi, s[idx]))
    if len(stats) < n_boot // 4:
        return float("nan"), float("nan")
    return tuple(float(x) for x in np.quantile(stats, [alpha / 2, 1 - alpha / 2]))


@dataclass
class P1Result:
    ad_mode: str
    ad_threshold: float
    status: str          # ok | no_test_positives | single_class_in_train
                         # | all_abstained | single_class_after_domain
    field: str
    value: str
    negative_pool: str
    grouping: str
    seed: int
    C: float
    n_train: int
    n_val: int
    n_test: int
    n_test_positive: int
    n_test_abstained: int
    abstention_rate: float
    prevalence: float
    auroc: float
    auroc_lo: float
    auroc_hi: float
    auprc: float
    auprc_lo: float
    auprc_hi: float
    # NO-CHEMISTRY CONTROLS, MANDATORY on every stratum of every future P1
    # variant. The size-only control is what showed that P1's unfiltered
    # substrate signal was molecular size rather than chemistry; a model
    # reported without its controls cannot be read at all.
    baseline_nn_auroc: float
    baseline_size_auroc: float
    baseline_prevalence_auroc: float      # 0.5 by construction: a constant score
    baseline_prevalence_auprc: float      # the base rate: AUPRC's real floor
    paired_delta_vs_nn: float
    paired_delta_lo: float
    paired_delta_hi: float


def _auroc(y, s):
    from sklearn.metrics import roc_auc_score
    return float(roc_auc_score(y, s))


def _auprc(y, s):
    from sklearn.metrics import average_precision_score
    return float(average_precision_score(y, s))


_NAN = float("nan")


def _empty(status: str, ds: Dataset, grouping: str, seed: int, ad_mode: str = "fixed",
           ad_threshold: float = MIN_TANIMOTO, **kw) -> P1Result:
    """A stratum that cannot be scored is REPORTED as such, never dropped:
    a table that silently omits its degenerate cells reads as if they were
    never tried."""
    base = dict(ad_mode=ad_mode, ad_threshold=round(ad_threshold, 4), status=status,
                field=ds.field, value=ds.value,
                negative_pool=ds.negative_pool, grouping=grouping, seed=seed, C=_NAN,
                n_train=0, n_val=0, n_test=0, n_test_positive=0, n_test_abstained=0,
                abstention_rate=_NAN, prevalence=_NAN, auroc=_NAN, auroc_lo=_NAN,
                auroc_hi=_NAN, auprc=_NAN, auprc_lo=_NAN, auprc_hi=_NAN,
                baseline_nn_auroc=_NAN, baseline_size_auroc=_NAN,
                baseline_prevalence_auroc=_NAN, baseline_prevalence_auprc=_NAN,
                paired_delta_vs_nn=_NAN,
                paired_delta_lo=_NAN, paired_delta_hi=_NAN)
    return P1Result(**{**base, **kw})


def evaluate(ds: Dataset, grouping: str, seed: int, ad_mode: str = "fixed") -> P1Result:
    folds = fold_assignment(ds, grouping)
    train = np.flatnonzero(folds == "train")
    val = np.flatnonzero(folds == "val")
    test = np.flatnonzero(folds == "test")
    counts = dict(n_train=len(train), n_val=len(val), n_test=len(test),
                  n_test_positive=int(ds.y[test].sum()) if len(test) else 0)
    thr = domain_threshold(ad_mode, ds.X, train) if len(train) else MIN_TANIMOTO
    ad = dict(ad_mode=ad_mode, ad_threshold=thr)
    if len(test) == 0 or ds.y[test].sum() == 0:
        return _empty("no_test_positives", ds, grouping, seed, **ad, **counts)
    if len(train) == 0 or ds.y[train].sum() in (0, len(train)):
        # one class in training: a classifier cannot be fitted, and the right
        # answer is to say so rather than to crash or to fall back to a
        # constant predictor that would score 0.5 and look like a result.
        return _empty("single_class_in_train", ds, grouping, seed, **ad, **counts)

    # C chosen on VALIDATION only; test is untouched until it is scored once.
    best_c, best = C_GRID[0], -1.0
    for C in C_GRID:
        m = P1Model.fit(ds, train, C, seed=seed)
        if len(val) and 0 < ds.y[val].sum() < len(val):
            score = _auprc(ds.y[val], m.probability(ds.X[val]))
        else:
            score = 0.0
        if score > best:
            best_c, best = C, score
    model = P1Model.fit(ds, train, best_c, seed=seed)

    # Applicability domain, applied before any metric is computed.
    dom = max_train_tanimoto(ds.X, train)
    keep = test[dom[test] >= thr]
    abstained = len(test) - len(keep)
    counts["n_test_abstained"] = abstained
    counts["abstention_rate"] = round(abstained / len(test), 4)
    if len(keep) == 0:
        return _empty("all_abstained", ds, grouping, seed, **ad, **counts)
    if ds.y[keep].sum() in (0, len(keep)):
        # every surviving drug has the same label: AUROC is undefined and
        # AUPRC would read 1.0 by construction. Neither is a measurement.
        return _empty("single_class_after_domain", ds, grouping, seed, **ad,
                      prevalence=round(float(ds.y[keep].mean()), 4), **counts)

    y = ds.y[keep]
    p = model.probability(ds.X[keep])
    nn = nearest_analogue_scores(ds, train, keep)
    size = heaviest_atom_count_scores(ds, keep)

    rng = np.random.default_rng(seed + 991)
    deltas = []
    for _ in range(2000):
        idx = rng.integers(0, len(y), len(y))
        yi = y[idx]
        if yi.sum() in (0, len(yi)):
            continue
        deltas.append(_auroc(yi, p[idx]) - _auroc(yi, nn[idx]))
    d_lo, d_hi = (np.quantile(deltas, [0.025, 0.975]) if deltas else (float("nan"),) * 2)

    a_lo, a_hi = bootstrap_ci(y, p, _auroc, seed=seed)
    pr_lo, pr_hi = bootstrap_ci(y, p, _auprc, seed=seed)
    return P1Result(
        ad_mode=ad_mode, ad_threshold=round(thr, 4), status="ok",
        field=ds.field, value=ds.value, negative_pool=ds.negative_pool, grouping=grouping,
        seed=seed, C=best_c, n_train=len(train), n_val=len(val), n_test=len(test),
        n_test_positive=int(ds.y[test].sum()), n_test_abstained=abstained,
        abstention_rate=round(abstained / len(test), 4),
        prevalence=round(float(y.mean()), 4),
        auroc=round(_auroc(y, p), 4), auroc_lo=round(a_lo, 4), auroc_hi=round(a_hi, 4),
        auprc=round(_auprc(y, p), 4), auprc_lo=round(pr_lo, 4), auprc_hi=round(pr_hi, 4),
        baseline_nn_auroc=round(_auroc(y, nn), 4),
        baseline_size_auroc=round(_auroc(y, size), 4),
        baseline_prevalence_auroc=0.5,
        baseline_prevalence_auprc=round(float(y.mean()), 4),
        paired_delta_vs_nn=round(_auroc(y, p) - _auroc(y, nn), 4),
        paired_delta_lo=round(float(d_lo), 4), paired_delta_hi=round(float(d_hi), 4))


def run(store: Store | None = None) -> dict:
    """Every target x negative pool x grouping x seed. Reports, never writes
    splits and never writes to results/ (Part 6 owns that directory)."""
    store = store or default_store()
    rows: list[P1Result] = []
    universe: dict[str, dict] = {}
    for fld, value in TARGETS:
        for pool in NEGATIVE_POOLS:
            ds = build_dataset(store, fld, value, negative_pool=pool)
            sim = tanimoto_matrix(ds.X, ds.X)
            np.fill_diagonal(sim, 0.0)
            best = sim.max(axis=1)
            universe[f"{fld}:{value}:{pool}"] = {
                "drugs": len(ds), "positives": int(ds.y.sum()),
                # Why abstention is so high here, measured rather than guessed:
                "median_best_neighbour_tanimoto": round(float(np.median(best)), 3),
                "drugs_with_a_neighbour_above_domain": int((best >= MIN_TANIMOTO).sum()),
                "negatives": int((ds.y == 0).sum()),
                "in_splits_v1": int(ds.in_split.sum()),
                "train_only_not_in_splits": int((~ds.in_split).sum()),
                "positive_grades": dict(Counter(s for s in ds.strength if s)),
            }
            for grouping in GROUPINGS:
                for seed in SEEDS:
                    for mode in AD_MODES:
                        rows.append(evaluate(ds, grouping, seed, ad_mode=mode))
    return {"model_version": P1_VERSION, "targets": [f"{f}:{v}" for f, v in TARGETS],
            "universe": universe, "results": [asdict(r) for r in rows]}


def render(report: dict) -> str:
    L = ["# P1 — CYP3A property prediction", "",
         "Scoped to CYP3A: the only enzyme with label support in the tens. The universe is "
         "the drugs FDA has characterised; drugs FDA never mentions are **uncharacterised, "
         "not negative** (invariant 2), so they are not in this experiment at all.", "",
         "The question this answers is therefore the narrow one: *among drugs FDA has "
         "characterised, does structure predict CYP3A status?* The effective sample size is "
         "dozens of drugs and the intervals say so.", "",
         "## Universe", "",
         "| label | pool | drugs | positives | negatives | in splits/v1 | train-only "
         "| median nearest-neighbour Tanimoto | with a neighbour ≥ 0.3 |",
         "|---|---|---|---|---|---|---|---|---|"]
    for k, u in report["universe"].items():
        fld, value, pool = k.split(":")
        L.append(f"| {fld} {value} | {pool} | {u['drugs']} | {u['positives']} | "
                 f"{u['negatives']} | {u['in_splits_v1']} | {u['train_only_not_in_splits']} "
                 f"| {u['median_best_neighbour_tanimoto']} "
                 f"| {u['drugs_with_a_neighbour_above_domain']} |")
    L += ["", "`train-only` drugs are characterised but absent from splits/v1 (no documented "
          "interaction, so E1 never saw them). They can train, never score: their absence "
          "from the test set was not a decision anyone made.", "",
          "## Results", "",
          "Abstention first, as the contract requires: a drug whose nearest training "
          "neighbour is below Tanimoto 0.3 is **not assessed**, and is excluded from every "
          "metric below rather than scored.", "",
          "| label | pool | grouping | AD | thr | status | test | abst. | scored | prev "
          "| AUROC [95%] | AUPRC [95%] | NN-analogue | size-only | Δ vs NN [95%] |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in report["results"]:
        scored = r["n_test"] - r["n_test_abstained"]
        cells = (f"{r['auroc']} [{r['auroc_lo']}, {r['auroc_hi']}] | "
                 f"{r['auprc']} [{r['auprc_lo']}, {r['auprc_hi']}] | "
                 f"{r['baseline_nn_auroc']} | {r['baseline_size_auroc']} | "
                 f"{r['paired_delta_vs_nn']} [{r['paired_delta_lo']}, {r['paired_delta_hi']}]"
                 if r["status"] == "ok" else "not assessed | — | — | — | —")
        thr = "—" if r["ad_mode"] == "off" else r["ad_threshold"]
        L.append(
            f"| {r['field']} {r['value']} | {r['negative_pool']} | {r['grouping']} | "
            f"{r['ad_mode']} | {thr} | {r['status']} | {r['n_test']} | "
            f"{r['n_test_abstained']} | {scored} | {r['prevalence']} | {cells} |")
    L += ["", "Three applicability-domain modes, side by side, because **\"cannot be "
          "assessed\" and \"has no signal\" are different findings**. `off` scores every "
          "test drug and asks whether the model learned anything at all; `fixed` is P2's "
          "borrowed Tanimoto 0.3; `percentile` sets the threshold at the 10th percentile of "
          "the TRAINING drugs' own nearest-neighbour similarities, so it adapts to how dense "
          "this chemical space actually is. `off` is an evaluation mode only — claims are "
          "never emitted without a domain check.", ""]
    ok = [r for r in report["results"] if r["status"] == "ok"]
    if ok:
        unf = [r for r in ok if r["ad_mode"] == "off"]
        pct = [r for r in ok if r["ad_mode"] == "percentile"]
        fix = [r for r in report["results"] if r["ad_mode"] == "fixed"]

        def _excl(rows):      # interval excludes chance
            return [r for r in rows if not (r["auroc_lo"] <= 0.5 <= r["auroc_hi"])]

        def _beaten_by_size(rows):
            return [r for r in rows if r["baseline_size_auroc"] >= r["auroc"]]

        def _rate(rows):
            n = sum(r["n_test"] for r in rows)
            return (sum(r["n_test_abstained"] for r in rows) / n) if n else 0.0

        thr = sorted({r["ad_threshold"] for r in pct})
        L += ["", "### 1. Unfiltered: is there signal at all?", "",
              f"With the domain filter OFF every test drug is scored, and "
              f"{len(_excl(unf))} of {len(unf)} strata have an AUROC interval that excludes "
              "0.5 — **all of them CYP3A substrate**:", ""]
        L += [f"- {r['field'].removeprefix('cyp_')} / {r['grouping']} / "
              f"{r['negative_pool']}: **{r['auroc']}** [{r['auroc_lo']}, {r['auroc_hi']}]"
              + ("  ← excludes 0.5" if r in _excl(unf) else "")
              + f" (nearest-analogue {r['baseline_nn_auroc']}, size-only "
              f"{r['baseline_size_auroc']})" for r in unf]
        L += ["", "Every CYP3A **inhibitor** stratum spans 0.5 unfiltered (0.35–0.69), so "
              "there is nothing there to certify. For substrate there is something — and "
              "the comparator column says what it is.", "",
              "### 2. The signal is molecular size, not chemistry", "",
              f"**The size-only comparator — set-bit count, a molecular-size proxy — equals "
              f"or beats P1 in {len(_beaten_by_size(unf))} of the {len(unf)} unfiltered "
              "strata**, including every substrate stratum (0.74 vs 0.62, 0.84 vs 0.79, 1.00 "
              "vs 0.91, 0.92 vs 0.92). CYP3A prefers large lipophilic molecules, so a model "
              "that has learned 'big molecule' reproduces much of the label without having "
              "learned any chemistry. No stratum beats the nearest-analogue baseline with a "
              "paired interval excluding zero, in any mode. A fingerprint model that cannot "
              "beat bit-count has not earned its place in the pipeline.", "",
              "### 3. The 0.3 threshold was too strict for this space", "",
              f"The percentile threshold lands at {thr[0]}–{thr[-1]}, not 0.3, and abstains "
              f"on {_rate(pct):.0%} of test drugs against {_rate(fix):.0%} for the fixed "
              "0.3. So the borrowed constant was removing roughly two thirds of an already "
              "tiny test set — a real methodological error, now measured rather than "
              "assumed. It does not rescue the model: under the percentile threshold the "
              "substrate strata read 0.63–0.91 with size-only still at 0.82–1.00, the same "
              "picture as unfiltered.", "",
              "### What this means", "",
              "Three findings, and they are separable, which is why all three modes are "
              "reported:", "",
              "1. **Can it be certified per prediction?** No — at the fixed 0.3 threshold "
              "the sample collapses to 1–15 drugs and three strata have one class left.",
              "2. **Is there signal when everything is scored?** For CYP3A substrate, yes: "
              "0.79–0.92 with intervals above 0.5. For inhibitor, no.",
              "3. **Is that signal worth anything?** No: molecular size alone matches or "
              "beats it, and chemical analogy is never beaten with a paired interval "
              "excluding zero.", "",
              "So P1 is parked as a measured negative result, and the mechanistic route runs "
              "on retrieved properties (Path B) where no prediction is needed. The data fix "
              "is a denser characterised universe — chemically clustered drugs, which is "
              "what Stockley's drug-class tables supply — not a different classifier."]
    L += ["", "**Controls are mandatory, not optional.** `NN-analogue` scores a drug by "
          "similarity to the most similar known positive; `size-only` by set-bit count (a "
          "molecular-size proxy); `chance` is a constant score (AUROC 0.5, AUPRC equal to "
          "the base rate). Every stratum of every future P1 variant reports all three: the "
          "no-chemistry control is what caught this model, and it is kept to catch the next "
          "one. The paired delta is "
          "bootstrapped on the same resampled drugs for both models, so the drug-level noise "
          "cancels — the same convention as P2's (results/preregistration.md)."]
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> None:
    report = run()
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "p1_cyp3a.json").write_text(json.dumps(report, indent=2, sort_keys=True),
                                           encoding="utf-8")
    md = render(report)
    (REPORTS / "p1_cyp3a.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main(sys.argv[1:])
