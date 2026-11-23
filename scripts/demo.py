"""`make demo`: eight fixed pairs through `ddi check`, readable cold.

Each pair is run twice through the real command -- `ddi check A B --json` to
VERIFY that the system still produces the outcome the pair is here to show,
then `ddi check A B` for the text a viewer reads. If any pair's outcome has
drifted (a rule stops firing, a record appears), the demo fails rather than
narrate something the system no longer does. The banners above each pair are
therefore checked statements, not hopes.

The negative-phrasing guard stays on twice over: `ddi check` guards its own
output (a forbidden phrase makes it fail, which fails the demo), and the
legend and banners written here pass through the same guard.

Output is deterministic: printed, and written to reports/demo_output.txt, so
two runs can be compared byte for byte. See reports/DEMO.md for what each pair
demonstrates.

    make demo
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from typer.testing import CliRunner  # noqa: E402

from ddi import cli, phrases  # noqa: E402

OUT = ROOT / "reports" / "demo_output.txt"


@dataclass(frozen=True)
class Case:
    a: str
    b: str
    title: str
    documented: bool
    fired: frozenset = frozenset()          # {(rule_id, bound value)}
    framing: str | None = None              # "risk" | "intended_effect" | None
    partial: frozenset = frozenset()        # rules matched in part and discarded
    gaps: tuple = ()                        # drugs with zero property claims
    notes: tuple = field(default=())


CASES = (
    Case("warfarin", "fluconazole",
         "Documented, and the mechanism is derived too: a record (tier 1) and R-007 on "
         "CYP2C9 (tier 2), side by side.",
         documented=True, fired=frozenset({("R-007", "CYP2C9")}), framing="risk"),
    Case("darunavir", "posaconazole",
         "★ THE CASE THE SYSTEM EXISTS FOR. No interaction record found in the sources "
         "searched (DDInter2), yet R-007 derives a CYP3A mechanism from the two drugs' "
         "retrieved properties. Compare pair 6: same rule, same enzyme, same victim.",
         documented=False, fired=frozenset({("R-007", "CYP3A")}), framing="risk"),
    Case("posaconazole", "sildenafil",
         "★ Derived only, R-007 on CYP3A: a pair flagged during the R2 reach review "
         "(DECISIONS.md, 2026-11-21) as a likely gap in the interaction source.",
         documented=False, fired=frozenset({("R-007", "CYP3A")}), framing="risk"),
    Case("clozapine", "mexiletine",
         "★ Derived only, R-007 on CYP1A2: the route is not only CYP3A.",
         documented=False, fired=frozenset({("R-007", "CYP1A2")}), framing="risk"),
    Case("tacrolimus", "zanubrutinib",
         "★ Derived only, R-008: induction, so exposure FALLS — the other direction.",
         documented=False, fired=frozenset({("R-008", "CYP3A")}), framing="risk"),
    Case("cobicistat", "darunavir",
         "Pair 2's mechanism exactly (R-007, CYP3A, darunavir the victim) on a deliberate "
         "combination: framed as the INTENDED EFFECT, the curated rationale in place of the "
         "risk conclusion.",
         documented=False, fired=frozenset({("R-007", "CYP3A")}), framing="intended_effect"),
    Case("apixaban", "fluconazole",
         "LIMIT: a data gap. Documented, but apixaban has no property claims, so R-007 "
         "matches only fluconazole's half and is discarded.",
         documented=True, partial=frozenset({"R-007"}), gaps=("apixaban",)),
    Case("warfarin", "aspirin",
         "LIMIT: documented, rules matched in part and discarded as incomplete. The "
         "record's action is pharmacodynamic ('synergy'); no active rule is.",
         documented=True, partial=frozenset({"R-007", "R-008"}), gaps=("aspirin",)),
)

LEGEND = f"""\
{cli.PROTOTYPE}

DDI demo — eight drug pairs through `ddi check`
================================================

How to read each pair
  Summary   one line saying which routes produced evidence. ★ marks a mechanism
            DERIVED for a pair whose record line reads
            "No interaction record found in the sources searched (...)":
            the case the system is built for.
  tier 1    a documented interaction record, retrieved verbatim from a source
            (here DDInter 2.0), cited by record id.
  tier 2    a mechanism derived by a rule from RETRIEVED drug properties. The line
            reads: perpetrator → victim: each premise (drug: property = value
            (grade)); the rule's conclusion [rule id, evidence class; Stockley
            citation with page]  [every source behind the premises · as-of date].
  tier 3    the same, resting on a PREDICTED property or a class-level rule.
  tier 4    a statistical model signal with no mechanism. Not used in this demo.
  Tiers are per route and never combined: agreement does not raise a tier.
  exception lines are the rule's own caveats from the same citation.

