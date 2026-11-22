"""Fire R2 on one pair, with R-001 temporarily cited.

    python scripts/demo_r2.py itraconazole midazolam

Every shipped template is `status: draft` with no citation, so R2 fires
nothing by design until a human supplies real page references. This script
activates ONE rule in a throwaway copy of the file, purely so the engine can
be seen working on real store data. It never writes to rules/.
"""

import pathlib
import sys
import tempfile

import yaml

from ddi.data.properties import properties
from ddi.data.store import default_store
from ddi.reasoning import engine as E

DEMO_CITATION = "DEMO:not-a-real-citation"


def main(name_a: str, name_b: str) -> int:
    store = default_store()
    a, b = store.drug_for_name(name_a.lower()), store.drug_for_name(name_b.lower())
    for typed, drug in ((name_a, a), (name_b, b)):
        if drug is None:
            print(f"{typed!r} is not in the store. Run `make data` first, or try a drug "
                  "the FDA tables characterise (itraconazole, midazolam, rifampin).")
            return 2
    pa, pb = properties(a.drug_key, store=store), properties(b.drug_key, store=store)
    names = {a.drug_key: a.canonical_name, b.drug_key: b.canonical_name}

    for key, props in ((a.drug_key, pa), (b.drug_key, pb)):
        print(f"{names[key]}: " + (", ".join(f"{c.field}={c.value}({c.strength})"
                                             for c in props.claims) or "no claims"))

    doc = yaml.safe_load(E.RULES_PATH.read_text(encoding="utf-8"))
    for t in doc["templates"]:
        if t["rule_id"] == "R-001":
            t["status"], t["citation"] = "active", DEMO_CITATION
    tmp = pathlib.Path(tempfile.mkdtemp()) / "demo_rules.yaml"
    tmp.write_text(yaml.safe_dump(doc), encoding="utf-8")

    report = E.EngineReport()
    findings = E.fire(pa, pb, templates=E.load_templates(tmp), names=names, report=report)
    for f in findings:
        print(f"\n{f.rule_id} {f.mechanism}: {names[f.perpetrator]} -> {names[f.victim]}")
        print(f"  direction: {f.direction}")
        for p in f.premises:
            print(f"  premise:   {p.statement}  [{p.claim.provenance.source}]")
        print(f"  citation:  {f.citation}   (demo only)")
        print(f"  weakest premise kind: {f.weakest_premise_kind}")
        for e in f.exceptions:
            print(f"  note:      {e}")
    if not findings:
        print("\nNo mechanistic route identified from the available properties.")
    print(f"\nfired: {dict(report.rules_fired)}  "
          f"discarded incomplete: {dict(report.discarded_incomplete)}")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:] or ["itraconazole", "midazolam"]
    raise SystemExit(main(*args[:2]))
