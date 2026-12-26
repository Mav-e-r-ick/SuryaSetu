/* City map on the Home page: Surya Nagar 300 drawn from the network and portfolio APIs.
   Grid point → substations → feeders → transformers → all 300 sites, coloured by district and by transformer loading
   (28-day maximum, without and with SuryaSetu). Hypothetical town on the package's fictional plane: not real geography. */
"use strict";
(() => {
const esc = SS.esc;
const CAT = {Home:"#2E7DB7", Mall:"#E58A2B", Office:"#2A9D9F", Fertiliser:"#8067B2"};
const TINT = {Home:"#D9E8F5", Mall:"#FBE3C9", Office:"#D2EDEC", Fertiliser:"#E4DDF1"};
const DIST = [["Home", "Garden colony", "homes"], ["Mall", "Central · shopping", "malls"], ["Office", "Central · offices", "offices"], ["Fertiliser", "Industrial area", "fertiliser plant"]];
const LOAD = v => v >= .8 ? "#BE3E3E" : v >= .6 ? "#E9A23B" : "#4E9D6B";
const n0 = (v, d = 0) => (+v).toLocaleString("en-IN", {maximumFractionDigits:d, minimumFractionDigits:d});
const pct = v => `${n0(v * 100, 0)} %`;
let DATA = null, MODE = "with";

async function load(){
  if (DATA) return DATA;
  const [n, pf] = await Promise.all([SS.api("/api/s300/network"), SS.api("/api/s300/portfolio")]);
  return (DATA = {n, pf});
}

function draw(box){
  const {n, pf} = DATA, W = 1000, H = 560, nodes = Object.fromEntries(n.nodes.map(x => [x.node_id, x])), sites = pf.sites;
  // same display transform as the City & Grid Explorer: radial distance on a square-root scale, so 300 sites stay legible
  const T = (x, y) => { const r = Math.hypot(x, y); if (!r) return [0, 0]; const q = Math.sqrt(r); return [x / r * q, y / r * q]; };
  const pts = sites.map(s => T(s.x_km, s.y_km)).concat(n.nodes.map(x => T(x.x, x.y)));
  const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]), pad = 46;
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  let kx = (W - 2 * pad - 60) / (x1 - x0), ky = (H - 2 * pad) / (y1 - y0);
  kx = Math.min(kx, ky * 1.7); ky = Math.min(ky, kx * 1.7);   // schematic: allow some stretch to fill the frame
  const ox = (W - kx * (x1 - x0)) / 2, oy = (H - ky * (y1 - y0)) / 2;
  const P = (x, y) => { const [a, b] = T(x, y); return [ox + (a - x0) * kx, H - (oy + (b - y0) * ky)]; };
  const RAW = id => { const x = nodes[id]; return P(x.x, x.y); };
  const NP = id => { const x = nodes[id], p = RAW(id);
    if (x.level !== "bank" || x.sites > 3 || !x.parent_id) return p;
    const q = RAW(x.parent_id), d = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1, m = Math.min(26, d * .4);
    return [p[0] + (q[0] - p[0]) / d * m, p[1] + (q[1] - p[1]) / d * m]; };
  const lv = x => MODE === "with" ? x.run.max_loading : x.run.baseline_max_loading;
  const pk = x => MODE === "with" ? x.run.planned_peak_kw : x.run.baseline_peak_kw;
  const tip = h => ` data-t="${esc(h)}"`;
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Map of the Surya Nagar 300 network" style="width:100%;height:auto;display:block">
    <rect width="${W}" height="${H}" rx="12" fill="#F5F8F3"/>`;
  // districts: a soft halo around every site and transformer of the district
  DIST.forEach(([c]) => {
    const ss = sites.filter(t => t.category === c);
    s += `<g opacity=".8">${ss.map(t => { const [a, b] = P(t.x_km, t.y_km); return `<circle cx="${a}" cy="${b}" r="${c === "Home" ? 15 : 30}" fill="${TINT[c]}"/>`; }).join("")}</g>`;
  });
  // lines: grid → substations → feeders → transformers → sites
  const line = (a, b, w, col, dash = "") => `<line x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}" stroke="${col}" stroke-width="${w}" stroke-linecap="round" ${dash}/>`;
  sites.forEach(t => { s += line(P(t.x_km, t.y_km), NP(t.bank_id), .6, "#C3CEC7"); });
  n.nodes.filter(x => x.parent_id && nodes[x.parent_id]).forEach(x => {
    const w = x.level === "station" ? 3.2 : x.level === "feeder" ? 2.2 : 1.4, col = x.level === "station" ? "#3E5248" : x.level === "feeder" ? "#5F7268" : "#8D9C94";
    s += line(NP(x.node_id), NP(x.parent_id), w, col);
  });
  // sites
  sites.forEach(t => {
    const [a, b] = P(t.x_km, t.y_km), c = CAT[t.category] || "#777";
    const h = `<b>${t.display}</b><br>${t.zone} · ${t.category} · on ${t.bank_id}<br>${t.dc_kwp > 0 ? `${n0(t.dc_kwp, 1)} kWp rooftop solar<br>` : ""}${t.job ? `Flexible load: ${t.job}<br>` : ""}Peak ${n0(t.peak_kw_before, 1)} → ${n0(t.peak_kw_after, 1)} kW (28 days)`;
    const sol = t.dc_kwp > 0 ? `<circle cx="${a}" cy="${b}" r="${t.category === "Home" ? 4.4 : 11}" fill="none" stroke="#F2B705" stroke-width="1.6"/>` : "";
    const mark = t.category === "Home" ? `<circle cx="${a}" cy="${b}" r="2.6" fill="${c}"/>`
      : t.category === "Fertiliser" ? `<rect x="${a - 13}" y="${b - 10}" width="26" height="20" rx="3" fill="${c}"/><rect x="${a + 5}" y="${b - 20}" width="5" height="11" fill="${c}"/>`
      : `<rect x="${a - 7}" y="${b - 7}" width="14" height="14" rx="${t.category === "Mall" ? 3 : 1}" fill="${c}"/>`;
    s += `<g class="cm-h"${tip(h)}>${sol}${mark}<circle cx="${a}" cy="${b}" r="${t.category === "Home" ? 6 : 14}" fill="transparent"/></g>`;
  });
  // transformers (banks), feeders, substations, grid point
  n.nodes.forEach(x => {
    const [a, b] = NP(x.node_id), r = x.run, L = lv(x);
    if (x.level === "bank"){
      const rad = Math.max(6, Math.min(13, 2.2 * Math.sqrt(x.firm_kva / 10)));
      const h = `<b>Transformer ${x.node_id}</b><br>${n0(x.firm_kva)} kVA · ${x.sites} site${x.sites > 1 ? "s" : ""} · ${Object.entries(x.categories).map(([c, v]) => `${v} ${({Home:"home", Mall:"mall", Office:"office", Fertiliser:"fertiliser plant"})[c] || c.toLowerCase()}${v > 1 ? "s" : ""}`).join(", ")}<br>Peak ${n0(r.baseline_peak_kw, 1)} → <b>${n0(r.planned_peak_kw, 1)} kW</b><br>Max loading ${pct(r.baseline_max_loading)} → <b>${pct(r.max_loading)}</b> of rating`;
      s += `<g class="cm-h"${tip(h)}><circle cx="${a}" cy="${b}" r="${rad + 2}" fill="#fff"/><circle cx="${a}" cy="${b}" r="${rad}" fill="${LOAD(L)}"/>
        <path d="M${a - rad * .45} ${b + rad * .15} L${a - rad * .05} ${b - rad * .5} L${a + rad * .05} ${b - rad * .05} L${a + rad * .45} ${b - rad * .1} L${a + rad * .05} ${b + rad * .55} L${a - rad * .05} ${b + rad * .1} Z" fill="#fff"/></g>`;
    } else if (x.level === "feeder"){
      const h = `<b>Feeder ${x.node_id}</b> · ${n0(x.hv_kv)} kV<br>Peak ${n0(r.baseline_peak_kw)} → <b>${n0(r.planned_peak_kw)} kW</b><br>Max loading ${pct(r.baseline_max_loading)} → <b>${pct(r.max_loading)}</b>`;
      s += `<g class="cm-h"${tip(h)}><circle cx="${a}" cy="${b}" r="4.5" fill="#fff" stroke="#5F7268" stroke-width="2"/></g>`;
    } else {
      const big = x.level === "grid", z = big ? 13 : 9;
      const h = `<b>${big ? "Grid substation" : "Substation"} ${x.node_id}</b> · ${n0(x.hv_kv)} kV${big ? ` · ${esc(n.grid_receiving || "")}` : ""}<br>Peak ${n0(r.baseline_peak_kw)} → <b>${n0(r.planned_peak_kw)} kW</b><br>Max loading ${pct(r.baseline_max_loading)} → <b>${pct(r.max_loading)}</b>`;
      s += `<g class="cm-h"${tip(h)}><rect x="${a - z}" y="${b - z}" width="${2 * z}" height="${2 * z}" rx="3" fill="${big ? "#1F5B3F" : "#2F6E50"}" stroke="#fff" stroke-width="2"/>
        <text x="${a}" y="${b + 4}" text-anchor="middle" font-size="${big ? 10 : 8}" font-weight="700" fill="#fff">${big ? "132" : "33"}</text></g>`;
      s += `<text x="${a + z + 5}" y="${b + 4}" font-size="11" fill="#3E5248" font-weight="600">${big ? "Grid substation 132 kV" : x.node_id}</text>`;
    }
  });
  // district labels
  DIST.forEach(([c, name, noun]) => {
    const ss = sites.filter(t => t.category === c); if (!ss.length) return;
    const q = ss.map(t => P(t.x_km, t.y_km)), cx = q.reduce((v, p) => v + p[0], 0) / q.length, cy = q.reduce((v, p) => v + p[1], 0) / q.length;
    const banks = new Set(ss.map(t => t.bank_id)).size, [gx, gy] = NP("GRID-001");
    // put the label beyond the district's outer edge, on the side away from the grid substation
    const dx = cx - gx, dy = cy - gy, d = Math.hypot(dx, dy) || 1, ux = dx / d, uy = dy / d;
    const reach = Math.max(...q.map(p => (p[0] - gx) * ux + (p[1] - gy) * uy)) + (c === "Home" ? 26 : 40);
    let lx = gx + ux * reach, y = gy + uy * reach;
    const anchor = Math.abs(ux) < .35 ? "middle" : ux > 0 ? "start" : "end";
    if (anchor === "middle" && uy < 0) y -= 12; if (anchor === "middle" && uy > 0) y += 6;
    lx = Math.min(W - 10, Math.max(10, lx)); y = Math.min(H - 22, Math.max(16, y));
    const cx_ = lx;
    s += `<text x="${cx_}" y="${y}" text-anchor="${anchor}" font-size="13" font-weight="700" fill="${CAT[c]}" paint-order="stroke" stroke="#F5F8F3" stroke-width="4">${name}</text>
      <text x="${cx_}" y="${y + 14}" text-anchor="${anchor}" font-size="11" fill="#55635B" paint-order="stroke" stroke="#F5F8F3" stroke-width="4">${ss.length > 1 ? `${ss.length} ${noun}` : noun} · ${banks} transformer${banks > 1 ? "s" : ""}</text>`;
  });
  s += `</svg>`;
  box.querySelector(".cm-map").innerHTML = s;
  const banks = n.nodes.filter(x => x.level === "bank"), g = nodes["GRID-001"];
  const amber = banks.filter(x => lv(x) >= .6).length;
  box.querySelector(".cm-now").innerHTML = `<div class="cm-k"><b>${n0(pk(g))} kW</b><span>town peak at the grid substation</span></div>
    <div class="cm-k"><b>${amber} of ${banks.length}</b><span>transformers above 60 % of rating at their peak</span></div>`;
  box.querySelectorAll(".cm-tg button").forEach(b => b.classList.toggle("on", b.dataset.m === MODE));
}

