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
