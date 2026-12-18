"""Unlevered QQQ hourly research book. No orders leave this module."""

from datetime import time
from math import isfinite
from statistics import mean

from .config import CostConfig
from .costs import CostModel
from .lab import stats

NAME = "NOISE_QQQ"
SLOTS = [time(h, 30) for h in range(9, 16)]


def complete(bars):
    return [b.t for b in bars] == SLOTS and all(
        all(isfinite(v) and v > 0 for v in (b.o, b.h, b.l, b.c, b.v))
        and b.l <= min(b.o, b.c) <= max(b.o, b.c) <= b.h
        for b in bars
    )


def simulate(bars, prior, prev_close, close, equity):
    """A full-session replay. Mark unavailable sessions explicitly outside this function."""
    if not complete(bars) or len(prior) != 14 or not all(map(complete, prior)):
        return None
    cfg = CostConfig()
    fees = CostModel(cfg)
    pv = volume = gross = friction = 0.0
    side = qty = 0
    orders = []
    high, low = max(bars[0].o, prev_close), min(bars[0].o, prev_close)
    for i, b in enumerate(bars):
        if i == 6:  # unconditional, pre-scheduled closing cross
            target, px = 0, close
        else:
            pv += (b.h + b.l + b.c) / 3 * b.v
            volume += b.v
            vwap = pv / volume
            width = mean(abs(day[i].c / day[0].o - 1) for day in prior)
            upper, lower = high * (1 + width), low * (1 - width)
            target = side
            if b.c > max(upper, vwap):
                target = 1
            elif b.c < min(lower, vwap):
                target = -1
            elif (side == 1 and b.c < max(upper, vwap)) or (
                side == -1 and b.c > min(lower, vwap)
            ):
                target = 0
            if target == side:
                continue
            px = bars[i + 1].o
        if target == side:
            continue
        if side:
            gross += side * qty * (px - orders[-1]["entry"])
            slip = (
                cfg.auction_slippage_bps
                if i == 6
                else cfg.half_spread_bps + cfg.slippage_bps
            )
            friction += fees.fees(qty, px, side > 0) + qty * px * slip / 10000
            orders[-1].update(
                exit=px, exit_time="16:00" if i == 6 else str(bars[i + 1].t)
            )
        side = target
        if side:
            qty = int(
                (equity + gross - friction)
                / (px * (1 + (cfg.half_spread_bps + cfg.slippage_bps) / 10000) + 0.005)
            )
            if qty <= 0:
                return None
            friction += (
                fees.fees(qty, px, side < 0)
                + qty * px * (cfg.half_spread_bps + cfg.slippage_bps) / 10000
            )
            orders.append(
                {
                    "side": side,
                    "shares": qty,
                    "entry": px,
                    "entry_time": str(bars[i + 1].t),
                }
            )
    return {
        "orders": orders,
        "returns": [(gross - k * friction) / equity for k in range(3)],
    }


def update(book, day, hours, daily):
    rows = book.setdefault("sessions", {})
    if str(day) in rows:
        return
    prior = [hours[d] for d in sorted(hours) if d < day and complete(hours[d])][-14:]
    previous = max((d for d in daily if d < day), default=None)
    row = (
        simulate(hours.get(day, []), prior, daily[previous], daily[day], book["equity"])
        if previous
        else None
    )
    rows[str(day)] = row
    book.update(trials=1, verdict="SHADOW", version=1)
    if row is None:
        return
    net = row["returns"][1]
    book["history"].append([str(day), net])
    book["trades"] += len(row["orders"])
    book["equity"] *= 1 + net
    book["metrics"] = {
        label: stats([r["returns"][k] for r in rows.values() if r], book["trades"])
        for k, label in enumerate(("gross", "net", "double"))
    }
