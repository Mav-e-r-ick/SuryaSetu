/* SuryaSetu · Surya Nagar 300 (hypothetical network, Surya300 data foundation).
   Every Surya300 screen reads /api/s300/* with the SAME run ID (S3.run.run_id): site -> transformer bank -> feeder ->
   substation -> DISCOM -> SLDC -> stakeholder accounts. The network selector in the header switches between this
   network (default) and the earlier demonstration networks, whose pages are kept unchanged.
   Nothing here is live: identities, geography and relationships are HYPOTHETICAL, profiles SYNTHETIC, delivery
   SIMULATED, and verified flexibility is "not available" (shown as —, never 0). */
"use strict";
(() => {
const {$, $$, fmt, sgn, rs, esc} = SS;
const S3 = SS.S3 = {run:null, status:null, pending:null, prev:null, cache:{}, sel:{date:"2026-03-28", home:"SITE-001", com:"SITE-281",
  bank:"BANK-001", feeder:"FDR-001", node:"GRID-001", block:76, cat:"all", q:"", plan:{site:"SITE-001", mode:"replay", date:"2026-03-28", policy:"balanced"},
  layers:{sub:true, feeders:true, banks:true, Home:true, Mall:true, Office:true, Fertiliser:true, solar:true, links:true}, colour:"coordinated"}};
const DS = "surya300";
const on = () => SS.state.ds === DS;
const kw = (x, d) => x === null || x === undefined ? "—" : `${fmt(x, d === undefined ? (Math.abs(x) < 10 ? 2 : Math.abs(x) < 1000 ? 1 : 0) : d)} kW`;
const kwh = (x, d) => x === null || x === undefined ? "—" : `${fmt(x, d === undefined ? (Math.abs(x) < 10 ? 2 : Math.abs(x) < 1000 ? 1 : 0) : d)} kWh`;
const mwh = x => x === null || x === undefined ? "—" : `${fmt(x / 1000, 2)} MWh`;
const pct = (x, d = 1) => x === null || x === undefined ? "—" : `${fmt(100 * x, d)} %`;
const money = x => x === null || x === undefined ? "—" : `<span class="${x < 0 ? "bad" : ""}">${rs(x)}</span>`;
const CAT = {Home:"#2E7DB7", Mall:"#E58A2B", Office:"#2A9D9F", Fertiliser:"#8067B2"};
const CATN = {Home:"Residential home", Mall:"Shopping mall", Office:"Office building", Fertiliser:"Ammonia–urea fertiliser facility"};
const HH = SS.HH;
const spin = (el, t) => { el.innerHTML = `<div class="note"><span class="spinner"></span> ${t || "loading Surya Nagar 300…"}</div>`; };
const fail = (el, e) => { el.innerHTML = `<div class="note bad"><b>Surya300 data could not be shown.</b> ${esc(e.message || e)}<div class="small mt">The product does not fall back to legacy numbers. Check <a href="#ev/data">Verification &amp; Evidence › Data source</a>.</div></div>`; };
const bands = () => ({bands:SS.windowBands([{from:40, to:64, kind:"solar", label:"10:00–16:00 lower tariff"}, {from:68, to:88, kind:"evening", label:"17:00–22:00 peak tariff"}])});
const line = (sets, yT, extra) => ({type:"line", data:{labels:HH, datasets:sets.map(s => Object.assign({pointRadius:0, borderWidth:2, tension:.15, fill:false}, s))},
  options:SS.lineOpts(yT, Object.assign({plugins:{legend:{position:"bottom"}, ssBands:bands()}}, extra || {}))});
const tagS = (cls, t) => `<span class="ev ${cls}">${t}</span>`;
const TAG = {hyp:tagS("syn", "HYPOTHETICAL NETWORK"), syn:tagS("syn", "SYNTHETIC PROFILE"), mod:tagS("mod", "MODELLED"), asm:tagS("scn", "ASSUMED"),
  sim:tagS("sim", "SIMULATED EXECUTION"), na:tagS("nm", "VERIFIED: NOT AVAILABLE"), stored:tagS("ben", "STORED RESULT"), live:tagS("mod", "LIVE EXECUTION")};
const dateSel = (id, val) => `<select id="${id}">${(S3.status.dates || []).map(d => `<option ${d === val ? "selected" : ""}>${d}</option>`).join("")}</select>`;

/* ------------------------------------------------------------------ data access (one run for every screen) */
// Role scoping follows the portal: Consumer pages act as their own site, DISCOM and SLDC pages as those roles.
S3.role = () => { const a = SS.state.area; return a === "customer" ? `&role=consumer&as_site=${encodeURIComponent(S3.sel.cur || "")}` : a === "ops" ? "&role=discom" : a === "sldc" ? "&role=sldc" : ""; };
S3.get = (p, rid) => SS.api(`/api/s300/${p}${p.includes("?") ? "&" : "?"}run=${encodeURIComponent(rid || (S3.run && S3.run.run_id) || "")}${S3.role()}`);
S3.loadRun = async force => {
  if (S3.run && !force) return S3.run;
  if (!S3.pending) S3.pending = SS.api("/api/s300/run").then(r => (S3.run = r)).finally(() => { S3.pending = null; });
  return S3.pending;
};
S3.chain = Promise.resolve();
S3.setRun = params => { // serialised: a later change never loses to an earlier response
  const job = S3.chain.then(() => SS.api("/api/s300/run", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(params)}));
  S3.chain = job.catch(() => {});
  return job.then(r => { S3.prev = S3.run; S3.run = r; S3.cache = {}; SS.renderHeader(); return r; });
};
S3.c = async (key, p) => { if (!S3.cache[key]) S3.cache[key] = S3.get(p); try { return await S3.cache[key]; } catch(e){ delete S3.cache[key]; throw e; } };
// one live page at a time: hidden sections are emptied so element and chart IDs never collide between pages
const solo = el => $$("section.page").forEach(s => { if (s !== el && s.innerHTML) { s.innerHTML = ""; } });
const P = fn => async el => { solo(el); const box = document.createElement("div"); el.innerHTML = ""; el.appendChild(box); if (!S3.run) spin(box);
  try { if (S3.status && !S3.status.available) throw new Error(S3.status.error); await S3.loadRun(); SS.renderHeader(); await fn(box, S3.run); } catch(e){ console.error(e); fail(box, e); } };

/* ------------------------------------------------------------------ navigation (brief, Part 14) */
const LEG = {nav:JSON.parse(JSON.stringify(SS.NAV))};
const NAV300 = {
  ops:[["overview","Overview"],["explorer","City & Grid Explorer"],["transformer","Transformer"],["feeder","Feeder"],["discom","DISCOM"],["sldc","SLDC"]],
  customer:[["home","Residential"],["commercial","Commercial"],["industrial","Industrial"],["sites","All 300 sites"],["tomorrow","Tomorrow's Energy Plan"]],
  sim:[["scenario","Scenario & safety net"]],
  plan:[["jobs","Flexible jobs & constraints"]],
  batch:[["run","Run Batch"]],
  impact:[["summary","Impact summary"],["stakeholders","Stakeholder accounts"]],
  re:[["solar","Solar & renewable use"],["sldc","SLDC flexibility view"]],
  ev:[["data","Data source & validation"],["forecast","Forecast benchmark"],["run","Run record & checks"],["limits","Assumptions & limitations"]]};
LEG.nav.batch = [["run","Run batch (facility models)"]];
const applyNav = () => { const src = on() ? NAV300 : LEG.nav; Object.keys(SS.NAV).forEach(k => delete SS.NAV[k]); Object.assign(SS.NAV, JSON.parse(JSON.stringify(src))); };
const legacyBatch = SS.pages["sim-batch"];
SS.pages["batch-run"] = el => on() ? batchPage(el) : legacyInto(legacyBatch, el);
// Legacy pages render into a fresh inner box: if the user switches network while a slow legacy page is still loading,
// its late result lands in a detached box and can never overwrite the Surya300 page (and vice versa via solo()).
const legacyInto = (fn, el) => { const box = document.createElement("div"); el.innerHTML = ""; el.appendChild(box); return fn(box); };
const wrap = (key, fn) => { const legacy = SS.pages[key]; SS.pages[key] = el => on() ? fn(el) : legacy ? legacyInto(legacy, el) : (el.innerHTML = `<div class="note">This page belongs to the Surya Nagar 300 network. Choose it in the header.</div>`); };

/* ------------------------------------------------------------------ header */
const RUN_AREAS = new Set(["start","live","econ","ops","customer","sldc","integ","sim","plan","batch","impact","re","ev"]);
const origHeader = SS.renderHeader;
SS.renderHeader = () => {
  const sel = $("#dsSel"); if (sel && SS.state.ds) sel.value = SS.state.ds;
  if (!on() || !RUN_AREAS.has(SS.state.area)){ origHeader(); const site = $(".top .site"); if (site) site.style.visibility = ""; return; } // the network selector always stays reachable
  const site = $(".top .site"); if (site) site.style.visibility = "";
  const chip = $("#dsChip"), bar = $("#ctxbar"), st = S3.status || {}, r = S3.run;
  if (!st.available){ chip.className = "status-chip"; chip.textContent = "Surya300 data unavailable"; bar.innerHTML = `<span class="bad">${esc(st.error || "checking the data package…")}</span>`; return; }
  const integ = st.integrity || {}; chip.className = "status-chip rec";
  chip.textContent = `SURYA300 · ${integ.state === "verified" ? "verified package" : integ.state === "mismatch" ? "CHECKSUM MISMATCH" : "checking package"}`;
  bar.innerHTML = `<span>Network <b>Surya Nagar 300</b> (hypothetical, 300 sites)</span><span>Data <b>${esc(st.run_id)}</b> v${esc(st.package_version)} · ${esc(st.period.start)} → ${esc(st.period.end)} IST</span>
    <span>Run <code>${r ? esc(r.run_id) : "…"}</code> ${r ? `<b>${esc(r.label)}</b>` : ""}</span><span>Delivery <b>simulated</b> · verified <b>not available</b></span>
    <button class="ghost" onclick="SS.go('sim','scenario')">change scenario</button>`;
};

/* ------------------------------------------------------------------ shared pieces */
function runBadge(r){ return `<div class="xbadge">Run <code>${esc(r.run_id)}</code> · ${esc(r.label)} · ${r.reference ? "reproduces the stored S300-28-balanced run" : "live execution"} · ${TAG.sim}</div>`; }
function propagation(prev, cur, nodes){
  if (!prev || prev.run_id === cur.run_id) return "";
  return `<div class="panel tint"><h3>Effect of the last change <span class="r small muted"><code>${esc(prev.run_id)}</code> → <code>${esc(cur.run_id)}</code></span></h3>
    <div class="chain">${nodes.map((n, i) => `${i ? '<span class="arr">→</span>' : ""}<div class="step"><div class="t">${esc(n.t)}</div><div class="v">${n.v}</div><div class="tiny muted">${esc(n.n || "")}</div></div>`).join("")}</div></div>`;
}
async function changeAndShow(el, params, scope){
  const prev = S3.run;
  const [pn] = await Promise.all([S3.get("network", prev.run_id)]);
  await S3.setRun(params);
  const cn = await S3.c("network", "network");
  const pick = (n, id) => n.nodes.find(x => x.node_id === id).run;
  const chain = scope.map(id => ({t:id, v:`${sgn(pick(cn, id).shifted_kwh - pick(pn, id).shifted_kwh, 1)} kWh`,
    n:`moved energy (28 d) · peak reduction ${sgn(pick(cn, id).peak_reduction_kw - pick(pn, id).peak_reduction_kw, 2)} kW`}));
  const [pf, cf] = await Promise.all([S3.get("finance", prev.run_id), S3.c("finance", "finance")]);
  chain.push({t:"DISCOM net (28 d)", v:`${rs(cf.discom_explained.net_cash_28_days, 0)}`, n:`was ${rs(pf.discom_explained.net_cash_28_days, 0)}`});
  chain.push({t:"SLDC value (28 d)", v:rs(cf.accounts.SLDC.avoided_value, 0), n:`was ${rs(pf.accounts.SLDC.avoided_value, 0)}`});
  S3.lastChange = {prev, cur:S3.run, chain};
}
const changeBox = () => S3.lastChange && S3.lastChange.cur.run_id === S3.run.run_id ? propagation(S3.lastChange.prev, S3.lastChange.cur, S3.lastChange.chain) : "";
function funnelRows(f){
  const mx = Math.max(...f.filter(s => s.kwh !== null).map(s => s.kwh), 1e-6);
  return `<table class="funnel"><tr><th>Stage</th><th class="n">kWh</th><th class="barc"></th></tr>${f.map(s => `<tr><td><b>${esc(s.stage)}</b></td>
    <td class="n">${s.kwh === null ? `<span class="muted">not available</span>` : fmt(s.kwh, 1)}</td><td class="barc">${s.kwh === null ? "" : `<i style="width:${100 * s.kwh / mx}%"></i>`}</td></tr>`).join("")}</table>
    <div class="tiny muted">Stages are never added together. Delivered and recovered energy are simulated; no independent execution evidence exists.</div>`;
}
const kvs = rows => `<div class="kv">${rows.map(([k, v]) => `<div class="muted">${k}</div><div><b>${v}</b></div>`).join("")}</div>`;
const sitePick = (id, list, val) => `<select id="${id}">${list.map(s => `<option value="${s.site_id}" ${s.site_id === val ? "selected" : ""}>${esc(s.site_id)} · ${esc(s.display)}${s.dc_kwp ? ` · ${fmt(s.dc_kwp, 1)} kWp` : ""}</option>`).join("")}</select>`;

/* ================================================================== OPERATIONS */
wrap("ops-overview", P(async (el, r) => {
  const [n, f, d, fc] = await Promise.all([S3.c("network", "network"), S3.c("finance", "finance"), S3.c("discom", "discom"), SS.api("/api/s300/finance/evaluate", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({scenario:"C", case:"base", demand_charge:"package", assumptions:{}, contract:{delivered_inr_kwh:3, customer_share:0.8}})})]);
  const fcD = fc.accounts.find(a => a.party === "DISCOM");
  const s = r.summary, grid = n.nodes.find(x => x.node_id === "GRID-001").run, st = S3.status;
  el.innerHTML = `<div class="pagehead"><h2>DISCOM operations · Surya Nagar 300</h2><p class="muted">300 hypothetical sites on one fictional distribution network: 280 homes, 10 malls, 9 offices and an integrated ammonia–urea fertiliser facility. Every figure below comes from run <code>${esc(r.run_id)}</code>.</p></div>
    ${runBadge(r)}<div class="note warn"><b>Hypothetical demonstration network.</b> Identities, coordinates and network relationships are fictional; profiles are synthetic; delivery is simulated; no DISCOM, SLDC or device is connected. Period: ${esc(st.period.start)} to ${esc(st.period.end)} (historical demonstration data, 15-minute intervals).</div>
    <div class="metrics">${[
      SS.metric({l:"Sites / meters", b:300, note:`${st.meter_rows.toLocaleString("en-IN")} simulated site intervals`}),
      SS.metric({l:"Rooftop PV (hypothetical)", b:d.solar.dc_kwp, unit:"kWp", d:1, note:`${d.solar.installations} installations · ${fmt(d.solar.ac_kw, 0)} kW AC`, cls:"sun"}),
      SS.metric({l:"Energy shifted (simulated)", b:s.delivered_kwh, unit:"kWh", d:0, note:`recovered ${fmt(s.recovery_kwh, 0)} kWh the same day`, cls:"good"}),
      SS.metric({l:"Grid peak (28 days)", b:grid.baseline_peak_kw, a:grid.planned_peak_kw, unit:"kW", d:0, delta:-grid.peak_reduction_kw, dd:"ok", note:"difference of two maxima at GRID-001"}),
      SS.metric({l:"DISCOM gain (28 d)", b:fcD.net_28d, unit:"₹", d:0, cls:"good", note:`SuryaSetu flexibility contract · all parties ${rs(fc.system.real_net_28d, 0)} · see Economics`}),
      SS.metric({l:"Screened limits", b:s.alerts ? `${s.alerts} alerts` : "within limits", note:s.status})].join("")}</div>
    ${changeBox()}
    <div class="grid g2"><div class="panel"><h3>Flexibility funnel (whole network, 28 days)</h3>${funnelRows(d.funnel)}</div>
      <div class="panel"><h3>Highest loading in this run</h3><div class="scroll"><table><tr><th>Node</th><th>Level</th><th class="n">Max loading</th><th class="n">Peak change</th><th class="n">Min headroom</th></tr>
      ${d.risk.slice(0, 8).map(x => `<tr class="click" data-node="${x.node_id}"><td><b>${x.node_id}</b></td><td>${x.level}</td><td class="n">${SS.bar(100 * x.run.max_loading)} ${pct(x.run.max_loading, 0)}</td><td class="n">${kw(-x.run.peak_reduction_kw, 1)}</td><td class="n">${fmt(x.run.min_headroom_kva, 0)} kVA</td></tr>`).join("")}</table></div>
      <div class="tiny muted mt">Loading against the stored firm capacity of each bank, feeder and station.</div></div></div>
    <div class="panel"><h3>Guided demonstrations</h3><div class="jgrid">${[["home","meena","Meena's home (SuryaSetu Home)","DT #4417 · real CEEW meter · e-car charged after the evening peak"],["customer","commercial","Shopping mall","SITE-281 · EV chargers · 900 kWp PV"],
      ["customer","industrial","Ammonia–urea facility","SITE-300 · 33 kV · only downstream packing moves"],["ops","explorer","City & Grid Explorer","substation → feeder → bank → site"],
      ["ops","transformer","Neighbourhood virtual battery","shared residential banks"],["impact","stakeholders","Stakeholder accounts","who gains: DISCOM, consumers, SuryaSetu"]].map(([a, p, t, s]) =>
      `<a class="jcard" href="#${a}/${p}"><b>${t}</b><div class="small muted">${s}</div></a>`).join("")}</div></div>`;
  $$("[data-node]", el).forEach(t => t.onclick = () => openNode(t.dataset.node));
}));
const openNode = id => { if (id.startsWith("BANK-")){ S3.sel.bank = id; SS.go("ops", "transformer"); } else if (id.startsWith("FDR-")){ S3.sel.feeder = id; SS.go("ops", "feeder"); } else { S3.sel.node = id; SS.go("ops", "explorer"); } };
const openSite = id => { S3.sel.plan.site = id;
  const site = (S3.portfolio || {sites:[]}).sites.find(s => s.site_id === id), cat = site ? site.category : id === "SITE-300" ? "Fertiliser" : "Home";
  const fac = {Home:"home", Mall:"commercial", Office:"office", Fertiliser:"industry"}[cat];
  if (S3.sel.fac){ S3.sel.fac[fac] = id; return SS.go("customer", fac); }       // Consumer Portal facility workspace
  if (cat === "Fertiliser") return SS.go("customer", "industrial");
  if (cat === "Home"){ S3.sel.home = id; return SS.go("customer", "home"); }
  S3.sel.com = id; SS.go("customer", "commercial"); };
