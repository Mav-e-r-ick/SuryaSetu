"""
Record the judge demonstration as a captioned screen video (no audio), following docs/judge/JUDGE_DEMO_SCRIPT.md.

    python tools/fullsite_serve.py --public-safe --port 7860 &
    python tools/record_demo_video.py http://127.0.0.1:7860 out_dir
    -> out_dir/SuryaSetu_demo.webm  (convert: ffmpeg -i in.webm -c:v libx264 -pix_fmt yuv420p -crf 22 out.mp4)

Caption values are the backend values in docs/judge/DEMO_RESULTS.md for run 2bdbb2a7df23e367; the script checks that the
browser reaches that run before it captions the results.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:7860"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "demo_video")
W, H = 1440, 810
JUDGE = "2bdbb2a7df23e367"

CSS = """
#capbar{position:fixed;left:0;right:0;bottom:0;z-index:99999;pointer-events:none;background:rgba(15,40,28,.92);color:#fff;
 font:500 21px/1.35 system-ui,Segoe UI,Arial,sans-serif;padding:14px 28px 16px;border-top:3px solid #E98A2B}
#capbar b{color:#FFD9A8;font-weight:700}
#capstep{display:block;font-size:14px;letter-spacing:.08em;text-transform:uppercase;color:#9FD3B4;margin-bottom:3px}
#card{position:fixed;inset:0;z-index:100000;background:#0F4A2E !important;color:#fff;display:flex;flex-direction:column;
 justify-content:center;padding:0 120px;font:400 24px/1.45 system-ui,Segoe UI,Arial,sans-serif}
