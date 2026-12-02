"""Run the engine on the 882 Stockley's validation pairs and tabulate what it returns.

Outcomes are kept separate and never merged into one agreement number:
  A  documented only      the store has a tier-1 record, no rules finding
  D  documented + rules   a tier-1 record and a rules finding
  B  rules, no record     a rules finding on a pair the store does not document
  C  no evidence          neither
Pairs whose tags the active rule base cannot express are counted separately, not
as misses. P1 (the property predictor) is off, so every premise is retrieved.

Safety: data/ddi.sqlite is copied to a temporary file and only the copy is opened.
Nothing under models/, splits/ or committed results is read for writing.

Tags (genes_named, mechanism_cues) were derived automatically from the book text,
so a seeded sample of rules-finding pairs is written for checking by hand.

Intervals: clustered bootstrap over DRUGS. Each pair is weighted by the product of
its two drugs' multiplicities (as ddi.evalh.metrics.clustered_bootstrap does) and a
proportion is sum(w*numerator)/sum(w*denominator); 1,000 resamples, seed 0, 95%
percentile.

The repo is public and DDInter, DrugBank and Stockley's are licensed. --out holds only
drug names, monograph id, page citation, outcome code, route, tier, rule id,
mechanism, enzyme matched, tag match result and premise source labels, plus aggregate counts. Heading text and the derived tags go
to --full-out, which must be outside the repo and is never committed.

Usage:
    python scripts/stockley_validation.py --out results/stockley-validation \
        --full-out ~/stockley-validation-local
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import random
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PAIRS = ROOT / "ddi_data_package" / "stockley_validation_pairs.csv"
STORE = ROOT / "data" / "ddi.sqlite"
ALIASES = {"lithium cation": "lithium carbonate"}      # the cation is the active part
N_BOOT, SEED, SAMPLE_N = 1000, 0, 30

GENE_TO_VALUE = {            # tag gene -> the engine's enzyme / transporter vocabulary
    "CYP1A2": "CYP1A2", "CYP2B6": "CYP2B6", "CYP2C8": "CYP2C8", "CYP2C9": "CYP2C9",
    "CYP2C19": "CYP2C19", "CYP2D6": "CYP2D6", "CYP3A4": "CYP3A", "CYP3A5": "CYP3A",
    "CYP3A7": "CYP3A", "ABCB1": "P-gp", "ABCG2": "BCRP", "SLCO1B1": "OATP1B1",
    "SLCO1B3": "OATP1B3", "SLC22A6": "OAT1", "SLC22A8": "OAT3", "SLC22A2": "OCT2",
    "SLC47A1": "MATE1", "SLC47A2": "MATE2-K"}
CUE_TO_MECHANISM = {"enzyme_inhibition": "cyp_inhibition", "enzyme_induction": "cyp_induction"}


def tags(row):
    genes = [g for g in row["genes_named"].split(";") if g]
    cues = [c for c in row["mechanism_cues"].split(";") if c]
    return genes, cues


def addressable(row):
    """Tags the three active rules (R-004, R-007, R-008) could express."""
    genes, cues = tags(row)
    return [g for g in genes if g in GENE_TO_VALUE], [c for c in cues if c in CUE_TO_MECHANISM]


def build_resolver(db):
    from ddi.data.registry import normalise
    syn = collections.defaultdict(set)
    for name, key in db.execute("select name_norm, drug_key from drug_synonyms"):
        syn[name].add(key)
    drugs = {r[0]: r for r in db.execute(
        "select drug_key, canonical_name, identity_status from drugs")}
    for key, r in drugs.items():
        syn[normalise(r[1])].add(key)

    def resolve(name):
        """(key, reason). A key only for one verified drug."""
        name_n = normalise(name)
        aliased = ALIASES.get(name_n)
        keys = syn.get(normalise(aliased) if aliased else name_n, set())
        if not keys:
            return None, "name not in store"
        if len(keys) > 1:
            return None, "several keys for the name"
        key = next(iter(keys))
        status = drugs[key][2]
        return (key, "aliased") if aliased and status == "verified" else \
            (key, "") if status == "verified" else (None, f"identity {status}")
    return resolve


def run_engine(svc, a, b):
    from ddi.cli import analyse_pair
    rep = analyse_pair(svc, svc.store.get_drug(a), svc.store.get_drug(b))
    doc = next((s for s in rep.sections if s.route == "documented"), None)
    rules = next((s for s in rep.sections if s.route == "rules"), None)
    documented = bool(doc and doc.tier == 1)
    has_rule = bool(rules and rules.tier is not None)
    findings = []
    if has_rule:
        for f in (rules.record or {}).get("findings", []):
            premises = f["premises"]
            findings.append(dict(
                rule_id=f["rule_id"], mechanism=f["mechanism"],
                enzymes=sorted({p["claim"]["value"] for p in premises}),
                fields=sorted({p["claim"]["field"] for p in premises}),
                sources=sorted({p["claim"]["provenance"]["source"].split(":")[0] for p in premises}),
                needs_review=any(p["claim"].get("needs_review") for p in premises)))
        claims = [c for c in (rules.record["reconciled"]["claims"]) if c.get("mechanism")]
        rule_ids = {next((p["source"].split(":", 1)[1] for p in c["provenance"]
                          if p["source"].startswith("rule:")), None) for c in claims}
        findings = [f for f in findings if f["rule_id"] in rule_ids]
        framing = sorted({c.get("framing") or "" for c in claims})
        tier = rules.tier
    else:
        framing, tier = [], None
    return documented, has_rule, tier, findings, framing


def tag_decision(row, findings):
    """match / mismatch / not checkable, from the engine's reported findings."""
    genes, cues = addressable(row)
    if not genes and not cues:
        return "not checkable", "no tag the active rules can express"
    mechanisms = {f["mechanism"] for f in findings}
    enzymes = {e for f in findings for e in f["enzymes"]}
    problems = []
    if cues:
        wanted = {CUE_TO_MECHANISM[c] for c in cues}
        if not wanted & mechanisms:
            problems.append(f"mechanism {sorted(mechanisms)} vs cue {sorted(wanted)}")
    if genes:
        wanted = {GENE_TO_VALUE[g] for g in genes}
        if not wanted & enzymes:
            problems.append(f"enzyme {sorted(enzymes)} vs gene {sorted(wanted)}")
    return ("mismatch", "; ".join(problems)) if problems else ("match", "")