S3.openSite = openSite;

/* ------------------------------------------------------------------ City & Grid Explorer (fictional plane, SVG) */
wrap("ops-explorer", P(async (el, r) => {
  const [n, pf] = await Promise.all([S3.c("network", "network"), S3.c("portfolio", "portfolio")]); S3.portfolio = pf;
  const day = await S3.c("nd:" + S3.sel.date, `network/day?date=${S3.sel.date}`);
  el.innerHTML = `<div class="pagehead"><h2>City &amp; Grid Explorer · Surya Nagar 300</h2><p class="muted">Substations, feeders, transformer banks and all 300 sites on the package's fictional local plane (km from a common station precinct). Click a substation, feeder, bank or site.</p></div>
    <div class="note warn"><b>Hypothetical network.</b> ${esc(n.plane)} Lines are schematic parent links, not cable routes. No basemap is shown because no real location is represented.</div>
    <div class="explorer"><div class="panel">${runBadge(r)}<div id="xs" class="xmap" style="height:560px;background:#FBFCFB"></div>
      <div class="xtime"><label>Date ${dateSel("xd", S3.sel.date)}</label><label>Time <input type="range" id="xb" min="0" max="95" value="${S3.sel.block}"> <b id="xbl">${HH[S3.sel.block]}</b></label>
        <button class="ghost" id="xfit">Fit all</button><button class="ghost" id="xzoom">Zoom to selection</button><label>Colour <select id="xc"><option value="coordinated" ${S3.sel.colour === "coordinated" ? "selected" : ""}>loading, coordinated</option><option value="baseline" ${S3.sel.colour === "baseline" ? "selected" : ""}>loading, unmanaged</option></select></label></div>
      <div class="xlegend tiny"><span><i class="lg sq"></i> station / grid point</span><span><i class="lg dt" style="background:#8CC5A0"></i><i class="lg dt" style="background:#F4C27F"></i><i class="lg dt" style="background:#BE3E3E"></i> bank / feeder loading &lt;60 %, 60–80 %, &gt;80 % of firm</span>
        ${Object.entries(CAT).map(([k, c]) => `<span><i class="lg" style="background:${c};border-radius:50%"></i> ${CATN[k]}</span>`).join("")}<span>☀ ring = rooftop PV</span><span>Scroll to zoom, drag to pan. Radial distance from the station precinct is drawn on a square-root scale so that 300 sites are legible; package coordinates are listed for each site.</span></div></div>
      <div class="panel xside"><h3>Layers</h3><div class="layers">${[["sub","Stations"],["feeders","Feeders"],["banks","Banks"],["links","Parent links"],["Home","Homes"],["Mall","Malls"],["Office","Offices"],["Fertiliser","Plant"],["solar","Solar"]].map(([k, l]) =>
        `<label class="chk"><input type="checkbox" data-l="${k}" ${S3.sel.layers[k] ? "checked" : ""}> ${l}</label>`).join("")}</div><div id="xdet" class="mt"></div></div></div>`;
  const nodes = Object.fromEntries(n.nodes.map(x => [x.node_id, x])), idx = Object.fromEntries(day.node_ids.map((id, i) => [id, i]));
  const sites = pf.sites;
  // display transform: radial distance on a square-root scale (legibility); package coordinates stay in the side panel
  const T = (x, y) => { const r_ = Math.hypot(x, y); if (!r_) return [0, 0]; const q = Math.sqrt(r_); return [x / r_ * q, y / r_ * q]; };
  const pts = sites.map(s => T(s.x_km, s.y_km)).concat(n.nodes.map(x => T(x.x, x.y)));
  const x0 = Math.min(...pts.map(p => p[0])) - .12, x1 = Math.max(...pts.map(p => p[0])) + .12, y0 = Math.min(...pts.map(p => p[1])) - .12, y1 = Math.max(...pts.map(p => p[1])) + .12, W = 1000, H = 560;
  const k = Math.min(W / (x1 - x0), H / (y1 - y0)), X0 = x => (x - x0) * k + (W - (x1 - x0) * k) / 2, Y0 = y => H - ((y - y0) * k + (H - (y1 - y0) * k) / 2);
  const X = (x, y) => X0(T(x, y)[0]), Y = (x, y) => Y0(T(x, y)[1]);
  if (!S3.sel.vb) S3.sel.vb = [0, 0, W, H];
  const col = p => p > .8 ? "#BE3E3E" : p >= .6 ? "#F4C27F" : "#8CC5A0";
  const draw = () => {
    const L_ = S3.sel.layers, b = S3.sel.block, load = id => (S3.sel.colour === "baseline" ? null : day.loading[idx[id]][b]);
    const ld = id => { const i = idx[id]; if (S3.sel.colour === "baseline") return day.baseline_kw[i][b] / nodes[id].firm_kva; return day.loading[i][b]; };
    let s = `<svg viewBox="${S3.sel.vb.join(" ")}" class="xsvg" style="width:100%;height:100%;cursor:grab;touch-action:none"><rect x="-2000" y="-2000" width="${W + 4000}" height="${H + 4000}" fill="#FBFCFB"/>`;
    if (L_.links){
      n.nodes.filter(x => x.parent_id && nodes[x.parent_id]).forEach(x => { const p = nodes[x.parent_id]; s += `<line x1="${X(x.x, x.y)}" y1="${Y(x.x, x.y)}" x2="${X(p.x, p.y)}" y2="${Y(p.x, p.y)}" stroke="#9AA6A0" stroke-width="${x.level === "bank" ? 1 : 2}" stroke-dasharray="5 5"/>`; });
      sites.forEach(t => { const bn = nodes[t.bank_id]; s += `<line x1="${X(t.x_km, t.y_km)}" y1="${Y(t.x_km, t.y_km)}" x2="${X(bn.x, bn.y)}" y2="${Y(bn.x, bn.y)}" stroke="#D5DDD8" stroke-width=".6"/>`; }); }
    n.nodes.forEach(x => { const id = x.node_id, cx = X(x.x, x.y), cy = Y(x.x, x.y), sw = id === S3.sel.node ? 2.5 : .8;
      if (x.level === "bank" && L_.banks) s += `<rect data-n="${id}" x="${cx - 5}" y="${cy - 5}" width="10" height="10" rx="2" fill="${col(ld(id))}" stroke="#1B2A35" stroke-width="${sw}" style="cursor:pointer"><title>${id}: ${pct(ld(id), 0)} of ${fmt(x.firm_kva, 0)} kVA</title></rect>`;
      if (x.level === "feeder" && L_.feeders) s += `<polygon data-n="${id}" points="${cx},${cy - 8} ${cx + 7},${cy + 5} ${cx - 7},${cy + 5}" fill="${col(ld(id))}" stroke="#1B2A35" stroke-width="${sw}" style="cursor:pointer"><title>${id}</title></polygon><text x="${cx + 9}" y="${cy + 4}" font-size="9.5" fill="#566574">${id}</text>`;
      if ((x.level === "station" || x.level === "grid") && L_.sub) s += `<rect data-n="${id}" x="${cx - 9}" y="${cy - 9}" width="18" height="18" fill="#1B2A35" stroke="${col(ld(id))}" stroke-width="3" style="cursor:pointer"><title>${id}</title></rect><text x="${cx + 12}" y="${cy + 4}" font-size="10.5" font-weight="600" fill="#1B2A35">${id}</text>`; });
    sites.forEach(t => { if (!L_[t.category]) return; const rr = t.category === "Home" ? 3 : t.category === "Fertiliser" ? 11 : 7;
      if (L_.solar && t.dc_kwp > 0) s += `<circle cx="${X(t.x_km, t.y_km)}" cy="${Y(t.x_km, t.y_km)}" r="${rr + 2}" fill="none" stroke="#E58A2B" stroke-width="1.4"/>`;
      s += `<circle data-s="${t.site_id}" cx="${X(t.x_km, t.y_km)}" cy="${Y(t.x_km, t.y_km)}" r="${rr}" fill="${CAT[t.category]}" fill-opacity="${t.status.startsWith("Approved") ? .9 : .35}" stroke="#fff" stroke-width=".8" style="cursor:pointer"><title>${t.site_id} · ${esc(t.display)} · ${t.status}</title></circle>`; });
    $("#xs", el).innerHTML = s + `</svg>`;
    const svg = $("#xs svg", el), vb = S3.sel.vb;
    svg.onwheel = e => { e.preventDefault(); const r0 = svg.getBoundingClientRect(), f = e.deltaY > 0 ? 1.18 : 1 / 1.18;
      const px = vb[0] + (e.clientX - r0.left) / r0.width * vb[2], py = vb[1] + (e.clientY - r0.top) / r0.height * vb[3];
      vb[2] = Math.min(W * 1.5, Math.max(W / 25, vb[2] * f)); vb[3] = vb[2] * H / W; vb[0] = px - (e.clientX - r0.left) / r0.width * vb[2]; vb[1] = py - (e.clientY - r0.top) / r0.height * vb[3];
      svg.setAttribute("viewBox", vb.join(" ")); };
    let drag = null;
    svg.onpointerdown = e => { if (e.target.dataset.n || e.target.dataset.s) return; drag = [e.clientX, e.clientY, vb[0], vb[1]]; svg.setPointerCapture(e.pointerId); };
    svg.onpointermove = e => { if (!drag) return; const r0 = svg.getBoundingClientRect(); vb[0] = drag[2] - (e.clientX - drag[0]) / r0.width * vb[2]; vb[1] = drag[3] - (e.clientY - drag[1]) / r0.height * vb[3]; svg.setAttribute("viewBox", vb.join(" ")); };
    svg.onpointerup = () => { drag = null; };
    $$("[data-n]", el).forEach(t => t.onclick = () => { S3.sel.node = t.dataset.n; draw(); detail(); });
    $$("[data-s]", el).forEach(t => t.onclick = () => { S3.sel.node = t.dataset.s; draw(); detail(); });
  };
  const detail = async () => {
    const id = S3.sel.node, box = $("#xdet", el), b = S3.sel.block;
    if (id.startsWith("SITE-")){ const t = sites.find(s => s.site_id === id);
      box.innerHTML = `<div class="crumbs">${[t.substation_id, t.feeder_id, t.bank_id].map(x => `<a href="#" data-go="${x}">${x}</a>`).join(" › ")} › <b>${id}</b></div><h3>${esc(t.display)}</h3>
        ${kvs([["Category", CATN[t.category]], ["Status", esc(t.status)], ["PV", t.dc_kwp ? `${fmt(t.dc_kwp, 1)} kWp / ${fmt(t.ac_kw, 1)} kW AC` : "none"], ["Flexible job", `${esc(t.job)} · ${fmt(t.job_kw, 1)} kW`],
          ["Shifted (28 d, simulated)", kwh(t.shifted_kwh)], ["Peak before → after", `${kw(t.peak_kw_before)} → ${kw(t.peak_kw_after)}`], ["Package coordinates", `x ${fmt(t.x_km, 3)} km, y ${fmt(t.y_km, 3)} km (fictional)`]])}
        <button class="primary mt" data-open="${id}">Open this site's energy plan</button>`;
      $("[data-open]", box).onclick = () => openSite(id); }
    else { const x = nodes[id], i = idx[id];
      box.innerHTML = `<div class="crumbs">${id === "GRID-001" ? "" : `<a href="#" data-go="${x.parent_id}">${x.parent_id}</a> › `}<b>${id}</b> (${x.level})</div>
        ${kvs([["Firm capacity", `${fmt(x.firm_kva, 0)} kVA${x.units > 1 ? ` (${x.units} units)` : ""}`], ["Sites below", x.sites], ["PV below", `${fmt(x.pv_kwp, 1)} kWp`],
          [`Loading at ${HH[b]}`, `${pct(day.loading[i][b], 1)} (unmanaged ${pct(day.baseline_kw[i][b] / x.firm_kva, 1)})`], ["Approved flexibility now", kw(day.approved_kw[i][b])],
          ["28-day peak change", kw(-x.run.peak_reduction_kw, 1)], ["Max loading (28 d)", pct(x.run.max_loading)]])}
        <div class="small mt"><b>Connected ${id.startsWith("BANK") ? "sites" : "assets"}:</b> ${x.children.map(c => `<a href="#" data-go="${c}">${c}</a>`).join(", ")}</div>
        <div class="mt">${x.level === "bank" ? `<button class="primary" data-vb="${id}">Transformer &amp; virtual battery</button>` : x.level === "feeder" ? `<button class="primary" data-fd="${id}">Feeder dashboard</button>` : `<button class="primary" data-dc="1">DISCOM view</button>`}</div>`;
      const vb = $("[data-vb]", box); if (vb) vb.onclick = () => openNode(id);
      const fd = $("[data-fd]", box); if (fd) fd.onclick = () => openNode(id);
      const dc = $("[data-dc]", box); if (dc) dc.onclick = () => SS.go("ops", "discom"); }
    $$("[data-go]", box).forEach(a => a.onclick = e => { e.preventDefault(); S3.sel.node = a.dataset.go; draw(); detail(); });
  };
  $$("[data-l]", el).forEach(c => c.onchange = () => { S3.sel.layers[c.dataset.l] = c.checked; draw(); });
  $("#xb", el).oninput = e => { S3.sel.block = +e.target.value; $("#xbl", el).textContent = HH[S3.sel.block]; draw(); detail(); };
  $("#xc", el).onchange = e => { S3.sel.colour = e.target.value; draw(); detail(); };
  $("#xfit", el).onclick = () => { S3.sel.vb = [0, 0, W, H]; draw(); };
  $("#xzoom", el).onclick = () => { const id = S3.sel.node, t = sites.find(q => q.site_id === id), x = nodes[id], cx = t ? X(t.x_km, t.y_km) : X(x.x, x.y), cy = t ? Y(t.x_km, t.y_km) : Y(x.x, x.y);
    S3.sel.vb = [cx - W / 10, cy - H / 10, W / 5, H / 5]; draw(); };
  $("#xd", el).onchange = e => { S3.sel.date = e.target.value; SS.render(); };
  draw(); detail();
}));

