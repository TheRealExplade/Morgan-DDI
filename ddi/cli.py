"""``ddi`` — the command line. Research prototype, not for clinical use.

    ddi resolve "crocin"                      # the Drug record for one name
    ddi lookup warfarin fluconazole           # one pair
    ddi check warfarin aspirin fluconazole    # every unordered pair: the demo
    ddi card                                  # dataset statistics

Human-readable by default; ``--json`` prints the records.

Every line states its evidence. Negatives come only from ``ddi.phrases`` and
all output passes ``assert_no_forbidden`` before it is printed.

AN UNIDENTIFIED NAME IS NEVER PAIRED (invariant 5). ``check`` analyses the
pairs whose drugs were both identified, puts "k of n drugs could not be
identified, m of p pairs analysed" at the top, and exits non-zero, so a
partial report cannot read as a complete one.

EXTENDING ``check``. A pair's output is a list of ``Section``s, one per
evidence route, built by the functions in ``SECTION_BUILDERS``, in order.
A new route (P2 prediction, later R2 rules) is a new builder appended there;
nothing else changes.

TIER LABELS. Only X1 assigns tiers (invariant 3), and X1 does not exist yet.
Until it does, ``ROUTE_TIER`` maps each evidence route to the tier CLAUDE.md's
four-path table gives it, for display only; no ``Claim`` is constructed here.
When X1 lands, ``check`` renders ``ReconciledPair`` and ``ROUTE_TIER`` goes.
"""

from __future__ import annotations

import itertools
import json
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import typer

from ddi import phrases
from ddi.contracts.records import DocumentedInteraction, Drug

if TYPE_CHECKING:
    from ddi.property_ml.runtime import Predictor

PROTOTYPE = "Research prototype — not for clinical use."

EXIT_AMBIGUOUS = 2
EXIT_UNRESOLVED = 3
EXIT_SAME_DRUG = 4

# Display-only stand-in for X1 (see module docstring).
ROUTE_TIER: dict[str, int] = {"documented": 1}


# ---------------------------------------------------------------- services

@dataclass
class Services:
    """Everything the CLI reads. Injected so tests can use a fixture store."""
    store: object
    registry: object
    property_predictor: Predictor | None = None

    def resolve(self, name: str) -> Drug:
        """D1's recorded answer for a name the store has seen, else D1 live.
        Either way the identity decision is D1's; the CLI never guesses."""
        from ddi.data.registry import normalise
        d = self.store.drug_for_name(normalise(name))
        return d if d is not None else self.registry.resolve(name)

    def drug(self, key: str) -> Drug | None:
        return self.store.get_drug(key) or self.registry.lookup(key)

    def name(self, key: str) -> str:
        d = self.drug(key)
        return d.canonical_name if d else key

    def record_counts(self, d: Drug) -> tuple[int, int]:
        """(documented interaction records, property claims) for a drug; a
        combination product counts its ingredients' records too."""
        from sqlalchemy import func, or_, select

        from ddi.data import store as S
        keys = [d.drug_key, *d.ingredients]
        di = S.documented_interactions
        with self.store.engine.connect() as c:
            n_int = c.execute(select(func.count()).select_from(di).where(
                or_(di.c.drug_key_a.in_(keys), di.c.drug_key_b.in_(keys)))).scalar_one()
            n_prop = c.execute(select(func.count()).select_from(S.property_claims).where(
                S.property_claims.c.drug_key.in_(keys))).scalar_one()
        return n_int, n_prop


def default_services() -> Services:
    from ddi.data.registry import default_registry
    from ddi.data.store import default_store
    predictor = None
    if os.environ.get("DDI_PROPERTY_MODEL"):
        from ddi.property_ml.runtime import from_env
        predictor = from_env()
    return Services(store=default_store(), registry=default_registry(), property_predictor=predictor)


# Tests replace this.
services_factory: Callable[[], Services] = default_services


# --------------------------------------------------------------- identity

def _modality(d: Drug) -> str:
    return {"small_molecule": "small molecule", "biologic": "biologic",
            "mixture": "combination product", "unknown": "modality unknown"}[d.modality]


def _structure(d: Drug) -> str:
    return {"available": "structure available", "unavailable": "no structure on record",
            "not_applicable": "structure not applicable"}[d.structure_status]


