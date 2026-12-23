// Route and feature audit: opens every navigation page of the V3 UI, records render errors, API failures, empty
// pages and the provenance words a page uses. Usage: node tools/v31_route_audit.js  (server on BASE)
const { chromium } = require('playwright');
const BASE = process.env.BASE || 'http://127.0.0.1:8097/';
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({viewport: {width: 1360, height: 900}});
  let errs = [], api = [];
  p.on('pageerror', e => errs.push(e.message)); p.on('console', m => { if (m.type() === 'error') errs.push(m.text().slice(0, 160)); });
  p.on('response', r => { if (r.url().includes('/api/') && r.status() >= 400) api.push(r.status() + ' ' + r.url().replace(BASE, '')); });
  await p.goto(BASE); await p.waitForFunction(() => window.SS && !SS.state.booting, null, {timeout: 240000});
  const nav = await p.evaluate(() => SS.NAV); const rows = [];
  for (const [area, pages] of Object.entries(nav)) for (const [pg, label] of pages) {
    errs = []; api = [];
    await p.evaluate(h => { location.hash = h; }, `${area}/${pg}`);
    await p.waitForTimeout(area === 'customer' && pg === 'tomorrow' ? 15000 : 3500);
    const info = await p.evaluate(id => { const el = document.getElementById(id); if (!el) return {missing: true};
      const t = el.innerText; return {chars: t.length, charts: el.querySelectorAll('canvas').length, bad: [...el.querySelectorAll('.note.bad')].map(x => x.innerText.slice(0, 120)),
        verifiedZero: /verified[^\n]{0,60}\b0(\.0+)?\b/i.test(t), sldc: /SLDC/.test(t), run: /run\s*id/i.test(t)}; }, `${area}-${pg}`);
    rows.push({area, page: pg, label, ...info, errors: [...new Set(errs)].slice(0, 3), api: [...new Set(api)].slice(0, 3)});
  }
  console.log(JSON.stringify(rows, null, 1)); await b.close();
})();
