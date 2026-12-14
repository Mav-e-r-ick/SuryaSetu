/* Renewable Energy & Market Opportunity area (Stage 12). Five pages, every figure from /api/re/*:
   A utilisation (/api/re/national, /api/re/absorption), B procurement (/api/re/procurement), C flexibility vs BESS
   (/api/re/flexbess), D adoption & incentives (/api/re/adoption), E demand-response & procurement risk (/api/re/risk).
   Levels A (national), B (contracted / market) and C (local PV) are never merged. Aggregate data only. */
"use strict";
(() => {
const {$, fmt, sgn, rs, esc, ev} = SS;
const C = SS.COL;
const st = SS.state;
st.pf = st.pf || null; st.inc = st.inc || {}; st.riskScen = st.riskScen || "R100";
const cache = {};
const get = async url => cache[url] || (cache[url] = await SS.api(url));
const run = () => SS.activeRun();
const loading = el => { el.innerHTML = `<div class="empty"><span class="spinner"></span> loading from the backend…</div>`; };
const HOURS = Array.from({length:24}, (_, h) => String(h).padStart(2, "0") + ":00");
const qs = o => Object.entries(o || {}).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");
const pfq = () => qs(st.pf || {});
const k1 = (x, d=0) => fmt(x, d) + " kWh";
const val = (v, d=0, unit="") => v === null || v === undefined ? `<span class="warn">—</span>` : fmt(v, d) + unit;
const noRun = el => { el.innerHTML = `<div class="note warn">No active full-site run. Open <a href="#sim/studio">Simulation Studio</a> first.</div>`; };
const role = `<div class="note info mb"><b>Decision support, not trading.</b> SuryaSetu is a market-position planning and decision-support system.
  It is not an exchange trading member, places no bids and computes no trading profit.</div>`;

const PF_LABEL = {conventional_block_share:"Conventional block (× baseline mean import)", conventional_min_share:"Conventional technical minimum (× block)",
  re_contract_energy_share:"Contracted solar (× baseline daily import)", green_target_share:"Green-procurement target (share of drawal)",
  planning_factor:"Planning factor (expected ÷ confirmed)", rtm_price_stress_pct:"RTM price stress (%, capped at ₹10/kWh)",
  contracted_avoidable_share:"Avoidable share of contracted energy charge", allow_sale:"Allow sale of surplus (DAM / RTM)"};
async function pfPanel(onApply){
  const N = await get("/api/re/national");
  st.pf = st.pf || Object.assign({}, N.portfolio_default);
  return {html:`<details class="panel mt" id="pfBox"><summary><b>Contracted portfolio and market settings</b> ${ev("ASSUMED_SCENARIO")}
    <span class="small muted">no DISCOM contract data exists; these are your scenario parameters</span></summary>
    <div class="pf mt">${Object.keys(N.portfolio_default).map(k => k === "allow_sale"
      ? `<label><span>${PF_LABEL[k]}</span><span><input type="checkbox" data-k="${k}" ${st.pf[k] ? "checked" : ""}> allowed</span></label>`
      : `<label><span>${PF_LABEL[k] || k}</span><input type="number" step="0.05" data-k="${k}" value="${st.pf[k]}"></label>`).join("")}</div>
    <p class="small muted mt">${esc(N.portfolio_label)}</p><button class="primary" id="pfApply">Apply</button> <span class="small" id="pfErr"></span></details>`,
    bind(){ const b = $("#pfApply"); if (!b) return; b.onclick = () => {
      const o = {}; document.querySelectorAll("#pfBox [data-k]").forEach(i => { o[i.dataset.k] = i.type === "checkbox" ? i.checked : Number(i.value); });
      st.pf = o; onApply(); }; }};
}

/* ================================================================== A · RENEWABLE ENERGY UTILISATION */
SS.pages["re-utilisation"] = async el => {
  const r = run(); if (!r) return noRun(el); loading(el);
  const pf = await pfPanel(() => SS.render());
  const [N, A] = await Promise.all([get("/api/re/national"), get(`/api/re/absorption?run=${r.run_id}&${pfq()}`)]);
  const n = N.national, s = n.source, g = n.grid_india_generation || {}, B = A.level_b, L = A.level_c, M = A.metrics;
  el.innerHTML = `
  <div class="panel sunline"><h3>Level A · National renewable curtailment ${ev("REAL_OFFICIAL_STATISTICS", n.evidence)}</h3>
    <div class="quote">${esc(n.display_text)}</div>
    <div class="chips mt">${n.labels.map(x => `<span>${esc(x)}</span>`).join("")}</div>
    <div class="grid g2 mt"><div><table><tr><th>Jul–Aug 2026, India-wide</th><th>Period total</th><th>Daily average*</th></tr>
      <tr><td class="l">Solar curtailed</td><td>${fmt(n.period_totals_mu.solar)} MU</td><td>${fmt(n.daily_average_mu.solar, 1)} MU/day</td></tr>
      <tr><td class="l">Wind curtailed</td><td>${fmt(n.period_totals_mu.wind)} MU</td><td>${fmt(n.daily_average_mu.wind, 1)} MU/day</td></tr>
      <tr><td class="l">Combined</td><td>${fmt(n.period_totals_mu.combined)} MU</td><td>${fmt(n.daily_average_mu.combined, 1)} MU/day</td></tr>
      <tr><td class="l">Solar delivered (Grid-India 15-min, ${g.complete ? "complete" : "partial"}) ${ev("REAL_MEASURED")}</td><td>${fmt(g.solar_generation_mu)} MU</td><td>—</td></tr>
      <tr><td class="l">Derived: curtailed share of available solar ${ev("MODELLED_FROM_REAL_INPUTS", n.derived_indicator ? n.derived_indicator.evidence : "")}</td><td colspan="2">${n.derived_indicator ? fmt(n.derived_indicator.solar_curtailment_share_pct, 1) + " %" : "—"}</td></tr></table>
      <p class="small muted">* ${esc(n.daily_average_method)}. Solar + wind = ${fmt(n.reconciliation.solar_plus_wind_mu)} MU (${n.reconciliation.reconciles ? "reconciles with" : "DOES NOT reconcile with"} the reported ${fmt(n.reconciliation.combined_reported_mu)} MU).
      ${n.derived_indicator ? esc(n.derived_indicator.formula) + "." : ""}</p>
      <p class="small">Source: <a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.publisher)}, ${esc(s.title)}</a>, published ${esc(s.publication_date)}; ${esc(s.underlying_sources)}. ${esc(s.limitations)}</p></div>
      <div><div class="chart short"><canvas id="reNat"></canvas></div>
        <p class="small muted">All-India <b>delivered</b> solar generation, hourly mean, Jul–Aug 2026 (Grid-India). This is generation, not curtailment. ${ev("NOT_AVAILABLE")} ${esc(n.interval_profile)}</p></div></div>
    <div class="note warn mt"><b>Never used locally.</b> National curtailment is not inserted into the city simulation and nothing on this site attributes it to the synthetic network.</div></div>

  <div class="grid g2 mt">
    <div class="panel accent"><h3>Level C · Local rooftop PV on the full-site network ${ev("MODELLED_FROM_REAL_INPUTS", L.evidence)}</h3>
      <div class="metrics">${SS.metric({l:"PV generation", b:L.generation_kwh, unit:"kWh"})}
        ${SS.metric({l:"Pushed upstream from PV buses", b:L.exported_from_buses_base_kwh, a:L.exported_from_buses_case_kwh, unit:"kWh"})}
        ${SS.metric({l:"Now used locally", b:L.absorbed_locally_total_kwh, unit:"kWh", note:`demand ${fmt(L.absorbed_locally_by_demand_kwh)} · BESS ${fmt(L.absorbed_locally_by_bess_kwh)} kWh`})}</div>
      <p class="small muted mt">${esc(L.meaning)}</p></div>
    <div class="panel"><h3>Level B · Contracted renewable energy ${ev("ASSUMED_SCENARIO", B.evidence)}</h3>
      <div class="metrics">${SS.metric({l:"Contracted RE scheduled", b:B.contracted_re_kwh, unit:"kWh"})}
        ${SS.metric({l:"Surplus not absorbed", b:B.surplus_base_kwh, a:B.surplus_case_kwh, unit:"kWh"})}
        ${SS.metric({l:"Absorbed by added demand", b:B.absorbed_by_demand_kwh, unit:"kWh"})}
        ${SS.metric({l:"Stored in BESS", b:B.stored_in_bess_kwh, unit:"kWh"})}
        ${SS.metric({l:"Sold", b:B.sold_kwh, unit:"kWh"})}
        ${SS.metric({l:"Absorbed where network permits", b:B.absorbed_network_feasible_kwh, unit:"kWh", note:`${fmt(B.absorbed_in_overloaded_intervals_kwh)} kWh in overloaded intervals`})}</div>
      <p class="small muted mt">Attribution ${esc(B.attribution)}. Surplus here is contracted RE that the load cannot take in that interval under the assumed portfolio.</p></div></div>

  <div class="panel mt"><h3>Interval ledger — contracted RE (level B) and local PV export (level C), 96 × 15 min</h3>
    <div class="chart tall"><canvas id="reAbs"></canvas></div>
    <div class="chart-foot"><span>Shaded: evening 18–23 and daytime 09–17 windows</span><span>Network overload in this run: ${fmt(A.network.total_overload_kwh, 1)} kWh</span>
      <span>Reconciliation: level B ${A.reconciliation.level_b_identity ? "✓" : "✗"} · level C ${A.reconciliation.level_c_identity ? "✓" : "✗"} · decomposition error ${A.reconciliation.decomposition_error_kw.toExponential(1)} kW</span></div></div>

  <div class="grid g2 mt">
    <div class="panel"><h3>Renewable-aligned demand ${ev("MODELLED_FROM_REAL_INPUTS")}</h3>
      <div class="metrics">${SS.metric({l:"Added in RE-available intervals", b:M.renewable_aligned_demand.kwh, unit:"kWh"})}
        ${SS.metric({l:"Added elsewhere", b:M.renewable_aligned_demand.added_outside_renewable_intervals_kwh, unit:"kWh"})}
        ${SS.metric({l:"Net daily change", b:M.renewable_aligned_demand.net_kwh, unit:"kWh", d:1})}</div>
      <p class="small muted mt">${esc(M.renewable_aligned_demand.definition)}</p></div>
    <div class="panel"><h3>Avoided renewable curtailment ${ev("NOT_COMPUTED")}</h3>
      <p class="small">${esc(M.avoided_renewable_curtailment.reason)}</p>
      <div class="kv">${Object.entries(M.avoided_renewable_curtailment.conditions).map(([k, v]) => `<div>${esc(k.replaceAll("_", " "))}</div><div>${esc(v)}</div>`).join("")}
        <div>Contracted-RE surplus absorbed (assumed portfolio) — not curtailment evidence ${ev("ASSUMED_SCENARIO")}</div><div>${k1(M.avoided_renewable_curtailment.conditional_scenario_kwh)}</div></div></div></div>

  ${pf.html}
  <div class="grid g2 mt">
    <div class="panel"><h3>Energy quantities kept distinct</h3><table>${N.energy_kinds.map(([k, d]) => `<tr><td class="l"><b>${esc(k)}</b></td><td class="l small">${esc(d)}</td></tr>`).join("")}</table></div>
    <div class="panel"><h3>Data readiness</h3><div class="scroll"><table><tr><th>Area</th><th>Item</th><th>Status</th><th>Consequence</th></tr>
      ${N.readiness.map(x => `<tr><td class="l small">${esc(x.area)}</td><td class="l small">${esc(x.item)}</td><td>${ev(x.status)}</td><td class="l small">${esc(x.consequence)}</td></tr>`).join("")}</table></div></div></div>
  <details class="panel mt"><summary><b>Source register</b> (${N.register.length} entries)</summary><div class="scroll mt"><table>
    <tr><th>ID</th><th>Level</th><th>Status</th><th>Publisher / title</th><th>Period · region · resolution</th><th>Licence</th><th>Limitations</th></tr>
    ${N.register.map(x => `<tr><td class="l small"><code>${esc(x.id)}</code></td><td>${esc(x.level)}</td><td class="l small">${esc(x.status)}</td>
      <td class="l small">${x.url ? `<a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.publisher)}</a>` : esc(x.publisher)}<br>${esc(x.title)}</td>
      <td class="l small">${esc([x.period, x.region, x.resolution].filter(Boolean).join(" · "))}</td><td class="l small">${esc(x.licence)}</td><td class="l small">${esc(x.limitations)}</td></tr>`).join("")}</table></div></details>`;
  pf.bind();
  SS.chart("reNat", {type:"bar", data:{labels:HOURS, datasets:[{label:"All-India solar delivered, MW (hourly mean)", data:g.hourly_mean_solar_mw || [], backgroundColor:"rgba(233,138,43,.65)"}]},
    options:SS.lineOpts("MW", {plugins:{legend:{position:"bottom"}}})});
  const I = A.intervals, x = I.map(v => v.hhmm);
  const bands = SS.windowBands([{from:72, to:92, label:"evening", kind:"evening"}, {from:36, to:68, label:"daytime", kind:"day"}]);
  SS.chart("reAbs", {type:"line", data:{labels:x, datasets:[
    {label:"Contracted RE scheduled", data:I.map(v => v.contracted_re_kw), borderColor:C.sun, borderWidth:1.5, pointRadius:0},
    {label:"Surplus, unmanaged", data:I.map(v => v.re_surplus_base_kw), borderColor:C.red, borderDash:[4,3], borderWidth:1.5, pointRadius:0},
    {label:"Absorbed by added demand", data:I.map(v => v.absorbed_by_demand_kw), borderColor:C.green, backgroundColor:"rgba(23,107,69,.25)", fill:"origin", borderWidth:1.5, pointRadius:0},
    {label:"Stored in BESS", data:I.map(v => v.stored_in_bess_kw), borderColor:C.purple, borderWidth:1.5, pointRadius:0},
    {label:"Residual unabsorbed", data:I.map(v => v.residual_unabsorbed_kw), borderColor:"#1B2A35", borderWidth:1, pointRadius:0},
    {label:"Local PV pushed upstream, unmanaged", data:I.map(v => v.local_pv_export_base_kw), borderColor:C.base, borderDash:[2,2], borderWidth:1.2, pointRadius:0},
    {label:"Local PV pushed upstream, coordinated", data:I.map(v => v.local_pv_export_case_kw), borderColor:C.base, borderWidth:1.2, pointRadius:0}]},
    options:SS.lineOpts("kW", {plugins:{legend:{position:"bottom"}, ssBands:{bands}}})});
};

/* ================================================================== B · MARKET PROCUREMENT STRATEGY */
SS.pages["re-procurement"] = async el => {
  const r = run(); if (!r) return noRun(el); loading(el);
  const pf = await pfPanel(() => SS.render());
  const [P, N] = await Promise.all([get(`/api/re/procurement?run=${r.run_id}&${pfq()}`), get("/api/re/national")]);
  const mb = P.markets.baseline, mc = P.markets.case, H = P.hourly, V = P.value_items, G = P.green;
  const row = (l, a, b, d=0) => `<tr><td class="l">${l}</td><td>${fmt(a, d)}</td><td>${fmt(b, d)}</td><td>${sgn(b - a, d)}</td></tr>`;
  const costB = Object.values(P.markets.cost_baseline).reduce((a, v) => a + v, 0), costC = Object.values(P.markets.cost_case).reduce((a, v) => a + v, 0);
  el.innerHTML = `${role}
  <div class="grid g2">
    <div class="panel accent"><h3>Day-ahead and real-time position, hourly (kW) ${ev("MODELLED_FROM_REAL_INPUTS")} ${ev("ASSUMED_SCENARIO", "contracted portfolio")}</h3>
      <div class="chart tall"><canvas id="rePos"></canvas></div><p class="small muted">${esc(H.note)}. Demand = drawal of the full-site network after flexibility (run <code>${esc(P.run_id)}</code>).</p></div>
    <div class="panel"><h3>The twelve-step sequence</h3><ol class="steps12">${P.sequence.map(x => `<li>${esc(x.replace(/^\d+ /, ""))}</li>`).join("")}</ol>
      <div class="chart short mt"><canvas id="rePx"></canvas></div><p class="small muted">IEX 2025-06-20 clearing prices, hourly means (15-min curves internal). RTM line includes any stress setting, capped at the ₹10/kWh ceiling.</p></div></div>
  <div class="grid g2 mt">
    <div class="panel"><h3>Volumes and market cost per reference day</h3><div class="scroll"><table><tr><th>kWh / day</th><th>Unmanaged</th><th>With flexibility</th><th>Change</th></tr>
      ${row("Contracted solar used", mb.contracted_re_used_kwh, mc.contracted_re_used_kwh)}${row("Contracted solar spilled (surplus)", mb.contracted_re_spilled_kwh, mc.contracted_re_spilled_kwh)}
      ${row("Contracted conventional dispatched", mb.conventional_kwh, mc.conventional_kwh)}${row("DAM purchase", mb.dam_kwh, mc.dam_kwh)}
      ${row("G-DAM purchase", mb.gdam_kwh, mc.gdam_kwh)}${row("RTM purchase", mb.rtm_buy_kwh, mc.rtm_buy_kwh)}${row("RTM sale", mb.rtm_sell_kwh, mc.rtm_sell_kwh)}
      ${row("DAM sale of surplus", mb.dam_sale_kwh, mc.dam_sale_kwh)}${row("Unresolved over-schedule (deviation, not modelled)", mb.unresolved_over_schedule_kwh, mc.unresolved_over_schedule_kwh)}
      ${row("<b>Drawal</b>", mb.drawal_kwh, mc.drawal_kwh)}
      <tr><td class="l"><b>Market cost (₹, net of sales)</b></td><td>${rs(costB)}</td><td>${rs(costC)}</td><td>${sgn(costC - costB)}</td></tr></table></div>
      <p class="small muted">${esc(P.contracted.treatment)}</p>
      <p class="small">Reconciliation: supply = drawal in all 96 intervals ${P.reconciliation.case.passed && P.reconciliation.baseline.passed ? "✓" : "✗"}
        (max error ${P.reconciliation.case.max_balance_error_kw.toExponential(1)} kW); no interval buys and sells RTM at once ✓; value items sum to the benefit ${P.reconciliation.items_reconcile ? "✓" : "✗"}.</p></div>
    <div class="panel accent"><h3>Seven value items, reported separately</h3><div class="scroll"><table class="vi"><tr><th>Item</th><th>Value</th><th>Status</th></tr>
      ${Object.entries(V).map(([k, v]) => `<tr><td class="l">${esc(k.replace(/^(\d)_/, "$1 · ").replaceAll("_", " ").replace(/ rs$/, ""))}<div class="small muted">${esc(v.note)}</div></td>
        <td>${v.value === null ? "—" : v.unit === "kWh" ? k1(v.value) : rs(v.value)}</td><td>${ev(v.label === "MODELLED" ? "MODELLED_FROM_REAL_INPUTS" : v.label)}</td></tr>`).join("")}
      <tr><td class="l"><b>${esc(P.benefit.name)}</b><div class="small muted">${esc(P.benefit.caveat)}</div></td><td><b>${rs(P.benefit.rs)}</b></td><td>${ev(P.benefit.conditional ? "ASSUMED_SCENARIO" : "MODELLED_FROM_REAL_INPUTS")}</td></tr>
      <tr><td class="l small">For comparison: engine figure with every kWh at the run's ${esc(P.benefit.engine_price_basis)} price (no contracts)</td><td>${rs(P.benefit.engine_all_energy_at_run_price_rs)}</td><td></td></tr>
      <tr><td class="l">Actual trading profit</td><td>—</td><td>${ev("NOT_COMPUTED")}</td></tr></table></div>
      <p class="small">Trading profit is not computed: ${esc(P.benefit.trading_profit.replace(/^NOT COMPUTED — /, ""))}.</p>
      <p class="small muted">A lower purchase price is not trading profit. Contracted cost that cannot be avoided is never counted as a saving${P.portfolio.contracted_avoidable_share > 0 ? ` (avoidable-share scenario: ${fmt(P.contracted.conventional_change_kwh)} kWh change in conventional energy; ₹ NOT COMPUTED — no energy-charge data)` : ""}.</p></div></div>
  <div class="grid g2 mt">
    <div class="panel"><h3>G-DAM green procurement ${ev("ASSUMED_SCENARIO")}</h3>
      <div class="metrics">${SS.metric({l:"Green share of drawal", b:G.green_share_baseline * 100, a:G.green_share_case * 100, unit:"%", d:1})}
        ${SS.metric({l:"Green gap to target", b:G.gap_kwh, unit:"kWh", note:`target ${fmt(G.target_share * 100)} %`})}
        ${SS.metric({l:"Gap not met by G-DAM", b:G.unmet_kwh, unit:"kWh"})}</div>
      <p class="small mt">Category: ${esc(G.category)}.</p><div class="note warn mt">${esc(G.caveat)}</div></div>
    <div class="panel"><h3>Market rules used</h3><table>${N.market_rules.map(m => `<tr><td><b>${esc(m.market)}</b></td><td class="l small">${esc(m.rule)} <a href="${esc(m.source)}" target="_blank" rel="noopener">source</a></td></tr>`).join("")}</table>
      <p class="small muted">DAM, G-DAM and RTM are separate positions. G-DAM covers the green gap first; DAM covers the rest of the residual; RTM covers only the real-time deviation. No kWh is bought or sold twice.</p></div></div>
  ${pf.html}`;
  pf.bind();
  const stack = (label, data, color) => ({label, data, backgroundColor:color, borderWidth:0, stack:"s", type:"bar"});
  SS.chart("rePos", {type:"bar", data:{labels:HOURS, datasets:[
    stack("Contracted solar used", H.contracted_re_kw.map((v, i) => v - H.re_spill_kw[i]), "rgba(233,138,43,.75)"),
    stack("Contracted conventional", H.conventional_kw, "rgba(119,131,140,.55)"),
    stack("G-DAM", H.gdam_kw, "rgba(35,132,91,.75)"), stack("DAM", H.dam_kw, "rgba(50,121,184,.7)"),
    stack("RTM purchase", H.rtm_buy_kw, "rgba(190,62,62,.75)"),
    {label:"Drawal with flexibility", data:H.demand_actual_kw, type:"line", stack:"l1", borderColor:"#1B2A35", borderWidth:2, pointRadius:0},
    {label:"Drawal unmanaged", data:H.baseline_demand_kw, type:"line", stack:"l2", borderColor:"#1B2A35", borderDash:[4,3], borderWidth:1.3, pointRadius:0}]},
    options:SS.lineOpts("kW", {scales:{x:{stacked:true, grid:{display:false}}, y:{stacked:true, title:{display:true, text:"kW"}}}})});
  SS.chart("rePx", {type:"line", data:{labels:HOURS, datasets:[
    {label:"DAM", data:H.price_dam, borderColor:C.base, pointRadius:0}, {label:"G-DAM", data:H.price_gdam, borderColor:C.green, pointRadius:0},
    {label:"RTM", data:H.price_rtm, borderColor:C.red, pointRadius:0}]}, options:SS.lineOpts("₹/kWh")});
};

/* ================================================================== C · FLEXIBILITY VS BESS */
SS.pages["re-flexbess"] = async el => {
  const r = run(); if (!r) return noRun(el);
  const pf = await pfPanel(() => SS.render());
  el.innerHTML = `${role}<div class="panel accent"><h3>Four strategies on an identical basis</h3>
    <p class="small">Existing supply and demand · demand flexibility only · additional BESS only · flexibility + BESS — four separate joint optimisations from the active configuration
      (<code>${esc(r.run_id)}</code>, ${esc(r.config.name)}), with the same network, day, demand, prices, contracted portfolio, reliability limits and objective.</p>
    <button class="primary" id="fbRun">Run the comparison</button> <span class="small" id="fbStat"></span></div><div id="fbOut"></div>${pf.html}`;
  pf.bind();
  const key = `${r.run_id}|${pfq()}`;
  const show = d => {
    const S = d.strategies, O = ["REF", "A", "B", "C"], lc = d.least_cost_feasible;
    const R = (l, f, cls) => `<tr><td class="l">${l}</td>${O.map(k => `<td class="${cls ? cls(S[k]) : ""}">${f(S[k])}</td>`).join("")}</tr>`;
    const b = S.C.bess.spec || S.B.bess.spec || {}, costs = d.bess_costs;
    $("#fbOut").innerHTML = `<div class="panel mt"><div class="scroll"><table><tr><th>Measure</th>${O.map(k => `<th class="${lc.code === k ? "sunt" : ""}">${esc(S[k].name)}${lc.code === k ? " ★" : ""}</th>`).join("")}</tr>
      <tr><th colspan="5" class="l">Flexibility</th></tr>
      ${R("Energy added / removed kWh", x => `${fmt(x.flexibility.added_kwh)} / ${fmt(x.flexibility.removed_kwh)}`)}
      ${R("Renewable-aligned kWh", x => fmt(x.flexibility.renewable_aligned_kwh))}${R("Net change kWh", x => fmt(x.flexibility.net_kwh, 1))}
      ${R("Evening import kWh", x => fmt(x.flexibility.evening_import_kwh))}${R("Evening peak / whole-day peak kW", x => `${fmt(x.flexibility.evening_peak_kw)} / ${fmt(x.flexibility.day_peak_kw)}`)}
      ${R("Residential programme ₹/day", x => rs(x.flexibility.programme_cost_rs_day_eq))}${R("Facility programme", () => ev("NOT_COMPUTED"))}
      <tr><th colspan="5" class="l">BESS (fixed ${fmt(b.energy_kwh)} kWh / ${fmt(b.power_kw)} kW)</th></tr>
      ${R("Discharge kWh · cycles (EFC)", x => x.bess.dispatched ? `${fmt(x.bess.discharge_kwh)} · ${fmt(x.bess.equivalent_full_cycles, 2)}` : "idle")}
      ${R("Round-trip losses kWh", x => x.bess.dispatched ? fmt(x.bess.losses_kwh, 1) : "—")}
      ${R("SoC range reached kWh", x => x.bess.dispatched ? `${fmt(x.bess.soc_min_reached_kwh)}–${fmt(x.bess.soc_max_reached_kwh)}` : "—")}
      ${R("Throughput cost ₹ (low/base/high)", x => x.bess.dispatched ? `${fmt(x.bess.throughput_cost_rs.low)} / ${fmt(x.bess.throughput_cost_rs.base)} / ${fmt(x.bess.throughput_cost_rs.high)}` : "—")}
      ${R("BESS annualised ₹/day (wear included)", x => rs(x.costs.bess_annualised_rs_day_eq))}
      <tr><th colspan="5" class="l">System</th></tr>
      ${R("Renewable absorbed, level B kWh (demand / BESS)", x => `${fmt(x.absorption.level_b_absorbed_kwh)} (${fmt(x.absorption.level_b_by_demand_kwh)} / ${fmt(x.absorption.level_b_by_bess_kwh)})`)}
      ${R("Local PV used locally, level C kWh", x => fmt(x.absorption.level_c_local_pv_absorbed_kwh))}
      ${R("Market-position benefit vs existing ₹/day", x => rs(x.market.benefit_vs_unmanaged_rs))}
      ${R("Network overload kWh", x => fmt(x.network.total_overload_kwh, 1), x => x.network.feasible ? "ok" : "bad")}
      ${R("<b>Daily cost: market + BESS + programme ₹</b>", x => `<b>${rs(x.daily_cost_rs.total_rs)}</b>`)}</table></div>
      <div class="note ${lc.code ? "good" : "warn"} mt">${lc.code ? `<b>Least-cost feasible portfolio: ${esc(S[lc.code].name)}</b> — ${esc(lc.rule)}.` : `<b>${esc(lc.note)}</b> Closest (not feasible): ${esc(S[lc.closest_if_none].name)} — ${esc(lc.closest_rule)}.`}
        Contracted supply cost is identical in all four and excluded. Facility programme costs are NOT COMPUTED.</div></div>
    <div class="grid g2 mt"><div class="panel"><h3>BESS state of charge, end of each hour</h3><div class="chart short"><canvas id="fbSoc"></canvas></div>
      ${d.combined ? `<p class="small">Does flexibility reduce stored energy at fixed size? <b>${d.combined.reduces_stored_energy ? "Yes" : "No"}</b> — discharge ${fmt(d.combined.discharge_bess_only_kwh)} kWh (BESS only) vs ${fmt(d.combined.discharge_with_flexibility_kwh)} kWh (with flexibility). ${esc(d.combined.note)}</p>` : ""}
      <p class="small">Interaction C − (A + B): ${rs(d.interaction.value_rs)} — ${esc(d.interaction.note)}.</p></div>
    <div class="panel"><h3>BESS cost basis ${ev("REAL_INDUSTRY_BENCHMARK")} ${ev("SYNTHETIC_ASSUMED", "distribution premium, augmentation")}</h3>
      <table><tr><th>Route A (owned)</th><th>Low</th><th>Base</th><th>High</th></tr>
        <tr><td class="l">Capex ₹/kWh</td>${["low","base","high"].map(c => `<td>${fmt(costs.route_a_owned[c].capex_rs_per_kwh)}</td>`).join("")}</tr>
        <tr><td class="l">O&amp;M ₹/year</td>${["low","base","high"].map(c => `<td>${fmt(costs.route_a_owned[c].om_rs_year)}</td>`).join("")}</tr>
        <tr><td class="l">Life (years)</td>${["low","base","high"].map(c => `<td>${costs.route_a_owned[c].life_y}</td>`).join("")}</tr>
        <tr><td class="l">Daily equivalent ₹</td>${["low","base","high"].map(c => `<td>${fmt(costs.route_a_owned[c].daily_equivalent_rs)}</td>`).join("")}</tr>
        <tr><td class="l">Route B (contracted) ₹/day</td>${["low","base","high"].map(c => `<td>${fmt(costs.route_b_contracted[c].daily_equivalent_rs)}</td>`).join("")}</tr></table>
      <div class="kv mt"><div>η charge / discharge</div><div>${b.eta_charge} / ${b.eta_discharge}</div><div>SoC limits</div><div>${fmt(b.soc_min_kwh)}–${fmt(b.soc_max_kwh)} kWh, ${esc(b.terminal_rule)}</div>
        <div>Replacement</div><div class="small">${esc(costs.replacement)}</div><div>Revenue</div><div class="small">${esc(costs.revenue)}</div>
        <div>NPV / IRR / payback</div><div>${ev("NOT_COMPUTED")}</div><div>Remaining storage requirement</div><div>${ev("NOT_COMPUTED")}</div><div>Capacity deferral</div><div>${ev("NOT_COMPUTED")}</div></div></div></div>`;
    SS.chart("fbSoc", {type:"line", data:{labels:HOURS, datasets:[
      {label:"BESS only", data:S.B.bess.soc_kwh_hourly || [], borderColor:C.purple, pointRadius:0},
      {label:"Flexibility + BESS", data:S.C.bess.soc_kwh_hourly || [], borderColor:C.green, borderDash:[4,3], pointRadius:0}]}, options:SS.lineOpts("kWh")});
  };
  if (cache["fb|" + key]) show(cache["fb|" + key]);
  $("#fbRun").onclick = async () => { $("#fbStat").innerHTML = `<span class="spinner"></span> four backend optimisations…`;
    try { const d = await SS.api("/api/re/flexbess", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({config:r.config, portfolio:st.pf})});
      cache["fb|" + key] = d; show(d); $("#fbStat").textContent = ""; } catch(e){ $("#fbStat").textContent = "error: " + e.message; } };
};

/* ================================================================== D · CUSTOMER ADOPTION & INCENTIVES */
const INC_LABEL = {delivery_reward_rs_per_verified_kwh:"Delivery reward ₹ / verified kWh", availability_rs_per_kw_day:"Availability ₹ / kW-day (C&I, separate)",
  repeat_bonus_pct:"Repeat bonus % of delivery reward", shared_savings_pct:"Shared savings % of remaining value", transaction_rs_per_verified_kwh:"Transaction cost ₹ / verified kWh",
  other_costs_rs_day:"Other costs ₹/day", max_customer_share_of_net_value:"Budget cap (share of net value)"};
SS.pages["re-adoption"] = async el => {
  const r = run(); if (!r) return noRun(el); loading(el);
  const D = await get(`/api/re/adoption?run=${r.run_id}&scen=${st.riskScen}&${pfq()}&${qs(st.inc)}`);
  const B = D.budget, K = D.content, P = B.payments;
  el.innerHTML = `<div class="note info mb">Aggregate programme design only. No household is named, ranked or compared, and no social proof is invented. ${ev("ASSUMED_SCENARIO", "incentive levels")}</div>
  <div class="grid g2">
    <div class="panel accent"><h3>Incentive budget — verified delivery only</h3>
      <div class="pf"><label><span>Delivery scenario</span><select id="incScen">${D.scenarios.map(s => `<option ${s === D.scenario ? "selected" : ""}>${s}</option>`).join("")}</select></label>
        ${Object.keys(K.incentive_default).map(k => `<label><span>${INC_LABEL[k]}</span><input type="number" step="0.1" data-i="${k}" value="${B.params[k]}"></label>`).join("")}</div>
      <button class="primary mt" id="incApply">Recalculate</button>
      <div class="scroll"><table class="bridge mt"><tr><td class="l">Delivered evening reduction</td><td>${k1(B.delivered_kwh)}</td></tr>
        <tr><td class="l">Verified (meter-based baseline)</td><td>${k1(B.verified_kwh)}${B.unverified_kwh > 0.5 ? ` <span class="warn">(${fmt(B.unverified_kwh)} kWh unverified — no reward)</span>` : ""}</td></tr>
        <tr><td class="l">Customer-attributable cost reduction<div class="small muted">scenario benefit minus ${rs(B.bess_only_rs)} from BESS-1 alone</div></td><td>${rs(B.modelled_cost_reduction_rs)}</td></tr>
        <tr><td class="l"><b>Verified value</b></td><td><b>${rs(B.verified_value_rs)}</b></td></tr>
        <tr><td class="l">− Programme operating cost</td><td>${rs(-B.costs.programme_operating_rs)}</td></tr>
        <tr><td class="l">− Losses<div class="small muted">${esc(B.losses_note)}</div></td><td>${B.costs.losses_rs ? rs(-B.costs.losses_rs) : "in market position"}</td></tr><tr><td class="l">− Transaction costs</td><td>${rs(-B.costs.transaction_rs)}</td></tr>
        <tr><td class="l">− Other costs</td><td>${rs(-B.costs.other_rs)}</td></tr>
        <tr><td class="l"><b>Net system value</b><div class="small muted">${esc(B.value_scope)}</div></td><td class="${B.net_system_value_rs < 0 ? "bad" : "ok"}"><b>${rs(B.net_system_value_rs)}</b></td></tr>
        <tr><td class="l">Budget cap</td><td>${rs(B.budget_cap_rs)}</td></tr>
        <tr><td class="l">Delivery rewards paid</td><td>${rs(P.delivery_rs)}</td></tr><tr><td class="l">Availability payments (separate)</td><td>${rs(P.availability_rs)}</td></tr>
        <tr><td class="l">Shared savings</td><td>${rs(P.shared_savings_rs)}</td></tr>
        <tr><td class="l"><b>Total paid</b>${P.pro_rata_factor < 0.999 ? ` <span class="warn">(scaled to ${fmt(P.pro_rata_factor * 100)} % by the cap)</span>` : ""}</td><td><b>${rs(P.paid_rs)}</b></td></tr>
        <tr><td class="l">Cost per verified kWh · per verified kW</td><td>${B.cost_per_verified_kwh_rs === null ? "—" : "₹" + fmt(B.cost_per_verified_kwh_rs, 2)} · ${B.cost_per_verified_kw_rs === null ? "—" : "₹" + fmt(B.cost_per_verified_kw_rs, 1)}</td></tr>
        <tr><td class="l"><b>Net remaining benefit</b></td><td class="${B.net_remaining_benefit_rs < 0 ? "bad" : "ok"}"><b>${rs(B.net_remaining_benefit_rs)}</b></td></tr></table></div>
      ${B.network_flag ? `<div class="note bad mt">${esc(B.network_flag)}</div>` : ""}
      <p class="small muted">${esc(B.rule)} ${esc(B.evidence)}. ${esc(B.label)}</p>
      <div class="note warn mt"><b>SuryaSetu Flex Credits</b> — ${esc(B.points)}</div></div>
    <div class="panel"><h3>Participation funnel</h3><div class="scroll"><table><tr><th>Stage</th><th>Value</th><th>Status</th></tr>
      ${D.funnel.map(f => `<tr><td class="l">${esc(f.stage)}<div class="small muted">${esc(f.meaning)}</div></td><td>${f.value === null ? "—" : ["Eligible", "Opted in"].includes(f.stage) ? fmt(f.value) + " homes" : fmt(f.value * 100) + " %"}</td><td>${ev(f.label)}</td></tr>`).join("")}</table></div>
      <h3 class="mt">Budget across delivery scenarios</h3><div class="scroll"><table><tr><th>Scenario</th><th>Verified kWh</th><th>Net value ₹</th><th>Paid ₹</th><th>Remaining ₹</th></tr>
      ${Object.entries(D.budgets_all).map(([k, v]) => `<tr><td class="l">${esc(k)}</td><td>${fmt(v.verified_kwh)}</td><td class="${v.net_system_value_rs < 0 ? "bad" : ""}">${rs(v.net_system_value_rs)}</td><td>${rs(v.payments.paid_rs)}</td><td>${rs(v.net_remaining_benefit_rs)}</td></tr>`).join("")}</table></div></div></div>
  <div class="panel mt"><h3>Segmentation, targeting and positioning — separate programmes</h3><div class="scroll"><table><tr><th>Segment</th><th>Flexible loads</th><th>Target</th><th>Positioning</th><th>Programme</th></tr>
    ${K.segments.map(s => `<tr><td class="l"><b>${esc(s.group)}</b></td><td class="l small">${esc(s.loads)}</td><td class="l small">${esc(s.target)}</td><td class="l small">${esc(s.positioning)}</td><td class="l small">${esc(s.programme)}</td></tr>`).join("")}</table></div></div>
  <div class="grid g2 mt">
    <div class="panel"><h3>COM-B by group</h3><div class="scroll"><table><tr><th>Group</th><th>Capability</th><th>Opportunity</th><th>Motivation</th></tr>
      ${Object.entries(K.com_b).map(([g, v]) => `<tr><td class="l"><b>${esc(g)}</b></td><td class="l small">${esc(v.capability)}</td><td class="l small">${esc(v.opportunity)}</td><td class="l small">${esc(v.motivation)}</td></tr>`).join("")}</table></div></div>
    <div class="panel"><h3>EAST and the 7Ps</h3><div class="kv">${Object.entries(K.east).map(([k, v]) => `<div><b>${esc(k)}</b></div><div class="small" style="text-align:left">${esc(v)}</div>`).join("")}</div>
      <div class="kv mt">${Object.entries(K.seven_ps).map(([k, v]) => `<div><b>${esc(k.replace("_", " "))}</b></div><div class="small" style="text-align:left">${esc(v)}</div>`).join("")}</div></div></div>
  <div class="grid g2 mt">
    <div class="panel"><h3>Campaign workspace — messages</h3><div class="scroll"><table><tr><th>Type</th><th>Truthful message</th></tr>
      ${K.messages.map(m => `<tr><td><b>${m.type}</b> ${esc(m.theme)}</td><td class="l small">“${esc(m.text)}”</td></tr>`).join("")}</table></div>
      <p class="small mt"><b>Never used:</b> ${K.not_allowed.map(esc).join(" · ")}</p>
      <ul class="tight small">${K.ethics.map(x => `<li>${esc(x)}</li>`).join("")}</ul>
      <p class="small muted">CO₂: ${esc(K.carbon_method.allowed)}. Not allowed: ${esc(K.carbon_method.not_allowed)}.</p></div>
    <div class="panel"><h3>A/B tests ${ev("NOT_AVAILABLE")}</h3><div class="scroll"><table><tr><th>Test</th><th>Comparison</th><th>Unit</th><th>Primary metric</th></tr>
      ${K.ab_tests.map(t => `<tr><td>${t.id}</td><td class="l small">${esc(t.compare)}</td><td class="l small">${esc(t.unit)}</td><td class="l small">${esc(t.primary)}</td></tr>`).join("")}</table></div>
      <p class="small mt">Tracked metrics: ${K.ab_metrics.map(esc).join(" · ")}.</p><div class="note warn">${esc(K.ab_status)}</div></div></div>`;
  $("#incApply").onclick = () => { const o = {}; document.querySelectorAll("[data-i]").forEach(i => { o[i.dataset.i] = Number(i.value); });
    st.inc = o; st.riskScen = $("#incScen").value; SS.render(); };
  $("#incScen").onchange = () => { st.riskScen = $("#incScen").value; SS.render(); };
};

/* ================================================================== E · DEMAND RESPONSE & PROCUREMENT RISK */
SS.pages["re-risk"] = async el => {
  const r = run(); if (!r) return noRun(el); loading(el);
  const pf = await pfPanel(() => SS.render());
  const R = await get(`/api/re/risk?run=${r.run_id}&${pfq()}`), S = R.scenarios;
  const td = (v, d=0, cls="") => `<td class="${cls}">${fmt(v, d)}</td>`;
  el.innerHTML = `${role}<div class="note warn mb">${esc(R.rule)}</div>
  <div class="panel accent"><h3>Non-delivery scenarios — run <code>${esc(R.run_id)}</code></h3><div class="scroll"><table>
    <tr><th>Scenario</th><th>Evening reduction kWh<br><span class="small">recommended · confirmed · expected · delivered · verified</span></th><th>Non-delivery kWh</th>
      <th>Added evening demand kWh</th><th>Evening peak kW (exp → act)</th><th>RTM purchase kWh</th><th>RTM cost ₹</th><th>Unresolved over-schedule kWh</th><th>Spilled RE kWh</th><th>Benefit vs unmanaged ₹</th><th>Overload kWh (Δ vs unmanaged)</th><th>Balanced</th></tr>
    ${S.map(s => { const e = s.evening_reduction_kwh, p = s.procurement, n = s.network;
      return `<tr><td class="l"><b>${esc(s.code)}</b> ${esc(s.name)}<div class="small muted">${esc(s.note)}</div></td>
        <td class="small">${fmt(e.recommended)} · ${fmt(e.confirmed)} · ${fmt(e.expected)} · <b>${fmt(e.delivered)}</b> · ${fmt(e.verified)}</td>
        ${td(s.non_delivery_kwh, 0, s.non_delivery_kwh > 0.5 ? "bad" : "")}${td(s.additional_evening_demand_kwh, 0, s.additional_evening_demand_kwh > 0.5 ? "bad" : "")}
        <td>${fmt(s.evening_peak_kw.expected)} → ${fmt(s.evening_peak_kw.actual)}</td>${td(p.rtm_buy_kwh)}<td>${rs(p.rtm_cost_rs)}</td>${td(p.unresolved_kwh, 0, p.unresolved_kwh > 0.5 ? "warn" : "")}${td(p.spilled_re_kwh)}
        <td class="${p.benefit_vs_baseline_rs < 0 ? "bad" : "ok"}">${rs(p.benefit_vs_baseline_rs)}</td>
        <td class="${n.change_vs_baseline_kwh > 0.05 ? "bad" : n.total_overload_kwh > 0.05 ? "warn" : "ok"}">${fmt(n.total_overload_kwh, 1)} (${sgn(n.change_vs_baseline_kwh, 1)})</td><td>${p.reconciled ? "✓" : "✗"}</td></tr>`; }).join("")}</table></div>
    <p class="small muted">Recommended = optimised schedule; confirmed = what customers confirm day-ahead; expected = confirmed × planning factor (used for the DAM / G-DAM position);
      delivered = what happens; verified = what a meter-based baseline can prove (non-household participants can be verified even when household misbehaviour pulls the net delivered total below it).
      Unresolved over-schedule = day-ahead energy bought but neither consumed nor sold (sale disabled); it would face deviation settlement, which is NOT COMPUTED. Zero customer response leaves evening import at ${fmt(R.zero_response.evening_import_kwh)} kWh vs ${fmt(R.zero_response.baseline_evening_import_kwh)} kWh unmanaged — the difference is BESS-1 only.</p></div>
  <div class="grid g2 mt">
    <div class="panel"><h3>Benefit and RTM exposure by scenario</h3><div class="chart"><canvas id="rkBen"></canvas></div></div>
    <div class="panel"><h3>Network overload by scenario (kWh)</h3><div class="chart"><canvas id="rkNet"></canvas></div>
      <p class="small muted">Every scenario's schedule is re-aggregated on the same radial network and checked against every rated asset.</p></div></div>
  <div class="panel mt"><h3>Backup and price exposure</h3><p class="small">${esc(S[0].backup)}. Current RTM stress: <b>${fmt(R.portfolio.rtm_price_stress_pct)} %</b> (set it below). The market is not assumed to supply unlimited volume at the historical price.</p></div>
  ${pf.html}`;
  pf.bind();
  const lab = S.map(s => s.code);
  SS.chart("rkBen", {type:"bar", data:{labels:lab, datasets:[
    {label:"Benefit vs unmanaged ₹", data:S.map(s => s.procurement.benefit_vs_baseline_rs), backgroundColor:S.map(s => s.procurement.benefit_vs_baseline_rs < 0 ? "rgba(190,62,62,.75)" : "rgba(23,107,69,.7)")},
    {label:"RTM purchase cost ₹", data:S.map(s => s.procurement.rtm_cost_rs), backgroundColor:"rgba(233,138,43,.7)"}]}, options:SS.lineOpts("₹ per reference day")});
  SS.chart("rkNet", {type:"bar", data:{labels:lab, datasets:[
    {label:"Overload kWh", data:S.map(s => s.network.total_overload_kwh), backgroundColor:"rgba(190,62,62,.6)"},
    {label:"Unmanaged overload kWh", data:S.map(s => s.network.baseline_overload_kwh), type:"line", borderColor:"#1B2A35", borderDash:[4,3], pointRadius:0}]}, options:SS.lineOpts("kWh")});
};
})();
