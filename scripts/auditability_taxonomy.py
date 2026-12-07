"""Auditability rates and failure taxonomy on the 813 Stockley's pairs (docs/protocols/auditability_taxonomy.md).

    python scripts/auditability_taxonomy.py run --mode off
    python scripts/auditability_taxonomy.py run --mode on --code-root /path/to/worktree-of-research/p1-expansion-wired
    python scripts/auditability_taxonomy.py finish

``--code-root`` puts another checkout's ``ddi`` package first on the import path; nothing in it is changed. Every output
records the branch and commit of the code that produced it. No person rates anything. Research prototype, not for clinical use.
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache/auditability"
RES = ROOT / "results"
sys.path.insert(0, str(ROOT / "scripts"))

INHIB = re.compile(r"inhibitor|inducer")
PAGE = re.compile(r"\bpp?\.\s*(\d+(?:\s*[,–-]\s*\d+)*)")
TABLE = re.compile(r"Table\s+\d+\.\d+")
PLACEHOLDER = re.compile(r"TODO|TBD|XX|^\s*$", re.I)


def git(code_root: Path, *a: str) -> str:
    return subprocess.run(["git", "-C", str(code_root), *a], capture_output=True, text=True).stdout.strip()


def pages(text: str) -> list[int]:
    out = []
    for m in PAGE.finditer(text or ""):
        out += [int(x) for x in re.findall(r"\d+", m.group(1))]
    return out


def run(mode: str, code_root: Path, models: Path) -> None:
    import stockley_validation as S              # it puts this checkout first on the path ...
    sys.path.insert(0, str(code_root))            # ... so put the requested code root in front of it
    import ddi
    assert Path(ddi.__file__).resolve().is_relative_to(code_root), (ddi.__file__, code_root)
    from ddi.cli import Services, analyse_pair
    from ddi.data.properties import properties
    from ddi.data.store import Store
    from ddi.reasoning.engine import load_templates
    from ddi.report.tiering import assign_tier
    import yaml

    rules_text = (ROOT / "rules/pk_rules.v1.yaml").read_text()
    lo, hi = (int(x) for x in re.search(r"printed pages (\d+)[–-](\d+)", rules_text).groups())
    templates = {t.rule_id: t for t in load_templates()}
    fields = set().union(*(t.fields for t in templates.values() if t.can_fire))
    from ddi.data.stockley import DRUG_KINDS, _normalise, load_rows
    stockley_rows = [r for r in load_rows(ROOT / "data/curated/stockleys_ch1_cyp_properties.csv") if r.entity_kind in DRUG_KINDS]
    predictor = None
    if mode == "on":
        from ddi.property_ml import expansion
        predictor = expansion.MultiPredictor(expansion.load_expansion(models))
    tmp = Path(tempfile.mkdtemp(prefix="audit-"))
    copy = tmp / "ddi.sqlite"
    shutil.copyfile(S.STORE, copy)
    svc = Services(store=Store(f"sqlite:///{copy}"), registry=None, property_predictor=predictor)
    resolve = S.build_resolver(sqlite3.connect(f"file:{copy}?mode=ro", uri=True))
    rows_in = list(csv.DictReader(S.PAIRS.open(encoding="utf-8-sig", newline="")))
    out, unresolved = [], 0

    def premise_ok(prem: dict, drugs: dict, role_drug: str) -> tuple[bool, str]:
        c, prov = prem["claim"], prem["claim"]["provenance"]
        key = drugs[role_drug]
        kind, source = prov["kind"], prov["source"]
        if kind == "predicted":
            ok = (prov.get("confidence") is not None and 0 <= prov["confidence"] <= 1 and prov.get("model_version")
                  and (models / prov["model_version"]).is_dir()
                  and (("passes-the-gate-with-screen-help" in source) or not prov["model_version"].startswith("p1-expansion")))
            return bool(ok), "predicted"
        if source.startswith("FDA"):
            fresh = properties(key, store=svc.store).claims
            return any(x.field == c["field"] and x.value == c["value"] and x.provenance.source.startswith("FDA") for x in fresh), "FDA"
        if source.startswith("Stockley"):
            # revised after the first measurement (see the report): entries are resolved to drug keys the way the
            # ingest resolved them (store.drug_for_name on the hint or entry name), not by comparing spellings
            hit = []
            for r in stockley_rows:
                if r.field != c["field"] or r.value.replace("CYP3A4", "CYP3A") != c["value"].replace("CYP3A4", "CYP3A") or not pages(r.citation):
                    continue
                d = svc.store.drug_for_name(_normalise(r.resolve_as))
                if d is not None and d.drug_key == key:
                    hit.append(r)
            return bool(hit), "Stockley"
        return False, "unknown_source"

    for row in rows_in:
        ka, ra = resolve(row["drug_a_name"])
        kb, rb = resolve(row["drug_b_name"])
        if not ka or not kb or ka == kb:
            unresolved += 1
            out.append({"monograph": row["stockley_monograph_id"], "name_a": row["drug_a_name"], "name_b": row["drug_b_name"],
                        "outcome": "unresolved", "category": "unresolved_name"})
            continue
        rep = analyse_pair(svc, svc.store.get_drug(ka), svc.store.get_drug(kb))
        doc = next((s for s in rep.sections if s.route == "documented"), None)
        rules = next((s for s in rep.sections if s.route == "rules"), None)
        documented = bool(doc and doc.tier == 1)
        has_rule = bool(rules and rules.tier is not None)
        outcome = "D" if documented and has_rule else "A" if documented else "B" if has_rule else "C"
        rec = {"monograph": row["stockley_monograph_id"], "name_a": row["drug_a_name"], "name_b": row["drug_b_name"],
               "outcome": outcome, "lithium_alias": bool(ra == "aliased" or rb == "aliased"), "claims": []}
        if documented:
            di = (doc.record or {}).get("documented_interaction") or {}
            prov = di.get("provenance") or []
            rec["claims"].append({"kind": "documented", "provenance_pass": di.get("status") == "documented"
                                  and any(p["kind"] == "retrieved" and "DDInter" in p["source"] for p in prov),
                                  "citation_pass": None, "tier": 1, "tier_pass": doc.tier == 1})
        used_findings = []
        if has_rule:
            reconciled = (rules.record or {}).get("reconciled", {}).get("claims", [])
            findings = (rules.record or {}).get("findings", [])
            for c in (c for c in reconciled if c.get("mechanism")):
                rid = next((p["source"].split(":", 1)[1] for p in c["provenance"] if p["source"].startswith("rule:")), None)
                f = next((f for f in findings if f["rule_id"] == rid and
                          [p["claim"]["provenance"] for p in f["premises"]] == c["provenance"][:len(f["premises"])]), None)
                if f is None:
                    rec["claims"].append({"kind": "rule", "provenance_pass": False, "citation_pass": False, "tier": c["tier"],
                                          "tier_pass": False, "note": "no matching finding"})
                    continue
                used_findings.append(f)
                drugs = {"perp": f["perpetrator"], "victim": f["victim"]}
                checks = [premise_ok(p, drugs, "perp" if INHIB.search(p["claim"]["field"]) else "victim") for p in f["premises"]]
                tpl = templates.get(rid)
                prov_ok = bool(tpl and tpl.can_fire and f["premises"] and all(ok for ok, _ in checks))
                cit = f.get("citation") or ""
                pg = pages(cit)
                cit_ok = bool((pg or TABLE.search(cit)) and not PLACEHOLDER.search(cit) and tpl and cit == tpl.citation
                              and all(lo <= p <= hi for p in pg))
                want = assign_tier("rule", premise_kind=f["weakest_premise_kind"], evidence_class=tpl.evidence_class if tpl else "mechanism",
                                   min_confidence=f["min_premise_confidence"])
                rec["claims"].append({"kind": "rule", "provenance_pass": prov_ok, "citation_pass": cit_ok, "tier": c["tier"],
                                      "tier_pass": bool(tpl and want == c["tier"]),
                                      "premise_sources": sorted({k for _, k in checks})})
            rec["section_tier_pass"] = bool(rec["claims"]) and rules.tier == min(c["tier"] for c in rec["claims"] if c["kind"] == "rule")
        # taxonomy
        genes_raw, cues_raw = S.tags(row)
        genes, cues = S.addressable(row)
        addressable = bool(genes or cues)
        enzymes = {p["claim"]["value"] for f in used_findings for p in f["premises"]}
        mechs = {f["mechanism"] for f in used_findings}
        rec["addressability"] = ("untagged" if not genes_raw and not cues_raw else "addressable" if addressable
                                 else "not_addressable_by_rule_base")
        tag_dec = S.tag_decision(row, [{"mechanism": f["mechanism"], "enzymes": sorted({p["claim"]["value"] for p in f["premises"]})}
                                       for f in used_findings])[0] if used_findings else ""
        rec["tag_decision"] = tag_dec
        rec["category"], rec["category_detail"] = "", ""
        recd = (rules.record or {}) if rules else {}
        eff = recd.get("rule_inputs")
        if eff is None:
            eff_props = [properties(k, store=svc.store).model_dump(mode="json") for k in (ka, kb)]
        else:
            eff_props = eff
        has_rel = [any(c["field"] in fields for c in p["claims"]) for p in eff_props]
        if outcome == "C":
            if not addressable:
                rec["category"] = "tag_cannot_express"
            elif not any(has_rel):
                rec["category"] = "no_premise"
            else:
                held = [a for a in recd.get("p1_assessments", []) if a["status"] not in
                        {"accepted", "retrieved_property", "missing_independent_substrate"}
                        and any(S.GENE_TO_VALUE[g] in a["property"] for g in genes if g in S.GENE_TO_VALUE)]
                if mode == "on" and held:
                    rec["category"] = "gate_held_back"
                    rec["category_detail"] = ";".join(sorted({a["status"] for a in held}))
                else:
                    rec["category"] = "premise_not_characterised"
        elif tag_dec == "mismatch":
            gene_bad = bool(genes) and not ({S.GENE_TO_VALUE[g] for g in genes} & enzymes)
            cue_bad = bool(cues) and not ({S.CUE_TO_MECHANISM[c] for c in cues} & mechs)
            rec["category"] = "wrong_enzyme_and_mechanism" if gene_bad and cue_bad else "wrong_enzyme" if gene_bad else "wrong_mechanism"
        out.append(rec)
    shutil.rmtree(tmp, ignore_errors=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / f"{mode}.json").write_text(json.dumps({
        "mode": mode, "code_root": str(code_root), "code_branch": git(code_root, "rev-parse", "--abbrev-ref", "HEAD"),
        "code_commit": git(code_root, "rev-parse", "HEAD"), "unresolved": unresolved, "pairs": out}, indent=1))
    print(mode, len(out), "rows", unresolved, "unresolved")


def rate(k, n):
    return {"k": k, "n": n, "rate": (k / n if n else None)}


def finish() -> dict:
    data = {m: json.loads((CACHE / f"{m}.json").read_text()) for m in ("off", "on")}
    cols = ["mode", "monograph", "name_a", "name_b", "outcome", "n_claims", "claims_provenance_pass", "claims_citation_pass",
            "claims_tier_pass", "section_tier_pass", "addressability", "tag_decision", "category", "category_detail"]
    summary = {"protocol": "docs/protocols/auditability_taxonomy.md", "x3_report_sets": "not done (Kalyan's; being redone)",
               "person_ratings": "not done", "page_content_check": "not done (needs a person with the book)", "modes": {}}
    with (RES / "auditability_pairs.csv").open("w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for m, d in data.items():
            res = [p for p in d["pairs"] if p["outcome"] != "unresolved"]
            cl = [(p, c) for p in res for c in p.get("claims", [])]
            rule = [(p, c) for p, c in cl if c["kind"] == "rule"]
            sect = [p for p in res if "section_tier_pass" in p]
            for p in d["pairs"]:
                cs = p.get("claims", [])
                w.writerow({"mode": m, "monograph": p["monograph"], "name_a": p["name_a"], "name_b": p["name_b"], "outcome": p["outcome"],
                            "n_claims": len(cs), "claims_provenance_pass": sum(c["provenance_pass"] for c in cs),
                            "claims_citation_pass": sum(bool(c["citation_pass"]) for c in cs if c["kind"] == "rule"),
                            "claims_tier_pass": sum(c["tier_pass"] for c in cs), "section_tier_pass": p.get("section_tier_pass", ""),
                            "addressability": p.get("addressability", ""), "tag_decision": p.get("tag_decision", ""),
                            "category": p.get("category", ""), "category_detail": p.get("category_detail", "")})
            cats = collections.Counter(p["category"] for p in d["pairs"] if p["category"])
            summary["modes"][m] = {
                "code_branch": d["code_branch"], "code_commit": d["code_commit"], "pairs_resolved": len(res), "unresolved_rows": d["unresolved"],
                "outcomes": dict(collections.Counter(p["outcome"] for p in res)),
                "claims_total": len(cl), "rule_claims": len(rule),
                "provenance_rate_all_claims": rate(sum(c["provenance_pass"] for _, c in cl), len(cl)),
                "provenance_rate_rule_claims": rate(sum(c["provenance_pass"] for _, c in rule), len(rule)),
                "provenance_rate_documented_claims": rate(sum(c["provenance_pass"] for _, c in cl if c["kind"] == "documented"),
                                                          sum(c["kind"] == "documented" for _, c in cl)),
                "citation_rate_rule_claims": rate(sum(bool(c["citation_pass"]) for _, c in rule), len(rule)),
                "tier_consistency_claims": rate(sum(c["tier_pass"] for _, c in cl), len(cl)),
                "tier_consistency_sections": rate(sum(p["section_tier_pass"] for p in sect), len(sect)),
                "categories": dict(cats),
                "not_checkable_with_rule_claim": sum(1 for p in res if p.get("tag_decision") == "not checkable"),
                "claims_by_premise_source": dict(collections.Counter(s for _, c in rule for s in c.get("premise_sources", []))),
                "claims_failing": [{"pair": f"{p['name_a']} + {p['name_b']}", "kind": c["kind"], "provenance": c["provenance_pass"],
                                    "citation": c["citation_pass"], "tier": c["tier_pass"]} for p, c in cl
                                   if not (c["provenance_pass"] and c["tier_pass"] and c["citation_pass"] in (True, None))]}
    (RES / "auditability_summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    return summary


def report() -> str:
    s = json.loads((RES / "auditability_summary.json").read_text())
    v1 = json.loads((RES / "auditability_summary_v1_name_match.json").read_text())
    pct = lambda r: f"{r['k']} / {r['n']} ({100 * r['rate']:.1f}%)" if r["n"] else "n/a"
    on, off = s["modes"]["on"], s["modes"]["off"]
    L = ["# Auditability rates and failure taxonomy, 813 Stockley's pairs (Job C)", "",
         "Research prototype, not for clinical use. Design: `docs/protocols/auditability_taxonomy.md` (SHA-256 "
         "`5bbfb65b4ee42bb42ac5cb32cbbd4290e0b18dd08eda7fe9087f6fa8731ba1e7`), committed before any rate was measured. Every table is "
         "generated from `results/auditability_*`. The flag-on numbers were produced by the code of branch "
         f"`{on['code_branch']}` at commit `{on['code_commit'][:7]}` (a git worktree, no code changed there); the flag-off numbers by "
         f"`{off['code_branch']}` at commit `{off['code_commit'][:7]}`. **Not done:** the three X3 report sets (Kalyan's, being redone), any "
         "person rating, and any check that a cited page says what the rule says (the book is not in the repository).", "",
         "## Rates (units: reported claims)", "",
         "| Rate | Flag off | Flag on |", "|---|---|---|",
         f"| Provenance, all claims | {pct(off['provenance_rate_all_claims'])} | {pct(on['provenance_rate_all_claims'])} |",
         f"| Provenance, documented claims | {pct(off['provenance_rate_documented_claims'])} | {pct(on['provenance_rate_documented_claims'])} |",
         f"| Provenance, rule claims | {pct(off['provenance_rate_rule_claims'])} | {pct(on['provenance_rate_rule_claims'])} |",
         f"| Citation, rule claims | {pct(off['citation_rate_rule_claims'])} | {pct(on['citation_rate_rule_claims'])} |",
         f"| Tier consistency, claims | {pct(off['tier_consistency_claims'])} | {pct(on['tier_consistency_claims'])} |",
         f"| Tier consistency, pair sections with a rule claim | {pct(off['tier_consistency_sections'])} | {pct(on['tier_consistency_sections'])} |",
         f"| Rule claims by premise source | {json.dumps(off['claims_by_premise_source'])} | {json.dumps(on['claims_by_premise_source'])} |", "",
         "Outcomes of the 813 resolved pairs (A documented only, B rules only, C no evidence, D both): "
         f"off {json.dumps(off['outcomes'])}; on {json.dumps(on['outcomes'])}.", "",
         "### Definition changed after results were seen (both versions kept)", "",
         "The first measurement matched a Stockley premise to the curated table by comparing drug-name spellings. It reported "
         f"provenance for all claims of {pct(v1['modes']['off']['provenance_rate_all_claims'])} (flag off) and "
         f"{pct(v1['modes']['on']['provenance_rate_all_claims'])} (flag on); the file is `results/auditability_summary_v1_name_match.json`. "
         "That version failed 15 rule claims. The definition was then changed to resolve each curated entry to a drug key the way the "
         "ingest did (`store.drug_for_name` on the entry's resolve name). Ten of the 15 then passed. The remaining 5 still fail because "
         "their curated entry names (Ciclosporin for the three cyclosporine pairs, Tiabendazole for caffeine with thiabendazole, "
         "Moclobemide for omeprazole with moclobemide) are not in the store's name map, and the registry lookup that the ingest used "
         "needs the network, which this job does not use. They are counted as failures; they are not shown to be wrong, only not "
         "verifiable offline.", "",
         "### Claims that fail a rate", "",
         "| Mode | Pair | Provenance | Citation | Tier |", "|---|---|---|---|---|"]
    for m, d in (("off", off), ("on", on)):
        for x in d["claims_failing"]:
            L.append(f"| {m} | {x['pair']} | {x['provenance']} | {x['citation']} | {x['tier']} |")
    cats = ["unresolved_name", "tag_cannot_express", "no_premise", "gate_held_back", "premise_not_characterised",
            "wrong_enzyme", "wrong_mechanism", "wrong_enzyme_and_mechanism"]
    L += ["", "## Failure taxonomy", "",
          "Every pair that ends in no evidence (outcome C) or in a mismatch gets exactly one category (first rule that applies, in the "
          "protocol's order). 'Unresolved name' rows are outside the 813.", "",
          "| Category | Flag off | Flag on |", "|---|---|---|"]
    for c in cats:
        L.append(f"| {c} | {off['categories'].get(c, 0)} | {on['categories'].get(c, 0)} |")
    L.append(f"| total no-evidence pairs in the 813 (outcome C) | {off['outcomes'].get('C', 0)} | {on['outcomes'].get('C', 0)} |")
    L += ["", f"Rule claims that the tags cannot judge ('not checkable'): off {off['not_checkable_with_rule_claim']}, on "
          f"{on['not_checkable_with_rule_claim']} (information only, not failures). 'Gate held back' is zero with the flag off by "
          "construction.", "",
          "## What this shows", "",
          "* Citations and tiers are consistent for every reported claim in both modes. That is what the code path should guarantee; the "
          "rates check it. They do not show that a page says what the rule says.",
          "* The only provenance failures are the five rule claims above, all with one cause: a curated Stockley entry whose spelling the "
          "store cannot resolve offline. That is a checker limitation, not a finding that a premise is wrong.",
          "* Most no-evidence pairs are ones whose Stockley tags the rule base cannot express at all ('tag cannot express'); missing "
          "premises explain few, and the gate explains three (flag on). With the flag on, four pairs leave 'tag cannot express' because a "
          "rule now fires on them (none of the four has a tag the rules can judge, see 'not checkable'), and three pairs are re-labelled "
          "from 'premise not characterised' to 'gate held back'.",
          "* Predicted premises add 4 rule claims in flag-on mode, all tier 3 with the label 'passes the gate with screen help'.", "",
          "## Not done", "",
          "* The three X3 report sets (Kalyan's, being redone).",
          "* Any person rating, and any check of cited page content against the book.",
          "* The accuracy of the Stockley tags themselves (used as given).",
          "* Everything is for these 813 pairs; flag-on results are screen-driven for the expansion isoforms and carry the label "
          "'passes the gate with screen help'."]
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cmd", choices=["run", "finish", "report"])
    ap.add_argument("--mode", choices=["off", "on"])
    ap.add_argument("--code-root", type=Path, default=ROOT)
    ap.add_argument("--models", type=Path, default=ROOT / "models")
    a = ap.parse_args()
    if a.cmd == "run":
        run(a.mode, a.code_root.resolve(), a.models.resolve())
    elif a.cmd == "report":
        (ROOT / "docs/reports/auditability_taxonomy.md").write_text(report())
    else:
        print(json.dumps({m: {k: v for k, v in d.items() if k in ("provenance_rate_all_claims", "citation_rate_rule_claims", "tier_consistency_claims", "categories")}
                          for m, d in finish()["modes"].items()}, indent=1))


if __name__ == "__main__":
    main()
