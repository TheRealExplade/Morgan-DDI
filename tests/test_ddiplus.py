"""Tests for the ddiplus additions: names, grounding, literature, narration fallback, report contract.

The literature and report tests need the local artefacts (data/literature, data/ddi.sqlite); they skip when absent.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HAS_LIT = (ROOT / "data" / "literature" / "chroma_db" / "chroma.sqlite3").is_file()
HAS_STORE = (ROOT / "data" / "ddi.sqlite").is_file() and (ROOT / "crosswalk" / "v2" / "name_to_key.csv").is_file()

from ddiplus.ground import check_sentence, clean_passage, tokens          # noqa: E402

needs_lit = pytest.mark.skipif(not (HAS_LIT and HAS_STORE), reason="needs data/literature and data/ddi.sqlite")


# ---------------------------------------------------------------- grounding
P = "A single case report suggests the effects of heparin may possibly be increased by probenecid, and bleeding may occur."
NAMES = {"probenecid", "heparin"}


def test_harmless_paraphrase_is_kept():
    ok, why = check_sentence("Heparin effects may possibly be raised by probenecid, and bleeding may occur.", P, NAMES)
    assert ok, why


@pytest.mark.parametrize("bad", [
    "Probenecid causes severe bleeding with heparin.",                      # causal + severity not in passage
    "Probenecid may possibly decrease the effects of heparin, and bleeding may occur.",   # reversed direction
    "A woman taking probenecid became very ill after heparin.",             # invented content
    "Heparin is safe with probenecid in this report.",                      # forbidden phrasing
    "Probenecid and heparin should not be used together.",                  # advice not in passage
])
def test_unsupported_sentences_are_rejected(bad):
    assert not check_sentence(bad, P, NAMES)[0]


def test_invented_number_is_rejected():
    passage = "Phenytoin levels rose by one-third from 19 to 25.5 micrograms/mL when tizanidine was started."
    assert not check_sentence("Tizanidine caused a 33% rise in phenytoin levels.", passage, {"tizanidine", "phenytoin"})[0]


def test_hyphen_and_possessive_do_not_count_as_new_words():
    passage = "Zorinavir does not significantly alter steady-state paxelol levels."
    assert check_sentence("Zorinavir does not significantly change paxelol levels at steady state.", passage,
                          {"zorinavir", "paxelol"})[0]
    assert "state" in tokens("steady-state") and "owner" in tokens("owner's")


def test_clean_passage_keeps_decimals_but_drops_footnotes():
    t = clean_passage("zorinavir 7.5 to 12.5 mg twice weekly. In mice exposure.1 The result.12 ok (a) Topical")
    assert "7.5" in t and "12.5" in t and "exposure. The" in t and "(a)" not in t


def test_negation_must_be_in_passage():
    assert not check_sentence("Ribavirin does not alter theophylline levels.", "Ribavirin raised theophylline levels in two patients.",
                              {"ribavirin", "theophylline"})[0]


# ---------------------------------------------------------------- names
@needs_lit
def test_valid_but_unlisted_name_is_never_spell_corrected():
    """Regression: 'Reboxetine' was 'corrected' to 'paroxetine' because it is not in the store's name list."""
    from ddiplus.literature import Literature
    lit = Literature()                      # extends the vocabulary with the literature's own names
    corrected, changed = lit.names.correct("Reboxetine")
    assert (corrected, changed) == ("Reboxetine", False)


@needs_lit
def test_typo_is_corrected_to_one_known_name():
    from ddiplus.names import get_index
    assert get_index().correct("warfarn") == ("warfarin", True)


@needs_lit
def test_autocomplete_offers_only_resolvable_clean_names():
    from ddiplus.names import get_index
    names = get_index()
    assert [s["canonical"] for s in names.suggest("warf")] == ["warfarin"]
    assert all(not s["key"].startswith("dk_unresolved_") for q in ("war", "par", "epi") for s in names.suggest(q))
    assert all(" benzodiazepines" not in s["input"] for s in names.suggest("diaze"))
    adr = names.suggest("adren")[0]
    assert adr["input"] == "adrenaline" and adr["canonical"] == "epinephrine"


# ---------------------------------------------------------------- literature
@needs_lit
def test_alias_gap_between_book_and_store_is_bridged():
    from ddiplus.literature import Literature
    lit = Literature()
    for a, b, title in (("Lithium cation", "Olanzapine", "Lithium + Olanzapine"), ("Ethanol", "Reboxetine", "Alcohol + Reboxetine"),
                        ("Valproic acid", "Lithium cation", "Lithium + Valproate")):
        res = lit.retrieve(a, b)
        assert any(p.title == title and p.level == "pair" for p in res.passages), (a, b, title)


