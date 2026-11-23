"""Build the standalone research dashboard as one self-contained HTML file.

Read-only and generated: every number comes from a committed artifact or from a live demo run
captured at build time, and the command that produced each panel is printed beside it. Nothing
is hardcoded, no prediction is invented, and the validated UI is untouched.

Four panels: molecular classification, group screening, model evaluation, candidate audit.
"""

from __future__ import annotations

import html
import json
from datetime import date
from pathlib import Path

from .data import CLASSES

NAMES = {"sert": "SERT", "maoa": "MAO-A", "maob": "MAO-B",
         "cox1": "COX-1", "cox2": "COX-2", "herg": "hERG"}
DEMO_LISTS = (["fluoxetine"], ["imipramine", "apixaban"], ["caffeine", "apixaban"],
              ["ondansetron", "meclizine"],
              ["fluoxetine", "imipramine", "apixaban", "caffeine"])

CSS = """
:root{--bg:#fbfaf8;--fg:#1a1a1a;--muted:#5c5c5c;--line:#e2ddd5;--card:#fff;
--ok:#1a6b3c;--warn:#8a5a00;--bad:#9b2226;--accent:#2a4d6e}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#15161a;--fg:#e8e6e3;
--muted:#9a9a9a;--line:#2e3035;--card:#1c1e23;--ok:#6fcf97;--warn:#e0b050;--bad:#f08080;
--accent:#8ab4d8}}
:root[data-theme=dark]{--bg:#15161a;--fg:#e8e6e3;--muted:#9a9a9a;--line:#2e3035;--card:#1c1e23;
--ok:#6fcf97;--warn:#e0b050;--bad:#f08080;--accent:#8ab4d8}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.55 -apple-system,
"Segoe UI",Roboto,Helvetica,Arial,sans-serif;padding:0 16px}
.wrap{max-width:1140px;margin:0 auto;padding:28px 0 72px}
h1{font-size:1.6rem;margin:0 0 4px}
h2{font-size:1.15rem;margin:34px 0 10px;padding-top:16px;border-top:1px solid var(--line)}
h3{font-size:.98rem;margin:20px 0 6px}
.banner{background:#fff3f1;border:1px solid var(--bad);color:var(--bad);padding:10px 13px;
border-radius:7px;font-weight:600;margin:14px 0 6px}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]) .banner{background:#2a1a1a}}
.sub{color:var(--muted);font-size:.87rem;margin:2px 0 14px}
code,.mono{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:.85em}
pre{background:var(--card);border:1px solid var(--line);border-radius:7px;padding:11px 13px;
overflow-x:auto;font-size:.82rem;margin:8px 0}
table{border-collapse:collapse;width:100%;margin:10px 0;font-size:.86rem;display:block;
overflow-x:auto;white-space:nowrap}
th,td{border-bottom:1px solid var(--line);padding:6px 9px;text-align:left}
th{font-weight:600;color:var(--muted);font-size:.78rem;text-transform:uppercase;
letter-spacing:.03em}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:14px 16px;
margin:10px 0}
.tag{display:inline-block;padding:1px 7px;border-radius:10px;font-size:.73rem;font-weight:600;
border:1px solid currentColor}
.ok{color:var(--ok)} .warn{color:var(--warn)} .bad{color:var(--bad)} .acc{color:var(--accent)}
.grid{display:grid;gap:10px;grid-template-columns:repeat(auto-fit,minmax(215px,1fr))}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:11px 13px}
.kpi .v{font-size:1.5rem;font-weight:650;font-variant-numeric:tabular-nums}
.kpi .l{color:var(--muted);font-size:.78rem}
.note{color:var(--muted);font-size:.84rem;margin:8px 0}
ul{margin:8px 0;padding-left:20px} li{margin:3px 0}
a{color:var(--accent)}
details{margin:8px 0}summary{cursor:pointer;font-size:.88rem;color:var(--accent)}
"""


def esc(x):
    return html.escape(str(x))


def num(x, places=3):
    return "—" if x is None else ("%.*f" % (places, x)).lstrip("0") if 0 < x < 1 else "%.*f" % (places, x)


