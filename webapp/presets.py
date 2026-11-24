"""Example inputs, each verified to behave as described before being listed here.

A preset only fills the input box. The analysis that follows is a live run, so nothing on this
list is a stored result. Every claim in `shows` was checked against actual output.
"""

PRESETS = [
    {
        "id": "documented",
        "title": "Documented interaction",
        "drugs": ["itraconazole", "midazolam"],
        "shows": "A retrieved DDInter record (severity quoted verbatim from the source) "
                 "alongside a tier-2 R2 mechanism built entirely from retrieved FDA premises.",
        "expect": ["documented", "mechanism_retrieved"],
    },
    {
        "id": "p1-hypothesis",
        "title": "ML-supported CYP3A4 hypothesis",
        "drugs": ["econazole", "triazolam"],
        "shows": "No record in the frozen DDInter snapshot, and a tier-3 directional R-007 "
                 "mechanism that exists only because CYP3A4 P1 supplied the inhibitor premise "
                 "for econazole. Retrieved FDA substrate evidence covers triazolam.",
        "expect": ["mechanism_predicted"],
    },
    {
        "id": "group-hypothesis",
        "title": "Filtered drug-group hypothesis",
        "drugs": ["ondansetron", "meclizine"],
        "shows": "A DG-002 hERG group hypothesis that survives the evidence gate: meclizine's "
                 "hERG premise is predicted, its SERT premise is withheld, and ondansetron's "
                 "hERG membership is retrieved. No verified exact-pair outcome exists.",
        "expect": ["group_hypothesis"],
    },
    {
        "id": "withheld",
        "title": "Withheld class-based hypothesis",
        "drugs": ["imipramine", "apixaban"],
        "shows": "The v1 route produced a DG-004 candidate; the gate withholds it because the "
                 "imipramine premise is a predicted SERT score. The withheld candidate and the "
                 "reason are both shown.",
        "expect": ["group_withheld"],
    },
    {
        "id": "abstention",
        "title": "Abstention",
        "drugs": ["caffeine", "apixaban"],
        "shows": "Caffeine is a development identity for the group model, so its scores are "
                 "withheld; R-007/R-008 matched only in part and were discarded. Insufficient "
                 "evidence is not proof that nothing happens.",
        "expect": ["insufficient_evidence"],
    },
    {
        "id": "multi",
        "title": "Multi-drug screening",
        "drugs": ["fluoxetine", "imipramine", "apixaban", "caffeine"],
        "shows": "Four drugs, six unique pairs. Documented records, withheld group candidates "
                 "and abstentions appear side by side, each from the subsystem that produced it.",
        "expect": [],
    },
    {
        "id": "six",
        "title": "Six-drug screening",
        "drugs": ["fluoxetine", "imipramine", "apixaban", "caffeine", "ondansetron", "meclizine"],
        "shows": "Six drugs, fifteen unique pairs. Enumerating pairs is not higher-order "
                 "interaction modelling and no combined risk score is produced.",
        "expect": [],
    },
]

PUBLIC_PRESETS = [
    {
        "id": "p1-hypothesis",
        "title": "ML-supported CYP3A4 hypothesis",
        "drugs": ["econazole", "triazolam"],
        "shows": "CYP3A4 P1 supplies the inhibitor premise, with FDA substrate evidence for triazolam.",
        "expect": ["mechanism_predicted"],
    },
    *[preset for preset in PRESETS if preset["id"] in {"group-hypothesis", "withheld", "abstention"}],
    {
        "id": "multi",
        "title": "Four drugs, six pairs",
        "drugs": ["fluoxetine", "imipramine", "apixaban", "caffeine"],
        "shows": "Four resolved identities produce six unique pairwise checks.",
        "expect": [],
    },
]
