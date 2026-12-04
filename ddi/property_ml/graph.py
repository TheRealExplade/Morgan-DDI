"""A Chemprop-style directed message-passing network (D-MPNN) for P1-v2.

Written against PyTorch alone (the chemprop package is not a dependency). It
follows Chemprop v1: directed bond messages, atom features and bond features
of the same kind, mean readout and a two-layer feed-forward head. It exposes the
small scikit-learn surface P1 needs (``fit``, ``predict_proba``) over a list of
feature SMILES, and is pickled by joblib like the other estimators.

Deterministic on CPU: fixed seeds, a fixed thread count, deterministic algorithms.
"""

from __future__ import annotations

import copy

import numpy as np
from rdkit import Chem, rdBase
from sklearn.metrics import average_precision_score

ATOMIC = (1, 5, 6, 7, 8, 9, 14, 15, 16, 17, 35, 53)
HYBRID = ("SP", "SP2", "SP3", "SP3D", "SP3D2")
CHIRAL = ("CHI_UNSPECIFIED", "CHI_TETRAHEDRAL_CW", "CHI_TETRAHEDRAL_CCW", "CHI_OTHER")
BOND = ("SINGLE", "DOUBLE", "TRIPLE", "AROMATIC")
STEREO = ("STEREONONE", "STEREOANY", "STEREOZ", "STEREOE", "STEREOCIS", "STEREOTRANS")
N_THREADS = 8


def _onehot(value, choices) -> list[float]:
    out = [0.0] * (len(choices) + 1)
    out[choices.index(value) if value in choices else len(choices)] = 1.0
    return out


def atom_features(a) -> list[float]:
    return (_onehot(a.GetAtomicNum(), ATOMIC) + _onehot(a.GetTotalDegree(), (0, 1, 2, 3, 4, 5))
            + _onehot(a.GetFormalCharge(), (-2, -1, 0, 1, 2)) + _onehot(str(a.GetChiralTag()), CHIRAL)
            + _onehot(a.GetTotalNumHs(), (0, 1, 2, 3, 4)) + _onehot(str(a.GetHybridization()), HYBRID)
            + [float(a.GetIsAromatic()), a.GetMass() * 0.01])


def bond_features(b) -> list[float]:
    return (_onehot(str(b.GetBondType()), BOND) + [float(b.GetIsConjugated()), float(b.IsInRing())]
            + _onehot(str(b.GetStereo()), STEREO))


N_ATOM = len(atom_features(Chem.MolFromSmiles("C").GetAtomWithIdx(0)))
N_BOND = len(bond_features(Chem.MolFromSmiles("CC").GetBondWithIdx(0)))


def featurize(smiles: str):
    """(atom features, edge source, edge target, edge features); edges come in
    reverse pairs (2k, 2k+1), so the reverse of edge i is i ^ 1."""
    with rdBase.BlockLogs():
        mol = Chem.MolFromSmiles(smiles)
    if mol is None or mol.GetNumAtoms() == 0:
        raise ValueError(f"cannot featurize {smiles!r}")
    x = np.asarray([atom_features(a) for a in mol.GetAtoms()], dtype=np.float32)
    src, dst, ef = [], [], []
    for b in mol.GetBonds():
        i, j, f = b.GetBeginAtomIdx(), b.GetEndAtomIdx(), bond_features(b)
        src += [i, j]
        dst += [j, i]
        ef += [f, f]
    return (x, np.asarray(src, dtype=np.int64), np.asarray(dst, dtype=np.int64),
            np.asarray(ef, dtype=np.float32).reshape(-1, N_BOND))


def _batch(graphs, torch):
    xs, src, dst, ef, owner, off = [], [], [], [], [], 0
    for g, (x, s, d, e) in enumerate(graphs):
        xs.append(x)
        src.append(s + off)
        dst.append(d + off)
        ef.append(e)
        owner.append(np.full(len(x), g, dtype=np.int64))
        off += len(x)
    t = lambda a, dt: torch.from_numpy(np.concatenate(a)).to(dt)       # noqa: E731
    return (t(xs, torch.float32), t(src, torch.long), t(dst, torch.long),
            t(ef, torch.float32), t(owner, torch.long), len(graphs))


