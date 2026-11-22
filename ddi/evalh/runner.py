"""Part 6 runner: sweep on validation, then P2 vs B1/B2 on test.

    python -m ddi.evalh.runner sweep     # validation only; picks the config
    python -m ddi.evalh.runner final     # 3 seeds x setting x grouping -> results/

Everything the pre-registration fixed (results/preregistration.md) is read
from here, not re-decided: primary label, primary setting, primary stratum,
the decision rule as a PAIRED difference interval, and the sweep space
(radius in {2, 3} at 1024 bits -- bit length was shown at Gate 2 not to
matter).

Test is touched only by ``final``, and the config it uses is whatever
``sweep`` selected on validation.
"""

from __future__ import annotations

import csv
import json
import sys
import time
from itertools import product
from pathlib import Path

import numpy as np

from ddi.data.labels import PRIMARY
from ddi.evalh import baselines as B
from ddi.evalh import metrics as M
from ddi.evalh import negatives as N
from ddi.evalh.splits import GROUPINGS, SETTINGS, load
from ddi.models import domain as DOM
from ddi.models import pairwise as P

RESULTS = Path("results")
PRIMARY_SETTING = "S1"
PRIMARY_STRATUM = "controlled"
SEEDS = (0, 1, 2)
SWEEP_RADII = (2, 3)
SWEEP_GRID = {"max_depth": (4, 6), "learning_rate": (0.1, 0.3)}
DESCRIPTOR_ORDER = ("mw", "clogp", "tpsa", "hbd", "hba", "rotatable_bonds",
                    "fsp3", "aromatic_rings", "heavy_atoms", "formal_charge")


# ----------------------------------------------------------------- features

def radius_fingerprints(drug_keys: list[str], radius: int) -> dict[str, list[int]]:
    """ECFP bits at the given radius, 1024 bits, from D4's feature path.

    Radius 2 comes from the store (D4's committed fingerprints). Radius 3 is
    computed here and not stored: it is a sweep variable, not an artifact, and
    writing it would change D4's contract.
    """
    if radius == 2:
        return B.load_bits()

    from rdkit import Chem, rdBase
    from rdkit.Chem import rdFingerprintGenerator
    from ddi.data.chem.features import _invariants, feature_smiles
    from ddi.data.store import default_store

    store = default_store()
    gen = rdFingerprintGenerator.GetMorganGenerator(radius=radius, fpSize=P.N_BITS)
    out: dict[str, list[int]] = {}
    _quiet = rdBase.BlockLogs()  # noqa: F841
    for k in drug_keys:
        d = store.get_drug(k)
        if d is None or d.smiles_std is None:
            continue
        from ddi.data.chem.features import featurizable
        if not featurizable(d):
            continue
        mol = Chem.MolFromSmiles(feature_smiles(d))
        if mol is None:
            continue
        inv = _invariants(mol, features=False)
        out[k] = list(gen.GetFingerprint(mol, customAtomInvariants=inv).ToList())
    return out


def descriptor_matrix(drug_keys: list[str]) -> np.ndarray:
    """Standardised descriptors, aligned to drug_keys. Unknown drugs get 0."""
    from ddi.data.store import default_store
    from ddi.data.chem.features import REPRESENTATION_VERSION
    store = default_store()
    rows = []
    for k in drug_keys:
        d = store.get_drug(k)
        rep = None
        if d is not None and d.inchikey:
            rep = store.get_representation(d.inchikey, REPRESENTATION_VERSION)
        rows.append([rep.descriptors.get(n, 0.0) for n in DESCRIPTOR_ORDER] if rep
                    else [0.0] * len(DESCRIPTOR_ORDER))
    x = np.array(rows, dtype=np.float32)
    mu, sd = x.mean(0), x.std(0)
    return ((x - mu) / np.where(sd > 0, sd, 1.0)).astype(np.float32)


