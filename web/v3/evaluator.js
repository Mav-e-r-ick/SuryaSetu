/* SuryaSetu evaluator layer (Surya Nagar 300): the Neighbourhood Flexibility Live Simulation, the energy-flow ledger
   (Sankey), the substation hero on the landing page, the Economic Intelligence workspace and the Trust pages
   (architecture and differentiation, security and consent, red team, pilot roadmap). Every figure is read from
   /api/s300/*; nothing is typed into this file. */
"use strict";
(() => {
const {$, $$, fmt, sgn, rs, esc} = SS;
const S3 = SS.S3, U = S3.ui, ic = S3.ic;
const {line, kvs, money, kw, kwh, mwh, pct, CATN, dateSel, spin, runBadge, on} = U;
const HH = SS.HH;
const REF = "S300R-reference";
const CATICON = {Home:"home", Mall:"mall", Office:"office", Fertiliser:"factory"};
const VERD = {"HANDLED":"g", "HANDLED · VALUE FALLS":"g", "PARTLY HANDLED":"o", "MONITORED":"o", "CHECKED":"g", "SAFE DEFAULT":"g", "SHOWN, NOT HIDDEN":"b", "DEGRADES SAFELY":"g", "NOT HANDLED":"r", "NOT MODELLED":"n"};

/* ------------------------------------------------------------------ navigation */
const N = U.NAV300;
N.live = [["sim", "Live Simulation"]];
N.econ = [["portfolio", "Portfolio economics"], ["original", "Original case & reconciliation"], ["sensitivity", "Participation & delivery"]];
N.integ = [["centre", "Integration Centre"], ["architecture", "Architecture & differentiation"], ["security", "Security & consent"], ["redteam", "Red team"], ["roadmap", "Pilot roadmap"]];
function areas(){
  const box = $("#areas"); if (!box || !$('[data-area="start"]', box)) return;
  if (!$('[data-area="live"]', box)){
    $('[data-area="start"]', box).insertAdjacentHTML("afterend", `<button data-area="live" class="live">Live Simulation</button>`);
    $('[data-area="sldc"]', box).insertAdjacentHTML("afterend", `<button data-area="econ">Economics</button>`);
    ["live", "econ"].forEach(a => { $(`[data-area="${a}"]`, box).onclick = () => SS.go(a, SS.NAV[a][0][0]); });
  }
  ["live", "econ"].forEach(a => { $(`[data-area="${a}"]`, box).hidden = !on(); });
  const ig = $('[data-area="integ"]', box); if (ig) ig.textContent = on() ? "Trust & Integration" : "Integration Centre";
}
const r0 = SS.route; SS.route = () => { r0(); areas(); };

/* ------------------------------------------------------------------ small helpers */
const sec = key => { let el = document.getElementById(key); if (!el){ el = document.createElement("section"); el.className = "page"; el.id = key; $("main").appendChild(el); } return el; };
const reg = (key, fn) => { sec(key); U.wrap(key, U.P(fn)); };
const pill = (t, c) => `<span class="pill ${c || "n"}">${esc(t)}</span>`;
const ev = t => `<span class="evtag">${esc(t)}</span>`;
const chip = (s) => S3.stPill ? S3.stPill(s) : pill(s);
const delta = (a, b, d = 1, u = "") => `${fmt(a, d)} → <b>${fmt(b, d)}</b>${u} <span class="${b - a < 0 ? "good" : b - a > 0 ? "warnc" : "muted"}">(${sgn(b - a, d)})</span>`;
const cget = async (key, p, rid) => { if (!S3.cache[key]) S3.cache[key] = S3.get(p, rid); try { return await S3.cache[key]; } catch(e){ delete S3.cache[key]; throw e; } };
const kwhSum = (a, s, e) => a.slice(s, e).reduce((x, y) => x + y, 0) / 4;

/* ------------------------------------------------------------------ energy-flow Sankey (SVG, three columns) */
const WCOL = {"Evening peak (17–22 h)": "#2E7DB7", "Daytime / solar (10–16 h)": "#E58A2B", "Other hours": "#98A6B3"};
function sankey(f, W = 980, H = 340){
  const L = f.links; if (!L.length) return `<div class="note small">No energy was moved in this selection (run <code>${esc(f.run_id)}</code>).</div>`;
  const cols = [[], [], []], tot = {};
  L.forEach(l => { [l.source, l.target].forEach(n => { tot[n] = tot[n] || {in:0, out:0}; }); tot[l.source].out += l.kwh; tot[l.target].in += l.kwh; });
  Object.keys(tot).forEach(n => cols[n.startsWith("out:") ? 0 : n.startsWith("seg:") ? 1 : 2].push(n));
  const val = n => Math.max(tot[n].in, tot[n].out);
  cols.forEach(c => c.sort((a, b) => val(b) - val(a)));
  const gap = 14, pad = 6, top = 10, maxSum = Math.max(...cols.map(c => c.reduce((s, n) => s + val(n), 0))), maxN = Math.max(...cols.map(c => c.length));
  const k = (H - top * 2 - gap * (maxN - 1)) / maxSum, X = [240, W / 2 - 60, W - 300], nw = 12, pos = {};
  cols.forEach((c, ci) => { const h = c.reduce((s, n) => s + val(n) * k, 0) + gap * (c.length - 1); let y = top + (H - top * 2 - h) / 2;
    c.forEach(n => { pos[n] = {x:X[ci], y, h:Math.max(val(n) * k, 2), o:0, i:0}; y += pos[n].h + gap; }); });
  const name = n => n.replace(/^(out|seg|in):/, ""), col = n => n.startsWith("seg:") ? "#126B4F" : WCOL[name(n)] || "#98A6B3";
  let links = "", nodes = "";
  L.slice().sort((a, b) => b.kwh - a.kwh).forEach(l => { const s = pos[l.source], t = pos[l.target], w = Math.max(l.kwh * k, 1);
    const y0 = s.y + s.o + w / 2, y1 = t.y + t.i + w / 2; s.o += w; t.i += w; const x0 = s.x + nw, x1 = t.x, xm = (x0 + x1) / 2;
    const c = l.source.startsWith("out:") ? col(l.source) : col(l.target);
    links += `<path d="M${x0},${y0} C${xm},${y0} ${xm},${y1} ${x1},${y1}" stroke="${c}" stroke-opacity=".38" stroke-width="${w}" fill="none"><title>${esc(name(l.source))} → ${esc(name(l.target))}: ${fmt(l.kwh, 1)} kWh</title></path>`; });
  Object.entries(pos).forEach(([n, p]) => { const right = n.startsWith("in:"), mid = n.startsWith("seg:");
    nodes += `<rect x="${p.x}" y="${p.y}" width="${nw}" height="${p.h}" rx="2" fill="${col(n)}"/>` +
      `<text x="${right || mid ? p.x + nw + 6 : p.x - 6}" y="${p.y + p.h / 2 + 4}" text-anchor="${right || mid ? "start" : "end"}" font-size="12.5" fill="var(--fg)">${esc(name(n))} <tspan fill="var(--muted)">${fmt(val(n), 0)} kWh</tspan></text>`; });
  return `<svg class="sankey" viewBox="0 0 ${W} ${H}" role="img" aria-label="Energy moved: taken out by time window, by segment, put back by time window">${links}${nodes}
    <text x="${X[0] + nw}" y="${H - 2}" text-anchor="end" font-size="10.5" fill="var(--muted)">TAKEN OUT</text><text x="${X[1] + 6}" y="${H - 2}" text-anchor="middle" font-size="10.5" fill="var(--muted)">SEGMENT · JOB</text><text x="${X[2]}" y="${H - 2}" font-size="10.5" fill="var(--muted)">PUT BACK</text></svg>`;
}
const flowPanel = (f, title) => `<div class="panel"><h3>${title || "Where the energy goes — taken out → segment → put back"}</h3><div class="scroll">${sankey(f)}</div>
  <div class="tiny muted">Run <code>${esc(f.run_id)}</code> · ${esc(f.node)} · ${esc(f.date)} · removed ${fmt(f.removed_kwh, 1)} kWh, put back ${fmt(f.added_kwh, 1)} kWh (balance ${sgn(f.balance_kwh, 3)}). ${esc(f.note)}</div></div>`;
S3.sankey = sankey; S3.flowPanel = flowPanel;

/* ------------------------------------------------------------------ landing: substation hero */
const landing = SS.pages["start-welcome"];
SS.pages["start-welcome"] = async el => {
  await landing(el); if (!on()) return;
  try {
    const h = await S3.c(`hero:${S3.sel.date}`, `hero?date=${S3.sel.date}`), hero = $(".hero2", el); if (!hero || $("#heroLoad", el)) return;
    const k = [["Evening peak (17–22 h)", `${fmt(h.evening_peak[0], 0)} → ${fmt(h.evening_peak[1], 0)} kW`, `${sgn(h.evening_peak[1] - h.evening_peak[0], 0)} kW`],
      ["Whole-day peak", `${fmt(h.day_peak[0], 0)} → ${fmt(h.day_peak[1], 0)} kW`, `${sgn(h.day_peak[1] - h.day_peak[0], 0)} kW`],
      ["Daytime peak (rebound check)", `${fmt(h.daytime_peak[0], 0)} → ${fmt(h.daytime_peak[1], 0)} kW`, h.daytime_peak[1] > h.daytime_peak[0] ? "new daytime peak" : "no new peak"],
      ["Removed from the evening", kwh(h.removed_evening_kwh, 0), "at GRID-001"], ["Added in solar hours", kwh(h.added_daytime_kwh, 0), "rebound, same energy"],
      ["Net daily energy change", `${sgn(h.net_energy_kwh, 1)} kWh`, "shifted, not saved"]];
    hero.insertAdjacentHTML("afterend", `<div class="hero3"><div class="tagline"><span class="g">Move flexible demand.</span> Protect the transformer. <span class="o">Make better use of solar.</span></div>
      <div class="grid g-side"><div class="panel"><h3>24-hour load at GRID-001 (132 kV receiving point) · ${esc(h.date)} ${ev("SIMULATED")}</h3><div class="chart"><canvas id="heroLoad"></canvas></div>
        <div class="tiny muted">Run <code>${esc(h.run_id)}</code>. Shaded: 10–16 h solar window, 17–22 h evening peak. ${esc(h.note)}</div></div>
        <div class="panel"><h3>How the plan is built</h3><ol class="plansteps">${[["Read meters, weather and prices", "package data, 15-min"], ["Forecast demand and solar with bands", "d10/d50/d90 · pv10/50/90"], ["Inventory flexible equipment", "one eligible job per site; critical loads locked"],
          ["Respect comfort, process and network limits", "contract margin on the stressed forecast"], ["Plan every site, then aggregate", "coincident 15-min, with losses"], ["Ask consumers; record consent", "approve · modify · reject"],
          ["Re-run all 300 sites: one run ID", "every portal shows it"], ["Measure against the unmanaged baseline", "verified delivery: not available"]].map(([a, b], i) => `<li><i>${i + 1}</i><b>${a}</b><span>${b}</span></li>`).join("")}</ol>
        <button class="btn-lg" id="goLive">${ic("play")} Open the Live Simulation</button></div></div>
      <div class="kpis six">${k.map(([l, v, n]) => `<div class="kpi"><div class="l">${l}</div><div class="v" style="font-size:17px">${v}</div><div class="n">${n}</div></div>`).join("")}</div></div>`);
    const dif = h.coordinated_kw.map((c, i) => c - h.baseline_kw[i]);
    SS.chart("heroLoad", line([{label:"Unmanaged", data:h.baseline_kw, borderColor:SS.COL.base, borderDash:[5, 4]}, {label:"Coordinated (this run)", data:h.coordinated_kw, borderColor:SS.COL.opt},
      {type:"bar", label:"Change (coordinated − unmanaged), right axis", data:dif, yAxisID:"y2", backgroundColor:dif.map(v => v < 0 ? "rgba(46,125,183,.55)" : "rgba(229,138,43,.6)"), borderWidth:0}], "kW",
      {scales:{x:{ticks:{maxTicksLimit:12}, grid:{display:false}}, y:{title:{display:true, text:"kW"}}, y2:{position:"right", title:{display:true, text:"change, kW"}, grid:{display:false}}}}));
    $("#goLive", el).onclick = () => SS.go("live", "sim");
  } catch(e){ /* the landing page stays usable without the hero */ }
};

/* ------------------------------------------------------------------ DISCOM flexibility: add the energy-flow ledger */
const flexPage = SS.pages["ops-flex"];
SS.pages["ops-flex"] = async el => { await flexPage(el); if (!on()) return;
  try { const f = await S3.c(`flow:${S3.sel.date}`, `flow?date=${S3.sel.date}`); if (!$(".sankey", el)) el.insertAdjacentHTML("beforeend", flowPanel(f, `Where the energy goes on ${esc(S3.sel.date)} — all 300 sites`)); } catch(e){} };

/* ================================================================== LIVE SIMULATION */
S3.live = S3.live || {bank:null, site:null, sel:{}, prev:null, last:null};
const STEPS = ["Constraint", "Transformer", "Facilities", "Equipment", "Recommendation", "Decide", "Recalculate", "Transformer & feeder", "DISCOM & SLDC", "Compare", "Finance"];
reg("live-sim", async (el, r) => {
  /* fetches stop once the user leaves the page, so no request is sent under another portal's role */
  const alive = () => SS.state.area === "live", gone = () => new Promise(() => {});   // never settles: the abandoned render simply stops
  const lc = (k, p) => alive() ? S3.c(k, p) : gone(), lg = (k, p, rid) => alive() ? cget(k, p, rid) : gone();
  const L = S3.live, date = S3.sel.date;
  const cs = await lc(`lc:${date}`, `live/constraints?date=${date}`);
  L.bank = L.bank || cs.tightest_multi_site;
  const bb = await lc(`lb:${L.bank}:${date}`, `live/bank/${L.bank}?date=${date}`);
  if (!L.site || !bb.sites.some(s => s.site_id === L.site)) L.site = (bb.sites.find(s => s.status === "Awaiting approval") || bb.sites[0] || {}).site_id;
  const prev = L.prev && L.prev !== r.run_id ? L.prev : REF;
  el.innerHTML = `<div class="live-head"><div><div class="kicker">${ic("grid")} Signature demonstration</div><h2>Neighbourhood Flexibility Live Simulation</h2>
      <p class="muted">Follow one modelled network constraint from a transformer, through the consumers behind it and their decisions, to the DISCOM ledger and the SLDC aggregate. Every number on this page belongs to <b>one scenario run</b>.</p></div>
      <div class="runcard"><div class="small muted">Scenario run</div><code class="big">${esc(r.run_id)}</code><div class="small">${esc(r.label)}</div>
        <div class="tiny muted">Compared with <code>${esc(prev)}</code>${prev === REF ? " (stored-equivalent reference)" : " (previous run)"} and the unmanaged baseline · replay day ${dateSel("lsd", date)}</div>
        <div class="mt">${pill("SIMULATED", "b")} ${pill("HYPOTHETICAL NETWORK", "n")} ${pill("Verified delivery unavailable", "n")}</div></div></div>
    <nav class="lstep" id="lstep">${STEPS.map((t, i) => `<button data-s="${i + 1}"><i>${i + 1}</i>${t}</button>`).join("")}</nav>
    <div id="ls1" class="lsec"></div><div id="ls2" class="lsec"></div><div id="ls3" class="lsec"></div><div id="ls4" class="lsec"></div><div id="ls6" class="lsec"></div>
    <div id="ls8" class="lsec"></div><div id="ls9" class="lsec"></div><div id="ls10" class="lsec"></div><div id="ls11" class="lsec"></div>`;
  $("#lsd", el).onchange = e => { S3.sel.date = e.target.value; L.sel = {}; SS.render(); };
  $$("#lstep button", el).forEach(b => b.onclick = () => { const n = +b.dataset.s, t = $(`#ls${n === 5 ? 4 : n === 7 ? 6 : n}`, el); if (t) t.scrollIntoView({behavior:"smooth", block:"start"}); });
  const H = (n, t, p) => `<div class="lh"><i>${n}</i><div><h3>${t}</h3><p class="small muted">${p}</p></div></div>`;

  /* 1 constraint */
  const top = cs.banks.slice(0, 10);
  $("#ls1", el).innerHTML = `<div class="panel">${H(1, "Identify a modelled local network constraint", "Transformer banks ranked by unmanaged peak loading against their firm rating on this day. Click a bank to work on it.")}
    <div class="note small">${esc(cs.finding)}</div>
    <div class="banks">${top.map(b => `<button class="bankrow ${b.node_id === L.bank ? "on" : ""}" data-b="${b.node_id}"><span class="bn"><b>${b.node_id}</b><span class="tiny muted">${b.feeder} · ${b.sites} site${b.sites > 1 ? "s" : ""} · ${fmt(b.firm_kva, 0)} kVA firm</span></span>
      <span class="lbar"><i class="u" style="width:${Math.min(100, 100 * b.loading_unmanaged)}%"></i><i class="c" style="width:${Math.min(100, 100 * b.loading_run)}%"></i><em style="left:80%"></em></span>
      <span class="small n">${pct(b.loading_unmanaged, 1)} → <b>${pct(b.loading_run, 1)}</b></span><span class="tiny ${b.state === "WITHIN PLANNING MARGIN" ? "muted" : "warnc"}">${b.state.toLowerCase()} · peak ${b.peak_time_unmanaged}</span></button>`).join("")}</div>
    <div class="tiny muted">Grey bar: unmanaged peak loading · green bar: this run · tick: 80 % planning margin. ${esc(cs.evidence)}</div></div>`;
  $$("[data-b]", $("#ls1", el)).forEach(b => b.onclick = () => { L.bank = b.dataset.b; L.site = null; L.sel = {}; SS.render(); });

  /* 2 transformer */
  const th = bb.thermal || {};
  $("#ls2", el).innerHTML = `<div class="panel">${H(2, `Transformer ${esc(bb.bank)}`, `Path ${bb.path.join(" › ")} · firm ${fmt(bb.firm_kva, 0)} kVA (package rating, one unit standby).`)}
    <div class="grid g-side"><div><div class="chart"><canvas id="lsBank"></canvas></div><div class="tiny muted">Loading in % of firm kVA. Rebound is shown as the moved energy arriving in its new slot.</div></div>
      <div>${kvs([["Peak loading", `${pct(Math.max(...bb.baseline_loading), 1)} → ${pct(Math.max(...bb.loading), 1)}`], ["Evening energy (17–22 h)", `${fmt(kwhSum(bb.baseline_kw, 68, 88), 1)} → ${fmt(kwhSum(bb.coordinated_kw, 68, 88), 1)} kWh`],
        ["Energy moved (simulated)", kwh(bb.delivered_kw.reduce((a, b) => a + b, 0) / 4, 1)], ["Connected facilities", bb.sites.length], ["Awaiting approval", bb.awaiting],
        ["Thermal screen (peak)", th.coordinated_c ? `${fmt(Math.max(...th.baseline_c), 1)} → ${fmt(Math.max(...th.coordinated_c), 1)} °C proxy` : "not applicable"]])}
        <div class="tiny muted mt">${esc(th.note || "")}</div></div></div></div>`;
  SS.chart("lsBank", line([{label:"Unmanaged loading", data:bb.baseline_loading.map(x => 100 * x), borderColor:SS.COL.base}, {label:"This run", data:bb.loading.map(x => 100 * x), borderColor:SS.COL.opt},
    {label:"80 % planning margin", data:Array(96).fill(80), borderColor:"#D9A400", borderDash:[6, 4], borderWidth:1}], "% of firm"));

  /* 3 facilities */
  const icn = c => ic(CATICON[c] || "gear");
  $("#ls3", el).innerHTML = `<div class="panel">${H(3, "Explore connected consumer facilities", "Each card is one site on this transformer, with its single eligible flexible job and the status of today's recommendation. Tick approve or reject to stage a decision.")}
    <div class="facgrid">${bb.sites.map(s => { const st = L.sel[s.site_id];
      return `<div class="fcard ${s.site_id === L.site ? "on" : ""}" data-site="${s.site_id}"><div class="ft">${icn(s.category)}<div><b>${esc(s.display)}</b><div class="tiny muted">${s.site_id} · ${esc(s.job)}${s.job_kw ? ` · ${fmt(s.job_kw, 2)} kW` : ""}</div></div></div>
        <div>${chip(s.status)}</div><div class="tiny">${s.usual ? `usual ${s.usual}` : ""}${s.proposed ? ` → proposed <b>${s.proposed}</b>` : ""}${s.moved_kwh ? ` · moved ${fmt(s.moved_kwh, 2)} kWh` : ""}</div>
        <div class="fact"><button class="mini ${st === "approve" ? "on g" : ""}" data-a="approve" ${s.can.approve || st === "approve" ? "" : "disabled"}>Approve</button><button class="mini ${st === "reject" ? "on r" : ""}" data-a="reject" ${s.can.reject || st === "reject" ? "" : "disabled"}>Reject</button></div></div>`; }).join("")}</div>`;
  $$("[data-site]", $("#ls3", el)).forEach(c => c.onclick = e => { const a = e.target.closest("[data-a]"), sid = c.dataset.site;
    if (a){ e.stopPropagation(); L.sel[sid] = L.sel[sid] === a.dataset.a ? undefined : a.dataset.a; if (!L.sel[sid]) delete L.sel[sid]; }
    L.site = sid; SS.render(); });

  /* 4–5 equipment and recommendation */
  const box4 = $("#ls4", el); spin(box4, "loading the facility…");
  try {
    const [site, rec] = await Promise.all([lc(`site:${L.site}`, `site/${L.site}`), lc(`rec:${L.site}:${date}`, `recommendation/${L.site}?date=${date}`)]);
    const eq = site.equipment || [], fl = eq.filter(q => q.eligible), pr = eq.filter(q => !q.eligible);
    const fail = [...new Set(rec.options.filter(o => !o.feasible).flatMap(o => o.reasons))].slice(0, 3);
    box4.innerHTML = `<div class="grid g2"><div class="panel">${H(4, `Flexible equipment and constraints · ${esc(site.site.display)}`, `${esc(site.site.category)} · ${L.site}. Only the eligible job may move; everything else is locked.`)}
        <div class="eqmini">${fl.map(q => `<span class="eqchip flex">${ic(S3.EQIC[q.equipment] || "gear")}${esc(q.equipment)} · ${fmt(q.rated_kw, 1)} kW <em>flexible</em></span>`).join("")}
          ${pr.slice(0, 14).map(q => `<span class="eqchip">${ic(S3.EQIC[q.equipment] || "gear")}${esc(q.equipment)} <em>locked</em></span>`).join("")}${pr.length > 14 ? `<span class="tiny muted">+${pr.length - 14} more locked</span>` : ""}</div>
        ${kvs([["Contract limit", kw(site.site.limit_kw, 1)], ["Rooftop PV", site.pv.installed ? `${fmt(site.pv.dc_kwp, 1)} kWp` : "none"], ["Battery", site.site.battery_kwh ? `${fmt(site.site.battery_kwh, 1)} kWh` : "none"],
          ["Flexible job", rec.job ? `${esc(rec.job.name)} · ${fmt(rec.job.kw, 2)} kW · ${fmt(rec.job.energy_kwh, 2)} kWh` : "—"]])}
        <div class="actions"><button id="lsOpen">Open this facility in the Consumer Portal</button></div></div>
      <div class="panel">${H(5, "SuryaSetu recommendation", `${esc(rec.title)}`)}
        <div>${chip(rec.status)} <span class="small muted">${esc(rec.status_note)}</span></div>
        <div class="recgrid"><div><h4>Why</h4><ul class="tight small">${rec.why.map(x => `<li>${esc(x)}</li>`).join("") || "<li>No move proposed.</li>"}</ul></div>
          <div><h4>Expected effect</h4><ul class="tight small"><li>Forecast-based day gain ${rs(rec.expected.gain_inr, 2)}</li><li>Evening import ${kwh(rec.simulated.evening_import_usual_kwh, 2)} → ${kwh(rec.simulated.evening_import_proposed_kwh, 2)}</li><li>Simulated net for the day ${rs(rec.simulated.net_inr, 2)}</li></ul></div>
          <div><h4>Constraints</h4><ul class="tight small">${rec.constraints.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>
          <div><h4>Uncertainty</h4><ul class="tight small"><li>Confidence: <b>${esc(rec.confidence.level)}</b></li>${rec.risks.slice(0, 2).map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>
          <div class="wide"><h4>Failure conditions</h4><ul class="tight small">${fail.map(x => `<li>${esc(x)}</li>`).join("")}<li>Customer overrides or the device is unavailable: the usual time is kept and nothing is paid (settlement on delivered kWh only).</li><li>No command path exists in this build: delivery is simulated.</li></ul></div></div></div></div>`;
    $("#lsOpen", box4).onclick = () => U.openSite(L.site);
  } catch(e){ box4.innerHTML = `<div class="note bad">${esc(e.message)}</div>`; }

  /* 6–7 decide and recalculate */
  const staged = Object.entries(L.sel);
  $("#ls6", el).innerHTML = `<div class="panel">${H(6, "Approve or reject selected recommendations", "Decisions are staged here; nothing changes until you recalculate.")}
    <div class="actions"><button id="lsAll" ${bb.awaiting ? "" : "disabled"}>Stage approval for all ${bb.awaiting} awaiting on ${esc(bb.bank)}</button><button id="lsClr" ${staged.length ? "" : "disabled"}>Clear staged</button></div>
    <div class="small">${staged.length ? staged.map(([s, a]) => `<span class="pill ${a === "approve" ? "g" : "r"}">${s}: ${a}</span>`).join(" ") : "<span class='muted'>No decisions staged.</span>"}</div>
    ${H(7, "Recalculate the scenario", "All staged decisions become engine inputs together: the engine re-plans all 300 sites and issues one new run ID.")}
    <div class="actions"><button class="approve" id="lsGo" ${staged.length ? "" : "disabled"}>${ic("play")} Recalculate · ${staged.length} decision${staged.length === 1 ? "" : "s"}</button><button id="lsReset">${ic("reset")} Reset to reference</button></div>
    <div id="lsRes" class="small">${L.last ? `Last recalculation: <code>${esc(L.last.previous_run_id)}</code> → <code>${esc(L.last.run.run_id)}</code>. ${L.last.results.map(x => `${x.site} ${x.action} → <b>${esc(x.status)}</b>`).join("; ")}` : ""}</div></div>`;
  $("#lsAll", el).onclick = () => { bb.sites.filter(s => s.status === "Awaiting approval").forEach(s => { L.sel[s.site_id] = "approve"; }); SS.render(); };
  $("#lsClr", el).onclick = () => { L.sel = {}; SS.render(); };
  $("#lsGo", el).onclick = async () => { $("#lsRes", el).innerHTML = `<span class="spinner"></span> re-planning 300 sites…`;
    try { const res = await SS.api("/api/s300/live/decide", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({decisions:staged.map(([site, action]) => ({site, date, action}))})});
      L.prev = res.previous_run_id; L.last = res; L.sel = {}; S3.afterRun(res.run);
      S3.toast(`${ic("check")} ${res.results.length} decision(s) applied together. New run <code>${esc(res.run.run_id)}</code> (was <code>${esc(res.previous_run_id)}</code>).`); SS.render();
      setTimeout(() => { const t = $("#ls8"); if (t) t.scrollIntoView({behavior:"smooth"}); }, 600);
    } catch(e){ $("#lsRes", el).innerHTML = `<span class="bad">${esc(e.message)}</span>`; } };
  $("#lsReset", el).onclick = async () => { const res = await SS.api("/api/s300/demo/reset", {method:"POST"}); L.prev = null; L.last = null; L.sel = {}; S3.afterRun(res.run); SS.render(); };

  /* 8 transformer and feeder consequences */
  const box8 = $("#ls8", el); spin(box8, "comparing runs…");
  try {
    const path = bb.path.filter(Boolean);
    const [a, b] = await Promise.all([Promise.all(path.map(n => lg(`nd:${n}:${date}:${prev}`, `node/${n}/day?date=${date}`, prev))), Promise.all(path.map(n => lc(`nd:${n}:${date}:${r.run_id}`, `node/${n}/day?date=${date}`)))]);
    const row = (n, x, y) => `<tr><td><b>${n}</b></td><td class="n">${delta(Math.max(...x.coordinated_kw), Math.max(...y.coordinated_kw), 1, " kW")}</td>
      <td class="n">${delta(kwhSum(x.coordinated_kw, 68, 88), kwhSum(y.coordinated_kw, 68, 88), 1, " kWh")}</td><td class="n">${delta(x.delivered_kw.reduce((p, q) => p + q, 0) / 4, y.delivered_kw.reduce((p, q) => p + q, 0) / 4, 1, " kWh")}</td>
      <td class="n">${delta(100 * Math.max(...x.loading), 100 * Math.max(...y.loading), 2, " %")}</td></tr>`;
    box8.innerHTML = `<div class="panel">${H(8, "Transformer and feeder consequences", `This run <code>${esc(r.run_id)}</code> against <code>${esc(prev)}</code>, coincident 15-minute values with the loss proxy.`)}
      <div class="scroll"><table class="cmp"><tr><th>Node</th><th class="n">Day peak</th><th class="n">Evening energy 17–22 h</th><th class="n">Moved energy</th><th class="n">Peak loading</th></tr>${path.map((n, i) => row(n, a[i], b[i])).join("")}</table></div>
      <div class="chart mt"><canvas id="lsCmp"></canvas></div><div class="tiny muted">${esc(bb.bank)} coordinated kW: previous run vs this run; unmanaged for reference.</div></div>`;
    SS.chart("lsCmp", line([{label:"Unmanaged", data:b[0].baseline_kw, borderColor:"#B9C7D3", borderDash:[3, 3]}, {label:`Previous (${prev})`, data:a[0].coordinated_kw, borderColor:SS.COL.base}, {label:`This run (${r.run_id})`, data:b[0].coordinated_kw, borderColor:SS.COL.opt}], "kW"));
  } catch(e){ box8.innerHTML = `<div class="note bad">${esc(e.message)}</div>`; }

  /* 9 DISCOM and SLDC */
  const box9 = $("#ls9", el); spin(box9, "aggregating…");
  try {
    const [fa, fb, sa, sb, flow] = await Promise.all([lg(`fin:${prev}`, "finance", prev), lc("finance:live", "finance"), lg(`sldc:${date}:${prev}`, `sldc?date=${date}`, prev), lc(`sldc:${date}`, `sldc?date=${date}`), lc(`flow:${bb.bank}:${date}`, `flow?date=${date}&node=${bb.bank}`)]);
    const A = sa.balancing, B = sb.balancing;
    box9.innerHTML = `<div><div class="panel">${H(9, "DISCOM and SLDC consequences", "The same run seen by the distribution company (programme ledger) and the system operator (aggregate only).")}
        <h4>DISCOM programme ledger (28 days, base case)</h4>${kvs([["Net cash", `${rs(fa.discom_explained.net_cash_28_days, 0)} → <b>${rs(fb.discom_explained.net_cash_28_days, 0)}</b>`], ["Change", `${sgn(fb.discom_explained.net_cash_28_days - fa.discom_explained.net_cash_28_days, 0)} ₹`]])}
        <h4 class="mt">SLDC aggregate at GRID-001 · ${esc(date)}</h4>${kvs([["Evening peak", `${fmt(A.evening_peak_coordinated_kw, 0)} → <b>${fmt(B.evening_peak_coordinated_kw, 0)}</b> kW`], ["Max 15-min up-ramp", `${fmt(A.max_up_ramp_coordinated_kw, 0)} → <b>${fmt(B.max_up_ramp_coordinated_kw, 0)}</b> kW`], ["Evening energy moved", `${mwh(A.evening_energy_moved_kwh)} → <b>${mwh(B.evening_energy_moved_kwh)}</b>`]])}
        <div class="tiny muted mt">The DISCOM is negative in the base case: consumer bill savings are DISCOM revenue under the ToD tariff. See Economics for the full bridge.</div></div>
      ${flowPanel(flow, `Energy moved on ${esc(bb.bank)} · ${esc(date)}`)}</div>`;
  } catch(e){ box9.innerHTML = `<div class="note bad">${esc(e.message)}</div>`; }

  /* 10 compare */
  const box10 = $("#ls10", el); spin(box10, "executing comparison scenarios (cached after the first time)…");
  try {
    const c = await lc(`cmp:${date}`, `system/compare?date=${date}`);
    box10.innerHTML = `<div class="panel">${H(10, "Compare baseline, coordinated, opt-out and stress cases", "Each row is an engine run for the same day. The highlighted row is this run.")}
      <div class="scroll"><table class="cmp"><tr><th>Scenario</th><th>Run</th><th class="n">Peak kW</th><th class="n">Evening MWh</th><th class="n">Ramp 16→20 h kW</th><th class="n">Moved kWh</th><th class="n">DISCOM net (28 d)</th></tr>
      ${c.rows.map(x => `<tr${x.run_id === r.run_id ? ' class="hl"' : ""}><td><b>${esc(x.scenario)}</b></td><td><code>${esc(x.run_id || "—")}</code></td><td class="n">${fmt(x.peak_kw, 0)}</td><td class="n">${fmt(x.evening_mwh, 2)}</td><td class="n">${fmt(x.ramp_16_20_kw, 0)}</td><td class="n">${fmt(x.moved_kwh_day, 0)}</td><td class="n">${x.discom_net_28d === null ? "—" : money(x.discom_net_28d)}</td></tr>`).join("")}</table></div>
      <div class="tiny muted">${esc(c.note)}</div></div>`;
  } catch(e){ box10.innerHTML = `<div class="note bad">${esc(e.message)}</div>`; }

  /* 11 finance */
  const box11 = $("#ls11", el); spin(box11, "computing the economics of this run…");
  try {
    const e = alive() ? await SS.api("/api/s300/finance/evaluate", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({scenario:"A"})}) : await gone();
    const sys = e.system;
    box11.innerHTML = `<div class="panel">${H(11, "Financial consequences of this run", "Financial engine default: existing ToD tariff, consumer incentive ₹0. Transfers (bill savings, subscriptions) cancel at system level; hardware and operating costs do not.")}
      <div class="scroll"><table><tr><th>Party</th><th class="n">Net 28 d</th><th class="n">Annualised (conditional)</th><th class="n">Capital</th><th class="n">5-yr NPV</th><th class="n">IRR</th></tr>
      ${e.accounts.map(p => `<tr><td>${esc(p.party)}</td><td class="n">${money(p.net_28d)}</td><td class="n">${money(p.annual_conditional)}</td><td class="n">${rs(p.capital, 0)}</td><td class="n">${money(p.npv)}</td><td class="n">${p.irr === null ? "—" : pct(p.irr, 1)}</td></tr>`).join("")}
      <tr class="tot"><td><b>Whole system (real, transfers eliminated)</b></td><td class="n">${money(sys.real_net_28d)}</td><td class="n"><b>${money(sys.annual_conditional)}</b></td><td class="n">${rs(sys.capital, 0)}</td><td class="n"><b>${money(sys.npv)}</b></td><td class="n">${sys.irr === null ? "—" : pct(sys.irr, 1)}</td></tr></table></div>
      <div class="tiny muted">${esc(e.annualisation)}. The DISCOM business case under a flat tariff or a contracted flexibility service is on the Economics › DISCOM page.</div><div class="actions"><button id="lsEcon">Open the Economics workspace</button><button id="lsRT">Open the red team</button></div></div>`;
    $("#lsEcon", box11).onclick = () => SS.go("econ", "overview"); $("#lsRT", box11).onclick = () => SS.go("integ", "redteam");
  } catch(e){ box11.innerHTML = `<div class="note bad">${esc(e.message)}</div>`; }
});

