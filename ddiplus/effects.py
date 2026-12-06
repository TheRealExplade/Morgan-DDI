"""Effect grades: how well a reported *effect* is supported, kept apart from the evidence tier.

A tier (assigned only by X1) answers "how good is the evidence that this interaction or mechanism exists". It says nothing about what
the interaction does. Effects come from three places of very different standing, so each effect claim carries its own grade:

  (Named G1-G3, not E1-E3, so they are not confused with the project's modules E1-E4 or its paths A-D.)

  G1  stated in a cited clinical text (a Stockley's monograph or a drug label), quoted verbatim, and naming both drugs
  G2  stated only in a DrugBank annotation, quoted verbatim; DrugBank is a supplementary source with no tier
  G3  inferred by a mechanism rule from a derived mechanism; no source states it for this pair

The grade is a description of provenance, not a score: it never changes a tier, is never averaged with one, and two claims that agree are
not upgraded because they agree (correlated sources are not independent confirmation). There is no model-predicted effect grade: outcome and
severity prediction are out of scope for this project. Severity is never graded.
"""
from __future__ import annotations

import re

GRADES = {
    "G1": ("Stated in a cited clinical text", "Quoted from a Stockley's monograph or a drug label that names both drugs."),
    "G2": ("Stated in DrugBank only", "Quoted from a DrugBank annotation. DrugBank is supplementary and is given no tier."),
    "G3": ("Expected from a mechanism rule", "Follows from a derived mechanism under a cited rule. No source states it for this pair; treat it as a hypothesis, not a reported effect."),
}


_DB_RISK = re.compile(r"^The risk or severity of (?P<x>.+?) can be (?P<d>increased|decreased|reduced|elevated|lowered)", re.I)
_DB_PROP = re.compile(r"^The (?P<w>[a-z ]+?) of (?P<x>.+?) can be (?P<d>increased|decreased|reduced|elevated|lowered)", re.I)
_DB_ACT = re.compile(r"\bmay (?P<d>increase|decrease) the (?P<w>[a-z\-,() ]+?) activit(?:y|ies) of (?P<x>[^.]+)", re.I)
_DB_EXC = re.compile(r"\bmay (?P<d>increase|decrease) the (?P<w>excretion rate|absorption|bioavailability|serum concentration) of (?P<x>.+?)(?: which|\.|$)", re.I)
_PAST = {"increase": "increased", "decrease": "decreased"}
_DB_RISK2 = re.compile(r"^The risk (?:or severity )?of (?:a |an )?(?P<x>.+?) (?:is|may be) (?P<d>increased|decreased)", re.I)
_tidy = lambda w: re.sub(r"\s+", " ", re.sub(r"\s*\([^)]*\)", "", w)).strip(" ,")      # drop "(CNS depressant)" style asides and stray commas
_DB_CAUSE = re.compile(r"\bcause an? (?P<d>increase|decrease) in the (?P<w>[a-z\- ]+?) of (?P<x>[^.]+?)(?: which|\.|$)", re.I)
# What an G1 sentence is about, by pattern. Each label names a topic only: never a direction, a size or a severity. Patterns are word-bounded so
# that "antiarrhythmic" is not "arrhythmias" and "serotonin reuptake inhibitor" is not "serotonin syndrome". Specific topics come before generic ones.
_G1_TERMS = tuple((re.compile(rx, re.I), label) for rx, label in (
    (r"\bbioavailab", "bioavailability"), (r"\babsorption\b", "absorption"), (r"\bexcret", "excretion"), (r"\bclearance\b", "clearance"),
    (r"\bhalf-life\b", "half-life"), (r"\bprotein[- ]binding\b", "protein binding"), (r"\bp-glycoprotein\b|\bP-gp\b", "P-glycoprotein transport"),
    (r"\bserum (?:levels?|concentrations?)\b", "serum levels"), (r"\bplasma (?:levels?|concentrations?)\b", "plasma levels"),
    (r"\bC\s?max\b|\bpeak (?:levels?|concentrations?)\b", "peak levels"), (r"\bAUC\b", "exposure (AUC)"), (r"\bexposure\b", "exposure"),
    (r"\bactive metabolites?\b|\bmetabolite levels?\b", "metabolite levels"), (r"\bmetabolism\b", "metabolism"), (r"\bT\s?max\b|\btime to (?:peak|maximum)", "time to peak (Tmax)"), (r"\btransit time\b", "transit time"),
    (r"\bpharmacokinetics?\b", "pharmacokinetics"), (r"\bbeta[- ]adrenergic\b|\bbeta[- ]block", "beta-blockade"), (r"\bantihypertensive\b", "antihypertensive response"), (r"\banalgesic (?:effect|activity|response)\b", "analgesia"),
    (r"\bdos(?:e|age|ing)s? (?:adjust|reduc|increas|change|requirement)|\b(?:reduce|increase|adjust) the dos(?:e|age)|\bdosage of \w+ may need", "dose requirements"), (r"\bpharmacodynamics?\b", "pharmacodynamics"),
    (r"\bQTc?\b", "QT interval"), (r"(?<!anti)arrhythm", "arrhythmias"), (r"\bbradycardia\b", "bradycardia"), (r"\btachycardia\b", "tachycardia"),
    (r"\bheart rate\b", "heart rate"), (r"\bhypotension\b", "hypotension"), (r"\bhypertension\b", "hypertension"), (r"\bsyncope\b", "syncope"),
    (r"\bbleed", "bleeding"), (r"\bhemorrhag|\bhaemorrhag", "haemorrhage"), (r"\bprothrombin time\b|\bINR\b", "prothrombin time / INR"),
    (r"\bantiplatelet\b|\bplatelet (?:aggregation|inhibition|function)\b", "antiplatelet activity"),
    (r"\banticoagulant (?:effect|activity|response)s?\b|\banticoagulation\b", "anticoagulant effect"),
    (r"\bmyopath", "myopathy"), (r"\brhabdomyolysis\b", "rhabdomyolysis"), (r"\bhyperkal[a]?emia\b", "hyperkalaemia"), (r"\bhypoglyc[a]?emia\b", "hypoglycaemia"),
    (r"\blactic acidosis\b", "lactic acidosis"), (r"\bnephrotox|\brenal (?:function|toxicity)\b", "renal function"), (r"\bhepatotox|\bliver (?:injury|toxicity)\b", "liver toxicity"),
    (r"\brespiratory depression\b", "respiratory depression"), (r"\bCNS depression\b|\bsedation\b", "sedation"), (r"\bseizures?\b", "seizures"),
    (r"\bserotonin syndrome\b|\bserotonin toxicity\b", "serotonin syndrome"), (r"\bassays?\b", "laboratory assay results"),
    (r"\btoxicity\b", "toxicity"), (r"\befficacy\b", "efficacy"),
    (r"\bconcentrations?\b", "drug concentrations"), (r"\blevels?\b", "drug levels"),
))
_NEGATED = re.compile(r"\b(?:no|not|neither|nor|without|unaffected|failed to|did not|does not|no evidence)\b", re.I)    # the sentence denies something, so "effect on X" would mislead
_GENERIC = {"drug concentrations", "drug levels"}                      # named only when nothing more specific is found