function bindTips(box){
  const tipEl = box.querySelector(".cm-tip"), map = box.querySelector(".cm-map");
  const show = e => { const g = e.target.closest(".cm-h"); if (!g){ tipEl.style.display = "none"; return; }
    const r = map.getBoundingClientRect(); tipEl.innerHTML = g.dataset.t; tipEl.style.display = "block";
    const x = e.clientX - r.left, y = e.clientY - r.top, w = tipEl.offsetWidth;
    tipEl.style.left = `${Math.min(Math.max(4, x + 14), r.width - w - 4)}px`; tipEl.style.top = `${Math.max(4, y - tipEl.offsetHeight - 10)}px`; };
  map.addEventListener("mousemove", show); map.addEventListener("click", show);
  map.addEventListener("mouseleave", () => { tipEl.style.display = "none"; });
}

async function mount(el){
  if (el.querySelector(".citymap")) return;
  const hero = el.querySelector(".hero2"); if (!hero) return;
  try { await load(); } catch(e){ return; }
  if (!DATA.n.nodes || !DATA.pf.sites || el.querySelector(".citymap") || !el.contains(hero)) return;
  const {n, pf} = DATA, cnt = pf.counts || {}, lv = l => n.nodes.filter(x => x.level === l).length, g = n.nodes.find(x => x.level === "grid");
  hero.insertAdjacentHTML("afterend", `<div class="panel citymap"><div class="cm-head"><div><h3>The town: Surya Nagar 300</h3>
      <div class="small muted">Every substation, feeder, transformer and site in the demonstration network. Hover or tap any of them.</div></div>
      <div class="cm-tg" role="group" aria-label="Transformer loading"><button data-m="without">Without SuryaSetu</button><button data-m="with">With SuryaSetu</button></div></div>
    <div class="cm-body"><div class="cm-wrap"><div class="cm-map"></div><div class="cm-tip"></div></div>
      <div class="cm-side"><div class="cm-facts">
        <div><b>${cnt.total || pf.sites.length}</b> sites: ${cnt.Home || 0} homes, ${cnt.Mall || 0} malls, ${cnt.Office || 0} offices, ${cnt.Fertiliser || 0} fertiliser plant</div>
        <div><b>${lv("bank")}</b> transformers on <b>${lv("feeder")}</b> feeders</div>
        <div><b>${lv("station")}</b> substations (33 kV) and <b>1</b> grid substation (132 kV)</div>
        <div><b>${pf.pv ? pf.pv.installations : ""}</b> rooftop solar systems, <b>${pf.pv ? n0(pf.pv.dc_kwp / 1000, 1) : ""} MWp</b></div></div>
        <div class="cm-now mt"></div>
        <div class="cm-leg tiny mt">
          <div><i style="background:#4E9D6B"></i><i style="background:#E9A23B"></i><i style="background:#BE3E3E"></i> transformer at its 28-day peak: below 60 %, 60–80 %, above 80 % of rating</div>
          ${DIST.map(([c, nm]) => `<div><i style="background:${CAT[c]};border-radius:${c === "Home" ? "50%" : "2px"}"></i> ${nm}</div>`).join("")}
          <div><i style="background:none;border:2px solid #F2B705;border-radius:50%"></i> rooftop solar</div>
          <div><i style="background:#1F5B3F"></i> substation · <i style="background:#fff;border:2px solid #5F7268;border-radius:50%"></i> feeder</div></div>
        <a class="btn-lg alt mt" href="#ops/explorer" style="display:inline-block;text-decoration:none">Explore the full network →</a></div></div>
    <div class="tiny muted mt">Hypothetical town: synthetic sites on a fictional plane, distance from the town centre drawn on a square-root scale; lines show which
      transformer feeds which site, not cable routes. Loading is the 28-day maximum in the simulated replay ${esc(n.run_id)}.</div></div>`);
  const box = el.querySelector(".citymap");
  box.querySelectorAll(".cm-tg button").forEach(b => { b.onclick = () => { MODE = b.dataset.m; draw(box); }; });
  draw(box); bindTips(box);
}

