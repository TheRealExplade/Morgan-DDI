"""Verify live structures and the separate viewer component on the local snapshot."""

import hashlib
import os
from pathlib import Path

import numpy as np
import pytest

from ddi.direct_ddi.__main__ import create_app, services_for
from ddi.direct_ddi.external import auc_class
from ddi.direct_ddi.runtime import Scorer

DB = Path(os.environ.get("DDI_RESEARCH_DB", "../../data/ddi.sqlite"))
P1 = Path("models/p1-chembl-cyp3a4-v1/model.joblib")


@pytest.fixture(scope="module")
def snapshot():
    if not DB.is_file():
        pytest.skip("requires the local P1 review database")
    with DB.open("rb") as fh:
        before = hashlib.file_digest(fh, "sha256").hexdigest()
    yield DB
    with DB.open("rb") as fh:
        assert hashlib.file_digest(fh, "sha256").hexdigest() == before


def test_reference_labels_are_study_scoped():
    assert auc_class([1.25, 1.5]) == "effect"
    assert auc_class([.5, .8]) == "effect"
    assert auc_class([.81, 1.24]) == "exposure_control"
    assert auc_class([.75, 1.4]) == "mixed"
    assert auc_class([1, 1.3]) == "mixed"


def test_real_fingerprints_reproduce_original_artifact_in_either_order(snapshot, monkeypatch):
    monkeypatch.setenv("DDI_OFFLINE", "1")
    scorer = Scorer(services_for(snapshot))
    names = ["econazole", "triazolam"]
    direct = scorer.check(names)
    assert direct == scorer.check(names[::-1])
    assert direct["status"] == "below_threshold"
    ids = np.array([[scorer.data.idx[k] for k in direct["pair_key"]]])
    model, cutoff = scorer.model("S0")
    expected = model.probabilities(ids, scorer.data.fps, scorer.data.desc)[0]
    assert direct["score"] == pytest.approx(expected, abs=1e-10)
    assert direct["threshold"] == cutoff
    assert direct["domain"]["inside"]


def test_p2_panel_is_an_independent_endpoint(snapshot, monkeypatch):
    monkeypatch.setenv("DDI_OFFLINE", "1")
    browser = create_app(snapshot, P1).test_client()
    assert 'name="ddi-direct"' in browser.get("/").text
    assert browser.post("/api/direct-ddi", json={"names": ["econazole"]}).status_code == 400
    regimen = ["warfarin", "fluconazole", "darunavir", "posaconazole", "triazolam", "econazole"]
    check = browser.post("/api/check", json={"mode": "list", "names": regimen})
    assert check.status_code == 200 and len(check.json["pairs"]) == 15
    p1 = next(pair["ladder"] for pair in check.json["pairs"]
              if set(pair["ladder"]["names"]) == {"econazole", "triazolam"})
    assert 3 in p1["tiers"] and "score" not in p1
    direct = browser.post("/api/direct-ddi", json={"names": ["triazolam", "econazole"]})
    assert direct.status_code == 200
    assert direct.json["model_version"] == "p2-v1"
    assert direct.json["threshold"] > direct.json["score"]
    assert "findings" not in direct.json
    external = browser.post("/api/direct-ddi", json={"names": ["pravastatin", "velpatasvir"]})
    assert external.status_code == 200
    assert external.json["setting"] == "S1"
    assert external.json["score"] == pytest.approx(.5140252454417951)
    assert external.json["independent_study"]["source"].startswith("EMA")
