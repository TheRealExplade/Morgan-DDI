"""The analysis behind the report.

Morgan-DDI's engine does the work that carries the paper's claims (identity, DDInter lookup, retrieved
properties, gated P1, rules, X1 tiering). This module calls it unchanged and adds, clearly labelled and never
merged into a tier:

    literature   pair-specific passages from the Stockley's / openFDA index   (ddiplus.literature)
    plain words  BioMistral rewrites of those passages, grounded               (ddiplus.narrate)
    supplement   DrugBank-annotated routes and records                         (ddiplus.supplement)

It also enforces the UI contract: no severity, no per-pair score, only the permitted absence phrasings.
"""
from __future__ import annotations

import datetime as dt
import math
import os
import functools
import re
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("DDI_UNIFIED_DB", str(ROOT / "data" / "ddi.sqlite"))
os.environ.setdefault("DDI_UNIFIED_CACHE", str(ROOT / ".cache" / "http"))
os.environ.setdefault("DDI_UNIFIED_OFFLINE", "1")

from ddi import phrases                                    # noqa: E402
from ddi.data.cache import NetworkDisabled                 # noqa: E402
from ddi.data.registry import normalise                    # noqa: E402
from ui import ladder                                      # noqa: E402
from webapp.adapters.baseline import BaselineAdapter       # noqa: E402
from webapp.config import Config                           # noqa: E402

from .digest import build_digest                           # noqa: E402
from .sections import build as build_sections             # noqa: E402
from .ground import clean_passage, split_sentences                          # noqa: E402
from .literature import Literature                         # noqa: E402
from .names import get_index                               # noqa: E402,F401
from .narrate import MODEL, narrate_passage, quoted_sentence, _OUTCOME                # noqa: E402
from . import sources as SRC                               # noqa: E402
from .effects import GRADES, best_grade, grade_effects
from .profile import profiles_for     # noqa: E402
from .summarise import summarise                           # noqa: E402
from .supplement import get_supplement                     # noqa: E402

_LOCK = threading.RLock()
_STATE: dict = {}

TIER_MEANING = {
    1: "Interaction documented in DDInter. The record is shown as written; no model is involved.",
    2: "A mechanism rule fired and every premise was retrieved from a cited source.",
    3: "A rule fired but a premise is model-predicted (p ≥ 0.5), or the rule is a group-class rule.",
    4: "Model-only prediction. A weak baseline that does not beat a degree-only baseline.",
}
CATEGORY_ORDER = ["documented", "tier2", "tier3", "tier4", "supplementary", "literature", "none"]
_GENE = re.compile(r"=\s*([A-Za-z0-9_\-/]+)")
_MAJ = re.compile(r"\b(Major|Moderate|Minor)\b")
_SEV = re.compile(r",\s*(Major|Moderate|Minor|Unknown)\)", re.I)


def _state():
    if not _STATE:
        cfg = Config(); cfg.apply_environment()
        _STATE.update(cfg=cfg, baseline=BaselineAdapter(cfg), lit=Literature(), names=get_index())
    return _STATE


def warm_up() -> None:
    """Load the engine (P1 model, store) and the literature index once, before the first request."""
    st = _state()
    with _LOCK:
        try: st["baseline"].check(["warfarin", "fluconazole"])
        except Exception: pass
    st["lit"].retrieve("warfarin", "fluconazole")


# ---------------------------------------------------------------------------------------------
# names
# ---------------------------------------------------------------------------------------------
# v3 (multi-drug QA): exact international (INN/BAN) <-> US (USAN) names of the SAME substance, used only when the store does not know
# the typed name. A fixed table, not a fuzzy match: D1 must never guess, and every substitution is reported on the input row.
NAME_EQUIVALENTS = {
    "paracetamol": "acetaminophen", "acetaminophen": "paracetamol",
    "ciclosporin": "cyclosporine", "cyclosporine": "ciclosporin", "cyclosporin": "cyclosporine",
    "adrenaline": "epinephrine", "epinephrine": "adrenaline", "noradrenaline": "norepinephrine", "norepinephrine": "noradrenaline",
    "salbutamol": "albuterol", "albuterol": "salbutamol", "frusemide": "furosemide",
    "glibenclamide": "glyburide", "glyburide": "glibenclamide", "lignocaine": "lidocaine", "lidocaine": "lignocaine",
    "pethidine": "meperidine", "meperidine": "pethidine", "rifampicin": "rifampin", "rifampin": "rifampicin",
}
# Combination products: one name, several ingredients. The system analyses ingredients, so it asks for them instead of offering a
# look-alike single drug (QA: "co-trimoxazole" was offered "clotrimazole", a different drug).
COMBINATIONS = {
    "co-trimoxazole": ["trimethoprim", "sulfamethoxazole"], "cotrimoxazole": ["trimethoprim", "sulfamethoxazole"],
    "co-amoxiclav": ["amoxicillin", "clavulanate"], "co-codamol": ["codeine", "acetaminophen"], "co-careldopa": ["carbidopa", "levodopa"],
    "co-beneldopa": ["benserazide", "levodopa"], "co-dydramol": ["dihydrocodeine", "acetaminophen"],
}