/* ------------------------------------------------------------------ Transformer: neighbourhood virtual battery */
wrap("ops-transformer", P(async (el, r) => {
  const n = await S3.c("network", "network"), banks = n.nodes.filter(x => x.level === "bank");
  const d = await S3.c(`node:${S3.sel.bank}:${S3.sel.date}`, `node/${S3.sel.bank}/day?date=${S3.sel.date}`);
  const all = await S3.c(`vb:${S3.sel.bank}`, `node/${S3.sel.bank}/vb`), meta = n.nodes.find(x => x.node_id === S3.sel.bank), v = d.vb;
  el.innerHTML = `<div class="pagehead"><h2>Transformer bank ${esc(S3.sel.bank)} · neighbourhood virtual battery</h2><p class="muted">Flexible consumption on every connected site, aggregated on coincident 15-minute intervals. A virtual battery is deferred and rescheduled consumption, not physical storage: recovered energy is not battery discharge.</p></div>
    ${runBadge(r)}<div class="seg-ctl"><label>Bank <select id="tb">${banks.map(b => `<option ${b.node_id === S3.sel.bank ? "selected" : ""} value="${b.node_id}">${b.node_id} · ${Object.entries(b.categories).map(([k, c]) => `${c} ${k.toLowerCase()}`).join(", ")} · ${fmt(b.firm_kva, 0)} kVA</option>`).join("")}</select></label>
      <label>Date ${dateSel("td", S3.sel.date)}</label><span class="small muted">${meta.parent_id} › ${S3.sel.bank} · ${meta.units} × ${fmt(meta.unit_kva, 0)} kVA · ${esc(meta.hv_kv)} kV</span></div>
    <div class="vbgrid">${[["Unmanaged peak", kw(v.unmanaged_peak_kw)], ["Coordinated peak", kw(v.coordinated_peak_kw)], ["Peak change", kw(-v.peak_change_kw)], ["Available flexible power (max)", kw(v.available_flexible_kw_max)],
      ["Approved flexible power (max)", kw(v.approved_flexible_kw_max)], ["Scheduled (max)", kw(v.scheduled_kw_max)], ["Simulated delivered (max)", kw(v.delivered_kw_max)],
      ["Deferred energy", kwh(v.deferred_kwh)], ["Recovered energy", kwh(v.recovered_kwh)], ["Rebound peak", kw(v.rebound_peak_kw)], ["Minimum headroom", `${fmt(v.min_headroom_kva, 1)} kVA`], ["Verified", "not available"]].map(([l, x]) =>
      `<div class="metric"><div class="l">${l}</div><div class="v">${x}</div></div>`).join("")}</div>
    <div class="grid g2"><div class="panel"><h3>Bank power, ${S3.sel.date}</h3><div class="chart"><canvas id="tc1"></canvas></div><div class="chart-foot tiny muted">Signed net kW at the bank, including the 1.5 % loss proxy. Firm capacity ${fmt(meta.firm_kva, 0)} kVA.</div></div>
      <div class="panel"><h3>Flexibility stages at the bank</h3><div class="chart"><canvas id="tc2"></canvas></div><div class="chart-foot tiny muted">Approved, scheduled and simulated delivered kW; rebound is the same energy consumed elsewhere (earlier in the day).</div></div></div>
    <div class="grid g2"><div class="panel"><h3>Loading and thermal screen</h3><div class="chart"><canvas id="tc3"></canvas></div><div class="chart-foot tiny muted">${d.thermal ? esc(d.thermal.note) : ""}</div></div>
      <div class="panel"><h3>Whole period (28 days)</h3>${kvs([["Deferred energy", kwh(all.deferred_kwh, 1)], ["Recovered energy", kwh(all.recovered_kwh, 1)], ["Evening (17–22 h) energy change", kwh(all.evening_change_kwh, 1)],
        ["Peak change (two maxima)", kw(-all.peak_change_kw, 2)], ["Max loading", pct(all.max_loading)], ["Minimum headroom", `${fmt(all.min_headroom_kva, 1)} kVA`]])}<div class="tiny muted mt">${esc(all.note)}</div></div></div>
    <div class="panel"><h3>Connected sites (${d.sites.length})</h3><div class="scroll"><table><tr><th>Site</th><th>Status</th><th>Job</th><th class="n">PV kWp</th><th class="n">Peak ${S3.sel.date}: before → after</th><th class="n">Shifted</th></tr>
      ${d.sites.map(s => `<tr class="click" data-site="${s.site_id}"><td><b>${s.site_id}</b> <span class="tiny muted">${esc(s.display)}</span></td><td class="small">${esc(s.status)}</td><td>${esc(s.job)}</td><td class="n">${fmt(s.dc_kwp, 1)}</td><td class="n">${kw(s.peak_before_kw)} → ${kw(s.peak_after_kw)}</td><td class="n">${kwh(s.shifted_kwh)}</td></tr>`).join("")}</table></div></div>`;
  SS.chart("tc1", line([{label:"Unmanaged", data:d.baseline_kw, borderColor:SS.COL.base}, {label:"Coordinated (simulated)", data:d.coordinated_kw, borderColor:SS.COL.opt},
    {label:"Solar at the bank", data:d.solar_kw, borderColor:SS.COL.sun, borderDash:[4, 3]}], "kW"));
  SS.chart("tc2", line([{label:"Approved", data:d.approved_kw, borderColor:"#8CC5A0"}, {label:"Scheduled", data:d.scheduled_kw, borderColor:SS.COL.purple}, {label:"Delivered (simulated)", data:d.delivered_kw, borderColor:SS.COL.opt},
    {label:"Rebound (simulated)", data:d.rebound_kw, borderColor:SS.COL.red, borderDash:[4, 3]}], "kW"));
  SS.chart("tc3", line([{label:"Loading unmanaged %", data:d.baseline_loading.map(x => 100 * x), borderColor:SS.COL.base}, {label:"Loading coordinated %", data:d.loading.map(x => 100 * x), borderColor:SS.COL.opt}]
    .concat(d.thermal ? [{label:"Thermal proxy coordinated °C", data:d.thermal.coordinated_c, borderColor:SS.COL.sun, yAxisID:"y2"}, {label:"Thermal proxy unmanaged °C", data:d.thermal.baseline_c, borderColor:"#D47718", borderDash:[4, 3], yAxisID:"y2"}] : []), "% of firm",
    {scales:{x:{ticks:{maxTicksLimit:12}, grid:{display:false}}, y:{title:{display:true, text:"% of firm"}}, y2:{position:"right", title:{display:true, text:"°C (proxy)"}, grid:{display:false}}}}));
  $("#tb", el).onchange = e => { S3.sel.bank = e.target.value; SS.render(); };
  $("#td", el).onchange = e => { S3.sel.date = e.target.value; SS.render(); };
  $$("[data-site]", el).forEach(t => t.onclick = () => openSite(t.dataset.site));
}));

/* ------------------------------------------------------------------ Feeder */
wrap("ops-feeder", P(async (el, r) => {
  const n = await S3.c("network", "network"), fds = n.nodes.filter(x => x.level === "feeder");
  const d = await S3.c(`node:${S3.sel.feeder}:${S3.sel.date}`, `node/${S3.sel.feeder}/day?date=${S3.sel.date}`), meta = n.nodes.find(x => x.node_id === S3.sel.feeder);
  const kids = n.nodes.filter(x => x.parent_id === S3.sel.feeder);
  el.innerHTML = `<div class="pagehead"><h2>Feeder ${esc(S3.sel.feeder)}</h2><p class="muted">Coincident sum of its transformer banks plus the 1 % feeder loss proxy, against the conductor rating.</p></div>
    ${runBadge(r)}<div class="seg-ctl"><label>Feeder <select id="fs">${fds.map(f => `<option ${f.node_id === S3.sel.feeder ? "selected" : ""}>${f.node_id}</option>`).join("")}</select></label><label>Date ${dateSel("fd", S3.sel.date)}</label>
      <span class="small muted">${meta.parent_id} · ${meta.hv_kv} kV · ${fmt(meta.rated_a, 0)} A (${fmt(meta.firm_kva, 0)} kVA) · ${meta.sites} sites</span></div>
    <div class="grid g2"><div class="panel"><h3>Feeder power</h3><div class="chart"><canvas id="fc1"></canvas></div></div><div class="panel"><h3>Line screen and condition</h3>${meta.line ? kvs([["Route length", `${fmt(meta.line.route_km, 2)} km`], ["Design peak", `${fmt(meta.line.design_peak_kva, 0)} kVA`],
      ["First-pass voltage drop", `${fmt(meta.line.drop_pct_screen, 2)} %`], ["Banks / sites", `${meta.line.banks} / ${meta.line.sites}`]]) : ""}
      <div class="tiny muted mt">0.25 Ω/km effective impedance, conservative end-load approximation (package screen). No fault-level or impedance study exists.</div>
      ${kvs([["28-day peak change", kw(-meta.run.peak_reduction_kw, 1)], ["Max loading", pct(meta.run.max_loading)], ["Hours above 80 %", fmt(meta.run.hours_over_80, 2)], ["Losses (28 d)", kwh(meta.run.loss_kwh, 0)]])}</div></div>
    <div class="panel"><h3>Banks on ${S3.sel.feeder}</h3><table><tr><th>Bank</th><th>Sites</th><th class="n">Firm kVA</th><th class="n">Max loading</th><th class="n">Peak change</th><th class="n">Shifted (28 d)</th></tr>
      ${kids.map(b => `<tr class="click" data-node="${b.node_id}"><td><b>${b.node_id}</b></td><td class="small">${Object.entries(b.categories).map(([k, c]) => `${c} ${k}`).join(", ")}</td><td class="n">${fmt(b.firm_kva, 0)}</td><td class="n">${SS.bar(100 * b.run.max_loading)} ${pct(b.run.max_loading, 0)}</td><td class="n">${kw(-b.run.peak_reduction_kw, 1)}</td><td class="n">${kwh(b.run.shifted_kwh, 0)}</td></tr>`).join("")}</table></div>`;
  SS.chart("fc1", line([{label:"Unmanaged", data:d.baseline_kw, borderColor:SS.COL.base}, {label:"Coordinated (simulated)", data:d.coordinated_kw, borderColor:SS.COL.opt}, {label:"Delivered flexibility", data:d.delivered_kw, borderColor:SS.COL.purple},
    {label:"Firm capacity (kVA)", data:Array(96).fill(meta.firm_kva), borderColor:SS.COL.lim, borderDash:[6, 4], borderWidth:1}], "kW / kVA"));
  $("#fs", el).onchange = e => { S3.sel.feeder = e.target.value; SS.render(); };
  $("#fd", el).onchange = e => { S3.sel.date = e.target.value; SS.render(); };
  $$("[data-node]", el).forEach(t => t.onclick = () => openNode(t.dataset.node));
}));

