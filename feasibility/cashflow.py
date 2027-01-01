"""Monthly cash flow of a residential project under Israeli bank accompaniment (ליווי בנקאי).

The static model answers "what is the land worth at a target profit". This one answers what the
static model cannot: when the money goes out and comes back, how much equity is tied up at the worst
month, how much the bank lends, what the delay of a permit costs, and the IRR on the equity.

Timeline (months from winning the tender, month 0):
    0                land price, purchase tax and RMI development costs are paid
    1 .. P           planning until the permit; consultants' first share is spent
    P                building levies are paid with the permit
    P+1 .. P+C       construction; hard cost follows an S-curve and is indexed monthly
    P+C+1            delivery; buyers pay their last share
    S ..             sales from month S at a steady pace until sold out

Buyers (the Sale Law pattern): a down payment at signing; then their payments follow construction
progress; a final share at delivery. A unit sold after some progress pays the progress to date at
signing. Their money is held in the project account and funds construction.

Financing, in order: equity until the bank's equity requirement is met; then buyers' money; then the
credit line. Interest accrues monthly on the drawn balance and is capitalised. Sale Law guarantees
cost a fee on the buyers' money received until delivery. A surplus repays the credit line first;
what remains stays in the project account and is released to equity at the end.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .model import VAT, Assumption

TIMELINE = {
    "months_to_permit": "months from winning to a building permit",
    "construction_months": "months of construction",
    "presale_start_month": "month sales start (from winning)",
    "absorption_units_per_month": "units sold per month",
    "buyer_down_payment": "share paid by a buyer at signing",
    "buyer_delivery_payment": "share paid by a buyer at delivery",
    "equity_share": "equity required by the bank: share of total cost before finance",
    "guarantee_fee_annual": "annual fee on Sale Law guarantees",
    "construction_index_annual": "construction input index growth per year",
    "price_growth_annual": "sale price growth per year",
    "discount_rate_annual": "discount rate for NPV",
}


def _v(a: dict, key: str) -> float:
    item = a[key]
    return float(item.value if isinstance(item, Assumption) else item)


def s_curve(n: int, steepness: float = 2.0) -> list[float]:
    """Monthly shares of construction spend, slow at the start and the end, summing to one."""
    if n <= 0:
        return []
    cum = [0.0]
    for k in range(1, n + 1):
        x = k / n
        cum.append(x**steepness / (x**steepness + (1 - x) ** steepness))
    return [cum[k] - cum[k - 1] for k in range(1, n + 1)]


def irr(flows: list[float], lo: float = -0.99, hi: float = 1.0, tol: float = 1e-10) -> float | None:
    """Monthly internal rate of return by bisection; None when the flows never change sign."""
    if not (any(f < 0 for f in flows) and any(f > 0 for f in flows)):
        return None

    def npv(r: float) -> float:
        return sum(f / (1 + r) ** t for t, f in enumerate(flows))

    f_lo, f_hi = npv(lo), npv(hi)
    while f_lo * f_hi > 0 and hi < 100:
        hi *= 2
        f_hi = npv(hi)
    if f_lo * f_hi > 0:
        return None
    for _ in range(300):
        mid = (lo + hi) / 2
        f_mid = npv(mid)
        if abs(f_mid) < tol:
            break
        if f_lo * f_mid < 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2


def annual(monthly: float | None) -> float | None:
    return None if monthly is None else (1 + monthly) ** 12 - 1


def npv(flows: list[float], annual_rate: float) -> float:
    r = (1 + annual_rate) ** (1 / 12) - 1
    return sum(f / (1 + r) ** t for t, f in enumerate(flows))


@dataclass
class CashFlow:
    months: int
    costs: list[float]  # project costs before finance, per month
    receipts: list[float]  # buyers' payments net of VAT, per month
    interest: list[float]
    fees: list[float]
    equity: list[float]  # equity in (negative) and out (positive), per month
    debt: list[float]  # credit line balance at month end
    account: list[float]  # project account balance at month end
    units_sold: list[float]
    progress: list[float]  # cumulative construction progress at month end
    delivery_month: int
    sellout_month: int | None
    metrics: dict


def run(a: dict, bid: float) -> CashFlow:
    """The project month by month if we pay `bid` for the land."""
    P = int(round(_v(a, "months_to_permit")))
    C = int(round(_v(a, "construction_months")))
    S = int(round(_v(a, "presale_start_month")))
    pace = _v(a, "absorption_units_per_month")
    units = _v(a, "units")
    down, at_delivery = _v(a, "buyer_down_payment"), _v(a, "buyer_delivery_payment")
    progress_share = 1 - down - at_delivery
    D = P + C + 1  # delivery month
    sell_months = math.ceil(units / pace) if pace > 0 else 10**6
    T = max(D, S + sell_months) + 1
    T = min(T, 240)

    idx_m = (1 + _v(a, "construction_index_annual")) ** (1 / 12) - 1
    grow_m = (1 + _v(a, "price_growth_annual")) ** (1 / 12) - 1
    rate_m = _v(a, "finance_rate_annual") / 12
    fee_m = _v(a, "guarantee_fee_annual") / 12

    hard = _v(a, "build_main_sqm") * _v(a, "cost_main_per_sqm") + _v(a, "build_service_sqm") * _v(a, "cost_service_per_sqm")
    soft = hard * _v(a, "soft_cost_rate")
    contingency = hard * _v(a, "contingency_rate")
    consultants = units * _v(a, "consultants_per_unit")

    costs = [0.0] * T
    costs[0] += bid * (1 + _v(a, "purchase_tax")) + _v(a, "dev_costs_rmi")
    for t in range(1, P + 1):
        costs[t] += 0.4 * consultants / max(P, 1)
    costs[min(P, T - 1)] += _v(a, "levies")
    curve = s_curve(C)
    progress = [0.0] * T
    done = 0.0
    for k, w in enumerate(curve):
        t = P + 1 + k
        factor = (1 + idx_m) ** t
        costs[t] += (hard + contingency) * w * factor + 0.6 * consultants / C
        done += w
        progress[t] = done
    for t in range(P + 1 + C, T):
        progress[t] = 1.0
    span = D  # management, marketing, legal: evenly from month 1 to delivery
    for t in range(1, span + 1):
        costs[t] += soft / span

    # Sales and buyers' payments
    unit_price = _v(a, "avg_unit_sqm") * _v(a, "price_per_sqm") / (1 + VAT)
    sold = [0.0] * T
    left = units
    for t in range(S, T):
        q = min(pace, left)
        sold[t], left = q, left - q
        if left <= 1e-9:
            break
    sellout = next((t for t in range(T) if sum(sold[: t + 1]) >= units - 1e-9), None)
    receipts = [0.0] * T
    signed_value = 0.0  # value of contracts signed so far (net), at their own prices
    for t in range(T):
        value = sold[t] * unit_price * (1 + grow_m) ** t
        prog_now = progress[t]
        prog_before = progress[t - 1] if t else 0.0
        if t < D:
            receipts[t] += value * (down + progress_share * prog_now)  # new: down plus progress to date
            receipts[t] += signed_value * progress_share * (prog_now - prog_before)  # earlier contracts
        else:
            receipts[t] += value  # after delivery, all at once
        signed_value += value if t < D else 0.0
        if t == D:
            receipts[t] += signed_value * at_delivery

    # Financing
    base_cost = sum(costs)
    equity_needed = _v(a, "equity_share") * base_cost
    eq_in = 0.0
    debt = account = 0.0
    held = 0.0  # buyers' money received before delivery (guarantees outstanding)
    out = {k: [0.0] * T for k in ("interest", "fees", "equity", "debt", "account")}
    for t in range(T):
        interest = debt * rate_m
        fee = held * fee_m if t <= D else 0.0
        held = 0.0 if t >= D else held + receipts[t]
        need = costs[t] + interest + fee
        account += receipts[t]
        if eq_in < equity_needed - 1e-6:  # equity goes first, buyers' money waits in the account
            e = min(need, equity_needed - eq_in)
            eq_in += e
            out["equity"][t] -= e
            need -= e
        use = min(need, account)
        account -= use
        need -= use
        debt += need  # the credit line takes the rest, interest included
        repay = min(debt, account) if t >= D or account > 0 else 0.0
        debt -= repay
        account -= repay
        out["interest"][t], out["fees"][t] = interest, fee
        out["debt"][t], out["account"][t] = debt, account
    out["equity"][-1] += account - debt  # release at the end
    out["account"][-1] = 0.0

    revenue = sum(receipts)
    finance = sum(out["interest"]) + sum(out["fees"])
    total = base_cost + finance
    profit = revenue - total
    project_flows = [r - c for r, c in zip(receipts, costs)]
    m_irr_eq = irr(out["equity"])
    m_irr_pr = irr(project_flows)
    cum_eq, peak_eq = 0.0, 0.0
    for f in out["equity"]:
        cum_eq += f
        peak_eq = min(peak_eq, cum_eq)
    eq_back = next((t for t in range(T) if sum(out["equity"][: t + 1]) >= 0 and t > 0), None)
    metrics = {
        "revenue_net": revenue,
        "cost_before_finance": base_cost,
        "interest": sum(out["interest"]),
        "guarantee_fees": sum(out["fees"]),
        "total_cost": total,
        "profit": profit,
        "profit_on_cost": profit / total,
        "profit_on_revenue": profit / revenue if revenue else None,
        "project_irr": annual(m_irr_pr),
        "equity_irr": annual(m_irr_eq),
        "npv": npv(project_flows, _v(a, "discount_rate_annual")),
        "peak_equity": -peak_eq,
        "peak_debt": max(out["debt"]),
        "equity_multiple": sum(f for f in out["equity"] if f > 0) / -sum(f for f in out["equity"] if f < 0),
        "equity_payback_month": eq_back,
        "delivery_month": D,
        "sellout_month": sellout,
        "months": T,
    }
    return CashFlow(T, costs, receipts, out["interest"], out["fees"], out["equity"], out["debt"],
                    out["account"], sold, progress, D, sellout, metrics)


def max_bid(a: dict, metric: str, target: float, hi: float | None = None) -> float | None:
    """The highest land price at which `metric` (profit_on_cost or equity_irr) still reaches `target`."""
    def ok(b: float) -> bool:
        v = run(a, b).metrics[metric]
        return v is not None and v >= target

    lo = 0.0
    if not ok(lo):
        return None
    hi = hi or _v(a, "units") * _v(a, "avg_unit_sqm") * _v(a, "price_per_sqm")
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if ok(mid) else (lo, mid)
        if hi - lo < 1000:
            break
    return lo