def resolve_inputs(typed: list[str]) -> tuple[list[dict], list[str]]:
    st = _state(); svc = st["baseline"].services(); names = st["names"]
    rows, usable, seen = [], [], {}
    for t in typed:
        t = " ".join(t.split())
        if not t: continue
        row = dict(typed=t, status="unknown", canonical=None, key=None, suggestions=[], note="")
        t_use = t
        try:
            drug = svc.store.drug_for_name(normalise(t)) or svc.resolve(t)
        except NetworkDisabled:
            drug = None
            row["note"] = "Not in the local name index, and live lookups are off, so no identity was invented for it."
        except Exception as exc:                                              # noqa: BLE001
            drug = None; row["note"] = f"{type(exc).__name__}"
        low = t.lower()
        k_idx = names.key(t) if drug is None else None                          # Indian brand names (Tata 1mg data) and other aliases the name index knows
        if k_idx in names.key_name:
            alt = svc.store.drug_for_name(normalise(names.key_name[k_idx]))
            if alt is not None and alt.identity_status == "verified":
                drug = alt; t_use = names.key_name[k_idx]
                row["note"] = f"“{t}” is a brand or alternate name of {t_use}."
        if drug is None and low in NAME_EQUIVALENTS:
            alt = svc.store.drug_for_name(normalise(NAME_EQUIVALENTS[low]))
            if alt is not None and alt.identity_status == "verified":
                drug = alt; row["note"] = f"“{t}” and “{NAME_EQUIVALENTS[low]}” are two names of the same substance (international and US)."
                t_use = NAME_EQUIVALENTS[low]       # downstream (the engine re-resolves names) gets the name the store knows
        if drug is None and low in COMBINATIONS:
            row.update(note=f"“{t}” is a combination of {' and '.join(COMBINATIONS[low])}; enter the ingredients to analyse them.",
                       suggestions=[{"name": x} for x in COMBINATIONS[low]])
            rows.append(row); continue
        if drug is not None and drug.identity_status == "verified":
            row.update(status="verified", canonical=drug.canonical_name, key=drug.drug_key,
                       sources=sorted({pv.source.split(":")[0] for pv in drug.provenance if pv.kind == "retrieved"}))
            if drug.drug_key in seen:
                row.update(status="merged", note=f"same drug as “{seen[drug.drug_key]}”")
            else:
                seen[drug.drug_key] = t; usable.append(t_use)
        elif drug is not None and drug.identity_status == "ambiguous":
            row.update(status="ambiguous", note="more than one drug matches this name; the system does not choose between them",
                       suggestions=[{"name": names.key_name.get(k, k)} for k in (drug.candidates or [])[:4]])
        else:
            corrected, changed = names.correct(t)
            sug = names.suggest(t, 4)
            if changed and not any(s["input"] == corrected for s in sug):
                k = names.key(corrected)
                if k: sug.insert(0, {"input": corrected, "canonical": names.key_name[k], "key": k, "note": "did you mean"})
            row["suggestions"] = [{"name": s["canonical"]} for s in sug[:4]]
            if not row["note"]: row["note"] = "unknown name — not guessed"
        rows.append(row)
    return rows, usable


# ---------------------------------------------------------------------------------------------
# one pair
# ---------------------------------------------------------------------------------------------
def _guard(text: str) -> str | None:
    return None if phrases.forbidden_hits(text) else text