@needs_lit
def test_no_passage_for_a_pair_nothing_documents():
    from ddiplus.literature import Literature
    res = Literature().retrieve("Bleomycin", "Nicotine")
    assert not [p for p in res.passages if p.level == "pair"]


@needs_lit
def test_class_level_monograph_is_reached_and_labelled_class_level():
    from ddiplus.literature import Literature
    res = Literature().retrieve("Fluconazole", "Warfarin")
    assert any(p.level == "class" and "Azoles" in (p.title or "") for p in res.passages)


@needs_lit
def test_retrieval_is_symmetric_in_the_pair():
    from ddiplus.literature import Literature
    lit = Literature()
    a = {(p.monograph_id, p.idx) for p in lit.retrieve("Warfarin", "Fluconazole").passages}
    b = {(p.monograph_id, p.idx) for p in lit.retrieve("Fluconazole", "Warfarin").passages}
    assert a == b


@needs_lit
def test_every_excerpt_shown_passes_the_phrase_guard():
    from ddi import phrases
    from ddiplus.analyse import _passage_dict
    from ddiplus.literature import Literature
    lit = Literature()
    for a, b in (("Warfarin", "Fluconazole"), ("Theophylline", "Ribavirin"), ("Probenecid", "Heparin")):
        for p in lit.retrieve(a, b).passages[:10]:
            d = _passage_dict(p)
            assert d["excerpt"] is None or not phrases.forbidden_hits(d["excerpt"])


# ---------------------------------------------------------------- narration fallback
def test_quoted_fallback_is_verbatim_and_keeps_the_outcome_sentence():
    from ddiplus.narrate import quoted_sentence
    passage = ("In a trial, 12 healthy volunteers took paxelol 300 mg four times daily and zorinavir 250 mg every 8 hours for 5 days. "
               "Combined use produced no effect on either drug's steady-state pharmacokinetics.")
    q = quoted_sentence(passage, [{"paxelol"}, {"zorinavir"}])
    assert "no effect" in q and q in clean_passage(passage)


def test_unreachable_model_falls_back_to_a_quote(monkeypatch):
    import ddiplus.narrate as N
    monkeypatch.setattr(N, "generate", lambda *a, **k: (_ for _ in ()).throw(N.LLMUnavailable("down")))
    n = N.narrate_passage("P1", "heparin", "probenecid", P, [{"heparin"}, {"probenecid"}])
    assert n.mode == "quoted" and n.text in clean_passage(P)


def test_model_output_that_fails_grounding_is_never_shown(monkeypatch):
    import ddiplus.narrate as N
    monkeypatch.setattr(N, "generate", lambda *a, **k: "Probenecid causes severe bleeding with heparin.")
    n = N.narrate_passage("P1", "heparin", "probenecid", P, [{"heparin"}, {"probenecid"}])
    assert n.mode == "quoted" and "severe" not in n.text


def test_model_output_that_passes_grounding_is_shown(monkeypatch):
    import ddiplus.narrate as N
    monkeypatch.setattr(N, "generate", lambda *a, **k: "Heparin effects may possibly be raised by probenecid, and bleeding may occur.")
    n = N.narrate_passage("P1", "heparin", "probenecid", P, [{"heparin"}, {"probenecid"}])
    assert n.mode == "biomistral" and n.attempts == 1


# ---------------------------------------------------------------- report contract
@needs_lit
def test_rendered_report_contract(tmp_path):
    """No severity, no forbidden phrasing, banner present, every tier badge explained; unknown names never guessed."""
    pytest.importorskip("flask")
    from ddi import phrases
    from ddiplus import analyse as A
    from ddiplus.render import standalone_html
    data = A.analyse(["warfarin", "fluconazole", "apixaban", "warfarn"])
    html = standalone_html(data)
    assert "Research prototype" in html
    assert not phrases.forbidden_hits(re.sub(r"<[^>]+>", " ", html))
    assert not re.search(r"\b(Major|Moderate|Minor)\b", re.sub(r"<[^>]+>", " ", html))
    unknown = [i for i in data["inputs"] if i["typed"] == "warfarn"][0]
    assert unknown["status"] == "unknown" and unknown["canonical"] is None and unknown["suggestions"][0]["name"] == "warfarin"
    assert len(data["pairs"]) == 3
    for p in data["pairs"]:
        assert set(map(str, p["tiers"])) <= set(p["tier_meaning"])
        if not p["tiers"]:
            assert any("No mechanistic route identified" in a for a in p["absence"])


