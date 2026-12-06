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

  function showHome() { result.hidden = true; home.hidden = false; go.disabled = names.length < 2; scrollTo(0, 0); box.focus(); }
  function showResult() { home.hidden = true; result.hidden = false; scrollTo(0, 0); }
  addEventListener("popstate", (e) => { if (e.state && e.state.v === "r") showResult(); else showHome(); });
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
  async function run(replace) {
    if (names.length < 2) return;
    const asked = names.slice();
    // The report page opens at once, headed by the drugs being analysed, and fills in when the analysis returns.
    out.innerHTML = `<header class="rh"><div class="rh-bar">${back}</div><div class="kicker">DDI evidence report</div><h1 class="heroNames">${asked.map(esc).join(' <span class="x">×</span> ')}</h1><p class="spin">Analysing… the first request loads the models and can take about a minute.</p></header>`;
    history[replace && history.state && history.state.v === "r" ? "replaceState" : "pushState"]({ v: "r" }, "", "#report");
    showResult(); go.disabled = true;
    try {
      const r = await fetch("/api/report", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ names: asked }) });
      const j = await r.json();
      if (!r.ok || !j.html) throw new Error(j.error || r.statusText);
      LAST = j.data; out.innerHTML = j.html; applyFilters(); scrollTo(0, 0);
      upgradeSummary();
    } catch (err) { out.innerHTML = `<div class="err"><b>The report could not be built.</b><p class="small">${esc(err.message || err)}</p></div><div class="rh-bar" style="margin-top:24px">${back}</div>`; }
    go.disabled = names.length < 2;
  }
  drawChips();
})();