const css = document.createElement("style");
css.textContent = `.citymap{margin:4px 0 16px}.citymap .cm-head{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap;margin-bottom:10px}
.citymap .cm-tg{display:inline-flex;border:1px solid var(--line);border-radius:999px;overflow:hidden}.citymap .cm-tg button{border:0;background:transparent;padding:6px 14px;font-size:13px;cursor:pointer;color:var(--fg)}
.citymap .cm-tg button.on{background:var(--green);color:#fff}.citymap .cm-body{display:grid;grid-template-columns:minmax(0,1fr) 270px;gap:16px;align-items:start}
.citymap .cm-wrap{position:relative}.citymap .cm-h{cursor:pointer}.citymap .cm-tip{position:absolute;display:none;pointer-events:none;background:#14261D;color:#fff;font-size:12px;line-height:1.45;padding:8px 10px;border-radius:8px;max-width:280px;box-shadow:0 4px 14px rgba(0,0,0,.2);z-index:5}
.citymap .cm-facts div{font-size:13px;padding:5px 0;border-bottom:1px solid var(--line)}.citymap .cm-k{display:flex;flex-direction:column;padding:6px 0}.citymap .cm-k b{font-size:20px;color:var(--green)}.citymap .cm-k span{font-size:12px;color:var(--muted)}
.citymap .cm-leg div{display:flex;align-items:center;gap:5px;margin:3px 0}.citymap .cm-leg i{display:inline-block;width:11px;height:11px;flex:none}
@media (max-width:1100px){.citymap .cm-body{grid-template-columns:1fr}.citymap .cm-side{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px;align-items:start}.citymap .cm-side>.mt{margin-top:0}}
@media (max-width:700px){.citymap .cm-side{grid-template-columns:1fr}}`;
document.head.appendChild(css);

const orig = SS.pages["start-welcome"];
if (orig) SS.pages["start-welcome"] = async (...a) => { const out = await orig(...a); await mount(a[0]); return out; };
})();
