"""E1 — evaluation splits. Written once, committed, never regenerated.

    make splits        # python -m ddi.evalh.splits   (FAILS if splits/v1 exists)

THE SPLIT IS OVER DRUGS, NEVER OVER PAIRS. Three settings:

| S0 | both endpoints in train; the PAIR is held out      | easiest |
| S1 | one endpoint held out entirely                      |         |
| S2 | both endpoints held out                             | hardest |

S2 is strictly harder than S1 by construction. If a model scores S2 >= S1,
something is wrong (batch 3 sanity table).

GROUPS MOVE AS ONE. Two groupings, both written and both reported:

* ``fpident`` — fingerprint-identical drugs (exact duplicates by feature)
* ``butina``  — Butina clusters at a Tanimoto cutoff chosen from the measured
                cluster-size distribution (``grouping.cluster_report``)

Even S0's pair-level hold-out is over GROUP pairs, not drug pairs: with a
drug-level grouping only, (X, Z) in train and (Y, Z) in test would leak
whenever X and Y are duplicates.

HELD-OUT DRUGS ARE STRATIFIED BY DEGREE DECILE. Hub drugs are both more
interaction-prone and better represented in training, so held-out drugs that
skew low-degree would make S1 and S2 easier for reasons that have nothing to
do with chemistry. Groups are binned by degree decile and allocated to
train/val/test within each decile, so every fold spans the degree range. The
achieved distributions are in the manifest.

ONE SPLIT SERVES BOTH LABELS. The drug-level partition is label-independent
(degree for stratification is taken over the full recorded graph), so
``label_all`` and ``label_major`` share it and differ only in which pairs count
as positives. A per-label split would make the two labels' results
incomparable.

VALIDATION IS PART OF THE SPLIT. Thresholds (E4) and calibration (P2) are
chosen on validation, never on test, which is only possible if the split ships
a validation fold with the same structure as its test fold.
"""

from __future__ import annotations

import csv
import hashlib
import json
import random
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

from sqlalchemy import select

from ddi.data import store as S
from ddi.data.chem.features import REPRESENTATION_VERSION
from ddi.data.labels import LABELS, PRIMARY, is_positive
from ddi.data.store import Store, default_store
from ddi.evalh.grouping import butina_clusters, cluster_report, fingerprint_identical_groups

SPLITS_VERSION = "v1"
SPLITS_DIR = Path("splits") / SPLITS_VERSION
SEED = 20261120

GROUPINGS = ("butina", "fpident")
SETTINGS = ("S0", "S1", "S2")
FOLDS = ("train", "val", "test")
# Drug-level fractions, applied WITHIN each degree decile.
FRACTIONS = {"train": 0.70, "val": 0.15, "test": 0.15}
N_DECILES = 10


# --------------------------------------------------------------- universe

def load_universe(store: Store, label_for_report: str = PRIMARY) -> dict:
    """The drugs and documented pairs a structure-based model can see.

    Universe: every featurisable drug (verified small molecule with a stored
    Representation) appearing in at least one documented record. Pairs: those
    documented records whose BOTH endpoints are in the universe — the only
    pairs P2 can featurise. Both labels' positives are a subset of these
    pairs, so the universe is label-independent.
    """
    with store.engine.connect() as c:
        fps = {r.drug_key: r.ecfp4_bits for r in c.execute(select(
            S.fingerprints.c.drug_key, S.fingerprints.c.ecfp4_bits).where(
            S.fingerprints.c.standardizer_version == REPRESENTATION_VERSION))}
        names = {r.drug_key: r.canonical_name for r in c.execute(select(
            S.drugs.c.drug_key, S.drugs.c.canonical_name))}
        docs = c.execute(select(S.documented_interactions.c.drug_key_a,
                                S.documented_interactions.c.drug_key_b,
                                S.documented_interactions.c.status,
                                S.documented_interactions.c.severity_text).where(
            S.documented_interactions.c.status == "documented")).all()

    in_record = {k for p in docs for k in (p.drug_key_a, p.drug_key_b)}
    universe = sorted(k for k in fps if k in in_record)
    uset = set(universe)
    pairs = [(p.drug_key_a, p.drug_key_b, p.severity_text) for p in docs
             if p.drug_key_a in uset and p.drug_key_b in uset]
    bits = {k: [1 if ch == "1" else 0 for ch in fps[k]] for k in universe}

    # Degree over the full recorded graph restricted to the universe: one
    # label-independent degree, used for stratification. Per-label degrees are
    # reported but never used to build the split.
    degree: Counter = Counter({k: 0 for k in universe})
    for a, b, _ in pairs:
        degree[a] += 1
        degree[b] += 1
    per_label_degree = {}
    for lab in LABELS:
        d: Counter = Counter({k: 0 for k in universe})
        for a, b, sev in pairs:
            if is_positive(lab, "documented", sev):
                d[a] += 1
                d[b] += 1
        per_label_degree[lab] = d
    return {"universe": universe, "pairs": pairs, "bits": bits, "names": names,
            "degree": degree, "per_label_degree": per_label_degree,
            "label_for_report": label_for_report}