/* ------------------------------------------------------------------ DISCOM */
wrap("ops-discom", P(async (el, r) => {
  const d = await S3.c("discom", "discom"), e = d.economics, x = d.discom_explained, nets = d.network;
  const lvl = l => nets.filter(n => n.level === l);
  el.innerHTML = `<div class="pagehead"><h2>DISCOM · Surya Nagar 300 programme</h2><p class="muted">DISCOM-001 › CIRCLE-001 › DIV-001 › GRID-001 (132 kV) › SS-001/002/003 › 11 feeders › 24 banks › 300 sites. All values from run <code>${esc(r.run_id)}</code>.</p></div>
    ${runBadge(r)}<div class="note warn">No live DISCOM system is connected. Network, consent and tariffs are hypothetical or assumed; delivery is simulated.</div>
    <div class="metrics">${[SS.metric({l:"Sites / approved", b:300, note:`${d.participation.approved_sites} approved (assumed) · ${d.participation.participating_in_run} participating in this run`}),
      SS.metric({l:"Solar visibility", b:d.solar.dc_kwp, unit:"kWp", d:0, note:`${d.solar.installations} installations · ${mwh(d.solar.network_solar_kwh * 1000 / 1000)} network solar (28 d)`, cls:"sun"}),
      SS.metric({l:"Scheduled demand response", b:d.funnel[3].kwh, unit:"kWh", d:0}), SS.metric({l:"Simulated delivered", b:d.funnel[4].kwh, unit:"kWh", d:0, cls:"good"}),
      SS.metric({l:"DISCOM net cash (28 d)", b:x.net_cash_28_days, unit:"₹", d:0, cls:x.net_cash_28_days < 0 ? "neg" : ""}), SS.metric({l:"Break-even needs", b:x.break_even_additional_annual_inr, unit:"₹ / year", d:0, note:"additional annual value"})].join("")}</div>
    <div class="grid g2"><div class="panel"><h3>Substations</h3><table><tr><th>Station</th><th class="n">Firm kVA</th><th class="n">Peak: unmanaged → coordinated</th><th class="n">Max loading</th></tr>${lvl("station").concat(lvl("grid")).map(s => `<tr class="click" data-node="${s.node_id}"><td><b>${s.node_id}</b> <span class="tiny muted">${s.hv_kv} kV · ${s.sites} sites</span></td><td class="n">${fmt(s.firm_kva, 0)}</td><td class="n">${kw(s.run.baseline_peak_kw, 0)} → ${kw(s.run.planned_peak_kw, 0)}</td><td class="n">${pct(s.run.max_loading)}</td></tr>`).join("")}</table>
      <h3 class="mt">Feeders</h3><table><tr><th>Feeder</th><th>Station</th><th class="n">Rating</th><th class="n">Max loading</th><th class="n">Peak change</th></tr>${lvl("feeder").map(f => `<tr class="click" data-node="${f.node_id}"><td><b>${f.node_id}</b></td><td>${f.parent_id}</td><td class="n">${fmt(f.rated_a, 0)} A</td><td class="n">${SS.bar(100 * f.run.max_loading)} ${pct(f.run.max_loading, 0)}</td><td class="n">${kw(-f.run.peak_reduction_kw, 1)}</td></tr>`).join("")}</table></div>
      <div class="panel"><h3>Transformer risk and loading (highest first)</h3><table><tr><th>Asset</th><th class="n">Max loading: unmanaged → coordinated</th><th class="n">Hours &gt; 80 %</th><th>Condition (simulated)</th></tr>
        ${d.risk.filter(n => n.level === "bank").slice(0, 10).map(b => `<tr class="click" data-node="${b.node_id}"><td><b>${b.node_id}</b></td><td class="n">${pct(b.run.baseline_max_loading, 0)} → ${pct(b.run.max_loading, 0)}</td><td class="n">${fmt(b.run.hours_over_80, 2)}</td><td class="small">${b.condition ? `${esc(b.condition.priority)} · ${b.condition.age_years} y · ${esc(b.condition.work_status)}` : "—"}</td></tr>`).join("")}</table>
        <div class="tiny muted">Asset condition, inspections and work orders are simulated; no actual fault log exists.</div></div></div>
    <div class="grid g2"><div class="panel"><h3>Available → approved → scheduled → delivered</h3>${funnelRows(d.funnel)}</div>
      <div class="panel negpanel"><h3>Programme economics (DISCOM, base case)</h3><table class="bridge">${[["Avoided procurement (proxy 8 / 3 ₹/kWh)", x.avoided_procurement], ["Lost energy revenue", x.lost_energy_revenue], ["Lost demand revenue", x.lost_demand_revenue],
        ["Incentives paid to participants (transfer)", x.incentives_paid], ["Programme expenses", x.programme_expenses]].map(([l, v]) => `<tr><td>${l}</td><td class="n">${money(v)}</td></tr>`).join("")}
        <tr class="tot"><td><b>Net cash, 28 days (before ₹${fmt(x.initial_capital)} initial capital)</b></td><td class="n"><b>${money(x.net_cash_28_days)}</b></td></tr>
        <tr><td>Annualised net</td><td class="n">${money(x.annual_net)}</td></tr><tr><td>NPV (10 years, 10 %)</td><td class="n">${money(x.npv)}</td></tr><tr><td>Additional annual value needed to break even</td><td class="n">${money(x.break_even_additional_annual_inr)}</td></tr></table>
        <div class="tiny muted mt">${esc(x.formula)}. Computed by the application from the run, not read from a stored table. <a href="#impact/stakeholders">Change assumptions</a>.</div></div></div>`;
  $$("[data-node]", el).forEach(t => t.onclick = () => openNode(t.dataset.node));
}));

/* ------------------------------------------------------------------ SLDC */
const sldcPage = P(async (el, r) => {
  const d = await S3.c(`sldc:${S3.sel.date}`, `sldc?date=${S3.sel.date}`), b = d.balancing, e = d.economics;
  el.innerHTML = `<div class="pagehead"><h2>SLDC system view · Surya Nagar 300 aggregate</h2><p class="muted">GRID-001 receiving point only: aggregate demand, solar, ramps and aggregated flexibility. No site-level detail is shown at this level.</p></div>
    ${runBadge(r)}<div class="note warn">${esc(d.note)}</div><div class="seg-ctl"><label>Date ${dateSel("sd", S3.sel.date)}</label></div>
    <div class="metrics">${[SS.metric({l:"Evening peak (17–22 h)", b:b.evening_peak_baseline_kw, a:b.evening_peak_coordinated_kw, unit:"kW", d:0}), SS.metric({l:"Max up-ramp (15 min)", b:b.max_up_ramp_baseline_kw, a:b.max_up_ramp_coordinated_kw, unit:"kW", d:0}),
      SS.metric({l:"Evening energy moved", b:b.evening_energy_moved_kwh, unit:"kWh", d:0, cls:"good"}), SS.metric({l:"Illustrative SLDC value (28 d)", b:e.avoided_value, unit:"₹", d:0, note:"0.25 ₹/kWh, may overlap avoided procurement"})].join("")}</div>
    <div class="grid g2"><div class="panel"><h3>Aggregate demand at GRID-001</h3><div class="chart"><canvas id="sc1"></canvas></div></div><div class="panel"><h3>Renewable forecast and actual (aggregate)</h3><div class="chart"><canvas id="sc2"></canvas></div><div class="chart-foot tiny muted">Forecast = sum of site day-ahead PV (pv50) and gross demand (d50), issued at 00:00 IST of the day.</div></div></div>
    <div class="grid g2"><div class="panel"><h3>Ramps (15-minute change)</h3><div class="chart"><canvas id="sc3"></canvas></div></div><div class="panel"><h3>Aggregated flexibility by category, ${S3.sel.date}</h3><table><tr><th>Category</th><th class="n">Sites</th><th class="n">Approved</th><th class="n">Scheduled</th><th class="n">Delivered (simulated)</th></tr>
      ${Object.entries(d.by_category).map(([k, c]) => `<tr><td>${CATN[k]}</td><td class="n">${c.sites}</td><td class="n">${kwh(c.approved_kwh, 0)}</td><td class="n">${kwh(c.scheduled_kwh, 0)}</td><td class="n">${kwh(c.delivered_kwh, 0)}</td></tr>`).join("")}</table>
      <h3 class="mt">System-level economics (28 d)</h3>${kvs([["Illustrative balancing value", rs(e.avoided_value, 0)], ["Operating cost", rs(e.operating_cost, 0)], ["Net", money(e.net)], ["NPV", money(e.npv)]])}</div></div>`;
  SS.chart("sc1", line([{label:"Unmanaged", data:d.baseline_kw, borderColor:SS.COL.base}, {label:"Coordinated (simulated)", data:d.coordinated_kw, borderColor:SS.COL.opt}, {label:"Delivered flexibility", data:d.delivered_kw, borderColor:SS.COL.purple},
    {label:"Rebound", data:d.rebound_kw, borderColor:SS.COL.red, borderDash:[4, 3]}], "kW"));
  SS.chart("sc2", line([{label:"Solar after curtailment", data:d.solar_kw, borderColor:SS.COL.sun}, {label:"PV forecast (pv50)", data:d.forecast_pv_kw, borderColor:"#F4C27F", borderDash:[5, 4]}, {label:"Gross demand forecast (d50)", data:d.forecast_gross_demand_kw, borderColor:"#8CA2B5", borderDash:[5, 4]}], "kW"));
  SS.chart("sc3", line([{label:"Unmanaged ramp", data:d.baseline_ramp_kw, borderColor:SS.COL.base}, {label:"Coordinated ramp", data:d.ramp_kw, borderColor:SS.COL.opt}], "kW per 15 min"));
  $("#sd", el).onchange = e => { S3.sel.date = e.target.value; SS.render(); };
});
wrap("ops-sldc", sldcPage); wrap("re-sldc", sldcPage);

/* ================================================================== CUSTOMER & PLAN */
async function siteJourney(el, r, sid, title, pickHtml){
  const [s, d] = await Promise.all([S3.c("site:" + sid, `site/${sid}`), S3.c(`sd:${sid}:${S3.sel.date}`, `site/${sid}/day?date=${S3.sel.date}`)]);
  const m = s.site, pv = s.pv, j = s.flexible_job, base = s.economics.find(x => x.scenario === "base") || {};
  S3.sel.bank = s.path[1]; S3.sel.feeder = s.path[2];   // Operations pages follow the site last opened
  const optedOut = r.params.opt_out.includes(sid), unavail = r.params.unavailable.includes(sid);
  el.innerHTML = `<div class="pagehead"><h2>${title}</h2><p class="muted">${esc(m.display)} (${sid}) · ${esc(s.path.join(" › "))}</p></div>
    ${runBadge(r)}<div class="seg-ctl">${pickHtml}<label>Replay date ${dateSel("jd", S3.sel.date)}</label><button class="ghost" id="jt">Tomorrow's Energy Plan for this site</button></div>
    <div class="note info small"><b>${esc(d.label)}</b> Forecast issued ${esc(d.forecast_issue)}.</div>
    <div class="small mb">Days with a simulated move for this site: ${s.moved_dates.length ? s.moved_dates.map(x => `<a href="#" data-day="${x}" class="${x === S3.sel.date ? "ok" : ""}">${x.slice(5)}</a>`).join(" · ") : "none in this run"}</div>
    ${changeBox()}
    <div class="grid g-side"><div class="panel"><h3>Site</h3>${kvs([["Category", CATN[m.category]], ["Participation", esc(s.status)], ["Contract limit", kw(m.limit_kw, 1)], ["Tariff (assumed)", `₹${fmt(m.tariff_inr_kwh, 2)}/kWh${m.monthly_inr_kw ? ` + ₹${m.monthly_inr_kw}/kW-month` : ""}`],
      ["Installed PV", pv.installed ? `${fmt(pv.dc_kwp, 1)} kWp DC · ${fmt(pv.modules, 0)} × 500 W` : "none"], ["Inverter", pv.installed ? `${fmt(pv.ac_kw, 1)} kW AC (DC/AC ${pv.dc_ac_ratio})` : "—"], ["Export limit", pv.installed ? kw(pv.export_limit_kw) : "—"],
      ["Battery", m.battery_kwh ? `${fmt(m.battery_kwh, 1)} kWh` : "none"], ["Flexible job", `${esc(j.name)} · ${fmt(j.kw, 1)} kW × ${fmt(j.duration_h, 2)} h (usual start ${fmt(j.baseline_start_h, 0)}:00)`],
      ["Meter", `${esc(m.meter_id)} (simulated 15-min)`]])}
      <div class="mt"><label class="chk"><input type="checkbox" id="jo" ${optedOut ? "checked" : ""}> Customer declines participation</label><label class="chk"><input type="checkbox" id="ju" ${unavail ? "checked" : ""}> Flexible equipment unavailable</label>
      <label class="chk"><input type="checkbox" id="jv" ${r.params.overrides.some(o => o[0] === sid && o[1] === S3.sel.date) ? "checked" : ""}> Override the plan on ${S3.sel.date}</label><div class="tiny muted" id="jmsg">Each change recalculates the whole run (site → bank → feeder → station → DISCOM → SLDC).</div></div></div>
      <div class="panel"><h3>Demand, solar and uncertainty</h3><div class="chart tall"><canvas id="jc1"></canvas></div><div class="chart-foot tiny muted">${esc(d.bands_note)}</div></div></div>
    <div class="grid g2"><div class="panel"><h3>Grid import: unmanaged vs coordinated (simulated)</h3><div class="chart"><canvas id="jc2"></canvas></div>
      ${kvs([["Schedule outcome", `<b>${esc(d.schedule.outcome)}</b>${d.schedule.start_hour !== null ? ` · chosen start ${d.schedule.start_hour}:00` : ""}`], ["Peak before → after", `${kw(d.day_totals.peak_before_kw)} → ${kw(d.day_totals.peak_after_kw)}`],
        ["Bill, this day", `${rs(d.day_totals.baseline_bill_inr, 2)} → ${rs(d.day_totals.bill_inr, 2)}`], ["Shifted / recovered", `${kwh(d.day_totals.shifted_kwh)} / ${kwh(d.day_totals.recovered_kwh)}`]])}</div>
      <div class="panel"><h3>Essential and flexible load, reserves</h3><div class="chart"><canvas id="jc3"></canvas></div><div class="chart-foot tiny muted">Grid spare = contract − (d90 − pv10 + planned rebound − scheduled block). Battery state is simulated storage, separate from moved job energy.</div></div></div>
    <div class="grid g2"><div class="panel"><h3>Financial result for this site (28 days, assumed tariffs)</h3><table><tr><th>Case</th><th class="n">Energy</th><th class="n">Demand</th><th class="n">Incentive</th><th class="n">Fee</th><th class="n">Wear</th><th class="n">Net</th><th class="n">NPV (10 y)</th><th class="n">Payback</th></tr>
      ${s.economics.map(x => `<tr><td>${x.scenario}</td><td class="n">${rs(x.energy_saving, 0)}</td><td class="n">${rs(x.demand_saving, 0)}</td><td class="n">${rs(x.incentives, 0)}</td><td class="n">${rs(x.fees, 0)}</td><td class="n">${rs(-x.operating_cost, 0)}</td><td class="n"><b>${money(x.net)}</b></td><td class="n">${money(x.npv)}</td><td class="n">${x.payback_years ? fmt(x.payback_years, 1) + " y" : "—"}</td></tr>`).join("")}</table>
      <div class="tiny muted">Control capital ₹${fmt(base.capital || 0)} (existing PV excluded). Incentive is a transfer from the DISCOM; the fee is paid to the aggregator. Negative cash flows have no IRR or payback.</div></div>
      <div class="panel"><h3>Equipment (modelled envelope)</h3><div class="scroll" style="max-height:300px"><table><tr><th>Equipment</th><th class="n">Rated kW</th><th>Dispatch</th><th>Rule</th></tr>${s.equipment.map(q => `<tr${q.eligible ? ' class="hl"' : ""}><td>${esc(q.equipment)}</td><td class="n">${fmt(q.rated_kw, 1)}</td><td>${q.eligible ? '<span class="ok">eligible job</span>' : '<span class="muted">protected</span>'}</td><td class="tiny">${esc(q.safety_rule || q.constraint_text || "")}</td></tr>`).join("")}</table></div>
      <div class="tiny muted">Fixed equipment ratings are indicative envelopes; no device measurements exist.</div></div></div>`;
  SS.chart("jc1", line([{label:"Demand d10–d90", data:d.d90, borderColor:"rgba(46,125,183,.25)", backgroundColor:SS.COL.band, fill:"+1", borderWidth:0}, {label:"_d10", data:d.d10, borderColor:"rgba(46,125,183,.25)", borderWidth:0},
    {label:"Demand (simulated actual)", data:d.load_kw, borderColor:SS.COL.base}, {label:"Demand forecast d50", data:d.d50, borderColor:"#8CA2B5", borderDash:[5, 4]}, {label:"PV (simulated actual)", data:d.pv_kw, borderColor:SS.COL.sun},
    {label:"PV forecast pv50", data:d.pv50, borderColor:"#F4C27F", borderDash:[5, 4]}, {label:"PV pv10–pv90", data:d.pv90, borderColor:"rgba(229,138,43,.2)", backgroundColor:"rgba(229,138,43,.12)", fill:"+1", borderWidth:0}, {label:"_pv10", data:d.pv10, borderWidth:0}], "kW",
    {plugins:{legend:{position:"bottom", labels:{filter:i => !i.text.startsWith("_")}}, ssBands:bands()}}));
  SS.chart("jc2", line([{label:"Unmanaged grid", data:d.baseline_grid_kw, borderColor:SS.COL.base}, {label:"Coordinated grid (simulated)", data:d.grid_kw, borderColor:SS.COL.opt}, {label:"Contract limit", data:Array(96).fill(d.contract_kw), borderColor:SS.COL.lim, borderDash:[6, 4], borderWidth:1}], "kW"));
  SS.chart("jc3", line([{label:"Essential", data:d.essential_kw, borderColor:"#5B6B78"}, {label:"Flexible block (usual time)", data:d.flexible_kw, borderColor:SS.COL.purple}, {label:"Delivered move (simulated)", data:d.delivered_kw, borderColor:SS.COL.opt},
    {label:"Rebound", data:d.rebound_kw, borderColor:SS.COL.red, borderDash:[4, 3]}, {label:"Demand reserve", data:d.demand_reserve_kw, borderColor:"#8CA2B5", borderDash:[2, 3]}, {label:"Solar reserve", data:d.solar_reserve_kw, borderColor:"#F4C27F", borderDash:[2, 3]},
    {label:"Battery SoC kWh", data:d.soc_kwh, borderColor:"#2A9D9F"}], "kW (SoC kWh)"));
  $("#jd", el).onchange = e => { S3.sel.date = e.target.value; SS.render(); };
  $$("[data-day]", el).forEach(a => a.onclick = e => { e.preventDefault(); S3.sel.date = a.dataset.day; SS.render(); });
  $("#jt", el).onclick = () => { S3.sel.plan.site = sid; SS.go("customer", "tomorrow"); };
  const toggle = async (key, val, item) => {
    const p = JSON.parse(JSON.stringify(r.params)); const list = p[key];
    const i = list.findIndex(x => JSON.stringify(x) === JSON.stringify(item)); if (val && i < 0) list.push(item); if (!val && i >= 0) list.splice(i, 1);
    $("#jmsg", el).innerHTML = `<span class="spinner"></span> recalculating the whole run…`;
    try { await changeAndShow(el, p, [s.path[1], s.path[2], s.path[3], "GRID-001"]); SS.render(); } catch(e){ $("#jmsg", el).innerHTML = `<span class="bad">${esc(e.message)}</span>`; } };
  $("#jo", el).onchange = e => toggle("opt_out", e.target.checked, sid);
  $("#ju", el).onchange = e => toggle("unavailable", e.target.checked, sid);
  $("#jv", el).onchange = e => toggle("overrides", e.target.checked, [sid, S3.sel.date]);
}
wrap("customer-home", P(async (el, r) => {
  const pf = await S3.c("portfolio", "portfolio"); S3.portfolio = pf;
  const homes = pf.sites.filter(s => s.category === "Home");
  await siteJourney(el, r, S3.sel.home, "Residential home · energy plan (historical replay)", `<label>Home ${sitePick("jp", homes, S3.sel.home)}</label>`);
  $("#jp", el).onchange = e => { S3.sel.home = e.target.value; SS.render(); };
}));
wrap("customer-commercial", P(async (el, r) => {
  const pf = await S3.c("portfolio", "portfolio"); S3.portfolio = pf;
  const com = pf.sites.filter(s => s.category === "Mall" || s.category === "Office");
  const isOffice = (com.find(s => s.site_id === S3.sel.com) || {}).category === "Office";
  await siteJourney(el, r, S3.sel.com, isOffice ? "Office building (portfolio member)" : "Shopping mall", `<label>Site ${sitePick("jp", com, S3.sel.com)}</label>`);
  if (isOffice) $(".pagehead", el).insertAdjacentHTML("afterend", `<div class="note small">Offices take part in the 300-site portfolio and the network aggregation with their one eligible job (water treatment). The package has no detailed office operating model (no chiller staging or HVAC dispatch), so none is shown.</div>`);
  $("#jp", el).onchange = e => { S3.sel.com = e.target.value; SS.render(); };
}));

