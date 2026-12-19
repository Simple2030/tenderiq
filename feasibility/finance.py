"""The CFO's view of a bid: where the profit comes from, how the project is funded, and what each bid
level buys in return, risk and chance of winning.

Everything here is read off the monthly cash flow (cashflow.run), so it reconciles to the cent with
the cash-flow page: the bridge sums to the profit, sources equal uses.

Value, not profit, decides the bid. A bid that earns a profit but returns less than the equity's
required return destroys value: the same equity could earn the hurdle elsewhere. So the bid ladder
and the expected-value search use the NPV of the equity flows at the hurdle rate, not the profit.
"""

from __future__ import annotations

from .cashflow import _v, npv, run


def bridge(a: dict, bid: float) -> list[dict]:
    """Revenue down to profit, line by line, in shekels (nominal, as the cash flow spends them).

    Indexation is the gap between the indexed construction cost the cash flow pays and the same
    cost at today's prices; every other line is computed as the cash flow computes it.
    """
    cf = run(a, bid)
    m = cf.metrics
    units = _v(a, "units")
    hard = _v(a, "build_main_sqm") * _v(a, "cost_main_per_sqm") + _v(a, "build_service_sqm") * _v(a, "cost_service_per_sqm")
    contingency = hard * _v(a, "contingency_rate")
    soft = hard * _v(a, "soft_cost_rate")
    consultants = units * _v(a, "consultants_per_unit")
    land = bid
    tax = bid * _v(a, "purchase_tax")
    dev = _v(a, "dev_costs_rmi")
    levies = _v(a, "levies")
    index = m["cost_before_finance"] - (land + tax + dev + levies + hard + contingency + soft + consultants)
    rows = [
        ("revenue", "הכנסות נטו (בלי מע״מ)", m["revenue_net"]),
        ("land", "קרקע (ההצעה)", -land),
        ("purchase_tax", "מס רכישה", -tax),
        ("dev_costs", "הוצאות פיתוח לרמ״י", -dev),
        ("levies", "היטלים ואגרות", -levies),
        ("hard", "בנייה (עלות ישירה)", -hard),
        ("contingency", "בלת״מ", -contingency),
        ("index", "הצמדה למדד תשומות", -index),
        ("soft", "ניהול, שיווק, משפטי", -soft),
        ("consultants", "יועצים ותכנון", -consultants),
        ("interest", "ריבית אשראי", -m["interest"]),
        ("fees", "עמלות ערבויות חוק מכר", -m["guarantee_fees"]),
    ]
    out = [{"key": k, "name": n, "value": v, "per_unit": v / units, "share_of_revenue": v / m["revenue_net"]}
           for k, n, v in rows]
    out.append({"key": "profit", "name": "רווח לפני מס", "value": m["profit"], "per_unit": m["profit"] / units,
                "share_of_revenue": m["profit"] / m["revenue_net"]})
    return out


def sources_uses(a: dict, bid: float) -> dict:
    """What the project spends and who pays for it, before buyers' final payments repay the bank.

    Uses: every cost before finance plus interest and guarantee fees. Sources: the equity put in,
    the bank's draws (capitalised interest included), and buyers' money spent on construction; the
    last is the remainder, so sources equal uses by construction.
    """
    cf = run(a, bid)
    m = cf.metrics
    uses = m["cost_before_finance"] + m["interest"] + m["guarantee_fees"]
    equity = -sum(f for f in cf.equity if f < 0)
    draws, prev = 0.0, 0.0
    for d in cf.debt:
        if d > prev:
            draws += d - prev
        prev = d
    buyers = uses - equity - draws
    return {
        "uses": uses,
        "sources": {"equity": equity, "bank": draws, "buyers": buyers},
        "shares": {"equity": equity / uses, "bank": draws / uses, "buyers": buyers / uses},
        "peak_debt": m["peak_debt"],
        "peak_equity": m["peak_equity"],
        "loan_to_cost": m["peak_debt"] / uses,
        "interest_cover": m["profit"] / m["interest"] if m["interest"] else None,
    }


