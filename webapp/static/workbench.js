/* Local visualizations over the workbench response. */
"use strict";

const readable = (s) => String(s || "unavailable").replace(/_/g, " ");
const pairKey = (keys) => [...keys].sort().join("|");

function openTab(name) {
  document.querySelector(`nav [data-tab="${name}"]`)?.click();
}

function uniqueDrugs(data) {
  return [...new Map(data.drugs.filter(d => d.resolved).map(d => [d.drug_key, d])).values()];
}

function renderSimilarity(data) {
  const drugs = uniqueDrugs(data);
  const values = new Map(data.similarities.map(item => [pairKey(item.pair_key), item.tanimoto]));
  const rows = drugs.map(a => `<tr><th scope="row">${esc(a.canonical_name)}</th>${drugs.map(b => {
    const key = pairKey([a.drug_key, b.drug_key]);
    const value = a === b && a.fingerprint?.on_bits ? 1 : values.get(key);
    const index = data.pairs.findIndex(p => pairKey(p.pair_key) === key);
    const shade = value == null ? 0 : Math.round(value * 5);
    const label = `${a.canonical_name} and ${b.canonical_name} structural similarity ${num(value, 3)}`;
    return `<td class="heat heat-${shade}">${index >= 0 && value != null
      ? `<button data-heat-pair="${index}" title="${esc(label)}">${num(value, 3)}</button>`
      : num(value, 3)}</td>`;
  }).join("")}</tr>`).join("");
  return `<section class="panel similarity-panel"><h3>Morgan fingerprint similarity</h3>
    <p class="sub">Tanimoto on the actual radius-2 bit vectors. Brighter cells share more active bits.
      Select a value to inspect the pair. Structural similarity measures chemistry.</p>
    <div class="scroll"><table><thead><tr><th>Drug</th>${drugs.map(d =>
      `<th scope="col">${esc(d.canonical_name)}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div>
    </section>`;
}

function scoreTrack(score, cutoff, label) {
  const measure = (v) => v == null ? null : Math.min(100, Math.max(0, Number(v) * 100));
  const value = measure(score), threshold = measure(cutoff);
  return `<div class="score-cell"><div class="score-scale" role="img"
      aria-label="${esc(label)}, score ${num(score, 5)}, threshold ${num(cutoff, 5)}">
    ${value === null ? "" : `<span class="score-value" style="width:${value}%"></span>`}
    ${threshold === null ? "" : `<span class="score-threshold" style="left:${threshold}%"></span>`}</div>
    <span class="mono quiet">${num(score, 5)} / ${num(cutoff, 5)}</span></div>`;
}

function renderPropertyComparison(data) {
  const charts = uniqueDrugs(data).map((d, i) => {
    const p = d.p1_diagnostic;
    const groups = d.groups.map(g => `<tr><th scope="row">${esc(g.label)}
      <small>${esc(g.family || "")}</small></th>
      <td>${scoreTrack(g.probability, g.threshold, g.label)}</td>
      <td>${esc(readable(g.model_status || (g.retrieved ? "retrieved only" : null)))}
      ${g.gate_outcome ? tag(g.gate_outcome, g.gate_outcome === "eligible" ? "k-retrieved" : "k-warn") : ""}
      ${g.similarity == null ? "" : `<small>Nearest training ${num(g.similarity, 4)} · domain
        [${num(g.domain_floor, 2)}, ${num(g.domain_ceiling, 2)})</small>`}</td></tr>`).join("");
    return `<details class="panel chart-drug" ${i === 0 ? "open" : ""}><summary>${esc(d.canonical_name)}</summary>
      <div class="scroll"><table><thead><tr><th>Property</th><th>Score / threshold</th><th>Decision</th></tr></thead><tbody>
      <tr><th scope="row">P1 CYP3A4<small>Random Forest · molecular diagnostic</small></th>
        <td>${scoreTrack(p?.probability, p?.threshold, "P1 laboratory inhibitor")}</td>
        <td>${esc(p ? readable(p.status) : "diagnostic unavailable")}
        ${p?.max_train_tanimoto == null ? "" : `<small>Nearest training ${num(p.max_train_tanimoto, 4)}</small>`}
        <small>Pair-specific assessment ${esc(d.p1 ? readable(d.p1.status) : "not invoked")}</small></td></tr>
      ${groups}</tbody></table></div></details>`;
  });
  return `<section class="model-chart"><h3>Property scores and reporting thresholds</h3>
    <p class="sub">The fill shows the model score. The gold marker shows its frozen cutoff.
      Diagnostic P1 runs per molecule without admitting its score into any pair rule.</p>${charts.join("")}</section>`;
}

function graph(data, selected) {
  const drugs = uniqueDrugs(data);
  const points = new Map(drugs.map((d, i) => {
    const theta = -Math.PI / 2 + i * 2 * Math.PI / drugs.length;
    return [d.drug_key, drugs.length === 2 ? [157 + 306 * i, 118] :
      [310 + Math.cos(theta) * 218, 120 + Math.sin(theta) * 85]];
  }));
  const edges = data.pairs.map((p, i) => {
    const [a, b] = p.pair_key.map(key => points.get(key));
    if (!a || !b) return "";
    const line = `x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}"`;
    const label = (HEADLINE[p.headline] || [p.headline])[0];
    return `<g class="net-edge edge-${esc(p.headline)} ${i === selected ? "selected" : ""}"
        tabindex="0" role="button" data-pair="${i}" aria-label="${esc(p.names.join(" and "))} · ${esc(label)}">
        <title>${esc(p.names.join(" + "))} · ${esc(label)}</title>
        <line class="edge-hit" ${line}/><line class="edge-visible" ${line}/></g>`;
  }).join("");
  const nodes = drugs.map(d => {
    const [x, y] = points.get(d.drug_key);
    const name = d.canonical_name;
    return `<g class="net-node" transform="translate(${x} ${y})" tabindex="0" role="button"
        aria-label="Molecular details for ${esc(name)}" data-drug-key="${esc(d.drug_key)}">
        <title>${esc(name)}</title><circle r="10"/><text y="27">${esc(name.length > 22 ? name.slice(0, 21) + "…" : name)}</text></g>`;
  }).join("");
  return `<svg class="network" viewBox="0 0 620 255" aria-label="Drug interaction evidence network">
    ${edges}${nodes}</svg>`;
}

