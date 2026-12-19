"""Fixed research basket. Each snapshot uses only closed, consecutive bars."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from statistics import fmean, median

from . import integrity
from .data import fetch_yahoo
from .feeds import ET

GROUPS = {
    "מעבדים וזיכרון": ["NVDA", "AMD", "AVGO", "MU", "QCOM", "INTC"],
    "פלטפורמות": ["AAPL", "MSFT", "META", "GOOGL", "AMZN", "NFLX"],
    "תוכנה וסייבר": ["PLTR", "ADBE", "PANW", "CRWD", "FTNT", "APP"],
    "צריכה וניידות": ["TSLA", "COST", "SBUX", "BKNG", "ABNB", "DASH"],
    "תשתיות שבבים": ["AMAT", "LRCX", "KLAC", "MRVL", "ARM", "ASML"],
}
SECTOR = {s: k for k, v in GROUPS.items() for s in v}
STOCKS = list(SECTOR)
ALL = ["QQQ", *STOCKS]
MINIMUM = 24


def download(interval="5m", span="60d"):
    streams = {}
    with ThreadPoolExecutor(4) as pool:
        tasks = {s: pool.submit(fetch_yahoo, s, interval, span) for s in ALL}
        for s, task in tasks.items():
            try:
                streams[s] = task.result()
            except (OSError, ValueError, LookupError, TypeError, OverflowError):
                streams[s] = []
    return streams


def minutes(now):
    return now.hour * 60 + now.minute - 570


def pack(streams, width, now):
    days = {}
    seen = set()
    for symbol, bars in streams.items():
        for bar in bars:
            ts = bar.ts.astimezone(ET)
            j = minutes(ts)
            if (
                ts.weekday() >= 5
                or j < 0
                or j >= 390
                or j % width
                or ts.second
                or ts.microsecond
                or ts + timedelta(minutes=width) > now
            ):
                continue
            # Invalid duplicates must taint a valid first observation too.
            key = (symbol, ts)
            conflict = key in seen
            seen.add(key)
            if conflict:
                days.setdefault(str(ts.date()), {}).setdefault(symbol, {})[j] = None
                continue
            if (
                getattr(bar, "symbol", symbol) != symbol
                or not all(integrity.price(v) for v in (bar.low, bar.high, bar.open, bar.close))
                or type(bar.volume) not in (float, int)
                or not 0
                < bar.low
                <= min(bar.open, bar.close)
                <= max(bar.open, bar.close)
                <= bar.high
                < 1e7
                or not 0 < bar.volume < 1e13
            ):
                continue
            slots = days.setdefault(str(ts.date()), {}).setdefault(symbol, {})
            slots[j] = bar if j not in slots else None
    return days


def factors(slots, end, width):
    window = [slots.get(i) for i in range(end - 30, end, width)]
    if not all(window):
        return None
    last = window[-1].close
    split = window[-5 // width :]
    vol = sum(b.volume for b in window)
    vwap = sum(b.volume * (b.high + b.low + b.close) for b in window) / (3 * vol)
    peak = max(b.high for b in window[: -len(split)])
    trough = min(b.low for b in window[: -len(split)])
    return {
        "price": last,
        "move": 100 * (last / window[0].open - 1),
        "fast": 100 * (last / split[0].open - 1),
        "vwap": 100 * (last / vwap - 1),
        "burst": 6 * sum(b.volume for b in split) / vol,
        "break": int(last > peak) - int(last < trough),
        "range": 100
        * (max(b.high for b in window) - min(b.low for b in window))
        / last,
        "path": [b.close for b in window],
    }


def snapshot(day, end, width):
    rows = {s: x for s in ALL if (x := factors(day.get(s, {}), end, width))}
    names = [s for s in STOCKS if s in rows]
    q = rows.get("QQQ")
    breadth = sum(rows[s]["vwap"] > 0 for s in names)
    groups = {}
    for k, members in GROUPS.items():
        moves = [rows[s]["move"] for s in members if s in rows]
        groups[k] = {"n": len(moves), "move": fmean(moves) if moves else None}
    ready = bool(
        q and len(names) >= MINIMUM and min(x["n"] for x in groups.values()) >= 3
    )
    for s in names:
        r = rows[s]
        r["relative"] = r["move"] - q["move"] if q else None
        r["sector"] = groups[SECTOR[s]]["move"]
    med = median(rows[s]["move"] for s in names) if names else None
    regime = "missing"
    if ready:
        regime = ("wide" if q["range"] >= 0.8 else "quiet") + (
            "-up" if breadth * 2 >= len(names) else "-down"
        )
    return {
        "rows": rows,
        "end": end,
        "groups": groups,
        "count": len(names),
        "ready": ready,
        "above": breadth,
        "median": med,
        "regime": regime,
    }


def current(streams, now=None):
    now = now or datetime.now(ET)
    day = pack(streams, 1, now).get(str(now.date()), {})
    end = min(390, minutes(now))
    snap = snapshot(day, end, 1)
    if not snap["ready"] and end > 30:
        prior = snapshot(day, end - 1, 1)
        if prior["ready"] or prior["count"] > snap["count"]:
            snap = prior
    snap.update(
        date=str(now.date()),
        stamp=now.replace(second=0, microsecond=0).timestamp()
        - 60 * (end - snap["end"]),
        active=0 <= end < 390 and now.weekday() < 5,
    )
    return snap, day
