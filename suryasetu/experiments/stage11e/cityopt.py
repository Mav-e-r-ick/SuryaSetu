"""
Simultaneous complete-city dispatch LP (orchestration layer; no new simulator).

Players (controllable groups): residential DT-01 / DT-02 / DT-03 (Engine 2 household devices), IND-1, COM-1, HOS-1,
WTR-1, DEP-1, BESS-1. A group that is not a player keeps today's control (unmanaged, expected conditions) as a fixed
load. Rooftop and facility PV are generation present in every case (not controllable).

Device and store models are the EXISTING ones:
  facility stores   suryasetu.city_opt._add_store (inventory, ramp, quota, recovery, EV departure, battery SoC and
                    efficiency, protected loads fixed) - imported, unchanged (including its 5 % planning reserve)
  household devices Engine 2 'svc' AC and pump stores (cap, borrow, decay, never switched on when the household's AC is
                    off: only_when_on) and EV sessions (availability mask, same energy) - same physics as
                    simulate.physics; terminal store >= start (no emptier end state)
Network: every rated asset of the Stage 11E hierarchy (network.limits_kw) constrains the active-power flow through it
in both directions; flow = fixed leaves below it + every controllable component below it.

Lexicographic objective (no arbitrary weights):
  L1  minimise total network violation energy (slack on network limits only; service constraints have no slack)
  L2  the requested objective: 'cost' (wholesale procurement at a MARKET price + battery wear), 'peak' (SS-1 peak),
      or 'cost' with an SS-1 peak cap (Pareto)
  L3  for 'peak': minimise cost at the optimal peak; for 'cost_pv': minimise PV export at the optimal cost (+0.1 %)
  every stage carries an EPS energy tie-break so no gratuitous losses are scheduled.
"""
from __future__ import annotations

import time

import numpy as np

from suryasetu import city_opt as CO
from suryasetu import sectors as S
from suryasetu.feeder_opt import _solve
from suryasetu.optimiser import LP

from . import BLOCKS, DT_H
from . import inputs as IN
from . import network as NW

PLAYERS = ("DT-01", "DT-02", "DT-03", "IND-1", "COM-1", "HOS-1", "WTR-1", "DEP-1", "BESS-1")
RES = ("DT-01", "DT-02", "DT-03")
SECTOR_OF = {"DT-01": "residential", "DT-02": "residential", "DT-03": "residential", "IND-1": "industrial",
             "COM-1": "commercial", "HOS-1": "institutional", "WTR-1": "municipal", "DEP-1": "transport",
             "BESS-1": "bess"}
EPS = 1e-4
TOL = 1e-6


class OptError(RuntimeError):
    pass


def _market(price):
    if getattr(price, "kind", None) == "RETAIL_TARIFF":
        raise OptError("procurement objective needs a wholesale market price, not a retail tariff")
    return np.asarray(getattr(price, "price", price), float)


def _add_household_device(lp, d):
    b = np.asarray(d["base_kw"], float)
    pr = d["params"]
    T = BLOCKS
    if d["kind"] == "ac":
        on = (b > 0) if pr.get("only_when_on") else np.ones(T, bool)
        ub = np.where(on, np.maximum(d["p_max"], b), 0.0)
        p = lp.var(T, 0.0, ub)
        u = lp.var(T, 0.0, pr["cap"])
        w = lp.var(T, 0.0, pr.get("borrow", 0.0))
        keep = 1 - pr["loss"]
        lp.eq([u[:1], w[:1], p[:1]], [1.0, -1.0, -DT_H], -b[:1] * DT_H)
        lp.eq([u[1:], w[1:], p[1:], u[:-1], w[:-1]], [1.0, -1.0, -DT_H, -keep, 1.0], -b[1:] * DT_H)
        lp.le([u[-1:], w[-1:]], [-1.0, 1.0], [0.0])
        return dict(p=p, s=(u, w), base=b, kind="ac")
    if d["kind"] in ("pump", "geyser"):
        av = np.asarray(pr.get("avail", np.ones(T)), float) > 0
        ub = np.where(av | (b > 0), np.maximum(d["p_max"], b), 0.0)
        p = lp.var(T, 0.0, ub)
        s = lp.var(T, 0.0, pr.get("cap", 0.0))
        keep = 1 - pr.get("loss", 0.0)
        lp.eq([s[:1], p[:1]], [1.0, -DT_H], -b[:1] * DT_H)
        lp.eq([s[1:], p[1:], s[:-1]], [1.0, -DT_H, -keep], -b[1:] * DT_H)
        return dict(p=p, s=s, base=b, kind=d["kind"])
    if d["kind"] == "ev":
        av = (np.asarray(pr.get("avail", np.ones(T)), float) > 0) | (b > 0)
        p = lp.var(T, 0.0, np.where(av, max(d["p_max"], float(b.max())), 0.0))
        lp.eq([p[i:i + 1] for i in range(T)], [DT_H] * T, [float(b.sum() * DT_H)])     # same energy, one row
        return dict(p=p, base=b, kind="ev", avail=av)
    return None


