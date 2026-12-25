/* SuryaSetu Business — hackathon real-proof screens for the mall workspace (WP6), and since WP11 for the real-proof
   home SITE-035 (LT I (B) Residential) and the fertiliser plant SITE-300 (HT I Industry) under the same order.
   Bill check · Tomorrow's plan · Approvals · Savings (12-month backtest) · Real vs simulated · Devices.
   Every number comes from /api/product/business/* and carries its provenance label:
   REAL_PUBLIC (official tariff order, NASA POWER, CEA, IEX), SYNTHETIC (Surya300 sites, forecasts),
   SIMULATED_EXECUTION (no real equipment), ASSUMED (registered in data/catalogue/ASSUMPTIONS_REGISTER.csv).
   Home, DISCOM and SLDC views are kept and moved under "Future modules". */
"use strict";
(() => {
const {$, $$, fmt, esc} = SS;
const S3 = SS.S3, U = S3.ui, P = S3.prod, ic = S3.ic;
if (!P || !P.reg) return;
const BANNER = "SYNTHETIC SITE · REAL TARIFF · SIMULATED EXECUTION";
const MALLS = Array.from({length:10}, (_, i) => `SITE-${281 + i}`);
const HOME = "SITE-035", PLANT = "SITE-300";
const SITES = [...MALLS, HOME, PLANT];
const NAMES = Object.assign(Object.fromEntries(MALLS.map(m => [m, `Mall · Modelled Mall ${m.slice(-3)} (Surya300, synthetic)`])),
  {[HOME]:"Home · Modelled Home 035, EV, 3-phase (Surya300, synthetic)", [PLANT]:"Industry · Modelled Fertiliser Plant 300 (Surya300, synthetic)"});
const isRP = sid => SITES.includes(sid);
const isMall = sid => MALLS.includes(sid);
const noun = sid => sid === HOME ? "home" : sid === PLANT ? "plant" : "mall";
/* which real-proof site the screens show: picked here, else the account's own site */
const SKEY = "ssBizSite";
const picked = () => { const v = sessionStorage.getItem(SKEY); return isRP(v) ? v : ""; };
const siteBox = sid => `<label class="who" title="Real-proof sites: ten malls (HT II), one home (LT I (B)), one plant (HT I) — all Surya300, synthetic">Site <select id="bizSite" aria-label="Real-proof site">${[["Malls (HT II Commercial)", MALLS], ["Home (LT I (B) Residential)", [HOME]], ["Industry (HT I)", [PLANT]]].map(([g, l]) => `<optgroup label="${esc(g)}">${l.map(x => `<option value="${x}" ${x === sid ? "selected" : ""}>${esc(x)} · ${esc(NAMES[x].split(" (")[0].replace(/^[^·]*· /, ""))}</option>`).join("")}</optgroup>`).join("")}</select></label>`;
let curSid = "";
/* WP9 roles in the demo: who is looking. "Demo account" is the product account header (as before WP6); a persona
   signs in through POST /business/login and its bearer token then decides every request (platform/security.py). */
const PKEY = "ssBizPersona";
const persona = () => { try { return JSON.parse(sessionStorage.getItem(PKEY) || "null"); } catch(e){ return null; } };
const api = (p, opt = {}) => { const ps = persona(); return P.api(`/business${p}`, ps && ps.token ? Object.assign({}, opt, {headers:Object.assign({}, opt.headers || {}, {Authorization:`Bearer ${ps.token}`})}) : opt); };
const PERSONAS = [["", "Demo account (planning views)"], ...MALLS.map(m => [`mall${m.slice(-3)}`, `mall${m.slice(-3)}: ${m} operator`]),
  ["home035", `home035: ${HOME} householder`], ["plant300", `plant300: ${PLANT} energy manager`], ["admin", "admin: platform, read-only"]];
const whoBox = () => { const ps = persona(); return `${curSid ? siteBox(curSid) : ""} <label class="who" title="WP9 roles: a customer sees and acts on its own site only; admin reads every mall and the plant (never a household) and controls nothing">Viewing as <select id="bizWho" aria-label="Viewing as">${PERSONAS.map(([u, t]) => `<option value="${u}" ${(ps ? ps.user : "") === u ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></label>`; };
document.addEventListener("change", ev => {
  if (!ev.target || ev.target.id !== "bizSite") return;
  sessionStorage.setItem(SKEY, ev.target.value);
  P.bcMonth = ""; P.tDate = "";
  const h = location.hash; location.hash = "#"; location.hash = h;
});
document.addEventListener("change", async ev => {
  if (!ev.target || ev.target.id !== "bizWho") return;
  const u = ev.target.value;
  if (!u) sessionStorage.removeItem(PKEY);
  else {
    const r = await SS.api("/api/product/business/login", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({username:u})});
    sessionStorage.setItem(PKEY, JSON.stringify({user:u, token:r.token, role:r.user.role}));
  }
  const h = location.hash; location.hash = "#"; location.hash = h;          // redraw the screen as the new persona
});
const post = (p, b, m = "POST") => api(p, {method:m, body:JSON.stringify(b || {})});
const rs = (v, d = 0) => v === null || v === undefined || v === "" ? "—" : `${v < 0 ? "−" : ""}₹${Math.abs(v).toLocaleString("en-IN", {maximumFractionDigits:d, minimumFractionDigits:d})}`;
const lakh = v => v === null || v === undefined ? "—" : `${v < 0 ? "−" : ""}₹${(Math.abs(v) / 1e5).toLocaleString("en-IN", {maximumFractionDigits:2})} lakh`;
const money = v => v === null || v === undefined ? "—" : Math.abs(v) < 1e5 ? rs(v) : lakh(v);
const n0 = (v, d = 0) => v === null || v === undefined || v === "" ? "—" : Number(v).toLocaleString("en-IN", {maximumFractionDigits:d, minimumFractionDigits:d});
const LABC = {REAL_PUBLIC:"real", SYNTHETIC:"syn", SIMULATED_EXECUTION:"sim", ASSUMED:"ass"};
const lab = (l, t) => { const k = Object.keys(LABC).find(x => String(l).startsWith(x)) || "ass"; return `<span class="lab ${LABC[k]}" title="Provenance: ${k}">${esc(t || k)}</span>`; };
const head = (title, sub, labels) => `<div class="ptitle"><div><h1>${esc(title)}</h1><p class="muted">${sub || ""}</p></div><div class="labs">${whoBox()} ${(labels || []).map(x => lab(x)).join(" ")}</div></div>`;
const runTag = id => id ? `<span class="runid" title="Run id: same inputs, same numbers">run <code>${esc(id)}</code></span>` : "";
const loading = t => `<div class="pempty"><span class="spinner"></span><p>${esc(t || "Loading…")}</p></div>`;
const needMall = (body, sid) => { curSid = MALLS[0]; body.innerHTML = `<div class="ptitle"><div></div><div class="labs">${siteBox("")}</div></div><div class="pempty">${ic("office", "lg")}<h3>Choose a real-proof site</h3><p>${esc(sid)} is not one of the real-proof sites. They run under the official MERC TPC-D FY2025-26 order: the Surya300 malls SITE-281 … SITE-290 (HT II Commercial), the home ${HOME} (LT I (B) Residential) and the fertiliser plant ${PLANT} (HT I Industry). Pick one in the Site menu above.</p></div>`; };
const cid = x => `${x}-${SS.state.area}-${SS.state.page}`;
/* the order's ToD windows: HT II and HT I rebate 09-17 and surcharge 17-24; LT I (B) residential a flat Rs 0.50/kWh
   rebate 09-17 and no surcharge (p.301) */
const TOD_BANDS = () => ({bands:SS.windowBands([{from:36, to:68, kind:"solar", label:"ToD rebate"}, ...(curSid === HOME ? [] : [{from:68, to:96, kind:"evening", label:"ToD surcharge"}])])});
const line = (sets, unit, extra) => U.line(sets, unit, Object.assign({plugins:{legend:{position:"bottom"}, ssBands:TOD_BANDS()}}, extra || {}));
const C1 = "#257de0", C2 = "#f47230", C3 = "#00a37a", GRAY = "#9c9c9c";

/* ------------------------------------------------------------------ navigation: real-proof tabs first, product tabs kept */
const BIZ = U.NAV300.biz;
const NEW = [["overview", "Overview"], ["billcheck", "Bill check"], ["tomorrow", "Tomorrow's plan"], ["approvals", "Approvals"], ["backtest", "Savings (12-month backtest)"],
  ["impact", "Grid impact: transformer → national"], ["provenance", "Real vs simulated"], ["devices", "Devices"]];
const OLD = BIZ.filter(([k]) => !["overview"].includes(k)).map(([k, l]) => [k, {plan:"Product plan", savings:"Product savings", recommendations:"Product recommendations"}[k] || l]);
BIZ.splice(0, BIZ.length, ...NEW, ...OLD);
if (SS.NAV.biz && SS.NAV.biz !== BIZ) SS.NAV.biz = BIZ;

/* ================================================================== BILL CHECK */
const shortRef = r => String(r || "").replace(/^MERC Tariff Order for TPC-D[^)]*\)\s*/, "").replace(/^-\s*/, "");
async function billView(body, acc, site, sid){
  if (!isRP(sid)) return needMall(body, sid);
  body.innerHTML = loading("recomputing the bill under the official order…");
  const month = P.bcMonth || "";
  const b = await api(`/bill-check?site_id=${sid}${month ? `&month=${month}` : ""}`);
  const t = b.tariff, r = b.reference, m = b.mall;
  const lineRows = (lines, two) => lines.filter(l => Math.abs(l.amount_inr) > 0.004 || (two && Math.abs(l.managed_amount_inr) > 0.004) || l.provenance === "NOT_IN_ORDER").map(l => `<tr>
      <td><b>${esc(l.label)}</b><div class="tiny muted" title="${esc(l.ref || "")}">${esc(shortRef(l.ref))}${l.note ? " · " + esc(l.note) : ""}</div></td>
      <td class="n">${l.quantity === null ? "—" : n0(l.quantity, 1)} ${esc(l.unit || "")}</td><td class="n">${l.rate === null ? "—" : n0(l.rate, 2)}</td>
      <td class="n">${rs(l.amount_inr, 2)}</td>${two ? `<td class="n">${rs(l.managed_amount_inr, 2)}</td><td class="n"><b>${rs(l.saving_inr, 2)}</b></td>` : ""}
      <td>${l.provenance === "NOT_IN_ORDER" ? lab("ASSUMED", "NOT IN ORDER") : l.provenance === "REAL_PUBLIC" ? lab("REAL_PUBLIC", "ORDER") : lab(l.provenance)}</td></tr>`).join("");
  body.innerHTML = `${head("Bill check", `${esc(t.commission || "")} ${esc(t.order_no || "")} · ${esc(t.id)} ${runTag(b.run_id)}`, ["REAL_PUBLIC"])}
    <div class="pcard"><h3>The order, applied line by line ${lab("REAL_PUBLIC", "TARIFF: OFFICIAL ORDER")}</h3>
      <p class="small">Rates and rules are transcribed from the official tariff order (${esc(t.page_ref || "")}) and checked against the PDF (sha256 <code>${esc((t.sha256 || "").slice(0, 16))}…</code>). Source: <a href="${esc(t.url || "#")}" target="_blank" rel="noopener">${esc(t.document || t.url || "")}</a>.</p></div>
    <div class="pcard"><h3>Reference bill, hand-computed from the order ${lab("ASSUMED", "STATED TEST PROFILE")}</h3><p class="small muted">${esc(r.description)}</p>
      <div class="scroll"><table class="ptable"><tr><th>Line (order reference)</th><th class="n">Quantity</th><th class="n">Rate</th><th class="n">Amount</th><th>Label</th></tr>${lineRows(r.lines)}
      <tr class="tot"><td>Total</td><td></td><td></td><td class="n">${rs(r.total_inr, 2)}</td><td>${r.matches_hand_computation ? `<span class="stchip ok">${ic("check")}matches the hand computation ${rs(r.expected_total_inr, 2)}</span>` : `<span class="stchip warn">${ic("shield")}does not match ${rs(r.expected_total_inr, 2)}</span>`}</td></tr></table></div>
      <div class="tiny muted">Reproduced to the paisa in <code>${esc(r.test)}</code>.</div></div>
    ${m.available ? `<div class="pcard"><h3>${esc(site.name)} — ${esc(m.month)} bill from the meter series ${lab("SYNTHETIC", "SYNTHETIC SITE")} ${lab("SIMULATED_EXECUTION", "MANAGED = SIMULATED")}</h3>
      <div class="prow"><label class="psel">Month <select id="bcM">${m.months.map(x => `<option ${x === m.month ? "selected" : ""}>${x}</option>`).join("")}</select></label>
        <span class="small muted">Baseline = usual operation; managed = SuryaSetu plans executed in simulation (backtest ${runTag(m.run_id)}).</span></div>
      <div class="pmini wide">${[["Baseline bill", rs(m.baseline.total_inr)], ["Managed bill", rs(m.managed.total_inr)], ["Difference", rs(m.saving_inr, m.baseline.total_inr < 1e5 ? 2 : 0)],
        m.contract_demand === null || m.contract_demand === undefined ? ["Billing demand", "none (no demand charge)"] : ["Billing demand", `${n0(m.baseline.billing_demand)} → ${n0(m.managed.billing_demand)} ${esc(m.baseline.demand_unit)}`],
        m.baseline.kvah > 0 ? ["kVAh", `${n0(m.baseline.kvah)} → ${n0(m.managed.kvah)}`] : ["kWh", `${n0(m.baseline.kwh)} → ${n0(m.managed.kwh)}`]].map(([l, v]) => `<div><span>${l}</span><b>${v}</b></div>`).join("")}</div>
      <div class="scroll"><table class="ptable"><tr><th>Line (order reference)</th><th class="n">Baseline quantity</th><th class="n">Rate</th><th class="n">Baseline</th><th class="n">Managed</th><th class="n">Difference</th><th>Label</th></tr>${lineRows(m.lines, true)}</table></div>
      <div class="tiny muted">${esc(m.contract_note || "")} · ${esc(m.history_note || "")} · ${esc(b.provenance.not_in_order)}</div></div>` : `<div class="pcard">${esc(m.note)}</div>`}`;
  const sel = $("#bcM", body); if (sel) sel.onchange = e => { P.bcMonth = e.target.value; billView(body, acc, site, sid); };
}

/* ================================================================== TOMORROW'S PLAN */
async function tomorrowView(body, acc, site, sid){
  if (!isRP(sid)) return needMall(body, sid);
  body.innerHTML = loading("planning tomorrow with the site optimiser…");
  const date = P.tDate || "2026-03-20";
  const t = await api(`/tomorrow?site_id=${sid}&date=${date}`);
  const e = t.expected_saving_inr, g = t.demand_guard, f = t.forecast, s = t.schedule;
  const ch = s.assets.find(a => a.type === "chiller");
  body.innerHTML = `${head("Tomorrow's plan", `${esc(site.name)} · ${esc(t.date)} ${runTag(t.run_id)}`, ["SYNTHETIC", "REAL_PUBLIC"])}
    <div class="prow"><label class="psel">Day <select id="tD">${(t.days || [date]).map(d => `<option ${d === date ? "selected" : ""}>${d}</option>`).join("")}</select></label>
      <span class="stchip ${t.status.status === "FEASIBLE" ? "ok" : "warn"}">${ic(t.status.status === "FEASIBLE" ? "check" : "shield")}${esc(t.status.status)}</span>
      <a class="pbtn pri-btn" href="#biz/approvals">${ic("check")} Review and approve</a></div>
    ${t.site_note ? `<div class="tiny muted mb">${lab("SYNTHETIC", "PLANNED: ELIGIBLE JOB ONLY")} ${esc(t.tariff ? t.tariff.id : "")} · ${esc(t.site_note)}</div>` : ""}
    <div class="pmini wide">${[["Expected saving, P10", rs(e.p10, 2)], ["P50", rs(e.p50, 2)], ["P90", rs(e.p90, 2)], ...(g.unit ? [["Demand guard (P90 case)", `${n0(g.guard_level)} ${esc(g.unit)}`],
      ["Billing-demand floor", `${n0(g.billing_demand_floor)} ${esc(g.unit)}`], ["P90 peak, plan / usual P50", `${n0(g.p90_window_md)} / ${n0(g.usual_p50_window_md)}`]] : [["Demand guard", "not needed: no demand charge"]])].map(([l, v]) => `<div><span>${l}</span><b>${v}</b></div>`).join("")}</div>
    <div class="tiny muted mb">${lab("SYNTHETIC", "MODELLED ₹")} ${esc(e.note)}</div>
    <div class="pgrid2"><div class="pcard"><h3>Forecast bands ${lab("SYNTHETIC", "FORECAST P10–P90")}</h3><div class="chart"><canvas id="${cid("tF")}"></canvas></div><div class="tiny muted">${esc(f.source || "")}</div></div>
      <div class="pcard"><h3>Site import: usual vs plan, with the demand guard ${lab("SYNTHETIC")}</h3><div class="chart"><canvas id="${cid("tS")}"></canvas></div><div class="tiny muted">${esc(g.note)}</div></div></div>
    ${ch ? `<div class="pcard"><h3>Mall zone temperature: plan vs usual ${lab("ASSUMED", "WP4 MODEL")}</h3><div class="chart"><canvas id="${cid("tZ")}"></canvas></div><div class="tiny muted">Comfort band ${esc((ch.band_c || [23, 25.5]).join("–"))} °C while open (A-MALL-01).</div></div>` : ""}
    <div class="pcard"><h3>Actions and why ${lab("SYNTHETIC")}</h3><div class="scroll"><table class="ptable"><tr><th>When</th><th>Asset</th><th>Action</th><th class="n">Up to</th><th class="n">Energy</th><th class="n">Price</th><th>Reason</th></tr>
      ${t.actions.map(a => `<tr><td>${a.start}–${a.end}</td><td>${esc(a.asset)}</td><td>${a.action === "increase" ? "▲ increase" : "▼ reduce"}</td><td class="n">${n0(a.max_change_kw, 1)} kW</td><td class="n">${n0(a.energy_kwh, 1)} kWh</td><td class="n">₹${n0(a.price_inr_kwh, 2)}/kWh</td><td class="small why">${esc(a.reason)}</td></tr>`).join("") || `<tr><td colspan="7" class="muted">No change from usual operation is worth making tomorrow.</td></tr>`}</table></div>
      <div class="tiny muted">Prices: per kWh at the order's energy + ToD + wheeling rates${isMall(sid) ? " (pf 0.98, A-OPT-01)" : sid === PLANT ? " (kVAh billing at the plant's pf 0.96)" : " (first slab; the slab itself does not change with the hour)"}. Shifted energy is not counted as saved.</div></div>`;
  $("#tD", body).onchange = ev => { P.tDate = ev.target.value; tomorrowView(body, acc, site, sid); };
  SS.chart(cid("tF"), line([{label:"Load q90", data:f.load_q90, borderColor:"transparent", backgroundColor:"rgba(37,125,224,.15)", fill:"+1"}, {label:"Load q10", data:f.load_q10, borderColor:"transparent", fill:false},
    {label:"Load q50", data:f.load_q50, borderColor:C1}, {label:"Solar q50", data:f.pv_q50, borderColor:C2}], "kW"));
  SS.chart(cid("tS"), line([{label:"Usual", data:s.usual_kw, borderColor:GRAY}, {label:"Plan (P50)", data:s.plan_kw, borderColor:C1}, {label:"Plan (high demand, low solar)", data:s.stressed_plan_kw, borderColor:C2, borderDash:[4, 3]},
    {label:"Guard", data:Array(96).fill(t.schedule && g.guard_kw ? g.guard_kw : null), borderColor:"#dc3c3d", borderDash:[6, 4], borderWidth:1}], "kW"));
  if (ch) SS.chart(cid("tZ"), line([{label:"Usual", data:ch.usual_zone_c, borderColor:GRAY}, {label:"Plan", data:ch.zone_c, borderColor:C1},
    {label:"Band top", data:Array(96).fill((ch.band_c || [23, 25.5])[1]), borderColor:"#dc3c3d", borderDash:[6, 4], borderWidth:1}, {label:"Band bottom", data:Array(96).fill((ch.band_c || [23, 25.5])[0]), borderColor:"#dc3c3d", borderDash:[6, 4], borderWidth:1}], "°C"));
}

/* ================================================================== APPROVALS */
async function approvalsView(body, acc, site, sid){
  if (!isRP(sid)) return needMall(body, sid);
  body.innerHTML = loading("loading tomorrow's recommendations…");
  const date = P.tDate || "2026-03-20";
  const a = await api(`/approvals?site_id=${sid}&date=${date}`);
  const e = a.expected_saving_inr;
  const STC = {proposed:"warn", approved:"ok", rejected:"mute", expired:"mute", executed:"ok", failed:"warn", operator_instruction:"ok", scheduled:"ok"};
  body.innerHTML = `${head("Approvals", `${esc(site.name)} · ${esc(date)} · plan ${runTag(a.run_id)}`, ["SYNTHETIC", "SIMULATED_EXECUTION"])}
    <div class="pmini wide">${[["Expected saving P10 / P50 / P90", `${rs(e.p10)} / ${rs(e.p50)} / ${rs(e.p90)}`], ["To review", a.recommendations.filter(r => r.status === "proposed" && !r.covered_by).length],
      ["Approved or covered", a.recommendations.filter(r => r.status === "approved" || r.covered_by).length], ["Standing permissions", a.rules.filter(r => r.status === "active").length]].map(([l, v]) => `<div><span>${l}</span><b>${v}</b></div>`).join("")}</div>
    <div class="pcard"><h3>Recommendations for ${esc(date)} ${lab("SYNTHETIC")}</h3><div class="scroll"><table class="ptable"><tr><th>Asset</th><th>Window</th><th class="n">Up to</th><th class="n">Est. ₹</th><th>Why</th><th>Status</th><th></th></tr>
      ${a.recommendations.filter(r => r.status !== "expired").map(r => `<tr><td><b>${esc(r.asset)}</b><div class="tiny muted">${esc(r.controller)}</div></td><td>${esc(r.window)}</td><td class="n">${n0(r.power_kw, 1)} kW</td><td class="n">${rs(r.est_saving_inr)}</td>
        <td class="small why">${esc((r.actions[0] || {}).reason || "")}${r.note ? `<div class="tiny muted">${esc(r.note)}</div>` : ""}</td>
        <td><span class="stchip ${STC[r.status] || "mute"}">${esc(r.covered_by && r.status === "proposed" ? "covered by permission" : r.status === "scheduled" ? "instruction issued" : r.status)}</span></td>
        <td>${a.can_decide && (r.status === "proposed" || r.status === "approved") ? `<div class="pbtns"><button class="pbtn sm pri-btn" data-ap="${r.id}">Approve</button><button class="pbtn sm" data-mo="${r.id}" data-s="${r.start_block}" data-e="${r.end_block}">Modify</button><button class="pbtn sm" data-rj="${r.id}">Reject</button></div>` : ""}</td></tr>`).join("")}</table></div>
      <form id="moF" class="pform" hidden><b>Modify <span id="moN"></span></b> <label>From <input name="start_h" type="number" step="0.25" min="0" max="24"></label><label>To <input name="end_h" type="number" step="0.25" min="0" max="24"></label>
        <label>Max kW <input name="max_kw" type="number" step="1" min="1" placeholder="no cap"></label><button class="pbtn sm pri-btn">Save and approve</button></form></div>
    ${a.can_decide ? `<div class="pgrid2"><div class="pcard"><h3>Standing permission</h3><form id="spF" class="pform"><label class="wide">Asset <select name="asset_id">${[...new Map(a.recommendations.map(r => [r.asset_id, r.asset])).entries()].map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("")}</select></label>
        <label>From <input name="start_h" type="number" step="0.25" value="6"></label><label>To <input name="end_h" type="number" step="0.25" value="22"></label><label>Max runtime (min/day) <input name="max_runtime_min" type="number" value="600"></label>
        <label>Max kW <input name="max_kw" type="number" placeholder="no cap"></label><label>Valid (days) <input name="days_valid" type="number" value="30"></label><button class="pbtn sm pri-btn">Grant</button></form>
        <div class="tiny muted">A permission covers future recommendations inside its window and limits; you can revoke it at any time.</div>
        ${a.rules.length ? `<table class="ptable mt">${a.rules.map(r => `<tr><td class="small">${esc(r.json.text)}</td><td>${esc(r.status)}</td><td>${r.status === "active" ? `<button class="pbtn sm" data-rv="${r.id}">Revoke</button>` : ""}</td></tr>`).join("")}</table>` : ""}</div>
      <div class="pcard"><h3>Send to devices ${lab("SIMULATED_EXECUTION")}</h3><p class="small">${sid === PLANT ? "The packing line has no device protocol in this build: an approved run becomes an audited operator instruction (start time and window); SuryaSetu sends no command to it." : "Approved and permission-covered actions go through the eight safety steps (approval, prepare, permission, compatibility, execute, verify, fail-safe, audit) and the device protocols of the Devices tab. A command without acknowledgement is released to the device's baseline schedule and the day is re-optimised."}${sid === HOME ? " The home's EV charger takes an OCPP 1.6J charging profile." : ""}</p>
        <div class="pbtns"><button class="pbtn pri-btn" id="dsp">${ic("play")} ${sid === PLANT ? "Issue approved instructions" : "Dispatch approved actions"}</button><button class="pbtn" id="stp">${ic("reset")} Emergency stop</button><button class="pbtn ghost sm" id="stc">Clear stop</button></div>
        <div id="dspR" class="mt"></div></div></div>` : `<div class="pcard">${ic("shield")} Signed in as admin: read-only. Only the site's own customer can approve, modify, reject or dispatch.</div>`}
    <div class="pcard"><h3>Recent commands</h3>${cmdTable(a.commands)}</div>`;
  const re = () => approvalsView(body, acc, site, sid);
  $$("[data-ap]", body).forEach(b => b.onclick = async () => { await post(`/approvals/${b.dataset.ap}/decision?site_id=${sid}`, {decision:"approve"}); re(); });
  $$("[data-rj]", body).forEach(b => b.onclick = async () => { await post(`/approvals/${b.dataset.rj}/decision?site_id=${sid}`, {decision:"reject"}); re(); });
  $$("[data-rv]", body).forEach(b => b.onclick = async () => { await api(`/permissions/${b.dataset.rv}?site_id=${sid}`, {method:"DELETE"}); re(); });
  const mf = $("#moF", body);
  $$("[data-mo]", body).forEach(b => b.onclick = () => { mf.hidden = false; mf.dataset.id = b.dataset.mo; $("#moN", mf).textContent = b.closest("tr").querySelector("b").textContent;
    mf.start_h.value = (+b.dataset.s) / 4; mf.end_h.value = (+b.dataset.e) / 4; });
  if (mf) mf.onsubmit = async ev => { ev.preventDefault(); const fd = Object.fromEntries(new FormData(mf)); try { await post(`/approvals/${mf.dataset.id}/modify?site_id=${sid}`, fd); re(); } catch(e){ alert(e.message); } };
  const sp = $("#spF", body); if (sp) sp.onsubmit = async ev => { ev.preventDefault(); try { await post(`/permissions?site_id=${sid}`, Object.fromEntries(new FormData(sp))); re(); } catch(e){ alert(e.message); } };
  const out = $("#dspR", body);
  if ($("#dsp", body)) $("#dsp", body).onclick = async () => { out.innerHTML = loading("dispatching…"); try { const d = await post(`/dispatch?site_id=${sid}&date=${date}`);
    out.innerHTML = `${d.commands.length ? d.commands.map(c => `<details class="small"><summary><b>${esc(c.asset_id)}</b> — ${esc(c.status)} (${c.attempts} attempt${c.attempts === 1 ? "" : "s"})</summary><ol>${c.steps.map(([k, v]) => `<li><b>${esc(k)}</b>: ${esc(v)}</li>`).join("")}</ol></details>`).join("") : "<p class='muted'>Nothing approved to send.</p>"}
      ${d.replan ? `<div class="note">${ic("shield")} ${esc(d.replan.note)}: ${esc(d.replan.held_on_usual.join(", "))} · new plan <code>${esc(d.replan.run_id)}</code> (${esc(d.replan.status)}), saving P50 ${rs(d.replan.saving_q50)}</div>` : ""}
      <div class="tiny muted">${esc(d.provenance.execution)} · command log run <code>${esc(d.run_id || "")}</code> — see Devices.</div>`; } catch(e){ out.innerHTML = `<div class="note bad">${esc(e.message)}</div>`; } };
  if ($("#stp", body)) $("#stp", body).onclick = async () => { const d = await post(`/stop?site_id=${sid}`); out.innerHTML = `<div class="note">${ic("reset")} Emergency stop active: ${d.released} command(s) released.</div>`; };
  if ($("#stc", body)) $("#stc", body).onclick = async () => { await post(`/stop?site_id=${sid}&clear=true`); out.innerHTML = `<div class="note">Emergency stop cleared.</div>`; };
}
const cmdTable = cs => cs && cs.length ? `<div class="scroll"><table class="ptable"><tr><th>When</th><th>Asset</th><th>Type</th><th>Status</th><th class="n">Attempts</th><th>Mode</th></tr>${cs.map(c => `<tr><td class="small">${new Date(c.created_at * 1000).toLocaleString()}</td><td>${esc(c.asset_id)}</td><td>${esc((c.json || {}).type || "—")}</td><td>${esc(c.status)}</td><td class="n">${c.attempts}</td><td>${esc(c.execution_mode)}</td></tr>`).join("")}</table></div>` : `<p class="muted">No commands yet.</p>`;

/* ================================================================== SAVINGS (12-month backtest) */
const chart = (s, name) => (s.charts || []).find(x => x.split("?")[0].endsWith(name)) || "";
async function backtestView(body, acc, site, sid){
  if (!isRP(sid)) return needMall(body, sid);
  body.innerHTML = loading("loading the 12-month backtest…");
  const s = await api(`/savings?site_id=${sid}`);
  if (!s.available){ body.innerHTML = `${head("Savings (12-month backtest)", "", ["SIMULATED_EXECUTION"])}<div class="pcard">${esc(s.note)}</div>`; return; }
  const h = s.headline, v = h.verified_saving_inr, pct = h.verified_saving_pct_of_baseline_bill, pl = s.placebo, en = s.energy, c = s.co2, cm = s.comfort, jb = s.job;
  const lakh = money, MU = s.contract_unit || "kVA", dp = sid === HOME ? 2 : 0;
  body.innerHTML = `${head("Savings (12-month backtest)", `${esc(s.period.reporting_year)} · baseline year ${esc(s.period.baseline_year)} ${runTag(s.run_id)}`, ["SYNTHETIC", "REAL_PUBLIC", "SIMULATED_EXECUTION"])}
    <div class="pmini wide">${[["Verified saving P10", lakh(v.p10)], ["P50", lakh(v.p50)], ["P90", lakh(v.p90)], ["P50 as % of the bill", `${n0(pct.p50, 2)} %`],
      ["Simulated true saving", `${lakh(h.simulated_true_saving_inr)} ${h.true_inside_verified_range ? "✓ inside range" : "outside range"}`], ["Placebo test", pl.passed ? "passed" : "FAILED"]].map(([l, x]) => `<div><span>${l}</span><b>${x}</b></div>`).join("")}</div>
    <div class="tiny muted mb">${esc(h.wording)} Estimator: ${esc(h.estimator)}; uncalibrated ${lakh(h.uncalibrated_saving_inr.p50)} (P50).</div>
    ${(s.mv_warnings || []).length ? `<div class="note warn">${ic("shield")} <b>Whole-meter warnings</b> (raised from data a pilot also has):<ul class="small">${s.mv_warnings.map(w => `<li>${esc(w)}</li>`).join("")}</ul></div>` : ""}
    ${s.option_b ? `<div class="pcard"><h3>Device-meter verification (IPMVP Option B) ${lab("SIMULATED_EXECUTION", "DEVICE METER")} ${lab("ASSUMED", "A-BT-19")}</h3>
      <div class="pmini wide">${[["Device-meter saving P10", money(s.option_b.total_inr.p10)], ["P50", money(s.option_b.total_inr.p50)], ["P90", money(s.option_b.total_inr.p90)],
        ["Device runs (reporting year)", s.option_b.device.reporting_days_with_run], ["Usual start (baseline-year log)", Object.entries(s.option_b.device.usual_start_h).map(([k, n]) => `${k} h × ${n}`).join(", ")],
        ["Simulated truth", s.option_b.true_inside ? "✓ inside range" : "outside range"]].map(([l, x]) => `<div><span>${l}</span><b>${x}</b></div>`).join("")}</div>
      <p class="small">${esc(s.option_b.method)}. Assumption: ${esc(s.option_b.assumption)}.</p><p class="tiny muted">${esc(s.option_b.note)}</p></div>` : ""}
    <div class="pcard"><h3>Monthly ₹: simulated truth and the verified range ${lab("SIMULATED_EXECUTION")}</h3><img class="pchartimg" alt="Monthly saving with the verified P10–P90 range" src="${chart(s, "monthly_saving.png")}">
      <div class="scroll"><table class="ptable"><tr><th>Month</th><th class="n">Baseline bill</th><th class="n">True saving</th><th class="n">Verified P10 / P50 / P90</th><th class="n">${s.contract_unit ? `Peak ${esc(MU)} avoided` : "Peak avoided (no demand charge)"}</th><th class="n">Shifted kWh</th><th class="n">Avoided kWh</th><th class="n">Rebound kWh</th></tr>
      ${s.monthly.map(r => `<tr><td><b>${esc(r.month)}</b>${r.flags ? `<div class="tiny mflag">${esc(r.flags)}</div>` : ""}</td><td class="n">${rs(r.baseline_bill_inr)}</td><td class="n"><b>${rs(r.true_saving_inr, dp)}</b></td><td class="n">${rs(r.mv_saving_p10_inr, dp)} / ${rs(r.mv_saving_p50_inr, dp)} / ${rs(r.mv_saving_p90_inr, dp)}</td>
        <td class="n">${n0(r.md_avoided_true)}</td><td class="n">${n0(r.shifted_kwh)}</td><td class="n">${n0(r.avoided_kwh)}</td><td class="n">${n0(r.rebound_kwh)}</td></tr>`).join("")}</table></div>
      <div class="tiny muted">Bad months are kept in every total. "NOT VERIFIED" means the month's verified range includes zero.</div></div>
    <div class="pgrid2"><div class="pcard"><h3>Peak demand avoided ${lab("SIMULATED_EXECUTION")}</h3><img class="pchartimg" alt="Peak demand by month" src="${chart(s, "peak_demand.png")}"></div>
      <div class="pcard"><h3>Shifted vs avoided energy</h3><img class="pchartimg" alt="Shifted, avoided and rebound energy" src="${chart(s, "energy_split.png")}">
        <p class="small">Shifted <b>${n0(en.shifted_kwh)} kWh</b> — moved in time, never called saved, no CO₂ claim. Avoided ${n0(en.avoided_kwh)} kWh, rebound ${n0(en.rebound_kwh)} kWh; net grid import avoided <b>${n0(en.net_import_avoided_kwh)} kWh</b>.</p></div></div>
    <div class="pgrid2"><div class="pcard"><h3>CO₂ (avoided energy only) ${lab("REAL_PUBLIC", "CEA FACTOR")}</h3><p><b>${n0(c.grid_tco2.base, 1)} tCO₂</b> = ${n0(c.net_import_avoided_kwh)} kWh × ${c.grid_factor_tco2_mwh.base} tCO₂/MWh (range ${n0(c.grid_tco2.low, 1)}–${n0(c.grid_tco2.high, 1)}). Diesel: ${n0(c.diesel_tco2, 1)} t.</p><p class="tiny muted">${esc(c.note)}</p></div>
      <div class="pcard"><h3>Placebo test and uncertainty</h3><img class="pchartimg" alt="Placebo distribution" src="${chart(s, "placebo.png")}">
        <p class="small">${esc(pl.note)} Annual placebo P10 / P50 / P90: ${rs(pl.annual_inr.p10)} / ${rs(pl.annual_inr.p50)} / ${rs(pl.annual_inr.p90)} — <b>${pl.passed ? "passed" : "failed"}</b> (${esc(pl.rule)}).
        Baseline model out-of-sample CV(RMSE) ${n0(s.baseline_model.lomo_daily_cvrmse_pct, 1)} %.</p></div></div>
    <div class="pgrid2">${cm ? `<div class="pcard"><h3>Comfort</h3><p class="small">Degree-hours above ${cm.band_c[1]} °C while open: usual ${n0(cm.baseline_degree_hours_above)}, managed ${n0(cm.managed_degree_hours_above)}. Mean open-hours zone ${n0(cm.baseline_mean_open_c, 2)} → ${n0(cm.managed_mean_open_c, 2)} °C.</p></div>` : ""}
      ${jb ? `<div class="pcard"><h3>The flexible job: ${esc(jb.name)} (${n0(jb.kw, 1)} kW × ${n0(jb.duration_h, 1)} h) ${lab("SYNTHETIC", "PACKAGE JOB")}</h3><p class="small">Usual start ${n0(jb.baseline_start_h, 2)} h; window ${esc(jb.package_window)}. On ${jb.days_with_job} days the package ran it; the plan moved it on ${jb.days_planned} (mean start ${n0(jb.mean_planned_start_h, 2)} h). Moved ${n0(jb.moved_kwh)} kWh — shifted, not saved.</p>
        ${jb.shift_cost_inr ? `<p class="small">Cost of moving the run (package shift cost ₹${n0(jb.shift_cost_inr_kwh, 2)}/kWh, ${lab("SYNTHETIC")}): ${money(jb.shift_cost_inr)}; simulated true saving net of it <b>${money(jb.saving_net_of_shift_cost_inr)}</b>. The bill saving above is before this cost.</p>` : ""}<p class="tiny muted">${esc(jb.note)}</p></div>` : ""}
      <div class="pcard"><h3>Sensitivity: better-run baseline</h3>${s.sensitivity ? `<p class="small">${esc(s.sensitivity.note)}: verified ${lakh(s.sensitivity.verified_saving_inr.p10)} / ${lakh(s.sensitivity.verified_saving_inr.p50)} / ${lakh(s.sensitivity.verified_saving_inr.p90)}; true ${lakh(s.sensitivity.simulated_true_saving_inr)}; placebo ${s.sensitivity.placebo_passed ? "passed" : "failed"} ${runTag(s.sensitivity.run_id)}.</p>` : "<p class='muted'>Not run.</p>"}</div></div>
    <div class="pcard"><h3>DISCOM procurement view (separate — not a saving to the ${noun(sid)}) ${lab("REAL_PUBLIC", "IEX PRICES")}</h3><p class="small">${s.discom_procurement_view.available ? `${esc(s.discom_procurement_view.label)}: ${rs(s.discom_procurement_view.value_inr)} over ${s.discom_procurement_view.days_with_prices} days with prices. ${esc(s.discom_procurement_view.note)}` : esc(s.discom_procurement_view.note)}</p></div>
    <div class="pcard"><h3>Limits</h3><ul class="small">${s.limits.map(x => `<li>${esc(x)}</li>`).join("")}</ul><div class="tiny muted">Reproduce: <code>${esc(s.command)}</code></div></div>`;
}

/* ================================================================== GRID IMPACT (slide 9: transformer -> pilot -> national) */
const STATUS_C = {DIFFERENT:"warn", CORRECTED:"warn", MODELLED:"ok", VERIFIED:"ok", NEW:"mute"};
async function impactView(body, acc, site, sid){
  body.innerHTML = loading("loading the transformer year replay…");
  const g = await api(`/impact`);
  if (!g.available){ body.innerHTML = `${head("Grid impact", "", ["SIMULATED_EXECUTION"])}<div class="pcard">${esc(g.note)}</div>`; return; }
  const T = g.transformer, D = g.deck, c = g.co2, pl = g.pilot, sp = g.spread_check;
  const row = r => `<tr><td><b>${esc(r.item)}</b></td><td class="small">${esc(r.deck)}</td><td class="small">${esc(r.prototype)}</td><td>${r.status ? `<span class="stchip ${STATUS_C[r.status] || "mute"}">${esc(r.status === "NEW" ? "not on the slide" : r.status.toLowerCase())}</span>` : ""}</td></tr>`;
  const bar = (v, max, col) => `<div style="height:${Math.round(v / max * 150)}px;background:${col};border-radius:4px 4px 0 0;width:72px;margin:0 auto"></div>`;
  const mx = Math.max(D.per_dt.peak_before_kw, T.peak_before_kw);
  body.innerHTML = `${head("Grid impact: one transformer, the pilot, the country", `${esc(T.id)} · ${T.rating_kva} kVA · ${T.homes} homes ${runTag(g.run_id)}`, ["REAL_PUBLIC", "SYNTHETIC", "SIMULATED_EXECUTION", "ASSUMED"])}
    <div class="note">${ic("shield")} The slide's numbers (left) next to what the prototype measures (right). The transformer runs on ${T.real_meters} real CEEW household meters (${T.repeats} repeats fill it to ${T.homes} homes), real NASA POWER weather and real IEX 2024 prices, over ${T.days} real days of 2020; EVs (${T.ev_homes} homes) and rooftop PV (${T.pv_homes}) are modelled; control is simulated.</div>
    <div class="pgrid2"><div class="pcard"><h3>Evening peak per transformer: before → after ${lab("SIMULATED_EXECUTION")}</h3>
      <div style="display:flex;gap:28px;align-items:flex-end;justify-content:center;min-height:190px">
        ${[["Slide", D.per_dt.peak_before_kw, D.per_dt.peak_after_kw, GRAY], ["Prototype", T.peak_before_kw, T.peak_after_kw, C3]].map(([n, b0, b1, col]) => `<div style="text-align:center"><div style="display:flex;gap:6px;align-items:flex-end"><div><b>${n0(b0)}</b>${bar(b0, mx, "#d6dbe0")}</div><div><b>${n0(b1)}</b>${bar(b1, mx, col)}</div></div><div class="small mt"><b>${n}</b> · before / after, kW</div></div>`).join("")}</div>
      <div class="tiny muted">Prototype: ${esc(T.peak_note)}.</div></div>
      <div class="pcard"><h3>The spread the saving rests on ${lab("REAL_PUBLIC", "IEX DAM")}</h3>${sp ? `<p class="small">June 2025, ${sp.days} days: solar hours (09-16 h) ₹${n0(sp.solar_09_16_inr, 2)}/kWh, evening (18-23 h) ₹${n0(sp.evening_18_23_inr, 2)}/kWh: a mean spread of <b>₹${n0(sp.mean_spread_inr, 2)}</b>; mean daily high-low gap ₹${n0(sp.mean_daily_max_min_inr, 2)}. The slide's ₹5 "conservative" spread matches the mean; its ₹7.5 "observed" matches the daily high-low gap.</p>` : "<p class='muted'>IEX data not available.</p>"}
        <p class="tiny muted">IEX data is used for analysis only (proof-of-concept licence).</p></div></div>
    <div class="pcard"><h3>Per transformer ${lab("SIMULATED_EXECUTION")}</h3><div class="scroll"><table class="ptable"><tr><th>What</th><th>Slide</th><th>Prototype</th><th>Status</th></tr>${g.per_dt.map(row).join("")}</table></div>
      <div class="tiny muted">Slide model: ${esc(D.model)}.</div></div>
    <div class="pcard"><h3>Nationwide, at ${n0(g.scale.dts)} transformers ${lab("ASSUMED", "SCALE-UP ARITHMETIC")}</h3><div class="scroll"><table class="ptable"><tr><th>What</th><th>Slide</th><th>Prototype × ${n0(g.scale.dts)}</th><th>Status</th></tr>${g.national.map(row).join("")}</table></div>
      <div class="tiny muted">${esc(g.scale.rule)}. Not a forecast: real transformers differ in size, homes, EVs and tariffs.</div></div>
    <div class="pgrid2"><div class="pcard"><h3>CO₂: hourly-intensity view ${lab("REAL_PUBLIC", "GRID-INDIA MIX")} ${lab("SIMULATED_EXECUTION")}</h3>
      <div class="pmini wide">${[["Per transformer", c.per_dt_t_yr === null ? "—" : `${n0(c.per_dt_t_yr, 1)} t/yr`], ["At 1 lakh transformers", c.national_mt_yr === null ? "—" : `${n0(c.national_mt_yr, 2)} Mt/yr`], ["Slide's method (withdrawn)", `${n0(c.deck_method_mt_yr, 1)} Mt/yr`]].map(([l, x]) => `<div><span>${l}</span><b>${x}</b></div>`).join("")}</div>
      <p class="small">${esc(c.note)}</p></div>
      <div class="pcard"><h3>Pilot: 10 transformers ${lab("SIMULATED_EXECUTION")}</h3>${pl ? `<p class="small">Slide: ${pl.deck.dts} DTs, ~${n0(pl.deck.homes)} homes, ~₹${n0(pl.deck.hardware_rs / 1e5, 1)} lakh hardware, ~₹${n0(pl.deck.saving_rs_yr / 1e5, 1)} lakh/yr.</p>
        <p class="small">Prototype: ${pl.dts} transformers, ${n0(pl.homes)} real homes, ${pl.evs} EVs; EV-first kit ₹${n0(pl.kit_rs / 1e5, 1)} lakh; <b>₹${n0(pl.saving_rs_yr / 1e5, 1)} lakh/yr</b> at real IEX prices; on their worst real day ${pl.overloaded_without} transformers were above nameplate without SuryaSetu, ${pl.overloaded_with} with it.</p><p class="tiny muted">${esc(pl.note)}</p>` : "<p class='muted'>Not recorded.</p>"}
        <p class="small"><b>MVP:</b> twin ${esc(g.mvp.twin)}; live relay ${esc(g.mvp.relay)}.</p></div></div>
    <div class="pcard"><h3>Context on the slide ${lab("ASSUMED", "SOURCED, NOT CHECKED")}</h3><ul class="small">${g.context.map(x => `<li>${esc(x.fact)} — ${esc(x.source)}</li>`).join("")}</ul>
      <div class="tiny muted">Reproduce: <code>${esc(g.provenance.command)}</code> · files ${esc(g.provenance.files.join(", "))}</div></div>`;
}

/* ================================================================== REAL VS SIMULATED */
async function provView(body, acc, site, sid){
  if (!isRP(sid)) return needMall(body, sid);
  const p = await api(`/provenance?site_id=${sid}`);
  body.innerHTML = `${head("Real vs simulated", `Every input and output with its label ${runTag(p.run_id)}`, p.labels)}
    <div class="pcard"><h3>Inputs</h3><div class="scroll"><table class="ptable"><tr><th>Input</th><th>Label</th><th>Source</th><th>Check</th></tr>
      ${p.inputs.map(r => `<tr><td><b>${esc(r.item)}</b></td><td>${lab(r.label)}</td><td class="small">${r.url ? `<a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.source)}</a>` : esc(r.source)}</td><td class="tiny">${esc(r.check)}</td></tr>`).join("")}</table></div></div>
    <div class="pcard"><h3>Outputs</h3><table class="ptable"><tr><th>Output</th><th>Label</th><th>How</th></tr>${p.outputs.map(r => `<tr><td><b>${esc(r.item)}</b></td><td>${lab(r.label, r.label)}</td><td class="small">${esc(r.how)}</td></tr>`).join("")}</table></div>
    <div class="pcard"><details><summary><b>Assumptions register (${p.assumptions.length} entries used by the Business workspace)</b></summary><div class="scroll"><table class="ptable"><tr><th>Id</th><th>Parameter</th><th>Value</th><th>Basis</th></tr>
      ${p.assumptions.map(r => `<tr><td><code>${esc(r.id)}</code></td><td>${esc(r.parameter)}</td><td class="small">${esc(r.value)} ${esc(r.units)}</td><td class="tiny">${esc(r.basis)}</td></tr>`).join("")}</table></div></details></div>
    <div class="tiny muted">${esc(p.provenance.note)}</div>`;
}

/* ================================================================== DEVICES (WP7 protocol log) */
async function devicesView(body, acc, site, sid){
  if (!isRP(sid)) return needMall(body, sid);
  const tok = body.dataset.dtok = String((+body.dataset.dtok || 0) + 1);
  const draw = async () => {
    if (body.dataset.dtok !== tok || !document.body.contains(body)) return false;
    const d = await api(`/devices?site_id=${sid}&limit=60`);
    const st = d.devices || {};
    body.innerHTML = `${head("Devices", `Protocol adapters and the live command log ${runTag(d.run_id)}`, ["SIMULATED_EXECUTION"])}
      <div class="pcard"><h3>Adapters ${lab("SIMULATED_EXECUTION", "LOCAL SIMULATORS")}</h3><div class="scroll"><table class="ptable"><tr><th>Adapter</th><th>Protocol</th><th>Endpoint</th><th>Mode</th><th>Health</th><th>Assets</th></tr>
        ${(st.adapters || []).map(a => `<tr><td><b>${esc(a.name)}</b></td><td>${esc(a.protocol)}</td><td><code>${esc(a.endpoint || "—")}</code></td><td>${esc(a.mode)}</td><td><span class="stchip ${a.health && a.health.ok ? "ok" : "warn"}">${esc(a.health ? (a.health.ok ? "online" : a.health.error || "offline") : "—")}</span></td><td class="small">${esc((a.assets || []).join(", "))}</td></tr>`).join("") || `<tr><td colspan="6" class="muted">No adapters configured.</td></tr>`}</table></div>
        <div class="tiny muted">Mode <b>${esc(st.mode || "SIMULATED")}</b>${st.log_file ? ` · log <code>${esc(String(st.log_file).split(/[\\/]/).slice(-3).join("/"))}</code>` : ""} · ${esc(st.note || "")}</div></div>
      <div class="pcard"><h3>Schedules held by devices now</h3>${(st.active || []).length ? `<table class="ptable"><tr><th>Asset</th><th>Adapter</th><th>Kind</th></tr>${st.active.map(a => `<tr><td>${esc(a.asset_id)}</td><td>${esc(a.adapter)}</td><td>${esc(a.kind)}</td></tr>`).join("")}</table>` : `<div class="muted small">None: every device runs its own baseline schedule.</div>`}
        ${(st.failsafe_events || []).length ? `<h3 style="margin-top:12px">Fail-safe events</h3><table class="ptable"><tr><th>Adapter</th><th>Assets</th><th>Reason</th><th>Action</th></tr>${st.failsafe_events.slice().reverse().map(e => `<tr><td>${esc(e.adapter)} (${esc(e.protocol)})</td><td class="small">${esc((e.assets || []).join(", "))}</td><td class="small">${esc(e.reason)}</td><td class="small">${esc(e.action)}</td></tr>`).join("")}</table>` : ""}</div>
      <div class="pcard"><h3>Live protocol log <span class="tiny muted">(refreshes every 3 s)</span></h3><div class="scroll plog"><table class="ptable"><tr><th>Time</th><th>Adapter</th><th>Direction</th><th>Message</th><th>Result</th></tr>
        ${(d.log || []).map(l => `<tr><td class="tiny">${esc(l.ts)}</td><td>${esc(l.adapter)}</td><td>${esc(l.direction || l.op || "")}</td><td class="tiny"><code>${esc(typeof l.message === "string" ? l.message : JSON.stringify(l.message || l.request || {}))}</code></td><td class="tiny">${esc(l.result || l.status || "")}</td></tr>`).join("") || `<tr><td colspan="5" class="muted">No messages yet: dispatch actions from Approvals.</td></tr>`}</table></div></div>
      <div class="pcard"><h3>Commands</h3>${cmdTable(d.commands)}</div>`;
    return true;
  };
  await draw();
  const loop = async () => { await new Promise(r => setTimeout(r, 3000)); try { if (await draw()) loop(); } catch(e){ /* page left */ } };
  loop();
}

/* a refusal (another customer's mall, admin on a control route) keeps the persona switch on screen */
const guarded = (title, fn) => async (body, acc, site, sid, ...rest) => {
  const pk = picked();
  if (pk && pk !== sid) { sid = pk; site = Object.assign({}, site, {site_id:pk, name:NAMES[pk]}); }
  curSid = isRP(sid) ? sid : "";
  try { await fn(body, acc, site, sid, ...rest); }
  catch(e){
    const ps = persona();
    body.innerHTML = `${head(title, "", [])}<div class="note bad"><b>Refused:</b> ${esc(e.message)}${ps ? ` <span class="muted">(viewing as <b>${esc(ps.user)}</b>, role ${esc(ps.role)}; WP9: a customer reaches only its own site; admin never reads a household)</span>` : ""}</div>`;
  }
};
P.reg("biz", "billcheck", guarded("Bill check", billView));
P.reg("biz", "tomorrow", guarded("Tomorrow's plan", tomorrowView));
P.reg("biz", "approvals", guarded("Approvals", approvalsView));
P.reg("biz", "backtest", guarded("Savings (12-month backtest)", backtestView));
P.reg("biz", "impact", guarded("Grid impact", impactView));
P.reg("biz", "provenance", guarded("Real vs simulated", provView));
P.reg("biz", "devices", guarded("Devices", devicesView));

/* ------------------------------------------------------------------ Future modules: Home, DISCOM and SLDC kept, moved here
   Same pattern as "Planning & analysis": a toggle that shows the kept area buttons inline. Nothing is deleted. */
const FUT = ["home", "ops", "sldc"];
let futOpen = false;
function decorate(){
  const box = $("#areas"); if (!box) return;
  if (!$('[data-area="biz"]', box)){
    const st = $('[data-area="start"]', box) || $("button[data-area]", box);
    st.insertAdjacentHTML("afterend", `<button data-area="biz" class="bizbtn">SuryaSetu Business</button>`);
    $('[data-area="biz"]', box).onclick = () => SS.go("biz", "overview");
  }
  $('[data-area="biz"]', box).classList.toggle("on", SS.state.area === "biz");
  if (!$("#futBtn", box)){
    const anchor = $('[data-area="integ"]', box) || $('[data-area="ev"]', box);
    anchor.insertAdjacentHTML("beforebegin", `<button class="more" id="futBtn" type="button" title="Kept from the platform demonstrator; not part of the hackathon real-proof evidence">Future modules ▾</button><button data-area="home" class="fut">SuryaSetu Home</button>`);
    const fb = $("#futBtn", box);
    fb.after($('[data-area="home"]', box)); $('[data-area="home"]', box).after($('[data-area="ops"]', box)); $('[data-area="ops"]', box).after($('[data-area="sldc"]', box));
    $('[data-area="home"]', box).onclick = () => SS.go("home", "today");
    fb.onclick = () => { futOpen = !futOpen; decorate(); };
  }
  const fut = FUT.includes(SS.state.area), open = futOpen || fut;
  FUT.forEach(a => { const b = $(`[data-area="${a}"]`, box); if (b){ b.hidden = !open; b.classList.add("fut"); b.classList.toggle("on", SS.state.area === a); } });
  $("#futBtn", box).textContent = open ? "Future modules ▴" : "Future modules ▾";
  document.body.classList.toggle("future-module", fut);
  const fb = $("#futBanner");
  if (fut && !fb){
    const host = $(".pbody") || document.querySelector("main");
    if (host) host.insertAdjacentHTML("afterbegin", `<div id="futBanner" class="futbanner">${ic("shield")} Future module — kept from the platform demonstrator, not part of the hackathon real-proof build. <a href="#biz/overview">Back to SuryaSetu Business</a></div>`);
  }
  if (!fut && fb) fb.remove();
}
const r1 = SS.route; SS.route = () => { r1(); try { decorate(); } catch(e){ console.error(e); } };
document.body.classList.add("hackathon");
})();
