"""P1 — property prediction. The tests that matter here are about what the
model is allowed to learn from and what it refuses to say, not about accuracy.
"""

import numpy as np
import pytest

from ddi.contracts.records import (
    Drug,
    DrugProperties,
    PropertyClaim,
    Provenance,
    Representation,
)
from ddi.data import store as S
from ddi.models import properties as P1
from ddi.models.domain import MIN_TANIMOTO

RET = Provenance(kind="retrieved", source="FDA:examples")
PRED = Provenance(kind="predicted", source="model:p1-v1", confidence=0.8,
                  model_version="p1-v1")


def _bits(seed: int, on: int = 120) -> list[int]:
    rng = np.random.default_rng(seed)
    v = [0] * 1024
    for i in rng.choice(1024, on, replace=False):
        v[i] = 1
    return v


def _drug(key: str, name: str) -> Drug:
    return Drug(drug_key=key, canonical_name=name, rxcui="1", pubchem_cid=None,
                chembl_id=None, smiles_raw="CCO", smiles_std="CCO",
                inchikey=f"{key[-14:]:X<14}-UHFFFAOYSA-N", inchikey_skeleton=key[-14:],
                modality="small_molecule", identity_status="verified",
                structure_status="available", provenance=[])


@pytest.fixture
def store(tmp_path):
    """Twelve characterised drugs: 4 CYP3A substrates, 4 graded on another
    enzyme only, 4 graded on a different field only."""
    st = S.Store(f"sqlite:///{tmp_path / 'p1.sqlite'}")
    plan = [("cyp_substrate", "CYP3A")] * 4 + [("cyp_substrate", "CYP2D6")] * 4 \
        + [("cyp_inhibitor", "CYP3A")] * 4
    for i, (fld, val) in enumerate(plan):
        d = _drug(f"dk_D{i:012d}", f"drug{i}")
        rep = Representation(drug_key=d.drug_key, ecfp4_bits=_bits(i),
                             ecfp4_counts=[0] * 1024, fcfp4_bits=_bits(i + 100),
                             descriptors={}, standardizer_version="test")
        with st.tx() as c:
            st.put_drug(d, c)
            st.put_representation(rep, d.inchikey, c)
            st.put_properties(DrugProperties(
                drug_key=d.drug_key,
                claims=[PropertyClaim(field=fld, value=val, strength="strong",
                                      provenance=RET)],
                coverage={fld: "partial"}), c)
    return st


def test_universe_is_characterised_drugs_only(store):
    """The whole point: a drug no source mentions is UNCHARACTERISED, not a
    negative. It must not appear in the dataset at all."""
    with store.tx() as c:
        store.put_drug(_drug("dk_UNMENTIONED0", "unmentioned"), c)
    ds = P1.build_dataset(store, "cyp_substrate", "CYP3A")
    assert "dk_UNMENTIONED0" not in ds.keys
    assert len(ds) == 12 and ds.y.sum() == 4        # 4 positives, 8 considered-but-not
    assert set(ds.y) == {0, 1}


def test_same_field_pool_is_the_stricter_universe(store):
    """`same_field` keeps only drugs graded on the SAME field elsewhere —
    stronger evidence that the curators considered this question."""
    ds = P1.build_dataset(store, "cyp_substrate", "CYP3A", negative_pool="same_field")
    assert len(ds) == 8 and ds.y.sum() == 4         # the 4 cyp_inhibitor drugs drop out
    assert (ds.y == 0).sum() == 4
    with pytest.raises(ValueError):
        P1.build_dataset(store, "cyp_substrate", "CYP3A", negative_pool="invented")


def test_predicted_claims_are_never_training_labels(store):
    """P1's own output, written back to the store, must not become its next
    training label — that is a feedback loop, not evidence."""
    before = P1.build_dataset(store, "cyp_substrate", "CYP3A")
    key = "dk_D000000000004"                         # a CYP2D6-substrate drug
    store.put_claims(key, [PropertyClaim(field="cyp_substrate", value="CYP3A",
                                         strength="unknown", provenance=PRED)])
    after = P1.build_dataset(store, "cyp_substrate", "CYP3A")
    assert after.y.sum() == before.y.sum() == 4
    assert after.y[after.keys.index(key)] == 0


def test_model_abstains_outside_its_applicability_domain(store):
    ds = P1.build_dataset(store, "cyp_substrate", "CYP3A")
    train = np.arange(len(ds))
    model = P1.P1Model.fit(ds, train, C=1.0)
    far = Representation(drug_key="dk_far", ecfp4_bits=[0] * 1024, ecfp4_counts=[0] * 1024,
                         fcfp4_bits=[0] * 1024, descriptors={}, standardizer_version="t")
    assert model.max_train_tanimoto(np.array([far.ecfp4_bits], dtype=np.float32))[0] \
        < MIN_TANIMOTO
    assert model.claims_for("dk_far", far) == []     # nothing, not a weak claim

    near = Representation(drug_key=ds.keys[0], ecfp4_bits=ds.X[0].astype(int).tolist(),
                          ecfp4_counts=[0] * 1024, fcfp4_bits=[0] * 1024, descriptors={},
                          standardizer_version="t")
    claims = model.claims_for(ds.keys[0], near, threshold=0.0)
    assert len(claims) == 1
    c = claims[0]
    assert c.provenance.kind == "predicted"          # invariant 4: confidence iff predicted
    assert 0.0 <= c.provenance.confidence <= 1.0
    assert c.provenance.model_version == P1.P1_VERSION
    assert c.strength == "unknown"                   # P1 predicts presence, never a grade
    assert c.field == "cyp_substrate" and c.value == "CYP3A"


