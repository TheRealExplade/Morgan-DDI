"""Server-side rendering of the report (the same HTML is shown in the app and saved as a standalone file)."""
from __future__ import annotations

import json
from pathlib import Path

import re

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape

from .analyse import TIER_MEANING

ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent
ENV = Environment(loader=FileSystemLoader(HERE / "templates"), autoescape=select_autoescape(["html"]))
TIER_MEANING_STR = {str(k): v for k, v in TIER_MEANING.items()}


def pair_links(text: str, digest: dict) -> Markup:
    """Escape a summary sentence and turn each pair it names ("a + b") into a link to that pair's detail. One pass over a single
    alternation, so a shorter pair name can never match inside a longer one that was already linked."""
    labels = {}
    for g in digest.get("groups", []):
        for r in g.get("refs", []): labels[str(escape(r["label"]))] = r["idx"]
    for b in digest.get("pair_briefs", []): labels[str(escape(b["label"]))] = b["idx"]
    out = str(escape(text))
    if not labels: return Markup(out)
    rx = re.compile("|".join(re.escape(k) for k in sorted(labels, key=len, reverse=True)))
    return Markup(rx.sub(lambda m: f'<a class="pairlink" href="#pair-{labels[m.group(0)]}" data-goto="{labels[m.group(0)]}">{m.group(0)}</a>', out))


ENV.filters["linkpairs"] = pair_links

_ENZ_HUE = {"CYP3A4": 212, "CYP3A5": 232, "CYP2C9": 28, "CYP2C19": 340, "CYP2C8": 52, "CYP2D6": 150, "CYP1A2": 275, "CYP2B6": 185, "CYP2E1": 95}


def enzyme_hue(gene: str) -> int:
    """A fixed hue per enzyme or transporter, so CYP2C9 and CYP2C19 never look alike. Hue names the protein only; it never encodes risk."""
    g = (gene or "").upper().replace(" ", "")
    if g in _ENZ_HUE: return _ENZ_HUE[g]
    import zlib
    return zlib.crc32(g.encode()) % 360


ENV.filters["enzhue"] = enzyme_hue


def _load(name: str) -> dict | None:
    p = ROOT / "results" / name
    return json.loads(p.read_text()) if p.exists() else None


def _pct(x) -> str:
    return "—" if x is None else f"{100 * x:.1f}%"


def perf_rows() -> list[dict]:
    rows = []
    rag, llm, sup = _load("rag_eval.json"), _load("llm_eval.json"), _load("supplement_eval.json")
    if rag:
        b, n, ro, cl = rag["baseline"], rag["new"], rag["robustness"], rag["class_level"]
        rows += [
            dict(what="Right Stockley's monograph found, 813 documented pairs", before=_pct(b["useful_evidence"]), after=_pct(n["useful_evidence"]),
                 src="scripts/eval_rag.py → results/rag_eval.json (labels are the monograph titles the pairs came from)"),
            dict(what="Pairs with no documenting monograph that still received context (400 random pairs)", before=_pct(b["negatives_given_context"]),
                 after=f"{_pct(n['negatives_pair_level'])} pair-level + {_pct(n['negatives_class_level'])} class-level",
                 src="same; the stock pipeline's L2 ≤ 0.70 cut-off vs name + title evidence gate"),
            dict(what="Chunks handed to the model that name neither drug", before=_pct(b["irrelevant_chunk_share"]), after="0% by construction", src="same"),
            dict(what="Recall after a one-letter typo in both names (250 pairs)", before=_pct(ro["typo_dense_baseline"]), after=_pct(ro["typo_new"]), src="same"),
            dict(what="Class-level pairs reached (600 expanded pairs; built from the same titles, so this tests the mechanism, not generalisation)",
                 before=_pct(cl["baseline_hit"]), after=_pct(cl["new_hit"]), src="same"),
        ]
    if llm:
        rows.append(dict(what=f"BioMistral output usable by a reader ({llm['narrations']} passages, {llm['pairs']} pairs)", before="0 of 23: empty reply (explainer prompt)",
                         after=f"{_pct(llm['final_rewritten_by_biomistral'])} rewritten, {_pct(llm['final_quoted_fallback'])} verbatim quote; unsupported sentences shown: {llm['shipped_llm_sentences_failing_recheck']}",
                         src="scripts/eval_llm.py → results/llm_eval.json; unaided first attempt passing the grounding filter: " + _pct(llm["unaided_first_attempt_passes_filter"])))
    if sup:
        d, m, u = sup["documented_reach"], sup["morgan"], sup["union"]
        rows += [
            dict(what="Pairs with a documented record (813 Stockley's pairs)", before=_pct(d["morgan_ddinter"]) + " (DDInter)", after=_pct(d["union"]) + " (+ DrugBank, supplementary)",
                 src="scripts/eval_supplement.py → results/supplement_eval.json"),
            dict(what=f"CYP enzyme named that the monograph supports ({sup['cyp_checkable_pairs']} checkable pairs): recall", before=_pct(m["recall"]), after=_pct(u["recall"]), src="same"),
            dict(what="… and precision of those enzyme claims", before=_pct(m["precision"]), after=_pct(u["precision"]), src="same"),
        ]
    rows += [
        dict(what="P1 CYP3A4 gate (paper, Table III)", before="—", after="262 emitted, precision 0.885, clustered lower bound 0.816", src="Morgan-DDI models/p1-chembl-cyp3a4-v1 (verified)"),
        dict(what="Pair model P2 vs degree-only baseline (seen drugs)", before="—", after="P2 0.748 < degree 0.795 AUROC: kept as a weak Tier 4 baseline", src="Morgan-DDI reports/bootstrap_widths.md (verified)"),
    ]
    return rows


def _ctx(data: dict) -> dict:
    return dict(data, tier_meaning=TIER_MEANING_STR)


def body_html(data: dict) -> str:
    return ENV.get_template("_report_body.html").render(**_ctx(data))


def standalone_html(data: dict) -> str:
    from .redact import export_safe
    data = export_safe(data)                                    # a downloaded report never carries restricted text
    css = (HERE / "static" / "style.css").read_text()
    js = (HERE / "static" / "app.js").read_text()
    title = " × ".join(n["name"] for n in data.get("network", {}).get("nodes", [])) or "report"
    return ENV.get_template("standalone.html").render(**_ctx(data), css=css, js=js, names_title=title, standalone=True,
                                                      data_json=json.dumps(data).replace("</", "<\\/"))


def summary_html(digest: dict, summary: dict) -> str:
    """The written summary block alone, rendered by the same partial the full report includes."""
    return ENV.get_template("_summary.html").render(digest=digest, summary=summary)
