/* SuryaSetu V3.2: the original proposition — every distribution transformer becomes a neighbourhood virtual battery —
   shown end to end from one integrated run (GET/POST /api/v3/run, suryasetu/v3/integrated.py + neighbourhood.py):
   Operations (Overview, City & Grid Explorer, Transformer with the virtual-battery panel, Feeder, DISCOM, SLDC), the
   SLDC view in Renewable & Market, Stakeholder economics with the value-flow ledger, the run record in Verification &
   Evidence, and the guided proof "From Household Flexibility to System-Level Grid Value" (Simulation Studio).
   Nothing here is live: the network is a modelled demonstration network, delivery is SIMULATED EXECUTION, and
   measured / verified flexibility is "not available" (shown as —, never as 0). */
"use strict";
(() => {
const {$, $$, fmt, sgn, rs, esc} = SS;
const R = SS.R = {run:null, pending:null, sel:{dt:"DT-01", feeder:"FDR-01", node:"SS-A", block:80, series:"planned", colour:"loading",
  layers:{sub:true, feeders:true, dts:true, res:true, com:true, ind:true, solar:true, links:true, flex:true},
  filter:"all", stake:"base", vbBlock:76}, proof:null};
const LITE = "?lite=1";
SS.getRun = async force => {
  if (R.run && !force) return R.run;
  if (!R.pending) R.pending = SS.api("/api/v3/run" + LITE).then(r => (R.run = r)).finally(() => { R.pending = null; });
  return R.pending;
};
/* Run updates are serialised: the server sees them in the order they were made, and a response that arrives after a
   newer request was made never replaces the newer run in the page. */
R.seq = 0; R.chain = Promise.resolve();
SS.postRun = (body, activate = true) => {
  const seq = activate ? ++R.seq : R.seq;
  const job = R.chain.then(() => SS.api(`/api/v3/run${LITE}&activate=${activate ? 1 : 0}`, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)}));
  R.chain = job.catch(() => {});
  return job.then(r => { if (activate && seq === R.seq){ R.run = r; SS.renderHeader(); } return r; });
};
const C = {un:"#2E7DB7", pl:"#126B4F", re:"#1E8560", st:"#8067B2", lim:"#BE3E3E", thr:"#E58A2B", sun:"#E58A2B", band:"rgba(229,138,43,.16)",
  cat:{"Residential AC":"#2E7DB7", "Residential water pumps":"#2A9D9F", "Residential EV charging":"#5B6B78", "Reference home devices":"#8CC5A0",
       "Residential (scaled fallback)":"#2E7DB7", "Commercial HVAC":"#E58A2B", "Commercial EV charging":"#F4C27F", "Commercial process":"#D47718",
       "Industrial process (mill, conveyors, air)":"#8067B2"},
  asset:{"DT-01":"#2E7DB7", "DT-02":"#2A9D9F", "DT-03":"#5B6B78", "MALL-TX":"#E58A2B", "CEM-TX":"#8067B2"}};
const NAME = {"DT-01":"DT-01 residential (+ reference home)", "DT-02":"DT-02 residential", "DT-03":"DT-03 residential", "MALL-TX":"Shopping mall (HT)", "CEM-TX":"Cement unit (HT)"};
const SITE_OF = {home:"DT-01", mall:"MALL-TX", cement:"CEM-TX"};
const CASE_NAME = {conservative:"Conservative", base:"Base", optimistic:"Optimistic"};
const kw = x => x === null || x === undefined ? "—" : `${fmt(x, Math.abs(x) < 10 ? 1 : 0)} kW`;
const kwh = x => x === null || x === undefined ? "—" : `${fmt(x, Math.abs(x) < 10 ? 1 : 0)} kWh`;
const pctf = (x, d = 1) => x === null || x === undefined ? "—" : `${fmt(x, d)} %`;
const money = x => typeof x === "number" ? `<span class="${x < 0 ? "bad" : ""}">${rs(x)}</span>` : `<span class="muted small">${esc(x)}</span>`;
const yrs = x => x === null || x === undefined ? "—" : `${fmt(x, 1)} y`;
const pct = x => x === null || x === undefined ? "—" : `${fmt(100 * x, 1)} %`;
const asset = (r, id) => r.network.assets.find(a => a.id === id);
const ent = (r, id) => r.hierarchy.entities.find(e => e.id === id);
const spinner = (el, t) => { el.innerHTML = `<div class="note"><span class="spinner"></span> ${t || "loading the integrated run…"}</div>`; };
const fail = (el, e) => { el.innerHTML = `<div class="note bad">${esc(e.message || e)}</div>`; };
const bands = () => ({bands:SS.windowBands([{from:36, to:68, kind:"solar", label:"solar hours"}, {from:72, to:92, kind:"evening", label:"evening peak"}])});
const lineCfg = (sets, yTitle, extra) => ({type:"line", data:{labels:SS.HH, datasets:sets.map(s => Object.assign({pointRadius:0, borderWidth:2, tension:.15, fill:false}, s))},
  options:SS.lineOpts(yTitle, Object.assign({plugins:{legend:{position:"bottom"}, ssBands:bands()}}, extra || {}))});
const flat = (v, n = 96) => Array(n).fill(v);
const TAGS = {real:["real","REAL MEASURED"], off:["off","OFFICIAL PUBLISHED DATA"], mod:["mod","MODELLED FROM REAL INPUTS"],
  scn:["scn","ASSUMED SCENARIO"], sim:["sim","SIMULATED EXECUTION"], mock:["mock","MOCK INTEGRATION"]};
const tag = t => `<span class="ev ${TAGS[t][0]}">${TAGS[t][1]}</span>`;

/* ---------------------------------------------------------------------------- navigation and moved pages */
const MOVE = {"ops-overview":"sim-fsops", "ops-network":"sim-network", "ops-transformer":"sim-dtops", "ops-customer":"sim-customer",
  "ops-discom":"sim-discomasset", "ops-field":"sim-field", "customer-discom":"sim-discomprog"};
for (const [o, n] of Object.entries(MOVE)) if (SS.pages[o]){ SS.pages[n] = SS.pages[o]; delete SS.pages[o]; }
SS.NAV.ops = [["overview","Overview"],["explorer","City & Grid Explorer"],["transformer","Transformer"],["feeder","Feeder"],["discom","DISCOM"],["sldc","SLDC"]];
SS.NAV.sim = [["proof","★ Household → grid value"]].concat(SS.NAV.sim, [["fsops","Full-site operations"],["network","Feeder engine"],["dtops","Transformer operations (full site)"],
  ["customer","Customer operations"],["discomasset","DISCOM asset view"],["discomprog","DISCOM programme (DT-01)"],["field","Field team"]]);
SS.NAV.impact = SS.NAV.impact.flatMap(x => x[0] === "economic" ? [x, ["stakeholders","Stakeholder economics"]] : [x]);
SS.NAV.customer = [["tomorrow","Tomorrow's Energy Plan"],["home","Residential"],["commercial","Commercial buildings"],["industrial","Industrial plants"],
  ["library","Equipment & process library"],["plan","Feasibility & plan"],["app","Household app"]];
SS.NAV.re = SS.NAV.re.concat([["sldc","SLDC flexibility view"]]);
SS.NAV.ev = SS.NAV.ev.concat([["run","Integrated run & checks"]]);
const RUN_PAGES = new Set(["ops-overview","ops-explorer","ops-transformer","ops-feeder","ops-discom","ops-sldc","re-sldc","impact-stakeholders","ev-run","sim-proof"]);
const origHeader = SS.renderHeader;
SS.renderHeader = () => {
  const id = `${SS.state.area}-${SS.state.page}`, site = $(".top .site");
  if (!RUN_PAGES.has(id)){ if (site) site.style.visibility = ""; origHeader(); if (id === "customer-tomorrow" && R.run) $("#ctxbar").insertAdjacentHTML("beforeend", `<span>Integrated run <code>${R.run.run_id}</code> (this plan feeds the transformer, feeder, DISCOM, SLDC and economics views)</span>`); return; }
  if (site) site.style.visibility = "hidden";
  const chip = $("#dsChip"), bar = $("#ctxbar"), r = R.run;
  chip.className = "status-chip rec"; chip.textContent = "SIMULATION · integrated run";
  if (!r){ bar.innerHTML = `<span>Integrated run <b>loading…</b></span>`; return; }
  const w = Object.values(r.sites).map(s => s.weather.label.startsWith("Reference") ? "reference day 19 Jun 2020" : "forecast");
  bar.innerHTML = `<span>Run <code>${r.run_id}</code> · ${esc(r.created)}</span><span>Case <b>${CASE_NAME[r.economics.active_case]}</b></span>
    <span>Neighbourhood <b>${r.residential_mode === "coordinated" ? `${r.neighbourhood.homes_total} homes, ${fmt(r.inputs.network.participation_pct, 0)} % enrolled, coordinated` : "RESIDENTIAL FALLBACK (data not downloaded)"}</b></span>
    <span>Weather <b>${esc([...new Set(w)].join(" / "))}</b></span><span>Network <b>modelled (SS-A)</b></span><span>Delivery <b>simulated</b> · verified <b>not available</b></span>
    <button class="ghost" onclick="SS.go('impact','stakeholders')">change inputs</button>`;
};
const page = fn => async el => { if (!R.run) spinner(el); try { await SS.getRun(); SS.renderHeader(); await fn(el, R.run); } catch(e){ console.error(e); fail(el, e); } };

/* ---------------------------------------------------------------------------- shared panels */
function runControls(r, onDone){
  const id = "rc" + Math.random().toString(36).slice(2, 7), n = r.inputs.network;
  const html = `<div class="panel tint"><h3>Run inputs <span class="r small muted">run <code>${r.run_id}</code></span></h3>
    <div class="ctlgrid">
      <label>Household participation<input type="range" data-rc="part" min="0" max="100" step="5" value="${Math.round(n.participation_pct)}"><span class="rvv"><b data-rco>${fmt(n.participation_pct, 0)}</b> % of eligible homes</span></label>
      <div><div class="small muted">Devices the coordinator may move</div>${["ac","pump","ev"].map(k => `<label class="chk"><input type="checkbox" data-rcd="${k}" ${n.devices[k] ? "checked" : ""}> ${({ac:"Air conditioners", pump:"Water pumps", ev:"EV charging"})[k]}</label>`).join("")}</div>
      <label>Coordination objective<select data-rc="obj"><option value="peak_cost" ${n.objective === "peak_cost" ? "selected" : ""}>Protect the network: feeder peak first, then cost</option><option value="cost" ${n.objective === "cost" ? "selected" : ""}>Lowest procurement cost (within limits)</option></select></label>
      <label>Economic case<select data-rc="case">${Object.entries(CASE_NAME).map(([k, l]) => `<option value="${k}" ${r.economics.active_case === k ? "selected" : ""}>${l}</option>`).join("")}</select></label>
      <div><button class="primary" id="${id}">Recalculate the whole chain</button><div class="tiny muted mt">Sites → transformers → feeders → substation → DISCOM → SLDC → economics, one new run ID.</div></div>
    </div><div class="small mt" data-rcmsg></div></div>`;
  const bind = el => {
    const part = $(`[data-rc="part"]`, el); if (part) part.oninput = () => { $("[data-rco]", el).textContent = part.value; };
    const b = $("#" + id, el); if (!b) return;
    b.onclick = async () => { b.disabled = true; $("[data-rcmsg]", el).innerHTML = `<span class="spinner"></span> coordinating the neighbourhood and recalculating…`;
      try { const cur = R.run; const dv = {}; $$("[data-rcd]", el).forEach(c => dv[c.dataset.rcd] = c.checked);
        await SS.postRun({sites:cur.inputs.sites, network:{participation_pct:+part.value, devices:dv, decisions:cur.inputs.network.decisions, objective:$(`[data-rc="obj"]`, el).value},
          econ:{case:$(`[data-rc="case"]`, el).value, overrides:cur.inputs.econ.overrides}}); SS.render(); if (onDone) onDone(); }
      catch(e){ $("[data-rcmsg]", el).innerHTML = `<span class="bad">${esc(e.message)}</span>`; b.disabled = false; } };
  };
  return {html, bind};
}
function provenanceNote(r){
  return `<div class="note info mb"><b>One integrated run.</b> ${esc(r.provenance.network)}. ${esc(r.provenance.connectors)} Households: ${esc(r.provenance.residential)}. ${esc(r.provenance.delivery)}. ${esc(r.provenance.verification)}.</div>`;
}
const FUNNEL_COLS = r => Object.keys(r.flexibility.by_asset);
function funnelTable(r){
  const f = r.flexibility.funnel, cols = FUNNEL_COLS(r), mx = Math.max(...f.filter(s => s.kwh !== null).map(s => s.kwh), 1e-6);
  return `<div class="scroll"><table class="funnel"><tr><th>Stage</th><th class="n">kWh (18:00–23:00)</th><th class="barc"></th>${cols.map(c => `<th class="n">${esc(c)}</th>`).join("")}</tr>
    ${f.map(s => `<tr><td><b>${esc(s.stage)}</b><div class="tiny muted">${esc(s.note)}</div></td><td class="n">${s.kwh === null ? `<span class="muted">not available</span>` : fmt(s.kwh, 0)}</td>
      <td class="barc ${s.key === "delivered_simulated" ? "k" : ""}">${s.kwh === null ? "" : `<i style="width:${100 * s.kwh / mx}%"></i>`}</td>
      ${cols.map(k => `<td class="n">${s.by_asset[k] === null ? "—" : fmt(s.by_asset[k], 1)}</td>`).join("")}</tr>`).join("")}</table></div>`;
}
function assetsTable(r, kinds, list){
  return `<div class="scroll"><table><tr><th>Asset</th><th class="n">Limit kW</th><th class="n">Threshold kW</th><th class="n">Peak: unmanaged → coordinated → simulated</th><th class="n">Utilisation</th><th class="n">Blocks above threshold</th><th class="n">Hot-spot °C</th><th>Basis</th></tr>
    ${(list || r.network.assets).filter(a => !kinds || kinds.includes(a.kind)).map(a => { const s = a.stats, th = a.thermal;
      return `<tr><td><a href="#" data-node="${a.id}"><b>${esc(a.id)}</b></a><div class="tiny muted">${esc(a.name)}</div></td><td class="n">${fmt(a.limit_kw)}</td><td class="n">${fmt(a.threshold_kw)}</td>
        <td class="n">${fmt(s.unmanaged.peak_kw)} → ${fmt(s.planned.peak_kw)} → ${fmt(s.realised.peak_kw)}</td>
        <td class="n">${SS.bar(s.planned.utilisation_pct)} ${fmt(s.planned.utilisation_pct, 0)} %</td>
        <td class="n ${s.planned.blocks_above_threshold ? "bad" : "ok"}">${s.unmanaged.blocks_above_threshold} → ${s.planned.blocks_above_threshold}${s.planned.blocks_above_limit ? ` <span class="tiny bad">(${s.planned.blocks_above_limit} above limit)</span>` : ""}</td>
        <td class="n">${th ? `${fmt(th.unmanaged.max_hotspot_c, 0)} → ${fmt(th.planned.max_hotspot_c, 0)}` : "—"}</td><td class="tiny">${esc(a.basis || "")}</td></tr>`; }).join("")}</table></div>`;
}
const bindNodes = el => $$("[data-node]", el).forEach(a => a.onclick = e => { e.preventDefault(); const id = a.dataset.node;
  const x = R.run.network.assets.find(q => q.id === id); R.sel.node = id;
  if (x && x.kind === "transformer"){ R.sel.dt = id; SS.go("ops", "transformer"); } else if (x && x.kind === "feeder"){ R.sel.feeder = id; SS.go("ops", "feeder"); } else SS.go("ops", "explorer"); });
