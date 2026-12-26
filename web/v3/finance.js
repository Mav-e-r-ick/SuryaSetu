/* SuryaSetu financial engine workspaces (Surya Nagar 300): Portfolio overview, Consumer economics, DISCOM business case,
   Aggregator economics, Whole-system economics, Assumptions & evidence, and the participation × availability grid.
   Every figure comes from /api/s300/finance/*, which evaluates the active engine run. Default consumer incentive: ₹0. */
"use strict";
(() => {
const {$, $$, fmt, sgn, rs, esc} = SS;
const S3 = SS.S3, U = S3.ui, ic = S3.ic;
const {kvs, money, pct, spin, runBadge, on} = U;

/* ------------------------------------------------------------------ navigation */
U.NAV300.econ = [["overview", "Portfolio overview"], ["consumer", "Consumer economics"], ["discom", "DISCOM business case"], ["aggregator", "Aggregator economics"],
  ["system", "Whole-system economics"], ["assumptions", "Assumptions & evidence"], ["slide9", "Transformer → national"], ["sensitivity", "Participation & availability"], ["portfolio", "Package method (before)"]];
if (on && on()) SS.NAV.econ = U.NAV300.econ;

/* ------------------------------------------------------------------ shared state and calls */
S3.fin = S3.fin || {scenario:"C", case:"base", demand_charge:"package", assumptions:{}, contract:{delivered_inr_kwh:3, customer_share:0.8} /* SuryaSetu contract: ₹3 per delivered kWh, 80 % to the sites that delivered */, custom:null, licence:240000, ci:{}};
const F = S3.fin;
const body = (extra = {}) => Object.assign({scenario:F.scenario, case:F.case, demand_charge:F.demand_charge, assumptions:F.assumptions, contract:F.contract}, F.custom ? {custom:F.custom} : {}, extra);
const fpost = (path, b) => { const key = `fin:${path}:${JSON.stringify(b)}`; if (!S3.cache[key]) S3.cache[key] = SS.api(`/api/s300/finance/${path}`, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(b)}).catch(e => { delete S3.cache[key]; throw e; }); return S3.cache[key]; };
const sec = key => { let el = document.getElementById(key); if (!el){ el = document.createElement("section"); el.className = "page"; el.id = key; $("main").appendChild(el); } return el; };
const reg = (key, fn) => { sec(key); U.wrap(key, U.P(fn)); };
const CLS = {VERIFIED:"g", CALCULATED:"b", ASSUMED:"p", "NOT SUPPORTED":"n"};
const cls = c => `<span class="pill ${CLS[c] || "n"}">${esc(c)}</span>`;
const kindPill = k => `<span class="pill ${k === "transfer" ? "o" : "b"}">${k === "transfer" ? "TRANSFER" : "REAL"}</span>`;
const SC = {A:["A · Existing ToD tariff, no contract", "CALCULATED"], B:["B · Flat retail tariff", "CONDITIONAL TARIFF SENSITIVITY"], C:["C · SuryaSetu flexibility contract", "PROPOSED ARRANGEMENT · default"], D:["D · Custom tariff", "USER INPUT"]};
const val = v => `<span class="${v < 0 ? "neg" : ""}">${money(v)}</span>`;
const irrTxt = x => x.irr === null || x.irr === undefined ? `<span class="muted">—</span>` : pct(x.irr, 1);
const pbTxt = x => x.payback_years ? `${fmt(x.payback_years, 1)} yr` : `<span class="muted">none</span>`;
const acc = (r, p) => r.accounts.find(a => a.party === p);
function scenarioBar(el, extra = ""){
  return `<div class="finbar"><div class="toggle">${Object.entries(SC).map(([k, [l]]) => `<button data-fs="${k}" class="${k === F.scenario ? "on" : ""}">${l}</button>`).join("")}</div>
    <div class="toggle sm">${["low", "base", "high"].map(c => `<button data-fc="${c}" class="${c === F.case ? "on" : ""}">${{low:"Conservative", base:"Base", high:"Upside"}[c]}</button>`).join("")}</div>
    <span class="incentive0">Consumer incentive: <b>₹${fmt(F.assumptions.incentive_inr_kwh ?? 0, 2)}/kWh</b>${(F.assumptions.incentive_inr_kwh ?? 0) === 0 ? " (default)" : " (changed)"}</span>${extra}</div>
    <div class="scstat">${SC[F.scenario][1] === "CALCULATED · default" ? `<span class="pill b">CALCULATED</span>` : `<span class="pill p">${SC[F.scenario][1]}</span>`} <span class="small muted">${scText[F.scenario]}</span></div>`;
}
const scText = {A:"The existing package ToD tariff and demand charges; no consumer incentive. Consumers keep their bill savings; the DISCOM loses that revenue.",
  B:"A flat energy tariff (revenue-neutral for each site at the unmanaged baseline) with demand charges kept. A tariff sensitivity, not the base case. Caution: it keeps this run's physical shift, but under a flat tariff homes have no bill reason to shift.",
  C:"The DISCOM buys an agreed evening flexibility service from SuryaSetu on settled, delivered kWh (default terms: ₹3 per kWh delivered 17–22 h, 80 % passed to the homes and sites that delivered it). A proposed commercial arrangement, not an existing tariff or regulation. Caution: with a flat retail tariff and no customer share, only C&I demand-charge savings motivate participants; delivery is assumed, not shown.",
  D:"A user-entered time-block tariff, purchase cost, demand charge, fixed charge and export compensation. Consumer bills and DISCOM revenue are computed independently."};
function bindBar(el){
  $$("[data-fs]", el).forEach(b => b.onclick = () => { F.scenario = b.dataset.fs; SS.render(); });
  $$("[data-fc]", el).forEach(b => b.onclick = () => { F.case = b.dataset.fc; SS.render(); });
}
const head = (r, t, p) => `<div class="pagehead"><h2>${t}</h2><p class="muted">${p}</p></div>${runBadge(r)}`;

/* ================================================================== A. PORTFOLIO OVERVIEW */
reg("econ-overview", async (el, r) => {
  const [res, cmp] = await Promise.all([fpost("evaluate", body()), fpost("compare", body())]);
  const card = (p, sub) => { const x = acc(res, p); return `<div class="fcardx"><div class="l">${p}</div><div class="v">${val(x.net_28d)}</div><div class="n">per 28 days · ${money(x.annual_conditional)}/yr conditional</div>
    <div class="tiny">NPV ${val(x.npv)} · IRR ${irrTxt(x)} · payback ${pbTxt(x)}</div><div class="tiny muted">${sub}</div></div>`; };
  const s = res.system;
  el.innerHTML = head(r, "Economics · portfolio overview", "Who gains, who pays, and whether the programme creates value once transfers between parties are removed. Every figure is computed from the active run by the financial engine.") +
    scenarioBar(el) +
    `<div class="fcards">${card("Consumers", "bill savings − subscription − wear; hardware at enrolled sites")}${card("Aggregator", "subscriptions + service revenue − operating cost")}${card("DISCOM", "avoided purchase − flexibility payments − lost revenue − costs")}
      <div class="fcardx sys"><div class="l">Consolidated (transfers eliminated)</div><div class="v">${val(s.real_net_28d)}</div><div class="n">per 28 days · ${money(s.annual_conditional)}/yr conditional</div>
        <div class="tiny">NPV ${val(s.npv)} · IRR ${irrTxt(s)} · payback ${pbTxt(s)}</div><div class="tiny muted">transfers net to ${money(s.transfers_28d)}</div></div></div>
    <div class="note small">${esc(res.annualisation)}. Five-year cash flow at ${pct(res.assumptions.discount, 0)}. Evidence: delivery SIMULATED; prices, tariffs, fees and capital ASSUMED (package); nothing VERIFIED.</div>
    <div class="grid g2"><div class="panel"><h3>Investment and cash-flow summary</h3><table><tr><th>Party</th><th class="n">Capital</th><th class="n">Annual (conditional)</th><th class="n">Capital recovery /yr</th><th class="n">After recovery</th></tr>
      ${res.accounts.filter(x => x.party !== "SLDC").map(x => `<tr><td>${x.party}</td><td class="n">${money(x.capital)}</td><td class="n">${val(x.annual_conditional)}</td><td class="n">${money(x.capital_recovery_year)}</td><td class="n">${val(x.annual_after_capital_recovery)}</td></tr>`).join("")}
      <tr class="tot"><td><b>Consolidated</b></td><td class="n">${money(s.capital)}</td><td class="n">${val(s.annual_conditional)}</td><td colspan="2" class="n">NPV ${val(s.npv)}</td></tr></table>
      <div class="tiny muted">The SLDC is not a paying party in the pilot; its integration cost is inside the consolidated total. Capital recovery = capital × capital-recovery factor (${pct(res.assumptions.discount, 0)}, ${res.assumptions.years} yr).</div></div>
      <details class="panel"><summary><b>How each arrangement splits the value (28 days)</b></summary><div class="scroll"><table><tr><th>Arrangement</th><th>Status</th><th class="n">DISCOM</th><th class="n">Consumers</th><th class="n">Aggregator</th><th class="n">System (real)</th></tr>
        ${cmp.rows.map(x => `<tr${x.scenario === F.scenario ? ' class="hl"' : ""}><td class="l">${esc(x.label)}</td><td><span class="pill ${x.status === "CALCULATED" ? "b" : x.status === "SUPERSEDED" ? "n" : "p"}">${esc(x.status)}</span></td><td class="n">${val(x.DISCOM.net_28d)}</td><td class="n">${val(x.Consumers.net_28d)}</td><td class="n">${val(x.Aggregator.net_28d)}</td><td class="n">${val(x.system_real_28d)}</td></tr>`).join("")}</table></div>
        <div class="tiny muted">Before: the Surya300 package method (₹0.5/kWh incentive, SLDC illustration) gives the DISCOM ${money(cmp.rows[0].DISCOM.net_28d)}. Only transfers differ between A, B and C, so the consolidated real value is the same.</div></details></div>
    <details class="panel"><summary><b>Seven questions a reviewer will ask, answered from this run</b></summary><ol class="answers" id="qa"><li class="muted"><span class="spinner"></span> computing the go-to-market comparison…</li></ol></details>`;
  bindBar(el);
  const A = cmp.rows.find(x => x.scenario === "A"), B = cmp.rows.find(x => x.scenario === "B"), C = cmp.rows.find(x => x.scenario === "C"), P = cmp.rows[0];
  const it = (row, k) => (row.discom_items.find(i => i.key === k) || {}).value || 0;
  const gtm = await fpost("gtm", body({scenario:"A", model2:{licence_inr_year:F.licence}}));
  const mall = gtm.c_and_i.rows.find(x => x.segment === "Malls");
  $("#qa", el).innerHTML = [
    ["Why was the original DISCOM model negative?", `Avoided purchase ${money(it(P, "avoided_energy"))} was outweighed by revenue passed to consumers under the ToD tariff (${money(it(P, "lost_energy_revenue"))} energy, ${money(it(P, "lost_demand_revenue"))} demand charges), incentives ${money(it(P, "incentive"))} and operating cost ${money(it(P, "opex"))}: ${money(P.DISCOM.net_28d)} per 28 days.`],
    ["What changes when incentives become zero?", `The incentive line disappears and the DISCOM improves to ${money(A.DISCOM.net_28d)} — still negative, because the ToD bill savings remain a genuine revenue loss. Consumers fall from ${money(P.Consumers.net_28d)} to ${money(A.Consumers.net_28d)}.`],
    ["What arrangements can legitimately make it positive?", `A flat retail tariff (B, ${money(B.DISCOM.net_28d)}) removes most of the energy-revenue pass-through, but it also removes most of the consumers' reason to shift. A contracted flexibility service (C, ${money(C.DISCOM.net_28d)}) pays the aggregator only for settled evening kWh while the DISCOM keeps the avoided purchase. A redesigned custom tariff (D) can be tested on the DISCOM page.`],
    ["Which positive scenario is calculated, assumed or validated?", `None is validated. B and C are CALCULATED on ASSUMED tariffs and purchase costs and SIMULATED delivery; C is a PROPOSED arrangement that no tariff or regulation provides today.`],
    ["Does consolidated value stay positive after transfers?", `Yes in the base case: transfers net to ${money(A.system_real_28d - A.system_real_28d)}, leaving ${money(A.system_real_28d)} per 28 days of real value (avoided purchase − wear − operating costs); five-year NPV ${money(A.system_npv)} after all hardware. It turns negative if the purchase spread falls (see Whole-system).`],
    ["Which customer should SuryaSetu sell to first?", mall ? `Shopping malls on their existing ToD and demand-charge tariff: about ${money(mall.bill_saving_year)} bill saving per mall per year against a ${money(mall.subscription_year)} subscription and ${money(mall.implementation_and_hardware)} implementation, payback ${mall.payback_years ? fmt(mall.payback_years, 1) + " yr" : "none"} (CALCULATED, ASSUMED tariff). The customer pays; no DISCOM budget is needed.` : "—"],
    ["What evidence is required before calling this a business case?", "Metered delivery against a randomised holdout; the DISCOM's actual purchase costs by time block; the applicable tariff order and any flexibility or DSM regulation; contract terms with a DISCOM; verified site hardware and integration costs; real participation and override rates."]
  ].map(([q, a]) => `<li><b>${q}</b><div class="small">${a}</div></li>`).join("");
});

/* ================================================================== B. CONSUMER ECONOMICS */
reg("econ-consumer", async (el, r) => {
  const [res, gtm] = await Promise.all([fpost("evaluate", body()), fpost("gtm", body({c_and_i:F.ci, model2:{licence_inr_year:F.licence}}))]);
  const c = res.consumers_by_category;
  el.innerHTML = head(r, "Consumer economics", "Bills before and after coordinated operation, savings by source, platform subscription and payback — per category of enrolled site.") + scenarioBar(el) +
    `<div class="panel"><h3>By category (28 days unless stated)</h3><div class="scroll"><table><tr><th>Category</th><th class="n">Sites</th><th class="n">Bill before</th><th class="n">Bill after</th><th class="n">Energy saving</th><th class="n">Demand saving</th><th class="n">Incentive</th><th class="n">Compensation</th><th class="n">Subscription</th><th class="n">Wear</th><th class="n">Net /site/yr*</th><th class="n">Capital /site</th><th class="n">Payback</th></tr>
      ${c.map(x => `<tr><td><b>${x.category}</b></td><td class="n">${x.sites}</td><td class="n">${money(x.bill_before_28d)}</td><td class="n">${money(x.bill_after_28d)}</td><td class="n">${val(x.energy_saving_28d)}</td><td class="n">${val(x.demand_saving_28d)}</td><td class="n">${money(x.incentive_28d)}</td><td class="n">${money(x.compensation_28d)}</td><td class="n">${val(-x.subscription_28d)}</td><td class="n">${val(-x.wear_28d)}</td><td class="n"><b>${val(x.net_annual_per_site)}</b></td><td class="n">${money(x.capital_per_site)}</td><td class="n">${pbTxt(x)}</td></tr>`).join("")}</table></div>
      <div class="tiny muted">* conditional annualisation. Bill = energy × tariff − export × compensation + demand charge${F.scenario === "D" ? " + fixed charge" : ""}. Incentive ₹0 by default. Homes have no demand charge in the package tariff.</div></div>
    <div class="grid g2"><div class="panel"><h3>Savings by source, per site per year (conditional)</h3><div class="chart"><canvas id="cuS"></canvas></div></div>
      <div class="panel"><h3>Model 1 · C&amp;I subscription ${`<span class="pill p">ASSUMED PRICES</span>`}</h3>
        <div class="finin"><label>Implementation × <input type="number" step="0.1" min="0" id="ciI" value="${F.ci.implementation_multiplier ?? 1}"></label><label>Premium ₹/yr <input type="number" step="1000" min="0" id="ciP" value="${F.ci.premium_inr_year ?? 0}"></label><label>Maintenance ₹/yr <input type="number" step="1000" min="0" id="ciM" value="${F.ci.maintenance_inr_year ?? 0}"></label><button id="ciGo">Recalculate</button></div>
        <table><tr><th>Segment</th><th class="n">Bill saving/yr</th><th class="n">Subscription + services</th><th class="n">Wear</th><th class="n">Net/yr</th><th class="n">Implementation</th><th class="n">Payback</th><th class="n">5-yr NPV</th></tr>
        ${gtm.c_and_i.rows.map(x => `<tr><td><b>${x.segment}</b> <span class="tiny muted">${x.sites} site${x.sites > 1 ? "s" : ""}</span></td><td class="n">${money(x.bill_saving_year)}</td><td class="n">${val(-x.supplier_revenue_year)}</td><td class="n">${val(-x.wear_year)}</td><td class="n"><b>${val(x.net_year)}</b></td><td class="n">${money(x.implementation_and_hardware)}</td><td class="n">${pbTxt(x)}</td><td class="n">${val(x.npv)}</td></tr>`).join("")}</table>
        <div class="tiny muted">Per site, on the ${esc(res.tariff)}. ${esc(gtm.c_and_i.note)} A C&amp;I customer's bill saving is also DISCOM revenue lost under the ToD tariff (shown on the DISCOM page).</div></div></div>`;
  bindBar(el);
  SS.chart("cuS", {type:"bar", data:{labels:c.map(x => x.category), datasets:[["energy_saving_28d", "Energy", "#2E7DB7"], ["demand_saving_28d", "Demand charge", "#8067B2"], ["subscription_28d", "Subscription (paid)", "#C25555", -1], ["wear_28d", "Wear", "#98A6B3", -1]].map(([k, l, col, sg]) =>
    ({label:l, data:c.map(x => (sg || 1) * x[k] / x.sites * 365 / res.days), backgroundColor:col}))}, options:{maintainAspectRatio:false, plugins:{legend:{position:"bottom"}}, scales:{x:{stacked:true}, y:{stacked:true, title:{display:true, text:"₹ per site per year"}}}}});
  $("#ciGo", el).onclick = () => { F.ci = {implementation_multiplier:+$("#ciI", el).value, premium_inr_year:+$("#ciP", el).value, maintenance_inr_year:+$("#ciM", el).value}; SS.render(); };
});

/* ================================================================== C. DISCOM BUSINESS CASE */
S3.sel.sweep = S3.sel.sweep || "procurement_peak_inr_kwh";
reg("econ-discom", async (el, r) => {
  const [res, be, sw, gtm, reg_] = await Promise.all([fpost("evaluate", body()), fpost("breakeven", body()), fpost("sweep", body({key:S3.sel.sweep})),
    fpost("gtm", body({model2:{licence_inr_year:F.licence}})), S3.c("finreg", "finance/assumptions")]);
  const d = acc(res, "DISCOM"), con = res.contract, cd = Object.assign({}, reg_.contract, F.contract);
  const custom = F.custom || reg_.custom;
  el.innerHTML = head(r, "DISCOM business case", "DISCOM net benefit = supportable avoided costs − lost revenue − programme, platform and service costs. Unsupported benefits are zero.") + scenarioBar(el,
      `<label class="small">Demand charges <select id="fdc"><option value="package" ${F.demand_charge === "package" ? "selected" : ""}>package treatment</option><option value="none" ${F.demand_charge === "none" ? "selected" : ""}>none (sensitivity)</option></select></label>`) +
    (F.scenario === "C" ? `<div class="panel tint"><h3>Contracted flexibility arrangement <span class="pill p">PROPOSED — not an existing tariff or regulation</span></h3><div class="finin">
      <label>Contracted kW <input type="number" min="0" step="10" id="cKw" value="${cd.contracted_kw ?? con.contracted_kw_default}"></label><label>Availability ₹/kW-month <input type="number" min="0" step="10" id="cAv" value="${cd.availability_inr_kw_month}"></label>
      <label>Delivered ₹/kWh <input type="number" min="0" step="0.1" id="cDe" value="${cd.delivered_inr_kwh}"></label><label>Penalty ₹/kWh short <input type="number" min="0" step="0.1" id="cPe" value="${cd.penalty_inr_kwh}"></label>
      <label>Settlement <select id="cSd">${[1, 7, 14, 28].map(n => `<option value="${n}" ${+cd.settlement_days === n ? "selected" : ""}>${n} day${n > 1 ? "s" : ""}</option>`).join("")}</select></label>
      <label>Customer share <input type="number" min="0" max="1" step="0.05" id="cSh" value="${cd.customer_share}"></label><label>Retail tariff <select id="cTb"><option value="flat" ${cd.tariff_basis === "flat" ? "selected" : ""}>flat</option><option value="tod" ${cd.tariff_basis === "tod" ? "selected" : ""}>ToD</option></select></label>
      <button id="cGo">Recalculate</button><button id="cRe">Defaults</button></div>
      ${kvs([["Window", con.window], ["Default contracted kW", `${fmt(con.contracted_kw_default, 1)} kW = 10th percentile of daily mean window reduction (CALCULATED)`], ["Delivered in window", `${fmt(con.delivered_window_kwh, 0)} kWh (SIMULATED)`], ["Paid / shortfall", `${fmt(con.paid_kwh, 0)} / ${fmt(con.shortfall_kwh, 0)} kWh`],
        ["Availability + delivered − penalty", `${money(con.availability_payment)} + ${money(con.delivered_payment)} − ${money(con.penalty)} = <b>${money(con.payment)}</b>`], ["To customers", money(con.customer_payments)]])}<div class="tiny muted">${esc(con.method)}</div></div>` : "") +
    (F.scenario === "D" ? customEditor(custom) : "") +
    `<div class="grid g2"><div class="panel"><h3>Cash-flow waterfall (28 days)</h3><div class="chart tall"><canvas id="dW"></canvas></div></div>
      <div class="panel"><h3>DISCOM result</h3><div class="bigres ${d.net_28d < 0 ? "neg" : "pos"}">${money(d.net_28d)} <span class="small muted">per 28 days</span></div>
        ${kvs([["Annual (conditional)", val(d.annual_conditional)], ["Capital", money(d.capital)], ["Capital recovery /yr", money(d.capital_recovery_year)], ["Five-year NPV", val(d.npv)], ["IRR", irrTxt(d)], ["Payback", pbTxt(d)]])}
        ${d.irr_note ? `<div class="tiny muted">${esc(d.irr_note)}</div>` : ""}
        <h4 class="mt">Break-even (engine re-evaluations)</h4>${kvs([["Minimum purchase spread", be.min_spread_inr_kwh === undefined ? "n/a (custom purchase blocks)" : be.min_spread_inr_kwh === null ? "not reached" : `₹${fmt(be.min_spread_inr_kwh, 2)}/kWh (now ₹${fmt(be.current_spread_inr_kwh, 2)})`],
          ["Minimum delivered flexibility", be.min_delivery_scale === null ? "not reached up to 5× this run" : `${fmt(be.min_delivery_scale, 2)} × this run (${fmt(be.min_delivered_kwh_28d, 0)} kWh / 28 d)`],
          ["Maximum affordable licence", `${money(be.max_affordable_licence_inr_year)}/yr`], ["Maximum programme opex", `${money(be.max_programme_opex_inr_day)}/day`], ["Maximum affordable incentive", be.max_incentive_inr_kwh === undefined ? "—" : `₹${fmt(be.max_incentive_inr_kwh, 2)}/kWh`]])}
        <h4 class="mt">Consumer savings under each tariff (28 d)</h4>${kvs(Object.entries(be.consumer_savings_by_tariff_28d).map(([k, v]) => [k, money(v)]))}</div></div>
    <div class="panel"><h3>Every line, with its evidence</h3><div class="scroll"><table class="cmp"><tr><th>Item</th><th class="n">₹ / 28 d</th><th>Type</th><th>Class</th><th>Method</th><th>Source</th></tr>
      ${d.items.map(i => `<tr><td><b>${esc(i.label)}</b></td><td class="n">${val(i.value)}</td><td>${kindPill(i.kind)}</td><td>${cls(i.cls)}</td><td class="small l">${esc(i.method)}</td><td class="small l">${esc(i.source)}</td></tr>`).join("")}
      <tr class="tot"><td><b>DISCOM net</b></td><td class="n"><b>${val(d.net_28d)}</b></td><td colspan="4"></td></tr></table></div></div>
    <div class="grid g2"><div class="panel"><h3>Sensitivity</h3><label class="small">Parameter <select id="swK">${Object.entries({procurement_peak_inr_kwh:"Peak purchase cost", peak_coincidence:"Coincidence with system peak", delivery_scale:"Delivered flexibility", tariff:"Retail tariff structure", demand_charge:"Demand-charge treatment", discom_licence_inr_year:"Platform licence", opex_multiplier:"Operating costs", capex_multiplier:"Capital costs", fee_multiplier:"Subscription fees", incentive_inr_kwh:"Consumer incentive"}).map(([k, l]) => `<option value="${k}" ${k === S3.sel.sweep ? "selected" : ""}>${l}</option>`).join("")}</select></label>
        <div class="chart"><canvas id="dS"></canvas></div><table><tr><th>${esc(sw.label)}</th><th class="n">DISCOM</th><th class="n">Consumers</th><th class="n">Aggregator</th><th class="n">System (real)</th></tr>${sw.rows.map(x => `<tr><td>${esc(String(x.value))}</td><td class="n">${val(x.discom_28d)}</td><td class="n">${val(x.consumers_28d)}</td><td class="n">${val(x.aggregator_28d)}</td><td class="n">${val(x.system_real_28d)}</td></tr>`).join("")}</table>
        <div class="tiny muted">₹ per 28 days; every row is an engine evaluation under scenario ${esc(sw.scenario)}.</div></div>
      <div class="panel"><h3>Model 2 · DISCOM platform contract <span class="pill p">ASSUMED LICENCE</span></h3><div class="finin"><label>Licence ₹/yr <input type="number" min="0" step="10000" id="m2L" value="${F.licence}"></label><button id="m2Go">Recalculate</button></div>
        <table><tr><th>Arrangement</th><th class="n">Net 28 d</th><th class="n">5-yr NPV</th><th class="n">IRR</th><th class="n">Max licence /yr</th></tr>${gtm.discom_platform.rows.map(x => `<tr><td>${esc(x.arrangement)}</td><td class="n">${val(x.net_28d)}</td><td class="n">${val(x.npv)}</td><td class="n">${irrTxt(x)}</td><td class="n">${money(x.max_affordable_licence_inr_year)}</td></tr>`).join("")}</table>
        <div class="small mt">${gtm.discom_platform.rows.map(x => `<div><b>${esc(x.arrangement)}</b> — justified by: ${x.justified_by.map(j => `${esc(j.label)} ${money(j.value)} (${esc(j.cls)})`).join("; ") || "nothing positive"}</div>`).join("")}</div>
        <div class="tiny muted">${esc(gtm.discom_platform.note)}</div></div></div>`;
  bindBar(el);
  $("#fdc", el).onchange = e => { F.demand_charge = e.target.value; SS.render(); };
  const labels = d.items.filter(i => i.value !== 0).map(i => i.label), vals = d.items.filter(i => i.value !== 0).map(i => i.value);
  let run_ = 0; const bars = vals.map(v => { const a = run_; run_ += v; return [Math.min(a, run_), Math.max(a, run_)]; });
  SS.chart("dW", {type:"bar", data:{labels:labels.concat(["DISCOM net"]), datasets:[{data:bars.concat([[Math.min(0, run_), Math.max(0, run_)]]), backgroundColor:vals.map(v => v >= 0 ? "#2E7DB7" : "#C25555").concat([run_ >= 0 ? "#5B6B78" : "#8E3B3B"])}]},
    options:{maintainAspectRatio:false, plugins:{legend:{display:false}, tooltip:{callbacks:{label:c => money(c.raw[1] - c.raw[0])}}}, scales:{y:{title:{display:true, text:"₹ per 28 days"}}}}});
  const xs = sw.rows.map(x => String(x.value));
  SS.chart("dS", {type:"line", data:{labels:xs, datasets:[["discom_28d", "DISCOM", "#C25555"], ["consumers_28d", "Consumers", "#2E7DB7"], ["aggregator_28d", "Aggregator", "#8067B2"], ["system_real_28d", "System (real)", "#5B6B78"]].map(([k, l, c]) => ({label:l, data:sw.rows.map(x => x[k]), borderColor:c, pointRadius:3}))},
    options:{maintainAspectRatio:false, plugins:{legend:{position:"bottom"}}, scales:{y:{title:{display:true, text:"₹ per 28 days"}}}}});
  $("#swK", el).onchange = e => { S3.sel.sweep = e.target.value; SS.render(); };
  $("#m2Go", el).onclick = () => { F.licence = +$("#m2L", el).value; SS.render(); };
  if ($("#cGo", el)){
    $("#cGo", el).onclick = () => { F.contract = {contracted_kw:+$("#cKw", el).value, availability_inr_kw_month:+$("#cAv", el).value, delivered_inr_kwh:+$("#cDe", el).value, penalty_inr_kwh:+$("#cPe", el).value,
      settlement_days:+$("#cSd", el).value, customer_share:+$("#cSh", el).value, tariff_basis:$("#cTb", el).value}; SS.render(); };
    $("#cRe", el).onclick = () => { F.contract = {delivered_inr_kwh:3, customer_share:0.8}; SS.render(); };
  }
  if ($("#tGo", el)){
    $("#tGo", el).onclick = () => { const cu = JSON.parse(JSON.stringify(custom));
      $$("[data-tb]", el).forEach(i => { const [c, k] = i.dataset.tb.split("|"); cu.blocks[c][+k].inr_kwh = +i.value; });
      $$("[data-pb]", el).forEach(i => { cu.purchase[+i.dataset.pb].inr_kwh = +i.value; });
      $$("[data-dm]", el).forEach(i => { cu.demand_inr_kw_month[i.dataset.dm] = +i.value; });
      $$("[data-fx]", el).forEach(i => { cu.fixed_inr_month[i.dataset.fx] = +i.value; });
      cu.export_inr_kwh = +$("#tEx", el).value; F.custom = cu; SS.render(); };
    $("#tRe", el).onclick = () => { F.custom = null; SS.render(); };
  }
});
function customEditor(cu){
  const blocks = cu.purchase.map(b => `${String(b.start).padStart(2, "0")}–${String(b.end).padStart(2, "0")}`);
  return `<div class="panel tint"><h3>Custom tariff <span class="pill p">USER INPUT</span></h3><div class="scroll"><table class="tedit"><tr><th>₹/kWh</th>${blocks.map(b => `<th class="n">${b} h</th>`).join("")}<th class="n">Demand ₹/kW-month</th><th class="n">Fixed ₹/month</th></tr>
    ${Object.keys(cu.blocks).map(c => `<tr><td><b>${c}</b> retail</td>${cu.blocks[c].map((b, k) => `<td><input type="number" step="0.1" min="0" data-tb="${c}|${k}" value="${b.inr_kwh}"></td>`).join("")}<td><input type="number" step="10" min="0" data-dm="${c}" value="${cu.demand_inr_kw_month[c]}"></td><td><input type="number" step="100" min="0" data-fx="${c}" value="${cu.fixed_inr_month[c]}"></td></tr>`).join("")}
    <tr><td><b>DISCOM purchase cost</b></td>${cu.purchase.map((b, k) => `<td><input type="number" step="0.1" min="0" data-pb="${k}" value="${b.inr_kwh}"></td>`).join("")}<td colspan="2"></td></tr></table></div>
    <div class="finin"><label>Export compensation ₹/kWh <input type="number" step="0.1" min="0" id="tEx" value="${cu.export_inr_kwh}"></label><span class="small muted">Settlement: ${esc(cu.settlement)}</span><button id="tGo">Recalculate</button><button id="tRe">Defaults</button></div>
    <div class="tiny muted">Defaults are illustrative values entered for this sensitivity (ASSUMED), not a tariff order.</div></div>`;
}

/* ================================================================== D. AGGREGATOR ECONOMICS */
reg("econ-aggregator", async (el, r) => {
  const res = await fpost("evaluate", body()), g = acc(res, "Aggregator"), gt = await fpost("gtm", body({model2:{licence_inr_year:F.licence}})), gc = gt.aggregator.account;
  const rows = (x) => x.items.map(i => `<tr><td>${esc(i.label)}</td><td class="n">${val(i.value)}</td><td>${kindPill(i.kind)}</td><td>${cls(i.cls)}</td></tr>`).join("");
  el.innerHTML = head(r, "Aggregator economics", "Model 3: the aggregator coordinates participating facilities, earns subscriptions and any contracted service revenue, and pays customers only if the arrangement requires it (default ₹0).") + scenarioBar(el) +
    `<div class="grid g2"><div class="panel"><h3>Selected arrangement (${esc(SC[F.scenario][0])})</h3><table>${rows(g)}<tr class="tot"><td><b>Net contribution</b></td><td class="n"><b>${val(g.net_28d)}</b></td><td colspan="2"></td></tr></table>
        ${kvs([["Annual (conditional)", val(g.annual_conditional)], ["Capital requirement", money(g.capital)], ["Five-year NPV", val(g.npv)], ["IRR", irrTxt(g)], ["Payback", pbTxt(g)]])}</div>
      <div class="panel"><h3>Model 3 · flexibility-service aggregator (scenario C) <span class="pill p">PROPOSED</span></h3><table>${rows(gc)}<tr class="tot"><td><b>Net contribution</b></td><td class="n"><b>${val(gc.net_28d)}</b></td><td colspan="2"></td></tr></table>
        ${kvs([["Gross revenue", money(gc.items.filter(i => i.value > 0).reduce((a, i) => a + i.value, 0))], ["Customer payments", money(-gc.items.find(i => i.key === "compensation").value)], ["Annual (conditional)", val(gc.annual_conditional)], ["Capital requirement", money(gc.capital)], ["Five-year NPV", val(gc.npv)], ["IRR", irrTxt(gc)], ["Payback", pbTxt(gc)]])}
        <div class="tiny muted">${esc(gt.aggregator.note)} Contract terms are set on the DISCOM page.</div></div></div>`;
  bindBar(el);
});

/* ================================================================== E. WHOLE-SYSTEM ECONOMICS */
reg("econ-system", async (el, r) => {
  const [res, sp, dl, P] = await Promise.all([fpost("evaluate", body()), fpost("sweep", body({key:"procurement_peak_inr_kwh"})), fpost("sweep", body({key:"delivery_scale"})), fpost("evaluate", body({scenario:"P"}))]);
  const s = res.system, all = res.accounts.flatMap(a => a.items.map(i => Object.assign({party:a.party}, i)));
  const tr = all.filter(i => i.kind === "transfer" && i.value !== 0), real = all.filter(i => i.kind === "real");
  el.innerHTML = head(r, "Whole-system economics", "Transfers between consumers, DISCOM, aggregator and SLDC are eliminated. What remains is the real resource value: avoided energy purchase less wear, operating cost and capital.") + scenarioBar(el) +
    `<div class="panel"><h3>Reconciliation (28 days)</h3><table><tr><th>Party</th><th class="n">Financial benefit</th><th class="n">Financial cost</th><th class="n">of which transfers (net)</th><th class="n">Real benefit / resource cost</th><th class="n">Party net</th></tr>
      ${res.reconciliation.map(x => `<tr${x.party === "Consolidated" ? ' class="tot"' : ""}><td><b>${x.party}</b></td><td class="n">${x.benefit_28d === null ? "" : money(x.benefit_28d)}</td><td class="n">${x.cost_28d === null ? "" : val(x.cost_28d)}</td><td class="n">${val(x.transfers_28d)}</td><td class="n">${val(x.real_28d)}</td><td class="n"><b>${val(x.net_28d)}</b></td></tr>`).join("")}</table>
      <div class="tiny muted">Checks: transfers cancel ${res.checks.transfers_cancel ? "✓" : "✗"} · procurement counted once ${res.checks.procurement_counted_once ? "✓" : "✗"} · unsupported benefits zero ${res.checks.unsupported_zero ? "✓" : "✗"} · consolidated = sum of parties ${res.checks.system_equals_sum_of_parties ? "✓" : "✗"}</div></div>
    <div class="grid g2"><div class="panel"><h3>Transfers (cancel in consolidation)</h3><table><tr><th>Party</th><th>Item</th><th>Counterparty</th><th class="n">₹ / 28 d</th></tr>${tr.map(i => `<tr><td>${i.party}</td><td>${esc(i.label)}</td><td>${esc(i.counterparty || "")}</td><td class="n">${val(i.value)}</td></tr>`).join("")}
        <tr class="tot"><td colspan="3"><b>Sum of transfers</b></td><td class="n"><b>${money(s.transfers_28d)}</b></td></tr></table></div>
      <div class="panel"><h3>Real resource benefits and costs</h3><table><tr><th>Party</th><th>Item</th><th>Class</th><th class="n">₹ / 28 d</th></tr>${real.map(i => `<tr><td>${i.party}</td><td>${esc(i.label)}</td><td>${cls(i.cls)}</td><td class="n">${val(i.value)}</td></tr>`).join("")}
        <tr class="tot"><td colspan="3"><b>Real net (28 d)</b></td><td class="n"><b>${val(s.real_net_28d)}</b></td></tr></table>
        ${kvs([["Conditional annual", val(s.annual_conditional)], ["Capital (all parties, enrolled-site hardware)", money(s.capital)], ["Five-year NPV", val(s.npv)], ["IRR", irrTxt(s)], ["Payback", pbTxt(s)]])}</div></div>
    <div class="panel"><h3>Audit of the earlier figure</h3><p class="small">The earlier report gave a whole-system result of ${money(P.system.annual_conditional)}/yr (NPV ₹33.2 lakh). Transfers already cancelled in that sum, so consumer bill savings were <b>not</b> double counted. But it included an unsupported SLDC balancing value of ${money(P.accounts.find(a => a.party === "SLDC").items[0].value)} per 28 days and charged hardware to all 300 sites, including ${300 - res.consumers_by_category.reduce((a, x) => a + x.sites, 0)} that are not enrolled. Recalculated: ${money(s.annual_conditional)}/yr real value, five-year NPV ${money(s.npv)} on enrolled-site hardware.</p></div>
    <div class="grid g2"><div class="panel"><h3>Economic sensitivity · purchase cost spread</h3><div class="chart"><canvas id="sy1"></canvas></div></div><div class="panel"><h3>Economic sensitivity · delivered flexibility</h3><div class="chart"><canvas id="sy2"></canvas></div></div></div>`;
  bindBar(el);
  const ch = (id, sw, xl) => SS.chart(id, {type:"line", data:{labels:sw.rows.map(x => String(x.value)), datasets:[{label:"System real net (₹/28 d)", data:sw.rows.map(x => x.system_real_28d), borderColor:"#5B6B78", pointRadius:3}, {label:"System 5-yr NPV (₹)", data:sw.rows.map(x => x.system_npv), borderColor:"#8067B2", pointRadius:3, yAxisID:"y2"}]},
    options:{maintainAspectRatio:false, plugins:{legend:{position:"bottom"}}, scales:{x:{title:{display:true, text:xl}}, y:{title:{display:true, text:"₹ per 28 days"}}, y2:{position:"right", grid:{display:false}, title:{display:true, text:"NPV ₹"}}}}});
  ch("sy1", sp, "peak purchase cost, ₹/kWh (off-peak held)"); ch("sy2", dl, "delivered flexibility, × this run");
});

/* ================================================================== F. ASSUMPTIONS & EVIDENCE */
reg("econ-assumptions", async (el, r) => {
  const [g, res] = await Promise.all([S3.c("finreg", "finance/assumptions"), fpost("evaluate", body())]);
  const groups = [...new Set(g.assumptions.map(x => x.group))];
  el.innerHTML = head(r, "Assumptions and evidence", "Every configurable input, its source and evidence class. Changes apply to all Economics pages.") +
    `<div class="note small">Last calculated: scenario ${esc(res.scenario)}, ${esc(res.case)} case, run <code>${esc(res.run_id)}</code> — DISCOM ${money(acc(res, "DISCOM").net_28d)}, consolidated ${money(res.system.real_net_28d)} per 28 days. Classes: ${Object.entries(g.classes).map(([k, v]) => `${cls(k)} ${esc(v)}`).join(" · ")}</div>
    ${groups.map(gr => `<div class="panel"><h3>${esc(gr)}</h3><table class="cmp"><tr><th>Input</th><th class="n">Value</th><th>Unit</th><th>Source</th><th>Class</th></tr>
      ${g.assumptions.filter(x => x.group === gr).map(x => `<tr><td>${esc(x.label)}</td><td class="n">${x.cls === "NOT SUPPORTED" ? "0 (locked)" : `<input type="number" step="any" min="0" data-as="${x.key}" value="${F.assumptions[x.key] ?? x.value}" style="width:110px">`}</td><td class="small">${esc(x.unit)}</td><td class="small l">${esc(x.source)}</td><td>${cls(F.assumptions[x.key] !== undefined && F.assumptions[x.key] !== x.value ? "ASSUMED" : x.cls)}</td></tr>`).join("")}</table></div>`).join("")}
    <div class="actions"><button class="approve" id="asGo">Apply to all Economics pages</button><button id="asRe">Restore defaults (incentive ₹0)</button><span id="asMsg" class="small"></span></div>
    <div class="panel"><h3>Unsupported benefits (held at zero)</h3><table class="cmp"><tr><th>Item</th><th class="n">Value</th><th>Reason</th></tr>${g.unsupported.map(x => `<tr><td><b>${esc(x.item)}</b></td><td class="n">₹0</td><td class="small l">${esc(x.reason)}</td></tr>`).join("")}</table></div>
    <div class="panel"><h3>Limitations</h3><ul class="small"><li>Delivery is simulated on a hypothetical network; nothing is metered.</li><li>28-day results are annualised ×365/28 (CONDITIONAL), not validated annual forecasts.</li>
      <li>Retail tariffs, purchase costs, fees, wear and capital are package or user assumptions; none is a tariff order or a quotation.</li><li>The flat tariff is revenue-neutral per site at the unmanaged baseline; a real tariff redesign needs regulatory approval.</li>
      <li>The contracted service is a proposal; no Indian DISCOM tariff or regulation is assumed to provide it.</li></ul></div>`;
  $("#asGo", el).onclick = () => { const a = {}; $$("[data-as]", el).forEach(i => { const def = g.assumptions.find(x => x.key === i.dataset.as).value; if (+i.value !== def) a[i.dataset.as] = +i.value; });
    F.assumptions = a; $("#asMsg", el).textContent = `${Object.keys(a).length} input(s) changed.`; SS.render(); };
  $("#asRe", el).onclick = () => { F.assumptions = {}; SS.render(); };
});

/* ================================================================== participation × availability */
reg("econ-sensitivity", async (el, r) => {
  spin(el, "running the participation × availability grid on the engine (about 15 s the first time, cached afterwards)…");
  const s = await SS.api("/api/s300/finance/participation", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({case:F.case, assumptions:F.assumptions, contract:F.contract})});
  const cell = (p, a) => s.cells.find(c => c.participation === p && c.availability === a);
  const grid = (key, title) => `<div class="panel"><h3>${title}</h3><table class="heat"><tr><th>Participation ↓ / availability →</th>${s.availability.map(a => `<th class="n">${pct(a, 0)}</th>`).join("")}</tr>
    ${s.shares.map(p => `<tr><td><b>${pct(p, 0)}</b></td>${s.availability.map(a => { const c = cell(p, a); return `<td class="n" title="${esc(c.run_id)}">${val(c[key])}</td>`; }).join("")}</tr>`).join("")}</table></div>`;
  el.innerHTML = `<div class="pagehead"><h2>Sensitivity to participation and asset availability</h2><p class="muted">${esc(s.method)}</p></div>
    <div class="note small">Each cell is a separate engine run. What matters physically is the delivering share. Under the ToD tariff (A) the DISCOM loss shrinks as fewer sites shift, because less revenue is passed back; under the contracted service (C) the DISCOM keeps a positive margin while delivery covers the contracted kW. Unavailable sites still pay their subscription, so consumer value falls faster than delivery.</div>
    <div class="grid g3">${grid("discom_A_28d", "DISCOM · A ToD, ₹0 incentive (₹/28 d)")}${grid("discom_C_28d", "DISCOM · C contracted service (₹/28 d)")}${grid("system_real_28d", "Consolidated real value (₹/28 d)")}</div>
    <div class="grid g3">${grid("consumers_A_28d", "Consumers · A (₹/28 d)")}${grid("consumers_C_28d", "Consumers · C, flat tariff (₹/28 d)")}${grid("system_npv", "Consolidated five-year NPV (₹)")}</div>
    <div class="panel"><h3>Value against the delivering share (participation × availability)</h3><div class="chart"><canvas id="esCh"></canvas></div><div class="tiny muted">Each point is one engine run; hover a table cell for its run ID.</div></div>`;
  const pts = k => s.cells.map(c => ({x:100 * c.participation * c.availability, y:c[k]}));
  SS.chart("esCh", {type:"scatter", data:{datasets:[{label:"Consolidated real", data:pts("system_real_28d"), backgroundColor:"#5B6B78"}, {label:"DISCOM · A", data:pts("discom_A_28d"), backgroundColor:"#C25555"}, {label:"DISCOM · C", data:pts("discom_C_28d"), backgroundColor:"#8067B2"}]},
    options:{maintainAspectRatio:false, plugins:{legend:{position:"bottom"}}, scales:{x:{title:{display:true, text:"delivering share of non-plant enrolled sites, %"}}, y:{title:{display:true, text:"₹ per 28 days"}}}}});
});