function renderPairWorkbench(data, selected = 0) {
  const pair = data.pairs[selected];
  if (!pair) {
    renderPairs(data);
    return;
  }
  const buttons = data.pairs.map((p, i) => {
    const [label, cls] = HEADLINE[p.headline] || [p.headline, "k-dim"];
    return `<button class="pair-link" data-pair="${i}" aria-pressed="${i === selected}">
      <b>${esc(p.names.join(" + "))}</b>${tag(label, cls)}</button>`;
  }).join("");
  const summaries = ["pairs_total", "documented", "mechanism_predicted", "group_withheld"].map(k =>
    `<div><strong>${data.counts.values[k]}</strong><span>${esc(data.counts.labels[k])}</span></div>`).join("");
  const omissions = data.unresolved.length ? `<p class="notice">Unresolved inputs · ${data.unresolved.map(u =>
    `${esc(u.input)} (${esc(readable(u.status))})`).join(", ")}</p>` : "";
  $("#pairs-out").innerHTML = `<div class="section-heading"><div><h2>Pairwise findings</h2>
    <p class="sub">Select an edge or a pair to inspect its evidence. Nodes open molecular details.</p></div>
    <button type="button" class="btn ghost" data-open-tab="overview">Edit drug list</button></div>
    ${omissions}<div class="compact-kpis">${summaries}</div>
    <div class="network-layout"><section class="panel network-panel"><h3>Interaction evidence network</h3>
      ${graph(data, selected)}<div class="network-legend">${Object.values(HEADLINE).map(([l,c]) => tag(l,c)).join("")}</div>
      <p class="quiet">An edge represents an assessed pair. Its style identifies the leading evidence category.</p></section>
    <aside class="panel pair-index" aria-label="Select a pair"><h3>Pairs · ${data.pairs.length}</h3>
      <div class="pair-index-list">${buttons}</div></aside></div>
    <div id="selected-pair">${pairCard(pair, selected, true)}</div>`;
  const trace = $("#trace-pick");
  if (trace) {
    trace.value = String(selected);
    trace.dispatchEvent(new Event("change"));
  }
}