class Data:
    """Per (grouping, radius): everything P2 and the baselines need."""

    def __init__(self, grouping: str, radius: int, label: str = PRIMARY) -> None:
        self.split = load(grouping)
        self.rec, self.man = N.load_eval()
        self.label = label
        self.keys = self.split.universe
        self.idx = {k: i for i, k in enumerate(self.keys)}
        bits = radius_fingerprints(self.keys, radius)
        n_bits = len(next(iter(bits.values())))
        self.fps = np.array([bits.get(k, [0] * n_bits) for k in self.keys], dtype=np.uint8)
        self.scorable = np.array([k in bits for k in self.keys], dtype=bool)
        self.desc = descriptor_matrix(self.keys)
        self.radius = radius
        self.grouping = grouping

    def ids(self, pairs: np.ndarray) -> np.ndarray:
        return np.unique(pairs)

    def eval_pairs(self, setting: str, fold: str) -> tuple[np.ndarray, np.ndarray, int]:
        """E2's exhaustive set for the fold, minus unscorable pairs."""
        ev = N.eval_set(self.split, self.rec, setting, fold, self.label)
        keep = [p for p in ev["positives"] if self._ok(p)]
        negs = [p for p in ev["negatives"] if self._ok(p)]
        dropped = (ev["n_positives"] - len(keep)) + (ev["n_negatives"] - len(negs))
        pairs = np.array([(self.idx[a], self.idx[b]) for a, b in keep + negs],
                         dtype=np.int32).reshape(-1, 2)
        y = np.r_[np.ones(len(keep), np.uint8), np.zeros(len(negs), np.uint8)]
        return pairs, y, dropped

    def train_pairs(self, setting: str, seed: int) -> tuple[np.ndarray, np.ndarray]:
        """Training positives plus E2's degree-matched negatives at 1:1."""
        pos = [p for p in N.candidate_pairs(self.split, setting, "train")
               if self.rec.is_positive(self.label, p) and self._ok(p)]
        s = N.sample_train_negatives(self.split, self.rec, self.label,
                                     setting=setting, seed=N.SEED + seed)
        neg = [p for p in s["negatives"] if self._ok(p)]
        pairs = np.array([(self.idx[a], self.idx[b]) for a, b in pos + neg],
                         dtype=np.int32).reshape(-1, 2)
        y = np.r_[np.ones(len(pos), np.uint8), np.zeros(len(neg), np.uint8)]
        order = np.random.default_rng(seed).permutation(len(y))
        return pairs[order], y[order]

    def drug_max(self, setting: str) -> np.ndarray:
        train = np.array([self.idx[k] for k in self.split.drugs_in("train")], dtype=np.int32)
        return DOM.max_train_tanimoto(self.fps, train, self.scorable)

    def baseline_inputs(self, setting: str, fold: str = "test") -> B.BaselineInputs:
        bits = {k: list(self.fps[i]) for i, k in enumerate(self.keys) if self.scorable[i]}
        return B.load_inputs(self.split, self.rec, bits, setting, self.label, fold)

    def _ok(self, p: tuple[str, str]) -> bool:
        return self.scorable[self.idx[p[0]]] and self.scorable[self.idx[p[1]]]


# -------------------------------------------------------------------- sweep

def sweep(out: Path = RESULTS / "p2_sweep_v1.csv") -> dict:
    """Validation only. Picks the config by validation AUPRC on the primary
    setting and label; test is never read here."""
    rows = []
    use_gpu = P.gpu_available()
    for radius in SWEEP_RADII:
        for grouping in GROUPINGS:
            d = Data(grouping, radius)
            tp, ty = d.train_pairs(PRIMARY_SETTING, seed=0)
            vp, vy, _ = d.eval_pairs(PRIMARY_SETTING, "val")
            dmax = d.drug_max(PRIMARY_SETTING)
            for depth, lr in product(SWEEP_GRID["max_depth"], SWEEP_GRID["learning_rate"]):
                t0 = time.time()
                m = P.train(tp, ty, vp, vy, d.fps, d.desc, dmax,
                            params={"max_depth": depth, "learning_rate": lr},
                            seed=0, use_gpu=use_gpu)
                pr = m.probabilities(vp, d.fps, d.desc)
                pm = M.point_metrics(vy, pr)
                rows.append({"radius": radius, "grouping": grouping, "max_depth": depth,
                             "learning_rate": lr, "setting": PRIMARY_SETTING,
                             "val_auprc": round(pm["auprc"], 6),
                             "val_auroc": round(pm["auroc"], 6),
                             "val_prevalence": round(pm["prevalence"], 6),
                             "best_iteration": m.best_iteration,
                             "seconds": round(time.time() - t0, 1)})
                print(f"r{radius} {grouping} d{depth} lr{lr}: "
                      f"val AUPRC {pm['auprc']:.4f} AUROC {pm['auroc']:.4f} "
                      f"({rows[-1]['seconds']}s)", flush=True)
    RESULTS.mkdir(exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    # Mean validation AUPRC across groupings: one config for both, so the
    # grouping comparison is not confounded by different hyperparameters.
    agg: dict[tuple, list[float]] = {}
    for r in rows:
        agg.setdefault((r["radius"], r["max_depth"], r["learning_rate"]), []).append(
            r["val_auprc"])
    best = max(agg, key=lambda k: float(np.mean(agg[k])))
    chosen = {"radius": best[0], "max_depth": best[1], "learning_rate": best[2],
              "mean_val_auprc": round(float(np.mean(agg[best])), 6)}
    (RESULTS / "p2_chosen_config.json").write_text(json.dumps(chosen, indent=2),
                                                   encoding="utf-8")
    print(f"chosen: {chosen}")
    return chosen


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "sweep"
    if cmd == "sweep":
        sweep()
    else:
        from ddi.evalh.final import main as final_main
        final_main()