/* ------------------------------------------------------------------ Industrial: ammonia–urea facility */
const industrialView = async (el, r) => {
  const d = await S3.c(`plant:${S3.sel.date}`, `plant?date=${S3.sel.date}`), pr = d.production, b = d.balance, pk = d.packing, c = d.costs[0] || {}, e = d.economics.find(x => x.scenario === "base") || {};
  const plantOff = !r.params.plant;
  el.innerHTML = `<div class="pagehead"><h2>Integrated ammonia–urea fertiliser facility · SITE-300</h2><p class="muted">Dedicated 33 kV connection (FDR-011 › BANK-024, 2 × 20 MVA with one standby). Continuous ammonia ${fmt(pr.nh3_rate_tph * 24, 0)} t/day and urea ${fmt(pr.urea_rate_tph * 24, 0)} t/day.</p></div>
    ${runBadge(r)}<div class="note warn"><b>Critical plant operations stay protected.</b> ${esc(d.protected)}</div>
    <div class="seg-ctl"><label>Replay date ${dateSel("id", S3.sel.date)}</label><span class="small muted">Packing participation: <b>${plantOff ? "off" : "on"}</b> for the whole run (change it in Settings).</span></div>
    <div class="small mb">Days with a simulated packing move: ${d.moved_dates.length ? d.moved_dates.map(x => `<a href="#" data-day="${x}" class="${x === S3.sel.date ? "ok" : ""}">${x.slice(5)}</a>`).join(" · ") : "none in this run"}</div>
    ${changeBox()}
    <div class="metrics">${[SS.metric({l:"Ammonia produced", b:pr.nh3_t_day, unit:"t", d:0, note:"modelled, 51 t/h continuous"}), SS.metric({l:"Urea produced", b:pr.urea_t_day, unit:"t", d:0, note:`target ${fmt(pr.target_t_day)} t/day`}),
      SS.metric({l:"Packed / dispatched", b:pr.packed_t_day, a:pr.dispatch_t_day, unit:"t", d:0, note:d.compliance.dispatch_met ? "dispatch met (simulated)" : "DISPATCH SHORTFALL"}),
      SS.metric({l:"Electricity", b:b.electricity_mwh, unit:"MWh", d:1}), SS.metric({l:"Packing job", b:pk.delivered ? `moved to ${pk.start_hour}:00` : "not moved", note:esc(pk.participation)}),
      SS.metric({l:"BANK-024 max loading", b:100 * d.main_bank.max_loading, unit:"%", d:1, note:d.main_bank.units})].join("")}</div>
    <div class="grid g2"><div class="panel"><h3>Process-wise electrical demand</h3><div class="chart tall"><canvas id="ic1"></canvas></div><div class="chart-foot tiny muted">Ammonia, urea and utility circuits are constant (locked). Packing = 300 kW continuous + the 400 kW supplemental job.</div></div>
      <div class="panel"><h3>Site power: load, solar, grid imports</h3><div class="chart tall"><canvas id="ic2"></canvas></div></div></div>
    <div class="grid g2"><div class="panel"><h3>Packing schedule and product inventory</h3><div class="chart"><canvas id="ic3"></canvas></div>
      ${kvs([["Packing block availability", "available every day (assumed)"], ["Shiftable packing energy", kwh(pk.shiftable_kwh, 0)], ["Shifted (simulated)", kwh(pk.shifted_kwh, 0)], ["Usual start", `${fmt(pk.baseline_start_h, 0)}:00`],
        ["Bulk buffer range (run)", `${fmt(d.compliance.min_bulk_t, 0)}–${fmt(d.compliance.max_bulk_t, 0)} t of 1,000 t`], ["Finished buffer range (run)", `${fmt(d.compliance.min_finished_t, 0)}–${fmt(d.compliance.max_finished_t, 0)} t`],
        ["Dispatch compliance", d.compliance.dispatch_met && d.compliance.buffers_within_0_1000 ? '<span class="ok">met · buffers within limits · close at 500 t</span>' : '<span class="bad">not met</span>']])}</div>
      <div class="panel"><h3>Material, steam and heat balance (${S3.sel.date})</h3><table>${[["NH₃ produced / consumed", `${fmt(b.nh3_produced_t, 0)} / ${fmt(b.nh3_consumed_t, 0)} t`], ["CO₂ feed = recovered + make-up", `${fmt(b.co2_feed_t, 0)} = ${fmt(b.co2_recovered_t, 0)} + ${fmt(b.co2_makeup_t, 0)} t`],
        ["Reaction water", `${fmt(b.reaction_water_t, 0)} t`], ["Natural gas: feed + fuel", `${fmt(b.gas_feed_gj, 0)} + ${fmt(b.gas_fuel_gj, 0)} GJ`], ["Steam", `${fmt(b.steam_t, 0)} t (${fmt(b.steam_use_gj, 0)} GJ useful)`],
        ["Recovered heat / other heat", `${fmt(b.recovered_heat_gj, 0)} / ${fmt(b.other_heat_gj, 0)} GJ`], ["Water allowance", `${fmt(b.water_m3, 0)} m³`]].map(([k, v]) => `<tr><td>${k}</td><td class="n">${v}</td></tr>`).join("")}</table>
        <div class="tiny muted">Steady-state utility and inventory model (no reactor kinetics). Stoichiometry 34 NH₃ + 44 CO₂ → 60 urea + 18 H₂O per 60 parts.</div></div></div>
    <div class="grid g2"><div class="panel"><h3>Energy cost and financial outcome</h3>${kvs([["Gas cost (assumed ₹600/GJ)", rs(c.gas_inr || 0, 0)], ["Grid electricity", rs(c.grid_inr || 0, 0)], ["On-site solar", kwh(c.onsite_solar_kwh, 0)], ["Internal steam (memo)", rs(c.steam_internal_memo_inr || 0, 0)],
        ["Packing wear", rs(c.packing_wear_inr || 0, 0)], ["Incremental gas / steam / shutdown", "₹0 (none results)"]])}
        <h3 class="mt">Facility account, 28 days (base)</h3>${kvs([["Energy + demand saving", rs((e.energy_saving || 0) + (e.demand_saving || 0), 0)], ["Incentive (transfer)", rs(e.incentives || 0, 0)], ["Platform fee", rs(e.fees || 0, 0)], ["Wear", rs(-(e.operating_cost || 0), 0)], ["Net", money(e.net)], ["NPV / payback", `${money(e.npv)} / ${e.payback_years ? fmt(e.payback_years, 1) + " y" : "—"}`]])}
        <div class="tiny muted">Cost figures from the stored daily plant costs (base run); the account follows the active run.</div></div>
      <div class="panel"><h3>Field classification</h3>${kvs(Object.entries(d.fields).map(([k, v]) => [k[0].toUpperCase() + k.slice(1), esc(v)]))}<h3 class="mt">Internal transformers (6.6 kV)</h3><table><tr><th>Circuit</th><th class="n">Needed kVA</th><th class="n">Unit kVA</th><th class="n">Units</th></tr>${d.transformers.map(t => `<tr><td>${t.circuit}</td><td class="n">${fmt(t.needed_kva, 0)}</td><td class="n">${fmt(t.unit_kva)}</td><td class="n">${t.units_including_standby}</td></tr>`).join("")}</table>
        <div class="tiny muted mt">No physical fertiliser facility is connected. Planning demonstrator, not a safety-certified process-control system.</div></div></div>`;
  const s = d.series;
  SS.chart("ic1", {type:"line", data:{labels:HH, datasets:[["Ammonia", s.ammonia_kw, "#8067B2"], ["Urea", s.urea_kw, "#2E7DB7"], ["Utilities", s.utility_kw, "#2A9D9F"], ["Packing", s.packing_kw, "#E58A2B"]].map(([l, v, c]) => ({label:l, data:v, borderColor:c, backgroundColor:c + "55", fill:true, pointRadius:0, borderWidth:1}))},
    options:SS.lineOpts("kW", {scales:{x:{ticks:{maxTicksLimit:12}, grid:{display:false}}, y:{stacked:true, beginAtZero:true, title:{display:true, text:"kW"}}}, plugins:{legend:{position:"bottom"}, ssBands:bands()}})});
  SS.chart("ic2", line([{label:"Plant load (coordinated)", data:s.load_kw, borderColor:"#5B6B78"}, {label:"Solar", data:s.pv_kw, borderColor:SS.COL.sun}, {label:"Grid import, unmanaged", data:s.baseline_grid_kw, borderColor:SS.COL.base, borderDash:[5, 4]}, {label:"Grid import, coordinated", data:s.grid_kw, borderColor:SS.COL.opt}], "kW"));
  SS.chart("ic3", line([{label:"Packing kW", data:s.packing_kw, borderColor:SS.COL.sun}, {label:"Usual packing kW", data:s.packing_baseline_kw, borderColor:"#F4C27F", borderDash:[4, 3]}, {label:"Bulk urea t", data:s.bulk_t, borderColor:SS.COL.base, yAxisID:"y2"}, {label:"Finished product t", data:s.finished_t, borderColor:SS.COL.opt, yAxisID:"y2"}], "kW",
    {scales:{x:{ticks:{maxTicksLimit:12}, grid:{display:false}}, y:{title:{display:true, text:"kW"}}, y2:{position:"right", title:{display:true, text:"t"}, grid:{display:false}}}}));
  $("#id", el).onchange = e => { S3.sel.date = e.target.value; SS.render(); };
  $$("[data-day]", el).forEach(a => a.onclick = e => { e.preventDefault(); S3.sel.date = a.dataset.day; SS.render(); });
};
wrap("customer-industrial", P(industrialView));;

/* ------------------------------------------------------------------ All 300 sites */
wrap("customer-sites", P(async (el, r) => {
  const pf = await S3.c("portfolio", "portfolio"); S3.portfolio = pf;
  el.innerHTML = `<div class="pagehead"><h2>All 300 sites</h2><p class="muted">Every hypothetical site with its network connection from the package (site_master, supply_points, network). Search, filter and open any site's energy plan.</p></div>
    ${runBadge(r)}<div class="metrics">${Object.entries(pf.counts).map(([k, v]) => SS.metric({l:k === "total" ? "Total sites" : CATN[k] || k, b:v})).join("")}${SS.metric({l:"PV installations", b:pf.pv.installations, note:`${fmt(pf.pv.dc_kwp, 1)} kWp`, cls:"sun"})}</div>
    <div class="seg-ctl"><label>Search <input id="ps" value="${esc(S3.sel.q)}" placeholder="site, meter, bank, feeder…"></label><label>Category <select id="pc"><option value="all">all</option>${Object.keys(CAT).map(k => `<option value="${k}" ${S3.sel.cat === k ? "selected" : ""}>${CATN[k]}</option>`).join("")}</select></label>
      <label>Feeder <select id="pfd"><option value="">all</option>${[...new Set(pf.sites.map(s => s.feeder_id))].sort().map(f => `<option ${S3.sel.fdr === f ? "selected" : ""}>${f}</option>`).join("")}</select></label><span class="small muted" id="pn"></span></div>
    <div class="panel"><div class="scroll" style="max-height:640px"><table id="pt"></table></div><div class="tiny muted mt">Provenance: identities and links HYPOTHETICAL; profiles SYNTHETIC; consent and status ASSUMED; shifted energy SIMULATED in run ${esc(r.run_id)}.</div></div>`;
  const draw = () => {
    const q = S3.sel.q.toLowerCase(), rows = pf.sites.filter(s => (S3.sel.cat === "all" || s.category === S3.sel.cat) && (!S3.sel.fdr || s.feeder_id === S3.sel.fdr) &&
      (!q || [s.site_id, s.display, s.meter_id, s.consumer_id, s.bank_id, s.feeder_id, s.substation_id, s.job].join(" ").toLowerCase().includes(q)));
    $("#pn", el).textContent = `${rows.length} of 300`;
    $("#pt", el).innerHTML = `<tr><th>Site</th><th>Category</th><th>Substation › feeder › bank</th><th class="n">PV kWp</th><th>Meter</th><th>Status</th><th>Job</th><th class="n">Shifted (28 d)</th><th class="n">Net ₹ (base)</th></tr>` +
      rows.map(s => `<tr class="click" data-site="${s.site_id}"><td><b>${s.site_id}</b><div class="tiny muted">${esc(s.display)}</div></td><td><span class="badge" style="background:${CAT[s.category]}22;color:${CAT[s.category]}">${s.category}</span></td>
        <td class="small">${s.substation_id} › ${s.feeder_id} › ${s.bank_id}</td><td class="n">${s.dc_kwp ? fmt(s.dc_kwp, 1) : "—"}</td><td class="small">${s.meter_id}</td><td class="small">${esc(s.status)}</td><td class="small">${esc(s.job)} ${fmt(s.job_kw, 1)} kW</td>
        <td class="n">${kwh(s.shifted_kwh)}</td><td class="n">${money(s.net_inr_base)}</td></tr>`).join("");
    $$("[data-site]", el).forEach(t => t.onclick = () => openSite(t.dataset.site)); };
  $("#ps", el).oninput = e => { S3.sel.q = e.target.value; draw(); };
  $("#pc", el).onchange = e => { S3.sel.cat = e.target.value; draw(); };
  $("#pfd", el).onchange = e => { S3.sel.fdr = e.target.value; draw(); };
  draw();
}));

