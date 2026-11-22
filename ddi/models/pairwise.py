"""P2 — the pairwise structure-based model.

SYMMETRIC BY CONSTRUCTION. Every feature block is invariant under swapping the
pair, because an unordered pair has no first and second drug:

    fp   = [fa + fb,  |fa - fb|,  fa * fb]      3 x 1024
    desc = [da + db,  |da - db|]                2 x 10

Concatenating ``[fa, fb]`` raw would let the model learn an ordering the data
does not have, and the same pair would score differently depending on which
drug was typed first. A test asserts element-wise equality under swap.

OUTPUT CONTRACT. The negative class is ``no_positive_signal``, never
``no_interaction`` (CLAUDE.md). Below the applicability domain the label is
``abstained`` and no probability is emitted.

CALIBRATION IS REPORTED ON TEST, NEVER ON THE FOLD IT WAS FIT ON. Isotonic
regression fit on validation and scored on validation gives ECE 0.000 by
construction (measured). The calibrator is fit on validation -- the same fold
early stopping uses -- and its ECE and reliability curve are reported on test.

TRAINED ON BALANCED DATA, CALIBRATED ON THE REAL PREVALENCE. Training uses
E2's degree-matched negatives at 1:1, which is a training convenience. The
validation fold used for calibration and for early stopping is E2's
EXHAUSTIVE set, at the true base rate (~13%), so calibrated probabilities mean
what they say on test. Calibrating on 1:1 data would overstate every
probability by roughly a factor of six.

MEMORY. Features are built in batches and fed to ``QuantileDMatrix`` through
an iterator, so the full 3,092-feature matrix is never materialised: 154k
training rows at float32 would be 1.9 GB before XGBoost's own copy.
"""

from __future__ import annotations

import numpy as np
import xgboost as xgb

MODEL_VERSION = "p2-v1"
N_BITS = 1024
BATCH = 8192

PARAMS = {
    "objective": "binary:logistic",
    "tree_method": "hist",
    "eval_metric": "aucpr",
    "max_depth": 6,
    "learning_rate": 0.1,
    "subsample": 0.8,
    "colsample_bytree": 0.5,
    "min_child_weight": 5,
    "n_jobs": -1,
}
N_ROUNDS = 1000          # 400 was not enough: val AUPRC still rising at 395
EARLY_STOPPING = 50


def gpu_available() -> bool:
    try:
        return xgb.build_info().get("USE_CUDA", False) and \
            xgb.device.cuda_available() if hasattr(xgb, "device") else \
            bool(xgb.build_info().get("USE_CUDA", False))
    except Exception:
        return False


# ------------------------------------------------------------------ features

def pair_features(fa: np.ndarray, fb: np.ndarray,
                  da: np.ndarray, db: np.ndarray) -> np.ndarray:
    """Symmetric features for one pair, or for aligned batches of pairs.

    Accepts 1-D (single pair) or 2-D (batch) inputs and returns the matching
    shape. Every block is symmetric in (a, b).
    """
    fp = np.concatenate([fa + fb, np.abs(fa - fb), fa * fb], axis=-1)
    desc = np.concatenate([da + db, np.abs(da - db)], axis=-1)
    return np.concatenate([fp, desc], axis=-1)


def n_features(n_bits: int = N_BITS, n_desc: int = 10) -> int:
    return 3 * n_bits + 2 * n_desc


def build_batch(pairs: np.ndarray, fps: np.ndarray, desc: np.ndarray) -> np.ndarray:
    """Feature matrix for a batch of pairs, as float32."""
    a, b = pairs[:, 0], pairs[:, 1]
    return pair_features(fps[a].astype(np.float32), fps[b].astype(np.float32),
                         desc[a], desc[b])


class _BatchIter(xgb.core.DataIter):
    """Streams feature batches into QuantileDMatrix, so the full matrix is
    never held in memory at once."""

    def __init__(self, pairs: np.ndarray, y: np.ndarray, fps: np.ndarray,
                 desc: np.ndarray, weights: np.ndarray | None = None) -> None:
        self.pairs, self.y, self.fps, self.desc, self.weights = pairs, y, fps, desc, weights
        self._i = 0
        super().__init__()

    def reset(self) -> None:
        self._i = 0

    def next(self, input_data) -> int:
        if self._i >= len(self.pairs):
            return 0
        lo, hi = self._i, min(self._i + BATCH, len(self.pairs))
        kw = {"data": build_batch(self.pairs[lo:hi], self.fps, self.desc),
              "label": self.y[lo:hi]}
        if self.weights is not None:
            kw["weight"] = self.weights[lo:hi]
        input_data(**kw)
        self._i = hi
        return 1


