"""Forward paper journal only. One planned entry and one timed exit, no broker."""

from datetime import datetime, timedelta

from . import integrity
from . import pulse
from .costs import profile
from .feeds import ET

REVISION = "public-tiered-v2"
# Direct IBKR Pro US equities, first 300k shares/month, assumed Nasdaq taker.
# https://www.interactivebrokers.com/en/pricing/commissions-stocks.php
# https://www.interactivebrokers.com/en/accounts/fees/INETstkfee.php
TIERED = profile("ibkr-tiered")


def leg(ref, qty, buy):
    price = TIERED.fill_price(ref, buy)
    commission = TIERED.commission(qty, price)
    venue = qty * (0.003 * min(1.0, price) + 0.00020 + 0.000003) + commission * (
        0.000175 + 0.00056
    )
    regulatory = TIERED.regulatory(qty, price, not buy)
    friction = qty * abs(price - ref)
    fixed = min(max(1.0, qty * 0.005), qty * price * 0.01)
    return {
        "fixed_ex_regulatory": fixed,
        "side": "buy" if buy else "sell",
        "price": price,
        "qty": qty,
        "commission": commission,
        "venue": venue,
        "regulatory": regulatory,
        "friction": friction,
        "cost": friction + commission + venue + regulatory,
    }


def hurdle(price, estimate):
    qty = int(pulse.CASH * pulse.WEIGHT / price)
    cost = (
        sum(leg(price, qty, b)["cost"] for b in (True, False)) * 10000 / (price * qty)
        if qty
        else None
    )
    return {
        **estimate,
        "cost": cost,
        "pass": cost is not None
        and estimate["lower"] is not None
        and estimate["lower"] > 1.25 * cost,
    }


def planned(day, t):
    start = datetime.fromisoformat(day).replace(
        hour=9, minute=30, tzinfo=ET
    ) + timedelta(minutes=t)
    return [(start + timedelta(minutes=m)).isoformat() for m in (5, 15)]


def settle(day, bars, row, symbol):
    t = row["t"]
    if integrity.interval(bars.get(symbol, {}), t + 5, t + 15, 1):
        return None
    if row.get("revision") != REVISION:
        old = pulse.outcome(bars, t, symbol, 1)
        return {"r": old} if old is not None else None
    tape = bars.get(symbol, {})
    a, b = tape[t + 5].open, tape[t + 15].open
    qty = int(pulse.CASH * pulse.WEIGHT / a)
    signal = row.get("signal") or {}
    if signal.get("cost_gate") and symbol == row.get("symbol"):
        reference = signal["facts"]["price"]
        if not integrity.price(reference):
            return None
        qty = min(qty, int(pulse.CASH * pulse.WEIGHT / reference))
    if not qty:
        return None
    at, exit_at = planned(day, t)
    buy = leg(a, qty, True) | {"at": at, "trigger": "signal"}
    sell = leg(b, qty, False) | {"at": exit_at, "trigger": "time_exit_10m"}
    gross = qty * (b - a)
    cost = buy["cost"] + sell["cost"]
    result = {
        "fills": [buy, sell],
        "r": [(gross - k * cost) / pulse.CASH for k in range(3)],
    }
    # Same target budget, minute pair and cost model, rounded down to whole shares.
    if symbol != "QQQ":
        benchmark = settle(day, bars, row, "QQQ")
        if benchmark:
            result["benchmark"] = {"symbol": "QQQ", "r": benchmark["r"]}
    return result


def signal(c):
    return {
        "rules": [
            k for k in ("lag", "spread", "flow") if c.get("strength", {}).get(k, 0) > 0
        ],
        "estimate": c.get("estimate"),
        **{k: c.get(k) for k in ("gap", "z", "pressure", "volume")},
    }


def reconciled(day, row):
    """Never promote a result whose recorded dollar amounts disagree with its ledger."""
    from math import isclose

    try:
        buy, sell = row["fills"]
        qty = buy["qty"]
        if (
            not integrity.price(buy["price"])
            or not integrity.price(sell["price"])
            or type(qty) is not int
            or qty <= 0
            or qty != sell["qty"]
            or buy["side"] != "buy"
            or sell["side"] != "sell"
        ):
            return False
        if planned(day, row["t"]) != [buy["at"], sell["at"]]:
            return False
        net = qty * (sell["price"] - buy["price"]) - sum(
            l["commission"] + l["venue"] + l["regulatory"] for l in (buy, sell)
        )
        cost = buy["cost"] + sell["cost"]
        return (
            cost > 0
            and len(row["r"]) == 3
            and all(
                isclose((net + cost * k) / pulse.CASH, v, abs_tol=1e-12)
                for k, v in zip((1, 0, -1), row["r"])
            )
        )
    except (ValueError, TypeError, KeyError, OverflowError):
        return False


def compare(price, qty):
    """Round-trip cost in basis points of notional under each named profile, same order."""
    fixed = profile("fixed-conservative")
    buy, sell = fixed.fill_price(price, True), fixed.fill_price(price, False)
    legacy = qty * (buy - sell) + fixed.fees(qty, buy, False) + fixed.fees(qty, sell, True)
    tiered = sum(leg(price, qty, b)["cost"] for b in (True, False))
    return {
        "fixed-conservative": legacy * 10000 / (price * qty),
        "ibkr-tiered": tiered * 10000 / (price * qty),
    }
