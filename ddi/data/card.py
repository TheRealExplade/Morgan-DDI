"""Dataset card: every number computed from the store, never typed in.

    python -m ddi.data.card            # -> reports/dataset_card.md + .json
    ddi card                           # same numbers, printed

Counts, label support, and — per label (``ddi.data.labels``) — positives,
base rate and degree distribution. "Featurisable" means a verified small
molecule with a structure: the universe the structure-based models can see.
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from collections import Counter
from itertools import chain
from pathlib import Path

from sqlalchemy import func, select

from ddi.data import store as S
from ddi.data.chem.features import REPRESENTATION_VERSION
from ddi.data.labels import LABELS, PRIMARY, is_positive
from ddi.data.store import Store, default_store

REPORTS = Path("reports")
_STANDARD_LEVELS = ("Major", "Moderate", "Minor", "Unknown")


def _degree_summary(deg: list[int]) -> dict:
    if not deg:
        return {"drugs": 0}
    s = sorted(deg)

    def q(p: float) -> int:
        return s[min(len(s) - 1, int(p * len(s)))]

    return {"drugs": len(s), "min": s[0], "median": statistics.median(s),
            "mean": round(statistics.fmean(s), 2), "p90": q(0.90), "p99": q(0.99),
            "max": s[-1]}


def _log2_hist(deg: list[int]) -> list[tuple[str, int]]:
    """Degree histogram in power-of-two bins: [1], [2,3], [4,7], ..."""
    bins: Counter = Counter()
    for d in deg:
        if d > 0:
            bins[int(math.log2(d))] += 1
    out = []
    for k in range(max(bins) + 1 if bins else 0):
        lo, hi = 2 ** k, 2 ** (k + 1) - 1
        out.append((f"{lo}" if lo == hi else f"{lo}-{hi}", bins.get(k, 0)))
    return out


def _actions(text: str | None) -> list[str]:
    if not text or not text.startswith("DDInter actions:"):
        return []
    return [a.strip() for a in text.removeprefix("DDInter actions:").split(",") if a.strip()]


def _label_block(label: str, docs: list, universe: set[str], name: dict,
                 universe_definition: str, wider: set[str] | None = None) -> dict:
    """Positives, exclusions, base rate and degree for one label over one drug
    universe.

    THE DENOMINATOR, spelled out because it is a headline number:

        base_rate = positives / (C(|universe|, 2) − excluded)

    ``universe`` is stated by ``universe_definition``, never implied. Pairs
    recorded but not positive under this label (Minor/Unknown-only, under
    ``label_major``) are subtracted from the denominator: they are NOT
    positives and NOT eligible negatives, so they leave the negative pool
    too. ``base_rate_wider`` repeats the computation over a wider drug set
    (every structured drug, including those in no record at all), so the two
    denominators can be compared rather than guessed at.
    """
    pos = [p for p in docs if is_positive(label, p.status, p.severity_text)]
    excluded = len(docs) - len(pos)
    deg: Counter = Counter({k: 0 for k in universe})
    deg.update(chain.from_iterable((p.drug_key_a, p.drug_key_b) for p in pos))
    n = len(universe)
    possible = n * (n - 1) // 2
    eligible = possible - excluded
    nonzero = [d for d in deg.values() if d > 0]
    out = {
        "universe_definition": universe_definition,
        "denominator_formula": "positives / (C(drugs, 2) - excluded_recorded_not_positive)",
        "drugs": n, "positives": len(pos), "excluded_recorded_not_positive": excluded,
        "excluded_pairs_go": ("neither positive nor negative: removed from the denominator "
                              "and never sampled as a negative (E2)"),
        "possible_pairs": possible, "eligible_pairs": eligible,
        "base_rate": round(len(pos) / eligible, 6) if eligible else None,
        "drugs_with_zero_degree": n - len(nonzero),
        "degree": _degree_summary(nonzero),
        "degree_hist": _log2_hist(nonzero),
        "top_degree": [(name.get(k, k), d) for k, d in deg.most_common(10)],
    }
    if wider is not None:
        nw = len(wider)
        ew = nw * (nw - 1) // 2 - excluded
        out["base_rate_wider_denominator"] = {
            "universe_definition": ("every structured drug in the store, including drugs "
                                    "appearing in no documented record"),
            "drugs": nw, "possible_pairs": nw * (nw - 1) // 2, "eligible_pairs": ew,
            "base_rate": round(len(pos) / ew, 6) if ew else None}
    return out


# Accepted gaps in the characterised universe: drugs that matter to the
# project but carry no D3 claim, with the reason. The claim count is
# recomputed every run, so a gap that closes shows as closed.
KNOWN_GAPS = (
    ("apixaban",
     "Not in the FDA DDI tables. Its CYP3A / P-gp substrate status is stated in the "
     "Eliquis label, and extracting properties from label prose is a different problem "
     "from parsing the FDA tables; label parsing is out of scope. Accepted gap "
     "(2026-11-21)."),
)


def _properties_block(store: Store, docs: list, universe: set[str],
                      featurisable: set[str]) -> dict:
    """D3 coverage: what the retrieved properties actually reach.

    ``pairs_both_endpoints`` counts DOCUMENTED pairs whose two drugs are both
    characterised: Path A, where R2 can corroborate an existing record. It is
    NOT Path B — Path B is undocumented pairs of characterised drugs, counted
    by ``make reach`` (reports/r2_reach.md). The 2026-11-21 card called this
    number "Path B"; that label was wrong (DECISIONS.md).
    Every "none" here means NO RECORD FOUND (invariant 2)."""
    from ddi.data.properties import (EVIDENCE_FAMILIES, FIELD_FAMILIES, label_tables,
                                     stored_claims)
    flat = stored_claims(store)
    with store.engine.connect() as c:
        cov = c.execute(select(S.property_coverage.c.field, S.property_coverage.c.coverage,
                               S.property_coverage.c.drug_key)).all()
    # "Characterised" is the METABOLIC population, whatever else is ingested:
    # every Path A / reach figure is quoted on it (ddi.reasoning.reach).
    metabolic = EVIDENCE_FAMILIES["metabolic"]
    have = {k for k, c in flat if c.field in metabolic and c.provenance.kind == "retrieved"}
    pd_have = {k for k, c in flat if c.field in EVIDENCE_FAMILIES["pharmacodynamic"]
               and c.provenance.kind == "retrieved"}
    in_graph = have & universe
    both = sum(1 for p in docs if p.drug_key_a in have and p.drug_key_b in have)
    one = sum(1 for p in docs
              if (p.drug_key_a in have) + (p.drug_key_b in have) == 1)
    return {
        "claims": len(flat),
        "claims_by_field": dict(Counter(c.field for _, c in flat).most_common()),
        # RxClass claims name their class in the source; group them as one source.
        "claims_by_source": dict(Counter(
            "RxClass" if c.provenance.source.startswith("RxClass:")
            else c.provenance.source.split(":T")[0] for _, c in flat).most_common()),
        "drugs_with_any_claim": len({k for k, _ in flat}),
        "drugs_characterised_metabolic": len(have),
        "drugs_characterised_pharmacodynamic": len(pd_have),
        "coverage_by_family": {f: dict(Counter(
            r.coverage for r in cov if r.field == f) or {"none": 0})
            for f in FIELD_FAMILIES},
        "reach": {
            "graph_drugs": len(universe),
            "graph_drugs_with_properties": len(in_graph),
            "graph_drugs_featurisable_with_properties": len(in_graph & featurisable),
            "documented_pairs": len(docs),
            "pairs_both_endpoints": both,
            "pairs_one_endpoint": one,
            "pairs_neither_endpoint": len(docs) - both - one,
        },
        "label_support": label_tables(flat),
        "known_gaps": _known_gaps(store, flat),
    }


def _known_gaps(store: Store, flat) -> list[dict]:
    """Each accepted gap is a METABOLIC gap (no CYP/transporter properties), so it
    counts metabolic claims only: a pharmacodynamic flag on the drug does not
    close it, and must not make it look closed."""
    from ddi.data.properties import EVIDENCE_FAMILIES
    from ddi.data.registry import normalise
    metabolic = EVIDENCE_FAMILIES["metabolic"]
    out = []
    for name, reason in KNOWN_GAPS:
        d = store.drug_for_name(normalise(name))
        mine = [c for k, c in flat if d is not None and k == d.drug_key]
        out.append({"drug": name, "in_store": d is not None,
                    "claims_now": sum(1 for c in mine if c.field in metabolic),
                    "other_family_claims_now": sum(1 for c in mine if c.field not in metabolic),
                    "reason": reason})
    return out


def build_card(store: Store | None = None) -> dict:
    store = store or default_store()
    with store.engine.connect() as c:
        drows = c.execute(select(S.drugs.c.drug_key, S.drugs.c.canonical_name,
                                 S.drugs.c.modality, S.drugs.c.identity_status,
                                 S.drugs.c.structure_status, S.drugs.c.smiles_std)).all()
        prows = c.execute(select(S.documented_interactions.c.drug_key_a,
                                 S.documented_interactions.c.drug_key_b,
                                 S.documented_interactions.c.status,
                                 S.documented_interactions.c.severity_text,
                                 S.documented_interactions.c.mechanism_text)).all()
        covered = Counter(c.execute(select(S.source_drugs.c.source)).scalars())
        n_fp = c.execute(select(func.count()).select_from(S.fingerprints).where(
            S.fingerprints.c.standardizer_version == REPRESENTATION_VERSION)).scalar_one()

    name = {r.drug_key: r.canonical_name for r in drows}
    featurisable = {r.drug_key for r in drows
                    if r.identity_status == "verified" and r.modality == "small_molecule"
                    and r.structure_status == "available" and r.smiles_std}
    docs = [p for p in prows if p.status == "documented"]

    # One universe for both labels: drugs with at least one record of any kind.
    universe = set(chain.from_iterable((p.drug_key_a, p.drug_key_b) for p in docs))
    feat_universe = universe & featurisable
    feat_docs = [p for p in docs if p.drug_key_a in featurisable and p.drug_key_b in featurisable]
    all_def = ("every drug appearing in at least one documented record, any modality "
               "(the recorded interaction graph)")
    feat_def = ("every FEATURISABLE drug appearing in at least one documented record whose "
                "other endpoint is also featurisable (the subgraph the structure-based "
                "models can see)")
    labels = {lab: {"all_drugs": _label_block(lab, docs, universe, name, all_def),
                    "featurisable_graph": _label_block(lab, feat_docs, feat_universe, name,
                                                       feat_def, wider=featurisable)}
              for lab in LABELS}

    sev = Counter(p.severity_text if p.severity_text in _STANDARD_LEVELS
                  else "multiple values (each cited)" if p.severity_text else "none"
                  for p in docs)
    act = Counter(a for p in docs for a in _actions(p.mechanism_text))
    no_act = sum(1 for p in docs if not _actions(p.mechanism_text))
    endpoint = Counter(
        {2: "both featurisable", 1: "one featurisable", 0: "neither featurisable"}[
            (p.drug_key_a in featurisable) + (p.drug_key_b in featurisable)] for p in docs)

    return {
        "sources": [{k: (str(v) if v is not None else None) for k, v in s.items()}
                    for s in store.source_info()],
        "drugs": {
            "total": len(drows),
            "by_identity_status": dict(Counter(r.identity_status for r in drows)),
            "verified_by_modality_structure": dict(Counter(
                f"{r.modality}/{r.structure_status}" for r in drows
                if r.identity_status == "verified")),
            "featurisable": len(featurisable),
            "with_representation": n_fp,
            "covered_by_source": dict(covered),
        },
        "pairs": {
            "documented": len(docs),
            "by_endpoints": dict(endpoint),
            "severity_verbatim": dict(sev),
            "action_label_support": dict(act.most_common()),
            "without_action_label": no_act,
        },
        "primary_label": PRIMARY,
        "labels": labels,
        "properties": _properties_block(store, docs, universe, featurisable),
    }


def _hist_lines(hist: list) -> list[str]:
    top = max((n for _, n in hist), default=1) or 1
    return [f"{lab:>10} | {'#' * max(1 if n else 0, round(40 * n / top)):<40} {n}"
            for lab, n in hist]


def render_markdown(card: dict) -> str:
    L: list[str] = ["# Dataset card", "",
                    "Generated from the store by `make card`. Every number below is computed; "
                    "none is typed.", ""]
    L += ["## Sources", ""]
    for s in card["sources"]:
        L.append(f"- **{s['source']}** {s.get('version') or ''} — as of {s.get('as_of')}; "
                 f"{s.get('license') or 'licence not recorded'}")
    d = card["drugs"]
    L += ["", "## Drugs", "", f"- Total drug records: **{d['total']}**"]
    L += [f"- {k}: {v}" for k, v in sorted(d["by_identity_status"].items())]
    L += ["- Verified, by modality / structure:"]
    L += [f"  - {k}: {v}" for k, v in sorted(d["verified_by_modality_structure"].items())]
    L += [f"- Featurisable (verified small molecule with a structure): **{d['featurisable']}**",
          f"- With a stored Representation ({REPRESENTATION_VERSION}): {d['with_representation']}"]
    L += [f"- Covered by {k}: {v}" for k, v in sorted(d["covered_by_source"].items())]
    p = card["pairs"]
    L += ["", "## Documented pairs", "", f"- Documented unordered pairs: **{p['documented']}**"]
    L += [f"- {k}: {v}" for k, v in sorted(p["by_endpoints"].items())]
    L += ["- Severity, verbatim from source (read only to define labels; never modelled):"]
    L += [f"  - {k}: {v}" for k, v in sorted(p["severity_verbatim"].items(), key=lambda t: -t[1])]
    L += ["- Mechanism label support (DDInter actions, verbatim; a pair may carry several):"]
    L += [f"  - {k}: {v}" for k, v in p["action_label_support"].items()]
    L += [f"  - (no action label): {p['without_action_label']}"]

    L += ["", "## Labels, base rate and degree", "",
          f"Primary label: **{card['primary_label']}**. `label_all` = any DDInter record. "
          "`label_major` = DDInter level Moderate or Major (any cited entry).", "",
          "**The denominator, stated explicitly.** Base rate is compared against other "
          "papers, so it must be unambiguous:", "",
          "```",
          "base_rate = positives / ( C(drugs in the universe, 2) - excluded )",
          "```", ""]
    for lab, blk in card["labels"].items():
        for scope, b in blk.items():
            L.append(f"- `{lab}` / `{scope}`: universe = {b['universe_definition']} "
                     f"({b['drugs']} drugs, C = {b['possible_pairs']}).")
    L += ["",
          "**Where the excluded pairs go.** A pair recorded only at Minor/Unknown is a "
          "positive under `label_all` and **excluded** under `label_major`: not a positive, "
          "and *not an eligible negative either* — it is subtracted from the denominator and "
          "E2 will never sample it as a negative. A recorded pair, whatever its grade, is "
          "never evidence of absence. Under `label_major` on the featurisable subgraph that is "
          f"{card['labels']['label_major']['featurisable_graph']['excluded_recorded_not_positive']}"
          " pairs removed from the negative pool.", "",
          "| label | scope | drugs | positives | excluded | eligible pairs | base rate "
          "| zero-degree drugs | median degree | max degree |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for lab, blk in card["labels"].items():
        for scope, b in blk.items():
            g = b["degree"]
            L.append(f"| {lab} | {scope} | {b['drugs']} | {b['positives']} | "
                     f"{b['excluded_recorded_not_positive']} | {b['eligible_pairs']} | "
                     f"**{b['base_rate']}** | {b['drugs_with_zero_degree']} | "
                     f"{g.get('median')} | {g.get('max')} |")
    wide = [(lab, b["base_rate_wider_denominator"]) for lab, blk in card["labels"].items()
            for s, b in blk.items() if "base_rate_wider_denominator" in b]
    if wide:
        L += ["", "For comparison, the same positives over the **wider** denominator "
              f"({wide[0][1]['universe_definition']}, {wide[0][1]['drugs']} drugs, "
              f"C = {wide[0][1]['possible_pairs']}):", ""]
        L += [f"- `{lab}`: {w['base_rate']}" for lab, w in wide]
    pr = card.get("properties")
    if pr:
        r = pr["reach"]
        L += ["", "## Properties (D3) — coverage of the documented graph", "",
              f"- Retrieved claims: **{pr['claims']}** over **{pr['drugs_with_any_claim']}** "
              f"drugs: **{pr.get('drugs_characterised_metabolic', 0)}** characterised by a "
              "metabolic (CYP/transporter) claim, "
              f"**{pr.get('drugs_characterised_pharmacodynamic', 0)}** by a pharmacodynamic "
              "flag. Populations are per evidence family and never merged; 'characterised' "
              "below means metabolic.",
              "- By source: " + ", ".join(f"{k} {v}" for k, v in pr["claims_by_source"].items()),
              "- By field: " + ", ".join(f"{k} {v}" for k, v in pr["claims_by_field"].items()),
              f"- Of the {r['graph_drugs']} drugs in the documented graph, "
              f"**{r['graph_drugs_with_properties']}** have at least one retrieved metabolic property "
              f"({100 * r['graph_drugs_with_properties'] / max(r['graph_drugs'], 1):.1f}%); "
              f"{r['graph_drugs_featurisable_with_properties']} of those are featurisable.",
              f"- Documented pairs with **both** endpoints characterised (Path A: R2 can "
              f"corroborate the record; Path B, the undocumented pairs, is in "
              f"reports/r2_reach.md): **{r['pairs_both_endpoints']}** of "
              f"{r['documented_pairs']} "
              f"({100 * r['pairs_both_endpoints'] / max(r['documented_pairs'], 1):.1f}%). "
              f"One endpoint: {r['pairs_one_endpoint']}. Neither: "
              f"{r['pairs_neither_endpoint']}.",
              "",
              "Coverage per field family, over drugs that have any claim at all. "
              "`complete` is never assigned: both FDA pages state they are not exhaustive, so "
              "a missing record means **no record found**, never \"does not\" (invariant 2).",
              ""]
        L += [f"- {f}: " + (", ".join(f"{k} {v}" for k, v in sorted(d.items())) or "none")
              for f, d in pr["coverage_by_family"].items()]
        gaps = pr.get("known_gaps") or []
        if gaps:
            L += ["", "### Known gaps in the characterised universe", "",
                  "Accepted, with the reason. A gap that closes shows a non-zero claim count.",
                  ""]
            L += [f"- **{g['drug']}** — metabolic claims now: {g['claims_now']}"
                  + (f" (plus {g['other_family_claims_now']} pharmacodynamic, which do not "
                     "close this gap)" if g.get("other_family_claims_now") else "")
                  + f". {g['reason']}" for g in gaps]
        L += ["", "### Label support (distinct drugs, not claims)", "",
              "A label with a handful of positive drugs cannot be learned; this table is "
              "where that is decided, before any model runs.", "",
              "| enzyme | substrate | inhibitor | inducer |", "|---|---|---|---|"]
        for enz, d in pr["label_support"]["cyp"].items():
            cells = []
            for f in ("cyp_substrate", "cyp_inhibitor", "cyp_inducer"):
                by = d["by_field"].get(f)
                cells.append(f"**{d['total_drugs'][f]}** ("
                             + ", ".join(f"{s} {n}" for s, n in by.items()) + ")" if by else "0")
            L.append(f"| {enz} | {cells[0]} | {cells[1]} | {cells[2]} |")
        L += ["", "| transporter | substrate | inhibitor |", "|---|---|---|"]
        for tr, d in pr["label_support"]["transporter"].items():
            L.append(f"| {tr} | {d['total_drugs'].get('transporter_substrate', 0)} "
                     f"| {d['total_drugs'].get('transporter_inhibitor', 0)} |")
    for lab, blk in card["labels"].items():
        for scope, b in blk.items():
            L += ["", f"### {lab} — {scope}", "",
                  "- degree (drugs with ≥1 positive): "
                  + ", ".join(f"{k} {v}" for k, v in b["degree"].items()),
                  "- highest degree: " + ", ".join(f"{n} ({x})" for n, x in b["top_degree"]),
                  "", "```", *_hist_lines(b["degree_hist"]), "```"]
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> None:
    card = build_card()
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "dataset_card.md").write_text(render_markdown(card), encoding="utf-8")
    (REPORTS / "dataset_card.json").write_text(json.dumps(card, indent=2, default=str),
                                               encoding="utf-8")
    print(f"card -> {REPORTS / 'dataset_card.md'}")


if __name__ == "__main__":
    main(sys.argv[1:])