def quantile_matrix(pairs: np.ndarray, y: np.ndarray, fps: np.ndarray,
                    desc: np.ndarray, ref: xgb.QuantileDMatrix | None = None
                    ) -> xgb.QuantileDMatrix:
    return xgb.QuantileDMatrix(_BatchIter(pairs, y, fps, desc), ref=ref)


# --------------------------------------------------------------------- model

class P2:
    """Trained pairwise model plus its calibrator and applicability domain."""

    def __init__(self, booster: xgb.Booster, calibrator, drug_max: np.ndarray,
                 params: dict, best_iteration: int,
                 model_version: str = MODEL_VERSION) -> None:
        self.booster = booster
        self.calibrator = calibrator
        self.drug_max = drug_max
        self.params = params
        self.best_iteration = best_iteration
        self.model_version = model_version

    def raw_scores(self, pairs: np.ndarray, fps: np.ndarray,
                   desc: np.ndarray) -> np.ndarray:
        """Uncalibrated margins, in batches so test sets of 220k pairs fit."""
        out = np.empty(len(pairs), dtype=np.float64)
        for lo in range(0, len(pairs), BATCH):
            hi = min(lo + BATCH, len(pairs))
            dm = xgb.DMatrix(build_batch(pairs[lo:hi], fps, desc))
            out[lo:hi] = self.booster.predict(
                dm, iteration_range=(0, self.best_iteration + 1))
        return out

    def probabilities(self, pairs: np.ndarray, fps: np.ndarray,
                      desc: np.ndarray) -> np.ndarray:
        """Calibrated probabilities. Raw scores are not probabilities: the
        model is trained at 1:1 and the world is at ~13%."""
        return self.calibrator.predict(self.raw_scores(pairs, fps, desc))


def train(train_pairs: np.ndarray, train_y: np.ndarray,
          val_pairs: np.ndarray, val_y: np.ndarray,
          fps: np.ndarray, desc: np.ndarray, drug_max: np.ndarray, *,
          params: dict | None = None, seed: int = 0, use_gpu: bool = False,
          n_rounds: int = N_ROUNDS, verbose: bool = False) -> P2:
    """Fit on balanced training pairs; early-stop and calibrate on the
    exhaustive validation fold."""
    from sklearn.isotonic import IsotonicRegression

    p = {**PARAMS, **(params or {}), "seed": seed}
    if use_gpu:
        p["device"] = "cuda"

    dtrain = quantile_matrix(train_pairs, train_y, fps, desc)
    dval = quantile_matrix(val_pairs, val_y, fps, desc, ref=dtrain)
    booster = xgb.train(p, dtrain, num_boost_round=n_rounds,
                        evals=[(dtrain, "train"), (dval, "val")],
                        early_stopping_rounds=EARLY_STOPPING,
                        verbose_eval=50 if verbose else False)
    best = booster.best_iteration

    model = P2(booster, None, drug_max, p, best)
    # Isotonic on the VALIDATION fold's own prevalence, not training's.
    raw_val = model.raw_scores(val_pairs, fps, desc)
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
    iso.fit(raw_val, val_y)
    model.calibrator = iso
    return model


# --------------------------------------------------------- contract records

def predictions(model: P2, pairs: np.ndarray, drug_keys: list[str],
                fps: np.ndarray, desc: np.ndarray, *,
                threshold: float, domain_threshold: float | None = None) -> list:
    """``PairPrediction`` records for a batch of pairs.

    The negative class is ``no_positive_signal``; outside the applicability
    domain the label is ``abstained`` and no probability is emitted.
    """
    from ddi.contracts.records import PairPrediction
    from ddi.models.domain import MIN_TANIMOTO, pair_domain

    dt = MIN_TANIMOTO if domain_threshold is None else domain_threshold
    pm = pair_domain(model.drug_max, pairs)
    inside = pm >= dt
    probs = np.full(len(pairs), np.nan)
    if inside.any():
        probs[inside] = model.probabilities(pairs[inside], fps, desc)

    out = []
    for i, (a, b) in enumerate(pairs):
        ok = bool(inside[i])
        label = ("abstained" if not ok else
                 "potential_interaction" if probs[i] >= threshold else
                 "no_positive_signal")
        out.append(PairPrediction(
            pair_key=(drug_keys[a], drug_keys[b]), label=label,
            calibrated_probability=None if not ok else float(probs[i]),
            in_applicability_domain=ok, max_train_tanimoto=float(pm[i]),
            model_version=model.model_version))
    return out
