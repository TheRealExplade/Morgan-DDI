"""E1 grouping: the units a split moves as one, so near-duplicates and exact
duplicates cannot straddle it.

Two groupings, both reported on (CLAUDE.md, batch 3 Part 2):

* ``fpident``  — fingerprint-identical drugs (same ECFP4 bits). The minimum
                 defensible grouping: identical features on both sides of a
                 split is leakage by construction.
* ``butina``   — Butina clustering at a Tanimoto threshold, which also keeps
                 near-duplicates together.

The Butina threshold is CHOSEN FROM THE MEASURED CLUSTER DISTRIBUTION, not
assumed: drug chemical space is clumpy, and a threshold that is too loose
produces one giant cluster, which makes a group-aware split degenerate (the
cluster lands wholly on one side and the test set loses its diversity).
``cluster_report`` is what that choice is made from.

Pure except for reading the store; no randomness.
"""

from __future__ import annotations

import statistics
from collections import Counter

from rdkit import DataStructs
from rdkit.ML.Cluster import Butina

GroupMap = dict[str, int]      # drug_key -> group id


def to_bitvects(bits: dict[str, list[int]]) -> tuple[list[str], list]:
    """(keys in a fixed order, ExplicitBitVects). Order is sorted by drug_key,
    so clustering never depends on store or dict order."""
    keys = sorted(bits)
    out = []
    for k in keys:
        bv = DataStructs.ExplicitBitVect(len(bits[k]))
        bv.SetBitsFromList([i for i, b in enumerate(bits[k]) if b])
        out.append(bv)
    return keys, out


def butina_clusters(bits: dict[str, list[int]], cutoff: float) -> GroupMap:
    """Butina clustering at Tanimoto >= ``cutoff`` (distance <= 1 - cutoff).

    Deterministic: inputs are ordered by drug_key and Butina itself is
    deterministic given that order.
    """
    keys, fps = to_bitvects(bits)
    n = len(keys)
    dists: list[float] = []
    for i in range(1, n):
        sims = DataStructs.BulkTanimotoSimilarity(fps[i], fps[:i])
        dists.extend(1.0 - s for s in sims)
    clusters = Butina.ClusterData(dists, n, 1.0 - cutoff, isDistData=True)
    # Canonical ids: clusters sorted by their smallest member's key.
    ordered = sorted(clusters, key=lambda c: min(keys[i] for i in c))
    return {keys[i]: gid for gid, c in enumerate(ordered) for i in c}


def fingerprint_identical_groups(bits: dict[str, list[int]]) -> GroupMap:
    """One group per distinct fingerprint."""
    by_fp: dict[tuple[int, ...], list[str]] = {}
    for k in sorted(bits):
        by_fp.setdefault(tuple(bits[k]), []).append(k)
    ordered = sorted(by_fp.values(), key=lambda ks: ks[0])
    return {k: gid for gid, ks in enumerate(ordered) for k in ks}


def group_sizes(groups: GroupMap) -> list[int]:
    return sorted(Counter(groups.values()).values(), reverse=True)


def describe(groups: GroupMap) -> dict:
    sizes = group_sizes(groups)
    n = len(groups)
    return {
        "drugs": n, "groups": len(sizes),
        "largest": sizes[0] if sizes else 0,
        "largest_fraction": round(sizes[0] / n, 4) if n else None,
        "top10": sizes[:10],
        "singletons": sum(s == 1 for s in sizes),
        "singleton_fraction": round(sum(s == 1 for s in sizes) / n, 4) if n else None,
        "median_size": statistics.median(sizes) if sizes else None,
    }


# A cluster holding more than this fraction of all drugs makes a group-aware
# split degenerate: it must land wholly on one side, and the other side loses
# most of its chemical diversity.
MAX_CLUSTER_FRACTION = 0.20
PREFERRED_CUTOFF = 0.5          # the specified threshold; kept only if it passes


def cluster_report(bits: dict[str, list[int]],
                   cutoffs: tuple[float, ...] = (0.4, 0.5, 0.6, 0.7, 0.8),
                   preferred: float = PREFERRED_CUTOFF) -> dict:
    """Butina cluster distribution at every cutoff, and the cutoff to use.

    The preferred (specified) cutoff is kept when its largest cluster is under
    ``MAX_CLUSTER_FRACTION``; otherwise the loosest tighter cutoff that passes
    is chosen, and ``tightened`` records that it was not free.
    """
    per = {f"{c:.1f}": describe(butina_clusters(bits, c)) for c in cutoffs}
    passes = {c: per[f"{c:.1f}"]["largest_fraction"] <= MAX_CLUSTER_FRACTION for c in cutoffs}
    if passes.get(preferred, False):
        chosen, why = preferred, (
            f"specified cutoff {preferred}; largest cluster "
            f"{per[f'{preferred:.1f}']['largest_fraction']:.2%} of drugs, under the "
            f"{MAX_CLUSTER_FRACTION:.0%} degeneracy limit")
    else:
        tighter = [c for c in cutoffs if c > preferred and passes[c]]
        chosen = min(tighter) if tighter else None
        why = (f"specified cutoff {preferred} FAILED the {MAX_CLUSTER_FRACTION:.0%} limit "
               f"(largest cluster {per[f'{preferred:.1f}']['largest_fraction']:.2%}); "
               f"tightened to {chosen}")
    return {"fpident": describe(fingerprint_identical_groups(bits)),
            "butina": per,
            "max_cluster_fraction": MAX_CLUSTER_FRACTION,
            "preferred_cutoff": preferred,
            "chosen_cutoff": chosen,
            "cutoff_rationale": why}