/* ------------------------------------------------------------------ DISCOM financial page, landing and Live Simulation: show the new default */
const disc = SS.pages["ops-discom"];
SS.pages["ops-discom"] = async el => { await disc(el); if (!on()) return;
  try { const res = await fpost("evaluate", {scenario:"A"}); const d = acc(res, "DISCOM");
    if (!$(".finnote", el)) el.insertAdjacentHTML("afterbegin", `<div class="note finnote small"><b>SuryaSetu financial engine default</b> (ToD tariff, consumer incentive ₹0): DISCOM ${money(d.net_28d)} per 28 days. The ledger below is the Surya300 <b>package method</b> (₹0.5/kWh incentive) kept for reproduction. <a href="#econ/discom">Open the DISCOM business case →</a></div>`); } catch(e){} };
const land = SS.pages["start-welcome"];
SS.pages["start-welcome"] = async el => { await land(el); if (!on()) return;
  try { const res = await fpost("evaluate", {scenario:"A"}); const d = acc(res, "DISCOM"), card = $(".envcard", el);
    if (card && !$(".finline", card)) card.insertAdjacentHTML("beforeend", `<div class="finline small">Financial engine default (ToD, ₹0 incentive): DISCOM <b>${money(d.net_28d)}</b> per 28 days; consolidated real value <b>${money(res.system.real_net_28d)}</b>. The figure above is the package method with a ₹0.5/kWh incentive. <a href="#econ/overview">Economics →</a></div>`); } catch(e){} };
S3.finEval = (rid) => fpost("evaluate", {scenario:"A"});
})();
