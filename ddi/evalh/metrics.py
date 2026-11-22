"""E4 — metrics, with honest uncertainty.

Two things here are easy to get wrong and both are load-bearing:

1. AUPRC is meaningless without its base rate. An AUPRC of 0.30 is excellent
   at a prevalence of 0.11 and poor at 0.50. Every AUPRC this module returns
   carries its prevalence.

2. Drug pairs are NOT independent observations. They share endpoints, so a
   bootstrap that resamples pairs treats ~224,000 correlated observations as
   independent and produces intervals several times too narrow. The effective
   sample size is the number of DRUGS -- 222 in S2, not 2,583. We resample
   drugs.

Written by the project lead; the thin wrappers at the bottom are adapted to
the store/eval API by A.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from sklearn.metrics import (
    average_precision_score,
    precision_recall_curve,
    roc_auc_score,
)


# --------------------------------------------------------------------------
# results
# --------------------------------------------------------------------------

@dataclass
class MetricRow:
    """One row of the results table. Everything needed to read it is on it."""

    model: str                  # "P2" | "B0" | "B1" | "B2"
    setting: str                # "S0" | "S1" | "S2"
    grouping: str               # "butina" | "fpident"
    stratum: str                # "full" | "controlled" | "controlled_p70" | ...
    label: str                  # "label_major" | "label_all"

    n_pairs: int
    n_positive: int
    prevalence: float           # the AUPRC floor. Never omit it.

    auroc: float
    auroc_ci: tuple[float, float]
    auprc: float
    auprc_ci: tuple[float, float]

    n_drugs_effective: int      # what the CI is actually based on
    ece: float | None = None
    reliability: list[dict] = field(default_factory=list)

    # the grouping's degree skew travels with every row, per Gate 2
    ks_vs_train: float | None = None
    median_degree_train: float | None = None
    median_degree_test: float | None = None

    # set on P2 rows so the comparison is on the SAME LINE, not a separate table
    b1_auroc: float | None = None
    b2_auroc: float | None = None

    excluded_unscorable: int = 0   # pairs dropped because a drug has no features


# --------------------------------------------------------------------------
# point estimates
# --------------------------------------------------------------------------

def point_metrics(y: np.ndarray, scores: np.ndarray) -> dict:
    """AUROC and AUPRC. Returns NaN rather than raising on degenerate input --
    a stratum with no positives is a legitimate thing to report as undefined.
    """
    if y.sum() == 0 or y.sum() == len(y):
        return {"auroc": float("nan"), "auprc": float("nan"),
                "prevalence": float(y.mean())}
    return {
        "auroc": float(roc_auc_score(y, scores)),
        "auprc": float(average_precision_score(y, scores)),
        "prevalence": float(y.mean()),
    }


def threshold_from_validation(y_val: np.ndarray, s_val: np.ndarray) -> float:
    """Pick the operating threshold on VALIDATION. Never on test.

    Maximises F1. If you prefer a different objective (recall at fixed
    precision is defensible for a screening tool) change it here and say so --
    but choose it once, on validation, and apply it unchanged to test.
    """
    prec, rec, thr = precision_recall_curve(y_val, s_val)
    with np.errstate(divide="ignore", invalid="ignore"):
        f1 = np.where((prec + rec) > 0, 2 * prec * rec / (prec + rec), 0.0)
    # precision_recall_curve returns one more point than thresholds
    return float(thr[int(np.argmax(f1[:-1]))])


# --------------------------------------------------------------------------
# calibration
# --------------------------------------------------------------------------

def calibration(
    y: np.ndarray, p: np.ndarray, n_bins: int = 10
) -> tuple[float, list[dict]]:
    """Expected calibration error plus the reliability curve behind it.

    Equal-width bins over [0, 1]. Returns the ECE and the per-bin detail, so
    the curve can be plotted and so a single ECE number can't hide a model
    that is wildly off in the bins that matter.
    """
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, n_bins - 1)

    ece = 0.0
    curve: list[dict] = []
    for b in range(n_bins):
        m = idx == b
        if not m.any():
            continue
        conf = float(p[m].mean())
        obs = float(y[m].mean())
        w = float(m.sum()) / len(y)
        ece += w * abs(conf - obs)
        curve.append(
            {"bin": b, "lo": float(edges[b]), "hi": float(edges[b + 1]),
             "n": int(m.sum()), "mean_predicted": conf, "observed": obs}
        )
    return float(ece), curve


# --------------------------------------------------------------------------
# clustered bootstrap -- the part that matters
# --------------------------------------------------------------------------

def clustered_bootstrap(
    y: np.ndarray,
    scores: np.ndarray,
    pairs: np.ndarray,          # (N, 2) drug indices
    drug_ids: np.ndarray,       # (D,) the drugs these pairs are drawn from
    metric: str = "auroc",
    n_boot: int = 1000,
    alpha: float = 0.05,
    seed: int = 0,
) -> tuple[float, float, int]:
    """Resample DRUGS with replacement; weight each pair by the product of its
    endpoints' multiplicities.

    Why multiplicity rather than "keep the pair if both endpoints survive":
    the naive version silently discards most of the sample each iteration
    (roughly 1 - (1-1/e)^2 of pairs) and underweights drugs drawn more than
    once. Weighting by mult[a] * mult[b] is the correct generalisation of the
    cluster bootstrap to dyadic data, and sklearn takes sample weights
    directly.

    Returns (lo, hi, n_drugs). The third value is the TRUE effective sample
    size -- report it, because 222 drugs is a very different claim from
    2,583 pairs.
    """
    rng = np.random.default_rng(seed)
    n_drugs = len(drug_ids)
    pos = {int(d): i for i, d in enumerate(drug_ids)}
    a = np.fromiter((pos[int(x)] for x in pairs[:, 0]), int, len(pairs))
    b = np.fromiter((pos[int(x)] for x in pairs[:, 1]), int, len(pairs))

    fn = roc_auc_score if metric == "auroc" else average_precision_score
    stats: list[float] = []

    for _ in range(n_boot):
        draw = rng.integers(0, n_drugs, size=n_drugs)
        mult = np.bincount(draw, minlength=n_drugs)
        w = (mult[a] * mult[b]).astype(np.float64)
        if w.sum() == 0:
            continue
        keep = w > 0
        yk = y[keep]
        if yk.sum() == 0 or yk.sum() == len(yk):
            continue          # degenerate resample; skip rather than crash
        stats.append(float(fn(yk, scores[keep], sample_weight=w[keep])))

    if len(stats) < n_boot // 4:
        return float("nan"), float("nan"), n_drugs

    lo, hi = np.quantile(stats, [alpha / 2, 1 - alpha / 2])
    return float(lo), float(hi), n_drugs


def paired_clustered_bootstrap(
    y: np.ndarray,
    scores_a: np.ndarray,
    scores_b: np.ndarray,
    pairs: np.ndarray,          # (N, 2) drug indices
    drug_ids: np.ndarray,       # (D,) the drugs these pairs are drawn from
    metric: str = "auroc",
    n_boot: int = 1000,
    alpha: float = 0.05,
    seed: int = 0,
) -> dict:
    """Interval on the DIFFERENCE metric(a) - metric(b), both models scored on
    the same pairs within each resample.

    This is the test the decision rule uses (preregistration.md, amended
    2026-11-20 before P2 was trained). Comparing two marginal intervals and
    asking whether they overlap throws away the pairing: P2 and a baseline are
    scored on the SAME test pairs, so the drug-level noise that dominates both
    estimates is common to both and cancels in the difference. On S1 the
    marginal intervals are each about +/- 0.033, so separation would need a
    gap of roughly 0.066 -- a test that essentially cannot fire. The paired
    interval is far tighter without being less honest.

    The same resampled drugs and the same pair weights are applied to both
    models in every iteration; that is what makes it paired.

    Returns the observed difference, its interval, and the fraction of
    iterations in which a beat b (a sign-consistency check that does not
    depend on the interval).
    """
    rng = np.random.default_rng(seed)
    n_drugs = len(drug_ids)
    pos = {int(d): i for i, d in enumerate(drug_ids)}
    a_idx = np.fromiter((pos[int(x)] for x in pairs[:, 0]), int, len(pairs))
    b_idx = np.fromiter((pos[int(x)] for x in pairs[:, 1]), int, len(pairs))

    fn = roc_auc_score if metric == "auroc" else average_precision_score
    deltas: list[float] = []

    for _ in range(n_boot):
        draw = rng.integers(0, n_drugs, size=n_drugs)
        mult = np.bincount(draw, minlength=n_drugs)
        w = (mult[a_idx] * mult[b_idx]).astype(np.float64)
        keep = w > 0
        yk = y[keep]
        if yk.sum() == 0 or yk.sum() == len(yk):
            continue
        wk = w[keep]
        deltas.append(float(fn(yk, scores_a[keep], sample_weight=wk))
                      - float(fn(yk, scores_b[keep], sample_weight=wk)))

    observed = (float("nan") if y.sum() in (0, len(y))
                else float(fn(y, scores_a)) - float(fn(y, scores_b)))
    if len(deltas) < n_boot // 4:
        return {"metric": metric, "observed_delta": observed, "lo": float("nan"),
                "hi": float("nan"), "excludes_zero": False, "frac_a_better": float("nan"),
                "n_drugs": n_drugs, "n_boot_used": len(deltas)}

    lo, hi = (float(v) for v in np.quantile(deltas, [alpha / 2, 1 - alpha / 2]))
    return {"metric": metric, "observed_delta": observed, "lo": lo, "hi": hi,
            "excludes_zero": bool(lo > 0 or hi < 0),
            "frac_a_better": float(np.mean(np.array(deltas) > 0)),
            "n_drugs": n_drugs, "n_boot_used": len(deltas)}


def naive_pair_bootstrap(
    y: np.ndarray, scores: np.ndarray, metric: str = "auroc",
    n_boot: int = 1000, alpha: float = 0.05, seed: int = 0,
) -> tuple[float, float]:
    """Resamples PAIRS. Wrong for this data -- provided only so Gate 5's
    check can assert that the clustered interval is wider."""
    rng = np.random.default_rng(seed)
    fn = roc_auc_score if metric == "auroc" else average_precision_score
    n = len(y)
    stats: list[float] = []
    for _ in range(n_boot):
        i = rng.integers(0, n, size=n)
        yi = y[i]
        if yi.sum() == 0 or yi.sum() == len(yi):
            continue
        stats.append(float(fn(yi, scores[i])))
    lo, hi = np.quantile(stats, [alpha / 2, 1 - alpha / 2])
    return float(lo), float(hi)


def assert_clustered_is_wider(
    y: np.ndarray, scores: np.ndarray, pairs: np.ndarray, drug_ids: np.ndarray,
) -> dict:
    """Gate 5, criterion 1. If the clustered interval is NOT wider, the
    bootstrap is wrong -- usually the drug index mapping."""
    c_lo, c_hi, n_d = clustered_bootstrap(y, scores, pairs, drug_ids)
    n_lo, n_hi = naive_pair_bootstrap(y, scores)
    out = {
        "clustered_width": c_hi - c_lo,
        "naive_width": n_hi - n_lo,
        "ratio": (c_hi - c_lo) / (n_hi - n_lo) if (n_hi - n_lo) else float("nan"),
        "n_drugs": n_d,
        "n_pairs": len(y),
    }
    assert out["clustered_width"] > out["naive_width"], (
        f"clustered CI ({out['clustered_width']:.4f}) is not wider than naive "
        f"({out['naive_width']:.4f}) -- the cluster bootstrap is not working"
    )
    return out


# --------------------------------------------------------------------------
# assembling a row
# --------------------------------------------------------------------------

def build_row(
    *,
    model: str, setting: str, grouping: str, stratum: str, label: str,
    y: np.ndarray, scores: np.ndarray, pairs: np.ndarray, drug_ids: np.ndarray,
    probabilities: np.ndarray | None = None,
    skew: dict | None = None,
    b1_auroc: float | None = None,
    b2_auroc: float | None = None,
    excluded_unscorable: int = 0,
    seed: int = 0,
    n_boot: int = 1000,
) -> MetricRow:
    """``n_boot=0`` returns point estimates with NaN intervals -- for rows
    where the interval is not the thing being claimed (e.g. extra seeds, whose
    purpose is sign-consistency)."""
    pm = point_metrics(y, scores)
    if n_boot:
        au_lo, au_hi, n_d = clustered_bootstrap(
            y, scores, pairs, drug_ids, "auroc", n_boot=n_boot, seed=seed)
        ap_lo, ap_hi, _ = clustered_bootstrap(
            y, scores, pairs, drug_ids, "auprc", n_boot=n_boot, seed=seed)
    else:
        au_lo = au_hi = ap_lo = ap_hi = float("nan")
        n_d = len(drug_ids)

    ece, curve = (None, [])
    if probabilities is not None:
        ece, curve = calibration(y, probabilities)

    skew = skew or {}
    return MetricRow(
        model=model, setting=setting, grouping=grouping, stratum=stratum,
        label=label,
        n_pairs=len(y), n_positive=int(y.sum()), prevalence=pm["prevalence"],
        auroc=pm["auroc"], auroc_ci=(au_lo, au_hi),
        auprc=pm["auprc"], auprc_ci=(ap_lo, ap_hi),
        n_drugs_effective=n_d,
        ece=ece, reliability=curve,
        ks_vs_train=skew.get("ks"),
        median_degree_train=skew.get("median_train"),
        median_degree_test=skew.get("median_test"),
        b1_auroc=b1_auroc, b2_auroc=b2_auroc,
        excluded_unscorable=excluded_unscorable,
    )


def format_table(rows: list[MetricRow]) -> str:
    """One line per row, with the baselines on the SAME line as the model.

    Separating P2 from its baselines into different tables is how a reader
    draws the wrong conclusion. The comparison is the finding.
    """
    head = (f"{'model':5} {'set':4} {'group':8} {'stratum':16} "
            f"{'prev':>6} {'AUROC':>6} {'95% CI':>15} {'AUPRC':>6} "
            f"{'B1':>6} {'B2':>6} {'nDrug':>6}")
    out = [head, "-" * len(head)]
    for r in rows:
        ci = f"[{r.auroc_ci[0]:.3f},{r.auroc_ci[1]:.3f}]"
        b1 = f"{r.b1_auroc:.3f}" if r.b1_auroc is not None else "-"
        b2 = f"{r.b2_auroc:.3f}" if r.b2_auroc is not None else "-"
        out.append(
            f"{r.model:5} {r.setting:4} {r.grouping:8} {r.stratum:16} "
            f"{r.prevalence:6.3f} {r.auroc:6.3f} {ci:>15} {r.auprc:6.3f} "
            f"{b1:>6} {b2:>6} {r.n_drugs_effective:6d}"
        )
    return "\n".join(out)
