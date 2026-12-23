/* SuryaSetu Demo Studio: every number comes from POST /api/studio/run (real platform engines). */
const $ = s => document.querySelector(s);
const esc = v => String(v ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const n = (v, d = 1) => (v === null || v === undefined || !isFinite(v)) ? "–" : Number(v).toLocaleString("en-IN", {maximumFractionDigits: d, minimumFractionDigits: d});
const rs = (v, d = 2) => (v === null || v === undefined || !isFinite(v)) ? "–" : (v < 0 ? "−₹" : "₹") + Math.abs(v).toLocaleString("en-IN", {maximumFractionDigits: d, minimumFractionDigits: d});
const pill = (t, c = "") => `<span class="pill ${c}">${esc(t)}</span>`;
const SEGS = [["residential", "Residential household", "Meena's home, 3 kWp solar"], ["commercial", "Commercial building", "Orchid Arcade, 120 kWp + battery"],
  ["industrial", "Industrial facility", "Ganga Foods, 500 kWp, cold chain"], ["discom", "DISCOM", "DT-01 and feeder F-2"], ["sldc", "SLDC information view", "aggregated, informational"]];
const GUIDE = {
  "Next-day forecast": "SuryaSetu starts the evening before. It forecasts tomorrow's demand from the meter history and tomorrow's solar from the weather forecast. The shaded bands show the uncertainty (P10 to P90).",
  "Optimise and recommend": "The optimiser tries five strategies on the same forecast and bill. Only changes worth at least ₹0.50 become recommendations, each with a reason, a window and a confidence grade. If nothing is worth it, SuryaSetu says 'no change'.",
  "Customer decision": "The customer approves, rejects, or relies on a standing permission set earlier (window, maximum runtime, days valid). Critical equipment can never be given a permission.",
  "Detect solar surplus": "In the morning the actual solar is compared with the plan before any device starts (trigger SOL-2).",
  "Execute eligible schedules": "Each approved action goes through eight checks: recommendation, approval, prepare, permission, compatibility, execute, verify, notify. Here execution is SIMULATED. A missing acknowledgement is retried twice and then the device is released to the household.",
  "Recalculate generation and consumption": "Meter and inverter readings replace the forecast for hours that have passed.",
  "Update the evening forecast": "The afternoon's actual-to-plan ratio updates the evening forecast.",
  "Evaluate evening peak risk": "Evening import is checked; a demand surge fires trigger DEM-3.",
  "Customer override": "One tap returns the device to the household.",
  "Measure actual results": "Savings are measured, not assumed: the same actual day is billed with today's habits (the counterfactual) and with what really ran.",
  "Aggregate and report": "Only a pseudonymous, consented summary leaves the site and is added to the transformer and feeder views of the DISCOM.",
};
let SEG = "residential", CTL = null, RES = null, STEP = 0, TIMER = null;

function toast(m) { const t = $("#toast"); t.textContent = m; t.classList.add("on"); clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("on"), 3500); }
async function api(method, path, body) {
  const r = await fetch(path, {method, headers: {"Content-Type": "application/json"}, body: body === undefined ? undefined : JSON.stringify(body)});
  const j = await r.json().catch(() => ({error: r.statusText}));
  if (!r.ok) throw new Error(j.error || j.detail || r.statusText);
  return j;
}

function segBar() {
  $("#seg").innerHTML = SEGS.map(([k, t, d]) => `<button data-s="${k}" class="${k === SEG ? "on" : ""}"><b>${t}</b><span>${d}</span></button>`).join("");
  document.querySelectorAll("#seg button").forEach(b => b.onclick = () => { SEG = b.dataset.s; segBar(); controls(); $("#out").innerHTML = `<div class="empty">Press <b>Run the day</b>.</div>`; });
}
function controls() {
  const set = SEG === "discom" || SEG === "sldc" ? CTL.discom : CTL.site;
  $("#ctl").innerHTML = Object.entries(set).map(([k, c]) => {
    const opts = (k === "ev" || k === "battery") ? ["site", ...c.options] : c.options;
    const def = c.default;
    return `<label title="${esc(c.help)}">${esc(c.label)}<select data-k="${k}">${opts.map(o => `<option value="${o}" ${o === def ? "selected" : ""}>${o === "site" ? "as registered" : esc(o.replace(/_/g, " "))}</option>`).join("")}</select></label>`;
  }).join("");
  $("#ctlhelp").textContent = SEG === "discom" || SEG === "sldc" ? "DISCOM and SLDC controls select among stored full engine runs (each takes minutes to compute); nothing is interpolated." : "Every control changes the engine inputs. Hover a control for what it does.";
}
function readControls() { const o = {}; document.querySelectorAll("#ctl select").forEach(s => { if (s.value !== "site") o[s.dataset.k] = s.value; }); return o; }

