/* SuryaSetu platform - persona web interface. Every button calls the API; simulated functions say so. */
const S = {token: null, me: null, site: null, view: null, cache: {}};
const $ = s => document.querySelector(s);
const esc = v => String(v ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const n = (v, d = 1) => (v === null || v === undefined || !isFinite(v)) ? "–" : Number(v).toLocaleString("en-IN", {maximumFractionDigits: d, minimumFractionDigits: d});
const rs = (v, d = 0) => (v === null || v === undefined || !isFinite(v)) ? "–" : (v < 0 ? "−₹" : "₹") + Math.abs(v).toLocaleString("en-IN", {maximumFractionDigits: d, minimumFractionDigits: d});
const hh = b => Charts.hh(b);
const pill = (t, c = "") => `<span class="pill ${c}">${esc(t)}</span>`;
const LBL = {MEASURED: "meas", ESTIMATED: "est", MODELLED: "mod", ASSUMED: "ass", SIMULATED: "sim", USER_ENTERED: "", MOCK: "sim"};
const lab = t => pill(t, LBL[t] || "");
try { S.token = localStorage.getItem("ss_token"); } catch (e) { S.token = null; }

function toast(m) { const t = $("#toast"); t.textContent = m; t.classList.add("on"); clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("on"), 3800); }
async function api(method, path, body) {
  const r = await fetch(path, {method, headers: Object.assign({"Content-Type": "application/json"}, S.token ? {Authorization: "Bearer " + S.token} : {}),
    body: body === undefined ? undefined : JSON.stringify(body)});
  let j = null;
  try { j = await r.json(); } catch (e) { j = {error: r.statusText}; }
  if (!r.ok) { const m = (j && (j.error || j.detail)) || r.statusText; if (r.status === 401 || r.status === 403 && /signed in|session/.test(m)) logout(); throw new Error(m); }
  return j;
}
async function busy(btn, fn) {
  const old = btn.innerHTML; btn.disabled = true; btn.innerHTML = `<span class="spin"></span> Working…`;
  try { return await fn(); } catch (e) { toast("⚠ " + e.message); } finally { btn.disabled = false; btn.innerHTML = old; }
}
function view(html) { $("#view").innerHTML = html; }

/* ------------------------------------------------------------------ login / personas */
const ROLE_TEXT = {residential: "Household", commercial: "Commercial buildings", industrial: "Industrial facility", discom: "DISCOM operator", sldc: "SLDC / system operator", admin: "Platform administrator"};
async function loginView() {
  $("#side").hidden = true;
  let ps = [];
  try { ps = (await api("GET", "/api/demo/personas")).personas; } catch (e) { }
  view(`<div class="login"><div class="hero"><span class="sun"></span><div><h1>SuryaSetu</h1>
    <p class="sub">Distributed energy flexibility for India: data → forecast → optimise → recommend → approve → automate → verify → aggregate → inform the DISCOM.</p></div></div>
    <div class="banner">DEMO ENVIRONMENT. Personas are fictional. Household data is modelled from 84 real CEEW smart meters; device control is SIMULATED; utility and OEM integrations are MOCK adapters. No live DISCOM, SLDC or device is connected.</div>
    <div class="card" style="margin:12px 0"><div class="row"><div><b>New: Demo Studio</b><div class="small muted">Walk through one day step by step (forecast, recommendation, approval, simulated execution, measurement, DISCOM report) with controls for weather, demand, approval, tariff and failures. No sign-in needed.</div></div><span class="sp"></span><a class="btn" href="/demo-studio">Open Demo Studio</a></div></div>
    <h2>Choose a persona</h2><div class="grid g3">${ps.map(p => `<button class="persona" data-u="${esc(p.username)}">
    <span class="r">${esc(ROLE_TEXT[p.role] || p.role)}</span><b>${esc(p.display_name || p.username)}</b><span class="muted small">${esc(p.username)}</span></button>`).join("")}</div>
    <details style="margin-top:18px"><summary>Sign in with a password</summary><div class="row" style="margin-top:8px">
    <input id="lu" placeholder="username"><input id="lp" type="password" placeholder="password"><button class="btn" id="lb">Sign in</button></div></details></div>`);
  document.querySelectorAll(".persona").forEach(b => b.onclick = async () => {
    try { setToken((await api("POST", "/api/auth/demo-login", {username: b.dataset.u})).token); await boot(); } catch (e) { toast(e.message); }
  });
  $("#lb").onclick = async () => { try { setToken((await api("POST", "/api/auth/login", {username: $("#lu").value, password: $("#lp").value})).token); await boot(); } catch (e) { toast(e.message); } };
}
function setToken(t) { S.token = t; try { localStorage.setItem("ss_token", t || ""); } catch (e) { } }
async function logout() { try { await api("POST", "/api/auth/logout"); } catch (e) { } setToken(null); S.me = null; S.site = null; loginView(); }
$("#logout").onclick = logout;

/* ------------------------------------------------------------------ navigation */
const NAV = {
  customer: [["overview", "Overview"], ["equipment", "Equipment"], ["data", "Data import"], ["plan", "Tomorrow & recommendations"], ["automation", "Automation & control"], ["scenarios", "Scenarios"], ["invest", "Investments"], ["consent", "Consent & privacy"]],
  discom: [["grid", "Network & feeders"], ["network", "Network overview"], ["dt", "Transformer DT-01"], ["strategies", "Strategy comparison"], ["events", "Flexibility events"], ["participation", "Participation"], ["report", "DISCOM report"], ["pricing", "Pricing calculator"]],
  sldc: [["sldc", "Flexibility report"], ["sldc_events", "Event history"]],
  admin: [["admin", "Platform"], ["ami", "AMI / MDMS integration"], ["keys", "API credentials"], ["models", "Models & simulation"], ["dq", "Data quality & consent"], ["support", "Customer support"], ["pricing", "Pricing calculator"], ["connectors", "Connectors & integrations"], ["triggers", "Trigger catalogue"], ["audit", "Audit log"], ["faults", "Simulated faults"]],
};
function navFor(role) { return ["residential", "commercial", "industrial"].includes(role) ? NAV.customer : NAV[role]; }
async function boot() {
  if (!S.token) return loginView();
  try { S.me = await api("GET", "/api/me"); } catch (e) { return loginView(); }
  const u = S.me.user;
  $("#side").hidden = false;
  $("#who").innerHTML = `<b>${esc(S.me.customer ? S.me.customer.display_name : u.username)}</b>${esc(ROLE_TEXT[u.role])} · ${esc(u.username)}`;
  const items = navFor(u.role);
  $("#nav").innerHTML = items.map(([k, t]) => `<button data-v="${k}">${t}</button>`).join("");
  document.querySelectorAll("#nav button").forEach(b => b.onclick = () => go(b.dataset.v));
  $("#banner").hidden = false;
  $("#banner").innerHTML = `Demo day <b>${esc(S.me.demo_day)}</b> (a real heatwave day, 2020 data). “Tomorrow” in this demo is that day; “today” is the day before. ` +
    `${pill("MEASURED", "meas")} real data · ${pill("MODELLED", "mod")} engine output · ${pill("ASSUMED", "ass")} parameter · ${pill("SIMULATED", "sim")} no real device · integration mode <b>B (demonstration)</b> · <a href="/demo-studio">Demo Studio</a>`;
  if (["residential", "commercial", "industrial"].includes(u.role)) {
    const s = (await api("GET", "/api/sites")).sites;
    S.sites = s; S.site = S.site && s.find(x => x.id === S.site.id) || s[0] || null;
  }
  go(items[0][0]);
}
function go(v) {
  S.view = v;
  document.querySelectorAll("#nav button").forEach(b => b.classList.toggle("on", b.dataset.v === v));
  const f = VIEWS[v]; view(`<div class="empty"><span class="spin"></span> Loading…</div>`);
  f().catch(e => view(`<div class="card"><h2>Something went wrong</h2><p>${esc(e.message)}</p></div>`));
}
function siteBar() {
  if (!S.sites) return "";
  return `<div class="row" style="margin-bottom:12px"><label class="f">Site<select id="sitesel">${S.sites.map(s => `<option value="${s.id}" ${S.site && s.id === S.site.id ? "selected" : ""}>${esc(s.name)}</option>`).join("")}</select></label>
  <span class="sp"></span><button class="btn ghost" id="newsite">+ Register a site</button></div>`;
}
function bindSiteBar() {
  const s = $("#sitesel"); if (s) s.onchange = () => { S.site = S.sites.find(x => x.id === s.value); go(S.view); };
  const b = $("#newsite"); if (b) b.onclick = registerSite;
}

/* ------------------------------------------------------------------ customer views */
async function registerSite() {
  const seg = S.me.user.role;
  view(`<h1>Register a ${seg === "residential" ? "home" : seg === "commercial" ? "building" : "facility"}</h1><p class="sub">Onboarding: connection, tariff, metering, solar (existing or planned), battery, preferences. Everything entered here is labelled USER_ENTERED.</p>
  <div class="card"><div class="form">
  <label class="f">Name<input id="r_name" value="${seg === "residential" ? "My home" : seg === "commercial" ? "My building" : "Plant 2"}"></label>
  <label class="f">Type<input id="r_sub" value="${seg === "residential" ? "household" : seg === "commercial" ? "office" : "manufacturing"}"></label>
  <label class="f">State<select id="r_state"><option>UP</option><option>RJ</option></select></label>
  <label class="f">DISCOM area<input id="r_area" value="Demo Sub-division 3"></label>
  <label class="f">Consumer category<input id="r_cat" value="${seg === "residential" ? "domestic" : seg}"></label>
  <label class="f">Sanctioned / connected load (kW)<input id="r_kw" type="number" value="${seg === "residential" ? 5 : seg === "commercial" ? 200 : 800}"></label>
  <label class="f">Contract demand (kVA, C&I)<input id="r_cd" type="number" value="${seg === "residential" ? "" : seg === "commercial" ? 180 : 650}"></label>
  <label class="f">Smart meter<select id="r_sm"><option value="1">Yes</option><option value="0">No</option></select></label>
  <label class="f">Meter number<input id="r_mn" placeholder="optional"></label>
  <label class="f">Rooftop solar<select id="r_solar"><option value="none">None</option><option value="existing">Existing</option><option value="planned">Planning a new system</option></select></label>
  <label class="f">Solar capacity (kWp)<input id="r_kwp" type="number" value="0"></label>
  <label class="f">Tilt (°)<input id="r_tilt" type="number" value="20"></label>
  <label class="f">Azimuth (°, 180 = south)<input id="r_az" type="number" value="180"></label>
  <label class="f">Inverter make / model<input id="r_inv" placeholder="where known"></label>
  <label class="f">Battery<select id="r_bat"><option value="0">No</option><option value="1">Yes</option></select></label>
  </div><div class="row" style="margin-top:12px"><button class="btn" id="r_go">Register</button><button class="btn ghost" id="r_cancel">Cancel</button></div></div>`);
  $("#r_cancel").onclick = () => go(S.view);
  $("#r_go").onclick = e => busy(e.target, async () => {
    const v = id => $("#" + id).value;
    const r = await api("POST", "/api/sites", {name: v("r_name"), subtype: v("r_sub"), state: v("r_state"), discom_area: v("r_area"), consumer_category: v("r_cat"),
      connection_kw: +v("r_kw"), contract_demand_kva: v("r_cd") ? +v("r_cd") : null, smart_meter: v("r_sm") === "1", meter_no: v("r_mn"), solar_status: v("r_solar"),
      pv: {kwp: +v("r_kwp"), tilt: +v("r_tilt"), azimuth: +v("r_az"), inverter: v("r_inv")}, battery: v("r_bat") === "1"});
    S.sites = (await api("GET", "/api/sites")).sites; S.site = r.site; toast("Site registered. Next: add equipment and import meter data.");
    go("equipment");
  });
}