function renderPairExtras(pair, i) {
  const name = (key) => current.drugs.find(d => d.drug_key === key)?.canonical_name || key;
  const docSources = (current.raw.check.output.sources || []).filter(s =>
    (pair.documented?.sources_searched || []).includes(s.source));
  const sourceLinks = docSources.map(s => `<li><a href="${httpUrl(s.url)}" target="_blank" rel="noopener">
    ${esc(s.source)}</a> · ${esc(s.version || "version unavailable")} · ${esc(s.as_of || "date unavailable")}</li>`);
  const trace = pair.trace.map(e => `<li><b>${esc(e.stage)}</b><span>${esc(e.summary)}</span></li>`).join("");
  const rules = pair.rule_audit.map(rule => `<details class="raw rule-audit"><summary>${esc(rule.id || "Blocked template")}
      · ${esc(readable(rule.mechanism || rule.status))}
      ${rule.directions.some(d => d.outcome === "emitted") ? tag("emitted", "k-rule") : ""}</summary>
      ${rule.source ? `<p class="quiet">${esc(rule.source)}</p>` : ""}
      ${rule.reason ? `<p class="quiet">${esc(rule.reason)}</p>` : ""}
      ${rule.directions.map(dir => `<div class="rule-direction"><b>${esc(name(dir.assignment.A))} → ${esc(name(dir.assignment.B))}</b>
        ${tag(readable(dir.outcome), dir.outcome === "emitted" ? "k-rule" : "k-dim")}
        ${dir.tiers.length ? ` · evidence tier ${dir.tiers.join(", ")}` : ""}
        <ul class="plain">${rule.spec.map((s, index) => `<li><strong>${esc(name(dir.assignment[s.role]))}</strong>
          needs ${esc(readable(s.field))} ${esc(s.value || (s.binding ? `shared target ${s.binding}` : ""))}
          ${s.minimum_strength ? ` · ≥ ${esc(s.minimum_strength)}` : ""}
          <small>${dir.available[index].length ? dir.available[index].map(c =>
            `${esc(c.value)} · ${esc(c.provenance.kind)} · ${esc(c.provenance.source)}`).join(" | ")
            : "No qualifying premise"}</small></li>`).join("")}</ul>
        ${dir.outcome === "partial" ? `<p class="quiet">A required premise or shared target binding is missing.</p>` : ""}
        </div>`).join("")}
      ${rule.limitations?.length ? `<ul class="plain quiet">${rule.limitations.map(s => `<li>${esc(s)}</li>`).join("")}</ul>` : ""}
      </details>`).join("");
  const groupRules = pair.group_rule_audit.map(rule => `<details class="raw rule-audit"><summary>${esc(rule.id)}
      · ${esc(rule.groups.join(" + "))} ${tag(rule.outcome, rule.outcome === "eligible" ? "k-retrieved" : "k-warn")}</summary>
      <p>${esc(rule.mechanism)}</p><p class="quiet">${esc(readable(rule.evidence_scope))} ·
      <a href="${httpUrl(rule.url)}" target="_blank" rel="noopener">${esc(rule.source)}</a></p>
      ${rule.premises_by_direction.map(sides => `<ul class="plain">${sides.map(s =>
        `<li><b>${esc(name(s.drug_key))}</b> · ${esc(s.group)} ·
          ${esc(s.retrieved ? "retrieved" : readable(s.prediction?.status || "missing premise"))}
          ${s.gate ? ` · gate ${esc(s.gate.outcome)}
            <small>${(s.gate.checks || []).map(c => `${esc(c.check)} ${esc(c.basis || c.reason || c.outcome)}`).join(" · ")}</small>` : ""}</li>`).join("")}</ul>`).join("")}
      </details>`).join("");
  const pk = pair.clinical_pk || {};
  const study = (pk.studies || []).map(s => {
    const url = s.provenance?.url || s.url || s.source_url || s.source;
    const ratio = s.auc_ratio ?? s.ratio;
    return `<div class="rule-direction"><b>${esc(readable(s.stance))}</b>
      ${ratio == null ? "" : ` · AUC ratio ${num(ratio, 4)}`}
      ${s.lo90 == null || s.hi90 == null ? "" : ` · 90% CI [${num(s.lo90, 4)}, ${num(s.hi90, 4)}]`}
      ${typeof url === "string" && /^https?:/i.test(url) ?
        ` · <a href="${httpUrl(url)}" target="_blank" rel="noopener">${esc(s.provenance?.name || "Study source")}</a>` : ""}
      <small>${esc(s.locator || "")} · ${esc(s.perpetrator || "")} ${esc(s.perpetrator_regimen || "")} →
        ${esc(s.victim || "")} ${esc(s.victim_regimen || "")}</small>
      <details class="raw"><summary>Regimen, study fields and uncertainty</summary>
        <pre>${esc(JSON.stringify(s, null, 2))}</pre></details></div>`;
  }).join("");
  return `<div class="stage"><h4>Evidence and rule audit</h4>
    ${sourceLinks.length ? `<ul class="plain quiet source-links">${sourceLinks.join("")}</ul>` : ""}
    <details class="raw"><summary>How did the system reach this result?</summary>
      <ol class="reasoning-flow">${trace}</ol></details>
    <details class="raw"><summary>All R2 rule templates and premise checks</summary>${rules}</details>
    <details class="raw"><summary>All four group-rule checks</summary>${groupRules || "Group audit unavailable."}</details></div>
    <div class="stage"><h4>Measured human exposure evidence</h4>
      <p class="quiet">${esc(pk.scope === "outside_reference" ? "No studies for this pair in the audited reference."
        : pk.error || `${readable(pk.scope)} cohort${pk.source_family_overlap ? " · evidence source family overlaps" : ""}`)}</p>
      ${study}</div>
    ${explorationInvite(pair, i)}
    <div class="stage"><h4>Optional research replays</h4><p class="quiet">Each replay keeps the selected pair's
      baseline findings intact and uses its own source artifacts.</p>
      <div class="row"><button type="button" class="btn ghost" data-replay="original-p2" data-index="${i}">Original S0 P2 by grouping</button>
      <button type="button" class="btn ghost" data-replay="substrate" data-index="${i}">Replay curated FDA substrate evidence</button></div>
      <div class="replay-output" aria-live="polite"></div></div>`;
}

/* ---------- optional mechanism exploration ---------- */

const UNKNOWN_TEXT = /^(unknown|not specified|unspecified|none|n\/a)$/i;

function recordMechanismUnknown(pair) {
  const doc = pair.documented || {};
  if (!["documented", "partial"].includes(doc.status)) return false;
  const text = String(doc.mechanism_text || "").trim();
  if (!text) return true;
  return UNKNOWN_TEXT.test(text.includes(":") ? text.split(":").pop().trim() : text);
}

function explorationInvite(pair, i) {
  const doc = pair.documented || {};
  const documented = ["documented", "partial"].includes(doc.status);
  const unknown = recordMechanismUnknown(pair);
  const prompt = unknown
    ? `<p class="notice">This source record states no mechanism
        (<span class="mono">${esc(doc.mechanism_text || "no mechanism text")}</span>, severity
        <span class="mono">${esc(doc.severity_text || "none")}</span>). Because a record exists,
        the validated pipeline gave it priority and did not run P1 for this pair. A record
        without a mechanism is not an explained interaction, so exploration is most informative
        here.</p>`
    : documented
      ? `<p class="quiet">A record exists and states a mechanism, so the validated pipeline gave
          it priority and did not run P1 for this pair. Exploration re-runs the mechanistic route
          anyway, as a research cross-check. It cannot revise the recorded mechanism.</p>`
      : `<p class="quiet">No record was retrieved, so the baseline already ran the full
          mechanistic route. Exploration should agree with it; running it here shows the premise
          audit behind that result.</p>`;
  return `<div class="stage exploration-stage"><h4>Mechanism exploration
      ${tag("research only", "k-warn")}</h4>
    <p class="quiet">Re-runs R2 with the documented-record suppression lifted, and nothing else
      changed. Every eligibility check still applies: a retrieved premise still outranks the
      model, P1 may only supply a perpetrator premise when the partner drug has an independently
      retrieved FDA substrate claim, the applicability domain and frozen threshold are unchanged,
      and a half-matched rule is still discarded. Output is a hypothesis, never evidence.</p>
    ${prompt}
    <div class="row"><button type="button" class="btn ghost" data-explore="${i}">
      Explore possible mechanisms</button></div>
    <div class="exploration-output" aria-live="polite"></div></div>`;
}

