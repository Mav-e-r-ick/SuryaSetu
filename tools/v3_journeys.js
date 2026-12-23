// SuryaSetu V3: click through the six demonstration journeys against a running server (python -m suryasetu.v3).
const { chromium } = require('playwright');
const BASE = process.env.BASE || 'http://127.0.0.1:8097/';
const SHOTS = process.env.SHOTS || 'shots_v3';
require('fs').mkdirSync(SHOTS, {recursive: true});
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({viewport:{width:1360,height:900}});
  const errs = [], api = [], log = [];
  p.on('pageerror', e => errs.push(e.message)); p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  p.on('response', r => { if (r.url().includes('/api/') && r.status() >= 400) api.push(r.status() + ' ' + r.url().replace(BASE, '')); });
  const settle = async (ms = 120000) => { await p.waitForTimeout(600); await p.waitForFunction(() => !document.querySelector('section.page.on .spinner'), null, {timeout: ms}); await p.waitForTimeout(1500); };
  const go = async h => { await p.evaluate(x => { location.hash = x; }, h); await settle(); };
  const shot = n => p.screenshot({path: `${SHOTS}/${n}.png`, fullPage: true});
  const metrics = async () => (await p.locator('section.page.on .metric .v').allInnerTexts()).slice(0, 6).map(s => s.replace(/\n/g, ' ')).join(' | ');
  await p.goto(BASE); await p.waitForFunction(() => window.SS && !SS.state.booting, null, {timeout: 180000}); await settle();
  await shot('00_overview'); log.push('overview KPIs: ' + await metrics());
  // A residential: withhold EV approval and re-run
  await go('customer/home'); log.push('A base: ' + await metrics());
  await p.locator('section.page.on [data-appr]').nth(3).uncheck(); await p.click('section.page.on #fcRun'); await settle(); log.push('A re-run (one device not approved): ' + await metrics());
  log.push('A held note: ' + (await p.locator('section.page.on').getByText('not approved: kept on its habitual schedule').count())); await shot('A_residential');
  // B commercial office
  await p.click('section.page.on #fcReset'); await settle();
  await go('customer/commercial'); await p.click('section.page.on [data-case="office"]'); await settle(); log.push('B office: ' + await metrics()); await shot('B_commercial');
  await p.click('section.page.on [data-case="hospital"]'); await settle(); log.push('B hospital: ' + await metrics());
  // C industrial cement + steel, fail the mill
  await go('customer/industrial'); await p.click('section.page.on [data-case="cement"]'); await settle(); log.push('C cement: ' + await metrics()); await shot('C_industrial');
  await p.locator('section.page.on [data-fail]').first().check(); await p.click('section.page.on #fcRun'); await settle(); log.push('C cement with mill command failure: ' + await metrics());
  await p.click('section.page.on #fcReset'); await settle();
  // D DISCOM network
  await go('ops/network'); log.push('D verdict: ' + (await p.locator('section.page.on .note.bad, section.page.on .note.good').first().innerText()).slice(0, 140)); await shot('D_network');
  // E renewable
  await go('re/utilisation'); log.push('E renewable page: ' + (await p.locator('section.page.on h3').first().innerText()).slice(0, 80)); await shot('E_renewable');
  // F stress
  await go('sim/journeys'); await p.click('section.page.on #stGo'); await p.waitForFunction(() => document.querySelector('#stOut .metric'), null, {timeout: 180000}); await p.waitForTimeout(1500);
  log.push('F stress: ' + (await p.locator('#stOut .metric .v').allInnerTexts()).join(' | ').replace(/\n/g, ' '));
  log.push('F checks: ' + (await p.locator('#stOut li').allInnerTexts()).length); await shot('F_stress');
  // operating day
  await go('sim/day'); await p.click('section.page.on #dyGo'); await p.waitForFunction(() => document.querySelector('#dyOut .tl'), null, {timeout: 120000});
  await p.click('#dyAll'); await p.waitForTimeout(800); log.push('operating day: ' + (await p.locator('#dyOut .metric .v').allInnerTexts()).join(' | ')); await shot('day');
  for (const h of ['customer/library', 'impact/finance', 'ev/sources', 'ev/forecast', 'ev/integration']) { await go(h); await shot(h.replace('/', '_')); }
  // phone width: no horizontal page scroll
  await p.setViewportSize({width: 400, height: 860}); await go('customer/industrial');
  log.push('phone scrollWidth: ' + await p.evaluate(() => document.documentElement.scrollWidth));
  console.log(log.join('\n')); console.log('PAGE ERRORS', JSON.stringify(errs)); console.log('API >=400', JSON.stringify(api));
  await b.close();
})().catch(e => { console.error('FLOW FAILED', e.message); process.exit(1); });