def test_claims_below_threshold_are_silent(store):
    ds = P1.build_dataset(store, "cyp_substrate", "CYP3A")
    model = P1.P1Model.fit(ds, np.arange(len(ds)), C=1.0)
    rep = Representation(drug_key=ds.keys[0], ecfp4_bits=ds.X[0].astype(int).tolist(),
                         ecfp4_counts=[0] * 1024, fcfp4_bits=[0] * 1024, descriptors={},
                         standardizer_version="t")
    assert model.claims_for(ds.keys[0], rep, threshold=1.01) == []


def test_a_stratum_that_cannot_be_scored_is_reported_not_dropped(store, monkeypatch):
    """A table that omits its degenerate cells reads as if they were never
    tried. Every (label, pool, grouping) appears, with a status."""
    ds = P1.build_dataset(store, "cyp_substrate", "CYP3A")
    monkeypatch.setattr(P1, "fold_assignment",
                        lambda d, g: np.array(["train"] * len(d), dtype=object))
    r = P1.evaluate(ds, "butina", 0)
    assert r.status == "no_test_positives"
    assert np.isnan(r.auroc) and np.isnan(r.auprc)


def test_only_one_seed_because_nothing_in_training_is_stochastic():
    assert P1.SEEDS == (0,)


def test_domain_modes_are_reported_side_by_side(store):
    """"Cannot be assessed" and "has no signal" are different findings, so
    the unfiltered run is always carried alongside the filtered ones."""
    ds = P1.build_dataset(store, "cyp_substrate", "CYP3A")
    train = np.arange(8)
    assert P1.domain_threshold("off", ds.X, train) == float("-inf")
    assert P1.domain_threshold("fixed", ds.X, train) == MIN_TANIMOTO
    pct = P1.domain_threshold("percentile", ds.X, train)
    # the percentile threshold is read off THIS space's own density
    dens = P1.training_density(ds.X, train)
    assert pct == pytest.approx(float(np.percentile(dens, P1.AD_PERCENTILE)))
    assert 0.0 <= pct <= 1.0
    with pytest.raises(ValueError):
        P1.domain_threshold("whatever", ds.X, train)


def test_unfiltered_mode_scores_every_test_drug(store, monkeypatch):
    monkeypatch.setattr(P1, "fold_assignment",
                        lambda d, g: np.array(["train", "val", "test"] * (len(d) // 3),
                                              dtype=object))
    ds = P1.build_dataset(store, "cyp_substrate", "CYP3A")
    off = P1.evaluate(ds, "butina", 0, ad_mode="off")
    assert off.n_test_abstained == 0 and off.ad_mode == "off"


def test_report_renders_every_stratum(store, monkeypatch):
    monkeypatch.setattr(P1, "TARGETS", (("cyp_substrate", "CYP3A"),))
    monkeypatch.setattr(P1, "fold_assignment",
                        lambda d, g: np.array(["train", "val", "test"] * (len(d) // 3),
                                              dtype=object))
    rep = P1.run(store)
    assert len(rep["results"]) == len(P1.NEGATIVE_POOLS) * 2 * len(P1.AD_MODES)
    md = P1.render(rep)
    assert "median nearest-neighbour Tanimoto" in md
    assert "uncharacterised, not negative" in md
    for r in rep["results"]:
        assert r["status"] in {"ok", "no_test_positives", "single_class_in_train",
                               "all_abstained", "single_class_after_domain"}


def test_no_chemistry_controls_are_reported_on_every_stratum(store, monkeypatch):
    """A requirement, not an option: the size-only control is what showed
    P1's substrate signal was molecular size. Every scored stratum carries
    it, and the chance floor, or the row cannot be interpreted."""
    monkeypatch.setattr(P1, "TARGETS", (("cyp_substrate", "CYP3A"),))
    monkeypatch.setattr(P1, "fold_assignment",
                        lambda d, g: np.array(["train", "val", "test"] * (len(d) // 3),
                                              dtype=object))
    rep = P1.run(store)
    scored = [r for r in rep["results"] if r["status"] == "ok"]
    assert scored
    for r in scored:
        for control in ("baseline_size_auroc", "baseline_nn_auroc",
                        "baseline_prevalence_auroc", "baseline_prevalence_auprc"):
            assert not np.isnan(r[control]), (control, r["ad_mode"])
        assert r["baseline_prevalence_auroc"] == 0.5
        assert r["baseline_prevalence_auprc"] == pytest.approx(r["prevalence"], abs=1e-4)
    assert "size-only" in P1.render(rep)
