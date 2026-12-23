/* Verification & evidence: verification, data and provenance, assumptions and limitations, protocols. */
"use strict";
(() => {
const {$, fmt, esc, ev} = SS;
const cache = {};
const get = async p => cache[p] || (cache[p] = await SS.api(p));

SS.pages["ev-verification"] = async el => {
  const r = SS.activeRun(), d = SS.state.dt;
  el.innerHTML = `<div class="grid g2">
    <div class="panel"><h3>Full-site run ${r ? `<code>${r.run_id}</code>` : ""} ${ev("MODELLED_FROM_REAL_INPUTS")}</h3>
      ${r ? `<div class="kv small"><div>Configuration</div><div>${esc(r.config.name)}</div><div>Hard-constraint checks (stage11e accounting.verify)</div><div class="${r.verification.all_passed ? "ok" : "bad"}">${r.verification.n_checks} passed</div>
        <div>Network recomputed for this run</div><div class="${r.network.recomputed ? "ok" : "bad"}">${r.network.recomputed ? "yes" : "no"}</div>
        <div>Minimum network violation (LP stage 1)</div><div>${fmt(r.solve.min_violation_kwh, 2)} kWh</div><div>LP variables</div><div>${fmt(r.solve.n_vars)}</div>
        <div>Accounting identities</div><div class="${r.reconciliation.all_passed ? "ok" : "bad"}">${r.reconciliation.identities.filter(x => x.passed).length} / ${r.reconciliation.identities.length} reconcile</div></div>
        <table class="mt">${r.reconciliation.identities.map(x => `<tr><td class="small">${esc(x.identity)}</td><td class="${x.passed ? "ok" : "bad"}">${x.passed ? "✓" : "✗"} ${x.residual.toExponential(1)}</td></tr>`).join("")}</table>
        <p class="small muted">A positive minimum violation means some overload could not be removed by any feasible dispatch of the enrolled flexibility.</p>` : "No run."}</div>
    <div class="panel"><h3>DT #4417 recorded run ${ev("MODELLED_FROM_REAL_INPUTS")}</h3>
      <div class="kv small"><div>Source</div><div><code>${esc(d.source.file)}</code> @ ${esc(d.source.commit)}</div><div>Generated</div><div>${esc(d.source.generated)}</div>
        <div>Unmet service (baseline / plan)</div><div>${Object.values(d.scenarios.suryasetu.unmet).every(v => Math.abs(v) < 1e-6) ? "<span class='ok'>none</span>" : esc(JSON.stringify(d.scenarios.suryasetu.unmet))}</div></div>
      <h3 class="mt">Meena's rules on the recorded plan</h3>
      <table>${d.meena.checks.map(c => `<tr><td class="small">${esc(c.rule)}</td><td class="${c.passed ? "ok" : "bad"}">${c.passed ? "kept" : "BROKEN"}</td></tr>`).join("")}</table>
      <div class="note warn mt">${esc(d.source.caveat)}</div></div>
  </div>
  <div class="grid g2 mt">
    <div class="panel"><h3>Evidence pack manifest (results/full_site_demo)</h3><div id="manBox" class="small">loading…</div></div>
    <div class="panel"><h3>How to re-verify</h3><pre class="mono">python -m pytest -q tests/test_fullsite.py tests/test_product_site.py
python -m pytest -q tests                 # full regression suite
python tools/fullsite_presets.py          # regenerate the evidence pack
python tools/fullsite_serve.py            # this website</pre>
      <p class="small muted">Test outcomes are not displayed here because the page cannot run tests; the handover report records the last run.</p>
      <p class="small">Display check: every Operations figure is read from <code>/api/dt4417</code> or the active run returned by <code>POST /api/run</code>; the automated UI test compares displayed values with those responses.</p></div>
  </div>`;
  try { const x = await get("/api/evidence"), m = x.fullsite_manifest;
    $("#manBox").innerHTML = m ? `<div class="kv"><div>Branch at generation</div><div><code>${esc(m.branch)}</code></div><div>Commit</div><div><code>${esc(m.commit)}</code></div>
      <div>Executed</div><div>${esc(m.executed)}</div><div>Seed</div><div>${m.seed}</div><div>Presets / sensitivity runs</div><div>${m.n_presets} / ${m.n_sensitivity}</div></div>
      <details class="mt"><summary>Input checksums (sha256)</summary><table>${Object.entries(m.inputs).map(([f, h]) => `<tr><td class="small">${esc(f)}</td><td class="mono">${h.slice(0, 16)}…</td></tr>`).join("")}</table></details>
      <details><summary>${Object.keys(m.files).length} output files</summary><table>${Object.entries(m.files).map(([f, h]) => `<tr><td class="small">${esc(f)}</td><td class="mono">${h.slice(0, 12)}…</td></tr>`).join("")}</table></details>
      <p class="muted">${esc(m.note)}</p>` : "No manifest found."; } catch(e){ $("#manBox").textContent = e.message; }
};

SS.pages["ev-data"] = el => {
  const d = SS.state.dt, reg = SS.state.reg;
  const fs = [
    ["Household load (408 homes)", "MODELLED_FROM_REAL_INPUTS", "84 CEEW meter profiles (UP, 2020) repeated across homes; devices modelled", "kW", "15 min", "2020-06-20"],
    ["Weather / PV irradiance", "REAL_MEASURED", "NASA POWER", "°C, kW/kWp", "hourly → 15 min", "2020-06-20"],
    ...Object.entries(reg.prices).map(([k, v]) => [`Market basis ${k}`, /IEX|DAM|RTM/.test(v) ? "REAL_MEASURED" : "SYNTHETIC_ASSUMED", v, "₹/kWh", "15 min", /2025/.test(v) ? "2025-06-20" : "—"]),
    ["Facilities (HOS-1, IND-1, COM-1, WTR-1, DEP-1)", "SYNTHETIC_ASSUMED", "aggregated operating models with assumed parameters", "kW", "15 min", "—"],
    ["Network hierarchy and limits", "SYNTHETIC_ASSUMED", "representative system; kVA × assumed pf proxy", "kW", "—", "—"],
    ["Utility BESS-1", "SYNTHETIC_ASSUMED", "250 kW, SoC 10–90 %", "kW, kWh", "15 min", "—"],
    ["Participation presets", "ASSUMED_SCENARIO", reg.preset_label, "%", "—", "—"],
    ["Programme and BESS costs", "SYNTHETIC_ASSUMED", "Stage 11D registry (daily equivalents)", "₹/day", "—", "—"],
    ["Emission factor", "REAL_OFFICIAL_STATISTICS", "CEA CO₂ baseline database v21, weighted average 0.710 t/MWh", "tCO₂/MWh", "annual", "—"],
    ["Forecast, thermal model, curtailment", "NOT_MODELLED", "perfect-foresight planning on one day; no thermal model; no curtailment data", "—", "—", "—"]];
  const tbl = rows => `<div class="scroll"><table><tr><th>Item</th><th>Class</th><th>Source / note</th><th>Unit</th><th>Resolution</th><th>Reference date</th></tr>
    ${rows.map(([i, c, s, u, r, t]) => `<tr><td>${esc(i)}</td><td>${ev(c)}</td><td class="l small">${esc(s)}</td><td>${esc(u)}</td><td>${esc(r)}</td><td>${esc(t)}</td></tr>`).join("")}</table></div>`;
  el.innerHTML = `<div class="panel mb"><h3>Evidence classes</h3>${SS.evLegend()}
    <p class="small muted">Every data-bearing figure carries one of these labels. The two demonstrators are separate: they share no population, date, transformer or price day.</p></div>
    <div class="panel"><h3>A · Original transformer replay — DT #4417</h3>${tbl(d.provenance.map(p => [p.item, p.cls, p.detail, p.unit, p.resolution, p.date]))}
      <p class="small muted">Source: <code>${esc(d.source.file)}</code> (${esc(d.source.producer)}, commit ${esc(d.source.commit)}). ${esc(d.not_displayed)}</p></div>
    <div class="panel mt"><h3>B · Full-site planning network</h3>${tbl(fs)}
      <p class="small muted">${esc(reg.registry.population_note)}</p></div>
    <div class="panel mt"><h3>Privacy</h3><ul class="tight small">
      <li>No per-household series or bills from the full-site network are exposed; series are site, segment and rated-asset aggregates (residential transformers carry 80–200 modelled homes).</li>
      <li>Meena's view is derived from one real CEEW meter (CC0 dataset, anonymised meter IDs); as a privacy courtesy it is a local view and is withheld when the server runs with <code>--public-safe</code> (currently ${SS.state.publicSafe ? "<b>on</b>" : "<b>off</b>"}).</li>
      <li>IEX price curves are internal: never plotted for the full-site network; DT #4417 shows hourly means only.</li></ul></div>`;
};

SS.pages["ev-limits"] = async el => {
  el.innerHTML = `<div class="grid g2"><div class="panel"><h3>Full-site planning network</h3><ul class="tight small" id="lf"><li>loading…</li></ul>
    <h3 class="mt">Not modelled ${ev("NOT_MODELLED")}</h3><ul class="tight small" id="lnm"></ul></div>
    <div class="panel"><h3>DT #4417 recorded replay</h3><ul class="tight small" id="ld"></ul></div></div>
    <div class="panel mt"><h3>Claims this website does not make</h3><ul class="tight small">
      <li>No live data feed, live device control, field pilot or utility deployment.</li>
      <li>No realised savings, profit or trading revenue: figures are modelled procurement-cost reductions on one reference day.</li>
      <li>No claim that demand flexibility replaces batteries or network reinforcement.</li>
      <li>No identity or endorsement of any actual utility; the full-site network is not an actual TPDDL network.</li></ul></div>`;
  const x = await get("/api/limitations");
  $("#lf").innerHTML = x.fullsite.map(t => `<li>${esc(t)}</li>`).join("");
  $("#lnm").innerHTML = x.fullsite_not_modelled.map(t => `<li>${esc(t)}</li>`).join("");
  $("#ld").innerHTML = x.dt4417.map(t => `<li>${esc(t)}</li>`).join("");
};

SS.pages["ev-protocols"] = async el => {
  el.innerHTML = `<div class="note warn mb"><b>An API shape or a generated message is not a physical-device integration.</b> Each module below is labelled with what it actually does in this repository.</div>
    <div class="panel"><h3>Integration architecture (as built)</h3>
      <pre class="mono">smart meters ──DLMS/COSEM──▶ edge gateway ──▶ consent-tagged lake ──▶ forecaster ──▶ planner (MPC / joint LP)
   [simulated meter]          [code]             [software model]        [DT #4417 only]   [this backend]
                                                                                                  │
DISCOM / SLDC ◀──OpenADR 2.0b──▶ SuryaSetu VEN ◀────────────────────────────────────────────────┘
   [local openleadr exchange]                    ├──MQTT──▶ ESP32 relay (AC / pump)   [firmware, not bench-tested here]
ADMS / DERMS ◀──REST (DER groups)──┘             └──OCPP 1.6J──▶ EV charger            [messages generated only]
   [API shape on recorded runs]</pre></div>
    <div class="panel mt"><h3>Modules</h3><div class="scroll"><table id="protT"><tr><td>loading…</td></tr></table></div></div>`;
  const p = await get("/api/protocols");
  $("#protT").innerHTML = `<tr><th>Interface</th><th>Status</th><th>Module</th><th>Artefact</th><th>What it actually does</th></tr>` +
    p.map(x => `<tr><td>${esc(x.name)}</td><td><span class="stamp">${esc(x.status)}</span></td><td class="l mono">${esc(x.module)}</td>
      <td class="l small">${esc(x.artefact)}${x.artefact_present === false ? " <span class='bad'>(missing)</span>" : ""}</td><td class="l small">${esc(x.detail)}</td></tr>`).join("");
};
})();
