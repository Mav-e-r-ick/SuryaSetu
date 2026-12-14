"""
Capture the judge demonstration screenshots from a running server, in JUDGE_DEMO_SCRIPT order.

    python tools/fullsite_serve.py --public-safe &      # in another terminal
    python tools/judge_screenshots.py [http://127.0.0.1:8095] [docs/judge/screenshots]

Writes NN_<step>.png (desktop 1,360 px, plus two at 390 px) and prints the active run ID at each step, so the index
can confirm that every page read the same run.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8095"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "docs/judge/screenshots")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    log = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1360, "height": 900}, device_scale_factor=1)
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(BASE + "/#sim/city")
        pg.wait_for_function("window.SS && !SS.state.booting", timeout=180000)
        n = [0]

        def shot(name, wait=4, full=False):
            time.sleep(wait)
            pg.evaluate("window.scrollTo(0,0)")
            n[0] += 1
            f = OUT / f"{n[0]:02d}_{name}.png"
            pg.screenshot(path=str(f), full_page=full)
            rid = pg.evaluate("SS.activeRun() ? SS.activeRun().run_id : null")
            log.append((f.name, rid))
            print(f.name, rid, flush=True)

        def go(h, wait=5, name=None, full=False):
            pg.evaluate(f"location.hash='{h}'")
            shot(name or h.replace("/", "_"), wait, full)

        # 1-4 network
        go("sim/city", 6, "city_explorer")
        try:
            pg.click("text=Single-line network", timeout=5000)
            shot("single_line_network", 4)
            pg.click("text=City map", timeout=5000)
        except Exception as e:                      # noqa: BLE001
            print("single-line toggle:", e)
        pg.evaluate("SS.state.sel='DT-02'; SS.render()")
        shot("dt02_selected", 5)
        # 5-11 customer
        pg.evaluate("location.hash='customer/app'")
        time.sleep(4)
        if pg.query_selector("#startDemo"):
            pg.click("#startDemo")
            pg.wait_for_function("SS.activeRun() && SS.activeRun().config.mode==='feasibility_first'", timeout=240000)
        time.sleep(6)
        pg.click("[data-tab=equip]")
        shot("app_equipment", 6)
        pg.click("[data-tab=rec]")
        shot("app_advice_before", 8, full=True)
        pg.click("[data-dec=accept][data-k=pump]")
        pg.wait_for_function("(SS.activeRun().config.customer_decisions||[]).some(d=>d.kind==='pump' && d.decision==='accept')",
                             timeout=240000)
        shot("app_after_accept", 10)
        go("customer/plan", 8, "feasibility_plan", full=True)
        go("re/procurement", 10, "market_procurement")
        pg.evaluate("location.hash='customer/app'")
        time.sleep(6)
        pg.click("[data-tab=reward]")
        shot("app_rewards", 8)
        go("impact/carbon", 8, "carbon")
        go("customer/discom", 10, "discom_r100")
        pg.select_option("#dScen", "R25")
        shot("discom_r25", 10)
        pg.select_option("#dScen", "ACCEPT_FAIL")
        shot("discom_accept_fail", 10)
        go("re/risk", 12, "non_delivery_table", full=True)
        go("sim/reliability", 8, "grid_reliability")
        go("impact/energy", 8, "energy_impact")
        go("impact/pitch", 8, "pitch_vs_evidence")
        pg.set_viewport_size({"width": 390, "height": 844})
        go("customer/app", 8, "mobile_customer_app")
        go("customer/discom", 8, "mobile_discom")
        b.close()
    rids = {r for _, r in log[4:]}
    print("pages after the decision read run(s):", rids, "errors:", errs[:5])
    return log


if __name__ == "__main__":
    main()
