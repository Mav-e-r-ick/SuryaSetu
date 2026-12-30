/* SuryaSetu product experience (Surya Nagar 300 network): landing page, three stakeholder portals, four Consumer facility
   workspaces with the recommendation and approval lifecycle, a deterministic Energy Assistant, the System Impact panel,
   DISCOM and SLDC workspaces, the Integration Centre and a guided demonstration.
   Everything reads /api/s300/* for the active run; every decision creates a new engine run (new run ID) that all portals
   show. Nothing here is a static mock-up: no figure is typed into this file. */
"use strict";
(() => {
const {$, $$, fmt, sgn, rs, esc} = SS;
const S3 = SS.S3, U = S3.ui;
const {line, kvs, money, kw, kwh, mwh, pct, CATN, TAG, dateSel, spin, runBadge, funnelRows, on} = U;
const HH = SS.HH;
S3.sel.date = "2026-03-26";                         // the package's own replay day; the demo homes await approval on it
S3.sel.fac = {home:"SITE-001", industry:"SITE-300", commercial:"SITE-281", office:"SITE-291"};
S3.sel.tab = {};
const FAC = {home:{cat:"Home", title:"Home", icon:"home"}, industry:{cat:"Fertiliser", title:"Industry", icon:"factory"},
  commercial:{cat:"Mall", title:"Commercial · shopping mall", icon:"mall"}, office:{cat:"Office", title:"Office building", icon:"office"}};

/* ------------------------------------------------------------------ icons (inline, 24 px stroke) */
const P_ = {
  home:"M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z", factory:"M3 21V10l6 4V10l6 4V6h6v15zM7 17h2M12 17h2M17 17h2",
  mall:"M4 7h16l-1 13H5zM8 7a4 4 0 0 1 8 0", office:"M5 21V4h10v17M15 9h4v12M8 8h4M8 12h4M8 16h4M3 21h18",
  ev:"M5 21V5a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v16M3 21h14M15 9h2a2 2 0 0 1 2 2v5a1.5 1.5 0 0 0 3 0V8l-3-3M9 7l-2 4h4l-2 4",
  pump:"M4 20h16M7 20V9h7v11M14 12h3a2 2 0 0 1 2 2v1M10 5v4M8 5h4", fridge:"M6 3h12v18H6zM6 10h12M9 6v2M9 13v3",
  ac:"M3 5h18v7H3zM6 9h12M7 15c0 2-1 3-2 4M12 15v4M17 15c0 2 1 3 2 4", geyser:"M8 3h8a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM12 9c-1.5 2-1.5 3 0 4.5S13.5 16 12 18",
  solar:"M3 18l3-10h12l3 10zM9 8l-1 10M15 8l1 10M4.5 13h15M12 2v2M5 3l1 1.5M19 3l-1 1.5", battery:"M4 7h14v10H4zM18 10h2v4h-2M7 10l-1 4M10 10v4M13 10l1 4",
  bulb:"M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9V16h7v-2.1A6 6 0 0 0 12 3z", washer:"M5 3h14v18H5zM5 7h14M12 17a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7z",
  chiller:"M12 2v20M4.5 6.5l15 11M19.5 6.5l-15 11M9 4l3 2 3-2M9 20l3-2 3 2", fan:"M12 12m-2 0a2 2 0 1 0 4 0 2 2 0 1 0-4 0M12 10c0-4 1-6 4-6M14 12c4 0 6 1 6 4M12 14c0 4-1 6-4 6M10 12c-4 0-6-1-6-4",
  lift:"M5 3h14v18H5zM12 3v18M8 9l1.5-2L11 9M13 15l1.5 2 1.5-2", escalator:"M3 20h5l8-12h5M7 14v-3M11 9V6",
  server:"M4 4h16v6H4zM4 14h16v6H4zM8 7h.01M8 17h.01", shield:"M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z",
  water:"M12 3c-4 5-6 8-6 11a6 6 0 0 0 12 0c0-3-2-6-6-11z", gear:"M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19 12l2-1-1-3-2 .5-1.5-1.5.5-2-3-1-1 2h-2l-1-2-3 1 .5 2L6 7.5 4 7 3 10l2 1v2l-2 1 1 3 2-.5 1.5 1.5-.5 2 3 1 1-2h2l1 2 3-1-.5-2 1.5-1.5 2 .5 1-3-2-1z",
  pkg:"M3 7l9-4 9 4v10l-9 4-9-4zM3 7l9 4 9-4M12 11v10", flame:"M12 21c-4 0-6-3-6-6 0-4 4-6 4-10 3 2 4 5 4 7 1-1 1.5-2 1.5-3 2 2 2.5 4 2.5 6 0 3-2 6-6 6z",
  wind:"M3 8h11a3 3 0 1 0-3-3M3 12h15a3 3 0 1 1-3 3M3 16h7", grid:"M12 2l4 6H8zM9 8l-3 14M15 8l3 14M7 14h10M6 18h12", discom:"M4 20V9l8-5 8 5v11M9 20v-6h6v6M4 12h16",
  sldc:"M3 17l5-6 4 4 5-8 4 5M3 21h18", chat:"M4 5h16v11H9l-5 4z", check:"M5 12l5 5 9-10", plug:"M9 3v5M15 3v5M7 8h10v4a5 5 0 0 1-10 0zM12 17v4",
  play:"M7 4l13 8-13 8z", reset:"M4 4v6h6M4.5 15a8 8 0 1 0 1.5-9L4 10"};
const ic = (k, cls = "") => `<svg class="ic ${cls}" viewBox="0 0 24 24" aria-hidden="true"><path d="${P_[k] || P_.gear}"/></svg>`;
const EQIC = {"EV charger":"ev", "EV chargers":"ev", "Water pump":"pump", "Pumps":"pump", "Refrigerator":"fridge", "Refrigeration":"fridge",
  "Auxiliary refrigeration":"chiller", "AC":"ac", "Geyser":"geyser", "Washer":"washer", "Lighting and sockets":"bulb", "Lighting":"bulb",
  "Storage inverter":"battery", "Chiller":"chiller", "Tower fans":"fan", "AHU":"fan", "Lifts":"lift", "Escalators":"escalator", "IT":"server",
  "Safety and ventilation":"shield", "Controls and safety":"shield", "Water treatment":"water", "Cooling water":"water", "Water and demineralisation":"water",
  "Effluent":"water", "Instrument air":"wind", "Boiler feed and steam":"flame", "Packing":"pkg", "Continuous packing":"pkg"};
const PROCESS = {"Ammonia process":["Feed preparation","Reforming","Shift and CO2 removal","Methanation","Syngas compression auxiliaries","Synthesis circulation","NH3 refrigeration","Separation and storage"],
  "Urea process":["CO2 compression","Carbamate and synthesis pumps","Stripping and recycle","Evaporation","Granulation"],
  "Utilities and safety":["Boiler feed and steam","Cooling water","Instrument air","Water and demineralisation","Effluent","Controls and safety","Auxiliary refrigeration"],
  "Packing and dispatch":["Continuous packing","Packing"]};
const BLDG = {"HVAC and comfort":["Chiller","Tower fans","AHU","Pumps"], "Lighting and power":["Lighting","IT"], "Vertical transport":["Lifts","Escalators"],
  "Refrigeration":["Refrigeration"], "Life safety":["Safety and ventilation"], "Water":["Water treatment"], "EV charging":["EV chargers"]};
const HOME = {"Flexible":["EV charger","Washer","Water pump"], "Comfort and hot water":["AC","Geyser"], "Essential":["Refrigerator","Lighting and sockets"], "Storage":["Storage inverter"]};

/* ------------------------------------------------------------------ small helpers */
const toast = t => { const d = document.createElement("div"); d.className = "toast"; d.innerHTML = t; document.body.appendChild(d); setTimeout(() => d.remove(), 5200); };
const post = (p, body) => SS.api(`/api/s300/${p}${p.includes("?") ? "&" : "?"}${S3.role().slice(1)}`, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body || {})});
const STC = {"Awaiting approval":"o", "Proposed":"o", "Approved in demonstration":"g", "Modified":"p", "Rejected":"r", "Scheduled in simulation":"g",
  "Infeasible":"r", "No recommendation":"n"};
const stPill = s => `<span class="pill ${STC[s] || "n"}">${esc(s)}</span>`;
const sec = key => { let el = document.getElementById(key); if (!el){ el = document.createElement("section"); el.className = "page"; el.id = key; $("main").appendChild(el); } return el; };
const reg = (key, fn) => { sec(key); U.wrap(key, U.P(fn)); };
const afterRun = r => { S3.prev = S3.run; S3.run = r; S3.cache = {}; SS.renderHeader(); tourStamp(); };

/* ------------------------------------------------------------------ navigation for the Surya Nagar 300 product */
const N = U.NAV300, keep = {sim:N.sim, plan:N.plan, batch:N.batch, impact:N.impact, re:N.re, ev:N.ev};
Object.keys(N).forEach(k => delete N[k]);
Object.assign(N, {start:[["welcome","Welcome"]],
  customer:[["commercial","Commercial"],["industry","Industry"],["office","Office"]],
  ops:[["overview","Overview"],["explorer","Network map"],["transformer","Transformers"],["feeder","Feeders"],["flex","Flexibility"],["demand","Demand & procurement"],["discom","Financial performance"],["portfolio","Customer portfolio"]],
  sldc:[["system","System overview"],["supply","Supply-mix scenario"],["flex","Aggregated flexibility"],["compare","Scenario comparison"]],
  integ:[["centre","Integration Centre"]]}, keep);
/* A modelled home of the network opens from DISCOM Operations (network map, customer portfolio); it is not a Consumer
   Portal workspace: households use SuryaSetu Home. */
