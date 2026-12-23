// End-to-end UI check: the three operating journeys on Tomorrow's Energy Plan and a batch run, against a running
// server (python -m suryasetu.v3). Usage: node tools/v3_final_journeys.js
const { chromium } = require('playwright');
const BASE = process.env.BASE || 'http://127.0.0.1:8097/';
const SHOTS = process.env.SHOTS || 'shots_final'; require('fs').mkdirSync(SHOTS, {recursive: true});
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({viewport: {width: 1360, height: 900}});
  const errs = [], api = [], log = [];
  p.on('pageerror', e => errs.push(e.message)); p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  p.on('response', r => { if (r.url().includes('/api/') && r.status() >= 400) api.push(r.status() + ' ' + r.url().replace(BASE, '')); });
  const on = s => `section.page.on ${s}`;
  const waitPlan = async () => { await p.waitForFunction(() => { const m = document.querySelector('section.page.on #tmMsg');
      return m && !m.querySelector('.spinner') && (document.querySelector('section.page.on #tmOut canvas') || m.textContent.trim()); }, null, {timeout: 180000}); await p.waitForTimeout(1500); };
  const glance = async () => (await p.locator(on('#tmOut .kv')).nth(2).innerText()).replace(/\n/g, ' ').slice(0, 220);
  const setRange = async (k, v) => p.locator(on(`[data-in="${k}"]`)).evaluate((el, v) => { el.value = v; el.dataset.touched = 1; el.dispatchEvent(new Event('input')); }, v);
  await p.goto(BASE + '#customer/tomorrow'); await p.waitForFunction(() => window.SS && !SS.state.booting, null, {timeout: 180000}); await waitPlan();
  // Journey 1: home, then cloud
  log.push('J1 home: ' + await glance()); await p.screenshot({path: `${SHOTS}/J1_home.png`, fullPage: true});
  await setRange('cloud_cover', 80); await p.click(on('#tmGo')); await waitPlan();
  log.push('J1 cloud 80 %: ' + await glance() + ' | revised: ' + (await p.locator(on('#tmOut .note.info')).innerText()).slice(0, 220).replace(/\n/g, ' '));
  // Journey 2: mall, then higher occupancy + less solar
  await p.click(on('[data-site="mall"]')); await waitPlan(); log.push('J2 mall: ' + await glance());
  await setRange('occupancy', 1.3); await setRange('solar_scale', 0.6); await p.click(on('#tmGo')); await waitPlan();
  log.push('J2 occupancy 1.3, solar 0.6: ' + await glance() + ' | checks: ' + (await p.locator(on('#tmOut ul.tight')).first().innerText()).replace(/\n/g, ' ').slice(0, 200));
  await p.screenshot({path: `${SHOTS}/J2_mall.png`, fullPage: true});
  // Journey 3: cement, then dispatch 18:00 + maintenance, then impossible target
  await p.click(on('[data-site="cement"]')); await waitPlan(); log.push('J3 cement: ' + await glance());
  await setRange('dispatch_to_h', 18); await p.selectOption(on('[data-in="mill_maintenance"]'), '8,12'); await p.click(on('#tmGo')); await waitPlan();
  log.push('J3 dispatch 18:00 + maintenance 08-12: ' + (await p.locator(on('#tmOut ul.tight')).first().innerText()).replace(/\n/g, ' ').slice(-160));
  await p.screenshot({path: `${SHOTS}/J3_cement.png`, fullPage: true});
  await setRange('cement_target_t', 2600); await p.click(on('#tmGo')); await waitPlan();
  log.push('J3 target 2,600 t: ' + (await p.locator(on('#tmMsg')).innerText()).slice(0, 200).replace(/\n/g, ' '));
  // Batch from the UI
  await p.evaluate(() => { location.hash = 'sim/batch'; }); await p.waitForSelector(on('#btGo'));
  await p.locator(on('[data-scn="high_target"]')).check(); await p.click(on('#btGo'));
  await p.waitForFunction(() => { const s = document.querySelector('section.page.on #btOut .bst'); return s && /COMPLETED|FAILED|PARTIALLY|CANCELLED/.test(s.textContent); }, null, {timeout: 600000});
  await p.waitForTimeout(1200);
  log.push('Batch: ' + (await p.locator(on('#btOut p.small')).first().innerText()).replace(/\n/g, ' '));
  await p.screenshot({path: `${SHOTS}/batch.png`, fullPage: true});
  await p.setViewportSize({width: 400, height: 860}); await p.evaluate(() => { location.hash = 'customer/tomorrow'; }); await p.waitForTimeout(4000);
  log.push('phone scrollWidth: ' + await p.evaluate(() => document.documentElement.scrollWidth));
  console.log(log.join('\n')); console.log('PAGE ERRORS', JSON.stringify(errs)); console.log('API >=400', JSON.stringify(api));
  await b.close();
})().catch(e => { console.error('FLOW FAILED', e.message); process.exit(1); });
