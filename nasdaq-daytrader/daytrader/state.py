"""Shared market state that every strategy reads: today's session stats per symbol
plus a rolling memory of previous days (ATR, closes, opening volume)."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime, time

from .models import Bar


@dataclass
class SymbolDay:
    day: date
    open: float = 0.0
    high: float = float("-inf")
    low: float = float("inf")
    close: float = 0.0
    pv: float = 0.0
    vol: float = 0.0
    open_vol: float = 0.0          # volume in the first `open_window` minutes
    px_at: dict = field(default_factory=dict)   # "HH:MM" -> close, for a few checkpoints

    @property
    def vwap(self) -> float:
        return self.pv / self.vol if self.vol else self.close


class MarketState:
    CHECKPOINTS = ("09:59", "10:00", "10:25", "15:25", "15:29", "15:30")

    def __init__(self, open_window_min: int = 5, history: int = 20):
        self.open_window = open_window_min
        self.today: dict[str, SymbolDay] = {}
        self.hist: dict[str, deque] = {}        # deque of finished SymbolDay
        self.history = history
        self._atr_cache: dict[tuple, float | None] = {}

    # ---------- updates ----------
    def update(self, bar: Bar) -> SymbolDay:
        d = self.today.get(bar.symbol)
        if d is None or d.day != bar.ts.date():
            if d is not None:
                self.hist.setdefault(bar.symbol, deque(maxlen=self.history)).append(d)
            d = self.today[bar.symbol] = SymbolDay(day=bar.ts.date(), open=bar.open)
        d.high, d.low, d.close = max(d.high, bar.high), min(d.low, bar.low), bar.close
        d.pv += (bar.high + bar.low + bar.close) / 3 * bar.volume
        d.vol += bar.volume
        mins = (bar.ts.hour * 60 + bar.ts.minute) - (9 * 60 + 30)
        if mins < self.open_window:
            d.open_vol += bar.volume
        key = bar.ts.strftime("%H:%M")
        if key in self.CHECKPOINTS:
            d.px_at[key] = bar.close
        return d

    def seed_daily(self, symbol: str, rows: list[dict]) -> None:
        """Pre-load daily history (live mode): rows of {day, open, high, low, close}."""
        dq = self.hist.setdefault(symbol, deque(maxlen=self.history))
        for r in rows:
            sd = SymbolDay(day=r["day"], open=r["open"], high=r["high"], low=r["low"], close=r["close"])
            sd.open_vol = r.get("open_vol", 0.0)
            dq.append(sd)

    # ---------- reads ----------
    def day(self, symbol: str) -> SymbolDay | None:
        return self.today.get(symbol)

    def prev_close(self, symbol: str) -> float | None:
        h = self.hist.get(symbol)
        return h[-1].close if h else None

    def atr(self, symbol: str, n: int = 14) -> float | None:
        d = self.today.get(symbol)
        key = (symbol, d.day if d else None, n, len(self.hist.get(symbol, ())))
        if key not in self._atr_cache:
            self._atr_cache[key] = self._atr(symbol, n)
        return self._atr_cache[key]

    def _atr(self, symbol: str, n: int) -> float | None:
        h = list(self.hist.get(symbol, []))[-(n + 1):]
        if len(h) < 3:
            return None
        trs = [max(b.high - b.low, abs(b.high - a.close), abs(b.low - a.close)) for a, b in zip(h, h[1:])]
        return sum(trs) / len(trs)

    def rel_open_volume(self, symbol: str, n: int = 14) -> float | None:
        h = [x.open_vol for x in list(self.hist.get(symbol, []))[-n:] if x.open_vol > 0]
        d = self.today.get(symbol)
        if len(h) < 3 or d is None:
            return None
        return d.open_vol / (sum(h) / len(h))

    def ret_from_open(self, symbol: str) -> float:
        d = self.today.get(symbol)
        return d.close / d.open - 1 if d and d.open else 0.0