SS.HIDDEN = Object.assign(SS.HIDDEN || {}, {"customer-home":1});
const ALIAS = {"customer/sites":"ops/portfolio", "customer/industrial":"customer/industry", "customer/tomorrow":"customer/commercial", "ops/sldc":"sldc/system"};
const PLAN_AREAS = ["sim","plan","batch","impact","re"];
const LABELS = {s300:{customer:"Consumer Portal", ops:"DISCOM Operations"}, legacy:{customer:"Customer & Plan", ops:"Operations"}};
function decorateAreas(){
  const box = $("#areas"); if (!box) return;
  if (!$('[data-area="start"]', box)){
    box.insertAdjacentHTML("afterbegin", `<button data-area="start">Home</button>`);
    $('[data-area="customer"]', box).insertAdjacentHTML("afterend", `<button data-area="sldc">SLDC System View</button>`);
    $('[data-area="ops"]', box).after($('[data-area="customer"]', box)); $('[data-area="start"]', box).after($('[data-area="customer"]', box));
    $('[data-area="customer"]', box).after($('[data-area="ops"]', box)); $('[data-area="ops"]', box).after($('[data-area="sldc"]', box));
    const grp = $(".grp", box); grp.outerHTML = `<button class="more" id="moreBtn" type="button">Planning &amp; analysis ▾</button>`;
    $('[data-area="ev"]', box).insertAdjacentHTML("beforebegin", `<button data-area="integ">Integration Centre</button>`);
    $$("#areas button[data-area]").forEach(b => b.onclick = () => SS.go(b.dataset.area, SS.NAV[b.dataset.area][0][0]));
    $("#moreBtn").onclick = () => { S3.sel.more = !S3.sel.more; decorateAreas(); };
    $(".brand").onclick = () => { if (on()) SS.go("start", "welcome"); };
  }
  const s300 = on(), L = LABELS[s300 ? "s300" : "legacy"];
  $('[data-area="customer"]', box).textContent = L.customer; $('[data-area="ops"]', box).textContent = L.ops;
  ["start","sldc","integ"].forEach(a => $(`[data-area="${a}"]`, box).hidden = !s300);
  const open = !s300 || S3.sel.more || PLAN_AREAS.includes(SS.state.area);
  $("#moreBtn").hidden = !s300; $("#moreBtn").textContent = open && s300 ? "Planning & analysis ▴" : "Planning & analysis ▾";
  PLAN_AREAS.forEach(a => $(`[data-area="${a}"]`, box).hidden = !open);
  $(".brand span").textContent = s300 ? "Distributed Energy Intelligence and Flexibility Orchestration" : "Distribution-level flexibility orchestration";
}
const origRoute = SS.route;
SS.route = () => {
  const h = location.hash.replace(/^#/, "");
  if (on()){
    if (!h){ history.replaceState(null, "", "#start/welcome"); }
    else if (ALIAS[h]){ if (h === "customer/tomorrow") S3.sel.tab.home = "tomorrow"; history.replaceState(null, "", "#" + ALIAS[h]); }
  }
  origRoute(); decorateAreas(); tourSync();
};

/* ================================================================== LANDING */
reg("start-welcome", async (el, r) => {
  const st = S3.status, [n, f, fc] = await Promise.all([S3.c("network:land", "network"), S3.c("finance:land", "finance"), SS.api("/api/s300/finance/evaluate", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({scenario:"C", case:"base", demand_charge:"package", assumptions:{}, contract:{delivered_inr_kwh:3, customer_share:0.8}})})]);
  const fcD = fc.accounts.find(a => a.party === "DISCOM");
  const gnode = n.nodes.find(x => x.node_id === "GRID-001"), grid = gnode.run, s = r.summary, cats = gnode.categories;
  el.innerHTML = `<div class="hero2"><div><div class="kicker">${ic("solar")} Surya Nagar 300 demonstration environment</div><h1>SURYASETU</h1>
      <div class="sub1">Distributed Energy Intelligence and Flexibility Orchestration</div>
      <p class="lead">Connect consumer energy decisions with distribution networks and grid operations. A household moving its EV charging, a mall shifting
        chargers into solar hours and a fertiliser plant re-timing a packing line add up, transformer by transformer, into flexibility the DISCOM can plan with
        and the SLDC can see in aggregate.</p>
      <div class="cta"><button class="btn-lg" id="lgTour">${ic("play")} Start the guided demonstration</button><button class="btn-lg alt" id="lgCons">Open the Consumer Portal</button></div>
      <div class="small muted mt">Hypothetical network, synthetic data and simulated execution: no utility, SLDC or device is connected.</div></div>
    <div class="envcard"><h3>Active environment</h3><div class="envgrid">
      <div><div class="v">${gnode.sites}</div><div class="l">sites · ${cats.Home || 0} homes, ${cats.Mall || 0} malls, ${cats.Office || 0} offices, ${cats.Fertiliser || 0} ammonia–urea plant</div></div>
      <div><div class="v">${fmt(gnode.pv_kwp, 0)} kWp</div><div class="l">rooftop solar (modelled installations)</div></div>
      <div><div class="v">${fmt(s.delivered_kwh, 0)} kWh</div><div class="l">flexible energy moved in this run (simulated, 28 days)</div></div>
      <div><div class="v">${fmt(grid.peak_reduction_kw, 0)} kW</div><div class="l">grid peak change at GRID-001 (difference of two maxima)</div></div>
      <div><div class="v ok">${rs(fcD.net_28d, 0)}</div><div class="l">DISCOM gain, 28 days, under the SuryaSetu flexibility contract (computed) · value for all parties ${rs(fc.system.real_net_28d, 0)}</div></div>
      <div><div class="v" style="font-size:14px"><code>${esc(r.run_id)}</code></div><div class="l">active run · ${esc(r.label)}</div></div></div>
      <div class="tiny muted mt">Data ${esc(st.run_id)} v${esc(st.package_version)} · ${esc(st.period.start)} → ${esc(st.period.end)} (historical replay) · package integrity: ${esc((st.integrity || {}).state || "checking")}.
        Network: change it in the header selector.</div></div></div>
    <div class="portals">${[["c","mall","Consumer Portal","customer","commercial","Facility workspaces for businesses, with their own equipment, constraints and plans. Households use SuryaSetu Home.",["Commercial mall · EV chargers and chiller pre-cooling","Industry · fertiliser plant, packing line, protected process","Office · working hours, HVAC, water treatment","Annual savings on the real MERC tariff, as in SuryaSetu Business"]],
      ["d","discom","DISCOM Operations","ops","overview","Distribution network, flexibility portfolio, procurement context and programme economics.",["Network map: substation → feeder → transformer → site","Transformer loading and thermal screen","Available, approved, scheduled and simulated flexibility","Financial result, including the negative base case"]],
      ["s","sldc","SLDC System View","sldc","system","Aggregated system demand, net load, ramps and flexibility, with a labelled supply-mix scenario.",["Aggregate demand and uncertainty","Net load and evening ramp","Flexibility by portfolio","Scenario comparison; no site-level data"]]].map(([c, i, t, a, p, d, li]) =>
      `<a class="pcard" href="#${a}/${p}"><div class="pi ${c}">${ic(i, "lg")}</div><h3>${t}</h3><p>${d}</p><ul>${li.map(x => `<li>${x}</li>`).join("")}</ul><div class="go">Enter →</div></a>`).join("")}</div>
    <div class="panel"><h3>How one consumer decision reaches the electricity system</h3><div class="journey mt">${[
      ["Consumer decision","A plant reviews tomorrow's plan for its packing line."], ["Recommendation","SuryaSetu proposes a solar-hour window and explains why."],
      ["Approval","The plant approves, modifies or rejects it."], ["Scheduling","The engine re-runs all 300 sites: a new run ID."],
      ["Distribution impact","Transformer, feeder and substation loading, and DISCOM economics, update."], ["System impact","The SLDC sees the aggregate change in demand, ramp and flexibility."]].map(([b, t]) => `<div class="st"><b>${b}</b>${t}</div>`).join("")}</div>
      <div class="tiny muted mt">Every portal shows the same run ID, its baseline, its inputs and its evidence class. Delivery is simulated; verified physical delivery is unavailable.</div></div>
    <div class="grid g3 mt"><a class="pcard" href="#integ/centre"><div class="pi d">${ic("plug", "lg")}</div><h3>Integration Centre</h3><p>Smart meters, EV chargers, DR, BMS, plant systems, DISCOM and SLDC pathways, with honest connection statuses.</p></a>
      <a class="pcard" href="#sim/scenario"><div class="pi s">${ic("gear", "lg")}</div><h3>Planning &amp; analysis</h3><p>Scenarios and stress cases, flexibility planner, Run Batch, impact and renewable studies.</p></a>
      <a class="pcard" href="#ev/data"><div class="pi c">${ic("shield", "lg")}</div><h3>Verification &amp; Evidence</h3><p>Data source integrity, engine reproduction proof, forecast benchmark and limitations.</p></a></div>`;
  $("#lgTour", el).onclick = () => Tour.start();
  $("#lgCons", el).onclick = () => SS.go("customer", "commercial");
});

/* ================================================================== CONSUMER: facility workspace */
const TABS = {
  home:[["overview","Overview"],["energy","Energy"],["solar","Solar"],["equipment","Equipment"],["tomorrow","Tomorrow's plan"],["recs","Recommendations"],["cost","Cost & savings"],["history","History"],["settings","Settings"]],
  industry:[["overview","Overview"],["plant","Plant operations"],["energy","Energy"],["equipment","Process & equipment"],["tomorrow","Tomorrow's plan"],["recs","Recommendations"],["cost","Cost & savings"],["history","History"],["settings","Settings"]],
  commercial:[["overview","Overview"],["energy","Energy"],["solar","Solar"],["equipment","Building systems"],["tomorrow","Tomorrow's plan"],["recs","Recommendations"],["cost","Cost & savings"],["history","History"],["settings","Settings"]],
  office:[["overview","Overview"],["energy","Energy"],["solar","Solar"],["equipment","Building systems"],["tomorrow","Tomorrow's plan"],["recs","Recommendations"],["cost","Cost & savings"],["history","History & occupancy"],["settings","Settings"]]};
const facility = fac => async (el, r) => {
  const dir = S3.dir || (S3.dir = await SS.api("/api/s300/directory?role=consumer"));
  const sid = S3.sel.fac[fac]; S3.sel.cur = sid;
  const tab = S3.sel.tab[fac] || "overview";
  const [s, d, rec] = await Promise.all([S3.c("site:" + sid, `site/${sid}`), S3.c(`sd:${sid}:${S3.sel.date}`, `site/${sid}/day?date=${S3.sel.date}`),
    S3.c(`rec:${sid}:${S3.sel.date}`, `recommendation/${sid}?date=${S3.sel.date}`)]);
  const m = s.site, list = dir.facilities[fac];
  el.innerHTML = `<div class="fac-head"><div class="fac-id"><div class="badge-ic">${ic(FAC[fac].icon, "xl")}</div><div><div class="small muted">${fac === "home" ? "DISCOM Operations · network site, modelled home" : "Consumer Portal · " + FAC[fac].title}</div>
      <h2>${esc(m.display)}</h2><div class="small muted">${esc(sid)} · ${esc(s.path.slice(1, 4).join(" › "))} · ${esc(s.status)}</div></div></div>
    <div class="fac-ctl"><label>Demonstration account<select id="fsel">${list.map(x => `<option value="${x.site_id}" ${x.site_id === sid ? "selected" : ""}>${x.site_id} · ${esc(x.display)} · ${esc(x.job)}${x.pv ? " · PV" : ""}${x.battery ? " · battery" : ""}</option>`).join("")}</select></label>
      <label>Replay day${dateSel("fdate", S3.sel.date)}</label><span class="pill b" title="Historical demonstration replay of 2–29 March 2026">HISTORICAL REPLAY</span></div></div>
    <div class="tabs" id="ftabs">${TABS[fac].map(([k, l]) => `<button data-t="${k}" class="${k === tab ? "on" : ""}">${l}</button>`).join("")}</div>
    <div class="fac-layout"><div class="fac-main" id="fmain"></div><aside class="fac-side"><div class="panel assistant" id="fasst"></div><div class="panel impact" id="fimp"></div></aside></div>`;
  $("#fsel", el).onchange = e => { S3.sel.fac[fac] = e.target.value; SS.render(); };
  $("#fdate", el).onchange = e => { S3.sel.date = e.target.value; SS.render(); };
  $$("#ftabs button", el).forEach(b => b.onclick = () => { S3.sel.tab[fac] = b.dataset.t; SS.render(); });
  const ctx = {r, fac, sid, s, d, rec, el, main:$("#fmain", el)};
  S3.fctx = ctx;
  await Promise.all([TAB[tab](ctx), assistantPanel(ctx), impactPanel(ctx)]);
};

const decide = async (ctx, action, hour) => {
  const box = $("#recmsg", ctx.el) || $("#fasst .chat", ctx.el);
  if (box) box.insertAdjacentHTML("beforeend", `<div class="small"><span class="spinner"></span> recording the decision and re-running 300 sites…</div>`);
  try {
    const res = await post("decision", {site:ctx.sid, date:S3.sel.date, action, hour});
    afterRun(res.run);
    const key = `${ctx.sid}:${S3.sel.date}`;
    try { (S3.chat[key] = S3.chat[key] || []).push({a:await post("assistant", {site:ctx.sid, date:S3.sel.date, run:res.run.run_id, intent:"status"})}); } catch(e){ /* panel will refresh */ }
    toast(`${ic("check")} Decision recorded: <b>${esc(res.recommendation.status)}</b>. New run <code>${esc(res.run.run_id)}</code> (was <code>${esc(res.previous_run_id)}</code>). DISCOM and SLDC views now show this run.`);
    SS.render();
  } catch(e){ toast(`<span style="color:#ffd2d2">Decision not applied: ${esc(e.message)}</span>`); SS.render(); }
};

/* SuryaSetu Business is the record for the malls and the plant: the 12-month backtest on the real MERC tariff.
   The Consumer Portal shows the same figures for the same site; it does not price the site again. */
