/* Unified DDI research dashboard — renders whatever the backend reports, nothing more.
   No value displayed here is computed in the browser: every score, threshold, status and
   citation comes from a subsystem's own output. */
"use strict";

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = (v, d = 3) => (v === null || v === undefined || v === "") ? "—" : Number(v).toFixed(d);
const pct = (v) => (v === null || v === undefined) ? "—" : (Number(v) * 100).toFixed(1) + "%";

let drugs = [];
let current = null;
let running = false;
const publicDemo = document.body.dataset.publicDemo === "yes";
const maxDrugs = Number(document.body.dataset.maxDrugs);
const httpUrl = (url) => /^https?:\/\//i.test(url || "") ? esc(url) : "#";

/* ---------- evidence-kind styling ---------- */
const KIND_CLASS = {
  retrieved: "k-retrieved", measured: "k-measured", predicted: "k-predicted",
  rule_derived: "k-rule", hypothesis: "k-hypothesis",
};
const tag = (text, cls) => `<span class="tag ${cls || "k-dim"}">${esc(text)}</span>`;
const kindTag = (kind) => tag(kind, KIND_CLASS[kind] || "k-dim");

const HEADLINE = {
  documented: ["Documented record retrieved", "k-retrieved"],
  mechanism_retrieved: ["Mechanism from retrieved premises", "k-measured"],
  mechanism_predicted: ["Mechanism needing an ML premise", "k-predicted"],
  group_hypothesis: ["Group-rule hypothesis", "k-hypothesis"],
  group_withheld: ["Group hypothesis withheld by the gate", "k-warn"],
  p2_signal: ["Experimental statistical signal", "k-accent"],
  insufficient_evidence: ["Insufficient evidence", "k-dim"],
};

/* ---------- input ---------- */
function renderChips() {
  $("#chips").innerHTML = drugs.length
    ? drugs.map((d, i) => `<span class="chip">${esc(d)}
        <button type="button" data-i="${i}" aria-label="Remove ${esc(d)}">×</button></span>`).join("")
    : `<span class="quiet">No drugs added yet.</span>`;
  const n = drugs.length;
  $("#pair-hint").textContent = n >= 2
    ? `${n} drugs → ${(n * (n - 1)) / 2} unique pairs`
    : "Add at least two drugs.";
  $("#analyse-btn").disabled = running || n < 2;
}

function addDrug(raw) {
  const name = (raw || "").trim();
  if (!name) return;
  if (drugs.length >= maxDrugs) {
    showError(`Enter at most ${maxDrugs} drug names per analysis.`);
    return;
  }
  if (drugs.some((d) => d.toLowerCase() === name.toLowerCase())) {
    showError(`"${name}" is already in the list. Each drug is analysed once.`);
    return;
  }
  drugs.push(name);
  $("#drug-input").value = "";
  clearError();
  renderChips();
}

const showError = (msg) => { $("#input-error").innerHTML = `<div class="error">${esc(msg)}</div>`; };
const clearError = () => { $("#input-error").innerHTML = ""; };

/* ---------- tabs ---------- */
document.querySelectorAll('nav button[role="tab"]').forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll('nav button[role="tab"]').forEach((b) =>
      b.setAttribute("aria-selected", String(b === btn)));
    document.querySelectorAll('section[role="tabpanel"]').forEach((s) => { s.hidden = true; });
    $("#tab-" + btn.dataset.tab).hidden = false;
    if (btn.dataset.tab === "evaluation") loadEvaluation();
    // The architecture view ships with the local workbench only.
    if (btn.dataset.tab === "architecture" && typeof loadArchitecture === "function") loadArchitecture();
  });
});

/* ---------- overview ---------- */
function renderOverview(a) {
  const c = a.counts.values, labels = a.counts.labels;
  const order = ["pairs_total", "documented", "mechanism_retrieved", "mechanism_predicted",
    "group_candidates", "group_withheld", "p2_signal", "insufficient"];
  const kpis = order.map((k) => `<div class="kpi"><div class="v">${publicDemo &&
      ["documented", "p2_signal"].includes(k) ? "Unavailable" : c[k]}</div>
      <div class="l">${esc(labels[k])}</div></div>`).join("");
  const subs = a.subsystems.map((s) => {
    const cls = { available: "k-retrieved", unavailable: "k-bad",
      evaluation_only: "k-dim", disabled_for_candidate_generation: "k-warn" }[s.status] || "k-dim";
    return `<tr><td><b>${esc(s.name)}</b></td><td>${tag(s.status.replace(/_/g, " "), cls)}</td>
      <td class="mono">${esc(s.version || "—")}</td><td>${esc(s.role)}</td>
      <td class="quiet">${esc(s.note)}${s.error ? `<br><span class="k-bad">${esc(s.error)}</span>` : ""}</td>
      <td class="n">${s.elapsed_s === null || s.elapsed_s === undefined ? "—" : num(s.elapsed_s, 2) + "s"}</td></tr>`;
  }).join("");
  const unresolved = a.unresolved.length
    ? `<div class="panel"><h3>Inputs not resolved</h3><table><thead><tr><th>Input</th>
        <th>Status</th><th>Rival candidates</th></tr></thead><tbody>${a.unresolved.map((u) =>
      `<tr><td>${esc(u.input)}</td><td>${tag(u.status, "k-bad")}</td>
        <td class="mono">${esc((u.candidates || []).join(", ") || "—")}</td></tr>`).join("")}
       </tbody></table><p class="quiet">An unresolved name is reported rather than guessed. An
       ambiguous name is a refusal to choose between rivals, not a failure.</p></div>` : "";

  $("#overview-out").innerHTML = `
    <div class="panel"><h2>Screening overview</h2>
      <p class="sub">Request <span class="mono">${esc(a.request_id)}</span> ·
        ${esc(a.created_utc)} · ${num(a.raw.elapsed_s, 2)}s ·
        schema <span class="mono">${esc(a.schema_version)}</span></p>
      <div class="grid">${kpis}</div>
      <p class="quiet" style="margin-top:12px">Every count above is labelled with the statement it
        measures. None of them counts a confirmed interaction.</p>
    </div>
    ${unresolved}
    <div class="panel"><h2>Subsystem availability</h2>
      <p class="sub">A subsystem reported as unavailable says nothing about any pair. Results from
        the subsystems that did run are unaffected.</p>
      <div class="scroll"><table><thead><tr><th>Subsystem</th><th>Status</th><th>Version</th>
        <th>Role</th><th>Note</th><th class="n">Time</th></tr></thead><tbody>${subs}</tbody></table></div>
    </div>
    <div class="panel"><h3>How to read evidence kinds</h3>
      <div class="legend">
        ${kindTag("retrieved")} read from a source document
        ${kindTag("measured")} an experimental assay value
        ${kindTag("predicted")} an ML model output
        ${kindTag("rule_derived")} a deterministic rule over premises
        ${kindTag("hypothesis")} a candidate no source confirms for this pair
      </div></div>`;
}

