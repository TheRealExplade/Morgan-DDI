"""Scan rule firings for the "deliberate inhibitor" class. Flags, never decides.

The class: a drug co-administered ON PURPOSE whose inhibition of the other is
the therapeutic point (boosted antivirals; carbidopa, cilastatin, clavulanate,
probenecid in their combinations). R-007/R-004 report these as risks. This
scan says how many firings are plausibly in the class, and WHY each one was
flagged, so a reviewer can decide. No clinical judgement is made here.

Signals, all from an ingested source (RxNorm / RxClass, cached):

* ``fdc`` — the two drugs share an RxNorm multiple-ingredient concept (MIN):
  they are marketed together. Deliberate co-administration, but not by
  itself proof the interaction is the point (amlodipine/atorvastatin).
* ``labelled_inhibitor`` — the perpetrator's FDA Established Pharmacologic
  Class (FDA SPL via RxClass) names exactly the inhibition the rule fired on
  (EPC "Cytochrome P450 3A Inhibitor" and a CYP3A binding). Its labelled role
  IS that inhibition — but a booster acting on an unrelated drug is a real
  risk, so this alone over-flags.
* ``shared_class`` — perpetrator and victim share another FDA EPC (ritonavir
  and darunavir are both "Protease Inhibitor"): a co-therapy signal.

DDInter free text would be a fourth signal; the ingest holds none (DDInter
actions only), and that is stated in the report rather than skipped.

Categories (first match wins):
  A  fdc + labelled_inhibitor          plausibly in the class
  B  labelled_inhibitor + shared_class plausibly in the class (no FDC record)
  C  fdc only                          deliberate combination; interaction not
                                       shown to be the point — review
  D  labelled_inhibitor only           booster acting outside a co-therapy
                                       signal — most likely a genuine risk;
                                       listed so the count is visible
  E  no signal, but the perpetrator is a class member NAMED IN THE BRIEF
                                       (probenecid has no FDA EPC, so neither
                                       signal can see it) — a blind spot, listed
                                       by name rather than left invisible
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from ddi.data.intended import load_intended
from ddi.data.properties import load_rules
from ddi.data.sources import rxnorm as X
from ddi.reasoning.engine import EngineReport, fire, load_templates
from ddi.reasoning.reach import universe
from ddi.report.reconcile import intended_for

OUT = Path("reports")
INHIBITION_RULES = ("R-004", "R-007")      # rules whose perpetrator inhibits
_CYP_EPC = re.compile(r"^Cytochrome P450 (\w+) Inhibitor$")
_TRANSPORTER_EPC = {"P-Glycoprotein Inhibitor": "P-gp",
                    "Breast Cancer Resistance Protein Inhibitor": "BCRP",
                    "Organic Anion Transporting Polypeptide 1B1 Inhibitor": "OATP1B1",
                    "Organic Anion Transporting Polypeptide 1B3 Inhibitor": "OATP1B3",
                    "Organic Anion Transporter 1 Inhibitor": "OAT1",
                    "Organic Anion Transporter 3 Inhibitor": "OAT3"}
CATEGORY = {"A": "fixed-dose combination + labelled inhibitor",
            "B": "labelled inhibitor + shared FDA class (no fixed-dose record)",
            "C": "fixed-dose combination only",
            "D": "labelled inhibitor only",
            "E": "named class member, no ingested signal (blind spot)"}
PLAUSIBLE = ("A", "B")
# Enhancers named in the brief: the criterion for category E is the brief's,
# not a clinical judgement made here.
NAMED_ENHANCERS = ("cobicistat", "ritonavir", "carbidopa", "cilastatin", "probenecid",
                   "clavulanate")
# The class members named in the brief, reported by presence among firings.
NAMED = ("cobicistat", "ritonavir", "carbidopa", "levodopa", "cilastatin", "imipenem",
         "probenecid", "clavulanate", "amoxicillin")


class RxEvidence:
    """RxNorm MINs and FDA EPCs per rxcui, through D1's cached fetcher."""

    def __init__(self, fetcher=None):
        if fetcher is None:
            from ddi.data.registry import default_registry
            fetcher = default_registry().f
        self.f = fetcher
        self._min: dict[str, dict[str, str]] = {}
        self._epc: dict[str, list[str]] = {}

    def mins(self, rxcui: str | None) -> dict[str, str]:
        if not rxcui:
            return {}
        if rxcui not in self._min:
            self._min[rxcui] = {m.rxcui: m.name
                                for m in X.related(self.f, rxcui, ("MIN",))[0]["MIN"]}
        return self._min[rxcui]

    def epc(self, rxcui: str | None) -> list[str]:
        if not rxcui:
            return []
        if rxcui not in self._epc:
            r = self.f.get(f"{X.BASE}/rxclass/class/byRxcui.json?rxcui={rxcui}")
            infos = (r.json().get("rxclassDrugInfoList") or {}).get("rxclassDrugInfo") or []
            self._epc[rxcui] = sorted({
                i["rxclassMinConceptItem"]["className"] for i in infos
                if i.get("relaSource") == "FDASPL" and i.get("rela", "").lower() == "has_epc"})
        return self._epc[rxcui]


