/* Flexibility planner: the existing five-step full-site workflow on the real backend (POST /api/run). */
"use strict";
(() => {
const {$, $$, fmt, sgn, rs, esc, ev} = SS;
const SEG = {residential:"Residential (408 homes)", hospital:"Hospital HOS-1", industrial:"Industrial IND-1", commercial:"Commercial COM-1",
  water:"Water pumping WTR-1", ev_depot:"EV depot DEP-1", bess:"Utility BESS-1", pv:"Solar PV"};
const COL = {residential:"--s-res", hospital:"--s-hos", industrial:"--s-ind", commercial:"--s-com", water:"--s-wtr", ev_depot:"--s-ev", bess:"--s-bess", pv:"--sun"};
const CONTROL = {residential:["participation_pct","% of eligible homes enrolled"], hospital:["capacity_share_pct","% of eligible NON-CRITICAL flexible capacity"],
  industrial:["capacity_share_pct","% of eligible flexible process capacity"], commercial:["capacity_share_pct","% of eligible HVAC / refrigeration capacity"],
  water:["capacity_share_pct","% of pump flexibility available"], ev_depot:["vehicle_participation_pct","% of the 16 vehicle sessions enrolled"],
  bess:["availability_pct","% of the 250 kW power rating available"], pv:["availability_pct","% of modelled PV output (generation input, not participation)"]};
const ctxBanner = () => SS.state.ds === "dt4417" ? `<div class="note warn mb">The selected Operations site is the <b>DT #4417 recorded replay</b>, which cannot be re-optimised. The planner always
  runs on the <b>full-site planning network</b>; its runs feed the full-site Operations pages. <button class="ghost" onclick="SS.state.ds='fullsite';SS.store.set('ds','fullsite');SS.render()">Switch Operations to the full-site network</button></div>` : "";

/* ============================== 1. SITE OVERVIEW ============================== */
SS.pages["plan-overview"] = el => {
  const reg = SS.state.reg.registry, s = reg.segments, res = s.residential, U = SS.state.runs[SS.state.unmanagedRun];
  const kids = {}; reg.network.assets.forEach(a => (kids[a.parent] = kids[a.parent] || []).push(a));
  const lines = []; (function walk(id, pre){ (kids[id] || []).forEach((a, i, arr) => {
    if (["pv_connection","bess_connection","generator_connection"].includes(a.type) || (a.type === "bus" && !/LV$/.test(a.id))) return;
    const last = i === arr.length - 1; lines.push(pre + (last ? "└─ " : "├─ ") + a.id + (a.limit_kw ? `  [${fmt(a.limit_kw)} kW]` : "") + (a.evidence === "SYNTHETIC_ASSUMED" ? "  *synthetic" : ""));
    walk(a.id, pre + (last ? "   " : "│  ")); }); })(null, "");
  el.innerHTML = `${ctxBanner()}
  <div class="facts mb">${[["Modelled homes", res.homes_total, Object.entries(res.homes_by_dt).map(([k, v]) => `${k} ${v}`).join(" · ")],
    ["With flexible devices", res.eligible_homes, "eligible for enrolment"],
    ["Household devices", Object.values(res.devices).reduce((a, d) => a + d.count, 0) + res.pv_systems, `${res.devices.ac.count} AC · ${res.devices.pump.count} pump · ${res.devices.ev.count} EV · ${res.pv_systems} PV`],
    ["Facilities", ["hospital","industrial","commercial","water","ev_depot"].filter(x => s[x]).length, ["hospital","industrial","commercial","water","ev_depot"].map(x => s[x].asset).join(" · ")],
    ["Utility BESS", `${fmt((s.bess.components.find(c => c.type === "battery") || {}).charge_kw)} kW`, `BESS-1 at ${s.bess.node}`],
    ["Rated network assets", reg.network.assets.filter(a => a.limit_kw).length, "transformers, feeders, HT connection"]]
    .map(([l, v, n]) => `<div class="fact"><div class="l">${l}</div><div class="v">${typeof v === "number" ? fmt(v) : esc(v)}</div><div class="n">${esc(n)}</div></div>`).join("")}</div>
  <div class="grid g2">
    <div class="panel"><h3>Network hierarchy ${ev("SYNTHETIC_ASSUMED")}</h3><pre class="mono">${esc(lines.join("\n"))}</pre>
      <p class="small muted">Active-power capacity proxy (kVA × assumed pf). No voltage, reactive power, losses or protection modelled.</p></div>
    <div class="panel"><h3>Segments and evidence</h3>${Object.entries(s).map(([k, v]) => `<div style="margin-bottom:8px"><b>${SEG[k]}</b> ${ev(v.evidence || v.status)}<br>
      <span class="small muted">${esc(v.control || "")}</span></div>`).join("")}</div>
  </div>
  <div class="panel mt"><h3>Unmanaged site import (SS-1), reference day ${ev("MODELLED_FROM_REAL_INPUTS")}</h3><div class="chart"><canvas id="poChart"></canvas></div></div>
  <div class="grid g3 mt">
    <div class="panel"><h3>Population: 408 homes vs 480</h3><p class="small">${esc(reg.population_note)}</p></div>
    <div class="panel"><h3>Data classification</h3><div class="small">${Object.entries(reg.data_classes).map(([k, v]) => `<div style="margin:3px 0">${ev(v)} <b>${esc(k)}</b></div>`).join("")}</div></div>
    <div class="panel"><h3>Not modelled ${ev("NOT_MODELLED")}</h3><ul class="tight small">${reg.not_modelled.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>
  </div>`;
  if (U){ const o = SS.lineOpts("kW"); o.plugins.ssBands = {bands:SS.windowBands([{from:36,to:68,kind:"day",label:"daytime 09–17"},{from:72,to:92,kind:"evening",label:"evening 18–23"}])};
    SS.chart("poChart", {type:"line", data:{labels:SS.HH, datasets:[{label:"Unmanaged SS-1 import", data:U.series.site_import_unmanaged_kw, borderColor:"#3279B8", pointRadius:0, borderWidth:2},
      {label:"SS-1 proxy limit", data:Array(96).fill(U.network.assets["SS-1"].limit_kw), borderColor:"#BE3E3E", borderDash:[2,3], pointRadius:0, borderWidth:1}]}, options:o}); }
};

/* ============================== 2. CONFIGURATION ============================== */
function segInfo(k){
  const s = SS.state.reg.registry.segments[k];
  if (k === "residential"){ const d = s.devices;
    return `Eligible: <b>${s.eligible_homes}</b> of ${s.homes_total} homes · AC ${d.ac.count}, pumps ${d.pump.count}, EVs ${d.ev.count}<br>
      Rated: AC ${fmt(d.ac.rated_kw)} kW · pump ${fmt(d.pump.rated_kw)} kW · EV ${fmt(d.ev.rated_kw)} kW<br>
      EVs at home 09–17: ${fmt(100 * s.ev_share_available_09_17, 0)} %<br><span class="muted">${esc(s.constraints)}</span>`; }
  if (k === "pv") return `Output: ${Object.entries(s.kwh_day).map(([a, v]) => `${a} ${fmt(v)} kWh/day`).join(" · ")}<br>Curtailment ${esc(s.curtailment)}`;
  const flex = s.components.filter(c => c.flexible), fixed = s.components.filter(c => c.type === "fixed");
  let h = flex.map(c => c.type === "battery" ? `${esc(c.component)}: charge ${fmt(c.charge_kw)} / discharge ${fmt(c.discharge_kw)} kW` :
    `${esc(c.component)}: ${fmt(c.p_min_kw)}–${fmt(c.p_max_kw)} kW (up ${fmt(c.max_up_kw)}, down ${fmt(c.max_down_kw)})`).join("<br>");
  if (fixed.length) h += `<br><span class="muted">Fixed: ${fixed.map(c => esc(c.component) + (c.protected ? " (PROTECTED)" : "")).join("; ")}</span>`;
  if (s.protected_note) h += `<br><b>${esc(s.protected_note)}</b>`;
  if (s.vehicles) h += `<br>${s.vehicles} vehicles; present 09–17: <b>${s.present_09_17}</b>`;
  if (s.not_modelled) h += `<br>${(Array.isArray(s.not_modelled) ? s.not_modelled : [s.not_modelled]).map(x => ev("NOT_MODELLED", x) + " " + esc(x)).join("<br>")}`;
  return h;
}
SS.pages["plan-config"] = el => {
  const st = SS.state, R = st.reg;
  el.innerHTML = `${ctxBanner()}
  <div class="panel mb"><h3>Presets ${ev("ASSUMED_SCENARIO")}</h3><p class="small muted">${esc(R.preset_label)}</p>
    <div class="presets" id="presets">${Object.entries(R.presets).map(([k, p]) => `<button class="btn ${st.cfg.name === p.name ? "on" : ""}" data-k="${k}">${esc(p.name)}</button>`).join("")}
      <button class="btn ${/^Custom/.test(st.cfg.name) ? "on" : ""}" data-k="custom">Custom (keep current values)</button></div>
    <p class="small" style="margin:10px 0 0"><b>Eligible → Enrolled → Available → Feasible → Dispatched.</b> The sliders set <i>enrolment</i>; availability windows and hard constraints
      decide what is feasible, and the optimiser decides what is dispatched. Participation does not guarantee dispatch.</p></div>
  <div class="grid g3" id="segCards"></div>
  <p class="mt"><button class="primary" onclick="SS.go('plan','run')">Next: run optimisation →</button></p>`;
  $$("#presets button", el).forEach(b => b.onclick = () => {
    if (b.dataset.k !== "custom") st.cfg = structuredClone(R.presets[b.dataset.k]); else if (!/^Custom/.test(st.cfg.name)) st.cfg.name = "Custom: " + st.cfg.name;
    SS.render(); });
  const box = $("#segCards");
  Object.keys(CONTROL).forEach(k => {
    const [key, label] = CONTROL[k], val = st.cfg.segments[k][key], s = R.registry.segments[k];
    const c = document.createElement("div"); c.className = "panel segcard"; c.style.borderLeftColor = SS.css(COL[k]);
    c.innerHTML = `<h3>${SEG[k]}</h3><div class="small">${label}</div>
      <div class="seg-ctl" style="margin:6px 0"><input type="range" min="0" max="100" step="5" value="${val}" aria-label="${SEG[k]}"><input type="number" min="0" max="100" step="1" value="${val}"> %</div>
      ${k === "residential" ? `<div class="seg-ctl small">${["ac","pump","ev"].map(d => `<label><input type="checkbox" data-d="${d}" ${st.cfg.segments.residential.devices[d] ? "checked" : ""}> ${d.toUpperCase()}</label>`).join("")}</div>` : ""}
      <div class="small" style="margin-top:6px">${segInfo(k)}</div>
      <div style="margin-top:6px">${ev(s.evidence || s.status, s.evidence)} ${k === "pv" ? ev("MODELLED_FROM_REAL_INPUTS", "PV from real irradiance") : ev("ASSUMED_SCENARIO", "participation share")}</div>
      <div class="small muted" style="margin-top:4px">Window: ${esc(s.window || "all day")}</div>`;
    const [rng, num] = c.querySelectorAll("input[type=range],input[type=number]");
    const set = x => { x = Math.max(0, Math.min(100, Number(x) || 0)); rng.value = num.value = x; st.cfg.segments[k][key] = x;
      if (!/^Custom/.test(st.cfg.name)) st.cfg.name = "Custom: " + st.cfg.name; $$("#presets button", el).forEach(b => b.classList.toggle("on", b.dataset.k === "custom")); };
    rng.oninput = e => set(e.target.value); num.onchange = e => set(e.target.value);
    c.querySelectorAll("input[type=checkbox]").forEach(cb => cb.onchange = () => { st.cfg.segments.residential.devices[cb.dataset.d] = cb.checked;
      if (!/^Custom/.test(st.cfg.name)) st.cfg.name = "Custom: " + st.cfg.name; });
    box.appendChild(c);
  });
};

/* ============================== 3. RUN ============================== */
const STEPS = [
  ["Loading selected dataset", "Full-site inputs, network limits, prices and registry are built once when the server starts and reused.", null],
  ["Preparing participation and availability", "Enrolment applied in seeded order; capacity shares narrow each flexible component around today's schedule.", 0],
  ["Reading network constraints", "Unmanaged baseline evaluated against every rated asset's limit.", 1],
  ["Preparing the optimisation problem", "One simultaneous LP for all participating segments (built and solved in one backend step).", 2],
  ["Running the joint optimiser", "Lexicographic: minimise network violation first, then the objective.", 2],
  ["Recomputing network feasibility", "Loading, ≥95/99/100 % blocks, overload energy, new daytime peaks, zero margin.", 4],
  ["Recalculating economics and verification", "Hard-constraint checks, accounting identities, perspectives, customers, field rules.", 5],
  ["Saving the result", "Configuration and result written under results/full_site_demo/runs/<run id>/ (git-ignored).", 6]];
function stepsHtml(out, busy){
  return `<ol class="steps">${STEPS.map(([t, d, i]) => {
    const s = out && i !== null ? out.stages[i] : null; const cls = out ? "done" : busy ? "busy" : "";
    const tm = out ? (i === null ? "cached" : s ? `t = ${fmt(s.ended_s, 3)} s` : "") : "";
    return `<li class="${cls}"><span>${t}<div class="d">${esc(d)}${s ? " — " + esc(s.stage) : ""}</div></span><span class="t">${tm}</span></li>`; }).join("")}</ol>`;
}
SS.pages["plan-run"] = el => {
  const st = SS.state, R = st.reg, last = SS.activeRun();
  el.innerHTML = `${ctxBanner()}
  <div class="grid g2">
    <div class="panel"><h3>Scenario</h3>
      <div class="grid" style="gap:8px">
        <label class="small">Name <input type="text" id="runName" style="width:100%" value="${esc(st.cfg.name)}"></label>
        <label class="small">Market basis <select id="runPrice">${Object.keys(R.prices).map(p => `<option ${p === st.cfg.price ? "selected" : ""}>${p}</option>`).join("")}</select></label>
        <div class="small muted" id="priceNote">${esc(R.prices[st.cfg.price])}</div>
        <label class="small">Objective <select id="runObj">${Object.entries(R.objectives).map(([k, v]) => `<option value="${k}" ${k === st.cfg.objective ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></label>
      </div>
      <p style="margin-top:14px"><button class="primary" id="runBtn">Run optimisation</button> <span class="small" id="runStatus"></span></p>
      <p class="small muted">Runs the Stage 11E simultaneous LP for exactly this configuration. Runs are keyed by configuration hash, so an identical configuration returns the stored result.</p>
      <h3 class="mt">Active configuration</h3>
      <div class="kv small">${Object.entries(CONTROL).map(([k, [key]]) => `<div>${SEG[k]}</div><div>${fmt(st.cfg.segments[k][key])} %${k === "residential" ? " · " + Object.entries(st.cfg.segments.residential.devices).filter(([, v]) => v).map(([d]) => d.toUpperCase()).join("+") : ""}</div>`).join("")}</div>
      <details class="mt"><summary class="small muted">Configuration JSON sent to POST /api/run</summary><pre id="cfgPreview">${esc(JSON.stringify(st.cfg, null, 1))}</pre></details></div>
    <div class="panel"><h3>What the backend does <span class="r small muted" id="runHdr">${last ? `last: run <code>${last.run_id}</code> · ${fmt(last.runtime_s, 2)} s` : ""}</span></h3>
      <div id="steps">${stepsHtml(st.justRan ? last : null, false)}</div>
      <p class="small muted">Steps are reported by the backend when the run completes, with the time each one ended. The page does not animate or invent intermediate progress.</p></div>
  </div>`;
  $("#runName").oninput = e => { st.cfg.name = e.target.value; $("#cfgPreview").textContent = JSON.stringify(st.cfg, null, 1); };
  $("#runPrice").onchange = e => { st.cfg.price = e.target.value; $("#priceNote").textContent = R.prices[st.cfg.price]; $("#cfgPreview").textContent = JSON.stringify(st.cfg, null, 1); };
  $("#runObj").onchange = e => { st.cfg.objective = e.target.value; $("#cfgPreview").textContent = JSON.stringify(st.cfg, null, 1); };
  $("#runBtn").onclick = async () => {
    $("#runBtn").disabled = true; $("#runStatus").innerHTML = `<span class="spinner"></span> backend working…`; $("#steps").innerHTML = stepsHtml(null, true);
    try { const out = await SS.run(structuredClone(st.cfg)); SS.setActive(out.run_id); st.justRan = true;
      $("#steps").innerHTML = stepsHtml(out, false); $("#runStatus").innerHTML = `<span class="ok">complete</span> · run <code>${out.run_id}</code> · ${fmt(out.runtime_s, 2)} s`;
      $("#runHdr").innerHTML = `run <code>${out.run_id}</code>`; SS.renderHeader();
      setTimeout(() => SS.go("plan", "results"), 900); }
    catch(e){ $("#runStatus").innerHTML = `<span class="bad">error: ${esc(e.message)}</span>`; $("#steps").innerHTML = stepsHtml(null, false); }
    finally { $("#runBtn").disabled = false; }
  };
};

/* ============================== 4. RESULTS ============================== */
function narrative(o){
  const e = o.energy, n = o.network, ec = o.economics, q = ec.perspectives, out = [];
  if (!o.players.length) return ["No segment participates: this is the unmanaged baseline. Nothing is moved and every result is zero by construction."];
  out.push(`The plan moves <b>${fmt(e.shifted_kwh)} kWh</b> in time: ${fmt(e.evening_energy_removed_kwh)} kWh out of ${esc(e.windows.evening)} and ${fmt(e.afternoon_energy_added_kwh)} kWh into ${esc(e.windows.afternoon)}.`);
  out.push(`Net daily energy changes by <b>${sgn(e.net_daily_change_kwh, 1)} kWh</b>${e.net_daily_change_kwh > .5 ? " (storage losses and AC decay) — shifted, not saved" : ""}.`);
  out.push(`Evening peak ${fmt(e.evening_peak_unmanaged_kw)} → <b>${fmt(e.evening_peak_optimised_kw)} kW</b>; whole-day peak ${fmt(e.day_peak_unmanaged_kw)} → <b class="${e.day_peak_optimised_kw > e.day_peak_unmanaged_kw + .5 ? "bad" : ""}">${fmt(e.day_peak_optimised_kw)} kW</b>${e.new_daytime_peak ? ` — a new daytime peak of ${fmt(e.daytime_peak_optimised_kw)} kW` : ""}.`);
  out.push(n.overloaded.length ? `<span class="bad">Overload remains</span> at ${n.overloaded.join(", ")} (${fmt(n.total_overload_kwh, 1)} kWh).` : "No asset is overloaded in the plan.");
  out.push(`Modelled procurement-cost reduction <b>${rs(ec.modelled_procurement_cost_reduction_rs)}/day</b>; after programme and BESS costs the society view is <b class="${q.society_resource_upper_bound_rs_day_eq < 0 ? "bad" : ""}">${rs(q.society_resource_upper_bound_rs_day_eq)}</b> and the DISCOM view <b class="${q.discom_position_upper_bound_rs_day_eq < 0 ? "bad" : ""}">${rs(q.discom_position_upper_bound_rs_day_eq)}</b> (both upper bounds: facility programme costs not computed).`);
  return out;
}
SS.pages["plan-results"] = el => {
  const o = SS.activeRun();
  if (!o){ el.innerHTML = `<div class="empty">No run yet. <button class="btn" onclick="SS.go('plan','run')">Run optimisation</button></div>`; return; }
  const e = o.energy, ec = o.economics, q = ec.perspectives, n = o.network, b = o.pv_bess.bess, cu = o.customers, hb = cu.household_bills;
  const resNet = o.segments.residential.net_change_kwh, rec = o.reconciliation;
  const R = (l, v, cls="", sub=false, tot=false, chip="") => `<tr class="${sub ? "sub" : ""} ${tot ? "tot" : ""}"><td>${l} ${chip}</td><td class="${cls}">${typeof v === "number" ? rs(v) : v}</td></tr>`;
  el.innerHTML = `${ctxBanner()}
  <div class="panel mb"><h3>${esc(o.config.name)} ${ev("ASSUMED_SCENARIO")} <span class="r small"><a href="/api/runs/${o.run_id}/download/json">JSON</a> · <a href="/api/runs/${o.run_id}/download/csv">interval CSV</a> ·
    <a href="/api/runs/${o.run_id}/download/summary">summary CSV</a> · <a href="/api/runs/${o.run_id}/download/report">report</a></span></h3>
    <div class="small muted">Run <code>${o.run_id}</code> · ${o.config.price} · ${esc(o.objective_text)} · ${esc(o.price_basis)}<br>
      Participating: ${o.players.join(", ") || "none"} · ${o.verification.n_checks} hard-constraint checks passed · accounting identities ${rec.all_passed ? "<span class='ok'>reconcile</span>" : "<span class='bad'>DO NOT reconcile</span>"} · completed ${esc(o.completed_at || "")}</div></div>
  <div class="panel mb"><h3>Reading this result</h3><ul class="tight">${narrative(o).map(x => `<li>${x}</li>`).join("")}</ul></div>
  <h3 class="mb">Energy</h3>
  <div class="metrics mb">
    ${SS.metric({l:"Energy shifted (moved, not saved)", b:e.shifted_kwh, unit:"kWh"})}
    ${SS.metric({l:"Added " + e.windows.afternoon, b:e.afternoon_energy_added_kwh, unit:"kWh"})}
    ${SS.metric({l:"Removed " + e.windows.evening, b:e.evening_energy_removed_kwh, unit:"kWh"})}
    ${SS.metric({l:"Net daily energy change", b:e.net_daily_change_kwh, unit:"kWh", d:1, cls:e.net_daily_change_kwh > .5 ? "flag" : ""})}
    ${SS.metric({l:"Storage / device losses", b:b.losses_kwh + Math.max(0, resNet), unit:"kWh", d:1, note:`BESS round trip ${fmt(b.losses_kwh,1)} kWh · household stores (AC decay, pump) ${fmt(resNet,1)} kWh`})}
  </div>
  <h3 class="mb">Peak and network</h3>
  <div class="metrics mb">
    ${SS.metric({l:"Evening peak (SS-1)", b:e.evening_peak_unmanaged_kw, a:e.evening_peak_optimised_kw, unit:"kW", delta:e.evening_peak_optimised_kw - e.evening_peak_unmanaged_kw, dd:"ok"})}
    ${SS.metric({l:"Whole-day peak (SS-1)", b:e.day_peak_unmanaged_kw, a:e.day_peak_optimised_kw, unit:"kW", delta:e.day_peak_optimised_kw - e.day_peak_unmanaged_kw,
      dd:e.day_peak_optimised_kw > e.day_peak_unmanaged_kw + .5 ? "bad" : "ok", cls:e.day_peak_optimised_kw > e.day_peak_unmanaged_kw + .5 ? "alarm" : "",
      warn:e.day_peak_optimised_kw > e.day_peak_unmanaged_kw + .5 ? "Overall peak rises" : ""})}
    ${SS.metric({l:"Daytime rebound peak", b:e.daytime_peak_unmanaged_kw, a:e.daytime_peak_optimised_kw, unit:"kW", cls:e.new_daytime_peak ? "flag" : "", warn:e.new_daytime_peak ? "New daytime peak" : ""})}
    ${SS.metric({l:"Asset overload energy", b:n.total_overload_kwh, unit:"kWh", d:1, cls:n.overloaded.length ? "alarm" : "", note:n.overloaded.join(", ") || "none"})}
    ${SS.metric({l:"Zero-margin constraints", b:n.zero_margin.length, note:n.zero_margin.join(", ") || "none", cls:n.zero_margin.length ? "flag" : ""})}
  </div>
  <div class="grid g2">
    <div class="panel"><h3>Site import before and after (SS-1)</h3><div class="chart"><canvas id="resChart"></canvas></div>
      <p class="small muted">Aggregate site series; no household-level data. ${o.series.price_rs_kwh ? "" : "IEX price curves are internal and not plotted."}</p></div>
    <div class="panel"><h3>When and where energy moves (change by segment)</h3><div class="chart"><canvas id="segChart"></canvas></div></div>
  </div>
  <div class="grid g2 mt">
    <div class="panel"><h3>Accounting bridge (₹/day) ${ev("MODELLED_FROM_REAL_INPUTS")}</h3>
      <table class="bridge">
        <tr class="hd"><td colspan="2">Procurement (site import × ${o.config.price})</td></tr>
        ${R("Unmanaged procurement cost", ec.procurement_cost_unmanaged_rs)}${R("Optimised procurement cost", ec.procurement_cost_optimised_rs)}
        ${R("Gross modelled procurement-cost reduction", ec.modelled_procurement_cost_reduction_rs, "", false, true)}
        ${R("value of removed-energy procurement", ec.value_of_removed_energy_rs, "", true)}${R("cost of added energy", -ec.cost_of_added_energy_rs, "", true)}
        <tr class="hd"><td colspan="2">Operating view</td></tr>
        ${R("Battery throughput wear", -ec.bess_throughput_wear_rs)}${R("Operating benefit after wear", q.operating_benefit_net_of_wear_rs, "", false, true)}
        <tr class="hd"><td colspan="2">Society view (annualised costs as daily equivalents; wear not deducted again)</td></tr>
        ${R("Gross modelled procurement-cost reduction", ec.modelled_procurement_cost_reduction_rs)}
        ${R(`Residential programme costs <span class="faint small">(range ${ec.residential_programme_range ? rs(ec.residential_programme_range.low) + "–" + rs(ec.residential_programme_range.high) : "—"})</span>`, -ec.residential_programme_rs_day_eq, "", false, false, ev("SYNTHETIC_ASSUMED"))}
        ${R("BESS annualised costs", -ec.bess_annualised_rs_day_eq, "", false, false, ev("SYNTHETIC_ASSUMED"))}
        ${R("Facility programme costs", "NOT COMPUTED", "warn", false, false, ev("NOT_MODELLED"))}
        ${R("Society-level result (upper bound)", q.society_resource_upper_bound_rs_day_eq, q.society_resource_upper_bound_rs_day_eq < 0 ? "bad" : "", false, true)}
        <tr class="hd"><td colspan="2">DISCOM view</td></tr>
        ${R("Retail bill changes (transfer; − = customers pay less)", ec.bill_changes_total_rs)}
        ${R("DISCOM-level result (upper bound)", q.discom_position_upper_bound_rs_day_eq, q.discom_position_upper_bound_rs_day_eq < 0 ? "bad" : "", false, true)}
        <tr class="hd"><td colspan="2">Missing costs and unmodelled transfers</td></tr>
        <tr class="sub"><td>Facility programme costs · customer incentives · reinforcement alternative · annual / NPV / payback</td><td class="warn">NOT COMPUTED</td></tr>
      </table>
      <p class="small muted">${esc(ec.wording)}. ${esc(q.wear_rule)}.</p></div>
    <div class="panel"><h3>Reconciliation (computed by the backend)</h3>
      <table><tr><th>Identity</th><th>Residual</th><th></th></tr>${rec.identities.map(x => `<tr><td class="small">${esc(x.identity)}</td><td>${x.residual.toExponential(1)}</td><td class="${x.passed ? "ok" : "bad"}">${x.passed ? "✓" : "✗"}</td></tr>`).join("")}</table>
      <p class="small muted">Tolerance ${rec.tolerance}. Residuals near 1e-12 are floating-point rounding.</p></div>
  </div>
  <div class="grid g2 mt">
    <div class="panel"><h3>Segment contribution and participation</h3><div class="scroll"><table><tr><th>Segment</th><th>Participation</th><th>Shifted</th><th>Added 09–17</th><th>Removed 18–23</th><th>Net</th><th>₹</th></tr>
      ${Object.entries(o.segments).map(([k, v]) => `<tr><td>${SEG[k]}</td><td class="small l">${partText(k, v.participation)}</td><td>${fmt(v.shifted_kwh,1)}</td><td>${fmt(v.afternoon_added_kwh,1)}</td><td>${fmt(v.evening_removed_kwh,1)}</td><td>${fmt(v.net_change_kwh,1)}</td><td>${fmt(v.procurement_reduction_rs)}</td></tr>`).join("")}</table></div>
      <p class="small muted">Participation does not guarantee dispatch. Segment values sum to the site total (reconciled).</p></div>
    <div class="panel"><h3>Customers and service</h3>
      ${typeof hb === "string" ? `<p class="small">${esc(hb)}</p>` : `<table><tr><th>Households (${hb.ASSUMED_base.homes_with_devices} eligible)</th><th>ASSUMED ToD</th><th>Flat slab</th></tr>
        <tr><td>Better off</td><td class="ok">${hb.ASSUMED_base.better_off}</td><td>${hb.TPDDL_DOM_base.better_off}</td></tr><tr><td>Worse off</td><td class="warn">${hb.ASSUMED_base.worse_off}</td><td>${hb.TPDDL_DOM_base.worse_off}</td></tr>
        <tr><td>Unchanged</td><td>${hb.ASSUMED_base.unchanged}</td><td>${hb.TPDDL_DOM_base.unchanged}</td></tr><tr><td>Mean ₹/day (p05 / p95)</td><td>${fmt(hb.ASSUMED_base.mean,2)} (${fmt(hb.ASSUMED_base.p05,2)} / ${fmt(hb.ASSUMED_base.p95,2)})</td><td>${fmt(hb.TPDDL_DOM_base.mean,2)}</td></tr></table>`}
      <div class="kv small mt"><div>AC comfort (1 K borrow band)</div><div>${fmt(cu.residential_comfort.warm_k_hours_total,0)} K·h, ${cu.residential_comfort.acs_dispatched} ACs</div>
        <div>EV departure energy met</div><div class="${cu.ev_departure_energy_met ? "ok" : "bad"}">${cu.ev_departure_energy_met ? "yes" : "NO"}</div>
        <div>Inventories end ≥ unmanaged</div><div>${Object.values(cu.inventories).every(v => v.end >= v.unmanaged_end - 1e-3) ? "yes (all)" : "NO"}</div>
        <div>Buildings</div><div>${Object.entries(cu.building_comfort).map(([k, v]) => `${esc(k.split(":")[0])} ${fmt(v.min_c,1)}–${fmt(v.max_c,1)} °C`).join("; ") || "not scheduled"}</div>
        <div>Facility bills (ASSUMED C&amp;I ToD)</div><div>${Object.entries(cu.facility_bills).map(([f, v]) => `${f} ${fmt(v.change_rs)}`).join(" · ")}</div></div></div>
  </div>
  <div class="grid g2 mt">
    <div class="panel"><h3>Environmental indicators</h3>
      <div class="kv small"><div>CO₂ change, <b>average</b> factor (CEA v21, 0.710 t/MWh) ${ev("REAL_OFFICIAL_STATISTICS")}</div><div>${sgn(o.emissions.tco2_change * 1000, 1)} kg/day</div>
        <div>Marginal-emissions estimate</div><div>${ev("NOT_MODELLED")}</div><div>Avoided curtailment</div><div>${ev("NOT_MODELLED", "no curtailment data")}</div>
        <div>PV local utilisation</div><div>${fmt(o.pv_bess.pv.base_local_utilisation * 100, 1)} → ${fmt(o.pv_bess.pv.local_utilisation * 100, 1)} %</div></div>
      <p class="small muted">An average factor makes CO₂ follow net energy only; it cannot show the benefit or cost of moving energy between hours. ${esc(o.pv_bess.pv.note || "")}</p></div>
    <div class="panel"><h3>Warnings</h3><ul class="tight small">${o.warnings.map(w => `<li>${esc(w)}</li>`).join("")}</ul></div>
  </div>
  <div class="panel mt"><h3>Network feasibility (recomputed for this run)</h3><div class="scroll"><table><tr><th>Asset</th><th>Limit kW</th><th>Peak before</th><th>Peak after</th><th>Loading</th><th></th><th>≥95 %</th><th>≥99 %</th><th>≥100 %</th><th>Overload kWh</th><th>Max over kW</th><th>New day peak</th></tr>
    ${Object.entries(n.assets).sort((a, b) => b[1].loading_pct - a[1].loading_pct).map(([k, v]) => `<tr><td>${k}</td><td>${fmt(v.limit_kw)}</td><td>${fmt(v.base_peak_kw)}</td><td>${fmt(v.peak_kw)}</td><td>${fmt(v.loading_pct,1)} %</td><td>${SS.bar(v.loading_pct, v.base_loading_pct)}</td>
      <td>${v.blocks_ge_95}</td><td>${v.blocks_ge_99}</td><td>${v.blocks_ge_100}</td><td class="${v.overload_kwh > 1e-3 ? "bad" : ""}">${fmt(v.overload_kwh,1)}</td><td>${fmt(v.max_overload_kw,1)}</td><td>${v.new_daytime_peak ? "yes" : ""}</td></tr>`).join("")}</table></div>
    <p class="small muted">${esc(n.note)}. Not assessable (no rating): ${n.not_assessable.join(", ")}.</p></div>`;
  const opt = SS.lineOpts("kW"); opt.plugins.ssBands = {bands:SS.windowBands([{from:36,to:68,kind:"day",label:"daytime"},{from:72,to:92,kind:"evening",label:"evening"}])};
  SS.chart("resChart", {type:"line", data:{labels:SS.HH, datasets:[
    {label:"Unmanaged", data:o.series.site_import_unmanaged_kw, borderColor:"#3279B8", borderDash:[5,4], pointRadius:0, borderWidth:1.8},
    {label:"Optimised", data:o.series.site_import_optimised_kw, borderColor:"#176B45", pointRadius:0, borderWidth:2.2},
    {label:"SS-1 limit", data:Array(96).fill(n.assets["SS-1"].limit_kw), borderColor:"#BE3E3E", borderDash:[2,3], pointRadius:0, borderWidth:1}]}, options:opt});
  SS.chart("segChart", {type:"bar", data:{labels:SS.HH, datasets:Object.keys(o.series.segment_change_kw).map(k => ({label:SEG[k], data:o.series.segment_change_kw[k], backgroundColor:SS.css(COL[k]), stack:"s"}))},
    options:Object.assign(SS.lineOpts("kW"), {scales:{x:{stacked:true, ticks:{maxTicksLimit:12}, grid:{display:false}}, y:{stacked:true, title:{display:true, text:"kW change vs unmanaged"}, grid:{color:"#E6ECE8"}}}})});
};
function partText(k, f){ if (!f || !Object.keys(f).length) return "—";
  if (k === "residential") return `${f.enrolled_homes}/${f.eligible_homes} homes; ${f.enrolled_devices} devices (${(f.device_categories || []).join(", ")})`;
  if (k === "ev_depot") return `${f.enrolled_vehicles}/${f.eligible_vehicles} vehicles; ${f.present_09_17} present 09–17`;
  if (f.share_pct !== undefined) return `${fmt(f.share_pct)} % · up ${fmt(f.participating_max_up_kw)} / down ${fmt(f.participating_max_down_kw)} kW`;
  return "—"; }

/* ============================== 5. COMPARISON ============================== */
const MET = [["scenario","Scenario"],["price","Price"],["objective","Objective"],["residential_participation_pct","Residential %"],["hospital_capacity_share_pct","Hospital %"],
  ["industrial_capacity_share_pct","Industrial %"],["commercial_capacity_share_pct","Commercial %"],["water_capacity_share_pct","Water %"],["ev_depot_vehicle_participation_pct","EV depot %"],
  ["bess_availability_pct","BESS %"],["shifted_kwh","Shifted kWh"],["afternoon_added_kwh","Added 09–17 kWh"],["evening_removed_kwh","Removed 18–23 kWh"],["net_energy_change_kwh","Net kWh"],
  ["evening_peak_after_kw","Evening peak kW"],["day_peak_after_kw","Day peak kW"],["modelled_procurement_cost_reduction_rs","Procurement reduction ₹"],["operating_benefit_net_of_wear_rs","Operating benefit ₹"],
  ["society_upper_bound_rs_day_eq","Society (upper bound) ₹"],["discom_upper_bound_rs_day_eq","DISCOM (upper bound) ₹"],["homes_worse_off_tod","Homes worse off (ToD)"],
  ["overload_kwh","Overload kWh"],["overloaded_assets","Overloaded"],["zero_margin_assets","Zero margin"],["co2_change_kg","ΔCO₂ kg (avg factor)"]];
SS.pages["plan-compare"] = el => {
  const st = SS.state;
  el.innerHTML = `${ctxBanner()}
  <div class="panel"><h3>Investment decision: what can flexibility handle, and what still needs storage or the network?</h3>
    <p class="small">Runs four separate joint optimisations on the <b>same network, day, market basis (${st.cfg.price}), objective and PV</b>, derived from your current configuration
      (“${esc(st.cfg.name)}”): reference, <b>A</b> flexibility alone, <b>B</b> BESS alone, <b>C</b> flexibility + BESS. <b>D</b> network reinforcement has no cost or rating inputs in this model.</p>
    <p><button class="primary" id="stratBtn">Compare strategies</button> <span class="small" id="stratStat"></span></p>
    <div id="stratBox"></div></div>
  <div class="panel mt"><h3>Completed runs</h3><div id="runList" class="small"></div>
    <p><button class="btn" id="quick3">Run unmanaged + base mixed + residential-led</button> <span class="small" id="cmpStatus"></span></p></div>
  <div class="panel mt"><h3>Side-by-side <span class="r small" id="cmpDl"></span></h3><div class="scroll" id="cmpTable"></div></div>
  <div class="panel mt"><h3>Energy and value by scenario</h3><div class="chart"><canvas id="cmpChart"></canvas></div></div>`;
  renderRunList(); renderCompare();
  $("#quick3").onclick = async () => { $("#cmpStatus").innerHTML = `<span class="spinner"></span> running…`;
    try { for (const k of ["unmanaged","base_mixed","residential_led"]){ const o = await SS.run(structuredClone(st.reg.presets[k])); st.compareSel.add(o.run_id); }
      $("#cmpStatus").textContent = "done"; renderRunList(); renderCompare(); } catch(e){ $("#cmpStatus").textContent = "error: " + e.message; } };
  $("#stratBtn").onclick = async () => { $("#stratBtn").disabled = true; $("#stratStat").innerHTML = `<span class="spinner"></span> four backend runs…`;
    try { const s = await SS.api("/api/strategies", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(st.cfg)});
      st.strategies = s; await Promise.all(Object.values(s.strategies).map(async x => { if (!st.runs[x.run_id]) st.runs[x.run_id] = await SS.api(`/api/runs/${x.run_id}`); }));
      $("#stratStat").textContent = ""; renderStrategies(); renderRunList(); }
    catch(e){ $("#stratStat").textContent = "error: " + e.message; } finally { $("#stratBtn").disabled = false; } };
  if (st.strategies) renderStrategies();
};
function renderStrategies(){
  const s = SS.state.strategies, S = s.strategies, reg = SS.state.reg.registry, codes = ["REF","A","B","C"];
  const row = (l, f, d=0, cls) => `<tr><td>${l}</td>${codes.map(c => { const v = f(S[c]); return `<td class="${cls ? cls(S[c]) : ""}">${typeof v === "number" ? fmt(v, d) : v}</td>`; }).join("")}<td class="muted">${l === "Lifecycle cost" ? "NOT COMPUTED" : "—"}</td></tr>`;
  const par = {}; reg.network.assets.forEach(a => par[a.id] = a.parent);
  const anc = id => { const o = []; while (par[id]){ id = par[id]; o.push(id); } return o; };
  const bessPath = anc("BESS-1"), over = S.REF.network.overloaded;
  const facts = [];
  over.forEach(a => { const below = bessPath.includes(a);
    facts.push(`<b>${a}</b> overload: reference ${fmt(S.REF.network.total_overload_kwh,1)} kWh; BESS alone ${fmt(S.B.network.total_overload_kwh,1)} kWh; flexibility alone ${fmt(S.A.network.total_overload_kwh,1)} kWh.
      BESS-1 ${below ? "is" : "is <b>not</b>"} located below ${a} (${["BESS-1", ...bessPath].slice(0, 5).join(" › ")}), so it ${below ? "can" : "cannot"} relieve it.`); });
  facts.push(`Interaction: C − (A + B) = ${Math.abs(s.interaction.value_rs) < 0.5 ? "₹0" : rs(s.interaction.value_rs)}/day — ${esc(s.interaction.note)}`);
  facts.push(`Lifecycle: ${esc(s.lifecycle)}`);
  $("#stratBox").innerHTML = `<div class="scroll"><table><tr><th>Measure</th>${codes.map(c => `<th>${c === "REF" ? "Reference" : c}</th>`).join("")}<th>D</th></tr>
    <tr><td class="small muted">Runs</td>${codes.map(c => `<td class="small"><code>${S[c].run_id}</code></td>`).join("")}<td class="small warn">NOT COMPUTED</td></tr>
    ${row("Evening peak kW", x => x.energy.evening_peak_optimised_kw)}
    ${row("Whole-day peak kW", x => x.energy.day_peak_optimised_kw, 0, x => x.energy.day_peak_optimised_kw > S.REF.energy.day_peak_optimised_kw + .5 ? "bad" : "")}
    ${row("Daytime peak (rebound) kW", x => x.energy.daytime_peak_optimised_kw)}
    ${row("Network overload kWh", x => x.network.total_overload_kwh, 1, x => x.network.total_overload_kwh > .01 ? "bad" : "ok")}
    ${row("Overloaded / zero margin", x => [...x.network.overloaded, ...x.network.zero_margin.filter(z => !x.network.overloaded.includes(z)).map(z => z + "⁰")].join(", ") || "none")}
    ${row("Shifted kWh", x => x.energy.shifted_kwh)}
    ${row("Net energy kWh", x => x.energy.net_daily_change_kwh, 1)}
    ${row("Procurement reduction ₹/day", x => x.economics.modelled_procurement_cost_reduction_rs)}
    ${row("BESS discharge kWh / wear ₹", x => `${fmt(x.bess.discharge_kwh)} / ${fmt(x.bess.wear_rs)}`)}
    ${row("BESS annualised ₹/day-eq", x => x.economics.bess_annualised_rs_day_eq)}
    ${row("Society (upper bound) ₹", x => x.perspectives.society_resource_upper_bound_rs_day_eq, 0, x => x.perspectives.society_resource_upper_bound_rs_day_eq < 0 ? "bad" : "")}
    ${row("DISCOM (upper bound) ₹", x => x.perspectives.discom_position_upper_bound_rs_day_eq, 0, x => x.perspectives.discom_position_upper_bound_rs_day_eq < 0 ? "bad" : "")}
    ${row("Homes worse / better off (ToD)", x => typeof x.customers === "string" ? "no change" : `${x.customers.ASSUMED_base.worse_off} / ${x.customers.ASSUMED_base.better_off}`)}
    <tr><td>Lifecycle cost</td>${codes.map(() => `<td class="warn">NOT COMPUTED</td>`).join("")}<td class="warn">NOT COMPUTED</td></tr></table></div>
    <p class="small muted">⁰ zero modelled margin. D: ${esc(s.reinforcement.reason)}</p>
    <ul class="tight small">${facts.map(f => `<li>${f}</li>`).join("")}</ul>
    <div class="note">Demand flexibility does not make BESS or reinforcement unnecessary: this comparison shows what each option does on one synthetic reference day, with lifecycle costs not computed.</div>`;
}
function renderRunList(){
  const st = SS.state, box = $("#runList"); if (!box) return;
  box.innerHTML = Object.values(st.runs).map(o => `<label style="display:block;margin:3px 0"><input type="checkbox" data-id="${o.run_id}" ${st.compareSel.has(o.run_id) ? "checked" : ""}>
    <b>${esc(o.config.name)}</b> · ${o.config.price} · ${o.config.objective} · <code>${o.run_id}</code> ${o.run_id === st.activeRun ? "<span class='ok'>(active)</span>" : `· <button class="ghost" data-act="${o.run_id}">make active</button>`}</label>`).join("") || "No runs yet.";
  $$("input[data-id]", box).forEach(cb => cb.onchange = () => { cb.checked ? st.compareSel.add(cb.dataset.id) : st.compareSel.delete(cb.dataset.id); renderCompare(); });
  $$("button[data-act]", box).forEach(b => b.onclick = () => { SS.setActive(b.dataset.act); SS.renderHeader(); renderRunList(); });
}
async function renderCompare(){
  const st = SS.state, ids = [...st.compareSel].filter(i => st.runs[i]); if (!$("#cmpTable")) return;
  if (!ids.length){ $("#cmpTable").innerHTML = "Select runs above."; return; }
  const {rows} = await SS.api("/api/compare?ids=" + ids.join(","));
  $("#cmpTable").innerHTML = `<table>${MET.map(([k, l]) => `<tr><th style="text-align:left">${l}</th>${rows.map(r => `<td>${esc(fmt(r[k], /net|co2/.test(k) ? 1 : 0))}</td>`).join("")}</tr>`).join("")}</table>`;
  $("#cmpDl").innerHTML = `<a href="/api/compare.csv?ids=${ids.join(",")}">Download comparison CSV</a>`;
  SS.chart("cmpChart", {type:"bar", data:{labels:rows.map(r => r.scenario), datasets:[
    {label:"Shifted kWh", data:rows.map(r => r.shifted_kwh), backgroundColor:"#176B45", yAxisID:"y"},
    {label:"Procurement reduction ₹", data:rows.map(r => r.modelled_procurement_cost_reduction_rs), backgroundColor:"#E98A2B", yAxisID:"y1"},
    {label:"Society upper bound ₹", data:rows.map(r => r.society_upper_bound_rs_day_eq), backgroundColor:"#2A9D9F", yAxisID:"y1"}]},
    options:{maintainAspectRatio:false, plugins:{legend:{position:"bottom"}}, scales:{x:{ticks:{autoSkip:false, maxRotation:30}}, y:{position:"left", title:{display:true, text:"kWh"}}, y1:{position:"right", title:{display:true, text:"₹/day"}, grid:{drawOnChartArea:false}}}}});
}
SS.planner = {SEG, CONTROL, COL, stepsHtml, segInfo};
})();