const BIZ_SITES = new Set([...Array.from({length:10}, (_, i) => `SITE-${281 + i}`), "SITE-300"]);
S3.bizrec = S3.bizrec || {};
const bizRec = sid => !BIZ_SITES.has(sid) ? Promise.resolve(null) : (S3.bizrec[sid] || (S3.bizrec[sid] = SS.api(`/api/product/business/savings?site_id=${sid}`,
  {headers:{"X-SuryaSetu-Account":(S3.prod && S3.prod.acc && S3.prod.acc.biz) || "ACC-BIZ-DEMO"}}).then(x => x && x.available ? x : null).catch(() => { delete S3.bizrec[sid]; return null; })));
const lk = v => `₹${(v / 1e5).toLocaleString("en-IN", {maximumFractionDigits:2})} lakh`;
// Headline saving: the lower of the simulated saving and the verified P50, so it never exceeds what M&V on the same data supports.
const headSave = h => { const s = h.simulated_true_saving_inr, p = h.verified_saving_inr.p50;
  return p < s ? {v:p, why:`verified P50 · simulated ${lk(s)} lies above the measured range`} : {v:s, why:"simulated · inside the measured range"}; };
const openBiz = (sid, page) => { try { sessionStorage.setItem("ssBizSite", sid); } catch(e){} SS.go("biz", page || "backtest"); };
/* ---------- tabs ---------- */
const TAB = {};
TAB.overview = async ({fac, sid, s, d, rec, main, r}) => {
  const br = await bizRec(sid);
  const t = d.day_totals, pvk = d.pv_kw.reduce((a, b) => a + b, 0) / 4, dem = d.coordinated_kw.reduce((a, b) => a + b, 0) / 4;
  const ch = d.charge_kw.reduce((a, b) => a + b, 0) / 4, dis = d.discharge_kw.reduce((a, b) => a + b, 0) / 4, m = s.site;
  main.innerHTML = `<div class="kpis">${[["Consumption", kwh(dem, 1), "coordinated, this day", ""], ["Solar", s.pv.installed ? kwh(pvk, 1) : "no PV", s.pv.installed ? `${fmt(s.pv.dc_kwp, 1)} kWp system` : "", "sun"],
      ["Grid import", kwh(t.import_kwh, 1), `unmanaged ${kwh(t.baseline_import_kwh, 1)}`, "blu"], ["Export", kwh(t.export_kwh, 1), "to the grid", ""],
      (br ? ["Saving a year · real MERC tariff", lk(headSave(br.headline).v), `12-month backtest · ${headSave(br.headline).why}`, "grn"] : ["Bill (assumed tariff)", rs(t.bill_inr, 0), `unmanaged ${rs(t.baseline_bill_inr, 0)}`, "grn"]), ["Plan status", stPill(rec.status), rec.delivery, ""]].map(([l, v, n, c]) =>
      `<div class="kpi ${c}"><div class="l">${l}</div><div class="v">${v}</div><div class="n">${n}</div></div>`).join("")}</div>
    <div class="grid g2"><div class="panel flow"><h3>Energy flow, ${esc(d.date)} (simulated replay)</h3>${flowSvg(pvk, dem, t.import_kwh, t.export_kwh, ch, dis, FAC[fac].icon)}</div>
      <div class="panel"><h3>${ic("chat")} Next decision</h3><div class="rec-title">${esc(rec.title)}</div><div>${stPill(rec.status)} <span class="small muted">${esc(rec.status_note)}</span></div>
        ${rec.proposed_hour !== null ? `<div class="small mt">${esc(rec.why[0] || "")}</div><div class="small">Expected on the forecast: <b>${rs(rec.expected.gain_inr, 2)}</b> · simulated replay net: <b>${rs(rec.simulated.net_inr, 2)}</b></div>` : ""}
        <div class="actions"><button class="approve" id="goRec">Review the recommendation</button><button id="goAsk">Ask the assistant why</button></div></div></div>
    <div class="grid g2">${facilityCard(fac, s, d)}<div class="panel"><h3>Demand and solar today</h3><div class="chart"><canvas id="ov1"></canvas></div></div></div>`;
  SS.chart("ov1", line([{label:"Demand (coordinated)", data:d.coordinated_kw, borderColor:SS.COL.opt}, {label:"Demand forecast d50", data:d.d50, borderColor:"#8CA2B5", borderDash:[5, 4]}, {label:"Solar", data:d.pv_kw, borderColor:SS.COL.sun}], "kW"));
  $("#goRec", main).onclick = () => { S3.sel.tab[fac] = "recs"; SS.render(); };
  $("#goAsk", main).onclick = () => ask({intent:"why"}, "Why this recommendation?");
};
function facilityCard(fac, s, d){
  const m = s.site, eq = s.equipment || [];
  if (fac === "home") return `<div class="panel"><h3>${ic("home")} Your household (modelled)</h3>${kvs([["Occupants", m.occupants], ["Air conditioning", m.ac ? "yes" : "no"], ["Geyser", m.geyser ? "yes" : "no"], ["EV", m.ev ? "yes" : "no"],
    ["Contract limit", kw(m.limit_kw, 1)], ["Tariff (assumed)", `₹${fmt(m.tariff_inr_kwh, 2)}/kWh, +₹3 at 17–22 h, −₹1 at 10–16 h`]])}
    <div class="tiny muted mt">Refrigerator, lighting, AC and geyser are never switched by SuryaSetu. Only the flexible job may move, and only with your approval.</div></div>`;
  if (fac === "industry"){ const j = (eq.find(q => q.eligible) || {}); return `<div class="panel"><h3>${ic("shield")} Protected operations</h3><div class="small">Ammonia synthesis, compressors, cooling, process pumps, safety systems and instrument air are <b>locked</b>.
    Only the downstream ${esc(j.equipment || "packing")} block (${fmt(j.rated_kw || 0, 0)} kW, ${fmt((j.duration_min || 0) / 60, 1)} h) may move, within product-buffer limits.</div>${kvs([["Supply", esc(s.path.slice(1, 4).join(" › "))], ["Contract limit", kw(m.limit_kw, 0)], ["Process equipment modelled", `${eq.length} assets, ${eq.filter(q => q.eligible).length} flexible`]])}</div>`; }
  const hrs = `${String(m.opening).padStart(2, "0")}:00–${String(m.closing).padStart(2, "0")}:00`;
  if (fac === "commercial") return `<div class="panel"><h3>${ic("mall")} Occupancy and comfort</h3>${kvs([["Opening hours", hrs], ["Floor area", `${fmt(m.area_m2, 0)} m²`], ["Design occupancy", fmt(m.occupants, 0)],
    ["Flexible loads", `${esc(m.job)} (${fmt(m.job_kw, 1)} kW) and chiller pre-cooling before opening`], ["Comfort", "pre-cooling stays within the comfort band during opening hours"], ["Life safety", "protected, never switched"]])}
    <div class="tiny muted mt">The same loads, tariff and 12-month results as in SuryaSetu Business.</div></div>`;
  return `<div class="panel"><h3>${ic("office")} Working hours and occupancy</h3>${kvs([["Working hours", hrs], ["Occupancy assumption", `${fmt(m.occupants, 0)} people on working days`], ["Floor area", `${fmt(m.area_m2, 0)} m²`],
    ["HVAC", "comfort-critical in working hours: not dispatched"], ["Flexible job", `${esc(m.job)} · ${fmt(m.job_kw, 1)} kW`], ["Lighting", "modelled as a fixed load"]])}
    <div class="tiny muted mt">Office demand follows the working week; the History tab shows weekday and weekend profiles.</div></div>`;
}
function flowSvg(pv, dem, imp, exp, ch, dis, icon){
  const w = v => Math.max(1.5, Math.min(12, 1.5 + Math.sqrt(Math.max(v, 0)) * .9));
  const node = (x, y, t, v, c) => `<g><circle cx="${x}" cy="${y}" r="30" fill="#fff" stroke="${c}" stroke-width="2"/><text x="${x}" y="${y + 4}" text-anchor="middle" font-size="11" font-weight="600" fill="${c}">${t}</text><text x="${x}" y="${y + 46}" text-anchor="middle" font-size="11" fill="#566574">${v}</text></g>`;
  return `<svg viewBox="0 0 420 210"><path d="M95 60 C150 60 160 105 180 105" stroke="#E58A2B" stroke-width="${w(pv)}" fill="none" opacity=".75"/>
    <path d="M240 105 C270 105 285 60 325 60" stroke="#2E7DB7" stroke-width="${w(exp)}" fill="none" opacity=".55" stroke-dasharray="${exp > 0 ? 0 : 4}"/>
    <path d="M325 150 C285 150 270 115 240 115" stroke="#2E7DB7" stroke-width="${w(imp)}" fill="none" opacity=".75"/>
    <path d="M95 150 C150 150 160 115 180 115" stroke="#5B6B78" stroke-width="${w(ch + dis)}" fill="none" opacity=".55"/>
    ${node(65, 60, "Solar", kwh(pv, 1), "#D47718")}${node(65, 150, "Battery", `+${fmt(ch, 1)} / −${fmt(dis, 1)} kWh`, "#5B6B78")}
    ${node(210, 110, "Site", kwh(dem, 1), "#126B4F")}${node(355, 60, "Export", kwh(exp, 1), "#2E7DB7")}${node(355, 150, "Import", kwh(imp, 1), "#2E7DB7")}</svg>
    <div class="tiny muted">Line widths scale with daily energy. Battery: charged / discharged (simulated storage, separate from moved job energy).</div>`;
}
TAB.energy = async ({d, main}) => {
  main.innerHTML = `<div class="panel"><h3>Demand, forecast and uncertainty</h3><div class="chart tall"><canvas id="en1"></canvas></div><div class="chart-foot tiny muted">${esc(d.bands_note)}</div></div>
    <div class="grid g2"><div class="panel"><h3>Grid import / export: unmanaged vs this run</h3><div class="chart"><canvas id="en2"></canvas></div><div class="tiny muted">Negative values are export.</div></div>
      <div class="panel"><h3>Essential and flexible load, reserves</h3><div class="chart"><canvas id="en3"></canvas></div><div class="tiny muted">Grid spare = contract − (d90 − pv10 + planned rebound − scheduled block).</div></div></div>`;
  SS.chart("en1", line([{label:"d90", data:d.d90, borderColor:"#B9C7D3", borderDash:[2, 3], borderWidth:1}, {label:"Demand forecast d50", data:d.d50, borderColor:"#8CA2B5", borderDash:[5, 4]}, {label:"d10", data:d.d10, borderColor:"#B9C7D3", borderDash:[2, 3], borderWidth:1},
    {label:"Demand (replay actual)", data:d.load_kw, borderColor:SS.COL.base}, {label:"Demand (coordinated, simulated)", data:d.coordinated_kw, borderColor:SS.COL.opt}], "kW"));
  SS.chart("en2", line([{label:"Unmanaged", data:d.baseline_grid_kw, borderColor:SS.COL.base}, {label:"This run (simulated)", data:d.grid_kw, borderColor:SS.COL.opt}, {label:"Contract limit", data:Array(96).fill(d.contract_kw), borderColor:SS.COL.lim, borderDash:[6, 4], borderWidth:1}], "kW"));
  SS.chart("en3", line([{label:"Essential", data:d.essential_kw, borderColor:"#5B6B78"}, {label:"Flexible block (usual time)", data:d.flexible_kw, borderColor:SS.COL.purple}, {label:"Moved block (simulated)", data:d.rebound_kw, borderColor:SS.COL.opt},
    {label:"Demand reserve", data:d.demand_reserve_kw, borderColor:"#8CA2B5", borderDash:[2, 3]}, {label:"Grid spare", data:d.grid_spare_kw, borderColor:"#9AA6A0", borderDash:[4, 3]}], "kW"));
};
TAB.solar = async ({s, d, main}) => {
  const pv = s.pv;
  if (!pv.installed){ main.innerHTML = `<div class="panel"><h3>${ic("solar")} Solar</h3><p class="muted">This site has no rooftop PV in the dataset. Flexible jobs can still move into the lower-tariff midday window.</p></div>`; return; }
  const sum = a => a.reduce((x, y) => x + y, 0) / 4, gen = sum(d.pv_kw), cur = sum(d.curtailed_kw), ex = d.day_totals.export_kwh;
  main.innerHTML = `<div class="kpis">${[["Generation (replay)", kwh(gen, 1)], ["Self-used", kwh(Math.max(gen - ex - cur, 0), 1)], ["Exported", kwh(ex, 1)], ["Curtailed (export limit)", kwh(cur, 1)]].map(([l, v]) => `<div class="kpi sun"><div class="l">${l}</div><div class="v">${v}</div></div>`).join("")}</div>
    <div class="grid g-side"><div class="panel"><h3>Solar forecast and generation</h3><div class="chart tall"><canvas id="so1"></canvas></div><div class="tiny muted">pv10/pv90 are assumed −40 %/+35 % bands clipped at the inverter (uncalibrated).</div></div>
      <div class="panel"><h3>${ic("solar")} PV system (modelled)</h3>${kvs([["Installation", esc(pv.pv_id || "")], ["DC capacity", `${fmt(pv.dc_kwp, 2)} kWp · ${fmt(pv.modules, 0)} × 500 W`], ["Inverter (AC)", `${fmt(pv.ac_kw, 2)} kW · DC/AC ${pv.dc_ac_ratio}`],
        ["Export limit", kw(pv.export_limit_kw, 1)], ["Orientation", `${pv.tilt_deg}° tilt, south`], ["Clipping", esc(pv.note)]])}</div></div>`;
  SS.chart("so1", line([{label:"pv90", data:d.pv90, borderColor:"#F4C27F", borderDash:[2, 3], borderWidth:1}, {label:"PV forecast pv50", data:d.pv50, borderColor:"#F4C27F", borderDash:[5, 4]}, {label:"pv10", data:d.pv10, borderColor:"#F4C27F", borderDash:[2, 3], borderWidth:1},
    {label:"PV generation (replay)", data:d.pv_kw, borderColor:SS.COL.sun}, {label:"Inverter limit", data:Array(96).fill(d.inverter_kw), borderColor:SS.COL.lim, borderDash:[6, 4], borderWidth:1}], "kW"));
};
TAB.equipment = async ({fac, s, rec, main}) => {
  const eq = s.equipment || [], groups = fac === "industry" ? PROCESS : fac === "home" ? HOME : BLDG;
  const card = q => { const flex = q.eligible, k = EQIC[q.equipment] || "gear";
    const status = flex ? `<span class="pill g">Flexible job · ${esc(rec.status)}</span>` : `<span class="pill n">Protected · never switched</span>`;
    const win = flex ? (rec.proposed_hour !== null ? `Usual ${String(q.baseline_hour).padStart(2, "0")}:00 · proposed ${String(rec.proposed_hour).padStart(2, "0")}:00 · ${fmt(q.duration_min / 60, 2)} h` : `Usual ${String(q.baseline_hour).padStart(2, "0")}:00 · ${fmt(q.duration_min / 60, 2)} h`) : esc(q.safety_rule || "");
    return `<div class="eqcard ${flex ? "flex" : "prot"}"><div class="top"><div class="eic">${ic(k, "lg")}</div><div><b>${esc(q.equipment)}</b><div class="meta">${esc(q.asset_id)} · rated ${fmt(q.rated_kw, 2)} kW · typical ${fmt(q.typical_on_kw, 2)} kW</div></div></div>
      <div>${status}</div><div class="meta">${win}</div><div class="meta">${esc(flex ? q.constraint_text : q.availability)}</div></div>`; };
  const used = new Set(); let html = "";
  Object.entries(groups).forEach(([g, names]) => { const items = eq.filter(q => names.includes(q.equipment)); items.forEach(q => used.add(q.asset_id));
    if (items.length) html += `<div class="eqgroup"><h3>${g}</h3><div class="eqgrid">${items.map(card).join("")}</div></div>`; });
  const rest = eq.filter(q => !used.has(q.asset_id)); if (rest.length) html += `<div class="eqgroup"><h3>Other</h3><div class="eqgrid">${rest.map(card).join("")}</div></div>`;
  const pv = s.pv, bat = s.site.battery_kwh;
  const extra = [pv.installed ? `<div class="eqcard solar"><div class="top"><div class="eic">${ic("solar", "lg")}</div><div><b>Rooftop solar</b><div class="meta">${fmt(pv.dc_kwp, 1)} kWp DC · inverter ${fmt(pv.ac_kw, 1)} kW</div></div></div><div><span class="pill o">Generation · not dispatched</span></div><div class="meta">Export limit ${fmt(pv.export_limit_kw, 1)} kW</div></div>` : "",
    bat ? `<div class="eqcard store"><div class="top"><div class="eic">${ic("battery", "lg")}</div><div><b>Battery</b><div class="meta">${fmt(bat, 1)} kWh · 0.5 C · 95 % each way</div></div></div><div><span class="pill b">Daily cycle model</span></div><div class="meta">Charges from surplus solar before 17:00, discharges in the evening (simulated).</div></div>` : ""].join("");
  main.innerHTML = `${extra ? `<div class="eqgroup"><h3>Generation and storage</h3><div class="eqgrid">${extra}</div></div>` : ""}${html}
    <div class="tiny muted">Equipment ratings and rules are modelled envelopes from the dataset (ASSUMED). No device is connected; SuryaSetu sends no command.</div>`;
};
TAB.plant = async ({r, main}) => U.industrialView(main, r);
TAB.tomorrow = async ({sid, main}) => {
  const o = S3.dayopt || (S3.dayopt = await SS.api("/api/s300/dayahead/options")), pl = S3.sel.plan;
  pl.site = sid; if (!pl.fdate || pl.fdate <= o.today) pl.fdate = o.scenario_default;
  main.innerHTML = `<div class="seg-ctl"><div class="toggle"><button data-m="replay" class="${pl.mode === "replay" ? "on" : ""}">Historical replay · ${esc(S3.sel.date)}</button><button data-m="scenario" class="${pl.mode === "scenario" ? "on" : ""}">Day-ahead scenario</button></div>
    ${pl.mode === "scenario" ? `<label>Future date <input type="date" id="tfd" min="${o.scenario_default}" value="${pl.fdate}"></label><label>Policy <select id="tpo">${o.modes.map(x => `<option ${pl.policy === x ? "selected" : ""}>${x}</option>`).join("")}</select></label><button class="primary" id="tgo">Build plan</button>` : ""}</div><div id="tout"></div>`;
  $$("[data-m]", main).forEach(b => b.onclick = () => { pl.mode = b.dataset.m; TAB.tomorrow(S3.fctx); });
  const out = $("#tout", main);
  const go = async () => { spin(out, pl.mode === "replay" ? "loading the replay day…" : "building the day-ahead scenario…");
    try { if (pl.mode === "replay") U.replayView(out, await S3.get(`site/${sid}/day?date=${S3.sel.date}`));
      else U.scenarioView(out, await post("dayahead", {site_id:sid, date:pl.fdate, mode:pl.policy})); } catch(e){ out.innerHTML = `<div class="note bad">${esc(e.message)}</div>`; } };
  if ($("#tfd", main)) $("#tfd", main).onchange = e => { pl.fdate = e.target.value; };
  if ($("#tpo", main)) $("#tpo", main).onchange = e => { pl.policy = e.target.value; };
  if ($("#tgo", main)) $("#tgo", main).onclick = go;
  await go();
};
TAB.recs = async (ctx) => {
  const {rec, main, r} = ctx, w = rec.windows, sim = rec.simulated, dec = rec.decision;
  const st = rec.status, decided = !!dec;
  const steps = [["Recommendation generated", rec.proposed_hour !== null ? "done" : "na"], ["Reviewed", "done"],
    [decided ? (st === "Rejected" ? "Rejected" : st === "Infeasible" ? "Infeasible" : dec.action === "modify" ? "Modified" : "Approved in demonstration") : st === "Scheduled in simulation" ? "Consent assumed (dataset)" : "Awaiting approval",
      decided ? (st === "Rejected" || st === "Infeasible" ? "bad" : "done") : st === "Scheduled in simulation" ? "done" : "cur"],
    [rec.scheduled_in_run ? `Scheduled in simulation · ${r.run_id}` : "Not scheduled in this run", rec.scheduled_in_run ? "done" : "na"],
    ["Network impact updated", rec.scheduled_in_run || decided ? "done" : "na"], ["Physical delivery not connected", "na"], ["Verified physical delivery unavailable", "na"]];
  main.innerHTML = `<div class="panel reccard"><h3>${ic("chat")} Recommendation and approval centre · ${esc(S3.sel.date)}</h3>
    <div class="life">${steps.map(([t, c]) => `<div class="s ${c}">${esc(t)}</div>`).join("")}</div>
    <div class="rec-title">${esc(rec.title)}</div><div>${stPill(st)} <span class="small muted">${esc(rec.status_note)}</span></div>
    ${w.proposed ? `<div class="winrow"><div class="win"><div class="small muted">Current plan</div><div class="t">${w.usual.start}–${w.usual.end}</div><div class="small">₹${w.usual.mean_price_inr}/kWh · solar ${w.usual.pv_forecast_kwh} kWh</div></div><div class="muted">→</div>
      <div class="win prop"><div class="small muted">Proposed${dec && dec.action === "modify" ? " (your modification)" : ""}</div><div class="t">${w.proposed.start}–${w.proposed.end}</div><div class="small">₹${w.proposed.mean_price_inr}/kWh · solar ${w.proposed.pv_forecast_kwh} kWh</div></div></div>` : ""}
    <div class="actions" id="recact">
      <button class="approve" id="raA" ${rec.actions.approve ? "" : "disabled"}>${ic("check")} Approve</button>
      <label class="small">Modify start <select id="raH">${rec.options.map(o => `<option value="${o.hour}" ${o.hour === rec.proposed_hour ? "selected" : ""} ${o.feasible && o.meets_deadline ? "" : "disabled"} title="${esc(o.reasons.join("; ") || (o.meets_deadline ? "" : "after your latest finish time"))}">${String(o.hour).padStart(2, "0")}:00${o.candidate ? " ★" : ""} · ${o.feasible ? rs(o.gain_inr, 2) : "infeasible"}${o.meets_deadline ? "" : " · after deadline"}</option>`).join("")}</select></label>
      <button id="raM" ${rec.actions.modify ? "" : "disabled"}>Apply modified schedule</button>
      <button class="reject" id="raR" ${rec.actions.reject ? "" : "disabled"}>Reject</button>
      <button id="raU" ${rec.actions.undo ? "" : "disabled"}>Undo my decision</button></div>
    <div class="tiny muted" id="recmsg">★ = the scheduler's candidate starts (10:00–14:00). Other hours are your own modification; each option shows the forecast-based day gain. Approving changes the run inputs and executes a new run.</div></div>
    <div class="grid g2"><div class="panel"><h3>Current vs proposed (simulated replay)</h3><div class="chart"><canvas id="rc1"></canvas></div><div class="tiny muted">Site grid power and the bank's coincident loading in this run.</div></div>
      <div class="panel"><h3>Why it is proposed</h3><ul class="tight small">${rec.why.map(x => `<li>${esc(x)}</li>`).join("") || "<li>No move is proposed for this day.</li>"}</ul>
        <h3 class="mt">Constraints respected</h3><ul class="tight small">${rec.constraints.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div></div>
    <div class="grid g2"><div class="panel"><h3>Expected financial impact (assumed tariff)</h3><table><tr><th></th><th class="n">Value</th></tr>
      <tr><td>Expected day gain on the day-ahead forecast</td><td class="n">${rs(rec.expected.gain_inr, 2)}</td></tr><tr><td>Replay bill: current → proposed</td><td class="n">${rs(sim.bill_usual_inr, 2)} → ${sim.bill_proposed_inr === null ? "—" : rs(sim.bill_proposed_inr, 2)}</td></tr>
      <tr><td>Evening (17–22 h) import</td><td class="n">${kwh(sim.evening_import_usual_kwh, 2)} → ${kwh(sim.evening_import_proposed_kwh, 2)}</td></tr><tr><td>Incentive (transfer from the DISCOM)</td><td class="n">${rs(sim.incentive_inr, 2)}</td></tr>
      <tr><td>Wear</td><td class="n">${rs(-sim.wear_inr, 2)}</td></tr><tr class="tot"><td><b>Net for the day (simulated)</b></td><td class="n"><b>${money(sim.net_inr)}</b></td></tr></table>
      <div class="tiny muted">${esc(sim.basis)}. Energy moved: ${kwh(rec.job.energy_kwh, 2)}.</div></div>
      <div class="panel"><h3>Risks and confidence</h3><div class="small">Confidence: <b>${esc(rec.confidence.level)}</b></div><ul class="tight small">${rec.risks.map(x => `<li>${esc(x)}</li>`).join("")}</ul>
        <div class="mt">${stPill(st)} <span class="pill n">${esc(rec.delivery)}</span> <span class="pill n">${esc(rec.verification)}</span></div></div></div>`;
  const c = rec.compare;
  SS.chart("rc1", line([{label:"Current plan", data:c.grid_usual_kw, borderColor:SS.COL.base}].concat(c.grid_proposed_kw ? [{label:"Proposed plan", data:c.grid_proposed_kw, borderColor:SS.COL.opt}] : [])
    .concat([{label:"Bank loading (%)", data:c.bank_loading.map(x => 100 * x), borderColor:"#9AA6A0", borderDash:[3, 3], yAxisID:"y2"}]), "kW",
    {scales:{x:{ticks:{maxTicksLimit:12}, grid:{display:false}}, y:{title:{display:true, text:"kW"}}, y2:{position:"right", title:{display:true, text:"% of firm"}, grid:{display:false}}}}));
  $("#raA", main).onclick = () => decide(ctx, "approve");
  $("#raM", main).onclick = () => decide(ctx, "modify", +$("#raH", main).value);
  $("#raR", main).onclick = () => decide(ctx, "reject");
  $("#raU", main).onclick = () => decide(ctx, "undo");
};
TAB.cost = async ({sid, s, d, main}) => {
  const br = await bizRec(sid);
  if (br){
    const h = br.headline, v = h.verified_saving_inr, en = br.energy || {};
    main.innerHTML = `<div class="kpis">${[["Saving a year", lk(headSave(h).v), `12-month backtest · ${headSave(h).why}`], ["Measured range (M&V)", `${lk(v.p10)} – ${lk(v.p90)}`, "P10 – P90 against the baseline year"],
        ["Share of the bill", `${fmt(h.verified_saving_pct_of_baseline_bill.p50, 2)} %`, "P50 of the verified saving"], ["Placebo test", br.placebo && br.placebo.passed ? "passed" : "not passed", "the baseline finds no saving where none was made"]].map(([l, x, n]) => `<div class="kpi grn"><div class="l">${l}</div><div class="v">${x}</div><div class="n">${n}</div></div>`).join("")}</div>
      <div class="panel"><h3>Where these figures come from</h3>${kvs([["Tariff", "Real MERC tariff order for TPC-D, applied line by line"], ["Period", `${esc(br.period.reporting_year)} against baseline ${esc(br.period.baseline_year)}`], ["Run", `<code>${esc(br.run_id || "")}</code>`]])}
        <div class="tiny muted mt">These are the same figures as in SuryaSetu Business for ${esc(sid)}. The flexibility payment under the proposed contract is shown in Economics.</div>
        <div class="actions"><button class="approve" id="goBiz">Open the bill check and savings in SuryaSetu Business</button></div></div>`;
    $("#goBiz", main).onclick = () => openBiz(sid, "backtest");
    return;
  }
  const h = await S3.c("hist:" + sid, `site/${sid}/history`);
  main.innerHTML = `<div class="kpis">${[["Bill this day", `${rs(d.day_totals.baseline_bill_inr, 0)} → ${rs(d.day_totals.bill_inr, 0)}`], ["28-day bill", `${rs(h.unmanaged_bill_inr.reduce((a, b) => a + b, 0), 0)} → ${rs(h.bill_inr.reduce((a, b) => a + b, 0), 0)}`],
      ["Energy moved (28 d)", kwh(h.shifted_kwh.reduce((a, b) => a + b, 0), 1)]].map(([l, v]) => `<div class="kpi grn"><div class="l">${l}</div><div class="v">${v}</div></div>`).join("")}</div>
    <div class="grid g2"><div class="panel"><h3>Daily electricity cost (assumed tariff)</h3><div class="chart"><canvas id="co1"></canvas></div></div>
    <div class="panel"><h3>Your account, 28 days</h3><table><tr><th>Case</th><th class="n">Energy</th><th class="n">Demand</th><th class="n">Incentive</th><th class="n">Fee</th><th class="n">Wear</th><th class="n">Net</th><th class="n">Payback</th></tr>
      ${s.economics.map(x => `<tr><td>${x.scenario}</td><td class="n">${rs(x.energy_saving, 0)}</td><td class="n">${rs(x.demand_saving, 0)}</td><td class="n">${rs(x.incentives, 0)}</td><td class="n">${rs(x.fees, 0)}</td><td class="n">${rs(-x.operating_cost, 0)}</td><td class="n"><b>${money(x.net)}</b></td><td class="n">${x.payback_years ? fmt(x.payback_years, 1) + " y" : "—"}</td></tr>`).join("")}</table>
      <div class="tiny muted">The incentive is a transfer from the DISCOM; the fee is paid to the SuryaSetu aggregator. Low/base/high scale bill and procurement values ×0.75/1/1.25. Negative cash flows have no payback.</div></div></div>`;
  SS.chart("co1", {type:"bar", data:{labels:h.dates.map(x => x.slice(5)), datasets:[{label:"Unmanaged", data:h.unmanaged_bill_inr, backgroundColor:"#B9C7D3"}, {label:"This run", data:h.bill_inr, backgroundColor:SS.COL.opt}]},
    options:{maintainAspectRatio:false, plugins:{legend:{position:"bottom"}}, scales:{y:{title:{display:true, text:"₹ per day"}}}}});
};
TAB.history = async ({fac, sid, main}) => {
  const h = await S3.c("hist:" + sid, `site/${sid}/history`);
  main.innerHTML = `<div class="panel"><h3>28-day performance (simulated replay)</h3><div class="chart"><canvas id="hi1"></canvas></div><div class="small mt">${h.dates.map((x, i) => `<span class="pill ${h.outcome[i] === "moved" ? "g" : h.outcome[i] === "no move" ? "n" : "o"}" title="${esc(h.outcome[i])}">${x.slice(5)} ${h.weekday[i]}</span>`).join(" ")}</div>
      <div class="tiny muted mt">Green: job moved (simulated) · orange: proposed or scheduled but not delivered · grey: no move.</div></div>
    ${fac === "office" || fac === "commercial" ? `<div class="panel"><h3>${fac === "office" ? "Working week: weekday vs weekend demand" : "Opening days: weekday vs weekend demand"}</h3><div class="chart"><canvas id="hi2"></canvas></div><div class="tiny muted">Mean 15-minute demand over the 28 days (synthetic). ${fac === "office" ? "Offices are forecast with a same-weekday rule because demand follows the working week." : ""}</div></div>` : ""}`;
  SS.chart("hi1", {type:"bar", data:{labels:h.dates.map(x => x.slice(5)), datasets:[{type:"line", label:"Import, unmanaged (kWh)", data:h.unmanaged_import_kwh, borderColor:SS.COL.base, pointRadius:0}, {type:"line", label:"Import, this run (kWh)", data:h.import_kwh, borderColor:SS.COL.opt, pointRadius:0},
    {label:"Energy moved (kWh)", data:h.shifted_kwh, backgroundColor:"rgba(30,133,96,.35)"}]}, options:{maintainAspectRatio:false, plugins:{legend:{position:"bottom"}}, scales:{y:{title:{display:true, text:"kWh per day"}}}}});
  if (h.weekend_profile_kw && $("#hi2", main)) SS.chart("hi2", line([{label:"Weekday", data:h.weekday_profile_kw, borderColor:SS.COL.opt}, {label:"Weekend", data:h.weekend_profile_kw, borderColor:SS.COL.sun}], "kW"));
};
TAB.settings = async (ctx) => {
  const {fac, sid, s, r, main} = ctx, p = r.params, pref = (await SS.api(`/api/s300/prefs/${sid}?role=consumer&as_site=${sid}`)).preferences;
  const isOut = p.opt_out.includes(sid), isUn = p.unavailable.includes(sid);
  main.innerHTML = `<div class="grid g2"><div class="panel"><h3>${ic("gear")} Participation (changes the simulation)</h3>
      ${fac === "industry" ? `<label class="chk"><input type="checkbox" id="stP" ${p.plant ? "checked" : ""}> Packing block participates in the programme (whole 28-day run)</label>` :
        `<label class="chk"><input type="checkbox" id="stO" ${isOut ? "" : "checked"}> Take part in the flexibility programme</label>`}
      <label class="chk"><input type="checkbox" id="stU" ${isUn ? "" : "checked"}> ${esc(s.flexible_job.name)} available for moving</label>
      <div class="tiny muted mt" id="stMsg">Each change re-runs all 300 sites and creates a new run ID shown in every portal.</div></div>
    <div class="panel"><h3>${ic("ev")} Preferences</h3><label class="small">Latest finish time for the ${esc(s.flexible_job.name)}
      <select id="stD"><option value="">no limit (within the day)</option>${Array.from({length:24}, (_, i) => i + 1).map(hh => `<option value="${hh}" ${pref.latest_finish_hour === hh ? "selected" : ""}>${String(hh).padStart(2, "0")}:00</option>`).join("")}</select></label>
      <div class="tiny muted mt">Used to check recommendations and to limit the start times you can choose. Saved locally for this demonstration account.</div>
      <h3 class="mt">Data sharing and consent</h3><div class="small">Interval energy is shared with the DISCOM for the programme; appliance-level data stays in your portal. The SLDC receives only aggregates. Consent for this demonstration account is ${esc(s.status.toLowerCase())}.</div></div></div>`;
  const apply = async params => { $("#stMsg", main).innerHTML = `<span class="spinner"></span> re-running 300 sites…`;
    try { const res = await SS.api("/api/s300/run", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(params)}); afterRun(res); toast(`New run <code>${esc(res.run_id)}</code>: ${esc(res.label)}`); SS.render(); }
    catch(e){ $("#stMsg", main).innerHTML = `<span class="bad">${esc(e.message)}</span>`; } };
  const P2 = () => JSON.parse(JSON.stringify(p));
  if ($("#stP", main)) $("#stP", main).onchange = e => { const q = P2(); q.plant = e.target.checked; apply(q); };
  if ($("#stO", main)) $("#stO", main).onchange = e => { const q = P2(); q.opt_out = q.opt_out.filter(x => x !== sid); if (!e.target.checked) q.opt_out.push(sid); apply(q); };
  $("#stU", main).onchange = e => { const q = P2(); q.unavailable = q.unavailable.filter(x => x !== sid); if (!e.target.checked) q.unavailable.push(sid); apply(q); };
  $("#stD", main).onchange = async e => { await post(`prefs/${sid}`, {latest_finish_hour:e.target.value ? +e.target.value : null}); delete S3.cache[`rec:${sid}:${S3.sel.date}`]; toast("Preference saved; recommendations re-checked."); SS.render(); };
};