def headline(grade: str, text: str) -> str:
    """A short label for an effect claim, derived by pattern from the claim. It names what is affected, not how bad it is, and for G1 it names
    the topic only (no direction), so it cannot say more than the source does. The full text sits behind each line in the UI."""
    t = (text or "").strip()
    if grade == "G2":
        m = _DB_RISK.match(t)
        if m: return f"{m['d'].lower()} risk of {m['x']}"
        m = _DB_ACT.search(t)
        if m: return f"{_PAST[m['d'].lower()]} {_tidy(m['w']).lower()} activity of {m['x'].strip()}"
        m = _DB_EXC.search(t)
        if m: return f"{_PAST[m['d'].lower()]} {m['w'].lower()} of {m['x'].strip()}"
        m = _DB_PROP.match(t)
        if m: return f"{m['d'].lower()} {m['w'].lower()} of {m['x']}"
        m = _DB_RISK2.match(t)
        if m: return f"{m['d'].lower()} risk of {m['x']}"
        m = _DB_CAUSE.search(t)
        if m: return f"{_PAST[m['d'].lower()]} {m['w'].lower()} of {m['x'].strip()}"
        return "an effect is stated (open for the text)"
    found: list[str] = []
    for rx, label in _G1_TERMS:
        if rx.search(t) and label not in found: found.append(label)
    if any(x not in _GENERIC for x in found): found = [x for x in found if x not in _GENERIC]
    if not found: return "an effect is reported (open for the text)"
    return ("text discusses " if _NEGATED.search(t) else "reported effect on ") + ", ".join(found[:2])


def is_restricted(source: str | None) -> bool:
    """Text that may not leave the app: anything that is not openFDA label text (Stockley's is all-rights-reserved; DrugBank is not redistributable)."""
    return "openfda" not in (source or "").lower()


def grade_effects(p: dict) -> list[dict]:
    """The pair's effect claims, strongest grade first. Needs `cites_by` and the effect `cite`s, so it runs after ddiplus.sources.build."""
    by = p.get("cites_by") or {}
    out: list[dict] = []
    for e in p.get("effects", []):
        out.append(dict(grade="G1", kind="stated", text=e["quote"], headline=headline("G1", e["quote"]), source=e.get("citation"), restricted=is_restricted(e.get("citation")),
                        cites=[e["cite"]] if e.get("cite") else list(by.get("eff", []))))
    doc = (p.get("supplement") or {}).get("documented")
    if doc:
        out.append(dict(grade="G2", kind="stated", text=doc.rstrip("."), headline=headline("G2", doc), source="DrugBank 5.1, supplementary", restricted=True, cites=list(by.get("sup", []))))
    seen: set[str] = set()
    for f in p.get("findings", []):
        d = f.get("direction")
        if not d or f.get("framing") == "intended_effect" or d in seen: continue      # an intended combination's effect is the aim, not a hazard
        seen.add(d)
        out.append(dict(grade="G3", kind="inferred", text=d[:1].upper() + d[1:], headline="expected from the mechanism (hypothesis)", source=f.get("citation") or "rule base", restricted=False, rule=f.get("rule_id"), cites=list(by.get("mech", []))))
    return out


def best_grade(claims: list[dict]) -> str | None:
    return min((c["grade"] for c in claims), default=None)
