import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_committed_cyp2d6_chembl_only_model_is_rejected_by_wilson_and_clustered_but_not_naive():
    p = ROOT / "results/admissibility_correction_summary.json"
    if not p.exists():
        pytest.skip("correction results not generated")
    o = json.loads(p.read_text())
    c = {k["condition"]: k for k in o["cyp2d6_conditions"]}
    assert c["emitted"]["value"] == 71 and c["emitted"]["pass"]
    assert abs(c["accepted precision"]["value"] - 0.7606) < 1e-3
    assert c["precision lower bound, naive"]["pass"]
    assert not c["precision lower bound, Wilson"]["pass"] and not c["precision lower bound, clustered"]["pass"]
    assert c["AP-gain lower bound (clustered)"]["pass"]
    assert o["cyp2d6_in_job_b_fits_csv"] is False
    assert o["corrected"]["models_pass_wilson_not_clustered"] == []
    assert o["clustered_reproduces_stored_eligible_all"]
