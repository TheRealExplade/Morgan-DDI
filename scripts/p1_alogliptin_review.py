"""Trace the frozen alogliptin candidates into a separate review table."""

import csv
from pathlib import Path

from ddi.property_ml.review_evidence import ALOGLIPTIN
from ddi.property_ml.runtime import load
from ddi.property_ml.study import read_only_store
from scripts.p1_validation_audit import coverage_audit

ART = Path("models/p1-chembl-cyp3a4-v1")
OUT = Path("reports/P1_ALOGLIPTIN_CANDIDATES.csv")


def main():
    store = read_only_store(Path("data/ddi.sqlite"))
    predictor = load(ART / "model.joblib")
    grouped, added, drugs, assessments, totals = coverage_audit(store, predictor)
    assessment = assessments[ALOGLIPTIN]
    claim = predictor.claim(assessment)
    assert claim is not None
    rows = []
    for result in sorted((r for r in added if r["perpetrator"] == ALOGLIPTIN),
                         key=lambda r: drugs[r["victim"]].canonical_name):
        victim = drugs[result["victim"]]
        properties = [c for c in store.get_claims(victim.drug_key) if
                      c.field == "cyp_substrate" and c.value == "CYP3A"
                      and c.provenance.source == result["victim_source"]]
        assert len(properties) == 1 and properties[0].provenance.as_of is not None
        substrate = properties[0]
        rows.append({
            "predicted_inhibitor": drugs[ALOGLIPTIN].canonical_name, "inhibitor_key": ALOGLIPTIN,
            "inhibitor_premise": "predicted cyp_inhibitor=CYP3A",
            "inhibitor_source": claim.provenance.source, "inhibitor_as_of": claim.provenance.as_of,
            "p1_probability": assessment["probability"], "nearest_train_tanimoto": assessment["max_train_tanimoto"],
            "victim": victim.canonical_name, "victim_key": victim.drug_key,
            "victim_premise": "retrieved cyp_substrate=CYP3A", "victim_grade": substrate.strength,
            "victim_source": substrate.provenance.source, "victim_as_of": substrate.provenance.as_of,
            "rule": result["rule"], "tier": 3, "ddinter_status": result["lookup"],
            "ddinter_both_indexed": result["indexed"], "sources_searched": ", ".join(result["sources"]),
        })
    assert len(rows) == 50 and len({r["victim_key"] for r in rows}) == 50
    assert sum(r["ddinter_both_indexed"] for r in rows) == 46
    assert totals["new_unique_pairs"] - len(rows) == 687
    assert len(grouped) == 19
    with OUT.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} candidates traced to one alogliptin premise. Wrote {OUT}.")


if __name__ == "__main__":
    main()