const VIEWS = {};
VIEWS.overview = async () => {
  if (!S.site) return view(`${siteBar()}<div class="empty">No site yet. Register one to begin.</div>`), bindSiteBar();
  const d = await api("GET", `/api/sites/${S.site.id}/dashboard`);
  const t = d.today.totals, seg = d.segment;
  const prod = (d.site.json || {}).production;
  view(`${siteBar()}<h1>${esc(d.site.name)}</h1><p class="sub">${esc(seg)} · tariff ${esc(d.tariff.name)} ${lab(d.tariff.label)} · ${esc(d.tariff.settlement.replace("_", " "))} · history: ${esc(d.data_class)}</p>
  <div class="grid g6">
    ${kpi("Consumption (today)", n(t.load_kwh, 1) + " kWh", "")}${kpi("Solar generation", n(t.pv_kwh, 1) + " kWh", "MODELLED from irradiance")}
    ${kpi("Grid import", n(t.import_kwh, 1) + " kWh", "peak " + n(t.peak_import_kw, 1) + " kW")}${kpi("Grid export", n(t.export_kwh, 1) + " kWh", "")}
    ${kpi("Solar self-consumption", t.self_consumption_ratio === null ? "–" : n(100 * t.self_consumption_ratio, 0) + " %", n(t.self_consumption_kwh, 1) + " kWh used on site")}
    ${kpi("Electricity cost (today)", rs(d.today.cost.total_rs, 0), "estimated month " + rs(d.estimated_monthly_bill.total_rs, 0))}
  </div>
  ${prod ? `<div class="card" style="margin-top:14px"><b>Production-aware view</b> · ${esc(prod.shift)} · ${n(prod.units_per_day, 0)} ${esc(prod.unit)}/day → energy per unit <b>${n(t.load_kwh / prod.units_per_day, 1)} kWh/${esc(prod.unit.replace(/s$/, ""))}</b>, cost per unit <b>${rs(d.today.cost.total_rs / prod.units_per_day, 0)}</b> (ASSUMED production volume)</div>` : ""}
  ${seg === "commercial" ? `<div class="card" style="margin-top:14px"><b>Operating-day view</b> · cost per operating day ${rs(d.today.cost.total_rs, 0)} · demand charge share ${rs(d.today.cost.demand_rs, 0)} · peak demand ${n(t.peak_import_kw, 0)} kW</div>` : ""}
  <div class="grid g2" style="margin-top:14px">
   <div class="card"><h2>Today (${esc(d.today.date)})</h2><div id="c1"></div></div>
   <div class="card"><h2>Tomorrow forecast (${esc(d.tomorrow.date)})</h2><div id="c2"></div>
    <p class="small muted">Expected PV ${n(d.tomorrow.expected_pv_kwh, 1)} kWh · load ${n(d.tomorrow.expected_load_kwh, 1)} kWh · surplus ${n(d.tomorrow.expected_surplus_kwh, 1)} kWh ${d.tomorrow.surplus_windows.length ? "in " + d.tomorrow.surplus_windows.map(w => w.join("–")).join(", ") : ""} · evening peak at ${esc(d.tomorrow.evening_peak_at)}. ${esc(d.tomorrow.method)}</p></div>
  </div>
  <div class="grid g3" style="margin-top:14px">
   <div class="card"><h2>Recommendations</h2><p>${d.recommendations.proposed} waiting for you · expected benefit ${rs(d.recommendations.expected_saving_rs, 2)}/day</p><button class="btn" onclick="go('plan')">Open plan</button></div>
   <div class="card"><h2>Automation</h2><p>${d.automation.active_rules} standing permission(s) ${d.automation.emergency_stop ? pill("EMERGENCY STOP ON", "bad") : pill("normal", "ok")}</p><button class="btn ghost" onclick="go('automation')">Manage</button></div>
   <div class="card"><h2>Data</h2><p class="small">Meter history drives the forecast. Upload more 15-minute data to improve it.</p><button class="btn ghost" onclick="go('data')">Import data</button></div>
  </div>`);
  bindSiteBar();
  Charts.line($("#c1"), {series: [{name: "Consumption", values: d.today.consumption_kw, color: "#1d4e89"}, {name: "Solar (modelled)", values: d.today.solar_kw, color: "#f2a516"},
    {name: "Grid import", values: d.today.import_kw, color: "#c2410c", width: 1.4}, {name: "Export", values: d.today.export_kw, color: "#15803d", width: 1.4}]});
  Charts.line($("#c2"), {series: [{name: "Load P50", values: d.tomorrow.load.p50, color: "#1d4e89"}, {name: "PV P50", values: d.tomorrow.pv.p50, color: "#f2a516"}],
    bands: [{name: "Load P10–P90", lo: d.tomorrow.load.p10, hi: d.tomorrow.load.p90, color: "#1d4e89"}, {name: "PV P10–P90", lo: d.tomorrow.pv.p10, hi: d.tomorrow.pv.p90, color: "#f2a516"}]});
};
function kpi(l, v, s) { return `<div class="card kpi"><div class="l">${esc(l)}</div><div class="v">${v}</div><div class="s">${esc(s)}</div></div>`; }

VIEWS.equipment = async () => {
  if (!S.site) return VIEWS.overview();
  const [d, cat] = await Promise.all([api("GET", `/api/sites/${S.site.id}`), api("GET", `/api/catalogue/${S.me.user.role}`)]);
  const opts = Object.entries(cat.catalogue).map(([k, v]) => `<option value="${k}">${esc(v.label)}${v.critical ? " (critical)" : ""}</option>`).join("");
  view(`${siteBar()}<h1>Equipment register</h1><p class="sub">${esc(d.site.name)} · ${d.assets.length} assets · values are USER_ENTERED or ESTIMATED (template default); appliance-level meter readings are not assumed.</p>
  <div class="card tbl"><table><tr><th>Equipment</th><th>Model</th><th>Key parameters</th><th>Critical</th><th>Controller</th><th>Data</th><th>Status</th><th></th></tr>
  ${d.assets.map(a => {
    const p = a.params || {}, vals = p.values || {}, dc = p.data_class || {};
    const est = Object.values(dc).filter(x => x === "ESTIMATED").length;
    return `<tr><td><b>${esc(a.name)}</b><div class="small muted">${esc(a.kind)}</div></td><td>${esc((cat.catalogue[a.kind] || {}).model || a.data_class)}</td>
    <td class="small">${Object.entries(vals).slice(0, 4).map(([k, v]) => `${esc(k)}=${n(v, 2)}`).join(" · ")}</td>
    <td>${a.critical ? pill("never controlled", "bad") : ""}</td><td>${a.controller ? esc(a.controller) + " " + pill("MOCK", "sim") : '<span class="muted">none (recommendation only)</span>'}</td>
    <td>${p.data_class ? (est ? pill(est + " estimated", "est") : pill("entered", "")) : lab(a.data_class)}</td><td>${esc(a.status)}</td>
    <td>${a.status === "active" ? `<button class="btn ghost" data-un="${a.id}">Mark unavailable</button>` : `<button class="btn ghost" data-act="${a.id}">Reactivate</button>`}</td></tr>`;
  }).join("") || `<tr><td colspan="8" class="empty">No equipment yet.</td></tr>`}</table></div>
  <div class="card" style="margin-top:14px"><h2>Add equipment</h2><div class="row"><label class="f">Type<select id="a_kind">${opts}</select></label>
  <label class="f">Name<input id="a_name" placeholder="optional"></label><label class="f">Controller<select id="a_ctl"><option value="">none (recommendation only)</option>${cat.controllers.map(c => `<option>${c}</option>`).join("")}</select></label></div>
  <div id="a_fields" class="form" style="margin-top:10px"></div><div class="row" style="margin-top:10px"><button class="btn" id="a_go">Add</button><span class="small muted">Leave a field empty to use the ESTIMATED default.</span></div></div>`);
  bindSiteBar();
  const showFields = () => {
    const t = cat.catalogue[$("#a_kind").value];
    $("#a_fields").innerHTML = Object.entries(t.fields).map(([f, v]) => `<label class="f">${esc(f.replace(/_/g, " "))} (${esc(v.unit)})<input data-f="${f}" placeholder="${v.default}" title="${esc(v.help)}"></label>`).join("");
  };
  $("#a_kind").onchange = showFields; showFields();
  $("#a_go").onclick = e => busy(e.target, async () => {
    const fields = {}; document.querySelectorAll("#a_fields input").forEach(i => { if (i.value !== "") fields[i.dataset.f] = +i.value; });
    const r = await api("POST", `/api/sites/${S.site.id}/assets`, {kind: $("#a_kind").value, name: $("#a_name").value, controller: $("#a_ctl").value, fields});
    toast(r.note || "Equipment added"); go("equipment");
  });
  document.querySelectorAll("[data-un]").forEach(b => b.onclick = e => busy(b, async () => { await api("POST", `/api/assets/${b.dataset.un}/status`, {status: "unavailable"}); go("equipment"); }));
  document.querySelectorAll("[data-act]").forEach(b => b.onclick = e => busy(b, async () => { await api("POST", `/api/assets/${b.dataset.act}/status`, {status: "active"}); go("equipment"); }));
};

VIEWS.data = async () => {
  if (!S.site) return VIEWS.overview();
  const d = await api("GET", `/api/sites/${S.site.id}`);
  view(`${siteBar()}<h1>Data import</h1><p class="sub">${esc(d.site.name)} · ${d.measurements} stored readings. Upload 15-minute smart-meter data (CSV: <code>ts,value</code>). Quality checks run first: missing intervals, duplicates, out-of-order, impossible values, meter resets, unit mismatch, spikes, clock drift, stuck values.</p>
  <div class="card"><div class="row"><label class="f">Unit<select id="i_unit"><option>kW</option><option>W</option><option>kWh</option><option>Wh</option></select></label>
  <label class="f">Readings are<select id="i_cum"><option value="0">interval values</option><option value="1">cumulative register</option></select></label>
  <label class="f">File<input type="file" id="i_file" accept=".csv,text/csv"></label><span class="sp"></span><button class="btn ghost" id="i_sample">Insert a sample with faults</button></div>
  <textarea id="i_csv" placeholder="ts,value&#10;2020-06-05 00:00,0.42"></textarea>
  <div class="row" style="margin-top:8px"><button class="btn" id="i_go">Check and import</button></div></div><div id="i_rep" style="margin-top:14px"></div>`);
  bindSiteBar();
  $("#i_file").onchange = () => { const f = $("#i_file").files[0]; if (!f) return; const r = new FileReader(); r.onload = () => $("#i_csv").value = r.result; r.readAsText(f); };
  $("#i_sample").onclick = () => {
    const rows = ["ts,value"]; const d0 = new Date(Date.UTC(2020, 5, 4));
    for (let k = 0; k < 14 * 96; k++) {
      const t = new Date(d0.getTime() + k * 900000), h = t.getUTCHours();
      let v = 0.25 + 0.35 * (h >= 18 && h < 23) + 0.15 * (h >= 6 && h < 9) + 0.05 * Math.sin(k);
      if (k % 211 === 0) v = -1; if (k === 500) v = 80; if (k > 700 && k < 712) continue;
      rows.push(`${t.toISOString().slice(0, 16).replace("T", " ")},${v.toFixed(3)}`);
      if (k === 300) rows.push(`${t.toISOString().slice(0, 16).replace("T", " ")},${v.toFixed(3)}`);
    }
    $("#i_csv").value = rows.join("\n"); toast("Sample includes negative values, a spike, a gap and a duplicate.");
  };
  $("#i_go").onclick = e => busy(e.target, async () => {
    const r = await api("POST", `/api/sites/${S.site.id}/import`, {csv: $("#i_csv").value, unit: $("#i_unit").value, cumulative: $("#i_cum").value === "1"});
    const q = r.report;
    $("#i_rep").innerHTML = `<div class="card"><h2>Quality report ${q.usable ? pill("usable", "ok") : pill("rejected", "bad")}</h2>
    <p>${r.stored} readings stored · completeness ${n(q.completeness_pct, 1)} % · expected intervals ${q.expected_intervals} · flags ${Object.entries(q.flags).map(([k, v]) => `${k} ${v}`).join(", ")}</p>
    <div class="tbl"><table><tr><th>Check</th><th class="n">Count</th><th>Action</th></tr>${q.issues.map(i => `<tr><td>${esc(i.check)}</td><td class="n">${i.count}</td><td>${esc(i.action || "")}</td></tr>`).join("") || "<tr><td colspan=3>No issues</td></tr>"}</table></div>
    ${r.note ? `<p class="muted">${esc(r.note)}</p>` : ""}</div>`;
  });
};

