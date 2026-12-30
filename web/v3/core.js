/* SuryaSetu product website: shared state, routing, API access, formatting, evidence labels and chart helpers.
   Every number shown comes from /api/dt4417 (recorded replay) or a full-site backend run (/api/run). */
"use strict";
const SS = window.SS = {pages:{}, charts:{},
  COL:{base:"#2E7DB7", opt:"#126B4F", lim:"#BE3E3E", band:"rgba(46,125,183,.14)", sun:"#E58A2B", green:"#126B4F", emerald:"#1E8560", grid:"#E2E8E4", muted:"#68746F", purple:"#8067B2", red:"#BE3E3E"}, state:{
  datasets:null, ds:"fullsite", area:"ops", page:"overview", dt:null, reg:null, runs:{}, activeRun:null,
  unmanagedRun:null, cfg:null, dtScen:"suryasetu", asset:"SS-1", discomAsset:null, heatMode:"optimised",
  compareSel:new Set(), publicSafe:false, booting:true}};

/* ---------------- utilities ---------------- */
SS.$ = (s, el=document) => el.querySelector(s);
SS.$$ = (s, el=document) => [...el.querySelectorAll(s)];
SS.HH = Array.from({length:96}, (_, b) => `${String(Math.floor(b/4)).padStart(2,"0")}:${String(b%4*15).padStart(2,"0")}`);
SS.fmt = (x, d=0) => (x === null || x === undefined || x === "" || (typeof x === "number" && !isFinite(x))) ? "—" :
  (typeof x === "number" ? (Math.abs(x) < 0.5 * Math.pow(10, -d) ? 0 : x).toLocaleString("en-IN", {maximumFractionDigits:d, minimumFractionDigits:d}) : String(x));
SS.sgn = (x, d=0) => (Math.abs(x) < 0.5 * Math.pow(10, -d) ? "" : x > 0 ? "+" : x < 0 ? "−" : "") + SS.fmt(Math.abs(x), d);
SS.rs = (x, d=0) => (x < 0 ? "−₹" : "₹") + SS.fmt(Math.abs(x), d);
SS.esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
SS.css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
SS.store = {get(k){ try { return localStorage.getItem("ss:" + k); } catch(e){ return null; } },
            set(k, v){ try { localStorage.setItem("ss:" + k, v); } catch(e){} }};

SS.api = async (path, opt) => {
  const r = await fetch(path, opt);
  if (!r.ok){ let m = r.statusText; try { m = (await r.json()).detail || m; } catch(e){} throw new Error(m); }
  return r.json();
};

/* ---------------- evidence labels (seven classes + NOT AVAILABLE) ---------------- */
SS.EV = {
  REAL_MEASURED:["real","REAL — MEASURED"], REAL_OFFICIAL_STATISTICS:["off","REAL — OFFICIAL STATISTICS"],
  REAL_INDUSTRY_BENCHMARK:["ben","REAL — INDUSTRY BENCHMARK"],
  MODELLED_FROM_REAL_INPUTS:["mod","MODELLED FROM REAL INPUTS"], SYNTHETIC_ASSUMED:["syn","SYNTHETIC / ASSUMED"],
  ASSUMED_SCENARIO:["scn","ASSUMED SCENARIO"], NOT_MODELLED:["nm","NOT MODELLED"],
  NOT_COMPUTED:["nm","NOT COMPUTED"], NOT_AVAILABLE:["na","NOT AVAILABLE"], NOT_APPLICABLE:["nm","NOT APPLICABLE"]};
SS.evKey = t => { t = String(t || "").toUpperCase();
  if (/NOT[_ ]AVAILABLE/.test(t)) return "NOT_AVAILABLE";
  if (/NOT[_ ]APPLICABLE/.test(t)) return "NOT_APPLICABLE";
  if (/NOT[_ ]COMPUTED/.test(t)) return "NOT_COMPUTED";
  if (/NOT[_ ]MODELLED/.test(t)) return "NOT_MODELLED";
  if (/INDUSTRY[_ ]BENCHMARK/.test(t)) return "REAL_INDUSTRY_BENCHMARK";
  if (/SCENARIO/.test(t)) return "ASSUMED_SCENARIO";
  if (/MODELLED_FROM|MODELLED FROM|^MODELLED/.test(t)) return "MODELLED_FROM_REAL_INPUTS";
  if (/SYNTHETIC|ASSUMED|EXISTING_CONFIGURED/.test(t)) return "SYNTHETIC_ASSUMED";
  if (/OFFICIAL|STATISTIC|CEA|GRID-INDIA/.test(t)) return "REAL_OFFICIAL_STATISTICS";
  if (/REAL|MEASURED/.test(t)) return "REAL_MEASURED";
  return "SYNTHETIC_ASSUMED"; };
