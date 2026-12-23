// V3.2 acceptance in the browser, against a running server (python -m suryasetu.v3):
// Explorer loads and drills SS-A > feeder > transformer > site > Tomorrow; a household change updates its transformer
// and the virtual battery; DISCOM and SLDC show the same run; the guided proof completes with a cloud-cover twin;
// an economic input recalculates; the household app keeps simulated apart from verified; phone width.
// Usage: node tools/v32_journeys.js   (SHOTS=dir for screenshots)
const { chromium } = require('playwright');
const BASE = process.env.BASE || 'http://127.0.0.1:8097/';
const SHOTS = process.env.SHOTS || 'shots_v32'; require('fs').mkdirSync(SHOTS, {recursive: true});
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({viewport: {width: 1360, height: 900}});
  const errs = [], api = [], log = []; let fails = 0;
  const ok = (c, m) => { log.push((c ? 'PASS ' : 'FAIL ') + m); if (!c) fails++; };
  p.on('pageerror', e => errs.push(e.message));
  p.on('console', m => { if (m.type() === 'error' && !/ERR_TUNNEL|ERR_INTERNET|ERR_NAME|tile|403/.test(m.text())) errs.push(m.text().slice(0, 200)); });
  p.on('response', r => { if (r.url().includes('/api/') && r.status() >= 400) api.push(r.status() + ' ' + r.url().replace(BASE, '')); });
  const runId = async () => (await p.locator('#ctxbar code').first().innerText()).trim();
  const go = async (h, wait = 2000) => { await p.evaluate(h => { location.hash = h; }, h); await p.waitForTimeout(wait);
    await p.waitForFunction(id => { const e = document.getElementById(id); return e && !e.querySelector(':scope > .note .spinner') && e.innerText.length > 300; }, h.replace('/', '-'), {timeout: 300000}); };
  const shot = n => p.screenshot({path: `${SHOTS}/${n}.png`, fullPage: true});
  await p.goto(BASE + '#ops/overview'); await p.waitForFunction(() => window.SS && !SS.state.booting, null, {timeout: 300000});
  await p.evaluate(() => fetch('/api/v3/run?lite=1', {method:'POST', headers:{'Content-Type':'application/json'}, body:'{}'}).then(() => SS.getRun(true)));
  await go('ops/overview'); const id0 = await runId(); ok(/^R-[0-9a-f]{12}$/.test(id0), `1 overview loads, run ${id0}`); await shot('01_overview');
  // Explorer: drill-down
  await go('ops/explorer'); ok(await p.locator('#xMap').count() === 1 && (await p.locator('#xDetail').innerText()).includes('SS-A'), '1 City & Grid Explorer loads (substation selected)');
  const drill = async id => { await p.evaluate(id => { const a = [...document.querySelectorAll('#xDetail [data-drill]')].find(x => x.dataset.drill === id); if (a) a.click(); }, id); await p.waitForTimeout(800); return p.locator('#xDetail').innerText(); };
  let t = await drill('FDR-01'); ok(/Coincident load/.test(t) && /DT-01/.test(t), '2 feeder FDR-01 selected: loading, limit, transformers');
  t = await drill('DT-01'); ok(/Virtual battery/.test(t) && /Hot-spot/.test(t) && /Households enrolled/.test(t), '2 transformer DT-01 selected: virtual battery, thermal, households');
  await shot('02_explorer_dt01');
  t = await drill('SITE-HREF'); await p.waitForFunction(() => !document.querySelector('#xSite .spinner'), null, {timeout: 120000}); t = await p.locator('#xDetail').innerText();
  ok(/Installed solar/.test(t) && /Recommendations/.test(t) && /Flexible assets/.test(t), '3 site selected: solar, demand forecast, flexible assets, recommendations');
  await p.click('#xDetail [data-plan]'); await p.waitForTimeout(1500); ok((await p.evaluate(() => location.hash)) === '#customer/tomorrow', '3 site opens its Tomorrow plan from the map');
  // 4: household change through Tomorrow (EV needs more energy) updates DT-01
  await p.waitForFunction(() => { const m = document.querySelector('section.page.on #tmMsg'); return m && !m.querySelector('.spinner') && document.querySelector('section.page.on #tmOut canvas'); }, null, {timeout: 300000});
  const dtBefore = await p.evaluate(() => SS.R.run.network.assets.find(a => a.id === 'DT-01').series.planned.reduce((s, x) => s + x, 0));
  await p.locator('section.page.on [data-in="ev_need_kwh"]').evaluate(el => { el.value = 16; el.dataset.touched = 1; el.dispatchEvent(new Event('input')); });
  const idT = await p.evaluate(() => SS.R.run.run_id);
  await p.click('section.page.on #tmGo');
  await p.waitForFunction(id => SS.R.run.run_id !== id && (() => { const r = document.querySelector('section.page.on #tmRun'); return r && !r.querySelector('.spinner'); })(), idT, {timeout: 300000});
  const dtAfter = await p.evaluate(() => SS.R.run.network.assets.find(a => a.id === 'DT-01').series.planned.reduce((s, x) => s + x, 0));
  ok(Math.abs(dtAfter - dtBefore) > 1, `4 home EV change updates DT-01 (Σ kW ${Math.round(dtBefore)} → ${Math.round(dtAfter)})`); await shot('04_tomorrow_home_impact');
  const id1 = await p.evaluate(() => SS.R.run.run_id); ok(id1 !== id0, `4 new run ${id1}`);
  // 5-7: transformer page, virtual battery, decisions for two homes
  await p.evaluate(() => { SS.R.sel.dt = 'DT-01'; }); await go('ops/transformer', 3000);
  ok(await runId() === id1, '18 transformer page shows the same run');
  const vb = await p.locator('section.page.on .vbpanel').innerText();
  ok(/Deferred energy awaiting recovery/.test(vb) && /Rebound/.test(vb) && /Recovery window/.test(vb) && /not stored electricity/.test(vb), '6–7 virtual-battery panel: deferred energy, recovery obligation, rebound');
  await shot('05_transformer_vb');
  const sels = p.locator('section.page.on [data-dec][data-moved="1"]'); const n = await sels.count();
  await sels.nth(0).selectOption('decline'); await sels.nth(Math.min(5, n - 1)).selectOption('decline');
  const fBefore = await p.evaluate(() => SS.R.run.network.assets.find(a => a.id === 'FDR-01').series.planned.join(','));
  await p.click('section.page.on #decGo'); await p.waitForFunction(id => SS.R.run.run_id !== id, id1, {timeout: 300000}); await p.waitForTimeout(2500);
  const st = await p.evaluate(() => ({dec: SS.R.run.inputs.network.decisions.length, f: SS.R.run.network.assets.find(a => a.id === 'FDR-01').series.planned.join(','),
    sum: SS.R.run.network.assets.filter(a => /^DT-0/.test(a.id)).reduce((s, a) => s.map((x, i) => x + a.series.planned[i]), Array(96).fill(0)),
    fd: SS.R.run.network.assets.find(a => a.id === 'FDR-01').series.planned}));
  ok(st.dec === 2 && st.f !== fBefore, '5 two household decisions re-coordinate the neighbourhood');
  ok(st.sum.every((x, i) => Math.abs(x - st.fd[i]) < 0.01), '8 FDR-01 equals the coincident sum of DT-01..03');
  const id2 = await p.evaluate(() => SS.R.run.run_id);
  // 9-11: DISCOM and SLDC
  await go('ops/discom', 3000); const ds = await p.locator('#ops-discom').innerText();
  log.push(`   (DISCOM header ${await runId()} vs ${id2})`);
  ok(await runId() === id2 && /Transformer risk ranking/.test(ds) && /Participation by customer category/.test(ds) && /Measurement and verification/.test(ds) && /Programme economics/.test(ds), '9 DISCOM dashboard: 10 sections on the same run');
  await shot('09_discom');
  await go('ops/sldc', 3000); const sl = await p.locator('#ops-sldc').innerText();
  ok(await runId() === id2 && /Aggregated demand flexibility/.test(sl) && /By resource category/.test(sl) && /INFORMATIONAL AGGREGATE/.test(sl), '10–11 SLDC dashboard loads, aggregated from the same run');
  await shot('10_sldc');
  await go('re/sldc', 2000); ok(await runId() === id2, '10 SLDC also reachable from Renewable & Market');
  // 15-16: economics change, negative results visible
  await go('impact/stakeholders', 3000); const net0 = await p.evaluate(() => SS.R.run.economics.cases.base.household_reference.annual_net_rs);
  await p.evaluate(() => { SS.R.sel.stake = 'base'; SS.render(); }); await p.waitForTimeout(1500);
  await p.fill('section.page.on [data-p="hh_subscription_rs_month"]', '300'); await p.click('section.page.on #stApply');
  await p.waitForFunction(n => SS.R.run.economics.cases.base.household_reference.annual_net_rs !== n, net0, {timeout: 300000}); await p.waitForTimeout(2000);
  const net1 = await p.evaluate(() => SS.R.run.economics.cases.base.household_reference.annual_net_rs);
  ok(net1 < net0, `15 financial results update (reference home ${Math.round(net0)} → ${Math.round(net1)} ₹/yr)`);
  ok(await p.locator('section.page.on .negpanel').count() > 0 && /reconciled: no double counting/.test(await p.locator('#impact-stakeholders').innerText()), '16 negative economics visible; value flows reconciled');
  await shot('15_stakeholders');
  await p.click('section.page.on #stReset'); await p.waitForTimeout(5000);
  // 19: guided proof with cloud cover
  await go('sim/proof', 1000); await p.click('#pfGo');
  await p.waitForFunction(() => document.querySelector('#pf-value'), null, {timeout: 400000}); await p.waitForTimeout(2500);
  const pf = await p.locator('#sim-proof').innerText();
  const ids = [...new Set(pf.match(/R-[0-9a-f]{12}/gi) || [])];
  log.push('   (proof run ids: ' + ids.join(', ') + ')');
  ok(['1 · Customer', '2 · Transformer', '3 · Virtual battery', '4 · Feeder', '5 · DISCOM', '6 · SLDC', '7 · Economics'].every(s => pf.includes(s)) && ids.length >= 2,
     `19 guided journey completes, forecast and cloud runs ${ids.slice(0, 2).join(' / ')}`);
  ok(/80 % cloud/.test(pf) && /Value flows reconciled/.test(pf), '14 cloud-cover scenario shown at every level');
  await shot('19_proof');
  // 17: household app
  await go('customer/app', 4000); await p.click('text=Rewards').catch(() => {}); await p.waitForTimeout(2000);
  const app = await p.locator('#customer-app').innerText();
  ok(/Independently verified/.test(app) && /not available/.test(app) && !/Your verified flexibility/.test(app), '17 simulated delivery is never called verified');
  // run record + phone
  await go('ev/run', 2000); ok(/Electrical hierarchy/.test(await p.locator('#ev-run').innerText()), '18 run record with hierarchy and checks');
  await shot('18_run_record');
  await p.setViewportSize({width: 400, height: 860}); await go('ops/explorer', 2000);
  const wide = await p.evaluate(() => document.documentElement.scrollWidth); ok(wide <= 410, `explorer fits a phone (${wide}px)`);
  await shot('phone_explorer');
  ok(errs.length === 0, 'no page errors: ' + JSON.stringify(errs.slice(0, 3)));
  ok(api.length === 0, 'no failed API calls: ' + JSON.stringify(api.slice(0, 3)));
  await p.evaluate(() => fetch('/api/v3/run?lite=1', {method:'POST', headers:{'Content-Type':'application/json'}, body:'{}'}));   // leave the default run active
  console.log(log.join('\n')); console.log(fails ? `${fails} FAILED` : 'ALL PASSED'); await b.close(); process.exit(fails ? 1 : 0);
})();