def _network(hidden: int, depth: int, dropout: float):
    import torch
    from torch import nn

    class DMPNN(nn.Module):
        def __init__(self):
            super().__init__()
            self.wi = nn.Linear(N_ATOM + N_BOND, hidden, bias=False)
            self.wh = nn.Linear(hidden, hidden, bias=False)
            self.wo = nn.Linear(N_ATOM + hidden, hidden)
            self.head = nn.Sequential(nn.Dropout(dropout), nn.Linear(hidden, hidden), nn.ReLU(),
                                      nn.Dropout(dropout), nn.Linear(hidden, 1))
            self.drop = nn.Dropout(dropout)

        def forward(self, x, src, dst, ef, owner, n_graphs):
            h0 = torch.relu(self.wi(torch.cat([x[src], ef], dim=1)))
            h = h0
            rev = torch.arange(len(src)) ^ 1
            for _ in range(depth - 1):
                incoming = torch.zeros(len(x), hidden).index_add_(0, dst, h)
                h = self.drop(torch.relu(h0 + self.wh(incoming[src] - h[rev])))
            incoming = torch.zeros(len(x), hidden).index_add_(0, dst, h)
            atoms = self.drop(torch.relu(self.wo(torch.cat([x, incoming], dim=1))))
            total = torch.zeros(n_graphs, hidden).index_add_(0, owner, atoms)
            count = torch.zeros(n_graphs).index_add_(0, owner, torch.ones(len(x))).clamp(min=1)
            return self.head(total / count[:, None]).squeeze(1)

    return DMPNN()


class GraphClassifier:
    """D-MPNN binary classifier. ``fit`` early-stops on validation AP only."""

    def __init__(self, depth: int = 3, hidden: int = 300, dropout: float = 0.1,
                 lr: float = 1e-3, batch: int = 64, max_epochs: int = 40,
                 patience: int = 8, seed: int = 20261123) -> None:
        self.depth, self.hidden, self.dropout, self.lr = depth, hidden, dropout, lr
        self.batch, self.max_epochs, self.patience, self.seed = batch, max_epochs, patience, seed
        self.state = None
        self.best_epoch = None
        self.history: list[float] = []

    def get_params(self, deep=True):
        return {"depth": self.depth, "hidden": self.hidden, "dropout": self.dropout, "lr": self.lr,
                "batch": self.batch, "max_epochs": self.max_epochs, "patience": self.patience,
                "seed": self.seed}

    def _setup(self):
        import torch
        torch.set_num_threads(N_THREADS)
        torch.use_deterministic_algorithms(True)
        return torch

    def _scores(self, net, graphs, torch):
        net.eval()
        out = []
        with torch.no_grad():
            for lo in range(0, len(graphs), 256):
                out.append(torch.sigmoid(net(*_batch(graphs[lo:lo + 256], torch))).numpy())
        return np.concatenate(out) if out else np.zeros(0)

    def fit(self, smiles, y, val=None):
        torch = self._setup()
        torch.manual_seed(self.seed)
        rng = np.random.default_rng(self.seed)
        graphs = [featurize(s) for s in smiles]
        y = np.asarray(y, dtype=np.float32)
        val_graphs = [featurize(s) for s in val[0]] if val is not None else None
        net = _network(self.hidden, self.depth, self.dropout)
        opt = torch.optim.Adam(net.parameters(), lr=self.lr)
        loss = torch.nn.BCEWithLogitsLoss(
            pos_weight=torch.tensor(float((y == 0).sum() / max((y == 1).sum(), 1))))
        best, stale = -1.0, 0
        for epoch in range(self.max_epochs):
            net.train()
            order = rng.permutation(len(graphs))
            for lo in range(0, len(order), self.batch):
                take = order[lo:lo + self.batch]
                if len(take) < 2:
                    continue
                opt.zero_grad()
                out = net(*_batch([graphs[i] for i in take], torch))
                loss(out, torch.from_numpy(y[take])).backward()
                opt.step()
            if val is None:
                self.state, self.best_epoch = copy.deepcopy(net.state_dict()), epoch
                continue
            ap = float(average_precision_score(val[1], self._scores(net, val_graphs, torch)))
            self.history.append(ap)
            if ap > best:
                best, stale, self.best_epoch = ap, 0, epoch
                self.state = copy.deepcopy(net.state_dict())
            else:
                stale += 1
                if stale >= self.patience:
                    break
        return self

    def predict_proba(self, smiles):
        torch = self._setup()
        net = _network(self.hidden, self.depth, self.dropout)
        net.load_state_dict(self.state)
        p = self._scores(net, [featurize(s) for s in smiles], torch)
        return np.column_stack([1.0 - p, p])