/* ---------- Energy Assistant (deterministic) ---------- */
S3.chat = S3.chat || {};
const ask = async (body, label) => {
  const ctx = S3.fctx; if (!ctx) return; const key = `${ctx.sid}:${S3.sel.date}`, log = S3.chat[key] || (S3.chat[key] = []);
  log.push({u:label}); renderChat(ctx);
  try { const a = await post("assistant", Object.assign({site:ctx.sid, date:S3.sel.date, run:S3.run.run_id}, body)); log.push({a}); }
  catch(e){ log.push({a:{reply:`I could not answer: ${e.message}`, facts:[]}}); }
  renderChat(ctx);
};
async function assistantPanel(ctx){
  const key = `${ctx.sid}:${S3.sel.date}`;
  if (!S3.chat[key] || !S3.chat[key].length){ S3.chat[key] = []; const a = await post("assistant", {site:ctx.sid, date:S3.sel.date, run:S3.run.run_id, intent:"recommend"}); S3.chat[key].push({a}); }
  renderChat(ctx);
}
function renderChat(ctx){
  const box = $("#fasst", ctx.el); if (!box) return; const key = `${ctx.sid}:${S3.sel.date}`, log = S3.chat[key] || [], last = [...log].reverse().find(x => x.a);
  box.innerHTML = `<h3>${ic("chat")} SuryaSetu Energy Assistant</h3><div class="tiny muted">Deterministic and data-backed: answers come only from this site's computed plan. No language model is connected.</div>
    <div class="chat">${log.map(x => x.u ? `<div class="msg u">${esc(x.u)}</div>` : `<div class="msg a">${esc(x.a.reply)}${x.a.facts && x.a.facts.length ? `<ul>${x.a.facts.map(f => `<li>${esc(f)}</li>`).join("")}</ul>` : ""}</div>`).join("")}</div>
    ${last && last.a.actions ? `<div class="actions" style="margin-top:4px"><button class="approve" data-act="approve" ${last.a.actions.approve ? "" : "disabled"}>Approve</button><button data-act="modify" ${last.a.actions.modify ? "" : "disabled"}>Modify…</button><button class="reject" data-act="reject" ${last.a.actions.reject ? "" : "disabled"}>Reject</button><button data-act="schedule">View schedule</button><button data-act="network">Network impact</button></div>` : ""}
    <div class="qchips mt">${(last && last.a.questions || []).map(q => `<button data-q="${q.intent}">${esc(q.text)}</button>`).join("")}</div>
    <div class="askrow"><input id="askT" placeholder="Ask about this plan…" aria-label="Ask the assistant"><button id="askB">Ask</button></div>`;
  const c = $(".chat", box); c.scrollTop = c.scrollHeight;
  $$("[data-q]", box).forEach(b => b.onclick = () => ask({intent:b.dataset.q}, b.textContent));
  const send = () => { const t = $("#askT", box).value.trim(); if (t) ask({text:t}, t); };
  $("#askB", box).onclick = send; $("#askT", box).onkeydown = e => { if (e.key === "Enter") send(); };
  $$("[data-act]", box).forEach(b => b.onclick = () => { const a = b.dataset.act;
    if (a === "approve" || a === "reject") return decide(ctx, a);
    if (a === "network") return ask({intent:"network"}, "What is the network impact?");
    S3.sel.tab[ctx.fac] = "recs"; SS.render(); });
}