def _passage_dict(p) -> dict:
    ex = _guard(p.excerpt)
    return dict(level=p.level, kind=p.kind, citation=p.citation, section=p.section, why=p.why.split(": ", 1)[-1],
                excerpt=ex, withheld=ex is None, distance=None if p.distance is None else round(p.distance, 3))


_RULE_DIRS: dict[str, str] | None = None


def _direction(f: dict) -> str | None:
    """The rule's own cited conclusion (rules/pk_rules.v1.yaml `direction`), filled with this finding's drugs and enzyme. The viewer's finding
    card does not carry it; reading it from the rule base keeps the wording the source's, not ours."""
    global _RULE_DIRS
    if _RULE_DIRS is None:
        try:
            import yaml
            doc = yaml.safe_load((ROOT / "rules" / "pk_rules.v1.yaml").read_text()) or {}
            _RULE_DIRS = {t["rule_id"]: t["direction"] for t in (doc.get("templates") or doc.get("rules") or []) if isinstance(t, dict) and t.get("direction")}
        except Exception:
            _RULE_DIRS = {}
    tpl = _RULE_DIRS.get(f.get("rule_id"))
    if not tpl: return None
    gene = next((m.group(1) for pr in f.get("premises", []) for m in [_GENE.search(pr["statement"])] if m), "")
    try: return tpl.format(A=f["perpetrator"], B=f["victim"], E=gene)
    except (KeyError, IndexError): return None


def _clean_lookup(lookup: dict) -> dict:
    """The viewer's lookup block minus severity: the UI contract is that this system never shows a severity."""
    lines = [_SEV.sub(")", ln) for ln in lookup.get("lines", []) if "severity" not in ln.lower()]
    return dict(status=lookup.get("status"), tier=lookup.get("tier"), lines=lines,
                mechanism_text=lookup.get("mechanism_text"), sources_searched=lookup.get("sources_searched"),
                records=lookup.get("records"))


_SEV_SCALE = {"minor": 1, "moderate": 2, "major": 3}


def _severity(lookup: dict) -> dict:
    """DDInter's own severity label for the pair, quoted verbatim with its citation. NOT computed or predicted here: the 1-3 position is
    only DDInter's three-step scale (Minor, Moderate, Major) read as numbers. When DDInter holds several different labels for the pair
    (e.g. combination products) none is picked: the verbatim text is shown and no number is given. No record -> not graded (that says
    nothing about how serious the pair is)."""
    if lookup.get("status") != "documented" or not lookup.get("severity_text"):
        return dict(graded=False, label=None, level=None, scale=3, text=None, source=None, records=[])
    text = str(lookup["severity_text"]).strip()
    labels = {w.lower() for w in re.findall(r"\b(Major|Moderate|Minor)\b", text, re.I)}
    level = _SEV_SCALE[next(iter(labels))] if len(labels) == 1 else None
    return dict(graded=True, label=(next(iter(labels)).capitalize() if len(labels) == 1 else None), level=level, scale=3, text=text,
                source="DDInter 2.0, severity label as recorded", records=[r.get("source") for r in (lookup.get("records") or [])][:4])


def _why(lad: dict, lit_res, sup_routes: list, sup_doc: str | None) -> list[dict]:
    r = []
    for d in lad.get("drugs", []):
        cov = d.get("coverage") or {}
        if cov and all(v == "none" for v in cov.values()):
            r.append(dict(code="no_property_data", text=f"No property data for {d['name']}: no enzyme, transporter, target or class claim was retrieved. "
                                                          "Coverage “none” means no record found, not absence of the property."))
    for p in lad.get("p1", []) or []:
        st_ = p.get("status")
        if st_ == "below_threshold": r.append(dict(code="below_threshold", text=f"{p.get('drug')}: {phrases.BELOW_THRESHOLD}"))
        elif st_ in ("outside_domain", "outside_applicability_domain") or p.get("in_domain") is False:
            r.append(dict(code="outside_domain", text=f"{p.get('drug')}: {phrases.OUTSIDE_DOMAIN}"))
        elif st_ == "missing_independent_substrate":
            r.append(dict(code="model_not_used", text=f"The CYP3A4 model was run for {p.get('drug')}, but the pair has no independently retrieved CYP3A substrate premise, so the prediction cannot enter a rule."))
    ts = lad.get("three_states")
    for s in (ts or {}).get("states", []):
        if s.get("applies"): r.append(dict(code="rule_state", text=s["text"][0].upper() + s["text"][1:] + "."))
    if lit_res.passages and lit_res.passages[0].level == "class" and not any(p.level == "pair" for p in lit_res.passages):
        r.append(dict(code="class_level_only", text="The pair is covered only at class level: the literature monograph names the drugs' classes, not the two drugs."))
    return r


