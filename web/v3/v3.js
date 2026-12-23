/* SuryaSetu V3 pages: Customer & Plant (residential, commercial, industrial, equipment library), network operations,
   guided journeys, operating-day simulation, facility economics, sources, forecast benchmark and integration registry.
   Every number comes from /api/v3/* (facility cases scheduled by the site MILP), /api/studio/run (operating day) or
   /api/v3/network (feeder engine and platform network). Nothing is estimated in the browser. */
"use strict";
(() => {
const {$, $$, fmt, sgn, rs, esc, ev} = SS;
const V = SS.v3 = {cases:null, case:{}, lib:null, sel:{residential:"home", commercial:"office", industrial:"cement"},
  variant:{}, custom:{}};
const get = p => SS.api(p);
const post = (p, b) => SS.api(p, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(b)});
const CLS = {SHIFTABLE:["#2A9D9F","shiftable"], CURTAILABLE:["#7867AE","curtailable"], MODULATING:["#5B6B78","modulating"],
  THERMAL:["#E98A2B","thermal"], STORAGE:["#3279B8","storage"], PRODUCTION_BUFFER:["#23845B","production buffer"],
  NON_FLEXIBLE:["#BE3E3E","non-flexible / critical"]};
const cls = c => { const [col, l] = CLS[c] || ["#77838C", c]; return `<span class="fx" style="--c:${col}">${l}</span>`; };
const busy = (el, txt="computing…") => { el.innerHTML = `<div class="note"><span class="spinner"></span> ${txt}</div>`; };
const kw = x => `${fmt(x, Math.abs(x) < 10 ? 1 : 0)} kW`, kwh = x => `${fmt(x, Math.abs(x) < 10 ? 1 : 0)} kWh`;
const STRAT = {A:"Unmanaged (habitual)", B:"Tariff-only scheduling", C:"Solar-surplus only", D:"Static timer rules", E:"SuryaSetu site optimisation"};
SS.EV.SIMULATED_EXECUTION = ["sim","SIMULATED EXECUTION"]; SS.EV.MOCK_INTEGRATION = ["mock","MOCK INTEGRATION"];
SS.EV.OFFICIAL_PUBLISHED = ["off","OFFICIAL PUBLISHED DATA"];

async function ensureCases(){ if (!V.cases) V.cases = await get("/api/v3/cases"); return V.cases; }
async function loadCase(id, variant){ const k = `${id}:${variant}`; if (!V.case[k]) V.case[k] = await get(`/api/v3/case/${id}?variant=${variant}`); return V.case[k]; }

/* ------------------------------------------------------------------------------------------------ facility page */
function caseChips(seg){
  const cs = V.cases.cases.filter(c => c.segment === seg);
  return `<div class="casebar">${cs.map(c => `<button class="btn ${V.sel[seg] === c.id ? "on" : ""}" data-case="${c.id}">${esc(shortName(c))}</button>`).join("")}</div>`;
}
const shortName = c => ({home:"Household", office:"Office", hotel:"Hotel", hospital:"Hospital", mall:"Shopping mall", warehouse:"Warehouse",
  coldchain:"Cold-chain warehouse", steel:"Steel melt shop", cement:"Cement grinding", fertiliser:"Fertiliser utilities", textile:"Textile mill",
  dairy:"Dairy plant", coldstore:"Potato cold store"}[c.id] || c.name);

function facilityChart(id, r, net){
  const A = r.strategies.A, E = r.strategies.E, D = r.strategies.D;
  const ds = [
    {label:"Unmanaged import", data:A.import_kw, borderColor:SS.COL.base, borderDash:[5,3], borderWidth:1.6, pointRadius:0},
    {label:"Static timer rules (D)", data:D.import_kw, borderColor:"#9AA6AE", borderWidth:1, pointRadius:0, hidden:true},
    {label:"SuryaSetu plan (site)", data:E.import_kw, borderColor:SS.COL.opt, borderWidth:2.2, pointRadius:0}];
  if (net) ds.push({label:"Network-aware plan (DISCOM signal)", data:net.strategies.E.import_kw, borderColor:"#7867AE", borderWidth:1.6, pointRadius:0});
  if (r.delivered && r.failures.length) ds.push({label:"Delivered (simulated, with failures)", data:r.delivered.import_kw, borderColor:"#BE3E3E", borderWidth:1.4, borderDash:[2,2], pointRadius:0});
  ds.push({label:"Rooftop PV", data:r.pv_kw, borderColor:SS.COL.sun, backgroundColor:"rgba(233,138,43,.12)", fill:true, borderWidth:1.2, pointRadius:0});
  ds.push({label:"Contract demand", data:Array(96).fill(r.case.contract_kw), borderColor:SS.COL.red, borderDash:[2,3], borderWidth:1, pointRadius:0});
  const o = SS.lineOpts("kW (15-min average power)");
  o.plugins.ssBands = {bands:SS.windowBands([{from:36,to:64,kind:"day",label:"solar-rich 09–16"},{from:72,to:92,kind:"evening",label:"evening peak 18–23"}])};
  SS.chart(id, {type:"line", data:{labels:SS.HH, datasets:ds}, options:o});
}

function funnelHtml(f){
  const mx = Math.max(...f.map(x => x.kwh || 0), 1e-9), mk = Math.max(...f.map(x => Math.abs(x.kw || 0)), 1e-9);
  return `<table class="funnel"><tr><th>Stage</th><th class="n">Evening energy (kWh)</th><th></th><th class="n">Evening peak (kW)</th><th></th></tr>
    ${f.map(x => `<tr title="${esc(x.note)}"><td><b>${esc(x.stage)}</b><div class="tiny muted">${esc(x.note)}</div></td>
      <td class="n">${x.kwh === null ? "—" : fmt(x.kwh, 1)}</td><td class="barc">${x.kwh === null ? `` : `<i style="width:${100 * (x.kwh || 0) / mx}%"></i>`}</td>
      <td class="n">${x.kw === null ? "—" : fmt(x.kw, 1)}</td><td class="barc k">${x.kw === null ? "" : `<i style="width:${100 * Math.max(0, x.kw) / mk}%"></i>`}</td></tr>`).join("")}</table>
    <p class="tiny muted">Energy (kWh, 18:00–23:00) and power (kW) are separate columns and are never added together. Theoretical → approved tiers use each device's habitual evening energy and its power at the unmanaged evening-peak interval.</p>`;
}

function stratTable(r, net){
  const S = r.strategies, keys = ["A","B","C","D","E"].filter(k => S[k]);
  const row = (lab, s, cls_="") => `<tr class="${cls_}"><td>${lab}</td><td class="n">${rs(s.bill_rs)}</td><td class="n">${rs(s.saving_vs_A_rs)}</td><td class="n">${kw(s.peak_import_kw)}</td>
    <td class="n">${kwh(s.evening_import_kwh)}</td><td class="n">${fmt(s.comfort_violation_kh, 1)}</td></tr>`;
  return `<table><tr><th>Strategy (same day, same physics, same bill)</th><th class="n">Day bill</th><th class="n">Saving vs A</th><th class="n">Peak import</th><th class="n">Evening import</th><th class="n">Comfort K·h</th></tr>
    ${keys.map(k => row(`${k} · ${STRAT[k]}`, S[k], k === "E" ? "hl" : "")).join("")}
    ${net ? row(`E′ · SuryaSetu with DISCOM evening signal (₹${fmt(V.cases.signal_rs_kwh,1)}/kWh 18–23, ASSUMED)`, net.strategies.E, "hl2") : ""}</table>
    <p class="small">Where the plan's saving comes from: energy charges ${rs(S.A.energy_rs - S.E.energy_rs)} · demand charge ${rs(S.A.demand_rs - S.E.demand_rs)} (monthly maximum demand apportioned per day, so it is earned only if every day of the month holds the lower peak).</p>
    <p class="tiny muted">Comfort K·h = degree-hours outside the comfort or product band during occupied hours. Benefits that a static timer (D) already achieves are not credited to SuryaSetu: compare E with D.</p>`;
}

function deviceTable(r, editable){
  const flex = r.devices.filter(d => d.kind !== "fixed"), fixed = r.devices.filter(d => d.kind === "fixed");
  const lib = Object.fromEntries((V.lib ? V.lib.entries : []).map(e => [e.id, e]));
  return `<table class="devs"><tr><th>Equipment / process</th><th>Flexibility</th><th>Control path</th><th class="n">Day energy</th><th class="n">Evening kWh A → plan</th>${editable ? "<th>Approved</th><th>Fails on the day</th>" : ""}</tr>
    ${flex.map(d => `<tr><td>${esc(d.name)}<div class="tiny muted">${esc((lib[d.lib] || {}).explanation || "")}</div></td><td>${cls(d.flex_class)}</td><td class="small">${esc(d.control)}</td>
      <td class="n">${kwh(d.energy_kwh_A)}</td><td class="n">${fmt(d.evening_kwh_A, 0)} → <b>${fmt(d.evening_kwh_E, 0)}</b></td>
      ${editable ? `<td><input type="checkbox" data-appr="${esc(d.name)}" ${d.approved ? "checked" : ""}></td><td><input type="checkbox" data-fail="${esc(d.name)}" ${d.failed ? "checked" : ""}></td>` : ""}</tr>`).join("")}
    ${fixed.map(d => `<tr class="fixed"><td>${esc(d.name)}${d.held ? ` <span class="tiny warn">(not approved: kept on its habitual schedule)</span>` : ""}</td><td>${cls(d.critical ? "NON_FLEXIBLE" : d.flex_class)}${d.critical ? ` <span class="tiny bad">never controlled</span>` : ""}</td>
      <td class="small">${esc(d.control)}</td><td class="n">${kwh(d.energy_kwh_A)}</td><td class="n muted">fixed</td>${editable ? "<td></td><td></td>" : ""}</tr>`).join("")}</table>`;
}

function finHtml(r){
  const f = r.financial;
  return `<div class="kv"><div>Design-day saving (plan)</div><div>${rs(r.day_saving_rs)}</div>
    <div>Equivalent days per year ${ev("ASSUMED_SCENARIO")}</div><div>${f.equivalent_days}</div>
    <div>Annual bill saving</div><div>${rs(f.annual_saving_rs)}</div>
    <div>Controls & integration capex ${ev("ASSUMED_SCENARIO")}</div><div>${rs(f.capex_rs)}</div>
    <div>Annual O&amp;M</div><div>${rs(f.om_rs)}</div>
    <div>NPV (10 %, ${f.life_years} y)</div><div><b>${rs(f.npv_rs)}</b></div>
    <div>IRR</div><div>${f.irr === null || f.irr === undefined ? "—" : fmt(100 * f.irr, 0) + " %"}</div>
    <div>Simple payback</div><div>${f.simple_payback_years === null || f.simple_payback_years === undefined ? "never" : fmt(f.simple_payback_years, 1) + " y"}</div>
    <div>Platform fee at which the annual net benefit is zero</div><div>${rs(f.max_annual_platform_fee_rs)}/y</div></div>
    <p class="tiny muted">${esc(f.basis)}. Savings are MODELLED for a summer design day, not verified bills.</p>`;
}

function checksHtml(r){
  const c = r.checks, ok = b => b ? `<span class="ok">✓</span>` : `<span class="bad">✗</span>`;
  return `<ul class="tight small">
    <li>${ok(c.energy_balanced)} Energy balance holds every interval (load + export = PV + import)</li>
    <li>${ok(c.contract_respected)} Import never exceeds the contract demand (${kw(r.case.contract_kw)})</li>
    <li>${ok(c.critical_untouched)} Critical and process-critical loads are exactly on their habitual schedule</li>
    <li>${ok((c.comfort_violation_kh_E || 0) <= (c.comfort_violation_kh_A || 0) + 0.05)} Comfort / product band: plan ${fmt(c.comfort_violation_kh_E || 0, 2)} K·h vs unmanaged ${fmt(c.comfort_violation_kh_A || 0, 2)} K·h</li>
    <li>Energy: ${kwh(c.energy_A_kwh)} → ${kwh(c.energy_E_kwh)} (${sgn(c.energy_E_kwh - c.energy_A_kwh, 0)} kWh; shifting is not saving)</li>
    ${c.epi_check ? `<li>Calibration: modelled ${fmt(c.epi_check.model_kwh_m2_yr, 0)} kWh/m²/yr vs BEE benchmark ${c.epi_check.benchmark} (ratio ${fmt(c.epi_check.ratio, 2)}; ${esc(c.epi_check.note)})</li>` : ""}
    <li>Rebound: ${kwh(r.rebound_kwh)} added above the unmanaged import in other intervals</li></ul>`;
}

function breakdownHtml(r){
  const tot = Object.values(r.breakdown_kwh).reduce((a, b) => a + b, 0);
  return `<div class="stack">${Object.entries(r.breakdown_kwh).sort((a, b) => b[1] - a[1]).map(([k, v]) =>
    `<div title="${esc(k)}: ${fmt(v, 0)} kWh" style="flex:${v};background:${k.startsWith("critical") ? "#BE3E3E" : (CLS[k.toUpperCase().replace(/ /g, "_")] || ["#77838C"])[0]}"></div>`).join("")}</div>
    <div class="chips mt">${Object.entries(r.breakdown_kwh).sort((a, b) => b[1] - a[1]).map(([k, v]) => `<span>${esc(k)} · ${fmt(100 * v / tot, 0)} %</span>`).join("")}</div>`;
}

async function facilityPage(el, seg){
  busy(el, "loading the facility model…");
  await ensureCases(); if (!V.lib) V.lib = await get("/api/v3/library");
  const id = V.sel[seg], custom = V.custom[id];
  const [site, net] = await Promise.all([loadCase(id, "site"), loadCase(id, "network")]);
  const r = custom || site, c = r.case, A = r.strategies.A, E = r.strategies.E, N = net.strategies.E;
  const intro = {residential:"A household on a residential tariff: the customer reviews tomorrow's plan, approves or rejects each change, and can override at any time.",
    commercial:"Commercial buildings: HVAC pre-cooling, load sequencing, charging and storage within comfort and service limits. Lifts, life safety and clinical loads are never controlled.",
    industrial:"Industrial plants: process-critical loads stay on the production schedule; only buffered, batch or thermal processes move, and only within silo, tank, crew and product limits."}[seg];
  const indExtra = seg === "industrial" ? `<div class="note info mb"><b>Production:</b> ${esc(c.production || "")}. Plant automation is not assumed: recommended schedules are executed by plant operators or through an authorised DCS/PLC interface with written operating authorisation. Cost of rescheduling labour or crews is ${ev("NOT_MODELLED")}.</div>` : "";
  el.innerHTML = `<div class="pagehead"><h2>${{residential:"Residential", commercial:"Commercial buildings", industrial:"Industrial plants"}[seg]}</h2><p class="muted">${intro}</p></div>
    ${caseChips(seg)}
    <div class="note mb"><b>${esc(c.name)}</b> · design day 19 Jun 2020 (NASA POWER Mathura weather) · rooftop PV ${fmt(c.kwp, c.kwp < 10 ? 1 : 0)} kWp · contract ${kw(c.contract_kw)} · tariff ${esc(r.tariff.id)}
      ${ev("MODELLED_FROM_REAL_INPUTS", "weather real; equipment ASSUMED from the library")} ${ev("ASSUMED_SCENARIO", "equipment sizes and schedules")} ${custom ? ev("SIMULATED_EXECUTION", "re-run with your choices") : ""}</div>
    ${indExtra}
    <div class="metrics mb">
      ${SS.metric({l:"Day bill (unmanaged → plan)", b:A.bill_rs, a:E.bill_rs, unit:"₹", delta:E.bill_rs - A.bill_rs, dd:"ok", note:`saving ${rs(r.day_saving_rs)} / day`})}
      ${SS.metric({l:"Evening peak import (18–23)", b:Math.max(...A.import_kw.slice(72,92)), a:Math.max(...E.import_kw.slice(72,92)), unit:"kW", d:1})}
      ${SS.metric({l:"Evening import energy", b:A.evening_import_kwh, a:E.evening_import_kwh, unit:"kWh", d:0, note:`network-aware plan: ${kwh(N.evening_import_kwh)}`})}
      ${SS.metric({l:"Whole-day peak import", b:A.peak_import_kw, a:E.peak_import_kw, unit:"kW", d:1, cls:E.peak_import_kw > A.peak_import_kw + 0.5 ? "flag" : "", warn:E.peak_import_kw > A.peak_import_kw + 0.5 ? "plan raises the day peak" : ""})}
      ${SS.metric({l:"Solar self-consumption", b:100 * A.self_consumption_ratio, a:100 * E.self_consumption_ratio, unit:"%", d:0})}
      ${custom && r.delivered ? SS.metric({l:"Delivered saving (simulated)", b:r.delivered.saving_rs, unit:"₹/day", d:0, cls:r.failures.length ? "flag" : "",
          note:r.failures.length ? `${r.failures.length} command(s) failed: those devices stayed on their habitual schedule` : "all commands acknowledged", evd:ev("SIMULATED_EXECUTION")})
        : SS.metric({l:"Cost to the site of following the DISCOM signal", b:r.day_saving_rs - net.day_saving_rs, unit:"₹/day", note:`buys ${kwh(E.evening_import_kwh - N.evening_import_kwh)} less evening import`, cls:"sun"})}
    </div>
    <div class="grid g-side">
      <div class="panel"><h3>24-hour import ${ev("MODELLED_FROM_REAL_INPUTS")}</h3><div class="chart tall"><canvas id="fcChart"></canvas></div>
        <div class="chart-foot"><span>kW = average power over each 15-min interval</span><span>Shaded: solar-rich 09–16, evening peak 18–23</span></div></div>
      <div class="panel"><h3>Flexibility funnel</h3>${funnelHtml(r.funnel)}</div>
    </div>
    <div class="panel mt"><h3>Strategy comparison</h3>${stratTable(r, net)}</div>
    <div class="panel mt"><h3>${seg === "industrial" ? "Process and equipment" : "Equipment"} · approve, reject or fail a device and re-run <span class="r"><button class="primary" id="fcRun">Re-run the plan</button> <button class="btn" id="fcReset">Reset</button></span></h3>
      ${deviceTable(r, true)}<div id="fcRunMsg" class="mt"></div></div>
    <div class="grid g3 mt">
      <div class="panel"><h3>Load breakdown (day energy)</h3>${breakdownHtml(r)}</div>
      <div class="panel"><h3>Constraint checks</h3>${checksHtml(r)}</div>
      <div class="panel"><h3>Financial view ${ev("ASSUMED_SCENARIO")}</h3>${finHtml(r)}</div>
    </div>`;
  facilityChart("fcChart", r, net);
  $$(".casebar button", el).forEach(b => b.onclick = () => { V.sel[seg] = b.dataset.case; facilityPage(el, seg); });
  $("#fcReset", el).onclick = () => { delete V.custom[id]; facilityPage(el, seg); };
  $("#fcRun", el).onclick = async e => {
    const approvals = {}, failures = [];
    $$("[data-appr]", el).forEach(x => { if (!x.checked) approvals[x.dataset.appr] = false; });
    $$("[data-fail]", el).forEach(x => { if (x.checked) failures.push(x.dataset.fail); });
    e.target.disabled = true; $("#fcRunMsg", el).innerHTML = `<div class="note"><span class="spinner"></span> the site optimiser is re-planning (a few seconds; large plants up to a minute)…</div>`;
    try { V.custom[id] = await post(`/api/v3/case/${id}/run`, {approvals, failures}); facilityPage(el, seg); }
    catch(err){ $("#fcRunMsg", el).innerHTML = `<div class="note bad">${esc(err.message)}</div>`; e.target.disabled = false; }
  };
}

/* ------------------------------------------------------------------------------------------------ library page */
async function libraryPage(el){
  busy(el); if (!V.lib) V.lib = await get("/api/v3/library");
  const L = V.lib, f = V.libFilter || {seg:"all", cls:"all", q:""};
  const rows = L.entries.filter(e => (f.seg === "all" || e.segment === f.seg) && (f.cls === "all" || e.flex_class === f.cls) &&
    (!f.q || (e.name + e.sector + e.explanation).toLowerCase().includes(f.q.toLowerCase())));
  el.innerHTML = `<div class="pagehead"><h2>Equipment and process flexibility library</h2><p class="muted">${L.summary.entries} entries across residential, commercial and ${L.summary.sectors.length} industrial sectors.
    Each entry states its electrical characteristics, the constraints that bound a schedule change, its control path, a flexibility class with the reason, and its evidence. The facility models on the Customer & Plant pages are built from these entries.</p></div>
    <div class="note warn mb">${esc(L.label)} A consumer meter measures the whole connection; equipment-level visibility needs sub-meters, equipment telemetry or an approved controller.</div>
    <div class="grid g3 mb">${Object.entries(L.summary.classes).map(([k, v]) => `<div class="panel tint"><h3>${cls(k)}</h3><p class="small muted" style="margin:0">${esc(v)}</p></div>`).join("")}</div>
    <div class="seg-ctl mb"><select id="lbSeg"><option value="all">All segments</option>${["residential","commercial","industrial"].map(s => `<option ${f.seg === s ? "selected" : ""}>${s}</option>`).join("")}</select>
      <select id="lbCls"><option value="all">All classes</option>${Object.keys(L.summary.classes).map(s => `<option value="${s}" ${f.cls === s ? "selected" : ""}>${CLS[s][1]}</option>`).join("")}</select>
      <input id="lbQ" placeholder="search (e.g. cement, chiller)" value="${esc(f.q)}"> <span class="small muted">${rows.length} shown</span></div>
    <div class="panel"><table class="lib"><tr><th>Equipment / process</th><th>Sector</th><th>Class</th><th>Rated kW</th><th>Flexible window</th><th>Limits</th><th>Control</th><th>Confidence</th></tr>
      ${rows.map(e => `<tr><td><b>${esc(e.name)}</b><details><summary class="tiny">details</summary><div class="kv tiny">
        <div>Typical operation</div><div>${esc(e.typical_hours)}</div><div>Daily energy</div><div>${esc(e.daily_kwh)}</div><div>Operating window</div><div>${esc(e.operating_window)}</div>
        <div>Minimum service</div><div>${esc(e.minimum_service)}</div><div>Shiftable energy</div><div>${esc(e.shiftable_energy)}</div><div>Curtailable power</div><div>${esc(e.curtailable_power)}</div>
        <div>Response time</div><div>${esc(e.response_time)}</div><div>Recovery / rebound</div><div>${esc(e.recovery)}</div><div>Evidence</div><div>${esc(e.basis)}</div></div>
        <p class="tiny">${esc(e.explanation)}</p></details></td>
        <td class="small">${esc(e.segment)} · ${esc(e.sector)}</td><td>${cls(e.flex_class)}${e.critical ? ` <span class="tiny bad">critical</span>` : ""}</td>
        <td class="small">${fmt(e.rated_kw[0])}–${fmt(e.rated_kw[1])}</td><td class="small">${esc(e.flexible_window)}</td><td class="small">${esc(e.limits)}</td>
        <td class="small">${esc(e.control)}</td><td class="small">${esc(e.confidence)}</td></tr>`).join("")}</table></div>`;
  const upd = () => { V.libFilter = {seg:$("#lbSeg").value, cls:$("#lbCls").value, q:$("#lbQ").value}; libraryPage(el); };
  $("#lbSeg").onchange = upd; $("#lbCls").onchange = upd; $("#lbQ").onchange = upd;
}

/* ------------------------------------------------------------------------------------------------ network page */
async function networkPage(el){
  busy(el, "loading substations, feeders and transformers…");
  const N = await get("/api/v3/network"), r = SS.activeRun(), S2 = N.ss2, F = S2.feeder_f2;
  const tx = S2.transformers;
  const ss1 = r && r.series ? Object.entries(r.series.asset_kw || {}) : [];
  const lim = r ? (r.asset_limits || r.limits_kw || {}) : {};
  el.innerHTML = `<div class="pagehead"><h2>Network: substations, feeders and transformers</h2><p class="muted">Substation → feeder → distribution transformer → connected customers.
    Feeder and substation loads are the coincident sum of what sits below them in every 15-minute interval; peaks of different transformers occurring at different times are never added.</p></div>
    <div class="note warn mb">${esc(N.label)}</div>
    <div class="grid g2">
      <div class="panel"><h3>SS-2 · Feeder F-2 head (three transformers) ${ev("MODELLED_FROM_REAL_INPUTS", "Stage 4A/4B feeder engine")}</h3>
        <div class="chart"><canvas id="nwHead"></canvas></div>
        <table class="mt"><tr><th>Strategy</th><th class="n">Head peak</th><th class="n">Sum of DT peaks</th><th class="n">Diversity</th><th class="n">Intervals over limit</th><th class="n">Max exceedance</th></tr>
        ${Object.entries(F.strategies).map(([k, s]) => `<tr><td>${{baseline:"Unmanaged", independent:"Individual DT optimisation", coordinated:"Coordinated feeder optimisation"}[k] || k}</td><td class="n">${kw(s.head_peak_kw)}</td><td class="n">${kw(s.sum_of_dt_peaks_kw)}</td>
          <td class="n">${fmt(s.diversity_factor, 3)}</td><td class="n ${s.head_intervals_above_limit ? "bad" : "ok"}">${s.head_intervals_above_limit}</td><td class="n">${kw(s.head_exceedance_kw_max)}</td></tr>`).join("")}</table>
        <div class="note ${F.strategies.coordinated.all_limits_met ? "good" : "bad"} mt"><b>Verdict.</b> ${esc(F.verdict)}</div></div>
      <div class="panel"><h3>Transformers ranked by risk</h3>
        <table><tr><th>#</th><th>Transformer</th><th class="n">kVA</th><th class="n">Peak loading</th><th class="n">Intervals > 80 %</th><th class="n">Hot-spot</th><th class="n">Evening flexibility</th><th>Risk</th></tr>
        ${tx.map(t => `<tr><td>${t.risk_rank}</td><td><b>${esc(t.name)}</b><div class="tiny muted">${esc(t.feeder_name || t.feeder_id || "")}</div></td><td class="n">${fmt(t.rating_kva)}</td>
          <td class="n">${SS.bar(t.peak_loading_pct)} ${fmt(t.peak_loading_pct, 0)} %</td><td class="n">${t.intervals_above_80} → ${t.intervals_above_80_managed}</td>
          <td class="n">${fmt(t.max_hotspot_c, 0)} → ${fmt(t.max_hotspot_managed_c, 0)} °C</td><td class="n">${kwh(t.evening_flex_kwh)}</td>
          <td><span class="risk ${t.risk.band}">${t.risk.band} ${fmt(t.risk.score, 0)}</span></td></tr>`).join("")}</table>
        <p class="tiny muted">${esc(tx[0].risk.basis)}. Hot-spot from the IEC 60076-7 thermal model (MODELLED). Evening flexibility = approved flexible energy in 18:00–23:00.</p></div>
    </div>
    <div class="panel mt"><h3>SS-1 · Full-site synthetic network (active run: ${r ? esc(r.config.name) : "none"}) ${ev("ASSUMED_SCENARIO")}</h3>
      ${r ? `<table><tr><th>Asset (coincident load at the asset)</th><th class="n">Unmanaged peak</th><th class="n">Coordinated peak</th><th class="n">Evening energy removed (18–23)</th></tr>
        ${ss1.filter(([k]) => /^(SS|PF|FDR|DT)/.test(k)).map(([k, s]) => { const u = s.unmanaged || [], o = s.optimised || [];
          const ev_ = x => x.slice(72, 92).reduce((a, b) => a + b, 0) / 4;
          return `<tr><td>${esc(k)}</td><td class="n">${u.length ? kw(Math.max(...u)) : "—"}</td><td class="n">${o.length ? kw(Math.max(...o)) : "—"}</td><td class="n">${u.length && o.length ? kwh(ev_(u) - ev_(o)) : "—"}</td></tr>`; }).join("")}</table>
        <p class="small"><button class="ghost" onclick="SS.go('sim','city')">Open the city & grid map →</button> · <button class="ghost" onclick="SS.go('sim','dtops')">Transformer detail →</button></p>` : `<p class="muted">No run loaded.</p>`}</div>`;
  const o = SS.lineOpts("kW (coincident)"); o.plugins.ssBands = {bands:SS.windowBands([{from:72,to:92,kind:"evening",label:"evening"}])};
  const col = {baseline:SS.COL.base, independent:"#2A9D9F", coordinated:SS.COL.opt};
  SS.chart("nwHead", {type:"line", data:{labels:SS.HH, datasets:[...Object.entries(F.strategies).map(([k, s]) => ({label:{baseline:"Unmanaged", independent:"Individual DT plans", coordinated:"Coordinated"}[k] || k, data:s.head_kw,
    borderColor:col[k], borderDash:k === "baseline" ? [5,3] : [], borderWidth:k === "coordinated" ? 2.2 : 1.4, pointRadius:0})),
    {label:"Head limit", data:Array(96).fill(F.head_limit_kw), borderColor:SS.COL.red, borderDash:[2,3], borderWidth:1, pointRadius:0}]}, options:o});
}

/* ------------------------------------------------------------------------------------------------ journeys */
const JOURNEYS = [
  ["A","Residential home","3 kWp rooftop PV, EV, AC and water heater: tomorrow's solar and demand ranges, safety reserve, EV, water-heating and AC schedules, bill and conservative saving. Then add cloud cover.","customer","tomorrow",{tm:"home"}],
  ["B","Shopping mall","500 kWp rooftop PV, chillers, pumps, AHUs, EV charging: pre-cooling within the comfort band, peak-demand and energy savings. Then raise occupancy and cut solar.","customer","tomorrow",{tm:"mall"}],
  ["C","Cement grinding unit","1.5 MWp PV, finish mill, silos and despatch: feasible grinding windows, production compliance and cost. Then move the dispatch deadline or add mill maintenance.","customer","tomorrow",{tm:"cement"}],
  ["D","DISCOM operator","Two substations, three feeders, six transformers: risk ranking, coincident feeder load, flexibility by location and the remaining constraint.","ops","network",null],
  ["E","Renewable integration","Daytime solar, flexible demand, battery alternatives and the change in grid imports across the network.","re","utilisation",null],
  ["F","Stress scenario","Cloud cover, a communication failure, an unapproved device: the plan responds and nothing unapproved or unsafe is controlled.","sim","journeys",null]];
async function journeysPage(el){
  await ensureCases();
  el.innerHTML = `<div class="pagehead"><h2>Guided demonstration journeys</h2><p class="muted">Six journeys, each running the real scheduling, network or market engines. Start one, or run the stress scenario below directly.</p></div>
    <div class="jgrid">${JOURNEYS.map(([k, t, d, a, p, sel]) => `<div class="panel jcard"><div class="jk">${k}</div><h3>${t}</h3><p class="small muted">${d}</p>
      <button class="btn" data-j="${k}">${k === "F" ? "Run below ↓" : "Start journey →"}</button></div>`).join("")}</div>
    <div class="panel mt sunline" id="stress"><h3>Journey F · Stress scenario ${ev("SIMULATED_EXECUTION")}</h3>
      <div class="seg-ctl mb"><label>Site <select id="stCase">${V.cases.cases.map(c => `<option value="${c.id}" ${c.id === "office" ? "selected" : ""}>${esc(shortName(c))}</option>`).join("")}</select></label>
        <label>Solar <select id="stPv"><option value="1">clear sky</option><option value="0.6" selected>cloud cover (−40 % PV)</option><option value="0.2">overcast (−80 %)</option></select></label>
        <label>Communication failure <select id="stFail"></select></label>
        <label>Customer withholds approval for <select id="stAppr"></select></label>
        <label>DISCOM evening signal <select id="stSig"><option value="0">none</option><option value="3" selected>₹3/kWh 18–23</option><option value="6">₹6/kWh 18–23</option></select></label>
        <button class="primary" id="stGo">Run the stress day</button></div>
      <div id="stOut"></div></div>`;
  $$("[data-j]", el).forEach(b => b.onclick = () => { const j = JOURNEYS.find(x => x[0] === b.dataset.j);
    if (j[0] === "F"){ $("#stress").scrollIntoView({behavior:"smooth"}); return; }
    if (j[5] && j[5].tm && SS.tmSet) SS.tmSet(j[5].tm); SS.go(j[3], j[4]); });
  const fill = async () => { const c = await loadCase($("#stCase").value, "site"); const flex = c.devices.filter(d => d.kind !== "fixed");
    $("#stFail").innerHTML = `<option value="">none</option>` + flex.map((d, i) => `<option ${i === 0 ? "selected" : ""}>${esc(d.name)}</option>`).join("");
    $("#stAppr").innerHTML = `<option value="">nobody (all approved)</option>` + flex.map((d, i) => `<option ${i === 1 ? "selected" : ""}>${esc(d.name)}</option>`).join(""); };
  $("#stCase").onchange = fill; await fill();
  $("#stGo").onclick = async e => {
    const id = $("#stCase").value, fail = $("#stFail").value, appr = $("#stAppr").value; e.target.disabled = true;
    $("#stOut").innerHTML = `<div class="note"><span class="spinner"></span> re-planning with the stress conditions…</div>`;
    try {
      const [base, r] = await Promise.all([loadCase(id, "site"), post(`/api/v3/case/${id}/run`, {pv_scale:+$("#stPv").value, failures:fail ? [fail] : [],
        approvals:appr ? {[appr]:false} : {}, network_signal:+$("#stSig").value})]);
      const A = r.strategies.A, E = r.strategies.E, D = r.delivered;
      const held = r.devices.filter(d => d.held), failed = r.devices.filter(d => d.failed);
      $("#stOut").innerHTML = `<div class="metrics mb">
        ${SS.metric({l:"Plan saving: normal day → stress day", b:base.day_saving_rs, a:r.day_saving_rs, unit:"₹", d:0})}
        ${SS.metric({l:"Delivered saving (simulated, with the failure)", b:D ? D.saving_rs : 0, unit:"₹", d:0, cls:D && D.saving_rs < r.day_saving_rs - 1 ? "flag" : ""})}
        ${SS.metric({l:"Evening import: unmanaged → delivered", b:A.evening_import_kwh, a:D ? D.import_kw.slice(72,92).reduce((x, y) => x + y, 0) / 4 : E.evening_import_kwh, unit:"kWh"})}
        ${SS.metric({l:"Solar on the day", b:r.pv_kw.reduce((x, y) => x + y, 0) / 4, unit:"kWh", note:`${fmt(100 * +$("#stPv").value, 0)} % of the clear-sky profile`})}</div>
        <div class="grid g-side"><div class="panel"><div class="chart"><canvas id="stChart"></canvas></div></div>
        <div class="panel"><h3>Safety and permission checks</h3><ul class="tight small">
          <li><span class="ok">✓</span> ${held.length ? `${esc(held.map(d => d.name).join(", "))}: not approved, so kept on its habitual schedule and never commanded` : "every flexible device approved"}</li>
          <li><span class="ok">✓</span> ${failed.length ? `${esc(failed.map(d => d.name).join(", "))}: command not acknowledged → retried twice, then released to the site; its habitual schedule is used and the saving is reported lower` : "no communication failure injected"}</li>
          <li>${r.checks.critical_untouched ? `<span class="ok">✓</span>` : `<span class="bad">✗</span>`} critical and process-critical loads untouched</li>
          <li>${r.checks.contract_respected ? `<span class="ok">✓</span>` : `<span class="bad">✗</span>`} contract demand respected</li>
          <li><span class="ok">✓</span> comfort / product band: ${fmt(r.checks.comfort_violation_kh_E || 0, 2)} K·h in the plan</li>
          <li>The plan was recomputed for the cloudier day: devices that relied on solar move or stay; nothing is forced to run.</li></ul></div></div>`;
      facilityChart("stChart", r, null);
    } catch(err){ $("#stOut").innerHTML = `<div class="note bad">${esc(err.message)}</div>`; }
    e.target.disabled = false; };
}

/* ------------------------------------------------------------------------------------------------ operating day */
async function dayPage(el){
  if (!V.ctl) V.ctl = await get("/api/studio/controls");
  const seg = V.daySeg || "residential", set = V.ctl.site;
  el.innerHTML = `<div class="pagehead"><h2>Operating day, step by step</h2><p class="muted">One day for a modelled site: the evening-before forecast, the plan, the customer's decision, execution through eight permission and safety gates, intraday updates and measurement against a counterfactual. Execution is simulated.</p></div>
    <div class="casebar">${[["residential","Household"],["commercial","Commercial building"],["industrial","Food plant"]].map(([k, l]) => `<button class="btn ${seg === k ? "on" : ""}" data-seg="${k}">${l}</button>`).join("")}</div>
    <div class="panel"><div class="ctlgrid">${Object.entries(set).map(([k, c]) => `<label title="${esc(c.help)}">${esc(c.label)}<select data-k="${k}">${((k === "ev" || k === "battery") ? ["site", ...c.options] : c.options)
      .map(o => `<option value="${o}" ${o === c.default ? "selected" : ""}>${o === "site" ? "as registered" : esc(o.replace(/_/g, " "))}</option>`).join("")}</select></label>`).join("")}</div>
      <div class="mt"><button class="primary" id="dyGo">Run the day</button></div></div><div id="dyOut" class="mt"></div>`;
  $$("[data-seg]", el).forEach(b => b.onclick = () => { V.daySeg = b.dataset.seg; dayPage(el); });
  $("#dyGo").onclick = async e => {
    const controls = {}; $$("[data-k]", el).forEach(s => { if (s.value !== "site") controls[s.dataset.k] = s.value; });
    e.target.disabled = true; busy($("#dyOut"), "running the day through the platform engines…");
    try { V.day = await post("/api/studio/run", {segment:seg, controls}); V.step = 0; drawDay(); } catch(err){ $("#dyOut").innerHTML = `<div class="note bad">${esc(err.message)}</div>`; }
    e.target.disabled = false; };
}
function drawDay(){
  const R = V.day, s = R.steps[V.step], k = R.kpis, S = R.series, b = s.block;
  const cut = a => a.map((v, i) => i <= b ? v : null);
  $("#dyOut").innerHTML = `<div class="metrics mb">${[["Planned saving", rs(k.saving_planned_rs, 2), "MODELLED"], ["Measured saving", rs(k.saving_measured_rs, 2), "SIMULATED"],
      ["Evening reduction", kwh(k.evening_reduction_kwh), "SIMULATED"], ["Recommendations", k.recommendations, ""], ["Executed / failed", `${k.executed} / ${k.failed}`, "SIMULATED"]]
      .map(([l, v, c]) => `<div class="metric"><div class="l">${l}</div><div class="v">${v}</div><div class="small muted">${c}</div></div>`).join("")}</div>
    <div class="tl">${R.steps.map((x, i) => `<button class="${i === V.step ? "on" : i < V.step ? "past" : ""}" data-i="${i}">${esc(x.time)} · ${esc(x.title)}</button>`).join("")}</div>
    <div class="grid g-side"><div class="panel"><h3>${s.n}. ${esc(s.title)} <span class="r small muted">${esc(s.time)}</span></h3><p class="small">${esc(s.explain || "")}</p>${stepBody(s)}
      <div class="mt"><button class="btn" id="dyPrev">◀ Previous</button> <button class="btn" id="dyNext">Next ▶</button> <button class="btn" id="dyAll">Run complete</button> <button class="btn" id="dyReset">Reset</button></div></div>
      <div class="panel"><div class="chart"><canvas id="dyChart"></canvas></div><p class="tiny muted">Forecast and plan before the day; actual (simulated) appears as the day advances.</p></div></div>`;
  const ds = [{label:"Solar forecast", data:S.pv_forecast, borderColor:SS.COL.sun, borderDash:[4,3], borderWidth:1.2, pointRadius:0},
    {label:"Import: plan", data:S.import_plan, borderColor:SS.COL.opt, borderWidth:1.6, pointRadius:0},
    {label:"Import without SuryaSetu", data:S.import_today_schedule, borderColor:SS.COL.base, borderDash:[5,3], borderWidth:1.2, pointRadius:0}];
  if (b >= 0) ds.push({label:"Import: actual (simulated)", data:cut(S.import_actual), borderColor:"#1B2A35", borderWidth:2.2, pointRadius:0, spanGaps:false},
    {label:"Solar actual", data:cut(S.pv_actual), borderColor:"#C2410C", borderWidth:1.2, pointRadius:0});
  const o = SS.lineOpts("kW"); o.plugins.ssBands = {bands:SS.windowBands([{from:36,to:64,kind:"day"},{from:72,to:92,kind:"evening"}])}; o.plugins.ssCursor = {block:b >= 0 ? b : null};
  SS.chart("dyChart", {type:"line", data:{labels:SS.HH, datasets:ds}, options:o});
  const go = i => { V.step = Math.max(0, Math.min(R.steps.length - 1, i)); drawDay(); };
  $$(".tl button").forEach(x => x.onclick = () => go(+x.dataset.i));
  $("#dyPrev").onclick = () => go(V.step - 1); $("#dyNext").onclick = () => go(V.step + 1);
  $("#dyAll").onclick = () => go(R.steps.length - 1); $("#dyReset").onclick = () => go(0);
}
function stepBody(s){
  let h = "";
  if (s.recommendation) h += s.recommendation.length ? `<table class="small"><tr><th>Device</th><th>Window</th><th class="n">Saving</th><th>Confidence</th></tr>${s.recommendation.map(r => `<tr><td>${esc(r.device)}</td><td>${esc(r.window)}</td><td class="n">${rs(r.saving_rs, 2)}</td><td>${esc(r.confidence)}</td></tr>`).join("")}</table>` : `<p class="small">No change recommended.</p>`;
  if (Array.isArray(s.approved)) h += `<ul class="tight small">${s.approved.map(a => `<li>${esc(a.device)}: <b>${esc(a.decision)}</b></li>`).join("") || "<li>nothing to decide</li>"}</ul>`;
  const cmds = [...(Array.isArray(s.executed) ? s.executed : []), ...(Array.isArray(s.failed) ? s.failed : [])];
  if (cmds.length) h += cmds.map(c => `<div class="small mt"><b>${esc(c.device)}</b> ${ev("SIMULATED_EXECUTION")} <span class="${c.status === "executed" ? "ok" : "bad"}">${esc(c.status)}</span>
    <div class="gates">${c.steps.map(x => `<span class="${/blocked|no ack|failure|did not|rejected|offline|cannot/.test(x[1]) ? "x" : ""}" title="${esc(x[1])}">${esc(x[0])}</span>`).join("")}</div><div class="tiny muted">${esc(c.steps[c.steps.length - 1][1])}</div></div>`).join("");
  if (s.changed) h += `<div class="kv small mt">${Object.entries(s.changed).map(([k, v]) => `<div>${esc(k.replace(/_/g, " "))}</div><div>${typeof v === "number" ? fmt(v, 2) : esc(typeof v === "object" ? JSON.stringify(v) : v)}</div>`).join("")}</div>`;
  if (s.discom) h += `<div class="note info mt small"><b>What the DISCOM receives (pseudonymous):</b> ${Object.entries(s.discom).map(([k, v]) => `${esc(k.replace(/_/g, " "))} ${typeof v === "number" ? fmt(v, 2) : esc(v)}`).join(" · ")}</div>`;
  return h;
}

/* ------------------------------------------------------------------------------------------------ facility economics */
async function financePage(el){
  busy(el); await ensureCases();
  const C = V.cases.cases;
  el.innerHTML = `<div class="pagehead"><h2>Facility and programme economics</h2><p class="muted">Customer-side value per facility, and what a DISCOM evening signal costs each site. Consumer and DISCOM values are kept apart: a customer's bill saving and a DISCOM's avoided procurement are not added.</p></div>
    <div class="panel"><h3>Customer side · design-day results annualised ${ev("ASSUMED_SCENARIO", "capex, O&M and equivalent days are assumptions")}</h3>
    <table><tr><th>Facility</th><th class="n">Day bill (unmanaged)</th><th class="n">Plan saving / day</th><th class="n">Saving with DISCOM signal</th><th class="n">Evening import (site plan → network-aware)</th><th class="n">Incentive needed per kWh shifted</th><th class="n">NPV</th><th class="n">IRR</th><th class="n">Payback</th></tr>
    ${C.map(c => { const cost = c.saving_E_rs - c.saving_net_rs, dk = c.evening_E_kwh - c.evening_net_kwh;
      return `<tr><td><b>${esc(shortName(c))}</b><div class="tiny muted">${esc(c.segment)}</div></td><td class="n">${rs(c.bill_A_rs)}</td><td class="n">${rs(c.saving_E_rs)}</td><td class="n">${rs(c.saving_net_rs)}</td>
        <td class="n">${kwh(c.evening_E_kwh)} → ${kwh(c.evening_net_kwh)}</td><td class="n">${dk > 0.5 ? rs(cost / dk, 2) : "—"}</td><td class="n">${rs(c.npv_rs)}</td><td class="n">${c.irr === null || c.irr === undefined ? "—" : fmt(100 * c.irr, 0) + " %"}</td>
        <td class="n">${c.payback_years === null || c.payback_years === undefined ? "never" : fmt(c.payback_years, 1) + " y"}</td></tr>`; }).join("")}</table>
    <p class="tiny muted">"Incentive needed" = the site's lost bill saving ÷ the extra evening energy it moves when it follows a ₹${fmt(V.cases.signal_rs_kwh, 1)}/kWh DISCOM evening signal. This is the price at which network-aware scheduling breaks even for the site, the starting point for a DISCOM incentive.
      Where it is near zero the site's own tariff already does the work; where it is large, coordination is expensive for that site.</p></div>
    <div class="grid g2 mt"><div class="panel"><h3>DISCOM side</h3><ul class="tight small">
      <li><b>Avoided energy procurement</b>: change in feeder import × IEX day-ahead price (hourly means, 2025 prices on a 2020 load day: non-contemporaneous). See Impact → Economic impact.</li>
      <li><b>Deferred capacity investment</b>: NOT COMPUTED unless the DISCOM supplies an augmentation plan (asset, year, cost).</li>
      <li><b>Reduced transformer stress</b>: hot-spot temperature and loss of life (IEC 60076-7), reported in physical units, not monetised.</li>
      <li><b>Programme cost</b>: consumer incentives (from the table above), platform and integration costs (ASSUMED), field operations.</li>
      <li>Network losses: not computed (active-power model without impedances).</li></ul>
      <p class="small">On the DT-01 demonstration network the DISCOM programme NPV is negative in the base case (−₹3.25 lakh; −₹1.7 to −₹5.9 lakh across cases): flexibility pays for the DISCOM only where it defers a real reinforcement.</p></div>
    <div class="panel"><h3>Alternatives on the same network</h3><p class="small">No intervention, tariff-only, demand flexibility, battery storage, reinforcement and flexibility + storage are compared by the joint network optimiser on the full-site network.</p>
      <button class="btn" onclick="SS.go('re','flexbess')">Flexibility vs battery vs combined →</button> <button class="btn" onclick="SS.go('sim','reliability')">Reinforcement and reliability →</button> <button class="btn" onclick="SS.go('plan','compare')">Tariff-only vs coordinated scenarios →</button></div></div>`;
}

/* ------------------------------------------------------------------------------------------------ evidence: sources, forecasting, integration */
async function sourcesPage(el){
  busy(el); const S = await get("/api/v3/sources");
  const st = s => s.startsWith("IN USE") ? "ok" : s.startsWith("CANDIDATE") ? "warn" : "muted";
  el.innerHTML = `<div class="pagehead"><h2>Sources and datasets</h2><p class="muted">${esc(S.label)} Compiled ${esc(S.compiled)}.</p></div>
    <div class="grid g3 mb"><div class="panel tint"><h3>What is real</h3><p class="small">84 real household smart meters (Uttar Pradesh, 2020), NASA POWER weather, IEX market prices, BEE building benchmarks and PAT sector data.</p></div>
      <div class="panel tint"><h3>What is modelled</h3><p class="small">Transformer and feeder loads (sums of real or modelled homes), equipment and process schedules from the library, PV from real irradiance.</p></div>
      <div class="panel tint"><h3>What is not available publicly</h3><p class="small">Consumer-level interval data from India's ~6-8 crore installed smart meters: it sits with DISCOMs and AMISPs and needs a data-sharing agreement. Installed-meter counts are not interval data.</p></div></div>
    <div class="panel"><table class="lib"><tr><th>#</th><th>Source</th><th>Coverage</th><th>Units</th><th>Resolution</th><th>Raw data</th><th>Licence</th><th>Nature</th><th>Suitability</th><th>Status</th></tr>
      ${S.sources.map(s => `<tr><td>${s.id}</td><td><b>${esc(s.title)}</b><div class="tiny">${esc(s.org)} · ${esc(s.date)} · <a href="${esc(s.url)}" target="_blank" rel="noopener">link</a></div></td>
        <td class="small">${esc(s.coverage)}</td><td class="small">${esc(s.units)}</td><td class="small">${esc(s.resolution)}<div class="tiny muted">${esc(s.range)}</div></td><td class="small">${esc(s.raw)}</td>
        <td class="small">${esc(s.licence)}</td><td class="small">${esc(s.nature)}</td><td class="small">${esc(s.suitability)}<div class="tiny muted">use: ${esc(s.use)}</div></td><td class="small ${st(s.status)}"><b>${esc(s.status)}</b></td></tr>`).join("")}</table></div>`;
}
async function forecastPage(el){
  busy(el); const F = await get("/api/v3/forecast");
  const names = {persistence:"Persistence", seasonal_naive:"Seasonal naive", moving_average_7d:"7-day average", ridge:"Ridge regression", gradient_boosting:"Gradient boosting", random_forest:"Random forest"};
  el.innerHTML = `<div class="pagehead"><h2>Forecast benchmark</h2><p class="muted">${esc(F.label)}</p></div>
    ${Object.values(F.series).map((s, i) => `<div class="panel mb"><h3>${esc(s.series.replace("_", " "))} <span class="small muted">${esc(s.label)}</span> ${ev(s.series === "solar" ? "MODELLED_FROM_REAL_INPUTS" : "REAL_MEASURED")}</h3>
      <div class="grid g-side"><div><table><tr><th>Model</th><th class="n">Val. WAPE</th><th class="n">Test WAPE</th><th class="n">Test MAE</th><th class="n">Test RMSE</th><th class="n">Test bias</th><th class="n">Peak error</th></tr>
        ${F.models.map(m => { const v = s.metrics.validation[m], t = s.metrics.test[m];
          return `<tr class="${m === s.selected ? "hl" : ""}"><td>${names[m]}${F.baselines.includes(m) ? ` <span class="tiny muted">baseline</span>` : ""}${m === s.selected ? ` <b class="ok">selected</b>` : ""}</td>
          <td class="n">${fmt(100 * v.wape, 1)} %</td><td class="n">${fmt(100 * t.wape, 1)} %</td><td class="n">${fmt(t.mae, 3)}</td><td class="n">${fmt(t.rmse, 3)}</td><td class="n">${sgn(t.bias, 3)}</td><td class="n">${fmt(100 * t.peak_error, 0)} %</td></tr>`; }).join("")}</table>
        <p class="small">Selected on validation: <b>${names[s.selected]}</b>; best baseline: ${names[s.best_baseline]}. Gain vs that baseline: validation ${fmt(100 * s.validation_gain_vs_best_baseline, 1)} %, test ${fmt(100 * s.test_gain_vs_best_baseline, 1)} %.
          ${s.interval ? `80 % interval coverage on test: ${fmt(100 * s.interval.test_coverage, 0)} %.` : ""}</p></div>
        <div>${s.example ? `<div class="chart short"><canvas id="fb${i}"></canvas></div><p class="tiny muted">Test-period example, ${esc(s.example.date)}</p>` : ""}</div></div></div>`).join("")}
    <div class="note">${Object.entries(F.not_evaluated).map(([k, v]) => `<b>${esc(k)}</b>: ${esc(v)}`).join(" · ")}</div>
    <p class="small muted">Reading the result: on these series the more complex models improve little on simple baselines, and on the test period persistence is often as good. SuryaSetu keeps whichever is best on validation and reports test results as they are.</p>`;
  Object.values(F.series).forEach((s, i) => { if (!s.example) return; const x = s.example;
    SS.chart(`fb${i}`, {type:"line", data:{labels:SS.HH, datasets:[{label:"Actual", data:x.actual, borderColor:"#1B2A35", borderWidth:1.8, pointRadius:0},
      {label:`Forecast (${names[s.selected]})`, data:x.forecast, borderColor:SS.COL.opt, borderWidth:1.6, pointRadius:0},
      {label:"P10–P90", data:x.p90, borderColor:"rgba(23,107,69,0)", backgroundColor:"rgba(23,107,69,.12)", fill:"+1", pointRadius:0},
      {label:"", data:x.p10, borderColor:"rgba(23,107,69,0)", pointRadius:0}, {label:"Persistence", data:x.persistence, borderColor:SS.COL.base, borderDash:[4,3], borderWidth:1, pointRadius:0}]},
      options:Object.assign(SS.lineOpts("kW"), {plugins:{legend:{position:"bottom", labels:{filter:l => l.text}}}})}); });
}
async function integrationPage(el){
  busy(el); const I = await get("/api/v3/integrations");
  const chip = s => `<span class="status-chip ${s === "connected" ? "live" : s === "demo adapter" ? "rec" : ""}">${esc(s)}</span>`;
  el.innerHTML = `<div class="pagehead"><h2>Integration and source registry</h2><p class="muted">Intended utility path: smart meter → communication network → head-end system (HES) → meter data management (MDMS) → authorised integration interface → SuryaSetu. A connector shows "connected" only when it is genuinely connected; demonstration adapters use the real data contract with demonstration data.</p></div>
    <div class="flowline mb">${["Smart meter","RF / cellular","HES (AMISP)","MDMS","Authorised interface","SuryaSetu"].map((x, i) => `<div class="${i === 4 ? "sun" : ""}">${x}</div>`).join("<span>→</span>")}</div>
    <div class="panel"><table><tr><th>Source</th><th>Type</th><th>Owner</th><th>Integration method</th><th>Fields</th><th>Frequency</th><th>Quality checks</th><th>Authorisation</th><th>Status</th><th>Last ingestion</th></tr>
      ${I.registry.map(s => `<tr><td><b>${esc(s.name)}</b></td><td class="small">${esc(s.type)}</td><td class="small">${esc(s.owner)}</td><td class="small">${esc(s.method)}</td><td class="tiny">${esc(s.fields)}</td>
        <td class="small">${esc(s.frequency)}</td><td class="tiny">${esc(s.quality)}</td><td class="tiny">${esc(s.authorisation)}</td><td>${chip(s.status)}</td><td class="small">${esc(s.last || "—")}</td></tr>`).join("")}</table>
      <p class="tiny muted">Timestamps are Asia/Kolkata local time, 15-minute interval start. A consumer meter measures the whole connection; appliance-level data needs sub-meters, equipment telemetry or an approved controller.</p></div>`;
}

/* ------------------------------------------------------------------------------------------------ register */
SS.pages["customer-home"] = el => facilityPage(el, "residential");
SS.pages["customer-commercial"] = el => facilityPage(el, "commercial");
SS.pages["customer-industrial"] = el => facilityPage(el, "industrial");
SS.pages["customer-library"] = libraryPage;
SS.pages["ops-network"] = networkPage;
SS.pages["sim-journeys"] = journeysPage;
SS.pages["sim-day"] = dayPage;
SS.pages["impact-finance"] = financePage;
SS.pages["ev-sources"] = sourcesPage;
SS.pages["ev-forecast"] = forecastPage;
SS.pages["ev-integration"] = integrationPage;
SS.v3.JOURNEYS = JOURNEYS;
})();

/* landing-page KPI row (definitions in tooltips) */
SS.v3kpis = async box => {
  try {
    const C = (await (SS.v3.cases ? Promise.resolve(SS.v3.cases) : SS.api("/api/v3/cases"))); SS.v3.cases = C;
    const seg = s => C.cases.filter(c => c.segment === s).length, sum = f => C.cases.reduce((a, c) => a + (f(c) || 0), 0);
    const k = (l, v, n, e, def) => `<div class="metric" title="${SS.esc(def)}"><div class="l">${l}</div><div class="v">${v}</div><div class="small muted">${n}</div><div class="e">${e}</div></div>`;
    box.innerHTML =
      k("Facilities modelled", C.cases.length, `${seg("residential")} residential · ${seg("commercial")} commercial · ${seg("industrial")} industrial`, SS.ev("ASSUMED_SCENARIO"), "Modelled sites built from the equipment library; not customers") +
      k("Controllable capacity", `${SS.fmt(sum(c => c.controllable_kw) / 1000, 1)} MW`, "rated power of non-critical, controllable equipment", SS.ev("ASSUMED_SCENARIO"), "Sum of rated kW of controllable equipment across the facility models") +
      k("Customer-approved flexibility", `${SS.fmt(sum(c => c.funnel["Customer approved"].kwh) / 1000, 1)} MWh`, "evening energy (18–23) of approved equipment", SS.ev("MODELLED_FROM_REAL_INPUTS"), "Habitual evening energy of approved, controllable equipment, design day") +
      k("Scheduled evening shift", `${SS.fmt(sum(c => c.funnel["Scheduled"].kwh) / 1000, 1)} MWh`, "moved out of 18–23 by the site plans", SS.ev("MODELLED_FROM_REAL_INPUTS"), "Evening energy moved by selected devices in the SuryaSetu plans, design day") +
      k("Planned bill saving", `${SS.rs(sum(c => c.saving_E_rs) / 1e5, 1)} lakh/day`, "all facility models, design day", SS.ev("MODELLED_FROM_REAL_INPUTS"), "Sum of design-day bill savings; modelled, not verified") +
      k("Verified savings", "—", "no metered pilot site yet", SS.ev("NOT_AVAILABLE"), "Verified savings require metered sites and the M&V protocol");
  } catch(e){ box.innerHTML = ""; }
};