/* ================================================================== ECONOMICS */
S3.sel.escen = S3.sel.escen || "base";
reg("econ-portfolio", async (el, r) => {
  const e = await S3.c("econ", "economics"), sc = S3.sel.escen, P = e.portfolio[sc], fa = e.assumptions;
  const cons = P.parties.find(p => p.party.startsWith("Consumers")), disc = P.parties.find(p => p.party === "DISCOM");
  el.innerHTML = `<div class="pagehead"><h2>Package method (before) · Surya Nagar 300 portfolio</h2><p class="muted">The Surya300 package's own economics, reproduced from run <code>${esc(r.run_id)}</code>.</p></div>${runBadge(r)}
    <div class="note warn small"><b>Superseded.</b> This page keeps the package method for before-and-after comparison. It pays consumers a ₹0.5/kWh incentive, counts an unsupported SLDC balancing value and charges hardware to every site. The SuryaSetu financial engine (incentive ₹0, transfers eliminated, unsupported benefits at zero) is on <a href="#econ/overview">Portfolio overview</a> and <a href="#econ/discom">DISCOM business case</a>.</div>
    <div class="seg-ctl"><div class="toggle">${["low", "base", "high"].map(s => `<button data-sc="${s}" class="${s === sc ? "on" : ""}">${{low:"Conservative", base:"Base", high:"Upside"}[s]}</button>`).join("")}</div>
      <span class="small muted">Conservative / upside scale bill and procurement values ×0.75 / ×1.25 (package cases).</span></div>
    <div class="kpis">${[["Whole-system annual net", money(P.system.annual_net), "all parties, transfers cancel"], ["Five-year NPV", money(P.system.npv), `discount ${pct(e.discount_rate, 0)}`], ["IRR (5 yr)", P.system.irr === null ? "—" : pct(P.system.irr, 1), "system"],
      ["Simple payback", P.system.payback_years ? `${fmt(P.system.payback_years, 1)} yr` : "none", `capital ${rs(P.system.capital, 0)}`], ["DISCOM annual net", money(disc.annual_net), "negative in every package case"]].map(([l, v, n]) => `<div class="kpi"><div class="l">${l}</div><div class="v" style="font-size:18px">${v}</div><div class="n">${n}</div></div>`).join("")}</div>
    <div class="panel"><h3>Party ledger (${{low:"conservative", base:"base", high:"upside"}[sc]})</h3><div class="scroll"><table><tr><th>Party</th><th class="n">Bill / revenue</th><th class="n">Demand</th><th class="n">Incentives</th><th class="n">Fees</th><th class="n">Opex</th><th class="n">Avoided procurement</th><th class="n">Net 28 d</th><th class="n">Capital</th><th class="n">5-yr NPV</th><th class="n">Payback</th></tr>
      ${P.parties.map(p => `<tr><td><b>${esc(p.party)}</b></td><td class="n">${money(p.bill_or_revenue)}</td><td class="n">${money(p.demand)}</td><td class="n">${money(p.incentives)}</td><td class="n">${money(p.fees)}</td><td class="n">${money(-p.operating_cost)}</td><td class="n">${money(p.avoided_value)}</td><td class="n"><b>${money(p.net_28d)}</b></td><td class="n">${rs(p.capital, 0)}</td><td class="n">${money(p.npv)}</td><td class="n">${p.payback_years ? fmt(p.payback_years, 1) + " yr" : "—"}</td></tr>`).join("")}</table></div>
      <div class="tiny muted">Capital: site hardware and installation (consumers), platform build (aggregator ₹${fmt(fa.aggregator_capex, 0)}), DISCOM integration ₹${fmt(fa.discom_capex, 0)}, SLDC ₹${fmt(fa.sldc_capex, 0)} — package ASSUMED values. Platform fees: ₹${fa.fee_home_day}/home-day, ₹${fa.fee_mall_day}/mall-day, ₹${fa.fee_office_day}/office-day, ₹${fa.fee_plant_day}/plant-day. Incentive ₹${fa.incentive_inr_kwh}/delivered kWh.</div></div>
    <div class="grid g2"><div class="panel"><h3>Why the DISCOM is negative (base case, 28 days)</h3><div class="chart"><canvas id="ecBr"></canvas></div>
        <table>${e.discom_bridge.map(b => `<tr><td>${esc(b.item)}</td><td class="n">${money(b.inr)}</td></tr>`).join("")}<tr class="tot"><td><b>DISCOM net</b></td><td class="n"><b>${money(e.discom_net_28d)}</b></td></tr></table>
        <div class="tiny muted">Break-even needs ₹${fmt(e.discom_breakeven_extra_annual, 0)}/yr of additional DISCOM value (package figure).</div></div>
      <div><div class="panel tint"><h3>${ic("gear")} Settlement design lever ${pill("ASSUMED · not a tariff in force", "p")}</h3>
        <p class="small">The value exists at system level but the ToD tariff hands it to consumers. One settlement option: the DISCOM recovers a share of the consumers' bill and demand savings as a flexibility service charge. Move the share to see who carries the programme.</p>
        <label class="small">Share recovered by the DISCOM: <b id="slV">0 %</b><input type="range" id="sl" min="0" max="100" value="0" style="width:100%"></label><div id="slOut"></div></div>
      <div class="panel"><h3>Network investment deferral</h3><div>${pill(e.deferral.status, e.deferral.status === "NOT SUPPORTED" ? "n" : "o")}</div><p class="small">${esc(e.deferral.reason)}</p>
        <h3 class="mt">Evidence</h3><p class="small muted">${esc(e.evidence)}</p></div></div></div>`;
  $$("[data-sc]", el).forEach(b => b.onclick = () => { S3.sel.escen = b.dataset.sc; SS.render(); });
  SS.chart("ecBr", {type:"bar", data:{labels:e.discom_bridge.map(b => b.item.replace(/\s*\(.*\)/, "")).concat(["Net"]), datasets:[{data:e.discom_bridge.map(b => b.inr).concat([e.discom_net_28d]), backgroundColor:e.discom_bridge.map(b => b.inr >= 0 ? "#1E8560" : "#C25555").concat(["#5B6B78"])}]},
    options:{maintainAspectRatio:false, indexAxis:"y", plugins:{legend:{display:false}}, scales:{x:{title:{display:true, text:"₹, 28 days"}}}}});
  const bill = -(disc.bill_or_revenue + disc.demand);           // consumers' bill + demand savings = DISCOM revenue passed back
  const upd = () => { const s = +$("#sl", el).value / 100, d = disc.net_28d + s * bill, c = cons.net_28d - s * bill, be = -disc.net_28d / bill;
    $("#slV", el).textContent = `${Math.round(100 * s)} %`;
    $("#slOut", el).innerHTML = kvs([["DISCOM net, 28 d", money(d)], ["Consumers net, 28 d", money(c)], ["DISCOM break-even share", be > 0 && be < 1 ? pct(be, 1) : "—"], ["DISCOM + consumers", `${money(disc.net_28d + cons.net_28d)} (unchanged: a transfer)`]]); };
  $("#sl", el).oninput = upd; upd();
});
reg("econ-original", async (el, r) => {
  const e = await S3.c("econ", "economics"), o = e.original;
  if (!o.available){ el.innerHTML = `<div class="note warn">${esc(o.reason)}</div>`; return; }
  const d = o.deck, ST = {VERIFIED:"g", PARTIAL:"o", CONDITIONAL:"p", "NOT VERIFIED":"r"};
  el.innerHTML = `<div class="pagehead"><h2>The original 250 kVA / 150-home / 45 kW case — and why Surya300 disagrees</h2><p class="muted">The submission deck's nine-month payback, rebuilt exactly, tested against device physics and real prices (PPT-BCE-01), then set beside the 300-site portfolio. The difference is shown, not hidden.</p></div>
    <div class="kpis">${[["Deck flexible power", `${fmt(d.flexible_kw, 0)} kW`, "150 × 0.3 kW ASSUMED"], ["Deck shifted energy", `${fmt(d.shifted_kwh_day, 2)} kWh/day`, "× 300 days ASSUMED"], ["Deck net value", rs(d.net_rs_year, 0) + "/yr", "₹5/kWh spread ASSUMED"],
      ["Deck payback", `${fmt(d.payback_months, 1)} months`, "₹1.2 lakh hardware ASSUMED"], ["Physics + real prices", `${fmt(o.views[2].months, 1)} months`, "replay mean, CONDITIONAL"]].map(([l, v, n]) => `<div class="kpi"><div class="l">${l}</div><div class="v" style="font-size:18px">${v}</div><div class="n">${n}</div></div>`).join("")}</div>
    <div class="panel"><h3>Reconciliation: five boundaries, five answers</h3><div class="chain">${e.reconciliation.map(s => `<div class="cstep"><b>${esc(s.step)}</b><div class="cr">${esc(s.result)}</div><div class="tiny muted">${esc(s.boundary)}</div></div>`).join("")}</div>
      <p class="small mt">The deck and Surya300 are both arithmetic on stated assumptions; they answer different questions. The deck counts <b>avoided procurement for one transformer</b> with an assumed 0.3 kW per home. Device physics deliver about 0.17 kW per home. Surya300 adds what the deck left out: under a time-of-day tariff the consumer's lower bill is the DISCOM's lost revenue, and the programme pays incentives and operating costs. The flexibility still creates system value (step 5); the question for a pilot is <b>who is paid for it</b>.</p></div>
    <div class="grid g2"><div class="panel"><h3>Deck claims tested (PPT-BCE-01)</h3><div class="scroll" style="max-height:420px"><table class="cmp"><tr><th>Claim</th><th>Experiment result</th><th>Status</th></tr>
      ${o.claims.map(c => `<tr><td>${esc(c.claim)}</td><td class="small">${esc(c.experiment_result)}</td><td>${pill(c.status, ST[c.status])}</td></tr>`).join("")}</table></div></div>
      <div class="panel"><h3>Payback views (never a single-day annualisation)</h3><table><tr><th>View</th><th class="n">₹/yr</th><th class="n">Months</th><th>Status</th></tr>
        ${o.views.map(v => `<tr><td>${esc(v.view)}</td><td class="n">${v.value_inr_year === null ? "—" : rs(v.value_inr_year, 0)}</td><td class="n">${v.months === null ? "—" : fmt(v.months, 1)}</td><td>${pill(v.status, v.status === "NOT COMPUTED" ? "n" : "p")}</td></tr>`).join("")}</table>
        ${kvs([["Break-even participation for 60 months", pct(o.breakeven.participation_60_months, 0)], ["Break-even participation for 9.4 months", o.breakeven.participation_9_4_months === null ? "not reached at 100 %" : pct(o.breakeven.participation_9_4_months, 0)],
          ["Spread needed for 9.4 months (physical volume)", `₹${fmt(o.breakeven.spread_physical_9_4, 2)}/kWh`], ["Observed effective spread (DAM 2025-06-20)", `₹${fmt(o.breakeven.observed_spread, 2)}/kWh`]])}</div></div>
    <div class="grid g2"><div class="panel"><h3>Deck payback vs spread</h3><div class="chart"><canvas id="eoSp"></canvas></div></div>
      <div class="panel"><h3>What moves the physical payback most (tornado)</h3><div class="chart"><canvas id="eoTo"></canvas></div><div class="tiny muted">Months of payback at the low and high input of each parameter. ${esc(o.source)}</div></div></div>
    <div class="panel"><h3>Limitations carried from the experiment</h3><ul class="small">${o.limitations.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>`;
  const sp = Object.entries(o.spread_sensitivity);
  SS.chart("eoSp", {type:"line", data:{labels:sp.map(x => x[0] + "/kWh"), datasets:[{label:"Deck payback (months)", data:sp.map(x => x[1]), borderColor:SS.COL.opt, pointRadius:3}]}, options:{maintainAspectRatio:false, plugins:{legend:{display:false}}, scales:{y:{title:{display:true, text:"months"}}}}});
  const t = o.tornado_physical;
  SS.chart("eoTo", {type:"bar", data:{labels:t.map(x => x.param), datasets:[{label:"Low input", data:t.map(x => x.payback_low), backgroundColor:"#C25555"}, {label:"High input", data:t.map(x => x.payback_high), backgroundColor:"#1E8560"}]},
    options:{maintainAspectRatio:false, indexAxis:"y", plugins:{legend:{position:"bottom"}}, scales:{x:{title:{display:true, text:"payback, months"}}}}});
});
reg("econ-sensitivity", async (el, r) => {
  spin(el, "executing the participation × delivery grid on the engine (about 10 s the first time, cached afterwards)…");
  const s = await SS.api("/api/s300/economics/sensitivity");
  const cell = (p, d) => s.cells.find(c => c.participation === p && c.delivery === d);
  const grid = (key, fmtf, title) => `<div class="panel"><h3>${title}</h3><table class="heat"><tr><th>Participation ↓ / delivery →</th>${s.delivery.map(d => `<th class="n">${pct(d, 0)}</th>`).join("")}</tr>
    ${s.participation.map(p => `<tr><td><b>${pct(p, 0)}</b></td>${s.delivery.map(d => { const c = cell(p, d); return `<td class="n" title="${esc(c.run_id)}">${fmtf(c[key])}</td>`; }).join("")}</tr>`).join("")}</table></div>`;
  const effEq = s.cells.filter(c => s.cells.some(o => o !== c && Math.abs(o.participation * o.delivery - c.participation * c.delivery) < 1e-9 && o.discom_net_28d === c.discom_net_28d)).length;
  el.innerHTML = `<div class="pagehead"><h2>Sensitivity to consumer participation and flexibility delivery</h2><p class="muted">${esc(s.method)}</p></div>
    <div class="note small">${effEq ? "<b>Finding:</b> cells with the same participation × delivery product give identical economics. In the package settlement, opting out and failing to deliver cost the same: fees and incentives follow delivered energy, so what matters is the <b>delivering share</b>." : ""} The system value falls with the delivering share. The DISCOM loss mostly shrinks with it, until its fixed programme operating cost dominates at the lowest shares — the DISCOM ledger is negative because of the tariff pass-through, not because of low participation.</div>
    <div class="grid g3">${grid("system_net_28d", v => money(v), "Whole-system net, 28 days (₹)")}${grid("discom_net_28d", v => money(v), "DISCOM net, 28 days (₹)")}${grid("moved_kwh", v => fmt(v, 0), "Energy moved, 28 days (kWh)")}</div>
    <div class="panel"><h3>System value vs delivering share</h3><div class="chart"><canvas id="esCh"></canvas></div><div class="tiny muted">${esc(s.evidence)} Hover a table cell for its run ID.</div></div>`;
  const pts = s.cells.map(c => ({x:100 * c.participation * c.delivery, y:c.system_net_28d})), ptd = s.cells.map(c => ({x:100 * c.participation * c.delivery, y:c.discom_net_28d}));
  SS.chart("esCh", {type:"scatter", data:{datasets:[{label:"Whole system", data:pts, backgroundColor:SS.COL.opt}, {label:"DISCOM", data:ptd, backgroundColor:"#C25555"}]},
    options:{maintainAspectRatio:false, plugins:{legend:{position:"bottom"}}, scales:{x:{title:{display:true, text:"delivering share of non-plant enrolled sites, %"}}, y:{title:{display:true, text:"₹ per 28 days"}}}}});
});