SS.ev = (t, title) => { const k = SS.EV[t] ? t : SS.evKey(t); const [c, lab] = SS.EV[k];
  return `<span class="ev ${c}" title="${SS.esc(title || t || "")}">${lab}</span>`; };
SS.evLegend = () => `<div class="legend-ev">${Object.keys(SS.EV).filter(k => !["NOT_COMPUTED", "NOT_AVAILABLE", "NOT_APPLICABLE"].includes(k)).map(k => SS.ev(k)).join("")}</div>`;

/* ---------------- charts ---------------- */
const bandsPlugin = {id:"ssBands", beforeDatasetsDraw(c, _a, o){
  if (!o || !o.bands) return; const {ctx, chartArea:a, scales:{x}} = c; ctx.save();
  o.bands.forEach(b => { const x0 = x.getPixelForValue(b.from), x1 = x.getPixelForValue(Math.min(b.to, 95.999));
    ctx.fillStyle = b.color; ctx.fillRect(x0, a.top, x1 - x0, a.bottom - a.top);
    if (b.label){ ctx.fillStyle = b.ink || "#566574"; ctx.font = "600 10.5px Inter, system-ui"; ctx.fillText(b.label, x0 + 4, a.top + 12); } });
  ctx.restore(); }};
const cursorPlugin = {id:"ssCursor", afterDatasetsDraw(c, _a, o){
  if (!o || o.block === undefined || o.block === null) return; const {ctx, chartArea:a, scales:{x}} = c;
  const px = x.getPixelForValue(o.block); ctx.save(); ctx.strokeStyle = "#1B2A35"; ctx.globalAlpha = .6; ctx.setLineDash([3,3]);
  ctx.beginPath(); ctx.moveTo(px, a.top); ctx.lineTo(px, a.bottom); ctx.stroke(); ctx.restore(); }};
if (window.Chart){
  Chart.register(bandsPlugin, cursorPlugin);
  Chart.defaults.color = "#566574"; Chart.defaults.borderColor = "#DFE6E1";
  Chart.defaults.font.family = "Inter, 'Segoe UI', system-ui, sans-serif"; Chart.defaults.font.size = 11;
  Chart.defaults.plugins.legend.labels.boxWidth = 12; Chart.defaults.plugins.legend.labels.boxHeight = 3;
  Chart.defaults.animation = false;
  Chart.defaults.plugins.tooltip.backgroundColor = "#1B2A35"; Chart.defaults.plugins.legend.labels.color = "#1B2A35";
}
SS.chart = (id, cfg) => { if (SS.charts[id]) SS.charts[id].destroy(); const el = document.getElementById(id);
  if (!el || !window.Chart) return null; SS.charts[id] = new Chart(el, cfg); return SS.charts[id]; };
SS.lineOpts = (yTitle, extra={}) => Object.assign({maintainAspectRatio:false, interaction:{mode:"index", intersect:false},
  scales:{x:{ticks:{maxTicksLimit:12, autoSkip:true}, grid:{display:false}}, y:{title:{display:true, text:yTitle}, grid:{color:"#E9EEEA"}}},
  plugins:{legend:{position:"bottom"}}}, extra);
SS.windowBands = wins => wins.map(w => ({from:w.from, to:w.to, label:w.label,
  color: w.kind === "evening" ? "rgba(50,121,184,.08)" : "rgba(233,138,43,.11)", ink: w.kind === "evening" ? "#2E5E8C" : "#9A5512"}));

