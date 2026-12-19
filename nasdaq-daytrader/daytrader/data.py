"""Historical data loading with an on-disk cache (data/<source>/<SYMBOL>.csv.gz)."""
from __future__ import annotations

import csv
import gzip
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from .feeds import ET, SESSION_CLOSE, SESSION_OPEN, SyntheticFeed, fetch_alpaca_bars, trading_days
from .models import Bar

CACHE = Path("data")


def _save(path: Path, bars: list[Bar]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", newline="") as f:
        w = csv.writer(f)
        for b in bars:
            w.writerow([b.ts.isoformat(), b.open, b.high, b.low, b.close, b.volume])


def _load(path: Path, symbol: str) -> list[Bar]:
    with gzip.open(path, "rt") as f:
        return [Bar(symbol, datetime.fromisoformat(r[0]), *map(float, r[1:])) for r in csv.reader(f)]


def fetch_yahoo(symbol: str, interval: str = "5m", rng: str = "60d") -> list[Bar]:
    """Free Yahoo chart endpoint: 1m bars for ~7 days, 5m bars for ~60 days."""
    import requests
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    r = requests.get(url, params={"interval": interval, "range": rng, "includePrePost": "false"},
                     headers={"User-Agent": "Mozilla/5.0 (research script)"}, timeout=30)
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    out = []
    from collections import Counter
    from .integrity import price
    times = res.get("timestamp") or []
    occurrences = Counter(times)
    for i, t in enumerate(times):
        if occurrences[t] != 1:
            continue
        o, h, l, c, v = (q[k][i] for k in ("open", "high", "low", "close", "volume"))
        if not all(price(value) for value in (o,h,l,c)) or type(v) not in (int,float):
            continue
        ts = datetime.fromtimestamp(t, ET)
        if SESSION_OPEN <= ts.time() < SESSION_CLOSE:
            out.append(Bar(symbol, ts, float(o), float(h), float(l), float(c), float(v or 0)))
    return out


def load_bars(source: str, symbols: list[str], start: date | None = None, days: int = 60,
              interval: str = "5m", refresh: bool = False, seed: int = 7) -> list[list[list[Bar]]]:
    """Returns days -> minute batches -> bars, ready for Engine.run / walk-forward."""
    if source == "synthetic":
        feed = SyntheticFeed(symbols, trading_days(start or date(2026, 1, 5), days), seed)
        out, cur = [], None
        for batch in feed:
            if cur is None or batch[0].ts.date() != cur:
                out.append([]); cur = batch[0].ts.date()
            out[-1].append(batch)
        return out

    all_bars: list[Bar] = []
    for s in symbols:
        tag = f"{interval}" if source == "yahoo" else f"1m_{start}_{days}"
        path = CACHE / source / f"{s}_{tag}.csv.gz"
        if path.exists() and not refresh:
            bars = _load(path, s)
        elif source == "yahoo":
            bars = fetch_yahoo(s, interval, "7d" if interval == "1m" else "60d")
            _save(path, bars)
        elif source == "alpaca":
            d0 = start or (date.today() - timedelta(days=int(days * 1.5)))
            bars = fetch_alpaca_bars([s], datetime.combine(d0, SESSION_OPEN, ET),
                                     datetime.combine(d0 + timedelta(days=int(days * 1.5) + 2), SESSION_CLOSE, ET))
            _save(path, bars)
        else:
            raise SystemExit(f"unknown source {source}")
        all_bars += bars
    by_day: dict[date, dict[datetime, list[Bar]]] = defaultdict(lambda: defaultdict(list))
    for b in all_bars:
        by_day[b.ts.date()][b.ts].append(b)
    # drop incomplete sessions (e.g. today while the market is still open)
    ds = [d for d in sorted(by_day) if max(by_day[d]).time() >= (datetime(2000, 1, 1, 15, 50).time())][-days:]
    return [[by_day[d][t] for t in sorted(by_day[d])] for d in ds]