function explorationHypotheses(data) {
  const rows = data.exploration.hypotheses;
  if (!rows.length) return "";
  return `<div class="panel explore-panel"><h5>Candidate mechanisms
      ${tag("hypothesis", "k-hypothesis")}</h5>
    ${rows.map(h => `<div class="rule-direction">
      <b>${esc(h.text)}</b>
      <div class="row-tags">${tag("tier " + h.tier, h.tier === 2 ? "k-retrieved" : "k-rule")}
        ${tag(h.confidence_band, "k-dim")}
        ${tag(h.novel ? "new under exploration" : "already in the baseline",
              h.novel ? "k-hypothesis" : "k-dim")}
        ${h.rule_ids.map(r => tag(r, "k-rule")).join("")}</div>
      <ul class="plain quiet">${h.provenance.map(p =>
        `<li>${esc(p.kind)} · ${esc(p.source)}${p.confidence == null ? ""
          : ` · confidence ${num(p.confidence, 4)}`}</li>`).join("")}</ul>
      </div>`).join("")}</div>`;
}

function explorationGroups(data) {
  const groups = data.groups || {};
  const list = (ids, cls) => ids && ids.length
    ? ids.map(id => tag(id, cls)).join("") : `<span class="quiet">none</span>`;
  return `<div class="panel explore-panel"><h5>Drug-group route</h5>
    <p class="quiet">${esc(groups.note || "")}</p>
    ${groups.status === "available"
      ? `<p>Eligible group-rule candidates: ${list(groups.eligible_candidates, "k-hypothesis")}
          <br>Withheld by the evidence gate: ${list(groups.withheld_by_gate, "k-warn")}</p>`
      : `<p class="quiet">Group route ${esc(readable(groups.status))}${groups.error
          ? ` · ${esc(groups.error)}` : ""}.</p>`}</div>`;
}

function explorationBlocked(data) {
  const blocked = data.blocked_reasons;
  const near = blocked.near_misses.map(m => `<li><b>${esc(m.rule_id)}</b> · ${esc(m.mechanism)}
    <br><span>${esc(m.text)}</span>
    ${m.have.length ? `<ul class="plain quiet">${m.have.map(h =>
      `<li>present: ${esc(h)}</li>`).join("")}</ul>` : ""}</li>`).join("");
  const model = blocked.model.map(m => `<li><b>P1 · ${esc(m.drug)}</b>
    <span class="mono quiet">${esc(m.status)}</span><br><span>${esc(m.text)}</span></li>`).join("");
  if (!near && !model && !blocked.unmatched_rules.length) return "";
  return `<div class="panel explore-panel"><h5>Why no further mechanism could be inferred</h5>
    ${near ? `<p class="sub">Rules that matched in part. Each names the one premise that would
      change the answer.</p><ul class="plain explore-gaps">${near}</ul>` : ""}
    ${model ? `<p class="sub">What the property model did.</p>
      <ul class="plain explore-gaps">${model}</ul>` : ""}
    ${blocked.unmatched_rules.length ? `<p class="quiet">Matched no premise at all:
      ${blocked.unmatched_rules.map(r => tag(r, "k-dim")).join("")}</p>` : ""}
    <p class="quiet">A missing premise is a statement about the evidence available here, not
      evidence that the drugs do not interact.</p></div>`;
}

function renderExploration(data) {
  const doc = data.documented;
  const verdict = data.verdict;
  const verdictClass = {
    no_mechanism: "k-dim", agrees_with_baseline: "k-retrieved",
    candidate_for_unknown_mechanism: "k-hypothesis", additional_hypothesis: "k-hypothesis",
  }[verdict.outcome] || "k-dim";
  const assessments = data.exploration.p1_assessments.map(row => `<tr>
    <th scope="row">${esc(row.drug)}</th>
    <td>${esc(readable(row.status))}</td>
    <td>${scoreTrack(row.probability, row.threshold, `P1 ${row.drug}`)}</td>
    <td class="mono">${row.max_train_tanimoto == null ? "—"
      : `${num(row.max_train_tanimoto, 4)} / ${num(row.domain_floor, 2)}`}</td></tr>`).join("");
  const trace = data.trace.map(step => `<li><b>${esc(step.stage)}</b>
    <span>${esc(step.summary)}</span></li>`).join("");
  return `<div class="exploration-result">
    <div class="explore-verdict">${tag(readable(verdict.outcome), verdictClass)}
      <b>${esc(verdict.headline)}</b><span class="quiet">${esc(verdict.detail)}</span></div>
    <div class="explore-split">
      <div class="panel explore-panel explore-source"><h5>Retrieved source evidence
        ${tag("tier " + (doc.tier ?? "—"), "k-retrieved")}</h5>
        <p class="quiet">Reproduced verbatim. Exploration never changes any of it.</p>
        <dl class="arch-fields">
          <div class="arch-field"><dt>Status</dt><dd>${esc(readable(doc.status))}</dd></div>
          <div class="arch-field"><dt>Severity</dt><dd>${esc(doc.severity_text || "not stated")}
            ${doc.severity_unknown ? tag("unknown", "k-warn") : ""}</dd></div>
          <div class="arch-field"><dt>Mechanism</dt><dd>${esc(doc.mechanism_text || "not stated")}
            ${doc.mechanism_unknown ? tag("unknown", "k-warn") : ""}</dd></div>
          <div class="arch-field"><dt>Sources searched</dt>
            <dd>${esc((doc.sources_searched || []).join(", ") || "none")}</dd></div>
        </dl>
        <p class="quiet">${esc(data.baseline.reason)}</p>
        <p class="quiet">Baseline R2 findings: <b>${data.baseline.finding_count}</b>.</p></div>
      <div class="panel explore-panel explore-research"><h5>Research exploration
        ${tag("not evidence", "k-warn")}</h5>
        <p class="quiet">P1 run with the suppression lifted. The domain column is nearest
          training Tanimoto against the floor; below the floor the model abstains.</p>
        <div class="scroll"><table><thead><tr><th>Drug</th><th>P1 outcome</th>
          <th>Score / threshold</th><th>Domain</th></tr></thead>
          <tbody>${assessments || `<tr><td colspan="4">No assessment was produced.</td></tr>`}</tbody>
        </table></div>
        <p class="quiet">Premises admitted on top of the retrieved claims:
          <b>${data.exploration.admitted_premises.length}</b>.
          New findings beyond the baseline: <b>${data.exploration.new_findings.length}</b>.</p></div>
    </div>
    ${explorationHypotheses(data)}
    ${explorationGroups(data)}
    ${explorationBlocked(data)}
    <details class="raw"><summary>Deterministic execution trace (${data.trace.length} steps)</summary>
      <ol class="reasoning-flow">${trace}</ol></details>
    <details class="raw"><summary>Limitations of this route</summary>
      <ul class="plain quiet">${data.limitations.map(l => `<li>${esc(l)}</li>`).join("")}</ul></details>
    <details class="raw"><summary>Full exploration output</summary>
      <pre>${esc(JSON.stringify(data, null, 2))}</pre></details></div>`;
}