# ---------------------------------------------------------------- digest + summary
def _fake_report():
    def pair(a, b, tiers, cat, findings=(), routes=(), lit=(), cov=None):
        return dict(names=[a, b], tiers=list(tiers), category=cat, findings=list(findings),
                    supplement=dict(routes=list(routes), documented=None), literature=dict(passages=list(lit)),
                    coverage=cov or {a: "partial", b: "partial"})
    f = dict(rule_id="R-007", mechanism="cyp_inhibition", perpetrator="paxelol", victim="zorinavir", tier=3, direction="exposure to zorinavir may increase, with risk of toxicity", citation="Stockley, ch.1 pp.5, 7",
             premises=[dict(statement="paxelol: cyp_inhibitor = CYP3A4", kind="predicted", source="model:p1", probability=0.912),
                       dict(statement="zorinavir: cyp_substrate = CYP3A4 (strong)", kind="retrieved", source="FDA:examples", probability=None)])
    return dict(inputs=[dict(typed=n, status="verified", canonical=n, suggestions=[]) for n in ("zorinavir", "paxelol", "quelomide")]
                      + [dict(typed="quelomid", status="unknown", canonical=None, suggestions=[dict(name="quelomide")])],
                coverage=dict(interaction_sources=[dict(source="DDInter2")]),
                pairs=[pair("zorinavir", "paxelol", [3], "tier3", [f]),
                       pair("zorinavir", "quelomide", [1], "documented"),
                       pair("paxelol", "quelomide", [], "none", cov={"paxelol": "partial", "quelomide": "none"})])


def test_digest_orders_groups_and_puts_the_model_predicted_pair_first():
    from ddiplus.digest import build_digest
    d = build_digest(_fake_report())
    ids = [g["id"] for g in d["groups"]]
    assert ids[:4] == ["scope", "tally", "mechanism", "mech0"] and "documented" in ids and "infer0" in ids and "absent" in ids and "gaps" in ids
    assert d["first"][0]["pair"] == "zorinavir + paxelol" and d["first"][0]["tiers"] == [3]
    mech = [g for g in d["groups"] if g["id"] == "mechanism"][0]
    assert "model-predicted, p = 0.912" in mech["text"] and "retrieved from FDA" in mech["text"] and "p = 0.912" in mech["brief"]
    scope = [g for g in d["groups"] if g["id"] == "scope"][0]
    assert "quelomid" in scope["text"] and "did you mean quelomide" in scope["text"]


def test_digest_uses_only_permitted_phrasing():
    from ddi import phrases
    from ddiplus.digest import build_digest
    d = build_digest(_fake_report())
    text = " ".join(g["text"] + " " + g["brief"] for g in d["groups"]) + d["standing"]
    assert not phrases.forbidden_hits(text)
    absent = [g for g in d["groups"] if g["id"] == "absent"][0]
    assert absent["brief"].startswith("No interaction record found in the sources searched (DDInter2).")


def test_summary_keeps_grounded_complete_sentences_only(monkeypatch):
    import ddiplus.summarise as S
    from ddiplus.digest import build_digest
    d = build_digest(_fake_report())
    calls = []

    def fake(prompt, **k):
        calls.append(prompt)
        brief = prompt.rsplit("Facts: ", 1)[1].split("\nSummary sentence:")[0]
        if brief.startswith("3 drugs analysed"): return "3 drugs were analysed (zorinavir, paxelol, quelomide), giving 3 pairs."
        if "derived mechanism" in brief: return "paxelol → zorinavir via CYP3A4 is a severe Tier 3 interaction."      # adds severity
        return ""
    monkeypatch.setattr(S, "generate", fake)
    s = S.summarise(d)
    by = {x["group"]: x for x in s["sentences"]}
    assert by["scope"]["mode"] == "template" or by["scope"]["mode"] == "biomistral"
    assert by["mechanism"]["mode"] == "template" and "severe" not in by["mechanism"]["text"]
    assert by["absent"]["mode"] == "template"
    assert not any("No interaction record" in c.rsplit("Facts: ", 1)[1] for c in calls)        # permitted phrasing is never sent to the model


