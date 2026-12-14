/* Client script shared by the app and by downloaded reports (works without a server except autocomplete / narration). */
(function () {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const SERVER = location.protocol.startsWith("http");
  let LAST = window.__REPORT__ || null;

  // ---------- collapsible sections ----------
  const openChain = (el) => { for (let d = el.closest("details"); d; d = d.parentElement && d.parentElement.closest("details")) d.open = true; };
  function setAll(open, scope) {
    const sel = scope === "pair" ? "details.pair" : "details.sec, details.pair";
    $$(sel).forEach((d) => { if (d.style.display !== "none") d.open = open; });
  }
  // A closed <details> prints as a heading only, so open everything for the print and put it back afterwards.
  let closedBeforePrint = [];
  window.addEventListener("beforeprint", () => { closedBeforePrint = $$("details").filter((d) => !d.open); closedBeforePrint.forEach((d) => (d.open = true)); });
  window.addEventListener("afterprint", () => { closedBeforePrint.forEach((d) => (d.open = false)); closedBeforePrint = []; });

  // ---------- filters (detailed report) ----------
  function applyFilters() {
    const on = ($(".fchip.on[data-f]") || {}).dataset?.f || "all";
    const drug = ($("#drugfilter") || {}).value || "";
    $$("details.pair").forEach((d) => {
      let ok = true;
      if (/^t\d$/.test(on)) ok = (d.dataset.tiers || "").split(" ").includes(on.slice(1));
      else if (on === "sup") ok = d.dataset.sup === "1";
      else if (on === "lit") ok = d.dataset.lit === "1";
      else if (on === "none") ok = d.dataset.none === "1";
      if (ok && drug) ok = (d.dataset.drugs || "").split("|").includes(drug);
      d.style.display = ok ? "" : "none";
    });
  }

  document.addEventListener("click", (e) => {
    const f = e.target.closest(".fchip[data-f]");
    if (f) { $$(".fchip[data-f]").forEach((x) => x.classList.remove("on")); f.classList.add("on"); applyFilters(); return; }
    const ex = e.target.closest("[data-export]");
    if (ex) { doExport(ex.dataset.export); return; }
    const nr = e.target.closest("[data-narrate]");
    if (nr) { narrate(nr); return; }
    const use = e.target.closest("[data-use]");
    if (use && window.__useName) { const [typed, name] = use.dataset.use.split("|"); window.__useName(typed, name); return; }
    const x = e.target.closest("[data-expand]");
    if (x) { setAll(x.dataset.expand === "all", x.dataset.scope); return; }
    const g = e.target.closest("[data-goto]");
    if (g) {
      const d = document.getElementById("pair-" + g.dataset.goto);
      if (d) { e.preventDefault(); d.style.display = ""; openChain(d); d.open = true; d.scrollIntoView({ behavior: "smooth", block: "start" }); history.replaceState(history.state, "", "#pair-" + g.dataset.goto); }
      return;
    }
    const o = e.target.closest("[data-open]");
    if (o) { const s = document.getElementById("sec-" + o.dataset.open); if (s) { e.preventDefault(); s.open = true; s.scrollIntoView({ behavior: "smooth", block: "start" }); } return; }
    const c = e.target.closest('a[href^="#src-"]');
    if (c) {
      const li = document.getElementById(c.getAttribute("href").slice(1));
      if (li) { e.preventDefault(); openChain(li); li.scrollIntoView({ behavior: "smooth", block: "center" }); li.classList.add("flash"); setTimeout(() => li.classList.remove("flash"), 1600); }
    }
  });
  document.addEventListener("change", (e) => { if (e.target.id === "drugfilter") applyFilters(); });

  // ---------- narration on demand ----------
  async function narrate(btn) {
    if (!SERVER) return;
    const idx = +btn.dataset.narrate, p = LAST.pairs[idx], box = btn.closest(".narr"), st = $("[data-status]", box);
    btn.disabled = true; st.textContent = " The language model is reading the passages… (about 10 s per passage)";
    try {
      const r = await fetch("/api/narrate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ a: p.names[0], b: p.names[1] }) });
      const j = await r.json();
      p.narrations = j.narrations || [];
      const ul = document.createElement("ul");
      p.narrations.forEach((n) => {
        const li = document.createElement("li");
        const b = document.createElement("span"); b.className = "badge " + (n.mode === "biomistral" ? "b-t1" : "b-none"); b.textContent = n.mode === "biomistral" ? "Language-model rewrite · grounded" : "Quoted from the passage";
        li.append(b, " " + n.text + " ");
        const s = document.createElement("span"); s.className = "small"; s.textContent = `[${n.pid} · ${n.citation}]`; li.append(s); ul.append(li);
      });
      btn.remove(); st.remove(); box.append(ul);
      if (!p.narrations.length) box.append(Object.assign(document.createElement("p"), { className: "small", textContent: "No sentence could be produced and checked for this pair." }));
    } catch (err) { st.textContent = " Could not reach the language model: " + err; btn.disabled = false; }
  }

  // ---------- exports ----------
  function download(name, text, type) {
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([text], { type })); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }
  async function doExport(kind) {
    if (!LAST) return;
    const stamp = (LAST.request_id || "report");
    let DATA = LAST;                                     // exports never carry Stockley's or DrugBank text: the server withholds it
    if ((kind === "json" || kind === "csv") && SERVER) {
      try { const r = await fetch("/api/redact", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(LAST) }); if (r.ok) DATA = await r.json(); else return; } catch (e) { return; }
    }
    if (kind === "json") return download(`ddi-report-${stamp}.json`, JSON.stringify(DATA, null, 2), "application/json");
    if (kind === "csv") {
      const q = (s) => '"' + String(s ?? "").replace(/"/g, '""') + '"';
      const rows = [["drug_a", "drug_b", "category", "tiers", "finding", "premises (kind: source)", "documented_record", "supplementary_drugbank", "literature_citations", "plain_words"]];
      DATA.pairs.forEach((p) => rows.push([p.names[0], p.names[1], p.category, p.tiers.join(" "),
        p.findings.map((f) => `${f.rule_id} ${f.perpetrator} -> ${f.victim} (${f.mechanism})`).join(" | "),
        p.findings.flatMap((f) => f.premises.map((x) => `${x.kind}${x.probability != null ? " p=" + x.probability : ""}: ${x.source}`)).join(" | "),
        p.documented.lines.join(" "), [p.supplement.documented, ...p.supplement.routes.map((r) => r.text)].filter(Boolean).join(" | "),
        p.literature.passages.map((x) => x.citation).join(" | "), p.narrations.map((n) => `[${n.mode}] ${n.text}`).join(" | ")]));
      return download(`ddi-report-${stamp}.csv`, rows.map((r) => r.map(q).join(",")).join("\n"), "text/csv");
    }
    if (kind === "html") {
      if (SERVER) {
        const r = await fetch("/api/render", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(LAST) });
        return download(`ddi-report-${stamp}.html`, await r.text(), "text/html");
      }
      return download(`ddi-report-${stamp}.html`, "<!doctype html>" + document.documentElement.outerHTML, "text/html");
    }
  }

  // ---------- app shell: two views (input page, report page) ----------
  const box = $("#drugbox"); if (!box) { applyFilters(); return; }
  const home = $("#home"), result = $("#result"), out = $("#report");
  const chipsEl = $("#chips"), sugEl = $("#suggest"), go = $("#analyse"), hint = $("#pairhint");
  let names = [], timer = null, sel = -1, items = [], suggestSeq = 0;

  // AI-written text (summary rewrite + plain-words narration) is chosen on the input page and fixed for each report.
  // Off: the model is never called; the summary stays the template and passages stay quoted. Tiers are unaffected either way.
  let aiOn = true; try { aiOn = localStorage.getItem("ddiplus.ai") !== "0"; } catch (e) {}
  let modelKey = "biomistral"; try { modelKey = localStorage.getItem("ddiplus.model") || "biomistral"; } catch (e) {}
  function drawModel() { $$("[data-model]").forEach((b) => { const on = b.dataset.model === modelKey; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); }); const m = $("#modelopt"); if (m) m.hidden = !aiOn; }
  $$("[data-model]").forEach((b) => b.addEventListener("click", () => { modelKey = b.dataset.model; try { localStorage.setItem("ddiplus.model", modelKey); } catch (e) {} drawModel(); }));
  function drawAi() { $$("[data-ai]").forEach((b) => { const on = (b.dataset.ai === "1") === aiOn; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); }); drawModel(); }
  $$("[data-ai]").forEach((b) => b.addEventListener("click", () => { aiOn = b.dataset.ai === "1"; try { localStorage.setItem("ddiplus.ai", aiOn ? "1" : "0"); } catch (e) {} drawAi(); }));
  drawAi();
  // Load the chosen model in the background while drugs are being chosen. Harmless if it fails or the model is already loaded.
  let warmed = "";
  function warmModel() { if (!aiOn || warmed === modelKey || !SERVER) return; warmed = modelKey; fetch("/api/warm", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ model: modelKey }) }).catch(() => {}); }
  $$("[data-model],[data-ai]").forEach((b) => b.addEventListener("click", warmModel));
  setTimeout(warmModel, 1500);
  function aiOffNotes() {
    $$(".narr").forEach((n) => { if ($("[data-narrate]", n)) n.innerHTML = '<div class="small"><b>In plain words</b> — AI rewriting was off for this report. The passages above are shown as quoted.</div>'; });
  }

  function showHome() { runId++; if (loadEl) loadEl.hidden = true; result.hidden = true; home.hidden = false; go.disabled = names.length < 2; scrollTo(0, 0); box.focus(); }
  function showResult() { home.hidden = true; result.hidden = false; scrollTo(0, 0); }
  addEventListener("popstate", (e) => { if (e.state && e.state.v === "r") { if (loadEl && !loadEl.hidden) return; showResult(); } else showHome(); });
  document.addEventListener("click", (e) => {
    if (!e.target.closest("[data-new]")) return;
    if (history.state && history.state.v === "r") history.back(); else showHome();
  });

  function drawChips() {
    chipsEl.innerHTML = "";
    names.forEach((n, i) => { const c = document.createElement("span"); c.className = "chip"; c.textContent = n; const x = document.createElement("button"); x.type = "button"; x.textContent = "×"; x.title = "remove"; x.onclick = () => { names.splice(i, 1); drawChips(); }; c.append(x); chipsEl.append(c); });
    const k = names.length; go.disabled = k < 2;
    hint.textContent = k < 2 ? "Add at least two drugs, up to eight. Press Enter to add a name." : `${k} drugs → ${(k * (k - 1)) / 2} pair${k === 2 ? "" : "s"} will be analysed.${k >= 8 ? " Eight is the maximum." : ""}`;
  }
  function add(n) {
    n = n.trim(); suggestSeq++; clearTimeout(timer);                       // a lookup still in flight must not repaint the list
    if (n && !names.some((x) => x.toLowerCase() === n.toLowerCase()) && names.length < 8) { names.push(n); drawChips(); }
    box.value = ""; sugEl.hidden = true; items = []; sel = -1; box.focus();
  }
  window.__useName = (typed, name) => { names = names.map((n) => (n.toLowerCase() === typed.toLowerCase() ? name : n)); drawChips(); run(true); };
  box.addEventListener("input", () => {
    clearTimeout(timer); const q = box.value.trim(); if (q.length < 2) { sugEl.hidden = true; items = []; return; }
    timer = setTimeout(async () => {
      const seq = ++suggestSeq;
      const r = await fetch("/api/suggest?q=" + encodeURIComponent(q)); const got = (await r.json()).suggestions || [];
      if (seq !== suggestSeq || box.value.trim() !== q) return;                // the box changed (or a name was added) while this was in flight
      items = got; sel = -1; sugEl.innerHTML = "";
      items.forEach((s) => { const d = document.createElement("div"); const a = document.createElement("span"), b = document.createElement("span"); a.textContent = s.input; b.className = "note"; b.textContent = s.note || ""; d.append(a, b); d.onmousedown = (ev) => { ev.preventDefault(); add(s.canonical); }; sugEl.append(d); });
      sugEl.hidden = !items.length;
    }, 120);
  });
  box.addEventListener("keydown", (e) => {
    const rows = $$("#suggest div");
    if (e.key === "ArrowDown" && rows.length) { sel = (sel + 1) % rows.length; rows.forEach((r, i) => r.classList.toggle("on", i === sel)); e.preventDefault(); }
    else if (e.key === "ArrowUp" && rows.length) { sel = (sel - 1 + rows.length) % rows.length; rows.forEach((r, i) => r.classList.toggle("on", i === sel)); e.preventDefault(); }
    else if (e.key === "Enter" || e.key === "," || e.key === "Tab") {
      const text = box.value.trim();
      if (e.key === "Tab" && !text) return;                                    // Tab only completes while something is typed
      e.preventDefault();
      if (text && !sugEl.hidden && items.length) add(items[Math.max(sel, 0)].canonical);   // a name is picked from the list; Enter takes the top one
      else if (text) add(text);
      else if (e.key === "Enter" && names.length >= 2) run();
    }
    else if (e.key === "Backspace" && !box.value && names.length) { names.pop(); drawChips(); }
  });
  box.addEventListener("blur", () => setTimeout(() => (sugEl.hidden = true), 120));
  $$("[data-example]").forEach((b) => b.addEventListener("click", () => { names = b.dataset.example.split(",").map((s) => s.trim()); drawChips(); run(); }));
  go.addEventListener("click", () => run());

  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const back = '<button class="btn small text" type="button" data-new>← New analysis</button>';
  async function upgradeSummary() {
    if (!LAST || !LAST.digest || !$("#narrative")) return;
    const wait = $("#skimwait"); if (wait) wait.textContent = " The language model is writing the summary… (about 1–2 min)";
    try {
      const r = await fetch("/api/summary", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ digest: LAST.digest }) });
      const j = await r.json(); if (!j.summary || !j.html) return;
      LAST.summary = j.summary;
      const cur = $("#narrative"); if (cur) cur.outerHTML = j.html;
    } catch (err) { if (wait) wait.textContent = " (the language model could not be reached; the template summary stays)"; }
  }
  // One checked paragraph per pair that has any evidence, written by the chosen model. Pairs are asked one at a time (the server runs one model call at a time).
  // A pair with nothing on record keeps the template paragraph: there is nothing for a model to say.
  const hasEvidence = (p) => (p.tiers && p.tiers.length) || (p.supplement && (p.supplement.documented || (p.supplement.routes || []).length)) || (p.literature && (p.literature.passages || []).length);
  async function explainAll(model, step) {
    if (!LAST || !LAST.pairs) return;
    const todo = LAST.pairs.filter((p) => hasEvidence(p) && !p.explanation);
    for (let k = 0; k < todo.length && !skipAi; k++) {
      const p = todo[k], box = document.querySelector(`.explain[data-explain="${p.idx}"]`);
      if (!box) continue;
      step(`${p.names.join(" + ")} (${k + 1} of ${todo.length})`);
      try {
        const r = await fetch("/api/explain", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pair: p, model }) });
        const j = await r.json(); const x = j.explanation; if (!x) throw new Error(j.error || r.statusText);
        p.explanation = x;
        if (x.mode !== "model") continue;                                  // the template paragraph already in the box stays
        box.className = "explain done";
        box.innerHTML = `<div class="eh"><b>Explanation</b><span class="badge b-t1">Written by ${MODEL_LABEL[x.model] || "the model"} · every sentence checked</span></div><p>${esc(x.sentences.join(" "))}</p>`;
      } catch (err) { /* the template paragraph stays */ }
    }
  }
  // ---------- AI writing stage (runs while the loading page is up; the report is shown only when it is done or skipped) ----------
  const MODEL_LABEL = { medgemma2: "MedGemma 2", biomistral: "BioMistral" };
  let skipAi = false;
  async function writeSummary(model, step) {
    const secs = (LAST && LAST.summary_sections) || [], names = (LAST.network && LAST.network.nodes || []).map((n) => n.name);
    let wrote = 0;
    for (let i = 0; i < secs.length && !skipAi; i++) {
      const s = secs[i]; step(`Summary: “${s.heading}” (${i + 1} of ${secs.length})`);
      try {
        const r = await fetch("/api/summarise", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ section: s, names, model }) });
        const x = (await r.json()).result;
        if (x && x.mode === "model" && x.text) {
          const el = document.querySelector(`.sumsec[data-sec="${s.id}"]`), t = el && $(".sumtext", el);
          if (t) { const sup = $("sup.cite", t); t.textContent = x.text; if (sup) t.append(" ", sup); const d = $("h3 .dot", el); if (d) { d.className = "dot ai"; d.title = "Written by " + MODEL_LABEL[model] + " and checked against the findings"; } wrote++; }
        }
      } catch (e) { /* this paragraph keeps its template text */ }
    }
    const pl = $("#skimlabel");
    if (pl) pl.innerHTML = `<span><span class="dot ai"></span> ${wrote} of ${secs.length} paragraphs written by ${MODEL_LABEL[model]} and checked against the findings</span>` + (wrote < secs.length ? `<span><span class="dot tpl"></span> the rest are built directly from the findings</span>` : "") + `<span>A tier states how good the evidence is, not how severe an interaction is.</span>`;
  }

  // ---------- loading page ----------
  const loadEl = $("#loading"), ldSteps = $("#ld-steps"), ldSkip = $("#ld-skip");
  let steps = [];
  function drawSteps() { ldSteps.innerHTML = steps.map((s) => `<li class="${s.state}"><span class="mk" aria-hidden="true"></span><span>${esc(s.label)}${s.detail ? ` <small>${esc(s.detail)}</small>` : ""}</span></li>`).join(""); }
  function setStep(i, state, detail) { steps[i].state = state; if (detail !== undefined) steps[i].detail = detail; drawSteps(); }
  function showLoading(asked, withAi, model) {
    home.hidden = true; result.hidden = true; loadEl.hidden = false; scrollTo(0, 0); skipAi = false;
    $("#ld-drugs").textContent = asked.join(" × ");
    steps = [{ label: "Analysing the evidence", state: "doing", detail: "the first request loads the models and can take about a minute" }];
    if (withAi) steps.push({ label: `Writing the summary (${MODEL_LABEL[model]})`, state: "pending" }, { label: "Writing the explanation for each pair", state: "pending" });
    ldSkip.hidden = true; drawSteps();
  }
  ldSkip.addEventListener("click", () => { skipAi = true; ldSkip.disabled = true; ldSkip.textContent = "Finishing the current step…"; });

  let runId = 0;
  async function run(replace) {
    if (names.length < 2) return;
    const asked = names.slice(), withAi = aiOn, withModel = modelKey, me = ++runId;
    history[replace && history.state && history.state.v === "r" ? "replaceState" : "pushState"]({ v: "r" }, "", "#report");
    showLoading(asked, withAi, withModel); go.disabled = true;
    const alive = () => me === runId;
    try {
      const r = await fetch("/api/report", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ names: asked }) });
      const j = await r.json();
      if (!r.ok || !j.html) throw new Error(j.error || r.statusText);
      if (!alive()) return;
      LAST = j.data; out.innerHTML = j.html; applyFilters();
      setStep(0, "done", "");
      if (withAi) {
        ldSkip.hidden = false; ldSkip.disabled = false; ldSkip.textContent = "Show the report without waiting for the rest";
        setStep(1, "doing"); await writeSummary(withModel, (d) => alive() && setStep(1, "doing", d)); if (!alive()) return; setStep(1, "done", skipAi ? "skipped" : "");
        setStep(2, "doing"); await explainAll(withModel, (d) => alive() && setStep(2, "doing", d)); if (!alive()) return; setStep(2, "done", skipAi ? "skipped" : "");
        if (skipAi) aiOffNotes();
      } else aiOffNotes();
      loadEl.hidden = true; showResult();
    } catch (err) {
      if (!alive()) return;
      out.innerHTML = `<div class="err"><b>The report could not be built.</b><p class="small">${esc(err.message || err)}</p></div><div class="rh-bar" style="margin-top:24px">${back}</div>`;
      loadEl.hidden = true; showResult();
    }
    go.disabled = names.length < 2;
  }
  drawChips();
})();
