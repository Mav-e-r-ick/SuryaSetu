/* SuryaSetu: Tomorrow's Energy Plan (three sites, uncertainty, reserves, scenario studio) and Run batch.
   Every figure comes from POST /api/v3/tomorrow/{site} (pvlib + site MILP) or /api/v3/batch (background runs). */
"use strict";
(() => {
const {$, $$, fmt, sgn, rs, esc, ev} = SS;
const get = p => SS.api(p);
const post = (p, b) => SS.api(p, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(b || {})});
const TM = SS.tm = {site:"home", inputs:{}, plans:{}, original:{}, meta:null};
const kw = x => `${fmt(x, Math.abs(x) < 10 ? 1 : 0)} kW`, kwh = x => `${fmt(x, Math.abs(x) < 10 ? 1 : 0)} kWh`;
const SITE_LABEL = {home:"Residential home", mall:"Shopping mall", cement:"Cement grinding unit"};

function controls(meta){
  const s = TM.site, d = Object.assign({}, meta.defaults, TM.inputs[s] || {}), eq = meta.sites.find(x => x.id === s).equipment.filter(e => e.kind !== "fixed");
  const num = (k, l, min, max, step, unit) => `<label>${l}<input type="range" data-in="${k}" min="${min}" max="${max}" step="${step}" value="${d[k] ?? min}"><span class="rvv"><b data-out="${k}">${d[k] ?? "—"}</b> ${unit || ""}</span></label>`;
  return `<div class="ctlgrid">
    <label>Weather<select data-in="weather"><option value="auto" ${d.weather === "auto" ? "selected" : ""}>Forecast for tomorrow if online, else reference day</option><option value="reference" ${d.weather === "reference" ? "selected" : ""}>Reference day (19 Jun 2020, historical)</option></select></label>
    <label>Risk mode<select data-in="mode">${Object.entries(meta.modes).map(([k, l]) => `<option value="${k}" ${d.mode === k ? "selected" : ""}>${l}</option>`).join("")}</select></label>
    ${num("solar_scale", "Solar generation", 0, 1.5, 0.05, "× forecast")}
    <label>Cloud cover<input type="range" data-in="cloud_cover" min="0" max="100" step="5" value="${d.cloud_cover ?? 0}"><span class="rvv"><b data-out="cloud_cover">${d.cloud_cover ?? "as forecast"}</b> ${d.cloud_cover === null || d.cloud_cover === undefined ? "" : "%"}</span></label>
    ${num("temp_offset", "Temperature", -5, 5, 0.5, "°C vs forecast")}
    ${num("demand_scale", "Demand", 0.7, 1.5, 0.05, "× forecast")}
    ${s === "mall" ? num("occupancy", "Occupancy", 0.5, 1.6, 0.05, "× typical") : ""}
    ${s === "home" ? num("ev_arrival_h", "EV arrival", 12, 23.75, 0.25, "h") + num("ev_departure_h", "EV departure", 5, 11, 0.25, "h") + num("ev_need_kwh", "EV energy needed", 2, 20, 1, "kWh") : ""}
    ${s === "cement" ? num("cement_target_t", "Production target", 800, 2600, 50, "t") + num("dispatch_to_h", "Dispatch deadline", 14, 24, 0.5, "h") +
      `<label>Mill maintenance<select data-in="mill_maintenance"><option value="">none</option><option value="8,12">08:00–12:00</option><option value="12,16">12:00–16:00</option><option value="0,6">00:00–06:00</option></select></label>` : ""}
    <label>Battery<select data-in="battery"><option value="0">as installed (none)</option><option value="1" ${d.battery ? "selected" : ""}>add scenario battery</option></select></label>
    <div class="eqbox"><div class="small muted">Equipment unavailable tomorrow</div>${eq.map(e => `<label class="chk"><input type="checkbox" data-unav="${esc(e.name)}" ${(d.unavailable || []).includes(e.name) ? "checked" : ""}> ${esc(e.name)}</label>`).join("")}</div>
  </div>`;
}
function readInputs(el){
  const o = {unavailable:[]};
  $$("[data-in]", el).forEach(x => { const k = x.dataset.in; let v = x.value;
    if (k === "battery") v = v === "1"; else if (k === "mill_maintenance") v = v ? v.split(",").map(Number) : null;
    else if (k === "cloud_cover") v = x.dataset.touched ? Number(v) : null;
    else if (x.type === "range") v = Number(v);
    o[k] = v; });
  $$("[data-unav]", el).forEach(x => { if (x.checked) o.unavailable.push(x.dataset.unav); });
  return o;
}

function chart(id, labels, sets, yTitle, extra){
  const o = SS.lineOpts(yTitle); o.plugins.ssBands = {bands:SS.windowBands([{from:36,to:64,kind:"day",label:"solar-rich"},{from:72,to:92,kind:"evening",label:"evening peak"}])};
  if (extra) Object.assign(o, extra);
  SS.chart(id, {type:"line", data:{labels, datasets:sets}, options:o});
}
const L = (label, data, color, o={}) => Object.assign({label, data, borderColor:color, borderWidth:1.6, pointRadius:0}, o);
const band = (lo, hi, color, label) => [L(label, hi, "rgba(0,0,0,0)", {backgroundColor:color, fill:"+1"}), L("", lo, "rgba(0,0,0,0)")];

function renderPlan(el, P){
  const orig = TM.original[TM.site], s = P.site, f = P.financial, R = P.reserves, c = P.checks;
  const dsol = orig ? P.solar.kwh.q50 - orig.solar.kwh.q50 : null;
  const legendFilter = {plugins:{legend:{position:"bottom", labels:{filter:l => l.text}}, ssBands:{bands:SS.windowBands([{from:36,to:64,kind:"day",label:"solar-rich"},{from:72,to:92,kind:"evening",label:"evening peak"}])}}};
  const wsrc = P.weather.source === "forecast" ? ev("OFFICIAL_PUBLISHED", P.weather.label) : `<span class="ev nm" title="${esc(P.weather.label)}">REFERENCE DAY (HISTORICAL)</span>`;
  $("#tmOut", el).innerHTML = `
    <div class="grid g3">
      <div class="panel tint"><h3>${esc(s.name)}</h3><div class="kv small">
        <div>Location</div><div>${esc(s.location)}</div><div>PV installed (DC)</div><div>${fmt(s.pv.dc_kwp, s.pv.dc_kwp < 10 ? 1 : 0)} kWp · ${esc(s.pv.status)}</div>
        <div>Inverter (AC)</div><div>${fmt(s.pv.ac_kw)} kW</div><div>Tilt / azimuth</div><div>${s.pv.tilt}° / ${s.pv.azimuth}°</div>
        <div>Battery</div><div>${P.scenario.battery ? `scenario ${fmt(s.battery.optional_kwh)} kWh` : "none installed"}</div>
        <div>Weather</div><div>${esc(P.weather.provider)}${P.weather.retrieved ? ", retrieved " + esc(P.weather.retrieved) : ""}</div>
        <div>Meter data</div><div>${esc(s.meter)}</div></div></div>
      <div class="panel"><h3>Tomorrow at a glance ${wsrc}</h3><div class="kv small">
        <div>Solar (q10 / q50 / q90)</div><div>${fmt(P.solar.kwh.q10, 0)} / <b>${fmt(P.solar.kwh.q50, 0)}</b> / ${fmt(P.solar.kwh.q90, 0)} kWh</div>
        <div>Solar peak · clipped</div><div>${kw(P.solar.peak_kw)} · ${kwh(P.solar.clipped_kwh)}</div>
        <div>Demand (central)</div><div>${kwh(P.demand.kwh)}</div>
        <div>Self-consumed solar · export</div><div>${kwh(P.grid.self_consumption_kwh)} · ${kwh(P.grid.export_central_kwh)}</div>
        <div>Peak import: expected · conservative</div><div>${kw(Math.max(...P.grid.expected))} · ${kw(Math.max(...P.grid.conservative))}</div>
        <div>Risk mode</div><div><b>${esc(P.mode)}</b></div></div></div>
      <div class="panel"><h3>Financial outcome (day) ${ev("MODELLED_FROM_REAL_INPUTS")}</h3><div class="kv small">
        <div>Baseline cost</div><div>${rs(f.baseline_rs)}</div><div>Optimised cost</div><div>${rs(f.optimised_rs)}</div>
        <div>Expected saving</div><div><b class="ok">${rs(f.expected_saving_rs)}</b></div>
        <div>Conservative saving (low solar, high demand)</div><div>${rs(f.conservative_saving_rs)}</div>
        <div>Fallback cost (re-optimised on the stress day)</div><div>${rs(f.fallback_rs)}</div>
        ${f.battery_note ? `<div>Battery</div><div class="tiny">${esc(f.battery_note)}</div>` : ""}</div></div>
    </div>
    ${orig && orig !== P ? `<div class="note info mt"><b>Revised vs original plan:</b> solar ${sgn(dsol, 0)} kWh · demand ${sgn(P.demand.kwh - orig.demand.kwh, 0)} kWh ·
      peak import ${sgn(Math.max(...P.grid.expected) - Math.max(...orig.grid.expected), 0)} kW · evening import ${sgn((P.grid.expected.slice(72,92).reduce((a,b)=>a+b,0) - orig.grid.expected.slice(72,92).reduce((a,b)=>a+b,0)) / 4, 0)} kWh ·
      cost ${sgn(f.optimised_rs - orig.financial.optimised_rs, 0)} ₹ · grid headroom ${sgn(R.grid_headroom.kw - orig.reserves.grid_headroom.kw, 0)} kW
      <button class="ghost" id="tmRebase">make this the original</button></div>` : ""}
    <div class="grid g2 mt">
      <div class="panel"><h3>Solar generation, 15-min ${ev("MODELLED_FROM_REAL_INPUTS", P.solar.model)}</h3><div class="chart"><canvas id="tmSolar"></canvas></div>
        <p class="tiny muted">${esc(P.solar.model)}. System losses ${fmt(P.solar.system_loss_pct, 1)} %, temperature loss ${fmt(P.solar.temp_loss_pct, 1)} %. ${esc(P.solar.label)}. Band: ${esc(P.uncertainty.label)}</p></div>
      <div class="panel"><h3>Demand, 15-min</h3><div class="chart"><canvas id="tmDemand"></canvas></div>
        <p class="tiny muted">Essential = fixed and safety-critical loads; flexible = schedulable equipment (estimated, not sub-metered). Band: ${esc(P.demand.band_label)}.</p></div>
    </div>
    <div class="grid g-side mt">
      <div class="panel"><h3>Grid import and safety margin</h3><div class="chart"><canvas id="tmGrid"></canvas></div>
        <p class="tiny muted">Expected = plan on the central forecast. Conservative = the same plan if solar is at q10 and demand at q90.</p></div>
      <div class="panel"><h3>Reserves (kept separate, never summed)</h3><table class="small rt">
        <tr><td>Solar uncertainty reserve</td><td class="n">${kw(R.solar_uncertainty.kw)} · ${kwh(R.solar_uncertainty.kwh)}</td></tr>
        <tr><td>Demand uncertainty reserve</td><td class="n">${kw(R.demand_uncertainty.kw)} · ${kwh(R.demand_uncertainty.kwh)}</td></tr>
        <tr><td>Uncommitted flexible load</td><td class="n">${kw(R.uncommitted_flexible.kw)}</td></tr>
        <tr><td>Battery reserve</td><td class="n">${R.battery.kwh === null ? "no battery" : kwh(R.battery.kwh)}</td></tr>
        <tr><td>Grid-import headroom (stress day)</td><td class="n ${R.grid_headroom.kw < 0 ? "bad" : "ok"}">${kw(R.grid_headroom.kw)}</td></tr></table>
        <ul class="tight small mt">
          <li>${c.energy_balanced ? '<span class="ok">✓</span>' : '<span class="bad">✗</span>'} energy balance every interval</li>
          <li>${c.contract_respected ? '<span class="ok">✓</span>' : '<span class="bad">✗</span>'} contract demand respected (central and stress)</li>
          <li>${c.critical_untouched ? '<span class="ok">✓</span>' : '<span class="bad">✗</span>'} essential and safety loads untouched</li>
          <li>comfort / product band: ${fmt(c.comfort_kh_central, 2)} K·h (plan) vs ${fmt(c.comfort_kh_unmanaged, 2)} K·h (unmanaged)</li>
          ${P.production ? `<li>${P.production.compliant ? '<span class="ok">✓</span>' : '<span class="bad">✗</span>'} production: ${fmt(P.production.ground_t, 0)} t ground for ${fmt(P.production.dispatched_t, 0)} t dispatched; silo ${fmt(P.production.silo_min_t, 0)}–${fmt(P.production.silo_max_t, 0)} t of ${fmt(P.production.silo_capacity_t, 0)} t</li>` : ""}
        </ul></div>
    </div>
    ${P.production ? `<div class="grid g2 mt"><div class="panel"><h3>Cement grinding schedule and silo inventory ${ev("ASSUMED_SCENARIO", P.production.basis)}</h3><div class="chart short"><canvas id="tmSilo"></canvas></div>
      <p class="small">Mill runs ${fmt(P.production.mill_hours, 1)} h: ${esc(P.production.windows.join(", "))}. Clinker stock ${fmt(P.production.clinker_stock_t, 0)} t (${P.production.clinker_ok ? "sufficient" : "insufficient"}). Kiln, packing and auxiliaries stay on schedule.</p></div>
      <div class="panel"><h3>Feasible production windows</h3><p class="small">The mill fills the cement silos; despatch draws them down between 06:00 and the dispatch deadline. A window is feasible when the silo never empties before despatch or overflows, the mill runs at least ${2} h at a time and no more than 22 h a day, and maintenance hours are excluded.</p></div></div>` : ""}
    <div class="panel mt"><h3>Operating recommendations</h3>${P.recommendations.length ? `<table><tr><th>Equipment</th><th>Action</th><th>When</th><th class="n">Energy</th><th class="n">Evening energy moved</th><th>Constraint respected</th><th>Risk scenario</th></tr>
      ${P.recommendations.map(r => `<tr><td>${esc(r.device)}</td><td>${esc(r.action)}</td><td>${esc(r.window)}</td><td class="n">${kwh(r.energy_kwh)}</td><td class="n">${kwh(r.evening_kwh_moved)}</td><td class="small">${esc(r.constraint)}</td><td class="small">${esc(r.risk_scenario)}</td></tr>`).join("")}</table>`
      : `<p class="small">No change from the usual schedule is worth making tomorrow.</p>`}</div>`;
  const H = SS.HH;
  chart("tmSolar", H, [...band(P.solar.q10, P.solar.q90, "rgba(229,138,43,.18)", "Solar q10–q90"), L("Solar q50", P.solar.q50, "#E58A2B", {borderWidth:2.2}),
    L("Inverter AC capacity", Array(96).fill(s.pv.ac_kw), "#68746F", {borderDash:[3,3], borderWidth:1})], "kW", legendFilter);
  chart("tmDemand", H, [...band(P.demand.q10, P.demand.q90, "rgba(46,125,183,.15)", "Demand q10–q90"), L("Demand q50", P.demand.q50, "#2E7DB7", {borderWidth:2.2}),
    L("Essential", P.demand.essential, "#BE3E3E", {borderDash:[4,3], borderWidth:1.2}), L("Flexible (unmanaged)", P.demand.flexible, "#8067B2", {borderWidth:1.2})], "kW", legendFilter);
  chart("tmGrid", H, [L("Unmanaged import", P.grid.unmanaged, "#2E7DB7", {borderDash:[5,3]}), L("Expected import (plan)", P.grid.expected, "#126B4F", {borderWidth:2.4}),
    L("Conservative import (q10 solar, q90 demand)", P.grid.conservative, "#E58A2B"), L("Contract limit", Array(96).fill(P.grid.limit_kw), "#BE3E3E", {borderDash:[2,3], borderWidth:1})], "kW", legendFilter);
  if (P.production) chart("tmSilo", H, [L("Silo inventory (t)", P.production.silo_t, "#126B4F", {borderWidth:2.2}), L("Silo capacity", Array(96).fill(P.production.silo_capacity_t), "#BE3E3E", {borderDash:[2,3], borderWidth:1})], "tonnes", legendFilter);
  const rb = $("#tmRebase", el); if (rb) rb.onclick = () => { TM.original[TM.site] = P; renderPlan(el, P); };
}

async function tomorrowPage(el){
  if (!TM.meta) TM.meta = await get("/api/v3/tomorrow/sites");
  el.innerHTML = `<div class="pagehead"><h2>Tomorrow's Energy Plan</h2><p class="muted">What will this site generate tomorrow, what will it consume, how uncertain are those forecasts, and what consumption can safely move to make better use of solar energy?</p></div>
    <div class="casebar">${["home","mall","cement"].map(k => `<button class="btn ${TM.site === k ? "on" : ""}" data-site="${k}">${SITE_LABEL[k]}</button>`).join("")}</div>
    <div class="panel"><h3>Scenario studio <span class="r"><button class="primary" id="tmGo">Calculate plan</button> <button class="btn" id="tmReset">Reset inputs</button></span></h3>${controls(TM.meta)}</div>
    <div id="tmMsg" class="mt"></div><div id="tmOut" class="mt"></div>`;
  $$("[data-site]", el).forEach(b => b.onclick = () => { TM.site = b.dataset.site; tomorrowPage(el); });
  $$("input[type=range]", el).forEach(x => x.oninput = () => { x.dataset.touched = 1; $(`[data-out="${x.dataset.in}"]`, el).textContent = x.value; });
  $("#tmReset", el).onclick = () => { delete TM.inputs[TM.site]; delete TM.plans[TM.site]; delete TM.original[TM.site]; tomorrowPage(el); };
  const run = async () => {
    TM.inputs[TM.site] = readInputs(el); const b = $("#tmGo", el); b.disabled = true;
    $("#tmMsg", el).innerHTML = `<div class="note"><span class="spinner"></span> forecasting solar (pvlib), building demand bands and optimising the site schedule…</div>`;
    try {
      const P = await post(`/api/v3/tomorrow/${TM.site}`, TM.inputs[TM.site]);
      if (P.status !== "OK"){ $("#tmMsg", el).innerHTML = `<div class="note bad"><b>No feasible plan for these inputs.</b> ${esc((P.reasons || []).join("; "))}. The operator is alerted; nothing is scheduled that would break this constraint. Change the target, deadline or availability.</div>`; }
      else { $("#tmMsg", el).innerHTML = ""; TM.plans[TM.site] = P; if (!TM.original[TM.site]) TM.original[TM.site] = P; renderPlan(el, P);
        applyToRun(el, TM.site, TM.inputs[TM.site]); }
    } catch(e){ $("#tmMsg", el).innerHTML = `<div class="note bad">${esc(e.message)}</div>`; }
    b.disabled = false; };
  $("#tmGo", el).onclick = run;
  if (TM.plans[TM.site]) renderPlan(el, TM.plans[TM.site]); else run();
}

/* The plan feeds the integrated run: the site's inputs replace this site's inputs in the active run, and the DT,
   feeder, DISCOM, SLDC and economics views all recalculate from the same run ID. */
const DT_OF = {home:"DT-01", mall:"MALL-TX", cement:"CEM-TX"}, FD_OF = {home:"FDR-01", mall:"FDR-02", cement:"FDR-03"};
async function applyToRun(el, site, inputs){
  const box = document.createElement("div"); box.className = "panel mt"; box.id = "tmRun";
  const old = $("#tmRun", el); if (old) old.remove();
  box.innerHTML = `<h3>Network and stakeholder impact <span class="r small muted"><span class="spinner"></span> updating the integrated run…</span></h3>`;
  $("#tmOut", el).prepend(box);
  try {
    const cur = await SS.getRun(); const prev = cur;
    const body = {sites:Object.assign({}, cur.inputs.sites, {[site]:inputs}), network:cur.inputs.network, econ:cur.inputs.econ};
    const r = await SS.postRun(body);
    const A = id => r.network.assets.find(a => a.id === id), Ap = id => prev.network.assets.find(a => a.id === id);
    const dt = A(DT_OF[site]), fd = A(FD_OF[site]), ss = A("SS-A"), e = r.economics.cases[r.economics.active_case];
    const key = site === "home" ? "household_reference" : site;
    const fl = r.flexibility.by_asset[DT_OF[site]];
    box.innerHTML = `<h3>Network and stakeholder impact <span class="r small">run <code>${r.run_id}</code>${prev.run_id !== r.run_id ? ` <span class="muted">(was ${prev.run_id})</span>` : ""}</span></h3>
      <div class="metrics">
        ${SS.metric({l:`${dt.id} peak: unmanaged → plan`, b:dt.stats.unmanaged.peak_kw, a:dt.stats.planned.peak_kw, unit:"kW", note:`threshold ${fmt(dt.threshold_kw)} kW · ${dt.stats.planned.blocks_above_threshold} blocks above in the plan`})}
        ${SS.metric({l:`${fd.id} peak: unmanaged → plan`, b:fd.stats.unmanaged.peak_kw, a:fd.stats.planned.peak_kw, unit:"kW", note:`limit ${fmt(fd.limit_kw)} kW (ASSUMED)`})}
        ${SS.metric({l:"Substation SS-A peak (plan)", b:ss.stats.planned.peak_kw, unit:"kW", note:`was ${fmt(Ap("SS-A").stats.planned.peak_kw)} kW in run ${prev.run_id}`})}
        ${SS.metric({l:`${dt.id}: evening flexibility scheduled → delivered (simulated)`, b:fl.scheduled, a:fl.delivered_simulated, unit:"kWh", note:"verified: not available (no metered data)"})}
        ${SS.metric({l:`${e[key].label || site}: annual net (${r.economics.active_case})`, b:e[key].annual_net_rs, unit:"₹", cls:e[key].annual_net_rs < 0 ? "neg" : "", note:"after costs (Stakeholder economics)"})}
        ${SS.metric({l:`DISCOM annual net (${r.economics.active_case})`, b:e.discom.annual_net_rs, unit:"₹", cls:e.discom.annual_net_rs < 0 ? "neg" : ""})}
      </div>
      <p class="small">${site === "home" ? (r.residential_mode === "coordinated" ? `The reference home is a connected household on DT-01 (${fmt(dt.homes)} homes): its planned import is a fixed load the transformer-level coordinator works around, and the 61 rooftop systems on DT-01–03 follow this solar forecast.` : "RESIDENTIAL FALLBACK: network data not downloaded; DT-01 is the scaled platform demonstration.") : "HT consumer: its own transformers carry only this site; the plan's import is the load on its HT connection and feeder."}
        Open: <a href="#sim/proof">Household → grid value</a> · <a href="#ops/explorer">City &amp; Grid Explorer</a> · <a href="#ops/transformer" onclick="SS.R && (SS.R.sel.dt='${dt.id}')">Transformer ${dt.id}</a> · <a href="#ops/feeder">Feeder</a> · <a href="#ops/discom">DISCOM</a> · <a href="#ops/sldc">SLDC</a> · <a href="#impact/stakeholders">Stakeholder economics</a></p>`;
  } catch(err){ box.innerHTML = `<h3>Network and stakeholder impact</h3><div class="note bad">The integrated run could not be updated: ${esc(err.message)}</div>`; }
}

/* ------------------------------------------------------------------------------------------------ Run batch */
const BT = SS.bt = {opts:null, active:null, timer:null};
async function batchPage(el){
  if (!BT.opts) BT.opts = await get("/api/v3/batch/options");
  const O = BT.opts, prev = (await get("/api/v3/batch")).batches;
  const box = (name, items, checked) => Object.entries(items).map(([k, v]) => `<label class="chk"><input type="checkbox" data-${name}="${k}" ${checked.includes(k) ? "checked" : ""}> ${esc(typeof v === "string" ? v : v.label)}${v.sites ? ` <span class="tiny muted">(${v.sites.join(", ")} only)</span>` : ""}</label>`).join("");
  el.innerHTML = `<div class="pagehead"><h2>Run batch</h2><p class="muted">Run several sites, operating scenarios and risk modes in one batch. Each scenario runs the full Tomorrow's Energy Plan calculation in the background and counts as completed only if the plan is feasible and passes validation.</p></div>
    <div class="grid g3">
      <div class="panel"><h3>Sites</h3>${box("site", O.sites, ["home","mall","cement"])}</div>
      <div class="panel"><h3>Operating scenarios</h3>${box("scn", O.scenarios, ["normal","low_solar","high_demand"])}</div>
      <div class="panel"><h3>Risk mode and weather</h3>${box("mode", O.modes, ["balanced"])}
        <label class="chk mt"><input type="checkbox" id="btNet" checked> Propagate each scenario through the network (DT, feeder, DISCOM, SLDC, economics)</label>
        <label class="mt" style="display:block">Weather <select id="btW"><option value="reference">Reference day (historical, reproducible)</option><option value="auto">Forecast for tomorrow if online</option></select></label>
        <div class="mt"><button class="primary" id="btGo">Run batch</button></div><div id="btMsg" class="small mt"></div></div>
    </div>
    <div id="btOut" class="mt"></div>
    <div class="panel mt"><h3>Previous batches</h3>${prev.length ? `<table><tr><th>Batch</th><th>Status</th><th>Created</th><th class="n">Scenarios</th><th class="n">Completed</th><th class="n">Failed</th><th></th></tr>
      ${prev.map(b => `<tr><td><code>${b.id}</code></td><td>${stat(b.status)}</td><td class="small">${esc(b.created)}</td><td class="n">${b.total}</td><td class="n">${b.counts.COMPLETED}</td><td class="n">${b.counts.FAILED}</td><td><button class="ghost" data-open="${b.id}">open</button></td></tr>`).join("")}</table>` : `<p class="small muted">None yet.</p>`}</div>`;
  $("#btGo", el).onclick = async e => {
    const pick = n => $$(`[data-${n}]`, el).filter(x => x.checked).map(x => x.dataset[n]);
    e.target.disabled = true;
    try { const v = await post("/api/v3/batch", {sites:pick("site"), scenarios:pick("scn"), modes:pick("mode"), weather:$("#btW", el).value, network:$("#btNet", el).checked});
      $("#btMsg", el).innerHTML = v.duplicate ? `This batch is already running (<code>${v.id}</code>): showing it.` : `Started <code>${v.id}</code> with ${v.total} scenarios.`;
      watch(el, v.id); }
    catch(err){ $("#btMsg", el).innerHTML = `<span class="bad">${esc(err.message)}</span>`; }
    e.target.disabled = false; };
  $$("[data-open]", el).forEach(b => b.onclick = () => watch(el, b.dataset.open));
  if (BT.active) watch(el, BT.active);
}
const stat = s => `<span class="bst ${s}">${s.replace("_", " ")}</span>`;
async function watch(el, id){
  BT.active = id; clearTimeout(BT.timer);
  let v; try { v = await get(`/api/v3/batch/${id}`); } catch(e){ $("#btOut", el).innerHTML = `<div class="note bad">${esc(e.message)}</div>`; return; }
  drawBatch(el, v);
  if (["QUEUED", "RUNNING"].includes(v.status) && SS.state.area === "sim" && SS.state.page === "batch") BT.timer = setTimeout(() => watch(el, id), 1500);
}
function drawBatch(el, v){
  const done = v.items.filter(i => i.status === "COMPLETED");
  const r = (i, k, d=0) => i.result && i.result[k] !== undefined && i.result[k] !== null ? fmt(i.result[k], d) : "—";
  $("#btOut", el).innerHTML = `<div class="panel"><h3>Batch <code>${v.id}</code> ${stat(v.status)}
      <span class="r">${["QUEUED","RUNNING"].includes(v.status) ? `<button class="btn" id="btCancel">Cancel</button>` : ""}
      ${v.counts.FAILED || v.counts.CANCELLED ? `<button class="btn" id="btRetry">Re-run failed</button>` : ""}
      ${v.results_available ? `<a class="btn" href="/api/v3/batch/${v.id}/report" download>Download report</a>` : ""}</span></h3>
    <div class="prog"><i style="width:${v.progress}%"></i></div>
    <p class="small">${v.total} scenarios · ${v.counts.COMPLETED} completed · ${v.counts.FAILED} failed · ${v.counts.RUNNING} running · ${v.counts.QUEUED} queued · ${v.counts.CANCELLED} cancelled · started ${esc(v.started || "—")} · finished ${esc(v.finished || "—")}</p>
    <table><tr><th>Scenario</th><th>Status</th><th class="n">Baseline ₹</th><th class="n">Plan ₹</th><th class="n">Expected saving ₹</th><th class="n">Conservative saving ₹</th><th class="n">Fallback ₹</th><th class="n">Peak import kW</th><th class="n">Evening import kWh</th><th class="n">Headroom kW</th>${v.request && v.request.network ? `<th>Run</th><th class="n">DT peak kW</th><th class="n">Feeder peak kW</th><th class="n">DISCOM net ₹/yr</th><th class="n">Site net ₹/yr</th>` : ""}<th class="n">Time</th></tr>
      ${v.items.map(i => `<tr><td><b>${esc(SITE_LABEL[i.site])}</b><div class="tiny muted">${esc(BT.opts.scenarios[i.scenario].label)} · ${esc(BT.opts.modes[i.mode])}</div>${i.error ? `<div class="tiny bad">${esc(i.error)}</div>` : ""}</td>
        <td>${stat(i.status)}</td><td class="n">${r(i, "baseline_rs")}</td><td class="n">${r(i, "optimised_rs")}</td><td class="n">${r(i, "expected_saving_rs")}</td><td class="n">${r(i, "conservative_saving_rs")}</td>
        <td class="n">${r(i, "fallback_rs")}</td><td class="n">${r(i, "peak_import_kw", 1)}</td><td class="n">${r(i, "unmanaged_evening_kwh")} → ${r(i, "evening_import_kwh")}</td><td class="n">${r(i, "headroom_kw")}</td>${v.request && v.request.network ? `<td class="tiny">${i.result && i.result.run_id ? `<code>${i.result.run_id}</code>` : "—"}</td><td class="n">${r(i, "dt_peak_kw")}</td><td class="n">${r(i, "feeder_peak_kw")}</td><td class="n ${i.result && i.result.discom_net_rs_year < 0 ? "bad" : ""}">${r(i, "discom_net_rs_year")}</td><td class="n ${i.result && i.result.site_net_rs_year < 0 ? "bad" : ""}">${r(i, "site_net_rs_year")}</td>` : ""}<td class="n small">${i.runtime_s === null ? "" : fmt(i.runtime_s, 1) + " s"}</td></tr>`).join("")}</table>
    ${done.length > 1 ? `<div class="chart short mt"><canvas id="btCmp"></canvas></div>` : ""}
    <p class="tiny muted">Results are modelled (site MILP); "completed" means feasible and validated (energy balance, contract demand, essential loads untouched, production compliance). Reference-day weather is historical.</p></div>`;
  if (done.length > 1) SS.chart("btCmp", {type:"bar", data:{labels:done.map(i => `${i.site} · ${i.scenario}`), datasets:[
    {label:"Expected saving, % of baseline", data:done.map(i => 100 * i.result.expected_saving_rs / i.result.baseline_rs), backgroundColor:"#126B4F"},
    {label:"Conservative saving, % of baseline", data:done.map(i => 100 * i.result.conservative_saving_rs / i.result.baseline_rs), backgroundColor:"#E58A2B"}]},
    options:{maintainAspectRatio:false, scales:{y:{title:{display:true, text:"% of the day's baseline cost"}}}, plugins:{legend:{position:"bottom"}}}});
  const c = $("#btCancel", el); if (c) c.onclick = async () => { await post(`/api/v3/batch/${v.id}/cancel`); watch(el, v.id); };
  const rt = $("#btRetry", el); if (rt) rt.onclick = async () => { try { await post(`/api/v3/batch/${v.id}/retry`); watch(el, v.id); } catch(e){ alert(e.message); } };
}

SS.pages["customer-tomorrow"] = tomorrowPage;
SS.pages["sim-batch"] = batchPage;
SS.tmSet = site => { TM.site = site; };
})();
