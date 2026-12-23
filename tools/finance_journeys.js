// Financial engine acceptance in the browser (Surya Nagar 300): the six Economics workspaces, zero-incentive default,
// scenarios A–D with their status labels, contract and custom-tariff inputs, break-even and sensitivity, transfer
// elimination checks, assumptions editing, participation grid, and the new default shown on the DISCOM financial page,
// the landing page and the Live Simulation.   Usage: node tools/finance_journeys.js   (BASE=url SHOTS=dir)
const { chromium } = require('playwright');
const BASE = process.env.BASE || 'http://127.0.0.1:8097/';
const SHOTS = process.env.SHOTS || 'shots_finance'; require('fs').mkdirSync(SHOTS, {recursive: true});
(async () => {
  const b = await chromium.launch(); const p = await (await b.newContext({viewport: {width: 1440, height: 900}})).newPage();
  const errs = [], api = [], log = []; let fails = 0;
  const ok = (c, m) => { log.push((c ? 'PASS ' : 'FAIL ') + m); if (!c) fails++; };
  p.on('pageerror', e => errs.push(e.message));
  p.on('console', m => { if (m.type() === 'error' && !/ERR_TUNNEL|ERR_INTERNET|ERR_NAME|tile|403|503/.test(m.text())) errs.push(m.text().slice(0, 200)); });
  p.on('response', r => { if (r.url().includes('/api/s300') && r.status() >= 400 && !r.url().includes('probe=1') && !r.url().includes('dayahead')) api.push(r.status() + ' ' + r.url().replace(BASE, '')); });
  const sec = h => h.replace('/', '-');
  const settle = async h => p.waitForFunction(id => { const e = document.getElementById(id); return e && e.classList.contains('on') && !e.querySelector('.spinner') && e.innerText.length > 300; }, sec(h), {timeout: 300000});
  const go = async h => { await p.evaluate(h => { location.hash = h; }, h); await p.waitForTimeout(300); await settle(h); };
  const text = async h => p.locator('#' + sec(h)).innerText();
  const shot = async n => { await p.evaluate(() => window.scrollTo(0, 0)); await p.waitForTimeout(200); return p.screenshot({path: `${SHOTS}/${n}.png`, fullPage: true}); };
  const noHScroll = async () => p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 2);
  const click = async (sel, h) => { await p.click(sel); await p.waitForTimeout(300); await settle(h); };

  await p.goto(BASE); await p.waitForFunction(() => window.SS && !SS.state.booting && SS.S3 && SS.S3.status, null, {timeout: 300000});
  await p.evaluate(() => fetch('/api/s300/demo/reset', {method: 'POST'})); await p.evaluate(() => { localStorage.clear(); location.hash = '#start/welcome'; location.reload(); });
  await p.waitForFunction(() => window.SS && !SS.state.booting && SS.S3 && SS.S3.status, null, {timeout: 300000}); await settle('start/welcome');
  await p.waitForFunction(() => document.querySelector('.finline'), null, {timeout: 60000});
  ok(/−₹23,656/.test(await p.locator('.finline').innerText()), 'landing: financial engine default (₹0 incentive) shown beside the package figure');

  await p.click('[data-area="econ"]'); await settle('econ/overview');
  let t = await text('econ/overview');
  ok(/Consumer incentive: ₹0\.00\/kWh \(default\)/.test(t), 'overview: default consumer incentive visibly ₹0');
  ok(/−₹23,656/.test(t) && /−₹45,711/.test(t) && t.includes('SUPERSEDED'), 'overview: new DISCOM default and the superseded package figure side by side');
  ok(/consolidated \(transfers eliminated\)/i.test(t) && t.includes('CONDITIONAL'), 'overview: consolidated value and conditional annualisation');
  await p.waitForFunction(() => document.querySelectorAll('#qa li b').length === 7, null, {timeout: 120000});
  t = await text('econ/overview');
  ok(['Why was the original DISCOM model negative?', 'What changes when incentives become zero?', 'Which customer should SuryaSetu sell to first?', 'What evidence is required'].every(x => t.includes(x)), 'overview: the seven questions are answered from the run');
  ok(!(await p.locator('#econ-overview tr.hl').evaluate(e => getComputedStyle(e).backgroundColor)).includes('232, 244'), 'overview: selected scenario is not highlighted green');
  await shot('01_overview');

  await go('econ/consumer'); t = await text('econ/consumer');
  ok(/bill before/i.test(t) && /subscription/i.test(t) && t.includes('Model 1'), 'consumer: bills, savings by source, subscription and Model 1');
  await p.fill('#ciP', '20000'); await click('#ciGo', 'econ/consumer'); ok((await text('econ/consumer')).includes('36,425'), 'consumer: Model 1 premium input recalculates (mall subscription ₹16,425 + premium ₹20,000)');
  await shot('02_consumer');

  await go('econ/discom'); t = await text('econ/discom');
  ok(/−₹23,656/.test(t) && t.includes('NOT SUPPORTED') && t.includes('TRANSFER') && t.includes('REAL'), 'DISCOM A: ledger with evidence class and transfer/real type');
  ok(t.includes('Minimum purchase spread') && t.includes('Maximum affordable licence'), 'DISCOM: break-even analysis');
  await shot('03_discom_A');
  await click('[data-fs="B"]', 'econ/discom'); t = await text('econ/discom');
  ok(t.includes('CONDITIONAL TARIFF SENSITIVITY') && /₹1,42,817/.test(t), 'DISCOM B: flat tariff labelled conditional, engine value');
  await click('[data-fs="C"]', 'econ/discom'); t = await text('econ/discom');
  ok(t.includes('PROPOSED — not an existing tariff or regulation') && /₹75,158/.test(t), 'DISCOM C: contracted flexibility, proposed');
  await p.fill('#cKw', '400'); await p.fill('#cAv', '100'); await click('#cGo', 'econ/discom');
  ok(/Paid \/ shortfall/.test(await text('econ/discom')) && !/shortfall\s*0 kWh/.test(await text('econ/discom')), 'DISCOM C: larger contract creates a shortfall penalty');
  await shot('04_discom_C');
  await click('#cRe', 'econ/discom');
  await click('[data-fs="D"]', 'econ/discom'); ok((await text('econ/discom')).includes('Custom tariff'), 'DISCOM D: custom tariff editor');
  const before = await p.locator('.bigres').innerText();
  await p.fill('[data-pb="3"]', '10'); await click('#tGo', 'econ/discom');
  ok((await p.locator('.bigres').innerText()) !== before, 'DISCOM D: changing the evening purchase cost recalculates');
  await shot('05_discom_D'); await click('#tRe', 'econ/discom');
  await click('[data-fs="A"]', 'econ/discom');
  await p.selectOption('#swK', 'delivery_scale'); await settle('econ/discom'); await p.waitForTimeout(500);
  ok((await text('econ/discom')).includes('Delivered flexibility'), 'DISCOM: sensitivity selector re-evaluates');
  await p.selectOption('#fdc', 'none'); await settle('econ/discom'); ok((await text('econ/discom')).includes('Demand charges'), 'DISCOM: demand-charge treatment switch'); await p.selectOption('#fdc', 'package'); await settle('econ/discom');

  await go('econ/aggregator'); t = await text('econ/aggregator'); ok(t.includes('Model 3') && t.includes('Customer payments') && t.includes('Capital requirement'), 'aggregator: Model 3 revenue, payments, capital, return'); await shot('06_aggregator');
  await go('econ/system'); t = await text('econ/system');
  ok(t.includes('transfers cancel ✓') && t.includes('procurement counted once ✓') && t.includes('unsupported benefits zero ✓'), 'system: accounting checks pass in the UI');
  ok(t.includes('Audit of the earlier figure') && t.includes('not</b>') === false, 'system: earlier figure audited');
  await shot('07_system');
  await go('econ/assumptions'); t = await text('econ/assumptions');
  ok(t.includes('0 (locked)') && t.includes('NOT SUPPORTED'), 'assumptions: unsupported items locked at zero');
  await p.fill('[data-as="incentive_inr_kwh"]', '0.5'); await click('#asGo', 'econ/assumptions');
  await go('econ/discom'); ok(/Consumer incentive: ₹0\.50\/kWh \(changed\)/.test(await text('econ/discom')), 'assumptions: changed incentive flows to the DISCOM page and is flagged');
  await go('econ/assumptions'); await click('#asRe', 'econ/assumptions'); await go('econ/overview'); ok(/₹0\.00\/kWh \(default\)/.test(await text('econ/overview')), 'assumptions: restore defaults');
  await shot('08_assumptions');
  await go('econ/sensitivity'); await p.waitForSelector('#econ-sensitivity table.heat', {timeout: 300000});
  ok(await p.locator('#econ-sensitivity table.heat').count() === 6, 'participation × availability grids from engine runs'); await shot('09_participation');
  await go('econ/portfolio'); ok((await text('econ/portfolio')).includes('Superseded'), 'package method page kept and marked superseded');

  await go('ops/discom'); ok(/financial engine default/.test(await text('ops/discom')) && /−₹45,711/.test(await text('ops/discom')), 'DISCOM financial page: new default and package reproduction');
  await go('live/sim'); await p.waitForFunction(() => document.getElementById('ls11') && document.getElementById('ls11').innerText.includes('Whole system (real'), null, {timeout: 120000});
  ok((await p.locator('#ls11').innerText()).includes('consumer incentive ₹0'), 'Live Simulation step 11 uses the financial engine default');

  await p.setViewportSize({width: 820, height: 1180});
  for (const h of ['econ/overview', 'econ/discom', 'econ/system']){ await go(h); await p.waitForTimeout(400); ok(await noHScroll(), `tablet 820 px: ${h} has no horizontal page scroll`); }
  await p.evaluate(() => fetch('/api/s300/demo/reset', {method: 'POST'}));
  ok(errs.length === 0, 'no page errors: ' + errs.slice(0, 3).join(' | '));
  ok(api.length === 0, 'no failing API calls: ' + api.slice(0, 3).join(' | '));
  console.log(log.join('\n')); console.log(`\n${log.length - fails} passed, ${fails} failed`);
  await b.close(); process.exit(fails ? 1 : 0);
})();