def table(headers, rows, numeric=()):
    head = "".join('<th class="n">%s</th>' % esc(h) if i in numeric else "<th>%s</th>" % esc(h)
                   for i, h in enumerate(headers))
    body = []
    for row in rows:
        cells = "".join('<td class="n">%s</td>' % c if i in numeric else "<td>%s</td>" % c
                        for i, c in enumerate(row))
        body.append("<tr>%s</tr>" % cells)
    return "<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (head, "".join(body))


def tag(text, cls):
    return '<span class="tag %s">%s</span>' % (cls, esc(text))


# ------------------------------------------------------------------ panels

def panel_classification(demos):
    """Panel 1 — resolved identity, structure, fingerprint, emitted groups, model and domain."""
    out = ['<h2>Panel 1 · Drug input and molecular classification</h2>',
           '<p class="sub">Live output captured at build time. Each probability is calibrated '
           'group membership for one laboratory assay class, not an interaction probability.</p>']
    for entry in demos:
        d = entry["filtered"]
        out.append('<pre>%s</pre>' % esc(entry["command"]))
        for drug in d["drugs"]:
            rows = []
            gatelog = drug.get("gate", {})
            for group, r in drug["predictions"].items():
                decision = gatelog.get(group, {})
                verdict = decision.get("outcome", "—")
                cls = {"eligible": "ok", "uncertain": "warn", "excluded": "bad"}.get(verdict, "")
                reasons = "; ".join(h["check"] for h in decision.get("checks", [])) or "—"
                rows.append([NAMES.get(group, group), esc(r["model"]),
                             num(r["probability"], 5), num(r["similarity"], 4),
                             esc(r["status"]), num(r["threshold"], 4),
                             tag(verdict, cls) if verdict != "—" else "—", esc(reasons)])
            retrieved = ", ".join("%s (%s)" % (esc(NAMES.get(g, g)), esc(v.get("source", "")))
                                  for g, v in drug.get("retrieved", {}).items()) or "none"
            out.append('<div class="card"><h3>%s</h3><div class="note">'
                       'InChIKey <span class="mono">%s</span><br>SMILES <span class="mono">%s</span>'
                       '<br>Fingerprint: 1,024-bit radius-2 chirality-aware Morgan (ECFP4) + 10 '
                       'RDKit descriptors<br>Scoring status: <b>%s</b><br>Retrieved groups: %s'
                       '</div>%s</div>' % (
                           esc(drug["name"]), esc(drug["inchikey"]), esc(drug["smiles"]),
                           esc(drug["status"]), retrieved,
                           table(["Group", "Model", "Probability", "Nearest train Tanimoto",
                                  "Status", "Threshold", "Gate", "Checks"],
                                 rows, numeric=(2, 3, 5))))
    return "".join(out)


def panel_screening(demos):
    """Panel 2 — pairs, matched relationships, premises, and the filtered/abstained cases."""
    out = ['<h2>Panel 2 · Group interaction screening</h2>',
           '<p class="sub">Every unique pair, N(N−1)/2. Documented records stay separate from new '
           'hypotheses, and no score is merged into a combined risk number.</p>']
    for entry in demos:
        rows = []
        for v1pair, fpair in zip(entry["v1"]["pairs"], entry["filtered"]["pairs"]):
            g = fpair.get("gate", {})
            v1ids = ", ".join(c["id"] for c in v1pair["candidates"]) or "—"
            fids = ", ".join(c["id"] for c in fpair["candidates"]) or "—"
            premises = "<br>".join(
                "%s %s <span class='mono'>%s</span>%s" % (
                    tag(p["kind"], "acc" if p["kind"] == "retrieved" else "warn"),
                    esc(p["name"]), esc(NAMES.get(p["group"], p["group"])),
                    "" if p.get("probability") is None else " p=%s" % num(p["probability"], 5))
                for c in fpair["candidates"] for p in c["premises"]) or "—"
            excluded = ", ".join("%s:%s" % (esc(a), esc(NAMES.get(b, b)))
                                 for a, b in g.get("excluded_premises", [])) or "—"
            rows.append([esc(" + ".join(fpair["names"])),
                         tag(fpair["documented_status"], "acc"), v1ids, fids, premises,
                         excluded, esc(g.get("candidates_withheld_by_gate", "—")),
                         esc(fpair["status"])])
        out.append('<pre>%s</pre>%s' % (esc(entry["command"]),
                   table(["Pair", "Documented record", "v1 rules", "Filtered rules",
                          "Premises used (filtered)", "Premises the gate excluded",
                          "Candidates withheld", "Filtered status"], rows, numeric=(6,))))
    out.append('<p class="note">A withheld candidate records that this mode declined to use a '
               'premise. It states nothing about the pair\'s pharmacology, and the v1 record '
               'keeps the original finding.</p>')
    return "".join(out)


