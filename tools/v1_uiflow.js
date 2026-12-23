// Click through every persona view and every action button; record failures and API errors.
const { chromium } = require('playwright');
const BASE = process.env.BASE || 'http://127.0.0.1:8096/';
const SHOTS = process.env.SHOTS || 'shots';
require('fs').mkdirSync(SHOTS, {recursive: true});
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({viewport:{width:1360,height:900}});
  const errs=[], apiErr=[], log=[];
  p.on('pageerror', e=>errs.push('pageerror: '+e.message));
  p.on('console', m=>{ if(m.type()==='error') errs.push('console: '+m.text()); });
  p.on('response', r=>{ if(r.url().includes('/api/') && r.status()>=400) apiErr.push(r.status()+' '+r.request().method()+' '+r.url().replace(BASE,'')); });
  const shot = async n => { await p.waitForTimeout(400); await p.screenshot({path:`${SHOTS}/${n}.png`, fullPage:true}); };
  const idle = async (ms=30000) => { await p.waitForFunction(()=>!document.querySelector('.spin'), null, {timeout:ms}); await p.waitForTimeout(300); };
  const persona = async u => { await p.goto(BASE); await p.evaluate(()=>{try{localStorage.clear()}catch(e){}}); await p.goto(BASE); await p.waitForSelector('.persona'); await p.click(`.persona[data-u="${u}"]`); await p.waitForSelector('#nav button'); await idle(); };
  const nav = async v => { await p.click(`#nav button[data-v="${v}"]`); await idle(); log.push('view '+v+': '+(await p.locator('#view h1').first().textContent().catch(()=>'?'))); };
  const toast = async () => (await p.locator('#toast').textContent()).trim();

  await p.goto(BASE); await p.waitForSelector('.persona'); await shot('00_login');
  // ---------------- residential
  await persona('meena'); await shot('01_meena_overview');
  await nav('equipment'); await shot('02_meena_equipment');
  await p.selectOption('#a_kind', 'geyser'); await p.fill('#a_name','Second geyser'); await p.click('#a_go'); await idle(); log.push('add asset: '+await toast());
  const un = p.locator('[data-un]').last(); await un.click(); await idle(); log.push('mark unavailable ok: '+(await p.locator('[data-act]').count()));
  await p.locator('[data-act]').first().click(); await idle();
  await nav('data'); await p.click('#i_sample'); await p.click('#i_go'); await idle(); log.push('import: '+(await p.locator('#i_rep').textContent()).slice(0,160)); await shot('03_meena_import');
  await nav('plan'); await p.click('#p_go'); await p.waitForSelector('.rec', {timeout:30000}); await idle(); await shot('04_meena_plan');
  await p.locator('[data-ap]').first().click(); await idle(); log.push('approve: '+await toast());
  await p.locator('[data-ex]').first().click(); await idle(); log.push('execute: '+(await p.locator('.steps').first().textContent()).slice(0,400));
  await p.locator('[data-st]').first().click(); await p.locator('[id^="sgo_"]').first().click(); await idle(); log.push('standing: '+await toast());
  await p.locator('[data-rj]').first().click(); await idle(); log.push('reject: '+await toast());
  await shot('05_meena_plan_after');
  await nav('automation'); await shot('06_meena_automation');
  await p.fill('#sp_c','the tank requires filling'); await p.click('#sp_go'); await idle(); log.push('rule: '+await toast());
  await p.locator('[data-ov]').first().click().catch(()=>log.push('no override button')); await idle(); log.push('override: '+await toast());
  await p.click('#es'); await idle(); log.push('estop: '+await toast()); await shot('07_meena_estop');
  await p.click('#es_clear'); await idle();
  await p.locator('[data-rv]').first().click(); await idle(); log.push('revoke ok');
  await nav('scenarios'); await p.click('#sc_go'); await p.waitForSelector('#sc_out table', {timeout:120000}); await idle(); log.push('scenarios rows: '+(await p.locator('#sc_out tr').count())); await shot('08_meena_scenarios');
  await nav('invest'); await p.click('#iv_go'); await p.waitForSelector('#iv_out table', {timeout:120000}); await idle(); await shot('09_meena_invest');
  await nav('consent'); await p.locator('[data-p="research"]').click(); await idle(); log.push('consent research toggled'); await shot('10_meena_consent');
  await nav('overview'); await p.click('#newsite'); await p.fill('#r_kwp','2'); await p.selectOption('#r_solar','existing'); await p.click('#r_go'); await idle(); log.push('register: '+await toast());
  // ---------------- commercial / industrial
  await persona('orchid.manager'); await shot('11_orchid_overview');
  await p.selectOption('#sitesel', 'sit_sunrise_clinic'); await idle(); await nav('plan'); await p.click('#p_go'); await p.waitForSelector('#p_out table', {timeout:30000}); await idle(); await shot('12_clinic_plan');
  await nav('equipment'); await shot('13_clinic_equipment');
  await persona('ganga.energy'); await shot('14_ganga_overview'); await nav('plan'); await p.click('#p_go'); await p.waitForSelector('#p_out table',{timeout:30000}); await idle(); await shot('15_ganga_plan');
  // ---------------- DISCOM
  await persona('discom.operator'); await shot('16_discom_network');
  await nav('dt'); await shot('17_discom_dt'); await nav('strategies'); await shot('18_discom_strategies');
  await nav('events'); await p.click('#e_go'); await idle(); log.push('event: '+(await p.locator('#e_out').textContent()).slice(0,200)); await shot('19_discom_events');
  await nav('participation'); await shot('20_discom_participation'); await nav('report'); await shot('21_discom_report');
  // ---------------- SLDC
  await persona('sldc.analyst'); await shot('22_sldc'); await nav('sldc_events'); await shot('23_sldc_events');
  // ---------------- admin
  await persona('platform.admin'); await shot('24_admin');
  await nav('connectors'); await p.locator('[data-c]').first().click(); await idle(); log.push('connector: '+await toast()); await shot('25_admin_connectors');
  await p.locator('[data-c]').first().click(); await idle();
  await nav('triggers'); await shot('26_admin_triggers'); await nav('audit'); await shot('27_admin_audit');
  await nav('faults'); await p.click('#f_go'); await idle(); log.push('fault: '+await p.locator('#f_out').textContent()); await p.click('#f_clr'); await idle();
  await p.click('#logout'); await p.waitForSelector('.persona'); log.push('logout ok');
  // mobile width
  await p.setViewportSize({width:400, height:860}); await persona('meena'); await shot('28_mobile_overview');
  const sw = await p.evaluate(()=>document.documentElement.scrollWidth); log.push('mobile scrollWidth '+sw);
  console.log(log.join('\n')); console.log('PAGE ERRORS', JSON.stringify(errs)); console.log('API >=400', JSON.stringify(apiErr));
  await b.close();
})().catch(e=>{console.error('FLOW FAILED', e.message); process.exit(1);});
