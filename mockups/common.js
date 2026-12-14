/* Shared renderers for the Morgan-DDI+ UI mockups. Reads window.REPORT (the real
   5-drug sample run) and returns HTML strings; each page decides the layout. */
(function () {
  const R = window.REPORT;
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const drugs = R.inputs.map((i) => i.canonical || i.typed);
  const pairs = R.pairs.map((p, idx) => Object.assign(p, { idx }));

  const CAT = {
    documented: { label: "Tier 1 · Documented", short: "T1", cls: "t1", meaning: "Interaction documented in DDInter. The record is shown as written; no model is involved." },
    tier2: { label: "Tier 2 · Mechanism, retrieved facts", short: "T2", cls: "t2", meaning: "A mechanism rule fired and every premise was retrieved from a cited source." },
    // Tier meanings verbatim from ddiplus/analyse.py TIER_MEANING; the rest verbatim from _tierguide.html.
    tier3: { label: "Tier 3 · Mechanism, a predicted premise", short: "T3", cls: "t3", meaning: "A rule fired but a premise is model-predicted (p ≥ 0.5), or the rule is a group-class rule." },
    tier4: { label: "Tier 4 · Model only", short: "T4", cls: "t4", meaning: "Model-only prediction. A weak baseline that does not beat a degree-only baseline." },
    supplementary: { label: "Supplementary · DrugBank", short: "Sup", cls: "sup", meaning: "DrugBank enzyme and transporter annotations. They admit a route but do not grade potency, so X1 gives them no tier." },
    literature: { label: "Literature only", short: "Lit", cls: "lit", meaning: "Passages from the Stockley's / openFDA index. A passage that names a pair is not, by itself, a finding of this system." },
    none: { label: "No evidence", short: "—", cls: "none", meaning: "Nothing was found in the sources searched. This describes the sources, not the pharmacology." },
  };
  const ORDER = ["tier3", "tier2", "documented", "tier4", "supplementary", "literature", "none"];
  const rank = (p) => (p.tiers.includes(3) ? 0 : p.tiers.includes(2) ? 1 : p.tiers.includes(1) ? 2 : p.tiers.includes(4) ? 3 : ORDER.indexOf(p.category));
  const ranked = pairs.slice().sort((a, b) => rank(a) - rank(b) || a.idx - b.idx);
  const hasSup = (p) => !!(p.supplement.documented || p.supplement.routes.length);
  const hasLit = (p) => p.literature.passages.length > 0;
  const tierShort = (p) => (p.tiers.length ? p.tiers.map((t) => "T" + t).join("+") : CAT[p.category].short);

  // ---------- citations: one numbered list for the whole report ----------
  const refs = [];
  const refIx = new Map();
  function ref(key, entry) {
    if (!refIx.has(key)) { refs.push(Object.assign({ n: refs.length + 1, key }, entry)); refIx.set(key, refs.length); }
    return refIx.get(key);
  }
  R.coverage.interaction_sources.forEach((s) => ref("int:" + s.source, { kind: "Interactions", label: `DDInter ${s.version}`, detail: `Documented drug–drug interaction records, as of ${s.as_of}`, license: s.license, url: s.url }));
  R.coverage.property_sources.forEach((s) => ref("prop:" + s.source, { kind: "Properties", label: s.source === "FDA:dd_index" ? "FDA Drug Development and Drug Interactions Table" : "FDA examples of drugs that interact with CYP enzymes and transporters", detail: `CYP and transporter substrates, inhibitors and inducers, version ${s.version}`, license: s.license, url: s.url }));
  const propKey = (src) => { const b = src.split(":").slice(0, 2).join(":"); return refIx.has("prop:" + b) ? "prop:" + b : null; };
  pairs.forEach((p) => p.findings.forEach((f) => {
    ref("rule:" + f.citation, { kind: "Rule source", label: f.citation, detail: `Mechanism rule ${f.rule_id} (${f.mechanism.replace(/_/g, " ")}), derived triple with page reference` });
    f.premises.forEach((x) => { if (x.kind === "predicted") ref("model:p1", { kind: "Model", label: "Morgan-DDI P1 property model, CYP3A4 (p1-chembl-cyp3a4-v1)", detail: "Structure-based, gated by applicability domain; trained on ChEMBL bioactivity. Precision 0.885 at the emitted threshold" }); });
  }));
  pairs.forEach((p) => { if (hasSup(p)) ref("drugbank", { kind: "Supplementary", label: "DrugBank 5.1 (academic export)", detail: "Enzyme and transporter annotations; potency not graded. Kept local, not redistributed" }); });
  pairs.forEach((p) => p.literature.passages.forEach((x) => ref("lit:" + x.citation, { kind: x.kind === "openFDA" ? "Label text" : "Literature", label: x.citation, detail: x.kind === "openFDA" ? "US prescribing information via openFDA" : "Stockley's Drug Interactions, 9th ed. Short excerpt, kept local" })));
  if (R.llm) ref("llm", { kind: "Language model", label: `BioMistral (${R.llm.model})`, detail: "Rewrites summary sentences; each sentence is checked against the findings and replaced by the template if it fails" });
  const sup = (keys) => { const ns = [...new Set(keys.filter((k) => refIx.has(k)).map((k) => refIx.get(k)))].sort((a, b) => a - b); return ns.length ? `<sup class="cite">${ns.map((n) => `<a href="#ref-${n}">[${n}]</a>`).join("")}</sup>` : ""; };
  function pairRefKeys(p) {
    const k = [];
    if (p.tiers.includes(1)) k.push("int:DDInter2");
    p.findings.forEach((f) => { k.push("rule:" + f.citation); f.premises.forEach((x) => k.push(x.kind === "predicted" ? "model:p1" : propKey(x.source))); });
    if (hasSup(p)) k.push("drugbank");
    p.literature.passages.forEach((x) => k.push("lit:" + x.citation));
    return k.filter(Boolean);
  }

  // ---------- summary: unlabelled paragraphs, one per kind of evidence ----------
  const allRule = pairs.flatMap((p) => p.findings.flatMap((f) => ["rule:" + f.citation, ...f.premises.map((x) => (x.kind === "predicted" ? "model:p1" : propKey(x.source)))]));
  const SENT_REFS = {
    scope: [], mechanism: allRule, documented: ["int:DDInter2"], other: ["drugbank", ...pairs.filter((p) => !p.tiers.length).flatMap((p) => p.literature.passages.map((x) => "lit:" + x.citation))],
    gaps: R.coverage.property_sources.map((s) => "prop:" + s.source), literature: pairs.filter((p) => p.literature.levels && p.literature.levels.pair).flatMap((p) => p.literature.passages.map((x) => "lit:" + x.citation)),
  };
  const GROUPS = [["scope", "mechanism"], ["documented"], ["other", "literature"], ["gaps"]];
  function linkPairs(text) {
    let out = esc(text);
    pairs.forEach((p) => {
      const t = esc(`${p.names[0]} + ${p.names[1]}`);
      out = out.split(t).join(`<a class="pairlink" href="#pair-${p.idx}" data-goto="${p.idx}">${t}</a>`);
    });
    return out;
  }
  function summaryHTML() {
    const by = Object.fromEntries(R.summary.sentences.map((s) => [s.group, s]));
    const paras = GROUPS.map((g) => g.filter((k) => by[k]).map((k) => {
      const s = by[k];
      return `${linkPairs(s.text)}<span class="dot ${s.mode === "biomistral" ? "ai" : "tpl"}" title="${s.mode === "biomistral" ? "Written by BioMistral, checked against the findings" : "Template sentence built from the findings"}"></span>${sup(SENT_REFS[k] || [])}`;
    }).join(" ")).filter(Boolean);
    return `<div class="prose">${paras.map((t) => `<p>${t}</p>`).join("")}</div>`;
  }
  const provLine = () => `<div class="provline"><span><span class="dot ai"></span> written by BioMistral and checked against the findings (${R.summary.rewritten} of ${R.summary.total})</span><span><span class="dot tpl"></span> template sentence</span><span>Tiers state how good the evidence is, not how severe an interaction is.</span></div>`;

  // ---------- network + matrix ----------
  function networkSVG(w = 420, h = 360) {
    const cx = w / 2, cy = h / 2, rad = Math.min(w, h) / 2 - 58, n = drugs.length;
    const pos = Object.fromEntries(drugs.map((d, i) => { const a = -Math.PI / 2 + (2 * Math.PI * i) / n; return [d, { x: cx + rad * Math.cos(a), y: cy + rad * Math.sin(a), a }]; }));
    const edges = pairs.slice().sort((a, b) => rank(b) - rank(a)).map((p) => {
      const A = pos[p.names[0]], B = pos[p.names[1]];
      if (!A || !B) return "";
      const cls = p.tiers.includes(3) ? "tier3" : p.tiers.includes(2) && !p.tiers.includes(1) ? "tier2" : p.category;
      return `<g class="edge" data-goto="${p.idx}"><title>${esc(p.names.join(" + "))} — ${esc(CAT[cls].label)}</title><line class="hit" x1="${A.x}" y1="${A.y}" x2="${B.x}" y2="${B.y}"/><line class="e e-${cls}" x1="${A.x}" y1="${A.y}" x2="${B.x}" y2="${B.y}"/></g>`;
    }).join("");
    const nodes = drugs.map((d) => { const p = pos[d], c = Math.cos(p.a), s = Math.sin(p.a); const lx = p.x + c * 16, ly = p.y + s * 18 + 4; const anc = Math.abs(c) < 0.25 ? "middle" : c > 0 ? "start" : "end"; return `<circle class="node" cx="${p.x}" cy="${p.y}" r="7"/><text x="${lx}" y="${ly}" text-anchor="${anc}">${esc(d)}</text>`; }).join("");
    return `<svg class="net" viewBox="0 0 ${w} ${h}" role="img" aria-label="Evidence network, one line per pair">${edges}${nodes}</svg>`;
  }
  function matrixSVG() {
    const n = drugs.length, lab = 92, cell = 76, top = 24, W = lab + cell * (n - 1) + 4, H = top + cell * (n - 1) + 4;
    let s = `<svg class="matrix" viewBox="0 0 ${W} ${H}" role="img" aria-label="Pair matrix"><defs><pattern id="hatch" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="7" height="7" fill="var(--sup-bg)"/><line x1="0" y1="0" x2="0" y2="7" stroke="var(--sup)" stroke-width="1.2" opacity=".45"/></pattern></defs>`;
    for (let j = 0; j < n - 1; j++) s += `<text class="lbl" x="${lab + cell * j + cell / 2}" y="14" text-anchor="middle" style="font-size:11px">${esc(drugs[j])}</text>`;
    for (let i = 1; i < n; i++) {
      s += `<text class="lbl" x="${lab - 10}" y="${top + cell * (i - 1) + cell / 2 + 4}" text-anchor="end">${esc(drugs[i])}</text>`;
      for (let j = 0; j < i; j++) {
        const p = pairs.find((q) => q.names.includes(drugs[i]) && q.names.includes(drugs[j]));
        if (!p) continue;
        const cls = p.tiers.includes(3) ? "tier3" : p.category;
        const x = lab + cell * j, y = top + cell * (i - 1);
        s += `<g class="cell m-${cls}" data-goto="${p.idx}"><title>${esc(p.names.join(" + "))} — ${esc(tierShort(p))}</title><rect x="${x + 2}" y="${y + 2}" width="${cell - 4}" height="${cell - 4}"/><text x="${x + cell / 2}" y="${y + cell / 2}">${esc(tierShort(p))}</text></g>`;
      }
    }
    return s + "</svg>";
  }
  const swatch = (cls) => `<svg class="swatch" viewBox="0 0 34 10"><line class="e-${cls}" x1="2" y1="5" x2="32" y2="5" style="stroke-linecap:round"/></svg>`;
  function lineLegend() {
    return `<div class="small" style="display:grid;gap:4px">${["documented", "tier2", "tier3", "tier4", "supplementary", "literature", "none"].map((k) => `<span>${swatch(k)} ${esc(CAT[k].label)}</span>`).join("")}</div>`;
  }

  // ---------- tier list with this run's counts ----------
  function countFor(k) {
    if (k === "documented") return pairs.filter((p) => p.tiers.includes(1)).length;
    if (k === "tier2") return pairs.filter((p) => p.tiers.includes(2)).length;
    if (k === "tier3") return pairs.filter((p) => p.tiers.includes(3)).length;
    if (k === "tier4") return pairs.filter((p) => p.tiers.includes(4)).length;
    if (k === "supplementary") return pairs.filter(hasSup).length;
    if (k === "literature") return pairs.filter(hasLit).length;
    return pairs.filter((p) => !p.tiers.length && !hasSup(p) && !hasLit(p)).length;
  }
  function tierCards() {
    return `<div class="tiers">${["documented", "tier2", "tier3", "tier4", "supplementary", "literature", "none"].map((k) => `<div class="tier ${["supplementary", "literature", "none"].includes(k) ? "beside" : ""}"><div class="th"><span class="badge b-${CAT[k].cls}">${esc(CAT[k].label.split(" · ")[0])}</span><span class="count">${countFor(k)}</span></div><b style="font-size:13.5px">${esc(CAT[k].label.split(" · ")[1] || CAT[k].label)}</b><p>${esc(CAT[k].meaning)}</p></div>`).join("")}</div>`;
  }

  // ---------- one pair ----------
  function badges(p) {
    const b = p.tiers.map((t) => `<span class="badge b-t${t}">Tier ${t}</span>`);
    if (hasSup(p)) b.push(`<span class="badge b-sup">Supplementary</span>`);
    if (hasLit(p)) b.push(`<span class="badge b-lit">Literature</span>`);
    if (!b.length) b.push(`<span class="badge b-none">No evidence</span>`);
    return `<span class="badges">${b.join("")}</span>`;
  }
  function oneLine(p) {
    if (p.findings.length) { const f = p.findings[0]; return `${esc(f.perpetrator)} → ${esc(f.victim)} · ${esc(f.mechanism.replace(/_/g, " "))}${p.findings.length > 1 ? ` (+${p.findings.length - 1} more)` : ""}`; }
    if (p.tiers.includes(1)) return "Documented in DDInter; no mechanism derived";
    if (p.supplement.routes.length) { const r = p.supplement.routes[0]; return `DrugBank route: ${esc(r.perpetrator)} → ${esc(r.victim)} via ${esc(r.gene)}`; }
    if (hasLit(p)) return "Literature passages only";
    return esc(p.absence[0] || "");
  }
  function checks(p) {
    const pred = p.findings.some((f) => f.premises.some((x) => x.kind === "predicted"));
    const c = [
      ["c-doc", p.tiers.includes(1), "DDInter record", p.tiers.includes(1) ? "documented" : "no record in the sources searched"],
      ["c-mech" + (pred ? " pred" : ""), p.findings.length > 0, "Mechanism rule", p.findings.length ? (pred ? "fired · a premise is predicted" : "fired · all premises retrieved") : "no rule fired"],
      ["c-sup", hasSup(p), "DrugBank", hasSup(p) ? `${p.supplement.routes.length} route${p.supplement.routes.length === 1 ? "" : "s"}${p.supplement.documented ? " + statement" : ""}` : "no annotation"],
      ["c-lit", hasLit(p), "Literature", hasLit(p) ? `${p.literature.levels.pair || 0} pair-level · ${p.literature.levels.class || 0} class-level` : "no passage matched"],
    ];
    return `<div class="checks">${c.map(([k, on, t, s]) => `<div class="check ${k} ${on ? "on" : ""}"><b>${on ? "●" : "○"} ${t}</b><span class="st">${esc(s)}</span></div>`).join("")}</div>`;
  }
  function premiseHTML(x) {
    const b = x.kind === "predicted" ? `<span class="badge b-pred">predicted · p = ${x.probability}</span>` : `<span class="badge b-ret">retrieved${x.strength && x.strength !== "unknown" ? " · " + esc(x.strength) : ""}</span>`;
    return `<div class="premise">${b}<span>${esc(x.statement)}</span><span class="src">${esc(x.source)} · as of ${esc(x.as_of)}</span></div>`;
  }
  function findingHTML(f) {
    const pred = f.premises.some((x) => x.kind === "predicted");
    return `<div class="finding ${pred ? "pred" : ""}"><div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap"><span class="dir">${esc(f.perpetrator)}<span class="arr">→</span>${esc(f.victim)}</span><span class="badges"><span class="badge b-t${f.tier}">Tier ${f.tier}</span><span class="badge b-none">${esc(f.rule_id)} · ${esc(f.mechanism.replace(/_/g, " "))}</span></span></div>
      <div class="small" style="margin:4px 0 8px">Rule source:${esc(f.citation)}${sup(["rule:" + f.citation])}</div>
      ${f.premises.map(premiseHTML).join("")}
      ${f.exceptions && f.exceptions.length ? `<details class="raw" style="margin-top:6px"><summary>Rule exceptions (${f.exceptions.length})</summary><ul class="small">${f.exceptions.map((e) => `<li>${esc(e)}</li>`).join("")}</ul></details>` : ""}</div>`;
  }
  function pairDetail(p, opts = {}) {
    const h = opts.heading === false ? "" : `<div><h3>${esc(p.names[0])}<i>+</i>${esc(p.names[1])} ${sup(pairRefKeys(p))}</h3><div class="oneline">${oneLine(p)}</div><div style="margin-top:8px">${badges(p)}</div></div>`;
    const lit = p.literature.passages.slice(0, opts.passages || 3);
    return `<div class="pd">${h}
      ${checks(p)}
      ${p.tiers.length ? `<div class="blk"><h4>Evidence tier</h4>${p.tiers.map((t) => `<div style="margin:3px 0"><span class="badge b-t${t}">Tier ${t}</span> <span class="small">${esc(p.tier_meaning[t])}</span></div>`).join("")}</div>` : `<div class="blk absence"><h4>Evidence tier</h4>${p.absence.map((a) => `<p>${esc(a)}</p>`).join("")}<span class="small">Coverage “none” means no record was found, never that a property is absent.</span></div>`}
      ${p.findings.length ? `<div class="blk"><h4>Derived mechanism</h4><div style="display:grid;gap:8px">${p.findings.map(findingHTML).join("")}</div></div>` : ""}
      ${p.tiers.includes(1) ? `<div class="blk"><h4>Documented record ${sup(["int:DDInter2"])}</h4><div class="verbatim">${esc(p.documented.mechanism_text || "Documented interaction")}</div><div class="small">${esc(p.documented.lines[p.documented.lines.length - 1] || "")}</div></div>` : ""}
      ${hasSup(p) || hasLit(p) ? `<div class="blk beside"><h4>Beside the tiers <span class="badge b-none">never changes a tier</span></h4>
        ${hasSup(p) ? `<div style="margin-bottom:10px"><b class="small" style="color:var(--ink)">DrugBank ${sup(["drugbank"])}</b>${p.supplement.documented ? `<div class="verbatim">${esc(p.supplement.documented)}</div>` : ""}${p.supplement.routes.map((r) => `<div class="small">• ${esc(r.text)}</div>`).join("")}</div>` : ""}
        ${hasLit(p) ? `<div><b class="small" style="color:var(--ink)">Literature (${p.literature.passages.length + (p.literature.more || 0)} passages, showing ${lit.length})</b>${lit.map((x) => `<div class="passage"><div class="verbatim">“${esc((x.excerpt || "[withheld]").slice(0, 320))}${(x.excerpt || "").length > 320 ? "…" : ""}”</div><div class="meta">${esc(x.citation)}${sup(["lit:" + x.citation])} · ${esc(x.level)}-level · matched because ${esc(x.why)}</div></div>`).join("")}</div>` : ""}
      </div>` : ""}
      ${p.narrations && p.narrations.length ? `<div class="blk"><h4>In plain words</h4>${p.narrations.slice(0, 2).map((n) => `<p class="small" style="margin:0 0 6px"><span class="badge ${n.mode === "biomistral" ? "b-t1" : "b-none"}">${n.mode === "biomistral" ? "BioMistral · grounded" : "quoted"}</span> ${esc(n.text.slice(0, 260))}${n.text.length > 260 ? "…" : ""}</p>`).join("")}</div>` : ""}
      ${p.template.length ? `<div class="blk tpl"><h4>Explanation <span class="badge b-none">template · deterministic</span></h4><ul>${p.template.filter((l) => !/^\[[ x]\]|^Why no mechanism/.test(l)).map((l) => `<li>${esc(l)}</li>`).join("")}</ul></div>` : ""}
      ${p.why.length ? `<div class="blk why"><h4>Why no mechanism finding</h4><ul>${p.why.map((w) => `<li>${esc(w.text)}</li>`).join("")}</ul></div>` : ""}
      <div class="blk"><h4>Coverage</h4><div class="cov">${Object.entries(p.coverage).map(([d, c]) => `<span class="badge ${c === "none" ? "b-none" : "b-ok"}">${esc(d)}: ${c === "none" ? "coverage none" : "properties found"}</span>`).join("")}</div></div>
      ${opts.raw === false ? "" : `<details class="raw"><summary>Provenance JSON</summary><pre>${esc(JSON.stringify({ keys: p.keys, tiers: p.tiers, documented: p.documented.records, findings: p.findings.map((f) => ({ rule: f.rule_id, premises: f.premises.map((x) => x.source) })) }, null, 1))}</pre></details>`}
    </div>`;
  }

  // ---------- references ----------
  function refsHTML() {
    return `<ol class="refs">${refs.map((r) => `<li id="ref-${r.n}"><b>${esc(r.label)}</b><span class="rk">${esc(r.kind)}</span><br><span class="small">${esc(r.detail)}${r.license ? ` · ${esc(r.license)}` : ""}${r.url ? ` · <a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.url.replace(/^https?:\/\//, "").slice(0, 60))}…</a>` : ""}</span></li>`).join("")}</ol>`;
  }

  const meta = () => {
    const c = R.counts;
    return { pairs: c.pairs, documented: c.documented, mechanisms: c.with_mechanism, supplementary: c.supplementary, literature: c.with_literature, id: R.request_id, when: R.created_utc, sources: R.coverage.interaction_sources.map((s) => s.source).join(", "), verified: R.inputs.filter((i) => i.status === "verified").length };
  };
  const trace = () => `<table class="small" style="border-collapse:collapse;width:100%">${R.timeline.map((t) => `<tr><td style="padding:3px 0;border-bottom:1px solid var(--line)">${esc(t.stage)}</td><td style="text-align:right;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums">${t.seconds}s</td></tr>`).join("")}</table>`;

  function switcher(on) {
    const items = [["index.html", "Input"], ["a-paper.html", "A · Paper"], ["b-workspace.html", "B · Workspace"], ["c-overview.html", "C · Overview"], ["d-mix.html", "A+C · Mix"]];
    return `<b>Research prototype — not for clinical use.</b><span>Absence of a finding is never evidence that a combination is free of risk.</span><nav class="switcher noprint">${items.map(([h, l]) => `<a href="${h}" class="${h === on ? "on" : ""}">${l}</a>`).join("")}</nav>`;
  }
  function onGoto(fn) {
    document.addEventListener("click", (e) => { const g = e.target.closest("[data-goto]"); if (g) { e.preventDefault(); fn(+g.dataset.goto); } });
  }

  window.UI = { R, esc, drugs, pairs, ranked, CAT, badges, oneLine, summaryHTML, provLine, networkSVG, matrixSVG, lineLegend, tierCards, pairDetail, refsHTML, meta, trace, switcher, onGoto, tierShort, hasSup, hasLit, sup, pairRefKeys };
})();
