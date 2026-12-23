// V2 click-through: Demo Studio, Tomorrow + modify, multi-DT network, report, admin, pricing.
const { chromium } = require('playwright');
const BASE = process.env.BASE || 'http://127.0.0.1:8096/';
const SHOTS = process.env.SHOTS || 'shots_v2';
require('fs').mkdirSync(SHOTS, {recursive: true});
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({viewport:{width:1360,height:900}});
  const errs=[], apiErr=[], log=[];
  p.on('pageerror', e=>errs.push('pageerror: '+e.message));
  p.on('console', m=>{ if(m.type()==='error') errs.push('console: '+m.text()); });
  p.on('response', r=>{ if(r.url().includes('/api/') && r.status()>=400) apiErr.push(r.status()+' '+r.request().method()+' '+r.url().replace(BASE,'')); });
  const shot = async n => { await p.waitForTimeout(400); await p.screenshot({path:`${SHOTS}/${n}.png`, fullPage:true}); };
  const idle = async (ms=60000) => { await p.waitForFunction(()=>!document.querySelector('.spin'), null, {timeout:ms}); await p.waitForTimeout(300); };
  const persona = async u => { await p.goto(BASE); await p.evaluate(()=>{try{localStorage.clear()}catch(e){}}); await p.goto(BASE); await p.waitForSelector('.persona'); await p.click(`.persona[data-u="${u}"]`); await p.waitForSelector('#nav button'); await idle(); };
  const nav = async v => { await p.click(`#nav button[data-v="${v}"]`); await idle(); log.push('view '+v+': '+(await p.locator('#view h1').first().textContent().catch(()=>'?'))); };
  const toast = async () => (await p.locator('#toast').textContent()).trim();
  const kpis = async () => (await p.locator('.kpi .v').allTextContents()).join(' | ');

  // ---------------- Demo Studio
  await p.goto(BASE + 'demo-studio'); await p.waitForSelector('#seg button'); await shot('s00_studio');
  for (const seg of ['residential','commercial','industrial','discom','sldc']) {
    await p.click(`#seg button[data-s="${seg}"]`); await p.click('#run'); await p.waitForSelector('.tl button', {timeout:120000}); await idle(120000);
    log.push(`studio ${seg}: steps=${await p.locator('.tl button').count()} kpis=${await kpis()}`);
    await shot(`s01_${seg}_step1`);
    await p.click('#next'); await p.click('#next'); await p.click('#next'); await p.click('#next'); await shot(`s02_${seg}_step5`);
    await p.click('#all'); await shot(`s03_${seg}_complete`);
    log.push(`  last step: ${(await p.locator('.grid.g2 .card h2').first().textContent())}`);
    await p.click('#reset');
  }
  // stress scenario
  await p.click('#seg button[data-s="residential"]');
  for (const [k,v] of [['weather','cloudy'],['surprise','both'],['comms','degraded'],['override','yes'],['approval','half']]) await p.selectOption(`#ctl select[data-k="${k}"]`, v).catch(e=>log.push('no option '+k+'='+v));
  await p.click('#run'); await p.waitForSelector('.tl button'); await idle(120000); log.push('studio stress: '+await kpis());
  await p.click('#play'); await p.waitForTimeout(4000); await p.click('#play'); log.push('play/pause at step '+(await p.locator('.tl button.on').textContent()));
  await p.click('#all'); await shot('s04_residential_stress');
  await p.selectOption('#ctl select[data-k="automation"]', 'manual'); await p.click('#run'); await p.waitForSelector('.tl button'); await idle(120000); log.push('studio manual: '+await kpis());

  // ---------------- Meena: Tomorrow + modify
  await persona('meena'); await nav('plan'); await p.click('#p_go'); await p.waitForSelector('#p_tm svg', {timeout:60000}); await idle(); await shot('m01_tomorrow');
  const md = p.locator('[data-md]').first();
  if (await md.count()) { await md.click(); const id = await md.getAttribute('data-md'); await p.fill(`#mv_${id}`, '12'); await p.click(`#mvgo_${id}`); await idle(); log.push('modify: '+await toast());
    const md2 = p.locator(`[data-md="${id}"]`); if (await md2.count()) { await md2.click(); await p.fill(`#mv_${id}`, '20'); await p.click(`#mvgo_${id}`); await idle(); log.push('modify outside: '+await toast()); } }
  else log.push('no modify button');
  await shot('m02_after_modify');
  await p.locator('[data-ap]').first().click(); await idle(); await p.locator('[data-ex]').first().click(); await idle();
  await nav('automation'); await shot('m03_automation_history');

  // ---------------- DISCOM
  await persona('discom.operator'); await nav('grid'); await p.waitForSelector('#fd_c svg', {timeout:60000}); await shot('d01_network');
  await p.click('[data-t="dt_f2_02"]'); await p.click('[data-t="dt_f2_03"]'); await p.click('#cmp_go'); await idle(); await p.waitForSelector('#cmp_c svg'); log.push('compare: '+(await p.locator('#cmp_go').textContent()));
  await p.fill('#fd_kva', '400'); await p.click('#fd_go'); await idle(); log.push('what-if: '+(await p.locator('#fd_out p.small').first().textContent()).slice(0,220)); await shot('d02_compare_whatif');
  await nav('events'); await shot('d03_events');
  await nav('report'); await p.click('#rp_go'); await idle(); log.push('report: '+(await p.locator('#rp_out').textContent()).slice(0,160)); await shot('d04_report');
  await nav('pricing'); await p.click('#pc_go'); await idle(); log.push('pricing empty: '+await toast());
  for (const [k,v] of Object.entries({sites:100, price_per_site_month_rs:99, onboarding_fee_rs:0, hardware_cost_per_site_rs:1500, cost_to_serve_per_site_month_rs:40, acquisition_cost_per_site_rs:800, monthly_churn_pct:2, customer_annual_saving_rs:7600})) await p.fill('#pc_'+k, String(v));
  await p.click('#pc_go'); await idle(); log.push('pricing: '+await kpis()); await shot('d05_pricing');

  // ---------------- SLDC
  await persona('sldc.analyst'); log.push('sldc nav: '+(await p.locator('#nav button').allTextContents()).join(','));
  await p.locator('#nav button').first().click(); await idle(); await shot('l01_sldc');

  // ---------------- admin
  await persona('platform.admin');
  await nav('ami'); await p.click('#am_s'); await idle(); await p.click('#am_go'); await idle(); log.push('ingest: '+(await p.locator('#am_out').textContent()).slice(0,300)); await shot('a01_ami');
  await nav('ami'); log.push('ami kpis: '+await kpis());
  await nav('keys'); await p.fill('#k_n','AMISP sandbox'); await p.click('#k_go'); await idle(); log.push('key shown: '+((await p.locator('#k_out .mono').textContent()).length)+' chars');
  await nav('keys'); await p.locator('[data-kr]').first().click(); await idle(); log.push('revoked: '+(await p.locator('.pill.bad').count())); await shot('a02_keys');
  await nav('models'); await shot('a03_models'); await nav('dq'); await shot('a04_dq');
  await nav('support'); await p.click('#su_go'); await idle(); await shot('a05_support');
  await nav('connectors'); await nav('audit'); await shot('a06_audit');
  console.log(log.join('\n')); console.log('PAGE ERRORS', JSON.stringify(errs, null, 1)); console.log('API >=400', JSON.stringify(apiErr, null, 1));
  await b.close();
})().catch(e=>{console.error('FLOW FAILED', e.message); process.exit(1);});