/* ------------------------------------------------------------------ Tomorrow's Energy Plan (replay | day-ahead scenario) */
wrap("customer-tomorrow", P(async (el, r) => {
  const pf = await S3.c("portfolio", "portfolio"); S3.portfolio = pf;
  const o = S3.dayopt || (S3.dayopt = await SS.api("/api/s300/dayahead/options")), pl = S3.sel.plan;
  if (pl.mode === "scenario" && (!pl.fdate || pl.fdate <= o.today)) pl.fdate = o.scenario_default;
  el.innerHTML = `<div class="pagehead"><h2>Tomorrow's Energy Plan</h2><p class="muted">Two separate modes. <b>Historical replay</b> shows a dated day from the Surya300 period (2–29 March 2026). <b>Day-ahead scenario</b> plans a genuine future date from the site's own history and its configured PV system.</p></div>
    ${runBadge(r)}<div class="seg-ctl"><label>Site ${sitePick("tp", pf.sites, pl.site)}</label>
      <div class="toggle"><button data-m="replay" class="${pl.mode === "replay" ? "on" : ""}">Historical replay</button><button data-m="scenario" class="${pl.mode === "scenario" ? "on" : ""}">Day-ahead scenario</button></div>
      ${pl.mode === "replay" ? `<label>Replay date ${dateSel("tdd", pl.date)}</label>` : `<label>Future date <input type="date" id="tfd" min="${o.scenario_default}" value="${pl.fdate}"></label>
      <label>Policy <select id="tpo">${o.modes.map(m => `<option ${pl.policy === m ? "selected" : ""}>${m}</option>`).join("")}</select></label>`}<button class="primary" id="tgo">Show plan</button></div><div id="tout"></div>`;
  $("#tp", el).onchange = e => { pl.site = e.target.value; };
  $$("[data-m]", el).forEach(b => b.onclick = () => { pl.mode = b.dataset.m; SS.render(); });
  if ($("#tdd", el)) $("#tdd", el).onchange = e => { pl.date = e.target.value; };
  if ($("#tfd", el)) $("#tfd", el).onchange = e => { pl.fdate = e.target.value; };
  if ($("#tpo", el)) $("#tpo", el).onchange = e => { pl.policy = e.target.value; };
  const out = $("#tout", el);
  const go = async () => {
    spin(out, pl.mode === "replay" ? "loading the replay day…" : "building the day-ahead scenario (weather, PV, demand history, plan, stress checks)…");
    try {
      if (pl.mode === "replay"){ const d = await S3.get(`site/${pl.site}/day?date=${pl.date}`); replayView(out, d); }
      else { const d = await SS.api("/api/s300/dayahead", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({site_id:pl.site, date:pl.fdate, mode:pl.policy})}); scenarioView(out, d); }
    } catch(e){ out.innerHTML = `<div class="note bad">${esc(e.message)}</div>`; } };
  $("#tgo", el).onclick = go; go();
}));
function replayView(out, d){
  out.innerHTML = `<div class="note warn"><b>HISTORICAL DEMONSTRATION REPLAY · ${esc(d.date)}.</b> ${esc(d.label)} Forecast issued ${esc(d.forecast_issue)}; actual values are synthetic replay values; execution is simulated.</div>
    <div class="grid g2"><div class="panel"><h3>Solar and demand with uncertainty</h3><div class="chart tall"><canvas id="rv1"></canvas></div></div><div class="panel"><h3>Historical operating plan</h3>${kvs([["Site", `${d.site_id} · PV ${fmt(d.dc_kwp, 1)} kWp / inverter ${fmt(d.inverter_kw, 1)} kW`],
      ["Flexible job", `${esc(d.schedule.job)} ${fmt(d.schedule.job_kw, 1)} kW × ${fmt(d.schedule.duration_h, 2)} h (usual ${fmt(d.schedule.baseline_start_h, 0)}:00)`], ["Outcome", `<b>${esc(d.schedule.outcome)}</b>`],
      ["Chosen start", d.schedule.start_hour !== null ? `${d.schedule.start_hour}:00` : "—"], ["Grid import", `${kwh(d.day_totals.baseline_import_kwh)} → ${kwh(d.day_totals.import_kwh)}`], ["Bill", `${rs(d.day_totals.baseline_bill_inr, 2)} → ${rs(d.day_totals.bill_inr, 2)}`],
      ["Verified delivery", "not available"]])}<div class="chart mt"><canvas id="rv2"></canvas></div></div></div>`;
  SS.chart("rv1", line([{label:"Demand d90", data:d.d90, borderColor:"#B9C7D3", borderDash:[2, 3]}, {label:"Demand d50", data:d.d50, borderColor:"#8CA2B5", borderDash:[5, 4]}, {label:"Demand d10", data:d.d10, borderColor:"#B9C7D3", borderDash:[2, 3]},
    {label:"Demand (replay actual)", data:d.load_kw, borderColor:SS.COL.base}, {label:"PV pv50", data:d.pv50, borderColor:"#F4C27F", borderDash:[5, 4]}, {label:"PV (replay actual)", data:d.pv_kw, borderColor:SS.COL.sun}], "kW"));
  SS.chart("rv2", line([{label:"Unmanaged grid", data:d.baseline_grid_kw, borderColor:SS.COL.base}, {label:"Coordinated grid (simulated)", data:d.grid_kw, borderColor:SS.COL.opt}, {label:"Grid spare (stressed)", data:d.grid_spare_kw, borderColor:"#9AA6A0", borderDash:[3, 3]}], "kW"));
}
function scenarioView(out, d){
  const rc = d.recommendation, f = d.finance, s = d.site;
  out.innerHTML = `<div class="note ${d.weather.kind === "forecast" ? "info" : "warn"}"><b>DAY-AHEAD PLANNING SCENARIO · ${esc(d.date)}.</b> ${esc(d.label)} <div class="small">Weather: ${esc(d.weather.label)} Issued ${esc(d.issue_time)}.</div></div>
    <div class="grid g-side"><div class="panel"><h3>Site and plan</h3>${kvs([["Site", `${esc(d.site_id)} · ${esc(s.display)}`], ["Installed PV", `${fmt(s.dc_kwp, 1)} kWp`], ["Inverter capacity", `${fmt(s.inverter_kw, 1)} kW`], ["Battery", s.battery_kwh ? `${fmt(s.battery_kwh, 1)} kWh` : "none"],
      ["Contract limit", kw(s.contract_kw, 1)], ["Connection", `${s.feeder_id} › ${s.bank_id}`], ["Approval", s.approved ? "approved (assumed)" : "not approved"],
      ["Recommendation", rc.recommended ? `<span class="ok">move ${esc(rc.job)} (${fmt(rc.kw, 1)} kW × ${fmt(rc.duration_h, 2)} h) from ${fmt(rc.baseline_start_h, 0)}:00 to ${rc.start_hour}:00</span>` : esc(rc.reason)],
      ["Customer approval", "required before any action (simulated execution only)"]])}
      <h3 class="mt">Conservative financial outcome</h3>${kvs([["Central bill saving", rs(f.central_saving_inr, 2)], ["Stress-case saving", rs(f.stress_saving_inr, 2)], ["Incentive (transfer)", rs(f.incentive_inr, 2)], ["Wear", rs(-f.wear_inr, 2)], ["Conservative net", `<b>${money(f.conservative_net_inr)}</b>`]])}<div class="tiny muted">${esc(f.note)}</div></div>
      <div class="panel"><h3>Solar forecast, demand forecast and uncertainty</h3><div class="chart tall"><canvas id="dv1"></canvas></div><div class="chart-foot tiny muted">PV: ${esc(d.pv_model)}; band: ${esc(d.pv_band)}. Demand: ${esc(d.demand_rule)}; band: ${esc(d.demand_band)}.</div></div></div>
    <div class="grid g2"><div class="panel"><h3>Grid imports and safety reserves</h3><div class="chart"><canvas id="dv2"></canvas></div></div>
      <div class="panel"><h3>Safety net: which plans remain feasible</h3><div class="scroll"><table><tr><th>Case</th><th>Plan feasible?</th></tr>${d.stress.map(x => `<tr><td>${esc(x.case)}<div class="tiny muted">${esc(x.detail)}</div></td><td>${x.feasible ? '<span class="ok">yes</span>' : '<span class="bad">no: restore baseline</span>'}</td></tr>`).join("")}</table></div>
      <h3 class="mt">Start times considered</h3><table><tr><th>Start</th><th>Contract margin</th><th>Opening hours</th><th class="n">Gain</th></tr>${rc.candidates.map(c => `<tr${c.start_hour === rc.start_hour && rc.recommended ? ' class="hl"' : ""}><td>${c.start_hour}:00</td><td>${c.within_contract ? "ok" : "fails"}</td><td>${c.within_opening ? "ok" : "closed"}</td><td class="n">${rs(c.gain_inr, 2)}</td></tr>`).join("")}</table>
      <div class="tiny muted">No equipment or network limit is exceeded to pursue savings; no automatic fallback control is claimed.</div></div></div>`;
  SS.chart("dv1", line([{label:"Demand d90", data:d.d90, borderColor:"#B9C7D3", borderDash:[2, 3]}, {label:"Demand d50 (central)", data:d.d50, borderColor:SS.COL.base}, {label:"Demand d10", data:d.d10, borderColor:"#B9C7D3", borderDash:[2, 3]},
    {label:"Essential", data:d.essential_kw, borderColor:"#5B6B78", borderWidth:1}, {label:"Flexible block (usual)", data:d.flexible_kw, borderColor:SS.COL.purple, borderWidth:1},
    {label:"PV high", data:d.pv90, borderColor:"#F4C27F", borderDash:[2, 3]}, {label:"PV central", data:d.pv50, borderColor:SS.COL.sun}, {label:"PV low", data:d.pv10, borderColor:"#F4C27F", borderDash:[2, 3]}], "kW"));
  SS.chart("dv2", line([{label:"Grid import, baseline", data:d.baseline_grid_kw, borderColor:SS.COL.base}, {label:"Grid import, recommended plan", data:d.grid_kw, borderColor:SS.COL.opt}, {label:"Demand reserve", data:d.reserves.demand_reserve_kw, borderColor:"#8CA2B5", borderDash:[2, 3]},
    {label:"Solar reserve", data:d.reserves.solar_reserve_kw, borderColor:"#F4C27F", borderDash:[2, 3]}, {label:"Grid spare (stressed)", data:d.reserves.grid_spare_kw, borderColor:"#9AA6A0", borderDash:[4, 3]}], "kW"));
}

/* ================================================================== PLANNING & ANALYSIS */
wrap("sim-scenario", P(async (el, r) => {
  const o = S3.runopt || (S3.runopt = await SS.api("/api/s300/run/options")), p = r.params, list = (await SS.api("/api/s300/runs")).runs;
  el.innerHTML = `<div class="pagehead"><h2>Scenario &amp; safety net</h2><p class="muted">One run drives every screen. Change the policy, a stress case or participation and the whole chain is recalculated: sites → banks → feeders → stations → DISCOM → SLDC → stakeholder accounts.</p></div>
    ${runBadge(r)}${changeBox()}<div class="panel tint"><h3>Run inputs</h3><div class="ctlgrid">
      <label>Scheduling policy<select id="sm">${o.modes.map(m => `<option ${p.mode === m ? "selected" : ""}>${m}</option>`).join("")}</select><span class="tiny muted">conservative 45 % · balanced 70 % · cost 90 % participation among selected jobs</span></label>
      <label>Stress / safety-net case<select id="ss">${Object.entries(o.scenarios).map(([k, l]) => `<option value="${k}" ${p.scenario === k ? "selected" : ""}>${k.replace("_", " ")}: ${esc(l)}</option>`).join("")}</select></label>
      <label class="chk"><input type="checkbox" id="sp" ${p.plant ? "checked" : ""}> Ammonia–urea plant packing participates</label>
      <div class="small">Opt-outs: <b>${p.opt_out.length}</b> · equipment unavailable: <b>${p.unavailable.length}</b> · day overrides: <b>${p.overrides.length}</b> ${p.opt_out.length + p.unavailable.length + p.overrides.length ? `<button class="ghost" id="sclr">clear</button>` : ""}<div class="tiny muted">Set these on a site's page.</div></div>
      <div><button class="primary" id="sgo">Recalculate the whole chain</button> <button class="ghost" id="sref">Reference run</button><div class="tiny muted mt" id="smsg">Engine: ${esc(r.engine_note)}</div></div></div></div>
    <div class="metrics">${[SS.metric({l:"Scheduled", b:r.summary.scheduled_kwh, unit:"kWh", d:0}), SS.metric({l:"Delivered (simulated)", b:r.summary.delivered_kwh, unit:"kWh", d:0, cls:"good"}),
      SS.metric({l:"Grid peak", b:r.summary.base_kw, a:r.summary.plan_kw, unit:"kW", d:0, delta:-r.summary.peak_change_kw, dd:"ok"}), SS.metric({l:"Sites with delivery", b:r.summary.sites_with_delivery}),
      SS.metric({l:"Screen", b:r.summary.alerts ? `${r.summary.alerts} alerts` : "within limits", note:`${r.summary.site_contract_exceedances} contract exceedances · ${r.summary.node_violations} node violations`, cls:r.summary.alerts ? "flag" : ""})].join("")}</div>
    <div class="grid g2"><div class="panel"><h3>Checks on this run</h3><table>${r.checks.map(c => `<tr><td>${esc(c.check)}</td><td>${c.ok ? '<span class="ok">pass</span>' : '<span class="bad">FAIL</span>'}</td></tr>`).join("")}</table></div>
      <div class="panel"><h3>Recent runs</h3><div class="scroll" style="max-height:330px"><table><tr><th>Run</th><th>Scenario</th><th class="n">Peak change</th><th></th></tr>${list.map(x => `<tr${x.run_id === r.run_id ? ' class="hl"' : ""}><td><code>${x.run_id}</code><div class="tiny muted">${esc(x.created || "")}</div></td><td class="small">${esc(x.label)}</td><td class="n">${kw(x.summary.peak_change_kw, 1)}</td><td>${x.run_id === r.run_id ? "active" : `<button class="ghost" data-act="${x.run_id}">activate</button>`}</td></tr>`).join("")}</table></div></div></div>`;
  const go = async params => { $("#smsg", el).innerHTML = `<span class="spinner"></span> recalculating 300 sites × 2,688 intervals…`;
    try { await changeAndShow(el, params, ["BANK-001", "FDR-001", "SS-001", "SS-002", "SS-003", "GRID-001"]); SS.render(); } catch(e){ $("#smsg", el).innerHTML = `<span class="bad">${esc(e.message)}</span>`; } };
  $("#sgo", el).onclick = () => go(Object.assign({}, p, {mode:$("#sm", el).value, scenario:$("#ss", el).value, plant:$("#sp", el).checked}));
  $("#sref", el).onclick = () => go({});
  const clr = $("#sclr", el); if (clr) clr.onclick = () => go(Object.assign({}, p, {opt_out:[], unavailable:[], overrides:[]}));
  $$("[data-act]", el).forEach(b => b.onclick = async () => { await SS.api(`/api/s300/run/${b.dataset.act}/activate`, {method:"POST"}); S3.prev = S3.run; await S3.loadRun(true); S3.cache = {}; SS.render(); });
}));