async function runExploration(button) {
  const pair = current.pairs[Number(button.dataset.explore)];
  const output = button.closest(".stage").querySelector(".exploration-output");
  button.disabled = true;
  output.innerHTML = `<p class="quiet"><span class="spin"></span> Running the mechanistic route
    with the documented-record suppression lifted…</p>`;
  const send = () => fetch("/api/explore", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({drugs: pair.names}),
  });
  try {
    let response;
    try {
      response = await send();
    } catch (networkError) {
      // Same transient local-POST reset the analysis path retries; exploration is read-only.
      response = await send();
    }
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Exploration unavailable.");
    output.innerHTML = renderExploration(data);
  } catch (error) {
    output.innerHTML = `<div class="error">${esc(error.message)}</div>`;
  } finally {
    button.disabled = false;
  }
}

function renderTimeline(data) {
  const maximum = Math.max(0.01, ...data.timeline.map(step => step.elapsed_s || 0));
  return `<div class="panel"><h3>Measured execution time</h3><div class="timing-grid">
    ${data.timeline.map(step => `<div class="timing-row"><span>${esc(step.stage)}</span>
      <div class="timing-track"><span style="width:${(step.elapsed_s || 0) / maximum * 100}%"></span></div>
      <span class="mono">${step.elapsed_s == null ? "—" : `${num(step.elapsed_s, 3)} s`}</span>
      ${tag(readable(step.status), step.status === "unavailable" ? "k-warn" : "k-dim")}</div>`).join("")}
    </div></div>`;
}

async function runReplay(button) {
  const names = button.dataset.replayDrugs?.split(",") || current.pairs[Number(button.dataset.index)].names;
  const output = button.closest(".stage").querySelector(".replay-output");
  const params = new URLSearchParams({mode: button.dataset.replay});
  names.forEach(n => params.append("drug", n));
  button.disabled = true;
  output.textContent = "Running the frozen research replay…";
  try {
    const response = await fetch("/api/local-replay?" + params);
    const data = await response.json();
    if (!response.ok || data.status !== "available") throw new Error(data.error || "Replay unavailable.");
    const d = data.result;
    let highlights;
    if (d.rows) {
      highlights = `<ul class="plain">${d.rows.map(r => `<li><b>${esc(r.grouping)}</b>
        · ${esc(r.unscorable || readable(r.prediction?.label))} · score
        ${num(r.prediction?.calibrated_probability, 5)} / ${num(r.threshold, 5)}
        ${r.prediction ? ` · ${r.prediction.in_applicability_domain ? "in domain" : "outside domain"}` : ""}
        · S0 fold ${esc(r.s0_fold || "outside splits")}</li>`).join("")}</ul>`;
    } else {
      const sources = d.curated_substrate_evidence || [];
      const original = d.A_baseline_ladder?.findings || [];
      const extended = d.C_retrieved_extension_ladder?.findings || [];
      highlights = sources.length ? `<p>Baseline rule findings · ${esc(original.map(f => f.rule_id).join(", ") || "none")}
        <br>With retrieved extension · ${esc(extended.map(f => f.rule_id).join(", ") || "none")}</p>
        <ul class="plain">${sources.map(s => `<li>${esc(s.drug)} · ${esc(s.observation)}
        <a href="${httpUrl(s.dossier_url)}" target="_blank" rel="noopener">FDA dossier</a></li>`).join("")}</ul>`
        : `<p class="quiet">Neither identity has a curated substrate claim in this replay.</p>`;
    }
    output.innerHTML = `<p>Replay completed in ${num(data.elapsed_s, 2)} s.</p>${highlights}
      <details class="raw"><summary>Original replay output</summary><pre>${esc(JSON.stringify(d, null, 2))}</pre></details>`;
  } catch (error) {
    output.textContent = error.message;
  } finally {
    button.disabled = false;
  }
}