def boot(items, n_boot=N_BOOT, seed=SEED):
    """items: (drug_a, drug_b, numerator 0/1, denominator 0/1). Ratio and interval."""
    if not items:
        return None
    drugs = sorted({d for a, b, _, _ in items for d in (a, b)})
    idx = {d: i for i, d in enumerate(drugs)}
    a = np.array([idx[x[0]] for x in items])
    b = np.array([idx[x[1]] for x in items])
    num = np.array([x[2] for x in items], float)
    den = np.array([x[3] for x in items], float)
    point = num.sum() / den.sum() if den.sum() else float("nan")
    rng = np.random.default_rng(seed)
    stats = []
    for _ in range(n_boot):
        mult = np.bincount(rng.integers(0, len(drugs), len(drugs)), minlength=len(drugs))
        w = mult[a] * mult[b]
        d = (w * den).sum()
        if d > 0:
            stats.append((w * num).sum() / d)
    lo, hi = (np.quantile(stats, [0.025, 0.975]) if len(stats) > n_boot // 4 else (float("nan"),) * 2)
    return dict(n=int(den.sum()), k=int(num.sum()), p=float(point), lo=float(lo), hi=float(hi))


def summarise(rows, label):
    """All tables for one pair set. rows are the per-pair result dicts."""
    out = dict(set=label, pairs=len(rows), drugs=len({d for r in rows for d in (r["a"], r["b"])}))
    item = lambda r, num, den=1: (r["a"], r["b"], int(num), int(den))
    out["outcome"] = {}
    for name, test in (("A_documented_only", lambda r: r["documented"] and not r["has_rule"]),
                       ("D_documented_and_rules", lambda r: r["documented"] and r["has_rule"]),
                       ("B_rules_no_record", lambda r: not r["documented"] and r["has_rule"]),
                       ("C_no_evidence", lambda r: not r["documented"] and not r["has_rule"])):
        out["outcome"][name] = boot([item(r, test(r)) for r in rows])
    out["documented_total"] = boot([item(r, r["documented"]) for r in rows])
    out["any_rules_finding"] = boot([item(r, r["has_rule"]) for r in rows])
    rule_rows = [r for r in rows if r["has_rule"]]
    out["rules_pairs_premise_sources"] = dict(collections.Counter(
        "fda_only" if all(set(f["sources"]) <= {"FDA"} for f in r["findings"]) else "any_stockley2010"
        for r in rule_rows))
    cats = collections.Counter(r["tag_decision"] for r in rule_rows)
    out["rules_pairs_tag_decision"] = dict(cats)
    out["tag_match_among_checkable"] = boot(
        [item(r, r["tag_decision"] == "match", r["tag_decision"] != "not checkable") for r in rule_rows])
    out["tag_match_among_checkable_fda_only"] = boot(
        [item(r, r["tag_decision"] == "match", r["tag_decision"] != "not checkable")
         for r in rule_rows if all(set(f["sources"]) <= {"FDA"} for f in r["findings"])])
    # Pairs the rule base cannot address, counted separately from misses.
    out["tag_addressability"] = dict(collections.Counter(r["addressability"] for r in rows))
    no_record = [r for r in rows if not r["documented"]]
    out["headline_no_record"] = dict(
        pairs=len(no_record),
        with_rules_finding=boot([item(r, r["has_rule"]) for r in no_record]),
        tag_match_among_checkable=boot(
            [item(r, r["tag_decision"] == "match", r["tag_decision"] != "not checkable")
             for r in no_record if r["has_rule"]]),
        rules_finding_not_checkable=sum(1 for r in no_record if r["has_rule"] and
                                        r["tag_decision"] == "not checkable"),
        no_record_by_addressability=dict(collections.Counter(r["addressability"] for r in no_record)))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--full-out", required=True, type=Path,
                        help="outside the repo: headings, tags and tag decisions")
    args = parser.parse_args()
    out = ROOT / args.out
    full = args.full_out.expanduser().resolve()
    if out.exists() or full.exists():
        raise FileExistsError(out if out.exists() else full)
    if ROOT in full.parents or full == ROOT:
        raise SystemExit("--full-out must be outside the repository")

    tmp = Path(tempfile.mkdtemp(prefix="stockley-val-"))
    copy = tmp / "ddi.sqlite"
    shutil.copyfile(STORE, copy)                       # only the copy is opened
    try:
        from ddi.cli import Services
        from ddi.data.store import Store
        svc = Services(store=Store(f"sqlite:///{copy}"), registry=None, property_predictor=None)
        db = sqlite3.connect(f"file:{copy}?mode=ro", uri=True)
        resolve = build_resolver(db)
        rows_in = list(csv.DictReader(PAIRS.open(encoding="utf-8-sig", newline="")))

        results, unresolved = [], []
        for row in rows_in:
            ka, ra = resolve(row["drug_a_name"])
            kb, rb = resolve(row["drug_b_name"])
            if not ka or not kb or ka == kb:
                why = [f"{n}: {r}" for n, k, r in ((row["drug_a_name"], ka, ra), (row["drug_b_name"], kb, rb))
                       if not k]
                unresolved.append(dict(monograph=row["stockley_monograph_id"], drug_a=row["drug_a_name"],
                                       drug_b=row["drug_b_name"], reason="; ".join(why) or "same drug twice"))
                continue
            documented, has_rule, tier, findings, framing = run_engine(svc, ka, kb)
            genes, cues = addressable(row)
            raw_genes, raw_cues = tags(row)
            decision, detail = tag_decision(row, findings) if has_rule else ("", "")
            results.append(dict(
                monograph=row["stockley_monograph_id"], page=row["citation"], heading=row["heading_as_printed"],
                a=ka, b=kb, name_a=row["drug_a_name"], name_b=row["drug_b_name"],
                lithium_alias=bool(ra == "aliased" or rb == "aliased"),
                documented=documented, has_rule=has_rule, tier=tier, findings=findings, framing=framing,
                genes_named=";".join(raw_genes), mechanism_cues=";".join(raw_cues),
                addressability=("untagged" if not raw_genes and not raw_cues else
                                "addressable" if genes or cues else "not_addressable_by_rule_base"),
                tag_decision=decision, tag_detail=detail,
                outcome=("D" if documented and has_rule else "A" if documented else
                         "B" if has_rule else "C")))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    strict = [r for r in results if not r["lithium_alias"]]
    summaries = [summarise(strict, "without_lithium_alias"), summarise(results, "with_lithium_alias")]

    out.mkdir(parents=True)
    full.mkdir(parents=True)
    ids = lambda r, k: ";".join(sorted({x for f in r["findings"] for x in (f[k] if isinstance(f[k], list) else [f[k]])}))
    reduced = ["name_a", "name_b", "monograph", "page", "outcome", "documented_tier", "rules_tier",
               "rule_ids", "mechanisms", "enzymes", "tag_match_result", "premise_sources", "lithium_alias"]
    with (out / "pairs.csv").open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=reduced)
        w.writeheader()
        for r in results:
            w.writerow(dict(name_a=r["name_a"], name_b=r["name_b"], monograph=r["monograph"], page=r["page"],
                            outcome=r["outcome"], documented_tier=1 if r["documented"] else "",
                            rules_tier=r["tier"] if r["has_rule"] else "", rule_ids=ids(r, "rule_id"),
                            mechanisms=ids(r, "mechanism"), enzymes=ids(r, "enzymes"),
                            tag_match_result=r["tag_decision"], premise_sources=ids(r, "sources"),
                            lithium_alias=r["lithium_alias"]))
    full_cols = ["monograph", "page", "heading", "name_a", "name_b", "outcome", "lithium_alias",
                 "genes_named", "mechanism_cues", "addressability", "tag_decision", "tag_detail",
                 "rule_ids", "mechanisms", "enzymes", "premise_sources", "framing"]
    with (full / "pairs_full.csv").open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=full_cols)
        w.writeheader()
        for r in results:
            w.writerow(dict({k: r.get(k) for k in full_cols}, rule_ids=ids(r, "rule_id"),
                            mechanisms=ids(r, "mechanism"), enzymes=ids(r, "enzymes"),
                            premise_sources=ids(r, "sources"), framing="|".join(r["framing"])))
    with (out / "unresolved_pairs.csv").open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=["monograph", "drug_a", "drug_b", "reason"])
        w.writeheader()
        w.writerows(unresolved)

    rule_rows = sorted([r for r in results if r["has_rule"]], key=lambda r: r["monograph"])
    sample = random.Random(SEED).sample(rule_rows, min(SAMPLE_N, len(rule_rows)))
    with (out / "tag_sample_seed0.csv").open("w", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        w.writerow(["monograph", "page", "name_a", "name_b", "engine_rule_ids", "engine_mechanisms",
                    "engine_enzymes", "tag_match_result", "premise_sources",
                    "hand_check_tag_correct (y/n)", "notes"])
        for r in sample:
            w.writerow([r["monograph"], r["page"], r["name_a"], r["name_b"], ids(r, "rule_id"),
                        ids(r, "mechanism"), ids(r, "enzymes"), r["tag_decision"], ids(r, "sources"), "", ""])
    with (full / "tag_sample_seed0_full.csv").open("w", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        w.writerow(["monograph", "page", "heading", "name_a", "name_b", "genes_named", "mechanism_cues",
                    "engine_rule_ids", "engine_mechanisms", "engine_enzymes", "premise_sources",
                    "outcome", "automatic_decision", "automatic_detail",
                    "hand_check_tag_correct (y/n)", "notes"])
        for r in sample:
            w.writerow([r["monograph"], r["page"], r["heading"], r["name_a"], r["name_b"], r["genes_named"],
                        r["mechanism_cues"], ids(r, "rule_id"), ids(r, "mechanism"), ids(r, "enzymes"),
                        ids(r, "sources"), r["outcome"], r["tag_decision"], r["tag_detail"], "", ""])

    (out / "summary.json").write_text(json.dumps(dict(
        settings=dict(n_boot=N_BOOT, seed=SEED, aliases=ALIASES, p1="off", sample_n=SAMPLE_N,
                      store="copy of data/ddi.sqlite", pairs_file=str(PAIRS.relative_to(ROOT)),
                      csv_rows=len(rows_in), resolved=len(results), unresolved=len(unresolved)),
        summaries=summaries), indent=2), encoding="utf-8")
    print(f"Wrote {out}: {len(results)} resolved, {len(unresolved)} unresolved")


if __name__ == "__main__":
    main()
