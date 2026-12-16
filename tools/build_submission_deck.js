// Builds docs/submission/SuryaSetu_Final_Submission_Deck.pptx (a separate draft; the original pitch deck is untouched).
// Every number is read from backend outputs or the original pitch arithmetic, named in each slide's source note:
//   results/submission/demo_results.json  (python tools/judge_demo.py)
//   results/stage13/feasibility_diagnostic.json
//   results/full_site_demo/runs/<judge run>/result.json  (hourly means of site-level series only)
//   results/p_data.json (IEX yearly spread means), docs/BUSINESS_CASE.md (pitch arithmetic)
// Usage: node tools/build_submission_deck.js <pptx skill dir>
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const SKILL = process.argv[2];
const { applyTheme } = require(path.join(SKILL, "scripts/apply_theme.js"));
const ROOT = path.resolve(__dirname, "..");
const J = f => JSON.parse(fs.readFileSync(path.join(ROOT, f), "utf8"));

const demo = J("results/submission/demo_results.json");
const diag = J("results/stage13/feasibility_diagnostic.json");
const RID = demo.judge_run.run_id;
const run = J(`results/full_site_demo/runs/${RID}/result.json`);
const pdata = J("results/p_data.json");
const SHOTS = path.join(ROOT, "docs/judge/screenshots");
const OUT = path.join(ROOT, "docs/submission/SuryaSetu_Final_Submission_Deck.pptx");

const fmt = (x, d = 0) => Number(x).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d }).replace(/^-/, "−");
const hourly = a => Array.from({ length: 24 }, (_, h) => a.slice(h * 4, h * 4 + 4).reduce((s, v) => s + v, 0) / 4);
const E = demo.judge_run.energy, EC = demo.judge_run.economics, PR = demo.procurement.benefit, CA = demo.carbon;
const CU = demo.customer, ND = Object.fromEntries(demo.non_delivery.map(r => [r.scenario, r]));
const FD = demo.judge_run.network.assets["FDR-01"];

const THEME = {
  name: "SuryaSetu", headFontFace: "Calibri", bodyFontFace: "Calibri",
  colors: { dk1: "1B2A35", lt1: "FFFFFF", dk2: "0F4A2E", lt2: "F1F6F2", accent1: "176B45", accent2: "E98A2B",
            accent3: "3279B8", accent4: "BE3E3E", accent5: "8CC5A0", accent6: "6B7A86", hlink: "176B45", folHlink: "0F4A2E" } };
const HEX = THEME.colors;

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";                         // 13.333 x 7.5 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "SuryaSetu — final submission deck (draft)";
pres.author = "Team Aura, IIT Mandi";
const C = pres.SchemeColor;

pres.defineSlideMaster({
  title: "DARK", background: { color: C.text2 },
  objects: [{ placeholder: { options: { name: "title", type: "title", x: 0.7, y: 2.2, w: 11.9, h: 1.4, fontSize: 44, bold: true,
                                        color: C.background1, valign: "bottom", align: "left", margin: 0 }, text: "" } },
            { placeholder: { options: { name: "body", type: "body", x: 0.7, y: 3.8, w: 11.9, h: 2.4, fontSize: 18,
                                        color: C.background1, valign: "top", margin: 0 }, text: "" } }] });
pres.defineSlideMaster({
  title: "CONTENT", background: { color: C.background1 },
  objects: [{ placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.1, h: 0.85, fontSize: 28, bold: true,
                                        color: C.text1, valign: "middle", align: "left", margin: 0 }, text: "" } },
            { text: { text: "SuryaSetu · final submission draft · simulation on a representative synthetic distribution network",
                      options: { x: 0.6, y: 7.05, w: 9.5, h: 0.3, fontSize: 10, color: C.accent6, margin: 0 } } }],
  slideNumber: { x: 12.2, y: 7.05, w: 0.5, h: 0.3, fontSize: 10, color: C.accent6, align: "right" } });

const SRC_Y = 6.55;
const source = (s, t) => s.addText(t, { x: 0.6, y: SRC_Y, w: 12.1, h: 0.45, fontSize: 10, color: C.accent6, italic: true,
                                         isTextBox: true, margin: 0, valign: "top", objectName: "source note" });
