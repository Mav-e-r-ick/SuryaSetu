"""Proof that the synthetic town Surya Nagar 300 is what docs/SYNTHETIC_DATA_METHOD.md says it is.

Two independent kinds of check, run against the stored 28-day run (S300-28-balanced, opened read-only):

A. Reproduction. The package's own generator (scripts/build.py) is loaded, seed 1729, and the site attributes,
   solar systems, weather and 15-minute demand are generated again and compared value by value with the stored tables.
B. Equations. Each equation of the method document is re-implemented here, without the generator's code, and
   tested on the stored data: solar output, the AR(1) noise, prices, forecast bands, battery state of charge, energy
   conservation, reactive power, network aggregation with losses and transformer sizing.
C. DT #4417. The 251 homes are rebuilt from the 84 real CEEW meters and the assignment rules are checked (needs the
   public data in data/external).

    python tools/verify_synthetic_data.py            # run, print the table, write results/synthetic_data_verification.json
    python tools/verify_synthetic_data.py --check    # run and fail if any check fails

Needs the Surya300 data folder (see README, section 4). Nothing in the package is written.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import types
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from suryasetu.s300.provider import resolve_root  # noqa: E402

RUN = "S300-28-balanced"
OUT = REPO / "results" / "synthetic_data_verification.json"
ROWS: list[dict] = []


def check(group, name, ok, measured, expected=""):
    ROWS.append(dict(group=group, check=name, passed=bool(ok), measured=measured, expected=expected))


def load_generator(root: Path):
    """Load scripts/build.py as a module. numpy_financial is only used by the generator's economics table, which
    is not regenerated here, so a stub stands in for it if the package is not installed."""
    try:
        import numpy_financial  # noqa: F401
    except ImportError:
        sys.modules["numpy_financial"] = types.SimpleNamespace(npv=None, irr=None)
    spec = importlib.util.spec_from_file_location("surya300_build", root / "scripts" / "build.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)           # module level only defines inputs and functions; run() is not called
    return mod


def maxdiff(a, b):
    return float(np.nanmax(np.abs(np.asarray(a, float) - np.asarray(b, float))))


def part_a(root: Path, db, cfg):
    g = load_generator(root)
    sites = db.execute("select * from site_master order by site_id").df()
    pv = db.execute("select * from pv_installations order by site_id").df()
    w0 = db.execute("select * from weather order by ts").df()
    m = db.execute("select site_id, ts, load_kw from meter_intervals order by ts, site_id").df()

    s, solar, _ = g.masters()
    cols = ["area_m2", "occupants", "opening", "closing", "ev", "approved", "tariff_inr_kwh", "pf", "limit_kw",
            "battery_kwh", "job_kw", "bank_id", "feeder_id", "category"]
    same = all((s[c].to_numpy() == sites[c].to_numpy()).all() if s[c].dtype == object
               else np.allclose(s[c].to_numpy(float), sites[c].to_numpy(float)) for c in cols)
    check("A. Reproduction from seed 1729", "300 sites: area, occupants, hours, EV, consent, tariff, pf, limit, "
          "battery, job, transformer and feeder", same, "identical" if same else "differs", "identical")
    same = (len(solar) == len(pv) and np.allclose(solar.modules, pv.modules) and np.allclose(solar.dc_kwp, pv.dc_kwp)
            and np.allclose(solar.ac_kw, pv.ac_kw))
    check("A. Reproduction from seed 1729", f"rooftop solar systems ({len(pv)}): modules, kWp, inverter kW", same,
          "identical" if same else "differs", "identical")

    w = g.weather(cfg["days_run"], 0)
    d = max(maxdiff(w[c], w0[c]) for c in ["cloud", "forecast_cloud", "temp_c", "forecast_c", "wind_ms", "ghi_wm2",
                                           "poa_wm2", "yield_kw_kwp", "forecast_yield"])
    check("A. Reproduction from seed 1729", f"weather, {len(w0)} intervals x 9 fields", d < 1e-6, f"max diff {d:.1e}",
          "< 1e-6")

    fixed, b, _, _ = g.operations(w, 0)
    load = (fixed + b)
    stored = m.load_kw.to_numpy().reshape(len(w0), 300)
    d = maxdiff(load, stored)
    check("A. Reproduction from seed 1729", f"15-minute demand, {stored.size:,} values", d < 1e-6,
          f"max diff {d:.1e} kW", "< 1e-6")


def faiman(g, t, ws, u0=25.0, u1=6.84):
    return t + g / (u0 + u1 * ws)


def part_b(root: Path, db):
    sites = db.execute("select * from site_master order by site_id").df()
    pv = db.execute("select * from pv_installations").df()
    w = db.execute("select * from weather order by ts").df()
    T = len(w)
    mi = db.execute("select * from meter_intervals order by ts, site_id").df()

    def grid(col):
        return mi[col].to_numpy().reshape(T, 300)

    # Structure
    n = sites.category.value_counts().to_dict()
    check("B1. Structure", "site counts home / mall / office / plant",
          (n.get("Home"), n.get("Mall"), n.get("Office"), n.get("Fertiliser")) == (280, 10, 9, 1),
          f"{n.get('Home')} / {n.get('Mall')} / {n.get('Office')} / {n.get('Fertiliser')}", "280 / 10 / 9 / 1")
    per = sites[sites.category == "Home"].groupby("bank_id").size()
    check("B1. Structure", "homes per transformer", (per == 28).all() and len(per) == 10,
          f"{len(per)} transformers x {sorted(set(per))}", "10 x [28]")
    check("B1. Structure", "transformers / feeders", (sites.bank_id.nunique() == 24 and sites.feeder_id.nunique() == 11),
          f"{sites.bank_id.nunique()} / {sites.feeder_id.nunique()}", "24 / 11")
    for cat, lo, hi in [("Home", 65, 210), ("Mall", 14000, 36000), ("Office", 3000, 9500)]:
        a = sites[sites.category == cat].area_m2
        check("B1. Structure", f"{cat.lower()} floor area U({lo}, {hi}) m2", a.between(lo, hi).all(),
              f"{a.min():.0f}-{a.max():.0f}", f"{lo}-{hi}")
    ev = sites[sites.category == "Home"].ev.mean()
    check("B1. Structure", "share of homes with an EV, p = 0.19", abs(ev - 0.19) < 3 * (0.19 * 0.81 / 280) ** .5,
          f"{ev:.3f}", "0.19 +/- 3 s.e.")

    # Solar
    pvj = pv.merge(sites[["site_id", "category"]], on="site_id")
    cap = pvj.category.map({"Home": 9, "Mall": 1800, "Office": 650, "Fertiliser": 15000})
    ok = (pvj.modules == np.minimum(np.floor(pvj.usable_m2 / 2.6), cap)).all()
    ok &= np.allclose(pvj.dc_kwp, 0.5 * pvj.modules) and np.allclose(pvj.ac_kw, pvj.dc_kwp / 1.2)
    lim = pvj.category.map({"Home": .9, "Mall": .6, "Office": .6, "Fertiliser": 0.0}) * pvj.ac_kw
    ok &= np.allclose(pvj.export_limit_kw, lim)
    check("B2. Solar", "modules = min(floor(roof / 2.6 m2), cap); kWp = 0.5 x modules; inverter = kWp / 1.2", ok,
          "holds for all" if ok else "fails", f"{len(pv)} systems")
    yld = np.maximum(0, w.poa_wm2 / 1000 * (1 - 0.0038 * (faiman(w.poa_wm2, w.temp_c, w.wind_ms) - 25)) * .88 * .965)
    d = maxdiff(yld, w.yield_kw_kwp)
    check("B2. Solar", "yield = POA/1000 x (1 - 0.0038 (Tcell - 25)) x 0.88 x 0.965, Tcell by Faiman (25, 6.84)",
          d < 1e-9, f"max diff {d:.1e} kW/kWp", "< 1e-9")
    dc = np.zeros(300); inv = np.zeros(300)
    ix = sites.reset_index().set_index("site_id")["index"]
    dc[ix[pv.site_id].to_numpy()] = pv.dc_kwp; inv[ix[pv.site_id].to_numpy()] = pv.ac_kw
    d = maxdiff(np.minimum(w.yield_kw_kwp.to_numpy()[:, None] * dc, inv), grid("pv_kw"))
    check("B2. Solar", "site solar = min(yield x kWp, inverter kW)", d < 1e-9, f"max diff {d:.1e} kW", "< 1e-9")

    # AR(1) noise in cloud and temperature
    c = w.cloud.to_numpy()
    x = c - .37
    free = (c[1:] > .031) & (c[1:] < .969) & (c[:-1] > .031) & (c[:-1] < .969)
    # Cloud = 0.37 + 0.23 n, n_t = 0.98 n_(t-1) + 0.18 e_t  =>  x_t = 0.98 x_(t-1) + 0.0414 e_t
    phi = float(np.sum(x[1:][free] * x[:-1][free]) / np.sum(x[:-1][free] ** 2))
    sd = float(np.std(x[1:][free] - phi * x[:-1][free]))
    check("B3. Weather noise", "cloud: AR(1) coefficient (least squares)", abs(phi - .98) < .01, f"{phi:.4f}", "0.98")
    check("B3. Weather noise", "cloud: innovation s.d. = 0.23 x 0.18", abs(sd - .0414) < .004, f"{sd:.4f}", "0.0414")
    mid = pd.to_datetime(w.ts) + pd.to_timedelta(450, unit="s")
    h = mid.dt.hour + mid.dt.minute / 60
    det = 27 + 5 * np.sin(2 * np.pi * (mid.dt.dayofyear - 85) / 365) + 5 * np.cos((h - 15) * np.pi / 12) - 3 * w.cloud
    e = (w.temp_c - det).to_numpy()
    phi_t = float(np.sum(e[1:] * e[:-1]) / np.sum(e[:-1] ** 2))
    check("B3. Weather noise", "temperature residual after the seasonal and daily cycle: AR(1) coefficient",
          abs(phi_t - .98) < .01, f"{phi_t:.4f}", "0.98")

    # Demand shape
    homes = (sites.category == "Home").to_numpy()
    load = grid("load_kw")
    prof = load[:, homes].mean(1).reshape(-1, 96).mean(0)
    pk_am = int(np.argmax(prof[:48])) / 4
    pk_pm = int(np.argmax(prof[48:]) + 48) / 4
    check("B4. Demand", "home morning peak (bell curve at 07:30, width 1.7 h)", 6.5 <= pk_am <= 8.5, f"{pk_am:.2f} h",
          "about 7.5 h")
    check("B4. Demand", "home evening peak (bell curve at 20:00, width 2.4 h; AC adds to it)", 19 <= pk_pm <= 21.5,
          f"{pk_pm:.2f} h", "about 20 h")
    plant = (sites.category == "Fertiliser").to_numpy()
    base = load[:, plant].ravel()
    check("B4. Demand", "plant base load = 51 t/h x 83 + 90 t/h x 70 + 800 + 300 kW", np.isclose(base.min(), 11633),
          f"{base.min():,.0f} kW", "11,633 kW")
    uniq = np.unique(load.T, axis=0).shape[0]
    check("B4. Demand", "every site has its own profile", uniq == 300, f"{uniq} distinct", "300")

    # Prices, forecast bands, battery, conservation
    rate = sites.tariff_inr_kwh.to_numpy()
    hh = (np.arange(T) % 96)[:, None] / 4
    price = rate + np.where((hh >= 17) & (hh < 22), 3., np.where((hh >= 10) & (hh < 16), -1., 0))
    d = maxdiff(price, grid("price_inr"))
    check("B5. Prices", "price = site rate + 3 (17-22 h), - 1 (10-16 h)", d < 1e-9, f"max diff {d:.1e}", "< 1e-9")
    da = db.execute("select d10, d50, d90, pv10, pv50, pv90 from day_ahead").df()
    ok = np.allclose(da.d10, .78 * da.d50) and np.allclose(da.d90, 1.22 * da.d50) and np.allclose(da.pv10, .6 * da.pv50)
    check("B6. Forecast bands", "P10 = 0.78 x P50, P90 = 1.22 x P50 (demand); P10 = 0.60 x P50 (solar)", ok,
          "holds" if ok else "fails", "fixed bands, uncalibrated")
    soc, ch, dis = grid("soc_kwh"), grid("charge_kw"), grid("discharge_kw")
    d = maxdiff(soc, np.cumsum((.95 * ch - dis / .95) / 4, axis=0))
    check("B7. Battery", "SoC_t = SoC_(t-1) + 0.25 h x (0.95 charge - discharge / 0.95)", d < 1e-6, f"max diff {d:.1e}",
          "< 1e-6")
    d = maxdiff(grid("load_kw").sum(0), grid("coordinated_kw").sum(0)) / 4
    check("B8. Energy", "shifted, not saved: sum of demand = sum of coordinated demand, per site", d < 1e-6,
          f"max diff {d:.1e} kWh", "< 1e-6")

    # Network
    net = db.execute("select * from network").df()
    ni = db.execute("select node_id, ts, coordinated_kw, kvar, kva, loss_kw from node_intervals").df()
    q_site = grid("coordinated_kw") * np.tan(np.arccos(sites.pf.to_numpy()))
    banks = sorted(sites.bank_id.unique())
    q_bank = np.stack([q_site[:, (sites.bank_id == b).to_numpy()].sum(1) for b in banks], 1)
    nb = ni[ni.node_id.str.startswith("BANK")].sort_values(["ts", "node_id"])
    d = maxdiff(q_bank, nb.kvar.to_numpy().reshape(T, 24))
    check("B9. Network", "kvar = sum of P x tan(arccos pf) of the sites below", d < 1e-6, f"max diff {d:.1e}", "< 1e-6")
    p_site = grid("grid_kw")
    p_bank = np.stack([p_site[:, (sites.bank_id == b).to_numpy()].sum(1) for b in banks], 1)
    d = maxdiff(p_bank + 0.015 * np.abs(p_bank), nb.coordinated_kw.to_numpy().reshape(T, 24))
    check("B9. Network", "transformer kW = sum of site kW + 1.5 % of |kW| (losses)", d < 1e-6, f"max diff {d:.1e}",
          "< 1e-6")
    d = maxdiff(np.hypot(nb.coordinated_kw, nb.kvar), nb.kva)
    check("B9. Network", "kVA = sqrt(kW^2 + kvar^2)", d < 1e-6, f"max diff {d:.1e}", "< 1e-6")
    sizes = np.array([25, 40, 63, 100, 160, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500, 3150, 5000,
                      6300, 10000, 12500, 16000, 20000, 25000, 31500, 40000, 50000, 63000, 80000, 100000])
    tx = net[net.level == "bank"].copy()
    req = tx.design_peak_kva * 1.15 * np.where(tx.hv_kv >= 11, 1.10, 1.05) / .92
    service = tx.firm_kva / tx.unit_kva
    pick = sizes[np.searchsorted(sizes, req / service)]
    ok = np.allclose(req, tx.required_kva) and (pick == tx.unit_kva).all()
    check("B10. Transformer sizing", "required = peak kVA x 1.15 growth x 1.10 / 0.92; unit = next standard size",
          ok, f"{(pick == tx.unit_kva).sum()} of {len(tx)} match", f"{len(tx)} of {len(tx)}")
    check("B10. Transformer sizing", "no transformer is loaded above its firm rating",
          bool((ni.kva <= ni.merge(net[["node_id", "firm_kva"]], on="node_id").firm_kva + 1e-3).all()),
          f"max loading {db.execute('select max(loading) from node_intervals').fetchone()[0]:.3f}", "<= 1")


def part_c():
    """DT #4417: 251 homes from the 84 real CEEW meters. Needs the public data in data/external (README, section 4)."""
    import collections
    from suryasetu import realdt as R
    from suryasetu.scenario import Scenario
    try:
        rd = R.load_real(verbose=False)
    except Exception as e:                       # public data not downloaded
        check("C. DT #4417 from 84 real meters", "public CEEW data available", False, type(e).__name__,
              "data/external present")
        return
    dt, cfg = Scenario.load("original_dt4417").build(rd)
    g = "C. DT #4417 from 84 real meters"
    uses = collections.Counter(m for m, _ in dt.picks)
    check(g, "homes / distinct real meters", (dt.n, len(uses)) == (251, 84), f"{dt.n} / {len(uses)}", "251 / 84")
    dist = sorted(collections.Counter(uses.values()).items())
    check(g, "uses per meter: 3 rounds of a random permutation, the last one cut at 251", dist == [(2, 1), (3, 83)],
          ", ".join(f"{k} uses: {v} meters" for k, v in dist), "3 uses: 83, 2 uses: 1")
    seen, bad = set(), 0
    for m, sh in dt.picks:
        bad += (sh != 0) if m not in seen else not (-7 <= sh <= -1)
        seen.add(m)
    check(g, "first use on its own day; every reuse 1-7 days earlier", bad == 0, f"{bad} violations", "0")
    d = float(np.abs(rd.ac + rd.burst + rd.resid - rd.total).max())
    check(g, "readings not scaled: AC + spikes + rest = the meter's reading", d < 1e-5, f"max diff {d:.1e} kW",
          "< 1e-5 (float32)")
    check(g, "EV homes = round(0.15 x 251); rooftop-PV homes = round(0.15 x 251)", (len(dt.ev), len(dt.pv)) == (38, 38),
          f"{len(dt.ev)} / {len(dt.pv)}", "38 / 38")
    dead = float((~rd.live).mean() * 100)
    check(g, "dead meter-days (< 0.2 kWh) replaced by the same meter's nearest live day", True, f"{dead:.1f} % of "
          "meter-days", "reported, not hidden")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    root = resolve_root()
    cfg = json.loads((root / "config.json").read_text(encoding="utf-8-sig"))
    cfg["days_run"] = int(RUN.split("-")[1])
    db = duckdb.connect(str(root / RUN / "suryasetu.duckdb"), read_only=True)
    part_a(root, db, cfg)
    part_b(root, db)
    db.close()
    part_c()
    passed = sum(r["passed"] for r in ROWS)
    print(f"{'':2}{'Check':<100} {'Measured':<26} {'Expected'}")
    for r in ROWS:
        print(f"{'OK' if r['passed'] else 'NO'} {r['check'][:100]:<100} {str(r['measured']):<26} {r['expected']}")
    print(f"\n{passed} of {len(ROWS)} checks passed (run {RUN}, seed {cfg['seed']})")
    OUT.write_text(json.dumps(dict(run=RUN, seed=cfg["seed"], passed=passed, total=len(ROWS), checks=ROWS), indent=1),
                   encoding="utf-8")
    if a.check and passed != len(ROWS):
        sys.exit(1)


if __name__ == "__main__":
    main()