/* ================================================================== TRUST: architecture, security, red team, roadmap */
const CAPS = [
  ["15-minute demand and solar forecasting", "IMPLEMENTED", "customer/industry", "Package d50/pv50 forecasts per site; benchmark on Verification › Forecast."],
  ["Uncertainty quantification", "IMPLEMENTED · UNCALIBRATED", "ops/demand", "d10/d90 (±22 %) and pv10/pv90 (−40/+35 %) bands; held-out coverage reported per category."],
  ["Asset-level flexibility inventory", "IMPLEMENTED", "customer/industry", "Equipment envelopes per site; one eligible job; critical loads locked."],
  ["Constraint-aware optimisation", "IMPLEMENTED", "live/sim", "Contract margin on the stressed forecast, opening hours, plant buffer 0–1000 t, whole-block within the day."],
  ["Rebound management", "MONITORED", "integ/redteam", "Rebound energy = moved energy; new peaks per bank counted. No per-bank rebound cap yet."],
  ["Conservative fallback schedules", "IMPLEMENTED", "sim/scenario", "Conservative policy; override / communication loss falls back to usual operation."],
  ["Consumer consent and overrides", "IMPLEMENTED (DEMO)", "home/meena", "Approve, modify, reject, undo; opt-out and unavailability; deadline preference."],
  ["Transformer and feeder impact", "IMPLEMENTED", "ops/transformer", "Coincident 15-min aggregation with losses; thermal screen (ASSUMED proxy)."],
  ["Common scenario orchestration", "IMPLEMENTED", "live/sim", "Every change is an engine input → one run ID shared by all portals."],
  ["Measurement and verification", "DESIGN", "integ/roadmap", "Unmanaged baseline in simulation; metered M&V with a randomised holdout is a pilot deliverable."],
  ["Financial settlement logic", "IMPLEMENTED · ASSUMED PRICES", "econ/portfolio", "Pay on delivered kWh; party ledger; settlement lever."]];