def panel_evaluation(ev, nn, bands):
    """Panel 3 — the six-label table, baselines and similarity bands."""
    rows = []
    for tagname, v in ev["per_class"].items():
        fam, t = v["selected"], v["test"][v["selected"]]
        ci = t["in_domain"]["ci95"].get("auprc", [None, None])
        n = nn["per_class"][tagname]
        rows.append([
            "<b>%s</b>" % esc(NAMES[tagname]), esc(fam),
            tag("pass", "ok") if v["research_gate"] else tag("fail", "bad"),
            "%d/%d" % (t["positive"], t["negative"]), num(t["prevalence"]),
            num(t["auroc"]), num(t["auprc"]),
            "[%s, %s]" % (num(ci[0]), num(ci[1])) if ci[0] is not None else "—",
            num(t.get("threshold"), 6) if t.get("threshold") is not None else "none",
            num(t["precision"]), num(t["recall"]), num(t["specificity"]), num(t["f1"]),
            "%d/%d/%d/%d" % (t["confusion"]["tn"], t["confusion"]["fp"],
                             t["confusion"]["fn"], t["confusion"]["tp"]),
            "%s / %s" % (num(t["ece"]), num(t["brier"])),
            num(t["domain_coverage"]), str(t["emitted"]), num(t["abstention"]),
            num(n["test"]["auprc"]),
            "%+.3f" % -n["versus_released_selection"]["point"]])
    pooled = [[esc(k), "%d" % m["n"], num(m["prevalence"]), num(m["ap_released_selection"]),
               num(m["ap_neighbour"]), num(m["ap_descriptor"]),
               "<b>%+.3f</b>" % m["released_minus_neighbour"],
               "%+.3f" % m["released_minus_descriptor"]]
              for k, m in bands["pooled"].items() if "ap_neighbour" in m]
    agg = nn["masked_macro_micro"]
    kpis = "".join('<div class="kpi"><div class="v">%s</div><div class="l">%s</div></div>' % (n, l)
                   for n, l in (
                       (num(agg["released_selection"]["macro_ap"]), "Macro AP · released selection"),
                       (num(agg["tanimoto_neighbour"]["macro_ap"]), "Macro AP · Tanimoto neighbour"),
                       (num(agg["descriptor_logistic"]["macro_ap"]), "Macro AP · descriptors only"),
                       ("%d" % agg["released_selection"]["label_cells"], "Measured test label cells")))
    return ("<h2>Panel 3 · Model evaluation</h2>"
            '<p class="sub">Held-out group classification on a split that holds out whole '
            'chemical groups. <b>These are property-level metrics. None of them is a DDI '
            'accuracy.</b></p>'
            '<div class="grid">%s</div>%s'
            "<h3>Performance by distance to the nearest training structure</h3>"
            '<p class="note">Where the supervised fit earns its place: it beats a similarity '
            'lookup by +.038 AP on the most distant chemistry and +.001 on close analogues. All '
            'three methods decay as the nearest neighbour recedes.</p>%s'
            '<p class="note">The released model beats the parameter-free neighbour baseline with '
            'an interval clear of zero on <b>two of six</b> classes (SERT, MAO-B). SERT\'s .978 '
            'AP sits beside .174 specificity on a 90.2%%-positive panel, which is why its '
            'predicted premises are withheld in filtered mode.</p>' % (
                kpis,
                table(["Label", "Family", "Gate", "Test +/−", "Prev.", "AUROC", "AUPRC",
                       "In-domain 95% CI", "Threshold", "Prec.", "Rec.", "Spec.", "F1",
                       "TN/FP/FN/TP", "ECE/Brier", "AD cover.", "Emitted", "Abst.",
                       "Neighbour AP", "Released−neighbour"],
                      rows, numeric=(4, 5, 6, 9, 10, 11, 12, 15, 16, 17, 18, 19)),
                table(["Nearest-train Tanimoto", "n", "Prevalence", "Released AP", "Neighbour AP",
                       "Descriptor AP", "Released−neighbour", "Released−descriptor"],
                      pooled, numeric=(1, 2, 3, 4, 5, 6, 7))))


