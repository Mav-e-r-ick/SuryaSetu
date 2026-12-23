/* Minimal SVG charts for 96-interval energy profiles (no external library). */
const Charts = (() => {
  const W = 760, H = 260, M = {l: 46, r: 12, t: 12, b: 28};
  const hh = b => `${String(Math.floor(b / 4)).padStart(2, "0")}:${String((b % 4) * 15).padStart(2, "0")}`;
  function line(el, opts) {
    const series = opts.series.filter(s => s && s.values && s.values.length);
    const bands = (opts.bands || []).filter(b => b && b.lo && b.hi);
    const hlines = opts.hlines || [];
    const all = series.flatMap(s => s.values).concat(bands.flatMap(b => b.hi)).concat(hlines.map(h => h.y));
    let ymax = Math.max(...all.filter(Number.isFinite), 0.001), ymin = Math.min(0, ...all.filter(Number.isFinite));
    ymax = ymax * 1.08;
    const n = Math.max(...series.map(s => s.values.length), ...bands.map(b => b.lo.length), 96);
    const x = i => M.l + (W - M.l - M.r) * i / (n - 1), y = v => M.t + (H - M.t - M.b) * (1 - (v - ymin) / (ymax - ymin || 1));
    let g = "";
    const ticks = 5;
    for (let k = 0; k <= ticks; k++) {
      const v = ymin + (ymax - ymin) * k / ticks, yy = y(v);
      g += `<line x1="${M.l}" x2="${W - M.r}" y1="${yy}" y2="${yy}" stroke="#eef2f7"/>` +
        `<text x="${M.l - 6}" y="${yy + 4}" font-size="10" fill="#6b7a8f" text-anchor="end">${fmt(v)}</text>`;
    }
    for (let b = 0; b <= n; b += (n > 48 ? 12 : 4)) {
      const xx = x(Math.min(b, n - 1));
      g += `<text x="${xx}" y="${H - 8}" font-size="10" fill="#6b7a8f" text-anchor="middle">${n === 96 ? hh(b % 96) : b}</text>`;
    }
    for (const sh of (opts.shade || [])) {
      g += `<rect x="${x(sh.from)}" y="${M.t}" width="${x(sh.to) - x(sh.from)}" height="${H - M.t - M.b}" fill="${sh.color || "#fff6dc"}" opacity=".7"/>`;
    }
    for (const b of bands) {
      const up = b.hi.map((v, i) => `${x(i)},${y(v)}`), dn = b.lo.map((v, i) => `${x(i)},${y(v)}`).reverse();
      g += `<polygon points="${up.concat(dn).join(" ")}" fill="${b.color}" opacity=".18"/>`;
    }
    for (const h of hlines) {
      g += `<line x1="${M.l}" x2="${W - M.r}" y1="${y(h.y)}" y2="${y(h.y)}" stroke="${h.color}" stroke-dasharray="5 4" stroke-width="1.3"/>` +
        `<text x="${W - M.r - 2}" y="${y(h.y) - 4}" font-size="10" fill="${h.color}" text-anchor="end">${h.label}</text>`;
    }
    for (const s of series) {
      let pen = false;                                   // null / NaN values break the line (e.g. future hours)
      const d = s.values.map((v, i) => { if (v === null || !Number.isFinite(v)) { pen = false; return ""; }
        const c = `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`; pen = true; return c; }).join("");
      g += `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="${s.width || 2}" ${s.dash ? `stroke-dasharray="${s.dash}"` : ""}/>`;
    }
    const leg = series.map(s => `<span><i style="background:${s.color}"></i>${s.name}</span>`).join("") +
      bands.map(b => `<span><i style="background:${b.color};opacity:.35;height:8px"></i>${b.name}</span>`).join("");
    el.innerHTML = `<div class="chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${opts.title || "chart"}">` +
      `<text x="${M.l}" y="9" font-size="10" fill="#6b7a8f">${opts.unit || "kW"}</text>${g}</svg>` +
      `<div class="legend">${leg}</div></div>`;
  }
  function fmt(v) { const a = Math.abs(v); return a >= 1000 ? (v / 1000).toFixed(1) + "k" : a >= 10 ? v.toFixed(0) : v.toFixed(1); }
  return {line, hh};
})();