VIEWS.plan = async () => {
  if (!S.site) return VIEWS.overview();
  view(`${siteBar()}<h1>Tomorrow & recommendations</h1><p class="sub">Tomorrow's forecast and schedule for ${esc(S.site.name)}: five strategies on the same forecast, physics and bill. Hard constraints (equipment limits, windows, contract demand, safety) are never relaxed; comfort and preferences are soft and penalised; a rebound penalty stops new peaks.</p>
  <div class="row"><button class="btn" id="p_go">Generate tomorrow's plan</button><span class="small muted">MILP (HiGHS) · tariff, export settlement, demand charge, battery wear</span></div><div id="p_out" style="margin-top:14px"></div>`);
  bindSiteBar();
  $("#p_go").onclick = e => busy(e.target, renderPlan);
  const recs = (await api("GET", `/api/sites/${S.site.id}/recommendations`)).recommendations;
  if (recs.length) $("#p_out").innerHTML = `<h2>Current recommendations</h2>` + recCards(recs);
  bindRecs();
};
async function renderPlan() {
  const p = await api("POST", `/api/sites/${S.site.id}/plan`);
  const st = p.strategies, keys = ["A", "B", "C", "D", "E"].filter(k => st[k]);
  const tm = p.tomorrow || {};
  $("#p_out").innerHTML = `<div class="card"><h2>Tomorrow ${pill("FORECAST", "mod")} ${pill("MODELLED plan", "mod")}</h2><div id="p_tm"></div>
  <p class="small muted">Solar: site PV model on the weather forecast (band P10–P90). Demand: validation-selected baseline forecast with today's habits (strategy A) and after the SuryaSetu plan (strategy E). Grid import and export after the plan. Battery: + charging, − discharging.</p></div>
  <div class="card" style="margin-top:14px"><h2>Strategy comparison ${pill("MODELLED", "mod")}</h2><div class="tbl"><table><tr><th>Strategy</th><th class="n">Bill (day-eq.)</th><th class="n">Saving vs A</th><th class="n">Grid import</th><th class="n">Peak import</th><th class="n">Evening import</th><th class="n">Self-consumption</th><th class="n">Comfort outside band</th><th>New peak?</th></tr>
  ${keys.map(k => `<tr${k === "E" ? ' style="background:#f3f8ff;font-weight:600"' : ""}><td>${k} · ${esc(st[k].name)}</td><td class="n">${rs(st[k].bill_rs, 2)}</td><td class="n">${rs(st[k].saving_vs_A_rs, 2)}</td><td class="n">${n(st[k].import_kwh, 1)} kWh</td><td class="n">${n(st[k].peak_import_kw, 2)} kW</td><td class="n">${n(st[k].evening_import_kwh, 1)} kWh</td><td class="n">${st[k].self_consumption_ratio === null ? "–" : n(100 * st[k].self_consumption_ratio, 0) + " %"}</td><td class="n">${n(st[k].comfort_violation_kh, 1)} K·h</td><td>${st[k].new_peak_vs_A_kw > 0.05 ? pill("+" + n(st[k].new_peak_vs_A_kw, 2) + " kW", "warn") : pill("no", "ok")}</td></tr>`).join("")}</table></div>
  ${Object.keys(p.infeasible).length ? `<p class="muted">Infeasible: ${esc(JSON.stringify(p.infeasible))}</p>` : ""}
  <div id="p_c"></div><p class="small muted">Tariff ${esc(p.tariff)} (${esc(p.settlement.replace("_", " "))}), ASSUMED illustrative values. Solved in ${p.solve_s} s.</p></div>
  <h2 style="margin-top:16px">Recommendations (${p.recommendations.filter(r => r.status !== "no_action").length})</h2>${p.recommendations.length ? recCards(p.recommendations) : `<div class="empty">No change worth recommending for tomorrow (each move must save at least ₹0.50).</div>`}
  <div class="card" style="margin-top:16px"><h2>Flexibility inventory</h2><p class="small muted">${esc(p.flexibility.note)}. No response probability is assumed: approved devices are expected to follow their plan and are measured afterwards.</p>
  <div class="grid g3">${["theoretical", "controllable", "approved"].map(k => kpi(k[0].toUpperCase() + k.slice(1), n(p.flexibility.tiers[k].evening_shiftable_kwh, 1) + " kWh", `${p.flexibility.tiers[k].assets} assets · ${n(p.flexibility.tiers[k].rated_kw, 1)} kW rated (evening window)`)).join("")}</div>
  <div class="tbl" style="margin-top:10px"><table><tr><th>Asset</th><th>Window</th><th class="n">Rated kW</th><th class="n">Energy kWh</th><th>Interruptible</th><th>Controller</th><th>Tier</th><th>Confidence</th><th>Note</th></tr>
  ${p.flexibility.assets.map(a => `<tr><td>${esc(a.name)}</td><td>${a.earliest_start ? esc(a.earliest_start + "–" + a.latest_completion) : esc(a.constraint || "")}</td><td class="n">${n(a.rated_kw, 2)}</td><td class="n">${n(a.energy_kwh, 2)}</td><td>${a.interruptible === undefined ? "" : a.interruptible ? "yes" : "no"}</td><td>${esc(a.controller || "none")}</td><td>${a.approved_tier ? pill("approved", "ok") : a.controllable ? pill("controllable") : a.theoretical ? pill("theoretical", "warn") : pill(a.critical ? "critical" : "fixed", "bad")}</td><td>${esc(a.confidence)}</td><td class="small muted">${esc(a.reason || "")}</td></tr>`).join("")}</table></div></div>`;
  if (tm.pv_p50) Charts.line($("#p_tm"), {series: [{name: "Solar forecast P50", values: tm.pv_p50, color: "#f2a516"}, {name: "Demand: today's habits", values: tm.demand_baseline, color: "#9aa8b8", dash: "5 3"}, {name: "Demand after optimisation", values: tm.demand_optimised, color: "#1d4e89", width: 2.4},
    {name: "Grid import (plan)", values: tm.import_optimised, color: "#c2410c", width: 1.4}, {name: "Grid export (plan)", values: tm.export_optimised, color: "#15803d", width: 1.4}].concat((tm.battery_optimised || []).some(v => Math.abs(v) > 1e-6) ? [{name: "Battery (plan)", values: tm.battery_optimised, color: "#7c3aed", dash: "2 2"}] : []),
    bands: [{name: "Solar P10–P90", lo: tm.pv_p10, hi: tm.pv_p90, color: "#f2a516"}]});
  Charts.line($("#p_c"), {series: keys.map((k, i) => ({name: k, values: st[k].import_kw, color: ["#9aa8b8", "#c2410c", "#f2a516", "#7c3aed", "#1d4e89"][i], width: k === "E" ? 2.6 : 1.3, dash: k === "A" ? "4 3" : ""})), title: "grid import by strategy"});
  bindRecs();
}
function recCards(recs) {
  return `<div class="grid g2">${recs.map(r => { const j = r.json || r; const st = r.status;
    if (st === "no_action" || j.status === "no_action") return `<div class="rec"><div class="t">${pill("NO CHANGE", "ok")} Keep today's schedule</div><div>${esc(j.text)}</div></div>`;
    return `<div class="rec ${["approved", "rejected", "executed", "failed", "overridden"].includes(st) ? "done" : ""}"><div class="t">${esc(j.asset_name)} · ${esc(j.window)} ${pill(st, st === "executed" ? "ok" : st === "rejected" || st === "failed" ? "bad" : "")} ${pill("confidence " + j.confidence, j.confidence === "high" ? "ok" : j.confidence === "low" ? "warn" : "")}</div>
    <div>${esc(j.text)}</div>
    <dl class="kv small" style="margin-top:8px"><dt>Condition</dt><dd>${esc(j.identified_condition || j.reason)}</dd><dt>When</dt><dd>${esc(j.window)}${j.usual_window ? " (usually " + esc(j.usual_window) + ")" : ""}${j.modified_by_customer ? " " + pill("moved by you", "warn") : ""}</dd>
    <dt>Energy moved</dt><dd>${n(j.energy_shifted_kwh, 2)} kWh · evening cut ${n(j.evening_reduction_kwh, 2)} kWh</dd><dt>Saving</dt><dd>${rs(j.expected_saving_rs, 2)} alone${j.plan_contribution_rs !== undefined ? " · " + rs(j.plan_contribution_rs, 2) + " within the full plan" : ""}</dd>
    ${j.export_opportunity_cost_rs !== undefined ? `<dt>Export given up</dt><dd>${n(j.export_given_up_kwh, 2)} kWh = ${rs(j.export_opportunity_cost_rs, 2)} of export credit (already inside the saving)</dd>` : ""}
    <dt>Comfort / service</dt><dd>${esc(j.customer_impact)}</dd><dt>Confidence</dt><dd>${esc(j.confidence)}: ${esc(j.confidence_reason)}</dd>${j.risk ? `<dt>Risk</dt><dd>${esc(j.risk)}</dd>` : ""}
    <dt>Alternative</dt><dd>${esc(j.alternative)}</dd>${j.approval_required ? `<dt>Approval</dt><dd>${esc(j.approval_required)}</dd>` : ""}</dl>
    <div class="row" style="margin-top:8px">${st === "proposed" ? `<button class="btn okb" data-ap="${r.id}">Approve once</button><button class="btn ghost" data-st="${r.id}" data-asset="${j.asset_id}" data-s="${j.start_block}" data-e="${j.end_block}" data-rt="${j.runtime_min || ""}">Approve + standing permission</button><button class="btn danger" data-rj="${r.id}">Reject</button>${["run", "store", "ev"].includes(j.model) ? `<button class="btn ghost" data-md="${r.id}" data-s="${j.start_block}">Modify time</button>` : ""}` : ""}
    ${st === "approved" ? `<button class="btn" data-ex="${r.id}">Run (simulated)</button>` : ""}</div><div class="small" id="res_${r.id}"></div></div>`; }).join("")}</div>`;
}
function bindRecs() {
  document.querySelectorAll("[data-md]").forEach(b => b.onclick = () => {
    const id = b.dataset.md, box = $("#res_" + id);
    box.innerHTML = `<div class="row" style="margin-top:8px"><label class="f">New start (h, e.g. 12.5)<input id="mv_${id}" type="number" step="0.25" min="0" max="23.75" value="${(+b.dataset.s / 4).toFixed(2)}"></label><button class="btn" id="mvgo_${id}">Re-check and save</button><span class="small muted">must stay inside the device's own window</span></div>`;
    $("#mvgo_" + id).onclick = ev => busy(ev.target, async () => { const r = await api("POST", `/api/recommendations/${id}/modify`, {start_h: +$("#mv_" + id).value}); toast(`Moved to ${r.recommendation.json.window}: saving ${rs(r.recommendation.json.expected_saving_rs, 2)} for this device.`); refreshRecs(); });
  });
  document.querySelectorAll("[data-ap]").forEach(b => b.onclick = () => busy(b, async () => { await api("POST", `/api/recommendations/${b.dataset.ap}/decision`, {decision: "approve"}); toast("Approved for tomorrow (one-time)."); refreshRecs(); }));
  document.querySelectorAll("[data-rj]").forEach(b => b.onclick = () => busy(b, async () => { await api("POST", `/api/recommendations/${b.dataset.rj}/decision`, {decision: "reject"}); toast("Rejected. The same window will not be proposed again today (trigger BEH-1)."); refreshRecs(); }));
  document.querySelectorAll("[data-st]").forEach(b => b.onclick = () => {
    const s = +b.dataset.s, e = +b.dataset.e, rt = +b.dataset.rt || (e - s) * 15, id = b.dataset.st;
    const box = $("#res_" + id);
    box.innerHTML = `<div class="card" style="margin-top:8px"><b>Standing permission: set its boundaries</b> <span class="small muted">(overnight windows such as 22 → 6 are allowed)</span><div class="form" style="margin-top:6px">
      <label class="f">From (h)<input id="sf_${id}" type="number" min="0" max="23" value="${Math.floor(s / 4)}"></label>
      <label class="f">Until (h)<input id="st_${id}" type="number" min="1" max="24" value="${Math.min(24, Math.ceil(e / 4))}"></label>
      <label class="f">Max runtime per day (min)<input id="sr_${id}" type="number" min="15" value="${Math.max(15, rt)}"></label>
      <label class="f">Valid for (days)<input id="sd_${id}" type="number" min="1" max="365" value="30"></label></div>
      <div class="row" style="margin-top:8px"><button class="btn okb" id="sgo_${id}">Approve and save permission</button><button class="btn ghost" id="sx_${id}">Cancel</button></div></div>`;
    $("#sx_" + id).onclick = () => box.innerHTML = "";
    $("#sgo_" + id).onclick = ev => busy(ev.target, async () => {
      const r = await api("POST", `/api/recommendations/${id}/decision`, {decision: "approve", standing: {from_h: +$("#sf_" + id).value, to_h: +$("#st_" + id).value, max_runtime_min: +$("#sr_" + id).value, days_valid: +$("#sd_" + id).value}});
      toast("Approved. Standing permission: " + r.standing_permission.json.text); refreshRecs();
    });
  });
  document.querySelectorAll("[data-ex]").forEach(b => b.onclick = () => busy(b, async () => {
    const r = await api("POST", `/api/recommendations/${b.dataset.ex}/execute`);
    $("#res_" + b.dataset.ex).innerHTML = `<ol class="steps">${r.command.result.steps.map(s => `<li><b>${esc(s[0])}</b>: ${esc(s[1])}</li>`).join("")}</ol>${pill(r.label, "sim")} → ${pill(r.command.status, r.command.status === "executed" ? "ok" : "bad")}`;
  }));
}
async function refreshRecs() { const recs = (await api("GET", `/api/sites/${S.site.id}/recommendations`)).recommendations; const o = $("#p_out"); if (o) { o.innerHTML = `<h2>Current recommendations</h2>` + recCards(recs); bindRecs(); } }

