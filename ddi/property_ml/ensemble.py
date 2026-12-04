"""Small estimator wrappers for P1-v2 (picklable, scikit-learn style)."""

from __future__ import annotations

import numpy as np


class MeanEnsemble:
    """Unweighted mean of the raw positive-class probabilities of fitted
    fingerprint models. Members are fitted elsewhere, each at its own
    validation-selected hyperparameters; nothing is fitted here."""

    def __init__(self, members, names) -> None:
        self.members = list(members)
        self.names = list(names)

    def get_params(self, deep=True):
        return {"members": list(self.names)}

    def predict_proba(self, x):
        p = np.mean([m.predict_proba(x)[:, 1] for m in self.members], axis=0)
        return np.column_stack([1.0 - p, p])