def _refusal_lines(svc: Services, typed: str, d: Drug) -> list[str]:
    if d.identity_status == "ambiguous":
        out = [f'"{typed}" — identity ambiguous; not analysed.',
               "  Names we couldn't separate (the identity sources ranked these equally;",
               "  this is not a list of drugs you might mean):"]
        for k in d.candidates:
            c = svc.drug(k)
            out.append(f"    - {c.canonical_name if c else k}  [{k}]")
        out.append("  Give the full generic or brand name and re-run.")
        return out
    return [f'"{typed}" — could not be pinned to a single drug; not analysed.',
            "  Give the full generic or brand name. A fragment or misspelling is the usual "
            "cause.",
            "  Searched: RxNorm (exact and approximate), then PubChem for structure."]


def _identity_lines(svc: Services, typed: str, d: Drug) -> list[str]:
    if d.identity_status != "verified":
        return _refusal_lines(svc, typed, d)
    out = [f'"{typed}" → {d.canonical_name}  (verified; {_modality(d)}; {_structure(d)})',
           f"  drug_key   {d.drug_key}"]
    ids = [f"RxCUI {d.rxcui}" if d.rxcui else None,
           f"PubChem CID {d.pubchem_cid}" if d.pubchem_cid else None,
           f"ChEMBL {d.chembl_id}" if d.chembl_id else None]
    if any(ids):
        out.append("  ids        " + ", ".join(i for i in ids if i))
    if d.inchikey:
        out.append(f"  InChIKey   {d.inchikey}")
    if d.smiles_std:
        out.append(f"  SMILES     {d.smiles_std}")
    if d.ingredients:
        out.append("  ingredients:")
        out += [f"    - {svc.name(k)}  [{k}]" for k in d.ingredients]
    srcs = sorted(svc.store.sources_covering(d.drug_key))
    known = [s["source"] for s in svc.store.source_info()]
    out.append("  listed by interaction sources: " + (", ".join(srcs) if srcs else
               f"none of those ingested ({', '.join(known) or 'none'})"))
    n_int, n_prop = svc.record_counts(d)
    out.append(f"  records    {n_int} documented interaction record(s), "
               f"{n_prop} property claim(s)")
    if warn := _no_records_line(svc, d):
        out.append(f"  {warn}")
    return out


def _evidence_lines(d: Drug) -> list[str]:
    out = ["  evidence:"]
    for p in d.provenance:
        when = f"  ({p.as_of})" if p.as_of else ""
        out.append(f"    {p.kind:<9} {p.source}{when}")
    return out


# ------------------------------------------------------------ pair sections

@dataclass
class Section:
    route: str                      # "documented", later "prediction", "rules"
    lines: list[str]
    tier: int | None = None         # display only; see ROUTE_TIER
    record: dict | None = None      # the contract record(s) behind the lines


SectionBuilder = Callable[[Services, Drug, Drug, list[Section]], Section | None]


def _cite(rec: DocumentedInteraction) -> list[str]:
    return [f"  record: {p.source}" + (f", as of {p.as_of}" if p.as_of else "")
            for p in rec.provenance]


def _documented_lines(rec: DocumentedInteraction, label: str) -> list[str]:
    src = ", ".join(rec.sources_searched)
    sev = rec.severity_text if rec.severity_text else "severity not stated by source"
    out = [f"{label} ({src}, {sev})"]
    if rec.mechanism_text:
        out.append(f"  source mechanism text (verbatim): {rec.mechanism_text}")
    if rec.management_text:
        out.append(f"  source management text (verbatim): {rec.management_text}")
    return out + _cite(rec)


def documented_section(svc: Services, a: Drug, b: Drug, prior: list[Section]) -> Section:
    """D2: tier 1 if documented; otherwise a statement about the sources."""
    from ddi.data.interactions import lookup
    rec = lookup((a.drug_key, b.drug_key), store=svc.store)
    record = {"documented_interaction": rec.model_dump(mode="json")}

    if rec.status == "documented":
        return Section("documented", _documented_lines(rec, "Documented interaction"),
                       tier=ROUTE_TIER["documented"], record=record)

    if rec.status == "partial" or (rec.status != "documented" and
                                   "mixture" in (a.modality, b.modality)):
        return _mixture_section(svc, a, b, rec, record)

    if rec.status == "not_documented":
        return Section("documented", [phrases.no_record(rec.sources_searched)], record=record)

    # unavailable: a source's silence about a drug it never listed means nothing.
    missing = [d.canonical_name for d in (a, b) if not svc.store.sources_covering(d.drug_key)]
    lines = [phrases.no_record(rec.sources_searched)]
    if missing:
        lines.append(f"  {', '.join(rec.sources_searched) or 'No ingested source'} does not "
                     f"list {' or '.join(missing)} at all, so the absence of a record carries "
                     "no information.")
    return Section("documented", lines, record=record)