def _category(tiers: list[int], has_sup: bool, has_lit: bool) -> str:
    if 1 in tiers: return "documented"
    for t, c in ((3, "tier3"), (2, "tier2"), (4, "tier4")):
        if t in tiers: return c
    return "supplementary" if has_sup else "literature" if has_lit else "none"


_ADVICE = re.compile(r"\b(should|avoid|monitor\w*|recommend\w*|consider|advis\w*|caution|careful\w*)\b", re.I)


_HEAD = re.compile(r"^.*?\b(?:Clinical Impact|Intervention|Prevention or Management)\s*:\s*", re.S)
_LEAD_NUM = re.compile(r"^\d+(?:\.\d+)+\s+[A-Z][A-Za-z\- ]{2,40}?\s+(?=[A-Z][a-z]+ )")
_LEAD_LABEL = re.compile(r"^[A-Z][A-Za-z0-9\-, ()]{2,60}?\s?:\s+(?=[A-Z])")
_LEAD_HEAD = re.compile(r"^[A-Z][a-z]+(?: [a-z]+)? on Other Drugs [A-Z][a-z]+\s+(?=[A-Z])")           # a label heading fused to the sentence: "Amlodipine on Other Drugs Simvastatin Co-administration…"
_FOOTNOTE = re.compile(r"(?<=[A-Za-z\)])([.,])\d{1,3}(?:,\d{1,3})*(?=\s|$)")                        # reference numbers glued to a word: "arrhythmias.26,27"


def _tidy(sent: str) -> str:
    sent = _LEAD_HEAD.sub("", sent, count=1)
    return _FOOTNOTE.sub(r"\1", sent).strip()
_GLUED = re.compile(r"\(See [^)]*\)\s+[A-Z]|\s[A-Z][a-z]{3,}[a-z\- ]{0,30}\s:\s+[A-Z]")      # two label entries fused into one "sentence"
# Passages whose only tie to the pair is "the text names both drugs" sit inside a monograph about someone else's pair (a lithium or
# colchicine chapter that mentions the second drug in passing). They stay available as literature, but are never quoted as this pair's effect.
_STRONG_WHY = ("monograph title names both drugs", "label of one drug names the other")


def _effects(lit, res, a: str, b: str, limit: int = 2) -> list[dict]:
    """Verbatim sentences from the pair's cited passages that state what was observed (levels, effects, events). Never generated and never
    a prediction: the text is copied, with its citation. Advice sentences are skipped; this report passes on what was reported."""
    A, B = lit.names.aliases(a), lit.names.aliases(b)
    cands = []
    for ps in lit.select(res, 3):
        if ps.level != "pair" or phrases.forbidden_hits(ps.text) or not any(w in ps.why for w in _STRONG_WHY): continue
        for sent in split_sentences(clean_passage(ps.text)):
            sent = _LEAD_NUM.sub("", _HEAD.sub("", sent, count=1)).strip()
            sent = _LEAD_LABEL.sub("", sent, count=1)
            sent = _tidy(sent)
            if re.match(r"^(Table|Figure|Examples?)\b", sent) or sent.count(",") >= 8 or _GLUED.search(sent): continue   # tables, name lists and run-together label entries are not a finding
            n = len(sent.split())
            if n < 6 or n > 70 or not _OUTCOME.search(sent) or _ADVICE.search(sent) or _MAJ.search(sent) or _guard(sent) is None: continue
            low = sent.lower()
            hits = sum(any(x in low for x in al) for al in (A, B))
            if hits < 2: continue                      # a quote must name both drugs, or it is about someone else's pair
            cands.append((-(2 * hits + (1 if re.search(r"reported|observed|increase|decrease|bleed|toxicity|auc|concentration", low) else 0)), -n, sent, ps))
    out = []
    for _, _, sent, ps in sorted(cands, key=lambda c: c[:2]):
        if any(sent == e["quote"] for e in out): continue
        out.append(dict(quote=sent, citation=ps.citation, section=ps.section, why=ps.why.split(': ', 1)[-1], level=ps.level))
        if len(out) == limit: break
    return out


