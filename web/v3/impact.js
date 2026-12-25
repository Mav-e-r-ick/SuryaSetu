/* Impact & Performance: energy, network, economic, customer and carbon impact, plus the original pitch vs current
   evidence. Every figure comes from GET /api/impact (one dataset at a time) or GET /api/pitch; this file only draws. */
"use strict";
(() => {
const {$, $$, fmt, sgn, rs, esc, ev} = SS;
const C = SS.COL;
const cache = {};
const key = () => SS.state.ds === "dt4417" ? `dt4417:${SS.state.dtScen}` : `fullsite:${SS.state.activeRun}`;
async function getImpact(){
  const k = key(); if (cache[k]) return cache[k];
  const url = SS.state.ds === "dt4417" ? `/api/impact?dataset=dt4417&scen=${SS.state.dtScen}` : `/api/impact?dataset=fullsite&run=${SS.state.activeRun}`;
  return (cache[k] = await SS.api(url));
}
const loading = el => { el.innerHTML = `<div class="empty"><span class="spinner"></span> loading impact from the backend…</div>`; };
function ident(I){
  if (I.dataset === "dt4417") return `<div class="note warn mb"><b>Original transformer replay — DT #4417</b> · ${esc(I.scenario_name)} · ${ev("MODELLED_FROM_REAL_INPUTS")}
    recorded prototype run with a simulated intervention (not a field deployment); load 19 Jun 2020, IEX prices 19 Jun 2025 (non-contemporaneous).
    <span class="r">Strategy: <span class="toggle" id="scenTogI">${["suryasetu","offline","battery"].map(k => `<button data-k="${k}" class="${k === SS.state.dtScen ? "on" : ""}">${esc(SS.state.dt.scenario_names[k])}</button>`).join("")}</span></span></div>`;
  return `<div class="note info mb"><b>Full-site planning network</b> · run <code>${esc(I.run_id)}</code> · ${esc(I.run_name)} · ${ev("MODELLED_FROM_REAL_INPUTS")} ${ev("ASSUMED_SCENARIO")}
    representative synthetic network (not an actual utility network); load 20 Jun 2020, prices 2025 (non-contemporaneous).
    <button class="ghost" onclick="SS.go('plan','config')">change the scenario in the planner</button></div>`;
}
function bindScenI(el){ $$("#scenTogI button", el).forEach(b => b.onclick = () => { SS.state.dtScen = b.dataset.k; SS.render(); }); }
const title = (h, p) => `<div class="sec-title"><h2>${h}</h2>${p ? `<p>${p}</p>` : ""}</div>`;

/* ------------------------------------------------------------------ load curve shared by energy and network */
function loadSeries(I){
  if (I.dataset === "dt4417"){ const d = SS.state.dt;
    return {b:d.scenarios.baseline.net_kw, a:d.scenarios[SS.state.dtScen].net_kw, L:d.meta.limit_kw, lname:`${d.meta.dt} limit`,
      wins:[{from:36,to:68,kind:"day",label:"solar 09–17"},{from:72,to:92,kind:"evening",label:"evening 18–23 (M&V window)"}]}; }
  const r = SS.state.runs[I.run_id]; const s = r.series.asset_kw["SS-1"];
  return {b:s.unmanaged, a:s.optimised, L:s.limit_kw, lname:"SS-1 limit", wins:[{from:36,to:68,kind:"day",label:"daytime 09–17"},{from:72,to:92,kind:"evening",label:"evening 18–23"}]};
}
function loadChart(id, I){
  const L = loadSeries(I), net = I.network.peaks;
  let rb = 36; for (let i = 36; i < 68; i++) if (L.a[i] > L.a[rb]) rb = i;
  const marker = Array(96).fill(null); marker[rb] = L.a[rb];
  const o = SS.lineOpts("kW"); o.plugins.ssBands = {bands:SS.windowBands(L.wins)};
  SS.chart(id, {type:"line", data:{labels:SS.HH, datasets:[
    {label:"Unmanaged", data:L.b, borderColor:C.base, borderDash:[5,4], borderWidth:1.8, pointRadius:0},
    {label:"Optimised / simulated plan", data:L.a, borderColor:C.opt, borderWidth:2.4, pointRadius:0},
    {label:`Daytime peak after: ${fmt(net.daytime.after)} kW`, data:marker, borderColor:C.sun, backgroundColor:C.sun, pointRadius:6, pointStyle:"triangle", showLine:false},
    {label:L.lname, data:Array(96).fill(L.L), borderColor:C.lim, borderDash:[2,3], borderWidth:1.2, pointRadius:0}]}, options:o});
}

/* ------------------------------------------------------------------ Sankey-style flow (SVG, no library) */
function sankey(links, segLabel){
  if (!links.length) return `<div class="note">No device-level flow recorded for this strategy.</div>`;
  const W = 760, H = 340, nw = 12, pad = 8;
  const L = {"out:evening":"Evening (taken out)","out:daytime":"Daytime (taken out)","out:other":"Other hours (taken out)","out:additional":"Additional energy (losses)",
    "in:daytime":"Daytime / solar (put back)","in:evening":"Evening (put back)","in:other":"Other hours (put back)","in:reduction":"Net reduction"};
  const col = k => k.startsWith("out:additional") ? C.red : k.includes("evening") ? C.base : k.includes("daytime") ? C.sun : k.includes("reduction") ? C.green : "#9AA6AF";
  const tot = {}; links.forEach(l => { tot[l.src] = (tot[l.src] || 0) + l.kwh; tot[l.dst] = (tot[l.dst] || 0) + l.kwh; });
  const cols = [Object.keys(tot).filter(k => k.startsWith("out:")), Object.keys(tot).filter(k => k.startsWith("seg:")), Object.keys(tot).filter(k => k.startsWith("in:"))];
  const segTot = {}; links.forEach(l => { if (l.dst.startsWith("seg:")) segTot[l.dst] = (segTot[l.dst] || 0) + l.kwh; });
  const order = {"out:evening":0,"out:daytime":1,"out:other":2,"out:additional":3,"in:daytime":0,"in:evening":1,"in:other":2,"in:reduction":3};
  cols[0].sort((a, b) => order[a] - order[b]); cols[2].sort((a, b) => order[a] - order[b]); cols[1].sort((a, b) => segTot[b] - segTot[a]);
  const nodeVal = k => k.startsWith("seg:") ? segTot[k] : tot[k];
  const maxCol = Math.max(...cols.map(c => c.reduce((a, k) => a + nodeVal(k), 0) + pad * (c.length - 1) * 0));
  const sc = (H - 20 - pad * Math.max(...cols.map(c => c.length - 1))) / maxCol;
  const pos = {}, xs = [230, 470, 710];
  cols.forEach((c, i) => { let y = 10; c.forEach(k => { const h = Math.max(2, nodeVal(k) * sc); pos[k] = {x:xs[i], y, h, o:0, i:0}; y += h + pad; }); });
  let g = "";
  links.forEach(l => { const s = pos[l.src], d = pos[l.dst], h = Math.max(1, l.kwh * sc);
    const y0 = s.y + s.o + h / 2, y1 = d.y + d.i + h / 2; s.o += h; d.i += h; const x0 = s.x + nw, x1 = d.x, mx = (x0 + x1) / 2;
    g += `<path d="M${x0},${y0} C${mx},${y0} ${mx},${y1} ${x1},${y1}" stroke="${col(l.src.startsWith("seg:") ? l.dst : l.src)}" stroke-opacity=".35" stroke-width="${h}" fill="none"><title>${esc((L[l.src] || segLabel[l.src.slice(4)]) + " → " + (L[l.dst] || segLabel[l.dst.slice(4)]))}: ${fmt(l.kwh,1)} kWh</title></path>`; });
  Object.entries(pos).forEach(([k, p]) => { const seg = k.startsWith("seg:");
    g += `<rect x="${p.x}" y="${p.y}" width="${nw}" height="${p.h}" fill="${seg ? C.green : col(k)}" rx="2"/>`;
    const lab = seg ? segLabel[k.slice(4)] : L[k], v = fmt(nodeVal(k), 0) + " kWh";
    const left = k.startsWith("out:");
    g += `<text x="${left ? p.x - 6 : p.x + nw + 6}" y="${p.y + p.h / 2 + 4}" text-anchor="${left ? "end" : "start"}">${esc(lab)} <tspan class="lab2">${v}</tspan></text>`; });
  return `<div class="scroll"><svg class="sankey" viewBox="0 0 ${W + 200} ${H}" style="width:100%;min-width:720px;height:auto" role="img" aria-label="Energy flow by segment">${g}</svg></div>`;
}

/* ============================== ENERGY ============================== */
SS.pages["impact-energy"] = async el => {
  loading(el); const I = await getImpact(), e = I.energy, segLabel = {};
  Object.entries(e.by_segment).forEach(([k, v]) => segLabel[k] = v.label);
  const cls = e.classification, cc = /ADDITIONAL/.test(cls) ? "s" : /REDUCTION/.test(cls) ? "g" : "n";
  const sumW = e.evening_removed_kwh + e.daytime_added_kwh;
  el.innerHTML = `${ident(I)}
  <div class="panel accent mb"><div class="big-claim">Energy shifted is not energy saved.</div>
    <p style="margin:6px 0 0">${fmt(e.evening_removed_kwh)} kWh removed from the evening and ${fmt(e.daytime_added_kwh)} kWh added in the daytime do <b>not</b> mean
      ${fmt(sumW)} kWh saved. The net daily change is <b class="${e.net_change_kwh > .5 ? "bad" : e.net_change_kwh < -.5 ? "ok" : ""}">${sgn(e.net_change_kwh,1)} kWh</b>
      <span class="badge ${cc}">${esc(cls)}</span></p></div>
  <div class="metrics mb">
    ${SS.metric({l:"Daily import, unmanaged", b:e.import_unmanaged_kwh, unit:"kWh"})}
    ${SS.metric({l:"Daily import, optimised", b:e.import_optimised_kwh, unit:"kWh"})}
    ${SS.metric({l:"Total energy shifted", b:e.shifted_kwh, unit:"kWh", cls:"good", note:"moved in time"})}
    ${SS.metric({l:`Evening energy removed (${e.windows.evening})`, b:e.evening_removed_kwh, unit:"kWh", cls:"good"})}
    ${SS.metric({l:`Daytime energy added (${e.windows.daytime})`, b:e.daytime_added_kwh, unit:"kWh", cls:"sun"})}
    ${SS.metric({l:"Net daily energy change", b:SS.sgn(e.net_change_kwh,1), unit:"kWh", cls:e.net_change_kwh > .5 ? "alarm" : "", warn:e.net_change_kwh > .5 ? "Additional consumption" : ""})}
    ${SS.metric({l:"Storage / device losses", b:e.storage_device_losses_kwh, unit:"kWh", d:1, cls:e.storage_device_losses_kwh > .5 ? "flag" : "",
      note:e.losses_by_segment ? Object.entries(e.losses_by_segment).map(([k, v]) => `${segLabel[k] || k} ${fmt(v,1)}`).join(" · ") : esc(e.losses_note || "")})}
  </div>
  <div class="panel mb"><h3>Energy shifted by segment ${I.dataset === "dt4417" ? `<span class="small muted">${esc(e.device_split)}</span>` : ""}</h3>
    ${Object.keys(e.by_segment).length ? `<div class="metrics">${Object.entries(e.by_segment).map(([k, v]) => SS.metric({l:v.label, b:v.shifted_kwh, unit:"kWh shifted",
      note:`evening −${fmt(v.evening_removed_kwh)} · daytime +${fmt(v.daytime_added_kwh)} · net ${sgn(v.net_change_kwh,1)} kWh${v.dispatched ? "" : " · not dispatched"}`})).join("")}</div>`
      : `<div class="note">${esc(e.device_split)}</div>`}</div>
  <div class="panel"><h3>Where the energy goes — taken out → ${I.dataset === "dt4417" ? "device class" : "segment"} → put back</h3>${sankey(e.flow_links, segLabel)}
    <p class="small muted">${esc(e.note)} Red = additional energy (losses, decay); green = net reduction. Hover a band for its kWh.</p></div>
  <div class="panel mt"><h3>24-hour ${I.dataset === "dt4417" ? "transformer" : "site"} profile ${ev("MODELLED_FROM_REAL_INPUTS")}</h3><div class="chart"><canvas id="ieChart"></canvas></div>
    <p class="small muted">Same time axis for both lines. The triangle marks the daytime peak after the plan (the rebound).</p></div>
  <div class="panel mt"><h3>Window accounting and reconciliation</h3><div class="scroll"><table>
    <tr><th>Window</th><th>Taken out kWh</th><th>Put back kWh</th><th>Net kWh</th></tr>
    ${["evening","daytime","other"].map(w => { const f = e.site_window_flows[w]; return `<tr><td>${w === "other" ? "Other hours" : esc(w + " (" + e.windows[w] + ")")}</td><td>${fmt(f.out_kwh,1)}</td><td>${fmt(f.in_kwh,1)}</td><td>${sgn(f.in_kwh - f.out_kwh,1)}</td></tr>`; }).join("")}
    <tr class="tot"><td><b>Whole day (site)</b></td><td></td><td></td><td><b>${sgn(e.site_window_flows.net_kwh,1)}</b></td></tr></table></div>
    ${e.reconciliation ? `<p class="small">Segment net changes sum to the site net change (residual ${e.reconciliation.segment_net_sum_minus_site_net.toExponential(1)} kWh);
      segment series sum to the site change in every block (max ${e.reconciliation.segment_series_sum_minus_site_delta_max_kw.toExponential(1)} kW); evening net by segment reconciles
      (${e.reconciliation.segment_evening_net_minus_site.toExponential(1)} kWh). <span class="ok">✓ reconciled</span></p>` : `<p class="small muted">${esc(e.metric_note)}</p>`}</div>`;
  loadChart("ieChart", I); bindScenI(el);
};

/* ============================== NETWORK ============================== */
SS.pages["impact-network"] = async el => {
  loading(el); const I = await getImpact(), n = I.network, P = n.peaks;
  const row = (l, p) => `<tr><td>${l}</td><td>${fmt(p.before)}</td><td>${fmt(p.after)}</td><td class="${p.change_kw > .5 ? "bad" : p.change_kw < -.5 ? "ok" : ""}">${sgn(p.change_kw)}</td><td class="${p.change_kw > .5 ? "bad" : ""}">${p.change_pct === null ? "—" : sgn(p.change_pct,1) + " %"}</td></tr>`;
  const fs = I.dataset === "fullsite";
  el.innerHTML = `${ident(I)}
  <div class="grid g2">
    <div class="panel"><h3>Peaks at ${esc(n.focus)} — three different peaks</h3>
      <table><tr><th>Peak</th><th>Before kW</th><th>After kW</th><th>Change kW</th><th>Change</th></tr>
        ${row("Evening peak", P.evening)}${row("Whole-day peak", P.whole_day)}${row("Daytime peak (rebound)", P.daytime)}</table>
      <div class="kv small mt"><div>Peak loading of the limit</div><div>${fmt(n.loading_pct[0],1)} → ${fmt(n.loading_pct[1],1)} %</div>
        <div>Overload energy${fs ? " (all rated assets)" : ""}</div><div class="${n.overload_kwh[1] > .01 ? "bad" : "ok"}">${fmt(n.overload_kwh[0],1)} → ${fmt(n.overload_kwh[1],1)} kWh</div>
        ${fs ? `<div>Overloaded assets (plan)</div><div class="${n.overloaded.length ? "bad" : ""}">${n.overloaded.join(", ") || "none"}</div>
          <div>Zero-margin assets (plan)</div><div>${n.zero_margin.join(", ") || "none"}</div>`
        : `<div>Blocks ≥ 80 % / ≥ 90 % / ≥ 100 %</div><div>${n.blocks.b80[0]}/${n.blocks.b90[0]}/${n.blocks.b100[0]} → ${n.blocks.b80[1]}/${n.blocks.b90[1]}/${n.blocks.b100[1]}</div>`}
        <div>Thermal impact</div><div>${fs ? ev("NOT_MODELLED") : `${fmt(n.thermal.hotspot_max_c[0],1)} → ${fmt(n.thermal.hotspot_max_c[1],1)} °C hot-spot · ${fmt(n.thermal.loss_of_life_h[0],2)} → ${fmt(n.thermal.loss_of_life_h[1],2)} h ageing ${ev("MODELLED_FROM_REAL_INPUTS", n.thermal.label)}`}</div></div></div>
    <div class="panel"><h3>What moved where</h3><ul class="tight">${n.explanation.map(x => `<li>${esc(x)}</li>`).join("")}</ul>
      ${fs && n.assets_with_higher_peak.length ? `<table class="mt"><tr><th>Asset with a higher peak</th><th>Before kW</th><th>After kW</th><th>Loading</th></tr>
        ${n.assets_with_higher_peak.map(a => `<tr><td>${a.asset}</td><td>${fmt(a.before)}</td><td>${fmt(a.after)}</td><td class="${a.loading >= 99.9 ? "bad" : a.loading >= 95 ? "warn" : ""}">${fmt(a.loading,1)} %</td></tr>`).join("")}</table>` : ""}
      <p class="small muted">Normal-operation feasibility only: emergency restoration feasibility is not checked.</p></div>
  </div>
  <div class="panel mt"><h3>24-hour load at ${esc(n.focus)}</h3><div class="chart"><canvas id="inChart"></canvas></div></div>
  ${fs ? `<div class="panel mt"><h3>Network loading by asset (max per hour) <span class="r toggle" id="hmT"><button data-k="unmanaged">Unmanaged</button><button data-k="optimised" class="on">Plan</button></span></h3>
    <div class="scroll"><div class="heat" id="iHeat"></div></div>
    <div class="heatkey">${[[0,"<20"],[20,"20–50"],[50,"50–80"],[80,"80–95"],[95,"95–99"],[99,"99–100 % (at limit)"],[100,"> 100 % (overload)"]].map(([p, l]) => `<span><i style="background:${SS.pctColor(p + .01)}"></i>${l}</span>`).join("")}</div>
    <div class="scroll mt"><table><tr><th>Asset</th><th>Blocks ≥95 %</th><th>≥99 %</th><th>≥100 %</th></tr>${Object.entries(n.thresholds).filter(([, t]) => t.b95).map(([a, t]) => `<tr><td>${a}</td><td>${t.b95}</td><td>${t.b99}</td><td class="${t.b100 ? "bad" : ""}">${t.b100}</td></tr>`).join("")}</table></div></div>` : ""}`;
  loadChart("inChart", I); bindScenI(el);
  if (fs){ const r = SS.state.runs[I.run_id];
    const draw = mode => { const ids = Object.entries(r.network.assets).sort((a, b) => b[1].loading_pct - a[1].loading_pct).map(([k]) => k);
      const hm = $("#iHeat"); hm.style.gridTemplateColumns = `90px repeat(24, minmax(18px,1fr))`;
      hm.innerHTML = `<div></div>` + Array.from({length:24}, (_, i) => `<div class="hl">${i % 3 === 0 ? String(i).padStart(2,"0") : ""}</div>`).join("") +
        ids.map(k => { const s = r.series.asset_kw[k]; return `<div class="rl">${k}</div>` + Array.from({length:24}, (_, i) => { const p = Math.max(...s[mode].slice(i*4, i*4+4)) / s.limit_kw * 100;
          return `<div class="c" title="${k} ${String(i).padStart(2,"0")}:00 ${fmt(p,1)} %" style="background:${SS.pctColor(p)}"></div>`; }).join(""); }).join(""); };
    draw("optimised"); $$("#hmT button", el).forEach(b => b.onclick = () => { $$("#hmT button", el).forEach(x => x.classList.toggle("on", x === b)); draw(b.dataset.k); }); }
};

/* ============================== ECONOMIC ============================== */
function wfChart(id, steps, costMode){
  // costMode: the bars are costs, so a negative delta (cost falls) is favourable and a positive one is an added cost
  const col = s => s.kind === "not_computed" ? "#C9D1CC" : s.kind === "delta" ? ((costMode ? -s.value : s.value) < 0 ? (costMode ? C.sun : C.red) : C.emerald)
    : (!costMode && s.value < 0 ? C.red : s.kind === "total" ? C.base : C.green);
  SS.chart(id, {type:"bar", data:{labels:steps.map(s => s.label + (s.kind === "not_computed" ? " (NOT COMPUTED)" : "")),
    datasets:[{data:steps.map(s => s.kind === "not_computed" ? [s.start, s.start] : [s.start, s.end]), backgroundColor:steps.map(col), borderColor:steps.map(s => s.kind === "not_computed" ? "#77838C" : col(s)),
      borderWidth:steps.map(s => s.kind === "not_computed" ? 1 : 0), borderSkipped:false, minBarLength:3}]},
    options:{maintainAspectRatio:false, indexAxis:"y", plugins:{legend:{display:false}, tooltip:{callbacks:{label:c => { const s = steps[c.dataIndex];
      return s.kind === "not_computed" ? "NOT COMPUTED" : `${rs(s.value)}${s.kind === "delta" ? "" : " (level)"}`; }}}},
      scales:{x:{title:{display:true, text:"₹/day"}, grid:{color:C.grid}}, y:{ticks:{autoSkip:false}, grid:{display:false}}}}});
}
const wfTable = steps => `<table class="bridge">${steps.map(s => `<tr class="${s.kind === "subtotal" || s.kind === "total" ? "tot" : "sub"}"><td>${esc(s.label)}${s.note ? `<div class="tiny faint">${esc(s.note)}</div>` : ""}</td>
  <td class="${s.kind === "not_computed" ? "warn" : s.value < 0 ? "bad" : ""}">${s.kind === "not_computed" ? "NOT COMPUTED" : (s.kind === "delta" && s.value > 0 ? "+" : "") + rs(s.value)}</td></tr>`).join("")}</table>`;
SS.pages["impact-economic"] = async el => {
  loading(el); const I = await getImpact(), E = I.economics, p = E.procurement, fs = I.dataset === "fullsite";
  el.innerHTML = `${ident(I)}
  <div class="note warn mb"><b>₹ per reference day.</b> ${esc(E.annual)}. ${esc(E.wording)}. ${E.upper_bound ? "Net results are <b>upper bounds</b>: not every programme cost is computed." : ""}
    Market basis: ${esc(E.price_basis)}.</div>
  <div class="metrics mb">
    ${SS.metric({l:"Baseline procurement cost", b:rs(p.unmanaged)})}${SS.metric({l:"Optimised procurement cost", b:rs(p.optimised)})}
    ${SS.metric({l:"Gross modelled procurement-cost reduction", b:rs(p.gross_reduction), cls:p.gross_reduction > 0 ? "good" : "alarm"})}
    ${p.added_cost !== null ? SS.metric({l:"Added daytime energy cost", b:rs(p.added_cost), cls:"sun"}) + SS.metric({l:"Value of removed evening energy", b:rs(p.removed_value)})
      + SS.metric({l:"Battery throughput wear", b:rs(p.wear)}) + SS.metric({l:"Operating benefit after wear", b:rs(p.operating), cls:p.operating < 0 ? "alarm" : "good"}) : ""}
  </div>
  <div class="grid g2">
    <div class="panel"><h3>Procurement bridge</h3><div class="chart short"><canvas id="wf1"></canvas></div>${wfTable(E.procurement_waterfall)}</div>
    <div class="panel"><h3>${fs ? "Society and DISCOM bridge (wear inside BESS annualised cost; not deducted twice)" : "DISCOM bridge (recorded prototype rules)"}</h3>
      <div class="chart"><canvas id="wf2"></canvas></div>${wfTable(E.society_discom_waterfall)}</div>
  </div>
  ${E.operating_waterfall ? `<div class="panel mt"><h3>Operating view</h3>${wfTable(E.operating_waterfall)}</div>` : ""}
  <div class="panel mt"><h3>Investment comparison — least-cost feasible portfolio, same service requirements</h3><div id="invBox"></div></div>`;
  wfChart("wf1", E.procurement_waterfall, true); wfChart("wf2", E.society_discom_waterfall); bindScenI(el);
  const box = $("#invBox");
  if (fs){
    box.innerHTML = `<p class="small">Runs A unmanaged reference, B flexibility alone, C BESS alone and D flexibility + BESS as four separate joint optimisations
      derived from the active configuration. E network reinforcement is NOT COMPUTED (no costs or ratings).</p><button class="primary" id="invRun">Compare portfolios</button> <span id="invStat" class="small"></span><div id="invT"></div>`;
    $("#invRun").onclick = async () => { $("#invStat").innerHTML = `<span class="spinner"></span> backend runs…`;
      try { const s = await SS.api("/api/strategies", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(SS.state.runs[I.run_id].config)});
        const S = s.strategies, map = [["A · Unmanaged reference","REF"],["B · Flexibility alone","A"],["C · BESS alone","B"],["D · Flexibility + BESS","C"]];
        const r = (l, f, cls) => `<tr><td>${l}</td>${map.map(([, c]) => `<td class="${cls ? cls(S[c]) : ""}">${f(S[c])}</td>`).join("")}<td class="warn">NOT COMPUTED</td></tr>`;
        $("#invT").innerHTML = `<div class="scroll mt"><table><tr><th>Measure</th>${map.map(([l]) => `<th>${l}</th>`).join("")}<th>E · Reinforcement</th></tr>
          ${r("Evening peak kW", x => fmt(x.energy.evening_peak_optimised_kw))}${r("Whole-day peak kW", x => fmt(x.energy.day_peak_optimised_kw), x => x.energy.day_peak_optimised_kw > S.REF.energy.day_peak_optimised_kw + .5 ? "bad" : "")}
          ${r("Daytime rebound kW", x => fmt(x.energy.daytime_peak_optimised_kw))}${r("Overload kWh", x => fmt(x.network.total_overload_kwh,1), x => x.network.total_overload_kwh > .01 ? "bad" : "ok")}
          ${r("Procurement reduction ₹/day", x => rs(x.economics.modelled_procurement_cost_reduction_rs))}${r("BESS wear ₹/day", x => rs(x.bess.wear_rs))}
          ${r("Programme + BESS annualised ₹/day", x => rs(x.economics.residential_programme_rs_day_eq + x.economics.bess_annualised_rs_day_eq))}
          ${r("Society (upper bound) ₹/day", x => rs(x.perspectives.society_resource_upper_bound_rs_day_eq), x => x.perspectives.society_resource_upper_bound_rs_day_eq < 0 ? "bad" : "ok")}
          ${r("Lifecycle cost", () => "NOT COMPUTED", () => "warn")}</table></div>
          <p class="small muted">${esc(s.reinforcement.reason)} ${esc(s.lifecycle)} Neither flexibility nor BESS is assumed to be always beneficial; the table shows this one reference day only.</p>`;
        $("#invStat").textContent = ""; } catch(e){ $("#invStat").textContent = "error: " + e.message; } };
  } else {
    const rows = await Promise.all(["suryasetu","offline","battery"].map(k => SS.api(`/api/impact?dataset=dt4417&scen=${k}`)));
    box.innerHTML = `<div class="scroll"><table><tr><th>Recorded strategy</th><th>Evening peak kW</th><th>Whole-day peak kW</th><th>Hot-spot °C (model)</th><th>Procurement reduction ₹/day</th><th>DISCOM net after ToD & credit ₹/day</th></tr>
      ${rows.map(x => `<tr><td>${esc(x.scenario_name)}</td><td>${fmt(x.network.peaks.evening.after)}</td><td>${fmt(x.network.peaks.whole_day.after)}</td><td>${fmt(x.network.thermal.hotspot_max_c[1],1)}</td>
        <td>${rs(x.economics.procurement.gross_reduction)}</td><td>${rs(x.economics.society_discom_waterfall.find(s => s.kind === "subtotal").value)}</td></tr>`).join("")}</table></div>
      <p class="small muted">Recorded strategies of the original prototype. Battery capital, hardware and software costs are not converted to daily figures (NOT COMPUTED). Reinforcement: NOT COMPUTED.</p>`;
  }
};

/* ============================== CUSTOMER ============================== */
SS.pages["impact-customer"] = async el => {
  loading(el); const I = await getImpact(), cu = I.customers, fs = I.dataset === "fullsite";
  if (!fs){ const h = cu.households;
    el.innerHTML = `${ident(I)}<div class="metrics mb">
      ${SS.metric({l:"Households with devices", b:h.homes_with_devices})}${SS.metric({l:"Better off", b:h.better_off, cls:"good"})}
      ${SS.metric({l:"Worse off", b:h.worse_off, cls:h.worse_off ? "flag" : "", note:`${h.worse_off_material} by a material amount`})}${SS.metric({l:"Unchanged", b:h.unchanged})}
      ${SS.metric({l:"Total household bill change", b:rs(h.total_change_rs,0) + "/day", note:esc(h.tariff)})}
      ${SS.metric({l:"Maximum household loss (before credit)", b:cu.max_loss_rs === null ? "—" : rs(cu.max_loss_rs,2) + "/day", cls:"flag"})}
      ${SS.metric({l:"No-loss credit (modelled)", b:rs(cu.credit.total_rs,2) + "/day", note:esc(cu.credit.note), cls:"good"})}</div>
      <div class="note">${esc(cu.distribution)}. See the <button class="ghost" onclick="SS.go('sim','customer')">Meena customer view</button> for one real-meter household.</div>`;
    bindScenI(el); return; }
  if (!cu.households){ el.innerHTML = `${ident(I)}<div class="note">${esc(cu.note)}</div>`; return; }
  const A = cu.households.ASSUMED_base, T = cu.households.TPDDL_DOM_base;
  el.innerHTML = `${ident(I)}
  <div class="metrics mb">${SS.metric({l:"Eligible households", b:A.homes_with_devices, note:`${A.homes_without_flexible_devices} homes without a flexible device: unchanged`})}
    ${SS.metric({l:"Better off (ToD)", b:A.better_off, cls:"good"})}${SS.metric({l:"Worse off (ToD)", b:A.worse_off, cls:A.worse_off ? "flag" : "", note:`${A.worse_off_over_rs1} by more than ₹1/day`})}
    ${SS.metric({l:"Unchanged (ToD)", b:A.unchanged})}${SS.metric({l:"Average bill change", b:rs(A.mean,2) + "/day", note:"+ = pays more"})}
    ${SS.metric({l:"Maximum household loss", b:rs(A.max,2) + "/day", cls:"alarm"})}${SS.metric({l:"Largest household gain", b:rs(-A.min,2) + "/day"})}
    ${SS.metric({l:"Credit / refund", b:"not modelled", evd:ev("NOT_MODELLED", cu.credit)})}</div>
  <div class="grid g2"><div class="panel"><h3>Distribution of daily bill change, eligible households</h3><div class="chart"><canvas id="icDist"></canvas></div>
      <p class="small muted">Counts of modelled homes per band (aggregate only; no per-home values are published). ${esc(A.thresholds)}.</p></div>
    <div class="panel"><h3>ToD versus flat tariff</h3><table><tr><th></th><th>ASSUMED ToD</th><th>Flat slab</th></tr>
      ${[["Better off","better_off"],["Worse off","worse_off"],["Unchanged","unchanged"]].map(([l, k]) => `<tr><td>${l}</td><td>${A[k]}</td><td>${T[k]}</td></tr>`).join("")}
      <tr><td>Mean ₹/day</td><td>${fmt(A.mean,2)}</td><td>${fmt(T.mean,2)}</td></tr><tr><td>p05 / p95</td><td>${fmt(A.p05,2)} / ${fmt(A.p95,2)}</td><td>${fmt(T.p05,2)} / ${fmt(T.p95,2)}</td></tr>
      <tr><td>Maximum loss ₹/day</td><td class="bad">${fmt(A.max,2)}</td><td class="bad">${fmt(T.max,2)}</td></tr></table>
      <h3 class="mt">Comfort and service</h3><div class="kv small"><div>AC time in the 1 K borrow band</div><div>${fmt(cu.comfort.warm_k_hours_total,0)} K·h (${cu.comfort.acs_dispatched} ACs)</div>
        <div>EV departure energy met</div><div class="${cu.ev_departure_energy_met ? "ok" : "bad"}">${cu.ev_departure_energy_met ? "yes" : "NO"}</div>
        <div>Facility bills (ASSUMED C&amp;I ToD)</div><div>${Object.entries(cu.facility_bills).map(([f, v]) => `${f} ${rs(v.change_rs)}`).join(" · ")}</div></div></div></div>`;
  const d = A.distribution, dt = T.distribution;
  SS.chart("icDist", {type:"bar", data:{labels:d.bins, datasets:[{label:"ASSUMED ToD", data:d.counts, backgroundColor:d.bins.map((b, i) => i < 5 ? C.green : i === 5 ? "#C9D1CC" : C.red)},
    {label:"Flat slab", data:dt.counts, backgroundColor:"rgba(50,121,184,.35)"}]}, options:{maintainAspectRatio:false, plugins:{legend:{position:"bottom"}},
    scales:{x:{title:{display:true, text:"₹/day per home (− = saves, + = pays more)"}, grid:{display:false}}, y:{title:{display:true, text:"homes"}, grid:{color:C.grid}}}}});
};

/* ============================== CARBON ============================== */
const METH = {MEASURED_SETTLED:["MEASURED / SETTLED EMISSIONS","g"], TIME_SPECIFIC_GRID_FACTOR:["TIME-SPECIFIC GRID-FACTOR ESTIMATE","b"],
  AVERAGE_FACTOR:["AVERAGE-FACTOR INDICATIVE ESTIMATE","s"], NOT_COMPUTED:["NOT COMPUTED","n"]};
const mcard = (x, lead) => `<div class="panel ${lead ? "sunline" : ""}"><h3><span class="badge ${METH[x.method][1]}">${METH[x.method][0]}</span></h3>
  <div class="kv"><div>Baseline emissions</div><div>${fmt(x.baseline_kg,0)} kg CO₂/day</div><div>Optimised emissions</div><div>${fmt(x.optimised_kg,0)} kg CO₂/day</div>
  <div><b>Net difference</b></div><div class="${x.change_kg > .05 ? "bad" : x.change_kg < -.05 ? "ok" : ""}"><b>${sgn(x.change_kg,1)} kg CO₂/day</b> (${x.direction.toLowerCase()})</div>
  <div>Factor source</div><div class="small">${esc(x.source)}</div><div>Resolution</div><div class="small">${esc(x.resolution)}</div></div></div>`;
SS.pages["impact-carbon"] = async el => {
  loading(el); const I = await getImpact(), c = I.carbon, ts = typeof c.time_specific === "object" ? c.time_specific : null;
  el.innerHTML = `${ident(I)}
  <div class="panel accent mb"><div style="font-size:16px;font-weight:700" class="${(I.dataset === "fullsite" ? c.average.change_kg : ts.change_kg) > 0 ? "bad" : ""}">${esc(c.statement)}</div>
    <p class="small muted" style="margin:6px 0 0">ΔCO₂ = Σ P_import,opt·Δt·EF_t − Σ P_import,base·Δt·EF_t. Positive = emissions increased. Moving load into solar hours is not automatically a carbon saving.</p></div>
  <div class="grid g2">${I.dataset === "fullsite" ? mcard(c.average, true) + (ts ? mcard(ts) : `<div class="panel"><span class="badge n">NOT COMPUTED</span> ${esc(c.time_specific)}</div>`) : mcard(ts, true) + mcard(c.average)}</div>
  ${I.dataset === "fullsite" ? `<div class="note warn mt">The two methods give ${ts && Math.sign(ts.change_kg) !== Math.sign(c.average.change_kg) ? "<b>opposite signs</b>" : "different values"}: the average factor follows net energy only, while the
    time-specific estimate weights each block by that block's average generation-mix intensity on the same calendar date of a different year (2026), with assumed per-source factors. Neither is a marginal estimate.</div>`
    : `<p class="small muted mt">Recorded run check: the prototype's own figure was ${sgn(c.recorded_check_kg,2)} kg/day for the SuryaSetu strategy.</p>`}
  <div class="grid g3 mt">
    <div class="panel"><h3>Evidence categories</h3><div class="kv small"><div><span class="badge g">MEASURED / SETTLED</span></div><div>not available</div>
      <div><span class="badge b">TIME-SPECIFIC GRID FACTOR</span></div><div>${ts ? "computed" : "not computed"}</div><div><span class="badge s">AVERAGE FACTOR</span></div><div>computed (indicative)</div>
      <div><span class="badge n">MARGINAL EMISSIONS</span></div><div>NOT COMPUTED</div></div></div>
    <div class="panel"><h3>Renewable alignment</h3><div class="kv small"><div>Share of import in 09:00–17:00</div><div>${fmt(c.renewable_alignment.daytime_share_of_import[0]*100,1)} → ${fmt(c.renewable_alignment.daytime_share_of_import[1]*100,1)} %</div>
      ${c.renewable_alignment.pv_local_utilisation ? `<div>Local PV used on site</div><div>${fmt(c.renewable_alignment.pv_local_utilisation[0]*100,1)} → ${fmt(c.renewable_alignment.pv_local_utilisation[1]*100,1)} %</div>
        <div>PV generation (unchanged)</div><div>${fmt(c.renewable_alignment.pv_generation_kwh)} kWh</div>` : ""}</div>
      <p class="small muted">${esc(c.renewable_alignment.note)}</p></div>
    <div class="panel"><h3>Curtailment</h3><span class="badge n">NOT COMPUTED</span><p class="small">${esc(c.curtailment)}</p></div></div>`;
  bindScenI(el);
};

/* ============================== ORIGINAL PITCH VS EVIDENCE ============================== */
const stCls = s => ({"VERIFIED WITHIN MODEL":"VERIFIED","PARTIALLY SUPPORTED":"PARTIALLY","CONDITIONAL":"CONDITIONAL","DIFFERENT FROM ORIGINAL":"DIFFERENT","NOT VERIFIED":"NOTV","NOT COMPUTED":"NOTC"}[s]);
SS.pages["impact-pitch"] = async el => {
  loading(el); const P = await SS.api(`/api/pitch?run=${SS.state.activeRun}`), d = P.derived, L = P.layers, n = P.derived_national;
  const B = Object.fromEntries(P.business.map(x => [x.key, x])), N = Object.fromEntries(P.national.map(x => [x.key, x]));
  const ok = P.quote_check.every(q => q.found);
  const dE = L.dt4417.energy, dN = L.dt4417.network, fE = L.fullsite.energy, fN = L.fullsite.network, soc = L.fullsite.society;
  el.innerHTML = `
  <div class="panel accent mb"><h3>Original pitch hypothesis vs current experimental evidence</h3>
    <p class="small" style="margin:0">Idea → prototype → engineering experiments. Source: <code>${esc(P.deck.file)}</code> (unmodified; sha256 <span class="mono">${P.deck.sha256.slice(0,16)}…</span>, ${P.deck.slides} slides).
      ${ok ? `<span class="ok">All ${P.quote_check.length} quoted figures were found verbatim in the deck.</span>` : `<span class="bad">${P.quote_check.filter(q => !q.found).length} quoted figures not found in the deck.</span>`}
      The three layers are independent and are never combined.</p></div>
  <div class="layers mb">
    <div class="layer a"><div class="hd"><b>A · Original pitch hypothesis</b><span>${esc(L.pitch.label)} · slide 9</span></div><div class="bd"><div class="kv">
      <div>Homes</div><div>${L.pitch.homes}</div><div>Theoretical flexibility</div><div>${fmt(L.pitch.flex_kw)} kW</div><div>Energy shifted</div><div>${fmt(L.pitch.kwh_day,2)} kWh/day</div>
      <div>Target peak reduction</div><div>${fmt(L.pitch.peak_cut_pct)} %</div><div>Gross value</div><div>₹${fmt(L.pitch.gross_rs_year)}/yr</div><div>Payback</div><div>${fmt(L.pitch.payback_months,1)} months</div>
      <div>National CO₂ claim</div><div>~${L.pitch.co2_mt} Mt/yr</div></div></div></div>
    <div class="layer b"><div class="hd"><b>B · DT #4417 recorded prototype</b><span>${esc(L.dt4417.label)} · load ${L.dt4417.date}, prices ${L.dt4417.price_date}</span></div><div class="bd"><div class="kv">
      <div>Homes</div><div>${L.dt4417.homes}</div><div>Evening peak</div><div>${fmt(dN.peaks.evening.before)} → ${fmt(dN.peaks.evening.after)} kW</div>
      <div>Whole-day peak</div><div>${fmt(dN.peaks.whole_day.before)} → ${fmt(dN.peaks.whole_day.after)} kW</div><div>Daytime peak</div><div>${fmt(dN.peaks.daytime.before)} → ${fmt(dN.peaks.daytime.after)} kW</div>
      <div>Evening removed / daytime added</div><div>${fmt(dE.evening_removed_kwh)} / ${fmt(dE.daytime_added_kwh)} kWh</div><div>Net energy</div><div class="bad">${sgn(dE.net_change_kwh,1)} kWh</div>
      <div>Hot-spot (modelled)</div><div>${fmt(dN.thermal.hotspot_max_c[0],1)} → ${fmt(dN.thermal.hotspot_max_c[1],1)} °C</div>
      <div>Procurement cost</div><div>${rs(L.dt4417.economics.unmanaged)} → ${rs(L.dt4417.economics.optimised)}</div><div>Modelled reduction</div><div>${rs(L.dt4417.economics.gross_reduction)}/day</div>
      <div>CO₂ (time-specific)</div><div class="${L.dt4417.carbon.change_kg > 0 ? "bad" : ""}">${sgn(L.dt4417.carbon.change_kg,1)} kg/day</div></div></div></div>
    <div class="layer c"><div class="hd"><b>C · Full-site planning network</b><span>${esc(L.fullsite.label)} · run ${esc(L.fullsite.run_id)} · ${esc(L.fullsite.run_name)}</span></div><div class="bd"><div class="kv">
      <div>Homes / eligible</div><div>${L.fullsite.homes} / ${L.fullsite.eligible}</div><div>Energy shifted</div><div>${fmt(fE.shifted_kwh)} kWh</div>
      <div>Added daytime / removed evening</div><div>${fmt(fE.daytime_added_kwh)} / ${fmt(fE.evening_removed_kwh)} kWh</div><div>Net energy</div><div class="${fE.net_change_kwh > .5 ? "bad" : ""}">${sgn(fE.net_change_kwh,1)} kWh</div>
      <div>Evening peak</div><div>${fmt(fN.peaks.evening.before)} → ${fmt(fN.peaks.evening.after)} kW</div><div>Whole-day peak</div><div class="${fN.peaks.whole_day.change_kw > .5 ? "bad" : ""}">${fmt(fN.peaks.whole_day.before)} → ${fmt(fN.peaks.whole_day.after)} kW</div>
      <div>Procurement reduction</div><div>${rs(L.fullsite.economics.gross_reduction)}/day</div><div>Operating after wear</div><div>${rs(L.fullsite.economics.operating)}/day</div>
      <div>Society (upper bound)</div><div class="${soc.find(s => s.label.startsWith("Society")).value < 0 ? "bad" : ""}">${rs(soc.find(s => s.label.startsWith("Society")).value)}/day-eq</div>
      <div>DISCOM (upper bound)</div><div class="${soc.find(s => s.label.startsWith("DISCOM")).value < 0 ? "bad" : ""}">${rs(soc.find(s => s.label.startsWith("DISCOM")).value)}/day-eq</div>
      <div>Overload (all assets)</div><div>${fmt(fN.overload_kwh[0],1)} → ${fmt(fN.overload_kwh[1],1)} kWh</div>
      <div>CO₂ (average factor)</div><div class="${L.fullsite.carbon.change_kg > 0 ? "bad" : ""}">${sgn(L.fullsite.carbon.change_kg,1)} kg/day</div></div></div></div>
  </div>
  <div class="panel mb"><h3>Claims reconciliation</h3><div class="scroll"><table><tr><th>Original presentation claim</th><th>Submitted assumption</th><th>DT #4417 replay</th><th>Full-site result</th><th>Evidence status</th><th>Evidence type</th><th>Explanation</th></tr>
    ${P.claims.map(c => `<tr><td class="l"><b>${esc(c.claim)}</b></td><td class="l small">${esc(c.assumption)}</td><td class="l small">${esc(c.dt4417)}</td><td class="l small">${esc(c.fullsite)}</td>
      <td><span class="status ${stCls(c.status)}">${esc(c.status)}</span></td><td class="l small">${esc(c.evidence_type)}</td><td class="l small">${esc(c.explanation)}</td></tr>`).join("")}</table></div>
    <details class="mt"><summary class="small">Status rules and evidence types</summary><div class="kv small">${Object.entries(P.status_rules).map(([k, v]) => `<div><span class="status ${stCls(k)}">${k}</span></div><div style="text-align:left">${esc(v)}</div>`).join("")}</div>
      <p class="small">Evidence types, weakest to strongest: ${P.evidence_types.join(" → ")}. No row is field validated or independently audited.</p></details></div>
  <div class="grid g2">
    <div class="panel sunline"><h3>Original per-transformer business case <span class="badge s">${esc(P.labels.business)}</span></h3>
      <table><tr><th>Parameter</th><th>Original pitch</th><th>Slide</th></tr>
        ${[["transformer"],["homes"],["shiftable_kw_home"]].map(([k]) => `<tr><td>${esc(B[k].label)}</td><td>${fmt(B[k].value, k === "shiftable_kw_home" ? 1 : 0)} ${esc(B[k].unit)}</td><td>${B[k].slide}</td></tr>`).join("")}
        <tr><td>Theoretical flexibility <span class="tiny faint">derived</span></td><td>${fmt(d.theoretical_flex_kw)} kW</td><td>9</td></tr>
        <tr><td>${esc(B.window_h.label)}</td><td>${fmt(B.window_h.value,2)} h</td><td>9</td></tr>
        <tr><td>Energy shifted <span class="tiny faint">derived; printed “${esc(B.energy_day_printed.quote)}”</span></td><td>${fmt(d.energy_kwh_day,2)} kWh/day</td><td>9</td></tr>
        <tr><td>${esc(B.days.label)}</td><td>${fmt(B.days.value)} /year</td><td>9</td></tr>
        <tr><td>Annual energy shifted <span class="tiny faint">derived</span></td><td>${fmt(d.energy_kwh_year)} kWh</td><td>9</td></tr>
        <tr><td>${esc(B.spread.label)}</td><td>₹${fmt(B.spread.value)}/kWh</td><td>9</td></tr>
        <tr><td>Gross procurement value <span class="tiny faint">derived; printed “${esc(B.savings_printed.quote)}”</span></td><td>₹${fmt(d.gross_rs_year)}/yr</td><td>9</td></tr>
        <tr><td>Hardware / software</td><td>₹${fmt(B.hardware.value)} / ₹${fmt(B.software.value)}/yr</td><td>9</td></tr>
        <tr><td>Illustrative net annual value <span class="tiny faint">derived</span></td><td>₹${fmt(d.net_rs_year)}/yr</td><td>9</td></tr>
        <tr><td>Illustrative payback <span class="tiny faint">derived; printed “${esc(B.payback_printed.quote)}”</span></td><td>${fmt(d.payback_months,1)} months</td><td>9</td></tr>
        <tr><td>Evening peak (chart)</td><td>${B.peak_before.value} → ${B.peak_after.value} kW (${fmt(d.peak_cut_pct)} %)</td><td>9</td></tr></table>
      <p class="small muted">${esc(d.note)}</p></div>
    <div class="panel sunline"><h3>Original national scaling <span class="badge s">${esc(P.labels.national)}</span></h3>
      <table><tr><th>Metric</th><th>Original pitch</th><th>Arithmetic check</th></tr>
        <tr><td>Transformers</td><td>${fmt(N.transformers.value)}</td><td>—</td></tr><tr><td>Evening flexibility</td><td>${N.flex_gw.value} GW</td><td>${fmt(n.flex_gw,2)} GW</td></tr>
        <tr><td>Energy shifted</td><td>${N.shift_twh.value} TWh/yr</td><td>${fmt(n.shift_twh,2)} TWh</td></tr><tr><td>Gross value</td><td>₹${fmt(N.value_cr.value)} cr/yr</td><td>₹${fmt(n.value_cr)} cr</td></tr>
        <tr><td>CO₂ upper-bound claim</td><td>~${N.co2_mt.value} Mt/yr</td><td>${fmt(n.co2_mt,2)} Mt</td></tr><tr><td>Emission factor</td><td>${N.ef.value} t/MWh</td><td>—</td></tr></table>
      <p class="small muted">${esc(n.note)} The 3 Mt figure counts all shifted energy as avoided emissions; it is not evidence of avoided marginal emissions, and the national scaling is not validated by the current synthetic model.</p></div>
  </div>
  <div class="panel mt"><h3>Original market context (slides 2–4) <span class="badge s">${esc(P.labels.context)}</span></h3><div class="scroll"><table><tr><th>Statement as submitted</th><th>Figure</th><th>Date</th><th>Slide</th><th>Source note in the deck</th></tr>
    ${P.context.map(c => `<tr><td class="l">${esc(c.text)}</td><td>${esc(c.figure)}</td><td>${esc(c.date)}</td><td>${c.slide}</td><td class="l small">${esc(c.source)}</td></tr>`).join("")}</table></div>
    <p class="small muted">Historical framing as submitted. These are not refreshed or independently verified current data.</p></div>`;
};
/* ============================== SLIDE 9: ONE TRANSFORMER -> THE COUNTRY ============================== */
const ST9 = {DIFFERENT:"DIFFERENT", CORRECTED:"DIFFERENT", MODELLED:"VERIFIED", NEW:"NOTC"};
/* shown in the top-level Economics area (finance.js U.NAV300.econ): it does not depend on the selected network or run */
if (!document.getElementById("econ-slide9")){ const s9 = document.createElement("section"); s9.className = "page"; s9.id = "econ-slide9"; document.querySelector("main").appendChild(s9); }
SS.pages["econ-slide9"] = async el => {
  loading(el); const g = await SS.api("/api/impact/slide9");
  if (!g.available){ el.innerHTML = `<div class="note warn">${esc(g.note)}</div>`; return; }
  const T = g.transformer, D = g.deck, c = g.co2, pl = g.pilot, sp = g.spread_check, nat = g.national;
  const chip = s => s ? `<span class="status ${ST9[s] || "NOTC"}">${esc(s === "NEW" ? "NOT ON THE SLIDE" : s)}</span>` : "";
  const big = [[nat[0], "Evening peak flexibility", `${fmt(nat[0].value, 1)} GW`, `slide: ${D.national.evening_flex_gw} GW`],
               [nat[1], "Moved into solar hours", `${fmt(nat[1].value, 1)} TWh/yr`, `slide: ${D.national.solar_twh_yr} TWh/yr`],
               [nat[2], "DISCOM power-purchase saving", `₹${fmt(nat[2].value)} cr/yr`, `slide: ₹${fmt(D.national.discom_saving_cr_yr)} cr/yr`],
               [nat[3], "CO₂, hourly-intensity view", `~${fmt(c.national_mt_yr, 2)} Mt/yr`, `slide: ~${D.national.co2_mt_yr} Mt (method withdrawn)`]];
  const mx = Math.max(D.per_dt.peak_before_kw, T.peak_before_kw);
  const bar = (v, col) => `<div style="text-align:center"><b>${fmt(v)}</b><div style="height:${Math.round(v / mx * 150)}px;width:64px;background:${col};border-radius:4px 4px 0 0;margin-top:4px"></div></div>`;
  const pair = (n, b0, b1, col) => `<div style="text-align:center"><div style="display:flex;gap:6px;align-items:flex-end">${bar(b0, "#d6dbe0")}${bar(b1, col)}</div><div class="small mt"><b>${n}</b> · before / after, kW</div></div>`;
  el.innerHTML = `${title("One transformer, the pilot, the country", "Slide 9 of the submitted deck, told by the prototype: each slide figure next to what the prototype measures")}
  <div class="note info mb"><b>${esc(T.id)}</b> · ${T.rating_kva} kVA · ${T.homes} homes · run <code>${esc(g.run_id)}</code> · ${ev("MODELLED_FROM_REAL_INPUTS")}
    ${T.real_meters} real CEEW household meters (${T.repeats} repeats fill the transformer), real NASA POWER weather and real IEX 2024 prices over ${T.days} real days of 2020;
    EVs (${T.ev_homes} homes) and rooftop PV (${T.pv_homes}) are modelled; control is simulated, not a field deployment.</div>
  <div class="panel mb"><h3>At ${fmt(g.scale.dts)} transformers <span class="badge s">SCALE-UP ARITHMETIC</span></h3>
    <div class="kpis">${big.map(([r, l, v, n]) => `<div class="kpi grn"><div class="l">${l}</div><div class="v">${v}</div><div class="n">${n} ${chip(r.status)}</div></div>`).join("")}</div>
    <p class="small muted" style="margin:0">${esc(g.scale.rule)}. Not a forecast: real transformers differ in size, homes, EVs, AC share, tariffs and prices.</p></div>
  <div class="grid g2 mb">
    <div class="panel"><h3>Per transformer · evening peak before → after</h3>
      <div style="display:flex;gap:36px;align-items:flex-end;justify-content:center;min-height:200px">${pair("Slide", D.per_dt.peak_before_kw, D.per_dt.peak_after_kw, "#8a9099")}${pair("Prototype", T.peak_before_kw, T.peak_after_kw, C.green || "#1f7a4d")}</div>
      <p class="small muted">Prototype: ${esc(T.peak_note)}; on the mean day the cut is ${fmt(g.per_dt[0].value)} kW.</p></div>
    <div class="panel"><h3>The price spread the saving rests on <span class="badge g">REAL · IEX DAM</span></h3>${sp ? `<div class="kv small">
      <div>Solar hours 09–16 h, June 2025</div><div>₹${fmt(sp.solar_09_16_inr, 2)}/kWh</div><div>Evening 18–23 h, June 2025</div><div>₹${fmt(sp.evening_18_23_inr, 2)}/kWh</div>
      <div>Mean spread (slide: ₹5 "conservative")</div><div><b>₹${fmt(sp.mean_spread_inr, 2)}</b></div><div>Mean daily high–low gap (slide: ₹7.5 "observed")</div><div>₹${fmt(sp.mean_daily_max_min_inr, 2)}</div></div>
      <p class="small muted">${sp.days} days. IEX data is used for analysis only (proof-of-concept licence).</p>` : `<span class="badge n">NOT COMPUTED</span> IEX data not available.`}</div></div>
  <div class="panel mb"><h3>Per transformer, line by line</h3><div class="scroll"><table><tr><th>What</th><th>Slide</th><th>Prototype</th><th>Status</th></tr>
    ${g.per_dt.map(r => `<tr><td class="l"><b>${esc(r.item)}</b></td><td class="l small">${esc(r.deck)}</td><td class="l small">${esc(r.prototype)}</td><td>${chip(r.status)}</td></tr>`).join("")}</table></div>
    <p class="small muted">Slide model: ${esc(D.model)}.</p></div>
  <div class="panel mb"><h3>Nationwide, line by line</h3><div class="scroll"><table><tr><th>What</th><th>Slide</th><th>Prototype × ${fmt(g.scale.dts)}</th><th>Status</th></tr>
    ${nat.map(r => `<tr><td class="l"><b>${esc(r.item)}</b></td><td class="l small">${esc(r.deck)}</td><td class="l small">${esc(r.prototype)}</td><td>${chip(r.status)}</td></tr>`).join("")}</table></div></div>
  <div class="grid g2 mb">
    <div class="panel"><h3>CO₂ of moved energy <span class="badge b">TIME-SPECIFIC GRID FACTOR</span></h3><div class="kpis">
      <div class="kpi"><div class="l">Per transformer</div><div class="v">${c.per_dt_t_yr === null ? "—" : fmt(c.per_dt_t_yr, 1) + " t/yr"}</div></div>
      <div class="kpi"><div class="l">At 1 lakh transformers</div><div class="v">${c.national_mt_yr === null ? "—" : fmt(c.national_mt_yr, 2) + " Mt/yr"}</div></div>
      <div class="kpi"><div class="l">Slide's method (withdrawn)</div><div class="v">${fmt(c.deck_method_mt_yr, 1)} Mt/yr</div></div></div>
      <p class="small">${esc(c.note)}</p></div>
    <div class="panel"><h3>Pilot: 10 transformers</h3>${pl ? `<div class="kv small">
      <div>Slide</div><div>${pl.deck.dts} DTs · ~${fmt(pl.deck.homes)} homes · ~₹${fmt(pl.deck.hardware_rs / 1e5, 1)} lakh hardware · ~₹${fmt(pl.deck.saving_rs_yr / 1e5, 1)} lakh/yr</div>
      <div>Prototype</div><div>${pl.dts} transformers · ${fmt(pl.homes)} real homes · ${pl.evs} EVs · EV-first kit ₹${fmt(pl.kit_rs / 1e5, 1)} lakh · <b>₹${fmt(pl.saving_rs_yr / 1e5, 1)} lakh/yr</b> at real IEX prices</div>
      <div>Overloaded on the worst real day</div><div>${pl.overloaded_without} without SuryaSetu → ${pl.overloaded_with} with it</div></div>
      <p class="small muted">${esc(pl.note)}</p>` : `<span class="badge n">NOT COMPUTED</span>`}
      <p class="small"><b>MVP:</b> twin ${esc(g.mvp.twin)}; live relay ${esc(g.mvp.relay)}.</p></div></div>
  <div class="panel"><h3>Context on the slide <span class="badge n">SOURCED, NOT CHECKED</span></h3><ul class="small">${g.context.map(x => `<li>${esc(x.fact)} — ${esc(x.source)}</li>`).join("")}</ul>
    <p class="small muted">Reproduce: <code>${esc(g.provenance.command)}</code> · files ${esc(g.provenance.files.join(", "))}. The scale-up and the CO₂ method are registered as A-IMP-01 and A-IMP-02.</p></div>`;
};

})();
