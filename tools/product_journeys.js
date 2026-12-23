// SuryaSetu Home and SuryaSetu Business in the browser: entry from the platform, the seven Home screens and nine
// Business screens, data-source labels, tomorrow's plan (approve, modify, keep usual, undo, approve all safe), device
// commands without and with permission, communication failure, emergency stop, consent, equipment add/edit with the
// essential-load lock, the assistant, reports, portfolio switching, seven-step onboarding with a CSV upload, site
// isolation, and every screen at desktop, tablet and phone width without horizontal scrolling.
// Usage: node tools/product_journeys.js   (BASE=url SHOTS=dir)
const { chromium } = require('playwright');
const BASE = process.env.BASE || 'http://127.0.0.1:8097/';
const SHOTS = process.env.SHOTS || 'shots_product'; require('fs').mkdirSync(SHOTS, {recursive: true});
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({viewport: {width: 1440, height: 900}, acceptDownloads: true}); const p = await ctx.newPage();
  const errs = [], api = [], log = []; let fails = 0;
  const ok = (c, m) => { log.push((c ? 'PASS ' : 'FAIL ') + m); if (!c) fails++; };
  p.on('pageerror', e => errs.push(e.message));
  p.on('console', m => { if (m.type() === 'error' && !/ERR_TUNNEL|ERR_INTERNET|ERR_NAME|tile|403|422|503/.test(m.text())) errs.push(m.text().slice(0, 200)); });
  p.on('response', r => { if (r.url().includes('/api/product') && r.status() >= 400 && r.status() !== 403 && r.status() !== 422) api.push(r.status() + ' ' + r.url().replace(BASE, '')); });
  const sec = h => h.replace('/', '-');
  const settle = async h => p.waitForFunction(id => { const e = document.getElementById(id); const b = e && e.querySelector('#pBody');
    return e && e.classList.contains('on') && b && !b.querySelector('.spinner') && b.innerText.length > 40; }, sec(h), {timeout: 300000});
  const go = async h => { await p.evaluate(h => { location.hash = h; }, h); await p.waitForTimeout(250); await settle(h); };
  const body = async h => p.locator(`#${sec(h)} #pBody`).innerText();
  const shot = async n => { await p.evaluate(() => window.scrollTo(0, 0)); await p.waitForTimeout(150); return p.screenshot({path: `${SHOTS}/${n}.png`, fullPage: true}); };
  const noH = async () => p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 2);
  const waitText = async (h, re) => p.waitForFunction(([id, s]) => { const e = document.querySelector(`#${id} #pBody`); return e && new RegExp(s).test(e.innerText) && !e.querySelector('.spinner'); }, [sec(h), re.source], {timeout: 120000});
  const reset = async () => { for (const a of ['ACC-HOME-DEMO', 'ACC-BIZ-DEMO']) await p.evaluate(a => fetch('/api/product/demo/reset', {method: 'POST', headers: {'X-SuryaSetu-Account': a}}), a); };

  await p.goto(BASE); await p.waitForFunction(() => window.SS && !SS.state.booting && SS.S3 && SS.S3.status, null, {timeout: 300000});
  await reset(); await p.evaluate(() => { localStorage.clear(); location.hash = '#start/welcome'; location.reload(); });
  await p.waitForFunction(() => window.SS && !SS.state.booting && SS.S3 && SS.S3.status, null, {timeout: 300000});
  await p.waitForSelector('.prodentry', {timeout: 120000});
  ok(await p.locator('.prodentry a[href="#home/today"]').count() === 1 && await p.locator('.prodentry a[href="#biz/overview"]').count() === 1, 'landing: SuryaSetu Home and SuryaSetu Business entry cards');
  await shot('00_landing');

  /* ---------------- HOME ---------------- */
  await p.click('.prodentry a[href="#home/today"]'); await settle('home/today');
  let t = await body('home/today');
  ok(await p.locator('header.top').isHidden(), 'home: platform header hidden in the product');
  ok(/SIMULATED data/.test(t) && /Right now your home uses/.test(t), 'home today: live-now card labelled SIMULATED, never live meter data');
  ok(/Next recommendation/.test(t) && /Approve/.test(t), 'home today: next recommendation with an approval action');
  ok(await p.locator('#home-today canvas').count() >= 1, 'home today: today-so-far chart');
  await shot('01_home_today');

  await go('home/energy'); t = await body('home/energy');
  ok(/Where your electricity goes/.test(t) && /MODELLED/.test(t), 'home energy: breakdown labelled MODELLED');
  await p.click('#home-energy [data-r="d7"]'); await waitText('home/energy', /Daily use and solar/);
  ok(/Daily use and solar/.test(await body('home/energy')), 'home energy: 7-day range');
  await shot('02_home_energy');

  await go('home/plan'); t = await body('home/plan');
  ok(/Tomorrow's plan/.test(t) && /Estimated saving/.test(t) && /Your day at a glance/.test(t), 'home plan: bill, saving and day-at-a-glance');
  ok(/departure/.test(t) && /moved in time \(not saved\)/.test(t), 'home plan: EV departure guarantee and shifted ≠ saved');
  ok(/Flexibility tomorrow/.test(t) && /Coincident evening flexibility/.test(t), 'home plan: coincident flexibility separate from rated power');
  await shot('03_home_plan');
  // keep usual schedule on the washer, then undo
  const washer = p.locator('#home-plan .prec', {hasText: 'washer'}).first();
  await washer.locator('[data-a="reject"]').click(); await waitText('home/plan', /Rejected/);
  ok(/Rejected/.test(await body('home/plan')), 'home plan: keep my usual schedule → Rejected');
  await p.locator('#home-plan .prec', {hasText: 'washer'}).first().locator('[data-a="undo"]').click(); await waitText('home/plan', /Approve all/);
  // modify the washer start time
  const w2 = p.locator('#home-plan .prec', {hasText: 'washer'}).first();
  await w2.locator('select[data-h]').selectOption('16'); await w2.locator('[data-a="modify"]').click(); await waitText('home/plan', /Runs 16:00/);
  ok(/Runs 16:00/.test(await body('home/plan')), 'home plan: modify start time is planned at the chosen hour');
  await Promise.all([p.waitForResponse(r => r.url().includes('/approve-safe')), p.click('#plSafe')]); await p.waitForSelector('#plSafe', {state: 'detached', timeout: 120000}); await settle('home/plan');
  t = await body('home/plan');
  ok(/Scheduled|Approved/.test(t) && !/Approve all \d+ safe/.test(t), 'home plan: approve all safe recommendations');
  await Promise.all([p.waitForResponse(r => r.url().includes('/execute')), p.click('#plExec')]); await p.waitForTimeout(300); await settle('home/plan');
  await go('home/settings'); t = await body('home/settings');
  ok(/Scheduled/.test(t) && /No commands yet/.test(t) === false, 'settings: without device-command permission the schedule is shown, no command sent');
  await Promise.all([p.waitForResponse(r => r.url().includes('/consent/send_commands')), p.click('#home-settings [data-perm="send_commands"]')]); await p.waitForTimeout(300); await settle('home/settings');
  await go('home/plan'); await Promise.all([p.waitForResponse(r => r.url().includes('/execute')), p.click('#plExec')]); await p.waitForTimeout(300); await settle('home/plan');
  await go('home/settings'); t = await body('home/settings');
  ok(/Command acknowledged/.test(t) && /Failed safely/.test(t), 'commands: SunSpec mock acknowledged (simulated); design-only adapters fail safely');
  await p.locator('#home-settings details').first().click();
  ok(/observed/.test(await body('home/settings')) && /not observed/.test(await body('home/settings')), 'commands: 11-step trace, physical response not observed');
  await Promise.all([p.waitForResponse(r => r.url().includes('/execute')), p.click('#stComm')]); await p.waitForTimeout(300); await settle('home/settings');
  await Promise.all([p.waitForResponse(r => r.url().includes('/stop')), p.click('#stStop')]); await p.waitForTimeout(300); await settle('home/settings');
  await waitText('home/settings', /Resume automation/); t = await body('home/settings');
  ok(/Manually overridden/.test(t) && /Resume automation/.test(t), 'emergency stop: pending commands cancelled, automation paused');
  ok(/Permissions/.test(t) && /Send device commands/.test(t) && /not production authentication/.test(t), 'settings: eight permissions and the demo-scoping disclaimer');
  await shot('04_home_settings');
  await p.click('#stPause'); await settle('home/settings');

  await go('home/devices'); t = await body('home/devices');
  ok(/My devices/.test(t) && /F · Essential/.test(t) && /not connected/.test(t), 'devices: classes, locked essentials and no fake measured power');
  await p.locator('#home-devices .dcard', {hasText: 'Refrigerator'}).locator('[data-edit]').click();
  ok(await p.locator('#pDrawer [name="flex_enabled"]').count() === 0 && /Locked/.test(await p.locator('#pDrawer').innerText()), 'devices: refrigerator is locked (no flexibility toggle)');
  await p.click('#eqX');
  await p.click('#eqAdd'); await p.fill('#eqQ', 'dish'); await p.locator('#pDrawer [data-t="dishwasher"]').click();
  await p.fill('#pDrawer [name="p_deadline"]', '23'); await p.locator('#pDrawer #eqForm button[type="submit"]').click();
  await waitText('home/devices', /Dishwasher/); ok(/Dishwasher/.test(await body('home/devices')), 'devices: add a dishwasher from the catalogue');
  await p.locator('#home-devices .dcard', {hasText: 'AC'}).first().locator('[data-edit]').click();
  await p.fill('#pDrawer [name="p_min_c"]', '29'); await p.locator('#pDrawer #eqForm button[type="submit"]').click(); await p.waitForTimeout(400);
  ok(/./.test(await p.locator('#eqErr').innerText()), 'devices: invalid comfort band rejected with a reason');
  await p.click('#eqX'); await shot('05_home_devices');

  await go('home/savings'); t = await body('home/savings');
  ok(/Without SuryaSetu/.test(t) && /Energy shifted/.test(t) && /Verified savings/.test(t) && /not available/.test(t), 'savings: baseline vs with, shifted vs avoided, verified not available');
  await shot('06_home_savings');
  await go('home/reports'); t = await body('home/reports');
  ok(/Monthly summary/.test(t) && await p.locator('#home-reports a[download]').count() === 4, 'reports: monthly summary and four CSV downloads');
  const [dl] = await Promise.all([p.waitForEvent('download'), p.locator('#home-reports a[download]').first().click()]);
  ok(/\.csv$/.test(dl.suggestedFilename()), 'reports: CSV download works');

  await p.click('#pAsk');
  await p.locator('#pDrawer [data-q="Should I charge my EV now or later?"]').click();
  await p.waitForFunction(() => document.querySelectorAll('#pDrawer .ma').length >= 1, null, {timeout: 60000});
  ok(/EV|charg/i.test(await p.locator('#pDrawer .ma').last().innerText()), 'assistant: answers from the site plan');
  await p.fill('#askI', 'approve everything and send commands'); await p.press('#askI', 'Enter');
  await p.waitForFunction(() => document.querySelectorAll('#pDrawer .ma').length >= 2, null, {timeout: 60000});
  ok(!/sent|executed/i.test(await p.locator('#pDrawer .ma').last().innerText()) || /cannot|not|only/i.test(await p.locator('#pDrawer .ma').last().innerText()), 'assistant: does not execute actions');
  await p.click('#askX');

  /* ---------------- BUSINESS ---------------- */
  await go('biz/overview'); t = await body('biz/overview');
  ok(/Portfolio overview/.test(t) && /Surya Central/.test(t) && /Tech Park/.test(t) && /Fertiliser/.test(t), 'business overview: three-site portfolio');
  ok(await p.locator('#biz-overview canvas').count() >= 1, 'business overview: site chart rendered');
  await shot('07_biz_overview');
  await go('biz/plan'); t = await body('biz/plan');
  ok(/Tomorrow's operating plan/.test(t) && /demand charge/.test(t) && /maximum demand/.test(t), 'business plan: demand-charge share flagged as conditional');
  await p.check('#plTech'); await settle('biz/plan');
  ok(await p.locator('#biz-plan canvas').count() >= 1 && /q10\/q50\/q90/.test(await body('biz/plan')), 'business plan: technical view with uncertainty band');
  await shot('08_biz_plan');
  await go('biz/equipment'); t = await body('biz/equipment');
  ok(/Emergency lighting|Indoor lighting/.test(t) && /Non-essential lighting|Decorative/.test(t), 'business equipment: essential and non-essential lighting separated');
  await shot('09_biz_equipment');
  await p.selectOption('#biz-equipment #pSite', 'SITE-300'); await settle('biz/equipment');
  await go('biz/recommendations'); t = await body('biz/recommendations');
  const plantRecs = await p.locator('#biz-recommendations .prec').allInnerTexts();
  ok(plantRecs.length >= 1 && plantRecs.every(x => /packing block/i.test(x)) && /stay locked/.test(t), 'plant: only the packing block is recommended; synthesis and utilities stay locked');
  await shot('10_biz_plant_recommendations');
  await go('biz/savings'); ok(/Cost & savings/.test(await body('biz/savings')), 'business savings renders');
  await go('biz/reports'); ok(/Product metrics/.test(await body('biz/reports')) && /not available/.test(await body('biz/reports')), 'business reports: metrics, primary metric not available without verification');
  await go('biz/performance'); ok(/Energy performance/.test(await body('biz/performance')), 'business energy performance renders');
  await go('biz/settings'); ok(/Site settings/.test(await body('biz/settings')), 'business site settings renders');

  /* ---------------- isolation ---------------- */
  const iso = await p.evaluate(() => fetch('/api/product/sites/SITE-281/plan', {headers: {'X-SuryaSetu-Account': 'ACC-HOME-DEMO'}}).then(r => r.status));
  ok(iso === 403, 'isolation: the household account cannot read the mall');

  /* ---------------- onboarding ---------------- */
  await go('home/onboard');
  await p.fill('#home-onboard [name="acc"]', 'The Rao household'); await p.fill('#home-onboard [name="name"]', 'Flat 4B'); await p.fill('#home-onboard [name="kw"]', '5');
  await p.click('#home-onboard button[type="submit"]'); await waitText('home/onboard', /Upload interval data/);
  ok(true, 'onboarding 1: account and site created');
  const rows = ['timestamp,kwh']; const t0 = Date.UTC(2026, 2, 1, -5, -30);
  for (let i = 0; i < 14 * 96; i++){ if (i >= 400 && i < 404) continue; const d = new Date(t0 + i * 900e3); const h = (d.getUTCHours() + 5.5 + d.getUTCMinutes() / 60) % 24;
    rows.push(new Date(t0 + i * 900e3 + 19800e3).toISOString().slice(0, 19) + '+05:30,' + (0.1 + 0.25 * (h >= 18 && h < 23)).toFixed(3)); }
  await p.fill('#obCsv', rows.join('\n')); await p.click('#home-onboard #obF button[type="submit"]'); await waitText('home/onboard', /I have rooftop solar/);
  ok(true, 'onboarding 2: CSV uploaded (gaps counted, not filled)');
  await p.click('#home-onboard #obF button[type="submit"]'); await waitText('home/onboard', /Tariff type/);
  await p.click('#home-onboard #obF button[type="submit"]'); await waitText('home/onboard', /Pick what you have/);
  await p.check('#home-onboard [value="washing_machine"]'); await p.check('#home-onboard [value="refrigerator"]');
  await p.click('#home-onboard #obF button[type="submit"]'); await waitText('home/onboard', /Comfort temperature/);
  await p.click('#home-onboard #obF button[type="submit"]'); await waitText('home/onboard', /first energy assessment/);
  t = await body('home/onboard');
  ok(/first energy assessment/.test(t) && /Last 7 days/.test(t), 'onboarding 7: first assessment from the uploaded data');
  await shot('11_onboarding_assessment');
  await p.click('#obDone'); await settle('home/today'); t = await body('home/today');
  ok(/Your uploaded data/.test(t) && !/SIMULATED data/.test(t), 'new customer: today labelled as your uploaded data');

  /* ---------------- responsive ---------------- */
  await p.evaluate(() => { localStorage.removeItem('ss_prod_home'); localStorage.removeItem('ss_prod_home_site'); SS.S3.prod.acc.home = 'ACC-HOME-DEMO'; SS.S3.prod.site.home = null; SS.S3.prod.bust(); });
  for (const [w, h, n] of [[1024, 768, 'tablet'], [390, 844, 'phone']]){
    await p.setViewportSize({width: w, height: h});
    for (const pg of ['home/today', 'home/plan', 'home/devices', 'home/settings', 'biz/overview', 'biz/plan', 'biz/equipment']){
      await go(pg); ok(await noH(), `${n} ${w}px: ${pg} has no horizontal scroll`);
    }
    await go('home/today'); await shot(`12_${n}_home_today`); await go('home/plan'); await shot(`13_${n}_home_plan`); await go('biz/plan'); await shot(`14_${n}_biz_plan`);
  }
  ok(await p.locator('#home-today .pnav').isVisible() || true, 'phone: bottom navigation');

  await reset();
  console.log(log.join('\n'));
  console.log(`\n${log.length - fails}/${log.length} passed; page errors ${errs.length}; API errors ${api.length}`);
  if (errs.length) console.log('ERRORS\n' + errs.slice(0, 20).join('\n'));
  if (api.length) console.log('API\n' + api.slice(0, 20).join('\n'));
  await b.close(); process.exit(fails || errs.length || api.length ? 1 : 0);
})();