def _mixture_section(svc: Services, a: Drug, b: Drug, rec: DocumentedInteraction,
                     record: dict) -> Section:
    """A combination product interacts through its ingredients: one line per
    ingredient pair, each with its own evidence."""
    from ddi.data.interactions import lookup
    parts_a = a.ingredients if a.modality == "mixture" else [a.drug_key]
    parts_b = b.ingredients if b.modality == "mixture" else [b.drug_key]
    lines: list[str] = []
    subs = []
    tier = None
    for x, y in itertools.product(parts_a, parts_b):
        if x == y:
            continue
        sub = lookup((x, y), store=svc.store)
        subs.append(sub.model_dump(mode="json"))
        label = f"Ingredient pair {svc.name(x)} + {svc.name(y)}:"
        if sub.status == "documented":
            lines += _documented_lines(sub, f"{label} documented interaction")
            tier = ROUTE_TIER["documented"]
        else:
            lines.append(f"{label} {phrases.no_record(sub.sources_searched)}")
            if sub.status == "unavailable":
                gone = [svc.name(k) for k in (x, y) if not svc.store.sources_covering(k)]
                lines.append(f"  {', '.join(sub.sources_searched) or 'No ingested source'} does "
                             f"not list {' or '.join(gone) or 'every drug here'} at all, so the "
                             "absence of a record carries no information.")
    record = {**record, "ingredient_pairs": subs}
    return Section("documented", lines, tier=tier, record=record)


def _rules_section(svc, a, b, prior):
    from ddi.report.sections import rules_section        # imported lazily: cli stays light
    return rules_section(svc, a, b, prior)


# P2 (Part 7) appends its builder here.
SECTION_BUILDERS: list[SectionBuilder] = [documented_section, _rules_section]


@dataclass
class PairReport:
    a: Drug
    b: Drug
    sections: list[Section] = field(default_factory=list)

    def as_json(self) -> dict:
        return {"pair_key": sorted((self.a.drug_key, self.b.drug_key)),
                "names": [self.a.canonical_name, self.b.canonical_name],
                "sections": [{"route": s.route, "tier": s.tier, "lines": s.lines,
                              "record": s.record} for s in self.sections]}


def analyse_pair(svc: Services, a: Drug, b: Drug) -> PairReport:
    rep = PairReport(a, b)
    for build in SECTION_BUILDERS:
        s = build(svc, a, b, rep.sections)
        if s is not None:
            rep.sections.append(s)
    return rep


def summary_line(rep: PairReport) -> str:
    """One line saying which routes produced evidence, read off the sections'
    own records -- it restates them and adds nothing. A derived mechanism on a
    pair no source documents is starred: it is the case the derivation route
    exists for. Tiers are listed per route, never combined."""
    documented = any(s.route == "documented" and s.tier == 1 for s in rep.sections)
    rules = next((s for s in rep.sections if s.route == "rules"), None)
    claims = [c for c in ((rules.record or {}).get("reconciled") or {}).get("claims", [])
              if c.get("mechanism")] if rules else []
    found = []
    for c in claims:
        rid = next((p["source"].split(":", 1)[1] for p in c["provenance"]
                    if p["source"].startswith("rule:")), "rule")
        found.append(f"{rid} (tier {c['tier']}"
                     + (", intended effect" if c.get("framing") == "intended_effect" else "")
                     + ")")
    derived = ", ".join(dict.fromkeys(found))
    if documented and claims:
        return (f"Summary: RETRIEVED record (tier 1) and DERIVED mechanism {derived}, "
                "reported side by side; neither raises the other's tier.")
    if claims:
        doc = next((s for s in rep.sections if s.route == "documented"), None)
        searched = (((doc.record or {}).get("documented_interaction") or {})
                    .get("sources_searched", []) if doc else [])
        predicted = any(p.get("kind") == "predicted" for c in claims for p in c["provenance"])
        evidence = "retrieved and experimental predicted" if predicted else "retrieved"
        return (f"Summary: ★ DERIVED ONLY — mechanism {derived} from {evidence} drug "
                f"properties. {phrases.no_record(searched)}")
    if documented:
        return ("Summary: RETRIEVED record only (tier 1); no mechanism derived — the reason "
                "is stated below.")
    return "Summary: nothing retrieved and no mechanism derived — the reasons are stated below."


