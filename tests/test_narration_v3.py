"""v3 narration checks (after the multi-drug QA). Invented drug names only; no source text is stored here."""
from ddiplus.ground import check_narration, prepare_passage

A = {"zorinavir"}; B = {"paxelol"}


def chk(sentence, passage, level="pair"):
    return check_narration(sentence, prepare_passage(passage), A | B, [A, B], level)


def test_management_advice_is_never_rewritten():
    p = "Paxelol raised zorinavir levels by 50%. Reduce the dose of zorinavir by one-half and monitor levels when paxelol is given."
    ok, why = chk("Reduce the dose of zorinavir by one-half and monitor levels when paxelol is given.", p)
    assert not ok and any("management advice" in w for w in why)
    p2 = "Zorinavir is contraindicated with paxelol because of the risk of myopathy."
    assert not chk("Zorinavir is contraindicated with paxelol because of the risk of myopathy.", p2)[0]


def test_numbered_and_capital_label_headings_rejected():
    p = "7.5 Paxelol (CYP2C9 Substrates) Zorinavir did not modify the pharmacokinetics of paxelol in patients."
    ok, why = chk("7.5 Paxelol (CYP2C9 Substrates) Zorinavir did not modify the pharmacokinetics of paxelol in patients.", p)
    assert not ok and "label heading text" in why
    p2 = "DRUG INTERACTIONS: zorinavir increases paxelol levels in patients."
    assert not chk("DRUG INTERACTIONS: zorinavir increases paxelol levels in patients.", p2)[0]


def test_rewrite_joining_distant_sentences_rejected():
    p = ("Zorinavir increased paxelol levels in 10 patients. The study used healthy subjects. Absorption was rapid. "
         "Separately, opioids delayed the absorption of paxelol tablets.")
    ok, why = chk("Zorinavir increased paxelol levels and opioids delayed absorption of paxelol in patients.", p)
    assert not ok and any(w.startswith("not carried by one passage sentence") for w in why)


def test_faithful_single_sentence_rewrite_still_passes():
    p = "In a study of 12 healthy subjects, paxelol 200 mg daily increased the AUC of a single dose of zorinavir by about 3-fold."
    assert chk("Paxelol increased the AUC of zorinavir about 3-fold in 12 healthy subjects.", p)[0]


def test_class_level_rewrite_about_another_member_of_the_class_is_rejected():
    p = ("Paxelol increased the AUC of marzolan twofold. "
         "Paxelol raised the levels of glintans that are metabolised by CYP3A4.")
    cls = [{"glintans"}, set()]                     # zorinavir is a glintan; marzolan is another glintan
    ok, why = check_narration("Paxelol increased the AUC of marzolan twofold.", prepare_passage(p), A | B, [A, B], "class", cls)
    assert not ok and "does not name the other drug or its class" in why
    assert check_narration("Paxelol raised the levels of glintans that are metabolised by CYP3A4.", prepare_passage(p), A | B, [A, B], "class", cls)[0]


def test_dose_change_statement_is_advice_even_when_worded_as_a_claim():
    p = "Paxelol increases the zorinavir level. The dose of zorinavir should be reduced by one-third to one-half."
    ok, why = chk("Paxelol increases the zorinavir level and reduces the zorinavir dose by one-third.", p)
    assert not ok and any("management advice" in w for w in why)


def test_v4_flattened_example_cell_forces_quote():
    """v3 row 162: the 2D6 inhibitors' 'Examples' cell is glued to the next (CYP3A4) row; a rewrite must not be trusted."""
    from ddiplus.ground import check_narration, flattened_example_terms
    passage = ("Evaluate patients at frequent intervals for adverse events. Examples Quinidine, fluoxetine, paroxetine and bupropion "
               "Inhibitors of CYP3A4 Clinical Impact: The concomitant use of tramadol and CYP3A4 inhibitors can increase the plasma "
               "concentration of tramadol.")
    assert {"quinidine", "fluoxetine", "paroxetine", "bupropion"} <= flattened_example_terms(passage)
    sent = "Paroxetine, fluoxetine, quinidine and bupropion are CYP3A4 inhibitors that may increase tramadol levels."
    ok, reasons = check_narration(sent, passage, {"tramadol", "paroxetine"}, [{"tramadol"}, {"paroxetine"}])
    assert not ok and any("flattened label table" in r for r in reasons)
    assert flattened_example_terms("No table here. Tramadol is metabolised by CYP2D6.") == set()


def test_v4_pipeline_enforce_engine_only():
    """An LLM rewrite that states a tier the engine did not assign is replaced by its template; template text is untouched."""
    from ddiplus.pipeline import enforce_engine_only
    rep = {"pairs": [{"tiers": [1], "narrations": [{"pid": "P1", "text": "This is a Tier 3 mechanism.", "mode": "biomistral"}]}],
           "summary": {"sentences": [{"group": "g1", "text": "Warfarin and aspirin form a Tier 2 route.", "template": "T-text", "mode": "biomistral"},
                                      {"group": "g2", "text": "Tier 1 record.", "template": "T2", "mode": "biomistral"}], "pair_sentences": []}}
    out = enforce_engine_only(rep)
    s = rep["summary"]["sentences"]
    assert s[0]["text"] == "T-text" and s[0]["mode"] == "template" and s[1]["mode"] == "biomistral"
    assert rep["pairs"][0]["narrations"][0]["mode"] == "quote" and len(out) == 2
