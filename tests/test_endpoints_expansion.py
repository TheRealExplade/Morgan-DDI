"""The expansion endpoints are the committed CYP2D6 construction with the isoform swapped."""

import re

from ddi.property_ml import curate as C
from ddi.property_ml import endpoints_expansion as X


def test_the_isoform_helper_reproduces_the_committed_cyp2d6_endpoint():
    assert X._isoform("CHEMBL289", "CYP2D6", "2d6") == C.CYP2D6
    assert X.ENDPOINTS["cyp2d6"] is C.CYP2D6 and X.ENDPOINTS["cyp3a4"] is C.CYP3A4


def test_targets_are_the_ones_the_protocol_resolved():
    assert (X.CYP2C9.target_id, X.CYP2C19.target_id, X.CYP1A2.target_id) == ("CHEMBL3397", "CHEMBL3622", "CHEMBL3356")
    assert all(e.cutoff_nm == 10_000.0 and e.activity_type == "IC50" for e in (X.CYP2C9, X.CYP2C19, X.CYP1A2))


def test_assay_patterns_do_not_confuse_2c9_and_2c19():
    p9, p19 = (re.compile(e.assay_target, re.I) for e in (X.CYP2C9, X.CYP2C19))
    assert p9.search("Inhibition of human CYP2C9") and not p9.search("Inhibition of human CYP2C19")
    assert p19.search("Inhibition of CYP2C19") and not p19.search("Inhibition of CYP2C9")
    assert re.compile(X.CYP1A2.assay_target, re.I).search("cytochrome P450 1A2 inhibition")
