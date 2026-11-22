"""X2 — rendering. Jinja over the claim list. No LLM anywhere in the path.

Hard rules, each enforced by code rather than by review:

* **Every factual sentence carries its provenance.** ``sourced`` is the only
  filter that emits a claim's text, and a claim with empty provenance renders
  as a MISSING-SOURCE line instead of as a sentence. An unsourced sentence
  cannot be produced by these templates.
* **Negatives come only from ``ddi.phrases``.** ``render`` passes its output
  through ``assert_no_forbidden`` before returning, so a forbidden phrasing
  raises rather than ships.
* **Audience variants are different templates over identical claims.** The
  claim list is rendered, never recomputed: the science does not change with
  the reader.
* Identity wording follows tests/fixtures/README.md: ``unresolved`` is a
  prompt to be more specific, ``candidates`` are names we could not separate,
  and ``RxNav:historystatus`` provenance is shown.
* A claim whose premise carries a ``grade_conflict`` surfaces the rival
  wording here, not only in the ingest log.
"""

from __future__ import annotations

from collections.abc import Iterable

from jinja2 import DictLoader, Environment, StrictUndefined

from ddi import phrases
from ddi.contracts.records import Claim, Drug, Provenance, ReconciledPair

AUDIENCES = ("clinical", "research")
MISSING_SOURCE = "[sentence withheld: claim carried no provenance]"
PROTOTYPE = "Research prototype — not for clinical use."
TIER_LABEL = {1: "documented", 2: "mechanistic (retrieved premises)",
              3: "mechanistic (predicted premise or class-level rule)",
              4: "model only"}


def _one_source(p: Provenance) -> str:
    bits = [p.source]
    if p.kind == "predicted" and p.confidence is not None:
        bits.append(f"confidence {p.confidence:.2f}")
    if p.as_of:
        bits.append(f"as of {p.as_of}")
    if p.source.startswith("RxNav:historystatus"):
        # Required by the fixtures README: an obsolete brand's ingredient list
        # is historical, and the reader has to be told.
        bits.append("historical formulation")
    return " · ".join(bits)


def sourced(claim: Claim) -> str:
    """A claim's sentence with its sources, or a withheld-line if it has none.

    This is the only path from a Claim to rendered prose. There is no filter
    that emits ``claim.text`` alone.
    """
    if not claim.provenance:
        return MISSING_SOURCE
    sources = "; ".join(_one_source(p) for p in claim.provenance)
    return f"{claim.text}  [{sources}]"


def grade_conflicts(claim: Claim) -> list[str]:
    """Rival grade wording recorded on any premise behind this claim."""
    return [p.grade_conflict for p in getattr(claim, "_premise_claims", [])
            if p.grade_conflict]


_BASE_BLOCKS = """
{%- macro claim_block(c) -%}
  - [tier {{ c.tier }} — {{ tier_label[c.tier] }}; confidence {{ c.confidence_band }}
{%- if c.framing == 'intended_effect' %}; INTENDED EFFECT of a deliberate combination, not a risk{% endif %}]
    {{ c | sourced }}
{%- for note in c | grade_conflicts %}
    grade conflict: {{ note }}
{%- endfor %}
{%- endmacro -%}
"""

TEMPLATES = {
    "clinical": _BASE_BLOCKS + """
{{ prototype }}

{{ names[pair[0]] }} + {{ names[pair[1]] }} — {{ result.overall_status | replace('_', ' ') }}
{% for c in result.claims %}{{ claim_block(c) }}
{% endfor %}
{%- if result.disagreements %}
Requires review — the signals were not reconciled:
{%- for d in result.disagreements %}
  - {{ d }}
{%- endfor %}
{%- endif %}
{%- if result.notes %}
What was searched, and what it means:
{%- for n in result.notes %}
  - {{ n }}
{%- endfor %}
{%- endif %}
""",
    "research": _BASE_BLOCKS + """
{{ prototype }}

pair_key: {{ pair[0] }} + {{ pair[1] }}
status: {{ result.overall_status }}   abstained: {{ result.abstained }}
{% for c in result.claims %}{{ claim_block(c) }}
    mechanism: {{ c.mechanism or 'none' }}
{% endfor %}
{%- if result.disagreements %}
disagreements (preserved, unreconciled):
{%- for d in result.disagreements %}
  - {{ d }}
{%- endfor %}
{%- endif %}
{%- if result.notes %}
notes:
{%- for n in result.notes %}
  - {{ n }}
{%- endfor %}
{%- endif %}
""",
}


def environment() -> Environment:
    env = Environment(loader=DictLoader(TEMPLATES), undefined=StrictUndefined,
                      trim_blocks=False, lstrip_blocks=False, autoescape=False)
    env.filters["sourced"] = sourced
    env.filters["grade_conflicts"] = grade_conflicts
    return env


def attach_premise_claims(result: ReconciledPair, premise_claims) -> ReconciledPair:
    """Override the premise PropertyClaims behind each Claim, by position.

    ``reconcile`` already attaches them to every rule claim it builds, which
    is the path production code uses. This positional form exists for callers
    that construct ``Claim`` objects by hand; it is only correct when
    ``premise_claims`` is in the same order as ``result.claims``.
    """
    for claim, premises in zip(result.claims, premise_claims):
        object.__setattr__(claim, "_premise_claims", list(premises))
    return result


def render(result: ReconciledPair, *, names: dict[str, str] | None = None,
           audience: str = "clinical") -> str:
    """Render one reconciled pair. Raises on a forbidden phrasing."""
    if audience not in AUDIENCES:
        raise ValueError(f"unknown audience {audience!r}; have {AUDIENCES}")
    names = {**{k: k for k in result.pair_key}, **(names or {})}
    text = environment().get_template(audience).render(
        result=result, pair=list(result.pair_key), names=names,
        tier_label=TIER_LABEL, prototype=PROTOTYPE)
    return phrases.assert_no_forbidden(text.strip() + "\n")


# ------------------------------------------------------------- identity

def identity_lines(typed: str, drug: Drug, name_of=lambda k: k) -> list[str]:
    """How an identity renders. ``unresolved`` is never "not found"."""
    if drug.identity_status == "verified":
        line = f'"{typed}" → {drug.canonical_name}'
        hist = [p for p in drug.provenance if p.source.startswith("RxNav:historystatus")]
        if hist:
            line += ("  (ingredients from RxNav history: a historical formulation, "
                     "which may no longer be dispensed in this form)")
        return [line]
    if drug.identity_status == "ambiguous":
        rivals = ", ".join(sorted(name_of(k) for k in drug.candidates))
        return [f'Could not separate "{typed}" from other names in the source.',
                f"  Names we could not separate: {rivals}.",
                "  Please give the full drug name you mean. Nothing is analysed for this "
                "input."]
    reason = next((p.source for p in reversed(drug.provenance)
                   if p.source.startswith("D1:decision:")), None)
    return [f'Could not identify "{typed}". Please give the full drug name.',
            *([f"  reason: {reason}"] if reason else []),
            "  This is a statement about the name, not about any drug."]


def render_many(results: Iterable[ReconciledPair], *, names: dict[str, str] | None = None,
                audience: str = "clinical") -> str:
    """Several pairs. Each is assessed on its own: no combined risk score."""
    parts = [render(r, names=names, audience=audience) for r in results]
    body = "\n".join(parts)
    return phrases.assert_no_forbidden(body)
