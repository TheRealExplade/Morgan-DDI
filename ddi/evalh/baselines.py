"""E3 — control baselines.

These exist to falsify, not to compete. Each one answers a question that P2's
headline number cannot:

    B0  prevalence          what the metric floor actually is
    B1  degree only         is chemistry contributing anything at all?
    B2  similarity transfer does learning beat trivial chemical analogy?

If P2 cannot clearly beat B1 and B2 on S1, it has not learned interaction
chemistry -- it has learned which drugs are promiscuous and which drugs
resemble which. Report all three on every row, always.

Written by the project lead; adapted to the store/splits API by A. Three
changes from the handed-over version, each marked ``CHANGED (review)`` and
logged in DECISIONS.md:

1. Strata use E1's committed degree decile, not ``degree_train``. Every
   held-out drug has training degree 0 by construction, so cutting deciles on
   it put every S2 pair in decile 0 and every S2 pair in ``controlled``.
2. ``b1_sampler_diagnostic`` buckets each MATCHED pair by its POSITIVE's
   decile. Bucketing positives and negatives by their own deciles compared a
   hub's drifted negative inside the lower decile it drifted to, which hid
   exactly the drift the diagnostic exists to show.
3. B2 neighbour strata are per held-out endpoint (S2: both / one / neither
   above 0.5). A threshold on the PRODUCT of two similarities needs both near
   0.71, which is not "has a neighbour above 0.5".

Known and kept as designed: under S0 both endpoints are training drugs and
map to themselves, so (a', b') is the held-out pair itself, which is never a
training positive. B2 is therefore identically 0 on S0. Pinned by a test.
"""

from __future__ import annotations

import csv
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import numpy as np

Setting = Literal["S0", "S1", "S2"]
Grouping = Literal["butina", "fpident"]

N_DECILES = 10
CONTROLLED_MAX_DECILE = 7      # both endpoints below the 80th degree percentile
NEIGHBOUR_THRESHOLD = 0.5
RESULTS = Path("results")


# --------------------------------------------------------------------------
# inputs
# --------------------------------------------------------------------------

@dataclass
class BaselineInputs:
    """Everything the baselines need, already filtered to one (setting, grouping)."""

    pairs: np.ndarray            # (N, 2) int32 -- row indices into `drug_keys`
    y: np.ndarray                # (N,)   uint8 -- 1 = positive under the active label
    drug_keys: list[str]         # index -> drug_key
    fps: np.ndarray              # (D, B) uint8 0/1 bits, aligned to drug_keys
    train_drugs: np.ndarray      # (T,)   int32 -- indices of training drugs
    train_pairs: np.ndarray      # (M, 2) int32 -- POSITIVE pairs whose fold is train
    degree_train: np.ndarray     # (D,)   int32 -- per-drug, computed for THIS setting
    decile: np.ndarray           # (D,)   int8  -- E1's committed degree decile.
                                 #  CHANGED (review): defined for held-out drugs
                                 #  too, which degree_train is not.
    setting: Setting
    grouping: Grouping
    label: str                   # "label_major" | "label_all"
    # Scorable = has a fingerprint. NOT the same as held out: a TRAINING drug
    # can be unscorable (D4's macromolecule guard), and it is still a training
    # drug with a training degree. Conflating the two trips the S2 tripwire.
    scorable: np.ndarray | None = None   # (D,) bool; None means "all"
    excluded_unscorable: int = 0     # eval pairs dropped: a drug has no features
    excluded_unscorable_positives: int = 0
    unscorable_drugs: int = 0        # split-universe drugs with no features

    def __post_init__(self) -> None:
        # The S0 leak this guards against: under S0 the held-out test pairs are
        # themselves train-train pairs, so a degree computed over "all pairs
        # between training drugs" silently includes test positives.
        if self.degree_train.shape[0] != len(self.drug_keys):
            raise ValueError("degree_train must be aligned to drug_keys")
        if self.decile.shape[0] != len(self.drug_keys):
            raise ValueError("decile must be aligned to drug_keys")
        if self.setting == "S2" and self.degree_train[self.held_out_drugs()].any():
            raise ValueError(
                "S2 held-out drugs must have zero training degree -- "
                "this is the leakage tripwire, do not relax it"
            )

    def held_out_drugs(self) -> np.ndarray:
        mask = np.ones(len(self.drug_keys), dtype=bool)
        mask[self.train_drugs] = False
        return np.flatnonzero(mask)

    def analogue_pool(self) -> np.ndarray:
        """Training drugs B2 may transfer from: scorable ones only. A drug
        with no fingerprint cannot be anybody's chemical analogue."""
        if self.scorable is None:
            return self.train_drugs
        return self.train_drugs[self.scorable[self.train_drugs]]


