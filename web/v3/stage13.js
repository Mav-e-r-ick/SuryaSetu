/* Customer & plan area (Stage 13). Customer app for the MODELLED household "Meena" on the full-site network,
   the feasibility plan / diagnostic, and the DISCOM view. Every decision becomes customer_decisions in a run
   configuration and is re-optimised by the backend (/api/run); every figure comes from /api/household,
   /api/discom, /api/stage13/* or the run itself. The recorded DT #4417 Meena stays on Operations. */
"use strict";
(() => {
const {$, fmt, sgn, rs, esc, ev} = SS;
const C = SS.COL;
const st = SS.state;
st.appTab = st.appTab || "home"; st.hhScen = st.hhScen || "R100"; st.dScen = st.dScen || "R100";
const run = () => SS.activeRun();
const loading = (el, t) => { el.innerHTML = `<div class="empty"><span class="spinner"></span> ${t || "loading from the backend…"}</div>`; };
const HOURS = Array.from({length:24}, (_, h) => String(h).padStart(2, "0") + ":00");
let demo = null;
const getDemo = async () => demo || (demo = await SS.api("/api/stage13/demo"));
const isS13 = r => r && r.config.mode === "feasibility_first";

async function runCfg(cfg, statusEl){
  if (statusEl) statusEl.innerHTML = `<span class="spinner"></span> re-optimising the whole site on the backend…`;
  const o = await SS.run(cfg); SS.setActive(o.run_id); st.cfg = structuredClone(o.config); SS.renderHeader(); return o;
}
const statusBadge = p => !p ? `<span class="badge n">standard mode — no plan status</span>`
  : p.status === "FEASIBLE" ? `<span class="badge g">FEASIBLE</span>` : `<span class="badge r">NO FEASIBLE PLAN</span>`;

function withDecisions(cfg, hh, decisions){
  const c = structuredClone(cfg);
  const keep = (c.customer_decisions || []).filter(d => !(d.dt === hh.dt && d.home === hh.home));
  c.customer_decisions = keep.concat(Object.entries(decisions).map(([k, v]) => Object.assign({dt:hh.dt, home:hh.home, kind:k}, v)));
  if (!c.customer_decisions.length) delete c.customer_decisions;
  c.name = /Meena/.test(c.name) ? c.name : (c.name + " + Meena's decisions").slice(0, 80);
  return c;
}
function strip(x, col){ // 96 cells, opacity by kW
  const m = Math.max(1e-6, ...x); return `<div class="strip">${x.map(v => `<i style="background:${v > 1e-3 ? col : "transparent"};opacity:${v > 1e-3 ? (0.35 + 0.65 * v / m).toFixed(2) : 0}"></i>`).join("")}</div>`;
}
const lbl = `<div class="lbl"><span>00</span><span>06</span><span>12</span><span>18</span><span>24</span></div>`;

/* ================================================================== CUSTOMER APP */
SS.pages["customer-app"] = async el => {
  const r = run(); loading(el, "building the household view (active run + backend recommendation preview)…");
  const D = await getDemo();
  if (!r){ el.innerHTML = `<div class="note warn">No active run.</div>`; return; }
  let H;
  try { H = await SS.api(`/api/household?run=${r.run_id}&scen=${st.hhScen}`); }
  catch(e){ el.innerHTML = `<div class="note bad">Household view failed: ${esc(e.message)}</div>`; return; }
  const hh = H.household, decs = {}; (r.config.customer_decisions || []).filter(d => d.dt === hh.dt && d.home === hh.home).forEach(d => decs[d.kind] = d);
  const recDevs = H.devices.filter(d => d.recommendation_moves);
  const exp = H.devices.reduce((a, d) => a + (d.recommendation && d.recommendation_moves ? Math.max(0, d.recommendation.evening_reduction_kwh) : 0), 0);
  const tabs = [["home","Home"],["equip","Equipment"],["rec","Advice"],["reward","Rewards"]];
  const decTxt = k => ({accept:"Accepted", decline:"Declined", no_response:"No response", other_window:"Accepted (own window)"})[k] || "Not asked yet";
  const pill = k => k === "accept" || k === "other_window" ? "g" : k === "decline" ? "r" : "n";
  let screen = "";
  if (st.appTab === "home") screen = `
    <div class="hello">Namaste, Meena</div><div class="sub">${esc(hh.persona)} · ${esc(hh.dt)}, home ${hh.home}</div>
    <div class="card"><h4>Today's consumption (modelled appliances)</h4><div class="big">${fmt(H.today.modelled_device_energy_kwh, 1)} kWh</div>
      <div class="note-s">Other household load: withheld — ${esc(H.other_household_load.reason)}.</div></div>
    <div class="card"><h4>Eligible flexible equipment</h4>${H.devices.map(d => `<div class="rule"><span class="k">${esc(d.name)}</span><span>${fmt(d.daily_energy_kwh, 2)} kWh · <span class="pill ${pill(d.decision)}">${decTxt(d.decision)}</span></span></div>`).join("")}</div>
    <div class="card"><h4>Recommended schedule</h4>${recDevs.length ? recDevs.map(d => `<div class="rule"><span class="k y">${esc(d.name)}</span><span>${esc(d.moved_from.join(", "))} → ${esc(d.moved_to.join(", "))}</span></div>`).join("") : `<div class="note-s">No change recommended today: the backend preview keeps your normal schedule.</div>`}</div>
    <div class="card"><h4>Potential benefit</h4><div class="big">${fmt(exp, 2)} kWh</div><div class="note-s">evening energy that could move · bill effect ${rs(H.devices.reduce((a, d) => a + (d.recommendation ? d.recommendation.bill_change_rs : 0), 0))}/day on the ASSUMED ToD tariff · reward only after verified delivery</div></div>
    <div class="card"><h4>Participation status</h4><div class="note-s">Run <code>${esc(H.run_id)}</code> · plan ${esc(H.run_status || "standard mode")}</div></div>`;
  if (st.appTab === "equip") screen = H.devices.map(d => `<div class="card"><h4>${esc(d.name)} <span class="pill ${pill(d.decision)}">${decTxt(d.decision)}</span></h4>
      <div class="rule"><span class="k">Rated power</span><span>${fmt(d.rated_kw, 1)} kW</span></div>
      <div class="rule"><span class="k">Energy / day</span><span>${fmt(d.daily_energy_kwh, 2)} kWh</span></div>
      <div class="rule"><span class="k">Required duration</span><span>${fmt(d.required_duration_h, 2)} h at rated power</span></div>
      <div class="rule"><span class="k">Normal time</span><span>${esc(d.normal.times.join(", ") || "—")}</span></div>
      <div class="rule"><span class="k">Permitted window</span><span>${esc(d.permitted_window.join(", "))}</span></div>
      <div class="rule"><span class="k">Class</span><span>${esc(d.classification)}</span></div>
      ${d.constraints.map(x => `<div class="note-s">• ${esc(x)}</div>`).join("")}<div class="note-s">${esc(d.evidence)}</div></div>`).join("")
    + `<div class="card"><h4>Not inferred from voltage</h4><div class="note-s">Appliance figures come from the device models, not from voltage or a whole-home meter.</div></div>`;
  if (st.appTab === "rec") screen = H.devices.filter(d => d.recommendation).map(d => { const n = d.normal, x = d.recommendation;
    return `<div class="card"><h4>${esc(d.name)}</h4>
      ${d.recommendation_moves ? `<div class="resp">Your ${esc(d.name.toLowerCase())} normally runs at ${esc(d.moved_from.join(", "))}. SuryaSetu recommends moving that operation to ${esc(d.moved_to.join(", "))}, when electricity is available at a more suitable price.</div>`
        : n.times.join() === x.times.join()
          ? `<div class="note-s">The backend found no beneficial move for this device today (moving it would add energy or cost). Your normal schedule stays.</div>`
          : `<div class="note-s">The backend found no beneficial move of evening operation for this device today. The recommended schedule differs from the normal one only by small adjustments within the device's own limits (for an AC, its comfort band); evening energy is unchanged.</div>`}
      <div class="rule"><span class="k">Original</span><span>${esc(n.times.join(", "))}</span></div>
      <div class="rule"><span class="k y">Recommended</span><span>${esc(x.times.join(", "))}</span></div>
      <div class="rule"><span class="k">Daily energy</span><span>${fmt(n.energy_kwh, 2)} → ${fmt(x.energy_kwh, 2)} kWh (${sgn(x.net_change_kwh, 3)}; tank / thermal standing loss)</span></div>
      <div class="rule"><span class="k">Evening 18–23</span><span>${fmt(n.evening_kwh, 2)} → ${fmt(x.evening_kwh, 2)} kWh</span></div>
      <div class="rule"><span class="k">Local solar (${esc(hh.dt)} PV)</span><span>${fmt(n.mean_solar_kw_dt, 1)} → ${fmt(x.mean_solar_kw_dt, 1)} kW while running</span></div>
      <div class="rule"><span class="k">Market price (DAM)</span><span>₹${fmt(n.mean_dam_rs_kwh, 2)} → ₹${fmt(x.mean_dam_rs_kwh, 2)}/kWh</span></div>
      <div class="rule"><span class="k">Bill effect</span><span>${rs(x.bill_change_rs)}/day (ASSUMED ToD tariff)</span></div>
      <div class="rule"><span class="k">Expected reward</span><span>${fmt(Math.max(0, x.evening_reduction_kwh), 2)} kWh × ₹${fmt(H.reward.rate_rs_per_kwh, 2)} × programme pro-rata ${fmt(H.reward.pro_rata_factor, 2)} (${esc(H.reward.scenario)}) = ₹${fmt(Math.max(0, x.evening_reduction_kwh) * H.reward.rate_rs_per_kwh * H.reward.pro_rata_factor, 2)} expected (modelled) — paid only on measured, verified delivery</span></div>
      <div class="rule"><span class="k">Network reason</span><span>${d.network_reason.unmanaged_loading_where_moved_from_pct === null ? "no blocks moved" : `where it moves from, FDR-01 is at ${fmt(d.network_reason.unmanaged_loading_where_moved_from_pct)} % of its limit and ${esc(d.network_reason.dt)} at ${fmt(d.network_reason.dt_loading_where_moved_from_pct)} %; where it moves to, ${fmt(d.network_reason.unmanaged_loading_where_moved_to_pct)} % / ${fmt(d.network_reason.dt_loading_where_moved_to_pct)} % (unmanaged loading)`}</span></div>
      ${d.kind === "ac" ? "" : `<label class="note-s">Another permitted time <select data-win="${d.kind}"><option value="">choose…</option>${[[36,48,"09:00–12:00"],[48,60,"12:00–15:00"],[56,68,"14:00–17:00"],[28,44,"07:00–11:00"]].map(([a, b, t]) => `<option value="${a},${b}">${t}</option>`).join("")}</select></label>`}
      <button class="act" data-dec="accept" data-k="${d.kind}">✓ Accept</button><button class="act" data-dec="decline" data-k="${d.kind}">✗ Decline</button>
      <button class="act" data-dec="no_response" data-k="${d.kind}">… Leave unanswered</button></div>`; }).join("") + `<div class="note-s" id="appStat"></div>`;
  if (st.appTab === "reward"){ const w = H.reward, P = H.programme;
    const acc = H.devices.filter(d => d.decision === "accept" || d.decision === "other_window");
    const fcast = H.devices.reduce((a, d) => a + (d.recommendation ? Math.max(0, d.recommendation.evening_reduction_kwh) : 0), 0);
    const sched = acc.reduce((a, d) => a + (d.recommendation ? Math.max(0, d.recommendation.evening_reduction_kwh) : 0), 0);
    const rate = w.rate_rs_per_kwh, f = w.pro_rata_factor;
    const why = [];
    if (!H.devices.some(d => d.recommendation && d.recommendation.evening_reduction_kwh > 1e-3)) why.push("the plan found no beneficial evening move for your equipment today");
    if (!acc.length) why.push("no device has been accepted yet (Decisions tab): nothing is scheduled, so nothing can be delivered");
    if (["DECLINE","R0","UNAVAILABLE"].includes(w.scenario)) why.push(`the delivery scenario “${w.scenario}” assumes no delivery`);
    if (w.scenario === "METER_FAIL") why.push("the delivery scenario “METER_FAIL” assumes the meter data needed for verification is missing");
    if (w.delivered_evening_kwh > 1e-3 && w.verified_evening_kwh < 1e-3) why.push("simulated delivery did not pass the simulated verification rule");
    const zero = v => v === null || v === undefined || Math.abs(v) < 5e-3;
    const val = (v, u, d=2) => `${fmt(v, d)} ${u}`;
    screen = `<div class="card"><h4>Delivery scenario</h4><select id="hhScen">${H.scenarios.map(s => `<option ${s === st.hhScen ? "selected" : ""}>${s}</option>`).join("")}</select>
      <div class="note-s">Simulated delivery — no measured delivery exists. R100 = everyone delivers what they accepted.</div></div>
    <div class="card"><h4>Your evening flexibility, step by step</h4>
      <div class="rule"><span class="k">Forecast (recommended moves)</span><span>${val(fcast, "kWh")}</span></div>
      <div class="rule"><span class="k">Scheduled (devices you accepted)</span><span>${val(sched, "kWh")}</span></div>
      <div class="rule"><span class="k">Delivered — simulated</span><span>${val(w.delivered_evening_kwh, "kWh")}</span></div>
      <div class="rule"><span class="k">Would pass verification — simulated M&amp;V</span><span>${val(w.verified_evening_kwh, "kWh")} <span class="tiny muted">(${fmt(w.verified_kw_avg, 3)} kW over 5 h)</span></span></div>
      <div class="rule"><span class="k">Actually measured</span><span class="muted">not available — no meter data in this demonstration</span></div>
      <div class="rule"><span class="k">Independently verified</span><span class="muted">not available — needs metered data and an M&amp;V baseline</span></div>
      ${zero(w.verified_evening_kwh) && why.length ? `<div class="note-s"><b>Why some values are zero:</b> ${esc(why.join("; "))}.</div>` : ""}</div>
    <div class="card"><h4>Your reward</h4>
      <div class="rule"><span class="k">Expected (modelled, if everything accepted is delivered)</span><span>₹${fmt(sched * rate * f, 2)}</span></div>
      <div class="rule"><span class="k">Simulated (this delivery scenario)</span><span><b>₹${fmt(w.reward_rs, 2)}</b></span></div>
      <div class="rule"><span class="k">Verified (paid)</span><span class="muted">not available until delivery is measured and verified</span></div>
      <div class="note-s">${esc(w.rule.replace("verified evening kWh", "verified evening kWh (simulated here)"))} Rate ₹${fmt(rate, 2)}/kWh (ASSUMED) × pro-rata ${fmt(f, 2)}.</div>
      ${zero(w.reward_rs) ? `<div class="note-s">A ₹0.00 simulated reward is not an error: ${esc((why.length ? why : ["the simulated verified kWh are zero in this scenario"]).join("; "))}.</div>` : ""}
      <div class="note-s"><b>${esc(w.points)}.</b></div></div>
    <div class="card"><h4>Programme (whole site, this run — simulated)</h4>
      <div class="rule"><span class="k">Verified kWh (simulated M&amp;V)</span><span>${fmt(P.verified_kwh)}</span></div>
      <div class="rule"><span class="k">Incentive budget</span><span>${rs(P.budget_cap_rs)}</span></div>
      <div class="rule"><span class="k">Paid (simulated)</span><span>${rs(P.paid_rs)}</span></div>
      <div class="rule"><span class="k">Programme cost</span><span>${rs(P.programme_cost_rs)}</span></div>
      <div class="rule"><span class="k">Net system benefit</span><span>${rs(P.net_system_value_rs)}</span></div>
      <div class="note-s">${esc(P.value_scope)}${P.network_flag ? " " + esc(P.network_flag) : ""}</div></div>`; }
  const plan = H.plan;
  el.innerHTML = `<div class="note info mb"><b>Modelled household.</b> ${esc(hh.label)}. The recorded Meena of DT #4417 is on <a href="#sim/customer">Simulation Studio · Customer operations</a>. Accept, decline and “another time” become run settings and the backend re-optimises the whole site — nothing changes on this page alone.</div>
  <div class="cust">
    <div class="phone"><div class="bar-top"><span>SuryaSetu</span><span>${esc(hh.dt)} · modelled</span></div>
      <div class="tabs-app">${tabs.map(([k, t]) => `<button class="${st.appTab === k ? "on" : ""}" data-tab="${k}">${t}</button>`).join("")}</div>
      <div class="app">${screen}</div></div>
    <div><div class="panel accent"><h3>What the backend did ${statusBadge(plan)}</h3>
        <div class="kv small"><div>Active run</div><div><code>${esc(r.run_id)}</code> · ${esc(r.config.name)}</div>
          <div>Mode</div><div>${esc(r.config.mode || "standard")}${r.config.mode ? ` · energy allowance ${fmt(r.config.energy_allowance_kwh, 1)} kWh` : ""}</div>
          <div>Meena's decisions in this run</div><div>${Object.keys(decs).length ? Object.values(decs).map(d => `${d.kind}: ${d.decision}${d.window ? ` [${d.window.join("–")}]` : ""}`).join(" · ") : "none (devices keep their normal schedule)"}</div>
          <div>Network</div><div>${plan ? (plan.network.passed ? `every rated asset within its limit in all 96 intervals` : `<span class="bad">overload ${fmt(plan.network.total_overload_kwh, 1)} kWh on ${Object.keys(plan.network.overloaded).join(", ")}</span>`) : `${fmt(r.network.total_overload_kwh, 1)} kWh overload`}</div></div>
        ${isS13(r) ? "" : `<div class="note warn mt">The active run is a standard-mode run. Start the Stage 13 plan to use the feasibility-first optimiser: <button class="primary" id="startDemo">Start Stage 13 plan</button></div>`}
        <p class="small muted mt">${esc(D.note)}</p></div>
      <div class="panel mt"><h3>FDR-01 loading — unmanaged vs this run (hourly mean, kW)</h3><div class="chart short"><canvas id="hhFdr"></canvas></div>
        <p class="small muted">FDR-01 feeds every household transformer (DT-01..03); its limit is ${fmt(H.devices[0] ? H.devices[0].network_reason.limit_kw : 0, 1)} kW.</p></div>
      <div class="panel mt"><h3>Journey</h3><ol class="tight small">
        <li><a href="#sim/city">City &amp; Grid Explorer</a> — select ${esc(hh.dt)}, see its homes</li><li><a href="#sim/prices">Price &amp; Load Explorer</a> — day vs evening prices</li>
        <li>This app — accept the pump's daytime schedule (Recommendation tab)</li><li><a href="#sim/studio">Simulation Studio</a> — the same run, network checks</li>
        <li><a href="#customer/plan">Feasibility &amp; plan</a> — 10 hard checks, energy accounting</li><li><a href="#re/procurement">Market procurement</a> — DAM / G-DAM / RTM for this run</li>
        <li><a href="#impact/carbon">Carbon</a> — method and result for this run</li><li><a href="#re/risk">Low-response scenario</a> — R25, accept-but-fail</li></ol></div></div></div>`;
  el.querySelectorAll("[data-tab]").forEach(b => b.onclick = () => { st.appTab = b.dataset.tab; SS.render(); });
  const sd = $("#startDemo"); if (sd) sd.onclick = async () => { sd.disabled = true; try { await runCfg(structuredClone(D.config)); SS.render(); } catch(e){ sd.textContent = e.message; } };
  el.querySelectorAll("[data-dec]").forEach(b => b.onclick = async () => {
    const k = b.dataset.k, dec = b.dataset.dec, cur = {};
    Object.values(decs).forEach(d => cur[d.kind] = d.window ? {decision:d.decision, window:d.window} : {decision:d.decision});
    const w = el.querySelector(`[data-win="${k}"]`);
    if (dec === "accept" && w && w.value){ cur[k] = {decision:"other_window", window:w.value.split(",").map(Number)}; } else cur[k] = {decision:dec};
    const base = isS13(r) ? r.config : D.config;
    el.querySelectorAll("[data-dec]").forEach(x => x.disabled = true);
    try { await runCfg(withDecisions(base, hh, cur), $("#appStat")); SS.render(); }
    catch(e){ $("#appStat").innerHTML = `<span class="bad">${esc(e.message)}</span>`; el.querySelectorAll("[data-dec]").forEach(x => x.disabled = false); } });
  const hs = $("#hhScen"); if (hs) hs.onchange = () => { st.hhScen = hs.value; SS.render(); };
  SS.chart("hhFdr", {type:"line", data:{labels:HOURS, datasets:[
    {label:"Unmanaged", data:H.fdr01_hourly_unmanaged_kw, borderColor:C.base, borderDash:[4,3], pointRadius:0},
    {label:"This run", data:H.fdr01_hourly_run_kw, borderColor:C.green, pointRadius:0},
    {label:"Limit", data:HOURS.map(() => H.devices[0] ? H.devices[0].network_reason.limit_kw : null), borderColor:C.red, borderWidth:1, pointRadius:0}]}, options:SS.lineOpts("kW")});
};

/* ================================================================== FEASIBILITY & PLAN */
SS.pages["customer-plan"] = async el => {
  const r = run(); loading(el);
  const [Dg, D] = await Promise.all([SS.api("/api/stage13/diagnostic").catch(() => null), getDemo()]);
  const p = r && r.plan;
  const cl = Dg && Dg.classification;
  const part = Dg ? Object.entries(Dg.min_overload_by_residential_participation_pct).sort((a, b) => +a[0] - +b[0]) : [];
  el.innerHTML = `
  <div class="panel ${p && p.status === "FEASIBLE" ? "accent" : "sunline"}"><h3>Active run <code>${esc(r ? r.run_id : "—")}</code> ${statusBadge(p)}</h3>
    ${!p ? `<div class="note warn">This run used the standard Stage 11E mode, which has no plan status. <button class="primary" id="startDemo2">Run the Stage 13 feasible plan</button></div>` : `
    ${p.status === "FEASIBLE" ? `<div class="note good">All ten hard checks pass: this schedule may be presented as an operating plan (simulation).</div>`
      : `<div class="note bad"><b>NO FEASIBLE PLAN.</b> ${esc(p.diagnostic.label)}. Remaining overload ${fmt(p.diagnostic.remaining_overload_kwh, 1)} kWh.</div>`}
    <div class="scroll mt"><table><tr><th>Hard constraint</th><th>Result</th><th>Evidence</th></tr>${p.checks.map(c => `<tr><td class="l">${esc(c.check)}</td><td class="${c.passed ? "ok" : "bad"}">${c.passed ? "PASS" : "FAIL"}</td><td class="l small">${esc(c.evidence)}</td></tr>`).join("")}</table></div>
    ${p.diagnostic ? `<div class="scroll mt"><table><tr><th>Asset</th><th>Limit kW</th><th>Worst excess kW</th><th>Overload kWh</th><th>Intervals</th><th>Scheduled resources below it</th><th>BESS</th></tr>
      ${p.diagnostic.assets.map(a => `<tr><td><b>${esc(a.asset)}</b></td><td>${fmt(a.limit_kw, 1)}</td><td>${fmt(a.worst_excess_kw, 1)}</td><td>${fmt(a.overload_kwh, 1)}</td><td class="l small">${esc(a.intervals.join(", "))}</td>
      <td class="l small">${esc(Object.entries(a.scheduled_resources_downstream).map(([k, v]) => `${v} ${k}`).join(", "))}</td><td class="l small">${esc(a.bess_note || "downstream")}</td></tr>`).join("")}</table></div>
      <ul class="tight small mt">${p.diagnostic.options.map(o => `<li>${esc(o)}</li>`).join("")}</ul>` : ""}
    <h3 class="mt">Energy accounting — ${esc(p.energy_accounting.label)}</h3>
    <div class="metrics">${SS.metric({l:"Shifted", b:p.energy_accounting.shifted_kwh, unit:"kWh"})}${SS.metric({l:"Removed 18–23", b:p.energy_accounting.evening_removed_kwh, unit:"kWh"})}
      ${SS.metric({l:"Added 09–17", b:p.energy_accounting.daytime_added_kwh, unit:"kWh"})}${SS.metric({l:"Additional consumption", b:p.energy_accounting.additional_consumption_kwh, unit:"kWh", d:2})}
      ${SS.metric({l:"BESS round-trip loss", b:p.energy_accounting.device_and_store_losses_kwh.bess_round_trip_kwh, unit:"kWh", d:2})}${SS.metric({l:"Net daily change", b:p.energy_accounting.net_daily_change_kwh, unit:"kWh", d:2})}</div>
    <p class="small muted">${esc(p.energy_accounting.device_and_store_losses_kwh.note)}. Energy allowance above the minimum-energy schedule: ${fmt(p.energy_allowance_kwh, 1)} kWh. ${esc(p.restoration_note)}</p>`}</div>
  ${Dg ? `<div class="grid g2 mt"><div class="panel"><h3>Step A — why the default configuration is infeasible (classification ${esc(cl.code)})</h3>
      <p><b>${esc(cl.name)}</b></p><ul class="tight small">${cl.evidence.map(x => `<li>${esc(x)}</li>`).join("")}</ul>
      <p class="small muted">From <code>results/stage13/feasibility_diagnostic.json</code> (python -m suryasetu.experiments.stage13.diagnose). Ratings were not raised, demand was not removed and no constraint was relaxed.</p></div>
    <div class="panel"><h3>Least possible overload vs household participation</h3><div class="chart"><canvas id="dgPart"></canvas></div>
      <p class="small muted">The optimiser's own network stage (minimum overload kWh) for each participation level; zero from ${Dg.residential_participation_threshold_pct} % — an ASSUMED SCENARIO participation on the synthetic network, not observed or expected customer adoption. Assumed FDR-01 upgrade alternative: ${Dg.assumed_upgrade_threshold_pct["FDR-01"] ? Dg.assumed_upgrade_threshold_pct["FDR-01"].at_current_participation + " % of rating" : "—"} (labelled as an upgrade, not the existing network).</p></div></div>` : ""}
  <div class="panel mt"><h3>Normal operation vs emergency restoration</h3><p class="small">Feasibility above is for normal operation. Emergency restoration (TIE-12 hospital transfer) is a separate check on
    <a href="#sim/reliability">Grid Reliability &amp; Operations</a>${Dg && Dg.restoration.threshold ? ` — in the diagnostic's 88 % feasibility-first run the hospital-first transfer is ${Dg.restoration.threshold["DT-H1 only (hospital first)"].optimised ? "feasible" : "NOT feasible"}` : ""}.</p></div>`;
  const s2 = $("#startDemo2"); if (s2) s2.onclick = async () => { s2.disabled = true; await runCfg(structuredClone(D.config)); SS.render(); };
  if (Dg) SS.chart("dgPart", {type:"line", data:{labels:part.map(x => x[0] + " %"), datasets:[{label:"Least overload, kWh", data:part.map(x => x[1]), borderColor:C.red, backgroundColor:"rgba(190,62,62,.15)", fill:"origin", pointRadius:3}]}, options:SS.lineOpts("kWh")});
};

/* ================================================================== DISCOM VIEW */
SS.pages["customer-discom"] = async el => {
  const r = run(); if (!r){ el.innerHTML = `<div class="note warn">No active run.</div>`; return; } loading(el);
  const X = await SS.api(`/api/discom?run=${r.run_id}&scen=${st.dScen}`);
  const d = X.demand, f = X.flexibility, P = X.procurement, s = P.scenario;
  const hd = Object.entries(X.headroom).sort((a, b) => a[1].min_headroom_kw / a[1].limit_kw - b[1].min_headroom_kw / b[1].limit_kw);
  el.innerHTML = `<div class="note info mb">DISCOM planning view of run <code>${esc(X.run_id)}</code> ${statusBadge(r.plan)} — delivery scenario
    <select id="dScen">${["R100","R75","R50","R25","R0","DECLINE","ACCEPT_FAIL","LATER","TWICE","UNAVAILABLE","METER_FAIL"].map(k => `<option ${k === st.dScen ? "selected" : ""}>${k}</option>`).join("")}</select>
    (explicit assumption, not a probability). The DISCOM plans for the electricity customers may actually consume.</div>
  <div class="metrics">${SS.metric({l:"Total expected demand", b:d.expected_kwh, unit:"kWh", note:`unmanaged ${fmt(d.unmanaged_kwh)} kWh`})}
    ${SS.metric({l:"Evening peak: unmanaged → plan → scenario", b:`${fmt(d.evening_peak_unmanaged_kw)} → ${fmt(d.evening_peak_planned_kw)} → ${fmt(d.evening_peak_scenario_kw)} kW`})}
    ${SS.metric({l:"Participation", b:`${fmt(X.participation.enrolled_homes)} / ${fmt(X.participation.eligible_homes)} homes`, note:`${fmt(X.participation.enrolled_devices)} devices${X.participation.customer_decisions ? " · " + X.participation.customer_decisions.length + " explicit decisions" : ""}`})}
    ${SS.metric({l:"Evening flexibility: confirmed → delivered → verified (all simulated)", b:`${fmt(f.confirmed_kwh)} → ${fmt(f.delivered_kwh)} → ${fmt(f.verified_kwh)} kWh`, warn:f.non_delivery_kwh > 0.5 ? `non-delivery ${fmt(f.non_delivery_kwh)} kWh` : null})}
    ${SS.metric({l:"Revised procurement (scenario)", b:`DAM ${fmt(s.dam_kwh)} · G-DAM ${fmt(s.gdam_kwh)} · RTM ${fmt(s.rtm_buy_kwh)} kWh`})}
    ${SS.metric({l:"Market adjustment / backup", b:`RTM ${rs(X.backup.rtm_cost_rs)}`, note:`unresolved over-schedule ${fmt(X.backup.unresolved_kwh)} kWh`})}
    ${SS.metric({l:"BESS support", b:`${fmt(X.bess.discharge_kwh || 0)} kWh discharged`, note:X.bess.note})}
    ${SS.metric({l:"Network in this scenario", b:`${fmt(X.constraints.total_overload_kwh, 1)} kWh overload`, warn:X.constraints.total_overload_kwh > 0.05 ? (X.constraints.overloaded_assets || []).join(", ") : null})}</div>
  <div class="grid g2 mt"><div class="panel"><h3>Remaining grid headroom (planned schedule)</h3><div class="scroll"><table><tr><th>Asset</th><th>Limit kW</th><th>Peak kW</th><th>Min headroom kW</th><th>Loading</th></tr>
      ${hd.map(([a, v]) => `<tr><td><b>${esc(a)}</b></td><td>${fmt(v.limit_kw)}</td><td>${fmt(v.peak_kw)}</td><td class="${v.min_headroom_kw < -1e-3 ? "bad" : v.min_headroom_kw < 0.05 * v.limit_kw ? "warn" : ""}">${fmt(v.min_headroom_kw, 1)}</td><td style="min-width:110px">${SS.bar(100 * v.peak_kw / v.limit_kw)}</td></tr>`).join("")}</table></div></div>
    <div class="panel"><h3>Backup and price exposure</h3>
      ${X.constraints.total_overload_kwh > 0.05 ? `<div class="note bad">With this delivery scenario ${esc((X.constraints.overloaded_assets || []).join(", "))} is overloaded by ${fmt(X.constraints.total_overload_kwh, 1)} kWh: the plan is feasible only if customers deliver what they confirmed. The DISCOM needs more confirmed participation, an assumed upgrade, or must treat this as an unavoidable network constraint — no reserve is invented here.</div>` : ""}
      <p class="small">${esc(X.backup.note)}.</p>
      <p class="small">Planned day-ahead purchases: DAM ${fmt(P.planned.dam)} kWh, G-DAM ${fmt(P.planned.gdam)} kWh. Modelled market-position benefit of the plan ${rs(P.benefit_planned_rs)}/day; in this scenario ${rs(s.benefit_vs_baseline_rs)}/day. Actual trading profit: NOT COMPUTED.</p>
      <p class="small">Incentives paid in this scenario ${rs(X.incentive.paid_rs)} (net system value ${rs(X.incentive.net_system_value_rs)}).</p>
      <p class="small muted">Change the price stress on <a href="#re/risk">Demand response &amp; procurement risk</a>.</p></div></div>`;
  $("#dScen").onchange = e => { st.dScen = e.target.value; SS.render(); };
};
})();