VIEWS.automation = async () => {
  if (!S.site) return VIEWS.overview();
  const [a, d] = await Promise.all([api("GET", `/api/sites/${S.site.id}/automation`), api("GET", `/api/sites/${S.site.id}`)]);
  const ctl = d.assets.filter(x => !x.critical && x.controllable);
  view(`${siteBar()}<h1>Automation & control</h1><p class="sub">Control modes: manual · recommendation-only · one-time approval · standing permission · assisted automation (notified each run, 15-min veto) · emergency override. Recommendation, approval, permission check, compatibility check, execution and verification are separate steps. ${pill("SIMULATED", "sim")} No physical device is switched.</p>
  <div class="grid g3"><div class="card"><h2>Emergency stop</h2><p>${a.emergency_stop ? pill("ACTIVE: every command is blocked", "bad") : pill("not active", "ok")}</p>
  ${a.emergency_stop ? `<button class="btn okb" id="es_clear">Clear emergency stop</button>` : `<button class="btn danger" id="es">Emergency stop: release everything</button>`}</div>
  <div class="card"><h2>Automation consent</h2><p>${a.consent_automation ? pill("granted", "ok") : pill("withdrawn", "bad")}</p><button class="btn ghost" id="cons">${a.consent_automation ? "Withdraw consent (revokes all permissions)" : "Grant consent"}</button></div>
  <div class="card"><h2>Critical equipment</h2><p class="small">${d.assets.filter(x => x.critical).map(x => esc(x.name)).join(", ") || "none"}: registered, never scheduled or switched.</p></div></div>
  <div class="card" style="margin-top:14px"><h2>Standing permissions</h2><div class="tbl"><table><tr><th>Permission</th><th>Mode</th><th>Valid until</th><th>Status</th><th></th></tr>
  ${a.rules.map(r => `<tr><td>${esc(r.json.text)}</td><td>${esc(r.mode)}</td><td>${r.valid_to ? new Date(r.valid_to * 1000).toLocaleDateString() : "–"}</td><td>${pill(r.status, r.status === "active" ? "ok" : "bad")}</td><td>${r.status === "active" ? `<button class="btn ghost" data-rv="${r.id}">Revoke</button>` : ""}</td></tr>`).join("") || `<tr><td colspan=5 class="muted">None</td></tr>`}</table></div>
  <h3>New standing permission</h3><div class="form"><label class="f">Equipment<select id="sp_a">${ctl.map(x => `<option value="${x.id}">${esc(x.name)}</option>`).join("")}</select></label>
  <label class="f">From (h)<input id="sp_f" type="number" value="10"></label><label class="f">Until (h)<input id="sp_t" type="number" value="16"></label>
  <label class="f">Max runtime per day (min)<input id="sp_r" type="number" value="60"></label><label class="f">Valid for (days)<input id="sp_d" type="number" value="30"></label>
  <label class="f">Condition<input id="sp_c" placeholder="e.g. the tank requires filling"></label><label class="f">Mode<select id="sp_m"><option value="0">standing</option><option value="1">assisted (notify each run)</option></select></label></div>
  <div class="row" style="margin-top:8px"><button class="btn" id="sp_go">Create permission</button></div></div>
  <div class="card" style="margin-top:14px"><h2>Automation history ${pill("SIMULATED", "sim")}</h2><p class="small muted">Each command shows the eight checks it passed; red = where it stopped and why (hover a step). Green = passed, purple = simulated execution.</p><div class="tbl"><table><tr><th>Command</th><th>Asset</th><th>Status</th><th>Mode</th><th>Steps</th><th></th></tr>
  ${a.commands.map(c => `<tr><td class="small">${esc(c.id)}</td><td>${esc(c.asset_id)}</td><td>${pill(c.status, c.status === "executed" ? "ok" : "bad")}</td><td>${pill(c.execution_mode, "sim")}</td><td class="small"><div class="pipe">${(c.result && c.result.steps || []).map(s => `<span class="${/blocked|no ack|failure|did not|rejected|offline|cannot|not granted|active/.test(s[1]) ? "x" : s[0] === "execute" ? "s" : ""}" title="${esc(s[1])}">${esc(s[0])}</span>`).join("")}</div><div class="muted">${esc(((c.result && c.result.steps) || []).slice(-1).map(s => s[1]).join(""))}</div>${c.created_at ? `<div class="muted">${new Date(c.created_at * 1000).toLocaleString()}</div>` : ""}</td><td>${c.status === "executed" ? `<button class="btn warnb" data-ov="${c.id}">One-tap override</button>` : ""}</td></tr>`).join("") || `<tr><td colspan=6 class="muted">No commands yet. Approve a recommendation and run it.</td></tr>`}</table></div></div>`);
  bindSiteBar();
  const es = $("#es"); if (es) es.onclick = () => busy(es, async () => { const r = await api("POST", `/api/sites/${S.site.id}/emergency-stop`, {}); toast(`Emergency stop: ${r.released} command(s) released.`); go("automation"); });
  const ec = $("#es_clear"); if (ec) ec.onclick = () => busy(ec, async () => { await api("POST", `/api/sites/${S.site.id}/emergency-stop`, {clear: true}); go("automation"); });
  $("#cons").onclick = e => busy(e.target, async () => { await api("POST", "/api/consents", {purpose: "automation", granted: !a.consent_automation}); toast(a.consent_automation ? "Consent withdrawn: all standing permissions revoked (trigger BEH-5)." : "Consent granted."); go("automation"); });
  $("#sp_go").onclick = e => busy(e.target, async () => {
    const c = $("#sp_c").value.trim();
    await api("POST", `/api/sites/${S.site.id}/rules`, {asset_id: $("#sp_a").value, from_h: +$("#sp_f").value, to_h: +$("#sp_t").value, max_runtime_min: +$("#sp_r").value, days_valid: +$("#sp_d").value, conditions: c ? [c] : [], assisted: $("#sp_m").value === "1"});
    toast("Standing permission created."); go("automation");
  });
  document.querySelectorAll("[data-rv]").forEach(b => b.onclick = () => busy(b, async () => { await api("POST", `/api/rules/${b.dataset.rv}/revoke`); go("automation"); }));
  document.querySelectorAll("[data-ov]").forEach(b => b.onclick = () => busy(b, async () => { await api("POST", `/api/commands/${b.dataset.ov}/override`); toast("Override: device released to you immediately (trigger BEH-2)."); go("automation"); }));
};

VIEWS.scenarios = async () => {
  if (!S.site) return VIEWS.overview();
  const cat = (await api("GET", "/api/scenarios")).scenarios;
  const groups = [...new Set(cat.map(s => s.group))];
  view(`${siteBar()}<h1>Scenario engine</h1><p class="sub">${cat.length} scenarios across ${groups.length} groups for ${esc(S.site.name)}: each with inputs, assumptions, baseline (today's schedule on the same perturbed day), outputs, financial impact, binding constraints, confidence and a conclusion. Surprises are evaluated with the plan made before them.</p>
  <div class="row">${groups.map(g => `<label class="f" style="flex-direction:row;align-items:center;gap:6px"><input type="checkbox" data-g="${g}" checked> ${esc(g)}</label>`).join("")}<button class="btn" id="sc_go">Run scenarios</button><span class="small muted">about 1 s per scenario</span></div><div id="sc_out" style="margin-top:14px"></div>`);
  bindSiteBar();
  $("#sc_go").onclick = e => busy(e.target, async () => {
    const gs = [...document.querySelectorAll("[data-g]:checked")].map(x => x.dataset.g);
    const ids = cat.filter(s => gs.includes(s.group)).map(s => s.id);
    const r = (await api("POST", `/api/sites/${S.site.id}/scenarios`, {ids})).scenarios;
    $("#sc_out").innerHTML = `<div class="card tbl"><table><tr><th>Scenario</th><th>Inputs / assumptions</th><th class="n">Today's schedule</th><th class="n">SuryaSetu</th><th class="n">Saving</th><th>Constraints</th><th>Confidence</th><th>Conclusion</th></tr>
    ${r.map(s => `<tr><td><b>${esc(s.id)}</b><br>${esc(s.name)}<br>${pill(s.group)}</td><td class="small">${esc(s.inputs)}${s.assumptions ? "<br><i>" + esc(s.assumptions) + "</i>" : ""}</td>
    <td class="n">${s.baseline ? rs(s.baseline.bill_rs, 2) + "<br><span class='small muted'>" + n(s.baseline.peak_kw, 2) + " kW</span>" : "–"}</td><td class="n">${s.outputs && s.outputs.bill_rs !== undefined ? rs(s.outputs.bill_rs, 2) + "<br><span class='small muted'>" + n(s.outputs.peak_kw, 2) + " kW</span>" : "–"}</td>
    <td class="n">${s.financial_impact ? rs(s.financial_impact.saving_vs_today_rs, 2) : "–"}</td><td class="small">${s.status !== "ok" ? pill(s.status, s.status === "infeasible" ? "bad" : "warn") : ""}${s.constraints && s.constraints.new_peak_kw > 0.05 ? pill("new peak", "warn") : ""}${s.constraints && s.constraints.comfort_slack_k > 0.5 ? pill("comfort", "warn") : ""}</td>
    <td>${esc(s.confidence || "")}</td><td class="small">${esc(s.conclusion)}</td></tr>`).join("")}</table></div>`;
  });
};

VIEWS.invest = async () => {
  if (!S.site) return VIEWS.overview();
  const seg = S.me.user.role;
  view(`${siteBar()}<h1>Investments</h1><p class="sub">Should ${esc(S.site.name)} add solar, a battery or controllers? Annual savings come from 12 representative days (real 2020 weather), not one day scaled up. Equipment is recommended only if NPV &gt; 0, payback &lt; life and it fits your budget.</p>
  <div class="card"><div class="form"><label class="f">Budget for upfront cost (₹)<input id="iv_b" type="number" value="${seg === "residential" ? 150000 : seg === "commercial" ? 3000000 : 15000000}"></label>
  <label class="f">Additional solar (kWp)<input id="iv_k" type="number" placeholder="default"></label><label class="f">Battery (kWh)<input id="iv_bat" type="number" placeholder="default"></label>
  ${seg === "residential" ? `<label class="f">PM Surya Ghar subsidy<select id="iv_pm"><option value="1">I am eligible (CFA applied)</option><option value="0">Not eligible / not applying</option></select></label>` : ""}</div>
  <div class="row" style="margin-top:10px"><button class="btn" id="iv_go">Appraise options</button><span class="small muted">about 20–40 s (72 schedule optimisations)</span></div></div><div id="iv_out" style="margin-top:14px"></div>`);
  bindSiteBar();
  $("#iv_go").onclick = e => busy(e.target, async () => {
    const pm = $("#iv_pm");
    const r = await api("POST", `/api/sites/${S.site.id}/economics`, {budget_rs: $("#iv_b").value, add_kwp: $("#iv_k").value, battery_kwh: $("#iv_bat").value, pm_surya_ghar: pm ? pm.value === "1" : false});
    $("#iv_out").innerHTML = `<div class="card tbl"><h2>Options ${pill("MODELLED", "mod")} ${pill("ASSUMED costs", "ass")}</h2><table><tr><th>Option</th><th class="n">Annual bill</th><th class="n">Annual saving</th><th class="n">Capex</th><th class="n">Subsidy</th><th class="n">NPV</th><th class="n">IRR</th><th class="n">Payback</th><th class="n">Outside comfort band</th><th>Verdict</th></tr>
    ${r.options.map(o => { const a = o.appraisal || {}; return `<tr><td>${esc(o.option)}${o.note ? `<div class="small muted">${esc(o.note)}</div>` : ""}${o.subsidy_note ? `<div class="small muted">${esc(o.subsidy_note)}</div>` : ""}</td><td class="n">${o.annual_bill_rs !== undefined ? rs(o.annual_bill_rs) : "–"}</td><td class="n">${o.annual_saving_rs !== undefined ? rs(o.annual_saving_rs) : "–"}</td><td class="n">${rs(o.capex_rs)}</td><td class="n">${o.subsidy_rs ? rs(o.subsidy_rs) : "–"}</td><td class="n">${a.npv_rs !== undefined ? rs(a.npv_rs) : "–"}</td><td class="n">${a.irr ? n(100 * a.irr, 1) + " %" : "–"}</td><td class="n">${a.simple_payback_years ? n(a.simple_payback_years, 1) + " y" : "–"}</td><td class="n">${o.comfort_kh_y === undefined ? "–" : n(o.comfort_kh_y, 0) + " K·h/y"}</td><td>${a.verdict ? pill(a.verdict, a.recommended ? "ok" : "bad") : ""}</td></tr>`; }).join("")}</table>
    <p class="small muted">${esc(r.method)} ${esc(r.rule)}. Recommended: <b>${esc(r.best || "no hardware option is financially justified")}</b>. Computed in ${r.runtime_s} s.</p></div>
    ${r.sensitivity ? `<div class="card" style="margin-top:14px"><h2>Sensitivity of the highest-NPV option: ${esc(r.highest_npv)}</h2><div class="tbl"><table><tr><th>Parameter</th><th class="n">Low</th><th class="n">NPV at low</th><th class="n">High</th><th class="n">NPV at high</th></tr>${r.sensitivity.map(s => `<tr><td>${esc(s.parameter)}</td><td class="n">${n(s.low_value, 3)}</td><td class="n">${rs(s.npv_low)}</td><td class="n">${n(s.high_value, 3)}</td><td class="n">${rs(s.npv_high)}</td></tr>`).join("")}</table></div></div>` : ""}`;
  });
};

