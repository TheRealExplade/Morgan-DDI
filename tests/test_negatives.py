"""Gate 3: E2 negatives.

The store-backed tests build a small synthetic split so they run without
data/ddi.sqlite; the frozen artifact in splits/v1/eval_pairs is checked
directly where it exists.
"""

import json
from collections import Counter
from itertools import combinations
from pathlib import Path

import pytest

from ddi.data.labels import LABELS, PRIMARY
from ddi.evalh import negatives as N
from ddi.evalh import splits as E

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "splits" / "v1" / "eval_pairs"
has_artifact = (EVAL / "manifest.json").exists()


# ----------------------------------------------------------- synthetic split

def _synthetic(n_drugs=60, seed=3):
    """A split and a recorded table with a heavy-tailed degree distribution,
    so the hub problem is present in miniature."""
    import random
    keys = [f"dk_{i:03d}" for i in range(n_drugs)]
    rng = random.Random(seed)
    recorded: dict[tuple[str, str], bool] = {}
    for i, a in enumerate(keys):
        # drug i gets roughly (n - i) partners: drug 0 is the hub
        for b in keys[i + 1:]:
            if rng.random() < max(0.03, 1.0 - i / n_drugs):
                recorded[(a, b)] = rng.random() < 0.7
    rec = N.Recorded(recorded)

    degree = Counter(dict.fromkeys(keys, 0))
    for a, b in recorded:
        degree[a] += 1
        degree[b] += 1
    deciles = E.decile_of(degree, keys)
    groups = {k: i for i, k in enumerate(keys)}          # singletons
    fold = E.allocate(groups, degree, deciles, seed)
    drugs = {k: {"canonical_name": k, "degree": degree[k], "decile": deciles[k],
                 "group_butina": groups[k], "fold_butina": fold[k],
                 "group_fpident": groups[k], "fold_fpident": fold[k]} for k in keys}
    split = E.Split("butina", drugs, {"seed": E.SEED, "splits_version": "test"})
    return split, rec


@pytest.fixture(scope="module")
def synth():
    return _synthetic()


# ------------------------------------------- 1. no sampled negative is recorded

def test_zero_sampled_negatives_are_recorded_pairs(synth):
    split, rec = synth
    for label in LABELS:
        r = N.sample_train_negatives(split, rec, label, setting="S1")
        assert r["negatives"], label
        assert not [p for p in r["negatives"] if p in rec], label
        assert len(set(r["negatives"])) == len(r["negatives"])      # no duplicates


def test_excluded_pairs_are_never_sampled_as_negatives(synth):
    """Under label_major a Minor/Unknown-only pair is recorded, so it is
    neither a positive nor an eligible negative."""
    split, rec = synth
    excluded = {p for p, major in rec.pairs() if not major}
    assert excluded, "synthetic data has no excluded pairs: test would be vacuous"
    r = N.sample_train_negatives(split, rec, "label_major", setting="S1")
    assert not (set(r["negatives"]) & excluded)


def test_sampled_negatives_are_within_the_training_pair_space(synth):
    split, rec = synth
    train = set(split.drugs_in("train"))
    r = N.sample_train_negatives(split, rec, PRIMARY, setting="S1")
    for a, b in r["negatives"]:
        assert a in train and b in train
        assert a < b                                     # sorted pair_key


@pytest.mark.parametrize("setting", ["S0", "S1", "S2"])
def test_every_sampled_negative_is_in_the_train_fold_of_its_setting(synth, setting):
    """Regression (2026-11-21): under S0 the sampler drew ~30% of its training
    negatives from S0's own val/test folds, because "both drugs are training
    drugs" is necessary but not sufficient — S0 splits train-train pairs
    across folds by group pair. A negative's FOLD is what must be checked."""
    split, rec = synth
    r = N.sample_train_negatives(split, rec, PRIMARY, setting=setting)
    assert r["negatives"], "no negatives sampled: test would be vacuous"
    folds = Counter(split.pair_fold(setting, a, b) for a, b in r["negatives"])
    assert set(folds) == {"train"}, dict(folds)