/* ---------- System Impact panel ---------- */
async function impactPanel(ctx){
  const box = $("#fimp", ctx.el); if (!box) return;
  try {
    const m = await S3.c(`imp:${ctx.sid}:${S3.sel.date}`, `impact/${ctx.sid}?date=${S3.sel.date}`);
    box.innerHTML = `<h3>${ic("grid")} System Impact</h3><div class="imprun">Run <code>${esc(m.run_id)}</code> vs reference <code>${esc(m.reference_run_id)}</code> · ${esc(S3.sel.date)}<br>${esc(m.label)}</div>
      <table style="table-layout:fixed;width:100%"><tr><th style="width:38%">Level</th><th class="n">Moved today</th><th class="n">Δ vs ref</th></tr>
      <tr><td><b>Your site</b></td><td class="n">${fmt(m.site.moved_kwh, 1)} kWh</td><td class="n">—</td></tr>
      ${m.path.map(p => `<tr><td>${esc(p.node_id)}</td><td class="n">${fmt(p.day_moved_kwh, 1)} kWh</td><td class="n">${sgn(p.day_moved_kwh - p.day_moved_reference_kwh, 1)}</td></tr>`).join("")}</table>
      ${kvs([["Your evening import (17–22 h)", `${kwh(m.site.unmanaged_evening_import_kwh, 2)} → ${kwh(m.site.evening_import_kwh, 2)}`], ["Bank evening energy vs ref", `${sgn(m.path[0].evening_kwh_run - m.path[0].evening_kwh_reference, 2)} kWh`]])}
      <div class="tiny muted mt">Moved energy on coincident 15-minute intervals; Δ = this run minus the reference run. Your evening import: unmanaged → this run. ${esc(m.evidence)}</div>
      <div class="actions"><button id="impD">Open in DISCOM</button><button id="impS">Open in SLDC</button></div>`;
    $("#impD", box).onclick = () => { S3.sel.bank = m.path[0].node_id; SS.go("ops", "transformer"); };
    $("#impS", box).onclick = () => SS.go("sldc", "system");
  } catch(e){ box.innerHTML = `<h3>System Impact</h3><div class="note bad small">${esc(e.message)}</div>`; }
}
Object.keys(FAC).forEach(f => reg("customer-" + f, facility(f)));