def labelled_targets(epcs: list[str]) -> dict[str, str]:
    """{vocabulary value: EPC} for every inhibition an EPC names."""
    rules = load_rules()
    out = {}
    for e in epcs:
        m = _CYP_EPC.match(e)
        if m:
            try:
                out[rules.canonical("cyp_inhibitor", "CYP" + m.group(1))] = e
            except ValueError:
                pass
        elif e in _TRANSPORTER_EPC:
            out[_TRANSPORTER_EPC[e]] = e
    return out


def scan(store=None, evidence: RxEvidence | None = None) -> dict:
    u = universe(store)
    ev = evidence or RxEvidence()
    props, names, rx = u["props"], u["names"], u["rxcuis"]
    templates = [t for t in load_templates() if t.can_fire]
    intended = load_intended()
    result = {"as_of": str(date.today()), "populations": {}, "named_presence": {}}
    seen_drugs: set[str] = set()

    for pop, pairs in u["populations"].items():
        cats: Counter = Counter()
        rows = []
        n_fired = 0
        for a, b in pairs:
            found = fire(props[a], props[b], templates=templates, report=EngineReport())
            if not found:
                continue
            n_fired += 1
            seen_drugs.update((a, b))
            shared_min = {k: v for k, v in ev.mins(rx.get(a)).items()
                          if k in ev.mins(rx.get(b))}
            reasons, labelled, shared_cls = [], False, []
            for f in found:
                if f.rule_id not in INHIBITION_RULES:
                    continue
                tgt = labelled_targets(ev.epc(rx.get(f.perpetrator)))
                bound = {p.claim.value for p in f.premises}
                hit = sorted(set(tgt) & bound)
                if hit:
                    labelled = True
                    reasons.append(f"{names.get(f.perpetrator)}'s FDA EPC "
                                   f"'{tgt[hit[0]]}' is the inhibition {f.rule_id} fired on")
                    other = set(ev.epc(rx.get(f.victim))) & (
                        set(ev.epc(rx.get(f.perpetrator))) - set(tgt.values()))
                    shared_cls += sorted(other)
            if shared_min:
                reasons.insert(0, "RxNorm fixed-dose concept(s): "
                               + "; ".join(f"{n} ({k})" for k, n in shared_min.items()))
            if shared_cls:
                reasons.append("shared FDA class: " + ", ".join(sorted(set(shared_cls))))
            named = sorted({names.get(f.perpetrator, "") for f in found
                            if f.rule_id in INHIBITION_RULES
                            and names.get(f.perpetrator, "").lower() in NAMED_ENHANCERS
                            # a blind spot only where NO labelled class exists to
                            # cite (probenecid); a booster acting outside its
                            # labelled inhibition is category D's business
                            and not labelled_targets(ev.epc(rx.get(f.perpetrator)))})
            if named and not (shared_min or labelled):
                reasons.append(f"perpetrator {', '.join(named)} is named in the brief as a "
                               "class member; no FDA EPC or fixed-dose record to cite")
            cat = ("A" if shared_min and labelled else
                   "B" if labelled and shared_cls else
                   "C" if shared_min else
                   "D" if labelled else
                   "E" if named else None)
            if cat is None:
                continue
            cats[cat] += 1
            rows.append({"pair": " + ".join(sorted((names.get(a, a), names.get(b, b)))),
                         "category": cat, "reasons": reasons,
                         "rules": sorted({f.rule_id for f in found}),
                         "curated_intended": any(intended_for(f, intended) for f in found)})
        result["populations"][pop] = {
            "pairs_with_any_finding": n_fired,
            "by_category": {k: cats.get(k, 0) for k in CATEGORY},
            "plausibly_in_class": sum(cats.get(k, 0) for k in PLAUSIBLE),
            "candidates": sorted(rows, key=lambda r: (r["category"], r["pair"]))}

    present = {names.get(k, k).lower() for k in seen_drugs}
    characterised = {names.get(k, k).lower() for k in u["characterised"]}
    result["named_presence"] = {n: ("in firings" if n in present else
                                    "characterised, never in a firing" if n in characterised
                                    else "not characterised by D3")
                                for n in NAMED}
    return result


