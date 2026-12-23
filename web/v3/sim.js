/* Simulation Studio area: City & Grid Explorer, Price & Load Explorer, Simulation Studio, Market & Financial Value,
   Grid Reliability & Operations. Full-site planning network only. Every figure comes from the backend:
   /api/city/layout, /api/asset, /api/run, /api/market, /api/impact, /api/reliability, /api/strategies, /api/explain. */
"use strict";
(() => {
const {$, $$, fmt, sgn, rs, esc, ev} = SS;
const C = SS.COL;
const st = SS.state;
st.sel = st.sel || "DT-01"; st.mapMode = st.mapMode || "map"; st.overlay = st.overlay || "optimised"; st.hour = st.hour ?? 19;
const cache = {};
const get = async url => cache[url] || (cache[url] = await SS.api(url));
const run = () => SS.activeRun();
const loading = el => { el.innerHTML = `<div class="empty"><span class="spinner"></span> loading from the backend…</div>`; };
const banner = () => `${st.ds === "dt4417" ? `<div class="note warn mb">The Operations site selector is on the <b>DT #4417 recorded replay</b>. The Simulation Studio always runs on the
  <b>full-site planning network</b> (the replay cannot be re-optimised).</div>` : ""}`;
const runLine = r => `<div class="note info mb">Run <code>${esc(r.run_id)}</code> · ${esc(r.config.name)} · ${esc(r.config.price)} · ${esc(r.objective_text)}
  ${r.config.network ? ` · network limits ${fmt(r.config.network.limit_scale_pct)} % (${esc(r.config.network.scope)})` : ""} ${ev("ASSUMED_SCENARIO")} ${ev("SYNTHETIC_ASSUMED", "representative synthetic network")}
  <button class="ghost" onclick="SS.go('sim','studio')">change in Simulation Studio</button></div>`;
// OVERLOAD only above the limit; exactly at the limit (a binding constraint in a feasible plan) is AT LIMIT
const statusCol = p => p === null || p === undefined ? "#9AA6AF" : p > 100.0001 ? C.red : p >= 100 - 1e-9 ? "#D9622B" : p >= 90 ? C.sun : C.emerald;
const stLab = p => p > 100.0001 ? "OVERLOAD" : p >= 100 - 1e-9 ? "AT LIMIT" : p >= 90 ? "HIGH" : "NORMAL";

/* ================================================================== CITY & GRID EXPLORER */
const KIND_LABEL = {substation:"Substation / grid", feeder:"Feeder", branch:"Branch node", residential_area:"Residential transformer & area",
  facility:"Facility connection", bess:"BESS", pv:"Rooftop / facility PV", generator:"Standby generator"};
function loadingOf(r, id, mode){ const v = r.network.assets[id]; if (!v) return null;
  return mode === "unmanaged" ? v.base_loading_pct : mode === "change" ? v.loading_pct - v.base_loading_pct : v.loading_pct; }
function nodeColor(r, id){ const v = r.network.assets[id]; if (!v) return "#9AA6AF";
  if (st.overlay === "change"){ const d = v.loading_pct - v.base_loading_pct; return d > 0.5 ? C.sun : d < -0.5 ? C.emerald : "#9AA6AF"; }
  return statusCol(loadingOf(r, id, st.overlay)); }

function mapSvg(L, r){
  const vis = L.nodes.filter(n => n.visible || ["pv","bess","generator"].includes(n.kind));
  const by = Object.fromEntries(L.nodes.map(n => [n.id, n]));
  const off = {pv:[-20,0], bess:[20,0], generator:[-20,14]};
  const P = n => { const o = off[n.kind]; return o && !n.visible ? [n.x + o[0] + (n.id === "BESS-H1" ? -36 : 0), n.y + o[1]] : [n.x, n.y]; };
  let g = "";
  // zones
  L.zones.forEach(z => { const n = by[z.around]; if (!n) return;
    if (z.kind === "residential"){ const rr = 18 + Math.sqrt(z.homes) * 1.9;
      g += `<circle cx="${n.x}" cy="${n.y}" r="${rr}" fill="#E8F2E9" stroke="#CBDDCF" class="zone" data-id="${z.around}"><title>${esc(z.label)}</title></circle>`;
      g += `<text x="${n.x}" y="${n.y + rr + 13}" text-anchor="middle" class="zl">${esc(z.label.replace("Residential area ", ""))}</text>`; }
    else { g += `<rect x="${n.x - 34}" y="${n.y - 26}" width="68" height="52" rx="8" fill="${z.around === "BESS-1-TX" ? "#EAF2FA" : "#FFF1E2"}" stroke="${z.around === "BESS-1-TX" ? "#b9d3ea" : "#f1c79b"}" class="zone" data-id="${z.around}"><title>${esc(z.label)}</title></rect>`;
      g += `<text x="${n.x}" y="${n.y + 40}" text-anchor="middle" class="zl">${esc(z.label)}</text>`; } });
  // lines
  L.nodes.filter(n => n.visible && n.parent && by[n.parent]).forEach(n => { const p = by[n.parent];
    const hot = r.network.assets[n.id]; const w = hot ? 2 + Math.min(5, (hot.limit_kw || 0) / 300) : 1.5;
    g += `<line x1="${p.x}" y1="${p.y}" x2="${n.x}" y2="${n.y}" stroke="${hot ? nodeColor(r, n.id) : "#B9C6BE"}" stroke-width="${w}" stroke-linecap="round" opacity=".85"/>`; });
  L.ties.filter(t => t.normally_open).forEach(t => { const a = by[t.from_], b = by[t.to]; if (a && b)
    g += `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="#7867AE" stroke-width="1.6" stroke-dasharray="5 4"><title>${esc(t.id)} normally-open tie (${t.capacity_kva} kVA)</title></line>`; });
  // nodes
  vis.forEach(n => { const [x, y] = P(n); const sel = n.id === st.sel, col = nodeColor(r, n.id);
    const ring = sel ? `<circle cx="${x}" cy="${y}" r="15" fill="none" stroke="#1B2A35" stroke-width="2"/>` : "";
    let shape;
    if (n.kind === "substation") shape = `<rect x="${x - 11}" y="${y - 11}" width="22" height="22" rx="3" fill="${n.type === "external_grid" ? "#566574" : col}" stroke="#fff" stroke-width="2"/>`;
    else if (n.kind === "pv") shape = `<circle cx="${x}" cy="${y}" r="6" fill="#E98A2B" stroke="#fff" stroke-width="1.5"/>`;
    else if (n.kind === "bess" && n.type === "bess_connection") shape = `<rect x="${x - 7}" y="${y - 5}" width="14" height="10" rx="2" fill="${n.id === "BESS-H1" ? "#fff" : "#3279B8"}" stroke="#3279B8" stroke-width="1.5" ${n.id === "BESS-H1" ? 'stroke-dasharray="2 2"' : ""}/>`;
    else if (n.kind === "generator") shape = `<circle cx="${x}" cy="${y}" r="6" fill="#fff" stroke="#566574" stroke-width="1.5"/>`;
    else if (n.kind === "branch") shape = `<circle cx="${x}" cy="${y}" r="3.5" fill="#9AA6AF"/>`;
    else shape = `<circle cx="${x}" cy="${y}" r="${n.limit_kw ? 9 : 5}" fill="${col}" stroke="#fff" stroke-width="2"/>`;
    const lab = ["pv","branch","generator"].includes(n.kind) || n.type === "bess_connection" ? "" :
      `<text x="${x}" y="${y - 14}" text-anchor="middle" class="nl">${esc(n.id)}${n.limit_kw ? ` ${fmt(loadingOf(r, n.id, st.overlay === "change" ? "optimised" : st.overlay),0)}%` : ""}</text>`;
    g += `<g class="node" data-id="${n.id}" tabindex="0">${ring}${shape}${lab}<title>${esc(n.id)} · ${esc(n.type.replace(/_/g, " "))}</title></g>`; });
  return g;
}
function sldSvg(L, r){
  const by = Object.fromEntries(L.nodes.map(n => [n.id, n]));
  const show = n => n.visible || ["pv","bess","generator"].includes(n.kind) || n.type === "load_entity" && false;
  const kids = {}; L.nodes.filter(show).forEach(n => { if (n.parent) (kids[n.parent] = kids[n.parent] || []).push(n.id); });
  const pos = {}; let leaf = 0; const DX = 64, DY = 74;
  const parentVis = id => { let p = by[id].parent; while (p && !show(by[p])) p = by[p].parent; return p; };
  const kv = {}; L.nodes.filter(show).forEach(n => { const p = parentVis(n.id); if (p) (kv[p] = kv[p] || []).push(n.id); });
  (function place(id, d){ const k = (kv[id] || []).sort();
    if (!k.length){ pos[id] = [40 + leaf * DX, 30 + d * DY]; leaf++; return; }
    k.forEach(c => place(c, d + 1)); pos[id] = [(pos[k[0]][0] + pos[k[k.length - 1]][0]) / 2, 30 + d * DY]; })("GRID-33", 0);
  const W = 80 + leaf * DX, H = 30 + 8 * DY;
  let g = "";
  Object.entries(kv).forEach(([p, ks]) => ks.forEach(c => { const [x1, y1] = pos[p], [x2, y2] = pos[c]; const ym = y1 + DY / 2;
    g += `<path d="M${x1},${y1 + 12} V${ym} H${x2} V${y2 - 12}" fill="none" stroke="${r.network.assets[c] ? nodeColor(r, c) : "#B9C6BE"}" stroke-width="${r.network.assets[c] ? 2.4 : 1.4}"/>`; }));
  L.ties.filter(t => t.normally_open && pos[t.from_] && pos[t.to]).forEach(t => { const [x1, y1] = pos[t.from_], [x2, y2] = pos[t.to];
    g += `<path d="M${x1},${y1} C${x1},${y1 + 40} ${x2},${y2 - 40} ${x2},${y2}" fill="none" stroke="#7867AE" stroke-dasharray="5 4" stroke-width="1.5"><title>${esc(t.id)} normally open</title></path>`; });
  Object.entries(pos).forEach(([id, [x, y]]) => { const n = by[id], v = r.network.assets[id], sel = id === st.sel;
    const fill = n.kind === "pv" ? "#FFF1E2" : n.type === "bess_connection" ? "#EAF2FA" : v ? "#fff" : "#F4F8F4";
    g += `<g class="node" data-id="${id}" tabindex="0"><rect x="${x - 30}" y="${y - 12}" width="60" height="24" rx="5" fill="${fill}" stroke="${sel ? "#1B2A35" : v ? nodeColor(r, id) : "#CBDDCF"}" stroke-width="${sel ? 2.5 : v ? 2 : 1}"/>
      <text x="${x}" y="${y - 1}" text-anchor="middle" class="sl">${esc(id)}</text>${v ? `<text x="${x}" y="${y + 9}" text-anchor="middle" class="sl2">${fmt(loadingOf(r, id, st.overlay === "change" ? "optimised" : st.overlay),0)} %</text>` : ""}
      <title>${esc(id)} · ${esc(n.type.replace(/_/g, " "))}</title></g>`; });
  return {g, W, H};
}
function zoomable(svg, W, H){
  let vb = [0, 0, W, H]; const set = () => svg.setAttribute("viewBox", vb.join(" "));
  const zoom = (f, cx, cy) => { const nw = Math.min(W * 1.5, Math.max(W / 6, vb[2] * f)), nh = nw * H / W;
    cx = cx ?? vb[0] + vb[2] / 2; cy = cy ?? vb[1] + vb[3] / 2; vb = [cx - (cx - vb[0]) * nw / vb[2], cy - (cy - vb[1]) * nh / vb[3], nw, nh]; set(); };
  svg.addEventListener("wheel", e => { e.preventDefault(); const p = svg.getBoundingClientRect();
    zoom(e.deltaY > 0 ? 1.15 : 0.87, vb[0] + (e.clientX - p.left) / p.width * vb[2], vb[1] + (e.clientY - p.top) / p.height * vb[3]); }, {passive:false});
  let drag = null;
  svg.addEventListener("pointerdown", e => { if (e.target.closest(".node,.zone")) return; drag = [e.clientX, e.clientY, vb[0], vb[1]]; svg.setPointerCapture(e.pointerId); });
  svg.addEventListener("pointermove", e => { if (!drag) return; const p = svg.getBoundingClientRect();
    vb[0] = drag[2] - (e.clientX - drag[0]) / p.width * vb[2]; vb[1] = drag[3] - (e.clientY - drag[1]) / p.height * vb[3]; set(); });
  svg.addEventListener("pointerup", () => drag = null);
  set(); return {zoom, reset:() => { vb = [0, 0, W, H]; set(); }};
}
async function assetPanel(box, r){
  const a = await get(`/api/asset/${encodeURIComponent(st.sel)}?run=${r.run_id}`), Lo = a.loading;
  box.innerHTML = `<h3>${esc(a.id)} <span class="badge n">${esc(a.type.replace(/_/g, " "))}</span> ${ev(a.evidence)}</h3>
    <div class="small muted mb">${a.path.map(esc).join(" › ")}</div>
    <div class="kv small"><div>Parent</div><div>${esc(a.parent || "—")}</div><div>Feeder</div><div>${esc(a.feeder || "—")}</div>
      <div>Transformer</div><div>${esc(a.transformer || "—")}</div><div>Downstream</div><div>${a.children.map(esc).join(", ") || "—"}</div>
      <div>Rated capacity</div><div>${a.rated_kva ? fmt(a.rated_kva) + " kVA" : "not rated"}${a.voltage_kv ? " · " + esc(a.voltage_kv) + " kV" : ""}</div>
      <div>Supplies</div><div>${fmt(a.supplies.households)} homes${a.supplies.facilities.length ? " · " + a.supplies.facilities.join(", ") : ""}</div></div>
    ${Lo ? `<div class="mt"><div class="small muted">Loading (run <code>${esc(Lo.run_id)}</code>, limit ${fmt(Lo.limit_kw)} kW)</div>
      <div class="kv small"><div>Unmanaged peak</div><div>${fmt(Lo.base_peak_kw)} kW · <b style="color:${statusCol(Lo.base_loading_pct)}">${fmt(Lo.base_loading_pct,1)} % ${Lo.base_status}</b></div>
        <div>Optimised peak</div><div>${fmt(Lo.peak_kw)} kW · <b style="color:${statusCol(Lo.loading_pct)}">${fmt(Lo.loading_pct,1)} % ${Lo.status}</b></div>
        <div>Headroom (plan)</div><div class="${Lo.headroom_kw < 0 ? "bad" : ""}">${fmt(Lo.headroom_kw)} kW</div>
        <div>Overload energy</div><div class="${Lo.overload_kwh > .01 ? "bad" : ""}">${fmt(Lo.base_overload_kwh,1)} → ${fmt(Lo.overload_kwh,1)} kWh (${Lo.blocks_ge_100} blocks)</div></div>
      <div class="chart short mt"><canvas id="assetChart"></canvas></div></div>` : `<p class="small muted mt">${esc(a.loading_note)}</p>`}
    ${a.flexible_resources.length ? `<div class="mt"><b class="small">Flexible resources below</b><ul class="tight small">${a.flexible_resources.map(f => f.segment === "residential"
      ? `<li>${esc(f.where)}: ${f.homes} homes, ${f.eligible_homes} eligible · AC ${f.devices.ac}, pumps ${f.devices.pump}, EV ${f.devices.ev} · rooftop PV ${fmt(f.rooftop_pv_kwh_day)} kWh/day</li>`
      : `<li>${esc(f.where)} (${esc(f.segment)}): ${f.participation && f.participation.share_pct !== undefined ? `${fmt(f.participation.share_pct)} % of eligible flexible capacity, up ${fmt(f.participation.participating_max_up_kw)} / down ${fmt(f.participation.participating_max_down_kw)} kW`
        : f.participation && f.participation.enrolled_vehicles !== undefined ? `${f.participation.enrolled_vehicles}/${f.participation.eligible_vehicles} vehicles enrolled` : "not participating"}</li>`).join("")}</ul></div>` : ""}
    ${a.pv.length ? `<p class="small"><b>PV:</b> ${a.pv.map(p => esc(p.id) + (p.kwp ? ` ${p.kwp} kWp` : " (rooftop systems)")).join(", ")}</p>` : ""}
    ${a.bess.length ? `<p class="small"><b>BESS:</b> ${a.bess.map(b => `${esc(b.id)} ${b.energy_kwh || ""} kWh ${b.power_kw || b.inverter_kw || ""} kW — ${esc(b.note)}`).join("; ")}</p>` : ""}
    <p class="tiny faint">Not calculated: ${a.not_calculated.join(", ")}. Limits are kVA × assumed pf proxies.</p>`;
  if (Lo){ const o = SS.lineOpts("kW"); o.plugins.ssBands = {bands:SS.windowBands([{from:36,to:68,kind:"day"},{from:72,to:92,kind:"evening"}])};
    SS.chart("assetChart", {type:"line", data:{labels:SS.HH, datasets:[{label:"Unmanaged", data:Lo.series.unmanaged, borderColor:C.base, borderDash:[5,4], pointRadius:0, borderWidth:1.5},
      {label:"Optimised", data:Lo.series.optimised, borderColor:C.opt, pointRadius:0, borderWidth:2}, {label:"Limit", data:Array(96).fill(Lo.limit_kw), borderColor:C.lim, borderDash:[2,3], pointRadius:0, borderWidth:1}]}, options:o}); }
}
SS.pages["sim-city"] = async el => {
  const r = run(); if (!r){ el.innerHTML = `<div class="empty">No run yet.</div>`; return; }
  loading(el); const L = await get("/api/city/layout");
  el.innerHTML = `${banner()}${runLine(r)}
  <div class="grid g-side">
    <div class="panel"><h3>City & Grid Explorer <span class="badge s">${esc(L.label)}</span></h3>
      <div class="seg-ctl mb"><span class="toggle" id="modeT"><button data-k="map" class="${st.mapMode === "map" ? "on" : ""}">City map</button><button data-k="sld" class="${st.mapMode === "sld" ? "on" : ""}">Single-line network</button></span>
        <span class="toggle" id="ovT"><button data-k="unmanaged" class="${st.overlay === "unmanaged" ? "on" : ""}">Unmanaged</button><button data-k="optimised" class="${st.overlay === "optimised" ? "on" : ""}">Optimised</button><button data-k="change" class="${st.overlay === "change" ? "on" : ""}">Change</button></span>
        <button class="btn" id="zIn" aria-label="Zoom in">＋</button><button class="btn" id="zOut" aria-label="Zoom out">－</button><button class="btn" id="zR">Reset</button></div>
      <div class="mapbox"><svg id="citySvg" class="citysvg" role="img" aria-label="Synthetic city network"></svg></div>
      <div class="heatkey mt"><span><i style="background:${C.emerald}"></i>normal (&lt; 90 %)</span><span><i style="background:${C.sun}"></i>high (90–100 %)</span><span><i style="background:#D9622B"></i>at limit (100 %, no overload)</span><span><i style="background:${C.red}"></i>overload (&gt; 100 %)</span>
        <span><i style="background:#9AA6AF"></i>not rated</span><span><i style="background:#E98A2B;border-radius:50%"></i>PV</span><span><i style="background:#3279B8"></i>BESS (dashed: hypothetical)</span>
        <span><i style="background:#E8F2E9"></i>residential area</span><span><i style="background:#FFF1E2"></i>facility site</span><span><i style="border:1px dashed #7867AE;background:#fff"></i>normally-open tie</span>
        ${st.overlay === "change" ? `<span>change: <b class="sunt">higher</b> / <b class="ok">lower</b> peak loading than unmanaged</span>` : ""}</div>
      <p class="small muted">${esc(L.note)} Drag to pan, scroll or ＋/－ to zoom, click an asset to inspect it. ${L.rooftop_pv_systems} rooftop PV systems sit on the three residential transformers.</p></div>
    <div class="panel" id="assetBox"><span class="spinner"></span></div>
  </div>`;
  const svg = $("#citySvg");
  const draw = () => { let Z;
    if (st.mapMode === "map"){ svg.innerHTML = mapSvg(L, r); Z = zoomable(svg, L.width, L.height); }
    else { const s = sldSvg(L, r); svg.innerHTML = s.g; Z = zoomable(svg, s.W, s.H); }
    $$(".node,.zone", svg).forEach(n => { const pick = () => { st.sel = n.dataset.id; draw(); assetPanel($("#assetBox"), r).catch(e => $("#assetBox").textContent = e.message); };
      n.addEventListener("click", pick); n.addEventListener("keydown", e => { if (e.key === "Enter") pick(); }); });
    $("#zIn").onclick = () => Z.zoom(0.8); $("#zOut").onclick = () => Z.zoom(1.25); $("#zR").onclick = () => Z.reset(); };
  draw(); assetPanel($("#assetBox"), r).catch(e => $("#assetBox").textContent = e.message);
  $$("#modeT button", el).forEach(b => b.onclick = () => { st.mapMode = b.dataset.k; SS.render(); });
  $$("#ovT button", el).forEach(b => b.onclick = () => { st.overlay = b.dataset.k; SS.render(); });
};

/* ================================================================== PRICE & LOAD EXPLORER */
SS.pages["sim-prices"] = async el => {
  const r = run(); if (!r) return; loading(el);
  const [M, I] = await Promise.all([get(`/api/market?run=${r.run_id}`), get(`/api/impact?dataset=fullsite&run=${r.run_id}`)]);
  const e = r.energy, f = I.energy.site_window_flows, T = M.totals;
  const eveNet = f.evening.in_kwh - f.evening.out_kwh, dayNet = f.daytime.in_kwh - f.daytime.out_kwh, othNet = f.other.in_kwh - f.other.out_kwh;
  el.innerHTML = `${banner()}${runLine(r)}
  <div class="sec-title"><h2>The Economics of Moving Electricity to the Right Hour</h2><p>${esc(M.source)} · ${esc(M.resolution)} · <span class="warn">${esc(M.non_contemporaneous)}</span></p></div>
  <div class="grid g2">
    <div class="panel"><h3>A · Market price over 24 hours ${ev(M.evidence)}</h3><div class="chart"><canvas id="pA"></canvas></div>
      <div class="kv small"><div>Lowest-price hour</div><div>${M.hours[M.min_hour]} · ₹${fmt(M.min_price,2)}/kWh</div><div>Highest-price hour</div><div>${M.hours[M.max_hour]} · ₹${fmt(M.max_price,2)}/kWh</div>
        <div>Daytime (09–17) average</div><div>₹${fmt(M.daytime_avg,2)}/kWh</div><div>Evening (18–23) average</div><div>₹${fmt(M.evening_avg,2)}/kWh</div>
        <div><b>Evening − daytime spread</b></div><div><b>₹${fmt(M.spread,2)}/kWh</b></div></div></div>
    <div class="panel"><h3>B · Demand before and after optimisation (SS-1 import) ${ev("MODELLED_FROM_REAL_INPUTS")}</h3><div class="chart"><canvas id="pB"></canvas></div>
      <p class="small">Evening peak ${fmt(e.evening_peak_unmanaged_kw)} → <b>${fmt(e.evening_peak_optimised_kw)} kW</b> · new daytime peak <b class="${e.new_daytime_peak ? "warn" : ""}">${fmt(e.daytime_peak_optimised_kw)} kW</b>
        (was ${fmt(e.daytime_peak_unmanaged_kw)}) · whole-day peak ${fmt(e.day_peak_unmanaged_kw)} → <b class="${e.day_peak_optimised_kw > e.day_peak_unmanaged_kw + .5 ? "bad" : ""}">${fmt(e.day_peak_optimised_kw)} kW</b>.
        ${e.day_peak_optimised_kw > e.day_peak_unmanaged_kw + .5 ? `<span class="bad">The peak moved to the daytime: demand shifted, and the whole-day peak rose.</span>` : "The whole-day peak did not rise."}</p></div>
  </div>
  <div class="panel mt"><h3>C · Price-weighted procurement, hour by hour <span class="badge s">${esc(M.label)}</span></h3>
    <div class="chart"><canvas id="pC"></canvas></div>
    <div class="scrub"><span class="t" id="hT"></span><input type="range" min="0" max="23" value="${st.hour}" id="hR" aria-label="Hour"><span class="small muted">select an hour</span></div>
    <div class="readout" id="hRead"></div>
    <div class="metrics mt">
      ${SS.metric({l:"Baseline procurement cost", b:rs(T.unmanaged)})}${SS.metric({l:"Optimised procurement cost", b:rs(T.optimised)})}
      ${SS.metric({l:"Cost of energy removed from expensive blocks", b:rs(T.removed_value), cls:"good"})}${SS.metric({l:"Cost of energy added in cheaper blocks", b:rs(T.added_cost), cls:"sun"})}
      ${SS.metric({l:"BESS charging cost / discharge value", b:`${rs(T.bess_charge_cost)} / ${rs(T.bess_discharge_value)}`})}${SS.metric({l:"Battery throughput wear", b:rs(T.bess_wear)})}
      ${SS.metric({l:"Net modelled procurement-cost difference", b:rs(T.reduction) + "/day", note:`after wear ${rs(T.net_after_wear)}; engine ${rs(M.reconciliation.engine_reduction)} (residual ${M.reconciliation.residual.toExponential(1)})`, cls:T.reduction > 0 ? "good" : "alarm"})}
    </div>
    <p class="small muted">Procurement cost = grid import (kWh) × market price (₹/kWh), each 15-min block, unmanaged and optimised separately. Not trading profit: no bids, clearing, settlement, fees or contracts are modelled.</p></div>
  <div class="panel mt accent"><h3>How SuryaSetu changes the load curve (SS-1, this run)</h3>
    <div class="metrics">
      ${SS.metric({l:"Evening (18–23) demand before", b:fmt(I.energy.import_unmanaged_kwh ? sumWin(r.series.site_import_unmanaged_kw, 72, 92) : 0) + " kWh"})}
      ${SS.metric({l:"Flexible consumption removed (18–23)", b:fmt(f.evening.out_kwh) + " kWh", cls:"good"})}
      ${SS.metric({l:"Consumption added (09–17)", b:fmt(f.daytime.in_kwh) + " kWh", cls:"sun"})}
      ${SS.metric({l:"Remaining evening demand", b:fmt(sumWin(r.series.site_import_optimised_kw, 72, 92)) + " kWh"})}
      ${SS.metric({l:"New daytime demand (09–17)", b:fmt(sumWin(r.series.site_import_optimised_kw, 36, 68)) + " kWh"})}
      ${SS.metric({l:"Rebound peak", b:e.new_daytime_peak ? fmt(e.daytime_peak_optimised_kw) + " kW" : "none", cls:e.new_daytime_peak ? "flag" : ""})}
      ${SS.metric({l:"Net daily consumption change", b:sgn(e.net_daily_change_kwh,1) + " kWh", cls:e.net_daily_change_kwh > .5 ? "alarm" : ""})}
    </div>
    <div class="kv mt"><div>Energy shifted (moved in time)</div><div>${fmt(e.shifted_kwh)} kWh</div>
      <div>Energy saved (net reduction)</div><div>${fmt(Math.max(0, -e.net_daily_change_kwh),1)} kWh</div>
      <div>Energy lost (storage / device losses)</div><div class="${I.energy.storage_device_losses_kwh > .5 ? "bad" : ""}">${fmt(I.energy.storage_device_losses_kwh,1)} kWh</div>
      <div>Additional energy consumed (net)</div><div class="${e.net_daily_change_kwh > .5 ? "bad" : ""}">${fmt(Math.max(0, e.net_daily_change_kwh),1)} kWh</div></div>
    <p class="small"><b>Reconciliation:</b> net change ${sgn(f.net_kwh,1)} kWh = daytime net ${sgn(dayNet,1)} kWh (added ${fmt(f.daytime.in_kwh,1)} − ${fmt(f.daytime.out_kwh,1)})
      − evening net removed ${fmt(-eveNet,1)} kWh (removed ${fmt(f.evening.out_kwh,1)} − ${fmt(f.evening.in_kwh,1)}) + other-hour net ${sgn(othNet,1)} kWh
      <span class="ok">(residual ${f.identity_residual.toExponential(1)})</span>. ${esc(I.energy.classification)}: ${e.net_daily_change_kwh > .5 ? "storage round-trip losses and AC pre-cooling decay add consumption." : ""}</p></div>`;
  const hb = (i, w) => i >= 9 && i < 17 ? "rgba(233,138,43,.75)" : i >= 18 && i < 23 ? "rgba(50,121,184,.75)" : "#AEBBB3";
  SS.chart("pA", {type:"bar", data:{labels:M.hours, datasets:[{label:`${M.price} ₹/kWh (hourly mean)`, data:M.price_hourly, backgroundColor:M.price_hourly.map((_, i) => i === M.min_hour ? C.green : i === M.max_hour ? C.red : hb(i))},
    {type:"line", label:"Daytime average", data:M.hours.map((_, i) => i >= 9 && i < 17 ? M.daytime_avg : null), borderColor:C.sun, borderDash:[4,3], pointRadius:0},
    {type:"line", label:"Evening average", data:M.hours.map((_, i) => i >= 18 && i < 23 ? M.evening_avg : null), borderColor:C.base, borderDash:[4,3], pointRadius:0}]},
    options:{maintainAspectRatio:false, plugins:{legend:{position:"bottom"}}, scales:{x:{grid:{display:false}}, y:{title:{display:true, text:"₹/kWh"}, grid:{color:C.grid}}}}});
  const s = r.series, mk = Array(96).fill(null), me = Array(96).fill(null);
  let rb = 36; for (let i = 36; i < 68; i++) if (s.site_import_optimised_kw[i] > s.site_import_optimised_kw[rb]) rb = i; mk[rb] = s.site_import_optimised_kw[rb];
  let eb = 72; for (let i = 72; i < 92; i++) if (s.site_import_unmanaged_kw[i] > s.site_import_unmanaged_kw[eb]) eb = i; me[eb] = s.site_import_unmanaged_kw[eb];
  const oB = SS.lineOpts("kW"); oB.plugins.ssBands = {bands:SS.windowBands([{from:36,to:68,kind:"day",label:"solar-rich 09–17"},{from:72,to:92,kind:"evening",label:"evening 18–23"}])};
  SS.chart("pB", {type:"line", data:{labels:SS.HH, datasets:[
    {label:"Unmanaged import", data:s.site_import_unmanaged_kw, borderColor:C.base, borderDash:[5,4], pointRadius:0, borderWidth:1.6},
    {label:"Optimised import", data:s.site_import_optimised_kw, borderColor:C.opt, pointRadius:0, borderWidth:2.2},
    {label:"PV generation (all)", data:s.pv_generation_kw, borderColor:"#E98A2B", backgroundColor:"rgba(233,138,43,.12)", fill:true, pointRadius:0, borderWidth:1},
    {type:"bar", label:"BESS charge (+) / discharge (−)", data:s.bess_net_charge_kw, backgroundColor:"rgba(91,107,120,.45)"},
    {label:"Original evening peak", data:me, borderColor:C.base, backgroundColor:C.base, pointRadius:6, pointStyle:"rectRot", showLine:false},
    {label:"New daytime peak (rebound)", data:mk, borderColor:C.sun, backgroundColor:C.sun, pointRadius:6, pointStyle:"triangle", showLine:false}]}, options:oB});
  const ch = SS.chart("pC", {type:"bar", data:{labels:M.hours, datasets:[{label:"Unmanaged cost ₹", data:M.cost_hourly.unmanaged, backgroundColor:"rgba(50,121,184,.55)"},
    {label:"Optimised cost ₹", data:M.cost_hourly.optimised, backgroundColor:"rgba(23,107,69,.75)"}]},
    options:{maintainAspectRatio:false, plugins:{legend:{position:"bottom"}}, scales:{x:{grid:{display:false}}, y:{title:{display:true, text:"₹ per hour"}, grid:{color:C.grid}}}}});
  const upd = h => { st.hour = h; $("#hT").textContent = M.hours[h];
    const d = M.cost_hourly.optimised[h] - M.cost_hourly.unmanaged[h];
    $("#hRead").innerHTML = [["Price (hourly mean)", `₹${fmt(M.price_hourly[h],2)}/kWh`], ["Import unmanaged", `${fmt(M.energy_hourly.unmanaged[h],1)} kWh`],
      ["Import optimised", `${fmt(M.energy_hourly.optimised[h],1)} kWh`], ["Cost unmanaged", rs(M.cost_hourly.unmanaged[h])], ["Cost optimised", rs(M.cost_hourly.optimised[h])],
      ["Change", `<span class="${d > 0 ? "warn" : "ok"}">${d > 0 ? "+" : ""}${rs(d)}</span>`]].map(([l, x]) => `<div><div class="l">${l}</div><div class="v">${x}</div></div>`).join("");
    ch.data.datasets.forEach(ds => ds.borderWidth = ds.data.map((_, i) => i === h ? 2 : 0)); ch.data.datasets.forEach(ds => ds.borderColor = "#1B2A35"); ch.update("none"); };
  $("#hR").oninput = ev2 => upd(+ev2.target.value); upd(st.hour);
};
function sumWin(a, x, y){ let s = 0; for (let i = x; i < y; i++) s += a[i]; return s * 0.25; }

/* ================================================================== SIMULATION STUDIO */
SS.pages["sim-studio"] = async el => {
  const F = await get("/api/formulation"), R = st.reg, P = SS.planner, c = st.cfg, r = run();
  const net = c.network || {limit_scale_pct:100, scope:"all"};
  const segs = ["residential","hospital","industrial","commercial","water","ev_depot"];
  const defs = {residential:"share of the 234 eligible homes enrolled (devices below)", hospital:"share of eligible NON-CRITICAL flexible kW/kWh (critical load fixed)",
    industrial:"share of eligible flexible process kW/kWh (process-critical fixed)", commercial:"share of eligible HVAC + refrigeration flexibility",
    water:"share of pump flexibility (reservoir limits kept)", ev_depot:"share of the 16 vehicle sessions enrolled"};
  const ctl = (k, key, val) => `<div class="studio-row"><label>${P.SEG[k]}<span class="tiny faint">${defs[k] || ""}</span></label>
    <input type="range" min="0" max="100" step="5" value="${val}" data-k="${k}" data-key="${key}"><input type="number" min="0" max="100" value="${val}" data-k="${k}" data-key="${key}"><span class="small">%</span></div>`;
  el.innerHTML = `${banner()}
  <div class="grid studio">
    <div class="panel accent"><h3>Scenario configuration <span class="r"><select id="preset">${Object.entries(R.presets).map(([k, p]) => `<option value="${k}" ${c.name === p.name ? "selected" : ""}>${esc(p.name)}</option>`).join("")}<option value="" ${/^Custom/.test(c.name) ? "selected" : ""}>Custom</option></select></span></h3>
      <label class="small">Scenario name <input type="text" id="sName" value="${esc(c.name)}" style="width:100%"></label>
      <h4 class="studio-h">Network</h4>
      <div class="kv small"><div>Site</div><div>${esc(F.fixed.site)}</div><div>Date and horizon</div><div>${esc(F.fixed.horizon)}</div></div>
      <div class="studio-row"><label>Network capacity limits<span class="tiny faint">scale rated kVA×pf limits used by the LP and the checks</span></label>
        <input type="range" min="50" max="150" step="5" value="${net.limit_scale_pct}" id="nScale"><input type="number" min="50" max="150" value="${net.limit_scale_pct}" id="nScaleN"><span class="small">%</span></div>
      <label class="small">Apply to <select id="nScope"><option value="all">all rated assets</option>${F.network_limit_options.map(a => `<option ${net.scope === a ? "selected" : ""}>${a}</option>`).join("")}</select></label>
      <h4 class="studio-h">Customer and facility participation ${ev("ASSUMED_SCENARIO")}</h4>
      ${segs.map(k => ctl(k, P.CONTROL[k][0], c.segments[k][P.CONTROL[k][0]])).join("")}
      <div class="seg-ctl small">${["ac","pump","ev"].map(d => `<label><input type="checkbox" data-dev="${d}" ${c.segments.residential.devices[d] ? "checked" : ""}> household ${d.toUpperCase()}</label>`).join("")}</div>
      <p class="tiny faint">Eligible → enrolled (these sliders) → available (windows, sessions) → feasible (constraints) → dispatched (optimiser). Participation does not guarantee dispatch.</p>
      <h4 class="studio-h">Renewable and storage assets</h4>
      ${ctl("pv", "availability_pct", c.segments.pv.availability_pct).replace(P.SEG.pv, "Solar PV availability")}
      ${ctl("bess", "availability_pct", c.segments.bess.availability_pct).replace(P.SEG.bess, "BESS-1 power available")}
      <div class="kv small"><div>BESS-1 (fixed, ASSUMED)</div><div>${F.fixed.bess.energy_kwh} kWh · ${F.fixed.bess.power_kw} kW · η ${F.fixed.bess.eff_charge}/${F.fixed.bess.eff_discharge} · SoC ${esc(F.fixed.bess.soc)} · ${esc(F.fixed.bess.terminal)} · wear ₹${fmt(F.fixed.bess.wear_rs_kwh,2)}/kWh</div></div>
      <h4 class="studio-h">Electricity market</h4>
      <select id="sPrice" style="width:100%">${Object.keys(R.prices).map(p => `<option ${p === c.price ? "selected" : ""}>${p}</option>`).join("")}</select>
      <p class="tiny faint" id="sPriceN">${esc(R.prices[c.price])}</p>
      <h4 class="studio-h">Optimisation objective</h4>
      <select id="sObj" style="width:100%">${Object.entries(F.objectives_supported).map(([k, v]) => `<option value="${k}" ${k === c.objective ? "selected" : ""}>${esc(v)}</option>`).join("")}</select>
      <h4 class="studio-h">Operating mode</h4>
      <select id="sMode" style="width:100%"><option value="standard" ${!c.mode ? "selected" : ""}>Standard (Stage 11E): minimum overload, then the objective above</option>
        <option value="feasibility_first" ${c.mode === "feasibility_first" ? "selected" : ""}>Feasibility-first (Stage 13): network, then minimum energy, then cost — FEASIBLE or NO FEASIBLE PLAN</option></select>
      <div class="studio-row" id="eaRow" ${c.mode ? "" : "hidden"}><label>Energy allowance<span class="tiny faint">kWh above the minimum-energy schedule (store standing losses)</span></label>
        <input type="number" min="0" max="500" step="0.5" value="${c.energy_allowance_kwh ?? 1}" id="sEA"><span class="small">kWh</span></div>
      ${c.customer_decisions ? `<p class="small">Customer decisions in this configuration: ${c.customer_decisions.map(d => `${esc(d.dt)} home ${d.home} ${esc(d.kind)}: <b>${esc(d.decision)}</b>`).join(" · ")} (from the <a href="#customer/app">customer app</a>)</p>` : ""}
      <p><button class="ghost" id="s13Preset">Load the Stage 13 feasible plan (88 % households — assumed scenario)</button></p>
      <p class="tiny faint">Always enforced: ${F.always_on.join("; ")}. ${Object.entries(F.objectives_not_supported).map(([k, v]) => `${k}: ${v}`).join(". ")}.</p>
      <details><summary class="small">Technical panel: objective function and constraints</summary><div class="small"><p><code>${esc(F.engine)}</code></p><ol class="tight">${F.stages.map(x => `<li>${esc(x)}</li>`).join("")}</ol>
        <ul class="tight">${F.constraints.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div></details>
      <p style="margin-top:12px"><button class="primary" id="runSim">Run Simulation</button> <span class="small" id="simStat"></span></p></div>
    <div id="simOut"></div>
  </div>`;
  const mark = () => { if (!/^Custom/.test(c.name)){ c.name = "Custom: " + c.name; $("#sName").value = c.name; } $("#preset").value = ""; };
  $$("input[data-k]", el).forEach(i => i.oninput = () => { const v = Math.max(0, Math.min(100, +i.value || 0));
    c.segments[i.dataset.k][i.dataset.key] = v; $$(`input[data-k="${i.dataset.k}"]`, el).forEach(x => { if (x !== i) x.value = v; }); mark(); });
  $$("input[data-dev]", el).forEach(i => i.onchange = () => { c.segments.residential.devices[i.dataset.dev] = i.checked; mark(); });
  const setNet = v => { v = Math.max(50, Math.min(150, +v || 100)); $("#nScale").value = $("#nScaleN").value = v;
    if (v === 100) delete c.network; else c.network = {limit_scale_pct:v, scope:$("#nScope").value}; mark(); };
  $("#nScale").oninput = e => setNet(e.target.value); $("#nScaleN").onchange = e => setNet(e.target.value); $("#nScope").onchange = () => setNet($("#nScale").value);
  $("#preset").onchange = e => { if (e.target.value){ st.cfg = structuredClone(R.presets[e.target.value]); SS.render(); } };
  $("#sName").oninput = e => c.name = e.target.value;
  $("#sPrice").onchange = e => { c.price = e.target.value; $("#sPriceN").textContent = R.prices[c.price]; };
  $("#sObj").onchange = e => c.objective = e.target.value;
  $("#sMode").onchange = e => { if (e.target.value === "standard"){ delete c.mode; delete c.energy_allowance_kwh; $("#eaRow").hidden = true; }
    else { c.mode = e.target.value; c.energy_allowance_kwh = +$("#sEA").value; $("#eaRow").hidden = false; } };
  $("#sEA").onchange = e => { c.energy_allowance_kwh = Math.max(0, Math.min(500, +e.target.value || 0)); };
  $("#s13Preset").onclick = async () => { const d = await SS.api("/api/stage13/demo"); st.cfg = structuredClone(d.config); SS.render(); };
  $("#runSim").onclick = async () => {
    $("#runSim").disabled = true; $("#simStat").innerHTML = `<span class="spinner"></span> validating and running the backend optimiser…`;
    try { const o = await SS.run(structuredClone(c)); SS.setActive(o.run_id); st.justRan = true; $("#simStat").innerHTML = `<span class="ok">complete</span> · run <code>${o.run_id}</code>`; SS.renderHeader(); studioOut(o, true); }
    catch(e){ $("#simStat").innerHTML = `<span class="bad">Rejected by the backend: ${esc(e.message)}</span>`; }
    finally { $("#runSim").disabled = false; } };
  if (r) studioOut(r, false);
};
async function studioOut(o, fresh){
  const box = $("#simOut"); if (!box) return; const e = o.energy, n = o.network, q = o.economics.perspectives;
  const viol = o.solve.min_violation_kwh || 0;
  box.innerHTML = `<div class="panel"><h3>Run <code>${esc(o.run_id)}</code> ${fresh ? `<span class="badge g">just run</span>` : `<span class="badge n">active run</span>`}
      <span class="r small"><a href="/api/runs/${o.run_id}/download/scenario_report">Scenario report</a> · <a href="/api/runs/${o.run_id}/download/json">JSON</a> · <a href="/api/runs/${o.run_id}/download/csv">CSV</a></span></h3>
    <div class="small muted">${esc(o.config.name)} · ${esc(o.config.price)} · ${esc(o.objective_text)} · completed ${esc(o.completed_at || "")} · ${fmt(o.runtime_s,2)} s · players ${o.players.join(", ") || "none"}</div>
    ${viol > 1e-3 ? `<div class="note bad mt"><b>Network limits could not be fully met.</b> The LP's first stage minimises network violation; with this configuration the smallest achievable
      violation is <b>${fmt(viol,1)} kWh</b> (${n.overloaded.join(", ")}). Constraints were not relaxed silently: the excess is reported as overload.</div>` : `<div class="note good mt">Every modelled network limit is met in this run. ${o.verification.n_checks} hard service-constraint checks passed.</div>`}
    ${o.plan ? `<div class="note ${o.plan.status === "FEASIBLE" ? "good" : "bad"} mt"><b>Plan status: ${esc(o.plan.status)}</b> (${esc(o.plan.mode === "feasibility_first" ? "feasibility-first" : "standard")} mode) —
      ${o.plan.checks.filter(x => x.passed).length}/${o.plan.checks.length} hard checks pass; ${esc(o.plan.energy_accounting.label)}, net ${sgn(o.plan.energy_accounting.net_daily_change_kwh, 2)} kWh.
      ${o.plan.status === "FEASIBLE" ? "" : `${esc(o.plan.diagnostic.label)}.`} <a href="#customer/plan">Checklist and accounting</a></div>` : ""}
    <div id="simSteps" class="mt">${SS.planner.stepsHtml(o, false)}</div></div>
  <div class="metrics mt">
    ${SS.metric({l:"Evening peak (SS-1)", b:e.evening_peak_unmanaged_kw, a:e.evening_peak_optimised_kw, unit:"kW"})}
    ${SS.metric({l:"Whole-day peak", b:e.day_peak_unmanaged_kw, a:e.day_peak_optimised_kw, unit:"kW", cls:e.day_peak_optimised_kw > e.day_peak_unmanaged_kw + .5 ? "alarm" : ""})}
    ${SS.metric({l:"Shifted / net", b:`${fmt(e.shifted_kwh)} / ${sgn(e.net_daily_change_kwh,1)} kWh`, cls:e.net_daily_change_kwh > .5 ? "flag" : ""})}
    ${SS.metric({l:"Removed 18–23 / added 09–17", b:`${fmt(e.evening_energy_removed_kwh)} / ${fmt(e.afternoon_energy_added_kwh)} kWh`})}
    ${SS.metric({l:"Procurement reduction", b:rs(o.economics.modelled_procurement_cost_reduction_rs) + "/day", note:"modelled; not trading profit"})}
    ${SS.metric({l:"Society / DISCOM (upper bounds)", b:`${rs(q.society_resource_upper_bound_rs_day_eq)} / ${rs(q.discom_position_upper_bound_rs_day_eq)}`, cls:q.society_resource_upper_bound_rs_day_eq < 0 ? "alarm" : "good"})}
    ${SS.metric({l:"Overload energy", b:fmt(n.total_overload_kwh,1) + " kWh", note:n.overloaded.join(", ") || "none", cls:n.overloaded.length ? "alarm" : "good"})}
  </div>
  <div class="panel mt"><h3>New load curve</h3><div class="chart"><canvas id="sChart"></canvas></div>
    <p class="small">Next: <button class="ghost" onclick="SS.go('sim','prices')">price & load explorer</button> · <button class="ghost" onclick="SS.go('sim','market')">market & financial value</button> ·
      <button class="ghost" onclick="SS.go('sim','reliability')">grid reliability</button> · <button class="ghost" onclick="SS.go('sim','city')">city map</button> · <button class="ghost" onclick="SS.go('plan','compare')">compare runs</button></p></div>
  <div class="panel mt tint"><h3>Ask Meena about this run <span class="badge n">explanation only</span></h3>
    <div class="presets" id="meQ"></div><div id="meA" class="mt small"></div></div>
  <div class="panel mt"><h3>Run history</h3><div class="scroll"><table><tr><th>Run</th><th>Scenario</th><th>Price</th><th>Objective</th><th>Shifted kWh</th><th>Procurement ₹</th><th>Overload kWh</th><th></th></tr>
    ${Object.values(st.runs).map(x => `<tr class="${x.run_id === o.run_id ? "sel" : ""}"><td><code>${x.run_id}</code></td><td class="l">${esc(x.config.name)}</td><td>${x.config.price}</td><td>${x.config.objective}</td>
      <td>${fmt(x.energy.shifted_kwh)}</td><td>${fmt(x.economics.modelled_procurement_cost_reduction_rs)}</td><td>${fmt(x.network.total_overload_kwh,1)}</td>
      <td>${x.run_id === o.run_id ? "active" : `<button class="ghost" data-act="${x.run_id}">make active</button>`}</td></tr>`).join("")}</table></div></div>`;
  const oo = SS.lineOpts("kW"); oo.plugins.ssBands = {bands:SS.windowBands([{from:36,to:68,kind:"day",label:"daytime"},{from:72,to:92,kind:"evening",label:"evening"}])};
  SS.chart("sChart", {type:"line", data:{labels:SS.HH, datasets:[{label:"Unmanaged", data:o.series.site_import_unmanaged_kw, borderColor:C.base, borderDash:[5,4], pointRadius:0, borderWidth:1.6},
    {label:"Optimised", data:o.series.site_import_optimised_kw, borderColor:C.opt, pointRadius:0, borderWidth:2.2},
    {label:"SS-1 limit", data:Array(96).fill(n.assets["SS-1"].limit_kw), borderColor:C.lim, borderDash:[2,3], pointRadius:0, borderWidth:1}]}, options:oo});
  $$("button[data-act]", box).forEach(b => b.onclick = () => { SS.setActive(b.dataset.act); SS.render(); });
  const F = await get("/api/formulation");
  $("#meQ").innerHTML = Object.entries(F.questions).map(([k, v]) => `<button class="btn" data-q="${k}">${esc(v)}</button>`).join("");
  $$("#meQ button").forEach(b => b.onclick = async () => { const a = await get(`/api/explain?run=${o.run_id}&q=${b.dataset.q}`);
    $("#meA").innerHTML = `<b>${esc(a.question)}</b><ul class="tight">${a.answer.map(x => `<li>${esc(x)}</li>`).join("")}</ul><div class="tiny faint">${esc(a.label)}</div>`; });
}

/* ================================================================== MARKET & FINANCIAL VALUE */
SS.pages["sim-market"] = async el => {
  const r = run(); if (!r) return; loading(el);
  const [M, I] = await Promise.all([get(`/api/market?run=${r.run_id}`), get(`/api/impact?dataset=fullsite&run=${r.run_id}`)]);
  const ec = r.economics, q = ec.perspectives, T = M.totals, X = M.exposure;
  const hhBills = typeof r.customers.household_bills === "string" ? 0 : r.customers.household_bills.ASSUMED_base.total_change_rs;
  const facBills = Object.values(r.customers.facility_bills).reduce((a, v) => a + v.change_rs, 0);
  const row = (l, v, cls="", chip="") => `<tr><td class="l">${l} ${chip}</td><td class="${cls}">${v}</td></tr>`;
  el.innerHTML = `${banner()}${runLine(r)}
  <div class="grid g2">
    <div class="panel accent"><h3>A · Procurement economics (₹ per reference day)</h3><table class="bridge">
      ${row("Baseline grid purchase cost", rs(T.unmanaged))}${row("Optimised grid purchase cost", rs(T.optimised))}
      ${row("<b>Gross procurement-cost reduction</b>", `<b>${rs(T.reduction)}</b>`, "ok")}
      ${row("BESS charging cost (in the optimised cost)", rs(T.bess_charge_cost))}${row("BESS discharge value (in the optimised cost)", rs(T.bess_discharge_value))}
      ${row("Battery throughput wear", "−" + rs(T.bess_wear))}${row("Residential flexibility programme cost", "−" + rs(ec.residential_programme_rs_day_eq), "", ev("SYNTHETIC_ASSUMED"))}
      ${row("BESS annualised cost (wear included; not deducted twice)", "−" + rs(ec.bess_annualised_rs_day_eq), "", ev("SYNTHETIC_ASSUMED"))}
      ${row("Facility programme costs", "NOT COMPUTED", "warn")}${row("Customer incentives", "NOT MODELLED", "warn")}
      ${row("Software / hardware costs", "NOT COMPUTED", "warn")}${row("Other operating costs", "NOT COMPUTED", "warn")}
      ${row("<b>Net economic result (society, upper bound)</b>", `<b>${rs(q.society_resource_upper_bound_rs_day_eq)}</b>`, q.society_resource_upper_bound_rs_day_eq < 0 ? "bad" : "ok")}</table></div>
    <div class="panel"><h3>Three separate views</h3><table><tr><th>View</th><th>₹/day</th><th>What it counts</th></tr>
      <tr><td>DISCOM financial impact</td><td class="${q.discom_position_upper_bound_rs_day_eq < 0 ? "bad" : "ok"}">${rs(q.discom_position_upper_bound_rs_day_eq)}</td><td class="l small">society result + retail bill changes (lost revenue when customers pay less); upper bound</td></tr>
      <tr><td>Customer bill impact</td><td>${rs(hhBills + facBills)}</td><td class="l small">households ${rs(hhBills)} + facilities ${rs(facBills)} (− = customers pay less); a transfer, not a resource saving</td></tr>
      <tr><td>Society / resource cost</td><td class="${q.society_resource_upper_bound_rs_day_eq < 0 ? "bad" : "ok"}">${rs(q.society_resource_upper_bound_rs_day_eq)}</td><td class="l small">procurement reduction − programme costs − BESS annualised cost; transfers excluded</td></tr></table>
      <p class="small muted">${esc(ec.wording)}. Bill transfers are never added to resource savings.</p></div>
  </div>
  <div class="grid g2 mt">
    <div class="panel"><h3>B · Market price exposure and procurement optimisation</h3>
      <div class="kv"><div>Average purchase price (cost ÷ energy)</div><div>₹${fmt(X.avg_purchase_price[0],2)} → <b>₹${fmt(X.avg_purchase_price[1],2)}</b>/kWh</div>
        <div>Share of energy bought in the 6 most expensive hours (${X.top6_hours.map(h => String(h).padStart(2,"0")).join(", ")})</div><div>${fmt(X.energy_share_top6[0]*100,1)} → <b>${fmt(X.energy_share_top6[1]*100,1)} %</b></div>
        <div>Share of cost in those hours</div><div>${fmt(X.cost_share_top6[0]*100,1)} → <b>${fmt(X.cost_share_top6[1]*100,1)} %</b></div>
        <div>Value of energy removed from higher-price blocks</div><div>${rs(T.removed_value)}</div><div>Cost of energy added in lower-price blocks</div><div>${rs(T.added_cost)}</div></div>
      <p class="small muted">${esc(M.label)}. Source ${esc(M.source)}.</p></div>
    <div class="panel"><h3>What is and is not a trading result</h3><table><tr><th>Category</th><th>Modelled?</th><th>How</th></tr>
      ${M.trading.map(t => `<tr><td class="l">${esc(t.category)}</td><td class="${t.modelled === true ? "ok" : t.modelled === "partly" ? "warn" : "bad"}">${t.modelled === true ? "yes" : t.modelled === "partly" ? "partly" : "no"}</td><td class="l small">${esc(t.how)}</td></tr>`).join("")}</table>
      <details class="mt"><summary class="small">What would be needed to calculate actual market-trading profit</summary><ul class="tight small" id="tNeeds"></ul></details></div>
  </div>
  <div class="panel mt"><h3>C · Portfolio comparison — least-cost feasible portfolio, same network, day, price, objective and PV</h3>
    <p class="small">A unmanaged · B demand flexibility only · C BESS only · D flexibility + BESS — four separate joint optimisations derived from the active configuration. Reinforcement: NOT COMPUTED.</p>
    <button class="primary" id="pfRun">Run portfolio comparison</button> <span class="small" id="pfStat"></span><div id="pfOut"></div></div>`;
  get("/api/formulation").then(F => { const u = $("#tNeeds"); if (u) u.innerHTML = F.trading_needs.map(x => `<li>${esc(x)}</li>`).join(""); });
  $("#pfRun").onclick = async () => { $("#pfStat").innerHTML = `<span class="spinner"></span> four backend runs…`;
    try { const s = await SS.api("/api/strategies", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(r.config)});
      const S = s.strategies, map = [["A · Unmanaged","REF"],["B · Flexibility only","A"],["C · BESS only","B"],["D · Flexibility + BESS","C"]];
      const R2 = (l, f, cls) => `<tr><td class="l">${l}</td>${map.map(([, k]) => `<td class="${cls ? cls(S[k]) : ""}">${f(S[k])}</td>`).join("")}<td class="warn">NOT COMPUTED</td></tr>`;
      const lc = s.least_cost_feasible, lab = Object.fromEntries(map.map(([l, k]) => [k, l]));
      $("#pfOut").innerHTML = `<div class="scroll mt"><table><tr><th>Measure</th>${map.map(([l, k]) => `<th class="${lc.code === k ? "sunt" : ""}">${l}${lc.code === k ? " ★" : ""}</th>`).join("")}<th>Reinforcement</th></tr>
        ${R2("Run", x => `<code>${x.run_id}</code>`)}
        ${R2("Procurement cost ₹/day", x => rs(x.economics.procurement_cost_optimised_rs))}
        ${R2("Procurement reduction ₹/day", x => rs(x.summary.modelled_procurement_cost_reduction_rs))}
        ${R2("Evening peak kW", x => fmt(x.energy.evening_peak_optimised_kw))}${R2("Whole-day peak kW", x => fmt(x.energy.day_peak_optimised_kw), x => x.energy.day_peak_optimised_kw > S.REF.energy.day_peak_optimised_kw + .5 ? "bad" : "")}
        ${R2("Daytime rebound kW", x => fmt(x.energy.daytime_peak_optimised_kw))}${R2("Evening energy removed kWh", x => fmt(x.summary.evening_removed_kwh))}
        ${R2("BESS throughput (discharge) kWh", x => fmt(x.bess.discharge_kwh))}${R2("Battery wear ₹/day", x => rs(x.bess.wear_rs))}
        ${R2("Homes worse / better off (ToD)", x => typeof x.customers === "string" ? "no change" : `${x.customers.ASSUMED_base.worse_off} / ${x.customers.ASSUMED_base.better_off}`)}
        ${R2("Network overload kWh", x => fmt(x.network.total_overload_kwh,1), x => x.network_feasible ? "ok" : "bad")}
        ${R2("Hospital restoration via TIE-12 (plan)", x => x.restoration_tie12_hospital_first ? "feasible" : "NOT feasible", x => x.restoration_tie12_hospital_first ? "ok" : "bad")}
        ${R2("Programme + BESS annualised ₹/day", x => rs(x.economics.residential_programme_rs_day_eq + x.economics.bess_annualised_rs_day_eq))}
        ${R2("Society (upper bound) ₹/day", x => rs(x.perspectives.society_resource_upper_bound_rs_day_eq), x => x.perspectives.society_resource_upper_bound_rs_day_eq < 0 ? "bad" : "ok")}</table></div>
        <div class="note ${lc.code ? "good" : "warn"} mt">${lc.code ? `<b>Least-cost feasible on this reference day: ${esc(lab[lc.code])}</b> — ${esc(lc.rule)}.` : esc(lc.note)} ${esc(s.reinforcement.reason)}
          Batteries are not assumed unnecessary, and flexibility is not assumed always beneficial.</div>`;
      $("#pfStat").textContent = ""; } catch(e){ $("#pfStat").textContent = "error: " + e.message; } };
};

/* ================================================================== GRID RELIABILITY & OPERATIONS */
SS.pages["sim-reliability"] = async el => {
  const r = run(); if (!r) return; loading(el);
  const G = await get(`/api/reliability?run=${r.run_id}`), A = G.assets;
  const tx = Object.entries(A).filter(([, v]) => /dt|facility_transformer|resource_transformer|ht_connection/.test(v.type));
  const fd = Object.entries(A).filter(([, v]) => /feeder/.test(v.type));
  const minHead = Object.entries(A).reduce((m, [k, v]) => v.headroom_kw[1] < m[1] ? [k, v.headroom_kw[1]] : m, ["", Infinity]);
  const sumO = i => Object.values(A).reduce((a, v) => a + v.overload_kwh[i], 0), sumB = i => Object.values(A).reduce((a, v) => a + v.overload_blocks[i], 0),
        sumX = i => Object.values(A).reduce((a, v) => a + (v.exceed_blocks ? v.exceed_blocks[i] : v.overload_blocks[i]), 0);
  const maxL = (rows, i) => rows.reduce((m, [k, v]) => (i ? v.loading_pct : v.base_loading_pct) > m[1] ? [k, i ? v.loading_pct : v.base_loading_pct] : m, ["", 0]);
  const tie = G.tie_transfer["DT-H1 only (hospital first)"];
  el.innerHTML = `${banner()}${runLine(r)}
  <div class="metrics mb">
    ${SS.metric({l:"Primary substation SS-1 loading", b:A["SS-1"].base_loading_pct, a:A["SS-1"].loading_pct, unit:"%", d:1})}
    ${SS.metric({l:`Highest feeder loading (${maxL(fd,1)[0]})`, b:maxL(fd,0)[1], a:maxL(fd,1)[1], unit:"%", d:1, cls:maxL(fd,1)[1] > 100.0001 ? "alarm" : maxL(fd,1)[1] >= 99.9 ? "flag" : ""})}
    ${SS.metric({l:`Highest transformer loading (${maxL(tx,1)[0]})`, b:maxL(tx,0)[1], a:maxL(tx,1)[1], unit:"%", d:1, cls:maxL(tx,1)[1] > 100.0001 ? "alarm" : maxL(tx,1)[1] >= 90 ? "flag" : ""})}
    ${SS.metric({l:"Smallest headroom (plan)", b:fmt(minHead[1]) + " kW", note:minHead[0], cls:minHead[1] < 0 ? "alarm" : ""})}
    ${SS.metric({l:"Overload energy (all assets)", b:sumO(0), a:sumO(1), unit:"kWh", d:1, cls:sumO(1) > .01 ? "alarm" : "good"})}
    ${SS.metric({l:"Overloaded 15-min intervals", b:sumX(0), a:sumX(1), note:`asset-blocks above the limit (tolerance 0.001 kW); at or above the limit, including binding blocks: ${sumB(0)} → ${sumB(1)}`})}
    ${SS.metric({l:"Energy not served (normal operation)", b:"0 kWh", note:"by construction — see note", evd:ev("NOT_MODELLED", "no load shedding in the planning model")})}
    ${SS.metric({l:"Hospital restoration via TIE-12", b:`${tie.unmanaged.feasible ? "feasible" : "NOT feasible"} → ${tie.optimised.feasible ? "feasible" : "NOT feasible"}`, cls:tie.optimised.feasible ? "good" : "alarm",
      note:tie.optimised.feasible ? "" : `healthy PF-1 exceeded by ${fmt(tie.optimised.max_excess_kw.healthy_feeder,1)} kW in the plan`})}
  </div>
  <div class="note warn mb">${esc(G.restoration_note)} ${esc(G.energy_not_served.status)}.</div>
  <div class="grid g2">
    <div class="panel"><h3>1 · Network loading heat map (max per hour) <span class="r toggle" id="rhT"><button data-k="unmanaged">Unmanaged</button><button data-k="optimised" class="on">Optimised</button></span></h3>
      <div class="scroll"><div class="heat" id="rHeat"></div></div><p class="small muted">Click an asset to show it on the city map.</p></div>
    <div class="panel"><h3>5 · Overload interval timeline</h3>${Object.keys(G.overload_timeline).length ? `<div class="scroll"><div class="tl" id="rTL"></div></div>
      <div class="heatkey"><span><i style="background:rgba(50,121,184,.6)"></i>unmanaged ≥ 100 %</span><span><i style="background:${C.red}"></i>optimised ≥ 100 % (at the limit counts; see overload energy for any excess)</span></div>` : `<p class="ok">No asset reaches its limit in either case.</p>`}</div>
  </div>
  <div class="grid g2 mt">
    <div class="panel"><h3>2 · Transformer loading before / after</h3><div class="chart"><canvas id="rTx"></canvas></div></div>
    <div class="panel"><h3>3 · Feeder and substation loading before / after</h3><div class="chart short"><canvas id="rFd"></canvas></div>
      <h3 class="mt">4 · Peak demand comparison (SS-1)</h3><div class="chart short"><canvas id="rPk"></canvas></div></div>
  </div>
  <div class="grid g2 mt">
    <div class="panel"><h3>7 · Critical (protected) versus flexible facility load</h3><div class="chart"><canvas id="rCr"></canvas></div>
      <p class="small muted">Protected loads (hospital critical, process-critical, lighting) are fixed by constraint in normal operation; only the remainder is flexible.</p></div>
    <div class="panel"><h3>Restoration feasibility on this run's flows (Stage 11E TIE-12 check)</h3><table><tr><th>Transfer</th><th>Unmanaged</th><th>Optimised</th><th>Binding limit (plan)</th></tr>
      ${Object.entries(G.tie_transfer).map(([k, v]) => `<tr><td class="l">${esc(k)}</td><td class="${v.unmanaged.feasible ? "ok" : "bad"}">${v.unmanaged.feasible ? "feasible" : "NOT feasible"}</td>
        <td class="${v.optimised.feasible ? "ok" : "bad"}">${v.optimised.feasible ? "feasible" : "NOT feasible"}</td><td class="l small">${Object.entries(v.optimised.max_excess_kw || {}).filter(([, x]) => x > 1e-6).map(([a, x]) => `${a} +${fmt(x,1)} kW`).join(", ") || "—"}</td></tr>`).join("")}</table>
      <p class="small"><b>BESS:</b> ${esc(G.bess.utility)} ${esc(G.bess.hospital)}</p>
      <p class="small"><b>Not modelled:</b> ${G.not_modelled.join(", ")}.</p></div>
  </div>
  <div class="panel mt"><h3>6 · Energy not served — recorded Stage 11B fault scenarios ${ev("MODELLED_FROM_REAL_INPUTS")} <span class="badge s">recorded, not re-run</span></h3>
    <div class="chart short"><canvas id="rEns"></canvas></div>
    <div class="scroll"><table><tr><th>Scenario</th><th>Method</th><th>Customers interrupted</th><th>Customer-hours</th><th>SAIDI min</th><th>ENS kWh</th><th>Critical availability</th></tr>
      ${G.recorded_faults.map(f => `<tr><td class="l">${esc(f.id)} · ${esc(f.title)}</td><td>${esc(f.method)}</td><td>${f.customers_interrupted}</td><td>${fmt(f.customer_hours,1)}</td><td>${fmt(f.saidi_min,2)}</td><td>${fmt(f.ens_kwh,1)}</td>
        <td>${Object.entries(f.critical).map(([k, v]) => `${k} ${v === null || v === undefined ? "—" : fmt(v * 100,0) + " %"}`).join(", ") || "—"}</td></tr>`).join("")}</table></div>
    <p class="small muted">${esc(G.recorded_note)} Generated ${esc(G.recorded_faults[0].generated)} at commit ${esc(G.recorded_faults[0].commit)}.</p></div>`;
  const ids = Object.entries(A).sort((a, b) => b[1].loading_pct - a[1].loading_pct).map(([k]) => k);
  const drawHeat = mode => { const hm = $("#rHeat"); hm.style.gridTemplateColumns = `90px repeat(24, minmax(18px,1fr))`;
    hm.innerHTML = `<div></div>` + Array.from({length:24}, (_, i) => `<div class="hl">${i % 3 === 0 ? String(i).padStart(2,"0") : ""}</div>`).join("") +
      ids.map(k => { const s = r.series.asset_kw[k]; return `<div class="rl" data-go="${k}">${k}</div>` + Array.from({length:24}, (_, i) => { const p = Math.max(...s[mode].slice(i*4, i*4+4)) / s.limit_kw * 100;
        return `<div class="c" data-go="${k}" title="${k} ${String(i).padStart(2,"0")}:00 ${fmt(p,1)} %" style="background:${SS.pctColor(p)}"></div>`; }).join(""); }).join("");
    $$("[data-go]", hm).forEach(x => x.onclick = () => { st.sel = x.dataset.go; SS.go("sim", "city"); }); };
  drawHeat("optimised"); $$("#rhT button", el).forEach(b => b.onclick = () => { $$("#rhT button", el).forEach(x => x.classList.toggle("on", x === b)); drawHeat(b.dataset.k); });
  const tl = $("#rTL"); if (tl){ tl.style.gridTemplateColumns = `90px repeat(96, minmax(4px,1fr))`;
    tl.innerHTML = Object.entries(G.overload_timeline).map(([k, v]) => `<div class="rl" data-go="${k}">${k} unm.</div>` + v.unmanaged.map(x => `<div class="c" style="background:${x ? "rgba(50,121,184,.6)" : "#EEF4EF"}"></div>`).join("")
      + `<div class="rl" data-go="${k}">${k} opt.</div>` + v.optimised.map(x => `<div class="c" style="background:${x ? C.red : "#EEF4EF"}"></div>`).join("")).join("")
      + `<div></div>` + Array.from({length:96}, (_, i) => `<div class="hl">${i % 12 === 0 ? String(i / 4).padStart(2,"0") : ""}</div>`).join("");
    $$("[data-go]", tl).forEach(x => x.onclick = () => { st.sel = x.dataset.go; SS.go("sim", "city"); }); }
  const bar2 = (id, rows) => SS.chart(id, {type:"bar", data:{labels:rows.map(([k]) => k), datasets:[{label:"Unmanaged peak %", data:rows.map(([, v]) => v.base_loading_pct), backgroundColor:"rgba(50,121,184,.55)"},
    {label:"Optimised peak %", data:rows.map(([, v]) => v.loading_pct), backgroundColor:rows.map(([, v]) => statusCol(v.loading_pct))},
    {type:"line", label:"Limit 100 %", data:rows.map(() => 100), borderColor:C.red, borderDash:[3,3], pointRadius:0}]},
    options:{maintainAspectRatio:false, plugins:{legend:{position:"bottom"}}, scales:{x:{grid:{display:false}}, y:{title:{display:true, text:"% of limit"}, grid:{color:C.grid}}}}});
  bar2("rTx", tx); bar2("rFd", [["SS-1", A["SS-1"]], ...fd]);
  const e = r.energy;
  SS.chart("rPk", {type:"bar", data:{labels:["Evening peak","Whole-day peak","Daytime peak"], datasets:[{label:"Unmanaged kW", data:[e.evening_peak_unmanaged_kw, e.day_peak_unmanaged_kw, e.daytime_peak_unmanaged_kw], backgroundColor:"rgba(50,121,184,.55)"},
    {label:"Optimised kW", data:[e.evening_peak_optimised_kw, e.day_peak_optimised_kw, e.daytime_peak_optimised_kw], backgroundColor:C.green}]},
    options:{maintainAspectRatio:false, plugins:{legend:{position:"bottom"}}, scales:{x:{grid:{display:false}}, y:{grid:{color:C.grid}}}}});
  const cr = Object.entries(G.critical);
  SS.chart("rCr", {type:"bar", data:{labels:cr.flatMap(([k]) => [`${k} unm.`, `${k} opt.`]), datasets:[
    {label:"Protected / fixed peak kW", data:cr.flatMap(([, v]) => [v.protected_peak_kw, v.protected_peak_kw]), backgroundColor:"#5B6B78", stack:"s"},
    {label:"Flexible / other peak kW", data:cr.flatMap(([, v]) => [Math.max(0, v.total_peak_kw[0] - v.protected_peak_kw), Math.max(0, v.total_peak_kw[1] - v.protected_peak_kw)]), backgroundColor:cr.flatMap(() => ["rgba(50,121,184,.5)", "rgba(35,132,91,.7)"]), stack:"s"}]},
    options:{maintainAspectRatio:false, plugins:{legend:{position:"bottom"}}, scales:{x:{stacked:true, grid:{display:false}, ticks:{autoSkip:false, maxRotation:45}}, y:{stacked:true, title:{display:true, text:"kW (peak at facility transformer)"}, grid:{color:C.grid}}}}});
  const fs = G.recorded_faults, sc = [...new Set(fs.map(f => f.id))];
  SS.chart("rEns", {type:"bar", data:{labels:sc, datasets:["unmanaged","multi_sector"].map((m, i) => ({label:m === "unmanaged" ? "Unmanaged" : "Multi-sector (Stage 11B)", data:sc.map(s => (fs.find(f => f.id === s && f.method === m) || {}).ens_kwh),
    backgroundColor:i ? C.green : "rgba(50,121,184,.55)"}))}, options:{maintainAspectRatio:false, plugins:{legend:{position:"bottom"}}, scales:{x:{grid:{display:false}}, y:{title:{display:true, text:"ENS kWh"}, grid:{color:C.grid}}}}});
};
})();
