"""R2 — the rule engine. Premises in, directional RuleFindings out.

THE MATCHER IS FIELD-AGNOSTIC BY DESIGN. A premise is
``{field, var_drug, var_value}``: it binds on any ``PropertyClaim.field``,
and nothing here knows what a CYP is. An enzyme-level rule and a
class-level rule are the same shape with a different ``field``, so new
knowledge arrives as new templates and never as a new matcher.

Rules of this module:

* **A premise set matches completely or is discarded in silence.** A
  half-matched rule is not weak evidence; it is no evidence. Discards are
  counted for the report, never rendered as a finding.
* **Findings are directional.** Each ordered assignment of (A, B) is tried
  separately, so "A inhibits what B depends on" and its reverse are
  different findings.
* **A rule with no citation cannot fire.** Draft templates load, so the
  matcher can be tested against their shape, and are refused at fire time.
* **No tier.** Only X1 assigns one (invariant 3). R2 reports what the
  weakest premise was (``retrieved`` or ``predicted``) and X1 decides.
* **Strength is compared within a field only.** Premises are grouped by
  field and each group's weakest grade is taken through
  ``properties.weakest_strength``, which raises across fields.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field as dc_field
from pathlib import Path

import re

import yaml

from ddi.contracts.records import (
    DrugProperties,
    MechanismCode,
    Premise,
    PropertyClaim,
    RuleFinding,
)
from ddi.data.properties import STRENGTH_ORDER, weakest_strength

RULES_PATH = Path("rules") / "pk_rules.v1.yaml"
VAR_DRUGS = ("A", "B")
EVIDENCE_CLASSES = ("mechanism", "group")
_TEMPLATE_KEYS = {"rule_id", "mechanism", "evidence_class", "premises", "perpetrator",
                  "victim", "direction", "statement", "exceptions", "citation", "status",
                  "requires_strength", "strength_policy", "draft_reason", "closed_reason"}
# draft: pending work that cannot fire yet. active: fires. closed: will not be
# activated (its route was measured and closed); kept so its shape stays on
# record and under test. Only active rules fire.
STATUSES = ("draft", "active", "closed")
_REQUIRED_KEYS = {"rule_id", "mechanism", "evidence_class", "premises", "perpetrator",
                  "victim"}
_FILE_KEYS = {"version", "templates", "blocked"}
_PREMISE_KEYS = {"field", "var_drug", "var_value", "const"}
_MECHANISMS = set(MechanismCode.__args__)          # type: ignore[attr-defined]

# The only strength policy the engine implements. "min_premise" (the weakest
# grade across ALL premises) is refused: it compares an inhibitor's potency
# with a substrate's sensitivity, which property_rules.v1.yaml forbids
# (strength.comparable_across_fields: false).
STRENGTH_POLICIES = ("within_field_weakest",)

# An active rule's citation must point somewhere a reader can check: a page
# (p.3, pp.5, 7) or a table (T1.3, Table 1.7). "Real page refs, never
# placeholders" (CLAUDE.md), checked rather than trusted.
_PAGE_REF = re.compile(r"\bpp?\.\s*\d+|\bT(?:able\s*)?\d+\.\d+")


@dataclass(frozen=True)
class PremiseSpec:
    field: str
    var_drug: str
    var_value: str | None = None    # binds, and must agree across premises
    const: str | None = None        # or requires one literal value
    # Neither set: an EXISTENCE premise — any claim in this field satisfies
    # it (for flag-like fields such as renally_cleared). Absence still never
    # satisfies anything (invariant 2).


@dataclass(frozen=True)
class RuleTemplate:
    rule_id: str
    mechanism: str
    evidence_class: str
    premises: tuple[PremiseSpec, ...]
    perpetrator: str
    victim: str
    direction: str | None
    statement: str
    exceptions: tuple[str, ...]
    citation: str | None
    status: str
    requires_strength: dict[int, str] = dc_field(default_factory=dict)
    draft_reason: str | None = None
    closed_reason: str | None = None

    @property
    def can_fire(self) -> bool:
        """A template without a real citation never produces a finding."""
        return self.status == "active" and bool(self.citation)

    @property
    def fields(self) -> frozenset[str]:
        return frozenset(p.field for p in self.premises)


def _vocabulary():
    """D3's vocabulary, so a rule constant goes through the SAME
    canonicalisation as an ingested claim (CYP3A4 -> CYP3A). A constant
    spelled differently from the stored values would never match, silently."""
    from ddi.data.properties import load_rules
    return load_rules()


def load_templates(path: Path = RULES_PATH) -> list[RuleTemplate]:
    doc = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    bad_top = set(doc) - _FILE_KEYS
    if bad_top:
        raise ValueError(f"{path}: unknown top-level keys {sorted(bad_top)}")
    vocab = _vocabulary()
    out: list[RuleTemplate] = []
    seen: set[str] = {b["rule_id"] for b in doc.get("blocked") or []}
    for raw in doc["templates"]:
        unknown = set(raw) - _TEMPLATE_KEYS
        if unknown:
            raise ValueError(f"{raw.get('rule_id')}: unknown keys {sorted(unknown)}")
        absent = _REQUIRED_KEYS - set(raw)
        if absent:
            raise ValueError(f"{raw.get('rule_id')}: missing keys {sorted(absent)}")
        rid = raw["rule_id"]
        if rid in seen:
            raise ValueError(f"duplicate rule_id {rid}")
        seen.add(rid)
        if raw["mechanism"] not in _MECHANISMS:
            raise ValueError(f"{rid}: {raw['mechanism']!r} is not a MechanismCode")
        if raw["evidence_class"] not in EVIDENCE_CLASSES:
            raise ValueError(f"{rid}: evidence_class must be one of {EVIDENCE_CLASSES}")
        status = raw.get("status", "draft")
        if status not in STATUSES:
            raise ValueError(f"{rid}: status must be one of {STATUSES}")
        if status == "draft" and not raw.get("draft_reason"):
            # "Never fires" has to stay visible, with its reason.
            raise ValueError(f"{rid}: a draft rule must record draft_reason")
        if status == "closed" and not raw.get("closed_reason"):
            raise ValueError(f"{rid}: a closed rule must record closed_reason")
        if status != "closed" and raw.get("closed_reason"):
            raise ValueError(f"{rid}: closed_reason is only for a closed rule")
        if status == "active":
            if not raw.get("citation") or not _PAGE_REF.search(raw["citation"]):
                raise ValueError(f"{rid}: an active rule needs a citation with a page or "
                                 f"table reference, got {raw.get('citation')!r}")
        policy = raw.get("strength_policy", "within_field_weakest")
        if policy not in STRENGTH_POLICIES:
            raise ValueError(f"{rid}: strength_policy {policy!r} refused; only "
                             f"{STRENGTH_POLICIES} — grades are comparable within a "
                             "field only")
        premises = []
        for p in raw["premises"]:
            bad = set(p) - _PREMISE_KEYS
            if bad:
                raise ValueError(f"{rid}: unknown premise keys {sorted(bad)}")
            if p["var_drug"] not in VAR_DRUGS:
                raise ValueError(f"{rid}: var_drug must be A or B, got {p['var_drug']!r}")
            if "var_value" in p and "const" in p:
                raise ValueError(f"{rid}: a premise takes var_value OR const, not both")
            const = p.get("const")
            if const is not None:
                const = vocab.canonical(p["field"], str(const))
            premises.append(PremiseSpec(field=p["field"], var_drug=p["var_drug"],
                                        var_value=p.get("var_value"), const=const))
        if not premises:
            raise ValueError(f"{rid}: a rule with no premises would fire on everything")
        for role in ("perpetrator", "victim"):
            if raw[role] not in VAR_DRUGS:
                raise ValueError(f"{rid}: {role} must be A or B")
        if raw["perpetrator"] == raw["victim"]:
            raise ValueError(f"{rid}: perpetrator and victim must differ")
        if {p.var_drug for p in premises} != set(VAR_DRUGS):
            raise ValueError(f"{rid}: a pair rule must bind both A and B")
        req = {int(k): v for k, v in (raw.get("requires_strength") or {}).items()}
        for i, minimum in req.items():
            if not 0 <= i < len(premises):
                raise ValueError(f"{rid}: requires_strength index {i} out of range")
            if minimum not in STRENGTH_ORDER:
                raise ValueError(f"{rid}: {minimum!r} is not a strength")
        tpl = RuleTemplate(
            rule_id=rid, mechanism=raw["mechanism"], evidence_class=raw["evidence_class"],
            premises=tuple(premises), perpetrator=raw["perpetrator"], victim=raw["victim"],
            direction=raw.get("direction"), statement=raw.get("statement") or "",
            exceptions=tuple(raw.get("exceptions") or ()), citation=raw.get("citation"),
            status=status, requires_strength=req, draft_reason=raw.get("draft_reason"),
            closed_reason=raw.get("closed_reason"))
        _check_statement(tpl)
        out.append(tpl)
    return out


def load_blocked(path: Path = RULES_PATH) -> list[dict]:
    """Rules transcribed from the source that the schema cannot yet express.

    Kept verbatim in the rule file under ``blocked:`` with the reason, so a
    cited rule is never lost and never loosened to make it loadable.
    """
    doc = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    out = list(doc.get("blocked") or [])
    for b in out:
        if not b.get("blocked_reason"):
            raise ValueError(f"{b.get('rule_id')}: a blocked rule must say why")
    return out


def _check_statement(tpl: RuleTemplate) -> None:
    """Every placeholder must be bindable, or the finding renders with a hole."""
    import string
    names = {n for _, n, _, _ in string.Formatter().parse(tpl.statement) if n}
    names |= {n for _, n, _, _ in string.Formatter().parse(tpl.direction or "") if n}
    allowed = set(VAR_DRUGS) | {p.var_value for p in tpl.premises if p.var_value}
    missing = names - allowed
    if missing:
        raise ValueError(f"{tpl.rule_id}: statement references unbindable {sorted(missing)}")


# ----------------------------------------------------------------- matching

@dataclass
class Match:
    """One complete premise set, with the claims that satisfied it.

    One match per BINDING, not per claim combination. Two sources recording
    the same (field, value) are corroboration of one premise, not two
    findings — without this, a pair documented by both FDA pages produced
    four identical findings (the source cross-product). The extra sources are
    carried in ``also`` and rendered, but they never strengthen anything: X1
    must not raise a tier because two sources agree.
    """
    template: RuleTemplate
    drugs: dict[str, str]                 # var_drug -> drug_key
    values: dict[str, str]                # var_value -> claim value
    claims: list[PropertyClaim]           # one per premise, in premise order
    also: list[list[str]] = dc_field(default_factory=list)   # other sources, per premise


def _candidates(spec: PremiseSpec, claims: list[PropertyClaim],
                minimum: str | None) -> list[PropertyClaim]:
    out = [c for c in claims if c.field == spec.field]
    if spec.const is not None:
        out = [c for c in out if c.value == spec.const]
    if minimum is not None:
        out = [c for c in out if STRENGTH_ORDER[c.strength] >= STRENGTH_ORDER[minimum]]
    return out


def _match_premises(tpl: RuleTemplate, by_drug: dict[str, list[PropertyClaim]],
                    drugs: dict[str, str]) -> list[Match]:
    """Backtracking over premises, carrying the var_value bindings.

    Returns every distinct complete binding — two shared enzymes give two
    findings, which is information, not duplication."""
    results: list[Match] = []

    def step(i: int, values: dict[str, str], chosen: list[PropertyClaim]) -> None:
        if i == len(tpl.premises):
            results.append(Match(template=tpl, drugs=dict(drugs), values=dict(values),
                                 claims=list(chosen)))
            return
        spec = tpl.premises[i]
        pool = _candidates(spec, by_drug.get(drugs[spec.var_drug], []),
                           tpl.requires_strength.get(i))
        for c in pool:
            if spec.var_value is not None:
                bound = values.get(spec.var_value)
                if bound is not None and bound != c.value:
                    continue            # the same var_value must name one value
                values[spec.var_value] = c.value
            chosen.append(c)
            step(i + 1, values, chosen)
            chosen.pop()
            if spec.var_value is not None and values.get(spec.var_value) == c.value \
                    and bound is None:
                del values[spec.var_value]

    step(0, {}, [])
    return _one_per_binding(results)


def _claim_rank(c: PropertyClaim) -> tuple:
    """Deterministic pick among claims that say the same thing: a retrieved
    claim over a predicted one, then the stronger grade, then source name."""
    return (0 if c.provenance.kind == "retrieved" else 1,
            -STRENGTH_ORDER[c.strength], c.provenance.source or "")


def _one_per_binding(matches: list[Match]) -> list[Match]:
    groups: dict[tuple, list[Match]] = {}
    for m in matches:
        key = (tuple(sorted(m.drugs.items())), tuple(sorted(m.values.items())),
               tuple(f"{c.field}={c.value}" for c in m.claims))
        groups.setdefault(key, []).append(m)
    out = []
    for key in sorted(groups):
        members = groups[key]
        n = len(members[0].claims)
        chosen, also = [], []
        for i in range(n):
            options = sorted({(_claim_rank(m.claims[i]), id(m.claims[i])): m.claims[i]
                              for m in members}.items())
            claims_i = [c for _, c in options]
            chosen.append(claims_i[0])
            also.append([c.provenance.source for c in claims_i[1:]
                         if c.provenance.source != claims_i[0].provenance.source])
        first = members[0]
        out.append(Match(template=first.template, drugs=first.drugs, values=first.values,
                         claims=chosen, also=also))
    return out


@dataclass
class EngineReport:
    pairs_considered: int = 0
    findings: int = 0
    rules_fired: Counter = dc_field(default_factory=Counter)
    # Some premise had a candidate claim on its own, but no complete binding.
    discarded_incomplete: Counter = dc_field(default_factory=Counter)
    # No premise had any candidate: the properties describe no part of the rule.
    no_candidates: Counter = dc_field(default_factory=Counter)
    refused_no_citation: Counter = dc_field(default_factory=Counter)


def _premise_sentence(spec: PremiseSpec, claim: PropertyClaim, drug_name: str,
                      also: list[str] = ()) -> str:
    extra = f"; also recorded by {', '.join(sorted(also))}" if also else ""
    # A curated row awaiting expert sign-off says so wherever it is a premise.
    review = " [source row awaiting pharmacologist review]" if claim.needs_review else ""
    return f"{drug_name}: {claim.field} = {claim.value}" + (
        f" ({claim.strength})" if claim.strength != "unknown" else "") + review + extra


def fire(props_a: DrugProperties, props_b: DrugProperties, *,
         templates: list[RuleTemplate] | None = None,
         names: dict[str, str] | None = None,
         report: EngineReport | None = None) -> list[RuleFinding]:
    """Every finding for one unordered pair, in both directions.

    Claims are used exactly as given: a masked family is simply absent, and
    absence never satisfies a premise (invariant 2 — "no record" is not
    "does not").
    """
    templates = templates if templates is not None else load_templates()
    rep = report if report is not None else EngineReport()
    rep.pairs_considered += 1
    names = names or {}
    by_drug = {props_a.drug_key: props_a.claims, props_b.drug_key: props_b.claims}

    findings: list[RuleFinding] = []
    for tpl in templates:
        for a_key, b_key in ((props_a.drug_key, props_b.drug_key),
                             (props_b.drug_key, props_a.drug_key)):
            if a_key == b_key:
                continue
            drugs = {"A": a_key, "B": b_key}
            matches = _match_premises(tpl, by_drug, drugs)
            if not matches:
                # Silently. A half-matched rule is reported nowhere but here,
                # and "matched in part" is kept apart from "matched nothing":
                # X1 words the two differently.
                partial = any(_candidates(spec, by_drug.get(drugs[spec.var_drug], []),
                                          tpl.requires_strength.get(i))
                              for i, spec in enumerate(tpl.premises))
                (rep.discarded_incomplete if partial else rep.no_candidates)[tpl.rule_id] += 1
                continue
            if not tpl.can_fire:
                rep.refused_no_citation[tpl.rule_id] += 1
                continue
            for m in matches:
                findings.append(_finding(m, names, rep))
    rep.findings += len(findings)
    return findings


def _finding(m: Match, names: dict[str, str], rep: EngineReport) -> RuleFinding:
    tpl = m.template
    label = {v: names.get(k, k) for v, k in m.drugs.items()}
    fill = {**label, **m.values}
    also = m.also or [[] for _ in m.claims]
    premises = [Premise(statement=_premise_sentence(spec, claim, label[spec.var_drug], extra),
                        claim=claim)
                for spec, claim, extra in zip(tpl.premises, m.claims, also)]
    kinds = {p.claim.provenance.kind for p in premises}
    confs = [p.claim.provenance.confidence for p in premises
             if p.claim.provenance.confidence is not None]
    # Strength is aggregated WITHIN each field and never across them.
    per_field = {f: weakest_strength([c for c in m.claims if c.field == f])
                 for f in {c.field for c in m.claims}}
    rep.rules_fired[tpl.rule_id] += 1
    assert tpl.citation is not None                   # can_fire checked this
    return RuleFinding(
        rule_id=tpl.rule_id, mechanism=tpl.mechanism,
        perpetrator=m.drugs[tpl.perpetrator], victim=m.drugs[tpl.victim],
        direction=(tpl.direction or "").format(**fill) or None,
        premises=premises, citation=tpl.citation,
        exceptions=list(tpl.exceptions) + _strength_notes(per_field),
        weakest_premise_kind="predicted" if "predicted" in kinds else "retrieved",
        min_premise_confidence=min(confs) if confs else None)


def _strength_notes(per_field: dict[str, str]) -> list[str]:
    """Grades reported side by side, each naming its field. Never minimised
    into one number: "strong" means a different quantity per field."""
    graded = {f: s for f, s in per_field.items() if s != "unknown"}
    if not graded:
        return []
    return ["Premise grades (within-field, not comparable to each other): "
            + ", ".join(f"{f} {s}" for f, s in sorted(graded.items()))]


def unknown_field_templates(templates: list[RuleTemplate] | None = None
                            ) -> dict[str, list[str]]:
    """Templates that bind on a field the contract does not define yet.

    They load and they never match (no claim can carry such a field), which is
    how the group-level shape can be in the file and under test before
    ``atc_group`` exists. Surfaced so "it never fires" is visible rather than
    mysterious."""
    import typing
    known = set(typing.get_args(PropertyClaim.model_fields["field"].annotation))
    templates = templates if templates is not None else load_templates()
    return {t.rule_id: sorted(t.fields - known) for t in templates if not t.fields <= known}


def evidence_class_of(rule_id: str, templates: list[RuleTemplate] | None = None) -> str:
    """What X1 needs to cap group rules at tier 3."""
    templates = templates if templates is not None else load_templates()
    for t in templates:
        if t.rule_id == rule_id:
            return t.evidence_class
    raise KeyError(rule_id)
