// Product-experience redesign acceptance in the browser (Surya Nagar 300), against a running server
// (python -m suryasetu.v3 with SURYASETU_DATA_ROOT set). Covers: landing page and its three portals, the four facility
// workspaces and every tab, the Energy Assistant, approve / modify / reject with new run IDs seen in DISCOM and SLDC,
// the System Impact panel, DISCOM flexibility and demand, SLDC system / supply (assumption edit) / flex / compare,
// the Integration Centre statuses, the 12-step guided demonstration with reset, legacy network selector, and
// desktop + tablet widths with no horizontal scroll.   Usage: node tools/redesign_journeys.js  (BASE=url SHOTS=dir)
const { chromium } = require('playwright');
const BASE = process.env.BASE || 'http://127.0.0.1:8097/';
const SHOTS = process.env.SHOTS || 'shots_redesign'; require('fs').mkdirSync(SHOTS, {recursive: true});
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext({viewport: {width: 1440, height: 900}}); const p = await ctx.newPage();
  const errs = [], api = [], log = []; let fails = 0;
  const ok = (c, m) => { log.push((c ? 'PASS ' : 'FAIL ') + m); if (!c) fails++; };
  p.on('pageerror', e => errs.push(e.message));
  p.on('console', m => { if (m.type() === 'error' && !/ERR_TUNNEL|ERR_INTERNET|ERR_NAME|tile|403|503/.test(m.text())) errs.push(m.text().slice(0, 200)); });
  p.on('response', r => { if (r.url().includes('/api/s300') && r.status() >= 400 && !r.url().includes('dayahead')) api.push(r.status() + ' ' + r.url().replace(BASE, '')); });
  const sec = h => h.replace('/', '-');
  const settle = async h => p.waitForFunction(id => { const e = document.getElementById(id); return e && e.classList.contains('on') && !e.querySelector('.spinner') && e.innerText.length > 300; }, sec(h), {timeout: 300000});
  const go = async h => { await p.evaluate(h => { location.hash = h; }, h); await p.waitForTimeout(300); await settle(h); };
  const runId = async () => (await p.locator('#ctxbar code').first().innerText()).trim();
  const text = async h => p.locator('#' + sec(h)).innerText();
  const shot = async name => p.screenshot({path: `${SHOTS}/${name}.png`, fullPage: true});
  const noHScroll = async () => p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 2);
  const waitRun = async prev => p.waitForFunction(r => { const c = document.querySelector('#ctxbar code'); return c && c.innerText.trim() !== r; }, prev, {timeout: 120000});

  await p.goto(BASE); await p.waitForFunction(() => window.SS && !SS.state.booting && SS.S3 && SS.S3.status, null, {timeout: 300000});
  await p.evaluate(() => fetch('/api/s300/demo/reset', {method: 'POST'})); await p.evaluate(() => { localStorage.clear(); location.hash = ''; location.reload(); });
  await p.waitForFunction(() => window.SS && !SS.state.booting && SS.S3 && SS.S3.status, null, {timeout: 300000});

  // 1 landing
  await settle('start/welcome');
  ok(await p.evaluate(() => location.hash) === '#start/welcome', 'Surya Nagar 300 opens on the landing page');
  const L = await text('start/welcome');
  ok(L.includes('SURYASETU') && L.includes('Distributed Energy Intelligence and Flexibility Orchestration') && L.includes('Connect consumer energy decisions with distribution networks and grid operations'), 'landing: product name, descriptor and proposition');
  ok(['Consumer Portal', 'DISCOM Operations', 'SLDC System View'].every(t => L.includes(t)), 'landing: three portal entry points');
  ok(L.includes('S300R-reference') && L.includes('300') && /−₹45,711/.test(L), 'landing: live platform facts from the active run (run ID, sites, computed DISCOM loss)');
  ok(L.includes('Start the guided demonstration'), 'landing: guided demonstration action');
  await shot('01_landing');

  // 2 four facility workspaces, every tab
  const facs = {home: ['Modelled Home 1', 'EV charger'], industry: ['Modelled Fertiliser 300', 'Packing'], commercial: ['Mall', 'EV chargers'], office: ['Office', 'Water treatment']};
  for (const [f, [nm, job]] of Object.entries(facs)){
    await go('customer/' + f); const t = await text('customer/' + f);
    ok(t.includes(nm) && t.includes(job), `${f}: workspace shows its own account and flexible job`);
    ok((await p.locator('#fasst').innerText()).includes('Energy Assistant') && (await p.locator('#fimp').innerText()).includes('System Impact'), `${f}: Energy Assistant and System Impact panels present`);
    await shot(`02_${f}_overview`);
    const tabs = await p.$$eval('#ftabs button', bs => bs.map(x => x.dataset.t));
    for (const tb of tabs){ await p.click(`#ftabs [data-t="${tb}"]`); await settle('customer/' + f);
      await p.waitForFunction(() => { const m = document.getElementById('fmain'); return m && !m.querySelector('.spinner') && m.innerText.length > 40; }, null, {timeout: 120000});
      ok(true, `${f}: tab ${tb} renders`);
      if (tb === 'equipment') await shot(`03_${f}_equipment`);
      if (tb === 'recs') await shot(`04_${f}_recommendations`); }
    await p.click('#ftabs [data-t="overview"]'); await settle('customer/' + f);
  }
  await go('customer/office'); await p.click('#ftabs [data-t="history"]'); await settle('customer/office'); await p.waitForSelector('#hi2');
  ok((await text('customer/office')).includes('Working week'), 'office: working-week weekday vs weekend profile (distinct from the mall)');
  await go('customer/industry'); await p.click('#ftabs [data-t="equipment"]'); await settle('customer/industry');
  const ie = await text('customer/industry');
  ok(/ammonia process/i.test(ie) && /protected/i.test(ie) && /flexible job/i.test(ie), 'industry: process areas with protected loads, only packing flexible');

  // 3 assistant
  await go('customer/home'); await p.click('#ftabs [data-t="overview"]'); await settle('customer/home');
  const a0 = await p.locator('#fasst').innerText();
  ok(a0.includes('No language model is connected') && a0.includes('12:00'), 'assistant: deterministic, proposes the computed window');
  await p.click('#fasst [data-q="why"]'); await p.waitForFunction(() => document.querySelectorAll('#fasst .msg.a').length >= 2, null, {timeout: 30000});
  await p.fill('#askT', 'what is the network impact?'); await p.click('#askB');
  await p.waitForFunction(() => document.querySelectorAll('#fasst .msg.a').length >= 3, null, {timeout: 30000});
  ok((await p.locator('#fasst .msg.a').last().innerText()).includes('BANK-001'), 'assistant: free-text network question answered from the impact data');
  await shot('05_assistant');

  // 4 approval lifecycle
  await p.click('#ftabs [data-t="recs"]'); await settle('customer/home');
  ok((await text('customer/home')).includes('Awaiting approval'), 'recommendation starts Awaiting approval');
  const r0 = await runId(); await p.click('#raA'); await waitRun(r0); await settle('customer/home');
  const r1 = await runId(); ok(r1 !== r0 && r1.startsWith('S300R-'), `approval executes a new run (${r0} → ${r1})`);
  ok((await text('customer/home')).includes('Approved in demonstration') && (await text('customer/home')).includes('Scheduled in simulation'), 'status Approved in demonstration; Scheduled in simulation');
  ok((await text('customer/home')).includes('Physical delivery not connected') && (await text('customer/home')).includes('Verified physical delivery unavailable'), 'delivery is never shown as physical or verified');
  await p.waitForFunction(r => (document.getElementById('fimp') || {}).innerText.includes(r), r1, {timeout: 60000}).catch(() => {});
  ok((await p.locator('#fimp').innerText()).includes(r1), 'System Impact panel shows the new run');
  await shot('06_home_approved');
  for (const h of ['ops/transformer', 'ops/flex', 'ops/discom', 'sldc/system', 'sldc/compare']){ await go(h); ok(await runId() === r1, `${h} shows the same new run ${r1}`); }
  await go('ops/flex'); ok((await text('ops/flex')).includes('SITE-001'), 'DISCOM flexibility lists the consumer decision');
  await go('customer/home'); await p.click('#ftabs [data-t="recs"]'); await settle('customer/home');
  await p.selectOption('#raH', '2'); await p.click('#raM'); await waitRun(r1); await settle('customer/home');
  const r2 = await runId(); ok(r2 !== r1 && (await text('customer/home')).includes('Modified'), 'modify executes another new run and shows Modified');
  await p.click('#raR'); await waitRun(r2); await settle('customer/home');
  const r3 = await runId(); ok(r3 !== r2 && (await text('customer/home')).includes('Rejected'), 'reject executes another new run and shows Rejected');
  await p.click('#raU'); await waitRun(r3); await settle('customer/home');
  ok(await runId() === 'S300R-reference', 'undo returns to the reference run');
  // infeasible options are visible and not selectable
  await go('customer/commercial'); await p.selectOption('#fsel', 'SITE-281'); await settle('customer/commercial'); await p.click('#ftabs [data-t="recs"]'); await settle('customer/commercial');
  ok(await p.locator('#raH option[disabled]').count() > 0 && (await p.locator('#raH').innerText()).includes('infeasible'), 'infeasible start times (mall closed) are marked and cannot be chosen');

  // 5 DISCOM
  await go('ops/overview'); await shot('07_discom_overview');
  await go('ops/flex'); const fx = await text('ops/flex'); ok(['Available', 'Recommended', 'Scheduled in simulation', 'Simulated shifted', 'Verified physical delivery'].every(x => fx.includes(x)), 'DISCOM flexibility stages'); await shot('08_discom_flex');
  await go('ops/demand'); ok((await text('ops/demand')).includes('not SLDC generation dispatch'), 'DISCOM demand & procurement distinguished from SLDC dispatch'); await shot('09_discom_demand');
  await go('ops/discom'); ok(/−₹45,711/.test(await text('ops/discom')), 'DISCOM financial performance keeps the negative base case'); await shot('10_discom_finance');
  await go('ops/explorer'); await shot('11_discom_explorer');

  // 6 SLDC
  await go('sldc/system'); const sy = await text('sldc/system');
  ok(sy.includes('No household, appliance or transformer-bank data') && !/SITE-\d{3}/.test(sy) && !/BANK-\d{3}/.test(sy), 'SLDC: aggregate only, no site or bank identifiers');
  await shot('12_sldc_system');
  await go('sldc/supply'); const s1 = await text('sldc/supply'); ok(s1.includes('ASSUMED') && s1.includes('Scenario, not dispatch'), 'SLDC supply mix labelled as an assumed scenario');
  const th0 = await p.locator('#sldc-supply .kv').filter({hasText: 'Thermal energy'}).innerText();
  await p.fill('[data-sa="utility_solar_mwp"]', '30'); await p.click('#saGo'); await p.waitForTimeout(500); await settle('sldc/supply');
  const th1 = await p.locator('#sldc-supply .kv').filter({hasText: 'Thermal energy'}).innerText();
  ok(th0 !== th1 && (await text('sldc/supply')).includes('changed'), 'SLDC supply assumption edit recalculates');
  await shot('13_sldc_supply'); await p.click('#saRe'); await settle('sldc/supply');
  await go('sldc/flex'); await shot('14_sldc_flex');
  await go('sldc/compare'); const cp = await text('sldc/compare'); ok(['Unmanaged baseline', 'Plant opted out', 'Low solar stress', 'Active run'].every(x => cp.includes(x)), 'SLDC scenario comparison'); await shot('15_sldc_compare');

  // 7 integration centre
  await go('integ/centre'); const ic = await text('integ/centre');
  ok(['SANDBOX ROUND TRIP', 'MOCK', 'DESIGN ONLY', 'CONNECTED · LOCAL DATASET'].every(x => ic.includes(x)) && !/\bLIVE\b/.test(ic), 'Integration Centre: honest statuses, nothing claimed live');
  ok(['DLMS', 'OCPP', 'OpenADR', 'BACnet', 'Modbus', 'OPC UA', 'SLDC'].every(x => ic.includes(x)), 'Integration Centre covers meter, EV, DR, BMS, plant, DISCOM and SLDC interfaces');
  await shot('16_integration_centre');

  // 8 guided demo with reset
  await go('start/welcome'); await p.click('#lgTour'); await p.waitForSelector('#tourBox');
  ok((await p.locator('#tourBox').innerText()).includes('stored-equivalent'), 'tour identifies stored-equivalent results');
  let steps = 1;
  for (let i = 1; i < 12; i++){
    if (await p.locator('#tAct').count()){ const pr = await runId(); await p.click('#tAct'); await waitRun(pr); await p.waitForTimeout(800);
      ok((await p.locator('#tourBox').innerText()).includes('new run generated in this session'), 'tour: approving in the demo creates and labels a new run'); }
    await p.click('#tNext'); await p.waitForTimeout(1200); steps++;
    const area = await p.evaluate(() => SS.state.area + '/' + SS.state.page); await settle(area);
    if (i === 7) await shot('17_tour_discom'); }
  ok(steps === 12 && /step 12 of 12/i.test(await p.locator('#tourBox').innerText()) && await p.evaluate(() => SS.state.area) === 'integ', 'tour: all 12 steps reached, ending at the Integration Centre');
  const pre = await runId(); await p.click('#tReset'); await p.waitForFunction(() => document.querySelector('#ctxbar code').innerText.trim() === 'S300R-reference', null, {timeout: 120000});
  ok(pre !== 'S300R-reference' && /step 1 of 12/i.test(await p.locator('#tourBox').innerText()), 'tour reset returns to the reference run and step 1');
  await p.click('#tClose');

  // 9 legacy selector, tablet width
  const leg = await p.evaluate(() => [...document.querySelectorAll('#dsSel option')].map(o => o.value).filter(v => v !== 'surya300')[0]);
  if (leg){ await p.selectOption('#dsSel', leg); await p.waitForTimeout(3000);
    ok(await p.locator('[data-area="sldc"]').isHidden() && (await p.locator('[data-area="customer"]').innerText()) === 'Customer & Plan', 'legacy network: new portal buttons hidden and legacy labels restored');
    await p.selectOption('#dsSel', 'surya300'); await p.waitForTimeout(3000); }
  await p.setViewportSize({width: 820, height: 1180});
  for (const h of ['start/welcome', 'customer/home', 'customer/industry', 'ops/flex', 'sldc/system', 'sldc/supply', 'integ/centre']){ await go(h); await p.waitForTimeout(400); ok(await noHScroll(), `tablet 820 px: ${h} has no horizontal page scroll`); }
  await go('customer/home'); await shot('18_tablet_home');

  await p.evaluate(() => fetch('/api/s300/demo/reset', {method: 'POST'}));
  ok(errs.length === 0, 'no page errors: ' + errs.slice(0, 3).join(' | '));
  ok(api.length === 0, 'no failing Surya300 API calls: ' + api.slice(0, 3).join(' | '));
  console.log(log.join('\n')); console.log(`\n${log.length - fails} passed, ${fails} failed`);
  await b.close(); process.exit(fails ? 1 : 0);
})();