/* ================================================================== DISCOM additions */
SS.pages["ops-portfolio"] = el => (SS.pages["customer-sites"])(el); sec("ops-portfolio");
reg("ops-flex", async (el, r) => {
  const date = S3.sel.date, f = await S3.c("dflex:" + date, `discom/flex?date=${date}`), all = await S3.c("dflex:all", "discom/flex");
  const t = all.totals, td = f.totals;
  el.innerHTML = `<div class="pagehead"><h2>Flexibility management</h2><p class="muted">Demand-side management portfolio from run <code>${esc(r.run_id)}</code>. Scheduled flexibility is a simulation input, never a physically delivered quantity.</p></div>${runBadge(r)}
    <div class="seg-ctl"><label>Day ${dateSel("dfd", date)}</label></div>
    <div class="kpis">${[["Available", t.available], ["Recommended", t.recommended], ["Approved (assumed consent + decisions)", t.approved], ["Scheduled in simulation", t.scheduled], ["Simulated shifted", t.simulated_shifted]].map(([l, v]) => `<div class="kpi grn"><div class="l">${l} · 28 d</div><div class="v">${kwh(v, 0)}</div></div>`).join("")}<div class="kpi"><div class="l">Verified physical delivery</div><div class="v">—</div><div class="n">unavailable</div></div></div>
    <div class="grid g2"><div class="panel"><h3>By transformer bank and feeder (28 days)</h3><div class="scroll" style="max-height:420px"><table><tr><th>Node</th><th class="n">Available</th><th class="n">Recommended</th><th class="n">Approved</th><th class="n">Scheduled</th><th class="n">Simulated shifted</th><th class="n">Max loading</th></tr>
      ${all.nodes.map(n => `<tr class="click" data-node="${n.node_id}"><td><b>${n.node_id}</b> <span class="tiny muted">${n.level}</span></td><td class="n">${fmt(n.available_kwh, 0)}</td><td class="n">${fmt(n.recommended_kwh, 0)}</td><td class="n">${fmt(n.approved_kwh, 0)}</td><td class="n">${fmt(n.scheduled_kwh, 0)}</td><td class="n">${fmt(n.simulated_shifted_kwh, 0)}</td><td class="n">${pct(n.max_loading, 0)}</td></tr>`).join("")}</table></div><div class="tiny muted">kWh over 28 days.</div></div>
      <div class="panel"><h3>Time profile, ${esc(date)} (all banks)</h3><div class="chart"><canvas id="df1"></canvas></div><div class="tiny muted">Hourly means. Rebound is the same energy consumed in its new slot.</div>
        <h3 class="mt">Opt-outs, rejections and infeasible requests</h3>${kvs([["Opted out (whole run)", f.opt_outs.length ? f.opt_outs.join(", ") : "none"], ["Equipment unavailable", f.unavailable.length ? f.unavailable.join(", ") : "none"], ["Plant participation", f.plant_participation ? "on" : "off"],
          ["Consumer decisions", f.decisions.length ? f.decisions.map(x => `${x.site} ${x.date.slice(5)}: ${x.action} → ${x.status}`).join("; ") : "none in this run"]])}
        <div class="small mt">Day ${esc(date)}: scheduled ${kwh(td.scheduled, 0)} · simulated shifted ${kwh(td.simulated_shifted, 0)}</div></div></div>`;
  const sum = k => Array.from({length:24}, (_, h) => f.hourly[k].reduce((a, row) => a + row[h], 0));
  SS.chart("df1", {type:"bar", data:{labels:Array.from({length:24}, (_, h) => String(h).padStart(2, "0")), datasets:[{label:"Scheduled kW", data:sum("scheduled_kw"), backgroundColor:"rgba(128,103,178,.45)"}, {label:"Simulated shifted (removed) kW", data:sum("shifted_kw"), backgroundColor:"rgba(18,107,79,.6)"}, {label:"Rebound kW", data:sum("rebound_kw"), backgroundColor:"rgba(229,138,43,.6)"}]},
    options:{maintainAspectRatio:false, plugins:{legend:{position:"bottom"}}, scales:{y:{title:{display:true, text:"kW (hourly mean)"}}}}});
  $("#dfd", el).onchange = e => { S3.sel.date = e.target.value; SS.render(); };
  $$("[data-node]", el).forEach(t => t.onclick = () => U.openNode(t.dataset.node));
});
reg("ops-demand", async (el, r) => {
  const date = S3.sel.date, d = await S3.c("ddem:" + date, `discom/demand?date=${date}`), x = d.exposure;
  el.innerHTML = `<div class="pagehead"><h2>Demand and procurement</h2><p class="muted">Distribution demand, solar and net grid demand for procurement planning. This is DISCOM procurement context, not SLDC generation dispatch.</p></div>${runBadge(r)}
    <div class="seg-ctl"><label>Day ${dateSel("ddd", date)}</label></div>
    <div class="kpis">${[["Peak-period energy (17–22 h)", `${mwh(x.unmanaged.peak_kwh)} → ${mwh(x.coordinated.peak_kwh)}`], ["Other hours", `${mwh(x.unmanaged.other_kwh)} → ${mwh(x.coordinated.other_kwh)}`],
      ["Procurement proxy cost", `${rs(x.unmanaged.proxy_cost_inr, 0)} → ${rs(x.coordinated.proxy_cost_inr, 0)}`], ["Peak-exposure change", mwh(x.coordinated.peak_kwh - x.unmanaged.peak_kwh)]].map(([l, v]) => `<div class="kpi blu"><div class="l">${l}</div><div class="v" style="font-size:16px">${v}</div></div>`).join("")}</div>
    <div class="grid g2"><div class="panel"><h3>Demand forecast and uncertainty (sum of sites)</h3><div class="chart"><canvas id="dd1"></canvas></div><div class="tiny muted">d10/d90 are summed site bands (uncalibrated ±22 %); summing overstates aggregate spread.</div></div>
      <div class="panel"><h3>Net grid demand at GRID-001</h3><div class="chart"><canvas id="dd2"></canvas></div><div class="tiny muted">Includes the loss proxy. Unmanaged vs this run.</div></div></div>
    <div class="grid g2"><div class="panel"><h3>Solar generation and export</h3><div class="chart"><canvas id="dd3"></canvas></div></div>
      <div class="panel"><h3>Procurement assumptions</h3>${kvs([["Peak-slot value", `₹${d.procurement.peak_inr_kwh}/kWh`], ["Other slots", `₹${d.procurement.offpeak_inr_kwh}/kWh`], ["Peak window", esc(d.procurement.peak_window)]])}<div class="tiny muted mt">${esc(d.procurement.note)}</div>
        <div class="small mt">Scenario comparisons across policies and stress cases: <a href="#sldc/compare">Scenario comparison</a> · <a href="#batch/run">Run Batch</a>.</div></div></div>`;
  SS.chart("dd1", line([{label:"d90", data:d.demand_forecast_d90_kw, borderColor:"#B9C7D3", borderDash:[2, 3], borderWidth:1}, {label:"Forecast d50", data:d.demand_forecast_d50_kw, borderColor:"#8CA2B5", borderDash:[5, 4]}, {label:"d10", data:d.demand_forecast_d10_kw, borderColor:"#B9C7D3", borderDash:[2, 3], borderWidth:1}, {label:"Demand (replay)", data:d.demand_actual_kw, borderColor:SS.COL.base}], "kW"));
  SS.chart("dd2", line([{label:"Unmanaged", data:d.net_unmanaged_kw, borderColor:SS.COL.base}, {label:"This run (simulated)", data:d.net_coordinated_kw, borderColor:SS.COL.opt}], "kW"));
  SS.chart("dd3", line([{label:"Solar (after curtailment)", data:d.solar_kw, borderColor:SS.COL.sun}, {label:"Solar forecast", data:d.solar_forecast_kw, borderColor:"#F4C27F", borderDash:[5, 4]}, {label:"Export, this run", data:d.export_kw, borderColor:SS.COL.blue}, {label:"Export, unmanaged", data:d.export_unmanaged_kw, borderColor:"#B9C7D3", borderDash:[3, 3]}], "kW"));
  $("#ddd", el).onchange = e => { S3.sel.date = e.target.value; SS.render(); };
});