/* ---------- molecules ---------- */
function fpGrid(fp) {
  if (!fp || !fp.preview) return `<p class="quiet">No fingerprint generated.</p>`;
  const cells = fp.preview.map((b) => `<i class="${b ? "on" : ""}"></i>`).join("");
  return `<div class="fp">${cells}</div>
    <p class="quiet">${fp.on_bits}/${fp.n_bits} bits set (density ${num(fp.density, 4)}).
    The grid folds the real ${fp.n_bits}-bit vector ${fp.preview_fold}:1 for display; the bit
    indices below are the actual positions that are on.</p>
    <details class="raw"><summary>Set bit indices (${fp.set_bit_indices.length})</summary>
      <pre>${esc(fp.set_bit_indices.join(", "))}</pre></details>`;
}

function renderMolecules(a) {
  const cards = a.drugs.map((d) => {
    if (!d.resolved) {
      return `<div class="panel"><h3>${esc(d.input_name)}</h3>
        <p>${tag(d.identity_status || "unresolved", "k-bad")}</p>
        <p class="quiet">${esc(d.candidates.length ? "Rival candidates: " + d.candidates.join(", ")
          : "No verified identity, so no structure was processed.")}</p></div>`;
    }
    const fp = d.fingerprint;
    const desc = Object.entries(d.descriptors || {}).map(([k, v]) =>
      `<tr><td>${esc(k)}</td><td class="n mono">${num(v, 4)}</td></tr>`).join("");
    return `<div class="panel molecule-card" id="molecule-${esc(d.drug_key)}">
      <h3>${esc(d.canonical_name)} <span class="quiet">— entered as "${esc(d.input_name)}"</span></h3>
      ${d.structure_png ? `<img class="molecule-drawing" src="data:image/png;base64,${esc(d.structure_png)}"
        width="440" height="240" alt="RDKit structure of ${esc(d.canonical_name)}">` : ""}
      <table><tbody>
        <tr><th>Identity</th><td>${tag(d.identity_status, "k-retrieved")} ${esc(d.modality || "")}</td></tr>
        <tr><th>Resolution</th><td>${esc(d.identity_route || "Recorded identity")}
          ${d.rxcui ? ` · RxCUI ${esc(d.rxcui)}` : ""}
          ${d.pubchem_cid ? ` · <a href="https://pubchem.ncbi.nlm.nih.gov/compound/${esc(d.pubchem_cid)}"
            target="_blank" rel="noopener">PubChem ${esc(d.pubchem_cid)}</a>` : ""}</td></tr>
        <tr><th>Drug key</th><td class="mono">${esc(d.drug_key)}</td></tr>
        <tr><th>InChIKey</th><td class="mono">${esc(d.inchikey)}</td></tr>
        <tr><th>SMILES (standardised)</th><td class="mono">${esc(d.smiles_std)}</td></tr>
        <tr><th>Structure</th><td>${esc(d.structure_status)}${d.failure
          ? ` <span class="k-bad">${esc(d.failure)}</span>` : ""}</td></tr>
        ${fp ? `<tr><th>Fingerprint</th><td>${esc(fp.type)}, radius ${fp.radius},
          ${fp.n_bits} bits <span class="quiet">(${esc(fp.origin === "store_cache"
            ? "from the store's cached representation" : "computed now")},
          schema ${esc(fp.feature_version)})</span></td></tr>` : ""}
      </tbody></table>
      ${fpGrid(fp)}
      ${desc ? `<details class="raw"><summary>RDKit descriptors (${Object.keys(d.descriptors).length})</summary>
        <table><tbody>${desc}</tbody></table></details>` : ""}
      <details class="raw"><summary>Identity provenance (${d.identity_sources.length})</summary>
        <pre>${esc(d.identity_sources.join("\n"))}</pre></details>
    </div>`;
  }).join("");
  $("#molecules-out").innerHTML = `<h2>Molecular processing</h2>
    <p class="sub">Standardisation, fingerprints and descriptors from the project's own
      <span class="mono">ddi.data.chem.features</span>. The bit grids are the real generated
      vectors, folded only for display.</p>
    ${!publicDemo ? renderSimilarity(a) : ""}<div class="cards">${cards}</div>`;
}