# ------------------------------------------------------------ stratification

def _members(groups: dict[str, int]) -> dict[int, list[str]]:
    out: dict[int, list[str]] = defaultdict(list)
    for k, g in groups.items():
        out[g].append(k)
    return out


def decile_of(degree: Counter, universe: list[str]) -> dict[str, int]:
    """Degree decile (0 = lowest) per drug, by rank so bins are equal-sized
    even though the degree distribution is heavy-tailed."""
    ranked = sorted(universe, key=lambda k: (degree[k], k))
    n = len(ranked)
    return {k: min(N_DECILES - 1, i * N_DECILES // n) for i, k in enumerate(ranked)}


def allocate(groups: dict[str, int], degree: Counter, deciles: dict[str, int],
             seed: int) -> dict[str, str]:
    """Assign every drug to train/val/test, group-aware and decile-stratified.

    A group moves as one unit, so it is binned by its HIGHEST-degree member: a
    group containing a hub is a hub group. Within each decile the groups are
    shuffled with a fixed seed and allocated to whichever fold is furthest
    below its target drug count, which keeps the fractions close even though
    group sizes vary.
    """
    members = _members(groups)
    by_decile: dict[int, list[int]] = defaultdict(list)
    for g, ks in members.items():
        hub = max(ks, key=lambda k: (degree[k], k))
        by_decile[deciles[hub]].append(g)

    out: dict[str, str] = {}
    for dec in sorted(by_decile):
        gs = sorted(by_decile[dec], key=lambda g: (-len(members[g]), min(members[g])))
        # String seed: stable across processes (Python hashes it with SHA-512),
        # unlike a tuple, which random rejects, or hash(), which is salted.
        rng = random.Random(f"{seed}:decile{dec}")
        rng.shuffle(gs)
        total = sum(len(members[g]) for g in gs)
        have = dict.fromkeys(FOLDS, 0)
        for g in gs:
            deficit = {f: FRACTIONS[f] * total - have[f] for f in FOLDS}
            best = max(deficit.values())
            tied = sorted(f for f in FOLDS if deficit[f] >= best - 1e-9)
            # Breaking exact ties by fold name would favour one fold
            # systematically (val over test, measured): use the seeded rng.
            fold = tied[0] if len(tied) == 1 else rng.choice(tied)
            have[fold] += len(members[g])
            for k in members[g]:
                out[k] = fold
    return out


# ----------------------------------------------------------------- folds

def s0_fold_of(ga: int, gb: int, seed: int) -> str:
    """S0's pair-level hold-out, as a RULE over GROUP pairs rather than a list.

    Grouping the hold-out means duplicate drugs cannot put the same chemistry
    on both sides. Making it a rule rather than a file means it covers the
    WHOLE train pair space (277k–556k group pairs), not only the group pairs
    that happen to contain a documented pair — which is what lets E2 score
    S0 exhaustively instead of sampling. SHA-256 keyed by the seed is stable
    across processes and machines, unlike ``hash()``; the realised assignment
    is fingerprinted in the manifest so the rule cannot change unnoticed.
    """
    lo, hi = (ga, gb) if ga <= gb else (gb, ga)
    h = hashlib.sha256(f"{seed}:s0:{lo}:{hi}".encode()).digest()
    x = int.from_bytes(h[:8], "big") / 2 ** 64
    if x < FRACTIONS["val"]:
        return "val"
    if x < FRACTIONS["val"] + FRACTIONS["test"]:
        return "test"
    return "train"


S0_RULE = ("fold = bucket(sha256('<seed>:s0:<min group>:<max group>')[:8] / 2**64) "
           f"with val < {FRACTIONS['val']}, test < "
           f"{FRACTIONS['val'] + FRACTIONS['test']}, else train")


def pair_fold(setting: str, a: str, b: str, fold: dict[str, str], groups: dict[str, int],
              seed: int) -> str | None:
    """The fold this pair belongs to under this setting, or None if the
    setting does not use it."""
    fa, fb = fold[a], fold[b]
    if setting == "S0":
        if fa == fb == "train":
            if groups[a] == groups[b]:
                return None       # same group: not an S0 pair at all
            return s0_fold_of(groups[a], groups[b], seed)
        return None
    if setting == "S1":
        if fa == fb == "train":
            return "train"
        held = {fa, fb} - {"train"}
        if len(held) == 1 and "train" in (fa, fb):
            return held.pop()     # exactly one endpoint held out
        return None
    if setting == "S2":
        if fa == fb == "train":
            return "train"
        if fa == fb:
            return fa             # both endpoints held out, same fold
        return None
    raise ValueError(setting)


# ----------------------------------------------------------------- build

def _degree_stats(keys: list[str], degree: Counter) -> dict:
    if not keys:
        return {"drugs": 0}
    vals = sorted(degree[k] for k in keys)
    return {"drugs": len(vals), "min": vals[0], "median": statistics.median(vals),
            "mean": round(statistics.fmean(vals), 1), "max": vals[-1]}


def build(store: Store | None = None, seed: int = SEED) -> dict:
    """Compute both groupings' splits and the manifest. Writes nothing."""
    store = store or default_store()
    u = load_universe(store)
    universe, pairs, bits, degree = u["universe"], u["pairs"], u["bits"], u["degree"]
    deciles = decile_of(degree, universe)

    clusters = cluster_report(bits)
    cutoff = clusters["chosen_cutoff"]
    if cutoff is None:
        raise RuntimeError("no Butina cutoff keeps the largest cluster under the limit; "
                           f"distribution: {clusters['butina']}")

    group_maps = {"butina": butina_clusters(bits, cutoff),
                  "fpident": fingerprint_identical_groups(bits)}
    out: dict = {"manifest": {
        "splits_version": SPLITS_VERSION, "seed": seed,
        "representation_version": REPRESENTATION_VERSION,
        "universe": {
            "definition": load_universe.__doc__.strip().splitlines()[2].strip(),
            "drugs": len(universe), "documented_pairs": len(pairs)},
        "labels": {"primary": PRIMARY, "note":
                   "the drug-level split is label-independent; both labels share it"},
        "fractions": FRACTIONS, "deciles": N_DECILES,
        "butina_cutoff": cutoff, "cluster_report": clusters,
        "groupings": {}}}

    for gname, groups in group_maps.items():
        fold = allocate(groups, degree, deciles, seed)
        folds_by_drug = Counter(fold.values())
        # Fingerprint the S0 rule over the group pairs that carry a documented
        # pair: a bounded, meaningful audit set. If the rule or the grouping
        # changes, this changes, and a test fails.
        audit = sorted({tuple(sorted((groups[a], groups[b]))) for a, b, _ in pairs
                        if fold[a] == fold[b] == "train" and groups[a] != groups[b]})
        s0_audit = [(ga, gb, s0_fold_of(ga, gb, seed)) for ga, gb in audit]
        s0_fp = hashlib.sha256(
            ";".join(f"{ga},{gb},{f}" for ga, gb, f in s0_audit).encode()).hexdigest()

        held_out = {f: {k for k, v in fold.items() if v == f} for f in FOLDS}
        counts: dict = {}
        for setting in SETTINGS:
            per: dict = {lab: Counter() for lab in LABELS}
            all_pairs: Counter = Counter()
            endpoints: dict[str, set[str]] = {f: set() for f in FOLDS}
            group_pair_folds: dict[tuple[int, int], set[str]] = defaultdict(set)
            for a, b, sev in pairs:
                f = pair_fold(setting, a, b, fold, groups, seed)
                if f is None:
                    continue
                all_pairs[f] += 1
                endpoints[f] |= {a, b}
                group_pair_folds[tuple(sorted((groups[a], groups[b])))].add(f)
                for lab in LABELS:
                    if is_positive(lab, "documented", sev):
                        per[lab][f] += 1
            # THE criterion for S1/S2: a drug held out for test must not appear
            # in ANY training pair. (In S0 and S1 the *other*, train-side
            # endpoint of a test pair is in train by design, so counting all
            # shared endpoints would be meaningless.)
            leaked = {f: sorted(held_out[f] & endpoints["train"]) for f in ("val", "test")}
            counts[setting] = {
                "pairs_in_setting": dict(all_pairs),
                "positives": {lab: dict(per[lab]) for lab in LABELS},
                "distinct_endpoints": {f: len(endpoints[f]) for f in FOLDS},
                "held_out_drugs_appearing_in_a_train_pair":
                    {f: len(v) for f, v in leaked.items()},
                "held_out_drugs_leaked_examples": {f: v[:5] for f, v in leaked.items()},
                "group_pairs_spanning_folds": sum(len(v) > 1 for v in group_pair_folds.values()),
            }

        spanning = sum(len({fold[k] for k in ks}) > 1 for ks in
                       _members(groups).values())
        out["manifest"]["groupings"][gname] = {
            "groups": len(set(groups.values())),
            "groups_spanning_a_split": spanning,
            "drugs_per_fold": dict(folds_by_drug),
            "degree_by_fold": {f: _degree_stats([k for k in universe if fold[k] == f], degree)
                               for f in FOLDS},
            "decile_by_fold": {f: dict(sorted(Counter(
                deciles[k] for k in universe if fold[k] == f).items()))
                for f in FOLDS},
            "per_label_degree_by_fold": {
                lab: {f: _degree_stats([k for k in universe if fold[k] == f],
                                       u["per_label_degree"][lab]) for f in FOLDS}
                for lab in LABELS},
            "s0_rule": S0_RULE,
            "s0_audit_group_pairs": len(s0_audit),
            "s0_audit_folds": dict(Counter(f for _, _, f in s0_audit)),
            "s0_audit_fingerprint": s0_fp,
            "settings": counts,
        }
        out[gname] = {"fold": fold, "groups": groups}
    out["universe"] = u
    out["deciles"] = deciles
    return out


# ----------------------------------------------------------------- write

def write(built: dict, out_dir: Path = SPLITS_DIR) -> Path:
    """Write splits/v1/. REFUSES to overwrite: these are committed artifacts,
    and regenerating them silently invalidates every result already reported
    against them."""
    if out_dir.exists():
        raise FileExistsError(
            f"{out_dir} exists. Splits are a committed artifact and are never regenerated: "
            "delete the directory by hand if you really mean to replace them, and expect "
            "every result measured against the old splits to be void.")
    out_dir.mkdir(parents=True)
    u = built["universe"]
    universe, deciles = u["universe"], built["deciles"]

    with (out_dir / "drugs.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["drug_key", "canonical_name", "degree", "degree_label_all",
                    "degree_label_major", "decile", "group_butina", "fold_butina",
                    "group_fpident", "fold_fpident"])
        for k in universe:
            w.writerow([k, u["names"].get(k, ""), u["degree"][k],
                        u["per_label_degree"]["label_all"][k],
                        u["per_label_degree"]["label_major"][k], deciles[k],
                        built["butina"]["groups"][k], built["butina"]["fold"][k],
                        built["fpident"]["groups"][k], built["fpident"]["fold"][k]])

    (out_dir / "manifest.json").write_text(
        json.dumps(built["manifest"], indent=2, default=str), encoding="utf-8")
    return out_dir


# ------------------------------------------------------------------ load

class Split:
    """A written split, reloaded. The only way models reach E1's output."""

    def __init__(self, grouping: str, drugs: dict[str, dict], manifest: dict) -> None:
        self.grouping = grouping
        self.manifest = manifest
        self.seed = int(manifest["seed"])
        self.fold = {k: v[f"fold_{grouping}"] for k, v in drugs.items()}
        self.groups = {k: int(v[f"group_{grouping}"]) for k, v in drugs.items()}
        self.degree = {k: int(v["degree"]) for k, v in drugs.items()}
        self.decile = {k: int(v["decile"]) for k, v in drugs.items()}
        self.names = {k: v["canonical_name"] for k, v in drugs.items()}

    @property
    def universe(self) -> list[str]:
        return sorted(self.fold)

    def drugs_in(self, fold: str) -> list[str]:
        return sorted(k for k, f in self.fold.items() if f == fold)

    def pair_fold(self, setting: str, a: str, b: str) -> str | None:
        return pair_fold(setting, a, b, self.fold, self.groups, self.seed)


def load(grouping: str = "butina", out_dir: Path = SPLITS_DIR) -> Split:
    if grouping not in GROUPINGS:
        raise ValueError(f"unknown grouping {grouping!r}")
    with (out_dir / "drugs.csv").open(newline="", encoding="utf-8") as fh:
        drugs = {r["drug_key"]: r for r in csv.DictReader(fh)}
    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    return Split(grouping, drugs, manifest)


def main(argv: list[str] | None = None) -> None:
    built = build()
    d = write(built)
    print(f"splits -> {d}")
    print(json.dumps(built["manifest"], indent=2, default=str))


if __name__ == "__main__":
    main(sys.argv[1:])