class CityProblem:
    def __init__(self, inp: IN.CityInputs, players, limits=None, wear_rs_kwh=0.0, network=True, match_terminal=True,
                 store_adder=None):
        bad = set(players) - set(PLAYERS)
        if bad:
            raise OptError(f"unknown players {bad}")
        self.inp, self.players, self.net = inp, frozenset(players), inp.net
        self.lims = NW.limits_kw(self.net) if limits is None else limits
        self.network = network
        self.wear = wear_rs_kwh
        self.match_terminal = match_terminal      # False only for the mutation test (depleted-inventory fault)
        # optional replacement for city_opt._add_store(lp, st, price, w_dev, cost_on=False) (full-site demonstrator);
        # None = the reviewed Stage 11E behaviour, unchanged
        self.store_adder = store_adder
        self._build()

    def _build(self):
        inp, net = self.inp, self.net
        lp = LP()
        const = {aid: np.zeros(BLOCKS) for aid in net.order}
        terms = {}                         # leaf -> list of (idx array, coef)
        comps = []                         # component records for extraction
        unm = IN.unmanaged_leaves(inp)
        fixed_leaf = {k: np.zeros(BLOCKS) for k in unm}
        # residential
        for t, r in inp.res.items():
            leaf = f"{t}-HOMES"
            fixed_leaf[f"{t}-PV"] = -r.pv_kw
            fx = r.base_kw.copy()
            for i, d in enumerate(r.devices):
                if t in self.players and d["available"] and d["kind"] in ("ac", "pump", "ev"):
                    h = _add_household_device(lp, d)
                    terms.setdefault(leaf, []).append((h["p"], 1.0))
                    comps.append(dict(player=t, sector="residential", leaf=leaf, name=f"{d['kind']}#{i}",
                                      kind=d["kind"], h=h, base=d["base_kw"], home=d["home"],
                                      k_per_kwh=float(d["params"].get("k_per_kwh", 0.0))))
                else:
                    fx = fx + d["base_kw"]
            fixed_leaf[leaf] = fx
        # facilities and BESS
        for a in inp.assets:
            for f in a.fixed:
                lf = IN.component_leaf(a, f.name)
                fixed_leaf[lf] = fixed_leaf.get(lf, 0) + f.kw_fc
            if a.pv_kw_fc is not None:
                fixed_leaf[f"{a.id}-PV"] = -a.pv_kw_fc
            for s in a.stores:
                lf = IN.component_leaf(a, s.name, s.kind)
                if a.id in self.players and s.flexible:
                    h = (self.store_adder or CO._add_store)(lp, s, np.zeros(BLOCKS), 0.0, cost_on=False)
                    bp, bs, _ = S.default_schedule(s, realised=False)
                    base_end = float(bs[-1])
                    # consistent counterfactual: never end the day with less stored (water, cooling, product, charge)
                    # than today's control leaves - otherwise depleted inventory would look like a saving
                    if self.match_terminal and s.kind != "ev" and base_end > (s.s_end_min or -np.inf) + 1e-9:
                        lp.le([h["s"][-1:]], [-1.0], [-base_end])
                    terms.setdefault(lf, []).extend(h["terms"])
                    comps.append(dict(player=a.id, sector=SECTOR_OF[a.id], leaf=lf, name=s.name, kind=s.kind, h=h,
                                      base=bp, store=s, base_end=base_end))
                else:
                    fixed_leaf[lf] = fixed_leaf.get(lf, 0) + S.default_schedule(s, realised=False)[0]
        self.fixed_leaf = fixed_leaf
        self.fixed_flow = NW.aggregate(net, fixed_leaf)
        # flow terms of every asset
        aterms = {aid: [] for aid in net.order}
        for lf, tl in terms.items():
            for x in net.path_to_root(lf):
                aterms[x].extend(tl)
        self.aterms = aterms
        # network constraints with slack (L1)
        slack = {}
        if self.network:
            for aid, L in self.lims.items():
                tl = aterms[aid]
                k = self.fixed_flow[aid]
                vp = lp.var(BLOCKS, 0.0, np.inf)
                vn = lp.var(BLOCKS, 0.0, np.inf)
                lp.le([i for i, _ in tl] + [vp], [c for _, c in tl] + [-1.0], np.full(BLOCKS, L) - k)
                lp.le([i for i, _ in tl] + [vn], [-c for _, c in tl] + [-1.0], np.full(BLOCKS, L) + k)
                slack[aid] = (vp, vn)
        self.slack = slack
        self.lp, self.comps, self.terms = lp, comps, terms
        self.root = net.of_type("primary_substation_transformer")[0]

    # ------------------------------------------------------------------ objective pieces
    def _cost_vec(self, price):
        c = np.zeros(self.lp.n)
        for i, k in self.aterms[self.root]:
            c[i] += k * price * DT_H
        for cp in self.comps:
            if cp["kind"] == "battery" and self.wear > 0:
                c[cp["h"]["pd"]] += self.wear * DT_H
        return c

    def _energy_vec(self):
        c = np.zeros(self.lp.n)
        for i, k in self.aterms[self.root]:
            c[i] += k * DT_H
        return c

    def _viol_idx(self):
        return np.concatenate([np.r_[a, b] for a, b in self.slack.values()]) if self.slack else np.zeros(0, int)

    def _fix(self, c, val, rel=1e-6, ab=1e-6):
        """Add row c.x <= val (lexicographic lock)."""
        nz = np.flatnonzero(c)
        lp = self.lp
        lp.ub_r.append(np.full(nz.size, lp.nub))
        lp.ub_c.append(nz)
        lp.ub_v.append(c[nz])
        lp.ub_b.append(np.array([val + abs(val) * rel + ab]))
        lp.nub += 1

    def _peak_var(self, cap=None, asset=None):
        lp = self.lp
        asset = asset or self.root
        z = lp.var(1, -np.inf, np.inf)[0]
        tl = self.aterms[asset]
        k = self.fixed_flow[asset]
        lp.le([i for i, _ in tl] + [np.full(BLOCKS, z)], [c for _, c in tl] + [-1.0], -k)
        if cap is not None:
            lp.le([np.array([z])], [1.0], [float(cap)])
        return z

    # ------------------------------------------------------------------ solve
    def solve(self, objective="cost", price=None, peak_cap=None, peak_asset=None):
        """objective: 'cost' | 'cost_pv' | 'cost_peakcap' (cost with peak_cap on peak_asset) | 'peak' (price-blind:
        min peak of peak_asset, energy tie-break) | 'peak_cost' (min peak, then min cost) | 'unmanaged'."""
        t0 = time.time()
        lp = self.lp
        info = dict(objective=objective, players=sorted(self.players), solves=0)
        if objective in ("cost", "cost_pv", "cost_peakcap", "peak_cost"):
            pv = _market(price)
        z = None
        if objective in ("peak", "peak_cost") or peak_cap is not None:
            z = self._peak_var(peak_cap, peak_asset)
        n = lp.n
        vi = self._viol_idx()
        # L1
        if vi.size:
            c1 = np.zeros(n)
            c1[vi] = DT_H
            r = _solve(lp, c1)
            info["solves"] += 1
            if r.status != 0:
                raise OptError(f"L1 failed: {r.message}")
            vstar = float(r.fun)
            self._fix(c1, vstar)
        else:
            vstar = 0.0
        info["min_violation_kwh"] = vstar
        en = self._energy_vec()
        if objective in ("peak", "peak_cost"):
            c2 = np.zeros(lp.n)
            c2[z] = 1.0
            r = _solve(lp, c2)
            info["solves"] += 1
            if r.status != 0:
                raise OptError(f"peak failed: {r.message}")
            self._fix(c2, float(r.fun), rel=1e-7, ab=1e-4)
            info["opt_peak_kw"] = float(r.fun)
            c3 = (self._cost_vec(pv) if objective == "peak_cost" else np.zeros(en.size)) + EPS * en
            r = _solve(lp, np.r_[c3, np.zeros(lp.n - c3.size)])
        elif objective in ("cost", "cost_peakcap", "cost_pv"):
            c2 = self._cost_vec(pv) + EPS * en
            c2 = np.r_[c2, np.zeros(lp.n - c2.size)]
            r = _solve(lp, c2)
            info["solves"] += 1
            if r.status != 0:
                raise OptError(f"cost failed: {r.message}")
            if objective == "cost_pv":
                self._fix(c2, float(r.fun), rel=1e-3, ab=1e-3)
                c3 = self._pv_export_vec()
                r = _solve(lp, np.r_[c3, np.zeros(lp.n - c3.size)] + EPS * np.r_[en, np.zeros(lp.n - en.size)])
        elif objective == "unmanaged":
            r = None
        else:
            raise OptError(objective)
        if r is not None:
            info["solves"] += 1
            if r.status != 0:
                raise OptError(f"{objective} final stage failed: {r.message}")
        info["solve_s"] = time.time() - t0
        info["n_vars"], info["n_rows"] = int(lp.n), int(lp.neq + lp.nub)
        return self.extract(None if r is None else r.x), info

    def _pv_export_vec(self):
        """Linear PV-export proxy: reverse flow at every PV-bearing bus = max(-flow, 0) via auxiliary variables."""
        lp = self.lp
        c = np.zeros(lp.n)
        buses = ["COM-1-LV", "WTR-1-LV", "DT-01-LV", "DT-02-LV", "DT-03-LV"]
        aux = []
        for b in buses:
            tl = self.aterms[b]
            k = self.fixed_flow[b]
            e = lp.var(BLOCKS, 0.0, np.inf)
            lp.le([i for i, _ in tl] + [e], [-c_ for _, c_ in tl] + [-1.0], k)      # e >= -flow
            aux.append(e)
        c = np.zeros(lp.n)
        for e in aux:
            c[e] = DT_H
        return c

    # ------------------------------------------------------------------ results
    def extract(self, x):
        leaf = {k: np.asarray(v, float).copy() for k, v in self.fixed_leaf.items()}
        comp_out = []
        for cp in self.comps:
            h = cp["h"]
            if x is None:
                p = np.asarray(cp["base"], float)
            elif "terms" in h:
                p = sum(k * x[i] for i, k in h["terms"])
            else:
                p = x[h["p"]]
            leaf[cp["leaf"]] = leaf.get(cp["leaf"], 0) + p
            rec = dict(player=cp["player"], sector=cp["sector"], leaf=cp["leaf"], name=cp["name"], kind=cp["kind"],
                       p=p, base=np.asarray(cp["base"], float), home=cp.get("home"))
            if x is not None and cp["kind"] == "battery":
                rec["charge"], rec["discharge"] = x[h["pc"]], x[h["pd"]]
                rec["soc"] = x[h["s"]]
            if x is not None and cp["kind"] in ("ac", "pump"):
                s = h["s"]
                rec["end_state"] = float(x[s[0]][-1] - x[s[1]][-1]) if cp["kind"] == "ac" else float(x[s][-1])
                if cp["kind"] == "ac":
                    net_s = x[s[0]] - x[s[1]]
                    rec["comfort_debt_kwh_max"] = float(np.clip(-net_s, 0, None).max())
                    rec["warm_k_hours"] = float(np.clip(-net_s, 0, None).sum() * DT_H * cp["k_per_kwh"])
            if x is not None and "store" in cp:
                rec["inventory"] = x[h["s"]]
                rec["store"] = cp["store"]
                rec["base_end"] = cp.get("base_end")
            comp_out.append(rec)
        flows = NW.aggregate(self.net, leaf)
        return dict(leaf=leaf, flows=flows, comps=comp_out)
