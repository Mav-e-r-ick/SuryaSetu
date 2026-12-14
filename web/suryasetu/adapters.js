/* Data adapters: one per demonstrator context. They only RESHAPE backend values for the shared Operations pages;
   they never merge the two contexts and never compute new results. */
"use strict";
SS.adapt = {};

/* Experience A — the recorded DT #4417 replay (results/p_demo.json via /api/dt4417). */
SS.adapt.dt4417 = (scen) => {
  const d = SS.state.dt, m = d.meta, B = d.scenarios.baseline, S = d.scenarios[scen || SS.state.dtScen];
  return {
    id:"dt4417", recorded:true, title:d.title, kind:d.kind,
    focus:{id:m.dt, name:`${m.dt} · ${m.rating_kva} kVA distribution transformer`, limit_kw:m.limit_kw, rated_kva:m.rating_kva,
      limitNote:`${m.rating_kva} kVA × pf ${m.pf} (assumed) = ${SS.fmt(m.limit_kw)} kW`, evidence:"MODELLED_FROM_REAL_INPUTS",
      evidenceNote:"sum of household meters + modelled EV/PV; no measured DT meter"},
    assets:[{id:m.dt, label:`${m.dt} (${m.rating_kva} kVA)`}],
    windows:[{from:36, to:68, label:"solar 09–17", kind:"day"}, {from:68, to:96, label:"evening 17–24", kind:"evening"}],
    windowText:{day:m.windows.solar, evening:m.windows.evening},
    series:{unmanaged:B.net_kw, optimised:S.net_kw, unmanagedLabel:"Baseline (meters as recorded)",
      optimisedLabel:d.scenario_names[scen || SS.state.dtScen], band:d.series.forecast,
      bandNote:`Day-ahead forecast of the baseline, P10–P90 (${d.forecast.trained_on}); coverage ${SS.fmt(d.forecast.coverage_p10_p90_pct,0)} %, WAPE ${SS.fmt(d.forecast.wape_pct,1)} %`,
      hotspot:{b:B.hotspot_c, a:S.hotspot_c}, topoil:{b:B.top_oil_c, a:S.top_oil_c}, temp:d.series.temp_c,
      price:d.series.price_rs_kwh_hourly},
    m:{eveningPeak:[B.evening_peak_kw, S.evening_peak_kw], eveningPeakTime:[B.evening_peak_time, S.evening_peak_time],
      dayPeak:[B.peak_kw, S.peak_kw], dayPeakTime:[B.peak_time, S.peak_time], daytimePeak:[B.daytime_peak_kw, S.daytime_peak_kw],
      eveningRemoved:S.evening_kwh_shifted, daytimeAdded:S.solar_hours_kwh_added, net:S.extra_energy_kwh, shifted:S.evening_kwh_shifted,
      shiftedNote:"recorded M&V metric (evening energy moved, 17–24)",
      loading:[B.peak_loading_pct, S.peak_loading_pct], hotspot:[B.hotspot_max_c, S.hotspot_max_c], lol:[B.loss_of_life_h, S.loss_of_life_h],
      cost:[B.purchase_cost_rs, S.purchase_cost_rs], costLabel:"Modelled procurement cost (IEX DAM 19 Jun 2025 replayed)",
      overload:[B.overload_kwh, S.overload_kwh], blocks100:[B.blocks_ge_100, S.blocks_ge_100],
      blocks90:[B.blocks_above_90pct, S.blocks_above_90pct], blocks80:[B.blocks_above_80pct, S.blocks_above_80pct]},
    forecastRisk:d.forecast,
    facts:[["Transformer", `${m.dt}`, `${m.rating_kva} kVA · ${SS.fmt(m.limit_kw)} kW limit`],
      ["Homes", m.homes, `${m.real_meters} real meters, ${m.repeats} repeats`],
      ["Devices", `${m.devices.ac} AC · ${m.devices.pump} pump · ${m.devices.ev} EV`, `${m.rooftop_pv_homes} rooftop PV homes`],
      ["Unmanaged evening peak", `${SS.fmt(B.evening_peak_kw)} kW`, `${SS.fmt(B.evening_peak_loading_pct,0)} % at ${B.evening_peak_time}`],
      ["Forecast peak risk", `${SS.fmt(d.forecast.risk_pct,0)} %`, `P10–P90 ${SS.fmt(d.forecast.risk_p10,0)}–${SS.fmt(d.forecast.risk_p90,0)} % at ${d.forecast.risk_time}`],
      ["Weather", `${SS.fmt(m.weather.tmax,1)} °C max`, `NASA POWER · ${m.date}`],
      ["Market context", "IEX DAM", `${m.price_date} (hourly means shown)`]],
    hierarchy:[{id:"F-3", label:m.feeder, depth:0}, {id:m.dt, label:`${m.dt} — ${m.rating_kva} kVA`, depth:1, pct:[B.peak_loading_pct, S.peak_loading_pct]},
      {id:"homes", label:`${m.homes} homes (${m.devices.ac} AC, ${m.devices.pump} pumps, ${m.devices.ev} EVs, ${m.rooftop_pv_homes} PV)`, depth:2}],
    flexNote:d.flexibility.note,
  };
};