def unit_economics(a: dict, bid: float) -> dict:
    """Per housing unit and per square metre: the numbers developers quote to each other."""
    cf = run(a, bid)
    m = cf.metrics
    units = _v(a, "units")
    sellable = units * _v(a, "avg_unit_sqm")
    land_all_in = bid * (1 + _v(a, "purchase_tax")) + _v(a, "dev_costs_rmi")
    return {
        "price_per_unit": m["revenue_net"] / units,
        "land_all_in_per_unit": land_all_in / units,
        "land_share_of_revenue": land_all_in / m["revenue_net"],
        "cost_per_unit": m["total_cost"] / units,
        "cost_per_sellable_sqm": m["total_cost"] / sellable,
        "revenue_per_sellable_sqm": m["revenue_net"] / sellable,
        "profit_per_unit": m["profit"] / units,
        "profit_per_sellable_sqm": m["profit"] / sellable,
    }


def equity_npv(a: dict, bid: float, hurdle: float) -> float:
    """NPV of the equity's flows at the equity's required return: value created above the hurdle."""
    return npv(run(a, bid).equity, hurdle)


def share_below(quantiles: list[float], x: float) -> float:
    """Share of a distribution below x, read off its 101 percentiles by linear interpolation."""
    q = quantiles
    if x <= q[0]:
        return 0.0
    if x >= q[-1]:
        return 1.0
    for i in range(1, len(q)):
        if x <= q[i]:
            lo, hi = q[i - 1], q[i]
            f = (x - lo) / (hi - lo) if hi > lo else 1.0
            return (i - 1 + f) / (len(q) - 1)
    return 1.0


def ladder(a: dict, bids: list[float], appraisal: float, hurdle: float, p_win, worth_q: list[float] | None) -> list[dict]:
    """One row per bid: what it costs per unit, what it returns, the chance of winning with it, the
    chance it misses the hurdle (share of simulated scenarios whose own maximum bid is below it), and
    the expected value created: P(win) × equity NPV at the hurdle."""
    units = _v(a, "units")
    rows = []
    for b in bids:
        m = run(a, b).metrics
        v = equity_npv(a, b, hurdle)
        pw = p_win(b / appraisal)
        rows.append({
            "bid": b, "ratio": b / appraisal,
            "land_per_unit": (b * (1 + _v(a, "purchase_tax")) + _v(a, "dev_costs_rmi")) / units,
            "profit": m["profit"], "profit_on_cost": m["profit_on_cost"], "equity_irr": m["equity_irr"],
            "peak_equity": m["peak_equity"], "equity_npv": v, "p_win": pw,
            "p_miss_hurdle": share_below(worth_q, b) if worth_q else None,
            "expected_value": pw * v,
        })
    return rows


def best_value_bid(a: dict, appraisal: float, hurdle: float, p_win, low: float, high: float, steps: int = 40) -> dict:
    """The bid that maximises P(win) × equity NPV at the hurdle. Above the base-case maximum bid the
    NPV turns negative, so the optimum always sits below it: the rule a CFO can sign."""
    grid = []
    for i in range(steps + 1):
        b = low + (high - low) * i / steps
        v = equity_npv(a, b, hurdle)
        pw = p_win(b / appraisal)
        grid.append({"bid": b, "p_win": pw, "equity_npv": v, "ev": pw * v})
    best = max(grid, key=lambda g: g["ev"])
    return {"grid": grid, "best": best}


def irr_matrix(a: dict, bids: list[float], price_steps: list[float]) -> dict:
    """Equity IRR for each bid against each change in the sale price: the table a credit committee asks for."""
    grid = []
    for s in price_steps:
        b2 = dict(a)
        base = a["price_per_sqm"]
        b2["price_per_sqm"] = type(base)(base.value * (1 + s), base.source, base.as_of, base.confidence) \
            if hasattr(base, "value") else base * (1 + s)
        grid.append([run(b2, b).metrics["equity_irr"] for b in bids])
    return {"bids": bids, "price_steps": price_steps, "equity_irr": grid}
