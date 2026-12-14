"""
Typed economic flows. Every economic effect is recorded ONCE as a Flow; the three ledgers are projections.

  kind RESOURCE  a real use of resources (energy bought from generators, batteries, devices, labour, fuel ex-tax)
                 paid by a party to EXTERNAL (the rest of the economy). Counted by society.
  kind TRANSFER  money moving between two parties inside the economy (bills, incentives, capacity payments,
                 subsidies, taxes). Each appears in two private ledgers with opposite signs; never in society.

Amounts are signed costs to the PAYER (positive = payer pays more vs the counterfactual; negative = payer saves).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

PARTIES = ("CUSTOMER_HOUSEHOLDS", "CUSTOMER_SITES", "DISCOM", "BESS_OWNER", "PROGRAMME_OPERATOR", "GOVERNMENT",
           "EXTERNAL")
KINDS = ("RESOURCE", "TRANSFER")
EVIDENCE = ("DEMONSTRATED", "MODELLED", "CONDITIONAL", "HYPOTHETICAL")
TEMPORAL = ("SCENARIO_DAY", "ANNUALISED_COST", "REPRESENTATIVE_YEAR", "MULTI_YEAR", "ONE_OFF_CAPEX")
CATEGORIES = ("energy_procurement", "retail_bill", "incentive", "device_capex", "installation", "enrolment",
              "platform", "mv_settlement", "communications", "bess_capex", "bess_om", "bess_degradation",
              "bess_capacity_payment", "dg_fuel", "fuel_tax", "outage_damage", "vgf_subsidy")


class FlowError(ValueError):
    pass


@dataclass
class Flow:
    id: str
    scenario: str
    counterfactual: str
    payer: str
    payee: str
    category: str
    kind: str
    amount_rs: dict                     # {"low": x, "base": y, "high": z}
    physical_basis: dict                # {"quantity": q, "unit": u, "source": path}
    parameters: list
    evidence: str
    temporal_basis: str
    notes: str = ""
    labels: list = field(default_factory=list)

    def __post_init__(self):
        if self.payer not in PARTIES or self.payee not in PARTIES:
            raise FlowError(f"{self.id}: unknown party {self.payer}/{self.payee}")
        if self.payer == self.payee:
            raise FlowError(f"{self.id}: payer equals payee")
        if self.kind not in KINDS:
            raise FlowError(f"{self.id}: kind {self.kind}")
        if self.kind == "RESOURCE" and self.payee != "EXTERNAL":
            raise FlowError(f"{self.id}: a RESOURCE flow is paid to EXTERNAL")
        if self.kind == "TRANSFER" and "EXTERNAL" in (self.payer, self.payee):
            raise FlowError(f"{self.id}: a TRANSFER is between two parties inside the economy")
        if self.category not in CATEGORIES:
            raise FlowError(f"{self.id}: category {self.category}")
        if self.evidence not in EVIDENCE or self.temporal_basis not in TEMPORAL:
            raise FlowError(f"{self.id}: evidence/temporal basis")
        if set(self.amount_rs) != {"low", "base", "high"}:
            raise FlowError(f"{self.id}: amount needs low/base/high")
        if not self.physical_basis or "unit" not in self.physical_basis or "source" not in self.physical_basis:
            raise FlowError(f"{self.id}: physical basis with unit and source required")

    def to_json(self):
        return asdict(self)


def amt(base, low=None, high=None):
    return dict(low=float(base if low is None else low), base=float(base), high=float(base if high is None else high))


class FlowBook:
    """All flows of one scenario evaluation."""

    def __init__(self, scenario, counterfactual):
        self.scenario, self.counterfactual = scenario, counterfactual
        self.flows: list[Flow] = []

    def add(self, **k):
        f = Flow(scenario=self.scenario, counterfactual=self.counterfactual, **k)
        if any(x.id == f.id for x in self.flows):
            raise FlowError(f"duplicate flow id {f.id}")
        self.flows.append(f)
        return f

    def transfer(self, fid, payer, payee, category, amount, basis, params, evidence, temporal, notes=""):
        return self.add(id=fid, payer=payer, payee=payee, category=category, kind="TRANSFER", amount_rs=amount,
                        physical_basis=basis, parameters=list(params), evidence=evidence, temporal_basis=temporal,
                        notes=notes)

    def resource(self, fid, payer, category, amount, basis, params, evidence, temporal, notes=""):
        return self.add(id=fid, payer=payer, payee="EXTERNAL", category=category, kind="RESOURCE", amount_rs=amount,
                        physical_basis=basis, parameters=list(params), evidence=evidence, temporal_basis=temporal,
                        notes=notes)

    def to_json(self):
        return [f.to_json() for f in self.flows]


# ------------------------------------------------------------------ ledger projections
def party_ledger(flows, party, temporal=None, case="base"):
    """Net cost to `party` (positive = worse off) by category: +amount when paying, -amount when receiving."""
    out = {}
    for f in flows:
        if temporal is not None and f.temporal_basis not in temporal:
            continue
        a = f.amount_rs[case]
        if f.payer == party:
            out[f.category] = out.get(f.category, 0.0) + a
        elif f.payee == party:
            out[f.category] = out.get(f.category, 0.0) - a
    return out


def society_ledger(flows, temporal=None, case="base"):
    """RESOURCE flows only. A TRANSFER can never enter (enforced, not filtered silently)."""
    out = {}
    for f in flows:
        if f.kind != "RESOURCE":
            continue
        if temporal is not None and f.temporal_basis not in temporal:
            continue
        out[f.category] = out.get(f.category, 0.0) + f.amount_rs[case]
    return out