/* ---------- models ---------- */
function p1Row(d) {
  const p = d.p1;
  if (!p) return `<tr><td>${esc(d.canonical_name)}</td><td colspan="7" class="quiet">
    P1 was not invoked for this drug in any pair.</td></tr>`;
  const emitted = p.status === "accepted";
  return `<tr><td>${esc(d.canonical_name)}</td>
    <td>${esc(p.property || "")}<br><span class="quiet mono">${esc(p.field || "")}</span></td>
    <td class="n mono">${num(p.probability, 4)}</td>
    <td class="n mono">${num(p.threshold, 4)}</td>
    <td class="n mono">${num(p.max_train_tanimoto, 4)}</td>
    <td>${p.in_domain === null || p.in_domain === undefined ? "—"
      : tag(p.in_domain ? "in domain" : "outside domain", p.in_domain ? "k-retrieved" : "k-bad")}</td>
    <td>${tag(emitted ? "claim emitted" : "no claim", emitted ? "k-predicted" : "k-dim")}</td>
    <td class="quiet">${esc(P1_WHY[p.status] || p.status)}<br>
      <span class="mono">${esc(p.model_version || "")} · ${esc(p.training_source || "")}</span></td></tr>`;
}
const P1_WHY = {
  accepted: "Scored, in domain and above threshold, so an ungraded experimental premise was added.",
  retrieved_property: "Retrieved inhibitor evidence took priority over the model.",
  missing_independent_substrate: "The partner lacks an independently retrieved FDA substrate premise, so P1 was not asked.",
  below_threshold: "Scored but below the reporting threshold, so no claim was emitted.",
  outside_domain: "Outside the applicability domain, so no probability was produced.",
};

function groupRows(d) {
  if (!d.groups.length) {
    return `<tr><td colspan="9" class="quiet">No group scores
      ${d.group_scoring_status ? `(${esc(d.group_scoring_status)})` : ""}.</td></tr>`;
  }
  return d.groups.map((g) => {
    const gateCls = { eligible: "k-retrieved", uncertain: "k-warn", excluded: "k-bad" }[g.gate_outcome];
    const checks = (g.gate_checks || []).map((h) => h.check).join(", ");
    return `<tr><td><b>${esc(g.label)}</b><br><span class="quiet mono">${esc(g.training_target || "")}
        ${g.family ? ` · ${esc(g.family)}` : ""}</span></td>
      <td>${g.retrieved ? kindTag("measured") : g.probability == null ? "—" : kindTag("predicted")}</td>
      <td class="n mono">${num(g.probability, 5)}</td>
      <td class="n mono">${num(g.threshold, 4)}</td>
      <td class="n mono">${num(g.similarity, 4)}</td>
      <td>${esc(g.model_status || "—")}</td>
      <td>${g.gate_outcome ? tag(g.gate_outcome, gateCls) : "—"}</td>
      <td class="quiet">${esc(checks || "—")}</td>
      <td class="quiet">${esc(g.retrieved_source || "—")}</td></tr>`;
  }).join("");
}

function renderModels(a) {
  const p1 = a.drugs.map(p1Row).join("");
  const groups = a.drugs.map((d) => `<h3>${esc(d.canonical_name || d.input_name)}
      ${d.group_scoring_status ? tag(d.group_scoring_status, d.group_scoring_status === "scored"
        ? "k-retrieved" : "k-warn") : ""}</h3>
    <div class="scroll"><table><thead><tr><th>Group</th><th>Evidence</th><th class="n">Calibrated probability</th>
      <th class="n">Threshold</th><th class="n">Nearest train Tanimoto</th><th>Model status</th>
      <th>Gate</th><th>Checks</th><th>Retrieved source</th></tr></thead>
      <tbody>${groupRows(d)}</tbody></table></div>`).join("");
  const p2 = a.pairs.map((p) => {
    const d = p.p2 || {};
    return `<tr><td>${esc(p.names.join(" + "))}</td>
      <td class="n mono">${num(d.score, 5)}</td><td class="n mono">${num(d.threshold, 5)}</td>
      <td>${esc(d.setting || "—")}</td>
      <td>${d.domain ? tag(d.domain.inside ? "in domain" : "outside domain",
        d.domain.inside ? "k-retrieved" : "k-bad") : "—"}</td>
      <td>${tag(d.status || "—", d.status === "experimental_signal" ? "k-accent" : "k-dim")}</td></tr>`;
  }).join("");
  const sert = a.subsystems.find((s) => s.name === "drug-groups-sert");
  const substrate = a.subsystems.find((s) => s.name === "cyp3a-substrate");

  $("#models-out").innerHTML = `<h2>Model inference explorer</h2>
    <p class="sub">Each model's own output, at its own threshold, with its own applicability rule.
      Nothing here is averaged or combined.</p>

    <div class="panel"><h3>CYP3A4 P1 — Random Forest property model</h3>
      <p class="sub">Predicts <b>experimental CYP3A4 inhibition (IC50 ≤ 10 µM)</b> for one
        molecule. It is asked only when the partner has an independently retrieved FDA substrate
        premise and the pair has no documented record — the condition the validated pipeline
        imposes, not a UI choice.</p>
      <div class="scroll"><table><thead><tr><th>Drug</th><th>Predicted property</th>
        <th class="n">Probability</th><th class="n">Threshold</th><th class="n">Nearest train Tanimoto</th>
        <th>Domain</th><th>Outcome</th><th>Why</th></tr></thead><tbody>${p1}</tbody></table></div>
    </div>

    ${!publicDemo ? renderPropertyComparison(a) : ""}
    <div class="panel"><h3>Drug-group classification — six molecular classes</h3>
      <p class="sub">Per-class calibrated probability against that class's own validation-selected
        threshold and applicability domain [.30,.85). The <b>Gate</b> column is the v1.1 evidence
        gate's verdict on using that premise for an interaction candidate.</p>
      ${groups}
      <p class="quiet">${tag("SERT diagnostic only", "k-warn")} ${esc(sert ? sert.note : "")}</p>
    </div>

    <div class="panel"><h3>Direct P2 — experimental pairwise model</h3>
      <p class="sub">Discriminates recorded DDInter Moderate/Major labels on a frozen benchmark.
        Kept entirely separate from the mechanistic routes and never combined with them.</p>
      <div class="scroll"><table><thead><tr><th>Pair</th><th class="n">Score</th>
        <th class="n">Frozen threshold</th><th>Setting</th><th>Domain</th><th>Status</th>
        </tr></thead><tbody>${p2}</tbody></table></div>
      <ul class="plain quiet">${(a.pairs.find((p) => p.p2 && p.p2.limitations) || { p2: { limitations: [] } })
        .p2.limitations.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>
    </div>

    <div class="panel"><h3>Other experiments — evaluation only</h3>
      <p class="quiet">${tag("evaluation only", "k-dim")} <b>CYP3A substrate model.</b>
        ${esc(substrate ? substrate.note : "")} No live inference is offered, because offering it
        would imply a validation that does not exist.</p>
    </div>`;
}

