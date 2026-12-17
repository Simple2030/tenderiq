"""Market-data sources.

* SyntheticFeed      - offline generator for testing the plumbing (NOT real prices).
* AlpacaReplayFeed   - real historical 1-minute bars from Alpaca, replayed bar by bar.
* run_alpaca_live    - real-time 1-minute bars over Alpaca's WebSocket.
"""
from __future__ import annotations

import math
import os
import random
import threading
import time as _time
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from typing import Iterator
from zoneinfo import ZoneInfo

from .models import Bar

ET = ZoneInfo("America/New_York")
SESSION_OPEN, SESSION_CLOSE = time(9, 30), time(16, 0)


def trading_days(start: date, n: int) -> list[date]:
    days, d = [], start
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return days


# ---------------------------------------------------------------- synthetic
_PROFILE = {"QQQ": (500, 0.20), "NVDA": (180, 0.50), "TSLA": (400, 0.60), "AMD": (210, 0.55),
            "AAPL": (250, 0.25), "MSFT": (480, 0.22), "META": (650, 0.35), "AMZN": (230, 0.32),
            "AVGO": (350, 0.45), "GOOGL": (300, 0.30)}


class SyntheticFeed:
    """Random-walk minute bars with a market factor, U-shaped intraday volatility and
    volume, and occasional trend days.  Useful to test the engine - it says nothing
    about whether a strategy makes money."""

    def __init__(self, symbols: list[str], days: list[date], seed: int = 7):
        self.symbols, self.days, self.rng = symbols, days, random.Random(seed)
        self.prices = {s: float(_PROFILE.get(s, (100, 0.4))[0]) for s in symbols}

    def __iter__(self) -> Iterator[list[Bar]]:
        rng = self.rng
        for d in self.days:
            mkt_drift = rng.gauss(0, 0.004) if rng.random() < 0.35 else 0.0   # trend day?
            sym_drift = {s: rng.gauss(0, 0.004) if rng.random() < 0.3 else 0.0 for s in self.symbols}
            for s in self.symbols:                                            # overnight gap
                self.prices[s] *= math.exp(rng.gauss(0, 0.008))
            for m in range(390):
                ts = datetime.combine(d, SESSION_OPEN, ET) + timedelta(minutes=m)
                u = 1.0 + 1.6 * math.exp(-m / 25) + 0.8 * math.exp(-(389 - m) / 30)  # U-shape
                mkt = rng.gauss(0, 1)
                batch = []
                for s in self.symbols:
                    vol_a = _PROFILE.get(s, (100, 0.4))[1]
                    sigma = vol_a / math.sqrt(252 * 390) * u
                    beta = 1.0 if s == "QQQ" else 1.2
                    z = 0.6 * mkt * beta + 0.8 * rng.gauss(0, 1)
                    r = (mkt_drift * beta + sym_drift[s]) / 390 + sigma * z
                    o = self.prices[s]
                    c = o * math.exp(r)
                    wick = abs(rng.gauss(0, sigma)) * o
                    h, l = max(o, c) + wick, min(o, c) - abs(rng.gauss(0, sigma)) * o
                    base_vol = 2_000_000 / 390 * (3 if s == "QQQ" else 1)
                    v = base_vol * u * (1 + 6 * abs(r) / max(sigma, 1e-9) / 3) * rng.lognormvariate(0, 0.4)
                    self.prices[s] = c
                    batch.append(Bar(s, ts, round(o, 2), round(h, 2), round(l, 2), round(c, 2), int(v)))
                yield batch


# ---------------------------------------------------------------- alpaca helpers
def _keys() -> tuple[str, str]:
    k, s = os.getenv("ALPACA_API_KEY"), os.getenv("ALPACA_SECRET_KEY")
    if not k or not s:
        raise SystemExit("Set ALPACA_API_KEY and ALPACA_SECRET_KEY (see .env.example).")
    return k, s


def _to_bar(symbol: str, b) -> Bar:
    ts = b.timestamp.astimezone(ET)
    return Bar(symbol, ts, float(b.open), float(b.high), float(b.low), float(b.close), float(b.volume))


