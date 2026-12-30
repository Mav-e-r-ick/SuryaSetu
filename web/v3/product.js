/* SuryaSetu Home and SuryaSetu Business — the customer-facing product.
   Two experiences on one shared engine (/api/product/*): a mobile-first household app and a professional facility app
   with a portfolio selector. Every number comes from the product API; data are labelled SIMULATED (Surya300
   demonstration accounts), CUSTOMER UPLOAD or CUSTOMER ENTERED. No device is connected: commands run in simulation. */
"use strict";
(() => {
const {$, $$, fmt, esc} = SS;
const S3 = SS.S3, U = S3.ui, ic = S3.ic;

/* ------------------------------------------------------------------ navigation */
const HOME = [["meena", "Meena's home"], ["today", "Today"], ["energy", "My Energy"], ["plan", "My Plan"], ["devices", "My Devices"], ["savings", "Savings"], ["reports", "Reports"], ["settings", "Settings"], ["onboard", "Set up"]];
const BIZ = [["overview", "Overview"], ["performance", "Energy Performance"], ["plan", "Tomorrow's Plan"], ["equipment", "Equipment & Flexibility"], ["recommendations", "Recommendations"],
  ["savings", "Cost & Savings"], ["reports", "Reports"], ["settings", "Site Settings"], ["onboard", "Add a site"]];
U.NAV300.home = HOME; U.NAV300.biz = BIZ; U.LEG.nav.home = HOME; U.LEG.nav.biz = BIZ;
SS.NAV.home = HOME; SS.NAV.biz = BIZ;
const ICON = {meena:"home", today:"home", energy:"sldc", plan:"play", devices:"plug", savings:"check", reports:"pkg", settings:"gear", onboard:"plug", overview:"office", performance:"sldc",
  equipment:"plug", recommendations:"chat"};

/* ------------------------------------------------------------------ account context */
const P = S3.prod = S3.prod || {};
const ls = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch(e){ return null; } };
P.acc = {home:ls("ss_prod_home") || "ACC-HOME-DEMO", biz:ls("ss_prod_biz") || "ACC-BIZ-DEMO"};
P.site = {home:ls("ss_prod_home_site"), biz:ls("ss_prod_biz_site")};
const kind = () => SS.state.area === "biz" ? "biz" : "home";
const api = (path, opt = {}) => SS.api(`/api/product${path}`, Object.assign({}, opt, {headers:Object.assign({"Content-Type":"application/json", "X-SuryaSetu-Account":P.acc[kind()]}, opt.headers || {})}));
const post = (p, b, m = "POST") => api(p, {method:m, body:JSON.stringify(b || {})});
const cache = {};
const cget = (p) => { const k = P.acc[kind()] + p; if (!cache[k]) cache[k] = api(p).catch(e => { delete cache[k]; throw e; }); return cache[k]; };
const bust = () => Object.keys(cache).forEach(k => delete cache[k]);
P.bust = bust;

/* ------------------------------------------------------------------ helpers */
const rs = (v, d = 0) => v === null || v === undefined ? "—" : `${v < 0 ? "−" : ""}₹${Math.abs(v).toLocaleString("en-IN", {maximumFractionDigits:d, minimumFractionDigits:d})}`;
const kw = (v, d = 1) => v === null || v === undefined ? "—" : `${fmt(v, d)} kW`;
const kwh = (v, d = 1) => v === null || v === undefined ? "—" : `${fmt(v, d)} kWh`;
const hh = h => h === null || h === undefined ? "—" : h === 24 ? "24:00" : `${String(Math.floor(h % 24)).padStart(2, "0")}:${String(Math.round((h % 1) * 60)).padStart(2, "0")}`;
const SRC = {SIMULATED:["sim", "SIMULATED data"], "CUSTOMER UPLOAD":["up", "Your uploaded data"], "CUSTOMER ENTERED":["up", "Entered by you"]};
const src = s => { const [c, t] = SRC[s] || ["sim", s || "—"]; return `<span class="srcchip ${c}" title="Data source">${ic("shield")}${esc(t)}</span>`; };
const STATE = {"Awaiting approval":["warn", "clock"], "Approved":["ok", "check"], "Scheduled":["ok", "check"], "Command sent":["info", "play"], "Command acknowledged":["info", "check"],
  "Action observed":["ok", "check"], "Rejected":["mute", "reset"], "Manually overridden":["mute", "reset"], "Failed safely":["warn", "shield"], "Unavailable":["mute", "reset"],
  "Recommended":["warn", "chat"], "Eligible for scheduling":["mute", "gear"], "Available for flexibility":["info", "plug"], "Connected but monitoring only":["mute", "shield"], "Not connected":["mute", "plug"]};
const st = s => { const [c, i] = STATE[s] || ["mute", "gear"]; return `<span class="stchip ${c}">${ic(i)}${esc(s)}</span>`; };
const CLS = {A:"Shiftable", B:"Thermally flexible", C:"Curtailable", D:"Storage", E:"Process-flexible", F:"Essential / monitored"};
const cls = c => `<span class="clchip c${c}" title="${CLS[c]}">${c} · ${CLS[c]}</span>`;
const sec = key => { let el = document.getElementById(key); if (!el){ el = document.createElement("section"); el.className = "page"; el.id = key; $("main").appendChild(el); } return el; };
const toast = t => S3.toast ? S3.toast(t) : alert(t);
const errBox = (e, where) => `<div class="pempty err">${ic("shield", "lg")}<h3>${/permission/i.test(e.message) ? "Permission needed" : "Something went wrong"}</h3><p>${esc(e.message)}</p>${/permission/i.test(e.message) ? `<a class="pbtn" href="#${kind()}/settings">Review permissions</a>` : ""}</div>`;
const loading = t => `<div class="pempty"><span class="spinner"></span><p>${esc(t || "Loading…")}</p></div>`;
const empty = (t, p, a) => `<div class="pempty">${ic("plug", "lg")}<h3>${esc(t)}</h3><p>${esc(p)}</p>${a || ""}</div>`;

/* ------------------------------------------------------------------ shell */
async function shell(el, page, fn){
  const k = kind(), nav = k === "home" ? HOME : BIZ;
  $$("section.page").forEach(s => { if (s !== el && /^(home|biz)-/.test(s.id) && s.innerHTML) s.innerHTML = ""; });   // one product shell in the DOM: ids stay unique
  document.body.classList.add("product-mode", `pm-${k}`); document.body.classList.remove(`pm-${k === "home" ? "biz" : "home"}`);
  el.innerHTML = `<div class="pshell ${k}"><header class="phead"><div class="pbrand">${ic("solar", "lg")}<div><b>SuryaSetu ${k === "home" ? "Home" : "Business"}</b><span id="pAcc">…</span></div></div>
      ${k === "biz" ? `<div class="pbanner" role="status">${ic("shield")}SYNTHETIC SITE · REAL TARIFF · SIMULATED EXECUTION</div>` : page === "meena" ? `<div class="pbanner" role="status">${ic("shield")}REAL CEEW METER · MODELLED E-CAR · SIMULATED EXECUTION</div>` : `<div class="pbanner" role="status">${ic("shield")}APP WALKTHROUGH · MODELLED HOME ON SURYA NAGAR 300 · Meena's results are on Meena's home</div>`}
      <div class="pctl" id="pCtl"></div><a class="pback" href="#start/welcome" title="Back to the SuryaSetu platform">Platform ›</a></header>
    <nav class="pnav" id="pNav">${nav.filter(n => n[0] !== "onboard" || page === "onboard").map(([p, l]) => `<a href="#${k}/${p}" class="${p === page ? "on" : ""}">${ic(ICON[p] || "gear")}<span>${l}</span></a>`).join("")}</nav>
    <div class="pbody" id="pBody">${loading()}</div>
    <button class="pask" id="pAsk" aria-label="Ask SuryaSetu">${ic("chat")}<span>Ask</span></button><aside class="pdrawer" id="pDrawer" hidden></aside></div>`;
  const body = $("#pBody", el), tok = el.dataset.tok = String((+el.dataset.tok || 0) + 1);
  const stale = () => el.dataset.tok !== tok || !el.contains(body);     // a newer render of this screen replaced this one
  let acc;
  try { acc = await cget("/account"); }
  catch(e){ if (!stale()) body.innerHTML = errBox(e); return; }
  if (stale()) return;
  if (!acc.sites.length){ body.innerHTML = empty("No site yet", "Add your first site to begin.", `<a class="pbtn" href="#${k}/onboard">Set up</a>`); return; }
  let sid = P.site[k];
  if (!acc.sites.some(s => s.site_id === sid)) sid = P.site[k] = acc.sites[0].site_id;
  const site = acc.sites.find(s => s.site_id === sid);
  $("#pAcc", el).textContent = `${acc.name}${acc.demo ? " · demonstration account" : ""}`;
  $("#pCtl", el).innerHTML = `${acc.sites.length > 1 || k === "biz" ? `<label class="psel">${k === "biz" ? "Site" : "Home"}<select id="pSite">${acc.sites.map(s => `<option value="${s.site_id}" ${s.site_id === sid ? "selected" : ""}>${esc(s.name)}</option>`).join("")}</select></label>` : `<span class="psitename">${esc(site.name)}</span>`}
    ${acc.automation_paused ? `<span class="stchip warn">${ic("reset")}Automation paused</span>` : ""}`;
  if ($("#pSite", el)) $("#pSite", el).onchange = e => { P.site[k] = e.target.value; ls(`ss_prod_${k}_site`, e.target.value); bust(); SS.render(); };
  $("#pAsk", el).onclick = () => drawer(el, sid);
  try { await fn(body, acc, site, sid); }
  catch(e){ if (!stale()) body.innerHTML = errBox(e); }
}
const reg = (k, p, fn) => { sec(`${k}-${p}`); SS.pages[`${k}-${p}`] = el => U.on() ? shell(el, p, fn) : (el.innerHTML = `<div class="note">SuryaSetu ${k === "home" ? "Home" : "Business"} demonstration accounts use the Surya Nagar 300 dataset. Select it in the Network menu.</div>`); };
P.reg = reg; P.api = api; P.post = post;                  // used by business.js (WP6 real-proof screens)
const r0 = SS.route; SS.route = () => { r0(); if (!["home", "biz"].includes(SS.state.area)) document.body.classList.remove("product-mode", "pm-home", "pm-biz"); };

/* ------------------------------------------------------------------ charts */
const cid = x => `${x}-${SS.state.area}-${SS.state.page}`;
const lineCfg = (sets, unit, extra) => U.line(sets, unit, extra);
const band = (lo, hi, label, color) => [{label:`${label} q90`, data:hi, borderColor:"transparent", backgroundColor:color, fill:"+1", pointRadius:0}, {label:`${label} q10`, data:lo, borderColor:"transparent", backgroundColor:"transparent", fill:false, pointRadius:0}];

/* ================================================================== TODAY (home) / OVERVIEW (business) */
async function todayView(body, acc, site, sid){
  const t = await cget(`/sites/${sid}/today`);
  if (t.status !== "ok"){ body.innerHTML = empty("Your data is not connected yet", t.note || "", `<a class="pbtn" href="#${kind()}/onboard">Connect data</a>`); return; }
  const k = kind(), s = t.so_far, rec = t.next_recommendation;
  const exp = t.now_grid_kw < 0;
  body.innerHTML = `<div class="pgreet"><div><h1>${k === "home" ? "Good " + greet() : esc(site.name)}</h1><p class="muted">${esc(t.freshness)} · ${src(t.source)}</p></div>
      <div class="pclock">${ic("clock")}<b>${esc(t.clock)}</b><span>${esc(t.replay_date || "")}</span></div></div>
    <div class="pnow"><div class="pnowmain"><div class="l">${k === "home" ? "Right now your home uses" : "Current site demand"}</div><div class="v">${kw(t.now_kw, 2)}</div>
      <div class="n">${t.now_pv_kw > 0 ? `Solar ${kw(t.now_pv_kw, 2)} · ` : ""}${exp ? `exporting ${kw(-t.now_grid_kw, 2)}` : `from the grid ${kw(t.now_grid_kw, 2)}`}</div></div>
      <div class="pmini">${[["Used today", kwh(s.load_kwh)], ["Cost so far", rs(s.cost ? s.cost.total : null)], ["Solar today", t.series.pv.some(v => v > 0) ? kwh(s.pv_kwh) : "no solar"], ["From grid", kwh(s.import_kwh)], [k === "home" ? "Sent to grid" : "Peak demand", k === "home" ? kwh(s.export_kwh) : kw(s.peak_kw)]].map(([l, v]) => `<div><span>${l}</span><b>${v}</b></div>`).join("")}</div></div>
    ${rec ? recCard(rec, sid, true) : `<div class="pcard">${ic("check")} Nothing needs your attention for tomorrow.</div>`}
    <div class="pcard"><h3>Today so far and the next 4 hours</h3><div class="chart"><canvas id="${cid("tdC")}"></canvas></div><div class="tiny muted">Dashed: forecast for the next four hours (q50). ${src(t.source)}</div></div>
    ${k === "biz" ? `<div class="pgrid2"><div class="pcard"><h3>Operational status</h3>${t.critical.length ? t.critical.map(c => `<div class="pcrit">${ic("shield")}<div><b>${esc(c.asset)}</b><div class="tiny muted">${esc(c.status)}</div></div></div>`).join("") : "<p class='muted'>No critical equipment registered.</p>"}</div>
      <div class="pcard" id="bizPlanReady">${loading("checking tomorrow's plan…")}</div></div>` : ""}`;
  const k0 = t.slot, n = t.series.load.length;
  const fut = Array(n).fill(null); t.next_hours.load_q50.forEach((v, i) => { if (k0 + 1 + i < n) fut[k0 + 1 + i] = v; });
  const past = a => a.map((v, i) => i <= k0 ? v : null);
  SS.chart(cid("tdC"), lineCfg([{label:"Your use", data:past(t.series.load), borderColor:"#126B4F"}, {label:"Solar", data:past(t.series.pv), borderColor:"#E58A2B"}, {label:"Forecast use", data:fut, borderColor:"#126B4F", borderDash:[5, 4]}], "kW"));
  bindRec(body, sid);
  if (k === "biz"){
    try { const p = await cget(`/sites/${sid}/plan`); const aw = p.recommendations.filter(r => r.state === "Awaiting approval");
      $("#bizPlanReady", body).innerHTML = `<h3>Tomorrow's plan readiness</h3><div class="prow">${st(aw.length ? "Awaiting approval" : "Approved")}<b>${aw.length} recommendation${aw.length === 1 ? "" : "s"} to review</b></div>
        <div class="prow">${ic("check")}<span>Estimated saving tomorrow <b>${rs(p.money.saving_q50)}</b> (q50) · <b>${rs(p.money.saving_low_solar_high_demand)}</b> if demand is high and solar low</span></div><a class="pbtn" href="#biz/plan">Open tomorrow's plan</a>`;
    } catch(e){ $("#bizPlanReady", body).innerHTML = errBox(e); }
  }
}
const greet = () => { const h = new Date().getHours(); return h < 12 ? "morning" : h < 17 ? "afternoon" : "evening"; };
async function overview(body, acc, site, sid){
  const rows = await Promise.all(acc.sites.map(async s => { try { const t = await cget(`/sites/${s.site_id}/today`); const p = await cget(`/sites/${s.site_id}/plan`).catch(() => null); return [s, t, p]; } catch(e){ return [s, null, null]; } }));
  const tot = rows.reduce((a, [, t]) => a + ((t && t.so_far && t.so_far.cost) ? t.so_far.cost.total : 0), 0);
  const recSum = p => (p && p.recommendations) ? p.recommendations.reduce((a, r) => a + (r.saving_inr || 0), 0) : 0;
  body.innerHTML = `<div class="pgreet"><div><h1>Portfolio overview</h1><p class="muted">${acc.sites.length} sites · ${src("SIMULATED")}</p></div></div>
    <div class="pmini wide">${[["Energy cost today, all sites", rs(tot)], ["Sites with recommendations", rows.filter(([, , p]) => p && p.recommendations && p.recommendations.some(r => r.state === "Awaiting approval")).length], ["Estimated saving tomorrow (all recommendations)", rs(rows.reduce((a, [, , p]) => a + recSum(p), 0))]].map(([l, v]) => `<div><span>${l}</span><b>${v}</b></div>`).join("")}</div>
    <div class="pcard"><h3>Sites</h3><div class="scroll"><table class="ptable"><tr><th>Site</th><th>Type</th><th class="n">Demand now</th><th class="n">Used today</th><th class="n">Solar today</th><th class="n">Peak today</th><th class="n">Cost so far</th><th>Tomorrow</th></tr>
      ${rows.map(([s, t, p]) => `<tr class="click" data-s="${s.site_id}"><td><b>${esc(s.name)}</b></td><td>${esc(s.kind)}</td><td class="n">${t ? kw(t.now_kw, 0) : "—"}</td><td class="n">${t ? kwh(t.so_far.load_kwh, 0) : "—"}</td><td class="n">${t ? kwh(t.so_far.pv_kwh, 0) : "—"}</td><td class="n">${t ? kw(t.so_far.peak_kw, 0) : "—"}</td><td class="n">${t && t.so_far.cost ? rs(t.so_far.cost.total) : "—"}</td>
        <td>${p && p.recommendations ? `${p.recommendations.filter(r => r.state === "Awaiting approval").length} to review · ${rs(recSum(p))}` : "—"}</td></tr>`).join("")}</table></div></div>
    <div id="ovSite"></div>`;
  $$("[data-s]", body).forEach(r => r.onclick = () => { P.site.biz = r.dataset.s; ls("ss_prod_biz_site", r.dataset.s); bust(); SS.render(); });
  const box = $("#ovSite", body); await todayView(box, acc, site, sid);
}

/* ================================================================== ENERGY */
async function energyView(body, acc, site, sid){
  P.range = P.range || "today";
  const e = await cget(`/sites/${sid}/energy?range=${P.range}`);
  const k = kind();
  if (e.status !== "ok"){ body.innerHTML = empty("No energy data for this period", e.note || "", ""); return; }
  const tot = e.days.reduce((a, d) => ({load:a.load + d.load_kwh, pv:a.pv + d.pv_kwh, imp:a.imp + d.import_kwh, exp:a.exp + d.export_kwh, cost:a.cost + (d.cost || 0)}), {load:0, pv:0, imp:0, exp:0, cost:0});
  const pk = Math.max(...e.days.map(d => d.peak_kw));
  body.innerHTML = `<div class="ptitle"><h1>${k === "home" ? "My energy" : "Energy performance"}</h1><div class="pseg">${[["today", "Today"], ["yesterday", "Yesterday"], ["d7", "7 days"], ["d30", "30 days"]].map(([r, l]) => `<button data-r="${r}" class="${r === P.range ? "on" : ""}">${l}</button>`).join("")}</div></div>
    <p class="muted small">${src(e.source)} ${esc(e.note || "")}</p>
    <div class="pmini wide">${[["Used", kwh(tot.load, 0)], ["Solar", kwh(tot.pv, 0)], ["From grid", kwh(tot.imp, 0)], ["To grid", kwh(tot.exp, 0)], ["Cost", rs(tot.cost)], ["Peak", kw(pk)]].map(([l, v]) => `<div><span>${l}</span><b>${v}</b></div>`).join("")}</div>
    ${e.comparison ? `<div class="pcard slim">${ic("sldc")} ${e.dates.length > 1 ? `Latest day ${kwh(e.comparison.latest)} vs ${kwh(e.comparison.previous)} the day before (${e.comparison.change_pct > 0 ? "+" : ""}${e.comparison.change_pct} %)` : ""}</div>` : ""}
    <div class="pgrid2"><div class="pcard"><h3>${e.dates.length > 1 ? "Daily use and solar" : `15-minute profile · ${esc(e.profile.date)}`}</h3><div class="chart"><canvas id="${cid("enC")}"></canvas></div></div>
      <div class="pcard"><h3>Where your electricity goes</h3><div class="pbars">${e.breakdown.rows.slice(0, k === "home" ? 7 : 12).map(r => `<div class="pbar"><span>${esc(r.asset)}</span><i style="width:${Math.max(2, r.share * 100)}%"></i><b>${kwh(r.kwh)}</b></div>`).join("") || `<p class="muted">${esc(e.breakdown.note)}</p>`}</div>
        <div class="tiny muted">${esc(e.breakdown.note)}</div></div></div>
    <div class="pcard"><h3>Cost breakdown</h3><div class="scroll"><table class="ptable"><tr><th>Date</th><th class="n">Used</th><th class="n">Solar</th><th class="n">From grid</th><th class="n">To grid</th><th class="n">Peak</th><th class="n">Energy</th><th class="n">Export credit</th><th class="n">Demand</th><th class="n">Total</th></tr>
      ${e.days.slice(-14).map(d => `<tr><td>${d.date}</td><td class="n">${kwh(d.load_kwh)}</td><td class="n">${kwh(d.pv_kwh)}</td><td class="n">${kwh(d.import_kwh)}</td><td class="n">${kwh(d.export_kwh)}</td><td class="n">${kw(d.peak_kw)}</td><td class="n">${rs(d.bill && d.bill.energy)}</td><td class="n">${rs(d.bill && -d.bill.export_credit)}</td><td class="n">${rs(d.bill && d.bill.demand)}</td><td class="n"><b>${rs(d.cost)}</b></td></tr>`).join("")}</table></div>
      <div class="tiny muted">Power quality: ${esc(e.power_quality)}. Demand charge shown as the daily share of the monthly charge.</div></div>`;
  $$("[data-r]", body).forEach(b => b.onclick = () => { P.range = b.dataset.r; SS.render(); });
  if (e.dates.length > 1) SS.chart(cid("enC"), {type:"bar", data:{labels:e.days.map(d => d.date.slice(5)), datasets:[{label:"Used (kWh)", data:e.days.map(d => d.load_kwh), backgroundColor:"#126B4F"}, {label:"Solar (kWh)", data:e.days.map(d => d.pv_kwh), backgroundColor:"#E58A2B"}]}, options:{maintainAspectRatio:false, plugins:{legend:{position:"bottom"}}}});
  else SS.chart(cid("enC"), lineCfg([{label:"Use", data:e.profile.load, borderColor:"#126B4F"}, {label:"Solar", data:e.profile.pv, borderColor:"#E58A2B"}, {label:"Grid (− = export)", data:e.profile.grid, borderColor:"#2E7DB7"}], "kW"));
}

/* ================================================================== PLAN */
function recCard(r, sid, compact){
  const act = r.state === "Awaiting approval";
  return `<div class="prec ${compact ? "compact" : ""}" data-rec="${esc(r.asset_id)}"><div class="prt"><div class="pri">${ic(S3.EQIC[r.asset] || iconFor(r.type), "lg")}</div><div><div class="small muted">${compact ? "Next recommendation · tomorrow" : esc(r.asset)}</div><h3>${esc(r.title)}</h3>
      <div class="prmeta">${st(r.state)} ${cls(r.flex_class)} <span class="conf c-${r.confidence.level}" title="${esc(r.confidence.why)}">${ic("shield")}confidence ${esc(r.confidence.level)}</span></div></div>
      <div class="prsave"><b>${rs(r.saving_inr, 0)}</b><span>estimated saving tomorrow</span></div></div>
    <div class="prgrid"><div><h4>Why</h4><ul>${r.why.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div><div><h4>Constraints kept</h4><ul>${r.constraints.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>
      ${compact ? "" : `<div><h4>If things change</h4><ul>${r.failure.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div><div><h4>Impact</h4><ul><li>${r.start !== null ? `Runs ${hh(r.start)}–${hh(r.end)}${r.usual_start !== null && r.usual_start !== undefined ? ` (usually ${hh(r.usual_start)})` : ""}` : "—"}</li><li>${kwh(r.kwh, 2)} used${r.shifted_kwh ? `, ${kwh(r.shifted_kwh, 2)} moved in time (not saved)` : ""}${r.avoided_kwh ? `, ${kwh(r.avoided_kwh, 2)} avoided` : ""}</li>
        <li>Peak-hours change ${kw(r.evening_kw_change, 2)}</li><li>Saving: energy ${rs(r.saving_energy_inr, 1)}${r.saving_demand_inr ? ` · demand charge ${rs(r.saving_demand_inr, 1)}*` : ""}</li><li>Possible inconvenience: ${esc(r.inconvenience)}</li></ul></div>`}</div>
    <div class="practs">${r.can.approve ? `<button class="pbtn pri-btn" data-a="approve">${ic("check")}Approve</button>` : ""}${r.can.modify && r.options.length ? `<label class="pmod">Start at <select data-h>${r.options.map(h => `<option value="${h}" ${Math.round(r.start) === h ? "selected" : ""}>${hh(h)}</option>`).join("")}</select><button class="pbtn" data-a="modify">Modify</button></label>` : ""}
      ${r.can.reject ? `<button class="pbtn ghost" data-a="reject">Keep my usual schedule</button>` : ""}${r.can.undo ? `<button class="pbtn ghost" data-a="undo">${ic("reset")}Undo</button>` : ""}
      ${compact ? `<a class="pbtn ghost" href="#${kind()}/plan">See the full plan</a>` : ""}</div>
    <div class="tiny muted">${esc(r.saving_label)}${r.saving_demand_inr ? " *" : ""}</div></div>`;
}
const iconFor = t => ({ev_ac_charger:"ev", ev_smart_charger:"ev", ev_fleet:"ev", water_pump:"pump", borewell_pump:"pump", domestic_pumps_biz:"pump", washing_machine:"washer", dishwasher:"washer", dryer:"washer",
  geyser:"geyser", split_ac:"ac", window_ac:"ac", chiller:"chiller", cold_room:"chiller", home_battery:"battery", commercial_bess:"battery", ahu:"fan", lighting_nonessential:"bulb", water_treatment:"water", packing_line:"pkg"})[t] || "gear";
function bindRec(body, sid){
  $$("[data-rec]", body).forEach(c => $$("[data-a]", c).forEach(b => b.onclick = async () => {
    const a = b.dataset.a, h = $("[data-h]", c), aid = c.dataset.rec;
    b.disabled = true;
    try { await post(`/sites/${sid}/decision`, {asset_id:aid, action:a, hour:a === "modify" && h ? +h.value : null});
      bust(); toast(`${ic("check")} ${a === "reject" ? "Usual schedule kept" : a === "undo" ? "Decision undone" : "Saved"} — nothing is sent to any device without your device-command permission.`); SS.render(); }
    catch(e){ b.disabled = false; toast(`<span style="color:#ffd2d2">${esc(e.message)}</span>`); }
  }));
}
async function planView(body, acc, site, sid){
  const p = await cget(`/sites/${sid}/plan`);
  const k = kind();
  if (!p.money){ body.innerHTML = empty("Tomorrow's plan is not available", p.note || p.status, `<a class="pbtn" href="#${k}/settings">Complete set-up</a>`); return; }
  P.tech = P.tech || false;
  const recs = p.recommendations, aw = recs.filter(r => r.state === "Awaiting approval");
  const rows = p.assets.filter(a => a.energy_kwh > 0 || a.usual_energy_kwh > 0);
  body.innerHTML = `<div class="ptitle"><h1>${k === "home" ? "Tomorrow's plan" : "Tomorrow's operating plan"}</h1><span class="muted">${esc(p.date)} · ${src(p.source)}</span></div>
    <div class="pmini wide">${[["Expected bill, usual", rs(p.money.usual_bill.total)], ["With the plan", rs(p.money.plan_bill.total)], ["Estimated saving", rs(p.money.saving_q50)], ["If solar is low and demand high", rs(p.money.saving_low_solar_high_demand)],
      ["Expected peak", `${kw(p.energy.peak_kw[0])} → ${kw(p.energy.peak_kw[1])}`], ["Moved in time", kwh(p.energy.shifted_kwh)]].map(([l, v]) => `<div><span>${l}</span><b>${v}</b></div>`).join("")}</div>
    <div class="pactbar">${p.safe_count ? `<button class="pbtn pri-btn" id="plSafe">${ic("check")}Approve all ${p.safe_count} safe recommendation${p.safe_count > 1 ? "s" : ""}</button>` : `<span class="muted">No safe recommendation waiting.</span>`}
      <button class="pbtn ghost" id="plExec" title="Send approved schedules to connected devices (simulation)">Send approved schedules</button>
      <button class="pbtn ghost" id="plPause">${acc.automation_paused ? "Resume automation" : "Pause automation"}</button>
      <label class="ptoggle"><input type="checkbox" id="plTech" ${P.tech ? "checked" : ""}> Technical view</label></div>
    ${rows.length ? `<div class="pcard"><h3>Your day at a glance</h3><div class="gantt">${gantt(rows)}</div><div class="tiny muted">Grey: usual time · green: planned time. Locked equipment is not shown.</div></div>` : ""}
    ${p.notes.length ? `<div class="pcard slim small">${p.notes.map(n => `<div>${ic("chat")} ${esc(n)}</div>`).join("")}</div>` : ""}
    ${P.tech ? `<div class="pcard"><h3>Site power, 15-minute (technical view)</h3><div class="chart tall"><canvas id="${cid("plC")}"></canvas></div><div class="tiny muted">${esc(p.uncertainty.note)} Solver: ${esc(p.solver)} in ${p.solve_s}s.</div></div>` : ""}
    <h2 class="psub">${aw.length ? `${aw.length} recommendation${aw.length > 1 ? "s" : ""} to review` : "Recommendations"}</h2>
    ${recs.map(r => recCard(r, sid)).join("") || `<div class="pcard">${ic("check")} Nothing to change tomorrow: your usual schedule is already the cheapest within your limits.</div>`}
    <div class="pcard"><h3>Flexibility tomorrow</h3>${flexTable(p.flexibility, k)}</div>`;
  bindRec(body, sid);
  const busy = (b, t) => { b.disabled = true; b.innerHTML = `<span class="spinner"></span> ${t}`; };
  if ($("#plSafe", body)) $("#plSafe", body).onclick = async e => { busy(e.currentTarget, "Approving…"); try { const r = await post(`/sites/${sid}/approve-safe`); toast(`${r.approved} approved.`); } catch(er){ toast(esc(er.message)); } bust(); SS.render(); };
  $("#plExec", body).onclick = async e => { busy(e.currentTarget, "Sending…"); try { const r = await post(`/sites/${sid}/execute`, {mode:"simulation"});
    toast(r.commands.length ? r.commands.map(c => `${esc(c.asset)}: <b>${esc(c.state)}</b>`).join("<br>") : "No approved schedule to send."); } catch(er){ toast(esc(er.message)); } bust(); SS.render(); };
  $("#plPause", body).onclick = async () => { await post("/automation", {paused:!acc.automation_paused}); bust(); SS.render(); };
  $("#plTech", body).onchange = e => { P.tech = e.target.checked; SS.render(); };
  if (P.tech){ const s = p.site;
    SS.chart(cid("plC"), lineCfg([...band(s.base_q10, s.base_q90, "Demand", "rgba(18,107,79,.10)"), {label:"Usual (q50)", data:s.usual_kw, borderColor:"#98A6B3", borderDash:[5, 4]}, {label:"Plan (q50)", data:s.plan_kw, borderColor:"#126B4F"},
      {label:"Solar q50", data:s.pv_q50, borderColor:"#E58A2B"}, ...(s.limit_kw ? [{label:"Site limit", data:s.limit_kw, borderColor:"#C25555", borderDash:[2, 3], borderWidth:1}] : [])], "kW")); }
}
function gantt(rows){
  const cell = (arr, c) => { const hrs = Array.from({length:24}, (_, h) => arr.slice(h * 4, h * 4 + 4).reduce((a, b) => a + b, 0) / 4); const mx = Math.max(...hrs, 1e-9);
    return hrs.map(v => `<i class="${c}" style="opacity:${v > 1e-6 ? .25 + .75 * v / mx : 0}"></i>`).join(""); };
  return `<div class="gh"><span></span><div>${Array.from({length:24}, (_, h) => `<b>${h % 3 === 0 ? String(h).padStart(2, "0") : ""}</b>`).join("")}</div></div>` + rows.map(r => `<div class="gr"><span>${esc(r.name)}</span><div class="gl"><div class="gu">${cell(r.usual_kw, "u")}</div><div class="gp">${cell(r.plan_kw, "p")}</div></div></div>`).join("");
}
function flexTable(f, k){
  const rows = f.rows.filter(r => k === "biz" || r.state === "Available for flexibility");
  return `<div class="pmini wide">${[["Coincident evening flexibility", kw(f.coincident_evening_kw, 2)], ["Lowest in the evening", kw(f.coincident_evening_min_kw, 2)], ["Rated power of flexible equipment", kw(f.sum_flexible_rated_kw, 1)], ["Rated power of all equipment", kw(f.sum_rated_kw, 1)]].map(([l, v]) => `<div><span>${l}</span><b>${v}</b></div>`).join("")}</div>
    <div class="scroll"><table class="ptable"><tr><th>Equipment</th><th>Class</th><th>State</th>${k === "biz" ? `<th class="n">Connected</th><th class="n">Down</th><th class="n">Up</th><th class="n">Shiftable</th><th class="n">Curtailable</th><th class="n">Storage</th><th class="n">Duration</th><th>Response</th>` : `<th class="n">Can move</th><th class="n">For up to</th>`}<th>Rebound</th></tr>
    ${rows.map(r => `<tr><td><b>${esc(r.asset)}</b>${r.reason ? `<div class="tiny muted">${esc(r.reason)}</div>` : ""}</td><td>${cls(r.flex_class)}</td><td>${st(r.state)}</td>
      ${k === "biz" ? `<td class="n">${kw(r.connected_kw)}</td><td class="n">${kw(r.down_kw)}</td><td class="n">${kw(r.up_kw)}</td><td class="n">${kwh(r.shiftable_kwh)}</td><td class="n">${kwh(r.curtailable_kwh)}</td><td class="n">${kwh(r.storage_kwh)}</td><td class="n">${fmt(r.duration_h, 1)} h</td><td class="small">${esc(r.response)}</td>`
        : `<td class="n">${kwh(r.shiftable_kwh || r.storage_kwh, 1)}</td><td class="n">${fmt(r.duration_h, 1)} h</td>`}<td class="small">${esc(r.rebound)}</td></tr>`).join("")}</table></div>
    <div class="tiny muted">${esc(f.note)} Power (kW) and energy (kWh) are reported separately; moved energy is not saved energy.</div>`;
}

/* ================================================================== DEVICES / EQUIPMENT */
async function devicesView(body, acc, site, sid){
  const [s, cat, p] = await Promise.all([cget(`/sites/${sid}`), cget(`/catalogue?segment=${kind() === "home" ? "home" : "business"}`), cget(`/sites/${sid}/plan`).catch(() => null)]);
  const k = kind(), flex = p && p.flexibility ? Object.fromEntries(p.flexibility.rows.map(r => [r.asset_id, r])) : {};
  P.eqf = P.eqf || "all";
  const groups = [...new Set(s.equipment.map(a => a.category))];
  const list = s.equipment.filter(a => P.eqf === "all" || (P.eqf === "flex" ? a.flex_class !== "F" : a.flex_class === "F"));
  body.innerHTML = `<div class="ptitle"><h1>${k === "home" ? "My devices" : "Equipment & flexibility"}</h1><button class="pbtn pri-btn" id="eqAdd">${ic("plug")}Add equipment</button></div>
    <div class="pseg">${[["all", "All"], ["flex", "Flexible"], ["locked", "Essential / monitored"]].map(([f, l]) => `<button data-f="${f}" class="${f === P.eqf ? "on" : ""}">${l}</button>`).join("")}</div>
    ${groups.map(g => { const items = list.filter(a => a.category === g); if (!items.length) return "";
      return `<h2 class="psub">${esc(g)}</h2><div class="pdev">${items.map(a => devCard(a, flex[a.asset_id], k)).join("")}</div>`; }).join("") || empty("No equipment yet", "Add your first device to get recommendations.", "")}
    <div class="tiny muted mt">Ratings are ${s.source === "surya300" ? "from the Surya300 package (MODELLED/ASSUMED) and" : ""} as you configured them. No device telemetry is connected: measured power is unavailable.</div>`;
  $$("[data-f]", body).forEach(b => b.onclick = () => { P.eqf = b.dataset.f; SS.render(); });
  $("#eqAdd", body).onclick = () => editor(body, sid, null, cat);
  $$("[data-edit]", body).forEach(b => b.onclick = () => editor(body, sid, s.equipment.find(a => a.asset_id === b.dataset.edit), cat));
}
function devCard(a, f, k){
  const state = f ? f.state : (a.flex_class === "F" ? "Connected but monitoring only" : "Eligible for scheduling");
  return `<div class="dcard ${a.flex_class === "F" ? "locked" : ""}"><div class="dtop"><div class="dic">${ic(iconFor(a.type) === "gear" ? (S3.EQIC[a.name] || "gear") : iconFor(a.type), "lg")}</div><div><b>${esc(a.name)}</b><div class="tiny muted">${esc(a.label)}${a.manufacturer ? " · " + esc(a.manufacturer) : ""}</div></div>
      ${a.flex_class === "F" ? `<span class="lock" title="Locked">${ic("shield")}</span>` : ""}</div>
    <div class="dmeta">${cls(a.flex_class)} ${st(state)}</div>
    <div class="dkv"><span>Rated</span><b>${kw(a.rated_kw, a.rated_kw < 10 ? 2 : 0)}</b><span>Measured</span><b class="muted">not connected</b>${a.availability_window ? `<span>Window</span><b>${esc(a.availability_window)}</b>` : ""}<span>Control</span><b>${esc(a.control_interface === "none" ? "monitor only" : a.control_interface)}</b>
      <span>Permission</span><b>${a.automation_permitted ? "automation allowed" : "asks you first"}</b><span>Updated</span><b class="tiny">${esc(a.updated.slice(0, 16).replace("T", " "))}</b></div>
    <p class="small">${esc(a.constraint_text)}</p>
    ${f && f.state === "Available for flexibility" ? `<div class="tiny muted">Can move ${kwh(f.shiftable_kwh || f.storage_kwh || f.curtailable_kwh, 1)} · ${kw(f.available_kw, 2)} in the evening</div>` : ""}
    <div class="dact"><button class="pbtn ghost sm" data-edit="${a.asset_id}">${a.flex_class === "F" ? "View" : "Settings"}</button></div></div>`;
}
const FIELDS = {battery_kwh:"Battery size (kWh)", soc_pct:"Charge level now / when plugged in (%)", target_pct:"Charge you need (%)", plug_in:"Plugged in from (hour)", departure:"Leave at (hour)", usual_start:"Usually starts (hour)",
  max_kw:"Maximum charging power (kW)", min_kw:"Minimum charging power (kW)", setpoint_c:"Comfort temperature (°C)", min_c:"Coolest allowed (°C)", max_c:"Warmest allowed (°C)", occupied_from:"Used from (hour)", occupied_to:"Used until (hour)",
  policy:"Control policy", tank_l:"Tank size (litres)", level_l:"Water in tank now (litres)", min_level_l:"Never below (litres)", demand_l_day:"Water used per day (litres)", earliest:"Not before (hour)", latest:"Not after (hour)",
  cycle_min:"Cycle length (minutes)", cycle_kwh:"Energy per cycle (kWh)", deadline:"Must finish by (hour)", quiet_from:"Quiet hours from", quiet_to:"Quiet hours until", ready_by:"Hot water ready by (hour)", hot_c:"Water temperature (°C)",
  capacity_kwh:"Usable capacity (kWh)", backup_reserve_pct:"Keep for power cuts (%)", min_reserve_pct:"Minimum reserve (%)", max_charge_kw:"Max charge (kW)", max_discharge_kw:"Max discharge (kW)", export_allowed:"Battery may export",
  rte:"Round-trip efficiency", eff:"Charging efficiency", flow_lpm:"Pump flow (litres/min)", run_h:"Run length (hours)", latest_end:"Must finish by (hour)", window_from:"Approved window from", window_to:"Approved window until",
  max_reduction_pct:"Maximum reduction (%)", max_duration_min:"Maximum duration (min)", open_from:"Opens (hour)", open_to:"Closes (hour)", min_load_pct:"Minimum load (%)", precool_h:"Pre-cool up to (hours)", group_limit_kw:"Group power limit (kW)", charger_kw:"Charger power (kW)", chargers:"Chargers"};
const SIMPLE = {ev_ac_charger:["battery_kwh", "soc_pct", "target_pct", "plug_in", "departure", "usual_start"], ev_smart_charger:["battery_kwh", "soc_pct", "target_pct", "plug_in", "departure", "usual_start"], split_ac:["setpoint_c", "min_c", "max_c", "occupied_from", "occupied_to", "policy"],
  water_pump:["tank_l", "level_l", "min_level_l", "demand_l_day"], borewell_pump:["tank_l", "level_l", "min_level_l", "demand_l_day"], washing_machine:["usual_start", "deadline", "quiet_from", "quiet_to"], dishwasher:["usual_start", "deadline"], dryer:["usual_start", "deadline"],
  geyser:["ready_by", "tank_l", "hot_c"], home_battery:["capacity_kwh", "soc_pct", "backup_reserve_pct"]};
function editor(body, sid, a, cat){
  const k = kind(), dr = $("#pDrawer");
  const types = cat.types;
  let t = a ? types.find(x => x.type === a.type) : null;
  const form = (t, a) => { const params = a ? a.params : t.params, keys = Object.keys(params).filter(x => !["sessions", "demand_profile", "product_sensitivity", "priority", "inverter", "bidirectional", "usual", "ambient_c", "standby_loss_c_h", "inlet_c", "cop", "thermal_kwh_per_c", "loss_kw_per_c", "min_on_min"].includes(x));
    const simple = SIMPLE[t.type], adv = P.adv || k === "biz";
    const show = adv || !simple ? keys : keys.filter(x => simple.includes(x));
    return `<h2>${a ? esc(a.name) : "Add " + esc(t.label)}</h2><div class="small">${cls(t.flex_class)} <span class="muted">${esc(cat.classes[t.flex_class].meaning)}</span></div><p class="small">${esc(t.rule)}</p>
      ${t.locked ? `<div class="note small">${ic("shield")} Locked: this equipment is essential or monitored-only and is never shifted or interrupted automatically.</div>` : ""}
      <form id="eqForm" class="pform"><label>Name<input name="name" value="${esc(a ? a.name : t.label)}" required maxlength="60"></label>
        <label>Rated power (kW)<input name="rated_kw" type="number" step="any" min="0" value="${a ? a.rated_kw : t.rated_kw}"></label>
        ${k === "biz" || P.adv ? `<label>Manufacturer<input name="manufacturer" value="${esc((a && a.manufacturer) || "")}"></label><label>Model<input name="model" value="${esc((a && a.model) || "")}"></label>` : ""}
        ${show.map(x => typeof params[x] === "boolean" ? `<label class="chk"><input type="checkbox" name="p_${x}" ${params[x] ? "checked" : ""} ${x === "bidirectional" ? "disabled" : ""}> ${FIELDS[x] || x}</label>`
          : x === "policy" ? `<label>${FIELDS[x]}<select name="p_policy"><option value="precool_only" ${params[x] === "precool_only" ? "selected" : ""}>Pre-cool only (never warmer than setpoint)</option><option value="comfort_band" ${params[x] === "comfort_band" ? "selected" : ""}>Use my comfort band (I approve)</option></select></label>`
          : `<label>${FIELDS[x] || x}<input name="p_${x}" type="number" step="any" value="${params[x]}"></label>`).join("")}
        ${!t.locked ? `<label class="chk"><input type="checkbox" name="essential" ${a && a.essential ? "checked" : ""}> Mark as essential (never moved)</label><label class="chk"><input type="checkbox" name="flex_enabled" ${!a || a.flex_enabled ? "checked" : ""}> Allow SuryaSetu to plan this equipment</label>` : ""}
        ${simple && k === "home" ? `<button type="button" class="linkbtn" id="eqAdv">${P.adv ? "Fewer settings" : "Advanced settings"}</button>` : ""}
        <div class="perr" id="eqErr"></div><div class="practs"><button class="pbtn pri-btn" type="submit">${a ? "Save" : "Add"}</button>${a ? `<button class="pbtn ghost" type="button" id="eqDel">Remove</button>` : ""}<button class="pbtn ghost" type="button" id="eqX">Close</button></div></form>`; };
  const pick = () => `<h2>Add equipment</h2><input class="psearch" id="eqQ" placeholder="Search equipment…"><div class="ptypes">${[...new Set(types.map(x => x.category))].map(g => `<h4>${esc(g)}</h4>${types.filter(x => x.category === g).map(x => `<button class="ptype" data-t="${x.type}">${ic(iconFor(x.type) === "gear" ? x.icon : iconFor(x.type))}<span><b>${esc(x.label)}</b><em>${cls(x.flex_class)}</em></span></button>`).join("")}`).join("")}</div><div class="practs"><button class="pbtn ghost" id="eqX">Close</button></div>`;
  const draw = () => {
    dr.hidden = false; dr.innerHTML = t ? form(t, a) : pick();
    $("#eqX", dr).onclick = () => { dr.hidden = true; };
    if (!t){ $$("[data-t]", dr).forEach(b => b.onclick = () => { t = types.find(x => x.type === b.dataset.t); draw(); });
      $("#eqQ", dr).oninput = e => $$(".ptype", dr).forEach(b => { b.hidden = !b.textContent.toLowerCase().includes(e.target.value.toLowerCase()); }); return; }
    if ($("#eqAdv", dr)) $("#eqAdv", dr).onclick = () => { P.adv = !P.adv; draw(); };
    if ($("#eqDel", dr)) $("#eqDel", dr).onclick = async () => { await api(`/sites/${sid}/equipment/${a.asset_id}`, {method:"DELETE"}); dr.hidden = true; bust(); SS.render(); };
    $("#eqForm", dr).onsubmit = async ev => { ev.preventDefault(); const f = new FormData(ev.target), params = {};
      [...ev.target.elements].forEach(x => { if (x.name && x.name.startsWith("p_")) params[x.name.slice(2)] = x.type === "checkbox" ? x.checked : (x.tagName === "SELECT" ? x.value : +x.value); });
      const b = {name:f.get("name"), rated_kw:+f.get("rated_kw"), params};
      if (f.has("manufacturer")) Object.assign(b, {manufacturer:f.get("manufacturer") || null, model:f.get("model") || null});
      if (!t.locked){ b.essential = !!ev.target.elements.essential.checked; b.flex_enabled = !!ev.target.elements.flex_enabled.checked && !b.essential; }
      try { if (a) await api(`/sites/${sid}/equipment/${a.asset_id}`, {method:"PATCH", body:JSON.stringify(b)}); else await post(`/sites/${sid}/equipment`, Object.assign({type:t.type}, b));
        dr.hidden = true; bust(); toast(`${ic("check")} ${esc(b.name)} saved.`); SS.render(); }
      catch(e){ $("#eqErr", dr).textContent = e.message; } };
  };
  draw();
}

/* ================================================================== SAVINGS */
async function savingsView(body, acc, site, sid){
  const s = await cget(`/sites/${sid}/savings`), k = kind();
  if (s.status !== "ok"){ body.innerHTML = `<div class="ptitle"><h1>${k === "home" ? "Savings" : "Cost & savings"}</h1></div>${empty(s.status === "tariff missing" ? "Add your tariff" : "Savings need history", s.note, "")}${s.plan && s.plan.saving !== undefined ? `<div class="pcard">Tomorrow's plan, estimated saving: <b>${rs(s.plan.saving)}</b></div>` : ""}`; return; }
  const net = s.rows.find(r => r.item.startsWith("Net"));
  body.innerHTML = `<div class="ptitle"><h1>${k === "home" ? "Savings" : "Cost & savings"}</h1><span class="muted">${esc(s.period)}</span></div>
    <div class="pgrid3">${[["Without SuryaSetu (baseline)", s.baseline_bill.total, "counterfactual: usual operation"], ["With SuryaSetu", s.actual_bill.total, s.actual_label], ["Metered bill", null, s.metered_bill]].map(([l, v, n]) => `<div class="pcard bill"><span>${l}</span><b>${rs(v)}</b><em>${esc(n)}</em></div>`).join("")}</div>
    <div class="pgrid2"><div class="pcard"><h3>Where the value comes from</h3><table class="ptable">${s.rows.map(r => `<tr${r.item.startsWith("Net") ? ' class="tot"' : ""}><td>${esc(r.item)}${r.note ? `<div class="tiny muted">${esc(r.note)}</div>` : ""}</td><td class="n">${r.unit === "₹" ? rs(r.value) : `${fmt(r.value, 1)} ${r.unit}`}</td></tr>`).join("")}</table>
        <div class="tiny muted">All values ESTIMATED from the SIMULATED replay. ${esc(s.verified.note)}</div></div>
      <div class="pcard"><h3>Per month (scaled from ${s.period.split("(")[1].split(" ")[0]} days)</h3>${[["Bill without", rs(s.monthly.bill_baseline)], ["Bill with SuryaSetu", rs(s.monthly.bill_with)], ["Net benefit after subscription", rs(s.monthly.net_benefit)]].map(([l, v]) => `<div class="prow"><span>${l}</span><b>${v}</b></div>`).join("")}
        <div class="prow"><span>Verified savings</span><b class="muted">not available</b></div>
        ${k === "biz" ? `<h3 class="mt">Energy budget</h3><div class="prow"><span>Monthly budget</span><b>${s.budget ? rs(s.budget) : "not set"}</b></div>${s.budget ? `<div class="prow"><span>Projected spend</span><b>${rs(s.monthly.bill_with)} (${Math.round(s.monthly.bill_with / s.budget * 100)} %)</b></div>` : `<a class="linkbtn" href="#biz/settings">Set a budget</a>`}` : ""}</div></div>
    <div class="pcard"><h3>Tomorrow, by recommendation (estimated)</h3><div class="scroll"><table class="ptable"><tr><th>Equipment</th><th>Recommendation</th><th>State</th><th class="n">Saving</th></tr>${s.by_recommendation.map(r => `<tr><td>${esc(r.asset)}</td><td>${esc(r.title)}</td><td>${st(r.state)}</td><td class="n">${rs(r.saving, 1)}</td></tr>`).join("") || `<tr><td colspan="4" class="muted">No recommendations tomorrow.</td></tr>`}</table></div>
      <div class="tiny muted">SuryaSetu never guarantees savings. Estimated benefits are shown separately from verified benefits; none is verified in this demonstration.</div></div>`;
}

/* ================================================================== REPORTS */
async function reportsView(body, acc, site, sid){
  const k = kind(), base = `/api/product/sites/${sid}/report`, q = `?account=${encodeURIComponent(P.acc[k])}`;
  const [e, m] = await Promise.all([cget(`/sites/${sid}/energy?range=d30`), cget("/metrics")]);
  const t = e.days ? e.days.reduce((a, d) => ({load:a.load + d.load_kwh, pv:a.pv + d.pv_kwh, imp:a.imp + d.import_kwh, cost:a.cost + (d.cost || 0), pk:Math.max(a.pk, d.peak_kw)}), {load:0, pv:0, imp:0, cost:0, pk:0}) : null;
  body.innerHTML = `<div class="ptitle"><h1>Reports</h1><button class="pbtn ghost" onclick="window.print()">Print / save as PDF</button></div>
    ${t ? `<div class="pcard printable"><h3>${k === "home" ? "Monthly summary" : "Site energy report"} · ${esc(site.name)}</h3><p class="small muted">${esc(e.dates[0])} – ${esc(e.dates[e.dates.length - 1])} · ${src(e.source)}</p>
      <table class="ptable">${[["Consumption", kwh(t.load, 0)], ["Solar generation", kwh(t.pv, 0)], ["Grid import", kwh(t.imp, 0)], ["Electricity cost", rs(t.cost)], ["Peak demand", kw(t.pk)], ["Recommendations accepted", `${(m.decisions.approve || 0) + (m.decisions.modify || 0)}`], ["Recommendations rejected", `${m.decisions.reject || 0}`],
        ["Estimated savings", "see Savings"], ["Verified savings", "not available (no metered verification)"]].map(([l, v]) => `<tr><td>${l}</td><td class="n">${v}</td></tr>`).join("")}</table></div>` : ""}
    <div class="pcard"><h3>Downloads (CSV)</h3><div class="pdl">${[["daily", "Daily energy and cost"], ["recommendations", "Recommendations and decisions"], ["equipment", "Equipment register"], ["audit", "Audit log"]].map(([x, l]) => `<a class="pbtn ghost" href="${base}/${x}.csv${q}" download>${ic("pkg")}${l}</a>`).join("")}</div></div>
    ${k === "biz" ? `<div class="pcard"><h3>Product metrics</h3><table class="ptable">${[["Onboarding completion", `${Math.round(m.onboarding_completion * 100)} %`], ["Acceptance rate", m.acceptance_rate === null ? "—" : `${Math.round(m.acceptance_rate * 100)} %`], ["Modification rate", m.modification_rate === null ? "—" : `${Math.round(m.modification_rate * 100)} %`],
      ["Rejection rate", m.rejection_rate === null ? "—" : `${Math.round(m.rejection_rate * 100)} %`], ["Asset availability", `${Math.round(m.asset_availability * 100)} %`], ["Commands acknowledged (simulated)", m.execution.simulated_acknowledged], ["Commands failed safely", m.execution.failed_safely],
      ["Safety / comfort violations", m.safety_comfort_violations], [m.primary.name, m.primary.value === null ? "not available" : rs(m.primary.value)]].map(([l, v]) => `<tr><td>${esc(l)}</td><td class="n">${esc(String(v))}</td></tr>`).join("")}</table><div class="tiny muted">${esc(m.primary.note)}</div></div>` : ""}`;
}

/* ================================================================== SETTINGS */
async function settingsView(body, acc, site, sid){
  const [s, c, cm] = await Promise.all([cget(`/sites/${sid}`), cget("/consent"), cget(`/sites/${sid}/commands`)]);
  const k = kind(), t = s.tariff;
  body.innerHTML = `<div class="ptitle"><h1>${k === "home" ? "Settings" : "Site settings"}</h1></div>
    <div class="pgrid2"><div class="pcard"><h3>${k === "home" ? "Your home" : "Site"}</h3>${[["Name", s.name], ["Type", s.kind], ["Location", s.location], ["Utility", s.utility], ["Consumer category", s.consumer_category], ["Connection", s.connection], ["Sanctioned / contract load", kw(s.sanctioned_kw)], ...(k === "biz" ? [["Operating hours", `${hh(s.opening)}–${hh(s.closing)}`]] : [])].map(([l, v]) => `<div class="prow"><span>${l}</span><b>${esc(String(v ?? "—"))}</b></div>`).join("")}
        <h3 class="mt">Tariff</h3>${t ? `<div class="prow"><span>Type</span><b>${esc(t.kind)} · ${esc(t.name)}</b></div>${t.blocks ? `<div class="prow"><span>Rates</span><b>${t.blocks.map(b => `${hh(b.start)}–${hh(b.end)} ₹${b.rate}`).join(", ")}</b></div>` : ""}<div class="prow"><span>Demand charge</span><b>${t.demand.rate_inr_month ? `₹${t.demand.rate_inr_month}/${t.demand.basis}-month` : "none"}</b></div><div class="prow"><span>Solar export</span><b>${esc(t.export.scheme.replace("_", " "))} · ₹${t.export.rate}/kWh</b></div><div class="prow"><span>Source</span><b>${esc(t.source)}</b></div>` : "<p class='muted'>No tariff yet.</p>"}
        <a class="pbtn ghost" href="#${k}/onboard">Edit tariff, solar or data</a></div>
      <div class="pcard"><h3>Preferences</h3><form id="prF" class="pform">${Object.entries(s.preferences).map(([x, v]) => `<label>${esc(PREF[x] || x.replace(/_/g, " "))}<input name="${x}" value="${esc(String(v))}"></label>`).join("")}${k === "biz" && s.preferences.budget_inr_month === undefined ? `<label>monthly energy budget (₹)<input name="budget_inr_month" type="number" min="0"></label>` : ""}<button class="pbtn" type="submit">Save preferences</button></form><div class="perr" id="prE"></div></div></div>
    <div class="pcard"><h3>${ic("shield")} Permissions</h3><p class="small muted">You decide what SuryaSetu may do. Withdrawing a permission takes effect immediately.</p>
      <div class="scroll"><table class="ptable perm">${Object.entries(c.permissions).map(([p, v]) => `<tr><td><b>${esc(v.label)}</b><div class="tiny muted">${esc(v.purpose)} · ${esc(v.retention)}</div></td><td>${v.granted ? `<span class="stchip ok">${ic("check")}Granted</span>` : `<span class="stchip mute">${ic("reset")}Not granted</span>`}</td><td class="small muted">${esc(v.changed.slice(0, 16).replace("T", " "))}</td><td><button class="pbtn ghost sm" data-perm="${p}" data-g="${v.granted ? 0 : 1}">${v.granted ? "Withdraw" : "Grant"}</button></td></tr>`).join("")}</table></div>
      <div class="tiny muted">Demonstration scoping only: there is no login in this build, so this is not production authentication.</div></div>
    <div class="pgrid2"><div class="pcard"><h3>Control and safety</h3><div class="prow"><span>Automation</span><b>${acc.automation_paused ? "paused" : "active (still asks before acting)"}</b></div>
        <div class="practs"><button class="pbtn ghost" id="stPause">${acc.automation_paused ? "Resume automation" : "Pause automation"}</button><button class="pbtn danger" id="stStop">${ic("shield")}Emergency stop</button><button class="pbtn ghost" id="stComm" title="Test what happens when a device does not answer">Test communication failure</button></div>
        <div class="tiny muted">Command policy: timeout ${cm.policy.timeout_s}s, ${cm.policy.retries} retries, expires at ${esc(cm.policy.expiry)}; fallback: ${esc(cm.policy.fallback)}.</div>
        <h3 class="mt">Command log</h3>${cm.commands.slice(-8).reverse().map(x => `<div class="cmdrow">${st(x.state)}<b>${esc(x.asset)}</b><span class="tiny muted">${esc(x.command_id)} · ${esc(x.log[x.log.length - 1].event)}</span>
          <details><summary class="tiny">11-step trace</summary><ol class="tiny">${Object.entries(x.steps).map(([k, v]) => `<li><b>${k}</b>: ${esc(v)}</li>`).join("")}</ol></details></div>`).join("") || "<p class='muted small'>No commands yet.</p>"}</div>
      <div class="pcard"><h3>Data sources and integrations</h3>${s.data_sources.map(d => `<div class="dsrow"><b>${esc(d.label)}</b><span class="stchip ${/^NOT/.test(d.status) ? "mute" : "info"}">${ic(/^NOT/.test(d.status) ? "plug" : "check")}${esc(d.status)}</span><div class="tiny muted">${d.interval_min ? `${d.interval_min}-minute · ` : ""}last update ${esc(d.last_update || "—")} · ${esc(d.quality)} · ${esc(d.provenance)}</div></div>`).join("")}
        <h3 class="mt">Access history</h3>${c.history.slice(-6).reverse().map(h => `<div class="tiny">${esc(h.at.slice(0, 16).replace("T", " "))} · ${esc(h.actor)} · ${esc(h.action)}: ${esc(h.detail)}</div>`).join("") || "<p class='muted small'>No changes yet.</p>"}
        ${acc.demo ? `<div class="practs mt"><button class="pbtn ghost" id="stReset">${ic("reset")}Reset demonstration account</button></div>` : ""}</div></div>`;
  $$("[data-perm]", body).forEach(b => b.onclick = async () => { await post(`/consent/${b.dataset.perm}`, {granted:b.dataset.g === "1"}, "PUT"); bust(); SS.render(); });
  $("#prF", body).onsubmit = async e => { e.preventDefault(); const o = {}; new FormData(e.target).forEach((v, x) => { if (v !== "") o[x] = isNaN(+v) || v === "" ? v : +v; });
    try { await post(`/sites/${sid}/preferences`, o, "PUT"); bust(); toast("Preferences saved."); SS.render(); } catch(er){ $("#prE", body).textContent = er.message; } };
  $("#stPause", body).onclick = async () => { await post("/automation", {paused:!acc.automation_paused}); bust(); SS.render(); };
  $("#stStop", body).onclick = async () => { const r = await post(`/sites/${sid}/stop`); bust(); toast(`Emergency stop: ${r.cancelled} command(s) cancelled, automation paused.`); SS.render(); };
  $("#stComm", body).onclick = async () => { try { const r = await post(`/sites/${sid}/execute`, {mode:"comm_failure"}); bust(); toast(r.commands.length ? r.commands.map(x => `${esc(x.asset)}: <b>${esc(x.state)}</b>`).join("<br>") : "No approved schedule to test. Approve a recommendation first."); SS.render(); } catch(e){ toast(esc(e.message)); } };
  if ($("#stReset", body)) $("#stReset", body).onclick = async () => { await post("/demo/reset"); bust(); toast("Demonstration account reset."); SS.render(); };
}

/* ================================================================== ONBOARDING (7 steps) */
const PREF = {comfort_c:"Comfort temperature (°C)", ev_departure:"EV leaves at (hour)", ev_target_pct:"EV charge needed (%)", water_ready_by:"Hot water / tank full by (hour)", quiet_from:"Quiet hours from (hour)",
  quiet_to:"Quiet hours until (hour)", override:"Manual override", automation:"Automation", occupancy:"Opening hours", shifts:"Shifts", temp_limits:"Temperature limits", maintenance_window:"Maintenance window",
  approved_windows:"Approved operating windows", essential:"Essential / restricted equipment", budget_inr_month:"Monthly energy budget (₹)", cost_centre:"Cost centre"};
const STEPS = [["account", "Account & site"], ["data", "Electricity data"], ["solar", "Rooftop solar"], ["tariff", "Tariff"], ["equipment", "Equipment"], ["preferences", "Preferences"], ["assessment", "First assessment"]];
P.ob = P.ob || {step:0};
async function onboardView(body, acc, site, sid){
  const k = kind(), O = P.ob;
  const head = `<div class="ptitle"><h1>${k === "home" ? "Set up SuryaSetu Home" : "Add a site to SuryaSetu Business"}</h1></div>
    <ol class="obsteps">${STEPS.map(([x, l], i) => `<li class="${i === O.step ? "on" : i < O.step ? "done" : ""}"><i>${i + 1}</i>${l}</li>`).join("")}</ol>`;
  const nav = (back = true, next = "Continue") => `<div class="practs">${back && O.step ? `<button class="pbtn ghost" type="button" id="obBack">Back</button>` : ""}<button class="pbtn pri-btn" type="submit">${next}</button>${O.step >= 2 ? `<button class="pbtn ghost" type="button" id="obSkip">Skip for now</button>` : ""}</div><div class="perr" id="obE"></div>`;
  const sid2 = O.site || (O.step ? sid : null);
  let html = "";
  if (O.step === 0){
    html = `<form id="obF" class="pform two"><label>Customer type<select name="kind"><option value="home" ${k === "home" ? "selected" : ""}>Household</option><option value="business" ${k === "biz" ? "selected" : ""}>Business</option></select></label>
      <label>${k === "home" ? "Your name or household" : "Organisation"}<input name="acc" required maxlength="80" placeholder="${k === "home" ? "e.g. The Rao household" : "e.g. Lakeview Hospitality"}"></label>
      <label>Site name<input name="name" required maxlength="80" placeholder="${k === "home" ? "Home" : "e.g. Hotel Lakeview"}"></label>
      <label>Site type<select name="sk">${(k === "home" ? ["Home"] : ["Mall", "Office", "Hotel", "Warehouse", "Cold storage", "Commercial building", "Industrial"]).map(x => `<option>${x}</option>`).join("")}</select></label>
      <label>Address or locality<input name="location" maxlength="120"></label><label>Electricity utility (DISCOM)<input name="utility" maxlength="80" placeholder="e.g. your distribution company"></label>
      <label>Consumer category<input name="cat" maxlength="60" placeholder="${k === "home" ? "e.g. LT domestic" : "e.g. HT commercial"}"></label><label>Connection<select name="conn"><option>1-phase LT</option><option>3-phase LT</option><option>HT</option></select></label>
      <label>Sanctioned load / contract demand (kW)<input name="kw" type="number" step="any" min="0"></label>
      ${k === "biz" ? `<label>Opens (hour)<input name="open" type="number" min="0" max="23" value="9"></label><label>Closes (hour)<input name="close" type="number" min="1" max="24" value="21"></label>` : ""}
      ${k === "biz" && !acc.demo ? `<label class="chk"><input type="checkbox" name="addsite"> Add this site to my current account</label>` : ""}${nav(false, "Create")}</form>`;
  } else if (O.step === 1){
    html = `<div class="pgrid2"><form id="obF" class="pcard pform"><h3>Upload interval data</h3><p class="small muted">CSV with a <code>timestamp</code> column and <code>kWh</code> (per interval) or <code>kW</code>; optional <code>export_kwh</code>. 15-, 30- or 60-minute intervals. Missing intervals are counted, never filled.</p>
        <input type="file" id="obFile" accept=".csv,text/csv"><textarea id="obCsv" rows="5" placeholder="timestamp,kwh&#10;2026-03-01T00:00:00+05:30,0.21"></textarea>${nav(true, "Upload")}</form>
      <div class="pcard"><h3>Or enter a recent bill</h3><form id="obBill" class="pform"><label>Month<input name="month" placeholder="2026-02" pattern="\\d{4}-\\d{2}" required></label><label>Units billed (kWh)<input name="kwh" type="number" min="0" step="any" required></label>
          <label>Amount (₹)<input name="amount_inr" type="number" min="0" step="any" required></label><label>Maximum demand (kW, optional)<input name="max_demand_kw" type="number" min="0" step="any"></label><button class="pbtn" type="submit">Save bill</button></form>
        <h3 class="mt">Connect a smart meter</h3><div class="practs">${["smart_meter", "meter_api", "utility_export"].map(x => `<button class="pbtn ghost sm" data-conn="${x}">${{smart_meter:"Smart meter (AMI)", meter_api:"Meter API", utility_export:"Utility export"}[x]}</button>`).join("")}</div><div class="small" id="obConn"></div></div></div>`;
  } else if (O.step === 2){
    html = `<form id="obF" class="pform two"><label class="chk"><input type="checkbox" name="installed" checked> I have rooftop solar</label><label>Installed capacity (kWp)<input name="dc_kwp" type="number" step="any" min="0.1" value="3"></label>
      <label>Inverter manufacturer<input name="manufacturer"></label><label>Inverter model<input name="model"></label><label>Number of inverters<input name="inverters" type="number" min="1" value="1"></label>
      <label>Orientation (° from north)<input name="azimuth_deg" type="number" min="0" max="360" value="180"></label><label>Tilt (°)<input name="tilt_deg" type="number" min="0" max="90" value="20"></label>
      <label>Shading<select name="shading"><option>unknown</option><option>none</option><option>partial</option><option>heavy</option></select></label><label>Configuration<select name="config"><option>grid-connected</option><option>hybrid</option><option>off-grid</option></select></label>
      <label>Export limit (kW, if any)<input name="export_limit_kw" type="number" min="0" step="any"></label>${nav()}</form>`;
  } else if (O.step === 3){
    const T = O.tkind || "tod";
    html = `<form id="obF" class="pform two"><label>Tariff type<select name="kind" id="obTk">${[["flat", "Flat rate"], ["tod", "Time-of-day"], ["slab", "Slab (telescopic)"], ["custom", "Custom blocks"]].map(([x, l]) => `<option value="${x}" ${x === T ? "selected" : ""}>${l}</option>`).join("")}</select></label><label>Tariff name<input name="name" placeholder="e.g. LT domestic 2026"></label>
      ${T === "flat" ? `<label>Rate (₹/kWh)<input name="flat_rate" type="number" step="any" min="0" value="7"></label>` : T === "slab" ? `<label>Slabs (kWh-limit:rate, …; last open)<input name="slabs" value="100:4.5,300:6.5,:8"></label>`
        : `<label>Blocks (start-end:rate, …)<input name="blocks" value="0-10:6,10-16:5,16-17:6,17-22:9,22-24:6"></label>`}
      <label>Fixed charge (₹/month)<input name="fixed" type="number" min="0" step="any" value="0"></label><label>Demand charge (₹/kW-month)<input name="dem" type="number" min="0" step="any" value="0"></label>
      <label>Contract demand (kW)<input name="cd" type="number" min="0" step="any"></label><label>Power factor (if on your bill)<input name="pf" type="number" min="0.3" max="1" step="0.01"></label>
      <label>PF penalty below threshold (%)<input name="pfp" type="number" min="0" step="any" value="0"></label><label>Solar export<select name="scheme"><option value="none">no export compensation</option><option value="net_metering">net metering</option><option value="net_billing" selected>net billing</option><option value="gross">gross metering</option></select></label>
      <label>Export rate (₹/kWh)<input name="er" type="number" min="0" step="any" value="3"></label>${nav()}</form>`;
  } else if (O.step === 4){
    const cat = await cget(`/catalogue?segment=${k === "home" ? "home" : "business"}`);
    const common = k === "home" ? ["split_ac", "water_pump", "ev_ac_charger", "washing_machine", "geyser", "refrigerator", "home_battery", "lighting_home"] : ["chiller", "ahu", "cold_room", "domestic_pumps_biz", "lighting_nonessential", "lighting_emergency", "ev_fleet", "lifts", "it_load", "fire_protection", "commercial_bess"];
    html = `<form id="obF" class="pform"><p class="small muted">Pick what you have; you can fine-tune each item later in ${k === "home" ? "My Devices" : "Equipment"}. Essential equipment is locked automatically.</p>
      <div class="ptypes grid">${cat.types.filter(x => common.includes(x.type)).map(x => `<label class="ptype"><input type="checkbox" name="t" value="${x.type}">${ic(iconFor(x.type) === "gear" ? x.icon : iconFor(x.type))}<span><b>${esc(x.label)}</b><em>${cls(x.flex_class)}</em></span></label>`).join("")}</div>${nav()}</form>`;
  } else if (O.step === 5){
    html = `<form id="obF" class="pform two">${k === "home" ? `<label>Comfort temperature (°C)<input name="comfort_c" type="number" value="25"></label><label>EV leaves at (hour)<input name="ev_departure" type="number" value="8"></label><label>EV charge needed (%)<input name="ev_target_pct" type="number" value="80"></label>
        <label>Water needed by (hour)<input name="water_ready_by" type="number" value="6"></label><label>Quiet hours from<input name="quiet_from" type="number" value="22"></label><label>Quiet hours until<input name="quiet_to" type="number" value="7"></label>
        <label>Manual override<select name="override"><option>always allowed</option></select></label><label>Automation<select name="automation"><option>ask every time</option><option>pre-approved types only</option></select></label>`
      : `<label>Opening hours<input name="occupancy" value="09:00–21:00"></label><label>Shifts<input name="shifts" value="single shift"></label><label>Temperature limits<input name="temp_limits" value="22.5–25.5 °C occupied"></label><label>Maintenance window<input name="maintenance_window" value="Sunday 06:00–08:00"></label>
        <label>Approved operating windows<input name="approved_windows" value="10:00–16:00 for shiftable loads"></label><label>Essential / restricted equipment<input name="essential" value="life safety, IT, lifts, refrigeration"></label>`}${nav()}</form>`;
  } else {
    const a = await api(`/sites/${sid2}/assessment`).catch(e => ({status:"error", note:e.message, missing:[]}));
    html = `<div class="pcard"><h3>Your first energy assessment</h3>${a.status === "ready" ? `<div class="pmini wide">${[["Today", kwh(a.today_kwh)], ["Last 7 days", kwh(a.week_kwh, 0)], ["Solar today", kwh(a.solar_kwh)], ["From grid", kwh(a.import_kwh)], ["To grid", kwh(a.export_kwh)], ["Peak", kw(a.peak_kw)], ["Cost today", rs(a.cost_today && a.cost_today.total)], ["Equipment", a.equipment]].map(([l, v]) => `<div><span>${l}</span><b>${v}</b></div>`).join("")}</div>${a.first_recommendation ? recCard(a.first_recommendation, sid2, true) : "<p class='muted'>No recommendation yet.</p>"}`
      : `<p>${esc(a.note || "")}</p>${a.avg_kwh_day ? `<div class="pmini">${[["Average use", kwh(a.avg_kwh_day) + "/day"], ["Average price paid", `₹${a.avg_cost_kwh}/kWh`]].map(([l, v]) => `<div><span>${l}</span><b>${v}</b></div>`).join("")}</div>` : ""}`}
      ${a.missing && a.missing.length ? `<h4>Still missing</h4><ul>${a.missing.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}<div class="practs"><a class="pbtn pri-btn" href="#${k}/${k === "home" ? "today" : "overview"}" id="obDone">Go to ${k === "home" ? "Today" : "Overview"}</a></div></div>`;
  }
  body.innerHTML = head + html;
  const next = () => { O.step++; SS.render(); }, err = e => { $("#obE", body).textContent = e.message; };
  if ($("#obBack", body)) $("#obBack", body).onclick = () => { O.step--; SS.render(); };
  if ($("#obSkip", body)) $("#obSkip", body).onclick = next;
  if ($("#obDone", body)) $("#obDone", body).onclick = () => { P.ob = {step:0}; };
  const F = $("#obF", body);
  if (O.step === 0) F.onsubmit = async e => { e.preventDefault(); const f = new FormData(F);
    const site = {name:f.get("name"), kind:f.get("sk"), location:f.get("location"), utility:f.get("utility"), consumer_category:f.get("cat"), connection:f.get("conn"), sanctioned_kw:f.get("kw") || null, opening:+(f.get("open") || 9), closing:+(f.get("close") || 21)};
    try { if (f.get("addsite")){ const s = await post("/sites", site); O.site = s.site_id; }
      else { const r = await SS.api("/api/product/accounts", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({kind:f.get("kind"), name:f.get("acc"), site})});
        const kk = f.get("kind") === "home" ? "home" : "biz"; P.acc[kk] = r.account_id; ls(`ss_prod_${kk}`, r.account_id); P.site[kk] = r.site_id; ls(`ss_prod_${kk}_site`, r.site_id); O.site = r.site_id; }
      bust(); next(); } catch(er){ err(er); } };
  if (O.step === 1){
    $("#obFile", body).onchange = async e => { const f = e.target.files[0]; if (f) $("#obCsv", body).value = await f.text(); };
    F.onsubmit = async e => { e.preventDefault(); try { const d = await post(`/sites/${sid2}/data/csv`, {text:$("#obCsv", body).value}); toast(`Uploaded: ${esc(d.quality)}`); bust(); next(); } catch(er){ err(er); } };
    $("#obBill", body).onsubmit = async e => { e.preventDefault(); const o = Object.fromEntries(new FormData(e.target)); try { await post(`/sites/${sid2}/data/bill`, o); toast("Bill saved (CUSTOMER ENTERED)."); bust(); next(); } catch(er){ err(er); } };
    $$("[data-conn]", body).forEach(b => b.onclick = async () => { const r = await post(`/sites/${sid2}/data/connect`, {kind:b.dataset.conn}); $("#obConn", body).innerHTML = `<span class="stchip mute">${esc(r.status)}</span> ${esc(r.note)}`; });
  }
  if (O.step === 2) F.onsubmit = async e => { e.preventDefault(); const f = new FormData(F), o = Object.fromEntries(f); o.installed = !!F.elements.installed.checked; try { await post(`/sites/${sid2}/solar`, o, "PUT"); bust(); next(); } catch(er){ err(er); } };
  if (O.step === 3){
    $("#obTk", body).onchange = e => { O.tkind = e.target.value; SS.render(); };
    F.onsubmit = async e => { e.preventDefault(); const f = Object.fromEntries(new FormData(F)), t = {kind:f.kind, name:f.name || "Customer tariff", fixed_inr_month:+f.fixed,
      demand:{rate_inr_month:+f.dem, contract_kw:f.cd || null, basis:"kW"}, power_factor:{pf:f.pf || null, penalty_pct:+f.pfp}, export:{scheme:f.scheme, rate:+f.er}};
      try {
        if (f.kind === "flat") t.flat_rate = +f.flat_rate;
        else if (f.kind === "slab") t.slabs = f.slabs.split(",").map(x => { const [u, r] = x.split(":"); return {upto_kwh:u === "" ? null : +u, rate:+r}; });
        else t.blocks = f.blocks.split(",").map(x => { const [se, r] = x.split(":"); const [s, en] = se.split("-"); return {start:+s, end:+en, rate:+r}; });
        await post(`/sites/${sid2}/tariff`, t, "PUT"); bust(); next(); } catch(er){ err(er); } };
  }
  if (O.step === 4) F.onsubmit = async e => { e.preventDefault(); try { for (const x of [...F.querySelectorAll("[name=t]:checked")].map(i => i.value)) await post(`/sites/${sid2}/equipment`, {type:x}); bust(); next(); } catch(er){ err(er); } };
  if (O.step === 5) F.onsubmit = async e => { e.preventDefault(); const o = {}; new FormData(F).forEach((v, x) => { o[x] = isNaN(+v) || v === "" ? v : +v; });
    try { await post(`/sites/${sid2}/preferences`, o, "PUT"); bust(); next(); } catch(er){ err(er); } };
}

/* ================================================================== ASSISTANT */
function drawer(root, sid){
  const dr = $("#pDrawer"), k = kind();
  P.chat = P.chat || {};
  const log = P.chat[sid] = P.chat[sid] || [];
  const qs = k === "home" ? ["Why was my bill higher?", "Should I charge my EV now or later?", "Which equipment uses the most electricity?", "Why is my AC recommendation restricted?", "How much solar did I use?", "What happens if I reject tomorrow's plan?"]
    : ["Why is my demand peak high?", "Which equipment has available flexibility?", "Which equipment uses the most electricity?", "Why was my bill higher?", "What happens if I reject tomorrow's plan?"];
  const LINK = {energy:k === "home" ? "energy" : "performance", plan:"plan", devices:k === "home" ? "devices" : "equipment", settings:"settings", performance:k === "home" ? "energy" : "performance"};
  const draw = () => { dr.hidden = false;
    dr.innerHTML = `<h2>${ic("chat")} Ask SuryaSetu</h2><p class="tiny muted">Answers use this site's data and plan only. No language model; nothing is executed from here.</p>
      <div class="pchat">${log.map(m => m.q ? `<div class="mq">${esc(m.q)}</div>` : `<div class="ma">${esc(m.a.reply)}${m.a.facts.length ? `<ul>${m.a.facts.map(f => `<li>${esc(f)}</li>`).join("")}</ul>` : ""}${m.a.link ? `<a href="#${k}/${LINK[m.a.link] || m.a.link}">Open the related screen ›</a>` : ""}</div>`).join("") || "<p class='muted small'>Pick a question or type your own.</p>"}</div>
      <div class="qchips">${qs.map(q => `<button data-q="${esc(q)}">${esc(q)}</button>`).join("")}</div>
      <form id="askF" class="askrow"><input id="askI" placeholder="Ask about your energy…" aria-label="Question"><button>Ask</button></form><div class="practs"><button class="pbtn ghost" id="askX">Close</button></div>`;
    const ask = async q => { log.push({q}); draw(); try { log.push({a:await post(`/sites/${sid}/assistant`, {text:q})}); } catch(e){ log.push({a:{reply:e.message, facts:[]}}); } draw(); };
    $$("[data-q]", dr).forEach(b => b.onclick = () => ask(b.dataset.q));
    $("#askF", dr).onsubmit = e => { e.preventDefault(); const v = $("#askI", dr).value.trim(); if (v) ask(v); };
    $("#askX", dr).onclick = () => { dr.hidden = true; };
    const c = $(".pchat", dr); c.scrollTop = c.scrollHeight; };
  draw();
}

/* ------------------------------------------------------------------ register pages */
reg("home", "meena", body => { const c = $("#pCtl"); if (c) c.innerHTML = `<span class="psitename">Meena's home · DT #4417 · real CEEW meter</span>`; return SS.meenaHome ? SS.meenaHome(body) : null; });
reg("home", "today", todayView); reg("home", "energy", energyView); reg("home", "plan", planView); reg("home", "devices", devicesView);
reg("home", "savings", savingsView); reg("home", "reports", reportsView); reg("home", "settings", settingsView); reg("home", "onboard", onboardView);
reg("biz", "overview", overview); reg("biz", "performance", energyView); reg("biz", "plan", planView); reg("biz", "equipment", devicesView);
reg("biz", "recommendations", async (body, acc, site, sid) => { const p = await cget(`/sites/${sid}/plan`); body.innerHTML = `<div class="ptitle"><h1>Recommendations</h1><span class="muted">${esc(p.date || "")} · ${src(p.source)}</span></div>
  ${(p.recommendations || []).map(r => recCard(r, sid)).join("") || empty("No recommendations", p.note || "Nothing to change tomorrow.", "")}`; bindRec(body, sid); });
reg("biz", "savings", savingsView); reg("biz", "reports", reportsView); reg("biz", "settings", settingsView); reg("biz", "onboard", onboardView);

/* ------------------------------------------------------------------ entry points from the platform */
const land = SS.pages["start-welcome"];
SS.pages["start-welcome"] = async el => { await land(el); if (!U.on() || $(".prodentry", el)) return;
  const cta = $(".hero2 .cta", el); if (cta) cta.insertAdjacentHTML("beforeend", `<a class="btn-lg alt prodcta" href="#home/meena">${ic("home")} SuryaSetu Home</a><a class="btn-lg alt prodcta" href="#biz/overview">${ic("office")} SuryaSetu Business</a>`);
  const p = $(".hero2", el) || $(".portals", el); if (p) p.insertAdjacentHTML(p.classList.contains("hero2") ? "afterend" : "beforebegin", `<div class="prodentry"><a class="pcardx home" href="#home/meena">${ic("home", "xl")}<div><h3>SuryaSetu Home</h3><p>For households: Meena's home on a real smart meter, her e-car charged after the evening peak, her plan, consent and savings.</p></div><span>Open ›</span></a>
    <a class="pcardx biz" href="#biz/overview">${ic("office", "xl")}<div><h3>SuryaSetu Business</h3><p>For malls, offices, hotels, cold stores and plants: portfolio, equipment flexibility, operating plans, costs.</p></div><span>Open ›</span></a></div>`); };
})();