def test_synthetic_split_can_expose_an_s0_fold_leak(synth):
    """Guards the test above: the synthetic S0 space must have val/test pairs
    between training drugs, or a leaking sampler would pass vacuously."""
    split, _ = synth
    train = split.drugs_in("train")
    folds = Counter(split.pair_fold("S0", a, b) for a, b in combinations(sorted(train), 2))
    assert folds["val"] and folds["test"], dict(folds)


@pytest.mark.skipif(not (ROOT / "splits" / "v1" / "manifest.json").exists() or not has_artifact,
                    reason="needs the committed splits/v1 artifact")
@pytest.mark.parametrize("grouping", ["butina", "fpident"])
@pytest.mark.parametrize("setting", ["S0", "S1", "S2"])
def test_real_sampled_negatives_are_all_train_fold(grouping, setting):
    """The same guarantee on the committed splits, where the leak was found."""
    split = E.load(grouping)
    rec, _ = N.load_eval()
    r = N.sample_train_negatives(split, rec, PRIMARY, setting=setting)
    folds = Counter(split.pair_fold(setting, a, b) for a, b in r["negatives"])
    assert set(folds) == {"train"}, dict(folds)


# --------------------------------------- 2. degree matching, per decile

def test_degree_match_reported_per_decile_not_globally(synth):
    split, rec = synth
    r = N.sample_train_negatives(split, rec, PRIMARY, setting="S1")
    d = r["degree_match"]
    assert d["global_ks"] is not None
    assert d["per_decile"], "per-decile breakdown is the point"
    for v in d["per_decile"].values():
        assert {"endpoints", "ks", "positive_median_degree",
                "negative_median_degree"} <= set(v)


def test_unmatched_fraction_is_reported(synth):
    split, rec = synth
    r = N.sample_train_negatives(split, rec, PRIMARY, setting="S1")
    assert r["positives_matched_outside_tolerance_fraction"] is not None
    assert r["positives_with_no_negative_at_all_fraction"] is not None
    assert r["acceptable_relative_tolerance"] == N.ACCEPTABLE_REL_TOL


def test_pool_availability_explains_tail_shortfall(synth):
    """The hub deciles must show a pool too small for the demand; otherwise
    the tail KS would be a sampler defect rather than arithmetic."""
    split, rec = synth
    pool = N.pool_availability(split, rec, PRIMARY)
    assert pool
    top = max(pool)
    assert pool[top]["unrecorded_fraction"] <= pool[min(pool)]["unrecorded_fraction"]


@pytest.mark.skipif(not has_artifact, reason="eval_pairs not generated")
def test_real_matching_is_good_at_the_median_and_reported_at_the_tail(request):
    m = json.loads((EVAL / "manifest.json").read_text(encoding="utf-8"))
    lines = []
    for g, blk in m["groupings"].items():
        s = blk["train_sampler_primary_label"]
        per = {int(k): v for k, v in s["degree_match"]["per_decile"].items()}
        mid = [per[d]["ks"] for d in range(2, 6) if d in per]
        assert max(mid) < 0.15, per           # matching works where a pool exists
        assert s["positives_with_no_negative_at_all"] == 0
        pool = {int(k): v for k, v in blk["pool_availability_primary_label"].items()}
        assert pool[9]["unrecorded_fraction"] < 0.2    # the structural limit
        assert not pool[9]["pool_covers_demand"]
        lines.append(
            f"  {g}: outside {N.ACCEPTABLE_REL_TOL:.0%} tolerance "
            f"{s['positives_matched_outside_tolerance_fraction']:.1%}; no negative at all "
            f"{s['positives_with_no_negative_at_all']}; KS by decile "
            + " ".join(f"d{d}={per[d]['ks']:.2f}" for d in sorted(per)))
        lines.append(
            f"     decile 9 pool: {pool[9]['unrecorded_within_decile_pairs']}"
            f"/{pool[9]['within_decile_pairs']} unrecorded vs "
            f"{pool[9]['positive_endpoint_slots_demanded']} slots demanded")
    request.config._ddi_e2_match = "\n".join(lines)