def render_pair(rep: PairReport) -> list[str]:
    out = [f"{rep.a.canonical_name} + {rep.b.canonical_name}", f"  {summary_line(rep)}"]
    for s in rep.sections:
        first, *rest = s.lines
        tag = f"[tier {s.tier}]" if s.tier is not None else ""
        out.append(f"  {first:<62} {tag}".rstrip())
        out += [f"  {ln}" for ln in rest]
    return out


# ----------------------------------------------------------------- output

def _emit(lines: list[str] | str, *, guard: bool = True) -> None:
    """Print rendered output. ``guard`` is on for everything that makes a
    statement about a drug or a pair — the whole point of the guard.

    It is off only for generated DOCUMENTATION (the dataset card), whose
    methodology prose legitimately discusses the phrasings it must not use:
    "a recorded pair is never evidence of absence" is correct method writing
    and tripped the guard. Scoping it here is safer than weakening the
    pattern, which protects every report."""
    text = lines if isinstance(lines, str) else "\n".join(lines)
    typer.echo(phrases.assert_no_forbidden(text) if guard else text)


def _emit_json(obj: object) -> None:
    _emit(json.dumps(obj, indent=2, ensure_ascii=False, default=str))


def _source_names(info: list[dict]) -> str:
    return ", ".join(
        (f"{s['source']} {s.get('version') or ''}".strip()
         + (f" (as of {s['as_of']})" if s.get("as_of") else ""))
        for s in info)


def _sources_line(svc: Services) -> str:
    """Two lines, never one. A property source documents no pair, so listing
    it as an interaction source searched would credit it for a silence it
    never spoke (store.sources.kind, DECISIONS.md 2026-11-21)."""
    pair_sources = svc.store.source_info(kind="interactions")
    prop_sources = svc.store.source_info(kind="properties")
    lines = ["Interaction sources searched: "
             + (_source_names(pair_sources) + "." if pair_sources else "none ingested.")]
    if prop_sources:
        lines.append("Drug property sources (these describe individual drugs' properties only "
                     "and are not a source of interaction records): "
                     + _source_names(prop_sources) + ".")
    return "\n".join(lines)


def _resolve_all(svc: Services, names: list[str]) -> tuple[list[tuple[str, Drug]], int]:
    """Resolve every input. Returns (typed, Drug) pairs and an exit code:
    0, or the worst refusal."""
    out = [(n, svc.resolve(n)) for n in names]
    code = 0
    for _, d in out:
        if d.identity_status == "unresolved":
            code = max(code, EXIT_UNRESOLVED)
        elif d.identity_status == "ambiguous":
            code = max(code, EXIT_AMBIGUOUS)
    return out, code


def _no_records_line(svc: Services, d: Drug) -> str | None:
    """Stops a silent miss: a verified identity with nothing clinical behind it
    is often a name collision (Crocin, an Indian paracetamol brand, resolves to
    the RxNorm ingredient crocin). Changes no status."""
    if d.identity_status != "verified":
        return None
    if svc.record_counts(d) != (0, 0):
        return None
    return ("⚠ no clinical records found for this identity — check this is the drug you meant "
            "(identity resolution covers US clinical nomenclature).")

# --------------------------------------------------------------- commands

app = typer.Typer(add_completion=False, no_args_is_help=True,
                  help=f"DDI prediction system. {PROTOTYPE}")


@app.command()
def resolve(name: str, as_json: bool = typer.Option(False, "--json", help="Print the record.")):
    """Show the Drug record D1 gives for NAME."""
    svc = services_factory()
    d = svc.resolve(name)
    if as_json:
        _emit_json(d.model_dump(mode="json"))
    else:
        lines = [PROTOTYPE, ""] + _identity_lines(svc, name, d)
        if d.identity_status == "verified":
            lines += _evidence_lines(d)
        _emit(lines)
    if d.identity_status == "unresolved":
        raise typer.Exit(EXIT_UNRESOLVED)
    if d.identity_status == "ambiguous":
        raise typer.Exit(EXIT_AMBIGUOUS)


@app.command()
def lookup(drug_a: str, drug_b: str,
           as_json: bool = typer.Option(False, "--json", help="Print the records.")):
    """Look up one pair."""
    _check(services_factory(), [drug_a, drug_b], as_json)


