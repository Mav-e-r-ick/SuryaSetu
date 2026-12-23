/* Operations area: Overview, Transformer, Customer, DISCOM, Field team. */
"use strict";
(() => {
const {$, $$, fmt, sgn, rs, esc, ev} = SS;
const C = {base:"#3279B8", opt:"#176B45", lim:"#BE3E3E", band:"rgba(50,121,184,.14)", sun:"#E98A2B", temp:"#8A7A5A"};

function scenToggle(){
  const d = SS.state.dt; return `<div class="toggle" id="scenTog">${Object.entries(d.scenario_names).filter(([k]) => k !== "baseline")
    .map(([k, v]) => `<button data-k="${k}" class="${k === SS.state.dtScen ? "on" : ""}">${esc(v)}</button>`).join("")}</div>`;
}
function bindScen(el){ $$("#scenTog button", el).forEach(b => b.onclick = () => { SS.state.dtScen = b.dataset.k; SS.render(); }); }
function noRun(el){ el.innerHTML = `<div class="empty">No full-site run is loaded yet. <button class="btn" onclick="SS.go('plan','run')">Run the optimiser</button></div>`; }

function loadDatasets(v, opt={}){
  const ds = [];
  if (v.series.band){
    ds.push({label:"Forecast P90", data:v.series.band.p90, borderWidth:0, pointRadius:0, fill:false, backgroundColor:C.band});
    ds.push({label:"Forecast P10–P90 band", data:v.series.band.p10, borderWidth:0, pointRadius:0, fill:"-1", backgroundColor:C.band});
  }
  ds.push({label:v.series.unmanagedLabel, data:v.series.unmanaged, borderColor:C.base, borderDash:[5,4], borderWidth:1.8, pointRadius:0});
  ds.push({label:v.series.optimisedLabel, data:v.series.optimised, borderColor:C.opt, borderWidth:2.4, pointRadius:0});
  ds.push({label:`Limit ${fmt(v.focus.limit_kw)} kW`, data:Array(96).fill(v.focus.limit_kw), borderColor:C.lim, borderWidth:1.2, borderDash:[2,3], pointRadius:0});
  return ds;
}
function loadChart(id, v, block){
  const o = SS.lineOpts("kW");
  o.plugins.ssBands = {bands:SS.windowBands(v.windows)}; o.plugins.ssCursor = {block};
  o.plugins.legend.labels = {filter:i => i.text !== "Forecast P90", boxWidth:12, boxHeight:3};
  return SS.chart(id, {type:"line", data:{labels:SS.HH, datasets:loadDatasets(v)}, options:o});
}
function pipeline(v){
  const steps = v.recorded
    ? [["Read meter, weather & market data","REAL_MEASURED"],["Forecast demand & stress","MODELLED_FROM_REAL_INPUTS"],["Discover household flexibility","MODELLED_FROM_REAL_INPUTS"],
       ["Respect comfort & device rules","MODELLED_FROM_REAL_INPUTS"],["Re-plan every 15 min","MODELLED_FROM_REAL_INPUTS"],["Operating plan & messages","MODELLED_FROM_REAL_INPUTS"],
       ["Measure vs unmanaged baseline","MODELLED_FROM_REAL_INPUTS"],["Economic & network value","MODELLED_FROM_REAL_INPUTS"]]
    : [["Read load, weather & market data","MODELLED_FROM_REAL_INPUTS"],["Forecast demand & stress","NOT_MODELLED"],["Discover flexibility in 7 segments","SYNTHETIC_ASSUMED"],
       ["Respect comfort, process, EV & network limits","SYNTHETIC_ASSUMED"],["Jointly optimise (one LP)","MODELLED_FROM_REAL_INPUTS"],["Operating plan by segment","ASSUMED_SCENARIO"],
       ["Measure vs unmanaged baseline","MODELLED_FROM_REAL_INPUTS"],["Economic & network value","MODELLED_FROM_REAL_INPUTS"]];
  return `<ol class="steps">${steps.map(([s, e]) => `<li class="${e === "NOT_MODELLED" ? "" : "done"}"><span>${s}</span><span>${ev(e)}</span></li>`).join("")}</ol>`;
}

/* ============================== OVERVIEW ============================== */
SS.pages["ops-overview"] = el => {
  const v = SS.view(); if (!v) return noRun(el);
  const m = v.m, upDay = m.dayPeak[1] > m.dayPeak[0] + 0.5, upDaytime = m.daytimePeak[1] > m.daytimePeak[0] + 0.5;
  const evd = v.recorded ? ev("MODELLED_FROM_REAL_INPUTS", v.focus.evidenceNote) : ev("MODELLED_FROM_REAL_INPUTS", "backend run on synthetic network with real-derived load");
  const scnEv = v.recorded ? "" : ev("ASSUMED_SCENARIO", "participation values are assumed");
  const r = v.run;
  el.innerHTML = `
  <div class="hero">
    <div><h1><strong>Move flexible demand.</strong> Protect the transformer. <em>Make better use of renewable energy.</em></h1>
      <p>SuryaSetu coordinates flexible electricity consumption across neighbourhoods and distribution assets, balancing network
      limits, customer requirements and electricity economics.</p></div>
    <div class="question"><b>The question:</b> before adding another battery or reinforcing the network, how much of the local evening
      peak can be economically managed through coordinated demand flexibility? <span class="muted">Batteries remain a possible
      complementary resource; this site does not claim flexibility replaces them, and it shows rebound peaks, added consumption
      and negative economics where they occur.</span></div>
  </div>
  <div class="story" aria-label="How SuryaSetu works">
    <div><b>Solar-rich daytime</b>cheap, plentiful midday energy</div>
    <div><b>Flexible demand</b>AC pre-cooling, pumps, EVs, HVAC, process stores</div>
    <div><b>Coordinated neighbourhood</b>one plan within comfort, process and network limits</div>
    <div><b>Lower evening stress</b>measured against the unmanaged baseline</div>
  </div>
  <div class="journey"><b>Demonstration journeys:</b>${[["customer/tomorrow","Residential home"],["customer/tomorrow","Shopping mall"],["customer/tomorrow","Cement grinding"],["ops/network","DISCOM operator"],["re/utilisation","Renewable integration"],["sim/journeys","Stress scenario"]]
    .map(([h, l], i) => `<a href="#${h}" onclick="SS.tmSet && SS.tmSet(['home','mall','cement'][${i}] || 'home')"><span>${"ABCDEF"[i]}</span>${l}</a>`).join("")}</div>
  <div class="metrics mb" id="v3kpi"></div>
  <div class="facts mb">${v.facts.map(([l, val, n]) => `<div class="fact"><div class="l">${l}</div><div class="v">${typeof val === "number" ? fmt(val) : esc(val)}</div><div class="n">${esc(n)}</div></div>`).join("")}</div>
  <div class="grid g-side">
    <div class="panel">
      <h3>24-hour load at ${esc(v.focus.name)} ${evd} ${scnEv}<span class="r">${v.recorded ? scenToggle() : `<span class="small muted" title="run ${r.run_id}">${esc(r.config.name)}</span>`}</span></h3>
      <div class="chart tall"><canvas id="ovChart"></canvas></div>
      <div class="chart-foot"><span>${v.recorded ? "Plan = simulated intervention in the recorded run" : "Plan = simulated by the backend for this run"}</span>
        <span>Limit: ${esc(v.focus.limitNote)}</span>
        <span>Shaded: ${esc(v.windowText.day)} · ${esc(v.windowText.evening)}</span></div>
      <p class="small muted" style="margin:6px 0 0">${esc(v.series.bandNote)}</p>
    </div>
    <div class="panel"><h3>How the plan is built here</h3>${pipeline(v)}
      <p class="small muted">${v.recorded ? "Recorded prototype run: the website replays it and cannot re-optimise it." : "Every configuration change is sent to the backend optimiser; nothing is estimated in the browser."}</p>
      <button class="btn" onclick="SS.go('sim','dtops')">Inspect the transformer →</button></div>
  </div>
  <div class="metrics mt" id="ovMetrics">
    ${SS.metric({l:"Evening peak", b:m.eveningPeak[0], a:m.eveningPeak[1], unit:"kW", delta:m.eveningPeak[1]-m.eveningPeak[0], dd:m.eveningPeak[1] < m.eveningPeak[0] ? "ok" : "warn",
      note:v.recorded ? "17:00–24:00 window" : "18:00–23:00 window"})}
    ${SS.metric({l:"Whole-day peak", b:m.dayPeak[0], a:m.dayPeak[1], unit:"kW", delta:m.dayPeak[1]-m.dayPeak[0], dd:upDay ? "bad" : "ok", cls:upDay ? "alarm" : "",
      warn:upDay ? "The whole-day peak rises: an evening reduction is not an overall peak reduction." : "", note:v.recorded ? `at ${m.dayPeakTime[0]} → ${m.dayPeakTime[1]}` : ""})}
    ${SS.metric({l:"Daytime peak (rebound)", b:m.daytimePeak[0], a:m.daytimePeak[1], unit:"kW", delta:m.daytimePeak[1]-m.daytimePeak[0], dd:upDaytime ? "warn" : "ok", cls:upDaytime ? "flag" : "",
      warn:upDaytime ? "New daytime peak created by moved load." : ""})}
    ${SS.metric({l:"Removed from the evening window", b:m.eveningRemoved, unit:"kWh", note:v.recorded ? "recorded M&V metric" : "SS-1 site import"})}
    ${SS.metric({l:"Added in the daytime window", b:m.daytimeAdded, unit:"kWh"})}
    ${SS.metric({l:"Net daily energy change", b:SS.sgn(m.net,1), unit:"kWh", cls:m.net > 0.5 ? "flag" : "", warn:m.net > 0.5 ? "Energy rises (losses, AC decay): shifted, not saved." : ""})}
    ${SS.metric({l:"Peak loading of the limit", b:m.loading[0], a:m.loading[1], unit:"%", d:1, cls:m.loading[1] >= 99.9 ? "alarm" : "",
      warn:m.loading[1] >= 100 ? "Above the proxy limit" : m.loading[1] >= 99.9 ? "Zero modelled margin" : ""})}
    ${m.hotspot ? SS.metric({l:"Hot-spot max (modelled, IEC 60076-7)", b:m.hotspot[0], a:m.hotspot[1], unit:"°C", d:1, delta:m.hotspot[1]-m.hotspot[0], dd:"ok",
        note:`loss of life ${fmt(m.lol[0],2)} → ${fmt(m.lol[1],2)} h`, evd:ev("MODELLED_FROM_REAL_INPUTS")})
      : SS.metric({l:"Transformer thermal impact", b:"not modelled", evd:ev("NOT_MODELLED", "no thermal model in the full-site network"), note:"full-site network has no thermal model"})}
    ${SS.metric({l:"Procurement-cost change", b:`${rs(m.cost[1]-m.cost[0])}/day`, note:`${rs(m.cost[0])} → ${rs(m.cost[1])}. ${esc(m.costLabel)} — a modelled reduction, not profit or realised savings`,
      evd:ev("MODELLED_FROM_REAL_INPUTS"), cls:"", warn:v.recorded ? "" : "2025 prices on a 2020 load day"})}
  </div>
  <div class="grid g2 mt">
    <div class="panel"><h3>What this run shows</h3><ul class="tight">${readout(v).map(x => `<li>${x}</li>`).join("")}</ul></div>
    <div class="panel"><h3>Trust panel ${SS.evLegend()}</h3>
      ${v.recorded ? `<div class="note warn"><b>Recorded prototype run.</b> ${esc(SS.state.dt.source.caveat)} Transformer load is the sum of household meters (no measured DT meter).
        Load 2020 and prices 2025 are joined by calendar date.</div>`
      : `<div class="note warn"><b>Representative synthetic network — not an actual TPDDL network.</b> One reference day: load 20 Jun 2020, IEX prices 20 Jun 2025 (non-contemporaneous).
        Participation is an ASSUMED SCENARIO; facilities, network and BESS are synthetic. No live control.</div>`}
      <p class="small"><button class="ghost" onclick="SS.go('ev','limits')">All assumptions & limitations →</button> · <button class="ghost" onclick="SS.go('ev','data')">Data & provenance →</button></p></div>
  </div>`;
  loadChart("ovChart", v);
  bindScen(el);
  if (SS.v3kpis) SS.v3kpis($("#v3kpi", el));
};
function readout(v){
  const m = v.m, out = [];
  const de = m.eveningPeak[1] - m.eveningPeak[0];
  out.push(`Evening peak ${de < 0 ? "falls" : "rises"} by <b>${fmt(Math.abs(de))} kW</b> (${fmt(m.eveningPeak[0])} → ${fmt(m.eveningPeak[1])} kW).`);
  const dd = m.dayPeak[1] - m.dayPeak[0];
  out.push(dd > 0.5 ? `<span class="bad">Whole-day peak rises by <b>${fmt(dd)} kW</b></span>: moved load creates a new peak elsewhere in the day.`
    : `Whole-day peak ${dd < -0.5 ? "falls by <b>" + fmt(-dd) + " kW</b>" : "is unchanged"}.`);
  out.push(`${fmt(m.eveningRemoved)} kWh leaves the evening window and ${fmt(m.daytimeAdded)} kWh is added in the daytime window; net change <b>${sgn(m.net,1)} kWh</b> — energy is <b>shifted, not saved</b>.`);
  if (m.overload[0] > 0.01 || m.overload[1] > 0.01) out.push(`Overload energy at this asset: ${fmt(m.overload[0],1)} → <b>${fmt(m.overload[1],1)} kWh</b>.`);
  if (v.recorded) out.push(`Modelled hot-spot maximum ${fmt(m.hotspot[0],1)} → ${fmt(m.hotspot[1],1)} °C; ageing ${fmt(m.lol[0],2)} → ${fmt(m.lol[1],2)} h loss of life (IEC 60076-7 model).`);
  else { const r = v.run; out.push(`Network: ${r.network.overloaded.length ? `<span class="bad">overload remains at ${r.network.overloaded.join(", ")} (${fmt(r.network.total_overload_kwh,1)} kWh)</span>` : "no modelled overload"}${r.network.zero_margin.filter(a => !r.network.overloaded.includes(a)).length ? `; zero margin at ${r.network.zero_margin.filter(a => !r.network.overloaded.includes(a)).join(", ")}` : ""}.`); }
  return out;
}

/* ============================== TRANSFORMER ============================== */
SS.pages["ops-transformer"] = el => {
  const st = SS.state, v = SS.view({asset:st.asset}); if (!v) return noRun(el);
  const m = v.m; let block = st.block !== undefined ? st.block : 78;
  el.innerHTML = `
  <div class="grid g-side">
    <div class="panel">
      <h3>${esc(v.focus.name)} — 15-minute loading ${ev(v.focus.evidence, v.focus.evidenceNote)}
        <span class="r">${v.recorded ? scenToggle() : `<select id="assetSel">${v.assets.map(a => `<option value="${a.id}" ${a.id === st.asset ? "selected" : ""}>${esc(a.label)}</option>`).join("")}</select>`}</span></h3>
      <div class="chart tall"><canvas id="txChart"></canvas></div>
      <div class="scrub"><span class="t" id="tT">--:--</span><input type="range" min="0" max="95" step="1" value="${block}" id="tR" aria-label="Time block">
        <span class="small muted">drag to inspect any 15-minute block</span></div>
      <div class="readout" id="tRead"></div>
      <div class="explain" id="tExp"></div>
    </div>
    <div class="panel"><h3>Operating boundary</h3>
      <div class="kv"><div>Rating</div><div>${v.focus.rated_kva ? fmt(v.focus.rated_kva) + " kVA" : "—"}</div>
        <div>Active-power limit used</div><div>${fmt(v.focus.limit_kw)} kW</div></div>
      <p class="small muted">${esc(v.focus.limitNote)}</p>
      <table class="mt"><tr><th>Measure</th><th>Unmanaged</th><th>Plan</th></tr>
        <tr><td>Evening peak</td><td>${fmt(m.eveningPeak[0])} kW</td><td>${fmt(m.eveningPeak[1])} kW</td></tr>
        <tr><td>Whole-day maximum</td><td>${fmt(m.dayPeak[0])} kW</td><td class="${m.dayPeak[1] > m.dayPeak[0] + .5 ? "bad" : ""}">${fmt(m.dayPeak[1])} kW</td></tr>
        <tr><td>Daytime peak (rebound)</td><td>${fmt(m.daytimePeak[0])} kW</td><td class="${m.daytimePeak[1] > m.daytimePeak[0] + .5 ? "warn" : ""}">${fmt(m.daytimePeak[1])} kW</td></tr>
        <tr><td>Peak loading</td><td>${fmt(m.loading[0],1)} %</td><td>${fmt(m.loading[1],1)} %</td></tr>
        <tr><td>Overload energy</td><td>${fmt(m.overload[0],1)} kWh</td><td class="${m.overload[1] > .01 ? "bad" : ""}">${fmt(m.overload[1],1)} kWh</td></tr>
        ${v.recorded ? `<tr><td>Blocks ≥ 80 % / ≥ 90 %</td><td>${m.blocks80[0]} / ${m.blocks90[0]}</td><td>${m.blocks80[1]} / ${m.blocks90[1]}</td></tr>
          <tr><td>Blocks ≥ 100 %</td><td>${m.blocks100[0]}</td><td>${m.blocks100[1]}</td></tr>`
        : `<tr><td>Blocks ≥ 95 / 99 / 100 % (plan)</td><td colspan="2">${m.blocks95} / ${m.blocks99} / ${m.blocks100[1]}</td></tr>`}
      </table>
      <h3 class="mt">Four different things — never interchangeable</h3>
      <div class="kv small">
        <div>Evening peak reduction</div><div>${sgn(m.eveningPeak[1]-m.eveningPeak[0])} kW</div>
        <div>Whole-day maximum peak change</div><div class="${m.dayPeak[1] > m.dayPeak[0] + .5 ? "bad" : ""}">${sgn(m.dayPeak[1]-m.dayPeak[0])} kW</div>
        <div>Energy shifted</div><div>${m.shifted !== null ? fmt(m.shifted) + " kWh" : "site level only"}</div>
        <div>Net energy change</div><div class="${m.net > .5 ? "warn" : ""}">${sgn(m.net,1)} kWh</div></div>
      <p class="small muted">${esc(m.shiftedNote)}.</p>
      ${v.recorded ? "" : `<p class="small"><button class="ghost" onclick="SS.go('sim','discomasset')">See this asset in the DISCOM console →</button></p>`}
    </div>
  </div>
  <div class="grid g2 mt">
    <div class="panel"><h3>Thermal response ${v.series.hotspot ? ev("MODELLED_FROM_REAL_INPUTS", "IEC 60076-7 model on modelled loading and real ambient") : ev("NOT_MODELLED")}</h3>
      ${v.series.hotspot ? `<div class="chart"><canvas id="thChart"></canvas></div>
        <p class="small muted">Hot-spot and top-oil temperatures are modelled (IEC 60076-7 difference equations), not measured. 98 °C is the reference hot-spot at which relative ageing = 1.</p>`
      : `<div class="note">The full-site planning network has <b>no transformer thermal model</b>. Loading is an active-power proxy (kVA × assumed power factor); hot-spot temperature, ageing, voltage and protection are not modelled.</div>`}</div>
    <div class="panel"><h3>Forecast risk ${v.series.band ? ev("MODELLED_FROM_REAL_INPUTS") : ev("NOT_MODELLED")}</h3>
      ${v.series.band ? `<div class="kv"><div>Forecast peak risk (P50)</div><div>${fmt(v.forecastRisk.risk_pct,1)} % at ${v.forecastRisk.risk_time}</div>
        <div>P10 – P90</div><div>${fmt(v.forecastRisk.risk_p10,1)} – ${fmt(v.forecastRisk.risk_p90,1)} %</div>
        <div>P10–P90 coverage (this day)</div><div>${fmt(v.forecastRisk.coverage_p10_p90_pct,0)} %</div>
        <div>WAPE (this day)</div><div>${fmt(v.forecastRisk.wape_pct,1)} %</div><div>Trained on</div><div class="small">${fmt(v.forecastRisk.trained_days)} days</div></div>
        <p class="small muted">${esc(v.forecastRisk.trained_on)}. One day of verification is not a forecast validation.</p>`
      : `<div class="note">The full-site model plans with <b>perfect foresight</b> on one reference day: there is no forecast and no uncertainty band. Forecast error is not simulated.</div>`}</div>
  </div>`;
  const ch = loadChart("txChart", v, block);
  if (v.series.hotspot){
    const o = SS.lineOpts("°C"); o.plugins.ssBands = {bands:SS.windowBands(v.windows)};
    SS.chart("thChart", {type:"line", data:{labels:SS.HH, datasets:[
      {label:"Hot-spot, baseline", data:v.series.hotspot.b, borderColor:C.base, borderDash:[5,4], pointRadius:0, borderWidth:1.6},
      {label:"Hot-spot, plan", data:v.series.hotspot.a, borderColor:C.sun, pointRadius:0, borderWidth:2.2},
      {label:"Top-oil, plan", data:v.series.topoil.a, borderColor:"#D97922", pointRadius:0, borderWidth:1, borderDash:[1,2]},
      {label:"Ambient (NASA POWER)", data:v.series.temp, borderColor:C.temp, pointRadius:0, borderWidth:1},
      {label:"98 °C reference", data:Array(96).fill(98), borderColor:C.lim, borderDash:[2,3], pointRadius:0, borderWidth:1}]}, options:o});
  }
  const upd = b => {
    st.block = b; $("#tT").textContent = SS.HH[b];
    const u = v.series.unmanaged[b], a = v.series.optimised[b], L = v.focus.limit_kw, d = a - u;
    const inEve = v.windows.some(w => w.kind === "evening" && b >= w.from && b < w.to), inDay = v.windows.some(w => w.kind === "day" && b >= w.from && b < w.to);
    const cells = [["Unmanaged", `${fmt(u,1)} kW · ${fmt(u/L*100,1)} %`], ["Plan", `${fmt(a,1)} kW · ${fmt(a/L*100,1)} %`], ["Change", `${sgn(d,1)} kW`]];
    if (v.series.band) cells.push(["Forecast P10–P90", `${fmt(v.series.band.p10[b])}–${fmt(v.series.band.p90[b])} kW`]);
    if (v.series.hotspot) cells.push(["Hot-spot (model)", `${fmt(v.series.hotspot.b[b],1)} → ${fmt(v.series.hotspot.a[b],1)} °C`], ["Ambient", `${fmt(v.series.temp[b],1)} °C`]);
    if (v.series.price) cells.push([v.recorded ? "Price (hourly mean)" : "Tariff price", `₹${fmt(v.series.price[b],2)}/kWh`]);
    $("#tRead").innerHTML = cells.map(([l, x]) => `<div><div class="l">${l}</div><div class="v">${x}</div></div>`).join("");
    let t = `At <b>${SS.HH[b]}</b> `;
    if (Math.abs(d) < 0.5) t += `the plan leaves this asset's load essentially unchanged.`;
    else if (d < 0) t += `the plan removes <b>${fmt(-d,1)} kW</b>${inEve ? " inside the evening stress window" : inDay ? " inside the daytime window" : ""}.`;
    else t += `the plan adds <b>${fmt(d,1)} kW</b>${inDay ? " — load moved into the daytime/solar window" : inEve ? " inside the evening window" : " — rebound outside the evening window"}.`;
    if (a >= L) t += ` <span class="bad">Plan load is above the ${fmt(L)} kW limit by ${fmt(a-L,1)} kW.</span>`;
    else if (a >= 0.95 * L) t += ` <span class="warn">Within 5 % of the limit.</span>`;
    if (u >= L && a < L) t += ` The unmanaged load would exceed the limit here.`;
    $("#tExp").innerHTML = t;
    if (ch){ ch.options.plugins.ssCursor.block = b; ch.update("none"); }
  };
  $("#tR").oninput = e => upd(+e.target.value); upd(block);
  bindScen(el);
  const as = $("#assetSel"); if (as) as.onchange = e => { st.asset = e.target.value; SS.render(); };
};

/* ============================== CUSTOMER ============================== */
function strip(arr, max, color){ return `<div class="strip">${arr.map(x => `<i style="background:${x > 1e-3 ? color : "transparent"};opacity:${x > 1e-3 ? Math.max(.25, Math.min(1, x / max)) : 0}"></i>`).join("")}</div>`; }
const LBL = `<div class="lbl"><span>00</span><span>06</span><span>12</span><span>18</span><span>24</span></div>`;

SS.pages["ops-customer"] = el => SS.state.ds === "dt4417" ? meena(el) : households(el);

function meena(el){
  const d = SS.state.dt, mm = d.meena;
  if (mm.withheld){
    el.innerHTML = `<div class="cust"><div class="phone"><div class="app"><div class="hello">Namaste</div>
      <div class="card"><h4>Household view withheld</h4><p style="font-size:13px">${esc(mm.withheld_reason)}</p></div>
      <div class="card"><h4>Rules that would apply</h4>${mm.checks.map(c => `<div class="rule"><span class="k ${c.passed ? "y" : "n"}">${c.passed ? "✓" : "✗"}</span><span>${esc(c.rule)}</span></div>`).join("")}</div>
      </div></div><div class="panel"><h3>Why</h3><div class="note info">Public-safe mode is on. Start the server without <code>--public-safe</code> for the local team view.</div></div></div>`;
    return;
  }
  const ac = mm.devices.ac, pump = mm.devices.pump, chg = mm.bill_change_rs;
  const st = chg > 0.005 ? ["r", "slightly worse off before credit"] : chg < -0.005 ? ["g", "better off"] : ["n", "unchanged"];
  el.innerHTML = `
  <div class="note warn mb"><b>Persona on a real meter.</b> ${esc(mm.persona_note)} ${esc(mm.local_only_note)} The values are the recorded prototype run for 19 Jun 2020 (${esc(d.scenario_names.suryasetu)}); they are not live.</div>
  <div class="cust">
    <div class="phone" aria-label="Customer app preview"><div class="bar-top"><span>SuryaSetu</span><span>19 Jun 2020 · recorded</span></div>
      <div class="app">
        <div class="hello">Namaste, ${esc(mm.name)} ji</div>
        <div class="sub">Meter ${esc(mm.meter)} · ${esc(mm.city)} · ${esc(d.meta.dt)}</div>
        <div class="card"><h4>Today's bill effect</h4>
          <div class="big">${chg > 0 ? "+" : ""}${rs(chg,2)}</div><span class="pill ${st[0]}">${st[1]}</span>
          <div class="note-s">${rs(mm.bill_baseline_rs,2)} recorded → ${rs(mm.bill_planned_rs,2)} with the plan (${esc(mm.tariff)}). ${esc(mm.no_loss_credit)}</div></div>
        <div class="card"><h4>Your AC · ${fmt(ac.p_max,1)} kW</h4>
          <div class="sub">recorded</div>${strip(ac.recorded_kw, ac.p_max, "#3279B8")}
          <div class="sub">SuryaSetu plan</div>${strip(ac.planned_kw, ac.p_max, "#176B45")}${LBL}
          <div class="note-s">Pre-cooling stays inside the hours your AC was already on.</div></div>
        <div class="card"><h4>Your pump / geyser · ${fmt(pump.p_max,1)} kW</h4>
          <div class="sub">recorded</div>${strip(pump.recorded_kw, pump.p_max, "#3279B8")}
          <div class="sub">SuryaSetu plan</div>${strip(pump.planned_kw, pump.p_max, "#d07a14")}${LBL}
          <div class="note-s">Runs earlier, never later.</div></div>
        <div class="card"><h4>EV</h4><div class="note-s" style="margin:0">No EV at this home in the source data — no EV schedule.</div></div>
        <div class="card"><h4>Your rules ${""}</h4>${mm.checks.map(c => `<div class="rule"><span class="k ${c.passed ? "y" : "n"}">${c.passed ? "✓" : "✗"}</span><span>${esc(c.rule)}</span></div>`).join("")}</div>
        <div class="card"><h4>Change tonight's plan</h4>
          <button class="act" data-o="ac">Don't pre-cool my AC tonight</button>
          <button class="act" data-o="pump">Don't run the pump early</button>
          <button class="act" data-o="all">Decline all SuryaSetu actions today</button>
          <div id="ovResp"></div></div>
      </div></div>
    <div>
      <div class="panel"><h3>Recorded consumption and plan (whole home) ${ev("MODELLED_FROM_REAL_INPUTS", "one real CEEW meter; plan is simulated")}</h3>
        <div class="chart"><canvas id="mChart"></canvas></div>
        <p class="small muted">Recorded = the real BR24 meter on 19 Jun 2020 ${ev("REAL_MEASURED")}. Plan = the recorded prototype's simulated schedule. Other loads are unchanged.</p></div>
      <div class="panel mt"><h3>Constraint checks on the recorded plan</h3>
        <table><tr><th>Rule</th><th>Result</th><th>Evidence</th></tr>${mm.checks.map(c => `<tr><td>${esc(c.rule)}</td><td class="${c.passed ? "ok" : "bad"}">${c.passed ? "kept" : "BROKEN"}</td><td class="l small">${esc(c.evidence)}</td></tr>`).join("")}</table>
        <p class="small muted">Computed by the backend from the recorded values (replay adapter), not asserted by the page.</p></div>
      <div class="panel mt"><h3>Overrides in the recorded run</h3>
        <p class="small">The prototype simulated one-tap overrides by ${new Set(mm.overrides_in_run.map(o => o.home)).size} other homes; the plan absorbed them:</p>
        <table><tr><th>Home</th><th>Device</th><th>From</th><th>To</th></tr>${mm.overrides_in_run.map(o => `<tr><td>${String(o.home).padStart(3,"0")}</td><td>${o.kind.toUpperCase()}</td><td>${o.start}</td><td>${o.end}</td></tr>`).join("")}</table></div>
    </div>
  </div>`;
  const o = SS.lineOpts("kW"); o.plugins.ssBands = {bands:SS.windowBands([{from:36,to:68,kind:"day",label:"solar"},{from:68,to:96,kind:"evening",label:"evening"}])};
  SS.chart("mChart", {type:"line", data:{labels:SS.HH, datasets:[
    {label:"Recorded meter (BR24)", data:mm.recorded_kw, borderColor:C.base, borderDash:[5,4], pointRadius:0, borderWidth:1.6},
    {label:"With SuryaSetu plan (simulated)", data:mm.planned_kw, borderColor:C.opt, pointRadius:0, borderWidth:2}]}, options:o});
  $$("button.act", el).forEach(b => b.onclick = () => {
    const what = {ac:"skip tonight's AC pre-cooling", pump:"keep the pump at its usual time", all:"decline every SuryaSetu action today"}[b.dataset.o];
    $("#ovResp").innerHTML = `<div class="resp"><b>Demonstration only — not executed.</b> You asked to ${what}. In a deployment this would be a one-tap override that the
      planner must honour. DT #4417 is a <b>recorded run</b>: this website cannot re-plan it, so nothing changes in the figures. ${b.dataset.o === "all" ? "Declining is always allowed." : ""}
      To see a constraint change actually re-optimised, use the full-site planner (household device categories).</div>`; });
}

function households(el){
  const r = SS.activeRun(); if (!r) return noRun(el);
  const cu = r.customers, hb = cu.household_bills, f = r.segments.residential.participation || {}, reg = SS.state.reg.registry.segments.residential;
  const A = typeof hb === "string" ? null : hb.ASSUMED_base, T = typeof hb === "string" ? null : hb.TPDDL_DOM_base;
  const dev = SS.state.cfg.segments.residential.devices;
  el.innerHTML = `
  <div class="note info mb"><b>No persona here.</b> The full-site network's 408 homes are modelled from 84 real CEEW profiles repeated across households, so no single
    household identity is shown. Customer impacts are aggregate distributions from the backend run <code>${r.run_id}</code> (${esc(r.config.name)}). The named customer persona exists only in the DT #4417 replay.</div>
  <div class="grid g2">
    <div class="panel"><h3>Households in this run ${ev("ASSUMED_SCENARIO", "enrolment share is an assumed scenario")}</h3>
      <div class="kv"><div>Modelled homes</div><div>${fmt(reg.homes_total)}</div><div>With a flexible device (eligible)</div><div>${fmt(reg.eligible_homes)}</div>
        <div>Enrolled</div><div>${fmt(f.enrolled_homes)} homes · ${fmt(f.enrolled_devices)} devices</div>
        <div>Device categories</div><div>${(f.device_categories || []).join(", ") || "none"}</div></div>
      ${A ? `<table class="mt"><tr><th>Bill effect (₹/day)</th><th>ASSUMED ToD</th><th>Flat slab</th></tr>
        <tr><td>Better off</td><td class="ok">${A.better_off}</td><td>${T.better_off}</td></tr>
        <tr><td>Worse off</td><td class="warn">${A.worse_off}</td><td>${T.worse_off}</td></tr>
        <tr><td>Unchanged (eligible)</td><td>${A.unchanged}</td><td>${T.unchanged}</td></tr>
        <tr><td>No flexible device (unchanged)</td><td>${A.homes_without_flexible_devices}</td><td>${T.homes_without_flexible_devices}</td></tr>
        <tr><td>Mean / p05 / p95</td><td>${fmt(A.mean,2)} / ${fmt(A.p05,2)} / ${fmt(A.p95,2)}</td><td>${fmt(T.mean,2)} / ${fmt(T.p05,2)} / ${fmt(T.p95,2)}</td></tr></table>
        <p class="small muted">${esc(A.thresholds)}. Positive = household pays more. Tariffs: ${esc(A.tariff)}; ${esc(T.tariff)}.</p>` : `<p>${esc(hb)}</p>`}</div>
    <div class="panel"><h3>Comfort and service constraints</h3>
      <div class="kv"><div>ACs scheduled</div><div>${fmt(cu.residential_comfort.acs_dispatched)}</div>
        <div>Time in the 1 K borrow band</div><div>${fmt(cu.residential_comfort.warm_k_hours_total,0)} K·h (all homes)</div>
        <div>Household EV departure energy met</div><div class="${cu.ev_departure_energy_met ? "ok" : "bad"}">${cu.ev_departure_energy_met ? "yes" : "NO"}</div>
        <div>Hard-constraint checks</div><div class="${r.verification.all_passed ? "ok" : "bad"}">${r.verification.n_checks} passed</div></div>
      <p class="small muted">${esc(SS.state.reg.registry.segments.residential.constraints)}</p></div>
  </div>
  <div class="panel mt"><h3>Customer controls that actually re-optimise</h3>
    <p class="small">These settings change the residential constraints sent to the backend; pressing re-run submits a new joint optimisation (other segments unchanged).</p>
    <div class="seg-ctl">${["ac","pump","ev"].map(k => `<label><input type="checkbox" data-d="${k}" ${dev[k] ? "checked" : ""}> allow ${k.toUpperCase()} scheduling</label>`).join("")}
      <label>Enrolled homes <input type="number" id="hhPct" min="0" max="100" value="${SS.state.cfg.segments.residential.participation_pct}"> %</label>
      <button class="primary" id="hhRun">Re-run optimisation</button><span class="small" id="hhStat"></span></div></div>`;
  $("#hhRun").onclick = async () => {
    const c = structuredClone(SS.state.cfg);
    $$("input[data-d]", el).forEach(x => c.segments.residential.devices[x.dataset.d] = x.checked);
    c.segments.residential.participation_pct = Math.max(0, Math.min(100, +$("#hhPct").value || 0));
    c.name = `Custom: household settings (${c.segments.residential.participation_pct} %, ${Object.entries(c.segments.residential.devices).filter(([, v]) => v).map(([k]) => k).join("+") || "no devices"})`;
    $("#hhRun").disabled = true; $("#hhStat").innerHTML = `<span class="spinner"></span> backend running…`;
    try { const o = await SS.run(c); SS.state.cfg = c; SS.setActive(o.run_id); SS.render(); }
    catch(e){ $("#hhStat").textContent = "error: " + e.message; $("#hhRun").disabled = false; }
  };
}

/* ============================== DISCOM ============================== */
SS.pages["ops-discom"] = el => SS.state.ds === "dt4417" ? discom4417(el) : discomFull(el);

function subtree(reg, id){ const kids = {}; reg.network.assets.forEach(a => (kids[a.parent] = kids[a.parent] || []).push(a.id));
  const out = []; (function w(x){ out.push(x); (kids[x] || []).forEach(w); })(id); return out; }
const SEG_OF = {"DT-01":"residential","DT-02":"residential","DT-03":"residential","HOS-1":"hospital","IND-1":"industrial","COM-1":"commercial","WTR-1":"water","DEP-1":"ev_depot","BESS-1":"bess"};
const SEGN = {residential:"Residential", hospital:"Hospital HOS-1", industrial:"Industrial IND-1", commercial:"Commercial COM-1", water:"Water WTR-1", ev_depot:"EV depot DEP-1", bess:"BESS-1"};

function discomFull(el){
  const st = SS.state, r = SS.activeRun(); if (!r) return noRun(el);
  const reg = st.reg.registry, N = r.network.assets, sel = st.discomAsset;
  const order = Object.entries(N).sort((a, b) => b[1].loading_pct - a[1].loading_pct);
  const segOf = x => { for (const k in SEG_OF) if (x === k || x.startsWith(k + "-")) return SEG_OF[k]; return null; };
  const segsUnder = sel ? [...new Set(subtree(reg, sel).map(segOf).filter(Boolean))] : null;
  const segRows = Object.entries(r.segments).filter(([k]) => !segsUnder || segsUnder.includes(k));
  const U = st.runs[st.unmanagedRun];
  const worst = order[0], unOver = U ? U.network.overloaded : [];
  const flexUp = Object.values(r.segments).reduce((a, s) => a + (s.participation.participating_max_up_kw || 0), 0);
  // tree
  const kids = {}; reg.network.assets.forEach(a => (kids[a.parent] = kids[a.parent] || []).push(a));
  const rows = []; (function walk(id, depth){ (kids[id] || []).forEach(a => {
    if (["bus","pv_connection","bess_connection","generator_connection","load"].includes(a.type)) return;
    rows.push([a, depth]); walk(a.id, depth + 1); }); })(null, 0);
  el.innerHTML = `
  <div class="note info mb"><b>Operator view — recommendation / simulation only.</b> Nothing here has been issued to a DISCOM, SCADA/ADMS or physical asset.
    Network: representative synthetic system, active-power proxy limits. Run <code>${r.run_id}</code> · ${esc(r.config.name)} · ${esc(r.objective_text)}.</div>
  <div class="grid g3 mb">
    <div class="panel"><h3>What is the problem?</h3><p class="small">Unmanaged, ${unOver.length ? `<b class="bad">${unOver.join(", ")}</b> overload${unOver.length > 1 ? "" : "s"} (${fmt(U.network.total_overload_kwh,1)} kWh)` : "no asset overloads"};
      the site evening peak is ${fmt(r.energy.evening_peak_unmanaged_kw)} kW against a ${fmt(N["SS-1"].limit_kw)} kW substation proxy.</p></div>
    <div class="panel"><h3>What flexibility is available?</h3><p class="small">Enrolled capacity can move up to ~${fmt(flexUp)} kW upward at facilities and BESS (sum of segment maxima),
      plus ${fmt((r.segments.residential.participation || {}).enrolled_devices || 0)} household devices. Participation ≠ dispatch.</p></div>
    <div class="panel"><h3>What should the optimiser do?</h3><p class="small">The plan moves ${fmt(r.energy.shifted_kwh)} kWh; overload ${fmt(U ? U.network.total_overload_kwh : 0,1)} → <b>${fmt(r.network.total_overload_kwh,1)} kWh</b>;
      evening peak ${fmt(r.energy.evening_peak_unmanaged_kw)} → ${fmt(r.energy.evening_peak_optimised_kw)} kW; whole-day peak ${fmt(r.energy.day_peak_unmanaged_kw)} → <span class="${r.energy.day_peak_optimised_kw > r.energy.day_peak_unmanaged_kw + .5 ? "bad" : ""}">${fmt(r.energy.day_peak_optimised_kw)} kW</span>.</p></div>
  </div>
  <div class="grid g-side">
    <div class="panel"><h3>Network loading heat map (max per hour) <span class="r toggle" id="hmTog"><button data-k="unmanaged" class="${st.heatMode === "unmanaged" ? "on" : ""}">Unmanaged</button><button data-k="optimised" class="${st.heatMode === "optimised" ? "on" : ""}">Plan</button></span></h3>
      <div class="scroll"><div class="heat" id="heat"></div></div>
      <div class="heatkey">${[[0,"<20"],[20,"20–50"],[50,"50–80"],[80,"80–95"],[95,"95–99"],[99,"99–100 % (at limit)"],[100,"> 100 % (overload)"]].map(([p, l]) => `<span><i style="background:${SS.pctColor(p + .01)}"></i>${l}</span>`).join("")}</div></div>
    <div class="panel"><h3>Hierarchy: substation → feeder → transformer → customer <span class="r small muted">click to filter</span></h3>
      <div class="tree">${rows.map(([a, dep]) => { const n = N[a.id];
        return `<div class="node ${n ? "" : "unrated"} ${sel === a.id ? "sel" : ""}" data-id="${n ? a.id : ""}" style="padding-left:${6 + dep * 12}px">
          <span class="nm">${a.id} <span class="faint tiny">${a.type.replace(/_/g, " ")}</span></span>
          <span>${n ? SS.bar(n.loading_pct, n.base_loading_pct) : ""}</span><span class="pc ${n && n.loading_pct >= 99.9 ? "bad" : n && n.loading_pct >= 95 ? "warn" : ""}">${n ? fmt(n.loading_pct,0) + " %" : "n/a"}</span></div>`; }).join("")}</div>
      <p class="small muted">Bar = plan loading; tick = unmanaged. Unrated nodes are not assessable.</p>
      ${sel ? `<button class="btn" id="clrSel">Clear filter (${sel})</button>` : ""}</div>
  </div>
  ${sel ? `<div class="panel mt"><h3>${sel}: loading, unmanaged vs plan ${ev("MODELLED_FROM_REAL_INPUTS")}</h3><div class="chart short"><canvas id="dcChart"></canvas></div>
    <p class="small muted">Segments supplied through ${sel}: ${segsUnder.length ? segsUnder.map(s => SEGN[s]).join(", ") : "none"}.${segsUnder.includes("residential") && sel !== "SS-1" ? " Residential dispatch is reported for all three residential transformers together." : ""}</p></div>` : ""}
  <div class="grid g2 mt">
    <div class="panel"><h3>Assets near or above their limits</h3>
      <table><tr><th>Asset</th><th>Peak (unm → plan)</th><th>≥95 %</th><th>≥99 %</th><th>≥100 %</th><th>Overload kWh</th><th>Day peak</th></tr>
      ${order.filter(([, v]) => v.blocks_ge_95 || v.base_loading_pct >= 95).map(([k, v]) => `<tr class="click ${sel === k ? "sel" : ""}" data-id="${k}"><td>${k}</td><td>${fmt(v.base_loading_pct,0)} → <b>${fmt(v.loading_pct,1)} %</b></td><td>${v.blocks_ge_95}</td><td>${v.blocks_ge_99}</td><td>${v.blocks_ge_100}</td>
        <td class="${v.overload_kwh > .01 ? "bad" : ""}">${fmt(v.base_overload_kwh,1)} → ${fmt(v.overload_kwh,1)}</td><td>${v.new_daytime_peak ? "<span class='warn'>new</span>" : ""}</td></tr>`).join("") || `<tr><td colspan="7">No asset reaches 95 %.</td></tr>`}</table></div>
    <div class="panel"><h3>Constraints that limited dispatch</h3>
      <ul class="tight small">
        ${r.network.zero_margin.filter(a => !r.network.overloaded.includes(a)).map(a => `<li><b>${a}</b> is at its limit (≥ 99.9 %) in the plan — a binding network constraint.</li>`).join("")}
        ${r.network.overloaded.map(a => `<li><b class="bad">${a}</b> stays overloaded: not enough flexibility located below it.</li>`).join("")}
        <li>Protected loads stay fixed: hospital critical load, process-critical load, lighting and plug loads.</li>
        <li>Inventories end at least as full as unmanaged; EVs meet departure energy; BESS SoC 10–90 % with terminal SoC ≥ start.</li>
        <li class="muted">The LP's shadow prices are not reported, so binding is inferred from loading, not from duals.</li></ul></div>
  </div>
  <div class="panel mt"><h3>Available flexibility vs proposed dispatch, by segment ${sel ? `<span class="small muted">filtered to ${sel}</span>` : ""}</h3>
    <div class="scroll"><table><tr><th>Segment</th><th>Enrolled / available</th><th>Max up / down kW</th><th>Dispatched</th><th>Shifted kWh</th><th>Removed 18–23</th><th>Added 09–17</th><th>Net kWh</th><th>Procurement ₹</th></tr>
    ${segRows.map(([k, s]) => { const p = s.participation || {};
      const en = k === "residential" ? `${fmt(p.enrolled_homes)} / ${fmt(p.eligible_homes)} homes` : k === "ev_depot" ? `${fmt(p.enrolled_vehicles)} / ${fmt(p.eligible_vehicles)} vehicles (${p.present_09_17} present 09–17)` : `${fmt(p.share_pct)} % of eligible`;
      const ud = p.participating_max_up_kw !== undefined ? `${fmt(p.participating_max_up_kw)} / ${fmt(p.participating_max_down_kw)}` : k === "residential" ? `${fmt(p.enrolled_devices)} devices` : "—";
      return `<tr><td>${SEGN[k]}</td><td>${en}</td><td>${ud}</td><td>${s.dispatched ? "yes" : "<span class='muted'>no</span>"}</td><td>${fmt(s.shifted_kwh)}</td><td>${fmt(s.evening_removed_kwh)}</td><td>${fmt(s.afternoon_added_kwh)}</td><td>${fmt(s.net_change_kwh,1)}</td><td>${fmt(s.procurement_reduction_rs)}</td></tr>`; }).join("")}</table></div>
    <div class="chart short mt"><canvas id="dsChart"></canvas></div></div>
  <div class="grid g2 mt">
    <div class="panel"><h3>Cost summary (₹/day, upper bounds)</h3><div class="kv">
      <div>Modelled procurement-cost reduction</div><div>${rs(r.economics.modelled_procurement_cost_reduction_rs)}</div>
      <div>Operating benefit net of BESS wear</div><div>${rs(r.economics.perspectives.operating_benefit_net_of_wear_rs)}</div>
      <div>Society view (upper bound)</div><div class="${r.economics.perspectives.society_resource_upper_bound_rs_day_eq < 0 ? "bad" : ""}">${rs(r.economics.perspectives.society_resource_upper_bound_rs_day_eq)}</div>
      <div>DISCOM view (upper bound)</div><div class="${r.economics.perspectives.discom_position_upper_bound_rs_day_eq < 0 ? "bad" : ""}">${rs(r.economics.perspectives.discom_position_upper_bound_rs_day_eq)}</div></div>
      <p class="small"><button class="ghost" onclick="SS.go('plan','results')">Full accounting bridge →</button></p></div>
    <div class="panel"><h3>Customer impact summary</h3>${typeof r.customers.household_bills === "string" ? `<p class="small">${esc(r.customers.household_bills)}</p>` :
      `<p class="small">ASSUMED ToD: ${r.customers.household_bills.ASSUMED_base.better_off} homes better off, ${r.customers.household_bills.ASSUMED_base.worse_off} worse off, ${r.customers.household_bills.ASSUMED_base.unchanged} unchanged of ${r.customers.household_bills.ASSUMED_base.homes_with_devices} eligible.</p>`}
      <p class="small">Facility bills (ASSUMED C&amp;I ToD): ${Object.entries(r.customers.facility_bills).map(([f, v]) => `${f} ${rs(v.change_rs)}`).join(" · ")}</p>
      <p class="small"><button class="ghost" onclick="SS.go('sim','customer')">Customer view →</button> · <button class="ghost" onclick="SS.go('sim','field')">Field suggestions →</button></p></div>
  </div>`;
  // heat map
  const ids = order.map(([k]) => k);
  const hm = $("#heat"); hm.style.gridTemplateColumns = `90px repeat(24, minmax(18px,1fr))`;
  let h = `<div></div>` + Array.from({length:24}, (_, i) => `<div class="hl">${i % 3 === 0 ? String(i).padStart(2,"0") : ""}</div>`).join("");
  ids.forEach(k => { const s = r.series.asset_kw[k], arr = s[st.heatMode], L = s.limit_kw;
    h += `<div class="rl ${sel === k ? "sel" : ""}" data-id="${k}">${k}</div>` + Array.from({length:24}, (_, i) => { const p = Math.max(...arr.slice(i*4, i*4+4)) / L * 100;
      return `<div class="c" title="${k} ${String(i).padStart(2,"0")}:00 max ${fmt(p,1)} %" style="background:${SS.pctColor(p)}"></div>`; }).join(""); });
  hm.innerHTML = h;
  $$("#hmTog button", el).forEach(b => b.onclick = () => { st.heatMode = b.dataset.k; SS.render(); });
  $$("[data-id]", el).forEach(n => { if (n.dataset.id) n.onclick = () => { st.discomAsset = n.dataset.id === sel ? null : n.dataset.id; SS.render(); }; });
  const clr = $("#clrSel"); if (clr) clr.onclick = () => { st.discomAsset = null; SS.render(); };
  if (sel){ const s = r.series.asset_kw[sel]; const o = SS.lineOpts("kW"); o.plugins.ssBands = {bands:SS.windowBands([{from:36,to:68,kind:"day"},{from:72,to:92,kind:"evening"}])};
    SS.chart("dcChart", {type:"line", data:{labels:SS.HH, datasets:[{label:"Unmanaged", data:s.unmanaged, borderColor:C.base, borderDash:[5,4], pointRadius:0, borderWidth:1.6},
      {label:"Plan", data:s.optimised, borderColor:C.opt, pointRadius:0, borderWidth:2}, {label:"Limit", data:Array(96).fill(s.limit_kw), borderColor:C.lim, borderDash:[2,3], pointRadius:0, borderWidth:1}]}, options:o}); }
  const keys = Object.keys(r.series.segment_change_kw).filter(k => !segsUnder || segsUnder.includes(k));
  const col = {residential:"--s-res", hospital:"--s-hos", industrial:"--s-ind", commercial:"--s-com", water:"--s-wtr", ev_depot:"--s-ev", bess:"--s-bess"};
  SS.chart("dsChart", {type:"bar", data:{labels:SS.HH, datasets:keys.map(k => ({label:SEGN[k], data:r.series.segment_change_kw[k], backgroundColor:SS.css(col[k]), stack:"s"}))},
    options:Object.assign(SS.lineOpts("kW change vs unmanaged"), {scales:{x:{stacked:true, ticks:{maxTicksLimit:12}, grid:{display:false}}, y:{stacked:true, title:{display:true, text:"kW change vs unmanaged"}, grid:{color:"#E6ECE8"}}}})});
}

function discom4417(el){
  const d = SS.state.dt, B = d.scenarios.baseline, S = d.scenarios[SS.state.dtScen];
  const nSyn = d.fleet.filter(f => f.synthetic).length;
  el.innerHTML = `
  <div class="note warn mb"><b>Fleet view mixes one source-based transformer with ${nSyn} SYNTHETIC ones.</b> Only ${esc(d.meta.dt)} is built from real meters; the other ${nSyn}
    transformers in the recorded prototype fleet are synthetic and labelled as such. Filtering below DT #4417 to individual customers is not offered (single-household data is restricted).</div>
  <div class="grid g-side">
    <div class="panel"><h3>${esc(d.meta.dt)}: flexibility offered vs dispatched (all 251 homes) ${ev("MODELLED_FROM_REAL_INPUTS")} <span class="r">${scenToggle()}</span></h3>
      <div class="chart"><canvas id="d4Chart"></canvas></div>
      <p class="small muted">${esc(d.flexibility.note)}</p></div>
    <div class="panel"><h3>Hierarchy</h3><div class="tree">
      <div class="node unrated"><span class="nm">${esc(d.meta.feeder)}</span><span></span><span class="pc">n/a</span></div>
      <div class="node sel" style="padding-left:18px"><span class="nm">${esc(d.meta.dt)} <span class="faint tiny">${d.meta.rating_kva} kVA</span></span><span>${SS.bar(S.peak_loading_pct, B.peak_loading_pct)}</span><span class="pc">${fmt(S.peak_loading_pct,0)} %</span></div>
      <div class="node unrated" style="padding-left:30px"><span class="nm">${d.meta.homes} homes · ${d.meta.devices.ac} AC · ${d.meta.devices.pump} pumps · ${d.meta.devices.ev} EVs</span><span></span><span></span></div></div>
      <div class="scroll mt"><table><tr><th>Load growth</th><th>Baseline</th><th>SuryaSetu</th><th>Local rules</th></tr>
        ${d.reliability_growth.map(g => `<tr><td>+${g.growth_pct} %</td>${["baseline","suryasetu","offline"].map(k => `<td class="${g[k].loading_pct >= 100 ? "bad" : ""}">${fmt(g[k].loading_pct,0)} %${g[k].interruptions ? `<div class="tiny">${g[k].interruptions} relief events</div>` : ""}</td>`).join("")}</tr>`).join("")}</table></div>
      <p class="small muted">Recorded prototype what-if: the same day with uniformly scaled load. Load-relief events are the prototype's rule, not utility practice.</p></div>
  </div>
  <div class="panel mt"><h3>Transformer fleet (recorded prototype) <span class="r small muted">${d.fleet.length} transformers · ${nSyn} synthetic</span></h3>
    <div class="scroll"><table><tr><th>Transformer</th><th>Feeder</th><th>kVA</th><th>Forecast peak</th><th>Peak with plan</th><th>Status</th><th>Evidence</th></tr>
    ${d.fleet.slice().sort((a, b) => b.forecast_peak_pct - a.forecast_peak_pct).filter((f, i) => i < 12 || !f.synthetic || SS.state.fleetAll).map(f => `<tr class="${f.synthetic ? "" : "sel"}"><td>${esc(f.dt)}</td><td>${esc(f.feeder)}</td><td>${fmt(f.rating_kva)}</td>
      <td>${fmt(f.forecast_peak_pct,0)} %</td><td>${fmt(f.suryasetu_peak_pct,0)} %</td><td>${esc(f.status)}</td><td>${ev(f.evidence)}</td></tr>`).join("")}</table></div>
    <button class="btn mt" id="fleetAll">${SS.state.fleetAll ? "Show the 12 most loaded" : `Show all ${d.fleet.length}`}</button>
    <p class="small muted">For several transformers the recorded "peak with plan" is above the forecast peak: the forecast is a P50 and the plan is evaluated on realised load. Shown as recorded.</p></div>`;
  const o = SS.lineOpts("kW"); o.plugins.ssBands = {bands:SS.windowBands([{from:36,to:68,kind:"day",label:"solar"},{from:68,to:96,kind:"evening",label:"evening"}])};
  const bk = d.series.by_kind, kinds = ["ac","pump","ev"], colK = {ac:"#176B45", pump:"#2A9D9F", ev:"#E98A2B"};
  SS.chart("d4Chart", {type:"line", data:{labels:SS.HH, datasets:[
    {label:"Flexibility offered (upper bound, forecast use)", data:d.series.flexibility_kw, borderColor:"#77838C", pointRadius:0, borderWidth:1, borderDash:[3,3]},
    ...kinds.map(k => ({label:`${k.toUpperCase()} change (SuryaSetu − baseline)`, data:bk.suryasetu[k].map((x, i) => +(x - bk.baseline[k][i]).toFixed(2)), borderColor:colK[k], pointRadius:0, borderWidth:1.8}))]}, options:o});
  bindScen(el);
  $("#fleetAll").onclick = () => { SS.state.fleetAll = !SS.state.fleetAll; SS.render(); };
}

/* ============================== FIELD TEAM ============================== */
SS.pages["ops-field"] = el => {
  if (SS.state.ds === "dt4417"){
    const d = SS.state.dt;
    el.innerHTML = `<div class="note warn mb"><b>Demonstration work orders from the recorded prototype run.</b> They were generated by the prototype's rules (suryasetu/ops.py);
      two derive from <b>simulated events</b> and location text such as "pole 17" is a prototype placeholder. None was issued to a utility crew.</div>
      <div class="wo">${d.lineman.map(w => `<div class="card p${w.priority}"><div class="hd"><span class="sev">PRIORITY ${w.priority}</span><span class="stamp">DEMONSTRATION WORK ORDER</span>${ev(w.evidence, w.evidence_note)}</div>
        <div class="asset">${esc(w.kind)} · ${esc(w.dt)}</div>
        <dl><dt>Where</dt><dd>${esc(w.where)}</dd><dt>Check</dt><dd>${esc(w.what)}</dd><dt>Source</dt><dd>${esc(w.source)} — ${esc(w.evidence_note)}</dd>
          <dt>Due</dt><dd>${esc(w.due)}</dd><dt>Reference</dt><dd>${esc(w.id)} · ${esc(d.source.file)} @ ${esc(d.source.commit)}</dd></dl></div>`).join("")}</div>`;
    return;
  }
  const r = SS.activeRun(); if (!r) return noRun(el);
  const ev2 = (window.SS_FIELD_RULES || null);
  el.innerHTML = `<div class="note info mb"><b>Suggested inspections — not issued work orders.</b> Each card comes from a documented deterministic rule applied to the recomputed
    network of run <code>${r.run_id}</code> (${esc(r.config.name)}). The network is synthetic: there are asset paths but no geographic locations.</div>
    ${r.field_alerts.length ? `<div class="wo">${r.field_alerts.map(a => `<div class="card ${a.severity}"><div class="hd"><span class="sev">${a.severity}</span><span class="stamp">SUGGESTED INSPECTION</span>${ev("MODELLED_FROM_REAL_INPUTS")}</div>
      <div class="asset">${esc(a.asset)} <span class="small muted">${esc(a.asset_type.replace(/_/g, " "))}</span></div>
      <dl><dt>Path</dt><dd class="mono">${esc(a.location)}</dd><dt>Location</dt><dd>${esc(a.geo_location)}</dd><dt>Why</dt><dd>${esc(a.evidence)}${a.new_daytime_peak ? " · new daytime peak" : ""}</dd>
        <dt>Check</dt><dd>${esc(a.check)}</dd><dt>Rule</dt><dd>${a.rule} — ${esc(a.rule_text)}</dd><dt>Run</dt><dd><code>${esc(a.run_ref || r.run_id)}</code></dd></dl></div>`).join("")}</div>`
    : `<div class="empty">No rule fires for this run: no asset is overloaded, at zero margin or sustained above 95 %. No inspection is suggested.</div>`}
    <div class="panel mt"><h3>Rules</h3><ul class="tight small" id="fRules"><li class="muted">loading…</li></ul></div>`;
  SS.api("/api/evidence").then(x => { const u = $("#fRules"); if (u) u.innerHTML = Object.entries(x.field_rules).map(([k, t]) => `<li><b>${k}</b> ${esc(t)}</li>`).join(""); });
};
})();