/* ---------- pairs ---------- */
function premiseList(premises) {
  return (premises || []).map((p) => {
    const kind = p.kind === "predicted" ? "predicted" : (p.evidence ? "measured" : "retrieved");
    return `<li>${kindTag(kind)} <b>${esc(p.name)}</b>
      <span class="mono">${esc(p.group || "")}</span>
      ${p.probability !== null && p.probability !== undefined
        ? `probability <span class="mono">${num(p.probability, 5)}</span>` : ""}
      ${p.source ? `<br><span class="quiet mono">${esc(p.source)}</span>` : ""}
      ${p.evidence ? `<br><span class="quiet">assay ${esc(p.evidence.assay || "")},
        ${esc(p.evidence.relation || "")}${esc(p.evidence.nm ?? "")} nM${p.evidence.pubmed_id
        ? `, PMID ${esc(p.evidence.pubmed_id)}` : ""}</span>` : ""}</li>`;
  }).join("");
}

function r2Block(p) {
  if (!p.r2_findings.length) return "";
  return p.r2_findings.map((f) => `<div class="panel" style="margin:8px 0">
    <b>${esc(f.rule_id)}</b> ${kindTag("rule_derived")}
    <span class="mono">${esc(f.mechanism)}</span>
    <p style="margin:6px 0"><b>${esc(f.perpetrator_name || f.perpetrator)}</b> →
      <b>${esc(f.victim_name || f.victim)}</b>${f.direction ? ` — ${esc(f.direction)}` : ""}</p>
    <ul class="plain">${(f.premises || []).map((pr) => `<li>${kindTag(
      (pr.claim && pr.claim.provenance && pr.claim.provenance.kind) === "predicted"
        ? "predicted" : "retrieved")} ${esc(pr.statement)}</li>`).join("")}</ul>
    <p class="quiet">Citation: ${esc(f.citation)}</p>
    ${(f.exceptions || []).length ? `<details class="raw"><summary>Rule exceptions
      (${f.exceptions.length})</summary><ul class="plain quiet">${f.exceptions.map((e) =>
      `<li>${esc(e)}</li>`).join("")}</ul></details>` : ""}
    <p class="quiet">Weakest premise: ${esc(f.weakest_premise_kind || "—")}</p>
  </div>`).join("");
}

function groupBlock(p) {
  const live = p.group_candidates.map((c) => `<div class="panel" style="margin:8px 0">
      <b>${esc(c.id)}</b> ${kindTag("hypothesis")}
      ${tag(esc(c.evidence_scope || "").replace(/_/g, " "), "k-warn")}
      <p style="margin:6px 0">${esc(c.mechanism)}</p>
      <p class="quiet">${esc(c.hypothesis)}</p>
      <h4 style="font-size:.8rem;color:var(--muted);margin:8px 0 3px">PREMISES</h4>
      <ul class="plain">${premiseList(c.premises)}</ul>
      <details class="raw"><summary>Source, evidence strength and caveats</summary>
        <p class="quiet">${esc(c.evidence_strength || "")}</p>
        <ul class="plain quiet">${(c.qualifiers || []).map((q) => `<li>${esc(q)}</li>`).join("")}</ul>
        <p class="quiet">${esc(c.source)}${c.url ? ` — <a href="${httpUrl(c.url)}" target="_blank"
          rel="noopener">source</a>` : ""}</p></details>
    </div>`).join("");
  const gate = p.group_gate || {};
  const withheld = (gate.candidates_withheld_by_gate || 0) > 0 || p.group_candidates_v1.length > p.group_candidates.length;
  const withheldBlock = withheld ? `<div class="panel" style="margin:8px 0">
      ${tag("withheld by the evidence gate", "k-warn")}
      <p style="margin:6px 0">The v1 route matched
        <b>${p.group_candidates_v1.map((c) => esc(c.id)).join(", ") || "—"}</b>;
        after the gate ${p.group_candidates.length
          ? `only <b>${p.group_candidates.map((c) => esc(c.id)).join(", ")}</b> remain`
          : "<b>none remain</b>"}.</p>
      <ul class="plain">
        ${(gate.excluded_premises || []).map(([d, g]) =>
          `<li>${tag("excluded", "k-bad")} <b>${esc(d)}</b> <span class="mono">${esc(g)}</span></li>`).join("")}
        ${(gate.uncertain_premises || []).map(([d, g]) =>
          `<li>${tag("uncertain", "k-warn")} <b>${esc(d)}</b> <span class="mono">${esc(g)}</span>
           — route, formulation or exposure not established</li>`).join("")}
      </ul>
      <p class="quiet">${esc(gate.note || "")}</p></div>` : "";
  return live + withheldBlock;
}