@dataclass
class BaselineResult:
    name: str
    scores: np.ndarray
    stratum: str                 # "full" | "controlled" | "decile_7" | "b2_has_nn" ...
    n_pairs: int
    n_positive: int
    prevalence: float
    notes: dict = field(default_factory=dict)


# --------------------------------------------------------------------------
# B0 -- prevalence
# --------------------------------------------------------------------------

def b0_prevalence(inp: BaselineInputs) -> np.ndarray:
    """A constant score. AUROC is 0.5 by construction; AUPRC equals prevalence.

    Its job is to make the AUPRC floor visible on every chart. An AUPRC of 0.30
    means something very different at a base rate of 0.11 than at 0.50, and the
    only defence against that confusion is printing the floor next to it.
    """
    return np.zeros(len(inp.pairs), dtype=np.float32)


# --------------------------------------------------------------------------
# B1 -- degree only, no chemistry
# --------------------------------------------------------------------------

def b1_degree(inp: BaselineInputs) -> np.ndarray:
    """Sum of the two endpoints' TRAINING degree. No molecular information.

    Sum, not product: under S1 the held-out endpoint has zero training degree,
    so a product would be identically zero and the baseline would carry no
    signal in the setting where it matters most.

    How to read it, per setting:

      S0  both endpoints known. Measures how much of the task is explained by
          "these are both well-studied drugs".
      S1  one endpoint known. Reduces to the known drug's degree -- i.e. "is
          the drug we DO know a hub?". This is the floor P2 must clear, and
          the single most important number in E3.
      S2  neither known, so every score is 0 and AUROC must come out at exactly
          0.5. Not an informative result -- a tripwire. Anything else means the
          split is leaking.
    """
    deg = inp.degree_train
    return (deg[inp.pairs[:, 0]] + deg[inp.pairs[:, 1]]).astype(np.float32)


def b_setbit(inp: BaselineInputs) -> np.ndarray:
    """Sum of the two endpoints' fingerprint SET-BIT counts: molecular size,
    no chemistry, no interaction labels.

    The no-chemistry control (Amendment 2, results/preregistration.md). P1's
    size-only comparator matched or beat its model in 8/8 strata, so a model
    that cannot clear this has learned that bigger molecules interact more,
    not which substructures do. Uses the same fingerprints the model sees
    (``inp.fps``), so it cannot be beaten by a representation difference.

    Not part of ``run_baselines``: the committed baselines_v1.csv predates the
    amendment and stays reproducible. It is scored in final.py's labelled
    second run (``run_setbit``).
    """
    bits = inp.fps.sum(axis=1).astype(np.float32)
    return bits[inp.pairs[:, 0]] + bits[inp.pairs[:, 1]]


# --------------------------------------------------------------------------
# B2 -- similarity transfer
# --------------------------------------------------------------------------