def test_summary_rejects_a_sentence_that_drops_a_listed_pair(monkeypatch):
    import ddiplus.summarise as S
    brief = "Documented in DDInter (Tier 1): a-drug + b-drug, c-drug + b-drug (no mechanism derived)."
    names = {"a-drug", "b-drug", "c-drug"}
    assert S.incomplete("a-drug + b-drug are documented in DDInter (Tier 1), with no mechanism derived.", brief, names)
    assert not S.incomplete("a-drug + b-drug and c-drug + b-drug are documented in DDInter (Tier 1), with no mechanism derived.", brief, names)


def test_summary_is_complete_without_the_model(monkeypatch):
    import ddiplus.summarise as S
    from ddiplus.digest import build_digest
    monkeypatch.setattr(S, "generate", lambda *a, **k: (_ for _ in ()).throw(S.LLMUnavailable("down")))
    s = S.summarise(build_digest(_fake_report()))
    assert s["rewritten"] == 0 and all(x["mode"] == "template" for x in s["sentences"])
    assert "p = 0.912" in " ".join(x["text"] for x in s["sentences"])


def test_template_summary_reads_as_prose_and_keeps_every_fact(monkeypatch):
    """Without the model the summary is still written as sentences (not 'Label: list'), and nothing the brief carries is lost."""
    import ddiplus.summarise as S
    from ddi import phrases
    from ddiplus.digest import build_digest
    monkeypatch.setattr(S, "generate", lambda *a, **k: (_ for _ in ()).throw(S.LLMUnavailable("down")))
    rep = _fake_report()
    for i, p in enumerate(rep["pairs"]): p["idx"] = i            # build_digest links pairs by the index analyse() stamps on them
    d = build_digest(rep)
    s = S.summarise(d)
    by = {x["group"]: x["text"] for x in s["sentences"]}
    assert by["scope"].startswith("3 drugs were analysed")
    assert by["mechanism"].startswith("1 mechanism was derived:") and "with paxelol model-predicted, p = 0.912" in by["mechanism"]
    assert "with no mechanism derived." in by["documented"] and " is documented in DDInter (Tier 1)" in by["documented"]
    assert not any(t.startswith(("Documented in DDInter", "Not tiered but")) for t in by.values())
    assert all(not phrases.forbidden_hits(t) for t in by.values())
    pair = s["pair_sentences"][0]["text"]
    assert pair.startswith("Paxelol → zorinavir has a CYP inhibition mechanism via CYP3A4 (Tier 3, with paxelol model-predicted, p = 0.912)")
    for g in d["groups"]:           # the prose names every drug and number the brief names
        assert not S.incomplete(S.template_sentence(g), g["brief"], S._names(d)) or g["id"] in ("scope", "absent", "other")


def test_effect_grades_are_provenance_labels_not_tiers():
    """G1 stated in a cited clinical text, G2 DrugBank only, G3 inferred from a rule. Strongest first; agreement never upgrades a grade."""
    from ddiplus.effects import best_grade, grade_effects
    p = dict(effects=[dict(quote="Peak levels rose.", citation="Stockley's, p.9", cite=4)],
             supplement=dict(documented="The risk or severity of zanthoma can be increased when A is combined with B."),
             findings=[dict(rule_id="R-007", direction="exposure to b may increase, with risk of toxicity", citation="Stockley ch.1", framing="risk"),
                       dict(rule_id="R-007", direction="exposure to b may increase, with risk of toxicity", citation="Stockley ch.1", framing="risk"),
                       dict(rule_id="R-099", direction="the effect is the aim", citation="x", framing="intended_effect")],
             cites_by=dict(eff=[4], sup=[7], mech=[5, 6]))
    g = grade_effects(p)
    assert [c["grade"] for c in g] == ["G1", "G2", "G3"]                       # duplicates collapse; an intended combination gets no G3 hazard line
    assert g[1]["text"].endswith("zanthoma can be increased when A is combined with B") and g[1]["cites"] == [7]
    assert g[2]["kind"] == "inferred" and g[2]["cites"] == [5, 6]
    assert best_grade(g) == "G1" and best_grade([]) is None
    assert grade_effects(dict(effects=[], supplement={}, findings=[], cites_by={})) == []          # no source, no grade: absence is not an effect