async function run() {
  const b = $("#run"); b.disabled = true; b.innerHTML = `<span class="spin"></span> Running…`;
  stop();
  try {
    RES = await api("POST", "/api/studio/run", {segment: SEG, controls: readControls()});
    if (RES.status !== "ok") { $("#out").innerHTML = `<div class="card"><h2>No feasible plan</h2><p>${esc(JSON.stringify(RES.reasons))}</p></div>`; return; }
    STEP = 0; render();
  } catch (e) { toast("⚠ " + e.message); } finally { b.disabled = false; b.textContent = "Run the day"; }
}
function stop() { if (TIMER) { clearInterval(TIMER); TIMER = null; } }
function play() { if (TIMER) { stop(); render(); return; } TIMER = setInterval(() => { if (STEP >= RES.steps.length - 1) { stop(); render(); return; } STEP++; render(); }, 1800); render(); }

function kv(o) {
  if (!o) return "";
  return `<dl class="kv">${Object.entries(o).map(([k, v]) => `<dt>${esc(k.replace(/_/g, " "))}</dt><dd>${typeof v === "number" ? (/rs$/.test(k) ? rs(v) : n(v, Math.abs(v) < 10 ? 2 : 1)) : typeof v === "object" && v !== null ? esc(JSON.stringify(v)) : esc(v)}</dd>`).join("")}</dl>`;
}
function stepBody(s) {
  let h = "";
  if (s.predicted) h += `<h3>Predicted ${pill("FORECAST / MODELLED", "mod")}</h3>${kv(s.predicted)}`;
  if (s.recommendation) h += `<h3>Recommendations ${pill("MODELLED", "mod")}</h3>` + (s.recommendation.length ? `<div class="tbl"><table><tr><th>Device</th><th>Window</th><th class="n">Saving</th><th class="n">Evening cut</th><th>Confidence</th></tr>${s.recommendation.map(r => `<tr><td>${esc(r.device)}</td><td>${esc(r.window)}</td><td class="n">${rs(r.saving_rs)}</td><td class="n">${n(r.evening_reduction_kwh, 2)} kWh</td><td>${esc(r.confidence)}</td></tr>`).join("")}</table></div>` : `<p>No change recommended.</p>`);
  if (s.approved && !Array.isArray(s.approved)) h += `<h3>Decisions (all participating homes)</h3>${kv(s.approved)}`;
  else if (s.approved) h += `<h3>Decisions</h3><ul>${s.approved.map(a => `<li>${esc(a.device)}: ${pill(a.decision, a.decision === "rejected" ? "bad" : /refused/.test(a.decision) ? "warn" : "ok")}</li>`).join("") || "<li>none</li>"}</ul>`;
  if (s.executed && !Array.isArray(s.executed)) h += `<h3>Commands ${pill("SIMULATED", "sim")}</h3>${kv(s.executed)}`;
  else if (s.executed || s.failed) {
    const all = [...(s.executed || []), ...(s.failed || [])];
    h += `<h3>Commands ${pill("SIMULATED", "sim")}</h3>` + (all.length ? all.map(c => `<div style="margin:6px 0"><b>${esc(c.device)}</b> at ${esc(c.at)} ${pill(c.status, c.status === "executed" ? "ok" : "bad")}<div class="pipe">${c.steps.map(st => `<span class="${/blocked|no ack|failure|did not|rejected|offline|cannot/.test(st[1]) ? "x" : st[0] === "execute" ? "s" : ""}" title="${esc(st[1])}">${esc(st[0])}</span>`).join("")}</div><div class="small muted">${esc(c.steps[c.steps.length - 1][1])}</div></div>`).join("") : "<p>No command was sent.</p>");
  }
  if (s.changed) h += `<h3>What actually changed ${pill("SIMULATED", "sim")}</h3>${kv(s.changed)}`;
  if (s.discom) h += `<h3>What the DISCOM receives</h3>${kv(s.discom)}`;
  return h;
}
function render() {
  const R = RES, s = R.steps[STEP], site = SEG !== "discom" && SEG !== "sldc";
  const guide = $("#guide").checked ? `<div class="hint" style="margin-bottom:10px">${esc(GUIDE[s.title] || s.explain || "")}</div>` : "";
  const k = R.kpis;
  $("#out").innerHTML = `
  ${site ? `<div class="grid g6">${[["Planned saving", rs(k.saving_planned_rs), "MODELLED"], ["Measured saving", rs(k.saving_measured_rs), "SIMULATED"], ["Evening reduction", n(k.evening_reduction_kwh, 2) + " kWh", "SIMULATED"], ["Recommendations", k.recommendations, ""], ["Executed", k.executed, "SIMULATED"], ["Failed / blocked", k.failed, "SIMULATED"]].map(([l, v, c]) => `<div class="card kpi"><div class="l">${l}</div><div class="v">${v}</div><div class="s">${c}</div></div>`).join("")}</div>
  <p class="small muted">${esc(R.site)} · day ${esc(R.day)} · tariff ${esc(R.tariff.id)} (${esc(R.tariff.settlement.replace("_", " "))}, export ₹${n(R.tariff.export_rate, 2)}/kWh${R.tariff.tod ? ", ToD" : ", no ToD"}) · computed in ${R.runtime_s} s${R.notes.length ? " · " + esc(R.notes.join("; ")) : ""}</p>` :
    `${discomKpis(R)}<p class="small muted">${esc(R.provenance.note)} DT-01: ${esc(R.provenance.dt01)}; feeder: ${esc(R.provenance.feeder)}.</p>`}
  <div class="card" style="margin-top:10px"><div class="row"><b>Timeline</b><span class="sp"></span>
    <button class="btn ghost" id="prev">◀ Previous</button><button class="btn ghost" id="play">${TIMER ? "❚❚ Pause" : "▶ Play"}</button><button class="btn ghost" id="next">Next ▶</button><button class="btn ghost" id="all">Run complete</button><button class="btn ghost" id="reset">Reset</button></div>
    <div class="tl">${R.steps.map((x, i) => `<button data-i="${i}" class="${i === STEP ? "on" : i < STEP ? "past" : ""}">${esc(x.time)} · ${esc(x.title)}</button>`).join("")}</div></div>
  <div class="grid g2" style="margin-top:10px">
    <div class="card"><h2 style="margin-top:0">${s.n}. ${esc(s.title)} <span class="small muted">${esc(s.time)}</span></h2>${guide}<p>${esc(s.explain || "")}</p>${stepBody(s)}</div>
    <div class="card"><div id="ch"></div><div id="ch2"></div><p class="small muted" id="chnote"></p></div></div>
  <div class="card" style="margin-top:10px"><h2 style="margin-top:0">System event log</h2><ol class="events">${R.steps.slice(0, STEP + 1).map(x => `<li><span class="t">${esc(x.time)}</span><b>${esc(x.title)}</b>: ${esc(summary(x))}</li>`).join("")}</ol></div>`;
  $("#prev").onclick = () => { stop(); STEP = Math.max(0, STEP - 1); render(); };
  $("#next").onclick = () => { stop(); STEP = Math.min(R.steps.length - 1, STEP + 1); render(); };
  $("#all").onclick = () => { stop(); STEP = R.steps.length - 1; render(); };
  $("#reset").onclick = () => { stop(); STEP = 0; render(); };
  $("#play").onclick = play;
  document.querySelectorAll(".tl button").forEach(b => b.onclick = () => { stop(); STEP = +b.dataset.i; render(); });
  site ? siteChart(R, s) : discomChart(R);
}
function discomKpis(R) {
  const by = t => R.steps.find(x => x.title.startsWith(t)) || {}, dt = (R.steps.filter(x => x.changed && x.changed.peak_kw !== undefined)[0] || {}).changed || {};
  const inv = (by("Flexibility inventory").predicted) || {}, fd = (by("Feeder F-2").changed) || {}, rp = (by("Reports").discom) || {};
  return `<div class="grid g6">${[["DT-01 peak", n(dt.peak_kw, 1) + " kW", "rating " + n(R.rating_kw, 0) + " kW"], ["Intervals > 80 %", dt.intervals_above_threshold ?? "–", "SIMULATED"],
    ["Flexibility funnel", `${n(inv.theoretical, 0)} / ${n(inv.controllable, 0)} / ${n(inv.approved_plan, 1)} / ${n(inv.delivered, 1)}`, "kWh: theoretical / controllable / approved / delivered"],
    ["F-2 head peak", n(fd.head_peak_kw, 1) + " kW", "limit " + n(fd.head_limit_kw, 1) + " kW · " + (fd.intervals_over_head_limit ?? "–") + " intervals over"],
    ["Procurement change", (rp.procurement_change_rs_day < 0 ? "−₹" : "₹") + n(Math.abs(rp.procurement_change_rs_day), 0) + "/day", "MODELLED"], ["Programme NPV (base)", (rp.npv_base_rs < 0 ? "−₹" : "₹") + n(Math.abs(rp.npv_base_rs) / 1e5, 2) + " lakh", "ASSUMED costs"]]
    .map(([l, v, c]) => `<div class="card kpi"><div class="l">${l}</div><div class="v">${v}</div><div class="s">${c}</div></div>`).join("")}</div>`;
}
function summary(x) {
  if (x.recommendation) return x.recommendation.length ? `${x.recommendation.length} recommendation(s)` : "no change recommended";
  if (x.approved && !Array.isArray(x.approved)) return Object.entries(x.approved).map(([k, v]) => `${k.replace(/_/g, " ")} ${v}`).join(", ");
  if (x.executed && !Array.isArray(x.executed)) return Object.entries(x.executed).map(([k, v]) => `${k.replace(/_/g, " ")} ${v}`).join(", ");
  if (x.changed && x.changed.peak_kw !== undefined) return `DT-01 peak ${n(x.changed.peak_kw, 1)} kW, ${x.changed.intervals_above_threshold} intervals above threshold`;
  if (x.changed && x.changed.head_peak_kw !== undefined) return `head peak ${n(x.changed.head_peak_kw, 1)} kW vs limit ${n(x.changed.head_limit_kw, 1)} kW, ${x.changed.intervals_over_head_limit} intervals over`;
  if (x.approved) return x.approved.map(a => `${a.device}: ${a.decision}`).join("; ") || "nothing to decide";
  if (x.executed || x.failed) return `${(x.executed || []).length} executed, ${(x.failed || []).length} failed or blocked`;
  if (x.discom) return `delivered ${n(x.discom.delivered_evening_reduction_kwh || 0, 2)} kWh of ${n(x.discom.planned_evening_reduction_kwh || 0, 2)} planned`;
  return x.explain ? x.explain.split(". ")[0] : "";
}
function cut(arr, b) { return arr.map((v, i) => i <= b ? v : null); }
function siteChart(R, s) {
  const S = R.series, b = s.block < 0 ? -1 : s.block, actualShown = b >= 0;
  const series = [{name: "Solar forecast", values: S.pv_forecast, color: "#f2a516", dash: "5 3"},
    {name: "Demand forecast P50", values: S.load_p50, color: "#9aa8b8", dash: "4 3"},
    {name: "Grid import: SuryaSetu plan", values: S.import_plan, color: "#0f7a8a", width: 1.6}];
  if (actualShown) { series.push({name: "Solar actual", values: cut(S.pv_actual, b), color: "#c2410c"}, {name: "Grid import actual", values: cut(S.import_actual, b), color: "#1d4e89", width: 2.4}); }
  if (s.title.startsWith("Measure") || s.title.startsWith("Aggregate")) series.push({name: "Import without SuryaSetu (counterfactual)", values: S.import_today_schedule, color: "#7c3aed", dash: "2 2"});
  Charts.line($("#ch"), {series, bands: [{name: "Demand P10–P90", lo: S.load_p10, hi: S.load_p90, color: "#9aa8b8"}, {name: "Solar P10–P90", lo: S.pv_p10, hi: S.pv_p90, color: "#f2a516"}], shade: actualShown ? [{from: 0, to: Math.min(b, 95), color: "#f3f6fa"}] : [], title: "kW, 15-minute blocks"});
  $("#ch2").innerHTML = "";
  $("#chnote").textContent = actualShown ? "Grey area = hours already passed at this step. Forecasts: FORECAST; plan: MODELLED; actual: SIMULATED (forecast day + injected surprise)." : "Evening before: only forecasts and the plan exist yet.";
}
function discomChart(R) {
  const S = R.series;
  Charts.line($("#ch"), {series: [{name: "DT-01 unmanaged", values: S.unmanaged, color: "#9aa8b8", dash: "5 3"}, {name: `DT-01 strategy ${R.controls.strategy}`, values: S.selected, color: "#1d4e89", width: 2.4}],
    bands: [{name: "Forecast P10–P90", lo: S.forecast_p10, hi: S.forecast_p90, color: "#1d4e89"}], hlines: [{y: R.threshold_kw, label: "80 % threshold", color: "#b45309"}, {y: R.rating_kw, label: "rating", color: "#b91c1c"}], title: "DT-01 kW"});
  if (S.feeder_head) Charts.line($("#ch2"), {series: [{name: "F-2 head unmanaged", values: S.feeder_head_baseline, color: "#9aa8b8", dash: "5 3"}, {name: `F-2 head: ${R.controls.feeder_mode}`, values: S.feeder_head, color: "#0f7a8a", width: 2.2}], hlines: [{y: S.feeder_limit_kw, label: "head limit", color: "#b91c1c"}], title: "Feeder F-2 head kW (coincident)"});
  $("#chnote").textContent = "Stored engine runs (SIMULATED). Feeder head = coincident sum of the three DTs per block, never the sum of DT peaks.";
}

(async () => {
  try { CTL = await api("GET", "/api/studio/controls"); } catch (e) { $("#out").innerHTML = `<div class="card">${esc(e.message)}</div>`; return; }
  const q = new URLSearchParams(location.search).get("segment"); if (q && SEGS.some(s => s[0] === q)) SEG = q;
  segBar(); controls();
  $("#run").onclick = run;
  $("#guide").onchange = () => RES && render();
})();
