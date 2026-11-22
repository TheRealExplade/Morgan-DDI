"""Gate 2: E1 splits.

Most tests read the COMMITTED artifact in splits/v1 — that is the thing every
later result is measured against, so it is what must be checked. The pure
split logic is tested on synthetic inputs, and determinism is re-checked
against the real store when one is present.
"""

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

import pytest

from ddi.data.labels import LABELS
from ddi.evalh import grouping as G
from ddi.evalh import splits as E

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "splits" / "v1"
pytestmark = pytest.mark.skipif(not (DIR / "manifest.json").exists(),
                                reason="splits/v1 not generated in this checkout")


@pytest.fixture(scope="module")
def drugs():
    with (DIR / "drugs.csv").open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


@pytest.fixture(scope="module")
def manifest():
    return json.loads((DIR / "manifest.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module", params=list(E.GROUPINGS))
def split(request):
    return E.load(request.param, DIR)


# -------------------------------------------- 1. no held-out drug in train

def test_held_out_drugs_never_appear_in_a_training_pair(split, manifest):
    """The S1/S2 criterion, re-derived from the artifact rather than trusted
    from the manifest: a drug held out for val or test must not be an endpoint
    of ANY training pair."""
    blk = manifest["groupings"][split.grouping]
    for setting in ("S1", "S2"):
        train_endpoints: set[str] = set()
        for a, b in _universe_pairs(split):
            if split.pair_fold(setting, a, b) == "train":
                train_endpoints |= {a, b}
        for fold in ("val", "test"):
            held = set(split.drugs_in(fold))
            assert not (held & train_endpoints), sorted(held & train_endpoints)[:5]
        assert blk["settings"][setting][
            "held_out_drugs_appearing_in_a_train_pair"] == {"val": 0, "test": 0}


def test_s2_test_pairs_have_both_endpoints_held_out(split):
    for a, b in _universe_pairs(split):
        if split.pair_fold("S2", a, b) == "test":
            assert split.fold[a] == split.fold[b] == "test"


def test_s1_test_pairs_have_exactly_one_endpoint_held_out(split):
    for a, b in _universe_pairs(split):
        if split.pair_fold("S1", a, b) == "test":
            assert sorted((split.fold[a], split.fold[b])) == ["test", "train"]


def test_s0_pairs_have_both_endpoints_in_train(split):
    for a, b in _universe_pairs(split):
        if split.pair_fold("S0", a, b) is not None:
            assert split.fold[a] == split.fold[b] == "train"


# ------------------------------------------------ 2. no group spans a split

def test_no_group_spans_a_split(split, manifest):
    by_group = defaultdict(set)
    for k, g in split.groups.items():
        by_group[g].add(split.fold[k])
    spanning = {g: f for g, f in by_group.items() if len(f) > 1}
    assert not spanning
    assert manifest["groupings"][split.grouping]["groups_spanning_a_split"] == 0


def test_no_group_pair_spans_a_fold_within_a_setting(split, manifest):
    """Including S0, whose hold-out is over GROUP pairs: two fingerprint-identical
    drugs must not put the same chemistry in train and in test."""
    for setting in E.SETTINGS:
        seen = defaultdict(set)
        for a, b in _universe_pairs(split):
            f = split.pair_fold(setting, a, b)
            if f is not None:
                seen[tuple(sorted((split.groups[a], split.groups[b])))].add(f)
        assert not [gp for gp, fs in seen.items() if len(fs) > 1]
        assert manifest["groupings"][split.grouping]["settings"][setting][
            "group_pairs_spanning_folds"] == 0


def test_fingerprint_identical_drugs_share_a_fold_under_both_groupings(split):
    """The fpident groups are a refinement of the butina ones at any sensible
    cutoff, so exact duplicates stay together under either grouping."""
    fp = E.load("fpident", DIR)
    by_group = defaultdict(list)
    for k, g in fp.groups.items():
        by_group[g].append(k)
    dupes = [ks for ks in by_group.values() if len(ks) > 1]
    assert dupes, "no fingerprint-identical groups in the artifact: test would be vacuous"
    for ks in dupes:
        assert len({split.fold[k] for k in ks}) == 1, [split.names[k] for k in ks]


# ------------------------------------------------- 3. refuses to overwrite

def test_write_refuses_to_overwrite_existing_splits(tmp_path):
    built = {"manifest": {}, "universe": {"universe": [], "names": {}, "degree": Counter(),
                                          "per_label_degree": {lab: Counter() for lab in LABELS}},
             "deciles": {}, "butina": {"fold": {}, "groups": {}, "s0": {}},
             "fpident": {"fold": {}, "groups": {}, "s0": {}}}
    out = tmp_path / "v1"
    E.write(built, out)
    assert (out / "manifest.json").exists()
    with pytest.raises(FileExistsError, match="never regenerated"):
        E.write(built, out)


def test_committed_splits_are_not_regenerated_by_make(monkeypatch):
    """`make splits` must fail rather than replace the committed artifact."""
    with pytest.raises(FileExistsError):
        E.write({"manifest": {}}, DIR)


# --------------------------------------------------- 4. counts and spread

def test_counts_reported_for_every_setting_and_label(manifest, request):
    lines = [f"E1 splits: universe {manifest['universe']['drugs']} drugs, "
             f"{manifest['universe']['documented_pairs']} documented pairs; "
             f"Butina cutoff {manifest['butina_cutoff']} "
             f"({manifest['cluster_report']['cutoff_rationale']})"]
    for gname, blk in manifest["groupings"].items():
        lines.append(f"  {gname}: {blk['groups']} groups; drugs/fold {blk['drugs_per_fold']}")
        for setting, c in blk["settings"].items():
            for lab in LABELS:
                p = c["positives"][lab]
                assert all(p.get(f, 0) > 0 for f in E.FOLDS), (gname, setting, lab, p)
                lines.append(f"    {setting} {lab}: " + " ".join(
                    f"{f}={p.get(f, 0)}" for f in E.FOLDS))
    request.config._ddi_e1_counts = "\n".join(lines)


def test_held_out_drugs_span_the_degree_range(split):
    """Stratification: every decile is represented in every fold, so S1/S2 are
    not accidentally easy, and a per-decile breakdown in Part 6 is meaningful."""
    for fold in E.FOLDS:
        ks = split.drugs_in(fold)
        per = Counter(split.decile[k] for k in ks)
        assert set(per) == set(range(E.N_DECILES)), (fold, sorted(per))
        assert min(per.values()) >= 10, (fold, per)


def test_fold_degree_distributions_are_comparable(split):
    """Held-out drugs must not skew low-degree: medians within a factor of 2,
    and the top decile present in every fold."""
    med = {}
    for fold in E.FOLDS:
        ds = sorted(split.degree[k] for k in split.drugs_in(fold))
        med[fold] = ds[len(ds) // 2]
        assert max(ds) > 500, (fold, max(ds))      # hubs in every fold
    assert max(med.values()) / max(1, min(med.values())) < 2.0, med


def test_one_split_serves_both_labels(manifest, split):
    """The drug-level partition is label-independent: both labels' positives
    are folded by the same assignment. A per-label split would make the two
    labels' numbers incomparable."""
    assert "label-independent" in manifest["labels"]["note"]
    for blk in manifest["groupings"].values():
        for c in blk["settings"].values():
            for lab in LABELS:
                assert set(c["positives"][lab]) <= set(E.FOLDS)
            # label_major is a strict subset of label_all, fold by fold
            for f in E.FOLDS:
                assert c["positives"]["label_major"].get(f, 0) <= \
                    c["positives"]["label_all"].get(f, 0)


# ------------------------------------------------------ pure split logic

def test_pair_fold_is_symmetric(split):
    for a, b in list(_universe_pairs(split))[:2000]:
        for setting in E.SETTINGS:
            assert split.pair_fold(setting, a, b) == split.pair_fold(setting, b, a)


def test_allocate_is_group_aware_and_deterministic():
    # 100 groups of 3 = 10 per decile: enough that processing order matters.
    # (With 2 groups per decile the deficit rule forces both into train
    # whatever the seed, which is correct, not a determinism failure.)
    groups = {f"d{i}": i // 3 for i in range(300)}
    degree = Counter({f"d{i}": i for i in range(300)})
    deciles = E.decile_of(degree, sorted(groups))
    one = E.allocate(groups, degree, deciles, 7)
    assert one == E.allocate(groups, degree, deciles, 7)
    assert E.allocate(groups, degree, deciles, 8) != one      # the seed matters
    for g in set(groups.values()):
        ks = [k for k, gg in groups.items() if gg == g]
        assert len({one[k] for k in ks}) == 1


def test_allocate_has_no_systematic_val_test_bias():
    """Exact ties were once broken by fold name, favouring val over test on
    every seed. Over many seeds val and test must come out even."""
    groups = {f"d{i}": i for i in range(300)}
    degree = Counter({f"d{i}": i for i in range(300)})
    deciles = E.decile_of(degree, sorted(groups))
    val = test = 0
    for s in range(40):
        c = Counter(E.allocate(groups, degree, deciles, s).values())
        val, test = val + c["val"], test + c["test"]
    assert abs(val - test) / (val + test) < 0.03, (val, test)


def test_allocate_respects_fold_fractions_within_a_decile():
    groups = {f"d{i}": i for i in range(1000)}            # singletons
    degree = Counter({f"d{i}": i for i in range(1000)})
    fold = E.allocate(groups, degree, E.decile_of(degree, sorted(groups)), 1)
    got = Counter(fold.values())
    for f, frac in E.FRACTIONS.items():
        assert abs(got[f] / 1000 - frac) < 0.02, got


def test_butina_clustering_is_deterministic_and_order_independent():
    bits = {f"d{i}": [(i * 7 + j * 13) % 3 == 0 for j in range(64)] for i in range(40)}
    bits = {k: [int(x) for x in v] for k, v in bits.items()}
    a = G.butina_clusters(bits, 0.5)
    b = G.butina_clusters(dict(reversed(list(bits.items()))), 0.5)
    assert a == b


def test_cluster_report_tightens_a_degenerate_cutoff():
    """If the preferred cutoff makes one giant cluster, the report says so and
    picks a tighter one instead of running with it."""
    same = [1] * 32 + [0] * 32
    bits = {f"d{i}": list(same) for i in range(30)}       # all identical
    for i in range(5):                                   # a few outliers
        bits[f"x{i}"] = [0] * 32 + [1] * 32
    rep = G.cluster_report(bits, cutoffs=(0.5, 0.9, 0.99))
    assert rep["butina"]["0.5"]["largest_fraction"] > G.MAX_CLUSTER_FRACTION
    assert "FAILED" in rep["cutoff_rationale"]


def test_chosen_cutoff_passes_the_degeneracy_limit(manifest):
    rep = manifest["cluster_report"]
    chosen = rep["butina"][f"{manifest['butina_cutoff']:.1f}"]
    assert chosen["largest_fraction"] <= rep["max_cluster_fraction"]
    assert rep["chosen_cutoff"] == manifest["butina_cutoff"]


# ---------------------------------------------------------------- helpers

_PAIRS: dict[str, list[tuple[str, str]]] = {}


def _universe_pairs(split) -> list[tuple[str, str]]:
    """The documented pairs, read back from the store when it exists, else
    every pair the artifact's drugs could form (logic still exercised)."""
    if "p" not in _PAIRS:
        try:
            from sqlalchemy import select

            from ddi.data import store as S
            from ddi.data.store import default_store
            st = default_store()
            with st.engine.connect() as c:
                rows = c.execute(select(S.documented_interactions.c.drug_key_a,
                                        S.documented_interactions.c.drug_key_b).where(
                    S.documented_interactions.c.status == "documented")).all()
            u = set(split.fold)
            _PAIRS["p"] = [(a, b) for a, b in rows if a in u and b in u]
        except Exception:
            _PAIRS["p"] = []
        if not _PAIRS["p"]:
            ks = split.universe[:400]
            _PAIRS["p"] = [(a, b) for i, a in enumerate(ks) for b in ks[i + 1:]]
    return _PAIRS["p"]