def _tanimoto_dense(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Tanimoto between every row of `a` and every row of `b`, on 0/1 arrays."""
    a = a.astype(np.float32)
    b = b.astype(np.float32)
    inter = a @ b.T
    na = a.sum(axis=1)[:, None]
    nb = b.sum(axis=1)[None, :]
    union = na + nb - inter
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(union > 0, inter / union, 0.0)
    return out.astype(np.float32)


def nearest_train_analogue(
    inp: BaselineInputs,
) -> tuple[np.ndarray, np.ndarray]:
    """For every drug, its most similar TRAINING drug and that similarity.

    A training drug maps to itself at similarity 1.0, which keeps the three
    settings on one code path: S0 is then the degenerate case where both
    endpoints are their own analogue.
    """
    n_drugs = len(inp.drug_keys)
    pool = inp.analogue_pool()
    sim = _tanimoto_dense(inp.fps, inp.fps[pool])

    analogue = np.empty(n_drugs, dtype=np.int32)
    analogue_sim = np.zeros(n_drugs, dtype=np.float32)
    for i in range(n_drugs):
        j = int(np.argmax(sim[i]))
        analogue[i] = pool[j]
        analogue_sim[i] = sim[i, j]
    return analogue, analogue_sim


def nearest_two_train_analogues(
    inp: BaselineInputs,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Best and second-best training analogue for every drug.

    The second is needed only on S0, where a drug's best analogue is itself
    and the substituted pair collapses back to the query pair.
    """
    pool = inp.analogue_pool()
    sim = _tanimoto_dense(inp.fps, inp.fps[pool])
    # Stable, so ties resolve to the lowest train index exactly as argmax does
    # in nearest_train_analogue. Without this, a drug with two
    # fingerprint-identical training analogues picks a different one here and
    # S1/S2 scores shift (measured: fpident S2 0.665 -> 0.663).
    order = np.argsort(-sim, axis=1, kind="stable")[:, :2]
    best = pool[order[:, 0]]
    second = pool[order[:, 1]]
    best_sim = np.take_along_axis(sim, order[:, :1], axis=1).ravel()
    second_sim = np.take_along_axis(sim, order[:, 1:2], axis=1).ravel()
    return best, best_sim, second, second_sim


def b2_similarity_transfer(
    inp: BaselineInputs,
    analogue: np.ndarray | None = None,
    analogue_sim: np.ndarray | None = None,
    second: np.ndarray | None = None,
    second_sim: np.ndarray | None = None,
) -> np.ndarray:
    """Map each endpoint to its nearest training analogue, then ask whether
    THAT pair is a known positive. Weight by the product of the similarities.

        score(a, b) = sim(a, a') * sim(b, b') * 1[(a', b') is a train positive]

    This is the method a pharmacist would reach for without any model: "this
    looks like that drug, and that drug interacts with X". It is a much
    stronger baseline than people expect, and beating it is the minimum bar
    for claiming the model learned anything.
    """
    if analogue is None or analogue_sim is None or second is None or second_sim is None:
        analogue, analogue_sim, second, second_sim = nearest_two_train_analogues(inp)

    known = set(map(tuple, np.sort(inp.train_pairs, axis=1).tolist()))

    pa, pb = inp.pairs[:, 0], inp.pairs[:, 1]
    a_prime = analogue[pa]
    b_prime = analogue[pb]
    weight = analogue_sim[pa] * analogue_sim[pb]

    # Where the substitution collapses to the query pair (S0: both drugs map
    # to themselves), swap ONE endpoint for its second-best analogue --
    # whichever loses less similarity. B2 then asks the question it should on
    # S0: "does A's closest cousin interact with B?". S1 and S2 are
    # unaffected: a held-out drug never maps to itself, so this is never true.
    collapsed = (np.minimum(a_prime, b_prime) == np.minimum(pa, pb)) & \
                (np.maximum(a_prime, b_prime) == np.maximum(pa, pb))
    swap_a = second_sim[pa] >= second_sim[pb]
    a_prime = np.where(collapsed & swap_a, second[pa], a_prime)
    b_prime = np.where(collapsed & ~swap_a, second[pb], b_prime)
    weight = np.where(
        collapsed,
        np.where(swap_a,
                 second_sim[pa] * analogue_sim[pb],
                 analogue_sim[pa] * second_sim[pb]),
        weight,
    )

    lo = np.minimum(a_prime, b_prime)
    hi = np.maximum(a_prime, b_prime)
    hit = np.fromiter(
        ((int(x), int(y)) in known for x, y in zip(lo, hi)),
        dtype=bool,
        count=len(inp.pairs),
    )
    # an endpoint that maps to itself and pairs with itself is meaningless
    hit &= lo != hi
    return (weight * hit).astype(np.float32)


# --------------------------------------------------------------------------
# strata -- where each baseline gets reported
# --------------------------------------------------------------------------

def strata(inp: BaselineInputs,
           controlled_max_decile: int = CONTROLLED_MAX_DECILE) -> dict[str, np.ndarray]:
    """Boolean masks over `inp.pairs`, one per reporting stratum.

    `controlled` is the subset where degree matching actually held (both
    endpoints below the 80th degree percentile). It is the PRIMARY analysis:
    above that threshold the degree confound is not controlled, because
    matched negatives for hub-hub pairs do not exist in the data. `full` is
    reported alongside it, never instead of it.

    CHANGED (review): deciles are E1's committed per-drug deciles, which exist
    for held-out drugs. Cut on degree_train, every held-out drug was decile 0.
    """
    dec = inp.decile
    a, b = inp.pairs[:, 0], inp.pairs[:, 1]
    out: dict[str, np.ndarray] = {
        "full": np.ones(len(inp.pairs), dtype=bool),
        "controlled": (dec[a] <= controlled_max_decile) & (dec[b] <= controlled_max_decile),
        # Sensitivity row: answers "why the 80th percentile and not the 70th?"
        # in the table rather than in a footnote. 80th stays primary.
        "controlled_p70": (dec[a] <= 6) & (dec[b] <= 6),
    }
    pair_dec = np.maximum(dec[a], dec[b])      # a pair is as hub-ish as its hubbier end
    for d in range(N_DECILES):
        out[f"decile_{d}"] = pair_dec == d
    return out


def b2_neighbour_strata(
    inp: BaselineInputs, analogue_sim: np.ndarray, threshold: float = NEIGHBOUR_THRESHOLD
) -> dict[str, np.ndarray]:
    """B2 blends 'worked well' with 'had nothing to work from'.

    With ~57% of drugs singletons at Tanimoto 0.5, a single B2 average is an
    average over cases where no analogue existed. Split it.

    CHANGED (review): counted PER HELD-OUT ENDPOINT. S1 has one held-out
    endpoint (has / no); S2 has two (both / one / neither). S0 has none, so no
    neighbour strata are emitted for it.
    """
    held = np.zeros(len(inp.drug_keys), dtype=bool)
    held[inp.held_out_drugs()] = True
    a, b = inp.pairs[:, 0], inp.pairs[:, 1]
    near = analogue_sim >= threshold
    n_held = held[a].astype(int) + held[b].astype(int)
    n_near = (held[a] & near[a]).astype(int) + (held[b] & near[b]).astype(int)

    if inp.setting == "S1":
        return {"b2_has_nn": (n_held == 1) & (n_near == 1),
                "b2_no_nn": (n_held == 1) & (n_near == 0)}
    if inp.setting == "S2":
        return {"b2_both_nn": (n_held == 2) & (n_near == 2),
                "b2_one_nn": (n_held == 2) & (n_near == 1),
                "b2_no_nn": (n_held == 2) & (n_near == 0)}
    return {}


# --------------------------------------------------------------------------
# the harness
# --------------------------------------------------------------------------

def run_baselines(inp: BaselineInputs) -> list[BaselineResult]:
    """Every baseline x every stratum, with prevalence attached to each row.

    This is the TEST-SET floor. Test negatives are exhaustive, so B1 here is
    the real promiscuity signal in the data. It is not a check on E2's
    sampler: that is ``b1_sampler_diagnostic``, a different measurement.
    """
    analogue, analogue_sim, second, second_sim = nearest_two_train_analogues(inp)

    scorers = {
        "B0": lambda: b0_prevalence(inp),
        "B1": lambda: b1_degree(inp),
        "B2": lambda: b2_similarity_transfer(inp, analogue, analogue_sim,
                                             second, second_sim),
    }

    masks = strata(inp)
    masks.update(b2_neighbour_strata(inp, analogue_sim))

    results: list[BaselineResult] = []
    for name, fn in scorers.items():
        s = fn()
        for stratum, mask in masks.items():
            if stratum.startswith("b2_") and name != "B2":
                continue
            if not mask.any():
                continue
            y = inp.y[mask]
            results.append(
                BaselineResult(
                    name=name,
                    scores=s[mask],
                    stratum=stratum,
                    n_pairs=int(mask.sum()),
                    n_positive=int(y.sum()),
                    prevalence=float(y.mean()),
                    notes={
                        "setting": inp.setting,
                        "grouping": inp.grouping,
                        "label": inp.label,
                        "y": y,
                    },
                )
            )
    return results


# --------------------------------------------------------------------------
# the sampler diagnostic -- a different measurement from the above
# --------------------------------------------------------------------------

def b1_sampler_diagnostic(
    train_positives: np.ndarray,
    matched_negatives: np.ndarray,
    degree: np.ndarray,
    decile: np.ndarray,
) -> dict[int, dict]:
    """Did degree matching work? Scored on TRAINING positives vs their MATCHED
    negatives -- not on the test set, whose negatives are exhaustive.

    This is the distinction the test-set B1 cannot make: hubs genuinely do have
    more partners, so B1 scoring well on an exhaustive test set is real signal,
    not a sampling artifact. Only against matched negatives does B1 above chance
    mean the matching failed.

    Read per decile:
        ~0.5 everywhere      matching held
        rising at 8-9        the confound sits where the pool ran out, as expected
        high at low deciles  something is wrong -- matching worked there

    CHANGED (review): ``train_positives[i]`` and ``matched_negatives[i]`` are
    a matched pair, and BOTH are bucketed by the POSITIVE's decile. A hub's
    negative that drifted lower is then compared against the hub it was meant
    to match, which is the drift this exists to measure. ``degree`` is
    whichever degree is being checked (the sampler matched on degree_full).
    """
    from sklearn.metrics import roc_auc_score

    if len(train_positives) != len(matched_negatives):
        raise ValueError("positives and negatives must be matched 1:1")
    pos_d = degree[train_positives].sum(axis=1)
    neg_d = degree[matched_negatives].sum(axis=1)
    bucket = decile[train_positives].max(axis=1)

    out: dict[int, dict] = {}
    for d in range(N_DECILES):
        m = bucket == d
        p, n = pos_d[m], neg_d[m]
        if len(p) < 20:
            continue
        y = np.r_[np.ones(len(p)), np.zeros(len(n))]
        out[d] = {
            "auroc": float(roc_auc_score(y, np.r_[p, n])),
            "n_pairs": int(len(p)),
            "median_pos_degree": float(np.median(p)),
            "median_neg_degree": float(np.median(n)),
        }
    return out


# --------------------------------------------------------------------------
# adapters to the real store / splits / E2 API
# --------------------------------------------------------------------------

def load_inputs(split, rec, bits: dict[str, list[int]], setting: Setting,
                label: str, fold: str = "test") -> BaselineInputs:
    """Build BaselineInputs from E1's split, E2's frozen recorded table and
    D4's fingerprints. The evaluation pairs are E2's EXHAUSTIVE set for the
    fold: positives plus every unrecorded pair; excluded pairs are in neither.
    """
    from ddi.evalh import negatives as N

    keys = split.universe
    idx = {k: i for i, k in enumerate(keys)}

    # A drug with no fingerprint has no structure-based score at all: D4's
    # macromolecule guard returns None for it (Path D). Its pairs are dropped
    # and COUNTED, and prevalence is recomputed over what remains -- never
    # inherited from the frozen eval manifest, which predates the guard.
    scorable = {k for k in keys if k in bits}
    n_bits = len(next(iter(bits.values())))

    def ok(p: tuple[str, str]) -> bool:
        return p[0] in scorable and p[1] in scorable

    ev = N.eval_set(split, rec, setting, fold, label)
    pos = [p for p in ev["positives"] if ok(p)]
    neg = [p for p in ev["negatives"] if ok(p)]
    dropped = (ev["n_positives"] - len(pos)) + (ev["n_negatives"] - len(neg))
    pairs = np.array([(idx[a], idx[b]) for a, b in pos + neg], dtype=np.int32).reshape(-1, 2)
    y = np.r_[np.ones(len(pos), np.uint8), np.zeros(len(neg), np.uint8)]
    train_pos = [p for p in N.candidate_pairs(split, setting, "train")
                 if rec.is_positive(label, p) and ok(p)]
    deg = N.degree_train(split, rec, label, setting=setting)
    return BaselineInputs(
        pairs=pairs, y=y, drug_keys=keys,
        fps=np.array([bits.get(k, [0] * n_bits) for k in keys], dtype=np.uint8),
        train_drugs=np.array([idx[k] for k in split.drugs_in("train")], dtype=np.int32),
        scorable=np.array([k in scorable for k in keys], dtype=bool),
        train_pairs=np.array([(idx[a], idx[b]) for a, b in train_pos],
                             dtype=np.int32).reshape(-1, 2),
        degree_train=np.array([deg[k] for k in keys], dtype=np.int32),
        decile=np.array([split.decile[k] for k in keys], dtype=np.int8),
        setting=setting, grouping=split.grouping, label=label,
        excluded_unscorable=dropped,
        excluded_unscorable_positives=ev["n_positives"] - len(pos),
        unscorable_drugs=len(keys) - len(scorable))


def load_bits(store=None) -> dict[str, list[int]]:
    from sqlalchemy import select

    from ddi.data import store as S
    from ddi.data.chem.features import REPRESENTATION_VERSION
    from ddi.data.store import default_store
    store = store or default_store()
    with store.engine.connect() as c:
        rows = c.execute(select(S.fingerprints.c.drug_key, S.fingerprints.c.ecfp4_bits).where(
            S.fingerprints.c.standardizer_version == REPRESENTATION_VERSION)).all()
    return {k: [1 if ch == "1" else 0 for ch in b] for k, b in rows}


def _point(y: np.ndarray, s: np.ndarray) -> tuple[float | None, float | None]:
    """Point estimates only; clustered bootstrap intervals are E4 (Part 5)."""
    from sklearn.metrics import average_precision_score, roc_auc_score
    if y.min() == y.max():
        return None, None
    return float(roc_auc_score(y, s)), float(average_precision_score(y, s))


FIELDS = ["baseline", "grouping", "setting", "label", "stratum", "n_pairs", "n_positive",
          "prevalence", "auroc", "auprc", "skew_ks_vs_train", "median_degree_train",
          "median_degree_test", "excluded_unscorable", "excluded_unscorable_positives",
          "unscorable_drugs"]


def run_all(out: Path = RESULTS / "baselines_v1.csv") -> dict:
    """Every baseline x setting x grouping x label x stratum -> results CSV,
    plus the sampler diagnostic -> results/b1_sampler_check_v1.csv."""
    from ddi.data.labels import LABELS
    from ddi.evalh import negatives as N
    from ddi.evalh.splits import GROUPINGS, SETTINGS, load

    rec, man = N.load_eval()
    bits = load_bits()
    rows, diag_rows = [], []
    for g in GROUPINGS:
        split = load(g)
        skew = man["groupings"][g]["degree_skew"]["test"]
        for setting in SETTINGS:
            for label in LABELS:
                inp = load_inputs(split, rec, bits, setting, label)
                for r in run_baselines(inp):
                    auroc, auprc = _point(r.notes["y"], r.scores)
                    rows.append({
                        "baseline": r.name, "grouping": g, "setting": setting,
                        "label": label, "stratum": r.stratum, "n_pairs": r.n_pairs,
                        "n_positive": r.n_positive, "prevalence": round(r.prevalence, 6),
                        "auroc": None if auroc is None else round(auroc, 6),
                        "auprc": None if auprc is None else round(auprc, 6),
                        "skew_ks_vs_train": skew["ks_vs_train"],
                        "median_degree_train": skew["median_degree_train"],
                        "median_degree_test": skew["median_degree_test"],
                        "excluded_unscorable": inp.excluded_unscorable,
                        "excluded_unscorable_positives": inp.excluded_unscorable_positives,
                        "unscorable_drugs": inp.unscorable_drugs})
        diag_rows += _sampler_rows(split, rec)

    RESULTS.mkdir(exist_ok=True)
    for path, data, fields in ((out, rows, FIELDS),
                               (RESULTS / "b1_sampler_check_v1.csv", diag_rows,
                                ["grouping", "setting", "label", "degree", "decile",
                                 "auroc", "n_pairs", "median_pos_degree",
                                 "median_neg_degree"])):
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            w.writerows(data)
    return {"rows": rows, "sampler": diag_rows}


def _sampler_rows(split, rec) -> list[dict]:
    from ddi.data.labels import LABELS
    from ddi.evalh import negatives as N

    keys = split.universe
    idx = {k: i for i, k in enumerate(keys)}
    decile = np.array([split.decile[k] for k in keys], dtype=np.int8)
    out = []
    for setting in ("S0", "S1"):            # S1 and S2 share their training pairs
        for label in LABELS:
            r = N.sample_train_negatives(split, rec, label, setting=setting)
            m = r["matched"]
            pos = np.array([(idx[a], idx[b]) for a, b, _, _ in m], dtype=np.int32)
            neg = np.array([(idx[c], idx[d]) for _, _, c, d in m], dtype=np.int32)
            for dname, deg in (("degree_full", N.degree_full(split, rec, label)),
                               ("degree_train", N.degree_train(split, rec, label,
                                                               setting=setting))):
                arr = np.array([deg[k] for k in keys], dtype=np.int32)
                for d, v in b1_sampler_diagnostic(pos, neg, arr, decile).items():
                    out.append({"grouping": split.grouping,
                                "setting": "S1/S2" if setting == "S1" else setting,
                                "label": label, "degree": dname, "decile": d,
                                "auroc": round(v["auroc"], 4), "n_pairs": v["n_pairs"],
                                "median_pos_degree": v["median_pos_degree"],
                                "median_neg_degree": v["median_neg_degree"]})
    return out


def main(argv: list[str] | None = None) -> None:
    res = run_all()
    print(f"baselines -> {RESULTS / 'baselines_v1.csv'} ({len(res['rows'])} rows); "
          f"sampler check -> {RESULTS / 'b1_sampler_check_v1.csv'}")


if __name__ == "__main__":
    main(sys.argv[1:])
