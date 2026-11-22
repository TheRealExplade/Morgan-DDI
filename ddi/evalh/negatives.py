"""E2 — negatives.

TWO REGIMES, AND THEY ARE NOT THE SAME THING.

* **Evaluation (val and test): NO SAMPLING AT ALL.** Every candidate pair in
  the fold's pair space is scored, minus every recorded pair. A 1:1 test set
  would sit at 50% prevalence and its AUPRC would look far better than the
  real ~13% base rate, comparable to nothing — not even to our own card. The
  pair space is small enough to enumerate exhaustively (24k–241k pairs), so
  there is no reason to sample. Realised prevalence is reported beside every
  count.
* **Training: degree-matched sampling**, resampleable per epoch. This is a
  training convenience and nothing else.

EVERY RECORDED PAIR IS EXCLUDED FROM THE NEGATIVE POOL, not just the
positives under the active label. Under ``label_major`` the 46,649
Minor/Unknown-only pairs are neither positives nor negatives: a recorded
pair, whatever its grade, is never evidence of absence.

TWO DEGREE FUNCTIONS, NEVER INTERCHANGED (DECISIONS.md):

* ``degree_full``  — over every recorded fold. Used by the SAMPLER.
* ``degree_train`` — over the training pairs only. Used by B1, the
                     no-chemistry baseline. Using the full degree there would
                     hand B1 information about the test set.

Both take the label, because "degree" under ``label_major`` counts only
Moderate/Major pairs. Passing a ``degree_train`` map where a sampler expects
``degree_full`` is the error this split in naming exists to prevent.

THE EVALUATION SET IS A FROZEN ARTIFACT, like the splits. ``make negatives``
writes ``splits/v1/eval_pairs/`` once and refuses to overwrite it. What is
committed is the recorded-pair table (which pairs are positive, which are
excluded) plus a fingerprint of every exhaustive negative list, so a silent
regeneration is detectable rather than merely discouraged.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import random
import statistics
import sys
from collections import Counter, defaultdict
from collections.abc import Iterator
from itertools import combinations
from pathlib import Path

from sqlalchemy import select

from ddi.data import store as S
from ddi.data.labels import LABELS, PRIMARY, is_positive
from ddi.data.store import Store, default_store
from ddi.evalh.splits import (
    FOLDS,
    GROUPINGS,
    SETTINGS,
    SPLITS_DIR,
    Split,
    load,
    s0_fold_of,
)

EVAL_DIR = SPLITS_DIR / "eval_pairs"
SEED = 20261120
N_DECILES = 10


# ------------------------------------------------------ the recorded table

class Recorded:
    """Every documented pair among the split universe, with its label flags.

    This is the frozen table. ``positive(label)`` and ``excluded(label)``
    partition it; ``__contains__`` is the negative-pool exclusion test and
    covers the whole table regardless of label.
    """

    def __init__(self, rows: dict[tuple[str, str], bool]) -> None:
        self._rows = rows          # (a, b) sorted -> is Moderate/Major

    def __contains__(self, pair: tuple[str, str]) -> bool:
        return pair in self._rows

    def __len__(self) -> int:
        return len(self._rows)

    def is_positive(self, label: str, pair: tuple[str, str]) -> bool:
        major = self._rows.get(pair)
        if major is None:
            return False
        return True if label == "label_all" else major

    def is_excluded(self, label: str, pair: tuple[str, str]) -> bool:
        major = self._rows.get(pair)
        return major is False and label == "label_major"

    def pairs(self) -> Iterator[tuple[tuple[str, str], bool]]:
        yield from self._rows.items()

    def fingerprint(self) -> str:
        h = hashlib.sha256()
        for (a, b), major in sorted(self._rows.items()):
            h.update(f"{a}|{b}|{int(major)}\n".encode())
        return h.hexdigest()


def recorded_from_store(universe: set[str], store: Store | None = None) -> Recorded:
    store = store or default_store()
    with store.engine.connect() as c:
        rows = c.execute(select(S.documented_interactions.c.drug_key_a,
                                S.documented_interactions.c.drug_key_b,
                                S.documented_interactions.c.severity_text).where(
            S.documented_interactions.c.status == "documented")).all()
    out: dict[tuple[str, str], bool] = {}
    for a, b, sev in rows:
        if a in universe and b in universe:
            out[(a, b) if a <= b else (b, a)] = is_positive("label_major", "documented", sev)
    return Recorded(out)


def write_recorded(rec: Recorded, out_dir: Path = EVAL_DIR) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / "recorded.csv.gz"
    with gzip.open(p, "wt", newline="", encoding="utf-8", compresslevel=9) as fh:
        w = csv.writer(fh)
        w.writerow(["drug_key_a", "drug_key_b", "major"])
        for (a, b), major in sorted(rec.pairs()):
            w.writerow([a, b, int(major)])
    return p


def read_recorded(out_dir: Path = EVAL_DIR) -> Recorded:
    with gzip.open(out_dir / "recorded.csv.gz", "rt", newline="", encoding="utf-8") as fh:
        return Recorded({(r["drug_key_a"], r["drug_key_b"]): r["major"] == "1"
                         for r in csv.DictReader(fh)})


# ------------------------------------------------------------- degree maps

def _degree(split: Split, rec: Recorded, label: str, *, setting: str | None) -> Counter:
    deg: Counter = Counter(dict.fromkeys(split.universe, 0))
    for (a, b), _ in rec.pairs():
        if not rec.is_positive(label, (a, b)):
            continue
        if setting is not None and split.pair_fold(setting, a, b) != "train":
            continue
        deg[a] += 1
        deg[b] += 1
    return deg


def degree_full(split: Split, rec: Recorded, label: str = PRIMARY) -> Counter:
    """Positive degree over EVERY fold. For the sampler only."""
    return _degree(split, rec, label, setting=None)


def degree_train(split: Split, rec: Recorded, label: str = PRIMARY, *, setting: str) -> Counter:
    """Positive degree over the TRAINING pairs of ``setting`` only. For B1 only.

    The setting is REQUIRED. The first version counted every train-train pair,
    which under S0 includes the held-out S0 test pairs (both their endpoints
    are train drugs): B1 would have read test positives. "Training pair"
    means ``pair_fold(setting) == "train"``, nothing looser.
    """
    return _degree(split, rec, label, setting=setting)


def deciles_of(degree: Counter, keys: list[str]) -> dict[str, int]:
    ranked = sorted(keys, key=lambda k: (degree[k], k))
    n = len(ranked)
    return {k: min(N_DECILES - 1, i * N_DECILES // n) for i, k in enumerate(ranked)}


# --------------------------------------------------- candidate pair spaces

def candidate_pairs(split: Split, setting: str, fold: str) -> Iterator[tuple[str, str]]:
    """Every candidate pair of this setting's fold, positives included.

    This is the EXHAUSTIVE space: val and test are scored over all of it, so
    the realised prevalence is the true one. Deterministic order (sorted), so
    a fingerprint over it is meaningful.
    """
    train = split.drugs_in("train")
    if setting == "S0":
        if fold == "train":
            for a, b in combinations(train, 2):
                if split.groups[a] != split.groups[b] and \
                        s0_fold_of(split.groups[a], split.groups[b], split.seed) == "train":
                    yield (a, b)
            return
        for a, b in combinations(train, 2):
            if split.groups[a] != split.groups[b] and \
                    s0_fold_of(split.groups[a], split.groups[b], split.seed) == fold:
                yield (a, b)
        return
    if setting == "S1":
        if fold == "train":
            yield from combinations(train, 2)
            return
        for h in split.drugs_in(fold):          # exactly one endpoint held out
            for t in train:
                yield (h, t) if h <= t else (t, h)
        return
    if setting == "S2":
        src = train if fold == "train" else split.drugs_in(fold)
        yield from combinations(src, 2)
        return
    raise ValueError(setting)


def eval_set(split: Split, rec: Recorded, setting: str, fold: str,
             label: str = PRIMARY) -> dict:
    """The exhaustive evaluation set: labelled pairs, counts and the realised
    prevalence. No sampling anywhere in here."""
    pos: list[tuple[str, str]] = []
    neg: list[tuple[str, str]] = []
    excluded = 0
    for pair in candidate_pairs(split, setting, fold):
        if pair in rec:
            if rec.is_positive(label, pair):
                pos.append(pair)
            else:
                excluded += 1       # recorded, not positive: not a negative either
        else:
            neg.append(pair)
    n = len(pos) + len(neg)
    return {"positives": pos, "negatives": neg,
            "n_positives": len(pos), "n_negatives": len(neg),
            "excluded_recorded_not_positive": excluded,
            "candidates": len(pos) + len(neg) + excluded,
            "realised_prevalence": round(len(pos) / n, 6) if n else None,
            "negatives_fingerprint": _fp(neg)}


def _fp(pairs: list[tuple[str, str]]) -> str:
    h = hashlib.sha256()
    for a, b in pairs:
        h.update(f"{a}|{b}\n".encode())
    return h.hexdigest()


# -------------------------------------------------- degree-matched sampling

# A match is "acceptable" when BOTH endpoint degrees are within this relative
# tolerance of the positive's. Beyond it the pair is still used (dropping it
# would bias training toward low-degree drugs) but counted as unmatched, which
# is the number that answers "could this positive be degree-matched at all?".
ACCEPTABLE_REL_TOL = 0.20


def sample_train_negatives(split: Split, rec: Recorded, label: str = PRIMARY, *,
                           seed: int = SEED, ratio: float = 1.0,
                           setting: str = "S1", window: int = 24,
                           tries_per_level: int = 24) -> dict:
    """Degree-matched negatives for TRAINING. Resampleable: change the seed.

    Each endpoint is matched to the drugs of NEAREST degree (a rank window
    around it), widened independently per endpoint until a non-recorded pair
    is found. Decile buckets were tried first and are too coarse at the top:
    decile 9 spans degree ~430–873, so a hub at 551 was being matched against
    440 and the sampler drifted downward (measured KS 0.71 in decile 9).

    MATCHING CANNOT SUCCEED AT THE TOP, however it is done. A drug with 800
    of 1,053 possible partners recorded has almost no unrecorded pool at its
    own degree, and two hubs are almost always already recorded together. So
    tolerance is widened rather than forced, and what was achieved is
    reported per degree decile. A sampler that matches well at the median and
    badly at the tail is acceptable only if it says so.
    """
    deg = degree_full(split, rec, label)
    train = split.drugs_in("train")
    dec = deciles_of(deg, train)
    ranked = sorted(train, key=lambda k: (deg[k], k))
    rank = {k: i for i, k in enumerate(ranked)}
    n = len(ranked)

    positives = [p for p in candidate_pairs(split, setting, "train") if rec.is_positive(label, p)]
    rng = random.Random(f"{seed}:negatives:{label}:{setting}:{split.grouping}")
    targets = positives if ratio == 1.0 else [
        rng.choice(positives) for _ in range(int(len(positives) * ratio))]

    taken: set[tuple[str, str]] = set()
    sampled: list[tuple[str, str]] = []
    matched: list[tuple[str, str, str, str]] = []      # pos_a, pos_b, neg_a, neg_b
    widen_used: Counter = Counter()
    unmatched_within_tol = 0
    failures: list[tuple[str, str]] = []
    fail_by_decile: Counter = Counter()

    def near(k: str, radius: int) -> list[str]:
        i = rank[k]
        return ranked[max(0, i - radius):min(n, i + radius + 1)]

    for a, b in targets:
        got = None
        radius = window
        while radius <= n:
            pool_a, pool_b = near(a, radius), near(b, radius)
            for _ in range(tries_per_level):
                x, y = rng.choice(pool_a), rng.choice(pool_b)
                if x == y:
                    continue
                pair = (x, y) if x <= y else (y, x)
                if pair in rec or pair in taken:
                    continue
                # Both drugs being training drugs is NOT enough: S0 divides
                # train-train pairs among train/val/test by group pair, and
                # without this check ~30% of S0's training negatives were its
                # own val/test pairs (found 2026-11-21; a no-op for S1/S2).
                if split.pair_fold(setting, pair[0], pair[1]) != "train":
                    continue
                got = (pair, radius)
                break
            if got:
                break
            radius *= 2
        if got is None:
            failures.append((a, b))
            fail_by_decile[max(dec[a], dec[b])] += 1
            continue
        pair, radius = got
        # Which of the two sampled drugs stands in for which endpoint: the
        # assignment that matches the degrees better.
        x, y = pair
        if abs(deg[x] - deg[a]) + abs(deg[y] - deg[b]) <= \
                abs(deg[y] - deg[a]) + abs(deg[x] - deg[b]):
            na, nb = x, y
        else:
            na, nb = y, x
        taken.add(pair)
        sampled.append(pair)
        matched.append((a, b, na, nb))
        widen_used[radius] += 1
        if not all(abs(deg[p] - deg[q]) <= ACCEPTABLE_REL_TOL * max(1, deg[p])
                   for p, q in ((a, na), (b, nb))):
            unmatched_within_tol += 1

    diag = _match_diagnostics(matched, deg, dec)
    t = len(targets)
    return {"negatives": sampled, "matched": matched,
            "n_positives": t, "n_negatives": len(sampled),
            "label": label, "setting": setting, "seed": seed,
            "acceptable_relative_tolerance": ACCEPTABLE_REL_TOL,
            "rank_window_used": dict(sorted(widen_used.items())),
            "positives_matched_outside_tolerance": unmatched_within_tol,
            "positives_matched_outside_tolerance_fraction":
                round(unmatched_within_tol / t, 6) if t else None,
            "positives_with_no_negative_at_all": len(failures),
            "positives_with_no_negative_at_all_fraction":
                round(len(failures) / t, 6) if t else None,
            "failures_by_top_decile": dict(sorted(fail_by_decile.items())),
            "degree_match": diag}


def pool_availability(split: Split, rec: Recorded, label: str = PRIMARY,
                      setting: str = "S1") -> dict:
    """Why the tail cannot be degree-matched, in numbers.

    Per degree decile: how many unrecorded training pairs exist with BOTH
    endpoints in that decile (the pool a same-degree match must come from),
    against how many endpoint slots the positives of that decile demand. When
    demand exceeds the pool, drift is arithmetic, not a sampler defect.
    """
    deg = degree_full(split, rec, label)
    train = split.drugs_in("train")
    dec = deciles_of(deg, train)
    by_decile: dict[int, list[str]] = defaultdict(list)
    for k in train:
        by_decile[dec[k]].append(k)

    demand: Counter = Counter()
    for p in candidate_pairs(split, setting, "train"):
        if rec.is_positive(label, p):
            demand[dec[p[0]]] += 1
            demand[dec[p[1]]] += 1

    out = {}
    for d, ks in sorted(by_decile.items()):
        total = len(ks) * (len(ks) - 1) // 2
        free = sum(1 for p in combinations(sorted(ks), 2) if p not in rec)
        out[d] = {"drugs": len(ks), "within_decile_pairs": total,
                  "unrecorded_within_decile_pairs": free,
                  "unrecorded_fraction": round(free / total, 4) if total else None,
                  "positive_endpoint_slots_demanded": demand[d],
                  "pool_covers_demand": free * 2 >= demand[d]}
    return out


def _ks(x: list[float], y: list[float]) -> float | None:
    """Two-sample KS statistic. Computed here so E2 does not depend on
    E4; scipy is used only for the p-value in reports."""
    if not x or not y:
        return None
    xs, ys = sorted(x), sorted(y)
    allv = sorted(set(xs) | set(ys))

    def cdf(s: list[float], v: float) -> float:
        lo, hi = 0, len(s)
        while lo < hi:
            mid = (lo + hi) // 2
            if s[mid] <= v:
                lo = mid + 1
            else:
                hi = mid
        return lo / len(s)

    return round(max(abs(cdf(xs, v) - cdf(ys, v)) for v in allv), 4)


def _match_diagnostics(matched: list[tuple[str, str, str, str]], deg: Counter,
                       dec: dict[str, int]) -> dict:
    """KS between positive and matched-negative endpoint degrees, PER DECILE.
    One global number hides a sampler that fails only at the tail."""
    pos_d: dict[int, list[float]] = defaultdict(list)
    neg_d: dict[int, list[float]] = defaultdict(list)
    for pa, pb, na, nb in matched:
        for p, n in ((pa, na), (pb, nb)):
            pos_d[dec[p]].append(deg[p])
            neg_d[dec[p]].append(deg[n])
    per = {}
    for d in range(N_DECILES):
        if not pos_d[d]:
            continue
        per[d] = {
            "endpoints": len(pos_d[d]),
            "ks": _ks(pos_d[d], neg_d[d]),
            "positive_median_degree": statistics.median(pos_d[d]),
            "negative_median_degree": statistics.median(neg_d[d]),
        }
    allp = [v for vs in pos_d.values() for v in vs]
    alln = [v for vs in neg_d.values() for v in vs]
    return {"per_decile": per, "global_ks": _ks(allp, alln),
             "global_positive_median_degree": statistics.median(allp) if allp else None,
             "global_negative_median_degree": statistics.median(alln) if alln else None}


# ------------------------------------------------------------------ freeze

def build(store: Store | None = None, splits_dir: Path = SPLITS_DIR) -> dict:
    """The frozen evaluation manifest: exhaustive counts and prevalence for
    every (grouping, setting, fold, label), plus the training sampler's
    diagnostics (which are NOT frozen — training negatives are resampleable)."""
    first = load(GROUPINGS[0], splits_dir)
    rec = recorded_from_store(set(first.universe), store)
    man: dict = {
        "seed": SEED, "splits_version": first.manifest["splits_version"],
        "recorded_pairs": len(rec), "recorded_fingerprint": rec.fingerprint(),
        "policy": {
            "evaluation": "exhaustive; every candidate pair scored, no sampling",
            "negative_pool": "every recorded pair excluded, whatever its label",
            "training": "degree-matched sampling, resampleable by seed",
        },
        "groupings": {},
    }
    for gname in GROUPINGS:
        split = load(gname, splits_dir)
        blk: dict = {"settings": {}, "degree_skew": _skew(split)}
        for setting in SETTINGS:
            per_fold = {}
            for fold in FOLDS:
                e = {lab: eval_set(split, rec, setting, fold, lab) for lab in LABELS}
                per_fold[fold] = {lab: {k: v for k, v in e[lab].items()
                                        if k not in ("positives", "negatives")}
                                  for lab in LABELS}
            blk["settings"][setting] = per_fold
        samp = sample_train_negatives(split, rec, PRIMARY, setting="S1")
        blk["train_sampler_primary_label"] = {k: v for k, v in samp.items()
                                              if k not in ("negatives", "matched")}
        blk["pool_availability_primary_label"] = pool_availability(split, rec, PRIMARY)
        man["groupings"][gname] = blk
    return {"manifest": man, "recorded": rec}


def _skew(split: Split) -> dict:
    """Train-vs-held-out degree skew, carried here so the results table can
    print it on every row of this grouping (the Butina grouping trades degree
    balance for keeping clusters intact)."""
    out = {}
    tr = [split.degree[k] for k in split.drugs_in("train")]
    for fold in ("val", "test"):
        xs = [split.degree[k] for k in split.drugs_in(fold)]
        out[fold] = {"ks_vs_train": _ks(tr, xs),
                     "median_degree_train": statistics.median(tr),
                     f"median_degree_{fold}": statistics.median(xs)}
    return out


def write(built: dict, out_dir: Path = EVAL_DIR) -> Path:
    if out_dir.exists():
        raise FileExistsError(
            f"{out_dir} exists. The evaluation set is a committed artifact and is never "
            "regenerated: a test set that can be silently rebuilt will be, at 2 a.m. in "
            "week 14. Delete the directory by hand if you really mean to replace it, and "
            "expect every result measured against it to be void.")
    out_dir.mkdir(parents=True)
    write_recorded(built["recorded"], out_dir)
    (out_dir / "manifest.json").write_text(
        json.dumps(built["manifest"], indent=2, default=str), encoding="utf-8")
    return out_dir


def load_eval(out_dir: Path = EVAL_DIR) -> tuple[Recorded, dict]:
    return (read_recorded(out_dir),
            json.loads((out_dir / "manifest.json").read_text(encoding="utf-8")))


def main(argv: list[str] | None = None) -> None:
    built = build()
    d = write(built)
    print(f"eval pairs -> {d}")
    print(json.dumps(built["manifest"], indent=2, default=str))


if __name__ == "__main__":
    main(sys.argv[1:])
