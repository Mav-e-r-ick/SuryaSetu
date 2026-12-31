/* SuryaSetu Grid — the transformer-level screens (plugged in by one <script> tag in index.html).
   One header button "SuryaSetu Grid" is added beside SuryaSetu Business; Business and the Operations & SLDC toggle are
   left as they are. Every number comes from /api/deck/* (outputs/deck runs) and carries its evidence label:
   REAL_PUBLIC, SYNTHETIC, SIMULATED_EXECUTION, ASSUMED. Figures are per transformer and per pilot cluster only. */
"use strict";
(() => {
const $ = SS.$, $$ = SS.$$, esc = SS.esc;
const AREA = "deck";
const NAV = [["overview", "Overview"], ["console", "DISCOM console"], ["lineman", "Lineman work orders"], ["case", "DISCOM business case"],
  ["transformer", "Transformer year"], ["network", "Neighbourhood · battery · backfeed"], ["ev", "EV coordinator"],
  ["standards", "Standards & edge"]];
/* s300.js rebuilds SS.NAV from its two tables when the network changes: register in both, as product.js does */
SS.NAV[AREA] = NAV;
const U0 = SS.S3 && SS.S3.ui;
if (U0 && U0.NAV300) U0.NAV300[AREA] = NAV;
if (U0 && U0.LEG && U0.LEG.nav) U0.LEG.nav[AREA] = NAV;

/* ---------------- personas (demo users, platform/security.py roles) ---------------- */
const PKEY = "ssDeckPersona";
const PERS = [["", "Not signed in (open views)"], ["discom4417", "discom4417 · DISCOM engineer"], ["lineman4417", "lineman4417 · field crew"]];
const persona = () => { try { return JSON.parse(sessionStorage.getItem(PKEY) || "null"); } catch(e){ return null; } };
const api = (p, opt = {}) => { const ps = persona(); const h = Object.assign({"Content-Type":"application/json"}, opt.headers || {}); if (ps && ps.token) h.Authorization = `Bearer ${ps.token}`; return SS.api(`/api/deck${p}`, Object.assign({}, opt, {headers:h})); };
const post = (p, b) => api(p, {method:"POST", body:JSON.stringify(b || {})});
document.addEventListener("change", async ev => {
  if (!ev.target || ev.target.id !== "deckWho") return;
  const u = ev.target.value;
  if (!u) sessionStorage.removeItem(PKEY);
  else { const r = await SS.api("/api/deck/login", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({username:u})}); sessionStorage.setItem(PKEY, JSON.stringify({user:u, token:r.token, role:r.user.role})); }
  SS.render();
});
const whoBox = need => { const ps = persona(); return `<label class="who" title="${esc(need || "Demo personas; a household sees only its own home")}">Viewing as <select id="deckWho" aria-label="Viewing as">${PERS.map(([u, t]) => `<option value="${u}" ${(ps ? ps.user : "") === u ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></label>`; };

/* ---------------- formatting & labels ---------------- */
const LABC = {REAL_PUBLIC:"real", REAL:"real", SYNTHETIC:"syn", SIMULATED_EXECUTION:"sim", SIMULATED:"sim", ASSUMED:"ass"};
const lab = l => { const s = String(l || "ASSUMED"); const k = s.startsWith("ASSUMED") ? "ASSUMED" : s.includes("SIMULATED") ? "SIMULATED_EXECUTION" : s.includes("SYNTHETIC") ? "SYNTHETIC" : s.startsWith("REAL") ? "REAL_PUBLIC" : "ASSUMED"; return `<span class="lab ${LABC[k]}" title="${esc(s)}">${esc(k)}</span>`; };  // mixed labels show the most cautious class
const n = (v, d = 0) => v === null || v === undefined || v === "" || Number.isNaN(+v) ? "—" : `${+v < 0 ? "−" : ""}${Math.abs(+v).toLocaleString("en-IN", {maximumFractionDigits:d, minimumFractionDigits:d})}`;
const rs = (v, d = 0) => v === null || v === undefined ? "—" : `${v < 0 ? "−" : ""}₹${Math.abs(v).toLocaleString("en-IN", {maximumFractionDigits:d, minimumFractionDigits:d})}`;
const run = id => id ? `<span class="runid">run <code>${esc(id)}</code></span>` : "";
const head = (t, sub, labels, need) => `<div class="ptitle"><div><h1>${esc(t)}</h1><p class="muted">${sub || ""}</p></div><div class="labs">${whoBox(need)} ${(labels || []).map(lab).join(" ")}</div></div>`;
const banner = `<div class="note" style="margin-bottom:10px"><b>REAL METERS · SYNTHETIC DEVICES · SIMULATED EXECUTION.</b> These are the prototype's results; a real deployment will give different numbers. Nothing here controls equipment. Results are per transformer and per pilot cluster; shifted energy is not saved energy; a purchase-cost reduction is not DISCOM profit; network checks are active-power screens, not AC power flow.</div>`;
const kpi = (l, v, note, label) => `<div class="kpi"><div class="l">${esc(l)} ${label ? lab(label) : ""}</div><div class="v">${v}</div>${note ? `<div class="n">${note}</div>` : ""}</div>`;
const kpis = xs => `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin:10px 0">${xs.join("")}</div>`;
const tbl = (rows, cols) => `<div style="overflow:auto"><table class="ptable"><thead><tr>${cols.map(c => `<th>${esc(c[0])}</th>`).join("")}</tr></thead><tbody>${rows.map(r => `<tr>${cols.map(c => `<td>${c[1](r)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
const card = (t, body, label) => `<div class="card" style="background:var(--panel,#fff);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin:10px 0"><h3 style="margin:0 0 6px;font-size:15px">${esc(t)} ${label ? lab(label) : ""}</h3>${body}</div>`;
const wait = el => { el.innerHTML = `<div class="pempty"><span class="spinner"></span><p>Loading…</p></div>`; };
const refuse = (el, t, e, need) => { el.innerHTML = `${head(t, "", [], need)}<div class="note bad"><b>Not shown:</b> ${esc(e.message)}. ${need ? esc(need) : ""}</div>`; };
const hhmm = b => `${String(Math.floor(b / 4)).padStart(2, "0")}:${String((b % 4) * 15).padStart(2, "0")}`;

/* ---------------- a small SVG line chart (one axis; legend + hover title) ---------------- */
const COL = ["#2E7DB7", "#E58A2B", "#126B4F", "#8067B2"];
const chart = (sets, {unit = "kW", ref = null, refLabel = "", h = 220, xlab = i => hhmm(i)} = {}) => {
  const W = 760, H = h, L = 46, B = 24, T = 10, R = 10, len = Math.max(...sets.map(s => s.data.length));
  const ys = sets.flatMap(s => s.data).concat(ref !== null ? [ref] : []).filter(v => v !== null && Number.isFinite(v));
  const lo = Math.min(0, ...ys), hi = Math.max(...ys) * 1.08 || 1;
  const x = i => L + (W - L - R) * i / Math.max(len - 1, 1), y = v => T + (H - T - B) * (1 - (v - lo) / (hi - lo));
  const ticks = [0, .25, .5, .75, 1].map(f => lo + (hi - lo) * f);
  const step = Math.max(1, Math.round(len / 8));
  const paths = sets.map((s, k) => `<path d="${s.data.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("")}" fill="none" stroke="${s.color || COL[k]}" stroke-width="2" ${s.dash ? 'stroke-dasharray="5 4"' : ""}><title>${esc(s.name)}</title></path>`).join("");
  const hov = Array.from({length:len}, (_, i) => `<rect x="${x(i) - (W - L - R) / len / 2}" y="${T}" width="${(W - L - R) / len}" height="${H - T - B}" fill="transparent"><title>${esc(xlab(i))}\n${sets.map(s => `${s.name}: ${n(s.data[i], 1)} ${unit}`).join("\n")}</title></rect>`).join("");
  return `<svg viewBox="0 0 ${W} ${H}" style="width:100%;max-width:${W}px;height:auto" role="img" aria-label="${esc(sets.map(s => s.name).join(", "))}">
    ${ticks.map(t => `<line x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}" stroke="#E2E8E4"/><text x="${L - 6}" y="${y(t) + 4}" font-size="10" text-anchor="end" fill="#68746F">${n(t)}</text>`).join("")}
    ${Array.from({length:len}, (_, i) => i % step ? "" : `<text x="${x(i)}" y="${H - 6}" font-size="10" text-anchor="middle" fill="#68746F">${esc(xlab(i))}</text>`).join("")}
    ${ref !== null ? `<line x1="${L}" x2="${W - R}" y1="${y(ref)}" y2="${y(ref)}" stroke="#BE3E3E" stroke-dasharray="3 3"/><text x="${W - R}" y="${y(ref) - 4}" font-size="10" text-anchor="end" fill="#BE3E3E">${esc(refLabel)}</text>` : ""}
    ${paths}${hov}</svg>
    <div class="muted" style="font-size:12px;display:flex;gap:14px;flex-wrap:wrap">${sets.map((s, k) => `<span><span style="display:inline-block;width:14px;height:3px;background:${s.color || COL[k]};vertical-align:middle"></span> ${esc(s.name)}</span>`).join("")} <span>${esc(unit)}</span></div>`;
};
/* heat-map: one row per transformer / bank, 24 hourly cells; one hue light→dark by loading, text in each cell */
const heatCell = v => { const f = Math.max(0, Math.min(1, (v || 0) / 100)); const bg = `hsl(28, 85%, ${96 - 50 * f}%)`; return `<td title="${n(v, 1)} % of rating" style="background:${bg};color:${f > .7 ? "#fff" : "#172B26"};text-align:center;font-size:10.5px;padding:3px 2px;border:2px solid #fff">${n(v)}</td>`; };
const heatmap = rows => `<div style="overflow:auto"><table style="border-collapse:collapse;font-size:12px"><thead><tr><th style="text-align:left">Transformer / bank</th><th>Firm kVA</th>${Array.from({length:24}, (_, h) => `<th style="font-size:10px;font-weight:500">${h}</th>`).join("")}<th>Reverse kW max</th></tr></thead><tbody>
  ${rows.map(r => `<tr><td style="white-space:nowrap"><b>${esc(r.node)}</b> <span class="muted">${esc(r.kind)}</span></td><td>${n(r.firm_kva)}</td>${r.loading_pct.map(heatCell).join("")}<td>${Math.max(...(r.reverse_kw || [0])) > 0 ? `<b class="warn">${n(Math.max(...r.reverse_kw), 1)}</b>` : "0"}</td></tr>`).join("")}</tbody></table></div>
  <p class="muted" style="font-size:12px">Cells: % of firm rating, hourly maximum. Reverse kW: rooftop export back through the bank (A5 screening only).</p>`;

/* ---------------- pages ---------------- */
async function overview(el){
  const s = await api("/status"), a1 = s.runs.a1 ? await api("/run/a1") : null;
  const a3 = s.runs.a3 ? await api("/run/a3") : null, ev30 = a3 ? a3.shares.find(x => x.share_pct === 30) : null;
    const NAMES = {a1:"Transformer year with M&V", a2:"Neighbourhood coordinator", a3:"EV coordinator over OCPP 1.6J", a4:"Shared battery", a5:"LT backfeed screen",
    c1:"DLMS/COSEM → MDMS", c2:"OpenADR 2.0b end to end", c4:"Edge gateway, cloud cut", d1:"Household (Meena)"};
  const rows = Object.entries(s.runs).filter(([k]) => k in NAMES).map(([k, v]) => ({k, v}));
  el.innerHTML = `${head("SuryaSetu Grid", "Transformer-level flexibility for the DISCOM: what the prototype shows on one transformer, its neighbourhood and its homes", [])}${banner}
    ${a1 ? kpis([kpi("Hours above 80 % of rating", `${n(a1.loading.hours_above_80_usual, 1)} → ${n(a1.loading.hours_above_80_managed, 1)}`, "DT #4417, 2020 replay", a1.loading.label),
      kpi("Transformer loss of life", `${n(a1.ageing.loss_of_life_usual_h)} → ${n(a1.ageing.loss_of_life_managed_h)} h`, "IEC 60076-7 model", "SIMULATED_EXECUTION"),
      kpi("Evening peak, event-day mean", `${n(a1.peak.event_day_mean_evening_peak_usual_kw)} → ${n(a1.peak.event_day_mean_evening_peak_managed_kw)} kW`, `${a1.events.committed} days committed day-ahead`, a1.peak.label),
      kpi("EV hosting, 30 % EVs", ev30 ? `${n(ev30.year_peak_unc_kw)} → ${n(ev30.year_peak_coord_kw)} kW` : "—", "same transformer, never above its rating, no upgrade", "SIMULATED_EXECUTION")]) : ""}
    ${card("Runs", tbl(rows, [["Module", r => esc(NAMES[r.k] || r.k)], ["Run", r => r.v ? run(r.v.run_id) : `<span class="bad">not run</span>`], ["Generated", r => esc(r.v ? r.v.generated || "" : "")]]))}
    <p class="muted">Assumptions: <code>${esc(s.register)}</code>. ${esc(s.rule)}.</p>`;
}

async function consoleView(el){
  const c = await api("/discom/console");
  const p = c.plan, v = c.verified, st = c.settlement, al = c.alert;
  el.innerHTML = `${head("DISCOM console · DT #4417", `${esc(p.date)} · heat-map → alert → plan → simulated dispatch → measured result → settlement`, [al.label], "Needs the DISCOM persona (discom4417)")}${banner}
    <div class="note ${al.committed ? "warn" : ""}" style="font-size:15px"><b>${esc(al.text)}</b> ${lab(al.label)}</div>
    ${card("1 · Heat-map: DT #4417 forecast and the Surya300 banks", heatmap(c.heatmap.rows) + `<p class="muted" style="font-size:12px">Banks: package day ${esc(c.heatmap.package_day)}. ${esc(c.heatmap.label)}</p>`, "SYNTHETIC")}
    ${card("2 · Plan for the day", chart([{name:"Usual (no SuryaSetu)", data:p.usual_kw}, {name:"Day-ahead forecast", data:p.forecast_kw, dash:true}, {name:"Plan with SuryaSetu", data:p.plan_kw}], {ref:p.rating_kw, refLabel:`rating ${n(p.rating_kw)} kW`}) +
      `<p>Evening peak ${n(p.usual_peak_kw)} kW → ${n(p.plan_peak_kw)} kW.</p>`, p.label)}
    ${card("3 · Simulated dispatch", `<p>OpenADR 2.0b VTN (local, ${esc(c.dispatch.openadr.vtn)}) ${run(c.dispatch.openadr.run_id)}</p>` +
      tbl(c.dispatch.openadr.events, [["VEN", r => esc(r.ven)], ["Day", r => esc(r.day)], ["Response", r => esc(r.opt)], ["Telemetry", r => `${r.telemetry_received}/${r.intervals}`], ["Planned kWh", r => n(r.planned_kwh, 1)], ["Reported kWh", r => n(r.reported_kwh, 1)]]) +
      `<p>OCPP 1.6J charging profiles (A3 simulator):</p>` + tbl(c.dispatch.ocpp, [["EV share", r => `${r.share_pct} %`], ["Charge points", r => r.charge_points], ["Accepted", r => r.accepted], ["Failed", r => r.failed], ["Day", r => esc(r.date)]]), "SIMULATED_EXECUTION")}
    ${card("4 · Measured result (M&V)", `<p>Evening energy reduction by placebo-calibrated regression on ${esc(v.day)}: P10 ${n(v.p10_kwh, 1)}, P50 ${n(v.p50_kwh, 1)}, P90 ${n(v.p90_kwh, 1)} kWh,
      against ${n(v.simulated_true_kwh, 1)} kWh simulated. <b class="${v.verified ? "ok" : "bad"}">${v.verified ? "The range is above zero." : "Not verified: the range does not stay above zero."}</b></p><p class="muted" style="font-size:12px">${esc(v.method)}</p>`, v.label)}
    ${card("5 · Settlement with no-loss credits (2020, pseudonymous homes)", kpis([kpi("Bills, usual", rs(st.bill_usual_inr), `${st.homes} homes`), kpi("Bills with SuryaSetu", rs(st.bill_suryasetu_inr)), kpi("No-loss credits", rs(st.credits_inr), `${st.homes_credited} homes credited`),
      kpi("Purchase reduction", rs(st.simulated_purchase_reduction), `M&V P10 ${rs(st.verified_purchase_reduction.p10)} · P90 ${rs(st.verified_purchase_reduction.p90)}`)]) +
      tbl(st.lines.slice(0, 12), [["Home", r => esc(r.home)], ["Usual", r => rs(r.usual, 2)], ["SuryaSetu", r => rs(r.suryasetu, 2)], ["Credit", r => rs(r.credit, 2)], ["Final", r => rs(r.final, 2)]]) +
      `<p class="muted" style="font-size:12px">First 12 of ${st.lines.length} homes. ${esc(st.note)}</p>`, st.label)}`;
}

async function linemanView(el){
  const w = await api("/discom/workorders");
  const pr = {high:"p1", medium:"p2", low:"p3", info:"p4"};
  el.innerHTML = `${head("Lineman work orders", `${esc(w.transformer)} · ${esc(w.date)}`, [w.label], "Needs a DISCOM persona (lineman4417 or discom4417)")}
    ${kpis(Object.entries(w.counts).map(([k, v]) => kpi(k, n(v))))}
    <div class="wo" style="display:grid;gap:8px">${w.work_orders.map(o => `<div class="card ${pr[o.priority] || "p4"}"><b>${esc(o.kind)}</b> · ${esc(o.asset)} <span class="muted">due ${esc(o.due)} · ${esc(o.priority)}</span><div>${esc(o.text)}</div><div class="muted" style="font-size:11.5px">${esc(o.id)} · source ${run(o.source)}</div></div>`).join("")}</div>`;
}

async function caseView(el){
  const b = await api("/discom/business-case");
  const sp = b.purchase_spread, s3 = b.surya300_base_case;
  el.innerHTML = `${head("DISCOM business case · one transformer, one year", esc(b.per), [b.label], "Needs the DISCOM persona (discom4417)")}${banner}
    ${card("Values a DISCOM could book (ASSUMED, with a range)", tbl(b.items, [["Item", r => esc(r.item)], ["Low", r => rs(r.value_inr.low)], ["Central", r => rs(r.value_inr.central)], ["High", r => rs(r.value_inr.high)], ["Unit", r => esc(r.unit)],
      ["Counts now?", r => r.claimable === false ? `<span class="bad">only if verified</span>` : "yes"], ["Label", r => lab(r.label)], ["Detail", r => `<span style="font-size:12px">${esc(r.detail || "")}${r.existing_rule ? `<br><span class="muted">${esc(r.existing_rule.text)}</span>` : ""}</span>`]]))}
    ${kpis([kpi("Recurring, claimable now (central)", rs(b.recurring_assumed_value_inr.central), `low ${rs(b.recurring_assumed_value_inr.low)} · high ${rs(b.recurring_assumed_value_inr.high)}`, "ASSUMED"),
      kpi("Recurring if the M&V verified (central)", rs(b.recurring_if_verified_inr.central), "not the case in A1", "ASSUMED"),
      kpi("Purchase spread, simulated", rs(sp.simulated_inr), `DISCOM keeps ${rs(sp.discom_net_simulated_inr)} after ToD and credits; M&V P50 ${rs(sp.verified_inr.p50)}`, sp.label),
      kpi("Hardware for this transformer", rs(b.kit.capex_inr), `data gateway only; ${rs(b.kit.bought_capex_inr)} if smart plugs are bought · ${rs(b.kit.incentives_inr_yr)}/yr enrolment incentives`, "ASSUMED")])}
    ${b.kit.cases ? card("Software plus a data gateway: two cases for the devices in the homes", tbl(b.kit.cases, [["Enrolled", r => esc(r.kit)], ["Case", r => esc(r.case)], ["Devices", r => esc(r.devices)],
      ["One-off", r => rs(r.capex_inr)], ["Incentives a year", r => rs(r.incentives_inr_yr)], ["DISCOM net a year before fee", r => r.net_before_fee_inr_yr == null ? "—" : rs(r.net_before_fee_inr_yr)],
      ["Payback", r => r.payback_months == null ? "does not pay back" : `${r.payback_months.toFixed(1)} months`]]) + `<p class="muted">${esc(b.kit.note)}</p>`, "ASSUMED kit prices · SIMULATED saving") : ""}
    ${card(`Beside it: the Surya300 base case (${s3.days} days)`, `<p><b>DISCOM net ${rs(s3.discom_net_inr)}</b> ${run(s3.run_id)}</p>` + tbl(s3.bridge, [["Bridge item", r => esc(r.item)], ["₹", r => rs(r.inr)]]) + `<p class="muted">${esc(s3.note)}</p>`, s3.label)}
    <p class="muted">${esc(sp.note)}</p>`;
}

async function transformerView(el){
  const a = await api("/run/a1"), d = await api("/a1/day");
  const pl = a.mv.placebo, vv = a.purchase.verified_inr, e = a.energy;
  el.innerHTML = `${head("Transformer year · DT #4417 (2020 replay)", `${a.transformer.homes} homes on ${n(a.transformer.rating_kva)} kVA · ${esc(a.events.rule)}`, Object.values(a.labels))}${run(a.run_id)}${banner}
    ${kpis([kpi("Event days committed", n(a.events.committed), `${a.events.hit} of ${a.events.reached_80} days ≥ 80 % caught · ${a.events.missed} missed · ${a.events.false_alarms} false alarms`, "ASSUMED"),
      kpi("Max loading", `${n(a.loading.max_loading_usual_pct, 1)} → ${n(a.loading.max_loading_managed_pct, 1)} %`, `hours > 100 %: ${n(a.loading.hours_above_100_usual, 2)} → ${n(a.loading.hours_above_100_managed, 2)}`, "SIMULATED_EXECUTION"),
      kpi("Hot-spot max", `${n(a.ageing.hotspot_max_usual_c, 1)} → ${n(a.ageing.hotspot_max_managed_c, 1)} °C`, "", "SIMULATED_EXECUTION"),
      kpi("Placebo test", pl.passed ? "passed" : `<span class="bad">failed</span>`, `but biased: P50 ${rs(pl.scaled.purchase_cost_inr.p50)}; zero inside ${pl.months_with_zero_inside} of ${pl.months} months`, "ASSUMED")])}
    ${card(`Event day with the highest usual evening peak: ${esc(d.date)}`, chart([{name:"Usual", data:d.usual_kw}, {name:"Metered with SuryaSetu", data:d.metered_kw}], {ref:a.transformer.rating_kva * a.transformer.pf, refLabel:"rating (kW at pf 0.8)"}), "SIMULATED_EXECUTION")}
    ${card("Energy, kept apart", kpis([kpi("Evening removed", `${n(e.evening_removed_kwh)} kWh`), kpi("Daytime added", `${n(e.daytime_added_kwh)} kWh`), kpi("Net change", `${n(e.net_change_kwh, 1)} kWh`), kpi("Losses / drawn beyond stores", `${n(e.losses_kwh, 1)} kWh`), kpi("Device stores at year end", `${n(e.device_store_drift_kwh, 1)} kWh`, "negative = emptier")]) + `<p class="muted">${esc(e.note)}</p>`, e.label)}
    ${card("Purchase cost (IEX DAM, REAL_PUBLIC prices)", `<p>Simulated reduction <b>${rs(a.purchase.true_reduction_inr)}</b>. M&V estimate: P10 ${rs(vv.p10)}, P50 ${rs(vv.p50)}, P90 ${rs(vv.p90)}: <b class="bad">not verified</b>.
      DISCOM net after ToD revenue given up (${rs(a.discom_net_inr.tod_revenue_given_up)}) and credits (${rs(a.discom_net_inr.no_loss_credits)}): ${rs(a.discom_net_inr.net)} simulated.</p><p class="muted">${esc(a.purchase.note)}</p>`, a.purchase.label)}
    ${card("Month by month (unverified months are flagged and still counted)", tbl(a.monthly, [["Month", r => esc(r.month)], ["Event days", r => r.event_days], ["Evening peak kW", r => `${n(r.evening_peak_usual_kw)} → ${n(r.evening_peak_managed_kw)}`],
      ["Hours > 80 %", r => `${n(r.hours_above_80_usual, 1)} → ${n(r.hours_above_80_managed, 1)}`], ["Loss of life h", r => `${n(r.loss_of_life_usual_h, 1)} → ${n(r.loss_of_life_managed_h, 1)}`], ["Purchase ₹, simulated", r => rs(r.true_purchase_cost_reduction_inr)],
      ["M&V P10 / P50 / P90", r => r.event_days ? `${rs(r.mv_p10_inr)} / ${rs(r.mv_p50_inr)} / ${rs(r.mv_p90_inr)}` : "—"], ["Flags", r => r.flags ? `<span class="bad" style="font-size:12px">${esc(r.flags)}</span>` : ""]]), "SIMULATED_EXECUTION")}
    ${card("Households", kpis([kpi("Pay less", n(a.households.homes_better_off)), kpi("Would pay more before credit", n(a.households.homes_worse_before_credit)), kpi("Credited", n(a.households.homes_with_credit)), kpi("ToD revenue given up", rs(a.households.tod_revenue_given_up_inr))]), a.households.label)}`;
}

async function networkView(el){
  const [nb, bs, bf] = await Promise.all([api("/run/a2"), api("/run/a4"), api("/run/a5")]);
  const ne = nb.network_effect, m = bs.money, sb = bs.side_by_side;
  const nodes = ne.alone.map((r, i) => ({a:r, c:ne.coordinated[i]}));
  el.innerHTML = `${head("Neighbourhood · shared battery · LT backfeed", "Surya300 package: SITE-281…290 (malls), SITE-035 (home), SITE-300 (plant), 28 days", ["SYNTHETIC", "SIMULATED_EXECUTION"])}${banner}
    ${card("Each site alone vs all coordinated: network effect", `${run(nb.run_id)} <p>Limits hold in every block: alone <b>${nb.limits_hold_alone_every_block ? "yes" : "no"}</b>, coordinated <b>${nb.limits_hold_every_block ? "yes" : "no"}</b>. Days with a new bank peak: alone ${n(ne.days_new_peak_alone)}, coordinated ${n(ne.days_new_peak_coordinated)}.</p>` +
      tbl(nodes, [["Node", r => esc(r.a.node)], ["Firm kVA", r => n(r.a.firm_kva)], ["Max loading, usual", r => `${n(r.a.usual_max_loading_pct, 1)} %`], ["Alone", r => `${n(r.a.max_loading_pct, 1)} %`], ["Coordinated", r => `${n(r.c.max_loading_pct, 1)} %`],
        ["New-peak days alone → coord.", r => `${r.a.days_new_peak} → ${r.c.days_new_peak}`], ["Rebound kWh alone → coord.", r => `${n(r.a.rebound_kwh)} → ${n(r.c.rebound_kwh)}`]]), "SIMULATED_EXECUTION")}
    ${card("Bill effect, reported apart", tbl(nb.bill_effect, [["Site", r => esc(r.site_id)], ["Kind", r => esc(r.kind)], ["Saving alone", r => rs(r.alone_saving_inr)], ["Coordinated", r => rs(r.coordinated_saving_inr)], ["Days held back", r => r.days_held], ["Days no feasible plan", r => r.days_alone_infeasible], ["Bill effect of coordination", r => `<b class="${r.bill_effect_of_coordination_inr < 0 ? "bad" : ""}">${rs(r.bill_effect_of_coordination_inr)}</b>`]]) +
      `<p class="muted">Where uncoordinated sites would set new bank peaks: mostly at ${esc(Object.entries(nb.new_peak_hours.new_peak_hour).sort((x, y) => y[1] - x[1]).slice(0, 3).map(([h, c]) => `${h}:00 (${c})`).join(", "))}; usual peaks at ${esc(Object.entries(nb.new_peak_hours.usual_peak_hour).sort((x, y) => y[1] - x[1])[0][0])}:00.</p>`, "ASSUMED")}
    ${card("Optional shared battery, side by side with none", `${run(bs.run_id)}` + kpis([kpi("Nameplate", `${n(bs.total_nameplate_kwh)} kWh`), kpi("Sites held back", `${sb.sites_held_no_battery} → ${sb.sites_held_with_battery}`), kpi("Site savings, 28 days", `${rs(sb.saving_no_battery_inr)} → ${rs(sb.saving_with_battery_inr)}`), kpi("New peaks with battery", n(sb.new_peaks_with_battery))]) +
      tbl(Object.entries(m).map(([k, v]) => Object.assign({k}, v)), [["Capex case", r => esc(r.k)], ["₹/kWh", r => rs(r.capex_inr_per_kwh)], ["Capex", r => rs(r.capex_inr)], ["Restored saving/yr", r => rs(r.annual_restored_saving_inr)], ["O&M/yr", r => rs(r.annual_om_inr)], ["Degradation/yr", r => rs(r.annual_degradation_inr)], ["Net/yr", r => rs(r.annual_net_inr)], ["Payback", r => r.payback_years ? `${n(r.payback_years, 1)} y` : "never"], ["Within life?", r => r.pays_back_within_life ? "yes" : `<b class="bad">no</b>`]]), "ASSUMED")}
    ${card("LT radial backfeed and voltage: SCREENING ONLY", `${run(bf.run_id)} <p class="muted">${esc(bf.label)}</p>` + tbl(bf.flags, [["Bank", r => esc(r.bank)], ["Flag", r => esc(r.kind)], ["Severity", r => esc(r.severity)], ["Finding", r => esc(r.text)]]), "ASSUMED")}`;
}

async function evView(el){
  const a = await api("/run/a3");
  const sel = +(sessionStorage.getItem("ssDeckEv") || 15), o = await api(`/a3/ocpp?share=${sel}`);
  el.innerHTML = `${head("EV coordinator · DT #4417", "Synthetic EV sessions, one OCPP 1.6J charge point per vehicle, against the 2020 replay", ["SYNTHETIC", "SIMULATED_EXECUTION"])}${run(a.run_id)}${banner}
    ${card("Peak cut and missed charging by EV share (whole year)", tbl(a.shares, [["EV share", r => `${r.share_pct} %`], ["Vehicles", r => r.vehicles], ["Year peak, uncoordinated", r => `${n(r.year_peak_unc_kw)} kW`], ["Coordinated", r => `${n(r.year_peak_coord_kw)} kW`], ["Mean daily peak cut", r => `${n(r.mean_daily_peak_cut_kw, 1)} kW`],
      ["Hours > 100 %", r => `${n(r.hours100_unc, 2)} → ${n(r.hours100_coord, 2)}`], ["Loss of life", r => `${n(r.lol_unc_h)} → ${n(r.lol_coord_h)} h`], ["Sessions short", r => `${r.missed_sessions_unc} → <b class="${r.missed_sessions_coord ? "bad" : ""}">${r.missed_sessions_coord}</b>`], ["kWh short", r => `${n(r.missed_kwh_unc, 1)} → ${n(r.missed_kwh_coord, 1)}`]]) +
      `<p class="muted">Every short session is reported (misses.csv in the run folder); none is hidden.</p>`, "SIMULATED_EXECUTION")}
    ${card(`OCPP 1.6J on ${esc(o.date)}: ${o.share_pct} % EVs`, `<p><label>EV share <select id="deckEvShare">${[5, 15, 30].map(s => `<option ${s === sel ? "selected" : ""}>${s}</option>`).join("")}</select> %</label>
      ${o.accepted}/${o.charge_points} charging profiles accepted · ${o.messages} messages · ${o.short_sessions} sessions short at read-back</p>` +
      chart([{name:"Uncoordinated", data:o.series.unc}, {name:"Read back from the charge points (coordinated)", data:o.series.readback}, {name:"Homes without EVs", data:o.series.base, dash:true}], {ref:200, refLabel:"rating 200 kW"}), "SIMULATED_EXECUTION")}`;
  const s = $("#deckEvShare", el); if (s) s.onchange = () => { sessionStorage.setItem("ssDeckEv", s.value); SS.render(); };
}

async function standardsView(el){
  const [c1, c2, c4, rl] = await Promise.all([api("/run/c1"), api("/run/c2"), api("/run/c4"), api("/relay")]);
  const sb = c4.side_by_side;
  el.innerHTML = `${head("Standards & edge", "Local simulators only: no head-end, no VTN service, no broker and no hardware were contacted", ["SIMULATED_EXECUTION"])}${banner}
    ${card("DLMS/COSEM meter simulator → MDMS ingest", `${run(c1.run_id)} <p>OBIS load profile <code>${esc(c1.obis.profile)}</code>; ${c1.meters_of_84_reporting} of 84 CEEW meters report in the week.</p>` +
      kpis(Object.entries(c1.status).map(([k, v]) => kpi(k, n(v), "meter-days"))) +
      `<p>Fleet-wide outages (all meters at zero): ${c1.fleet_outage_days.map(d => esc(d.date)).join(", ") || "none"}. Reconciliation on received blocks: max difference ${n(c1.reconciliation.max_block_diff_wh * 1000, 3)} mWh; ${n(c1.reconciliation.kwh_lost_in_transit, 2)} kWh lost in transit.</p>`, "REAL_PUBLIC")}
    ${card("OpenADR 2.0b, VTN → VENs → reports, locally", `${run(c2.run_id)} <p>${n(c2.messages)} messages on ${esc(c2.vtn)}.</p>` + tbl(c2.events, [["VEN", r => esc(r.ven)], ["Response", r => esc(r.opt)], ["Telemetry", r => `${r.telemetry_received}/${r.intervals}`], ["Planned kWh", r => n(r.planned_kwh, 1)], ["Reported kWh", r => n(r.reported_kwh, 1)], ["M&V attached", r => r.mv ? `P50 ${n(r.mv.p50_kwh, 1)} kWh, ${r.mv.verified ? "range above zero" : "<b class='bad'>not verified</b>"}` : "—"]]), "SIMULATED_EXECUTION")}
    ${card("DER-group API", `<p>OpenAPI: <a href="/api/deck/der/openapi.json" target="_blank">/api/deck/der/openapi.json</a> · sample ADMS/DERMS client: <code>py -3 -m suryasetu.deck.derms_client</code> (DISCOM persona).</p><p class="muted">Schneider Electric product names indicate integration targets for deployment; no partnership is implied.</p>`, "SIMULATED_EXECUTION")}
    ${card(`Edge gateway: cloud cut on ${sb.event_days} event days`, `${run(c4.run_id)}` + tbl([["Evening peak, mean kW", "evening_peak_mean_kw", 0], ["Evening peak, max kW", "evening_peak_max_kw", 0], ["Hours above 80 %", "hours_above_80", 1], ["Loss of life h", "loss_of_life_h", 1], ["Purchase cost ₹", "purchase_cost_inr", 0]], [["", r => esc(r[0])], ["Usual", r => n(sb[r[1]].usual, r[2])], ["Cloud", r => n(sb[r[1]].cloud, r[2])], ["No cloud (local rules)", r => n(sb[r[1]].no_cloud, r[2])]]) +
      `<p>Gateway goes offline ${n(c4.gateway.offline_after_s / 60)} min after the last heartbeat. Without the cloud: ${n(sb.unmet_ev_kwh_no_cloud)} kWh of EV charging short; days with the no-cloud evening peak above usual: ${sb.days_no_cloud_peak_above_usual}. Worst day ${esc(sb.worst_day.date)}: ${n(sb.worst_day.no_cloud)} kW no cloud vs ${n(sb.worst_day.cloud)} kW cloud.</p>`, "SIMULATED_EXECUTION")}
    ${card("MQTT relay simulator (firmware/relay_esp32 topics)", `<p>${esc(rl.label)} · ${rl.messages} messages · ${n(rl.energy_kwh, 2)} kWh switched. First time in each mode: ${Object.entries(rl.first_time_in_mode).map(([k, v]) => `<b>${esc(k)}</b> ${esc(v)}`).join(" · ")}.</p>
      <p class="muted">Topics: ${rl.topics.map(t => `<code>${esc(t)}</code>`).join(" ")}. Firmware for an ESP32 relay is in firmware/relay_esp32.</p>`, "SIMULATED_EXECUTION")}`;
}

function evCards(v){
  if (!v) return "";
  const m = v.money, x = v.example;
  return `${kpis([kpi("Meena earns, with her e-car", `${rs(m.per_day_inr, 0)} a day`, `${rs(m.per_month_inr, 0)} a month · ${rs(m.year_inr, 0)} a year`, v.labels.money),
      kpi("Flexibility payment", `${rs(m.payment_year_inr, 0)} a year`, `${n(m.moved_out_of_peak_kwh_day, 1)} kWh a day moved out of 17:00–22:00, ₹3 × 80 %`, "SIMULATED_EXECUTION"),
      kpi("Lower ToD bill", `${rs(m.bill_saving_year_inr + m.credit_year_inr, 0)} a year`, `car charged after the evening peak · AC and pump ${rs(m.ac_pump_year_inr, 0)}`, "SIMULATED_EXECUTION"),
      kpi("Charge delivered by departure", `${n(100 * v.delivery.delivered_kwh / Math.max(v.delivery.need_kwh, 1e-9), 1)} %`, `of the energy she asked for, by the time she leaves (${v.delivery.short_days} short days)`, "SIMULATED_EXECUTION")])}
    ${card(`Her e-car on ${esc(x.date)}: plugged in ${esc(v.car.plug_in)}, leaves ${esc(v.car.leaves)} · that day ${rs(x.money.total_inr, 0)}`,
      chart([{name:"Charging as usual", data:x.usual_kw}, {name:"Charging with SuryaSetu", data:x.suryasetu_kw}]) + `<p class="muted">run ${esc(v.run_id)} · ${esc(v.money.note)} · ${esc(v.labels.car)}</p>`, "SIMULATED_EXECUTION")}`;
}
async function householdView(el, A){
  const {api, post} = A || {api:hapi, post:hpost};
  let h;
  try { h = await api("/household"); } catch(e){ refuse(el, "Household (Meena)", e, "Sign in as meena4417: a household sees only its own home; DISCOM and admin are refused."); return; }
  const m = h.money, d = h.day, ov = h.override_effect;
  el.innerHTML = `${head("Meena's home · DT #4417", `Real CEEW meter ${esc(h.meter)} (${esc(h.city)}) with synthetic devices`, ["REAL_PUBLIC", "SYNTHETIC", "SIMULATED_EXECUTION"], "Own home only")}${run(h.run_id)}
    ${evCards(h.ev)}
    ${h.ev ? `<h3 style="margin:14px 0 4px;font-size:15px">AC and pump on their own</h3>` : ""}
    ${kpis([kpi("Average per month, 2020", rs(m.per_month_inr, 2), esc(m.note), m.label), kpi("Year bill", `${rs(m.year_usual_inr, 2)} → ${rs(m.year_after_credit_inr, 2)}`, `no-loss credit ${rs(m.no_loss_credit_inr, 2)}`, m.label),
      kpi(`Event day ${d.date}`, `${rs(d.bill_usual_inr, 2)} → ${rs(d.bill_suryasetu_inr, 2)}`, "that day's bill", "SIMULATED_EXECUTION")])}
    ${card("Comfort rules", `<ul>${h.rules.map(r => `<li>${esc(r.en)} <span class="muted">· ${esc(r.hi)}</span></li>`).join("")}</ul>`, "ASSUMED")}
    ${card(`Plan for ${esc(d.date)}`, chart([{name:"Home, usual", data:d.home_usual_kw}, {name:"Home with SuryaSetu", data:d.home_suryasetu_kw}]), "SIMULATED_EXECUTION")}
    ${card("One-tap override", `<p><button class="pbtn" id="deckOverride">Run my ${esc(ov.kind || "device")} now (${ov.minutes} min)</button> <span id="deckOvOut" class="muted"></span></p>
      <p class="muted">Precomputed for ${esc(d.date)} (22:15–22:45): her day bill changes by ${rs(ov.bill_change_inr, 2)}, the transformer's evening peak by ${n(ov.dt_peak_change_kw, 1)} kW.</p>`, ov.label)}
    ${card("Consent", tbl(Object.entries(h.consent).map(([k, v]) => Object.assign({k}, v)), [["Scope", r => `<code>${esc(r.k)}</code>`], ["What it allows", r => esc(r.text)], ["Granted", r => `<input type="checkbox" data-scope="${esc(r.k)}" ${r.granted ? "checked" : ""}>`]]), "ASSUMED")}
    ${card("WhatsApp / IVR (simulated: nothing is sent)", `<p><select id="deckCh"><option value="whatsapp">WhatsApp</option><option value="ivr">IVR</option></select> <select id="deckLang"><option value="hi">हिन्दी</option><option value="en">English</option></select>
      ${["1", "2", "3"].map(k => `<button class="pbtn" data-key="${k}">${k}</button>`).join(" ")} <span class="muted">1 = run now · 2 = keep plan · 3 = pause today</span></p><div id="deckChat" style="font-size:13px"></div>`, "SIMULATED_EXECUTION")}`;
  $("#deckOverride", el).onclick = async () => { const r = await post("/household/override", {minutes:ov.minutes}); $("#deckOvOut", el).textContent = `${r.label}. Recorded in the audit log.`; };
  $$("input[data-scope]", el).forEach(c => c.onchange = async () => { await post("/household/consent", {scope:c.dataset.scope, granted:c.checked}); });
  $$("button[data-key]", el).forEach(b => b.onclick = async () => {
    const r = await post("/chat/send", {channel:$("#deckCh", el).value, lang:$("#deckLang", el).value, text:b.dataset.key});
    $("#deckChat", el).insertAdjacentHTML("beforeend", `<div style="margin:4px 0"><b>${esc(r.channel)} · ${esc(r.lang)}</b> › ${esc(r.input)}<br>${esc(r.reply)} <span class="muted">(${esc(r.state)})</span></div>`);
  });
}


/* ---------------- registration ---------------- */
const VIEWS = {overview, console:consoleView, lineman:linemanView, case:caseView, transformer:transformerView, network:networkView, ev:evView, standards:standardsView};
/* Households live in SuryaSetu Home: the householder signs in as meena4417 there, with a token of its own (not the
   Grid persona), and sees only her home. SuryaSetu Grid is for the DISCOM and its field crew. */
const HKEY = "ssHomePersona";
const htoken = async () => { let t = null; try { t = JSON.parse(sessionStorage.getItem(HKEY) || "null"); } catch(e){}
  if (!t){ const r = await SS.api("/api/deck/login", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({username:"meena4417"})}); t = r.token; sessionStorage.setItem(HKEY, JSON.stringify(t)); }
  return t; };
const hapi = async (p, opt = {}) => SS.api(`/api/deck${p}`, Object.assign({}, opt, {headers:Object.assign({"Content-Type":"application/json", Authorization:`Bearer ${await htoken()}`}, opt.headers || {})}));
const hpost = (p, b) => hapi(p, {method:"POST", body:JSON.stringify(b || {})});
SS.meenaHome = async el => { await householdView(el, {api:hapi, post:hpost}); $$(".who", el).forEach(w => w.remove()); const a = $("#pAcc"); if (a) a.textContent = "Meena · householder, her own home only"; };
const NEED = {console:"Sign in as discom4417 to see the DISCOM console.", lineman:"Sign in as lineman4417 or discom4417.", case:"Sign in as discom4417."};
const ctx = () => { const bar = $("#ctxbar"), chip = $("#dsChip"); if (chip){ chip.className = "status-chip rec"; chip.textContent = "Prototype · simulated execution"; }
  if (bar) bar.innerHTML = `<span>Transformer <b>DT #4417</b> (250 kVA, 251 homes, 84 real CEEW meters, 2020 replay)</span><span>Cluster <b>Surya300 package</b> (SITE-281…290, 035, 300; synthetic)</span><span>Execution <b>simulated</b> · no equipment, head-end, VTN or broker contacted</span>`; };
const sec = key => { let el = document.getElementById(key); if (!el){ el = document.createElement("section"); el.className = "page"; el.id = key; $("main").appendChild(el); } return el; };
Object.entries(VIEWS).forEach(([p, fn]) => {
  sec(`${AREA}-${p}`);
  SS.pages[`${AREA}-${p}`] = async el => { ctx(); wait(el); try { await fn(el); } catch(e){ refuse(el, SS.NAV[AREA].find(x => x[0] === p)[1], e, NEED[p]); } };
});
sec("deck-household"); SS.pages["deck-household"] = () => { setTimeout(() => { location.hash = "#home/meena"; }, 0); };
const toHome = () => { if (/^#deck\/household/.test(location.hash)) location.replace("#home/meena"); };
window.addEventListener("hashchange", toHome); toHome();
function button(){
  const box = $("#areas"); if (!box || $('[data-area="deck"]', box)) return;
  const after = $('[data-area="biz"]', box) || $('[data-area="start"]', box) || $("button[data-area]", box);
  if (!after) return;
  after.insertAdjacentHTML("afterend", `<button data-area="deck" class="deckbtn" title="DISCOM console, lineman work orders, transformer results, standards">SuryaSetu Grid</button>`);
  $('[data-area="deck"]', box).onclick = () => SS.go(AREA, "overview");
}
const r0 = SS.route; SS.route = () => { try { button(); } catch(e){ console.error(e); } r0(); };
button();
})();