When no mechanism is derived, three different things can be true, and the
output marks which one: (1) no rule matched any part of the drugs' properties;
(2) a rule matched in part and was discarded as incomplete — never reported as
weak evidence; (3) a rule matched fully but its weakest PREDICTED premise is
below TAU_RULE. A drug with no property record is a data gap: uncharacterised,
not shown to lack the property.

Only four negative phrasings are ever used. The run fails if any other appears.
"""


def _check(runner: CliRunner, *args: str):
    r = runner.invoke(cli.app, ["check", *args])
    if r.exit_code != 0 or r.exception is not None:
        raise SystemExit(f"`ddi check {' '.join(args)}` failed (exit {r.exit_code}): "
                         f"{r.exception!r}\n{r.output}")
    return r.output


def verify(case: Case, rec: dict, text: str) -> None:
    """Fail loudly if the system no longer produces what this pair is here to show."""
    pair = rec["pairs"][0]
    sec = {s["route"]: s for s in pair["sections"]}
    status = sec["documented"]["record"]["documented_interaction"]["status"]
    rules = sec.get("rules") or {}
    record = rules.get("record") or {}
    fired = {(f["rule_id"], f["premises"][0]["claim"]["value"])
             for f in record.get("findings", [])}
    claims = [c for c in (record.get("reconciled") or {}).get("claims", []) if c["mechanism"]]
    partial = set(record.get("discarded_incomplete", {}) if not claims else ())
    problems = []
    if (status == "documented") != case.documented:
        problems.append(f"documented status is {status!r}")
    if fired != set(case.fired):
        problems.append(f"findings {sorted(fired)} != expected {sorted(case.fired)}")
    if case.framing and {c["framing"] for c in claims} != {case.framing}:
        problems.append(f"framing {[c['framing'] for c in claims]} != {case.framing}")
    if partial != set(case.partial):
        problems.append(f"discarded-incomplete {sorted(partial)} != {sorted(case.partial)}")
    for g in case.gaps:
        if f"Data gap: {g} has 0 property claims" not in text:
            problems.append(f"no data-gap line for {g}")
    if problems:
        raise SystemExit(f"demo pair {case.a} + {case.b} no longer shows what it is for: "
                         + "; ".join(problems))


FIELD_WORD = {"cyp_inhibitor": "inhibitor", "cyp_inducer": "inducer",
              "cyp_substrate": "substrate", "transporter_inhibitor": "inhibitor",
              "transporter_substrate": "substrate"}
BRIEF_OUT = ROOT / "reports" / "demo_brief.txt"
CATEGORIES = ("documented and derived", "derived only", "intended effect",
              "documented, no mechanism derived", "nothing retrieved or derived")


def run_all() -> list[dict]:
    """ONE run: each pair through `ddi check --json` (verified) and `ddi check`.
    Both renderings are built from this list, so they can never disagree."""
    runner = CliRunner()
    out = []
    for i, case in enumerate(CASES, 1):
        rec = json.loads(_check(runner, case.a, case.b, "--json"))
        text = _check(runner, case.a, case.b)
        verify(case, rec, text)
        out.append({"i": i, "case": case, "rec": rec, "text": text})
    return out


def _sections(r: dict) -> dict:
    return {s["route"]: s for s in r["rec"]["pairs"][0]["sections"]}


def _findings(r: dict) -> list[dict]:
    return ((_sections(r).get("rules") or {}).get("record") or {}).get("findings", [])


def _names(r: dict) -> dict:
    return {x["drug"]["drug_key"]: x["drug"]["canonical_name"] for x in r["rec"]["inputs"]}


def contrast(results: list[dict]) -> str:
    """Pairs 2 and 6: the same mechanism with opposite framings. Checked against
    the data on every run, never asserted from the narration alone."""
    def sig(r):
        names = _names(r)
        return {(f["rule_id"], f["premises"][0]["claim"]["value"], names[f["victim"]])
                for f in _findings(r)}
    s2, s6 = sig(results[1]), sig(results[5])
    if s2 != s6 or len(s2) != 1:
        raise SystemExit(f"pairs 2 and 6 no longer share one mechanism: {s2} vs {s6}")
    (rule, enzyme, victim), = s2
    return (f"Pairs 2 and 6 are the same mechanism with opposite framings: the same rule "
            f"({rule}), the same enzyme ({enzyme}), the same victim ({victim}). In pair 2 it "
            "is a risk; in pair 6 it is the therapy, because the combination is curated as "
            "deliberate, with citations. The engine derives the mechanism both times and only "
            "the cited framing differs: it is not naive pattern-matching.")


def category(r: dict) -> str:
    case = r["case"]
    if case.framing == "intended_effect":
        return "intended effect"
    if case.fired:
        return "documented and derived" if case.documented else "derived only"
    return ("documented, no mechanism derived" if case.documented
            else "nothing retrieved or derived")


def render_full(results: list[dict]) -> str:
    out = [LEGEND]
    for r in results:
        case = r["case"]
        out += ["", "-" * 78, f"Pair {r['i']} of {len(CASES)}: {case.a} + {case.b}",
                f"  {case.title}", "-" * 78, r["text"].rstrip()]
    out += ["", "-" * 78, contrast(results)]
    return phrases.assert_no_forbidden("\n".join(out) + "\n")


def _sources_line(rec: dict) -> str:
    def fmt(s):
        version = s.get("version") if s.get("version") != s.get("as_of") else None
        return (f"{s['source']} {version or ''}".strip()
                + (f" (as of {s['as_of']})" if s.get("as_of") else ""))
    inter = [fmt(s) for s in rec["sources"] if s.get("kind") == "interactions"]
    props = [fmt(s) for s in rec["sources"] if s.get("kind") == "properties"]
    return (f"Interaction records: {'; '.join(inter)}. Drug-property sources, which describe "
            "individual drugs' properties only and are not a source of interaction records: "
            f"{'; '.join(props)}.")


def _premise(p: dict, name: str) -> str:
    c = p["claim"]
    grade = c["strength"] if c["strength"] != "unknown" else "ungraded"
    review = ", needs review" if c.get("needs_review") else ""
    return f"{name} {c['value']} {FIELD_WORD.get(c['field'], c['field'])} ({grade}{review})"


def render_brief(results: list[dict]) -> str:
    """About one screen: boilerplate once, about five lines per pair, a tally."""
    from ddi.data.intended import load_intended
    rationale = {tuple(sorted(e.pair_key)): e.rationale for e in load_intended()}
    out = [cli.PROTOTYPE, _sources_line(results[0]["rec"]), ""]
    for r in results:
        case, pair = r["case"], r["rec"]["pairs"][0]
        names, sec = _names(r), _sections(r)
        doc, rules = sec["documented"], sec.get("rules") or {}
        tiers = sorted({s["tier"] for s in pair["sections"] if s["tier"] is not None})
        star = " ★" if case.fired and not case.documented else ""
        out.append(f"{r['i']}. {case.a} + {case.b}{star}  "
                   f"[{', '.join(f'tier {t}' for t in tiers) or 'no tier'}]")
        out.append(f"   {case.title}")
        d = doc["record"]["documented_interaction"]
        if d["status"] == "documented":
            cite = ", ".join(p["source"] for p in d["provenance"])
            out.append(f"   record: {', '.join(d['sources_searched'])} {d['severity_text']}, "
                       f"{d['mechanism_text']} [{cite}]")
        else:
            out.append(f"   record: {doc['lines'][0]}")
        for f in _findings(r):
            who = (names[f["perpetrator"]], names[f["victim"]])
            prem = "; ".join(_premise(p, who[0] if i == 0 else who[1])
                             for i, p in enumerate(f["premises"]))
            if case.framing == "intended_effect":
                concl = ("INTENDED EFFECT: " + rationale[tuple(pair["pair_key"])].rstrip(".")
                         + "; the rule's risk conclusion does not apply")
                tail = "risk exceptions withheld for an intended effect, see full output"
            else:
                n = sum(1 for e in f["exceptions"] if not e.startswith("Premise grades"))
                concl, tail = f["direction"], f"{n} exceptions, see full output"
            out.append(f"   {f['rule_id']} {who[0]} → {who[1]}: {prem}")
            out.append(f"   ⇒ {concl}. [{f['citation']}] · {tail}")
        if not _findings(r):
            for ln in rules.get("lines", []):
                if ln.strip().startswith("Data gap:"):
                    name = ln.strip()[len("Data gap: "):].split(" has ")[0]
                    out.append(f"   Data gap: {name} has 0 property claims; uncharacterised, "
                               "not shown to lack the properties.")
            partial = sorted((rules.get("record") or {}).get("discarded_incomplete", {}))
            state = (f"matched in part, then discarded as incomplete ({', '.join(partial)})"
                     if partial else "no rule matched any part of these drugs' properties")
            out.append(f"   {phrases.NO_MECHANISM} State: {state}.")
        out.append("")
    tally = {}
    for r in results:
        tally[category(r)] = tally.get(category(r), 0) + 1
    out += [contrast(results), "",
            f"{len(results)} pairs: " + " · ".join(
                f"{tally[k]} {k}" + (" ★" if k in ("derived only", "intended effect") else "")
                for k in CATEGORIES if k in tally)
            + ". Every exception and every source: make demo."]
    return phrases.assert_no_forbidden("\n".join(out) + "\n")


def build() -> tuple[str, str]:
    results = run_all()
    return render_full(results), render_brief(results)


def main() -> None:
    full, brief = build()
    OUT.write_text(full, encoding="utf-8", newline="\n")
    BRIEF_OUT.write_text(brief, encoding="utf-8", newline="\n")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(brief if "--brief" in sys.argv[1:] else full)


if __name__ == "__main__":
    main()