# ------------------------------------- 3. exhaustive, frozen evaluation set

def test_evaluation_is_exhaustive_not_sampled(synth):
    """Every candidate pair of the fold is accounted for: positives +
    negatives + excluded, with nothing dropped."""
    split, rec = synth
    for setting in E.SETTINGS:
        for fold in ("val", "test"):
            cands = list(N.candidate_pairs(split, setting, fold))
            assert len(cands) == len(set(cands))
            e = N.eval_set(split, rec, setting, fold, PRIMARY)
            assert e["candidates"] == len(cands)
            assert e["n_positives"] + e["n_negatives"] + \
                e["excluded_recorded_not_positive"] == len(cands)


def test_realised_prevalence_is_the_exhaustive_ratio(synth):
    """Prevalence is whatever the data gives over the full candidate space —
    never a constructed ratio. (The synthetic graph is denser than the real
    one; the real artifact's prevalence is asserted separately.)"""
    split, rec = synth
    for setting in E.SETTINGS:
        e = N.eval_set(split, rec, setting, "test", PRIMARY)
        assert e["realised_prevalence"] == round(
            e["n_positives"] / (e["n_positives"] + e["n_negatives"]), 6)
        # nothing was dropped to reach a target ratio
        assert e["n_positives"] + e["n_negatives"] + \
            e["excluded_recorded_not_positive"] == e["candidates"]


@pytest.mark.skipif(not has_artifact, reason="eval_pairs not generated")
def test_frozen_prevalence_matches_the_card_base_rate(request):
    """The realised test prevalence must sit near the card's base rate. A
    subsampled test set would sit near 0.5 and compare to nothing."""
    m = json.loads((EVAL / "manifest.json").read_text(encoding="utf-8"))
    lines = []
    for g, blk in m["groupings"].items():
        for setting, folds in blk["settings"].items():
            for lab in LABELS:
                t = folds["test"][lab]
                assert 0.05 < t["realised_prevalence"] < 0.25, (g, setting, lab, t)
                lines.append(f"  {g} {setting} test {lab}: pos {t['n_positives']} "
                             f"neg {t['n_negatives']} excluded "
                             f"{t['excluded_recorded_not_positive']} "
                             f"prevalence {t['realised_prevalence']:.4f}")
    request.config._ddi_e2_prevalence = "\n".join(lines)


@pytest.mark.skipif(not has_artifact, reason="eval_pairs not generated")
def test_frozen_negative_lists_are_byte_identical_across_runs():
    """Gate 3.3: the exhaustive negative set is deterministic, verified
    against the fingerprints recorded when it was frozen."""
    m = json.loads((EVAL / "manifest.json").read_text(encoding="utf-8"))
    rec = N.read_recorded(EVAL)
    assert rec.fingerprint() == m["recorded_fingerprint"]
    split = E.load("butina")
    for setting in E.SETTINGS:
        for fold in ("val", "test"):
            for lab in LABELS:
                e = N.eval_set(split, rec, setting, fold, lab)
                frozen = m["groupings"]["butina"]["settings"][setting][fold][lab]
                assert e["negatives_fingerprint"] == frozen["negatives_fingerprint"], \
                    (setting, fold, lab)
                assert e["n_negatives"] == frozen["n_negatives"]


def test_write_refuses_to_overwrite_the_evaluation_set(tmp_path, synth):
    split, rec = synth
    built = {"manifest": {"seed": 1}, "recorded": rec}
    out = tmp_path / "eval_pairs"
    N.write(built, out)
    assert (out / "recorded.csv.gz").exists()
    with pytest.raises(FileExistsError, match="never regenerated"):
        N.write(built, out)