@functools.lru_cache(maxsize=1)
def _intended_supplement() -> dict:
    import csv
    path = Path(__file__).resolve().parent / "curated" / "intended_supplement.csv"
    if not path.is_file(): return {}
    rows = csv.DictReader(l for l in open(path, encoding="utf-8") if not l.startswith("#"))
    return {(r["enhancer"].strip().lower(), r["partner"].strip().lower()): r for r in rows}


def align_keys(names: tuple[str, str], pair_key: tuple[str, str], key_of) -> dict[str, str]:
    """drug_key -> display name for the two drugs of a pair.

    `pair_key` is sorted by key (invariant 1) while `names` follows the user's input order, so pairing them by position labels the wrong drug
    whenever the two orders differ (found 2026-12-09: warfarin + econazole showed "warfarin ... inhibitor of CYP3A4"). Each name is looked up
    instead; if the lookup does not return exactly the pair's two keys, the old positional pairing is kept and nothing new is claimed."""
    got = {key_of(names[0]): names[0], key_of(names[1]): names[1]}
    if set(got) == set(pair_key) and None not in got: return got
    return {pair_key[0]: names[0], pair_key[1]: names[1]}


def build_pair(svc, out: dict, pair: dict) -> dict:
    st = _state(); lit = st["lit"]; sup = get_supplement()
    lad = ladder.pair_ladder(svc, out, pair)
    a, b = lad["names"]; ka, kb = lad["pair_key"]
    t0 = time.perf_counter()
    res = lit.retrieve(a, b)
    t_lit = time.perf_counter() - t0
    sup_doc = sup.documented(ka, kb) if sup else None
    routes = sup.routes(ka, kb) if sup else []
    nm = align_keys((a, b), (ka, kb), get_index().key)
    sup_routes = [dict(text=(f"{nm[r.perpetrator]} is annotated as an {r.action} of {r.gene} and {nm[r.victim]} as a substrate: a possible route "
                             f"from {nm[r.perpetrator]} to {nm[r.victim]}. DrugBank does not grade potency, so this is a route the annotations admit, "
                             f"not a quantified effect."),
                       gene=r.gene, mechanism=r.mechanism, perpetrator=nm[r.perpetrator], victim=nm[r.victim], flags=r.flags, source=r.source) for r in routes]
    tiers = list(lad.get("tiers") or [])
    cat = _category(tiers, bool(sup_doc or routes), res.has_evidence)
    findings = [dict(rule_id=f["rule_id"], mechanism=f["mechanism"], perpetrator=f["perpetrator"], victim=f["victim"], citation=f.get("citation"),
                     premises=[dict(statement=p["statement"], kind=p["kind"], source=p["source"], as_of=p.get("as_of"),
                                    strength=p.get("strength"), probability=(round(p["confidence"], 3) if p.get("kind") == "predicted" and p.get("confidence") is not None else None))
                               for p in f.get("premises", [])],
                     exceptions=list(f.get("exceptions", []))[:5], tier=f.get("tier"), framing=f.get("framing"), direction=_direction(f))
                for f in lad.get("findings", [])]
    for f in findings:
        f["gene"] = next((m.group(1) for pr in f["premises"] for m in [_GENE.search(pr["statement"])] if m), None)
        f["weakest"] = "predicted" if any(pr["kind"] == "predicted" for pr in f["premises"]) else "retrieved"
    # v3 (multi-drug QA: ritonavir + darunavir): a finding that IS the purpose of a deliberate combination is framed as the intended
    # effect, from the app-layer supplement ddiplus/curated/intended_supplement.csv (awaiting human review). Tier and finding unchanged.
    for f in findings:
        row = _intended_supplement().get((f["perpetrator"].lower(), f["victim"].lower()))
        if row and f["framing"] != "intended_effect" and f["mechanism"] == row["mechanism"] and (f["gene"] or "").upper().startswith(row["target"].upper()):
            f["framing"] = "intended_effect"
            f["intended"] = dict(rationale=row["rationale"], citation=row["citation"], curated_by=row["curated_by"])
    # v3 (multi-drug QA: simvastatin + rifampin): two cited mechanisms can point in opposite directions for the same victim. Both stay
    # shown; this note says so, so the reader does not take either one as the net effect. It adds no claim of its own.
    direction_notes = []
    for perp, vic in sorted({(f["perpetrator"], f["victim"]) for f in findings}):
        ds = [f["direction"] or "" for f in findings if f["perpetrator"] == perp and f["victim"] == vic]
        if any("increase" in d for d in ds) and any("decrease" in d for d in ds):
            direction_notes.append(f"The mechanisms above point in opposite directions for {vic}: one would raise its exposure and another "
                                   f"would lower it. They are shown as cited; the net effect of {perp} on {vic} is not assessed here.")
        f["predicted_p"] = next((pr["probability"] for pr in f["premises"] if pr["kind"] == "predicted" and pr["probability"] is not None), None)
    why = _why(lad, res, routes, sup_doc)
    if any(t in tiers for t in (2, 3, 4)): why = []                       # a mechanism was found: nothing to explain
    elif tiers == [1]: why = [w for w in why if w["code"] in ("no_property_data", "rule_state", "class_level_only")]
    seen_w, uniq = set(), []
    for w in why:
        if w["text"] not in seen_w: seen_w.add(w["text"]); uniq.append(w)
    why = uniq
    absence = []
    if not tiers:
        srcs = (lad.get("lookup") or {}).get("sources_searched") or ["DDInter2"]
        if (lad.get("lookup") or {}).get("status") != "documented": absence.append(phrases.no_record(srcs))
        absence.append(phrases.NO_MECHANISM)
        absence = [x for x in absence if x]
    effects = _effects(lit, res, a, b)
    drugs_cov = {d["name"]: ("none" if all(v == "none" for v in (d.get("coverage") or {}).values()) else "partial") for d in lad.get("drugs", [])}
    return dict(
        names=[a, b], keys=[k for n in (a, b) for k, v in nm.items() if v == n][:2] or [ka, kb], category=cat, rank=CATEGORY_ORDER.index(cat), tiers=tiers, summary=lad.get("summary"),
        tier_meaning={str(t): TIER_MEANING[t] for t in tiers},
        documented=_clean_lookup(lad.get("lookup") or {}), severity=_severity(lad.get("lookup") or {}),
        findings=findings, template=[_SEV.sub(")", ln) for ln in lad.get("rule_lines", []) if "severity" not in ln.lower()],
        p1=[dict(drug=p.get("drug"), status=p.get("status"), property=p.get("property"), probability=(round(p["probability"], 3) if p.get("probability") is not None else None),
                 threshold=round(p["threshold"], 3) if p.get("threshold") is not None else None, in_domain=p.get("in_domain"),
                 max_train_tanimoto=(round(p["max_train_tanimoto"], 2) if p.get("max_train_tanimoto") is not None else None)) for p in (lad.get("p1") or [])],
        supplement=dict(documented=sup_doc, routes=sup_routes, available=sup is not None, source=("DrugBank 5.1 annotation (academic export); potency not graded")),
        literature=dict(passages=[_passage_dict(p) for p in lit.select(res, 3)], more=max(0, len(res.passages) - 3),
                        related=[_passage_dict(p) for p in res.related], corrected=res.corrected, seconds=round(t_lit, 3),
                        levels={lv: sum(1 for p in res.passages if p.level == lv) for lv in ("pair", "class")}),
        narrations=[], effects=effects, why=why, absence=absence, coverage=drugs_cov, disagreements=list(lad.get("disagreements") or []), direction_notes=direction_notes,
        drug_rows=[dict(name=d["name"], rows=[dict(field=r["field"], value=r["value"], strength=r.get("strength"), source=r.get("source"), as_of=r.get("as_of")) for r in d.get("rows", [])][:14]) for d in lad.get("drugs", [])])


