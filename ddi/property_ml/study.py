"""Measure how missing-premise inference changes reach on a named local snapshot."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, select
from typer.testing import CliRunner

from ddi import cli, phrases
from ddi.data import store as S
from ddi.data.properties import properties
from ddi.data.registry import default_registry
from ddi.reasoning.engine import fire
from ddi.report.sections import _templates


def read_only_store(path: Path) -> S.Store:
    if not path.is_file():
        raise FileNotFoundError(f"SQLite snapshot is missing at {path}")
    uri = path.resolve().as_uri() + "?mode=ro"
    store = object.__new__(S.Store)
    store.engine = create_engine("sqlite://", creator=lambda: sqlite3.connect(uri, uri=True))
    return store


def invoke_check(store, names, predictor=None, *, as_json=True):
    services = cli.Services(store, default_registry(), property_predictor=predictor)
    args = ["check", *(["--json"] if as_json else []), "--", *names]
    with patch.object(cli, "services_factory", return_value=services):
        return CliRunner().invoke(cli.app, args, catch_exceptions=False)


def run_check(store, names, predictor=None, *, as_json=True):
    result = invoke_check(store, names, predictor, as_json=as_json)
    if result.exit_code:
        raise RuntimeError(f"ddi check returned {result.exit_code}: {result.output}")
    return json.loads(result.stdout) if as_json else result.stdout


def route(pair, name):
    return next(section for section in pair["sections"] if section["route"] == name)


def check_case(store, names, predictor, expected):
    data = run_check(store, names, predictor)
    pair = data["pairs"][0]
    rules = route(pair, "rules")
    lookup = route(pair, "documented")
    claims = (rules["record"].get("reconciled") or {}).get("claims", [])
    findings = rules["record"].get("findings", [])
    if expected == "tier1":
        assert lookup["tier"] == 1 and lookup["record"]["documented_interaction"]["status"] == "documented"
    elif expected in {"tier2", "tier3"}:
        wanted = int(expected[-1])
        assert lookup["tier"] is None and any(c["tier"] == wanted for c in claims)
        if wanted == 3:
            baseline = route(run_check(store, names)["pairs"][0], "rules")
            assert baseline["tier"] is None, "Tier 3 case must extend baseline"
            assert any(f["rule_id"] == "R-007" and f["weakest_premise_kind"] == "predicted"
                       for f in findings)
    elif expected == "abstention":
        assert lookup["tier"] is None and rules["tier"] is None
        assert rules["record"].get("p1_assessments")
        assert any(item["status"] in {"outside_domain", "below_threshold", "no_structure"}
                   for item in rules["record"]["p1_assessments"])
    text = run_check(store, names, predictor, as_json=False)
    phrases.assert_no_forbidden(text)
    return {"names": names, "category": expected, "lookup": lookup["record"]["documented_interaction"],
            "claims": claims, "findings": findings, "p1": rules["record"].get("p1_assessments", []),
            "text": text}


def load_study(store):
    with store.engine.connect() as conn:
        keys = conn.execute(select(S.drugs.c.drug_key).where(
            S.drugs.c.identity_status == "verified", S.drugs.c.modality != "mixture")).scalars().all()
        columns = (S.documented_interactions.c.drug_key_a, S.documented_interactions.c.drug_key_b,
                   S.documented_interactions.c.status, S.documented_interactions.c.mechanism_text)
        docs = {(a, b): (status, mech) for a, b, status, mech in conn.execute(select(*columns))
                if status in {"documented", "partial"}}
        graph = set(conn.execute(select(S.source_drugs.c.drug_key).where(
            S.source_drugs.c.source == "DDInter2")).scalars())
    drugs = {k: store.get_drug(k) for k in sorted(keys)}
    return drugs, {k: properties(k, store=store) for k in drugs}, docs, graph


def demo_and_coverage(path: Path, predictor):
    store = read_only_store(path)
    drugs, props, docs, graph = load_study(store)
    print(f"Loaded {len(drugs)} verified individual drugs from {path.name}", flush=True)
    substrates = {k for k, p in props.items() if predictor.independent_substrate(p)}
    retrieved = {k for k, p in props.items() if predictor.retrieved_inhibitor(p)}
    missing = set(drugs) - retrieved
    assessments = {p["drug_key"]: p for p in predictor.assess([drugs[k] for k in sorted(missing)], store)}
    claims = {k: c for k, a in assessments.items() if (c := predictor.claim(a)) is not None}
    print(f"Scored missing inhibitor properties: {len(assessments)}, accepted: {len(claims)}", flush=True)
    enriched = {k: props[k].model_copy(update={"claims": [*props[k].claims, c]})
                for k, c in claims.items()}
    pairs = {tuple(sorted((a, b))) for a in missing for b in substrates if a != b}
    templates = [t for t in _templates() if t.can_fire]
    counts = {k: Counter() for k in ("DDInter covers both", "DDInter coverage incomplete")}
    reference = Counter()
    tier2, tier3, silent = [], [], []
    for a, b in sorted(pairs):
        key = a, b
        documented = docs.get(key)
        direction_a, direction_b = a in enriched and b in substrates, b in enriched and a in substrates
        scope = "DDInter covers both" if a in graph and b in graph else "DDInter coverage incomplete"
        counter = counts[scope]
        base = fire(props[a], props[b], templates=templates) if props[a].claims and props[b].claims else []
        if documented is None:
            counter["candidate_pairs"] += 1
            counter["retrieved_rules_supported"] += bool(base)
        if direction_a or direction_b:
            changed = fire(enriched[a] if direction_a else props[a],
                           enriched[b] if direction_b else props[b], templates=templates)
        else:
            changed = base
        added = [f for f in changed if f.weakest_premise_kind == "predicted"]
        if documented is not None:
            if documented[0] == "documented":
                reference["eligible_records"] += 1
                action = "metabolism" in (documented[1] or "").lower()
                reference["metabolism_all"] += action
                if added and not base:
                    reference["new_p1_hypotheses_if_record_held_back"] += 1
                    reference["metabolism_among_new_p1_hypotheses"] += action
            continue
        counter["with_p1_rules_supported"] += bool(changed)
        counter["pairs_with_p1_direction"] += bool(added)
        counter["newly_supported"] += bool(changed) and not base
        if scope != "DDInter covers both":
            continue
        names = [drugs[a].canonical_name, drugs[b].canonical_name]
        if base and not added:
            tier2.append(names)
        if added and not base:
            f = added[0]
            tier3.append((assessments[f.perpetrator]["probability"], names))
        if not changed:
            any_abstain = any(assessments[k]["status"] in {"outside_domain", "below_threshold", "no_structure"}
                              for k, partner in ((a, b), (b, a)) if k in assessments and partner in substrates)
            if any_abstain:
                silent.append(names)
    print("Reach computed across the candidate universe", flush=True)
    evaluation = {k: dict(v) for k, v in counts.items()}
    inventory = Counter(p["status"] for p in assessments.values())
    coverage = {"snapshot": str(path), "snapshot_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "model_version": predictor.artifact["version"], "verified_individual_drugs": len(drugs),
        "retrieved_cyp3a_inhibitor": len(retrieved), "independent_fda_substrate": len(substrates),
        "missing_cyp3a_inhibitor": len(missing), "eligible_for_similarity": len(missing)
            - inventory["seen_in_curated_export"] - inventory["no_structure"],
        "scored_in_domain": sum(a["in_domain"] is True for a in assessments.values()),
        "live_status": dict(inventory), "hypothesis_perpetrators": len(claims),
        "withheld_or_abstained": len(missing) - len(claims), "undocumented_candidate_pairs": evaluation,
        "ddinter_action_cross_check": dict(reference)}
    tier2_preferred = ["darunavir", "posaconazole"]
    # Verify the preferred example in the actual store. It can be outside the
    # coverage denominator if neither drug is missing an inhibitor property.
    try:
        tier2_case = check_case(store, tier2_preferred, predictor, "tier2")
    except (AssertionError, RuntimeError):
        tier2_case = check_case(store, tier2[0], predictor, "tier2")
    cases = [check_case(store, ["warfarin", "fluconazole"], predictor, "tier1"), tier2_case]
    if tier3:
        cases.append(check_case(store, max(tier3)[1], predictor, "tier3"))
    if silent:
        cases.append(check_case(store, silent[0], predictor, "abstention"))
    regimen = list(dict.fromkeys(n for c in cases[:3] for n in c["names"]))
    regimen_result = run_check(store, regimen, predictor)
    assert regimen_result["pairs_analysed"] == len(regimen) * (len(regimen) - 1) // 2
    multi = [{"names": p["names"], "lookup_tier": route(p, "documented")["tier"],
              "rule_tiers": sorted({c["tier"] for c in
                 ((route(p, "rules")["record"].get("reconciled") or {}).get("claims", []))})}
             for p in regimen_result["pairs"]]
    return coverage, {"snapshot": str(path), "snapshot_sha256": coverage["snapshot_sha256"],
                      "model_version": coverage["model_version"], "cases": cases,
                      "regimen": regimen, "pair_count": len(multi), "regimen_pairs": multi}