/* ================================================================== SLDC */
const sldcHead = (r, t, p) => `<div class="pagehead"><h2>${t}</h2><p class="muted">${p}</p></div>${runBadge(r)}<div class="note warn small">Aggregated, authorised view of the fictional Surya Nagar 300 portfolio (DISCOM-001). No household, appliance or transformer-bank data; no SLDC or GRID-INDIA connection; no authority to dispatch generation.</div>`;
reg("sldc-system", async (el, r) => {
  const date = S3.sel.date, [d, s] = await Promise.all([S3.c("sldc:" + date, `sldc?date=${date}`), S3.c("sup:" + date, `system/supply?date=${date}`)]), b = d.balancing;
  el.innerHTML = sldcHead(r, "SLDC system view · demand, net load and ramps", "How distributed flexibility may influence demand and the evening ramp at the receiving point GRID-001.") +
    `<div class="seg-ctl"><label>Day ${dateSel("ssd", date)}</label></div>
    <div class="kpis">${[["Evening peak (17–22 h)", `${fmt(b.evening_peak_baseline_kw / 1000, 2)} → ${fmt(b.evening_peak_coordinated_kw / 1000, 2)} MW`], ["Evening ramp 16→20 h (net load)", `${fmt(s.summary.evening_ramp_16_20_mw_unmanaged, 2)} → ${fmt(s.summary.evening_ramp_16_20_mw_coordinated, 2)} MW`],
      ["Max 15-min up-ramp", `${fmt(b.max_up_ramp_baseline_kw, 0)} → ${fmt(b.max_up_ramp_coordinated_kw, 0)} kW`], ["Evening energy moved", mwh(b.evening_energy_moved_kwh)]].map(([l, v]) => `<div class="kpi grn"><div class="l">${l}</div><div class="v" style="font-size:17px">${v}</div></div>`).join("")}</div>
    <div class="grid g2"><div class="panel"><h3>Demand profile and forecast uncertainty</h3><div class="chart"><canvas id="sy1"></canvas></div><div class="tiny muted">${esc(s.bands_note)}</div></div>
      <div class="panel"><h3>Net load (demand − distributed solar)</h3><div class="chart"><canvas id="sy2"></canvas></div><div class="tiny muted">Coordinated = this run; distributed solar after export limits.</div></div></div>
    <div class="grid g2"><div class="panel"><h3>Ramps (15-minute change in net demand)</h3><div class="chart"><canvas id="sy3"></canvas></div></div>
      <div class="panel"><h3>Aggregated flexibility by portfolio, ${esc(date)}</h3><table><tr><th>Portfolio</th><th class="n">Sites</th><th class="n">Approved</th><th class="n">Scheduled</th><th class="n">Simulated</th></tr>
        ${Object.entries(d.by_category).map(([k, c]) => `<tr><td>${CATN[k]}</td><td class="n">${c.sites}</td><td class="n">${kwh(c.approved_kwh, 0)}</td><td class="n">${kwh(c.scheduled_kwh, 0)}</td><td class="n">${kwh(c.delivered_kwh, 0)}</td></tr>`).join("")}</table>
        <div class="tiny muted">Only DISCOM-001 exists in the dataset; portfolios are the four facility classes. Verified delivery: unavailable.</div></div></div>`;
  SS.chart("sy1", line([{label:"d90", data:s.demand_forecast_d90_mw, borderColor:"#B9C7D3", borderDash:[2, 3], borderWidth:1}, {label:"Gross demand forecast d50", data:s.demand_forecast_d50_mw, borderColor:"#8CA2B5", borderDash:[5, 4]}, {label:"d10", data:s.demand_forecast_d10_mw, borderColor:"#B9C7D3", borderDash:[2, 3], borderWidth:1},
    {label:"Net demand, unmanaged", data:s.demand_unmanaged_mw, borderColor:SS.COL.base}, {label:"Net demand, this run", data:s.demand_coordinated_mw, borderColor:SS.COL.opt}], "MW"));
  SS.chart("sy2", line([{label:"Net load, unmanaged", data:s.demand_unmanaged_mw, borderColor:SS.COL.base}, {label:"Net load, this run", data:s.demand_coordinated_mw, borderColor:SS.COL.opt}, {label:"Distributed solar", data:s.distributed_solar_mw, borderColor:SS.COL.sun}, {label:"Net-load forecast", data:s.net_load_forecast_mw, borderColor:"#8CA2B5", borderDash:[5, 4]}], "MW"));
  SS.chart("sy3", line([{label:"Unmanaged", data:d.baseline_ramp_kw, borderColor:SS.COL.base}, {label:"This run", data:d.ramp_kw, borderColor:SS.COL.opt}], "kW per 15 min"));
  $("#ssd", el).onchange = e => { S3.sel.date = e.target.value; SS.render(); };
});
reg("sldc-supply", async (el, r) => {
  const date = S3.sel.date, A = S3.sel.supply || {}, qs = Object.entries(A).map(([k, v]) => `&${k}=${v}`).join("");
  const s = await S3.get(`system/supply?date=${date}${qs}`), x = s.summary;
  el.innerHTML = sldcHead(r, "Supply-mix scenario (ASSUMED portfolio)", "An explicitly modelled supply portfolio for the aggregate: what residual balancing (thermal) requirement and evening ramp could follow from coordinated distributed demand, under stated assumptions.") +
    `<div class="note small" style="border-left:3px solid var(--purple)"><b>Scenario, not dispatch.</b> ${esc(s.evidence)}</div>
    <div class="grid g-side"><div class="panel"><h3>Supply portfolio and residual thermal requirement, ${esc(date)}</h3><div class="chart tall"><canvas id="su1"></canvas></div><div class="tiny muted">Stacked: must-run block, utility-scale solar (package yield) and the balancing thermal requirement for this run's demand. Dashed: thermal requirement for unmanaged demand.</div></div>
      <div class="panel tint"><h3>${ic("gear")} Scenario inputs (purple = assumed)</h3>${s.assumptions.map(a => `<label class="small" style="display:block;margin:6px 0">${esc(a.label)}<input type="number" step="0.5" min="0" max="200" data-sa="${a.key}" value="${a.value}" style="width:100%"><span class="tiny ${a.changed ? "warn" : "muted"}">${a.changed ? "changed · " : ""}default ${a.default}</span></label>`).join("")}
        <div class="actions"><button class="approve" id="saGo">Recalculate</button><button id="saRe">Defaults</button></div>
        <h3 class="mt">Estimated effect of this run</h3>${kvs([["Thermal energy", `${fmt(x.thermal_mwh_unmanaged, 2)} → ${fmt(x.thermal_mwh_coordinated, 2)} MWh`], ["Thermal peak", `${fmt(x.thermal_peak_mw_unmanaged, 2)} → ${fmt(x.thermal_peak_mw_coordinated, 2)} MW`],
          ["Ramp 16→20 h", `${fmt(x.evening_ramp_16_20_mw_unmanaged, 2)} → ${fmt(x.evening_ramp_16_20_mw_coordinated, 2)} MW`], ["Max hourly ramp 15–21 h", `${fmt(x.max_hourly_ramp_15_21_mw_unmanaged, 2)} → ${fmt(x.max_hourly_ramp_15_21_mw_coordinated, 2)} MW/h`],
          ["Surplus at technical minimum", `${fmt(x.surplus_mwh_unmanaged, 2)} → ${fmt(x.surplus_mwh_coordinated, 2)} MWh`]])}
        <div class="tiny muted">Estimated residual requirement under these assumptions; not an actual thermal generation reduction.</div></div></div>`;
  const stack = (l, v, c) => ({label:l, data:v, borderColor:c, backgroundColor:c + "66", fill:true, pointRadius:0, borderWidth:1, stack:"s"});
  SS.chart("su1", {type:"line", data:{labels:HH, datasets:[stack("Must-run block", s.must_run_mw, "#5B6B78"), stack("Utility-scale solar", s.utility_solar_mw, "#E58A2B"), stack("Thermal requirement (this run)", s.thermal_coordinated_mw, "#8067B2"),
    {label:"Thermal requirement (unmanaged)", data:s.thermal_unmanaged_mw, borderColor:"#BE3E3E", borderDash:[5, 4], pointRadius:0, borderWidth:1.5, fill:false}, {label:"Net load (this run)", data:s.demand_coordinated_mw, borderColor:"#172B26", pointRadius:0, borderWidth:1.5, fill:false}]},
    options:SS.lineOpts("MW", {scales:{x:{ticks:{maxTicksLimit:12}, grid:{display:false}}, y:{stacked:true, title:{display:true, text:"MW"}}}, plugins:{legend:{position:"bottom"}}})});
  $("#saGo", el).onclick = () => { const a = {}; $$("[data-sa]", el).forEach(i => { a[i.dataset.sa] = +i.value; }); S3.sel.supply = a; SS.render(); };
  $("#saRe", el).onclick = () => { S3.sel.supply = {}; SS.render(); };
});
reg("sldc-flex", async (el, r) => {
  const date = S3.sel.date, [d, n] = await Promise.all([S3.c("sldc:" + date, `sldc?date=${date}`), S3.c("netagg", "network")]);
  const st = n.nodes.filter(x => x.level === "station" || x.level === "grid");
  el.innerHTML = sldcHead(r, "Aggregated flexibility", "Available, approved, scheduled and simulated flexibility by portfolio and by substation. Aggregates only.") +
    `<div class="seg-ctl"><label>Day ${dateSel("sfd", date)}</label></div>
    <div class="grid g2"><div class="panel"><h3>By portfolio, ${esc(date)}</h3><div class="chart"><canvas id="sf1"></canvas></div></div>
      <div class="panel"><h3>By substation (28 days)</h3><table><tr><th>Node</th><th class="n">Sites</th><th class="n">Shifted (sim.)</th><th class="n">Peak change</th><th class="n">Max loading</th></tr>
        ${st.map(x => `<tr><td><b>${x.node_id}</b> <span class="tiny muted">${x.hv_kv} kV</span></td><td class="n">${x.sites}</td><td class="n">${kwh(x.run.shifted_kwh, 0)}</td><td class="n">${kw(-x.run.peak_reduction_kw, 1)}</td><td class="n">${pct(x.run.max_loading)}</td></tr>`).join("")}</table>
        <div class="tiny muted">${esc(n.scope || "")}</div></div></div>
    <div class="panel"><h3>Approved, scheduled and simulated flexibility at GRID-001</h3><div class="chart"><canvas id="sf2"></canvas></div></div>`;
  const cats = Object.keys(d.by_category);
  SS.chart("sf1", {type:"bar", data:{labels:cats.map(c => CATN[c]), datasets:[["approved_kwh", "Approved", "rgba(140,197,160,.8)"], ["scheduled_kwh", "Scheduled", "rgba(128,103,178,.6)"], ["delivered_kwh", "Simulated", "rgba(18,107,79,.8)"]].map(([k, l, c]) => ({label:l, data:cats.map(x => d.by_category[x][k]), backgroundColor:c}))},
    options:{maintainAspectRatio:false, plugins:{legend:{position:"bottom"}}, scales:{y:{title:{display:true, text:"kWh"}}}}});
  SS.chart("sf2", line([{label:"Approved", data:d.approved_kw, borderColor:"#8CC5A0"}, {label:"Scheduled", data:d.scheduled_kw, borderColor:SS.COL.purple}, {label:"Simulated delivered", data:d.delivered_kw, borderColor:SS.COL.opt}, {label:"Rebound", data:d.rebound_kw, borderColor:SS.COL.red, borderDash:[4, 3]}], "kW"));
  $("#sfd", el).onchange = e => { S3.sel.date = e.target.value; SS.render(); };
});
reg("sldc-compare", async (el, r) => {
  const date = S3.sel.date, c = await S3.c("cmp:" + date, `system/compare?date=${date}`);
  el.innerHTML = sldcHead(r, "Scenario comparison", "The same day across scenarios, each executed by the engine (cached): unmanaged, reference, plant opted out, all customers override, low solar and the active run.") +
    `<div class="seg-ctl"><label>Day ${dateSel("scd", date)}</label></div>
    <div class="grid g2"><div class="panel"><div class="scroll"><table><tr><th>Scenario</th><th>Run</th><th class="n">Peak kW</th><th class="n">Evening MWh</th><th class="n">Ramp 16→20 h kW</th><th class="n">Moved kWh</th><th class="n">DISCOM net (28 d)</th></tr>
      ${c.rows.map(x => `<tr${x.run_id === r.run_id ? ' class="hl"' : ""}><td><b>${esc(x.scenario)}</b><div class="tiny muted">${esc(x.kind)}</div></td><td><code>${esc(x.run_id || "—")}</code></td><td class="n">${fmt(x.peak_kw, 0)}</td><td class="n">${fmt(x.evening_mwh, 2)}</td><td class="n">${fmt(x.ramp_16_20_kw, 0)}</td><td class="n">${fmt(x.moved_kwh_day, 0)}</td><td class="n">${x.discom_net_28d === null ? "—" : money(x.discom_net_28d)}</td></tr>`).join("")}</table></div>
      <div class="tiny muted">${esc(c.note)}</div></div><div class="panel"><h3>Evening energy by scenario</h3><div class="chart"><canvas id="sc9"></canvas></div></div></div>`;
  SS.chart("sc9", {type:"bar", data:{labels:c.rows.map(x => x.scenario), datasets:[{label:"Evening MWh (17–22 h)", data:c.rows.map(x => x.evening_mwh), backgroundColor:c.rows.map(x => x.run_id === r.run_id ? SS.COL.opt : "#B9C7D3")}]},
    options:{maintainAspectRatio:false, indexAxis:"y", plugins:{legend:{display:false}}, scales:{x:{title:{display:true, text:"MWh"}}}}});
  $("#scd", el).onchange = e => { S3.sel.date = e.target.value; SS.render(); };
});

