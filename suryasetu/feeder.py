"""
Stage 4A: feeder digital-twin data model.

    Feeder -> Branch (nested) -> Transformer -> Phase -> Household -> Device

What this is: a structurally validated, reproducible multi-transformer feeder built on the Stage 3 Scenario engine.
Each transformer is a Scenario (its households come from the real CEEW meters; EVs, PV and devices are modelled).

What this is NOT: an electrical power-flow solution. All aggregation is ACTIVE-POWER ACCOUNTING:
  * lossless: feeder head P = sum of branch P = sum of transformer P = sum of phase P = sum of household meter P;
  * no voltage, no reactive power flow, no line or transformer losses, no phase unbalance physics;
  * loading uses a fixed power factor: kVA = |P| / pf.
Results must not be read as voltage, losses, unbalance or power-flow improvements.

Sign convention: P > 0 is import (consumption drawn from upstream); P < 0 is export (reverse flow, e.g. midday PV).

Configuration is JSON in `feeders/` (see docs/FEEDER_CONFIGURATION.md). Every rating, topology link, power factor and
capacity limit is an explicit input; transformer-level household inputs are Stage 3 Scenario fields.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from .config import BLOCKS, DT_H
from .scenario import Scenario

FEEDER_DIR = Path(__file__).resolve().parents[1] / "feeders"
PHASES = ("A", "B", "C")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$")
TX_OWNED = ("rating_kva", "power_factor", "name", "description")   # set by the transformer spec, never by overrides
CONTROLLABLE = ("ev", "ac", "pump")


class FeederConfigError(ValueError):
    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("invalid feeder configuration:\n  - " + "\n  - ".join(self.errors))


# ============================================================================================ configuration schema
@dataclass
class FeederSpec:
    id: str
    head_capacity_kva: float
    head_power_factor: float = 0.8
    voltage_kv: float = 11.0
    description: str = ""


@dataclass
class BranchSpec:
    id: str
    parent: str                      # the feeder id or another branch id
    description: str = ""
    capacity_kva: float | None = None   # Stage 4B: optional configured branch limit (apparent power, kVA)
    power_factor: float = 0.8           # converts capacity_kva to the active-power limit the model enforces

    def limit_kw(self):
        """Active-power limit (kW) = capacity_kva x power_factor, or None. An ACCOUNTING limit on the summed
        active power below this branch; not a conductor current or thermal rating."""
        return None if self.capacity_kva is None else float(self.capacity_kva) * float(self.power_factor)


@dataclass
class TransformerSpec:
    id: str
    branch: str
    rating_kva: float
    power_factor: float = 0.8
    capacity_limit_pu: float = 1.0   # loading limit used for "above limit" accounting (1.0 = nameplate)
    phase_allocation: dict = field(default_factory=lambda: dict(method="round_robin"))
    scenario: dict = field(default_factory=dict)    # Stage 3 Scenario field overrides (households, EV, PV, ...)
    description: str = ""


def _strict(cls, d, where):
    known = set(cls.__dataclass_fields__)
    extra = set(d) - known
    if extra:
        raise FeederConfigError([f"{where}: unknown fields {sorted(extra)}"])
    try:
        return cls(**d)
    except TypeError as e:
        raise FeederConfigError([f"{where}: {e}"]) from None


@dataclass
class FeederConfig:
    name: str
    feeder: FeederSpec
    branches: list
    transformers: list
    description: str = ""
    data_label: str = "SYNTHETIC FEEDER: illustrative topology and ratings; households from real CEEW 2020 meters; " \
                      "EVs, PV, devices modelled"
    meter_policy: str = "disjoint"   # disjoint: no real meter on two transformers | shared: all draw from all 84
    meter_seed: int = 4400
    source_note: str = "Illustrative parameters chosen for this prototype; not a utility feeder."

    # ------------------------------------------------------------------ io
    @classmethod
    def from_dict(cls, d):
        d = dict(d)
        known = set(cls.__dataclass_fields__)
        extra = set(d) - known
        if extra:
            raise FeederConfigError([f"feeder config: unknown fields {sorted(extra)}"])
        for k in ("name", "feeder", "branches", "transformers"):
            if k not in d:
                raise FeederConfigError([f"feeder config: missing required field {k!r}"])
        d["feeder"] = _strict(FeederSpec, d["feeder"], "feeder")
        d["branches"] = [_strict(BranchSpec, b, f"branch[{i}]") for i, b in enumerate(d["branches"])]
        d["transformers"] = [_strict(TransformerSpec, t, f"transformer[{i}]") for i, t in enumerate(d["transformers"])]
        return cls(**d).validate()

    @classmethod
    def load(cls, name_or_path):
        p = Path(name_or_path)
        if not p.suffix:
            p = FEEDER_DIR / f"{name_or_path}.json"
        return cls.from_dict(json.loads(p.read_text(encoding="utf-8")))

    def to_dict(self):
        d = asdict(self)
        for b in d["branches"]:                  # Stage 4B fields are omitted when unused (4A files unchanged)
            if b.get("capacity_kva") is None:
                b.pop("capacity_kva", None)
                b.pop("power_factor", None)
        return d

    def head_limit_kw(self):
        """Feeder-head active-power limit (kW) = head_capacity_kva x head_power_factor."""
        return float(self.feeder.head_capacity_kva) * float(self.feeder.head_power_factor)

    def save(self, path=None):
        path = Path(path or FEEDER_DIR / f"{self.name}.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=1) + "\n", encoding="utf-8")
        return path

    # ------------------------------------------------------------------ validation
    def validate(self):
        err = []

        def num(where, v, lo, hi, lo_open=True):
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not np.isfinite(v) or \
                    (v <= lo if lo_open else v < lo) or v > hi:
                err.append(f"{where}={v!r} outside {'(' if lo_open else '['}{lo}, {hi}]")

        ids = [self.feeder.id] + [b.id for b in self.branches] + [t.id for t in self.transformers]
        for i in ids:
            if not isinstance(i, str) or not ID_RE.match(i):
                err.append(f"invalid id {i!r} (letters, digits, '_', '-', '.'; max 32)")
        dup = sorted({i for i in ids if ids.count(i) > 1})
        if dup:
            err.append(f"duplicate ids: {dup}")
        if not ID_RE.match(str(self.name)):
            err.append(f"invalid feeder config name {self.name!r}")
        num("feeder.head_capacity_kva", self.feeder.head_capacity_kva, 0, 100000)
        num("feeder.head_power_factor", self.feeder.head_power_factor, 0, 1)
        num("feeder.voltage_kv", self.feeder.voltage_kv, 0, 66)
        if self.meter_policy not in ("disjoint", "shared"):
            err.append(f"meter_policy={self.meter_policy!r} must be 'disjoint' or 'shared'")

        # topology: every branch hangs off the feeder or another branch, no cycles, everything reaches the feeder
        bid = {b.id for b in self.branches}
        parent = {b.id: b.parent for b in self.branches}
        for b in self.branches:
            if b.parent == b.id:
                err.append(f"branch {b.id}: is its own parent")
            elif b.parent != self.feeder.id and b.parent not in bid:
                err.append(f"branch {b.id}: parent {b.parent!r} does not exist (missing node)")
        for b in self.branches:
            seen, cur = set(), b.id
            while cur in parent and cur not in seen:
                seen.add(cur)
                cur = parent[cur]
            if cur in seen:
                err.append(f"branch {b.id}: cycle in branch parents")
            elif cur != self.feeder.id:
                err.append(f"branch {b.id}: disconnected (does not reach feeder {self.feeder.id})")
        for b in self.branches:
            if b.capacity_kva is not None:
                num(f"branch {b.id}.capacity_kva", b.capacity_kva, 0, 100000)
                num(f"branch {b.id}.power_factor", b.power_factor, 0, 1)
        if not self.branches:
            err.append("feeder has no branches")
        if not self.transformers:
            err.append("feeder has no transformers")
        for t in self.transformers:
            w = f"transformer {t.id}"
            if t.branch not in bid:
                err.append(f"{w}: branch {t.branch!r} does not exist (missing or disconnected node)")
            num(f"{w}.rating_kva", t.rating_kva, 0, 5000)
            num(f"{w}.power_factor", t.power_factor, 0, 1)
            num(f"{w}.capacity_limit_pu", t.capacity_limit_pu, 0, 2)
            pa = t.phase_allocation or {}
            m = pa.get("method")
            if m == "round_robin":
                if set(pa) - {"method"}:
                    err.append(f"{w}: round_robin takes no other phase_allocation fields")
            elif m == "fractions":
                fr = pa.get("fractions") or {}
                if set(fr) - set(PHASES) or not fr:
                    err.append(f"{w}: phase fractions must use phases {PHASES}")
                elif any((not isinstance(v, (int, float))) or v < 0 for v in fr.values()) or \
                        abs(sum(fr.values()) - 1.0) > 1e-9:
                    err.append(f"{w}: phase fractions must be >= 0 and sum to 1 (got {fr})")
            elif m == "single":
                if pa.get("phase") not in PHASES:
                    err.append(f"{w}: single-phase allocation needs phase in {PHASES}")
            else:
                err.append(f"{w}: phase_allocation.method {m!r} must be round_robin, fractions or single")
            owned = sorted(set(t.scenario) & set(TX_OWNED))
            if owned:
                err.append(f"{w}: scenario overrides may not set {owned} (set on the transformer itself)")
            else:
                try:
                    self.scenario_for(t)
                except ValueError as e:
                    err.append(f"{w}: {e}")
        # empty branches: a branch with no transformer anywhere below it carries no load (dangling node)
        below = {b: False for b in bid}
        for t in self.transformers:
            cur = t.branch
            guard = 0
            while cur in below and guard < len(bid) + 1:
                below[cur] = True
                cur = parent.get(cur)
                guard += 1
        for b, has in below.items():
            if not has:
                err.append(f"branch {b}: no transformer below it (dangling node)")
        if err:
            raise FeederConfigError(err)
        return self

    # ------------------------------------------------------------------ helpers
    def scenario_for(self, t) -> Scenario:
        t = self.tx(t) if isinstance(t, str) else t
        d = Scenario().to_dict()
        d.update(t.scenario)
        d.update(name=f"{self.name}.{t.id}", description=t.description or f"{t.id} on {self.name}",
                 rating_kva=float(t.rating_kva), power_factor=float(t.power_factor))
        if "homes_per_kva" in t.scenario and "n_homes" not in t.scenario:
            d["n_homes"] = None
        return Scenario.from_dict(d)

    def tx(self, tid):
        for t in self.transformers:
            if t.id == tid:
                return t
        raise KeyError(tid)

    def parent_of(self, node):
        if node == self.feeder.id:
            return None
        for b in self.branches:
            if b.id == node:
                return b.parent
        return self.tx(node).branch

    def path_to_head(self, node):
        out = [node]
        while (p := self.parent_of(out[-1])) is not None:
            out.append(p)
        return out

    def transformers_under(self, node):
        return [t.id for t in self.transformers if node in self.path_to_head(t.id)]

    def top_branches(self):
        return [b.id for b in self.branches if b.parent == self.feeder.id]


# ============================================================================================ built network
@dataclass(frozen=True)
class Household:
    id: str
    transformer: str
    phase: str
    index: int                       # position in the transformer's RealDT
    meter: str                       # real CEEW meter id
    meter_shift_days: int            # 0 = the meter itself; < 0 = the same meter that many days earlier (a repeat)
    pv_kwp: float
    enrolled: bool
    devices: tuple


@dataclass(frozen=True)
class DeviceRec:
    id: str
    household: str
    transformer: str
    phase: str
    kind: str                        # ev | ac | pump | pv
    rated_kw: float
    controllable: bool               # kind can be scheduled (ev, ac, pump)
    available: bool                  # controllable AND the household is enrolled


def _largest_remainder(total, weights):
    w = np.asarray(weights, float)
    raw = total * w / w.sum()
    n = np.floor(raw).astype(int)
    for i in np.argsort(-(raw - n), kind="stable")[: total - n.sum()]:
        n[i] += 1
    return n


def allocate_phases(n, pa, seed):
    m = pa["method"]
    if m == "round_robin":
        return [PHASES[i % 3] for i in range(n)]
    if m == "single":
        return [pa["phase"]] * n
    fr = pa["fractions"]
    counts = _largest_remainder(n, [fr.get(p, 0.0) for p in PHASES])
    labels = np.repeat(np.array(PHASES), counts)
    return list(labels[np.random.default_rng(seed).permutation(n)])


def partition_meters(n_meters, homes, seed):
    """Give each transformer its own real meters, in proportion to its homes (at least one each)."""
    k = len(homes)
    if k > n_meters:
        raise FeederConfigError([f"meter_policy 'disjoint' needs at least one meter per transformer ({k} > {n_meters})"])
    counts = _largest_remainder(n_meters - k, homes) + 1
    perm = np.random.default_rng(seed).permutation(n_meters)
    out, s = [], 0
    for c in counts:
        out.append(sorted(int(x) for x in perm[s:s + c]))
        s += c
    return out


class Network:
    """A built feeder: every household and device with an id, a transformer and a phase."""

    def __init__(self, cfg: FeederConfig, rd):
        from . import realdt as R
        self.cfg, self.rd = cfg.validate(), rd
        self.scen, self.dt, self.txcfg, self.meters = {}, {}, {}, {}
        homes = [cfg.scenario_for(t).homes for t in cfg.transformers]
        subsets = partition_meters(len(rd.meters), homes, cfg.meter_seed) if cfg.meter_policy == "disjoint" \
            else [None] * len(homes)
        self.households, self.devices, self.by_tx, self.by_phase = {}, {}, {}, {}
        for t, sub in zip(cfg.transformers, subsets):
            sc = cfg.scenario_for(t)
            dt, tcfg = sc.build(rd, meter_subset=sub)
            self.scen[t.id], self.dt[t.id], self.txcfg[t.id] = sc, dt, tcfg
            self.meters[t.id] = sorted({m for m, _ in dt.picks})
            enrolled = sc.enrolled_homes(dt)
            phases = allocate_phases(dt.n, t.phase_allocation, sc.seeds["assignment"] + 101)
            ids = []
            for i, (m, sh) in enumerate(dt.picks):
                hid = f"{t.id}-H{i + 1:04d}"
                devs = []
                if i in dt.ev:
                    devs.append(("ev", float(dt.ev[i]["p"])))
                if dt.has_ac[m]:
                    devs.append(("ac", float(R.AC_P_MAX)))
                if dt.has_burst[m]:
                    devs.append(("pump", float(R.PUMP_P_MAX)))
                if i in dt.pv:
                    devs.append(("pv", float(dt.pv_kwp)))
                dids = []
                for kind, kw in devs:
                    did = f"{hid}/{kind.upper()}"
                    ctrl = kind in CONTROLLABLE
                    self.devices[did] = DeviceRec(did, hid, t.id, phases[i], kind, kw, ctrl, ctrl and bool(enrolled[i]))
                    dids.append(did)
                self.households[hid] = Household(hid, t.id, phases[i], i, rd.meters[m], int(sh),
                                                 float(dt.pv_kwp) if i in dt.pv else 0.0, bool(enrolled[i]), tuple(dids))
                ids.append(hid)
            self.by_tx[t.id] = ids
            self.by_phase[t.id] = {p: [h for h in ids if self.households[h].phase == p] for p in PHASES}
        self._phase_idx = {tid: {p: np.array([self.households[h].index for h in hs], int)
                                 for p, hs in ph.items()} for tid, ph in self.by_phase.items()}

    # ------------------------------------------------------------------ structural checks
    def check(self):
        """Structural consistency of the built network. Returns a list of problems (empty = consistent)."""
        p = []
        cfg = self.cfg
        tx_ids = [t.id for t in cfg.transformers]
        all_ids = [cfg.feeder.id] + [b.id for b in cfg.branches] + tx_ids + list(self.households) + list(self.devices)
        if len(all_ids) != len(set(all_ids)):
            p.append("duplicate identifiers across network entities")
        seen = {}
        for tid, hs in self.by_tx.items():
            if len(hs) != self.dt[tid].n:
                p.append(f"{tid}: {len(hs)} households listed, RealDT has {self.dt[tid].n}")
            for h in hs:
                if h in seen:
                    p.append(f"household {h} on two transformers ({seen[h]}, {tid})")
                seen[h] = tid
            if sorted(sum(self.by_phase[tid].values(), [])) != sorted(hs):
                p.append(f"{tid}: phase lists do not partition its households")
        for h, hh in self.households.items():
            if hh.transformer not in tx_ids:
                p.append(f"household {h}: unknown transformer {hh.transformer}")
            if hh.phase not in PHASES:
                p.append(f"household {h}: invalid phase {hh.phase}")
            for d in hh.devices:
                dv = self.devices.get(d)
                if dv is None:
                    p.append(f"household {h}: missing device {d}")
                elif (dv.household, dv.transformer, dv.phase) != (h, hh.transformer, hh.phase):
                    p.append(f"device {d}: household/transformer/phase disagree with {h}")
        for d, dv in self.devices.items():
            if dv.household not in self.households or d not in self.households[dv.household].devices:
                p.append(f"device {d}: not listed by its household (orphan)")
            if dv.available and not (dv.controllable and self.households[dv.household].enrolled):
                p.append(f"device {d}: available without being controllable and enrolled")
        if self.cfg.meter_policy == "disjoint":
            ms = [set(v) for v in self.meters.values()]
            for i in range(len(ms)):
                for j in range(i + 1, len(ms)):
                    if ms[i] & ms[j]:
                        p.append(f"meter_policy disjoint but {tx_ids[i]} and {tx_ids[j]} share meters")
        return p

    def inventory(self):
        out = {}
        for t in self.cfg.transformers:
            hs = [self.households[h] for h in self.by_tx[t.id]]
            dv = [self.devices[d] for h in hs for d in h.devices]
            kinds = {k: sum(d.kind == k for d in dv) for k in ("ev", "ac", "pump", "pv")}
            avail = {k: sum(d.kind == k and d.available for d in dv) for k in CONTROLLABLE}
            prov = self.dt[t.id].provenance()
            out[t.id] = dict(branch=t.branch, path=self.cfg.path_to_head(t.id), rating_kva=t.rating_kva,
                             power_factor=t.power_factor, capacity_limit_pu=t.capacity_limit_pu,
                             households=len(hs), homes_per_kva=len(hs) / t.rating_kva,
                             real_meters_used=len(self.meters[t.id]), repeated_households=prov["repeats"],
                             phase_households={p: len(self.by_phase[t.id][p]) for p in PHASES},
                             enrolled_households=sum(h.enrolled for h in hs), devices=kinds,
                             available_controllable_devices=avail, ev_share=self.scen[t.id].ev_share,
                             pv_share=self.scen[t.id].pv_share, enrolment=self.scen[t.id].enrolment)
        return out

    # ------------------------------------------------------------------ accounting for one day
    def day(self, date):
        """Unmanaged (baseline) active-power accounting for one real day. Returns FeederDay."""
        from .mv_design import home_net_kw
        from .simulate import flatten, run_day
        hh, phase, tx, comp, check = {}, {}, {}, {}, {}
        for t in self.cfg.transformers:
            homes, act = self.dt[t.id].day(date)
            run = run_day(self.txcfg[t.id], homes, act, "baseline")
            devs = flatten(homes)
            H = home_net_kw(act, homes, devs, run)
            hh[t.id] = H
            phase[t.id] = np.stack([H[self._phase_idx[t.id][p]].sum(0) for p in PHASES])
            tx[t.id] = phase[t.id].sum(0)
            kinds = {k: np.zeros(BLOCKS) for k in ("ev", "ac", "pump", "pump_other")}
            for i, d in enumerate(devs):
                kinds[d.kind if d.kind in kinds else "pump_other"] += run.dev_kw[i]
            comp[t.id] = dict(base=np.asarray(act.base_kw).sum(0), pv=-np.asarray(act.solar_kw).sum(0),
                              ev=kinds["ev"], ac=kinds["ac"], pump=kinds["pump"] + kinds["pump_other"])
            check[t.id] = float(np.abs(tx[t.id] - run.net_kw).max())
        br = {b.id: sum(tx[x] for x in self.cfg.transformers_under(b.id)) for b in self.cfg.branches}
        head = sum(br[b] for b in self.cfg.top_branches())
        return FeederDay(date=str(date.date()), household=hh, phase=phase, transformer=tx, branch=br, head=head,
                         components=comp, engine_check_max_abs_kw=check)


@dataclass
class FeederDay:
    date: str
    household: dict                  # tx -> (n_homes, 96) kW, + import / - export
    phase: dict                      # tx -> (3, 96) kW
    transformer: dict                # tx -> (96,) kW
    branch: dict                     # branch -> (96,) kW
    head: np.ndarray                 # (96,) kW
    components: dict                 # tx -> {base, pv, ev, ac, pump} (96,) kW
    engine_check_max_abs_kw: dict    # tx -> max |transformer accounting - simulate.run_day net|

    def balance_residual_kw(self):
        """Lossless active-power balance: head minus the sum of every household meter (should be ~0)."""
        return float(np.abs(self.head - sum(h.sum(0) for h in self.household.values())).max())


# ============================================================================================ loading / capacity
def transformer_loading(net_kw, t: TransformerSpec):
    return np.abs(np.asarray(net_kw, float)) / t.power_factor / t.rating_kva


def phase_loading(phase_kw, t: TransformerSpec):
    """Per-phase active-power share against rating/3 (ACCOUNTING ONLY; not an unbalance or voltage result)."""
    return np.abs(np.asarray(phase_kw, float)) / t.power_factor / (t.rating_kva / 3.0)


def head_kva(head_kw, f: FeederSpec):
    return np.abs(np.asarray(head_kw, float)) / f.head_power_factor


def head_utilisation(head_kw, f: FeederSpec):
    return head_kva(head_kw, f) / f.head_capacity_kva


def hours_above(pu, limit):
    return float((np.asarray(pu) > limit).sum() * DT_H)