def narrate_pair(a: str, b: str, *, max_passages: int = 2) -> list[dict]:
    """BioMistral plain-words rewrite of the pair's best passages. Every sentence is grounded or replaced by a verbatim quote."""
    st = _state(); lit = st["lit"]
    res = lit.retrieve(a, b)
    A, B = lit.names.aliases(a), lit.names.aliases(b)
    out = []
    for i, p in enumerate(lit.select(res, max_passages), 1):
        if phrases.forbidden_hits(p.text): continue
        n = narrate_passage(f"P{i}", a, b, p.text, [A, B], level=p.level, classes=[lit.names.classes(a), lit.names.classes(b)])
        text = _guard(n.text)
        if text is None: continue
        out.append(dict(pid=n.pid, text=text, mode=n.mode, attempts=n.attempts, citation=p.citation, section=p.section, seconds=round(n.seconds, 1)))
    return out


# ---------------------------------------------------------------------------------------------
# the report
# ---------------------------------------------------------------------------------------------
def _network(pairs: list[dict], drug_names: list[str]) -> dict:
    n = len(drug_names); cx, cy, r = 190, 175, 112
    nodes = []
    for i, d in enumerate(drug_names):
        ang = 2 * math.pi * i / max(n, 1) - math.pi / 2
        x, y = cx + r * math.cos(ang), cy + r * math.sin(ang)
        c = math.cos(ang)
        nodes.append(dict(name=d, x=round(x, 1), y=round(y, 1), lx=round(x + 14 * c, 1), ly=round(y + 20 * math.sin(ang) + 4, 1),
                          anchor="start" if c > 0.35 else "end" if c < -0.35 else "middle"))
    return dict(nodes=nodes, edges=[dict(a=p["names"][0], b=p["names"][1], category=p["category"], idx=i) for i, p in enumerate(pairs)])