function renderWorkbenchEvaluation(e) {
  const split = (e.p2.comparisons || []).map(row => `<tr><th>${esc(row.split)}</th><td>${row.full?.total ?? "—"}</td>
    <td>${num(row.full_p2?.auroc)}</td><td>${row.controlled?.total ?? "—"}</td>
    <td>${num(row.controlled_p2?.auroc)}</td><td>${num(row.controlled_p2?.auprc)}</td>
    <td>${num(row.controlled_degree?.auroc)}</td></tr>`).join("");
  const external = Object.entries(e.p2.external?.settings || {}).map(([name, row]) => `<tr><th>${esc(name)}</th>
    <td>${row.evaluation_n}</td><td>${row.evaluation_effect}</td><td>${num(row.metrics.P2.auroc)}</td>
    <td>${num(row.metrics.P2.auprc)}</td><td>${num(row.metrics.B1.auroc)}</td></tr>`).join("");
  const triage = e.candidates.historical_breakdown || [];
  const total = triage.reduce((sum, row) => sum + row.count, 0);
  const labels = ["held", "context", "conflict", "retained"];
  const retained = triage.at(-1)?.count ?? 0;
  const substrate = e.substrate.panels || [];
  const pk = e.pk_studies?.reference_v1;
  const pk2 = e.pk_studies?.reference_v2;
  const exposure = e.pk_studies?.exposure;
  const groups = e.groups.aggregate || {};
  const macro = [
    ["Selected per-class models", groups.released_selection?.macro_ap],
    ["Tanimoto nearest neighbour", groups.tanimoto_neighbour?.macro_ap],
    ["Descriptor logistic", groups.descriptor_logistic?.macro_ap],
  ];
  const plot = (entries) => entries.filter(([, value]) => value != null).map(([label, value]) =>
    `<div class="metric-row"><span>${esc(label)}</span><div class="timing-track" aria-hidden="true">
      <span style="width:${100 * value}%"></span></div><b class="mono">${num(value, 3)}</b></div>`).join("");
  return `<div class="panel"><h3>Frozen property benchmarks</h3>
    <div class="benchmark-grid"><div><h4>CYP3A4 laboratory inhibition</h4>
      <p class="sub">ChEMBL CHEMBL340 · scaffold-held-out · n = ${e.p1.headline?.n ?? "—"}</p>
      ${plot([["AUROC", e.p1.headline?.auroc], ["Average precision", e.p1.headline?.auprc]])}</div>
      <div><h4>Six-label laboratory macro AP</h4>
      <p class="sub">ChEMBL v37 · scaffold/analogue-held-out · ${e.groups.split_totals?.test ?? "—"} test structures</p>
      ${plot(macro)}</div></div></div>
    <div class="panel"><h3>Frozen drug-group candidate triage</h3>
    <p class="sub">${total} original candidates → ${retained} retained on the same screened universe.
      This audit measures filtering decisions. Independent pair-level accuracy remains unestablished.</p>
    <div class="triage-bar" aria-label="Historical candidate triage">${triage.map((row, i) =>
      `<span class="triage-${labels[i]}" style="flex-grow:${row.count}" title="${esc(row.label)} · ${row.count}"></span>`).join("")}</div>
    <div class="triage-legend">${triage.map((row, i) => `<div><i class="triage-${labels[i]}"></i>
      <strong>${row.count}</strong> ${esc(row.label)} <small>${esc(row.gate)}</small></div>`).join("")}</div></div>
    <div class="panel"><h3>Frozen direct P2 comparisons</h3><p class="sub">DDInter Moderate/Major recorded vs unlabelled
      pairs. Controlled rows come from the frozen degree-matched evaluation. S0 has two training-fold drugs,
      S1 has one and S2 has neither.</p>
      <div class="scroll"><table><thead><tr><th>Split</th><th>Full n</th><th>Full AUROC</th><th>Controlled n</th>
        <th>Controlled AUROC</th><th>Controlled AP</th><th>Degree AUROC</th></tr></thead><tbody>${split}</tbody></table></div>
      <h4>Independent PK-DDIP human exposure classification</h4>
      <div class="scroll"><table><thead><tr><th>Setting</th><th>Scored n</th><th>Effects</th><th>P2 AUROC</th>
        <th>P2 AP</th><th>Degree AUROC</th></tr></thead><tbody>${external}</tbody></table></div></div>
    <div class="panel"><h3>CYP3A assay-turnover experiment</h3><p class="sub">Evaluation only · release gate withheld
      the predictor. The endpoint is high versus low laboratory turnover.</p>
      <div class="scroll"><table><thead><tr><th>Split</th><th>Family</th><th>n</th><th>AUROC</th><th>AP</th>
        <th>Domain coverage</th></tr></thead><tbody>${substrate.map(r => `<tr><td>${esc(r.split)}</td><td>${esc(r.family)}</td>
          <td>${r.n}</td><td>${num(r.auroc)}</td><td>${num(r.auprc)}</td><td>${pct(r.domain_coverage)}</td></tr>`).join("")}
      </tbody></table></div></div>
    <div class="panel"><h3>Human pharmacokinetic research</h3>
      <p class="quiet">Measured AUC studies depend on the tested regimen. Some rule evidence shares an upstream source.</p>
      ${pk ? `<p>Reference v1 · ${pk.eligible} primary pairs, ${pk.indeterminate} indeterminate.
        Retrieved rules flagged ${pk.methods.retrieved.tp} of ${pk.methods.retrieved.tp + pk.methods.retrieved.fn} effects.</p>` : ""}
      ${pk2?.fresh_classifiable ? `<p>Reference v2 · ${pk2.fresh_classifiable.rows} classifiable holdout rows.
        ${pk2.fresh_p2_states?.outside_domain ?? 0} were outside the P2 domain.</p>` : ""}
      ${exposure?.fitting_performed === false ? `<p>Exposure-aware feasibility · fitting was withheld after evidence
        and leakage checks. ${exposure.development?.after_blocking?.rows ?? "—"} development rows remained.</p>` : ""}
      <details class="raw"><summary>Frozen reference summaries</summary><pre>${esc(JSON.stringify(e.pk_studies, null, 2))}</pre></details>
      <div class="stage"><h4>Curated FDA substrate replay</h4>
        <p class="quiet">Run the original isolated comparison of ketoconazole and seladelpar against the frozen FDA claim.</p>
        <button type="button" class="btn ghost" data-replay="substrate"
          data-replay-drugs="ketoconazole,seladelpar">Replay the FDA example</button>
        <div class="replay-output" aria-live="polite"></div></div></div>`;
}

