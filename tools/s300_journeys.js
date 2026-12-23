// Surya300 acceptance in the browser, against a running server (python -m suryasetu.v3 with SURYASETU_DATA_ROOT set).
// Journeys: network default and status, Explorer drill substation > feeder > bank > site > energy plan, household
// opt-out propagating to transformer, DISCOM and SLDC with one run ID, mall journey, fertiliser journey with plant
// participation, Tomorrow (replay and day-ahead scenario), all-sites search, Run Batch (stored and live + CSV),
// stakeholder accounts (computed DISCOM loss), data source and reference proof, legacy network still reachable,
// phone width. Updated 18 Dec 2026 for the product-experience redesign (see docs/redesign/TEST_REPORT.md): consumer
// participation moved to each facility's Settings tab, the plant toggle to Industry › Settings, Tomorrow became a facility
// tab, ops/sldc became sldc/system, customer/sites became ops/portfolio, and the per-page 'Effect of the last change'
// box became the persistent System Impact panel. Every assertion is kept; only selectors and routes changed. Usage: node tools/s300_journeys.js   (BASE=url SHOTS=dir)
const { chromium } = require('playwright');
const BASE = process.env.BASE || 'http://127.0.0.1:8097/';
const SHOTS = process.env.SHOTS || 'shots_s300'; require('fs').mkdirSync(SHOTS, {recursive: true});
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext({viewport: {width: 1360, height: 900}}); const p = await ctx.newPage();
  const errs = [], api = [], log = []; let fails = 0, n = 0;
  const ok = (c, m) => { log.push((c ? 'PASS ' : 'FAIL ') + m); if (!c) fails++; };
  p.on('pageerror', e => errs.push(e.message));
  p.on('console', m => { if (m.type() === 'error' && !/ERR_TUNNEL|ERR_INTERNET|ERR_NAME|tile|403|503/.test(m.text())) errs.push(m.text().slice(0, 200)); });
  p.on('response', r => { if (r.url().includes('/api/s300') && r.status() >= 400 && !r.url().includes('dayahead')) api.push(r.status() + ' ' + r.url().replace(BASE, '')); });
  const sec = h => h.replace('/', '-');
  const settle = async h => p.waitForFunction(id => { const e = document.getElementById(id); return e && e.classList.contains('on') && !e.querySelector('.spinner') && e.innerText.length > 300; }, sec(h), {timeout: 300000});
  const go = async h => { await p.evaluate(h => { location.hash = h; }, h); await p.waitForTimeout(300); await settle(h); };
  const runId = async () => (await p.locator('#ctxbar code').first().innerText()).trim();
  const text = async h => p.locator('#' + sec(h)).innerText();
  const shot = async name => p.screenshot({path: `${SHOTS}/${String(++n).padStart(2, '0')}_${name}.png`, fullPage: true});

  await p.goto(BASE + '#ops/overview'); await p.waitForFunction(() => window.SS && !SS.state.booting && SS.S3 && SS.S3.status, null, {timeout: 300000});
  await settle('ops/overview');
  ok(await p.evaluate(() => SS.state.ds) === 'surya300', 'Surya Nagar 300 is the default network');
  ok((await p.locator('#dsChip').innerText()).includes('SURYA300'), 'header shows the Surya300 data status');
  const rid0 = await runId(); ok(rid0.startsWith('S300R-'), 'overview shows a run ID ' + rid0);
  ok((await text('ops/overview')).includes('300 hypothetical sites'), 'overview describes the 300-site network');
  await shot('overview');

  // Explorer drill-down
  await go('ops/explorer');
  await p.click('rect[data-n="SS-002"]'); await p.waitForTimeout(300);
  ok((await p.locator('#xdet').innerText()).includes('FDR-003'), 'clicking SS-002 lists its feeders');
  await p.click('#xdet a[data-go="FDR-003"]'); await p.waitForTimeout(300);
  ok((await p.locator('#xdet').innerText()).includes('BANK-011'), 'feeder FDR-003 lists its transformer banks');
  await p.click('#xdet a[data-go="BANK-011"]'); await p.waitForTimeout(300);
  ok((await p.locator('#xdet').innerText()).includes('SITE-281'), 'bank BANK-011 lists its connected sites');
  await shot('explorer_bank');
  await p.click('#xdet a[data-go="SITE-281"]'); await p.waitForTimeout(300);
  await p.click('#xdet [data-open]'); await settle('customer/commercial');
  ok((await text('customer/commercial')).includes('SITE-281'), 'clicking a site opens its energy plan');

  // Household journey and propagation
  await go('customer/home');
  ok((await text('customer/home')).includes('Modelled Home 1') && (await text('customer/home')).includes('HISTORICAL REPLAY'), 'home journey loads, labelled as historical replay');
  await shot('home');
  await p.click('#ftabs [data-t="settings"]'); await settle('customer/home'); await p.uncheck('#stO'); await p.waitForFunction(r => document.querySelector('#ctxbar code') && document.querySelector('#ctxbar code').innerText !== r, rid0, {timeout: 120000});
  await settle('customer/home');
  const rid1 = await runId(); ok(rid1 !== rid0, `declining participation creates a new run (${rid0} → ${rid1})`);
  await p.waitForFunction(() => { const f = document.getElementById('fimp'); const c = document.querySelector('#ctxbar code'); return f && c && f.innerText.includes(c.innerText.trim()); }, null, {timeout: 60000}).catch(() => {});
  ok((await p.locator('#fimp').innerText()).includes('System Impact') && (await p.locator('#fimp').innerText()).includes(rid1), 'the propagation chain (System Impact) is shown on the site page with the new run');
  await shot('home_optout_propagation');
  for (const h of ['ops/transformer', 'ops/feeder', 'ops/discom', 'sldc/system', 'impact/stakeholders']){ await go(h); ok(await runId() === rid1, `${h} shows the same run ID`); }
  await go('ops/transformer'); ok((await text('ops/transformer')).includes('Transformer bank BANK-001'), 'transformer page follows the home\'s bank (BANK-001)');
  await go('customer/home'); await p.check('#stO'); await p.waitForFunction(r => document.querySelector('#ctxbar code').innerText !== r, rid1, {timeout: 120000}); await settle('customer/home');
  ok(await runId() === rid0, 'undoing the change returns to the reference run');

  // Mall
  await go('customer/commercial'); await p.selectOption('#fsel', 'SITE-281'); await settle('customer/commercial');
  ok((await text('customer/commercial')).includes('EV chargers'), 'mall journey shows its eligible job');
  await shot('mall');

  // Fertiliser
  await go('customer/industry'); await p.click('#ftabs [data-t="plant"]'); await settle('customer/industry'); await p.waitForTimeout(1500);
  const ind = await text('customer/industry');
  ok(ind.includes('1,224') && ind.includes('2,160') && ind.includes('protected'), 'fertiliser journey: production and protection shown');
  await shot('fertiliser');
  await p.click('#ftabs [data-t="settings"]'); await settle('customer/industry');
  const before = await runId(); await p.uncheck('#stP');
  await p.waitForFunction(r => document.querySelector('#ctxbar code').innerText !== r, before, {timeout: 120000}); await settle('customer/industry');
  await p.waitForFunction(() => { const f = document.getElementById('fimp'); const c = document.querySelector('#ctxbar code'); return f && c && f.innerText.includes(c.innerText.trim()); }, null, {timeout: 60000}).catch(() => {});
  ok((await p.locator('#fimp').innerText()).includes(await runId()), 'disabling plant participation recalculates the chain (System Impact shows the new run)');
  await go('ops/discom'); const dtxt = await text('ops/discom'); ok(dtxt.includes('−₹53,311'), 'DISCOM net changes without the plant (−₹53,311)');
  await go('customer/industry'); await p.check('#stP'); await p.waitForFunction(r => document.querySelector('#ctxbar code').innerText === r, before, {timeout: 120000}); await settle('customer/industry');

  // Tomorrow
  await go('customer/home'); await p.click('#ftabs [data-t="tomorrow"]'); await p.waitForSelector('#rv1', {timeout: 60000});
  ok((await text('customer/home')).includes('HISTORICAL DEMONSTRATION REPLAY'), 'Tomorrow: replay is labelled with its date');
  await p.click('[data-m="scenario"]'); await p.waitForSelector('#tgo'); await p.click('#tgo'); await p.waitForSelector('#dv1', {timeout: 120000});
  const tt = await text('customer/home');
  ok(tt.includes('DAY-AHEAD PLANNING SCENARIO') && tt.includes('Not field-validated'), 'Tomorrow: future date labelled as a scenario');
  ok(tt.includes('Inverter capacity') && tt.includes('Safety net'), 'Tomorrow: inverter, reserves and safety net shown');
  await shot('tomorrow_scenario');

  // All sites
  await go('ops/portfolio'); await p.fill('#ps', 'BANK-024');
  ok((await p.locator('#pn').innerText()).startsWith('1 of 300'), 'all-sites search finds the plant by its bank');
  await p.fill('#ps', ''); await p.selectOption('#pc', 'Office'); ok((await p.locator('#pn').innerText()).startsWith('9 of 300'), 'all-sites filter: 9 offices');
  await shot('all_sites');

  // Batch
  await go('batch/run');
  ok((await text('batch/run')).includes('STORED RESULT'), 'stored comparisons are labelled as stored');
  await p.click('#bgo'); await p.waitForFunction(() => /completed/.test((document.querySelector('#bview') || {}).innerText || ''), null, {timeout: 240000});
  ok((await p.locator('#bview').innerText()).includes('LIVE EXECUTION'), 'a live batch runs and reports');
  ok(await p.locator('#bview a[href$="report.csv"]').count() === 1, 'batch report download link present');
  await shot('batch');

  // Stakeholders and evidence
  await go('impact/stakeholders'); const st = await text('impact/stakeholders');
  ok(st.includes('−₹45,711') && st.includes('₹6,60,979'), 'stakeholder accounts show the computed DISCOM loss and break-even');
  await shot('stakeholders');
  await go('ev/data'); ok((await text('ev/data')).includes('identical'), 'data page: engine reproduces the stored run');
  await shot('data_source');
  for (const h of ['sldc/system', 'sim/scenario', 'plan/jobs', 'impact/summary', 're/solar', 'ev/forecast', 'ev/run', 'ev/limits']){ await go(h); ok(true, h + ' renders'); }

  // Legacy network still reachable
  const leg = await p.evaluate(() => [...document.querySelectorAll('#dsSel option')].map(o => o.value).filter(v => v !== 'surya300')[0]);
  if (leg && leg !== 'Facility models only'){ await go('ops/overview'); await p.selectOption('#dsSel', leg);
    await p.waitForFunction(() => { const e = document.getElementById('ops-overview'); return e && e.innerText.length > 20 && !e.innerText.includes('Surya Nagar 300'); }, null, {timeout: 60000});
    ok(true, 'switching the network selector opens the earlier network (' + leg + '); its full journey is tools/v32_journeys.js');
    ok((await p.evaluate(() => SS.NAV.ops.map(x => x[0]).join(','))) === 'overview,explorer,transformer,feeder,discom,sldc' && (await p.evaluate(() => SS.NAV.customer.some(x => x[0] === 'app'))), 'legacy navigation restored (household app etc.)');
    await p.selectOption('#dsSel', 'surya300'); await settle('ops/overview'); ok((await text('ops/overview')).includes('Surya Nagar 300'), 'switching back to Surya Nagar 300'); }
  else ok(true, 'legacy network data not downloaded on this machine: selector offers Surya300 only');

  // phone width
  await p.setViewportSize({width: 390, height: 844}); await go('customer/home');
  ok(await p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 2), 'phone width: no horizontal page scroll');
  await shot('phone_home');

  ok(errs.length === 0, 'no page errors: ' + errs.slice(0, 3).join(' | '));
  ok(api.length === 0, 'no failing Surya300 API calls: ' + api.slice(0, 3).join(' | '));
  console.log(log.join('\n')); console.log(`\n${log.length - fails} passed, ${fails} failed`);
  await b.close(); process.exit(fails ? 1 : 0);
})();
