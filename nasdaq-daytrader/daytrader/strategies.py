"""Strategy library.  Each strategy is small, rule-based and based on an intraday
effect described in public research - so its parameters can be tested out-of-sample
instead of being curve-fit.

* ORB      - "stocks in play" opening-range breakout: trade the direction of the first
             5-minute candle, only on symbols with unusually high opening volume,
             stop = 10% of daily ATR, hold to the close (or to a target).
* IMOM     - intraday momentum on QQQ: the return from yesterday's close to 10:00
             tends to continue into the last half hour; enter 15:30, exit at the close.
* VWAPREV  - midday mean reversion: when a stock stretches far from VWAP on a
             quiet-market day, fade it back toward VWAP.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import time, timedelta

from .models import Bar, Side, Signal
from .state import MarketState


class Strategy:
    name = "base"

    def __init__(self):
        self._done: dict[tuple, bool] = {}

    def _once(self, bar: Bar, tag: str = "") -> bool:
        k = (bar.symbol, bar.ts.date(), tag)
        if k in self._done:
            return False
        self._done[k] = True
        return True

    def on_bar(self, bar: Bar, ms: MarketState, has_position: bool) -> Signal | None:  # pragma: no cover
        raise NotImplementedError


# ------------------------------------------------------------------ ORB
@dataclass
class ORBParams:
    minutes: int = 5
    min_rel_volume: float = 1.5        # opening volume vs. its 14-day average
    stop_atr: float = 0.10             # stop distance = 10% of daily ATR
    reward_risk: float | None = None   # None = hold to the close
    use_vwap_filter: bool = True
    min_price: float = 5.0


class ORB(Strategy):
    name = "ORB"

    def __init__(self, p: ORBParams | None = None):
        super().__init__()
        self.p = p or ORBParams()
        self._range: dict[tuple, list] = {}

    def on_bar(self, bar, ms, has_position):
        p = self.p
        key = (bar.symbol, bar.ts.date())
        start = bar.ts.replace(hour=9, minute=30, second=0, microsecond=0)
        if bar.ts < start + timedelta(minutes=p.minutes):
            r = self._range.setdefault(key, [bar.open, bar.high, bar.low, bar.close])
            r[1], r[2], r[3] = max(r[1], bar.high), min(r[2], bar.low), bar.close
            return None
        r = self._range.get(key)
        if r is None or has_position or bar.ts.time() > time(11, 30) or bar.close < p.min_price:
            return None
        o, hi, lo, c = r
        if c == o:
            return None
        rel = ms.rel_open_volume(bar.symbol)
        atr = ms.atr(bar.symbol)
        if rel is None or atr is None or rel < p.min_rel_volume:
            return None
        d = ms.day(bar.symbol)
        long = c > o
        if long and bar.close > hi and (not p.use_vwap_filter or bar.close > d.vwap):
            side = Side.LONG
        elif not long and bar.close < lo and (not p.use_vwap_filter or bar.close < d.vwap):
            side = Side.SHORT
        else:
            return None
        if not self._once(bar):
            return None
        dist = max(p.stop_atr * atr, bar.close * 0.002)
        sign = 1 if side is Side.LONG else -1
        rr = p.reward_risk
        return Signal(bar.symbol, side, bar.close - sign * dist,
                      bar.close + sign * dist * rr if rr else None,
                      f"ORB{p.minutes} {side.value}: relvol {rel:.1f}x, ATR {atr:.2f}, range {lo:.2f}-{hi:.2f}",
                      reward_risk=rr, strategy=self.name)


# ------------------------------------------------------------------ IMOM
@dataclass
class IMOMParams:
    symbol: str = "QQQ"
    threshold: float = 0.002          # |first-half-hour return| needed
    stop_pct: float = 0.004
    entry: str = "15:30"


class IntradayMomentum(Strategy):
    name = "IMOM"

    def __init__(self, p: IMOMParams | None = None):
        super().__init__()
        self.p = p or IMOMParams()

    def on_bar(self, bar, ms, has_position):
        p = self.p
        if bar.symbol != p.symbol or has_position or bar.ts.strftime("%H:%M") != p.entry:
            return None
        d, pc = ms.day(bar.symbol), ms.prev_close(bar.symbol)
        px10 = d.px_at.get("09:59") or d.px_at.get("10:00") or d.px_at.get("10:25") if d else None
        if not pc or not px10:
            return None
        r = px10 / pc - 1
        if abs(r) < p.threshold or not self._once(bar):
            return None
        side = Side.LONG if r > 0 else Side.SHORT
        sign = 1 if r > 0 else -1
        return Signal(bar.symbol, side, bar.close * (1 - sign * p.stop_pct), None,
                      f"IMOM: close->10:00 return {r:+.2%}", reward_risk=None,
                      strategy=self.name, late_entry_ok=True)


# ------------------------------------------------------------------ VWAP reversion
@dataclass
class VWAPRevParams:
    stretch_atr: float = 0.35         # distance from VWAP, in daily ATRs, to trigger
    stop_mult: float = 0.6            # stop beyond entry, as a fraction of the stretch
    max_market_move: float = 0.005    # skip when QQQ has moved > 0.5% from the open (trend day)
    window: tuple = (time(11, 0), time(14, 30))
    market: str = "QQQ"


class VWAPReversion(Strategy):
    name = "VWAPREV"

    def __init__(self, p: VWAPRevParams | None = None):
        super().__init__()
        self.p = p or VWAPRevParams()

    def on_bar(self, bar, ms, has_position):
        p = self.p
        if has_position or not (p.window[0] <= bar.ts.time() <= p.window[1]):
            return None
        if abs(ms.ret_from_open(p.market)) > p.max_market_move:
            return None
        atr, d = ms.atr(bar.symbol), ms.day(bar.symbol)
        if atr is None or d is None:
            return None
        gap = bar.close - d.vwap
        if abs(gap) < p.stretch_atr * atr or not self._once(bar):
            return None
        side = Side.SHORT if gap > 0 else Side.LONG
        sign = 1 if side is Side.LONG else -1
        stop = bar.close - sign * abs(gap) * p.stop_mult
        return Signal(bar.symbol, side, stop, d.vwap,
                      f"VWAPREV {side.value}: {gap:+.2f} from VWAP {d.vwap:.2f} ({abs(gap)/atr:.2f} ATR)",
                      reward_risk=None, strategy=self.name)


def default_strategies() -> list[Strategy]:
    return [ORB(), IntradayMomentum(), VWAPReversion()]
