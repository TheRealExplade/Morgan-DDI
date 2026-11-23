"""Read-only, source-cited context for the frozen P1 review."""

ALOGLIPTIN = "dk_ZSBOMTDTBDDKMP-OAHLLOKOSA-N"
P1_SOURCE = "model:p1-chembl-cyp3a4-v1:ChEMBL:CHEMBL340"
FDA_REVIEW = "https://www.accessdata.fda.gov/drugsatfda_docs/nda/2013/022271Orig1s000ClinPharmR.pdf"

ASSAY = {
    "label": "Evidence conflict · alogliptin inhibitor premise",
    "text": ("FDA-reviewed pooled human liver microsomes gave direct CYP3A4/5 IC50 >100 µM for both "
             "probes. After pre-incubation, IC50 was 78 ± 11 µM with midazolam and >100 µM with "
             "testosterone. These results challenge the predicted ≤10 µM property under the "
             "tested conditions. Clinical relevance remains unestablished for the candidate."),
    "source": "FDA NDA 22-271 clinical pharmacology review, table 3",
    "as_of": "2013",
    "url": FDA_REVIEW,
}

PAIR_STUDIES = {
    "dk_DDLIGBOFAVUZHB-UHFFFAOYSA-N": {
        "label": "Independent clinical evidence · this pair",
        "text": ("In 18 healthy adults after seven days of alogliptin, midazolam AUC ratio was 1.0705 "
                 "(90% CI 0.9716–1.1795). This measures exposure under the study protocol."),
        "source": "FDA NDA 22-271, study SYR-322-015, table 38",
    },
    "dk_XUKUURHRXDUEBC-KAYWLYCHSA-N": {
        "label": "Independent clinical evidence · this pair",
        "text": ("After seven days of coadministration, atorvastatin AUC ratio was 1.1417 "
                 "(90% CI 1.0136–1.2859). The study quantifies exposure without identifying the cause."),
        "source": "FDA NDA 22-271, study SYR-322-025, table 54",
    },
}


def annotate_frozen_findings(ladder: dict) -> None:
    """Attach annotations only when a displayed finding binds the audited ML premise."""
    for finding in ladder["findings"]:
        if (finding["tier"] != 3 or finding["perpetrator_key"] != ALOGLIPTIN
                or not any(p["kind"] == "predicted" and p["source"] == P1_SOURCE
                           and p["field"] == "cyp_inhibitor" and p["value"] == "CYP3A"
                           for p in finding["premises"])):
            continue
        evidence = [ASSAY]
        if study := PAIR_STUDIES.get(finding["victim_key"]):
            evidence.append({**study, "as_of": "2013", "url": FDA_REVIEW})
        finding["review_evidence"] = evidence