VIEWS.consent = async () => {
  const c = (await api("GET", "/api/consents")).consents;
  const what = {grid_operations: "Forecasting and scheduling your equipment for the transformer (needed for SuryaSetu to work)", settlement: "Bills, savings and rewards", aggregated_reporting: "Your contribution included, pseudonymously, in DISCOM and SLDC aggregates", automation: "Automatic control within your standing permissions", research: "Anonymised research use"};
  view(`<h1>Consent & privacy</h1><p class="sub">Purpose-based consent. The DISCOM sees only pseudonymous, consented aggregates: never your name or appliance activity. Withdrawing automation consent revokes every standing permission at once.</p>
  <div class="card tbl"><table><tr><th>Purpose</th><th>What it allows</th><th>Status</th><th></th></tr>${Object.entries(c).map(([k, v]) => `<tr><td><b>${esc(k)}</b></td><td>${esc(what[k])}</td><td>${v ? pill("granted", "ok") : pill("not granted", "bad")}</td><td><button class="btn ghost" data-p="${k}" data-v="${v ? 0 : 1}">${v ? "Withdraw" : "Grant"}</button></td></tr>`).join("")}</table></div>`);
  document.querySelectorAll("[data-p]").forEach(b => b.onclick = () => busy(b, async () => { await api("POST", "/api/consents", {purpose: b.dataset.p, granted: b.dataset.v === "1"}); go("consent"); }));
};

/* ------------------------------------------------------------------ DISCOM */
VIEWS.network = async () => {
  const o = await api("GET", "/api/discom/overview");
  view(`<h1>Network overview</h1><p class="sub">${esc(o.discom ? o.discom.name : "All DISCOMs")} · demo day ${esc(o.demo_day)} · hierarchy and participating consumers. Values are MODELLED from the demonstration.</p>
  <div class="grid g3">${o.units.map(u => kpi(u.level, esc(u.name), "")).join("")}</div>
  <div class="card tbl" style="margin-top:14px"><h2>Distribution transformers</h2><table><tr><th>DT</th><th>Feeder</th><th class="n">Rating</th><th class="n">Threshold</th><th class="n">Households</th><th class="n">Participating</th><th class="n">Peak unmanaged</th><th class="n">Peak managed</th><th>Status</th><th></th></tr>
  ${o.transformers.map(t => `<tr><td><b>${esc(t.name)}</b></td><td>${esc(t.feeder)}</td><td class="n">${n(t.rating_kva, 0)} kVA</td><td class="n">${n(t.operating_threshold_pct, 0)} %</td><td class="n">${t.households}</td><td class="n">${t.participating}</td><td class="n">${n(t.peak_unmanaged_kw, 1)} kW</td><td class="n">${n(t.peak_managed_kw, 1)} kW</td><td>${pill(t.status, t.status === "ok" ? "ok" : "warn")}</td><td><button class="btn ghost" onclick="go('dt')">Open</button></td></tr>`).join("")}</table>
  <p class="small muted">Data labels: ${Object.entries(o.labels).map(([k, v]) => `${esc(k)}: ${esc(v)}`).join(" · ")}</p></div>`);
};
VIEWS.dt = async () => {
  const d = await api("GET", "/api/discom/transformers/dt_01");
  const tv = d.transformer, p = tv.profiles, s = d.series;
  const thr = tv.threshold_kw, cap = tv.rating_kw;
  view(`<h1>Transformer DT-01</h1><p class="sub">${n(tv.rating_kva, 0)} kVA · operating threshold ${n(tv.operating_threshold_pct, 0)} % (${n(thr, 1)} kW) · ${d.flexibility.devices_theoretical} flexible devices in 150 modelled households (84 real meters reused).</p>
  <div class="grid g6">${kpi("Peak unmanaged", n(p.unmanaged.peak_kw, 1) + " kW", "at " + p.unmanaged.peak_at)}${kpi("Peak managed", n(p.managed.peak_kw, 1) + " kW", "at " + p.managed.peak_at)}
  ${kpi("Peak reduction", n(tv.peak_reduction_kw, 1) + " kW", n(tv.peak_reduction_pct, 1) + " %")}${kpi("Intervals > threshold", p.unmanaged.intervals_above_threshold + " → " + p.managed.intervals_above_threshold, "15-min intervals")}
  ${kpi("Hot-spot (IEC 60076-7)", n(tv.thermal.unmanaged.max_hotspot_c, 1) + " → " + n(tv.thermal.managed.max_hotspot_c, 1) + " °C", "loss of life " + n(tv.thermal.unmanaged.loss_of_life_h, 2) + " → " + n(tv.thermal.managed.loss_of_life_h, 2) + " h")}
  ${kpi("Rebound", tv.rebound.new_peak_created ? "new peak!" : "no new peak", n(tv.rebound.rebound_kwh, 1) + " kWh moved up, max +" + n(tv.rebound.max_rebound_kw, 1) + " kW")}</div>
  <div class="card" style="margin-top:14px"><h2>Loading: baseline, forecast, plan and actual ${pill("MODELLED", "mod")} ${pill("SIMULATED delivery", "sim")}</h2><div id="dtc"></div></div>
  <div class="grid g2" style="margin-top:14px"><div class="card"><h2>Demand forecast (DT level)</h2><div id="fcc"></div><p class="small muted">${esc(d.forecast.model)} · peak P50 ${n(d.forecast.peak_p50_pct, 0)} % / P90 ${n(d.forecast.peak_p90_pct, 0)} % of rating · WAPE vs unmanaged ${n(d.forecast.wape_pct_vs_unmanaged, 1)} %</p></div>
  <div class="card"><h2>Solar: forecast vs actual (sum of 22 PV homes)</h2><div id="pvc"></div></div></div>
  <div class="grid g2" style="margin-top:14px"><div class="card tbl"><h2>Triggers that fired</h2><table><tr><th>Time</th><th>Trigger</th><th>Action</th><th>Outcome</th></tr>${d.triggers.map(f => `<tr><td>${hh(f.block)}</td><td>${esc(f.trigger)} ${esc(f.name)}</td><td>${esc(f.action)}</td><td>${pill(f.outcome.replace("_", " "), f.outcome === "action_executed" ? "ok" : "warn")}${f.fallback_used ? "<br>" + esc(f.fallback_used) : ""}</td></tr>`).join("")}</table></div>
  <div class="card"><h2>What went wrong, and what the system did</h2><ul class="small">${Object.entries(d.script).map(([k, v]) => `<li><b>${esc(k.replace(/_/g, " "))}</b>: ${esc(v)}</li>`).join("")}</ul>
  <p class="small">Flexibility (evening kWh): theoretical ${n(d.flexibility.evening_kwh.theoretical, 1)} → controllable ${n(d.flexibility.evening_kwh.controllable, 1)} → approved plan ${n(d.flexibility.evening_kwh.approved_plan, 1)} → delivered ${n(d.flexibility.evening_kwh.delivered, 1)}.</p></div></div>`);
  const hl = [{y: thr, label: "operating threshold", color: "#b45309"}, {y: cap, label: "rating", color: "#b91c1c"}];
  Charts.line($("#dtc"), {series: [{name: "Unmanaged", values: s.unmanaged, color: "#9aa8b8", dash: "5 3"}, {name: "Planned (day-ahead)", values: s.planned, color: "#0f7a8a", width: 1.4},
    {name: "Actual managed (with failures)", values: s.managed, color: "#1d4e89", width: 2.6}], hlines: hl, shade: [{from: 72, to: 92, color: "#fff4d6"}]});
  Charts.line($("#fcc"), {series: [{name: "Forecast P50", values: d.forecast.total_p50, color: "#1d4e89"}, {name: "Actual unmanaged", values: s.unmanaged, color: "#9aa8b8", dash: "4 3"}],
    bands: [{name: "P10–P90", lo: d.forecast.total_p10, hi: d.forecast.total_p90, color: "#1d4e89"}], hlines: hl});
  Charts.line($("#pvc"), {series: [{name: "PV forecast", values: d.forecast.pv_forecast_kw, color: "#f2a516", dash: "5 3"}, {name: "PV actual (cloud 12–15 h)", values: d.forecast.pv_actual_kw, color: "#c2410c"}]});
};
VIEWS.strategies = async () => {
  const d = await api("GET", "/api/discom/transformers/dt_01");
  const st = d.strategies, ss = d.strategy_series, keys = Object.keys(st);
  view(`<h1>Strategy comparison (same day, same physics)</h1><p class="sub">A no optimisation · B tariff-only timers · C solar-hour local rules · D static schedule · E SuryaSetu (ideal and as executed). Service shortfalls are shown: a lower peak bought by leaving EVs uncharged is not a success.</p>
  <div class="card tbl"><table><tr><th>Strategy</th><th class="n">Peak</th><th class="n">Evening peak</th><th class="n">Intervals > threshold</th><th class="n">kWh > threshold</th><th class="n">Procurement (IEX)</th><th>New peak</th><th class="n">EV energy short</th></tr>
  ${keys.map(k => `<tr><td><b>${esc(k)}</b> · ${esc(st[k].name)}</td><td class="n">${n(st[k].peak_kw, 1)} kW <span class="small muted">${esc(st[k].peak_at)}</span></td><td class="n">${n(st[k].evening_peak_kw, 1)} kW</td><td class="n">${st[k].intervals_above_threshold}</td><td class="n">${n(st[k].kwh_above_threshold, 1)}</td><td class="n">${rs(st[k].procurement_rs)}</td><td>${st[k].new_peak_created ? pill("yes", "bad") : pill("no", "ok")}</td><td class="n">${n(st[k].unmet_service.ev_kwh, 1)} kWh</td></tr>`).join("")}</table></div>
  <div class="card" style="margin-top:14px"><div id="stc"></div></div>
  <div class="card tbl" style="margin-top:14px"><h2>Participation sensitivity (engine runs)</h2><table><tr><th>Share of controllable devices</th><th class="n">Devices</th><th class="n">Peak</th><th class="n">Intervals > threshold</th><th class="n">Evening reduction</th></tr>${Object.entries(d.participation).map(([k, v]) => `<tr><td>${k} %</td><td class="n">${v.devices}</td><td class="n">${n(v.peak_kw, 1)} kW</td><td class="n">${v.intervals_above_threshold}</td><td class="n">${n(v.evening_reduction_kwh, 1)} kWh</td></tr>`).join("")}</table></div>`);
  const col = {A: "#9aa8b8", B: "#c2410c", C: "#f2a516", D: "#7c3aed", E_ideal: "#0f7a8a", E_actual: "#1d4e89", E_intraday_update: "#15803d"};
  Charts.line($("#stc"), {series: keys.map(k => ({name: k, values: ss[k], color: col[k] || "#333", width: k.startsWith("E") ? 2.2 : 1.3, dash: k === "A" ? "5 3" : ""})), hlines: [{y: d.transformer.threshold_kw, label: "threshold", color: "#b45309"}]});
};
VIEWS.events = async () => {
  const e = (await api("GET", "/api/discom/events")).events;
  view(`<h1>Flexibility events</h1><p class="sub">Request a reduction window on a transformer. SuryaSetu checks it against the approved flexibility in the day-ahead plan and returns an OpenADR 2.0b event message. ${pill("SIMULATED", "sim")} Informational: dispatch needs qualification, contracts and authorisation.</p>
  <div class="card"><div class="form"><label class="f">Transformer<select id="e_dt"><option value="dt_01">DT-01</option></select></label><label class="f">From (block 0–95)<input id="e_s" type="number" value="76"></label>
  <label class="f">To (block)<input id="e_e" type="number" value="92"></label><label class="f">Target reduction (kW)<input id="e_k" type="number" value="5"></label></div>
  <div class="row" style="margin-top:8px"><button class="btn" id="e_go">Request event</button><span class="small muted">block 76 = 19:00, 92 = 23:00</span></div><div id="e_out"></div></div>
  <div class="card tbl" style="margin-top:14px"><h2>Event history</h2><table><tr><th>Event</th><th>DT</th><th>Window</th><th class="n">Target</th><th>Status</th><th>Detail</th></tr>${e.map(x => `<tr><td class="small">${esc(x.id)}</td><td>${esc(x.transformer_id)}</td><td>${hh(x.start_block)}–${hh(x.end_block % 96)}</td><td class="n">${n(x.target_kw, 1)} kW</td><td>${esc(x.status)}</td><td class="small">${esc(JSON.stringify(x.json || {}))}</td></tr>`).join("")}</table></div>`);
  $("#e_go").onclick = ev => busy(ev.target, async () => {
    const r = await api("POST", "/api/discom/events", {transformer_id: $("#e_dt").value, start_block: +$("#e_s").value, end_block: +$("#e_e").value, target_kw: +$("#e_k").value});
    $("#e_out").innerHTML = `<p>${pill(r.event.status, /accepted/.test(r.event.status) ? "ok" : "warn")} available ${n(r.event.json.available_kw_mean, 2)} kW on average (${esc(r.event.json.basis)}). ${esc(r.note)}</p><div class="mono">${esc(r.openadr_preview)}</div>`;
  });
};
VIEWS.participation = async () => {
  const p = await api("GET", "/api/discom/participation");
  view(`<h1>Participation</h1><p class="sub">${esc(p.level)}.</p>${Array.isArray(p.households) ? `<div class="card tbl"><table><tr><th>Household (pseudonym)</th><th>Participating</th><th class="n">Evening reduction</th><th>Verifiable</th><th class="n">Reward</th></tr>
  ${p.households.map(h => `<tr><td class="mono" style="background:none;color:inherit;padding:0">${esc(h.household)}</td><td>${h.participating ? pill("yes", "ok") : "no"}</td><td class="n">${n(h.evening_reduction_kwh, 2)} kWh</td><td>${h.verifiable ? "yes" : pill("meter gap", "warn")}</td><td class="n">${rs(h.reward_rs, 2)}</td></tr>`).join("")}</table></div>` : `<div class="card">${p.participating} of ${p.households} households participate. Household rows are withheld in this mode (public-safe or no local household data).</div>`}`);
};
VIEWS.report = async () => {
  const r = await api("GET", "/api/discom/report");
  const c = r.consumers, cs = r.discom.cases;
  view(`<div class="row"><h1 style="margin:0">DISCOM report</h1><span class="sp"></span><button class="btn" id="rp_go">Generate auditable report</button></div><div id="rp_out"></div><p class="sub">Estimates and verified (simulated) results are separate. Energy value is the change in DT import priced at the marginal purchase price (IEX DAM hourly mean); shifted kWh are never priced at a spread. Capacity deferral is credited only with a stated augmentation plan (none supplied).</p>
  <div class="grid g4">${kpi("Planned evening reduction", n(r.estimates_vs_verified.estimate.planned_evening_reduction_kwh, 1) + " kWh", "estimate")}${kpi("Delivered evening reduction", n(r.estimates_vs_verified.verified.delivered_evening_kwh, 1) + " kWh", r.estimates_vs_verified.verified.basis)}
  ${kpi("Procurement change", rs(r.discom.procurement_change_rs_day, 0) + "/day", r.discom.procurement_basis)}${kpi("Customer bills change", rs(c.bill_change_rs, 0) + "/day", c.participating + " participating households · " + c.tariff_label)}</div>
  <div class="card tbl" style="margin-top:14px"><h2>Programme economics, DT-01 (5-year cash-flow model) ${pill("ASSUMED", "ass")}</h2><table><tr><th>Line (₹/year)</th>${["low", "base", "high"].map(k => `<th class="n">${k}</th>`).join("")}</tr>
  ${[["Qualifying days", x => x.assumptions.qualifying_days, 0], ["Energy (procurement) value", x => x.energy_value_rs_y], ["Incentives (verified kWh)", x => -x.incentives_rs_y], ["Retail revenue change", x => x.retail_revenue_change_rs_y], ["Operating cost", x => -x.annual_operating_cost_rs], ["Net per year", x => x.net_rs_y], ["Capex (hardware + integration)", x => -x.capex_rs], ["NPV (5 y)", x => x.npv_rs]].map(([l, f, d]) => `<tr><td>${l}</td>${["low", "base", "high"].map(k => `<td class="n">${d === 0 ? f(cs[k]) : rs(f(cs[k]))}</td>`).join("")}</tr>`).join("")}</table>
  <p class="small muted">${esc(cs.base.double_counting_rule)}. Capacity: ${esc(typeof cs.base.capacity === "string" ? cs.base.capacity : JSON.stringify(cs.base.capacity))}.</p></div>
  <div class="grid g2" style="margin-top:14px"><div class="card"><h2>Consumers</h2><p>Participants' daily saving: median ${rs(c.participant_saving_rs.median, 2)}, best ${rs(c.participant_saving_rs.max, 2)}, worst ${rs(c.participant_saving_rs.min, 2)} · non-participants unaffected (max change ${rs(c.non_participant_bill_change_max_rs, 2)}) · rewards ${rs(c.rewards_total_rs, 2)} at ₹${c.reward_rs_per_kwh}/verified kWh.</p></div>
  <div class="card"><h2>Emissions</h2><p>Net energy change ${n(r.emissions.net_energy_change_kwh, 2)} kWh → ${n(r.emissions.flat_factor_tco2.base * 1000, 2)} kg CO₂ (weighted average factor; range ${n(r.emissions.flat_factor_tco2.low * 1000, 2)} to ${n(r.emissions.flat_factor_tco2.high * 1000, 2)} kg). Time-varying estimate: ${r.emissions.time_varying_tco2 === null ? "not computed" : n(r.emissions.time_varying_tco2 * 1000, 2) + " kg"}.</p><p class="small muted">${esc(r.emissions.method)}</p></div></div>
  <div class="card" style="margin-top:14px"><h2>Measurement & verification</h2><p class="small">${esc(r.mv.method)} · household-verified evening ${n(r.mv.household_verified_evening_kwh, 1)} kWh · unverifiable homes: ${esc(r.mv.unverifiable_homes.join(", "))} (meter gap: ${n(r.data_quality.home_7.completeness_pct, 0)} % complete).</p></div>`);
  bindNetworkReport();
};