wrap("plan-jobs", P(async (el, r) => {
  const pf = await S3.c("portfolio", "portfolio"), sid = S3.sel.plan.site, s = await S3.c("site:" + sid, `site/${sid}`);
  const days = await Promise.all(S3.status.dates.map(d => S3.c(`sd:${sid}:${d}`, `site/${sid}/day?date=${d}`)));
  el.innerHTML = `<div class="pagehead"><h2>Flexibility Planner · eligible jobs and constraints</h2><p class="muted">The engine considers one intact eligible job per site and day, enumerates starts at 10:00–14:00, and keeps a start only if it respects the contract margin on the stressed forecast, opening hours, approval and the participation holdback. Network limits are checked after aggregation.</p></div>
    ${runBadge(r)}<div class="note small">This is discrete greedy site scheduling with network checks after aggregation, not a global multi-site optimum. Path to network-aware optimisation: feed bank and feeder headroom from the aggregation back as per-interval constraints and re-solve jointly (documented in the handover).</div>
    <div class="seg-ctl"><label>Site ${sitePick("js", pf.sites, sid)}</label></div>
    <div class="grid g2"><div class="panel"><h3>Eligible job</h3>${kvs([["Job", `${esc(s.flexible_job.name)} (${esc(s.flexible_job.asset_id)})`], ["Power × duration", `${fmt(s.flexible_job.kw, 1)} kW × ${fmt(s.flexible_job.duration_h, 2)} h`], ["Usual start", `${fmt(s.flexible_job.baseline_start_h, 0)}:00`],
      ["Candidate starts", s.flexible_job.candidate_starts], ["Approval", esc(s.status)], ["Days scheduled / delivered", `${s.totals.days_scheduled} / ${s.totals.days_delivered} of 28`]])}
      <h3 class="mt">Protected equipment</h3><div class="small">${s.equipment.filter(q => !q.eligible).map(q => esc(q.equipment)).join(" · ")}</div></div>
      <div class="panel"><h3>Day-by-day outcome (28 days)</h3><div class="scroll" style="max-height:360px"><table><tr><th>Date</th><th>Outcome</th><th class="n">Start</th><th class="n">Gain ₹</th><th class="n">Shifted</th></tr>${days.map(d => `<tr><td>${d.date}</td><td class="small">${esc(d.schedule.outcome)}</td><td class="n">${d.schedule.start_hour !== null ? d.schedule.start_hour + ":00" : "—"}</td><td class="n">${fmt(d.schedule.economic_gain_inr, 2)}</td><td class="n">${kwh(d.day_totals.shifted_kwh)}</td></tr>`).join("")}</table></div></div></div>`;
  $("#js", el).onchange = e => { S3.sel.plan.site = e.target.value; SS.render(); };
}));

/* ------------------------------------------------------------------ Run Batch */
async function batchPage(el){
  solo(el);
  try { await S3.loadRun(); } catch(e){ return fail(el, e); }
  const r = S3.run, o = S3.bopt || (S3.bopt = await SS.api("/api/s300/batch/options")), pf = await S3.c("portfolio", "portfolio");
  const st = await SS.api(`/api/s300/batch/stored/${S3.sel.stored || "all"}`), list = (await SS.api("/api/s300/batches")).batches;
  el.innerHTML = `<div class="pagehead"><h2>Run Batch · Surya Nagar 300</h2><p class="muted">Two different things, kept apart: <b>stored comparisons</b> precomputed by the package's scripts/batch.py, and <b>live batches</b> executed now by the application engine.</p></div>
    <div class="panel"><h3>${TAG.stored} Stored comparison: 3 policies × 6 stress cases <select id="bst" class="r"><option value="all">plant participating (batch-all)</option><option value="SITE-300" ${S3.sel.stored === "SITE-300" ? "selected" : ""}>plant opted out (batch-SITE-300)</option></select></h3>
      <div class="note small">${esc(st.kind)} ${esc(st.note)}</div><div class="scroll"><table><tr><th>Policy</th><th>Scenario</th><th class="n">Scheduled</th><th class="n">Delivered</th><th class="n">Grid peak change</th><th class="n">Alerts</th><th>Status</th></tr>
      ${st.comparison.map(x => `<tr><td>${x.mode}</td><td>${x.scenario}</td><td class="n">${kwh(x.scheduled_kwh, 0)}</td><td class="n">${kwh(x.delivered_kwh, 0)}</td><td class="n">${kw(x.peak_change_kw, 1)}</td><td class="n">${x.alerts}</td><td class="small">${esc(x.status)}</td></tr>`).join("")}</table></div></div>
    <div class="panel tint"><h3>${TAG.live} New live batch</h3><div class="ctlgrid">
      <div><div class="small muted">Policies</div>${o.policies.map(m => `<label class="chk"><input type="checkbox" data-bp="${m}" ${m === "balanced" ? "checked" : ""}> ${m}</label>`).join("")}</div>
      <div><div class="small muted">Stress scenarios</div>${Object.keys(o.scenarios).map(k => `<label class="chk"><input type="checkbox" data-bs="${k}" ${k === "standard" || k === "low_solar" ? "checked" : ""}> ${k.replace("_", " ")}</label>`).join("")}</div>
      <div><div class="small muted">Industrial participation</div><label class="chk"><input type="checkbox" data-bi="1" checked> plant packing on</label><label class="chk"><input type="checkbox" data-bi="0"> plant packing off</label>
        <label>Risk mode (economic case)<select id="brk">${o.risk_modes.map(m => `<option ${m === "base" ? "selected" : ""}>${m}</option>`).join("")}</select></label></div>
      <div><label>Participating sites<select id="bsite"><option value="all">all 300 (approved ones participate)</option><option value="Home">homes only</option><option value="Mall">malls only</option><option value="Office">offices only</option><option value="Fertiliser">plant only</option></select></label>
        <label>Report dates<select id="bdate"><option value="all">all 28 days</option>${o.dates.map(d => `<option>${d}</option>`).join("")}</select></label></div>
      <div><button class="primary" id="bgo">Run batch</button><div class="tiny muted mt" id="bmsg">Runs in the background; each combination is a full 300-site execution.</div></div></div></div>
    <div class="panel"><h3>Live batches</h3><div id="blist">${list.length ? `<table><tr><th>Batch</th><th>Status</th><th class="n">Progress</th><th>Created</th><th></th></tr>${list.map(b => `<tr><td><code>${b.batch_id}</code></td><td>${esc(b.status)}</td><td class="n">${b.done}/${b.total}</td><td class="small">${esc(b.created)}</td><td><button class="ghost" data-bv="${b.batch_id}">open</button></td></tr>`).join("")}</table>` : `<div class="muted small">No live batch yet.</div>`}</div><div id="bview" class="mt"></div></div>`;
  $("#bst", el).onchange = e => { S3.sel.stored = e.target.value; batchPage(el); };
  const view = async bid => { const box = $("#bview", el);
    const tick = async () => { const j = await SS.api(`/api/s300/batch/${bid}`);
      box.innerHTML = `<h3>${TAG.live} <code>${bid}</code> · ${esc(j.status)} <span class="r"><a class="btn" href="/api/s300/batch/${bid}/report.csv">Download report (CSV)</a></span></h3><div class="prog small">${j.done}/${j.total} done · ${j.failed} failed${j.seconds ? ` · ${j.seconds} s` : ""}</div>
        <div class="scroll"><table class="cmp"><tr><th>Policy</th><th>Scenario</th><th>Plant</th><th>Status</th><th class="n">Delivered</th><th class="n">Grid peak change</th><th class="n">Max bank loading</th><th class="n">Violations</th><th class="n">DISCOM net ₹</th><th class="n">Aggregator ₹</th><th class="n">Checks</th><th class="n">Stored value (if identical spec)</th></tr>
        ${j.results.map(x => x.status === "failed" ? `<tr><td>${x.policy}</td><td>${x.scenario}</td><td>${x.plant ? "on" : "off"}</td><td class="bad" colspan="9">failed: ${esc(x.error)}</td></tr>` :
          `<tr><td>${x.policy}</td><td>${x.scenario}</td><td>${x.plant ? "on" : "off"}</td><td class="ok">ok</td><td class="n">${kwh(x.delivered_kwh, 0)}</td><td class="n">${kw(x.grid_peak_change_kw, 1)}</td><td class="n">${pct(x.max_bank_loading)}</td><td class="n">${x.node_violations + x.site_exceedances}</td><td class="n">${money(x.discom_net_inr)}</td><td class="n">${money(x.aggregator_net_inr)}</td><td class="n">${x.checks_passed}/${x.checks_total}</td><td class="n small">${x.stored_peak_change_kw !== undefined ? `${kw(x.stored_peak_change_kw, 1)} (Δ ${fmt(x.diff_vs_stored_kw, 6)})` : "—"}</td></tr>`).join("")}</table></div>`;
      if (!j.status.startsWith("completed")) setTimeout(tick, 1500); };
    await tick(); };
  $$("[data-bv]", el).forEach(b => b.onclick = () => view(b.dataset.bv));
  $("#bgo", el).onclick = async () => {
    const sel = $("#bsite", el).value, sites = sel === "all" ? [] : pf.sites.filter(s => s.category === sel).map(s => s.site_id), dd = $("#bdate", el).value;
    const body = {policies:$$("[data-bp]:checked", el).map(c => c.dataset.bp), scenarios:$$("[data-bs]:checked", el).map(c => c.dataset.bs), plant:$$("[data-bi]:checked", el).map(c => c.dataset.bi === "1"),
      sites, dates:dd === "all" ? [] : [dd], risk:$("#brk", el).value};
    try { const j = await SS.api("/api/s300/batch", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)}); $("#bmsg", el).textContent = `submitted ${j.batch_id} (${j.total} combinations)`; view(j.batch_id); }
    catch(e){ $("#bmsg", el).innerHTML = `<span class="bad">${esc(e.message)}</span>`; } };
}

/* ------------------------------------------------------------------ Impact and stakeholder accounts */
wrap("impact-summary", P(async (el, r) => {
  const [n, pf] = await Promise.all([S3.c("network", "network"), S3.c("portfolio", "portfolio")]);
  const byCat = Object.keys(CAT).map(k => { const s = pf.sites.filter(x => x.category === k); return [k, s.length, s.reduce((a, x) => a + x.shifted_kwh, 0), s.reduce((a, x) => a + (x.net_inr_base || 0), 0)]; });
  el.innerHTML = `<div class="pagehead"><h2>Impact summary · run ${esc(r.run_id)}</h2><p class="muted">Energy, network and customer impact of this run over the 28-day historical period. Simulated, not field-verified.</p></div>${runBadge(r)}
    <div class="grid g2"><div class="panel"><h3>Energy moved by category</h3><table><tr><th>Category</th><th class="n">Sites</th><th class="n">Shifted (simulated)</th><th class="n">Participants' net ₹ (base)</th></tr>${byCat.map(([k, c, e, m]) => `<tr><td>${CATN[k]}</td><td class="n">${c}</td><td class="n">${kwh(e, 0)}</td><td class="n">${money(m)}</td></tr>`).join("")}</table>
      <div class="tiny muted">The plant's packing job is a large share of moved energy: with plant participation off, the same policy shifts about 28,911 kWh and the grid peak benefit falls from 674.9 to 261.6 kW (stored and live runs agree).</div></div>
      <div class="panel"><h3>Network impact (peak change per node, 28 days)</h3><div class="chart tall"><canvas id="ic"></canvas></div></div></div>`;
  const nn = n.nodes.filter(x => x.run.peak_reduction_kw > 0.01);
  SS.chart("ic", {type:"bar", data:{labels:nn.map(x => x.node_id), datasets:[{label:"Peak reduction kW", data:nn.map(x => x.run.peak_reduction_kw), backgroundColor:SS.COL.opt}]}, options:{maintainAspectRatio:false, indexAxis:"y", plugins:{legend:{display:false}}, scales:{x:{type:"logarithmic", title:{display:true, text:"kW (log scale)"}}}}});
}));
wrap("impact-stakeholders", P(async (el, r) => {
  const sc = S3.sel.case || "base", f = await S3.c("fin:" + sc, `finance?scenario=${sc}`), x = f.discom_explained, L = f.ledger;
  el.innerHTML = `<div class="pagehead"><h2>Stakeholder accounts</h2><p class="muted">Seven separate accounts from the same run. Transfers (incentives, fees) are kept apart from economic value; stakeholder gross values are never added together.</p></div>
    ${runBadge(r)}<div class="seg-ctl"><div class="toggle">${["low","base","high"].map(k => `<button data-c="${k}" class="${sc === k ? "on" : ""}">${k} (×${f.cases[k]})</button>`).join("")}</div><span class="small muted">${esc(f.assumptions_source)}</span></div>
    ${Object.keys(f.changed).length ? `<div class="note warn"><b>Financial assumptions changed from the Surya300 values:</b> ${Object.values(f.changed).map(c => `${esc(c.label)} ${c.default} → <b>${c.value}</b>`).join("; ")}.</div>` : ""}
    <div class="panel"><div class="scroll"><table><tr><th>Account</th><th class="n">Electricity savings</th><th class="n">Demand-charge savings</th><th class="n">Incentives</th><th class="n">Platform fees</th><th class="n">Avoided / system value</th><th class="n">Operating cost / wear</th><th class="n">Net (28 d)</th><th class="n">Capital</th><th class="n">NPV</th><th class="n">IRR</th><th class="n">Payback</th><th class="n">Break-even ₹/yr</th></tr>
      ${Object.values(f.accounts).map(a => `<tr><td><b>${esc(a.account)}</b> <span class="tiny muted">${a.n > 1 ? a.n + " sites" : ""}</span><div class="tiny muted">solar value memo ${rs(a.solar_value_memo, 0)}</div></td><td class="n">${money(a.energy_saving)}</td><td class="n">${money(a.demand_saving)}</td><td class="n">${money(a.incentives)}</td><td class="n">${money(a.fees)}</td><td class="n">${money(a.avoided_value)}</td><td class="n">${rs(a.operating_cost, 0)}</td>
        <td class="n"><b>${money(a.net)}</b></td><td class="n">${rs(a.capital, 0)}</td><td class="n">${money(a.npv)}</td><td class="n">${a.irr === null ? "undefined" : pct(a.irr)}</td><td class="n">${a.payback_years ? fmt(a.payback_years, 1) + " y" : "—"}</td><td class="n">${a.break_even_additional_annual_inr ? rs(a.break_even_additional_annual_inr, 0) : "—"}</td></tr>`).join("")}</table></div>
      <div class="tiny muted mt">${esc(f.note)} Horizon ${f.horizon.years} years at ${pct(f.horizon.discount, 0)}.</div></div>
    <div class="grid g2"><div class="panel negpanel"><h3>Why the DISCOM result is negative (${sc})</h3><table class="bridge">${[["Avoided procurement", x.avoided_procurement], ["Lost energy revenue", x.lost_energy_revenue], ["Lost demand revenue", x.lost_demand_revenue], ["Incentives paid (transfer)", x.incentives_paid], ["Programme expenses", x.programme_expenses]].map(([l, v]) => `<tr><td>${l}</td><td class="n">${money(v)}</td></tr>`).join("")}
        <tr class="tot"><td><b>Net cash, 28 days</b></td><td class="n"><b>${money(x.net_cash_28_days)}</b></td></tr><tr><td>Break-even: additional annual value needed</td><td class="n">${money(x.break_even_additional_annual_inr)}</td></tr></table>
        <div class="tiny muted mt">Computed from run ${esc(r.run_id)}; the reference run reproduces the package's −₹45,711.42 exactly.</div></div>
      <div class="panel"><h3>Value-flow ledger</h3>${kvs([["Incentives paid by DISCOM", rs(L.incentives_paid_by_discom, 2)], ["… received by participants", rs(L.incentives_received_by_participants, 2)], ["Fees paid by participants", rs(L.fees_paid_by_participants, 2)], ["… received by the aggregator", rs(L.fees_received_by_aggregator, 2)],
        ["Transfer residual", rs(L.transfer_residual, 2)], ["Economic value: avoided procurement", rs(L.economic_value.avoided_procurement, 0)], ["Illustrative SLDC value", rs(L.economic_value.sldc_illustrative, 0)]])}<div class="tiny muted mt">${esc(L.not_additive)} ${esc(L.economic_value.note)}</div></div></div>
    <div class="panel tint"><h3>Inspect the assumptions</h3><div class="pgrid">${f.assumptions.map(a => `<label>${esc(a.label)}<input type="number" step="any" data-fa="${a.key}" value="${a.value}"><span class="tiny ${a.changed ? "warn" : "muted"}">${a.changed ? "changed · " : ""}Surya300: ${a.default}</span></label>`).join("")}</div>
      <div class="mt"><button class="primary" id="fgo">Recalculate with these assumptions</button> <button class="ghost" id="fre">Restore Surya300 assumptions</button> <span id="fmsg" class="tiny muted">Changes are recorded in the run and flagged on every financial screen.</span></div></div>`;
  $$("[data-c]", el).forEach(b => b.onclick = () => { S3.sel.case = b.dataset.c; SS.render(); });
  const go = async fin => { $("#fmsg", el).innerHTML = `<span class="spinner"></span> recalculating…`; try { await S3.setRun(Object.assign({}, r.params, {finance:fin})); SS.render(); } catch(e){ $("#fmsg", el).innerHTML = `<span class="bad">${esc(e.message)}</span>`; } };
  $("#fgo", el).onclick = () => { const fin = {}; $$("[data-fa]", el).forEach(i => { const a = f.assumptions.find(q => q.key === i.dataset.fa); if (+i.value !== a.default) fin[i.dataset.fa] = +i.value; }); go(fin); };
  $("#fre", el).onclick = () => go({});
}));