/* Experience B — the full-site planning network (registry + an actual /api/run result). */
SS.adapt.fullsite = (aid) => {
  const r = SS.activeRun(), reg = SS.state.reg.registry; if (!r) return null;
  aid = aid || "SS-1";
  const N = r.network.assets[aid], s = r.series.asset_kw[aid], e = r.energy, site = aid === "SS-1";
  const meta = reg.network.assets.find(a => a.id === aid) || {};
  const rated = reg.network.assets.filter(a => a.limit_kw);
  const res = reg.segments.residential;
  return {
    id:"fullsite", recorded:false, title:"Full-site planning network", kind:"Live backend run (joint LP)",
    run:r, focus:{id:aid, name:`${aid} · ${N.type.replace(/_/g, " ")}`, limit_kw:N.limit_kw, rated_kva:meta.rated_kva,
      limitNote:`${SS.fmt(meta.rated_kva)} kVA × assumed pf = ${SS.fmt(N.limit_kw)} kW active-power proxy`, evidence:meta.evidence || "SYNTHETIC_ASSUMED",
      evidenceNote:"synthetic network asset; limit is a kVA × pf proxy"},
    assets:rated.map(a => ({id:a.id, label:`${a.id} · ${a.type.replace(/_/g, " ")} (${SS.fmt(a.limit_kw)} kW)`})),
    windows:[{from:36, to:68, label:"daytime 09–17", kind:"day"}, {from:72, to:92, label:"evening 18–23", kind:"evening"}],
    windowText:{day:e.windows.afternoon, evening:e.windows.evening},
    series:{unmanaged:s.unmanaged, optimised:s.optimised, unmanagedLabel:"Unmanaged",
      optimisedLabel:r.players.length ? `Optimised: ${r.config.name}` : "Unmanaged (no participants)", band:null,
      bandNote:"No forecast in the full-site model (perfect-foresight planning): no uncertainty band is shown.",
      hotspot:null, temp:null, price:r.series.price_rs_kwh || null},
    m:{eveningPeak:[N.base_evening_peak_kw, N.evening_peak_kw], dayPeak:[N.base_peak_kw, N.peak_kw],
      daytimePeak:[N.base_daytime_peak_kw, N.daytime_peak_kw],
      eveningRemoved:site ? e.evening_energy_removed_kwh : N.evening_removed_kwh,
      daytimeAdded:site ? e.afternoon_energy_added_kwh : N.daytime_added_kwh,
      net:site ? e.net_daily_change_kwh : N.net_change_kwh, shifted:site ? e.shifted_kwh : null,
      shiftedNote:site ? "site total moved in time (sum over all segments)" : "shift is reported for the site (SS-1)",
      loading:[N.base_loading_pct, N.loading_pct], hotspot:null, lol:null,
      cost:[r.economics.procurement_cost_unmanaged_rs, r.economics.procurement_cost_optimised_rs],
      costLabel:`Modelled procurement cost (${r.config.price}; site import SS-1)`,
      overload:[N.base_overload_kwh, N.overload_kwh], blocks100:[null, N.blocks_ge_100], blocks95:N.blocks_ge_95, blocks99:N.blocks_ge_99,
      newDaytimePeak:N.new_daytime_peak, zeroMargin:N.zero_margin},
    facts:[["Primary substation", "SS-1", `${SS.fmt((reg.network.assets.find(a => a.id === "SS-1") || {}).rated_kva)} kVA · ${SS.fmt(r.network.assets["SS-1"].limit_kw)} kW proxy`],
      ["Homes", res.homes_total, `${res.eligible_homes} with flexible devices · DT-01/02/03`],
      ["Facilities", "5", "HOS-1 · IND-1 · COM-1 · WTR-1 · DEP-1"],
      ["Utility BESS", "BESS-1", `${SS.fmt((reg.segments.bess.components.find(c => c.type === "battery") || {}).charge_kw)} kW`],
      ["Unmanaged evening peak", `${SS.fmt(e.evening_peak_unmanaged_kw)} kW`, "SS-1, 18:00–23:00"],
      ["Network stress (unmanaged)", `${SS.fmt(SS.state.runs[SS.state.unmanagedRun] ? SS.state.runs[SS.state.unmanagedRun].network.total_overload_kwh : null,1)} kWh`,
        `overload at ${SS.state.runs[SS.state.unmanagedRun] ? SS.state.runs[SS.state.unmanagedRun].network.overloaded.join(", ") || "none" : "—"}`],
      ["Market context", r.config.price, "2025 prices on a 2020 load day"]],
    hierarchy:null,
  };
};
SS.view = (opt={}) => SS.state.ds === "dt4417" ? SS.adapt.dt4417(opt.scen) : SS.adapt.fullsite(opt.asset);
