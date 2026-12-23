// Competition-readiness acceptance in the browser (Surya Nagar 300): landing hero, the Neighbourhood Flexibility Live
// Simulation end to end (constraint → transformer → facilities → recommendation → staged decisions → one recalculation →
// transformer/feeder, DISCOM/SLDC, comparison, finance on one run ID), the energy-flow ledger, the Economic Intelligence
// workspace, the Trust pages (architecture, live security probes, red team, pilot roadmap), legacy selector and tablet
// width.  Usage: node tools/competition_journeys.js   (BASE=url SHOTS=dir)
const { chromium } = require('playwright');
const BASE = process.env.BASE || 'http://127.0.0.1:8097/';
const SHOTS = process.env.SHOTS || 'shots_competition'; require('fs').mkdirSync(SHOTS, {recursive: true});
(async () => {
  const b = await chromium.launch(); const ctx = await b.newContext({viewport: {width: 1440, height: 900}}); const p = await ctx.newPage();
  const errs = [], api = [], log = []; let fails = 0;
  const ok = (c, m) => { log.push((c ? 'PASS ' : 'FAIL ') + m); if (!c) fails++; };
  p.on('pageerror', e => errs.push(e.message));
  p.on('console', m => { if (m.type() === 'error' && !/ERR_TUNNEL|ERR_INTERNET|ERR_NAME|tile|403|503/.test(m.text())) errs.push(m.text().slice(0, 200)); });
  p.on('response', r => { if (r.url().includes('/api/s300') && r.status() >= 400 && !r.url().includes('probe=1') && !r.url().includes('dayahead')) api.push(r.status() + ' ' + r.url().replace(BASE, '')); });
  const sec = h => h.replace('/', '-');
  const settle = async h => p.waitForFunction(id => { const e = document.getElementById(id); return e && e.classList.contains('on') && !e.querySelector('.spinner') && e.innerText.length > 300; }, sec(h), {timeout: 300000});
  const go = async h => { await p.evaluate(h => { location.hash = h; }, h); await p.waitForTimeout(300); await settle(h); };
  const runId = async () => (await p.locator('#ctxbar code').first().innerText()).trim();
  const text = async h => p.locator('#' + sec(h)).innerText();
  const shot = async name => { await p.evaluate(() => window.scrollTo(0, 0)); await p.waitForTimeout(200); return p.screenshot({path: `${SHOTS}/${name}.png`, fullPage: true}); };
  const noHScroll = async () => p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 2);

  await p.goto(BASE); await p.waitForFunction(() => window.SS && !SS.state.booting && SS.S3 && SS.S3.status, null, {timeout: 300000});
  await p.evaluate(() => fetch('/api/s300/demo/reset', {method: 'POST'})); await p.evaluate(() => { localStorage.clear(); location.hash = ''; location.reload(); });
  await p.waitForFunction(() => window.SS && !SS.state.booting && SS.S3 && SS.S3.status, null, {timeout: 300000});

  // landing hero
  await settle('start/welcome'); await p.waitForSelector('#heroLoad', {timeout: 60000});
  const L = await text('start/welcome');
  ok(L.includes('Move flexible demand.') && L.includes('Protect the transformer.') && L.includes('How the plan is built'), 'landing: proposition, substation profile and plan steps');
  ok(/Removed from the evening/.test(L) && /shifted, not saved/.test(L), 'landing: evening removal and net energy shown as shifted, not saved');
  await shot('01_landing');
  await p.click('#goLive'); await settle('live/sim');

  // live simulation
  const T = () => text('live/sim');
  let t = await T();
  ok(t.includes('Neighbourhood Flexibility Live Simulation') && t.includes('No overload is invented'), 'live: constraint scan states honestly that no bank is overloaded');
  ok(t.includes('Transformer BANK-003') && t.includes('BANK-003 › FDR-001 › SS-001 › GRID-001'), 'live: tightest multi-site bank selected with its path');
  ok(await p.locator('#ls3 .fcard').count() === 28, 'live: 28 connected facilities explored');
  ok(/Why[\s\S]*Expected effect[\s\S]*Constraints[\s\S]*Uncertainty[\s\S]*Failure conditions/i.test(await p.locator('#ls4').innerText()), 'live: recommendation shows why, effect, constraints, uncertainty and failure conditions');
  ok(/locked/.test(await p.locator('#ls4').innerText()) && /flexible/.test(await p.locator('#ls4').innerText()), 'live: flexible and locked equipment inventory');
  await shot('02_live_before');
  await p.click('#lsAll'); await settle('live/sim');
  const staged = await p.locator('#ls6 .pill').count(); ok(staged > 0, `live: ${staged} approvals staged`);
  // also reject one scheduled site
  const sched = p.locator('#ls3 .fcard [data-a="reject"]:not([disabled])').first(); if (await sched.count()){ await sched.click(); await settle('live/sim'); }
  const r0 = await runId(); await p.click('#lsGo');
  await p.waitForFunction(r => { const c = document.querySelector('#ctxbar code'); return c && c.innerText.trim() !== r; }, r0, {timeout: 120000}); await settle('live/sim');
  await p.waitForFunction(() => !document.querySelector('#live-sim .spinner') && document.getElementById('ls11').innerText.includes('Whole system'), null, {timeout: 120000});
  const r1 = await runId(); t = await T();
  ok(r1 !== r0 && r1.startsWith('S300R-'), `live: one recalculation → one new run (${r0} → ${r1})`);
  ok((await p.locator('#lsRes').innerText()).includes(r1) && /Scheduled in simulation/.test(await p.locator('#lsRes').innerText()), 'live: per-decision outcomes reported');
  ok((await p.locator('#ls8').innerText()).includes(r1) && (await p.locator('#ls8').innerText()).includes('S300R-reference'), 'live: transformer and feeder consequences compare the new run with the reference');
  ok(/−|\+/.test(await p.locator('#ls8 table').innerText()), 'live: consequences show non-zero changes');
  ok(await p.locator('#ls9 svg.sankey').count() === 1, 'live: energy-flow ledger for the bank');
  ok((await p.locator('#ls10').innerText()).includes('Active run') && (await p.locator('#ls10 tr.hl').count()) >= 1, 'live: comparison highlights this run');
  ok((await p.locator('#ls11').innerText()).includes('Whole system'), 'live: financial consequences of this run');
  for (const h of ['ops/transformer', 'ops/flex', 'sldc/system', 'econ/portfolio']){ await go(h); ok(await runId() === r1, `${h} shows the same run ${r1}`); }
  await go('live/sim'); await shot('03_live_after');
  await p.click('#lsReset'); await p.waitForFunction(() => document.querySelector('#ctxbar code').innerText.trim() === 'S300R-reference', null, {timeout: 120000});
  ok(true, 'live: reset to the reference run');

  // DISCOM flex sankey
  await go('ops/flex'); await p.waitForSelector('#ops-flex svg.sankey', {timeout: 60000}); ok(true, 'DISCOM flexibility: energy-flow ledger for all 300 sites'); await shot('04_discom_flow');

  // economics
  await go('econ/portfolio'); let e = await text('econ/portfolio');
  ok(e.includes('Whole-system annual net') && e.includes('Five-year NPV') && /−₹45,711/.test(e), 'economics: system NPV/IRR and the negative DISCOM case shown');
  ok(e.includes('NOT SUPPORTED'), 'economics: network deferral not claimed');
  await p.fill('#sl', '20'); await p.dispatchEvent('#sl', 'input'); ok(/DISCOM break-even share/.test(await p.locator('#slOut').innerText()), 'economics: settlement lever recomputes');
  await p.click('[data-sc="low"]'); await settle('econ/portfolio'); ok((await text('econ/portfolio')).includes('Party ledger (conservative)'), 'economics: conservative case'); await p.click('[data-sc="base"]'); await settle('econ/portfolio');
  await shot('05_econ_portfolio');
  await go('econ/original'); e = await text('econ/original');
  ok(e.includes('9.4 months') && e.includes('14.8 months') && e.includes('NEGATIVE') && e.includes('NOT VERIFIED'), 'economics: original 9-month case reconciled with Surya300, differences shown');
  await shot('06_econ_original');
  await go('econ/sensitivity'); await p.waitForSelector('#esCh', {timeout: 300000}); e = await text('econ/sensitivity');
  ok(e.includes('delivering share') && (await p.locator('#econ-sensitivity table.heat').count()) === 6, 'economics: participation × delivery grid from engine runs');   // 18 Dec finance redesign: 3 → 6 grids (A, C, system; consumers; NPV)
  await shot('07_econ_sensitivity');

  // trust
  await go('integ/architecture'); ok((await text('integ/architecture')).includes('No command reaches any device'), 'architecture: command path stated honestly'); await shot('08_architecture');
  await go('integ/security'); await p.waitForFunction(() => !document.querySelector('#secProbe .spinner') && document.querySelectorAll('#secProbe tr').length > 5, null, {timeout: 60000});
  ok(await p.locator('#secProbe .pill.r').count() === 0 && await p.locator('#secProbe .pill.g').count() === 8, 'security: 8 live access probes all enforced'); await shot('09_security');
  await go('integ/redteam'); e = await text('integ/redteam');
  ok(e.includes('NOT HANDLED') && e.includes('NOT MODELLED') && e.includes('Communication loss'), 'red team: stress matrix and honest verdicts'); await shot('10_redteam');
  await go('integ/roadmap'); ok((await text('integ/roadmap')).includes('Pilot acceptance criteria'), 'roadmap: pilot acceptance criteria'); await shot('11_roadmap');
  await go('integ/centre'); ok((await text('integ/centre')).includes('SANDBOX ROUND TRIP'), 'Integration Centre still works');

  // legacy and tablet
  const leg = await p.evaluate(() => [...document.querySelectorAll('#dsSel option')].map(o => o.value).filter(v => v !== 'surya300')[0]);
  if (leg){ await p.selectOption('#dsSel', leg); await p.waitForTimeout(3000);
    ok(await p.locator('[data-area="live"]').isHidden() && await p.locator('[data-area="econ"]').isHidden(), 'legacy network: Live Simulation and Economics hidden');
    await p.selectOption('#dsSel', 'surya300'); await p.waitForTimeout(3000); }
  await p.setViewportSize({width: 820, height: 1180});
  for (const h of ['start/welcome', 'live/sim', 'econ/portfolio', 'econ/original', 'integ/redteam']){ await go(h); await p.waitForTimeout(500); ok(await noHScroll(), `tablet 820 px: ${h} has no horizontal page scroll`); }
  await go('live/sim'); await shot('12_tablet_live');

  await p.evaluate(() => fetch('/api/s300/demo/reset', {method: 'POST'}));
  ok(errs.length === 0, 'no page errors: ' + errs.slice(0, 3).join(' | '));
  ok(api.length === 0, 'no failing Surya300 API calls: ' + api.slice(0, 3).join(' | '));
  console.log(log.join('\n')); console.log(`\n${log.length - fails} passed, ${fails} failed`);
  await b.close(); process.exit(fails ? 1 : 0);
})();