/* ================================================================== Integration Centre */
const STCLS = {"CONNECTED · LOCAL DATASET":"st-conn", "SANDBOX ROUND TRIP":"st-sand", "MOCK":"st-mock", "DESIGN ONLY":"st-design", "EXTERNAL FEED · REACHABLE":"st-ext", "EXTERNAL FEED · UNREACHABLE":"st-design", "ERROR":"st-err"};
reg("integ-centre", async (el, r) => {
  spin(el, "running the interface checks (encoders and data sources)…");
  const c = await SS.api(`/api/s300/integrations?date=${S3.sel.date}`);
  const groups = [...new Set(c.interfaces.map(x => x.group))];
  el.innerHTML = `<div class="pagehead"><h2>Integration Centre</h2><p class="muted">How SuryaSetu would connect to meters, chargers, buildings, plants, DISCOM and SLDC systems, and what actually runs in this build. Checked ${esc(c.checked)}.</p></div>
    <div class="note warn"><b>Honest status.</b> ${esc(c.note)}</div>
    <div class="kpis">${Object.entries(c.counts).map(([k, v]) => `<div class="kpi"><div class="l"><span class="st-chip ${STCLS[k] || "st-design"}">${esc(k)}</span></div><div class="v">${v}</div><div class="n">${esc(c.legend[k] || "")}</div></div>`).join("")}</div>
    ${groups.map(g => `<div class="panel"><h3>${esc(g)}</h3><div class="scroll"><table><tr><th>System or asset</th><th>Protocol / interface</th><th>Consumes</th><th>Produces</th><th>Direction</th><th>Status</th><th>Last update</th></tr>
      ${c.interfaces.filter(x => x.group === g).map(x => `<tr><td><b>${esc(x.system)}</b><div class="tiny muted">${esc(x.evidence)}</div></td><td class="small">${esc(x.protocol)}</td><td class="small">${esc(x.consumes)}</td><td class="small">${esc(x.produces)}</td><td class="small">${esc(x.direction)}</td>
        <td><span class="st-chip ${STCLS[x.status] || "st-design"}">${esc(x.status)}</span><div class="tiny muted">${esc(x.control)}</div></td><td class="small">${esc(x.last_update || "—")}</td></tr>`).join("")}</table></div></div>`).join("")}
    <div class="panel tint"><h3>Path to deployment</h3><ol class="small"><li>Authorised MDMS export (IEC 61968-9) for a pilot feeder replaces the synthetic meter data.</li><li>OCPP central-system sandbox with one charger vendor; OpenADR 2.0b VEN certified against the DISCOM's VTN.</li>
      <li>Read-only BMS (BACnet) and plant historian (OPC UA) connections; any write path only after customer approval and site safety review.</li><li>DISCOM GIS/SCADA model import (CIM) to replace the hypothetical network; SLDC aggregate exchange under an SLDC-approved procedure.</li><li>Measurement and verification against metered baselines before any claim of delivered flexibility.</li></ol></div>`;
});

/* ================================================================== guided demonstration */
const STEPS = [
  {t:"SuryaSetu landing page", p:"What the product does, the three portals and the active environment.", go:() => SS.go("start", "welcome")},
  {t:"Enter the Consumer Portal", p:"Facility workspaces for businesses: Commercial, Industry and Office. Households use SuryaSetu Home.", go:() => { S3.sel.tab.industry = "overview"; SS.go("customer", "industry"); }},
  {t:"Select the fertiliser plant", p:"SITE-300 and its 400 kW packing line, on replay day 26 March 2026 (the package's own replay day).", go:() => { S3.sel.fac.industry = "SITE-300"; S3.sel.date = "2026-03-26"; S3.sel.tab.industry = "overview"; SS.go("customer", "industry"); SS.render(); }},
  {t:"View tomorrow's forecast", p:"Historical replay of the day-ahead forecast (demand bands, solar) for the plant.", go:() => { S3.sel.tab.industry = "tomorrow"; S3.sel.plan.mode = "replay"; SS.go("customer", "industry"); SS.render(); }},
  {t:"Ask the assistant", p:"The Energy Assistant answers from the computed plan only.", go:() => { S3.sel.tab.industry = "recs"; SS.go("customer", "industry"); SS.render(); setTimeout(() => ask({intent:"recommend"}, "What do you recommend?"), 900); }},
  {t:"Approve the packing-line schedule", p:"Approval changes the scenario inputs; the engine re-runs all 300 sites and issues a new run ID.", act:"Approve now",
    go:() => { S3.sel.tab.industry = "recs"; SS.go("customer", "industry"); SS.render(); },
    run:async () => { const ctx = S3.fctx; if (ctx && ctx.sid === "SITE-300") await decide(ctx, "approve"); }},
  {t:"Plant savings", p:"Cost & savings tab: the plant's 12-month saving on the real MERC tariff, the same figure as in SuryaSetu Business.", go:() => { S3.sel.tab.industry = "cost"; SS.go("customer", "industry"); SS.render(); }},
  {t:"DISCOM: transformer and feeder", p:"BANK-024 (the plant's transformer) shows the same run ID and the moved energy.", go:() => { S3.sel.bank = "BANK-024"; SS.go("ops", "transformer"); }},
  {t:"SLDC: aggregated impact", p:"System demand, net load and ramps for the same run. No household data at this level.", go:() => SS.go("sldc", "system")},
  {t:"Compare scenarios", p:"Unmanaged, reference, plant opted out, all-override, low solar and the active run.", go:() => SS.go("sldc", "compare")},
  {t:"Commercial economics", p:"DISCOM financial performance: the base case is negative and the break-even need is shown.", go:() => SS.go("ops", "discom")},
  {t:"Integration Centre", p:"Path to deployment and the honest status of every interface.", go:() => SS.go("integ", "centre")}];
const Tour = S3.tour = {i:-1,
  start(){ this.i = 0; SS.store.set("tour", 0); this.show(); STEPS[0].go(); },
  show(){ let box = $("#tourBox"); if (this.i < 0){ if (box) box.remove(); return; }
    if (!box){ box = document.createElement("div"); box.id = "tourBox"; box.className = "tour"; document.body.appendChild(box); }
    const s = STEPS[this.i], ref = S3.run && S3.run.run_id === "S300R-reference";
    box.innerHTML = `<h4>Guided demonstration · step ${this.i + 1} of ${STEPS.length}</h4><div class="tt">${esc(s.t)}</div><p>${esc(s.p)}</p>
      <div class="stamp" id="tourStamp">${S3.run ? (ref ? `Showing <b>stored-equivalent results</b> (run <code>S300R-reference</code>, reproduces the stored package run).` : `Showing a <b>new run generated in this session</b>: <code>${esc(S3.run.run_id)}</code>.`) : ""}</div>
      <div class="prog"><i style="width:${100 * (this.i + 1) / STEPS.length}%"></i></div>
      <div class="tbar"><button id="tPrev" ${this.i ? "" : "disabled"}>Back</button>${s.act ? `<button class="pri" id="tAct">${esc(s.act)}</button>` : ""}<button class="pri" id="tNext">${this.i === STEPS.length - 1 ? "Finish" : "Next"}</button>
        <button id="tReset" title="Reset the demonstration to its initial state">${ic("reset")} Reset demo</button><button id="tClose">Close</button></div>`;
    $("#tPrev").onclick = () => { this.i--; SS.store.set("tour", this.i); this.show(); STEPS[this.i].go(); };
    $("#tNext").onclick = () => { if (this.i === STEPS.length - 1) return this.close(); this.i++; SS.store.set("tour", this.i); this.show(); STEPS[this.i].go(); };
    if ($("#tAct")) $("#tAct").onclick = async () => { $("#tAct").disabled = true; await s.run(); this.show(); };
    $("#tReset").onclick = () => this.reset(); $("#tClose").onclick = () => this.close(); },
  close(){ this.i = -1; SS.store.set("tour", -1); this.show(); },
  async reset(){ const r = await SS.api("/api/s300/demo/reset", {method:"POST"}); afterRun(r.run); S3.chat = {}; S3.sel.date = "2026-03-26"; S3.sel.fac.home = "SITE-001";
    toast(`Demonstration reset: run <code>${esc(r.run.run_id)}</code>, no decisions.`); this.start(); }};
function tourStamp(){ if (Tour.i >= 0) Tour.show(); }
function tourSync(){ if (Tour.i < 0){ const v = SS.store.get("tour"); if (v !== null && v !== undefined && +v >= 0 && on()){ Tour.i = +v; Tour.show(); } } }
S3.ask = ask; S3.decide = decide; S3.ic = ic; S3.toast = toast; S3.afterRun = afterRun; S3.stPill = stPill; S3.reg = reg; S3.EQIC = EQIC;
})();