/* ------------------------------------------------------------------ SLDC */
VIEWS.sldc = async () => {
  const r = await api("GET", "/api/sldc/report");
  const rep = r.report, tb = rep.time_blocks;
  view(`<h1>Aggregated flexibility report</h1><p class="sub">${esc(rep.area)} · ${esc(rep.window)} · confidence ${esc(rep.confidence.level)} (${esc(rep.confidence.basis)}).</p><div class="banner">${esc(rep.status)}</div>
  <div class="grid g3">${kpi("Approved (expected)", n(rep.expected_mwh * 1000, 1) + " kWh", "day-ahead plan")}${kpi("Delivered", n(rep.delivered_mwh * 1000, 1) + " kWh", "SIMULATED")}${kpi("Delivery ratio", rep.delivery_ratio === null ? "–" : n(100 * rep.delivery_ratio, 0) + " %", "failures, overrides, outage included")}</div>
  <div class="card" style="margin-top:14px"><div id="slc"></div></div>
  <div class="card tbl" style="margin-top:14px"><h2>Time-block availability (15-min blocks)</h2><table><tr><th>Block</th><th>Time</th><th class="n">Theoretical</th><th class="n">Controllable</th><th class="n">Approved</th><th class="n">Delivered</th></tr>${tb.map(b => `<tr><td>${b.block}</td><td>${b.time}</td><td class="n">${n(b.theoretical_kw, 1)}</td><td class="n">${n(b.controllable_kw, 1)}</td><td class="n">${n(b.approved_kw, 2)}</td><td class="n">${n(b.delivered_kw, 2)}</td></tr>`).join("")}</table></div>
  <div class="card" style="margin-top:14px"><h2>OpenADR 2.0b report (message preview) ${pill("PROTOCOL ENCODER", "sim")}</h2><div class="mono">${esc(r.openadr_report_preview)}</div></div>`);
  Charts.line($("#slc"), {series: [{name: "Controllable", values: tb.map(b => b.controllable_kw), color: "#9aa8b8"}, {name: "Approved", values: tb.map(b => b.approved_kw), color: "#0f7a8a"}, {name: "Delivered", values: tb.map(b => b.delivered_kw || 0), color: "#1d4e89", width: 2.4}], title: "flexibility by block"});
};
VIEWS.sldc_events = async () => {
  const r = await api("GET", "/api/sldc/report");
  view(`<h1>Event history</h1><div class="card tbl"><table><tr><th>Event</th><th>Date</th><th>Window</th><th class="n">Target</th><th>Status</th></tr>${r.events.map(e => `<tr><td class="small">${esc(e.id)}</td><td>${esc(e.target_date)}</td><td>${hh(e.start_block)}–${hh(e.end_block % 96)}</td><td class="n">${n(e.target_kw, 1)} kW</td><td>${esc(e.status)}</td></tr>`).join("")}</table></div>
  <div class="card tbl" style="margin-top:14px"><h2>Geographical aggregation</h2><table><tr><th>Area</th><th class="n">Feeders</th><th class="n">DTs</th><th class="n">Approved</th><th class="n">Delivered</th></tr>${r.geography.map(g => `<tr><td>${esc(g.area)}</td><td class="n">${g.feeders}</td><td class="n">${g.transformers}</td><td class="n">${n(g.approved_mwh * 1000, 1)} kWh</td><td class="n">${n(g.delivered_mwh * 1000, 1)} kWh</td></tr>`).join("")}</table></div>`);
};

/* ------------------------------------------------------------------ admin */
VIEWS.admin = async () => {
  const a = await api("GET", "/api/admin/overview");
  view(`<h1>Platform</h1><p class="sub">Demo built ${esc(a.demo_built)}.</p><div class="grid g4">${Object.entries(a.counts).filter(([k, v]) => v).map(([k, v]) => kpi(k.replace(/_/g, " "), v.toLocaleString("en-IN"), "")).join("")}</div>
  <div class="card tbl" style="margin-top:14px"><h2>Users</h2><table><tr><th>Username</th><th>Role</th><th>Organisation / customer</th><th>Demo</th></tr>${a.users.map(u => `<tr><td>${esc(u.username)}</td><td>${esc(u.role)}</td><td>${esc(u.org_id || u.customer_id)}</td><td>${u.demo ? pill("demo", "sim") : ""}</td></tr>`).join("")}</table></div>`);
};
VIEWS.connectors = async () => {
  const a = await api("GET", "/api/admin/overview");
  view(`<h1>Connectors & integrations</h1><p class="sub">Every integration is labelled: PROTOCOL ENCODER (real message format, no device), MOCK (same contract, synthetic responses) or REAL DATA FILE. No live utility, OEM or device connection exists in this build.</p>
  <div class="card tbl"><h2>Integration contracts</h2><table><tr><th>Type</th><th>Standard</th><th>Payload</th><th>Adapter</th><th>Fallback</th></tr>${Object.entries(a.integrations).map(([k, v]) => `<tr><td><b>${esc(k)}</b></td><td class="small">${esc(v.contract.standard)}</td><td class="small">${esc(v.contract.payload)}</td><td>${pill(v.adapter.label, "sim")}</td><td class="small">${esc(v.contract.fallback)}</td></tr>`).join("")}</table></div>
  <div class="card tbl" style="margin-top:14px"><h2>Site connectors (health)</h2><table><tr><th>Connector</th><th>Site</th><th>Kind</th><th>Mode</th><th>Status</th><th></th></tr>${a.connectors.map(c => `<tr><td class="small">${esc(c.id)}</td><td>${esc(c.site_id)}</td><td>${esc(c.kind)}</td><td>${pill(c.mode, "sim")}</td><td>${pill(c.status, c.status === "online" ? "ok" : "bad")}</td><td><button class="btn ghost" data-c="${c.id}" data-s="${c.status === "online" ? "offline" : "online"}">Set ${c.status === "online" ? "offline" : "online"}</button></td></tr>`).join("")}</table></div>`);
  document.querySelectorAll("[data-c]").forEach(b => b.onclick = () => busy(b, async () => { await api("POST", `/api/admin/connectors/${b.dataset.c}`, {status: b.dataset.s}); toast("Connector status changed: commands through it are now " + (b.dataset.s === "online" ? "allowed" : "blocked at the compatibility step")); go("connectors"); }));
};
VIEWS.triggers = async () => {
  const a = await api("GET", "/api/admin/overview");
  view(`<h1>Trigger catalogue</h1><p class="sub">${a.triggers.length} configurable triggers with threshold, hysteresis (clear level), minimum duration, cooldown, priority, action, permission requirement, notification and failure fallback. Every firing is audited.</p>
  <div class="card tbl"><table><tr><th>ID</th><th>Name</th><th>Condition</th><th>Hysteresis / duration</th><th class="n">Priority</th><th>Action</th><th>Permission</th><th>Fallback</th></tr>${a.triggers.map(t => `<tr><td><b>${esc(t.id)}</b></td><td>${esc(t.name)}<div class="small muted">${esc(t.description)}</div></td><td class="small">${esc(t.signal)} ${esc(t.op)} ${t.threshold}</td><td class="small">clear ${t.clear ?? t.threshold} · ${t.min_blocks}×15 min · cooldown ${t.cooldown_blocks}</td><td class="n">${t.priority}</td><td>${esc(t.action)}</td><td>${esc(t.permission)}</td><td class="small">${esc(t.fallback)}</td></tr>`).join("")}</table></div>`);
};
VIEWS.audit = async () => {
  const a = (await api("GET", "/api/admin/audit")).audit;
  view(`<h1>Audit log</h1><p class="sub">Latest ${a.length} entries: logins, data imports, approvals, permissions, commands, overrides, emergency stops, denied access.</p><div class="card tbl"><table><tr><th>Time</th><th>Actor</th><th>Action</th><th>Object</th><th>Outcome</th><th>Detail</th></tr>${a.map(x => `<tr><td class="small">${new Date(x.at * 1000).toLocaleString()}</td><td>${esc(x.actor)}</td><td>${esc(x.action)}</td><td class="small">${esc(x.object || "")}</td><td>${pill(x.outcome, x.outcome === "ok" || x.outcome === "executed" ? "ok" : "warn")}</td><td class="small">${esc(x.detail ? JSON.stringify(x.detail).slice(0, 160) : "")}</td></tr>`).join("")}</table></div>`);
};
VIEWS.faults = async () => {
  view(`<h1>Simulated faults</h1><p class="sub">Inject device faults into the SIMULATED device bus to test the automation pipeline: <b>no_ack</b> (no acknowledgement → retries → fail-safe release), <b>no_response</b> (acknowledged but no load change → verification fails), <b>late_ack</b> (succeeds on retry).</p>
  <div class="card"><div class="form"><label class="f">Asset id<input id="f_a" value="ast_meena_3"></label><label class="f">Fault<select id="f_t"><option>no_ack</option><option>no_response</option><option>late_ack</option></select></label></div>
  <div class="row" style="margin-top:8px"><button class="btn" id="f_go">Inject</button><button class="btn ghost" id="f_clr">Clear all faults</button></div><div id="f_out" class="small" style="margin-top:8px"></div></div>`);
  $("#f_go").onclick = e => busy(e.target, async () => { const r = await api("POST", "/api/admin/device-faults", {faults: {[$("#f_a").value]: $("#f_t").value}}); $("#f_out").textContent = JSON.stringify(r.faults) + " · " + r.label; });
  $("#f_clr").onclick = e => busy(e.target, async () => { const r = await api("POST", "/api/admin/device-faults", {faults: {}}); $("#f_out").textContent = "cleared"; });
};


