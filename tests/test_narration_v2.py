"""v2 narration checks. Every failing case is an invented-drug analogue of a v1 failure (no source text is stored here)."""
from ddiplus.ground import check_narration, is_reference_text, prepare_passage

A = {"zorinavir"}; B = {"paxelol"}; NAMES = A | B | {"warfarin"}


def ok(sent, passage, a=A, b=B):
    return check_narration(sent, prepare_passage(passage), a | b, [a, b])


def test_heading_and_source_line_rejected():
    p = "# Zorinavir -- FDA label excerpts _Source: openFDA (api.fda.gov), U.S. FDA structured product label._ Paxelol raised zorinavir levels."
    assert not ok("# Zorinavir -- FDA label excerpts _Source: openFDA (api.fda.gov), U.S.", p)[0]


def test_reference_title_rejected_and_reference_block_detected():
    ref = "7. Smith A. The effect of paxelol on zorinavir pharmacokinetics in healthy subjects. Br J (1995) 39, 305-11. 8. Jones B. Effect of paxelol with zorinavir. J Pharm (1996) 40, 1715-16."
    assert is_reference_text(ref)
    assert not ok("The effect of paxelol on zorinavir pharmacokinetics in healthy subjects.", ref)[0]


def test_sentence_naming_only_one_drug_rejected():
    p = "A patient given paxelol developed confusion. The zorinavir was stopped and symptoms subsided after treatment."
    good, why = ok("A patient taking paxelol developed confusion after treatment.", p)
    assert not good and "does not name both drugs" in why


def test_other_pair_in_passage_rejected():
    p = "Analysis confirmed there is no pharmacokinetic interaction between marzolan and zorinavir."
    assert not ok("A study found no pharmacokinetic interaction between marzolan and zorinavir.", p)[0]


def test_polarity_flip_rejected():
    p = ("Paxelol, dosutan and keprolide do not appear to alter the effect of zorinavir. However, isolated cases of raised levels "
         "have been described with paxelol. A slight increase in effect has been seen with marzolan and kelvitan.")
    good, why = ok("Paxelol, marzolan and kelvitan may slightly increase the effect of zorinavir.", p)
    assert not good


def test_faithful_rewrites_still_pass():
    p = ("In a study of 12 healthy subjects, paxelol 200 mg daily increased the AUC of a single dose of zorinavir by about 3-fold. "
         "This is thought to be due to inhibition of CYP3A4 by paxelol. The clinical importance is unknown.")
    assert ok("Paxelol increased the AUC of zorinavir about 3-fold in 12 healthy subjects.", p)[0]
    n = "Paxelol did not alter the pharmacokinetics of zorinavir in 8 patients."
    assert ok(n, "Paxelol did not alter the pharmacokinetics of zorinavir in 8 patients.")[0]
    mixed = ("Paxelol and dosutan do not appear to alter the effect of zorinavir. However, isolated cases of raised levels "
             "have been described with paxelol.")
    assert ok("Paxelol did not appear to alter the effect of zorinavir, and isolated cases of raised levels have been described.", mixed)[0]


def test_class_level_passage_needs_one_named_drug_pair_level_needs_both():
    p = "Opioids increase the sedative effect of barbiturates. Zorinavir increases the effect of barbiturates in a study."
    s = "Zorinavir increases the sedative effect of barbiturates in a study."
    assert not check_narration(s, prepare_passage(p), A | B, [A, B], "pair")[0]
    # v3: on a class-level passage the other drug may be named by its class (here paxelol is a barbiturate)
    assert check_narration(s, prepare_passage(p), A | B, [A, B], "class", [set(), {"barbiturates"}])[0]
    assert not check_narration(s, prepare_passage(p), A | B, [A, B], "class", [set(), set()])[0]
    assert not check_narration("Opioids increase the sedative effect of barbiturates.", prepare_passage(p), A | B, [A, B], "class")[0]