const card = (s, x, y, w, h, fill = C.background2) =>
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: fill }, line: { color: fill }, rectRadius: 0.08 });
const stat = (s, x, y, w, big, small, col = C.accent1) => {
  card(s, x, y, w, 1.35);
  s.addText(big, { x: x + 0.2, y: y + 0.12, w: w - 0.4, h: 0.7, fontSize: 30, bold: true, color: col, margin: 0, isTextBox: true });
  s.addText(small, { x: x + 0.2, y: y + 0.8, w: w - 0.4, h: 0.5, fontSize: 12, color: C.text1, margin: 0, isTextBox: true, valign: "top" });
};
const img = (s, f, x, y, w, h, alt) => {
  const p = path.join(SHOTS, f);
  s.addShape(pres.shapes.RECTANGLE, { x: x - 0.02, y: y - 0.02, w: w + 0.04, h: h + 0.04, fill: { color: C.background2 }, line: { color: C.accent6, width: 0.5 } });
  s.addImage({ path: p, x, y, w, h, altText: alt, sizing: { type: "cover", w, h } });
};
const chartText = { catAxisLabelColor: HEX.accent6, valAxisLabelColor: HEX.accent6, catAxisLabelFontFace: "+mn-lt",
  valAxisLabelFontFace: "+mn-lt", catAxisLabelFontSize: 11, valAxisLabelFontSize: 11, legendFontFace: "+mn-lt", legendFontSize: 11,
  titleFontFace: "+mn-lt", titleFontSize: 13, titleColor: HEX.dk1, dataLabelFontFace: "+mn-lt", dataLabelFontSize: 11,
  valGridLine: { color: "E3E8E5", size: 0.5 }, catGridLine: { style: "none" } };

// ---------------------------------------------------------------- 1 title
pres.addSection({ title: "Opening" });
let s = pres.addSlide({ masterName: "DARK", sectionTitle: "Opening" });
s.addText("SuryaSetu", { placeholder: "title" });
s.addText([
  { text: "Moving flexible household and facility demand into solar hours, within distribution-network limits", options: { breakLine: true } },
  { text: " ", options: { breakLine: true } },
  { text: "Final submission draft · Yuva Yodha Energy Tech Hackathon 2026 · Challenge 03 Grid reliability · Team Aura, IIT Mandi", options: { fontSize: 14, breakLine: true } },
  { text: "Status: decision-support prototype on a historical-data-driven representative distribution-network simulation. Not a real city, DISCOM network or deployment.", options: { fontSize: 14 } }],
  { placeholder: "body" });
s.addNotes("Open by stating the status line. All results that follow are simulations on a representative synthetic network built from recorded CEEW household profiles.");