/* ------------------------------------------------------------------ V2: network & feeders (multi-DT) */
function riskPill(r) { return pill(`${r.band} ${n(r.score, 0)}`, r.band === "high" ? "bad" : r.band === "medium" ? "warn" : "ok"); }
VIEWS.grid = async () => {
  const [tr, tx] = await Promise.all([api("GET", "/api/network/tree"), api("GET", "/api/network/transformers?series=1")]);
  S.tx = tx.transformers; S.sel = S.sel || new Set([S.tx[0].id]);
  const node = u => `<li><span class="lvl">${esc(u.level)}</span><b>${esc(u.name)}</b>${u.children && u.children.length ? `<ul>${u.children.map(node).join("")}</ul>` : ""}
    ${u.feeders ? `<ul>${u.feeders.map(f => `<li><span class="lvl">feeder</span><button data-f="${f.id}">${esc(f.name)}</button><ul>${f.transformers.map(t => `<li><span class="lvl">DT</span><button data-t="${t.id}" class="${S.sel.has(t.id) ? "on" : ""}">${esc(t.name)} · ${n(t.rating_kva, 0)} kVA</button> ${pill(t.risk + " " + n(t.risk_score, 0), t.risk === "high" ? "bad" : t.risk === "medium" ? "warn" : "ok")}</li>`).join("")}</ul></li>`).join("")}</ul>` : ""}</li>`;
  view(`<h1>Network & feeders</h1><p class="sub">DISCOM → circle → division → subdivision → feeder → distribution transformer. Feeder F-1 carries DT-01 (the 150-household platform demonstration); feeder F-2 carries three DTs computed by the Stage 4B feeder engine with a shared head limit. ${pill("MODELLED / SIMULATED", "sim")} Active power only: no voltage or losses.</p>
  <div class="grid g2"><div class="card tree"><h2 style="margin-top:0">Hierarchy</h2><ul>${tr.roots.map(node).join("")}</ul><p class="small muted">Click DTs to select several for comparison; click a feeder to open its head view.</p></div>
  <div class="card"><h2 style="margin-top:0">Transformers ranked by risk</h2><div class="tbl" style="overflow-x:auto"><table><tr><th>#</th><th>DT</th><th class="n">kVA</th><th class="n">Peak loading</th><th class="n">&gt; 80 %</th><th class="n">Hot-spot</th><th class="n">Evening flex</th><th>Risk</th></tr>
  ${S.tx.map(t => `<tr><td>${t.risk_rank}</td><td><b>${esc(t.name)}</b><div class="small muted">${t.feeder_id === "fd_f2" ? "feeder engine" : "platform demo"}</div></td><td class="n">${n(t.rating_kva, 0)}</td><td class="n">${n(t.peak_loading_pct, 0)} %</td><td class="n" style="white-space:nowrap">${t.intervals_above_80} → ${t.intervals_above_80_managed}</td><td class="n" style="white-space:nowrap">${n(t.max_hotspot_c, 0)} → ${n(t.max_hotspot_managed_c, 0)} °C</td><td class="n">${n(t.evening_flex_kwh, 1)} kWh</td><td style="white-space:nowrap">${riskPill(t.risk)}</td></tr>`).join("")}</table></div>
  <p class="small muted">${esc(S.tx[0].risk.basis)}. Forecast basis differs by DT (see the transformer rows' engine).</p></div></div>
  <div class="card" style="margin-top:14px"><div class="row"><h2 style="margin:0">Compare selected transformers</h2><span class="sp"></span><button class="btn ghost" id="cmp_go">Compare (${S.sel.size})</button></div><div id="cmp_out" class="small muted">Select DTs in the hierarchy.</div></div>
  <div class="card" style="margin-top:14px" id="fd_card"><div class="row"><h2 style="margin:0">Feeder F-2 head (coincident)</h2><span class="sp"></span><label class="f" style="flex-direction:row;align-items:center;gap:6px">What-if head capacity (kVA)<input id="fd_kva" type="number" value="331.5" step="10" style="width:90px"></label><button class="btn ghost" id="fd_go">Re-check</button></div><div id="fd_out"></div></div>`);
  document.querySelectorAll("[data-t]").forEach(b => b.onclick = () => { S.sel.has(b.dataset.t) ? S.sel.delete(b.dataset.t) : S.sel.add(b.dataset.t); b.classList.toggle("on"); $("#cmp_go").textContent = `Compare (${S.sel.size})`; });
  document.querySelectorAll("[data-f]").forEach(b => b.onclick = () => b.dataset.f === "fd_f2" ? feeder() : toast("Feeder F-1 carries only DT-01 in this demonstration; its head limit is NOT_COMPUTED."));
  $("#cmp_go").onclick = e => busy(e.target, async () => {
    if (!S.sel.size) return toast("Select at least one DT.");
    const r = await api("POST", "/api/network/compare", {ids: [...S.sel]});
    const cols = ["#1d4e89", "#c2410c", "#0f7a8a", "#7c3aed", "#15803d", "#b45309"];
    $("#cmp_out").innerHTML = `<div id="cmp_c"></div><p class="small muted">${esc(r.note)}</p>`;
    Charts.line($("#cmp_c"), {unit: "% of rating", series: r.transformers.flatMap((t, i) => [{name: `${t.name} unmanaged`, values: t.unmanaged_kw.map(v => v / (t.rating_kva * 0.8) * 100), color: cols[i % 6], dash: "4 3", width: 1.2}, {name: `${t.name} managed`, values: t.managed_kw.map(v => v / (t.rating_kva * 0.8) * 100), color: cols[i % 6], width: 2.2}]), hlines: [{y: 80, label: "80 % screening threshold", color: "#b45309"}]});
  });
  const feeder = () => busy($("#fd_go"), async () => {
    const f = await api("GET", `/api/network/feeders/fd_f2?head_kva=${+$("#fd_kva").value}`);
    if (f.status === "NOT_COMPUTED") { $("#fd_out").innerHTML = `<p>${esc(f.reason)}</p>`; return; }
    const st = f.strategies, ks = Object.keys(st);
    $("#fd_out").innerHTML = `<div id="fd_c"></div><div class="tbl"><table><tr><th>Strategy</th><th class="n">Head peak</th><th class="n">Sum of DT peaks</th><th class="n">Diversity</th><th class="n">Intervals over limit</th><th class="n">Max exceedance</th><th class="n">Rebound</th><th class="n">AC band used</th><th>All limits met</th></tr>
      ${ks.map(k => `<tr><td>${esc(k)}</td><td class="n">${n(st[k].head_peak_kw, 1)} kW</td><td class="n">${n(st[k].sum_of_dt_peaks_kw, 1)} kW</td><td class="n">${n(st[k].diversity_factor, 3)}</td><td class="n">${st[k].head_intervals_above_limit}</td><td class="n">${n(st[k].head_exceedance_kw_max, 1)} kW</td><td class="n">${n(st[k].rebound_kwh, 1)} kWh</td><td class="n">${n(st[k].ac_kelvin_blocks / 4, 0)} K·h</td><td>${st[k].all_limits_met ? pill("yes", "ok") : pill("no", "bad")}</td></tr>`).join("")}</table></div>
      <p><b>Verdict.</b> ${esc(f.verdict)}</p>${f.what_if ? `<p class="small">What-if ${n(f.what_if.head_capacity_kva, 1)} kVA (${n(f.what_if.limit_kw, 1)} kW): unmanaged over the limit in ${f.what_if.baseline.intervals_above} intervals (max ${n(f.what_if.baseline.exceedance_kw_max, 1)} kW); independent SuryaSetu ${f.what_if.independent.intervals_above} (max ${n(f.what_if.independent.exceedance_kw_max, 1)} kW). ${esc(f.what_if.note)}.</p>` : ""}
      <p class="small muted">${esc(f.method)} ${esc(f.label)}</p>`;
    Charts.line($("#fd_c"), {series: ks.map((k, i) => ({name: k, values: st[k].head_kw, color: ["#9aa8b8", "#0f7a8a", "#1d4e89"][i], dash: k === "baseline" ? "5 3" : "", width: k === "coordinated" ? 2.4 : 1.4})), hlines: [{y: f.head_limit_kw, label: "configured head limit", color: "#b91c1c"}].concat(f.what_if && Math.abs(f.what_if.limit_kw - f.head_limit_kw) > 0.5 ? [{y: f.what_if.limit_kw, label: "what-if limit", color: "#b45309"}] : [])});
  });
  $("#fd_go").onclick = feeder; feeder();
};