def analyse(typed: list[str]) -> dict:
    started = time.perf_counter()
    st = _state(); timeline = []
    typed = [t for t in typed if t.strip()][:8]
    with _LOCK:
        t = time.perf_counter()
        rows, usable = resolve_inputs(typed)
        timeline.append(dict(stage="Identity resolution (D1)", seconds=round(time.perf_counter() - t, 2)))
        report = dict(request_id=uuid.uuid4().hex[:10], created_utc=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                      inputs=rows, pairs=[], llm=dict(model=MODEL), prototype="Research prototype, not for clinical use.")
        if len(usable) < 2:
            report.update(error="Fewer than two names resolved to a verified drug, so no pair can be analysed.", timeline=timeline, counts={}, network=dict(nodes=[], edges=[]))
            return report
        t = time.perf_counter()
        chk = st["baseline"].check(usable)
        out = chk["output"]; svc = st["baseline"].services()
        timeline.append(dict(stage="DDInter lookup, retrieved properties, gated P1, rules, X1 tiers", seconds=round(time.perf_counter() - t, 2)))
        t = time.perf_counter()
        report["pairs"] = [build_pair(svc, out, pair) for pair in out["pairs"]]
        timeline.append(dict(stage="Literature retrieval and DrugBank supplement", seconds=round(time.perf_counter() - t, 2)))
        report["coverage"] = ladder.header(out)
    pairs = report["pairs"]
    for i, p in enumerate(pairs): p["idx"] = i
    # `category` is a pair's strongest evidence, so a pair with a tier and also a DrugBank annotation counts under its tier only. The
    # `*_only` keys are those category counts; `with_supplement` / `with_literature` count every pair that has that evidence at all, which is
    # what the tier cards show. The two are different questions, so they carry different names.
    only = {"supplementary": "supplementary_only", "literature": "literature_only"}
    report["counts"] = dict(pairs=len(pairs), **{only.get(c, c): sum(1 for p in pairs if p["category"] == c) for c in CATEGORY_ORDER},
                            with_supplement=sum(1 for p in pairs if p["supplement"]["documented"] or p["supplement"]["routes"]),
                            with_literature=sum(1 for p in pairs if p["literature"]["passages"]),
                            with_mechanism=sum(1 for p in pairs if any(t in p["tiers"] for t in (2, 3, 4))))
    names_in_pairs = sorted({n for p in pairs for n in p["names"]})
    report["network"] = _network(pairs, names_in_pairs)
    timeline.append(dict(stage="Total", seconds=round(time.perf_counter() - started, 2)))
    report["timeline"] = timeline
    report["drug_profiles"] = profiles_for(pairs)
    report.update(SRC.build(report))
    for p in pairs:                                                         # effect grades need the source numbers SRC just assigned
        p["effect_grades"] = grade_effects(p)
        p["effect_best"] = best_grade(p["effect_grades"])
    report["effect_grades"] = {g: dict(label=l, meaning=m) for g, (l, m) in GRADES.items()}
    report["digest"] = build_digest(report)
    report["summary_sections"] = build_sections(report["pairs"], [n["name"] for n in (report.get("network") or {}).get("nodes", [])] or list(names))
    report["summary"] = summarise(report["digest"], use_llm=False)          # deterministic; upgraded by BioMistral on request
    return report
