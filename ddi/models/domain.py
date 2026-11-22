"""P2's applicability domain.

A fingerprint model asked about a molecule unlike anything it trained on does
not return a weak answer; it returns a confident one drawn from nowhere.
``max_train_tanimoto`` is the guard, and below ``MIN_TANIMOTO`` P2 abstains
rather than guessing.

DEFINITIONS, both deliberate:

* Per DRUG: the maximum Tanimoto to any drug in the TRAINING set, **self
  included**. A training drug therefore scores 1.0 — correctly, since the
  model has seen it. (B2's analogue search excludes self, because a drug
  cannot be its own analogue. Different question, different rule.)
* Per PAIR: the **minimum** of the two endpoints' values. The weaker endpoint
  governs: a pair is only as assessable as its least familiar drug.

Only scorable drugs (those with a fingerprint) are in the reference set; a
drug with no structure is outside the domain by definition, not by distance.
"""

from __future__ import annotations

import numpy as np

MIN_TANIMOTO = 0.3
DOMAIN_VERSION = "domain-v1"


def tanimoto_matrix(query: np.ndarray, reference: np.ndarray) -> np.ndarray:
    """Tanimoto between every row of ``query`` and every row of ``reference``,
    on 0/1 bit arrays. Rows that are all zero (no structure) give 0.0."""
    q = query.astype(np.float32)
    r = reference.astype(np.float32)
    inter = q @ r.T
    union = q.sum(1)[:, None] + r.sum(1)[None, :] - inter
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(union > 0, inter / union, 0.0)
    return out.astype(np.float32)


def max_train_tanimoto(fps: np.ndarray, train_idx: np.ndarray,
                       scorable: np.ndarray | None = None) -> np.ndarray:
    """Per-drug max Tanimoto to the training set, self included.

    ``fps`` is (D, B) aligned to drug indices; ``train_idx`` indexes the
    training drugs. Unscorable drugs (no fingerprint) are returned as 0.0 and
    are excluded from the reference set.
    """
    ref = train_idx if scorable is None else train_idx[scorable[train_idx]]
    if len(ref) == 0:
        return np.zeros(len(fps), dtype=np.float32)
    sim = tanimoto_matrix(fps, fps[ref])
    out = sim.max(axis=1)
    if scorable is not None:
        out = np.where(scorable, out, 0.0).astype(np.float32)
    return out


def pair_domain(drug_max: np.ndarray, pairs: np.ndarray) -> np.ndarray:
    """Per-pair applicability: the weaker endpoint's value."""
    return np.minimum(drug_max[pairs[:, 0]], drug_max[pairs[:, 1]])


def in_domain(pair_max: np.ndarray, threshold: float = MIN_TANIMOTO) -> np.ndarray:
    return pair_max >= threshold


def abstention_report(pair_max: np.ndarray, threshold: float = MIN_TANIMOTO) -> dict:
    """The headline number, reported before any performance figure."""
    inside = in_domain(pair_max, threshold)
    n = len(pair_max)
    return {
        "threshold": threshold,
        "n_pairs": n,
        "n_in_domain": int(inside.sum()),
        "n_abstained": int(n - inside.sum()),
        "abstention_rate": round(float(1 - inside.mean()), 6) if n else None,
        "min_pair_tanimoto": round(float(pair_max.min()), 4) if n else None,
        "median_pair_tanimoto": round(float(np.median(pair_max)), 4) if n else None,
    }