/* ---------------- routing ---------------- */
SS.NAV = {
  ops:[["overview","Overview"],["network","Network"],["transformer","Transformer"],["customer","Customer"],["discom","DISCOM"],["field","Field team"]],
  sim:[["journeys","Guided journeys"],["batch","Run batch"],["day","Operating day"],["city","City & grid"],["prices","Price & load"],["studio","Scenario studio"],["market","Market & financial value"],
       ["reliability","Grid reliability"]],
  plan:[["overview","1 · Site overview"],["config","2 · Flexibility configuration"],["run","3 · Run optimisation"],
        ["results","4 · Results & economics"],["compare","5 · Scenario comparison"]],
  impact:[["energy","Energy impact"],["network","Network impact"],["economic","Economic impact"],["finance","Facility economics"],["customer","Customer impact"],
        ["carbon","Carbon & renewables"],["pitch","Claims vs evidence"]],
  customer:[["tomorrow","Tomorrow's Energy Plan"],["home","Residential"],["commercial","Commercial buildings"],["industrial","Industrial plants"],["library","Equipment & process library"],
        ["app","Household app"],["plan","Feasibility & plan"],["discom","DISCOM view"]],
  re:[["utilisation","A · Renewable energy utilisation"],["procurement","B · Market procurement strategy"],
      ["flexbess","C · Flexibility vs BESS"],["adoption","D · Customer adoption & incentives"],["risk","E · Demand response & procurement risk"]],
  ev:[["verification","Verification"],["sources","Sources & datasets"],["forecast","Forecast benchmark"],["integration","Integration registry"],
      ["data","Data & provenance"],["limits","Assumptions & limitations"],["protocols","Protocols"]]};