const openSite = s => { if (SS.tmSet) SS.tmSet(s); else if (SS.tm) SS.tm.site = s; if (SS.state.area === "customer" && SS.state.page === "tomorrow") SS.render(); else SS.go("customer", "tomorrow"); };
SS.openSite = openSite;
const peakLine = v => `${kw(v.evening_peak_baseline_kw)} → ${kw(v.evening_peak_coordinated_kw)} (${v.evening_peak_reduction_pct === null ? "—" : sgn(-v.evening_peak_reduction_pct, 1) + " %"})`;

/* ---------------------------------------------------------------------------- Operations · Overview */
SS.pages["ops-overview"] = page(async (el, r) => {
  const ss = asset(r, "SS-A"), e = r.economics.cases[r.economics.active_case], f = r.flexibility.funnel, vb = r.virtual_battery;
  const g = k => f.find(s => s.key === k).kwh, rc = runControls(r), nb = vb["FDR-01"];
  const over = st => r.network.assets.filter(a => a.stats[st].blocks_above_threshold > 0).map(a => a.id);
  const ok = r.checks.filter(c => c.ok).length, dts = Object.keys(r.flexibility.by_asset);
  el.innerHTML = `<div class="pagehead"><h2>Operations overview</h2><p class="muted">Every distribution transformer becomes a neighbourhood virtual battery: flexible demand in connected homes and facilities is coordinated at the transformer, aggregated along the feeder, assessed for the DISCOM and summarised for the SLDC. Every number on these pages comes from one run.</p></div>
    <div class="proposition"><div><b>Neighbourhood virtual battery, FDR-01</b><div class="small">${esc(r.residential_mode === "coordinated" ? `${r.neighbourhood.homes_total} homes on ${dts.filter(d => d.startsWith("DT-")).length} transformers, ${fmt(r.inputs.network.participation_pct, 0)} % of eligible homes enrolled, coordinated by one LP with hard transformer and feeder limits` : r.provenance.residential)}</div></div>
      <div class="pm">${SS.metric({l:"Evening peak on the feeder", b:nb.evening_peak_baseline_kw, a:nb.evening_peak_coordinated_kw, unit:"kW", note:`${nb.evening_peak_reduction_pct === null ? "—" : fmt(nb.evening_peak_reduction_pct, 1)} % lower · design target ${fmt(nb.design_target_pct, 0)} % (a hypothesis, not a result)`})}</div>
      <div class="pm">${SS.metric({l:"Deferred energy to recover", b:nb.recovery_obligation_kwh, unit:"kWh", note:`rebound ${kwh(nb.rebound_kwh)} · risk ${nb.rebound_risk}`})}</div>
      <div><button class="primary" onclick="SS.go('sim','proof')">▶ From household to grid value</button></div></div>
    ${provenanceNote(r)}
    <div class="metrics">
      ${SS.metric({l:"Substation SS-A peak: unmanaged → coordinated", b:ss.stats.unmanaged.peak_kw, a:ss.stats.planned.peak_kw, unit:"kW", note:`simulated ${fmt(ss.stats.realised.peak_kw)} kW · firm (N-1) ${fmt(ss.threshold_kw)} kW (ASSUMED)`})}
      ${SS.metric({l:"Assets above threshold: unmanaged → coordinated", b:over("unmanaged").length, a:over("planned").length, note:`${over("planned").join(", ") || "none"}`, cls:over("planned").length ? "neg" : ""})}
      ${SS.metric({l:"Evening flexibility scheduled", b:g("scheduled"), unit:"kWh", note:"18:00–23:00, all connections"})}
      ${SS.metric({l:"Delivered (simulated)", b:g("delivered_simulated"), unit:"kWh", note:r.provenance.delivery})}
      ${SS.metric({l:"Measured · verified", b:"not available", note:"no meter data in this demonstration"})}
      ${SS.metric({l:`DISCOM annual net (${CASE_NAME[r.economics.active_case]})`, b:e.discom.annual_net_rs, unit:"₹", cls:e.discom.annual_net_rs < 0 ? "neg" : ""})}
      ${SS.metric({l:"Run checks", b:`${ok} / ${r.checks.length} passed`, cls:ok < r.checks.length ? "neg" : "", note:`<a href="#ev/run">see checks</a>`})}
    </div>
    <div class="panel mt"><h3>Propagation in this run</h3><div class="chain">${chain(r)}</div></div>
    <div class="grid g2 mt">
      <div class="panel"><h3>Substation SS-A load <span class="r">${tag("scn")}</span></h3><div class="chart"><canvas id="ovSub"></canvas></div>
        <p class="tiny muted">Coincident 15-minute sums of every connection. Unmanaged = without SuryaSetu; coordinated = plan on the P50 forecast; simulated = delivery factor applied; stress = high demand, low solar. Active power only; no losses.</p></div>
      <div class="panel"><h3>Virtual battery by transformer</h3><table><tr><th>Transformer</th><th class="n">Evening peak</th><th class="n">Shifted</th><th class="n">To recover</th><th>Rebound</th></tr>
        ${Object.keys(r.flexibility.by_asset).map(t => { const v = vb[t]; return `<tr><td><a href="#" data-node="${t}"><b>${t}</b></a><div class="tiny muted">${esc(NAME[t] || t)}</div></td>
          <td class="n small">${peakLine(v)}</td><td class="n">${kwh(v.energy_shifted_kwh)}</td><td class="n">${kwh(v.recovery_obligation_kwh)}</td><td><span class="risk ${v.rebound_risk === "high" ? "high" : v.rebound_risk === "watch" ? "medium" : "low"}">${v.rebound_risk}</span></td></tr>`; }).join("")}</table>
        ${rc.html}</div>
    </div>
    <div class="panel mt"><h3>Network assets</h3>${assetsTable(r)}</div>
    <div class="panel mt"><h3>Flexibility funnel</h3>${funnelTable(r)}</div>`;
  rc.bind(el); bindNodes(el);
  SS.chart("ovSub", lineCfg([
    {label:"Unmanaged", data:ss.series.unmanaged, borderColor:C.un, borderDash:[4,3]}, {label:"Coordinated (P50)", data:ss.series.planned, borderColor:C.pl},
    {label:"Simulated realisation", data:ss.series.realised, borderColor:C.re, borderWidth:1.2}, {label:"Stress day", data:ss.series.stress, borderColor:C.st, borderWidth:1, borderDash:[2,2]},
    {label:"Firm capacity (N-1, ASSUMED)", data:flat(ss.threshold_kw), borderColor:C.lim, borderWidth:1}], "kW"));
});
function chain(r){
  const s = r.sites, A = id => asset(r, id), e = r.economics.cases[r.economics.active_case];
  const step = (t, v, n) => `<div class="step"><div class="t">${t}</div><div class="v">${v}</div><div class="tiny muted">${n || ""}</div></div>`;
  const dts = Object.keys(r.flexibility.by_asset);
  return [step("Sites", `${rs(s.home.financial.expected_saving_rs + s.mall.financial.expected_saving_rs + s.cement.financial.expected_saving_rs)}/day`, "plan saving: reference home, mall, cement"),
    step("Transformers", dts.map(d => `${d} ${fmt(A(d).stats.planned.peak_kw)}`).join(" · ") + " kW", "coordinated peak"),
    step("Feeders", ["FDR-01","FDR-02","FDR-03"].map(f => `${f} ${fmt(A(f).stats.planned.peak_kw)}`).join(" · ") + " kW", "coordinated peak"),
    step("Substation", `${fmt(A("SS-A").stats.unmanaged.peak_kw)} → ${fmt(A("SS-A").stats.planned.peak_kw)} kW`, "unmanaged → coordinated"),
    step("DISCOM", rs(e.discom.annual_net_rs) + "/yr", `${CASE_NAME[r.economics.active_case]} case`),
    step("SLDC", kwh(r.flexibility.funnel.find(x => x.key === "delivered_simulated").kwh), "evening, simulated, informational"),
    step("M&V", "not verified", "simulated; no metered data")].join(`<div class="arr">→</div>`);
}