/* ------------------------------------------------------------------ V2: admin */
VIEWS.ami = async () => {
  const st = await api("GET", "/api/integrations/status"), a = st.ami;
  view(`<h1>AMI / MDMS integration</h1><div class="banner">Mode <b>${esc(a.mode_label)}</b>. SuryaSetu never talks to meters or the Head-End System: it ingests an authorised MDMS export (REST, file batch or event push) agreed with the DISCOM / AMISP. Mode A (real integration) is not configured in this build.</div>
  <div class="grid g4">${kpi("Last reading", a.last_successful_reading ? esc(a.last_successful_reading.slice(0, 16)) : "–", "interval end")}${kpi("Data latency", a.latency_h === null || a.latency_h === undefined ? "–" : n(a.latency_h, 0) + " h", "demo file dates are 2020")}${kpi("Missing intervals", a.missing_interval_pct === null || a.missing_interval_pct === undefined ? "–" : n(a.missing_interval_pct, 2) + " %", "after VEE")}${kpi("Mapping errors", (a.mapping_errors || []).length, "meters with no site")}</div>
  <div class="card" style="margin-top:14px"><h2>Interface contract</h2><dl class="kv small"><dt>Interface</dt><dd>${esc(a.contract.interface)}</dd><dt>Standards</dt><dd>${esc(a.contract.standard)}</dd><dt>Fields</dt><dd>${esc(a.contract.payload)}</dd><dt>Optional</dt><dd>${esc(a.contract.optional.join(", "))}: ${esc(a.contract.note)}</dd><dt>Fallback</dt><dd>${esc(a.contract.fallback)}</dd><dt>Authentication</dt><dd>${esc(a.authentication)}</dd></dl></div>
  <div class="card" style="margin-top:14px"><div class="row"><h2 style="margin:0">Ingest an MDMS export</h2><span class="sp"></span><button class="btn ghost" id="am_s">Load demonstration file</button><button class="btn" id="am_go">Validate and ingest</button></div>
  <textarea id="am_csv" placeholder="consumer_id,meter_id,interval_start,interval_min,import_kwh,export_kwh,..."></textarea><div id="am_out"></div></div>
  <div class="card tbl" style="margin-top:14px"><h2>Error log</h2>${(a.error_log || []).length ? `<ul>${a.error_log.map(e => `<li>${esc(e)}</li>`).join("")}</ul>` : `<p class="muted">No errors.</p>`}${(a.mapping_errors || []).length ? `<h3>Mapping errors</h3><table><tr><th>Meter</th><th class="n">Rows</th><th>Reason</th></tr>${a.mapping_errors.map(m => `<tr><td>${esc(m.meter_id)}</td><td class="n">${m.rows}</td><td>${esc(m.reason)}</td></tr>`).join("")}</table>` : ""}</div>`);
  $("#am_s").onclick = e => busy(e.target, async () => { const r = await api("GET", "/api/integrations/mdms/sample"); $("#am_csv").value = r.csv; toast(r.label); });
  $("#am_go").onclick = e => busy(e.target, async () => {
    const r = await api("POST", "/api/integrations/mdms/ingest", {csv: $("#am_csv").value});
    $("#am_out").innerHTML = `<p>${pill(r.status, r.status === "online" ? "ok" : "bad")} batch ${esc(r.batch || "")} · ${esc(r.note || "")}</p>${r.meters.map(m => `<div class="card" style="margin-top:8px"><b>${esc(m.meter_id)}</b> → ${esc(m.site_id)} · ${m.stored} intervals stored · completeness ${n(m.completeness_pct, 1)} % · flags ${esc(JSON.stringify(m.flags))} · VEE ${esc(JSON.stringify(m.vee_counts))}<div class="small muted">Issues: ${(m.issues || []).map(i => esc(typeof i === "string" ? i : (i.check || i.name || "") + " " + (i.count ?? i.n ?? ""))).join(", ") || "none"} · optional fields present: ${esc(m.optional_fields_present.join(", "))}</div></div>`).join("")}${r.mapping_errors.length ? `<p class="small">${pill("mapping errors", "warn")} ${r.mapping_errors.map(m => esc(m.meter_id + ": " + m.reason)).join("; ")}</p>` : ""}${(r.errors || []).length ? `<p>${esc(r.errors.join("; "))}</p>` : ""}`;
  });
};
VIEWS.keys = async () => {
  const k = (await api("GET", "/api/admin/api-keys")).keys;
  view(`<h1>API credentials</h1><p class="sub">Keys let an authorised system (for example an AMISP's MDMS) push data. A key is shown once; only its SHA-256 hash is stored. Scope: <code>mdms:ingest</code>.</p>
  <div class="card"><div class="row"><label class="f">Name<input id="k_n" placeholder="e.g. AMISP sandbox"></label><button class="btn" id="k_go">Create key</button></div><div id="k_out"></div></div>
  <div class="card tbl" style="margin-top:14px"><table><tr><th>Name</th><th>Scope</th><th>Created</th><th>Last used</th><th>Status</th><th></th></tr>${k.map(x => `<tr><td>${esc(x.name)}</td><td>${esc(x.scope)}</td><td class="small">${new Date(x.created_at * 1000).toLocaleString()} by ${esc(x.created_by)}</td><td class="small">${x.last_used ? new Date(x.last_used * 1000).toLocaleString() : "never"}</td><td>${x.revoked_at ? pill("revoked", "bad") : pill("active", "ok")}</td><td>${x.revoked_at ? "" : `<button class="btn ghost" data-kr="${x.id}">Revoke</button>`}</td></tr>`).join("") || `<tr><td colspan=6 class="muted">No keys.</td></tr>`}</table></div>`);
  $("#k_go").onclick = e => busy(e.target, async () => { const r = await api("POST", "/api/admin/api-keys", {name: $("#k_n").value, scope: "mdms:ingest"}); $("#k_out").innerHTML = `<p>Copy it now; it will not be shown again:</p><div class="mono">${esc(r.key)}</div>`; });
  document.querySelectorAll("[data-kr]").forEach(b => b.onclick = () => busy(b, async () => { await api("POST", `/api/admin/api-keys/${b.dataset.kr}/revoke`); go("keys"); }));
};
VIEWS.models = async () => {
  const [m, c] = await Promise.all([api("GET", "/api/admin/models"), api("GET", "/api/admin/simulation-config")]);
  view(`<h1>Models & simulation configuration</h1><div class="card tbl"><h2>Model versions</h2><table><tr><th>Model</th><th>Source file</th><th>Role</th><th>Evidence</th><th>Version (SHA-256)</th></tr>${m.models.map(x => `<tr><td>${esc(x.model)}</td><td class="small">${esc(x.file)}</td><td>${esc(x.role)}</td><td class="small">${esc(x.evidence)}</td><td class="small mono" style="background:none;color:inherit;padding:0">${esc(x.sha256)}</td></tr>`).join("")}</table><p class="small muted">Demo built ${esc(m.demo_built)}.</p></div>
  <div class="card" style="margin-top:14px"><h2>Simulation configuration</h2><dl class="kv small"><dt>Demo day</dt><dd>${esc(c.demo_day)}</dd><dt>DT-01</dt><dd>${esc(JSON.stringify(c.dt01))}</dd><dt>Feeder F-2 config</dt><dd>${esc(c.feeder_f2)}</dd><dt>Behaviour script</dt><dd>${esc(JSON.stringify(c.demo_script)).slice(0, 600)}</dd></dl></div>
  <div class="card tbl" style="margin-top:14px"><h2>Data provenance classes</h2><table>${Object.entries(c.provenance.classes).map(([k, v]) => `<tr><td><b>${esc(k)}</b></td><td>${esc(v)}</td></tr>`).join("")}</table><p class="small">${esc(c.provenance.rule)}</p></div>`);
};
VIEWS.dq = async () => {
  const [d, c] = await Promise.all([api("GET", "/api/admin/data-quality"), api("GET", "/api/admin/consents")]);
  view(`<h1>Data quality & consent</h1><div class="card tbl"><h2>Data-quality alerts</h2>${d.alerts.length ? `<table><tr><th>Site</th><th class="n">GOOD %</th><th class="n">Rejected or missing</th><th>Severity</th></tr>${d.alerts.map(a => `<tr><td>${esc(a.site_id)}</td><td class="n">${n(a.good_pct, 1)}</td><td class="n">${a.rejected_or_missing}</td><td>${pill(a.severity, a.severity === "high" ? "bad" : "warn")}</td></tr>`).join("")}</table>` : `<p class="muted">No alerts.</p>`}
  <h3>Flags by site</h3><table><tr><th>Site</th><th>Flags</th></tr>${Object.entries(d.sites).map(([k, v]) => `<tr><td>${esc(k)}</td><td class="small">${esc(JSON.stringify(v))}</td></tr>`).join("")}</table></div>
  <div class="card tbl" style="margin-top:14px"><h2>Consent records</h2><p class="small muted">${esc(c.note)}</p><table><tr><th>Customer (pseudonym)</th><th>Purpose</th><th>Granted</th><th>When</th><th>By</th></tr>${c.consents.slice(0, 80).map(x => `<tr><td class="small">${esc(x.customer)}</td><td>${esc(x.purpose)}</td><td>${x.granted ? pill("yes", "ok") : pill("no", "bad")}</td><td class="small">${new Date(x.at * 1000).toLocaleString()}</td><td class="small">${esc(x.actor)}</td></tr>`).join("")}</table></div>`);
};
VIEWS.support = async () => {
  view(`<h1>Customer support</h1><p class="sub">Look up a site's recent commands, permissions and connectors to answer a customer's question. No personal data, no device control.</p><div class="card"><div class="row"><label class="f">Site id<input id="su_s" value="sit_meena"></label><button class="btn" id="su_go">Look up</button></div><div id="su_out"></div></div>`);
  $("#su_go").onclick = e => busy(e.target, async () => {
    const r = await api("GET", `/api/admin/support/${encodeURIComponent($("#su_s").value)}`);
    $("#su_out").innerHTML = `<p><b>${esc(r.site.name)}</b> · ${esc(r.site.segment)} · ${esc(r.note)}</p><div class="tbl"><table><tr><th>Command</th><th>Asset</th><th>Status</th><th>When</th></tr>${r.commands.map(c => `<tr><td class="small">${esc(c.id)}</td><td>${esc(c.asset_id)}</td><td>${pill(c.status, c.status === "executed" ? "ok" : "warn")}</td><td class="small">${new Date(c.created_at * 1000).toLocaleString()}</td></tr>`).join("") || `<tr><td colspan=4 class="muted">No commands.</td></tr>`}</table></div><p class="small">Permissions: ${r.rules.map(x => esc(x.asset_id + " " + x.status)).join(", ") || "none"} · connectors: ${r.connectors.map(x => esc(x.kind + " " + x.status)).join(", ") || "none"}</p>`;
  });
};


/* ------------------------------------------------------------------ V2: auditable report + pricing */
function bindNetworkReport() {
  const b = $("#rp_go"); if (!b) return;
  b.onclick = () => busy(b, async () => {
    const r = await api("POST", "/api/network/report", {scope: "Demo Sub-division 3"});
    const url = URL.createObjectURL(new Blob([r.markdown], {type: "text/markdown"}));
    $("#rp_out").innerHTML = `<div class="card" style="margin:10px 0"><b>Report generated</b> · scope ${esc(r.scope)} · SHA-256 <span class="small">${esc(r.sha256)}</span> · recorded in the audit log.
      <div class="row" style="margin-top:6px"><a class="btn ghost" href="${url}" download="suryasetu_discom_report.md">Download (Markdown)</a></div>
      <details style="margin-top:6px"><summary>Preview</summary><pre style="white-space:pre-wrap;font-size:12px">${esc(r.markdown)}</pre></details></div>`;
  });
}
VIEWS.pricing = async () => {
  const f = (await api("GET", "/api/business/pricing")).fields;
  view(`<h1>Pricing & unit-economics calculator</h1><div class="banner">SuryaSetu has no published prices. Every input below is yours, and the result is labelled as calculated from your assumptions. Leave nothing blank: the calculator does not fill gaps.</div>
  <div class="card"><div class="form">${Object.entries(f).map(([k, x]) => `<label class="f" title="${esc(x.help)}">${esc(x.help)}${x.kind === "text" ? `<select id="pc_${k}"><option>residential</option><option>commercial</option><option>industrial</option><option>DISCOM programme</option></select>` : `<input id="pc_${k}" type="number" min="0" step="any">`}</label>`).join("")}</div>
  <div class="row" style="margin-top:10px"><button class="btn" id="pc_go">Calculate</button><span class="small muted">Tip: for the customer's annual saving use the measured or modelled figure from that customer's plan, not a hoped-for one.</span></div></div><div id="pc_out" style="margin-top:14px"></div>`);
  $("#pc_go").onclick = e => busy(e.target, async () => {
    const body = {}; Object.keys(f).forEach(k => { body[k] = $("#pc_" + k).value; });
    const r = await api("POST", "/api/business/pricing", body), x = r.results;
    const v = (a, fmt) => a === null || a === undefined ? "–" : fmt(a);
    $("#pc_out").innerHTML = `<div class="grid g4">${kpi("ARR", rs(x.arr_rs, 0), r.inputs.sites + " sites")}${kpi("Gross margin", v(x.gross_margin_pct, a => n(a, 0) + " %"), rs(x.gross_margin_per_site_month_rs, 0) + " per site-month")}${kpi("Lifetime value", rs(x.lifetime_value_rs, 0), n(x.expected_lifetime_months, 0) + " months expected life")}${kpi("Payback", v(x.payback_months, a => n(a, 1) + " months"), "LTV/CAC " + v(x.ltv_to_cac, a => n(a, 2)))}</div>
    <div class="card" style="margin-top:10px"><b>Customer side.</b> Annual fee = ${v(x.customer_fee_share_of_saving_pct, a => n(a, 0) + " %")} of the customer's annual saving; customer keeps ${rs(x.customer_net_benefit_year_rs, 0)} a year.
    ${r.warnings.length ? `<ul>${r.warnings.map(w => `<li>${pill("warning", "warn")} ${esc(w)}</li>`).join("")}</ul>` : ""}</div>
    <div class="card tbl" style="margin-top:10px"><h2>Sensitivity (each input −20 % / +20 %)</h2><table><tr><th>Input</th><th class="n">LTV −20 %</th><th class="n">LTV +20 %</th><th class="n">Payback −20 %</th><th class="n">Payback +20 %</th></tr>
    ${Object.entries(r.sensitivity_20pct).map(([k, s]) => `<tr><td>${esc(k.replace(/_/g, " "))}</td><td class="n">${s["x0.8"] ? rs(s["x0.8"].lifetime_value_rs, 0) : "–"}</td><td class="n">${s["x1.2"] ? rs(s["x1.2"].lifetime_value_rs, 0) : "–"}</td><td class="n">${s["x0.8"] ? v(s["x0.8"].payback_months, a => n(a, 1)) : "–"}</td><td class="n">${s["x1.2"] ? v(s["x1.2"].payback_months, a => n(a, 1)) : "–"}</td></tr>`).join("")}</table>
    <p class="small muted">${esc(r.label)}. ${esc(r.method)}</p></div>`;
  });
};

boot();