def fetch_alpaca_bars(symbols: list[str], start: datetime, end: datetime, feed: str = "sip") -> list[Bar]:
    from alpaca.data.enums import DataFeed
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame

    client = StockHistoricalDataClient(*_keys())
    req = StockBarsRequest(symbol_or_symbols=symbols, timeframe=TimeFrame.Minute, start=start, end=end,
                           feed=DataFeed(feed))
    data = client.get_stock_bars(req).data
    bars = [_to_bar(sym, b) for sym, lst in data.items() for b in lst]
    return [b for b in bars if SESSION_OPEN <= b.ts.time() < SESSION_CLOSE]


class AlpacaReplayFeed:
    """Replays real historical minute bars for one or more past sessions."""

    def __init__(self, symbols: list[str], days: list[date], feed: str = "sip"):
        self.symbols, self.days, self.feed = symbols, days, feed

    def __iter__(self) -> Iterator[list[Bar]]:
        for d in self.days:
            start = datetime.combine(d, SESSION_OPEN, ET)
            bars = fetch_alpaca_bars(self.symbols, start, start + timedelta(hours=6, minutes=30), self.feed)
            by_ts: dict[datetime, list[Bar]] = defaultdict(list)
            for b in bars:
                by_ts[b.ts].append(b)
            for ts in sorted(by_ts):
                yield by_ts[ts]


class AlpacaMirror:
    """Optionally copies every simulated fill as a market order into an Alpaca *paper* account,
    so you can watch the same trades in Alpaca's own dashboard."""

    def __init__(self):
        from alpaca.trading.client import TradingClient
        self.client = TradingClient(*_keys(), paper=True)

    def submit(self, symbol: str, qty: int, side: str) -> None:
        from alpaca.trading.enums import OrderSide, TimeInForce
        from alpaca.trading.requests import MarketOrderRequest
        try:
            self.client.submit_order(MarketOrderRequest(
                symbol=symbol, qty=qty, side=OrderSide(side), time_in_force=TimeInForce.DAY))
        except Exception as e:  # never let the mirror crash the engine
            print(f"[mirror] order failed: {symbol} {side} {qty}: {e}")


def run_alpaca_live(engine, symbols: list[str], feed: str = "iex", on_update=None) -> None:
    """Stream real-time minute bars into the engine until the session ends."""
    from alpaca.data.enums import DataFeed
    from alpaca.data.live import StockDataStream

    now = datetime.now(ET)
    open_dt = datetime.combine(now.date(), SESSION_OPEN, ET)
    close_dt = datetime.combine(now.date(), SESSION_CLOSE, ET)
    if now.weekday() >= 5 or now >= close_dt:
        raise SystemExit("US market is closed now. Live mode runs Mon-Fri 09:30-16:00 New York time.")

    lock = threading.Lock()
    # Warm up: if starting after the open, feed today's earlier bars to the strategy only
    # (builds the opening range and VWAP without inventing past trades).
    if now > open_dt + timedelta(minutes=1):
        hist = fetch_alpaca_bars(symbols, open_dt, now - timedelta(minutes=1), feed=feed)
        for b in sorted(hist, key=lambda x: x.ts):
            engine.warmup(b)
        print(f"warm-up: {len(hist)} bars since the open")

    stream = StockDataStream(*_keys(), feed=DataFeed(feed))
    state = {"last_minute": None}

    async def on_bar(b):
        bar = _to_bar(b.symbol, b)
        if not (SESSION_OPEN <= bar.ts.time() < SESSION_CLOSE):
            return
        with lock:
            engine.on_bar(bar)

    def clock():
        while True:
            t = datetime.now(ET)
            minute = t.replace(second=0, microsecond=0)
            # minute bars arrive a few seconds after the minute closes; tick 10s later
            if t.second >= 10 and minute != state["last_minute"] and t >= open_dt:
                state["last_minute"] = minute
                with lock:
                    engine.on_minute_end(minute - timedelta(minutes=1))
                    if on_update:
                        on_update()
            if t >= close_dt:
                stream.stop()
                return
            _time.sleep(1)

    stream.subscribe_bars(on_bar, *symbols)
    threading.Thread(target=clock, daemon=True).start()
    print(f"streaming {feed.upper()} minute bars for {', '.join(symbols)} ... Ctrl+C to stop")
    stream.run()