def test_effect_headlines_name_the_topic_and_never_add_direction_to_a_source_sentence():
    from ddiplus.effects import headline
    assert headline("G2", "The risk or severity of zanthoma and quillosis can be increased when A is combined with B.") == "increased risk of zanthoma and quillosis"
    assert headline("G2", "The metabolism of Zorinavir can be decreased when combined with Paxelol.") == "decreased metabolism of Zorinavir"
    assert headline("G2", "Zorinavir may increase the anticoagulant activities of Paxelol.") == "increased anticoagulant activity of Paxelol"
    assert headline("G2", "Something DrugBank phrases in a new way entirely.").startswith("an effect is stated")        # unknown pattern: no guess
    h = headline("G1", "Zorinavir may enhance the paxelol-induced rise of tissue sodium, which may raise the risk of arrhythmias.")
    assert h == "reported effect on arrhythmias" and "increase" not in h and "decrease" not in h        # G1 names the topic only


def test_exports_withhold_stockleys_and_drugbank_text_everywhere_but_keep_openfda_and_citations():
    from ddiplus.redact import WITHHELD, export_safe
    stock = "It was proposed that zorinavir may raise the bioavailability of oral paxelol."
    label = "Co-administration of simvastatin with amlodipine increases the systemic exposure of simvastatin."
    dbk = "The risk or severity of zanthoma can be increased when A is combined with B."
    data = dict(pairs=[dict(effects=[dict(quote=stock, citation="Stockley's Drug Interactions 9th ed., p.1090"), dict(quote=label, citation="openFDA label text (amlodipine.md)")],
                            effect_grades=[dict(grade="G1", text=stock, restricted=True, headline="reported effect on bioavailability", source="Stockley's p.1090"),
                                           dict(grade="G2", text=dbk.rstrip("."), restricted=True, headline="increased risk of zanthoma", source="DrugBank 5.1, supplementary")],
                            supplement=dict(documented=dbk), literature=dict(passages=[dict(citation="Stockley's p.1090", excerpt=stock)], related=[]), narrations=[])],
                digest=dict(groups=[dict(id="effects", facts=[f"digoxin + amiodarone: “{stock}”"], lines=[dict(text=stock), dict(text=dbk.rstrip("."))])]),
                summary=dict(sentences=[dict(text=f"The cited text reports: {dbk}")]))
    out = export_safe(data)
    blob = repr(out)
    assert stock not in blob and dbk not in blob and dbk.rstrip(".") not in blob      # gone from pairs, the digest and the summary alike
    assert WITHHELD in blob and "export_notice" in out
    assert label in blob                                                              # openFDA label text is public and stays
    assert out["pairs"][0]["effect_grades"][0]["headline"] == "reported effect on bioavailability" and "Stockley's p.1090" in blob   # headline and citation survive
    assert stock in repr(data)                                                        # the original, on screen, is untouched


def test_quote_tidy_removes_footnote_numbers_and_fused_headings():
    from ddiplus.analyse import _tidy
    assert _tidy("It may raise the risk of zanthoma.26,27 A second sentence.") == "It may raise the risk of zanthoma. A second sentence."
    assert _tidy("lower uptake from the gut,7,10 and faster excretion.") == "lower uptake from the gut, and faster excretion."
    assert _tidy("Amlodipine on Other Drugs Simvastatin Co-administration of simvastatin raises exposure.") == "Co-administration of simvastatin raises exposure."
    assert _tidy("Levels rose 1.5-fold (p<0.05) at 30 mg.") == "Levels rose 1.5-fold (p<0.05) at 30 mg."             # real numbers are left alone


def test_e1_headlines_cover_real_label_wording_and_do_not_overclaim():
    from ddiplus.effects import headline
    assert headline("G1", "A similar reduction in antiplatelet activity was observed with esomeprazole when given with clopidogrel.") == "reported effect on antiplatelet activity"
    assert headline("G1", "Most patients were already on zorinavir when paxelol was added, with a mean rise in the QTc interval of 7.1 milliseconds") == "reported effect on QT interval"
    assert headline("G1", "In some assays, spironolactone may be falsely detected as digoxin, at levels up to 0.5 ng/mL.") == "reported effect on laboratory assay results"
    assert headline("G1", "Serum paxelol levels are raised by about 40% by zorinavir.") == "reported effect on drug levels"          # generic only when nothing specific is found
    assert headline("G1", "Fluconazole may enhance the serum concentration of methadone.") == "reported effect on serum levels"
    assert headline("G1", "A case report suggests rifampicin may decrease the serum levels and plasma concentration of amiodarone.") == "reported effect on serum levels, plasma levels"
    # a drug class or an unrelated mention is not an outcome
    assert "arrhythmias" not in headline("G1", "Amiodarone, an antiarrhythmic, was given with digoxin and levels rose.")
    assert "serotonin syndrome" not in headline("G1", "Sertraline, a serotonin reuptake inhibitor, raised plasma levels.")
    assert headline("G1", "Warfarin is an anticoagulant.") == "an effect is reported (open for the text)"
    # a sentence that denies an effect must not be headed "effect on"
    h = headline("G1", "Clopidogrel 75 mg did not modify the pharmacokinetics of S-warfarin or INR, but coadministration increased bleeding.")
    assert h.startswith("text discusses ") and "bleeding" in h and "reported effect" not in h