// ---------------------------------------------------------------- 2 problem
pres.addSection({ title: "Problem and idea" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Problem and idea" });
s.addText("Solar hours are cheaper; the residential feeder peaks late at night", { placeholder: "title" });
const yrs = Object.keys(pdata.iex.years);
s.addChart(pres.charts.BAR, [{ name: "Evening minus midday IEX DAM price, yearly mean", labels: yrs,
  values: yrs.map(y => +pdata.iex.years[y].spread_mean.toFixed(2)) }], Object.assign({
  x: 0.6, y: 1.45, w: 6.3, h: 4.9, barDir: "col", chartColors: [HEX.accent2], showValue: true, dataLabelPosition: "outEnd",
  dataLabelFormatCode: "₹0.00", valAxisLabelFormatCode: "₹0", showLegend: false, showTitle: true,
  title: "Evening (18–23 h) minus midday (10–16 h) IEX DAM price, ₹/kWh, yearly mean" }, chartText));
const fdu = hourly(run.series.asset_kw["FDR-01"].unmanaged);
s.addChart(pres.charts.LINE, [{ name: "Residential feeder FDR-01, unmanaged", labels: fdu.map((_, h) => `${h}`), values: fdu.map(v => +v.toFixed(0)) },
  { name: "Feeder limit", labels: fdu.map((_, h) => `${h}`), values: fdu.map(() => +FD.limit_kw.toFixed(1)) }], Object.assign({
  x: 7.1, y: 1.45, w: 5.6, h: 4.9, chartColors: [HEX.accent3, HEX.accent4], lineSize: 2, lineDataSymbol: "none",
  showLegend: true, legendPos: "b", showTitle: true, title: "Synthetic residential feeder, hourly mean kW, by hour of day",
  catAxisLabelFrequency: 3 }, chartText));
source(s, `Left: IEX DAM 15-min prices, yearly mean of the daily spread (2025 = Jan–Sep), results/p_data.json. Right: modelled FDR-01 load on the synthetic network, 20 Jun 2020 load day, run ${RID}; the feeder exceeds its ${fmt(FD.limit_kw, 1)} kW proxy limit late in the evening and after midnight.`);
s.addNotes("The price spread widened from 2023 to 2025 in the recorded IEX data. The feeder chart is a model of a representative network, not a measured feeder.");

// ---------------------------------------------------------------- 3 original insight
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Problem and idea" });
s.addText("Original insight: some equipment need not run at a fixed time", { placeholder: "title" });
const eq = [["Water pump", "Fill the tank earlier; never later than the water is needed"],
            ["Air conditioner", "Pre-cool within a 1 K comfort band; repay borrowed cooling"],
            ["EV charger", "Deliver the same energy before departure, at a different time"],
            ["Facilities and BESS", "Shift within declared inventories; protected loads fixed"]];
eq.forEach(([h, t], i) => { const y = 1.5 + i * 1.18; card(s, 0.6, y, 6.2, 1.0);
  s.addShape(pres.shapes.OVAL, { x: 0.8, y: y + 0.25, w: 0.5, h: 0.5, fill: { color: C.accent1 }, line: { color: C.accent1 } });
  s.addText(String(i + 1), { x: 0.8, y: y + 0.25, w: 0.5, h: 0.5, fontSize: 16, bold: true, color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true });
  s.addText([{ text: h, options: { bold: true, breakLine: true } }, { text: t, options: { fontSize: 13 } }],
            { x: 1.5, y: y + 0.08, w: 5.1, h: 0.85, fontSize: 15, color: C.text1, margin: 0, valign: "middle", isTextBox: true }); });
stat(s, 7.2, 1.5, 2.6, "0.3 kW", "flexible evening load per home assumed in the pitch", C.accent2);
stat(s, 10.1, 1.5, 2.6, "≈0.076 kW", "shiftable load per home seen in the recorded CEEW meters", C.accent4);
card(s, 7.2, 3.1, 5.5, 3.15);
s.addText([{ text: "What this means", options: { bold: true, breakLine: true, fontSize: 16 } },
  { text: "The idea holds: pumps, air conditioners and EVs can move evening energy.", options: { bullet: true, breakLine: true } },
  { text: "The size does not: recorded homes have far less shiftable load than assumed. Most modelled peak relief comes from AC and EVs.", options: { bullet: true, breakLine: true } },
  { text: "Shifting moves energy; stores add losses. It is not an energy saving.", options: { bullet: true } }],
  { x: 7.45, y: 3.25, w: 5.05, h: 2.9, fontSize: 14, color: C.text1, margin: 0, valign: "top", paraSpaceAfter: 6, isTextBox: true });
source(s, "Pitch assumption: original deck slide 9. Recorded value: DT #4417 prototype analysis of 84 CEEW meters, 2020 (docs/PROTOTYPE_README_OCT2026.md; RESULTS.md).");

// ---------------------------------------------------------------- 4 solution
pres.addSection({ title: "Solution" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Solution" });
s.addText("SuryaSetu identifies, recommends, coordinates and measures", { placeholder: "title" });
const steps = [["Identify", "Equipment, ratings, permitted windows and constraints for each customer"],
  ["Recommend", "A schedule per appliance, with price, solar, bill effect and the network reason"],
  ["Coordinate", "One joint optimisation: network limits first, then service, energy, then cost"],
  ["Measure", "Verified evening kWh, network checks, procurement, rewards and carbon for the same run"]];
steps.forEach(([h, t], i) => { const x = 0.6 + i * 3.08;
  card(s, x, 1.7, 2.8, 3.3, i % 2 ? C.background2 : "E8F2EC");
  s.addText(`${i + 1}`, { x: x + 0.25, y: 1.9, w: 0.8, h: 0.8, fontSize: 36, bold: true, color: C.accent2, margin: 0, isTextBox: true });
  s.addText(h, { x: x + 0.25, y: 2.75, w: 2.3, h: 0.5, fontSize: 20, bold: true, color: C.accent1, margin: 0, isTextBox: true });
  s.addText(t, { x: x + 0.25, y: 3.3, w: 2.35, h: 1.6, fontSize: 14, color: C.text1, margin: 0, valign: "top", isTextBox: true });
  if (i < 3) s.addShape(pres.shapes.RIGHT_ARROW, { x: x + 2.83, y: 3.15, w: 0.22, h: 0.4, fill: { color: C.accent6 }, line: { color: C.accent6 } }); });
s.addText("A plan is shown as FEASIBLE only if all ten hard checks pass; otherwise it is a diagnostic, never an operating schedule.",
  { x: 0.6, y: 5.35, w: 12.1, h: 0.6, fontSize: 15, color: C.text1, bold: true, margin: 0, isTextBox: true });
source(s, "Implementation: suryasetu/experiments/stage13 (feasible.py, plan.py, household.py) on the reviewed Stage 11E joint LP; docs/METHODOLOGY.md §4.");

// ---------------------------------------------------------------- 5 architecture
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Solution" });
s.addText("Architecture: customers, network and markets in one optimisation", { placeholder: "title" });
const box = (x, y, w, h, head, body, fill) => { card(s, x, y, w, h, fill);
  s.addText([{ text: head, options: { bold: true, breakLine: true, fontSize: 15 } }, { text: body, options: { fontSize: 12 } }],
    { x: x + 0.15, y: y + 0.1, w: w - 0.3, h: h - 0.2, color: C.text1, margin: 0, valign: "top", isTextBox: true }); };
box(0.6, 1.5, 3.6, 1.35, "Customers (modelled)", "408 homes: 173 AC, 185 pumps, 61 EVs, 61 PV; 5 facilities; accept / decline / another window", "E8F2EC");
box(0.6, 3.05, 3.6, 1.35, "Network (synthetic)", "SS-1 → PF-1/2/3 → FDR-01 → DT-01/02/03; BESS-1 at PF-1; tie TIE-12; 15 rated assets", "E8F2EC");
box(0.6, 4.6, 3.6, 1.35, "Markets (recorded prices)", "IEX DAM, G-DAM, RTM 20 Jun 2025; assumed contracted portfolio", "E8F2EC");
box(4.8, 2.3, 3.6, 2.9, "Joint optimisation", "Linear programme over 96 intervals (HiGHS)\n1 network overload\n2 service constraints\n3 site energy (+1 kWh allowance)\n4 procurement cost\nPlan status: 10 checks · run ID", "FDF0E2");
box(9.0, 1.5, 3.7, 4.45, "One run drives every page", "Customer app\nDISCOM view\nFeasibility & plan\nSimulation Studio\nRenewable & market A–E\nImpact & carbon\nVerification & evidence\n\nFastAPI backend, local website", C.background2);
[1.95, 3.5, 5.05].forEach(y => s.addShape(pres.shapes.LINE, { x: 4.2, y: y + 0.2, w: 0.6, h: 3.75 - (y + 0.2), line: { color: C.accent6, width: 1.25, endArrowType: "triangle" } }));
s.addShape(pres.shapes.LINE, { x: 8.4, y: 3.75, w: 0.6, h: 0, line: { color: C.accent6, width: 1.25, endArrowType: "triangle" } });
source(s, "docs/API_AND_ARCHITECTURE.md. The recorded DT #4417 replay (251 modelled homes, 19 Jun 2020) is a separate dataset shown under Operations and never merged with this network.");

// ---------------------------------------------------------------- 6 demo
pres.addSection({ title: "Working software" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Working software" });
s.addText("Working software: one customer decision re-optimises the network", { placeholder: "title" });
img(s, "06_app_after_accept.png", 0.6, 1.35, 5.95, 3.94, "Customer app after the modelled customer accepts the pump recommendation");
img(s, "15_grid_reliability.png", 6.75, 1.35, 5.95, 3.94, "Grid Reliability page for the same run: no overloaded intervals");
[["Customer app (modelled household, DT-02 home 48)", "Pump evening runs moved to 13:00–14:00 and 14:30–14:45; Accept re-runs the backend"],
 ["Grid Reliability for the same run", "FDR-01 at its limit, not above it: 16 → 0 overloaded intervals; 93.3 → 0.0 kWh"]]
  .forEach(([h, t], i) => s.addText([{ text: h, options: { bold: true, breakLine: true } }, { text: t, options: { fontSize: 13 } }],
    { x: 0.6 + i * 6.15, y: 5.4, w: 5.95, h: 0.9, fontSize: 14, color: C.text1, margin: 0, valign: "top", isTextBox: true }));
source(s, `Run identity: plan ${demo.plan_without_decision.run_id} → after the decision ${RID}; every page reads this run ID and identical settings reproduce it. Screenshots: docs/judge/screenshots (latest application, public-safe mode).`);

// ---------------------------------------------------------------- 7 energy
pres.addSection({ title: "Results" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
s.addText("Energy: evening demand moves to solar hours; net energy rises slightly", { placeholder: "title" });
const su = hourly(run.series.site_import_unmanaged_kw), so = hourly(run.series.site_import_optimised_kw);
const hl = su.map((_, h) => `${h}`);
s.addChart(pres.charts.LINE, [{ name: "Unmanaged", labels: hl, values: su.map(v => +v.toFixed(0)) },
  { name: "Optimised (judge run)", labels: hl, values: so.map(v => +v.toFixed(0)) }], Object.assign({
  x: 0.6, y: 1.4, w: 7.4, h: 4.95, chartColors: [HEX.accent6, HEX.accent1], lineSize: 2, lineDataSymbol: "none",
  showLegend: true, legendPos: "b", showTitle: true, title: "Site import at substation SS-1, hourly mean kW, by hour of day",
  catAxisLabelFrequency: 3, valAxisMinVal: 1000 }, chartText));
stat(s, 8.3, 1.4, 2.1, fmt(E.shifted_kwh), "kWh shifted (moved in time)");
stat(s, 10.6, 1.4, 2.1, fmt(E.evening_energy_removed_kwh), "kWh removed 18:00–23:00");
stat(s, 8.3, 2.9, 2.1, fmt(E.afternoon_energy_added_kwh), "kWh added 09:00–17:00", C.accent2);
stat(s, 10.6, 2.9, 2.1, `+${fmt(E.net_daily_change_kwh, 1)}`, "kWh net change: shift with added energy", C.accent4);
card(s, 8.3, 4.4, 4.4, 1.95);
s.addText([{ text: `SS-1 evening peak ${fmt(E.evening_peak_unmanaged_kw)} → ${fmt(E.evening_peak_optimised_kw)} kW`, options: { bullet: true, breakLine: true } },
  { text: `New daytime peak ${fmt(E.daytime_peak_unmanaged_kw)} → ${fmt(E.daytime_peak_optimised_kw)} kW (limit 2,250)`, options: { bullet: true, breakLine: true } },
  { text: `Battery losses ${fmt(demo.judge_run.pv_bess.bess.losses_kwh, 2)} kWh; store losses included in net`, options: { bullet: true } }],
  { x: 8.5, y: 4.5, w: 4.05, h: 1.75, fontSize: 13, color: C.text1, margin: 0, valign: "top", paraSpaceAfter: 4, isTextBox: true });
source(s, `Run ${RID}; load day 20 Jun 2020; 88 % participation is an ASSUMED SCENARIO. docs/judge/DEMO_RESULTS.md. Shifted energy is not saved energy.`);

// ---------------------------------------------------------------- 8 financial
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
s.addText("Financial results: separate measures, none of them profit", { placeholder: "title" });
const rows = [
  ["Measure (one reference day)", "₹/day", "Nature"],
  ["Gross procurement-cost reduction (all energy at DAM)", fmt(EC.modelled_procurement_cost_reduction_rs), "Modelled"],
  ["Market-position benefit (DAM, G-DAM, RTM; assumed contracts)", fmt(PR.rs), "Modelled; not added to the line above"],
  ["Battery wear", `−${fmt(EC.bess_throughput_wear_rs)}`, "Modelled"],
  ["Residential programme cost (annualised, daily equivalent)", `−${fmt(EC.residential_programme_rs_day_eq)}`, "Assumed"],
  ["Customer rewards paid at full delivery (R100)", fmt(CU.programme.paid_rs), "₹2 per verified kWh, assumed"],
  ["Net system value after rewards (market position)", fmt(CU.programme.net_system_value_rs), "Upper bound; network costs not computed"],
  ["DISCOM view after programme, BESS and bill changes", fmt(EC.perspectives.discom_position_upper_bound_rs_day_eq), "Upper bound"],
  ["Society view after programme and BESS annualised costs", fmt(EC.perspectives.society_resource_upper_bound_rs_day_eq), "Upper bound"],
  ["Trading profit", "NOT COMPUTED", "No bids, clearing or settlement evidence"]];
s.addTable(rows.map((r, i) => r.map((c, j) => ({ text: c, options: { bold: i === 0 || (j === 1 && i <= 2), color: i === 0 ? HEX.lt1 : HEX.dk1,
  fill: { color: i === 0 ? HEX.accent1 : (i % 2 ? "FFFFFF" : HEX.lt2) }, align: j === 1 ? "right" : "left" } }))),
  { x: 0.6, y: 1.4, w: 8.4, colW: [4.6, 1.4, 2.4], fontSize: 12, fontFace: "Calibri", border: { type: "solid", color: "DDE5E0", pt: 0.5 }, rowH: 0.42 });
card(s, 9.3, 1.4, 3.4, 4.9);
s.addText([{ text: "How to read this", options: { bold: true, breakLine: true, fontSize: 15 } },
  { text: `The two benefit figures use different definitions and are never added.`, options: { bullet: true, breakLine: true } },
  { text: `The market view treats the take-or-pay conventional block as sunk: +${fmt(PR.conventional_change_kwh)} kWh taken at zero marginal cost.`, options: { bullet: true, breakLine: true } },
  { text: `The modelled customer's pump earns ₹${CU.reward.reward_rs.toFixed(2)}/day; her bill falls ₹0.81/day on the assumed ToD tariff.`, options: { bullet: true, breakLine: true } },
  { text: "After annualised costs the society view is negative on this low-spread day.", options: { bullet: true } }],
  { x: 9.5, y: 1.55, w: 3.0, h: 4.6, fontSize: 13, color: C.text1, margin: 0, valign: "top", paraSpaceAfter: 6, isTextBox: true });
source(s, `Run ${RID}; IEX prices of 20 Jun 2025 replayed against the 20 Jun 2020 load (non-contemporaneous). engine.economics_block and remarket.ledger.procurement; docs/METHODOLOGY.md §5.`);

// ---------------------------------------------------------------- 9 feasibility and non-delivery
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
s.addText("Network feasibility depends on participation and on delivery", { placeholder: "title" });
const pk = ["0", "20", "40", "60", "80", "87", "88"];
s.addChart(pres.charts.BAR, [{ name: "Minimum FDR-01 overload", labels: pk.map(k => `${k} %`),
  values: pk.map(k => +diag.min_overload_by_residential_participation_pct[k].toFixed(1)) }], Object.assign({
  x: 0.6, y: 1.4, w: 6.1, h: 4.95, barDir: "col", chartColors: [HEX.accent4], showValue: true, dataLabelPosition: "outEnd",
  dataLabelFormatCode: "0.0", showLegend: false, showTitle: true, title: "Minimum FDR-01 overload (kWh) by household participation (ASSUMED SCENARIOS)" }, chartText));
const nd = [["Delivery scenario (judge run)", "FDR-01 overload", "Market-position benefit", "RTM purchase"],
  ...["R100", "R25", "ACCEPT_FAIL"].map(k => [{ R100: "All confirmed customers deliver", R25: "A quarter deliver", ACCEPT_FAIL: "All accept, none deliver" }[k],
    `${fmt(ND[k].constraints.total_overload_kwh, 1)} kWh`, (ND[k].market_benefit_rs < 0 ? "−₹" + fmt(-ND[k].market_benefit_rs) : "₹" + fmt(ND[k].market_benefit_rs)), `${fmt(ND[k].rtm_buy_kwh)} kWh`])];
s.addTable(nd.map((r, i) => r.map(c => ({ text: c, options: { bold: i === 0, color: i === 0 ? HEX.lt1 : HEX.dk1,
  fill: { color: i === 0 ? HEX.accent1 : (i % 2 ? "FFFFFF" : HEX.lt2) } } }))),
  { x: 7.0, y: 1.4, w: 5.7, colW: [2.2, 1.1, 1.3, 1.1], fontSize: 12, fontFace: "Calibri", border: { type: "solid", color: "DDE5E0", pt: 0.5 }, rowH: 0.5 });
s.addText([{ text: "Why 88 %: ", options: { bold: true } },
  { text: `only AC and EV flexibility reaches the late-evening overload (21:45–01:45). Without AC, 100 % participation leaves ${fmt(diag.min_overload_at_100pct_without_kind.without_ac, 1)} kWh; without EVs ${fmt(diag.min_overload_at_100pct_without_kind.without_ev, 1)} kWh. Pumps do not matter. BESS-1 sits on PF-1, beside FDR-01, so it cannot relieve it.`, options: { breakLine: true } },
  { text: "88 % is an assumed scenario, not observed or expected adoption.", options: { bold: true, color: HEX.accent4 } }],
  { x: 7.0, y: 3.75, w: 5.7, h: 2.6, fontSize: 13, color: C.text1, margin: 0, valign: "top", isTextBox: true });
source(s, "results/stage13/feasibility_diagnostic.json (optimiser network stage); non-delivery from GET /api/discom for the judge run. Delivery shares are explicit assumptions, not probabilities.");

// ---------------------------------------------------------------- 10 business case
pres.addSection({ title: "Business case and next steps" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Business case and next steps" });
s.addText("Business case: original hypothesis, conditional scale-up, evidence", { placeholder: "title" });
const bc = [["Per 250 kVA transformer (pitch)", "Value", "Evidence since"],
  ["Flexibility: 150 homes × 0.3 kW", "45 kW", "Device inventory supports ≈26 kW (0.173 kW/home)"],
  ["Energy shifted: 45 kW × 2.45 h × 300 days", "33,075 kWh/yr", "At most 67.9 kWh/day removable; +18.2 kWh net"],
  ["Gross value at ₹5/kWh spread", "₹1,65,375/yr", "Effective spread ₹2.33/kWh on the test day; replay mean ₹365/day"],
  ["Payback on ₹1.2 lakh hardware, ₹12,000/yr software", "≈9.4 months", "14.8 months on the replay mean (conditional)"],
  ["Evening peak 180 → 135 kW", "−25 %", "−14.4 % on a normalised benchmark"]];
s.addTable(bc.map((r, i) => r.map(c => ({ text: c, options: { bold: i === 0, color: i === 0 ? HEX.lt1 : HEX.dk1,
  fill: { color: i === 0 ? HEX.accent1 : (i % 2 ? "FFFFFF" : HEX.lt2) } } }))),
  { x: 0.6, y: 1.4, w: 8.0, colW: [3.4, 1.5, 3.1], fontSize: 12, fontFace: "Calibri", border: { type: "solid", color: "DDE5E0", pt: 0.5 }, rowH: 0.55 });
card(s, 8.9, 1.4, 3.8, 4.95, "FDF0E2");
s.addText([{ text: "Conditional national scenario (pitch arithmetic, not achieved)", options: { bold: true, breakLine: true, fontSize: 14 } },
  { text: "1,00,000 transformers × the per-transformer hypothesis", options: { breakLine: true, fontSize: 12 } },
  { text: "4.5 GW theoretical flexibility", options: { bullet: true, breakLine: true } },
  { text: "3.3075 TWh/yr shifted", options: { bullet: true, breakLine: true } },
  { text: "₹1,653.75 crore/yr gross price-spread value", options: { bullet: true, breakLine: true } },
  { text: "₹1,200 crore hardware; ₹120 crore/yr software", options: { bullet: true, breakLine: true } },
  { text: "3.04 Mt CO₂ upper bound (0.92 t/MWh on every shifted kWh)", options: { bullet: true, breakLine: true } },
  { text: "Pilot: 10 transformers, ≈1,500 homes, ≈₹12 lakh hardware, ≈₹16.5 lakh/yr original gross value.", options: { fontSize: 12 } }],
  { x: 9.1, y: 1.55, w: 3.4, h: 4.7, fontSize: 13, color: C.text1, margin: 0, valign: "top", paraSpaceAfter: 5, isTextBox: true });
source(s, "Pitch: original deck slides 9–10 (unmodified). Evidence: deck-sized engine experiment PPT-BCE-01 (docs/PPT_BUSINESS_CASE_RECONCILIATION.md), separate from the city simulation. docs/BUSINESS_CASE.md.");

// ---------------------------------------------------------------- 11 roadmap
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Business case and next steps" });
s.addText("Roadmap: what a pilot must measure before any deployment claim", { placeholder: "title" });
const rm = [["Now (submission)", "Decision-support prototype; class 3 historical-data-driven representative simulation; tested backend and website"],
  ["Pilot, 0–6 months", "10 transformers with a DISCOM: transformer meters, household metering, real enrolment and delivery, day-ahead committed events for M&V"],
  ["Integration, 6–18 months", "OpenADR / ADMS-DERMS interfaces against a utility sandbox; bench-tested relays; DLMS meter reads"],
  ["Scale, 18–36 months", "Only if the pilot shows flexible kW per home, delivery and annual spread sufficient for payback"]];
rm.forEach(([h, t], i) => { const x = 0.6 + i * 3.08; card(s, x, 1.45, 2.85, 2.2, i ? C.background2 : "E8F2EC");
  s.addText([{ text: h, options: { bold: true, breakLine: true, fontSize: 15, color: HEX.accent1 } }, { text: t, options: { fontSize: 12 } }],
    { x: x + 0.15, y: 1.55, w: 2.55, h: 2.0, color: C.text1, margin: 0, valign: "top", isTextBox: true }); });
s.addText([{ text: "Current limitations", options: { bold: true, breakLine: true, fontSize: 15 } },
  { text: "No physical transformer, meter-to-transformer mapping or transformer-side measurement", options: { bullet: true, breakLine: true } },
  { text: "Synthetic network; no AC power flow, voltage or protection", options: { bullet: true, breakLine: true } },
  { text: "Appliances modelled; participation and delivery assumed", options: { bullet: true, breakLine: true } },
  { text: "One reference day; prices from 2025 against 2020 load", options: { bullet: true } }],
  { x: 0.6, y: 3.95, w: 6.0, h: 2.4, fontSize: 14, color: C.text1, margin: 0, valign: "top", paraSpaceAfter: 3, isTextBox: true });
s.addText([{ text: "Validation requirements", options: { bold: true, breakLine: true, fontSize: 15 } },
  { text: "Measured transformer loading to calibrate the model", options: { bullet: true, breakLine: true } },
  { text: "Real flexible kW per home and delivery rates", options: { bullet: true, breakLine: true } },
  { text: "Price spread over a full year; contracts and settlement", options: { bullet: true, breakLine: true } },
  { text: "Marginal emissions and curtailment data for any carbon claim", options: { bullet: true } }],
  { x: 6.9, y: 3.95, w: 5.8, h: 2.4, fontSize: 14, color: C.text1, margin: 0, valign: "top", paraSpaceAfter: 3, isTextBox: true });
source(s, "docs/submission/PROJECT_STATUS_REGISTER.md; docs/ASSUMPTIONS_AND_LIMITATIONS.md. Roadmap phases follow the original deck slide 10, with entry conditions added.");

// ---------------------------------------------------------------- 12 carbon & sources appendix
pres.addSection({ title: "Appendix" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Appendix" });
s.addText("Appendix: carbon methods and sources", { placeholder: "title" });
stat(s, 0.6, 1.4, 3.0, `${CA.average.change_kg >= 0 ? "+" : ""}${fmt(CA.average.change_kg, 1)} kg`, "CO₂/day, average factor (CEA 0.710 t/MWh): follows net energy", C.accent4);
stat(s, 3.9, 1.4, 3.0, `${fmt(CA.time_specific.change_kg, 1)} kg`, "CO₂/day, time-specific Grid-India mix, 20 Jun 2026", C.accent1);
s.addText("Neither estimate is marginal. Measured emissions: not available. Avoided curtailment: not computed (no interval curtailment data).",
  { x: 0.6, y: 2.95, w: 6.3, h: 0.8, fontSize: 13, color: C.text1, margin: 0, isTextBox: true });
s.addText([{ text: "Sources", options: { bold: true, breakLine: true, fontSize: 15 } },
  { text: "CEEW smart-meter data, Mathura and Bareilly, 2020 (Harvard Dataverse doi:10.7910/DVN/GOCHJH); CC0 1.0", options: { bullet: true, breakLine: true } },
  { text: "IEX DAM, G-DAM, RTM 15-min prices, 2023–2025 (compiled copy; curves internal)", options: { bullet: true, breakLine: true } },
  { text: "Grid-India 15-min generation mix, Oct 2025–Oct 2026", options: { bullet: true, breakLine: true } },
  { text: "CEA CO₂ baseline database v21; NASA POWER weather", options: { bullet: true, breakLine: true } },
  { text: "Original pitch deck, Team Aura, October 2026", options: { bullet: true } }],
  { x: 7.2, y: 1.4, w: 5.5, h: 4.9, fontSize: 12, color: C.text1, margin: 0, valign: "top", paraSpaceAfter: 5, isTextBox: true });
s.addText([{ text: "Reproduce", options: { bold: true, breakLine: true, fontSize: 15 } },
  { text: "python tools/judge_demo.py → results/submission/demo_results.json", options: { breakLine: true } },
  { text: "python tools/fullsite_serve.py --public-safe → http://127.0.0.1:8095", options: { breakLine: true } },
  { text: "node tools/build_submission_deck.js <pptx skill> → this deck" }],
  { x: 0.6, y: 3.9, w: 6.3, h: 2.4, fontSize: 12, color: C.text1, margin: 0, valign: "top", fontFace: "Courier New", isTextBox: true });
source(s, `All figures in this deck: run ${RID} and the files named on each slide. docs/DATA_AND_PROVENANCE.md lists datasets, periods and licences.`);

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log(OUT);
})();
