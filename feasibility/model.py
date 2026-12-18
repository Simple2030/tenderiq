"""Residual land value (שווי קרקע שיורי) for a residential tender.

The question a feasibility report answers before a bid is: what is the most we can pay for the land
and still earn the profit we require? Every input is an Assumption carrying its value, its source
and the date it was true, so a reader can change one in their head and see what follows.

The model is deliberately small and closed-form. Anything it leaves out (VAT timing on land,
indexation during construction, a commercial component) is named in LIMITS so a report can say so.

Algebra. With
    R  revenue net of VAT
    C  hard and soft costs that do not depend on the land price
    D  development costs paid to RMI with the land (fully financed, like the land)
    t  purchase tax on land
    f  finance rate for the whole period (annual rate x years)
    u  average utilisation of the credit line for C
    p  required profit on total cost
total cost  T = C + D + L(1+t) + f(L + D + uC)  and profit requires  R = (1+p)T, so
    L = (R/(1+p) - C(1+fu) - D(1+f)) / (1+t+f)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

VAT = 0.18  # Israel, from 2025-01-01

LIMITS = (
    "VAT on the land is treated as fully reclaimed; its cash-flow cost is not modelled.",
    "Construction-cost indexation during the build is not modelled; add it to the cost per sqm.",
    "Residential only: commercial, employment and public-building components are not included.",
    "Financing is a single average rate and utilisation, not a monthly cash flow.",
)


@dataclass(frozen=True)
class Assumption:
    value: float
    source: str
    as_of: str  # ISO date the figure was true
    confidence: str = "medium"  # high | medium | low
    note: str = ""

    def age_days(self, on: date) -> int:
        return (on - date.fromisoformat(self.as_of)).days


REQUIRED = {
    "units": "number of housing units",
    "avg_unit_sqm": "average sellable area per unit, sqm",
    "price_per_sqm": "sale price per sellable sqm, NIS incl. VAT",
    "build_main_sqm": "main (above-ground) built area, sqm",
    "cost_main_per_sqm": "construction cost per main sqm, NIS excl. VAT",
    "build_service_sqm": "service and underground area, sqm",
    "cost_service_per_sqm": "construction cost per service sqm, NIS excl. VAT",
    "dev_costs_rmi": "development costs paid to RMI (HotzaotPituach), NIS",
    "levies": "building levies and fees, NIS",
    "consultants_per_unit": "consultants and design per unit, NIS",
    "soft_cost_rate": "management, marketing, legal, insurance: share of hard cost",
    "contingency_rate": "contingency: share of hard cost",
    "purchase_tax": "purchase tax on land: share of land price",
    "finance_rate_annual": "annual finance rate (bank accompaniment, all-in)",
    "project_years": "years from winning to final sales",
    "credit_utilisation": "average share of costs financed by credit over the period",
    "target_profit_on_cost": "required developer profit on total cost",
}


@dataclass
class Result:
    revenue_gross: float
    revenue_net: float
    hard_cost: float
    costs_ex_land: float  # C
    dev_costs: float  # D
    finance_rate_total: float  # f
    residual_land_value: float  # L at the target profit
    breakdown: dict = field(default_factory=dict)


def _v(a: dict, key: str) -> float:
    item = a[key]
    return float(item.value if isinstance(item, Assumption) else item)


def validate(a: dict) -> list[str]:
    """Missing or impossible inputs. An empty list means the model can run."""
    problems = [f"missing: {k} ({desc})" for k, desc in REQUIRED.items() if k not in a]
    if problems:
        return problems
    for k in ("units", "avg_unit_sqm", "price_per_sqm", "build_main_sqm", "project_years"):
        if _v(a, k) <= 0:
            problems.append(f"{k} must be positive")
    for k in ("soft_cost_rate", "contingency_rate", "purchase_tax", "credit_utilisation"):
        if not 0 <= _v(a, k) <= 1:
            problems.append(f"{k} must be a share between 0 and 1")
    return problems


def compute(a: dict) -> Result:
    problems = validate(a)
    if problems:
        raise ValueError("; ".join(problems))
    revenue_gross = _v(a, "units") * _v(a, "avg_unit_sqm") * _v(a, "price_per_sqm")
    revenue_net = revenue_gross / (1 + VAT)
    hard = _v(a, "build_main_sqm") * _v(a, "cost_main_per_sqm") + _v(a, "build_service_sqm") * _v(
        a, "cost_service_per_sqm"
    )
    soft = hard * (_v(a, "soft_cost_rate") + _v(a, "contingency_rate"))
    consultants = _v(a, "units") * _v(a, "consultants_per_unit")
    levies = _v(a, "levies")
    C = hard + soft + consultants + levies
    D = _v(a, "dev_costs_rmi")
    f = _v(a, "finance_rate_annual") * _v(a, "project_years")
    u = _v(a, "credit_utilisation")
    t = _v(a, "purchase_tax")
    p = _v(a, "target_profit_on_cost")
    L = (revenue_net / (1 + p) - C * (1 + f * u) - D * (1 + f)) / (1 + t + f)
    return Result(
        revenue_gross=revenue_gross,
        revenue_net=revenue_net,
        hard_cost=hard,
        costs_ex_land=C,
        dev_costs=D,
        finance_rate_total=f,
        residual_land_value=L,
        breakdown={"hard": hard, "soft_and_contingency": soft, "consultants": consultants, "levies": levies},
    )


def profit_at_bid(a: dict, bid: float) -> dict:
    """Profit and margin if we pay `bid` for the land."""
    r = compute(a)
    f, u, t = r.finance_rate_total, _v(a, "credit_utilisation"), _v(a, "purchase_tax")
    finance = f * (bid + r.dev_costs + u * r.costs_ex_land)
    total = r.costs_ex_land + r.dev_costs + bid * (1 + t) + finance
    profit = r.revenue_net - total
    return {
        "bid": bid,
        "total_cost": total,
        "finance_cost": finance,
        "profit": profit,
        "profit_on_cost": profit / total,
        "profit_on_revenue": profit / r.revenue_net,
    }


def _with(a: dict, **scaled: float) -> dict:
    out = dict(a)
    for k, factor in scaled.items():
        base = a[k]
        val = _v(a, k) * factor
        out[k] = Assumption(val, base.source, base.as_of, base.confidence) if isinstance(base, Assumption) else val
    return out


def sensitivity(a: dict, steps=(-0.10, -0.05, 0.0, 0.05, 0.10)) -> dict:
    """Residual land value over sale price (rows) x construction cost (columns)."""
    grid = []
    for dp in steps:
        row = []
        for dc in steps:
            b = _with(a, price_per_sqm=1 + dp, cost_main_per_sqm=1 + dc, cost_service_per_sqm=1 + dc)
            row.append(compute(b).residual_land_value)
        grid.append(row)
    return {"price_steps": list(steps), "cost_steps": list(steps), "residual_land_value": grid}


def breakeven_price_drop(a: dict, bid: float, tol: float = 1e-6) -> float:
    """The fall in sale price (as a share) at which profit at `bid` reaches zero."""
    lo, hi = 0.0, 0.9
    if profit_at_bid(a, bid)["profit"] <= 0:
        return 0.0
    while hi - lo > tol:
        mid = (lo + hi) / 2
        if profit_at_bid(_with(a, price_per_sqm=1 - mid), bid)["profit"] > 0:
            lo = mid
        else:
            hi = mid
    return lo


def stale(a: dict, on: date, max_days: int = 365) -> list[str]:
    """Inputs older than max_days: a figure without a recent date is not evidence."""
    return [
        f"{k}: נכון ל־{v.as_of} ({v.age_days(on)} ימים)"
        for k, v in a.items()
        if isinstance(v, Assumption) and v.age_days(on) > max_days
    ]