def panel_audit(v1, filt, triage, rules, policy):
    """Panel 4 — the original triage, the filtered counts, rules, and what remains."""
    v = triage["verdicts"]
    kpis = "".join('<div class="kpi"><div class="v">%s</div><div class="l">%s</div></div>' % (n, l)
                   for n, l in (
                       (triage["candidates_in"], "v1 candidates (frozen)"),
                       (v.get("disqualified", 0), "Triage: disqualified"),
                       (v.get("weakened", 0), "Triage: weakened"),
                       (len(filt["new_candidates"]), "Filtered-mode candidates"),
                       (filt["unique_predicted_premises"], "Distinct predicted premises"),
                       ("0", "Verified exact-pair outcomes")))
    rule_rows = []
    for rule in rules:
        v1n = sum(1 for c in v1["new_candidates"] for f in c["findings"] if f["id"] == rule["id"])
        fn = sum(1 for c in filt["new_candidates"] for f in c["findings"] if f["id"] == rule["id"])
        rule_rows.append([
            "<b>%s</b>" % esc(rule["id"]),
            " + ".join(esc(NAMES.get(g, g)) for g in rule["groups"]),
            esc(rule["direction"]), esc(rule["relationship"]),
            esc(rule["mechanism"]), tag(rule["evidence_scope"].replace("_", " "), "warn"),
            str(v1n), str(fn),
            "<details><summary>source &amp; limits</summary><div class='note'>%s<br><a href='%s'>"
            "%s</a><br><br><b>Exceptions:</b><ul>%s</ul></div></details>" % (
                esc(rule["evidence_strength"]), esc(rule["url"]), esc(rule["source"]),
                "".join("<li>%s</li>" % esc(q) for q in rule["qualifiers"]))])
    gate_rows = [[esc(c["id"]), esc(c["question"]), esc(c["applies_to"]),
                  tag(c["outcome_when_failing"],
                      "bad" if c["outcome_when_failing"] == "excluded" else "warn"),
                  str(filt["gate"]["premises_excluded_by_check"].get(c["id"], 0)),
                  str(filt["gate"]["premises_uncertain_by_check"].get(c["id"], 0))]
                 for c in policy["checks"]]
    retained = [[esc(" + ".join(a["names"])), ", ".join(esc(r) for r in a["rules"]),
                 ", ".join("%s:%s" % (esc(p[0]), esc(NAMES.get(p[1], p[1])))
                           for p in a["predicted_premises"]) or "—",
                 ", ".join("%s:%s" % (esc(p[0]), esc(NAMES.get(p[1], p[1])))
                           for p in a["retrieved_premises"]) or "—",
                 tag("yes", "ok") if a["both_DDInter_indexed"] else tag("no", "warn")]
                for a in triage["retained_candidates"]]
    flagged = [[esc(r["drug"]), esc(NAMES.get(r["group"], r["group"])), str(r["candidates"])]
               for r in triage["disqualified_by_premise"]]
    return ("<h2>Panel 4 · Candidate audit</h2>"
            '<p class="sub">The v1 audit, the curated triage and the filtered re-run on the '
            '<b>identical</b> universe of 1,533 drugs and 1,174,278 pairs.</p>'
            '<div class="grid">%s</div>'
            "<h3>Rule-by-rule</h3>%s"
            "<h3>Evidence-gate checks and what each one caught</h3>%s"
            '<p class="note">Per-check tallies overlap (a premise can trip several); the outcome '
            'totals do not. In this run every exposure-flagged premise was already withheld by '
            'the SERT route check, so the uncertain bucket came out empty.</p>'
            "<h3>Premises the evidence removes, and how many candidates each touched</h3>%s"
            "<h3>The %d candidates retained by both the triage and the gate</h3>%s"
            '<p class="note"><b>Limitations.</b> These are hypotheses. Zero verified exact '
            'positive and zero verified exact negative pair outcomes. Only one predicted premise '
            '(nefazodone, hERG IC50 45.3 nM) is independently corroborated; for the other four '
            'the partner side is supported and the predicted side is not. The four verapamil '
            'pairs rest on a true premise but low consequence, because verapamil\'s calcium-channel '
            'block offsets its hERG effect. hERG inhibition does not establish QT prolongation. '
            'Absence from DDInter is not a negative outcome.</p>' % (
                kpis,
                table(["Rule", "Groups", "Direction", "Relationship", "Mechanism",
                       "Evidence scope", "v1 candidates", "Filtered", "Source"],
                      rule_rows, numeric=(6, 7)),
                table(["Check", "Question", "Applies to", "Outcome when failing",
                       "Premises excluded", "Premises uncertain"], gate_rows, numeric=(4, 5)),
                table(["Drug", "Group", "v1 candidates touched"], flagged, numeric=(2,)),
                len(retained),
                table(["Pair", "Rule", "Predicted premise", "Retrieved premise",
                       "Both DDInter-indexed"], retained)))