#card .vt{font-size:64px;margin:0 0 12px;font-weight:800;color:#fff !important}
#card .vs{font-size:28px;color:#FFD9A8 !important;margin-bottom:28px}
#card .vn{font-size:20px;color:#CFE6D8 !important;max-width:1100px;background:none !important;border:0 !important;padding:0 !important}
"""


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": W, "height": H}, record_video_dir=str(OUT),
                            record_video_size={"width": W, "height": H})
        pg = ctx.new_page()
        pg.goto(BASE + "/#sim/city")
        pg.add_style_tag(content=CSS)

        def card(title, sub, note, secs):
            pg.evaluate("""([t,s,n]) => { let c=document.getElementById('card'); if(!c){c=document.createElement('div');c.id='card';
                document.body.appendChild(c);} c.innerHTML=`<div class=vt>${t}</div><div class=vs>${s}</div><div class=vn>${n}</div>`;
                c.style.display='flex'; }""", [title, sub, note])
            time.sleep(secs)
            pg.evaluate("document.getElementById('card').style.display='none'")

        def cap(step, html, secs=6):
            pg.evaluate("""([s,h]) => { let c=document.getElementById('capbar'); if(!c){c=document.createElement('div');c.id='capbar';
                document.body.appendChild(c);} c.innerHTML=`<span id=capstep>${s}</span>${h}`; c.style.visibility='visible'; }""", [step, html])
            time.sleep(secs)

        def go(h, wait=3):
            pg.evaluate("(()=>{const c=document.getElementById('capbar'); if(c) c.style.visibility='hidden';})()")
            pg.evaluate(f"location.hash='{h}'")
            time.sleep(wait)
            pg.evaluate("window.scrollTo(0,0)")

        def scroll_to(text, wait=1.0):
            try:
                pg.locator(f"text={text}").first.scroll_into_view_if_needed(timeout=4000)
                pg.evaluate("window.scrollBy(0,-90)")
            except Exception:                                    # noqa: BLE001
                pass
            time.sleep(wait)

        card("SuryaSetu", "Moving flexible demand into solar hours, within distribution-network limits",
             "Team Aura, IIT Mandi · Yuva Yodha Energy Tech Hackathon 2026<br><br>"
             "A simulation on a historical-data-driven representative distribution network. Household loads are recorded "
             "CEEW smart-meter profiles; the network, appliances, participation and contracts are modelled. "
             "Not a real city, a DISCOM network or a deployment.", 7)
        pg.wait_for_function("window.SS && !SS.state.booting", timeout=180000)
        go("sim/city", 4)
        cap("1 · City & Grid Explorer", "A <b>representative synthetic network</b>: substation SS-1, three primary feeders, "
            "the residential feeder FDR-01, 408 homes, a hospital, industry, commerce, water pumping, an EV depot and a battery.", 8)
        try:
            pg.click("text=Single-line network", timeout=5000)
            cap("2 · Network hierarchy", "Grid supply → SS-1 → primary feeders → FDR-01 → transformers DT-01, DT-02, DT-03. "
                "Each rated asset has a loading limit.", 6)
            pg.click("text=City map", timeout=5000)
        except Exception:                                        # noqa: BLE001
            pass
        pg.evaluate("SS.state.sel='DT-02'; SS.render()")
        cap("3 · Residential transformer DT-02", "DT-02 serves <b>128 homes</b>. In the unmanaged case the residential feeder "
            "FDR-01 is overloaded late in the evening (93.3 kWh above its limit).", 7)
        go("customer/app", 2)
        pg.wait_for_selector("[data-tab=equip]", timeout=180000)          # the household view has finished loading
        time.sleep(1)
        if pg.query_selector("#startDemo"):
            cap("4 · Customer app", "Start the <b>feasibility-first plan</b>: network limits first, then service, energy and cost. "
                "88 % household participation is an <b>assumed scenario</b>.", 4)
            pg.click("#startDemo")
            pg.wait_for_function("SS.activeRun() && SS.activeRun().config.mode==='feasibility_first'", timeout=240000)
            pg.wait_for_selector("[data-tab=equip]", timeout=180000)
            time.sleep(2)
        assert pg.evaluate("SS.activeRun().run_id") == "435bc0ee21aaf4c7"
        pg.click("[data-tab=equip]")
        cap("5 · Modelled household (DT-02, home 48)", "Equipment, ratings, normal times and permitted windows. "
            "This is a <b>modelled</b> customer, not a real one.", 7)
        pg.click("[data-tab=rec]")
        time.sleep(3)
        scroll_to("Water pump")
        win = pg.evaluate("(document.body.innerText.match(/recommends moving that operation to ([0-9:–\\-]+)/)||[])[1] || ''")
        assert win, "recommended window not found on the Advice tab"
        cap("6 · Recommendation", "Her water pump normally runs partly in the evening. Before her decision, SuryaSetu "
            f"recommends moving it to <b>{win}</b>, when DAM prices are lower and local solar is higher.", 9)
        pg.click("[data-dec=accept][data-k=pump]")
        cap("7 · She accepts", "Accepting becomes a run setting. The backend <b>re-optimises the whole site</b> with her decision…", 2)
        pg.wait_for_function("(SS.activeRun().config.customer_decisions||[]).some(d=>d.kind==='pump' && d.decision==='accept')",
                             timeout=240000)
        rid = pg.evaluate("SS.activeRun().run_id")
        assert rid == JUDGE, rid
        time.sleep(2)
        pg.evaluate("window.scrollTo(0,0)")
        cap("8 · New backend run", f"Active run <b>{rid}</b> · plan status <b>FEASIBLE</b>. Re-optimised with her decision, "
            "the pump runs 13:00–14:00 and 14:30–14:45. Every page now reads this run.", 8)
        go("customer/plan", 5)
        cap("9 · Feasibility & plan", "<b>10 of 10</b> hard checks pass; all 15 rated assets within limits in all 96 intervals. "
            "FDR-01 overload <b>93.3 → 0.0 kWh</b>.", 7)
        scroll_to("Energy accounting", 1)
        cap("10 · Energy accounting", "1,610 kWh <b>shifted</b> · 808 kWh removed 18:00–23:00 · 977 kWh added 09:00–17:00 · "
            "net <b>+1.7 kWh</b>. Shifted energy is not saved energy.", 8)
        go("re/procurement", 7)
        cap("11 · Procurement", "Market-position benefit <b>₹4,632/day</b> (assumed contracts); gross procurement-cost reduction "
            "<b>₹4,073/day</b>. Two separate measures, never added. Trading profit: <b>not computed</b>.", 9)
        go("customer/app", 4)
        pg.click("[data-tab=reward]")
        cap("12 · Customer reward", "Paid only for <b>verified evening kWh</b>: her pump earns ₹0.92; the programme pays ₹1,542 "
            "at full delivery, within a ₹1,720 cap.", 8)
        go("impact/carbon", 6)
        cap("13 · Carbon, two methods", "Average factor (CEA 0.710 t/MWh): <b>+1.2 kg CO₂/day</b>. Time-specific grid mix: "
            "<b>−147 kg CO₂/day</b>. Neither is marginal; avoided curtailment is not computed.", 9)
        go("customer/discom", 7)
        cap("14 · DISCOM view, all deliver (R100)", "No overload anywhere; procurement benefit as planned.", 6)
        pg.select_option("#dScen", "R25")
        time.sleep(4)
        cap("15 · Only a quarter deliver (R25)", "The feeder overloads again: <b>65.6 kWh</b> above its limit.", 7)
        pg.select_option("#dScen", "ACCEPT_FAIL")
        time.sleep(4)
        cap("16 · Everyone accepts, nobody delivers", "Overload back to <b>93.3 kWh</b>; 1,607 kWh bought in the real-time market; "
            "benefit <b>−₹395/day</b>. A plan is only as good as delivery.", 8)
        go("re/risk", 8)
        cap("17 · Delivery risk", "Eleven non-delivery scenarios for the same run, each re-checked against every network limit.", 7)
        pg.evaluate("document.getElementById('capbar').style.display='none'")
        card("What this shows", "Flexible demand can relieve the network and lower procurement cost, if enough customers deliver",
             "Limits: synthetic network · modelled appliances · assumed 88 % participation · one reference day · "
             "no live control or physical transformer.<br><br>Next: a pilot to measure real participation, delivery and "
             "transformer loading.<br><br>github.com/Mav-e-r-ick/SuryaSetu", 8)
        v = pg.video.path()
        ctx.close()
        b.close()
    Path(v).rename(OUT / "SuryaSetu_demo.webm")
    print(OUT / "SuryaSetu_demo.webm")


if __name__ == "__main__":
    main()