@app.command()
def check(drugs: list[str] = typer.Argument(..., help="Two or more drug names."),
          as_json: bool = typer.Option(False, "--json", help="Print the records.")):
    """Check every unordered pair in a list of drugs."""
    _check(services_factory(), drugs, as_json)


def _check(svc: Services, names: list[str], as_json: bool) -> None:
    """Analyse every pair whose two drugs were identified. A name that could
    not be identified is never paired (invariant 5); its pairs are counted as
    not analysed in a header that comes before anything else, and the exit
    code is non-zero, so a partial analysis cannot read as a complete one."""
    if len(names) < 2:
        raise typer.BadParameter("give at least two drug names")
    resolved, code = _resolve_all(svc, names)

    # One entry per drug: two names for the same drug are one drug. Refusals
    # are kept per distinct typed name.
    unique: dict[str, tuple[str, Drug]] = {}
    merged: list[tuple[str, str]] = []
    refused: dict[str, tuple[str, Drug]] = {}
    for t, d in resolved:
        if d.identity_status != "verified":
            refused.setdefault(d.drug_key, (t, d))
        elif d.drug_key in unique:
            merged.append((t, unique[d.drug_key][0]))
        else:
            unique[d.drug_key] = (t, d)
    drugs = [d for _, d in unique.values()]
    n_all = len(drugs) + len(refused)
    pairs_total = n_all * (n_all - 1) // 2
    pairs_done = len(drugs) * (len(drugs) - 1) // 2
    if not code and len(drugs) < 2:
        code = EXIT_SAME_DRUG

    reports = [analyse_pair(svc, a, b) for a, b in itertools.combinations(drugs, 2)]

    if as_json:
        _emit_json({
            "notice": PROTOTYPE,
            "analysed": ("complete" if not refused and pairs_done else
                         "partial" if pairs_done else "none"),
            "pairs_total": pairs_total, "pairs_analysed": pairs_done,
            "not_identified": [{"input": t, "drug": d.model_dump(mode="json")}
                               for t, d in refused.values()],
            "sources": svc.store.source_info(),
            "inputs": [{"input": t, "drug": d.model_dump(mode="json"),
                        "no_clinical_records": _no_records_line(svc, d) is not None}
                       for t, d in resolved],
            "merged_inputs": [{"input": t, "same_drug_as": o} for t, o in merged],
            "pairs": [r.as_json() for r in reports]})
        if code:
            raise typer.Exit(code)
        return

    lines = [PROTOTYPE]
    if refused:
        lines += ["", f"⚠ {len(refused)} of {n_all} drugs could not be identified. "
                      f"{pairs_done} of {pairs_total} pairs analysed.",
                  "  The pairs involving these names are NOT in this report:"]
        for t, d in refused.values():
            lines += [f"  Not identified: {ln.strip()}" if i == 0 else f"    {ln.strip()}"
                      for i, ln in enumerate(_refusal_lines(svc, t, d))]
    lines += ["", _sources_line(svc)]
    n = len(drugs)
    if n < 2:
        only = f" ({drugs[0].canonical_name})" if drugs else ""
        lines.append(f"Fewer than two identified drugs{only}; there is no pair to check.")
    else:
        lines.append(f"{n} drugs, {pairs_done} unordered pair{'s' if pairs_done > 1 else ''} "
                     "analysed. Each pair is assessed on its own; there is no combined score.")
    lines += ["", "Inputs"]
    for t, d in unique.values():
        lines.append(f'  "{t}" → {d.canonical_name}  ({_modality(d)}; {_structure(d)})  '
                     f"[{d.drug_key}]")
        if warn := _no_records_line(svc, d):
            lines.append(f"    {warn}")
    for t, o in merged:
        lines.append(f'  "{t}" is the same drug as "{o}"; counted once.')
    for t, _ in refused.values():
        lines.append(f'  "{t}" — not identified; not paired (see above).')
    lines.append("")
    for r in reports:
        lines += render_pair(r) + [""]
    _emit(lines)
    if code:
        raise typer.Exit(code)


@app.command()
def card(as_json: bool = typer.Option(False, "--json", help="Print the numbers as JSON.")):
    """Dataset statistics, computed from the store."""
    from ddi.data.card import build_card, render_markdown
    c = build_card(services_factory().store)
    # Documentation, not a claim about any pair: see _emit's docstring.
    _emit_json(c) if as_json else _emit(render_markdown(c), guard=False)


def main() -> None:
    # Windows consoles default to a legacy code page; our output has em dashes.
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    app()


if __name__ == "__main__":
    main()