/* ---------------------------------------------------------------------------- City & Grid Explorer */
let MAP = null;
SS.pages["ops-explorer"] = page(async (el, r) => {
  const L_ = R.sel.layers, b = R.sel.block;
  el.innerHTML = `<div class="pagehead"><h2>City &amp; Grid Explorer</h2><p class="muted">The demonstration area as one network: substation, feeders, transformers, the household neighbourhood, the mall and the cement unit, with loading, thermal stress and flexibility at any time of tomorrow. Click any asset or site to drill down.</p></div>
    <div class="note warn mb"><b>Modelled demonstration network.</b> ${esc(r.network.label)}. ${esc(r.network.connector_note)} The city location (Mathura) is real; asset positions are synthetic. Basemap © OpenStreetMap contributors (shown only when this computer is online). The original full-site schematic stays in <a href="#sim/city">Simulation Studio</a>.</div>
    <div class="explorer">
      <div class="panel mapwrap"><div class="xbadge">Active simulation <code>${r.run_id}</code> · ${esc(CASE_NAME[r.economics.active_case])} · ${r.residential_mode === "coordinated" ? "coordinated neighbourhood" : "residential fallback"}</div><div id="xMap" class="xmap"></div>
        <div class="xtime"><label>Time <input type="range" id="xBlock" min="0" max="95" step="1" value="${b}"> <b id="xBlockL">${SS.HH[b]}</b></label>
          <label>Load <select id="xSeries">${Object.entries(r.network.series_keys).map(([k, l]) => `<option value="${k}" ${R.sel.series === k ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></label>
          <label>Colour <select id="xColour"><option value="loading" ${R.sel.colour === "loading" ? "selected" : ""}>loading vs threshold</option><option value="thermal" ${R.sel.colour === "thermal" ? "selected" : ""}>thermal risk (hot-spot)</option></select></label></div>
        <div class="xlegend tiny"><span><i class="lg sq"></i> substation</span><span><i class="lg fd"></i> feeder</span><span><i class="lg dt" style="background:#8CC5A0"></i><i class="lg dt" style="background:#F4C27F"></i><i class="lg dt" style="background:#BE3E3E"></i> transformer: &lt;80 %, 80–100 %, &gt;100 % of threshold (or hot-spot &lt;90, 90–110, &gt;110 °C)</span>
          <span><i class="lg site"></i> site / household cluster (ring = flexibility available)</span><span><i class="lg sol"></i> rooftop solar</span><span>- - schematic connection, not a route</span></div></div>
      <div class="panel xside"><h3>Layers</h3><div class="layers">${[["sub","Substation"],["feeders","Feeders"],["dts","Transformers"],["res","Residential clusters"],["com","Commercial"],["ind","Industrial"],
        ["solar","Rooftop solar"],["flex","Available flexibility"],["links","Schematic connections"]].map(([k, l]) => `<label class="chk"><input type="checkbox" data-layer="${k}" ${L_[k] ? "checked" : ""}> ${l}</label>`).join("")}</div>
        <label class="mt" style="display:block">Show <select id="xFilter"><option value="all">all feeders</option>${["FDR-01","FDR-02","FDR-03"].map(f => `<option value="${f}" ${R.sel.filter === f ? "selected" : ""}>${f}</option>`).join("")}</select></label>
        <div id="xDetail" class="mt"></div></div>
    </div>`;
  $$("[data-layer]", el).forEach(c => c.onchange = () => { L_[c.dataset.layer] = c.checked; draw(); });
  $("#xFilter", el).onchange = e => { R.sel.filter = e.target.value; draw(); };
  $("#xBlock", el).oninput = e => { R.sel.block = +e.target.value; $("#xBlockL", el).textContent = SS.HH[R.sel.block]; draw(); detail(); };
  $("#xSeries", el).onchange = e => { R.sel.series = e.target.value; draw(); detail(); };
  $("#xColour", el).onchange = e => { R.sel.colour = e.target.value; draw(); };
  const draw = () => drawMap($("#xMap", el), r, id => { R.sel.node = id; detail(); });
  const detail = () => drillPanel($("#xDetail", el), r);
  draw(); detail();
});
const loadCol = p => p > 100.0001 ? "#BE3E3E" : p >= 80 ? "#F4C27F" : "#8CC5A0";
const heatCol = c => c > 110 ? "#BE3E3E" : c >= 90 ? "#F4C27F" : "#8CC5A0";
function features(r){
  const A = r.network.assets, by = id => A.find(a => a.id === id), b = R.sel.block, k = R.sel.series, f = R.sel.filter;
  const col = a => { if (R.sel.colour === "thermal" && a.thermal) return heatCol((R.sel.series === "unmanaged" ? a.thermal.hotspot_unmanaged_c : a.thermal.hotspot_planned_c)[b]);
    return loadCol(100 * a.series[k][b] / a.threshold_kw); };
  const fd = a => a.kind === "feeder" ? a.id : a.kind === "transformer" ? a.parent : null;
  const ok = a => f === "all" || a.kind === "substation" || fd(a) === f;
  const sites = r.hierarchy.entities.filter(e => ["site", "site_cluster"].includes(e.type)).map(e => {
    let p = e, dt = null; while (p && !(p.type === "distribution_transformer" || p.type === "consumer_transformer")) p = ent(r, p.parent); dt = p ? p.id : null;
    const kind = dt && dt.startsWith("DT-") ? "residential" : dt === "MALL-TX" ? "commercial" : "industrial";
    const fl = r.flexibility.series[dt]; return Object.assign({}, e, {dt, kind, feeder:dt ? by(dt).parent : null, flexNow:fl ? fl.delivered_simulated_kw[b] : 0,
      approved:r.virtual_battery[dt] ? r.virtual_battery[dt].available_power_kw_max : 0}); }).filter(s => s.dt && (f === "all" || s.feeder === f));
  const solar = r.hierarchy.entities.filter(e => e.type === "solar").map(e => Object.assign({}, e, {at:ent(r, e.parent)})).filter(e => e.at && sites.some(s => s.id === e.at.id));
  return {sub:A.filter(a => a.kind === "substation"), feeders:A.filter(a => a.kind === "feeder" && ok(a)), dts:A.filter(a => a.kind === "transformer" && ok(a)), sites, solar, by, col,
    ht:r.hierarchy.entities.filter(e => e.type === "ht_connection")};
}
function drawMap(box, r, onPick){
  const F = features(r), L_ = R.sel.layers;
  if (window.L && box){
    if (!MAP || MAP._container !== box){ if (MAP) MAP.remove(); MAP = L.map(box, {zoomControl:true, attributionControl:true});
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {maxZoom:18, attribution:"© OpenStreetMap contributors · network MODELLED, illustrative positions"}).addTo(MAP);
      MAP._ss = L.layerGroup().addTo(MAP);
      const all = r.hierarchy.entities.filter(e => e.lat).map(e => [e.lat, e.lon]); MAP.fitBounds(L.latLngBounds(all), {padding:[30, 30]}); }
    const g = MAP._ss; g.clearLayers();
    const pos = a => [a.lat, a.lon], tip = (t, l) => t.bindTooltip(l, {direction:"top"});
    if (L_.links){
      F.feeders.forEach(fd => { tip(L.polyline([pos(F.sub[0]), pos(fd)], {color:"#5B6B78", weight:2.5, dashArray:"6 6", opacity:.8}), `${fd.id}: schematic connection (not a route)`).addTo(g);
        F.dts.filter(d => d.parent === fd.id).forEach(d => L.polyline([pos(fd), pos(d)], {color:"#5B6B78", weight:1.5, dashArray:"4 6", opacity:.7}).addTo(g)); });
      F.sites.forEach(s => { const d = F.by(s.dt); L.polyline([pos(d), [s.lat, s.lon]], {color:"#9AA6A0", weight:1, dashArray:"2 5"}).addTo(g); });
    }
    if (L_.sub) F.sub.forEach(a => tip(L.marker(pos(a), {icon:L.divIcon({className:"", html:`<div class="mk sub" style="background:${F.col(a)};color:#172B26">SS-A</div>`, iconSize:[40, 28], iconAnchor:[20, 14]})}), `${a.id} · ${kw(a.series[R.sel.series][R.sel.block])} at ${SS.HH[R.sel.block]} · ${a.transformers} transformers`).on("click", () => onPick(a.id)).addTo(g));
    if (L_.feeders) F.feeders.forEach(a => tip(L.marker(pos(a), {icon:L.divIcon({className:"", html:`<div class="mk fd" style="border-color:${F.col(a)}">${a.id}</div>`, iconSize:[60, 20], iconAnchor:[30, 10]})}), `${a.id} · ${kw(a.series[R.sel.series][R.sel.block])} (${fmt(100 * a.series[R.sel.series][R.sel.block] / a.limit_kw, 0)} % of limit)`).on("click", () => onPick(a.id)).addTo(g));
    if (L_.dts) F.dts.forEach(a => tip(L.marker(pos(a), {icon:L.divIcon({className:"", html:`<div class="mk dt" style="background:${F.col(a)}">${a.id}</div>`, iconSize:[62, 22], iconAnchor:[31, 11]})}), `${esc(a.name)} · ${kw(a.series[R.sel.series][R.sel.block])} · hot-spot ${fmt(a.thermal.planned.max_hotspot_c, 0)} °C max`).on("click", () => onPick(a.id)).addTo(g));
    F.sites.forEach(s => { const show = (s.kind === "residential" && L_.res) || (s.kind === "commercial" && L_.com) || (s.kind === "industrial" && L_.ind); if (!show) return;
      if (L_.flex) L.circle([s.lat, s.lon], {radius:Math.max(25, 5 * Math.sqrt(Math.max(0, s.approved))), color:"#126B4F", weight:1, fillColor:"#1E8560", fillOpacity:.08 + (s.flexNow > 0.5 ? .18 : 0)}).addTo(g);
      tip(L.circleMarker([s.lat, s.lon], {radius:s.type === "site_cluster" ? 10 : 7, color:C.asset[s.dt] || "#2E7DB7", weight:2.5, fillColor:"#fff", fillOpacity:1}), `${esc(s.name)} · delivering ${kw(s.flexNow)} now (simulated)`).on("click", () => onPick(s.id)).addTo(g); });
    if (L_.solar) F.solar.forEach(p => tip(L.circleMarker([p.at.lat + .0010, p.at.lon + .0012], {radius:Math.max(3.5, Math.sqrt(p.kwp || 50) / 2.5), color:"#D47718", weight:1, fillColor:"#E58A2B", fillOpacity:.8}), `${esc(p.name)}`).addTo(g));
    setTimeout(() => MAP.invalidateSize(), 50);
    return;
  }
  const pts = r.hierarchy.entities.filter(e => e.lat); const lat = pts.map(p => p.lat), lon = pts.map(p => p.lon);
  const [a0, a1, o0, o1] = [Math.min(...lat) - .003, Math.max(...lat) + .003, Math.min(...lon) - .005, Math.max(...lon) + .005];
  const X = o => 40 + 820 * (o - o0) / (o1 - o0), Y = a => 20 + 440 * (a1 - a) / (a1 - a0);
  let s = `<svg viewBox="0 0 900 480" class="xsvg"><rect width="900" height="480" fill="#F1F5F2"/>`;
  if (L_.links) F.feeders.forEach(fd => { s += `<line x1="${X(F.sub[0].lon)}" y1="${Y(F.sub[0].lat)}" x2="${X(fd.lon)}" y2="${Y(fd.lat)}" stroke="#5B6B78" stroke-dasharray="5 6"/>`;
    F.dts.filter(d => d.parent === fd.id).forEach(d => { s += `<line x1="${X(fd.lon)}" y1="${Y(fd.lat)}" x2="${X(d.lon)}" y2="${Y(d.lat)}" stroke="#5B6B78" stroke-dasharray="4 6"/>`; }); });
  F.sites.forEach(t => { s += `<circle data-pick="${t.id}" cx="${X(t.lon)}" cy="${Y(t.lat)}" r="9" fill="#fff" stroke="${C.asset[t.dt] || "#2E7DB7"}" stroke-width="2.5"/>`; });
  F.dts.forEach(d => { s += `<rect data-pick="${d.id}" x="${X(d.lon) - 28}" y="${Y(d.lat) - 10}" width="56" height="20" rx="4" fill="${F.col(d)}" stroke="#172B26"/><text x="${X(d.lon)}" y="${Y(d.lat) + 4}" font-size="10" text-anchor="middle">${d.id}</text>`; });
  F.feeders.forEach(d => { s += `<text data-pick="${d.id}" x="${X(d.lon)}" y="${Y(d.lat)}" font-size="11" font-weight="700" text-anchor="middle">${d.id}</text>`; });
  F.sub.forEach(d => { s += `<rect data-pick="${d.id}" x="${X(d.lon) - 16}" y="${Y(d.lat) - 14}" width="32" height="28" fill="#126B4F"/><text x="${X(d.lon)}" y="${Y(d.lat) + 4}" font-size="10" fill="#fff" text-anchor="middle">SS-A</text>`; });
  box.innerHTML = s + `<text x="10" y="470" font-size="10" fill="#68746F">Schematic: illustrative positions; dashed lines are connections, not routes (map library unavailable).</text></svg>`;
  $$("[data-pick]", box).forEach(n => n.onclick = () => onPick(n.dataset.pick));
}
function drillPanel(box, r){
  const id = R.sel.node, A = r.network.assets, b = R.sel.block, k = R.sel.series;
  const a = A.find(x => x.id === id), e = ent(r, id);
  const chainUp = []; let cur = e; while (cur){ chainUp.unshift(cur.id); cur = cur.parent ? ent(r, cur.parent) : null; }
  const crumbs = chainUp.filter(c => !["SLDC-UP"].includes(c)).map(c => `<a href="#" data-drill="${c}">${esc(c)}</a>`).join(" › ");
  let body = "", ser = null, thr = null;
  if (a && a.kind === "substation"){
    const fl = r.flexibility.by_feeder;
    body = `<h3>${esc(a.name)}</h3><div class="kv"><div>Aggregated demand at ${SS.HH[b]}</div><div>${kw(a.series[k][b])}</div><div>Peak unmanaged → coordinated</div><div>${kw(a.stats.unmanaged.peak_kw)} → ${kw(a.stats.planned.peak_kw)}</div>
      <div>Transformers connected</div><div>${a.transformers} (${Object.keys(r.flexibility.by_asset).join(", ")})</div><div>Firm (N-1) · rating</div><div>${fmt(a.firm_kw)} · ${fmt(a.limit_kw)} kW</div>
      <div>Evening flexibility (simulated)</div><div>${kwh(Object.values(fl).reduce((s, v) => s + v.evening_delivered_simulated_kwh, 0))}</div></div>
      <div class="small mt"><b>Feeders:</b> ${a.children.map(c => `<a href="#" data-drill="${c}">${c}</a>`).join(" · ")}</div>`;
    ser = a.series; thr = a.threshold_kw;
  } else if (a && a.kind === "feeder"){
    body = `<h3>${esc(a.name)}</h3><div class="kv"><div>Coincident load at ${SS.HH[b]}</div><div>${kw(a.series[k][b])} (${fmt(100 * a.series[k][b] / a.limit_kw, 0)} % of limit)</div>
      <div>Limit (constraint)</div><div>${kw(a.limit_kw)}</div><div>Peak unmanaged → coordinated</div><div>${kw(a.stats.unmanaged.peak_kw)} → ${kw(a.stats.planned.peak_kw)}</div>
      <div>Blocks above limit (coordinated)</div><div class="${a.stats.planned.blocks_above_limit ? "bad" : "ok"}">${a.stats.planned.blocks_above_limit}</div>
      <div>Demand response available (evening)</div><div>${kwh(a.demand_response.evening_scheduled_kwh)} · up to ${kw(a.demand_response.max_reduction_kw)}</div></div>
      <div class="small mt"><b>Transformers:</b> ${a.children.map(c => `<a href="#" data-drill="${c}">${c}</a>`).join(" · ")} · <a href="#" data-goto="fd">Feeder page →</a></div>`;
    ser = a.series; thr = a.limit_kw;
  } else if (a && a.kind === "transformer"){
    const v = r.virtual_battery[a.id], kids = r.hierarchy.entities.filter(x => x.parent === a.id || (ent(r, x.parent) || {}).parent === a.id).filter(x => ["site", "site_cluster", "consumer_connection"].includes(x.type));
    const p = v.participation;
    body = `<h3>${esc(a.name)}</h3><div class="kv"><div>Load at ${SS.HH[b]}</div><div>${kw(a.series[k][b])}</div><div>Unmanaged → coordinated peak</div><div>${kw(a.stats.unmanaged.peak_kw)} → ${kw(a.stats.planned.peak_kw)}</div>
      <div>Hot-spot max: unmanaged → coordinated</div><div>${fmt(a.thermal.unmanaged.max_hotspot_c, 0)} → ${fmt(a.thermal.planned.max_hotspot_c, 0)} °C</div>
      <div>Virtual battery: available now</div><div>${kw(v.series.approved[b])} approved · ${kw(v.series.scheduled[b])} scheduled</div>
      <div>Deferred energy at ${SS.HH[b]}</div><div>${kwh(v.series.deferred_kwh[b])}</div>
      ${p.enrolled_homes !== undefined ? `<div>Households enrolled / eligible</div><div>${fmt(p.enrolled_homes)} / ${fmt(p.eligible_homes)}${p.reference_home ? " + reference home" : ""}</div>` : `<div>Flexible devices approved</div><div>${p.approved_devices} / ${p.devices}</div>`}</div>
      <div class="small mt"><b>Connected:</b> ${kids.filter(x => x.type !== "consumer_connection").map(c => `<a href="#" data-drill="${c.id}">${esc(c.name)}</a>`).join(" · ") || "—"}</div>
      <div class="small mt"><a href="#" data-goto="dt">Transformer page and virtual battery →</a></div>`;
    ser = a.series; thr = a.threshold_kw;
  } else if (e && (e.type === "site" || e.type === "site_cluster")){
    let p = e; while (p && !p.type.endsWith("transformer")) p = ent(r, p.parent);
    const t = asset(r, p.id), v = r.virtual_battery[p.id];
    if (e.site){
      const P = r.sites[e.site];
      body = `<h3>${esc(e.name)}</h3><div class="kv"><div>Connected at</div><div>${p.id} → ${t.parent}</div><div>Installed solar</div><div>${fmt(P.site.pv.dc_kwp)} kWp · inverter ${fmt(P.site.pv.ac_kw)} kW · tilt ${P.site.pv.tilt}°</div>
        <div>Plan saving / day</div><div>${rs(P.financial.expected_saving_rs)}</div><div>Weather</div><div class="small">${esc(P.weather.label)}</div></div>
        <div id="xSite" class="small mt"><span class="spinner"></span> loading the site's forecast and recommendations…</div>
        <p class="mt"><button class="primary" data-plan="${e.site}">Open Tomorrow's Energy Plan</button></p>`;
      SS.api(`/api/v3/tomorrow/${e.site}`, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(r.inputs.sites[e.site])}).then(pl => {
        const x = $("#xSite", box); if (!x) return;
        x.innerHTML = `<div class="kv"><div>Solar tomorrow (P10–P50–P90)</div><div>${kwh(pl.solar.kwh.q10)} – ${kwh(pl.solar.kwh.q50)} – ${kwh(pl.solar.kwh.q90)}</div><div>Demand forecast</div><div>${kwh(pl.demand.kwh)}</div></div>
          <div class="mt"><b>Flexible assets:</b> ${pl.plan_devices.map(d => esc(d.name)).join(", ")}</div>
          <div class="mt"><b>Recommendations:</b><ul class="tight">${pl.recommendations.slice(0, 4).map(q => `<li>${esc(q.action)} ${esc(q.device)}: ${esc(q.window)}</li>`).join("") || "<li>no change recommended</li>"}</ul></div>`; }).catch(err => { const x = $("#xSite", box); if (x) x.innerHTML = `<span class="bad">${esc(err.message)}</span>`; });
    } else {
      const homes = ((r.discom || {}).connected_customers || {})[p.id] || [];
      body = `<h3>${esc(e.name)}</h3><div class="kv"><div>Transformer</div><div>${p.id}</div><div>Households enrolled / eligible</div><div>${fmt(v.participation.enrolled_homes)} / ${fmt(v.participation.eligible_homes)}</div>
        <div>Energy shifted on this transformer</div><div>${kwh(v.energy_shifted_kwh)}</div></div>
        <p class="small mt">Per home, only modelled devices (AC, pump, EV) are shown; whole-house load and PV stay internal (base profiles come from real meters).</p>
        <div class="scroll"><table class="small"><tr><th>Home</th><th>Devices moved</th><th class="n">Evening kWh moved</th><th class="n">Bill ₹/day</th></tr>${homes.slice(0, 12).map(h => `<tr><td>${p.id}-${h.home}</td><td>${h.devices.filter(d => d.dispatched).map(d => d.kind).join(", ") || "—"}</td><td class="n">${fmt(h.evening_kwh_moved, 2)}</td><td class="n ${h.bill_change_rs > 0.01 ? "bad" : ""}">${sgn(h.bill_change_rs, 2)}</td></tr>`).join("")}</table></div>
        <p class="small"><a href="#" data-goto="dt">All enrolled households and decisions →</a></p>`;
    }
    ser = t.series; thr = t.threshold_kw;
    R.sel.dt = p.id;
  } else body = `<p class="muted">Click an asset or site on the map.</p>`;
  box.innerHTML = `<div class="crumbs small">${crumbs}</div>${body}${ser ? `<div class="chart short mt"><canvas id="xNode"></canvas></div>` : ""}`;
  $$("[data-drill]", box).forEach(x => x.onclick = ev => { ev.preventDefault(); R.sel.node = x.dataset.drill; drillPanel(box, r); });
  $$("[data-plan]", box).forEach(x => x.onclick = () => openSite(x.dataset.plan));
  $$("[data-goto]", box).forEach(x => x.onclick = ev => { ev.preventDefault(); if (x.dataset.goto === "dt"){ if (a) R.sel.dt = a.id; SS.go("ops", "transformer"); } else { R.sel.feeder = a.id; SS.go("ops", "feeder"); } });
  if (ser) SS.chart("xNode", lineCfg([{label:"Unmanaged", data:ser.unmanaged, borderColor:C.un, borderDash:[4,3], borderWidth:1.5},
    {label:"Coordinated", data:ser.planned, borderColor:C.pl}, {label:"Threshold / limit", data:flat(thr), borderColor:C.thr, borderWidth:1}], "kW",
    {plugins:{legend:{position:"bottom"}, ssCursor:{block:b}}}));
}

/* ---------------------------------------------------------------------------- Transformer + virtual battery */
SS.pages["ops-transformer"] = page(async (el, r) => {
  const dts = r.network.assets.filter(a => a.kind === "transformer"); const a = asset(r, R.sel.dt) || dts[0];
  const v = r.virtual_battery[a.id], s = v.series, b = R.sel.vbBlock, res = a.dt_kind === "residential";
  const homes = res ? (((r.discom || {}).connected_customers || {})[a.id] || []) : [];
  const dec = r.inputs.network.decisions || [];
  el.innerHTML = `<div class="pagehead"><h2>Transformer</h2><p class="muted">Each transformer as a neighbourhood virtual battery: how much of its connected demand is flexible, approved and scheduled in each 15-minute interval, what that does to loading and hot-spot temperature, and the energy that has to be recovered afterwards.</p></div>
    <div class="casebar">${dts.map(d => `<button class="btn ${d.id === a.id ? "on" : ""}" data-dt="${d.id}">${esc(NAME[d.id] || d.id)}</button>`).join("")}</div>
    <div class="metrics">
      ${SS.metric({l:"Rating", b:`${fmt(a.rating_kva)} kVA`, note:`pf ${a.pf} → ${fmt(a.limit_kw)} kW · threshold ${fmt(a.threshold_pct)} % = ${fmt(a.threshold_kw)} kW · ${esc(a.ownership)}-owned`})}
      ${SS.metric({l:"Peak (coincident): baseline → coordinated", b:v.baseline_peak_kw, a:v.coordinated_peak_kw, unit:"kW", note:`${v.peak_reduction_pct === null ? "—" : fmt(v.peak_reduction_pct, 1)} % lower`})}
      ${SS.metric({l:"Evening peak 18–23 h", b:v.evening_peak_baseline_kw, a:v.evening_peak_coordinated_kw, unit:"kW", note:`${v.evening_peak_reduction_pct === null ? "—" : fmt(v.evening_peak_reduction_pct, 1)} % lower (design target ${fmt(v.design_target_pct, 0)} %, not a guarantee)`})}
      ${SS.metric({l:"Blocks above threshold", b:a.stats.unmanaged.blocks_above_threshold, a:a.stats.planned.blocks_above_threshold, cls:a.stats.planned.blocks_above_threshold ? "neg" : ""})}
      ${SS.metric({l:"Hot-spot max (IEC 60076-7)", b:a.thermal.unmanaged.max_hotspot_c, a:a.thermal.planned.max_hotspot_c, unit:"°C", note:`loss of life ${fmt(a.thermal.unmanaged.loss_of_life_h, 2)} → ${fmt(a.thermal.planned.loss_of_life_h, 2)} h/day`})}
      ${SS.metric({l:"Minimum headroom (coordinated)", b:v.min_headroom_kw, unit:"kW", note:`at ${v.min_headroom_at}`, cls:v.min_headroom_kw < 0 ? "neg" : ""})}
    </div>
    <div class="panel mt vbpanel"><h3>Virtual battery · ${a.id} <span class="r">${tag("sim")}</span></h3>
      <div class="note mb">${esc(v.note)}</div>
      <div class="vbgrid">
        ${SS.metric({l:"Available flexible power (max)", b:v.available_power_kw_max, unit:"kW", note:"approved flexible equipment running"})}
        ${SS.metric({l:"Approved flexible energy, evening", b:v.approved_energy_kwh_evening, unit:"kWh"})}
        ${SS.metric({l:"Scheduled (moved by the plan)", b:v.scheduled_kwh, unit:"kWh"})}
        ${SS.metric({l:"Delivered (simulated)", b:v.delivered_simulated_kwh, unit:"kWh", note:"measured: not available · verified: not available"})}
        ${SS.metric({l:"Deferred energy awaiting recovery (max)", b:v.max_deferred_kwh, unit:"kWh", note:`at ${v.max_deferred_at}; obligation ${kwh(v.recovery_obligation_kwh)}`})}
        ${SS.metric({l:"End-of-day balance", b:v.end_of_day_balance_kwh, unit:"kWh", note:esc(v.end_of_day_meaning)})}
        ${SS.metric({l:"Rebound (outside solar hours)", b:v.rebound_kwh, unit:"kWh", note:`rebound peak ${kw(v.rebound_peak_kw)}`, cls:v.rebound_risk === "high" ? "neg" : ""})}
        ${SS.metric({l:"Rebound risk", b:v.rebound_risk, note:`vs threshold ${fmt(v.threshold_kw)} kW`, cls:v.rebound_risk === "high" ? "neg" : ""})}
      </div>
      <div class="vbnow"><label>At <input type="range" id="vbB" min="0" max="95" value="${b}"> <b id="vbBl">${SS.HH[b]}</b></label>
        <span id="vbNow"></span></div>
      <p class="small"><b>Recovery window:</b> ${esc(v.recovery_window.slice(0, 6).join(", ") || "none")}${v.recovery_window.length > 6 ? " …" : ""} · <b>Solar-hour consumption added:</b> ${kwh(v.solar_hour_increase_kwh)} · <b>Evening reduction:</b> ${kwh(v.evening_reduction_kwh)}</p>
      <div class="grid g2"><div><div class="chart"><canvas id="vbCat"></canvas></div><p class="tiny muted">Stacked: essential + flexible demand (gross, before PV). Lines: technically available, approved and scheduled flexibility. Per 15 minutes.</p></div>
        <div><div class="chart"><canvas id="vbDef"></canvas></div><p class="tiny muted">Deferred-energy balance (kWh, + deferred / − brought forward) and the coordinated minus unmanaged load (kW). Recovery shows as the balance falling back.</p></div></div>
      <h4 class="mt">Constraints</h4><ul class="tight small">${v.constraints.map(c => `<li><b>${esc(c.kind)}</b>: ${esc(c.detail)}${c.binding === true ? ` <span class="bad">— binding</span>` : c.binding === false ? ` <span class="ok">— respected</span>` : ""}</li>`).join("")}</ul></div>
    <div class="grid g2 mt">
      <div class="panel"><h3>Loading <span class="r">${tag(a.id.startsWith("DT-") ? "mod" : "scn")}</span></h3><div class="chart"><canvas id="trC"></canvas></div>
        <p class="small">${esc(a.basis)}. ${a.id === "DT-01" ? "Includes the reference home of Tomorrow's Energy Plan as a connected household." : ""}</p></div>
      <div class="panel"><h3>Hot-spot temperature <span class="r">${tag("scn")}</span></h3><div class="chart"><canvas id="trH"></canvas></div><p class="tiny muted">${esc(a.thermal.method)}.</p></div>
    </div>
    ${res && homes.length ? `<div class="panel mt"><h3>Connected households (enrolled) <span class="r small muted">${fmt(v.participation.enrolled_homes)} of ${fmt(v.participation.eligible_homes)} eligible${v.participation.reference_home ? " + reference home" : ""}</span></h3>
      <p class="small muted">Modelled devices only; whole-house load and PV stay internal. A customer's decision is applied in the next run: declining or not answering keeps the device on its normal schedule.</p>
      <div class="scroll"><table class="small"><tr><th>Home</th><th>Device</th><th>Normal</th><th>Coordinated</th><th class="n">Evening kWh moved</th><th class="n">Bill ₹/day</th><th>Decision</th></tr>
      ${homes.flatMap(h => h.devices.filter(d => d.enrolled).map((d, i) => { const cur = dec.find(x => x.dt === a.id && x.home === h.home && x.kind === d.kind);
        return `<tr><td>${i ? "" : `<b>${a.id}-${h.home}</b>`}</td><td>${d.kind}${d.dispatched ? "" : ` <span class="tiny muted">(not moved)</span>`}</td><td class="tiny">${esc(d.habitual_windows.slice(0, 3).join(", "))}</td><td class="tiny">${esc(d.run_windows.slice(0, 3).join(", "))}</td>
          <td class="n">${fmt(d.evening_kwh_moved, 2)}</td><td class="n ${d.bill_change_rs > 0.01 ? "bad" : ""}">${sgn(d.bill_change_rs, 2)}</td>
          <td><select data-dec="${h.home}:${d.kind}" data-moved="${d.dispatched ? 1 : 0}"><option value="">as enrolled</option>${["accept","decline","no_response"].map(o => `<option ${cur && cur.decision === o ? "selected" : ""}>${o}</option>`).join("")}</select></td></tr>`; })).join("")}</table></div>
      <p class="mt"><button class="primary" id="decGo">Apply decisions and re-coordinate</button> <span class="small" id="decMsg"></span></p></div>` : ""}
    <div class="panel mt"><h3>All transformers</h3>${assetsTable(r, ["transformer"])}</div>`;
  $$("[data-dt]", el).forEach(x => x.onclick = () => { R.sel.dt = x.dataset.dt; SS.render(); }); bindNodes(el);
  const now = () => { const q = R.sel.vbBlock; $("#vbBl", el).textContent = SS.HH[q];
    $("#vbNow", el).innerHTML = `available ${kw(s.approved[q])} · scheduled ${kw(s.scheduled[q])} · delivered (sim.) ${kw(s.delivered_simulated[q])} · remaining ${kw(s.remaining[q])} · deferred ${kwh(s.deferred_kwh[q])} · headroom ${kw(s.headroom_kw[q])} · loading ${fmt(s.loading_pct[q], 0)} %`; };
  $("#vbB", el).oninput = e => { R.sel.vbBlock = +e.target.value; now(); }; now();
  const dg = $("#decGo", el); if (dg) dg.onclick = async () => { dg.disabled = true; $("#decMsg", el).innerHTML = `<span class="spinner"></span> re-coordinating the neighbourhood…`;
    const keep = dec.filter(x => x.dt !== a.id);
    $$("[data-dec]", el).forEach(sl => { if (sl.value){ const [h, k] = sl.dataset.dec.split(":"); keep.push({dt:a.id, home:+h, kind:k, decision:sl.value}); } });
    try { await SS.postRun({sites:r.inputs.sites, network:Object.assign({}, r.inputs.network, {decisions:keep}), econ:r.inputs.econ}); SS.render(); }
    catch(e){ $("#decMsg", el).innerHTML = `<span class="bad">${esc(e.message)}</span>`; dg.disabled = false; } };
  SS.chart("vbCat", {type:"line", data:{labels:SS.HH, datasets:[
    {label:"Essential demand", data:s.essential, borderColor:"#9AA6A0", backgroundColor:"rgba(154,166,160,.35)", fill:"origin", pointRadius:0, borderWidth:1},
    {label:"Flexible demand", data:s.essential.map((x, i) => x + s.flexible[i]), borderColor:"#8CC5A0", backgroundColor:"rgba(140,197,160,.35)", fill:"-1", pointRadius:0, borderWidth:1},
    {label:"Technically available", data:s.technical, borderColor:C.un, pointRadius:0, borderWidth:1.2, borderDash:[3,3], fill:false},
    {label:"Customer approved", data:s.approved, borderColor:C.pl, pointRadius:0, borderWidth:1.6, fill:false},
    {label:"Scheduled reduction", data:s.scheduled, borderColor:C.thr, pointRadius:0, borderWidth:2, fill:false}]},
    options:SS.lineOpts("kW", {plugins:{legend:{position:"bottom"}, ssBands:bands()}})});
  SS.chart("vbDef", {type:"bar", data:{labels:SS.HH, datasets:[
    {type:"line", label:"Deferred energy balance (kWh)", data:s.deferred_kwh, borderColor:C.st, borderWidth:2, pointRadius:0, yAxisID:"y1"},
    {label:"Coordinated − unmanaged (kW)", data:s.coordinated.map((x, i) => x - s.unmanaged[i]), backgroundColor:s.coordinated.map((x, i) => x - s.unmanaged[i] < 0 ? "rgba(18,107,79,.6)" : "rgba(229,138,43,.6)")}]},
    options:SS.lineOpts("kW", {scales:{x:{ticks:{maxTicksLimit:12}, grid:{display:false}}, y:{title:{display:true, text:"kW"}}, y1:{position:"right", title:{display:true, text:"kWh"}, grid:{display:false}}}, plugins:{legend:{position:"bottom"}, ssBands:bands()}})});
  SS.chart("trC", lineCfg([{label:"Unmanaged", data:a.series.unmanaged, borderColor:C.un, borderDash:[4,3]}, {label:"Coordinated (P50)", data:a.series.planned, borderColor:C.pl},
    {label:"Simulated realisation", data:a.series.realised, borderColor:C.re, borderWidth:1.2}, {label:"Stress day", data:a.series.stress, borderColor:C.st, borderWidth:1, borderDash:[2,2]},
    {label:`Threshold (${fmt(a.threshold_pct)} %)`, data:flat(a.threshold_kw), borderColor:C.thr, borderWidth:1}, {label:"Rating (kW at pf)", data:flat(a.limit_kw), borderColor:C.lim, borderWidth:1}], "kW"));
  SS.chart("trH", lineCfg([{label:"Unmanaged", data:a.thermal.hotspot_unmanaged_c, borderColor:C.un, borderDash:[4,3]}, {label:"Coordinated", data:a.thermal.hotspot_planned_c, borderColor:C.pl},
    {label:"98 °C (ageing reference)", data:flat(98), borderColor:C.lim, borderWidth:1}], "°C"));
});

/* ---------------------------------------------------------------------------- Feeder */
SS.pages["ops-feeder"] = page(async (el, r) => {
  const fds = r.network.assets.filter(a => a.kind === "feeder"); const f = asset(r, R.sel.feeder) || fds[0];
  const kids = f.children.map(id => asset(r, id)), nb = f.id === "FDR-01" ? r.virtual_battery["FDR-01"] : null;
  el.innerHTML = `<div class="pagehead"><h2>Feeder</h2><p class="muted">Each 11 kV feeder as the coincident sum of its transformers (active power, per 15 minutes — reductions in different intervals are never added together): what each contributes, against the feeder's limit.</p></div>
    <div class="casebar">${fds.map(d => `<button class="btn ${d.id === f.id ? "on" : ""}" data-fd="${d.id}">${esc(d.name)}</button>`).join("")}</div>
    <div class="metrics">
      ${SS.metric({l:"Limit", b:f.limit_kw, unit:"kW", note:esc(f.basis)})}
      ${SS.metric({l:"Peak: unmanaged → coordinated", b:f.stats.unmanaged.peak_kw, a:f.stats.planned.peak_kw, unit:"kW"})}
      ${SS.metric({l:"Blocks above limit", b:f.stats.unmanaged.blocks_above_limit, a:f.stats.planned.blocks_above_limit, cls:f.stats.planned.blocks_above_limit ? "neg" : "", note:f.stats.planned.blocks_above_limit ? `${kwh(f.stats.planned.overload_kwh)} still above the limit: flexibility is insufficient here` : "constraint met"})}
      ${SS.metric({l:"Demand response available (evening)", b:f.demand_response.evening_scheduled_kwh, unit:"kWh", note:`up to ${kw(f.demand_response.max_reduction_kw)}`})}
      ${nb ? SS.metric({l:"Neighbourhood evening peak", b:nb.evening_peak_baseline_kw, a:nb.evening_peak_coordinated_kw, unit:"kW", note:`${fmt(nb.evening_peak_reduction_pct, 1)} % lower vs ${fmt(nb.design_target_pct, 0)} % design target`}) : ""}
    </div>
    <div class="panel mt"><h3>${esc(f.name)} <span class="r">${tag("scn")}</span></h3><div class="chart tall"><canvas id="fdC"></canvas></div>
      <p class="small">${esc(f.coverage)}. ${esc(f.losses)}.</p></div>
    ${nb ? `<div class="panel mt"><h3>Neighbourhood virtual battery (all transformers on FDR-01)</h3><div class="metrics">
      ${SS.metric({l:"Energy shifted", b:nb.energy_shifted_kwh, unit:"kWh"})}${SS.metric({l:"Deferred energy to recover", b:nb.recovery_obligation_kwh, unit:"kWh", note:`max at ${nb.max_deferred_at}`})}
      ${SS.metric({l:"Rebound", b:nb.rebound_kwh, unit:"kWh", note:`risk ${nb.rebound_risk}`})}${SS.metric({l:"Solar-hour consumption added", b:nb.solar_hour_increase_kwh, unit:"kWh"})}</div></div>` : ""}
    <div class="panel mt"><h3>Transformers on ${f.id}</h3>${assetsTable(r, null, kids)}</div>`;
  $$("[data-fd]", el).forEach(x => x.onclick = () => { R.sel.feeder = x.dataset.fd; SS.render(); }); bindNodes(el);
  let cum = Array(96).fill(0);
  const sets = kids.map((k, i) => { cum = cum.map((c, j) => c + k.series.planned[j]); return {label:`${k.id} (coordinated)`, data:cum.slice(), borderColor:C.asset[k.id], backgroundColor:C.asset[k.id] + "55", fill:i ? "-1" : "origin", pointRadius:0, borderWidth:1}; });
  SS.chart("fdC", lineCfg(sets.concat([{label:"Feeder unmanaged", data:f.series.unmanaged, borderColor:"#172B26", borderDash:[4,3], borderWidth:1.5},
    {label:"Limit", data:flat(f.limit_kw), borderColor:C.lim, borderWidth:1}]), "kW"));
});

/* ---------------------------------------------------------------------------- DISCOM */
SS.pages["ops-discom"] = page(async (el, r) => {
  const d = r.discom, e = r.economics.cases[r.economics.active_case].discom, be = e.break_even_participation, ss = asset(r, "SS-A");
  const bs = d.bill_saving_rs, cl = bs.cluster_homes;
  el.innerHTML = `<div class="pagehead"><h2>DISCOM operations</h2><p class="muted">Where the network is under stress tomorrow, what flexibility exists at each location, who has agreed to take part, what the coordinated plan does to loading, where flexibility is not enough, and what the programme costs and returns — all from run <code>${r.run_id}</code>.</p></div>
    ${provenanceNote(r)}
    <div class="dsec"><h3>1 · Network overview</h3><div class="metrics">
      ${SS.metric({l:"Substation · feeders · transformers", b:`${d.overview.substation} · ${d.overview.feeders} · ${d.overview.transformers}`, note:`${fmt(d.overview.households)} households connected`})}
      ${SS.metric({l:"Substation peak: unmanaged → coordinated → simulated", b:`${fmt(d.overview.peak_unmanaged_kw)} → ${fmt(d.overview.peak_planned_kw)} → ${fmt(d.overview.peak_realised_kw)} kW`})}
      ${SS.metric({l:"Where flexibility is insufficient", b:d.insufficient.length ? d.insufficient.map(x => x.asset).join(", ") : "nowhere", cls:d.insufficient.length ? "neg" : "", note:d.insufficient.length ? `${kwh(d.insufficient.reduce((s, x) => s + x.overload_kwh, 0))} above limits after coordination — reinforcement or more participation may be required` : "every limit met after coordination"})}</div></div>
    <div class="grid dgrid mt">
      <div class="panel"><h3>2 · Transformer risk ranking</h3><div class="scroll"><table><tr><th>#</th><th>Asset</th><th class="n">Peak loading</th><th class="n">Hot-spot</th><th class="n">Blocks > threshold</th><th>Risk</th></tr>
        ${d.risk_ranking.map((x, i) => `<tr><td>${i + 1}</td><td><a href="#" data-node="${x.asset}"><b>${x.asset}</b></a><div class="tiny muted">${x.kind}</div></td><td class="n">${fmt(x.peak_unmanaged_pct, 0)} → ${fmt(x.peak_planned_pct, 0)} %</td>
          <td class="n">${fmt(x.hotspot_unmanaged_c, 0)} → ${fmt(x.hotspot_planned_c, 0)} °C</td><td class="n">${x.blocks_above_threshold[0]} → ${x.blocks_above_threshold[1]}</td><td><span class="risk ${x.band}">${x.band} ${fmt(x.score, 0)}</span></td></tr>`).join("")}</table></div>
        <p class="tiny muted">${esc(d.risk_basis || "")}. Scored on the unmanaged day.</p></div>
      <div class="panel"><h3>3 · Feeder loading</h3>${assetsTable(r, ["feeder", "substation"])}</div>
      <div class="panel"><h3>4 · Demand forecast for tomorrow (substation)</h3><div class="chart"><canvas id="dsF"></canvas></div><p class="tiny muted">P50 plan with the stress day (high demand, low solar) as the upper case.</p></div>
      <div class="panel"><h3>5 · Solar visibility</h3><div class="chart"><canvas id="dsS"></canvas></div><p class="tiny muted">Rooftop PV by connection point (P50, pvlib), behind the meter; the DISCOM sees it only as reduced import.</p></div>
      <div class="panel"><h3>6 · Flexibility by transformer</h3><div class="scroll"><table><tr><th>Transformer</th><th class="n">Approved kWh</th><th class="n">Scheduled kWh</th><th class="n">Delivered (sim.) kWh</th><th class="n">Peak reduction</th></tr>
        ${Object.entries(d.flexibility_by_transformer).map(([t, x]) => `<tr><td><a href="#" data-node="${t}">${t}</a></td><td class="n">${fmt(x.approved_kwh, 1)}</td><td class="n">${fmt(x.scheduled_kwh, 1)}</td><td class="n">${fmt(x.delivered_simulated_kwh, 1)}</td><td class="n">${kw(x.peak_reduction_kw)}</td></tr>`).join("")}</table></div></div>
      <div class="panel"><h3>7 · Participation by customer category</h3><div class="scroll"><table><tr><th>Category</th><th>Connection</th><th class="n">Enrolled / eligible</th><th>Devices (enrolled of eligible)</th></tr>
        ${d.participation.map(p => `<tr><td>${esc(p.category)}</td><td>${p.asset}</td><td class="n">${fmt(p.enrolled)} / ${fmt(p.eligible)} ${esc(p.unit)}${p.reference_home ? " + reference home" : ""}</td>
          <td class="small">${p.devices ? Object.entries(p.devices).map(([k, v]) => `${k} ${v.enrolled}/${v.eligible}`).join(" · ") : "—"}</td></tr>`).join("")}</table></div>
        <p class="tiny muted">Enrolment follows the run's participation setting (seeded order) and individual decisions; an unanswered recommendation is never counted.</p></div>
      <div class="panel"><h3>8 · Coordinated operating plan</h3><div class="scroll"><table><tr><th>Connection</th><th>Load reduced</th><th>Load moved to</th><th class="n">Evening kWh</th></tr>
        ${d.operating_plan.map(p => `<tr><td>${p.asset}</td><td class="tiny">${esc(p.reduce_windows.join(", ") || "—")}</td><td class="tiny">${esc(p.absorb_windows.join(", ") || "—")}</td><td class="n">${fmt(p.evening_kwh, 1)}</td></tr>`).join("")}</table></div></div>
      <div class="panel"><h3>9 · Measurement and verification <span class="r">${tag("sim")}</span></h3><div class="scroll"><table class="small"><tr><th>Asset</th><th class="n">Baseline evening kWh</th><th class="n">Simulated meter</th><th class="n">Delivered (sim.)</th><th>Measured</th><th>Verified</th></tr>
        ${r.mv.rows.map(m => `<tr><td>${m.asset}</td><td class="n">${fmt(m.baseline_evening_kwh, 0)}</td><td class="n">${fmt(m.simulated_metered_evening_kwh, 0)}</td><td class="n">${fmt(m.delivered_simulated_kwh, 1)}</td><td class="muted">not available</td><td class="muted">not available</td></tr>`).join("")}</table></div>
        <p class="tiny muted">${esc(r.mv.method)} Deployable baselines: ${esc(r.mv.deployable_baselines.join("; "))}.</p></div>
      <div class="panel"><h3>10 · Programme economics (${CASE_NAME[r.economics.active_case]})</h3><div class="kv">
        <div>Avoided energy procurement</div><div>${money(e.benefits.avoided_energy_procurement_rs)}</div>
        <div>Losses · peak capacity · deferral</div><div class="small">${money(e.benefits.losses_rs)} · ${money(e.benefits.peak_capacity_rs)} · ${money(e.benefits.deferral_pv_rs)}</div>
        <div>Lost retail revenue (customers' savings)</div><div>${money(-e.costs.lost_retail_revenue_rs)}</div><div>Incentives paid</div><div>${money(-e.costs.incentives_rs)}</div>
        <div>Platform and performance fees</div><div>${money(-e.costs.platform_and_performance_fees_rs)}</div><div>Administration · M&amp;V</div><div>${money(-e.costs.administration_rs - e.costs.operation_mv_rs)}</div>
        <div><b>Annual net</b></div><div><b>${money(e.annual_net_rs)}</b></div><div>NPV · payback</div><div>${money(e.npv_rs)} · ${yrs(e.payback_years)}</div>
        <div>Cost per delivered kWh (sim.)</div><div>${e.cost_per_delivered_kwh_rs === null ? "—" : "₹" + fmt(e.cost_per_delivered_kwh_rs, 2)}</div>
        <div>Break-even participation</div><div class="${be.status !== "OK" ? "bad" : ""} small">${be.status === "OK" ? `${fmt(be.households, 0)} homes (${fmt(be.pct_of_eligible, 0)} %)` : esc(be.note || be.reason)}</div></div>
        ${cl ? `<p class="small">Enrolled households: ${cl.n}; bill change per day median ${sgn(-cl.median, 2)} ₹ (range ${sgn(-cl.max, 2)} to ${sgn(-cl.min, 2)}); ${fmt(100 * cl.share_better_off, 0)} % pay less, ${fmt(100 * cl.share_worse_off, 0)} % pay more.</p>` : ""}
        <p class="small"><a href="#impact/stakeholders">All stakeholders, cash flows, break-even and the value-flow ledger →</a></p></div>
    </div>`;
  bindNodes(el);
  SS.chart("dsF", lineCfg([{label:"Unmanaged", data:ss.series.unmanaged, borderColor:C.un, borderDash:[4,3]}, {label:"Coordinated (P50)", data:ss.series.planned, borderColor:C.pl},
    {label:"Stress day", data:ss.series.stress, borderColor:C.st, borderWidth:1, borderDash:[2,2]}, {label:"Firm (N-1)", data:flat(ss.threshold_kw), borderColor:C.lim, borderWidth:1}], "kW"));
  const pv = r.sldc.renewables.solar_kw;
  SS.chart("dsS", lineCfg([{label:"Area solar P90", data:pv.q90, borderColor:"rgba(0,0,0,0)", backgroundColor:C.band, fill:"+1"}, {label:"P10", data:pv.q10, borderColor:"rgba(0,0,0,0)"},
    {label:"Area solar P50", data:pv.q50, borderColor:C.sun}], "kW", {plugins:{legend:{position:"bottom", labels:{filter:i => i.text !== "P10"}}, ssBands:bands()}}));
});
const congestion = c => c.length ? `<table><tr><th>Asset</th><th>Series</th><th class="n">Blocks above threshold</th><th class="n">Max over threshold</th></tr>${c.map(x => `<tr><td>${esc(x.asset)}</td><td>${esc(R.run.network.series_keys[x.series])}</td><td class="n">${x.blocks}</td><td class="n bad">${kw(x.max_over_kw)}</td></tr>`).join("")}</table>` : `<p class="small ok">No asset above its threshold in any series.</p>`;

/* ---------------------------------------------------------------------------- SLDC */
const sldcPage = page(async (el, r) => {
  const S = r.sldc, D = S.demand, RE = S.renewables, F = S.flexibility, Y = S.system;
  const win = ws => ws.length ? ws.map(w => esc(typeof w === "string" ? w : w.label)).join(", ") : "none";
  el.innerHTML = `<div class="pagehead"><h2>SLDC — aggregated distribution flexibility</h2><p class="muted">What the system operator would receive from the distribution level: authorised, aggregated information on demand, renewable conditions and available flexibility for the demonstration area — by DISCOM, feeder group, area, time and resource category. Built from the same run as the Operations pages.</p></div>
    <div class="note warn mb"><b>Status.</b> ${esc(S.status)} <br><b>Flow:</b> ${esc(S.sender)} → ${esc(S.recipient)} · ${esc(S.authorised)}. ${tag("mock")}</div>
    <h3 class="sec">System demand</h3><div class="metrics">
      ${SS.metric({l:"Demand forecast peak", b:D.peak_forecast_kw, unit:"kW", note:`at ${D.peak_forecast_at} · unmanaged ${fmt(D.peak_unmanaged_kw)} kW`})}
      ${SS.metric({l:"Actual demand", b:"not available", note:esc(D.actual_note)})}
      ${SS.metric({l:"Simulated demand peak", b:D.peak_simulated_kw, unit:"kW", note:"delivery factor applied"})}
      ${SS.metric({l:"Max 1-hour up-ramp", b:D.ramps.forecast.max_up_1h_kw, unit:"kW", note:`at ${D.ramps.forecast.max_up_1h_at} · unmanaged ${fmt(D.ramps.unmanaged.max_up_1h_kw)} kW`})}
      ${SS.metric({l:"Forecast error (simulated)", b:D.forecast_error.mae_kw, unit:"kW MAE", note:`max ${fmt(D.forecast_error.max_abs_kw)} kW`})}</div>
    <div class="grid g2 mt"><div class="panel"><h3>Demand of the area <span class="r">${tag("scn")}</span></h3><div class="chart"><canvas id="sdD"></canvas></div><p class="tiny muted">${esc(D.forecast_error.basis)}.</p></div>
      <div class="panel"><h3>Renewable energy <span class="r">${tag("mod")}</span></h3><div class="chart"><canvas id="sdS"></canvas></div>
        <div class="kv small"><div>Solar forecast (P10–P50–P90)</div><div>${fmt(RE.solar_mwh.q10, 1)} – ${fmt(RE.solar_mwh.q50, 1)} – ${fmt(RE.solar_mwh.q90, 1)} MWh</div><div>Wind forecast</div><div class="muted">${esc(RE.wind_note)}</div>
          <div>Renewable-rich periods (solar ≥ 10 % of demand)</div><div>${win(RE.renewable_rich)}</div><div>Forecast renewable surplus (local export)</div><div>${win(RE.local_surplus)}</div>
          <div>Market surplus proxy (low DAM price)</div><div>${win(RE.market_surplus_windows)}</div><div>Demand moved into solar hours</div><div>${kwh(RE.shifting_opportunity_kwh)}</div></div></div></div>
    <h3 class="sec mt">Aggregated demand flexibility</h3>
    <div class="panel">${funnelTable(r)}</div>
    <div class="grid g2 mt">
      <div class="panel"><h3>By resource category (delivered, simulated)</h3><div class="chart"><canvas id="sdC"></canvas></div>
        <table class="small"><tr><th>Category</th><th class="n">Evening kWh</th></tr>${Object.entries(F.by_category).map(([k, v]) => `<tr><td>${esc(k)}</td><td class="n">${fmt(v.evening_kwh, 1)}</td></tr>`).join("")}</table></div>
      <div class="panel"><h3>By DISCOM, feeder group and area</h3><table><tr><th>Grouping</th><th class="n">Scheduled kWh</th><th class="n">Delivered (sim.) kWh</th></tr>
        <tr><td><b>DISCOM-DEMO</b></td><td class="n">${fmt(F.funnel.find(x => x.key === "scheduled").kwh, 0)}</td><td class="n">${fmt(F.by_discom["DISCOM-DEMO"], 0)}</td></tr>
        ${Object.entries(F.by_area).map(([k, v]) => `<tr><td>${esc(k)}</td><td class="n">${fmt(v.evening_scheduled_kwh, 1)}</td><td class="n">${fmt(v.evening_delivered_simulated_kwh, 1)}</td></tr>`).join("")}</table>
        <div class="chart short mt"><canvas id="sdG"></canvas></div><p class="tiny muted">By feeder group over time (delivered, simulated, kW).</p></div></div>
    <h3 class="sec mt">System-level relevance</h3><div class="metrics">
      ${SS.metric({l:"Evening peak-management potential", b:Y.evening_peak_management_kw, unit:"kW", note:`${fmt(Y.evening_peak_management_pct, 1)} % of the area's evening peak (${fmt(Y.evening_peak_unmanaged_kw)} → ${fmt(Y.evening_peak_forecast_kw)} kW)`})}
      ${SS.metric({l:"Solar-rich daytime consumption added", b:Y.solar_hour_absorption_kwh, unit:"kWh"})}
      ${SS.metric({l:"Aggregate flexibility (evening, delivered sim.)", b:F.funnel.find(x => x.key === "delivered_simulated").kwh, unit:"kWh", note:"verified: not available"})}
      ${SS.metric({l:"Constraints limiting demand response", b:Y.limiting_constraints.length ? Y.limiting_constraints.map(x => x.asset).join(", ") : "none", cls:Y.limiting_constraints.length ? "neg" : ""})}</div>
    <div class="grid g2 mt"><div class="panel"><h3>Potential balancing support (indicative)</h3><div class="chart"><canvas id="sdB"></canvas></div><p class="tiny muted">${esc(S.balancing.note)}</p></div>
      <div class="panel"><h3>Demand-response opportunities and constraints</h3>${S.dr_opportunities.windows.length ? `<table><tr><th>Window</th><th class="n">Mean IEX price ₹/kWh</th><th class="n">Delivered (sim.) kWh</th></tr>${S.dr_opportunities.windows.map(w => `<tr><td>${esc(w.label)}</td><td class="n">${fmt(w.mean_price_rs_kwh, 2)}</td><td class="n">${fmt(w.delivered_simulated_kwh, 0)}</td></tr>`).join("")}</table>` : `<p class="small">None in this run.</p>`}
        <p class="tiny muted">${esc(S.dr_opportunities.basis)}.</p>${congestion(S.congestion)}</div></div>`;
  SS.chart("sdD", lineCfg([{label:"Forecast (coordinated, P50)", data:D.forecast_kw, borderColor:C.pl}, {label:"Simulated", data:D.simulated_kw, borderColor:C.re, borderWidth:1.2},
    {label:"Unmanaged", data:D.unmanaged_kw, borderColor:C.un, borderDash:[4,3], borderWidth:1.5}, {label:"Stress day", data:D.stress_kw, borderColor:C.st, borderWidth:1, borderDash:[2,2]}], "kW"));
  SS.chart("sdS", lineCfg([{label:"P90", data:RE.solar_kw.q90, borderColor:"rgba(0,0,0,0)", backgroundColor:C.band, fill:"+1"}, {label:"P10", data:RE.solar_kw.q10, borderColor:"rgba(0,0,0,0)"},
    {label:"Solar P50", data:RE.solar_kw.q50, borderColor:C.sun}], "kW", {plugins:{legend:{position:"bottom", labels:{filter:i => i.text !== "P10"}}, ssBands:bands()}}));
  const stack = (id, entries, colour) => SS.chart(id, {type:"bar", data:{labels:SS.HH, datasets:entries.map(([k, v], i) => ({label:k, data:v, backgroundColor:colour(k, i), stack:"f"}))},
    options:SS.lineOpts("kW", {scales:{x:{stacked:true, ticks:{maxTicksLimit:12}, grid:{display:false}}, y:{stacked:true, title:{display:true, text:"kW"}}}, plugins:{legend:{position:"bottom"}, ssBands:bands()}})});
  stack("sdC", Object.entries(F.by_category).map(([k, v]) => [k, v.series_kw]), k => C.cat[k] || "#9AA6A0");
  stack("sdG", Object.entries(F.by_feeder_series), (k, i) => ["#2E7DB7", "#E58A2B", "#8067B2"][i]);
  SS.chart("sdB", lineCfg([{label:"Reduction available (simulated)", data:S.balancing.reduction_available_kw, borderColor:C.pl, backgroundColor:"rgba(18,107,79,.15)", fill:"origin"},
    {label:"Load absorbed (moved into these hours)", data:S.balancing.absorption_kw.map(x => -x), borderColor:C.sun, backgroundColor:"rgba(229,138,43,.15)", fill:"origin"}], "kW (+ reduction, − absorption)"));
});
SS.pages["ops-sldc"] = sldcPage; SS.pages["re-sldc"] = sldcPage;

/* ---------------------------------------------------------------------------- Stakeholder economics */
const STAKE = [["household_reference","Household — reference home"],["household_neighbourhood","Household — average enrolled neighbour"],["mall","Shopping mall"],
  ["cement","Cement grinding unit"],["aggregator","SuryaSetu (aggregator)"],["discom","DISCOM"],["sldc","SLDC / system"]];
const GROUPS = [["General", k => !/^(hh_|mall_|cem_|agg_|discom_|sldc_)/.test(k)], ["Household", k => k.startsWith("hh_")], ["Mall", k => k.startsWith("mall_")],
  ["Cement", k => k.startsWith("cem_")], ["Aggregator", k => k.startsWith("agg_")], ["DISCOM", k => k.startsWith("discom_")], ["SLDC", k => k.startsWith("sldc_")]];
const lbl = q => esc(q.replace(/_rs(_year)?$/, "").replace(/_/g, " "));
SS.pages["impact-stakeholders"] = page(async (el, r) => {
  const E = r.economics, cs = ["conservative","base","optimistic"], act = E.active_case, sel = R.sel.stake = cs.includes(R.sel.stake) ? R.sel.stake : act;
  const x = E.cases[sel], P = E.params, rc = runControls(r), L = x.ledger;
  el.innerHTML = `<div class="pagehead"><h2>Stakeholder economics</h2><p class="muted">Who gains and who pays for the same run: households, the mall, the cement unit, SuryaSetu, the DISCOM and the SLDC/system — conservative, base and optimistic. Customer savings, DISCOM avoided costs, aggregator revenue and system value are kept apart, and a ledger checks that no saving is counted twice. Negative results stay negative.</p></div>
    ${provenanceNote(r)}
    <div class="panel"><h3>Annual net by stakeholder and case <span class="r small muted">run <code>${r.run_id}</code></span></h3>
      <div class="scroll"><table><tr><th>Stakeholder</th>${cs.map(c => `<th class="n">${CASE_NAME[c]}${c === act ? " (active)" : ""}</th>`).join("")}<th>Measure</th></tr>
      ${STAKE.map(([k, l]) => `<tr><td><b>${l}</b></td>${cs.map(c => `<td class="n">${money(E.cases[c][k].annual_net_rs)}</td>`).join("")}<td class="tiny">${k === "aggregator" ? "EBITDA-style contribution of this portfolio" : k.startsWith("household") ? "per home, per year" : k === "sldc" ? "monetised items only" : "per year, after costs"}</td></tr>`).join("")}</table></div>
      <div class="chart short mt"><canvas id="stC"></canvas></div></div>
    <div class="panel mt"><h3>Value flows — ${CASE_NAME[sel]} case <span class="r">${L.balanced ? `<span class="ok">reconciled: no double counting</span>` : `<span class="bad">NOT reconciled</span>`}</span></h3>
      <div class="grid g3"><div><h4>Kept apart</h4><div class="kv"><div>Customer financial savings</div><div>${money(L.distinction.customer_savings_rs)}</div><div>DISCOM avoided cost (real resource value)</div><div>${money(L.distinction.discom_avoided_cost_rs)}</div>
          <div>Aggregator revenue</div><div>${money(L.distinction.aggregator_revenue_rs)}</div><div>System-level value</div><div class="small muted">${esc(L.distinction.system_value_rs)}</div></div></div>
        <div><h4>Transfers (paid by one party, received by another)</h4><div class="kv">${Object.entries(L.transfers_rs).map(([k, v]) => `<div>${lbl(k)}</div><div>${rs(v)}</div>`).join("")}</div></div>
        <div><h4>Check</h4><div class="kv"><div>Sum of all stakeholders' annual nets</div><div>${money(L.sum_of_nets_rs)}</div><div>Resource value</div><div>${money(L.real_resource_value_rs)}</div>
          ${Object.entries(L.real_operating_costs_rs).map(([k, v]) => `<div>− real costs: ${esc(k)}</div><div>${money(-v)}</div>`).join("")}<div><b>Resource value − real costs</b></div><div><b>${money(L.resource_value_minus_costs_rs)}</b></div></div></div></div>
      <p class="tiny muted">${esc(L.note)}. Portfolio nets: ${Object.entries(L.stakeholder_annual_net_rs).map(([k, v]) => `${k} ${rs(v)}`).join(" · ")}.</p></div>
    <div class="casebar mt">${cs.map(c => `<button class="btn ${c === sel ? "on" : ""}" data-case="${c}">${CASE_NAME[c]} case details</button>`).join("")}</div>
    <div class="grid g2">${STAKE.map(([k, l]) => stakeCard(k, l, x[k], sel)).join("")}</div>
    <div class="grid g2 mt"><div class="panel"><h3>Break-even conditions (${CASE_NAME[sel]})</h3>${breakEven(x)}</div>
      <div class="panel"><h3>How double counting is avoided</h3><ul class="tight small">${E.rules.map(t => `<li>${esc(t)}</li>`).join("")}</ul></div></div>
    <div class="panel mt"><h3>Inputs for the ${CASE_NAME[sel]} case <span class="r"><button class="primary" id="stApply">Apply and recalculate</button> <button class="btn" id="stReset">Reset ${CASE_NAME[sel]} to defaults</button></span></h3>
      <p class="small muted">Values are ASSUMED unless the basis says otherwise. Blank = not supplied (the item stays NOT COMPUTED). A change recalculates the whole run (new run ID) on the same scenario.</p><div id="stMsg" class="small"></div>
      ${GROUPS.map(([g, t]) => `<h4 class="mt">${g}</h4><div class="pgrid">${P.filter(p => t(p.key)).map(p => `<label title="${esc(p.basis)}"><span>${esc(p.label)} <span class="tiny muted">(${esc(p.unit)})</span></span>
        <input type="number" step="any" min="0" data-p="${p.key}" value="${p.values[sel] === null ? "" : p.values[sel]}" placeholder="not supplied">
        <span class="tiny muted">${p.values[sel] !== p.defaults[sel] ? `<b>changed</b> (default ${p.defaults[sel] === null ? "none" : p.defaults[sel]}) · ` : ""}${esc(p.basis)}</span></label>`).join("")}</div>`).join("")}</div>
    <div class="mt">${rc.html}</div>`;
  rc.bind(el);
  $$("[data-case]", el).forEach(b => b.onclick = () => { R.sel.stake = b.dataset.case; SS.render(); });
  const submit = async ov => { $("#stApply", el).disabled = true; $("#stMsg", el).innerHTML = `<span class="spinner"></span> recalculating the run…`;
    try { const o = Object.assign({}, r.inputs.econ.overrides); if (ov === null) delete o[sel]; else o[sel] = ov;
      await SS.postRun({sites:r.inputs.sites, network:r.inputs.network, econ:{case:r.economics.active_case, overrides:o}}); SS.render(); }
    catch(e){ $("#stMsg", el).innerHTML = `<span class="bad">${esc(e.message)}</span>`; $("#stApply", el).disabled = false; } };
  $("#stApply", el).onclick = () => { const ov = {};
    $$("[data-p]", el).forEach(i => { const p = P.find(q => q.key === i.dataset.p), v = i.value.trim(), val = v === "" ? null : +v; if (val !== p.defaults[sel]) ov[p.key] = val; });
    submit(ov); };
  $("#stReset", el).onclick = () => submit(null);
  SS.chart("stC", {type:"bar", data:{labels:STAKE.map(s => s[1]), datasets:cs.map((c, i) => ({label:CASE_NAME[c], data:STAKE.map(([k]) => E.cases[c][k].annual_net_rs),
    backgroundColor:["#E58A2B", "#126B4F", "#2E7DB7"][i]}))}, options:{maintainAspectRatio:false, indexAxis:"y", scales:{x:{type:"linear", title:{display:true, text:"₹ per year (negative = loss)"}}}, plugins:{legend:{position:"bottom"}}}});
});
function flowsRow(x){ return x.cash_flows && x.cash_flows.length ? `<div>Cash flow (year 0, 1, …)</div><div class="tiny">${x.cash_flows.slice(0, 4).map(v => rs(v)).join(", ")}${x.cash_flows.length > 4 ? " …" : ""}</div>` : ""; }
function stakeCard(k, l, x, c){
  if (!x) return "";
  if (k === "aggregator") return `<div class="panel ${x.contribution_rs_year < 0 ? "negpanel" : ""}"><h3>${l} <span class="r tiny muted">${CASE_NAME[c]}</span></h3><div class="kv">
    <div>Portfolio</div><div>${fmt(x.portfolio.households, 0)} homes · ${x.portfolio.ci_sites} C&amp;I sites · ${x.portfolio.dts} DTs</div>
    <div class="kvh">Revenue</div><div class="kvh"></div>${Object.entries(x.revenue).map(([q, v]) => `<div>${lbl(q)}</div><div>${money(v)}</div>`).join("")}
    <div><b>Revenue</b></div><div><b>${money(x.revenue_rs_year)}</b></div><div class="kvh">Costs</div><div class="kvh"></div>
    ${Object.entries(x.variable_costs).map(([q, v]) => `<div>${lbl(q)}</div><div>${money(-v)}</div>`).join("")}
    <div>Gross margin</div><div>${money(x.gross_margin_rs_year)} (${x.gross_margin_pct === null ? "—" : fmt(x.gross_margin_pct, 0) + " %"})</div>
    <div>Fixed operations</div><div>${money(-x.fixed_operations_rs_year)}</div><div><b>Contribution (EBITDA-style)</b></div><div><b>${money(x.contribution_rs_year)}</b></div>
    <div>Upfront: CAC, integration, sign-up incentives</div><div>${money(-x.upfront_rs)}</div>${flowsRow(x)}<div>NPV · IRR · payback</div><div>${money(x.npv_rs)} · ${pct(x.irr)} · ${yrs(x.payback_years)}</div>
    <div>CAC payback · home / C&amp;I</div><div>${yrs(x.cac_payback_years.home)} / ${yrs(x.cac_payback_years.ci)}</div></div><p class="tiny muted">${esc(x.note)}</p></div>`;
  const ben = x.benefits || {}, cost = x.costs || {};
  const extra = k === "cement" ? `<div>Mill starts: habitual → plan</div><div>${x.mill_starts.habitual} → ${x.mill_starts.plan}</div><div>Production</div><div class="${x.production.compliant ? "ok" : "bad"}">${fmt(x.production.ground_t)} t / ${fmt(x.production.target_t)} t · ${x.production.compliant ? "commitments met" : "NOT met"}</div>` :
    k === "household_neighbourhood" && x.distribution ? `<div>Spread of enrolled homes' net</div><div>${rs(x.distribution.min)} … ${rs(x.distribution.median)} … ${rs(x.distribution.max)}</div><div>Homes better off after costs</div><div>${fmt(100 * x.distribution.share_positive, 0)} %</div>` : "";
  const ind = k === "sldc" ? Object.entries(x.indicators).map(([q, v]) => `<div>${lbl(q)}</div><div>${fmt(v, 1)}</div>`).join("") : "";
  const benR = k === "discom" ? `<div>Avoided energy procurement</div><div>${money(ben.avoided_energy_procurement_rs)}</div><div>Losses</div><div>${money(ben.losses_rs)}</div><div>Peak capacity</div><div>${money(ben.peak_capacity_rs)}</div><div>Deferral</div><div>${money(ben.deferral_pv_rs)}</div>` :
    Object.entries(ben).filter(([q, v]) => typeof v !== "object" || v === null).map(([q, v]) => `<div>${lbl(q)}</div><div>${typeof v === "number" ? (q.includes("kwh") ? kwh(v) : money(v)) : money(v)}</div>`).join("");
  const costR = k === "discom" ? `<div>Lost retail revenue</div><div>${money(-cost.lost_retail_revenue_rs)}</div><div>Incentives</div><div>${money(-cost.incentives_rs)}</div><div>Platform and performance fees</div><div>${money(-cost.platform_and_performance_fees_rs)}</div><div>Administration</div><div>${money(-cost.administration_rs)}</div><div>Operation and M&amp;V</div><div>${money(-cost.operation_mv_rs)}</div><div>Integration (one-time)</div><div>${money(-cost.integration_capex_rs)}</div>` :
    Object.entries(cost).map(([q, v]) => `<div>${lbl(q)}${/capex|equipment/.test(q) ? " (one-time)" : ""}</div><div>${typeof v === "number" ? money(-v) : money(v)}</div>`).join("");
  const tail = `<div><b>Annual net</b></div><div><b>${money(x.annual_net_rs)}</b></div>${flowsRow(x)}<div>NPV · IRR · payback</div><div>${money(x.npv_rs)} · ${pct(x.irr)} · ${yrs(x.payback_years)}</div>`;
  return `<div class="panel ${x.annual_net_rs < 0 ? "negpanel" : ""}"><h3>${esc(x.label || l)} <span class="r tiny muted">${CASE_NAME[c]}</span></h3>
    ${x.basis ? `<p class="tiny muted">${esc(x.basis)}</p>` : ""}${x.note && !x.benefits ? `<p class="small">${esc(x.note)}</p>` : ""}
    <div class="kv"><div class="kvh">Gross value</div><div class="kvh"></div>${benR}${ind}<div class="kvh">Costs</div><div class="kvh"></div>${costR}${extra}${tail}</div>
    ${x.note && x.benefits ? `<p class="tiny muted">${esc(x.note)}</p>` : ""}</div>`;
}
function breakEven(x){
  const hb = (x.household_neighbourhood || {}).break_even || {}, rb = x.household_reference.break_even, be = x.discom.break_even_participation, db = x.discom.break_even, a = x.aggregator.break_even;
  const fee = v => v === null || v === undefined ? "—" : v <= 0 ? `<span class="bad">none — benefit does not cover upkeep</span>` : `₹${fmt(v, 0)}/month`;
  return `<div class="kv">
    <div>Reference home: max subscription · payback</div><div>${fee(rb.max_subscription_rs_month)} · ${yrs(x.household_reference.payback_years)}</div>
    <div>Neighbour (average): max subscription</div><div>${fee(hb.max_subscription_rs_month)}</div>
    <div>Neighbour: incentive rate that covers all costs</div><div>${hb.incentive_rate_needed_rs_kwh === null || hb.incentive_rate_needed_rs_kwh === undefined ? "—" : "₹" + fmt(hb.incentive_rate_needed_rs_kwh, 1) + "/kWh"}</div>
    <div>Mall: max platform fee · IRR</div><div>${fee(x.mall.break_even.max_platform_fee_rs_month)} · ${pct(x.mall.irr)}</div>
    <div>Cement: wear per extra mill start at break-even</div><div>${x.cement.break_even.max_wear_rs_per_start === null ? "no extra starts" : x.cement.break_even.max_wear_rs_per_start <= 0 ? `<span class="bad">none — negative even with zero wear</span>` : "₹" + fmt(x.cement.break_even.max_wear_rs_per_start, 0)}</div>
    <div>Aggregator: C&amp;I sites / homes to cover fixed operations</div><div>${a.ci_sites === null ? "—" : fmt(a.ci_sites, 0)} / ${a.homes === null ? `<span class="bad">not reachable</span>` : fmt(a.homes, 0)}</div>
    <div>DISCOM: participation at break-even</div><div class="small ${be.status !== "OK" ? "bad" : ""}">${be.status === "OK" ? `${fmt(be.households, 0)} homes` : esc(be.note || be.reason)}</div>
    <div>DISCOM: share of customer savings a tariff design would need to return</div><div>${db.retained_share_of_bill_savings === null ? "—" : `${fmt(100 * db.retained_share_of_bill_savings, 0)} %${db.retained_share_reachable ? "" : ` <span class="bad">(above 100 %: not reachable this way)</span>`}`}</div>
    <div>DISCOM: value needed per delivered kWh</div><div>${db.required_value_rs_per_delivered_kwh === null ? "—" : "₹" + fmt(db.required_value_rs_per_delivered_kwh, 1)}</div>
    <div>SLDC: value per kW of peak reduction to cover its cost</div><div>${x.sldc.break_even.capacity_rs_per_kw_year_needed === null ? "—" : "₹" + fmt(x.sldc.break_even.capacity_rs_per_kw_year_needed, 0) + "/kW-yr"}</div></div>`;
}

/* ---------------------------------------------------------------------------- Verification & Evidence · run */
SS.pages["ev-run"] = page(async (el, r) => {
  const list = (await SS.api("/api/v3/runs")).runs, H = r.hierarchy;
  el.innerHTML = `<div class="pagehead"><h2>Integrated run &amp; checks</h2><p class="muted">The record behind every Operations, SLDC and economics figure: the electrical hierarchy with stable identifiers, the inputs, where each number comes from, the automatic checks and earlier runs.</p></div>
    <div class="grid g2"><div class="panel"><h3>Run <code>${r.run_id}</code> (V${esc(r.version || "3.1")})</h3><div class="kv"><div>Created</div><div>${esc(r.created)}</div><div>Runtime</div><div>${fmt(r.runtime_s, 1)} s</div>
      ${Object.entries(r.provenance).filter(([k, v]) => typeof v === "string").map(([k, v]) => `<div>${esc(k)}</div><div class="small">${esc(v)}</div>`).join("")}
      ${Object.entries(r.provenance.weather).map(([k, v]) => `<div>weather · ${k}</div><div class="small">${esc(v)}</div>`).join("")}
      ${r.neighbourhood ? `<div>coordination</div><div class="small">${esc(r.neighbourhood.engine)} · ${fmt(r.neighbourhood.solve.n_vars)} variables · ${fmt(r.neighbourhood.solve.solve_s, 1)} s · residual overload ${kwh(r.neighbourhood.solve.min_violation_kwh)}</div>` : ""}</div></div>
      <div class="panel"><h3>Checks</h3><table><tr><th>Check</th><th>Result</th><th>Detail</th></tr>${r.checks.map(c => `<tr><td>${esc(c.check)}</td><td class="${c.ok ? "ok" : "bad"}">${c.ok ? "pass" : "FAIL"}</td><td class="small">${esc(c.detail)}</td></tr>`).join("")}</table></div></div>
    <div class="panel mt"><h3>Electrical hierarchy (stable identifiers)</h3><p class="small muted">${esc(H.note)}. Levels: ${esc(H.levels.join(" → "))}. Run-level entities: ${esc(H.run_entities.join("; "))}.</p>
      <div class="scroll"><table class="small"><tr><th>Id</th><th>Type</th><th>Name</th><th>Parent</th><th>Voltage</th><th>Ownership</th><th class="n">Peak kW (unmanaged → coordinated)</th><th>V2 schema</th></tr>
      ${H.entities.map(e => `<tr><td><code>${esc(e.id)}</code></td><td>${esc(e.type)}</td><td>${esc(e.name)}</td><td>${e.parent ? `<code>${esc(e.parent)}</code>` : "—"}</td><td>${esc(e.voltage_kv || "")}</td><td>${esc(e.ownership || "")}</td>
        <td class="n">${e.peak_unmanaged_kw !== undefined ? `${fmt(e.peak_unmanaged_kw)} → ${fmt(e.peak_planned_kw)}` : ""}</td><td class="tiny">${esc(e.schema || "")}</td></tr>`).join("")}</table></div></div>
    <div class="panel mt"><h3>Inputs</h3><pre class="mono small scroll">${esc(JSON.stringify(r.inputs, null, 1))}</pre></div>
    <div class="panel mt"><h3>Recent runs (select one to make it active everywhere)</h3><table><tr><th>Run</th><th>Version</th><th>Created</th><th>Case</th><th class="n">Participation</th><th>Label</th><th></th></tr>
      ${list.map(x => `<tr><td><code>${x.run_id}</code></td><td>${esc(x.version || "")}</td><td class="small">${esc(x.created)}</td><td>${esc(x.case)}</td><td class="n">${fmt(x.participation_pct, 1)} %</td><td class="small">${esc(x.label || "")}</td>
        <td>${x.active ? `<b>active</b>` : x.version === "3.2" ? `<button class="ghost" data-act="${x.run_id}">make active</button>` : `<span class="tiny muted">earlier format</span>`}</td></tr>`).join("")}</table></div>`;
  $$("[data-act]", el).forEach(b => b.onclick = async () => { await SS.api(`/api/v3/run/${b.dataset.act}/activate`, {method:"POST"}); await SS.getRun(true); SS.render(); });
});

/* ---------------------------------------------------------------------------- Guided proof: household → grid value */
const STAGES = [["customer","1 · Customer"],["transformer","2 · Transformer"],["battery","3 · Virtual battery"],["feeder","4 · Feeder"],["discom","5 · DISCOM"],["sldc","6 · SLDC"],["value","7 · Economics & evidence"]];
SS.pages["sim-proof"] = page(async (el, r) => {
  const P = R.proof || (R.proof = {cloud:80, base:null, alt:null, hb:null, ha:null});
  el.innerHTML = `<div class="pagehead"><h2>From Household Flexibility to System-Level Grid Value</h2><p class="muted">One household with rooftop solar and flexible appliances plans tomorrow. SuryaSetu coordinates it with its neighbours at the transformer, measures the effect on the transformer and the feeder, aggregates it for the DISCOM, communicates authorised flexibility to the SLDC and values it for everyone — and then the same day is replayed with cloud cover to show how a solar forecast error travels through every level. Both runs are stored and traceable.</p></div>
    <div class="panel tint"><div class="ctlgrid"><label>Cloud-cover scenario<input type="range" id="pfC" min="20" max="100" step="10" value="${P.cloud}"><span class="rvv"><b id="pfCl">${P.cloud}</b> % cloud on all three sites and every rooftop</span></label>
      <div><button class="primary" id="pfGo">${P.base ? "Run again" : "Run the journey"}</button><div class="tiny muted mt">Runs the active scenario and its cloud-cover twin (about half a minute the first time).</div></div>
      <div class="small" id="pfMsg"></div></div>
      <div class="pills mt">${STAGES.map(([k, l]) => `<button class="btn" data-jump="${k}">${l}</button>`).join("")}</div></div>
    <div id="pfOut" class="mt">${P.base ? "" : `<div class="note">Press <b>Run the journey</b>. The active run (<code>${r.run_id}</code>) is the forecast case; the cloud case is computed alongside without changing the active run.</div>`}</div>`;
  $("#pfC", el).oninput = e => { P.cloud = +e.target.value; $("#pfCl", el).textContent = P.cloud; };
  $$("[data-jump]", el).forEach(b => b.onclick = () => { const t = document.getElementById("pf-" + b.dataset.jump); if (t) t.scrollIntoView({behavior:"smooth", block:"start"}); });
  const go = async () => {
    const b = $("#pfGo", el); b.disabled = true; $("#pfMsg", el).innerHTML = `<span class="spinner"></span> planning the sites, coordinating the neighbourhood, aggregating…`;
    try {
      const base = await SS.getRun(true), inp = base.inputs;
      const cloudSites = {}; for (const s of ["home","mall","cement"]) cloudSites[s] = Object.assign({}, inp.sites[s], {cloud_cover:P.cloud});
      const post = (p, body) => SS.api(p, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)});
      const [alt, hb, ha] = await Promise.all([SS.postRun({sites:cloudSites, network:inp.network, econ:inp.econ, label:`journey: ${P.cloud} % cloud`}, false),
        post("/api/v3/tomorrow/home", inp.sites.home), post("/api/v3/tomorrow/home", cloudSites.home)]);
      Object.assign(P, {base, alt, hb, ha}); $("#pfMsg", el).innerHTML = ""; drawProof($("#pfOut", el), P);
    } catch(e){ $("#pfMsg", el).innerHTML = `<span class="bad">${esc(e.message)}</span>`; }
    b.disabled = false; b.textContent = "Run again"; };
  $("#pfGo", el).onclick = go;
  if (P.base) drawProof($("#pfOut", el), P);
});
function drawProof(out, P){
  const B = P.base, A = P.alt, cl = `${P.cloud} % cloud`;
  const as = (r, id) => asset(r, id), vb = (r, id) => r.virtual_battery[id], ec = r => r.economics.cases[r.economics.active_case];
  const row = (l, b, a, f, d = 0) => { const fb = f(b), fa = f(a), dl = typeof b === "number" && typeof a === "number" ? a - b : null;
    return `<tr><td>${l}</td><td class="n">${fb}</td><td class="n">${fa}</td><td class="n ${dl !== null && Math.abs(dl) > 1e-6 ? "chg" : ""}">${dl === null ? "" : sgn(dl, d)}</td></tr>`; };
  const tbl = rows => `<table class="cmp"><tr><th></th><th class="n">Forecast <code>${B.run_id}</code></th><th class="n">${cl} <code>${A.run_id}</code></th><th class="n">Change</th></tr>${rows.join("")}</table>`;
  const K = x => fmt(x, Math.abs(x) < 10 ? 1 : 0), money0 = x => rs(x);
  const d1B = as(B, "DT-01"), d1A = as(A, "DT-01"), fB = as(B, "FDR-01"), fA = as(A, "FDR-01"), sB = as(B, "SS-A"), sA = as(A, "SS-A");
  const vB = vb(B, "DT-01"), vA = vb(A, "DT-01"), nB = vb(B, "FDR-01"), nA = vb(A, "FDR-01"), eB = ec(B), eA = ec(A);
  const fl = (r, k) => r.flexibility.funnel.find(x => x.key === k).kwh;
  const sec = (id, title, lead, body, tags) => `<div class="panel proof" id="pf-${id}"><h3>${title} <span class="r">${tags || ""}</span></h3><p class="small">${lead}</p>${body}</div>`;
  out.innerHTML = `
  <div class="panel"><h3>What a solar forecast error does at every level</h3>${tbl([
    row("Reference home: solar tomorrow (P50), kWh", P.hb.solar.kwh.q50, P.ha.solar.kwh.q50, K, 1),
    row("Reference home: day cost with the plan, ₹", P.hb.financial.optimised_rs, P.ha.financial.optimised_rs, money0),
    row("DT-01 coordinated peak, kW", d1B.stats.planned.peak_kw, d1A.stats.planned.peak_kw, K, 1),
    row("FDR-01 coordinated peak, kW", fB.stats.planned.peak_kw, fA.stats.planned.peak_kw, K, 1),
    row("FDR-01 blocks above limit", fB.stats.planned.blocks_above_limit, fA.stats.planned.blocks_above_limit, x => x),
    row("Substation SS-A coordinated peak, kW", sB.stats.planned.peak_kw, sA.stats.planned.peak_kw, K),
    row("Area solar (P50), MWh", B.sldc.renewables.solar_mwh.q50, A.sldc.renewables.solar_mwh.q50, x => fmt(x, 2), 2),
    row("SLDC: evening flexibility delivered (simulated), kWh", fl(B, "delivered_simulated"), fl(A, "delivered_simulated"), K),
    row("DISCOM annual net, ₹", eB.discom.annual_net_rs, eA.discom.annual_net_rs, money0),
    row("Value flows reconciled", eB.ledger.balanced ? "yes" : "NO", eA.ledger.balanced ? "yes" : "NO", x => x)])}
    <p class="tiny muted">Cloud cover changes each site's pvlib forecast; the cluster's 61 rooftop systems follow the same ratio per 15 minutes. Each site is re-planned and the neighbourhood is re-coordinated before anything is aggregated.</p></div>
  ${sec("customer", "1 · Customer — the reference home plans tomorrow", "A home with 3 kWp of rooftop solar, an EV, an AC, a water heater, a pump and a washing machine. Its plan moves flexible appliances into solar hours within comfort and EV-departure constraints.",
    `<div class="grid g2"><div><div class="chart"><canvas id="pf1a"></canvas></div><p class="tiny muted">Solar P10–P90 band (forecast) and P50 (forecast vs ${cl}).</p></div><div><div class="chart"><canvas id="pf1b"></canvas></div><p class="tiny muted">Grid import: unmanaged vs plan (forecast vs ${cl}).</p></div></div>
     ${tbl([row("Solar P10 / P50 / P90, kWh", `${K(P.hb.solar.kwh.q10)} / ${K(P.hb.solar.kwh.q50)} / ${K(P.hb.solar.kwh.q90)}`, `${K(P.ha.solar.kwh.q10)} / ${K(P.ha.solar.kwh.q50)} / ${K(P.ha.solar.kwh.q90)}`, x => x),
        row("Saving vs unmanaged, ₹/day", P.hb.financial.expected_saving_rs, P.ha.financial.expected_saving_rs, x => rs(x, 1), 1),
        row("Recommendations", P.hb.recommendations.length, P.ha.recommendations.length, x => x),
        row("First recommendation", P.hb.recommendations.map(q => `${q.device.split(" (")[0]}: ${q.window.split(",")[0]}`)[0] || "—", P.ha.recommendations.map(q => `${q.device.split(" (")[0]}: ${q.window.split(",")[0]}`)[0] || "—", x => `<span class="tiny">${esc(x)}</span>`)])}
     <p class="small"><button class="ghost" onclick="SS.openSite('home')">Open the home's Tomorrow plan →</button></p>`, tag("mod") + " " + tag("sim"))}
  ${sec("transformer", "2 · Transformer — the home joins its neighbours on DT-01", `DT-01 (${fmt(d1B.rating_kva)} kVA) serves ${fmt(d1B.homes)} households including the reference home. ${fmt(vB.participation.enrolled_homes)} of ${fmt(vB.participation.eligible_homes)} eligible neighbours are enrolled; one LP coordinates their AC, pumps and EVs around the reference home's plan, with the transformer and feeder limits as hard constraints.`,
    `<div class="chart"><canvas id="pf2"></canvas></div>${tbl([row("Available flexible power (max), kW", vB.available_power_kw_max, vA.available_power_kw_max, K, 1),
      row("Peak: unmanaged, kW", d1B.stats.unmanaged.peak_kw, d1A.stats.unmanaged.peak_kw, K, 1), row("Peak: coordinated, kW", d1B.stats.planned.peak_kw, d1A.stats.planned.peak_kw, K, 1),
      row("Evening peak reduction, %", vB.evening_peak_reduction_pct, vA.evening_peak_reduction_pct, x => fmt(x, 1), 1),
      row("Hot-spot max (coordinated), °C", d1B.thermal.planned.max_hotspot_c, d1A.thermal.planned.max_hotspot_c, x => fmt(x, 1), 1)])}`, tag("mod"))}
  ${sec("battery", "3 · Virtual battery — flexible capacity, deferred energy and the recovery obligation", esc(vB.note),
    `<div class="chart"><canvas id="pf3"></canvas></div>${tbl([row("Approved flexible energy (evening), kWh", vB.approved_energy_kwh_evening, vA.approved_energy_kwh_evening, K, 1),
      row("Scheduled, kWh", vB.scheduled_kwh, vA.scheduled_kwh, K, 1), row("Delivered (simulated), kWh", vB.delivered_simulated_kwh, vA.delivered_simulated_kwh, K, 1),
      row("Measured · verified", "not available", "not available", x => `<span class="muted">${x}</span>`),
      row("Deferred energy to recover, kWh", vB.recovery_obligation_kwh, vA.recovery_obligation_kwh, K, 1), row("Rebound, kWh", vB.rebound_kwh, vA.rebound_kwh, K, 1),
      row("Rebound risk", vB.rebound_risk, vA.rebound_risk, x => x), row("Recovery window starts", vB.recovery_window[0] || "—", vA.recovery_window[0] || "—", x => x)])}`, tag("sim"))}
  ${sec("feeder", "4 · Feeder — three transformers on FDR-01", `The neighbourhood's coincident load on the 11 kV feeder against its ${fmt(fB.limit_kw)} kW limit. Reductions are coincident 15-minute values, never summed across intervals. The pitch deck's 25 % evening-peak reduction is a design target; this is the computed result.`,
    `<div class="chart"><canvas id="pf4"></canvas></div>${tbl([row("Evening peak: unmanaged, kW", nB.evening_peak_baseline_kw, nA.evening_peak_baseline_kw, K, 1), row("Evening peak: coordinated, kW", nB.evening_peak_coordinated_kw, nA.evening_peak_coordinated_kw, K, 1),
      row("Evening peak reduction vs 25 % target, %", nB.evening_peak_reduction_pct, nA.evening_peak_reduction_pct, x => fmt(x, 1), 1),
      row("Blocks above the feeder limit (coordinated)", fB.stats.planned.blocks_above_limit, fA.stats.planned.blocks_above_limit, x => x),
      row("Energy still above the limit, kWh", fB.stats.planned.overload_kwh, fA.stats.planned.overload_kwh, x => fmt(x, 1), 1)])}`, tag("mod"))}
  ${sec("discom", "5 · DISCOM — network stress, participation and programme economics", "The DISCOM sees every asset from the substation down, where flexibility is not enough, and what the programme costs after customers' savings, incentives and fees.",
    tbl([row("Substation peak: unmanaged → coordinated, kW", `${K(sB.stats.unmanaged.peak_kw)} → ${K(sB.stats.planned.peak_kw)}`, `${K(sA.stats.unmanaged.peak_kw)} → ${K(sA.stats.planned.peak_kw)}`, x => x),
      row("Where flexibility is insufficient", B.discom.insufficient.map(x => x.asset).join(", ") || "nowhere", A.discom.insufficient.map(x => x.asset).join(", ") || "nowhere", x => x),
      row("Households enrolled (all DTs)", B.discom.participation.filter(p => p.unit === "homes").reduce((s, p) => s + p.enrolled, 0), A.discom.participation.filter(p => p.unit === "homes").reduce((s, p) => s + p.enrolled, 0), x => x),
      row("Avoided procurement, ₹/yr", eB.discom.benefits.avoided_energy_procurement_rs, eA.discom.benefits.avoided_energy_procurement_rs, money0),
      row("Lost retail revenue, ₹/yr", eB.discom.costs.lost_retail_revenue_rs, eA.discom.costs.lost_retail_revenue_rs, money0),
      row("Annual net, ₹", eB.discom.annual_net_rs, eA.discom.annual_net_rs, money0)]) + `<p class="small"><a href="#ops/discom">DISCOM operations →</a></p>`, tag("scn"))}
  ${sec("sldc", "6 · SLDC — authorised aggregate flexibility", esc(B.sldc.status),
    `<div class="chart"><canvas id="pf6"></canvas></div>${tbl([row("Area demand peak (forecast), kW", B.sldc.demand.peak_forecast_kw, A.sldc.demand.peak_forecast_kw, K),
      row("Evening peak-management potential, kW", B.sldc.system.evening_peak_management_kw, A.sldc.system.evening_peak_management_kw, K),
      row("Solar P50, MWh", B.sldc.renewables.solar_mwh.q50, A.sldc.renewables.solar_mwh.q50, x => fmt(x, 2), 2),
      row("Max 1-hour up-ramp, kW", B.sldc.demand.ramps.forecast.max_up_1h_kw, A.sldc.demand.ramps.forecast.max_up_1h_kw, K),
      row("Delivered flexibility, evening (simulated), kWh", fl(B, "delivered_simulated"), fl(A, "delivered_simulated"), K)])}<p class="small"><a href="#ops/sldc">SLDC view →</a></p>`, tag("mock"))}
  ${sec("value", "7 · Economics and evidence — who benefits, who pays, traced to the run", "Stakeholder annual nets for the active economic case; the ledger checks that every transfer is counted once. Both runs are stored with their inputs and can be made active from Verification & Evidence.",
    tbl(STAKE.map(([k, l]) => row(l, eB[k].annual_net_rs, eA[k].annual_net_rs, money0)).concat([
      row("Value flows reconciled", eB.ledger.balanced ? "yes" : "NO", eA.ledger.balanced ? "yes" : "NO", x => x),
      row("Run checks passed", `${B.checks.filter(c => c.ok).length}/${B.checks.length}`, `${A.checks.filter(c => c.ok).length}/${A.checks.length}`, x => x)])) +
    `<p class="small">Provenance: ${tag("real")} CEEW meter profiles (household base load), NASA POWER weather, IEX prices (hourly means) · ${tag("mod")} pvlib solar, device and transformer models · ${tag("scn")} network, ratings, economics · ${tag("sim")} delivery · ${tag("mock")} SLDC / DISCOM interfaces. <a href="#ev/run">Run record →</a> · <a href="#impact/stakeholders">Stakeholder economics →</a></p>`, tag("scn"))}`;
  const dash = {borderDash:[6, 4]};
  SS.chart("pf1a", lineCfg([{label:"P90", data:P.hb.solar.q90, borderColor:"rgba(0,0,0,0)", backgroundColor:C.band, fill:"+1"}, {label:"P10", data:P.hb.solar.q10, borderColor:"rgba(0,0,0,0)"},
    {label:"Solar P50 (forecast)", data:P.hb.solar.q50, borderColor:C.sun}, Object.assign({label:`Solar P50 (${cl})`, data:P.ha.solar.q50, borderColor:"#9A5512"}, dash),
    {label:"Demand P50", data:P.hb.demand.q50, borderColor:"#5B6B78", borderWidth:1}], "kW", {plugins:{legend:{position:"bottom", labels:{filter:i => i.text !== "P10"}}, ssBands:bands()}}));
  SS.chart("pf1b", lineCfg([{label:"Unmanaged", data:P.hb.grid.unmanaged, borderColor:C.un, borderDash:[4,3], borderWidth:1.5}, {label:"Plan (forecast)", data:P.hb.grid.expected, borderColor:C.pl},
    Object.assign({label:`Plan (${cl})`, data:P.ha.grid.expected, borderColor:C.thr}, dash)], "kW"));
  SS.chart("pf2", lineCfg([{label:"Unmanaged", data:d1B.series.unmanaged, borderColor:C.un, borderDash:[4,3], borderWidth:1.5}, {label:"Coordinated (forecast)", data:d1B.series.planned, borderColor:C.pl},
    Object.assign({label:`Coordinated (${cl})`, data:d1A.series.planned, borderColor:C.thr}, dash), {label:"Threshold", data:flat(d1B.threshold_kw), borderColor:C.lim, borderWidth:1}], "kW"));
  SS.chart("pf3", lineCfg([{label:"Deferred energy (forecast), kWh", data:vB.series.deferred_kwh, borderColor:C.st}, Object.assign({label:`Deferred energy (${cl}), kWh`, data:vA.series.deferred_kwh, borderColor:C.thr}, dash),
    {label:"Approved flexible power (forecast), kW", data:vB.series.approved, borderColor:C.pl, borderWidth:1}], "kWh / kW"));
  SS.chart("pf4", lineCfg([{label:"Unmanaged", data:fB.series.unmanaged, borderColor:C.un, borderDash:[4,3], borderWidth:1.5}, {label:"Coordinated (forecast)", data:fB.series.planned, borderColor:C.pl},
    Object.assign({label:`Coordinated (${cl})`, data:fA.series.planned, borderColor:C.thr}, dash), {label:"Feeder limit", data:flat(fB.limit_kw), borderColor:C.lim, borderWidth:1}], "kW"));
  SS.chart("pf6", lineCfg([{label:"Area demand forecast (forecast)", data:B.sldc.demand.forecast_kw, borderColor:C.pl}, Object.assign({label:`Area demand forecast (${cl})`, data:A.sldc.demand.forecast_kw, borderColor:C.thr}, dash),
    {label:"Solar P50 (forecast)", data:B.sldc.renewables.solar_kw.q50, borderColor:C.sun, borderWidth:1}, Object.assign({label:`Solar P50 (${cl})`, data:A.sldc.renewables.solar_kw.q50, borderColor:"#9A5512", borderWidth:1}, dash)], "kW"));
}
})();
