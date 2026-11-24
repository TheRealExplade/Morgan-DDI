"""Annotate the generated candidate findings with curated reliability flags.

This module reads `coverage.json` and a curated flag file and writes a parallel triage
record. It never edits, deletes or renumbers a finding: the candidate set stays exactly as
the coverage run produced it, and every flagged candidate keeps its original premises and
probabilities so a reviewer can disagree with a flag and recover the original claim.

A flag is a statement about a drug's single-agent pharmacology, its product context, or the
reliability of the classifier that produced the premise. None of them is a measurement of a
pair, and none of them turns a candidate into a validated or refuted interaction.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict

from ddi.property_ml.train import write_csv, write_json

VERSION = "drug-group-triage-v1"
DISQUALIFYING = "disqualifying"


def load(path):
    book = json.loads(path.read_bytes())
    contradicted = {(e["drug"], e["group"]): e for e in book["contradicted_premises"]}
    exposure = {e["drug"]: e for e in book["exposure_flags"]}
    routes = {e["group"]: e for e in book["premise_route_reliability"]}
    return book, contradicted, exposure, routes


def flags_for(finding, contradicted, exposure, routes):
    """Every curated flag that touches this finding, with the premise it attaches to."""
    found = []
    for premise in finding["premises"]:
        name, group, kind = premise["name"], premise["group"], premise["kind"]
        if kind != "predicted":
            continue
        if (entry := contradicted.get((name, group))) is not None:
            found.append({"kind": "contradicted_premise", "drug": name, "group": group,
                          "severity": DISQUALIFYING, "basis": entry["basis"], "url": entry["url"]})
        if (entry := routes.get(group)) is not None and entry["verdict"].startswith("unreliable"):
            found.append({"kind": "unreliable_premise_route", "drug": name, "group": group,
                          "severity": "weakening", "basis": entry["consequence"]})
    for premise in finding["premises"]:
        if (entry := exposure.get(premise["name"])) is not None:
            found.append({"kind": "exposure_" + entry["category"], "drug": premise["name"],
                          "group": premise["group"], "severity": entry["severity"],
                          "basis": entry["basis"], "url": entry["url"]})
    return found


def run(coverage_path, flag_path, out):
    if out.exists():
        raise FileExistsError(out)
    coverage = json.loads(coverage_path.read_bytes())
    book, contradicted, exposure, routes = load(flag_path)
    candidates = coverage["new_candidates"]

    annotated, reasons, by_rule = [], Counter(), defaultdict(Counter)
    for candidate in candidates:
        rules, marks = [], []
        for finding in candidate["findings"]:
            hits = flags_for(finding, contradicted, exposure, routes)
            rules.append(finding["id"])
            marks.extend(hits)
        severities = {m["severity"] for m in marks}
        verdict = ("disqualified" if DISQUALIFYING in severities
                   else "weakened" if marks else "retained")
        for rule in set(rules):
            by_rule[rule][verdict] += 1
        reasons.update({m["kind"] for m in marks})
        annotated.append({
            "names": candidate["names"], "pair_key": candidate["pair_key"],
            "rules": sorted(set(rules)), "both_DDInter_indexed": candidate["both_DDInter_indexed"],
            "verdict": verdict, "flags": marks,
            "predicted_premises": sorted({(p["name"], p["group"]) for f in candidate["findings"]
                                          for p in f["premises"] if p["kind"] == "predicted"}),
            "retrieved_premises": sorted({(p["name"], p["group"]) for f in candidate["findings"]
                                          for p in f["premises"] if p["kind"] == "retrieved"}),
        })

    verdicts = Counter(a["verdict"] for a in annotated)
    premise_flagged = Counter()
    for a in annotated:
        for name, group in a["predicted_premises"]:
            if (name, group) in contradicted or name in exposure:
                premise_flagged[(name, group)] += 1

    retained = [a for a in annotated if a["verdict"] == "retained"]
    report = {
        "version": VERSION,
        "candidates_in": len(candidates),
        "note": book["note"],
        "needs_review": book["needs_review"],
        "verdicts": dict(verdicts),
        "by_rule": {k: dict(v) for k, v in sorted(by_rule.items())},
        "flag_kinds": dict(reasons),
        "disqualified_by_premise": [{"drug": k[0], "group": k[1], "candidates": n}
                                    for k, n in premise_flagged.most_common()],
        "retained_after_flagging": len(retained),
        "retained_distinct_predicted_premises": len({p for a in retained
                                                     for p in a["predicted_premises"]}),
        "retained_candidates": retained,
        "all_candidates_annotated": annotated,
        "pair_level_outcome_evidence": "none. No flag and no retention here is evidence that a pair does or does not interact.",
    }
    write_json(out, report)
    write_csv(out.with_suffix(".csv"), [{
        "drug_a": a["names"][0], "drug_b": a["names"][1], "rules": "|".join(a["rules"]),
        "verdict": a["verdict"], "flags": "|".join(sorted({m["kind"] for m in a["flags"]})),
        "predicted_premises": "|".join("%s:%s" % p for p in a["predicted_premises"]),
        "retrieved_premises": "|".join("%s:%s" % p for p in a["retrieved_premises"]),
        "both_ddinter_indexed": a["both_DDInter_indexed"],
    } for a in annotated])
    return report