/* ---------- architecture and subsystems ---------- */

const STATUS_CLASS = {
  live: "k-rule", retrieval_rules: "k-retrieved", evaluation_only: "k-dim",
  disabled: "k-warn", historical: "k-dim", unavailable: "k-warn",
};

const ARCH_NODES = [
  {id: "input", x: 350, y: 14, w: 220, h: 34, label: "2–6 drug names", kind: "io"},
  {id: "d1", x: 350, y: 76, w: 220, h: 34, label: "D1 identity resolution", kind: "retrieval"},
  {id: "d4", x: 20, y: 140, w: 190, h: 34, label: "D4 structure · Morgan bits", kind: "molecular"},
  {id: "d2", x: 360, y: 140, w: 190, h: 34, label: "D2 DDInter records", kind: "retrieval"},
  {id: "d3", x: 700, y: 140, w: 200, h: 34, label: "D3 FDA / Stockley premises", kind: "retrieval"},
  {id: "p1", x: 20, y: 212, w: 190, h: 34, label: "P1 CYP3A4 inhibition", kind: "model"},
  {id: "groups", x: 20, y: 262, w: 190, h: 34, label: "6 group classifiers", kind: "model"},
  {id: "p2", x: 20, y: 312, w: 190, h: 34, label: "P2 direct pair (experimental)", kind: "model"},
  {id: "gate", x: 260, y: 262, w: 190, h: 34, label: "v1.1 evidence gate", kind: "rule"},
  {id: "r2", x: 600, y: 230, w: 200, h: 34, label: "R2 mechanistic rules", kind: "rule"},
  {id: "dg", x: 600, y: 294, w: 200, h: 34, label: "DG-001…004 group rules", kind: "rule"},
  {id: "x1", x: 360, y: 384, w: 220, h: 34, label: "X1 reconciliation · tiering", kind: "rule"},
  {id: "out", x: 360, y: 446, w: 220, h: 34, label: "Tiered pairwise findings", kind: "io"},
];

const ARCH_EDGES = [
  ["input", "d1"], ["d1", "d4"], ["d1", "d2"], ["d1", "d3"],
  ["d4", "p1"], ["d4", "groups"], ["d4", "p2"],
  ["p1", "r2"], ["d3", "r2"], ["groups", "gate"], ["d3", "gate"], ["gate", "dg"],
  ["r2", "x1"], ["dg", "x1"], ["d2", "x1"], ["p2", "x1"], ["x1", "out"],
];

function archDiagram() {
  const byId = new Map(ARCH_NODES.map(n => [n.id, n]));
  const edges = ARCH_EDGES.map(([from, to]) => {
    const a = byId.get(from), b = byId.get(to);
    const ax = a.x + a.w / 2, ay = a.y + a.h, bx = b.x + b.w / 2, by = b.y;
    const mid = ay + (by - ay) / 2;
    const path = Math.abs(ax - bx) < 2
      ? `M ${ax} ${ay} L ${bx} ${by}`
      : `M ${ax} ${ay} C ${ax} ${mid}, ${bx} ${mid}, ${bx} ${by}`;
    return `<path class="arch-edge" d="${path}" marker-end="url(#arch-arrow)"/>`;
  }).join("");
  const nodes = ARCH_NODES.map(n => `<g class="arch-node arch-${n.kind}">
    <rect x="${n.x}" y="${n.y}" width="${n.w}" height="${n.h}" rx="6"/>
    <text x="${n.x + n.w / 2}" y="${n.y + n.h / 2 + 4}">${esc(n.label)}</text></g>`).join("");
  return `<svg class="arch-diagram" viewBox="0 0 920 496" role="img"
      aria-label="Pipeline from entered drug names through identity, structure, retrieval, models and rules to tiered findings">
    <defs><marker id="arch-arrow" viewBox="0 0 10 10" refX="9" refY="5"
        markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 0 L 10 5 L 0 10 z"/></marker></defs>
    ${edges}${nodes}</svg>`;
}

function metricBars(metrics) {
  if (!metrics.length) return "";
  return `<div class="arch-metrics">${metrics.map(m => {
    const ratio = m.format === "ratio" && m.value <= 1 && m.value >= 0;
    return `<div class="metric-row"><span>${esc(m.label)}</span>
      ${ratio ? `<div class="timing-track" aria-hidden="true">
        <span style="width:${100 * m.value}%"></span></div>` : `<div class="timing-track blank"></div>`}
      <b class="mono">${ratio ? num(m.value, 3) : Number(m.value).toLocaleString()}</b>
      ${m.note ? `<small>${esc(m.note)}</small>` : ""}</div>`;
  }).join("")}</div>`;
}