SS.go = (area, page) => { location.hash = `${area}/${page}`; };
SS.route = () => {
  const [a, p] = (location.hash.replace(/^#/, "") || "ops/overview").split("/");
  const area = SS.NAV[a] ? a : "ops"; const page = SS.NAV[area].some(x => x[0] === p) || (SS.HIDDEN && SS.HIDDEN[`${area}-${p}`]) ? p : SS.NAV[area][0][0];   // HIDDEN: reachable by link, not listed in the menu
  SS.state.area = area; SS.state.page = page;
  SS.$$("#areas button").forEach(b => b.classList.toggle("on", b.dataset.area === area));
  SS.$("#subnav").innerHTML = SS.NAV[area].map(([k, l]) => `<a href="#${area}/${k}" class="${k === page ? "on" : ""}">${l}</a>`).join("");
  SS.$$("section.page").forEach(s => s.classList.toggle("on", s.id === `${area}-${page}`));
  SS.render();
};
SS.render = () => {
  if (SS.state.booting) return;
  SS.renderHeader();
  const id = `${SS.state.area}-${SS.state.page}`, el = document.getElementById(id), fn = SS.pages[id];
  if (!fn || !el) return;
  const fail = e => { console.error(e); el.innerHTML = `<div class="note bad">This page could not render: ${SS.esc(e.message)}</div>`; };
  try { Promise.resolve(fn(el)).catch(fail); } catch(e){ fail(e); }
};

/* ---------------- header / active context ---------------- */
SS.dsInfo = () => (SS.state.datasets || []).find(d => d.id === SS.state.ds) || {};
SS.activeRun = () => SS.state.runs[SS.state.activeRun] || null;
SS.renderHeader = () => {
  const ds = SS.state.ds, chip = SS.$("#dsChip"), bar = SS.$("#ctxbar");
  SS.$("#dsSel").value = ds;
  if (SS.state.area === "customer" && ["tomorrow","home","commercial","industrial","library"].includes(SS.state.page)){
    chip.className = "status-chip rec"; chip.textContent = "MODELLED · simulated execution";
    bar.innerHTML = `<span>Dataset <b>Facility models</b> (equipment library + site MILP)</span><span>Design day <b>19 Jun 2020</b> · Mathura weather (NASA POWER)</span>
      <span>Tariff <b>UP C&amp;I ToD</b> (reported windows, assumed rates) · residential UP illustrative</span><span>Execution <b>simulated</b> · integrations <b>demo adapters</b></span>`;
    return;
  }
  if (SS.state.area === "ev" && ["sources","forecast","integration"].includes(SS.state.page)){
    chip.className = "status-chip"; chip.textContent = "EVIDENCE";
    bar.innerHTML = `<span>Real data: <b>84 CEEW household meters (2020)</b>, NASA POWER weather, IEX prices, BEE and PAT benchmarks</span><span>No live utility connection</span>`;
    return;
  }
  if (SS.state.area === "sim" && SS.state.page === "batch"){
    chip.className = "status-chip rec"; chip.textContent = "MODELLED · background runs";
    bar.innerHTML = `<span>Batch runs of <b>Tomorrow's Energy Plan</b>: residential home, shopping mall, cement grinding unit</span><span>Results saved locally and reproducible</span>`;
    return;
  }
  if (SS.state.area === "sim" && SS.state.page === "network"){
    chip.className = "status-chip rec"; chip.textContent = "MODELLED · feeder engine";
    bar.innerHTML = `<span>Substations <b>SS-1</b> (full-site synthetic network) · <b>SS-2</b> (demonstration network: F-1 DT-01, F-2 three DTs)</span><span>Load reference <b>19-20 Jun 2020</b></span><span>Active power only</span>`;
    return;
  }
  if (SS.state.area === "customer"){
    chip.className = "status-chip live"; chip.textContent = "MODELLED · simulated execution";
    const r = SS.activeRun();
    bar.innerHTML = `<span>Modelled household on the <b>full-site synthetic network</b> (not the recorded DT #4417 Meena)</span>
      <span>Active run <b>${r ? `<span title="run ${r.run_id}">${SS.esc(r.config.name)}</span>` : "none"}</b> ${r && r.plan ? (r.plan.status === "FEASIBLE" ? '<span class="ok">FEASIBLE</span>' : '<span class="bad">NO FEASIBLE PLAN</span>') : ""}</span>`;
    return;
  }
  if (SS.state.area === "re"){
    chip.className = "status-chip live"; chip.textContent = "MODELLED · decision support";
    const r = SS.activeRun();
    bar.innerHTML = `<span>Levels kept apart: <b>A national</b> (published totals) · <b>B contracted / market</b> (assumed portfolio) · <b>C local PV</b> (full-site network)</span>
      <span>Market prices <b>IEX 2025-06-20</b> <span class="warn">non-contemporaneous</span></span>
      <span>Active run <b>${r ? `<span title="run ${r.run_id}">${SS.esc(r.config.name)}</span>` : "none"}</b> <button class="ghost" onclick="SS.go('sim','studio')">change</button></span>`;
    return;
  }
  if (SS.state.area === "plan" || SS.state.area === "sim"){
    chip.className = "status-chip live"; chip.textContent = "MODELLED · network optimiser";
    const r = SS.activeRun();
    bar.innerHTML = `<span>${SS.state.area === "sim" ? "Studio" : "Planner"} works on <b>Full-site planning network</b> (synthetic distribution system)</span>
      <span>Load reference <b>20 Jun 2020</b></span><span>Market basis <b>${SS.state.cfg ? SS.state.cfg.price : "—"}</b> (IEX 2025 or assumed tariff) <span class="warn">non-contemporaneous</span></span>
      <span>Active run <b>${r ? `<span title="run ${r.run_id}">${SS.esc(r.config.name)}</span>` : "none"}</b></span>`;
    return;
  }
  if (ds === "dt4417"){
    const d = SS.state.dt, m = d.meta;
    chip.className = "status-chip rec"; chip.textContent = "RECORDED RUN · replay";
    bar.innerHTML = `<span>Dataset <b>${SS.esc(d.title)}</b></span><span>Load reference <b>${m.date}</b></span>
      <span>Market prices <b>IEX DAM ${m.price_date}</b> <span class="warn">non-contemporaneous</span></span>
      <span>Status <b>recorded prototype run (${SS.esc(d.source.commit)})</b></span>
      <span>Intervention <b>${SS.esc(d.scenario_names[SS.state.dtScen])}</b> · simulated</span>`;
  } else {
    const r = SS.activeRun();
    chip.className = "status-chip live"; chip.textContent = "MODELLED · network optimiser";
    bar.innerHTML = `<span>Dataset <b>Full-site planning network</b> · synthetic distribution system</span>
      <span>Load reference <b>20 Jun 2020</b></span><span>Market prices <b>${r ? r.config.price : "—"}</b> · 2025 <span class="warn">non-contemporaneous</span></span>
      <span>Status <b>model results (simulation)</b></span>
      <span>Intervention <b>${r ? (r.players.length ? "simulated plan: " + SS.esc(r.config.name) : "baseline only") : "—"}</b>${r ? ` · run <code>${r.run_id}</code>` : ""}
      <button class="ghost" onclick="SS.go('plan','config')">change</button></span>`;
  }
};

/* ---------------- runs ---------------- */
SS.run = async cfg => {
  const out = await SS.api("/api/run", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(cfg)});
  SS.state.runs[out.run_id] = out; return out;
};
SS.setActive = id => { SS.state.activeRun = id; SS.state.compareSel.add(id); SS.store.set("activeRun", id); };

/* ---------------- small UI components ---------------- */
SS.metric = ({l, b, a, unit="", d=0, delta, deltaUnit, dd, evd, warn, cls="", note}) => {
  const single = a === undefined;
  const v = single ? `${SS.fmt(b, d)}${unit ? " " + unit : ""}` : `${SS.fmt(b, d)}<span class="to">→</span>${SS.fmt(a, d)}${unit ? " " + unit : ""}`;
  const dl = delta !== undefined && delta !== null ? `<div class="d ${dd || ""}">${SS.sgn(delta, d)} ${deltaUnit || unit}</div>` : "";
  return `<div class="metric ${cls}"><div class="l">${l}</div><div class="v">${v}</div>${dl}
    ${note ? `<div class="small muted">${note}</div>` : ""}${warn ? `<div class="inline-warn">⚠ ${warn}</div>` : ""}
    ${evd ? `<div class="e">${evd}</div>` : ""}</div>`;
};
SS.bar = (pct, mark) => { const c = pct > 100.0001 ? "b" : pct >= 95 ? "w" : "";
  return `<div class="bar"><i class="${c}" style="width:${Math.min(100, Math.max(0, pct))}%"></i>${mark !== undefined ? `<u style="left:${Math.min(100, mark)}%"></u>` : ""}</div>`; };
SS.pctColor = p => p > 100.0001 ? "#BE3E3E" : p >= 99 ? "#D9622B" : p >= 95 ? "#E98A2B" : p >= 80 ? "#F4C27F" : p >= 50 ? "#8CC5A0" : p >= 20 ? "#CFE6D6" : "#EEF4EF";

/* ---------------- boot ---------------- */
SS.boot = async () => {
  const st = SS.state;
  SS.$$("#areas button").forEach(b => b.onclick = () => SS.go(b.dataset.area, SS.NAV[b.dataset.area][0][0]));
  window.addEventListener("hashchange", SS.route);
  try {
    const ds = await SS.api("/api/datasets"); st.datasets = ds.datasets; st.publicSafe = ds.public_safe;
    SS.$("#dsSel").innerHTML = ds.datasets.map(d => `<option value="${d.id}">${SS.esc(d.title)}</option>`).join("");
    [st.dt, st.reg] = await Promise.all([SS.api("/api/dt4417"), SS.api("/api/registry")]);
  } catch(e){
    st.limited = true; st.datasets = []; SS.$("#dsSel").innerHTML = `<option>Facility models only</option>`;
    SS.$("#dsChip").className = "status-chip rec"; SS.$("#dsChip").textContent = "network data not downloaded";
    const n = document.createElement("div"); n.className = "note warn"; n.style.margin = "10px 0";
    n.innerHTML = `<b>Network and market data are not on this computer yet.</b> Tomorrow's Energy Plan, the facility models and Run batch work now. For the network, planner, market and city pages, close this window and run <code>run_v3.bat</code> again (it downloads the public data), or run <code>data\\fetch_data.ps1</code>. ${SS.esc(e.message)}`;
    SS.$("main").prepend(n);
    st.booting = false; if (!location.hash) location.hash = "ops/overview"; SS.route(); return;
  }
  const saved = SS.store.get("ds"); if (saved === "dt4417" || saved === "fullsite") st.ds = saved;
  SS.$("#dsSel").onchange = e => { st.ds = e.target.value; SS.store.set("ds", st.ds); if (st.area === "plan" && st.ds === "dt4417") SS.go("sim", "fsops"); else SS.render(); };
  st.cfg = structuredClone(st.reg.presets.base_mixed);
  SS.$("#dsChip").innerHTML = `<span class="spinner"></span> running baseline runs…`;
  try {
    const u = await SS.run(structuredClone(st.reg.presets.unmanaged)); st.unmanagedRun = u.run_id;
    const b = await SS.run(structuredClone(st.reg.presets.base_mixed)); SS.setActive(b.run_id); st.compareSel.add(u.run_id);
  } catch(e){ console.error(e); }
  st.booting = false;
  SS.route();
};