def test_headline_gaps_closed():
    from ddiplus.effects import headline
    assert headline("G2", "The serum level of the active metabolite of Zorinavir can be reduced when Zorinavir is combined with Paxelol, resulting in a loss in efficacy") == "reduced serum level of the active metabolite of Zorinavir"
    assert headline("G1", "Zorinavir at 20 mg once daily for five days did not alter the steady-state pharmacokinetics of paxelol given to 9 volunteers.") == "text discusses pharmacokinetics"


def test_seed_snippets_are_never_cited_as_label_text():
    from ddiplus.corpus import SOURCE_KIND
    from ddiplus.literature import _label_files
    assert "corpus" not in SOURCE_KIND                                         # the hand-written seed chunks have no file and are not openFDA text
    assert _label_files({"file": "warfarin.md"}) == "warfarin.md"
    assert _label_files({"files": "olodaterol.md,tiotropium.md"}) == "olodaterol.md,tiotropium.md"
    assert _label_files({}) == ""


def test_headline_patterns_found_by_sampling():
    from ddiplus.effects import headline
    assert headline("G2", "Zorinavir may increase the sedative (drowsiness) activities of Paxelol") == "increased sedative activity of Paxelol"
    assert headline("G2", "Zorinavir may increase the sedative, anxiolytic, and spasmolytic activities of Paxelol") == "increased sedative, anxiolytic, and spasmolytic activity of Paxelol"
    assert headline("G2", "The risk of a rash to Zorinavir is increased when it is combined with Paxelol") == "increased risk of rash to Zorinavir"
    assert headline("G1", "There was a 23% increase in T max for desmethyldiazepam in the sertraline group compared to placebo.") == "reported effect on time to peak (Tmax)"
    assert headline("G1", "Atenolol with sertraline had no effect on the beta-adrenergic blocking ability of atenolol.") == "text discusses beta-blockade"
    assert headline("G1", "Zorinavir slowed the mouth-to-caecum transit time of paxelol.") == "reported effect on transit time"
    assert "open for the text" not in headline("G1", "Antihypertensive response rates were similar with the combination.")


@needs_lit
def test_aspirin_warfarin_literature_ranking_and_citations():
    """The oral aspirin monograph leads, the topical one does not, and no shown or related passage carries a missing file or a seed snippet."""
    from ddiplus.literature import Literature
    lit = Literature()
    res = lit.retrieve("Aspirin", "Warfarin")
    shown = lit.select(res, 3)
    assert any("Aspirin or other Salicylates" in p.citation for p in shown)                 # the oral monograph is shown
    assert shown[0].level == "pair"                                                        # and pair-level evidence (the warfarin label naming aspirin) leads
    assert not any("Topical" in p.citation for p in shown)
    for p in list(res.passages) + list(res.related):
        assert "(None)" not in p.citation and "# ---" not in p.text[:20]
        if p.kind == "openFDA": assert p.file


def test_headline_patterns_found_by_second_sampling():
    from ddiplus.effects import headline
    assert headline("G1", "Patients taking carbamazepine, a CYP3A4 inducer, may have a significantly reduced analgesic effect of tramadol.") == "reported effect on analgesia"
    assert headline("G1", "Dosage of methadone may need to be increased when co-administered with lopinavir and ritonavir.") == "reported effect on dose requirements"
    assert "open for the text" in headline("G1", "Known hypersensitivity to tamoxifen or any other ingredient.")      # no guess: an unknown topic stays honest


@needs_lit
def test_exact_name_search_works_off_the_main_thread():
    """The web server runs retrieval on worker threads. The exact-name (FTS) route once returned [] there without any error."""
    import threading
    from ddiplus.corpus import get_corpus
    from ddiplus.literature import Literature
    lit = Literature(); box = {}
    def run():
        res = lit.retrieve("Aspirin", "Warfarin"); box["fts"] = res.diag.get("fts"); box["n"] = len(res.passages)
    run(); main = dict(box)
    t = threading.Thread(target=run); t.start(); t.join()
    assert main["fts"] and main["fts"] > 0
    assert box["fts"] == main["fts"] and box["n"] == main["n"]