function subsystemCard(s) {
  const runtime = s.runtime_status && s.runtime_status !== s.status
    ? tag(readable(s.runtime_status), s.runtime_status === "available" ? "k-rule" : "k-warn") : "";
  const field = (label, value) => value
    ? `<div class="arch-field"><dt>${label}</dt><dd>${esc(value)}</dd></div>` : "";
  return `<details class="panel arch-card"><summary>
      <b>${esc(s.name)}</b>${tag(readable(s.status), STATUS_CLASS[s.status] || "k-dim")}${runtime}
      <span class="arch-purpose">${esc(s.purpose)}</span></summary>
    <p class="quiet arch-meaning">${esc(s.status_meaning)}</p>
    ${s.scope ? `<p class="arch-scope">${esc(s.scope)}</p>` : ""}
    ${metricBars(s.metrics || [])}
    ${s.not_ddi ? `<p class="notice">${esc(s.not_ddi)}</p>` : ""}
    <dl class="arch-fields">
      ${field("Input → output", s.io)}
      ${field("Method", s.method)}
      ${field("Measured on", s.data)}
      ${field("Contribution to DDI prediction", s.contribution)}
      ${field("Known limits and failure modes", s.limitation)}
      ${field("Most valuable next improvement", s.improvement)}
      ${field("Source code", s.code)}
    </dl></details>`;
}

let architectureLoaded = false;
async function loadArchitecture() {
  if (architectureLoaded) return;
  const out = $("#architecture-out");
  out.innerHTML = `<div class="panel">Loading the subsystem catalogue…</div>`;
  try {
    const response = await fetch("/api/subsystems");
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Catalogue unavailable.");
    const byId = new Map(data.subsystems.map(s => [s.id, s]));
    const stages = [...new Set(data.subsystems.map(s => s.stage))];
    const legend = Object.entries(data.status_meaning).map(([key, meaning]) =>
      `<div><i>${tag(readable(key), STATUS_CLASS[key] || "k-dim")}</i>
        <span>${esc(meaning)}</span></div>`).join("");
    const pathways = Object.values(data.pathways).map(group => `<div class="arch-pathway">
      <h4>${esc(group.title)}</h4><p class="quiet">${esc(group.note)}</p>
      <ul class="plain">${group.ids.map(id => byId.get(id)).filter(Boolean).map(s =>
        `<li>${esc(s.name)}${tag(readable(s.status), STATUS_CLASS[s.status] || "k-dim")}</li>`).join("")}</ul>
      </div>`).join("");
    const bodies = stages.map(stage => `<h3 class="arch-stage">${esc(stage)}</h3>
      ${data.subsystems.filter(s => s.stage === stage).map(subsystemCard).join("")}`).join("");
    const list = (items) => `<ul class="arch-list">${items.map(t => `<li>${esc(t)}</li>`).join("")}</ul>`;
    out.innerHTML = `<div class="section-heading"><div><h2>Architecture &amp; subsystems</h2>
      <p class="sub">Every subsystem in the project, including the ones that never run on your input.
        Descriptions summarise the committed audit; every number here is read from the same frozen
        artifacts as Research evaluation.</p></div></div>
      <div class="panel"><h3>How a request flows</h3>${archDiagram()}
        <p class="quiet">Models feed premises into rules; rules and retrieval feed X1, which is the
          only component that assigns an evidence tier. Nothing is averaged into a single score.</p></div>
      <div class="panel"><h3>What each status means</h3>
        <div class="arch-legend">${legend}</div>
        <p class="quiet">None of these means "no interaction".</p></div>
      <div class="panel"><h3>Pathways</h3><div class="arch-pathways">${pathways}</div></div>
      <div class="panel"><h3>Major research findings</h3>${list(data.findings)}</div>
      <div class="panel"><h3>Unresolved scientific limitations</h3>${list(data.limitations)}</div>
      <div class="panel"><h3>Ranked recommendations</h3>${list(data.recommendations)}</div>
      <h3 class="arch-stage-lead">Subsystem detail · ${data.subsystems.length} subsystems</h3>
      ${bodies}
      <p class="quiet">Full audit · <code>${esc(data.audit_report)}</code></p>`;
    architectureLoaded = true;
  } catch (error) {
    out.innerHTML = `<div class="error">Could not load the subsystem catalogue: ${esc(error.message)}</div>`;
  }
}

document.addEventListener("click", (event) => {
  const target = event.target.closest(
    "[data-pair], [data-heat-pair], [data-drug-key], [data-open-tab], [data-replay], [data-explore]");
  if (!target) return;
  if (target.dataset.openTab) {
    openTab(target.dataset.openTab);
    return;
  }
  if (target.dataset.explore !== undefined && current) {
    runExploration(target);
    return;
  }
  if (target.dataset.replayDrugs) {
    runReplay(target);
    return;
  }
  if (!current) return;
  const pair = target.dataset.pair ?? target.dataset.heatPair;
  if (pair != null) {
    openTab("pairs");
    renderPairWorkbench(current, Number(pair));
    const replacement = document.querySelector(`.pair-link[data-pair="${Number(pair)}"]`);
    replacement?.focus({preventScroll: true});
    return;
  }
  if (target.dataset.drugKey) {
    openTab("molecules");
    document.getElementById("molecule-" + target.dataset.drugKey)?.scrollIntoView({block: "start"});
    return;
  }
  if (target.dataset.replay) runReplay(target);
});

document.addEventListener("keydown", event => {
  const target = event.target.closest(".net-node, .net-edge");
  if (target && ["Enter", " "].includes(event.key)) {
    event.preventDefault();
    target.dispatchEvent(new MouseEvent("click", {bubbles: true}));
  }
});

fetch("/api/health").then(async response => {
  const health = await response.json();
  $("#workspace-health").textContent = health.ok ? "Local data ready" : "Local data unavailable";
  $("#workspace-health").classList.toggle("healthy", health.ok);
  if (!health.ok) $("#workspace-health").title = health.store_error || (health.missing_artifacts || []).join(", ");
}).catch(() => { $("#workspace-health").textContent = "Backend unavailable"; });