@pytest.mark.skipif(not has_artifact, reason="eval_pairs not generated")
def test_make_negatives_refuses_to_overwrite_the_committed_artifact():
    with pytest.raises(FileExistsError):
        N.write({"manifest": {}, "recorded": N.Recorded({})}, EVAL)


def test_recorded_table_round_trips(tmp_path, synth):
    _, rec = synth
    N.write_recorded(rec, tmp_path)
    back = N.read_recorded(tmp_path)
    assert back.fingerprint() == rec.fingerprint()
    assert len(back) == len(rec)


# ------------------------------------------- degree_full vs degree_train

def test_degree_full_and_degree_train_are_different_quantities(synth):
    split, rec = synth
    full = N.degree_full(split, rec, PRIMARY)
    for setting in E.SETTINGS:
        train = N.degree_train(split, rec, PRIMARY, setting=setting)
        assert full != train
        for k in split.universe:
            assert train[k] <= full[k]          # train pairs are a subset
        held = [k for k in split.universe if split.fold[k] != "train"]
        assert all(train[k] == 0 for k in held), "a held-out drug has no training degree"


def test_degree_train_never_counts_s0_held_out_pairs(synth):
    """S0's test pairs have BOTH endpoints in train, so a degree over
    'train-train pairs' would include them. degree_train must count only
    pairs whose S0 fold is train."""
    split, rec = synth
    deg = N.degree_train(split, rec, PRIMARY, setting="S0")
    train_pos = [p for p in N.candidate_pairs(split, "S0", "train") if rec.is_positive(PRIMARY, p)]
    assert sum(deg.values()) == 2 * len(train_pos)
    held = [p for f in ("val", "test") for p in N.candidate_pairs(split, "S0", f)
            if rec.is_positive(PRIMARY, p)]
    assert held, "no S0 held-out positives in the fixture: test would be vacuous"
    naive = sum(1 for (a, b), _ in rec.pairs() if rec.is_positive(PRIMARY, (a, b))
                and split.fold[a] == split.fold[b] == "train")
    assert 2 * naive > sum(deg.values())       # the old definition really did leak


def test_degree_train_requires_a_setting(synth):
    split, rec = synth
    with pytest.raises(TypeError):
        N.degree_train(split, rec, PRIMARY)


def test_degree_is_label_aware(synth):
    split, rec = synth
    assert N.degree_full(split, rec, "label_major") != N.degree_full(split, rec, "label_all")


# ------------------------------------------------- candidate space shapes

def test_s2_candidates_are_pairs_within_one_held_out_fold(synth):
    split, _ = synth
    test = set(split.drugs_in("test"))
    cands = set(N.candidate_pairs(split, "S2", "test"))
    assert cands == {p for p in combinations(sorted(test), 2)}


def test_s1_candidates_cross_held_out_and_train(synth):
    split, _ = synth
    test, train = set(split.drugs_in("test")), set(split.drugs_in("train"))
    for a, b in N.candidate_pairs(split, "S1", "test"):
        assert {split.fold[a], split.fold[b]} == {"test", "train"}
    assert len(list(N.candidate_pairs(split, "S1", "test"))) == len(test) * len(train)


def test_s0_candidates_are_train_only_and_group_disjoint(synth):
    split, _ = synth
    for a, b in N.candidate_pairs(split, "S0", "test"):
        assert split.fold[a] == split.fold[b] == "train"
        assert split.groups[a] != split.groups[b]


def test_s0_folds_partition_the_whole_train_pair_space(synth):
    """S0 covers every train pair, not only the documented ones — that is what
    makes exhaustive S0 scoring possible."""
    split, _ = synth
    train = split.drugs_in("train")
    seen = sum(len(list(N.candidate_pairs(split, "S0", f))) for f in E.FOLDS)
    same_group = sum(1 for a, b in combinations(train, 2)
                     if split.groups[a] == split.groups[b])
    assert seen == len(train) * (len(train) - 1) // 2 - same_group