/* ------------------------------------------------------------------ Renewable */
wrap("re-solar", P(async (el, r) => {
  const [pf, sl] = await Promise.all([S3.c("portfolio", "portfolio"), S3.c(`sldc:${S3.sel.date}`, `sldc?date=${S3.sel.date}`)]);
  const byCat = Object.keys(CAT).map(k => { const s = pf.sites.filter(x => x.category === k); return [k, s.filter(x => x.dc_kwp > 0).length, s.reduce((a, x) => a + x.dc_kwp, 0), s.reduce((a, x) => a + x.ac_kw, 0)]; });
  el.innerHTML = `<div class="pagehead"><h2>Solar &amp; renewable use · Surya Nagar 300</h2><p class="muted">112 hypothetical rooftop installations (18,059.5 kWp). Direct PV serves load first, then storage before 17:00, then export or curtailment. Flexible jobs move into 10:00–14:00 to use the lower tariff and the solar hours.</p></div>${runBadge(r)}
    <div class="seg-ctl"><label>Date ${dateSel("rd", S3.sel.date)}</label></div>
    <div class="grid g2"><div class="panel"><h3>Installed PV by category</h3><table><tr><th>Category</th><th class="n">Installations</th><th class="n">kWp DC</th><th class="n">kW AC</th></tr>${byCat.map(([k, n, d, a]) => `<tr><td>${CATN[k]}</td><td class="n">${n}</td><td class="n">${fmt(d, 1)}</td><td class="n">${fmt(a, 1)}</td></tr>`).join("")}</table>
      <div class="tiny muted">500 W modules at 2.6 m² each, 20° south, DC/AC 1.2, 12 % losses, 96.5 % conversion; inverter clipping before export limits (package method).</div></div>
      <div class="panel"><h3>Network solar and demand, ${S3.sel.date}</h3><div class="chart"><canvas id="rs1"></canvas></div></div></div>
    <div class="note small">Market procurement, BESS comparison and adoption studies remain on the earlier demonstration network: choose it in the header's network selector to see them.</div>`;
  SS.chart("rs1", line([{label:"Solar after curtailment", data:sl.solar_kw, borderColor:SS.COL.sun}, {label:"Coordinated demand at GRID-001", data:sl.coordinated_kw, borderColor:SS.COL.opt}, {label:"Unmanaged", data:sl.baseline_kw, borderColor:SS.COL.base, borderDash:[4, 3]}], "kW"));
  $("#rd", el).onchange = e => { S3.sel.date = e.target.value; SS.render(); };
}));

/* ------------------------------------------------------------------ Verification & Evidence */
wrap("ev-data", P(async (el, r) => {
  const st = await SS.api("/api/s300/status"), pr = await SS.api("/api/s300/reference-proof"); S3.status = Object.assign(S3.status || {}, st);
  let an = null; try { an = await SS.api("/api/s300/perf/annual"); } catch(e){ an = {error:e.message}; }
  const i = st.integrity || {};
  el.innerHTML = `<div class="pagehead"><h2>Data source &amp; validation</h2><p class="muted">The application reads the Surya300 package read-only through DuckDB and Parquet. It never writes to the package and never substitutes legacy values when the package is missing.</p></div>
    <div class="grid g2"><div class="panel"><h3>Package</h3>${kvs([["Location (SURYASETU_DATA_ROOT)", `<code>${esc(st.root)}</code>`], ["Run", esc(st.run_id)], ["Package version / seed", `${esc(st.package_version)} / ${st.seed}`], ["Period", `${st.period.start} → ${st.period.end} (${esc(st.period.timezone)}, ${esc(st.period.interval)})`],
      ["Meter rows", st.meter_rows.toLocaleString("en-IN")], ["Read-only", st.read_only ? "yes" : "no"], ["Manifest integrity", `${esc(i.state)}${i.files ? ` · ${i.ok}/${i.files} files match SHA-256` : ""}${i.mismatched && i.mismatched.length ? ` · mismatched: ${esc(i.mismatched.join(", "))}` : ""}`],
      ["Package validation", `${esc(st.validation.tests)} · ${(st.validation.checks || []).length} checks`], ["Default network", esc(st.default_provider)], ["Legacy public data downloaded", st.legacy.public_data_downloaded ? "yes" : "no (legacy pages need data\\fetch_data.ps1)"]])}
      <div class="tiny muted mt">${esc(st.provenance)}</div></div>
      <div class="panel"><h3>Engine reproduces the stored run</h3>${kvs([["Site grid kW, max |difference|", fmt(pr.site_grid_kw_max_abs_diff, 9)], ["Site coordinated kW, max |difference|", fmt(pr.site_coordinated_kw_max_abs_diff, 9)], ["Economics net, max |difference| (909 rows)", fmt(pr.economics_net_max_abs_diff, 9)],
        ["Shifted energy", `${kwh(pr.shifted_kwh, 1)} (stored ${kwh(pr.stored_shifted_kwh, 1)})`], ["Result", pr.reproduces_stored_run ? '<span class="ok">identical: live runs use the documented method</span>' : '<span class="bad">DIFFERS</span>']])}
      <h3 class="mt">Package checks (checks.json)</h3><div class="small">${Object.entries(st.checks.assertions).map(([k, v]) => `${esc(k)}: <b>${esc(v)}</b>`).join(" · ")}</div>
      <h3 class="mt">Annual volume dataset (performance option only)</h3><div class="small">${an.error ? `<span class="muted">${esc(an.error)}</span>` : `${an.parts} Parquet parts · ${an.rows.toLocaleString("en-IN")} rows counted in ${an.count_seconds} s. ${esc(an.note)}`}</div></div></div>`;
}));
wrap("ev-forecast", P(async (el, r) => {
  const f = await SS.api("/api/s300/forecast");
  el.innerHTML = `<div class="pagehead"><h2>Forecast benchmark (Surya300, chronological)</h2><p class="muted">${esc(f.method)}</p></div><div class="note warn"><b>Limitations.</b><ul class="tight">${f.limitations.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>
    <div class="panel"><h3>Held-out and selection results by category</h3><div class="scroll"><table><tr><th>Category</th><th>Split</th><th>Method</th><th class="n">MAE kW</th><th class="n">RMSE kW</th><th class="n">WAPE</th><th class="n">Bias kW</th><th class="n">Daily peak error kW</th><th class="n">±22 % coverage</th><th>Selected</th></tr>
      ${f.model_trials.map(m => `<tr${m.selected ? ' class="hl"' : ""}><td>${m.category}</td><td>${m.split}</td><td>${m.method}</td><td class="n">${fmt(m.mae_kw, 3)}</td><td class="n">${fmt(m.rmse_kw, 3)}</td><td class="n">${pct(m.wape)}</td><td class="n">${fmt(m.bias_kw, 3)}</td><td class="n">${fmt(m.daily_peak_error_kw, 2)}</td><td class="n">${pct(m.coverage)}</td><td>${m.selected ? "yes" : ""}</td></tr>`).join("")}</table></div>
      <div class="tiny muted">Category-mean metrics; site-level errors are in the next table and differ. Plant figures are mechanical (demand repeats by construction).</div></div>
    <div class="panel"><h3>Site-level error summary (performance.csv)</h3><table><tr><th>Category</th><th class="n">Mean kW</th><th class="n">Forecast MAE kW</th><th class="n">Solar MAE kW</th><th class="n">Demand band coverage</th><th class="n">Solar coverage</th></tr>${f.performance.map(p => `<tr><td>${p.category}</td><td class="n">${fmt(p.mean_kw, 2)}</td><td class="n">${fmt(p.forecast_mae_kw, 3)}</td><td class="n">${fmt(p.solar_mae_kw, 3)}</td><td class="n">${pct(p.coverage)}</td><td class="n">${pct(p.solar_coverage)}</td></tr>`).join("")}</table></div>`;
}));
wrap("ev-run", P(async (el, r) => {
  el.innerHTML = `<div class="pagehead"><h2>Run record &amp; checks</h2></div>${runBadge(r)}<div class="grid g2"><div class="panel"><h3>Run</h3>${kvs([["Run ID", `<code>${esc(r.run_id)}</code>`], ["Kind", esc(r.kind)], ["Label", esc(r.label)], ["Created", esc(r.created || "")], ["Data", `${esc(r.data_run)} v${esc(r.package_version)}`], ["Period", r.period.join(" → ")],
      ["Stress case", esc(r.stress)], ["Stored equivalent", esc(r.stored_equivalent || "none (new scenario)")], ["Engine", esc(r.engine_note)]])}<pre class="small">${esc(JSON.stringify(r.params, null, 1))}</pre></div>
    <div class="panel"><h3>Checks</h3><table>${r.checks.map(c => `<tr><td>${esc(c.check)}</td><td>${c.ok ? '<span class="ok">pass</span>' : '<span class="bad">FAIL</span>'}</td></tr>`).join("")}</table><h3 class="mt">Provenance</h3>${kvs(Object.entries(r.provenance).map(([k, v]) => [k, esc(v)]))}</div></div>`;
}));
wrap("ev-limits", P(async (el, r) => {
  el.innerHTML = `<div class="pagehead"><h2>Assumptions &amp; limitations (Surya Nagar 300)</h2></div><div class="panel"><ul>${[
    "All sites, coordinates, consent, tariffs, asset values and conditions are hypothetical design assumptions. No real customer, network or plant is represented.",
    "No measured, anonymised-source or verified-delivery data: verified flexibility is not available anywhere in the product.",
    "Scheduling is discrete greedy site scheduling with network checks after aggregation, not a global constrained optimum. Demand charges enter realised economics, not the ranking objective.",
    "Losses use a proxy (1.5 / 1 / 0.5 / 0.3 % of absolute net flow); no fault level, impedance, protection, harmonics, unbalance or LV voltage study exists.",
    "The transformer thermal figure is an assumed screen, not oil temperature or insulation life.",
    "Forecast bands are uncalibrated scenario bands; household coverage is about 54 %; plant zero error is mechanical.",
    "March 2026 data are historical demonstration replay; day-ahead scenarios for future dates are not field-validated forecasts. Without a live weather feed the scenario uses the package's simulated cloud distribution.",
    "The ammonia–urea facility is a steady-state utility and inventory model; only the 400 kW, two-hour packing job moves. No safety approval or process-control instruction is implied.",
    "Financial values are assumed INR scenarios; incentives and fees are transfers; the SLDC 0.25 ₹/kWh value is illustrative and may overlap avoided procurement.",
    "The annual dataset is a volume stress test with resets at batch boundaries, not a continuous annual forecast validation.",
    "No DISCOM, SLDC or GRID-INDIA connection and no authority to dispatch generation or control equipment."].map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>`;
}));

/* ------------------------------------------------------------------ boot: network selector, default provider */
const origBoot = SS.boot;
SS.boot = async () => {
  let st = null;
  try { st = await SS.api("/api/s300/status"); } catch(e){ st = {available:false, error:e.message, default_provider:"surya300"}; }
  if (st.available){ try { st.dates = (await SS.api("/api/s300/run/options")).dates; } catch(e){ st.dates = []; } }
  S3.status = st;
  const saved0 = SS.store.get("ds");
  SS.state.ds = saved0 || (st.default_provider === "legacy" ? "fullsite" : DS); applyNav();
  await origBoot();
  const sel = $("#dsSel"); const legacyOpts = sel.innerHTML;
  sel.innerHTML = `<option value="${DS}">Surya Nagar 300 (hypothetical, 300 sites)${st.available ? "" : " · data missing"}</option>` + legacyOpts;
  const saved = SS.store.get("ds");
  SS.state.ds = saved && [...sel.options].some(o => o.value === saved) ? saved : (st.default_provider === "legacy" && sel.options.length > 1 ? sel.options[1].value : DS);
  sel.onchange = e => { SS.state.ds = e.target.value; SS.store.set("ds", SS.state.ds); applyNav(); SS.route(); };
  applyNav(); SS.route();
};
S3.ui = {line, kvs, funnelRows, runBadge, money, kw, kwh, mwh, pct, CAT, CATN, TAG, tagS, dateSel, spin, fail, replayView, scenarioView,
  P, solo, wrap, legacyInto, changeBox, openNode, openSite, industrialView, sitePick, bands, applyNav, NAV300, LEG, on, DS, batchPage};
})();