def render(r: dict) -> str:
    label = {"path_a_documented": "Path A — documented (all firing pairs)",
             "path_b_undocumented_ddinter_covers_both":
                 "Path B — undocumented, DDInter covers both (the 587)",
             "path_b_undocumented_ddinter_does_not_cover_both":
                 "Path B — undocumented, DDInter does not cover both"}
    L = ["# Deliberate-inhibitor scan — candidates for review, not decisions", "",
         f"Generated by `make coadmin-scan` on {r['as_of']}. Each candidate says what made "
         "it one. Nothing here is a clinical judgement; categories A and B are "
         "'plausibly in the class', C and D are listed so their size is visible.", "",
         "Signals (all from RxNorm / RxClass, an ingested source): **fdc** — the pair "
         "shares an RxNorm multiple-ingredient concept; **labelled inhibitor** — the "
         "perpetrator's FDA Established Pharmacologic Class names the exact inhibition "
         "the rule fired on; **shared class** — the two share another FDA EPC. DDInter "
         "free text would be a fourth signal, but the ingest holds none (actions only).",
         "", "| population | pairs with a finding | A | B | C | D | E | plausibly in class (A+B) |",
         "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for pop, v in r["populations"].items():
        c = v["by_category"]
        L.append(f"| {label[pop]} | {v['pairs_with_any_finding']:,} | {c['A']} | {c['B']} | "
                 f"{c['C']} | {c['D']} | {c['E']} | **{v['plausibly_in_class']}** |")
    L += ["", "Categories: " + "; ".join(f"**{k}** {v}" for k, v in CATEGORY.items()) + ".",
          "", "Named class members, by presence:", ""]
    L += [f"- {n}: {s}" for n, s in r["named_presence"].items()]
    for pop, v in r["populations"].items():
        L += ["", f"## {label[pop]}", ""]
        if not v["candidates"]:
            L.append("No candidates.")
        for row in v["candidates"]:
            tag = " — curated intended" if row["curated_intended"] else ""
            L.append(f"- **[{row['category']}] {row['pair']}** ({', '.join(row['rules'])})"
                     f"{tag}: " + "; ".join(row["reasons"]))
    return "\n".join(L) + "\n"


def main() -> None:
    r = scan()
    OUT.mkdir(exist_ok=True)
    (OUT / "coadministration_scan.json").write_text(json.dumps(r, indent=2), encoding="utf-8")
    (OUT / "coadministration_scan.md").write_text(render(r), encoding="utf-8")
    md = render(r)
    print(md[:md.index("## Path A")])


if __name__ == "__main__":
    main()