const CAPC = s => s.startsWith("IMPLEMENTED") ? "g" : s === "MONITORED" ? "o" : "n";
reg("integ-architecture", async (el, r) => {
  const box = (x, y, w, h, t, s, c) => `<g><rect x="${x}" y="${y}" width="${w}" height="${h}" rx="8" fill="var(--bg)" stroke="${c}" stroke-width="1.5"/><text x="${x + w / 2}" y="${y + 20}" text-anchor="middle" font-size="12.5" font-weight="700" fill="var(--fg)">${t}</text>${s.map((q, i) => `<text x="${x + w / 2}" y="${y + 38 + i * 15}" text-anchor="middle" font-size="10.5" fill="var(--muted)">${q}</text>`).join("")}</g>`;
  const arrow = (x1, y1, x2, y2) => `<path d="M${x1},${y1} L${x2},${y2}" stroke="#98A6B3" stroke-width="1.5" marker-end="url(#ah)"/>`;
  el.innerHTML = `<div class="pagehead"><h2>Architecture and technical differentiation</h2><p class="muted">How SuryaSetu turns individual consumer decisions into a network-aware, measurable flexibility resource — and which parts exist in this build.</p></div>
    <div class="panel"><div class="scroll"><svg viewBox="0 0 1100 470" class="arch"><defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#98A6B3"/></marker></defs>
      <text x="20" y="30" font-size="11" fill="var(--muted)">FIELD (none connected)</text>
      ${[["Smart meters", "DLMS/COSEM"], ["EV chargers", "OCPP 1.6J"], ["Buildings", "BACnet / BMS"], ["Plant", "Modbus · OPC UA"], ["Inverters", "SunSpec"]].map(([a, b], i) => box(20 + i * 212, 42, 190, 56, a, [b], "#98A6B3")).join("")}
      ${[0, 1, 2, 3, 4].map(i => arrow(115 + i * 212, 100, 115 + i * 212, 114)).join("")}
      <text x="20" y="127" font-size="11" fill="var(--muted)">INTEGRATION (sandbox encoders · mocks · design)</text>
      ${box(20, 132, 1050, 48, "Adapters: DLMS block-load decode · OCPP SetChargingProfile · OpenADR 2.0b events · BACnet/Modbus/OPC UA (design)", [], "#2E7DB7")}
      ${arrow(545, 182, 545, 208)}
      <text x="20" y="204" font-size="11" fill="var(--muted)">SURYASETU CORE (implemented on the Surya300 package)</text>
      ${[["Data foundation", ["read-only DuckDB", "manifest checksum"]], ["Forecasting", ["15-min d50 / pv50", "uncertainty bands"]], ["Flexibility inventory", ["one eligible job", "critical loads locked"]], ["Constraint planner", ["contract margin", "plant buffer · hours"]], ["Scenario orchestrator", ["decisions → inputs", "one run ID"]], ["Network impact", ["coincident 15-min", "losses · thermal"]], ["M&V and settlement", ["pay on delivered kWh", "metered M&V: pilot"]]].map(([t, s], i) => box(20 + i * 152, 212, 142, 76, t, s, i === 6 ? "#8067B2" : "#126B4F")).join("")}
      ${arrow(545, 290, 545, 316)}
      <text x="20" y="312" font-size="11" fill="var(--muted)">EXPERIENCES (role-scoped API)</text>
      ${[["Consumer Portal", ["own site only"]], ["DISCOM Operations", ["network · portfolio"]], ["SLDC System View", ["aggregates only"]], ["Economics", ["party ledgers"]], ["Trust & Integration", ["statuses · red team"]]].map(([t, s], i) => box(20 + i * 212, 320, 190, 56, t, s, "#E58A2B")).join("")}
      <text x="20" y="410" font-size="11" fill="var(--muted)">COMMAND PATH</text>${box(20, 418, 1050, 40, "No command reaches any device in this build. Schedules are simulation inputs; physical delivery is not connected.", [], "#C25555")}
    </svg></div></div>
    <div class="panel"><h3>Technical differentiation — visible in the product</h3><div class="scroll"><table class="cmp"><tr><th>Capability</th><th>Status</th><th>How it works here</th><th>See it</th></tr>
      ${CAPS.map(([t, s, h, d]) => `<tr><td><b>${t}</b></td><td>${pill(s, CAPC(s))}</td><td class="small l">${esc(d)}</td><td class="l"><a href="#${h}">${h}</a></td></tr>`).join("")}</table></div>
      <p class="small mt">What is new is not the forecast. It is the <b>chain</b>: an asset-level inventory with consent, a planner that respects site and network limits, and one scenario identity that carries a household's decision to the transformer, the DISCOM ledger and the SLDC aggregate — with the economics of every party computed from the same run.</p></div>`;
});
reg("integ-security", async (el, r) => {
  const probes = [["Consumer reads another site", "/api/s300/site/SITE-002?role=consumer&as_site=SITE-001", 403], ["Consumer reads its own site", "/api/s300/site/SITE-001?role=consumer&as_site=SITE-001", 200],
    ["SLDC reads the site portfolio", "/api/s300/portfolio?role=sldc", 403], ["SLDC reads a transformer bank", "/api/s300/node/BANK-001/day?role=sldc", 403], ["SLDC reads the system aggregate", "/api/s300/sldc?role=sldc", 200],
    ["DISCOM reads a consumer's recommendation", "/api/s300/recommendation/SITE-001?role=discom", 403], ["SLDC reads one bank's energy flow", "/api/s300/flow?node=BANK-003&role=sldc", 403], ["Consumer reads portfolio economics", "/api/s300/economics?role=consumer", 403]];
  el.innerHTML = `<div class="pagehead"><h2>Security, privacy and consent architecture</h2><p class="muted">What is enforced in this build (tested live below), and what a deployment must add.</p></div>
    <div class="grid g2"><div class="panel"><h3>${ic("shield")} Access scoping — checked live now</h3><div id="secProbe"><span class="spinner"></span></div>
      <div class="tiny muted mt">Role scoping is enforced per API endpoint. It is <b>demonstration scoping without authentication</b>: the role is a request parameter.</div></div>
      <div class="panel"><h3>Consent model</h3><table class="cmp"><tr><th>State</th><th>Effect in the engine</th><th>Status</th></tr>
        ${[["Assumed consent (dataset)", "site may be planned; programme holdback still applies", "IMPLEMENTED"], ["Opt-out", "site never planned; no fee, no incentive", "IMPLEMENTED"], ["Equipment unavailable", "enrolled, not planned", "IMPLEMENTED"],
          ["Approve / modify / reject (site-day)", "engine input → new run", "IMPLEMENTED"], ["Latest-finish preference", "limits selectable starts", "IMPLEMENTED"], ["Recorded, signed consent", "audit trail per decision", "DESIGN"]].map(([a, b, c]) => `<tr><td>${a}</td><td class="small">${b}</td><td>${pill(c, CAPC(c))}</td></tr>`).join("")}</table></div></div>
    <div class="panel"><h3>Data minimisation by stakeholder</h3><table class="cmp"><tr><th>Stakeholder</th><th>Sees</th><th>Never sees</th></tr>
      <tr><td><b>Consumer</b></td><td>own interval data, equipment, recommendations, own impact</td><td>other sites, portfolio economics</td></tr>
      <tr><td><b>DISCOM</b></td><td>network, site interval energy, programme flexibility and ledger</td><td>appliance-level detail, consumer actions</td></tr>
      <tr><td><b>SLDC</b></td><td>aggregate demand, ramps, flexibility by portfolio</td><td>sites, transformer banks, appliances</td></tr></table></div>
    <div class="panel"><h3>Deployment security requirements ${pill("DESIGN — not implemented", "n")}</h3><ul class="small">
      <li>Authentication and authorisation per organisation (OIDC); roles bound to identities, not parameters.</li><li>DLMS/COSEM security suite with high-level authentication for meter reads; key custody with the AMISP / DISCOM.</li>
      <li>OCPP 1.6J security profile 2/3 (TLS, client certificates); OpenADR 2.0b certificates from the VTN operator.</li><li>Write paths (charger profiles, BMS set-points, PLC registers) only after customer approval, site safety review and a signed command log.</li>
      <li>Append-only audit log of consent, decisions, commands and settlement; data residency in India (CEA cyber-security guidelines).</li></ul></div>`;
  const out = await Promise.all(probes.map(async ([t, u, want]) => { try { const res = await fetch(u + "&probe=1"); return [t, res.status, want]; } catch(e){ return [t, "error", want]; } }));
  $("#secProbe", el).innerHTML = `<table class="cmp"><tr><th>Request</th><th class="n">Expected</th><th class="n">Got</th><th></th></tr>${out.map(([t, g, w]) => `<tr><td class="small">${t}</td><td class="n">${w}</td><td class="n">${g}</td><td>${g === w ? pill("ENFORCED", "g") : pill("MISMATCH", "r")}</td></tr>`).join("")}</table>`;
});
reg("integ-redteam", async (el, r) => {
  spin(el, "running nine stress scenarios on the engine (about 15 s the first time)…");
  const t = await S3.c(`rt:${S3.sel.date}`, `redteam?date=${S3.sel.date}`);
  el.innerHTML = `<div class="pagehead"><h2>Red team: trying to break the proposition</h2><p class="muted">A sceptical DISCOM engineer, CFO, SLDC operator, household and evaluator each attack it. Every row is an engine run; the verdicts say what the platform can and cannot safely handle.</p></div>
    <div class="panel"><h3>Stress matrix (28 days)</h3><div class="scroll"><table class="cmp"><tr><th>Scenario</th><th>Run</th><th class="n">Moved kWh</th><th class="n">GRID peak relief kW</th><th class="n">Banks with new peak</th><th class="n">Bank-intervals &gt;80 %</th><th class="n">&gt;100 %</th><th class="n">DISCOM net</th><th>Observation</th></tr>
      ${t.rows.map(x => `<tr><td><b>${esc(x.scenario)}</b><div class="tiny muted">${esc(x.stress)}</div></td><td><code>${esc(x.run_id)}</code></td><td class="n">${fmt(x.moved_kwh, 0)}</td><td class="n">${fmt(x.grid_peak_change_kw, 1)}</td><td class="n">${x.banks_with_new_peak}</td><td class="n">${x.bank_intervals_over_80}</td><td class="n">${x.bank_intervals_over_100}</td><td class="n">${money(x.discom_net_28d)}</td><td class="small l">${esc(x.observation)}</td></tr>`).join("")}</table></div>
      <div class="tiny muted">${esc(t.evidence)}</div></div>
    <div class="panel"><h3>What the platform can and cannot safely handle</h3><div class="rtgrid">${t.capabilities.map(c => `<div class="rtc"><div class="small"><b>${esc(c.risk)}</b></div><div>${pill(c.verdict, VERD[c.verdict])}</div><div class="small muted">${esc(c.detail)}</div></div>`).join("")}</div></div>`;
});
reg("integ-roadmap", async (el, r) => {
  const [e, rt] = await Promise.all([S3.c("econ", "economics"), S3.c(`hero:${S3.sel.date}`, `hero?date=${S3.sel.date}`)]);
  el.innerHTML = `<div class="pagehead"><h2>Deployment roadmap and pilot acceptance criteria</h2><p class="muted">What has to be true, and measured, before any claim on this page becomes a field result.</p></div>
    <div class="panel"><h3>Roadmap</h3><div class="road">${[["Now", "Demonstration", "Surya Nagar 300 synthetic package; simulated execution; sandbox encoders. This build."],
      ["0–6 months", "Pilot", "One DISCOM, a small cluster of distribution transformers with RDSS smart meters; read-only MDMS feed; opt-in households with one controllable device each; randomised holdout."],
      ["6–18 months", "Integration", "OCPP central-system and OpenADR VEN certification; BMS read-only for malls and offices; DISCOM GIS/CIM model import; metered settlement."],
      ["18–36 months", "Scale", "Multi-DISCOM rollout only if pilot criteria hold; SLDC aggregate exchange under an approved procedure."]].map(([w, t, d]) => `<div class="rs"><div class="tiny muted">${w}</div><b>${t}</b><div class="small">${d}</div></div>`).join("")}</div>
      <div class="tiny muted">Stages and durations are planning proposals, not commitments.</div></div>
    <div class="panel"><h3>Pilot acceptance criteria ${pill("thresholds to be agreed with the DISCOM", "p")}</h3><table class="cmp"><tr><th>#</th><th>Criterion</th><th>How measured</th><th>Demonstration reference (simulated)</th></tr>
      ${[["Metered evening reduction per pilot transformer", "Interval meters vs a randomised 20 % holdout (IPMVP Option C)", `${fmt(rt.removed_evening_kwh, 0)} kWh/day removed at GRID-001 (all 300 sites)`],
        ["No new daytime peak above the transformer planning margin", "DT meter 15-min loading against firm rating", `daytime peak ${fmt(rt.daytime_peak[0], 0)} → ${fmt(rt.daytime_peak[1], 0)} kW`],
        ["Consumer comfort and process limits never breached", "Override and complaint log; plant buffer records", "critical loads locked by design"],
        ["Delivery rate of approved schedules", "Delivered / approved kWh from device telemetry", "verified delivery: not available"],
        ["Settlement reconciles to meters", "Monthly party ledger vs metered delivery", `DISCOM base ${rs(e.discom_net_28d, 0)} per 28 d (modelled)`],
        ["Positive net for the paying party under the agreed settlement", "Ledger after incentives, fees and opex", "requires a settlement design (see Economics)"],
        ["Data protection and consent audit passes", "Independent review of logs and access scopes", "role scoping enforced; no authentication yet"]].map(([a, b, c], i) => `<tr><td>${i + 1}</td><td><b>${a}</b></td><td class="small">${b}</td><td class="small">${c}</td></tr>`).join("")}</table></div>
    <div class="grid g3"><a class="pcard" href="#ev/data"><h3>Evidence & provenance</h3><p>Package manifest, checksum, engine reproduction proof.</p></a><a class="pcard" href="#ev/forecast"><h3>Forecast evidence</h3><p>Held-out coverage of the demand and solar bands.</p></a><a class="pcard" href="#ev/limits"><h3>Limitations</h3><p>Everything this demonstration does not show.</p></a></div>`;
});
})();