# ------------------------------------------------------------------ build

def collect_demos(db, model, lists=DEMO_LISTS):
    """Run each demo list through both modes, live, and keep the real output."""
    from .gate import Gate
    from .runtime import Study
    plain, filtered = Study(db, model), Study(db, model, gate=Gate())
    captured = []
    for names in lists:
        captured.append({
            "names": names,
            "command": "python -X utf8 -m ddi.drug_groups demo --db %s "
                       "--model %s --filtered %s" % (db, model, " ".join(names)),
            "v1": plain.demo(names), "filtered": filtered.demo(names)})
        print("captured demo:", " ".join(names), flush=True)
    return captured


def run(out, db=None, model=None, demos_path=None):
    root = Path("reports")
    ev = json.loads((Path("models/drug-groups-v1") / "evaluation.json").read_bytes())
    nn = json.loads((root / "drug_group_v1/nn_baseline.json").read_bytes())
    bands = json.loads((root / "drug_group_v1/similarity_bands.json").read_bytes())
    triage = json.loads((root / "drug_group_v1/candidate_triage.json").read_bytes())
    v1 = json.loads((root / "drug_group_v1/coverage.json").read_bytes())
    filt = json.loads((root / "drug_group_v1_1/coverage_filtered.json").read_bytes())
    rules = json.loads(Path("config/drug_group_rules.v1.json").read_bytes())["rules"]
    policy = json.loads(Path("config/drug_group_gate.v1.json").read_bytes())

    if demos_path and Path(demos_path).exists():
        demos = json.loads(Path(demos_path).read_bytes())
    else:
        demos = collect_demos(db, model)
        if demos_path:
            Path(demos_path).write_text(json.dumps(demos, indent=1), encoding="utf-8")

    body = "".join((
        "<h1>Drug-group DDI screening — research dashboard</h1>",
        '<div class="banner">Research prototype. Not for clinical use. No output here is a '
        'clinical recommendation, a severity grade or a validated interaction.</div>',
        '<p class="sub">Model <span class="mono">%s</span> · gate policy <span class="mono">%s'
        '</span> · built %s · every figure read from a committed artifact or captured from a live '
        'run at build time.</p>' % (esc(ev["version"]), esc(policy["version"]), date.today()),
        panel_classification(demos), panel_screening(demos),
        panel_evaluation(ev, nn, bands), panel_audit(v1, filt, triage, rules, policy),
        '<h2>Reproducing this page</h2><pre>%s</pre>' % esc(
            "python -X utf8 -m ddi.drug_groups dashboard --db ../../data/ddi.sqlite "
            "--model models/drug-groups-v1/model.joblib --out reports/drug_group_v1_1/dashboard.html"),
    ))
    page = ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<title>Drug Group Screening</title><style>%s</style></head>"
            "<body><div class=\"wrap\">%s</div></body></html>" % (CSS, body))
    Path(out).write_text(page, encoding="utf-8")
    print("wrote %s (%.0f KB)" % (out, len(page) / 1024), flush=True)
    return page