function pairCard(p, i, active = false) {
  const [label, cls] = HEADLINE[p.headline] || [p.headline, "k-dim"];
  const doc = p.documented || {};
  const documented = doc.status === "documented" || doc.status === "partial";
  const p2 = p.p2 || {};
  return `<details class="pair" data-i="${i}" ${active ? "open" : ""}>
    <summary><span class="name">${esc(p.names.join("  +  "))}</span>
      ${tag(label, cls)}
      ${p.evidence_classes.filter((c) => c !== p.headline).map((c) =>
        tag((HEADLINE[c] || [c, "k-dim"])[0], (HEADLINE[c] || [c, "k-dim"])[1])).join(" ")}
    </summary>
    <div class="body">

      <div class="stage ${documented ? "on" : ""}"><h4>1 · Documented record (DDInter)</h4>
        ${documented
          ? `<p>${kindTag("retrieved")} <b>${esc(doc.status)}</b>
             ${doc.severity_text ? `· source severity <b>${esc(doc.severity_text)}</b>
               <span class="quiet">(quoted verbatim, never modelled)</span>` : ""}</p>
             ${doc.mechanism_text ? `<p class="quiet">Source mechanism text:
               “${esc(doc.mechanism_text)}”</p>` : ""}
             ${doc.description ? `<p class="quiet">${esc(doc.description)}</p>` : ""}
             ${doc.management_text ? `<p class="quiet">Source annotation · ${esc(doc.management_text)}</p>` : ""}
             <p class="quiet mono">${esc((doc.provenance || []).map((v) => v.source).join("; "))}</p>`
          : doc.status === "unavailable" ? `<p class="quiet">Documented lookup has incomplete source
             coverage for this pair.</p>` : `<p class="quiet">No interaction record found in the sources searched
             (${esc((doc.sources_searched || []).join(", ") || "none")}). That is a statement about
             the coverage of those sources, not about this pair's pharmacology.</p>`}
      </div>

      <div class="stage ${p.r2_findings.length ? "on" : ""}">
        <h4>2 · Mechanistic reasoning (R2 + CYP3A4 P1)</h4>
        ${r2Block(p) || `<p class="quiet">No complete mechanistic route from the available
          properties.</p>`}
        ${p.p1_assessments.length ? `<details class="raw"><summary>P1 assessments for this pair
          (${p.p1_assessments.length})</summary><pre>${esc(JSON.stringify(p.p1_assessments, null, 1))}</pre>
          </details>` : `<p class="quiet">P1 supplied no pairwise premise. Documented records and
            retrieved evidence take priority. The molecular diagnostic is shown under Model inference.</p>`}
      </div>

      <div class="stage ${p.group_candidates.length ? "on" : ""}">
        <h4>3 · Drug-group rules and the evidence gate</h4>
        ${groupBlock(p) || `<p class="quiet">No group-interaction rule matched a complete premise
          set for this pair.</p>`}
      </div>

      <div class="stage ${p2.status === "experimental_signal" ? "on" : ""}">
        <h4>4 · Experimental direct P2 signal</h4>
        ${p2.status && !p2.error
          ? `<p>${tag(p2.status.replace(/_/g, " "), p2.status === "experimental_signal"
              ? "k-accent" : "k-dim")}
             score <span class="mono">${num(p2.score, 5)}</span> vs frozen threshold
             <span class="mono">${num(p2.threshold, 5)}</span>, setting ${esc(p2.setting || "—")}</p>
             <p class="quiet">${esc(p2.description || "")}</p>
             <p class="quiet">${esc(p2.model_version)} · ${esc(p2.grouping)} · fold ${esc(p2.frozen_fold || "outside splits")}
               ${p2.domain ? ` · nearest training similarity ${num(p2.domain.min_similarity, 4)}
                  (floor ${num(p2.domain.floor, 2)})` : ""}</p>
             <p class="quiet">${esc(p2.benchmark || "")}</p>`
          : `<p class="quiet">${tag("unavailable", "k-bad")} ${esc(p2.error || p2.note || "not run")}</p>`}
      </div>

      ${p.contradictions.length ? `<div class="stage on"><h4>5 · Contradicted evidence</h4>
        <ul class="plain">${p.contradictions.map((c) => `<li>${tag("contradicted", "k-bad")}
          <b>${esc(c.drug)}</b> <span class="mono">${esc(c.group)}</span> predicted
          <span class="mono">${num(c.predicted_probability, 5)}</span> — ${esc(c.reason)}
          ${c.url ? `<br><a href="${httpUrl(c.url)}" target="_blank" rel="noopener">independent source</a>` : ""}
          </li>`).join("")}</ul></div>` : ""}

      <div class="stage"><h4>${p.contradictions.length ? "6" : "5"} · Research summary</h4>
        <ul class="plain">${p.summary.map((s) => `<li>${esc(s)}</li>`).join("")}</ul>
        ${p.limitations.length ? `<h4 style="margin-top:10px">Assessment limitations</h4>
          <ul class="plain warnlist">${p.limitations.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>` : ""}
        <p class="quiet">Assembled by a deterministic template over the recorded decisions above.
          No combined probability, no severity, no LLM.</p>
      </div>

      ${active && !publicDemo ? renderPairExtras(p, i) : ""}
      <details class="raw"><summary>Raw subsystem output for this pair</summary>
        <pre>${esc(JSON.stringify({ documented: p.documented, r2_findings: p.r2_findings,
          group_candidates: p.group_candidates, group_gate: p.group_gate, p2: p.p2 }, null, 1))}</pre>
      </details>
    </div></details>`;
}

function renderPairs(a) {
  $("#pairs-out").innerHTML = `<h2>Pairwise findings</h2>
    <p class="sub">${a.pairs.length} unique pair${a.pairs.length === 1 ? "" : "s"}, each assessed
      independently. Enumerating pairs is not higher-order interaction modelling: there is no
      combined risk score, by design. A pair with no mechanism is never described as safe or
      non-interacting.</p>
    <div class="legend" style="margin-bottom:12px">
      ${Object.entries(HEADLINE).map(([, [l, c]]) => tag(l, c)).join(" ")}</div>
    ${a.pairs.map(pairCard).join("")}`;
}

/* ---------- trace ---------- */
function renderTrace(a) {
  const options = a.pairs.map((p, i) =>
    `<option value="${i}">${esc(p.names.join(" + "))}</option>`).join("");
  $("#trace-out").innerHTML = `<h2>Pipeline trace</h2>
    <p class="sub">The recorded decisions for one pair, in the order they were made. These are
      read back from what each subsystem reported — not a narrative written after the fact.</p>
    <div class="panel"><div class="row"><label for="trace-pick">Pair</label>
      <select id="trace-pick" style="flex:1 1 260px;background:#0b1014;color:var(--fg);
        border:1px solid var(--line);border-radius:6px;padding:8px 10px;font:inherit">
        ${options}</select></div></div>
    <div id="trace-body"></div>`;
  const draw = (i) => {
    const p = a.pairs[i];
    $("#trace-body").innerHTML = `<div class="panel trace">${p.trace.map((e) => `
      <div class="ev"><div class="num">${e.step}</div><div>
        <div class="st">${esc(e.stage)} · <span class="mono">${esc(e.subsystem)}</span></div>
        <div class="sm">${esc(e.summary)}</div>
        ${Object.keys(e.detail || {}).length ? `<details class="raw"><summary>recorded detail</summary>
          <pre>${esc(JSON.stringify(e.detail, null, 1))}</pre></details>` : ""}
      </div></div>`).join("")}</div>`;
  };
  $("#trace-pick").addEventListener("change", (ev) => draw(Number(ev.target.value)));
  if (a.pairs.length) draw(0);
}

/* ---------- sources ---------- */
function renderSources(a) {
  const sources = (a.raw.check.output.sources || []).map((s) =>
    `<tr><td><b>${esc(s.source)}</b></td><td>${esc(s.kind)}</td><td class="mono">${esc(s.version || "")}</td>
      <td>${esc(s.as_of || "—")}</td><td class="quiet">${esc(s.license)}</td>
      <td>${s.url ? `<a href="${httpUrl(s.url)}" target="_blank" rel="noopener">link</a>` : "—"}</td></tr>`).join("");
  const contradictions = a.pairs.flatMap((p) => p.contradictions.map((c) => ({ ...c, pair: p.names })));
  const limits = a.pairs.flatMap((p) => p.limitations.map((l) => ({ pair: p.names.join(" + "), l })));
  $("#sources-out").innerHTML = `<h2>Evidence sources and conflicts</h2>
    <p class="sub">Every source consulted in this run, with its licence and as-of date. Citations
      are carried through from the subsystems; none is generated here.</p>
    <div class="panel"><div class="scroll"><table><thead><tr><th>Source</th><th>Kind</th>
      <th>Version</th><th>As of</th><th>Licence</th><th>URL</th></tr></thead>
      <tbody>${sources}</tbody></table></div></div>
    <div class="panel"><h3>Contradicted model predictions</h3>
      ${contradictions.length ? `<ul class="plain">${contradictions.map((c) =>
        `<li>${tag("contradicted", "k-bad")} <b>${esc(c.drug)}</b>
          <span class="mono">${esc(c.group)}</span> in ${esc(c.pair.join(" + "))} —
          ${esc(c.basis || c.reason)}
          ${c.url ? `<a href="${httpUrl(c.url)}" target="_blank" rel="noopener">source</a>` : ""}</li>`).join("")}
        </ul>` : `<p class="quiet">No predicted premise in this run is contradicted by the curated
        independent-evidence file.</p>`}</div>
    <div class="panel"><h3>Why predictions were withheld, and what is missing</h3>
      ${limits.length ? `<ul class="plain warnlist">${limits.map((x) =>
        `<li><b>${esc(x.pair)}</b> — ${esc(x.l)}</li>`).join("")}</ul>`
        : `<p class="quiet">No limitations were recorded for this run.</p>`}
      <p class="quiet">Independence note: a retrieved group membership drawn from ChEMBL is from
        the same corpus family the group model was fitted on, so it corroborates a mechanism's
        premise but is not independent of the model's training source. The dashboard labels such
        premises <b>measured</b> and states their assay reference.</p></div>`;
}

/* ---------- evaluation ---------- */
let evaluationLoaded = false;
async function loadEvaluation() {
  if (evaluationLoaded) return;
  const out = $("#evaluation-out");
  out.innerHTML = `<p class="quiet"><span class="spin"></span>Loading frozen evaluation…</p>`;
  try {
    const e = await (await fetch("/api/evaluation")).json();
    const g = e.groups, rows = (g.per_class || []).map((r) => `<tr>
      <td><b>${esc(r.label)}</b></td><td class="mono">${esc(r.family)}</td>
      <td>${tag(r.research_gate ? "pass" : "fail", r.research_gate ? "k-retrieved" : "k-bad")}</td>
      <td class="n">${r.positives}/${r.negatives}</td><td class="n">${num(r.prevalence)}</td>
      <td class="n">${num(r.auroc)}</td><td class="n">${num(r.auprc)}</td>
      <td class="n">${r.threshold === null ? "none" : num(r.threshold, 6)}</td>
      <td class="n">${num(r.precision)}</td><td class="n">${num(r.recall)}</td>
      <td class="n">${num(r.specificity)}</td><td class="n">${num(r.f1)}</td>
      <td class="n">${num(r.domain_coverage)}</td><td class="n">${r.emitted}</td>
      <td class="n">${pct(r.abstention)}</td><td class="n">${num(r.neighbour_auprc)}</td>
      <td class="n">${r.released_minus_neighbour === null ? "—"
        : (r.released_minus_neighbour >= 0 ? "+" : "") + num(r.released_minus_neighbour)}</td></tr>`).join("");
    const agg = g.aggregate || {};
    const aggRow = (k, label) => agg[k] ? `<div class="kpi"><div class="v">${num(agg[k].macro_ap)}</div>
      <div class="l">${esc(label)}</div></div>` : "";
    const bands = Object.entries(g.bands || {}).map(([band, m]) => `<tr><td class="mono">${esc(band)}</td>
      <td class="n">${m.n}</td><td class="n">${num(m.prevalence)}</td>
      <td class="n">${num(m.ap_released_selection)}</td><td class="n">${num(m.ap_neighbour)}</td>
      <td class="n">${num(m.ap_descriptor)}</td>
      <td class="n"><b>${(m.released_minus_neighbour >= 0 ? "+" : "") + num(m.released_minus_neighbour)}</b></td>
      </tr>`).join("");
    const c = e.candidates, per = c.per_rule || {};
    const ruleRows = (c.rules || []).map((r) => `<tr><td><b>${esc(r.id)}</b></td>
      <td>${esc(r.groups.join(" + "))}</td><td>${esc(r.direction)}</td>
      <td>${esc(r.mechanism)}</td>
      <td>${tag(esc(r.evidence_scope || "").replace(/_/g, " "), "k-warn")}</td>
      <td class="n">${(per.v1 || {})[r.id] || 0}</td><td class="n">${(per.filtered || {})[r.id] || 0}</td>
      <td><details class="raw"><summary>source &amp; limits</summary>
        <p class="quiet">${esc(r.evidence_strength)}</p>
        <ul class="plain quiet">${(r.qualifiers || []).map((q) => `<li>${esc(q)}</li>`).join("")}</ul>
        <a href="${httpUrl(r.url)}" target="_blank" rel="noopener">${esc(r.source)}</a></details></td></tr>`).join("");
    const v = c.triage_verdicts || {};
    out.innerHTML = `<h2>Research evaluation — frozen figures</h2>
      <div class="banner" style="margin:0 0 14px">P1 and drug-group metrics measure
        ${esc(g.task)}.<span>${esc(g.not_ddi)}</span></div>
      ${!publicDemo ? renderWorkbenchEvaluation(e) : ""}

      <div class="panel"><h3>Drug-group classification, six labels</h3>
        <div class="grid">${aggRow("released_selection", "Macro AP · released per-class selection")}
          ${aggRow("tanimoto_neighbour", "Macro AP · Tanimoto nearest neighbour")}
          ${aggRow("descriptor_logistic", "Macro AP · descriptors only")}</div>
        <div class="scroll" style="margin-top:12px"><table><thead><tr><th>Label</th><th>Family</th>
          <th>Gate</th><th class="n">Test +/−</th><th class="n">Prev.</th><th class="n">AUROC</th>
          <th class="n">AUPRC</th><th class="n">Threshold</th><th class="n">Prec.</th>
          <th class="n">Rec.</th><th class="n">Spec.</th><th class="n">F1</th>
          <th class="n">AD cover.</th><th class="n">Emitted</th><th class="n">Abstention</th>
          <th class="n">Neighbour AP</th><th class="n">Released−neighbour</th></tr></thead>
          <tbody>${rows}</tbody></table></div></div>

      <div class="panel"><h3>Performance by distance to the nearest training structure</h3>
        <p class="sub">Where the supervised fit earns its place. All three methods decay as the
          nearest training neighbour recedes.</p>
        <div class="scroll"><table><thead><tr><th>Nearest-train Tanimoto</th><th class="n">n</th>
          <th class="n">Prevalence</th><th class="n">Released AP</th><th class="n">Neighbour AP</th>
          <th class="n">Descriptor AP</th><th class="n">Released−neighbour</th></tr></thead>
          <tbody>${bands}</tbody></table></div></div>

      <div class="panel"><h3>CYP3A4 P1</h3>
        <p class="quiet">Task: ${esc(e.p1.task)}. Artifact
          <span class="mono">${esc((e.p1.metadata || {}).version || "—")}</span>.
          ${esc(e.p1.not_ddi)}</p>
        ${e.p1.headline ? `<p class="quiet">Scaffold-held-out test · AUROC ${num(e.p1.headline.auroc)}
          · AUPRC ${num(e.p1.headline.auprc)} · n = ${esc(e.p1.headline.n)}.</p>` : ""}
        <details class="raw"><summary>artifact metadata</summary>
          <pre>${esc(JSON.stringify(e.p1.metadata, null, 1))}</pre></details></div>

      <div class="panel"><h3>Direct P2</h3>
        <p class="quiet">Task: ${esc(e.p2.task)}.</p>
        <p class="quiet">${tag("limitation", "k-warn")} ${esc(e.p2.limitation)}</p>
        <details class="raw"><summary>manifest and external evaluation</summary>
          <pre>${esc(JSON.stringify({ manifest: e.p2.manifest, external: e.p2.external }, null, 1))}</pre>
        </details></div>

      <div class="panel"><h3>Group-interaction rules, and candidates before and after the gate</h3>
        <p class="sub">Universe: ${esc((c.universe || {}).verified_small_molecules)} verified drugs,
          ${esc((c.universe || {}).pairs_screened)} unordered pairs — identical in both modes.</p>
        <div class="grid">
          <div class="kpi"><div class="v">${(c.coverage_v1 || {}).new_prediction_dependent_beyond_B ?? "—"}</div>
            <div class="l">v1 prediction-dependent candidates beyond P1 + rules</div></div>
          <div class="kpi"><div class="v">${(c.coverage_filtered || {}).new_prediction_dependent_beyond_B ?? "—"}</div>
            <div class="l">filtered-mode candidates, same universe</div></div>
          <div class="kpi"><div class="v">${v.disqualified ?? "—"}</div>
            <div class="l">triage: disqualified on a named criterion</div></div>
          <div class="kpi"><div class="v">${v.weakened ?? "—"}</div>
            <div class="l">triage: weakened premise</div></div>
          <div class="kpi"><div class="v">${v.retained ?? "—"}</div>
            <div class="l">retained for research review</div></div>
          <div class="kpi"><div class="v">0</div>
            <div class="l">independently verified exact-pair outcomes</div></div>
        </div>
        <div class="scroll" style="margin-top:12px"><table><thead><tr><th>Rule</th><th>Groups</th>
          <th>Direction</th><th>Mechanism</th><th>Evidence scope</th><th class="n">v1</th>
          <th class="n">Filtered</th><th>Source</th></tr></thead><tbody>${ruleRows}</tbody></table></div>
        <p class="quiet" style="margin-top:10px">${esc(c.pair_validation)} Reducing the candidate
          count is an auditability improvement, not a measured precision improvement.</p></div>

      <div class="panel"><h3>Evaluation-only experiment</h3>
        <p class="quiet">${tag("evaluation only", "k-dim")} <b>${esc(e.substrate.subsystem)}</b> —
          ${esc(e.substrate.finding)}</p></div>`;
    evaluationLoaded = true;
  } catch (err) {
    out.innerHTML = `<div class="error">Could not load the evaluation bundle: ${esc(err)}</div>`;
  }
}

/* ---------- run ---------- */
async function analyse() {
  if (running || drugs.length < 2) return;
  running = true;
  const btn = $("#analyse-btn");
  btn.disabled = true;
  clearError();
  $("#overview-out").innerHTML = `<div class="panel"><span class="spin"></span>
    Running identity resolution, fingerprints, P1 and drug groups${publicDemo ? "" : " and P2"}…
    <span class="quiet">${publicDemo ? "The first analysis can take longer while models load."
      : "The first P2 call loads its frozen benchmark and can take longer."}</span></div>`;
  const controller = new AbortController();
  const deadline = setTimeout(() => controller.abort(), publicDemo ? 55000 : 200000);
  try {
    // One transparent retry, for a dropped connection only. On this host, loopback POSTs are
    // intermittently reset mid-body by something outside the application: a bare stdlib HTTP
    // server serving a static body reproduces it, so a retry is the honest remedy rather than a
    // workaround for an app defect. Retried only on a network-level failure (fetch rejects with
    // a TypeError) — never on an HTTP error status, which is a real answer from the server, and
    // never on an abort, which is the user's own timeout. The analysis is read-only and
    // idempotent, so repeating it cannot change any result.
    const send = () => fetch("/api/analyse", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ drugs }),
      signal: controller.signal,
    });
    let res;
    try {
      res = await send();
    } catch (networkError) {
      if (networkError.name === "AbortError") throw networkError;
      $("#overview-out").innerHTML = `<div class="panel"><span class="spin"></span>
        The connection dropped before the response arrived. Retrying once…</div>`;
      res = await send();
    }
    if (!(res.headers.get("content-type") || "").includes("application/json")) {
      throw new Error("The service may be starting or busy. Wait briefly and try again.");
    }
    const data = await res.json();
    if (!res.ok) {
      $("#overview-out").innerHTML = "";
      const choices = (data.unresolved || []).filter(r => r.candidates?.length).map(r =>
        `${r.input}: candidates ${r.candidates.join(", ")}`);
      showError([data.error || "Analysis failed.", ...choices].join(" "));
      return;
    }
    current = data;
    renderOverview(data);
    renderMolecules(data);
    renderModels(data);
    renderTrace(data);
    renderSources(data);
    if (publicDemo) {
      renderPairs(data);
    } else {
      $("#trace-out").insertAdjacentHTML("afterbegin", renderTimeline(data));
      renderPairWorkbench(data);
      openTab("pairs");
      window.scrollTo({top: 0, behavior: "instant"});
    }
  } catch (err) {
    $("#overview-out").innerHTML = "";
    showError(err.name === "AbortError" ? "Analysis timed out. Try again with fewer drugs." : err.message);
  } finally {
    clearTimeout(deadline);
    running = false;
    btn.disabled = drugs.length < 2;
  }
}

$("#add-btn").addEventListener("click", () => addDrug($("#drug-input").value));
$("#drug-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter") { e.preventDefault(); addDrug($("#drug-input").value); }
});
$("#chips").addEventListener("click", (e) => {
  const i = e.target.dataset.i;
  if (i !== undefined) { drugs.splice(Number(i), 1); renderChips(); }
});
$("#clear-btn").addEventListener("click", () => {
  drugs = [];
  $("#demo-hint").hidden = true;
  clearError();
  renderChips();
});
$("#analyse-btn").addEventListener("click", analyse);
document.querySelectorAll(".preset").forEach((b) => b.addEventListener("click", () => {
  drugs = b.dataset.drugs.split(",");
    const hint = $("#demo-hint");
    const destinations = {
      documented: "Open the DDInter record and the retrieved R2 tier.",
      "p1-hypothesis": "Inspect R-007, then compare the molecular and pairwise P1 assessments.",
      "group-hypothesis": "Open the group-rule and gate details for DG-002.",
      withheld: "Open the DG-004 audit and look for GATE-3.",
      abstention: "Open Model inference to see the development-identity holdout.",
      multi: "Select edges in the network to inspect two different evidence categories.",
      six: "Compare the network with the molecular similarity heatmap.",
    };
    hint.textContent = b.title + " " + (destinations[b.dataset.preset] || "");
    hint.hidden = false;
  clearError();
  renderChips();
}));
renderChips();
