"""Opening-Range Breakout with VWAP and volume confirmation.

Per symbol, per day:
1. Record the high/low of the first N minutes (the opening range, default 15).
2. After the range closes, go LONG when a 1-min bar closes above the range high,
   above VWAP, on volume >= min_rel_volume x the average range-bar volume.
   SHORT is the mirror image (below range low and below VWAP).
3. Stop: the range midpoint, clamped to 0.3%-1.5% of price.  Target: 2R.
4. After +1R the stop moves to breakeven (handled by the engine).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from .config import StrategyConfig
from .models import Bar, Side, Signal


@dataclass
class _DayState:
    day: date
    or_high: float = float("-inf")
    or_low: float = float("inf")
    or_vols: list[float] = field(default_factory=list)
    pv: float = 0.0
    vol: float = 0.0
    entries: int = 0
    traded_sides: set = field(default_factory=set)

    @property
    def vwap(self) -> float:
        return self.pv / self.vol if self.vol else 0.0


class ORBVwapStrategy:
    name = "ORB15 + VWAP + RelVol"

    def __init__(self, cfg: StrategyConfig):
        self.cfg = cfg
        self.state: dict[str, _DayState] = {}

    def vwap(self, symbol: str) -> float:
        st = self.state.get(symbol)
        return st.vwap if st else 0.0

    def on_bar(self, bar: Bar, has_position: bool) -> Signal | None:
        c = self.cfg
        st = self.state.get(bar.symbol)
        if st is None or st.day != bar.ts.date():
            st = self.state[bar.symbol] = _DayState(day=bar.ts.date())
        typical = (bar.high + bar.low + bar.close) / 3
        st.pv += typical * bar.volume
        st.vol += bar.volume

        session_open = bar.ts.replace(hour=9, minute=30, second=0, microsecond=0)
        or_end = session_open + timedelta(minutes=c.opening_range_minutes)
        if bar.ts < or_end:
            st.or_high = max(st.or_high, bar.high)
            st.or_low = min(st.or_low, bar.low)
            st.or_vols.append(bar.volume)
            return None
        if has_position or not st.or_vols or st.entries >= c.max_entries_per_symbol:
            return None

        avg_or_vol = sum(st.or_vols) / len(st.or_vols)
        rel_vol = bar.volume / avg_or_vol if avg_or_vol else 0.0
        if rel_vol < c.min_rel_volume:
            return None
        mid = (st.or_high + st.or_low) / 2
        px = bar.close

        side = None
        if px > st.or_high and px > st.vwap and Side.LONG not in st.traded_sides:
            side, stop = Side.LONG, mid
        elif c.allow_shorts and px < st.or_low and px < st.vwap and Side.SHORT not in st.traded_sides:
            side, stop = Side.SHORT, mid
        if side is None:
            return None

        dist = abs(px - stop)
        dist = min(max(dist, px * c.min_stop_pct), px * c.max_stop_pct)
        sign = 1 if side is Side.LONG else -1
        stop = px - sign * dist
        target = px + sign * dist * c.reward_risk
        st.entries += 1
        st.traded_sides.add(side)
        reason = (f"ORB {side.value}: close {px:.2f} vs range {st.or_low:.2f}-{st.or_high:.2f}, "
                  f"VWAP {st.vwap:.2f}, relvol {rel_vol:.1f}x")
        return Signal(bar.symbol, side, stop, target, reason, reward_risk=c.reward_risk)
