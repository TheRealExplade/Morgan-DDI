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
         "retrieved properties.",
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
         "A deliberate combination: the same CYP3A mechanism, framed as the INTENDED "
         "EFFECT, with the curated rationale in place of the risk conclusion.",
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


def main() -> None:
    runner = CliRunner()
    out = [LEGEND]
    for i, case in enumerate(CASES, 1):
        rec = json.loads(_check(runner, case.a, case.b, "--json"))
        text = _check(runner, case.a, case.b)
        verify(case, rec, text)
        out += ["", "-" * 78, f"Pair {i} of {len(CASES)}: {case.a} + {case.b}",
                f"  {case.title}", "-" * 78, text.rstrip()]
    doc = phrases.assert_no_forbidden("\n".join(out) + "\n")
    OUT.write_text(doc, encoding="utf-8", newline="\n")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(doc)


if __name__ == "__main__":
    main()
