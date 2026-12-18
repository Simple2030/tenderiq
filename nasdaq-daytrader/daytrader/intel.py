"""Read-only local context for the 30-stock desk. Never consumed by signal engines."""

import math
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from itertools import pairwise
from pathlib import Path
from statistics import correlation, fmean, stdev
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

import requests

from . import pulse_run, radar
from .feeds import ET as NY

ROOT = Path("state/intelligence")
SOURCES = {
    "NVDA": "https://nvidianews.nvidia.com/releases.xml",
    "AAPL": "https://www.apple.com/newsroom/rss-feed.rss",
    "MSFT": "https://blogs.microsoft.com/feed/",
    "FED": "https://www.federalreserve.gov/feeds/press_monetary.xml",
}
BENCH = ["SPY", "SMH", "XLK", "^VIX", "^TNX"]
FIELDS = [
    "OperatingRevenue",
    "OperatingIncome",
    "NetIncome",
    "StockholdersEquity",
    "TotalDebt",
    "FreeCashFlow",
    "CashAndCashEquivalents",
    "CapitalExpenditure",
    "GrossProfit",
    "OrdinarySharesNumber",
]
ANALYST = re.compile(
    r"\b(analysts?|upgrade[ds]?|downgrade[ds]?|price target|outperform|overweight|underweight|buy rating|rating reiterated)\b",
    re.IGNORECASE,
)
FIRMS = re.compile(
    r"\b(Morgan Stanley|Goldman Sachs|JPMorgan|J.P. Morgan|Citi|UBS|BofA|Bank of America|Barclays|Wells Fargo|Jefferies|Piper Sandler|Rosenblatt|Bernstein|Wedbush|Mizuho|Evercore|Deutsche Bank)\b",
    re.IGNORECASE,
)
HEADERS = {"User-Agent": "Mozilla/5.0 (research script)"}


def filings(symbol, body, now):
    quarters = {}
    for block in body["timeseries"]["result"]:
        if block["meta"]["symbol"] != [symbol]:
            raise ValueError("symbol mismatch")
        for field in FIELDS:
            for entry in block.get("quarterly" + field, []):
                if (
                    not entry
                    or entry.get("periodType") != "3M"
                    or entry.get("currencyCode")
                    != ("EUR" if symbol == "ASML" else "USD")
                ):
                    continue
                day = entry["asOfDate"]
                raw = entry["reportedValue"]["raw"]
                if date.fromisoformat(day) <= now.date() and math.isfinite(raw):
                    quarters.setdefault(day, {})[field] = raw
    result = []
    for day in sorted(quarters):
        row = quarters[day]
        revenue = row.get("OperatingRevenue")
        if not revenue or revenue <= 0:
            continue
        base = next(
            (
                r
                for r in reversed(result)
                if 355
                <= (date.fromisoformat(day) - date.fromisoformat(r["day"])).days
                <= 375
            ),
            None,
        )
        row["growth"] = 100 * (revenue / base["OperatingRevenue"] - 1) if base else None
        for k in ("OperatingIncome", "NetIncome", "GrossProfit"):
            if k in row:
                row[k + "Margin"] = 100 * row[k] / revenue
        result.append(row | {"day": day})
    return result


def daily(symbol, body, now):
    item = body["chart"]["result"][0]
    if item["meta"]["symbol"] != symbol:
        raise ValueError("symbol mismatch")
    values = item["indicators"]["adjclose"][0]["adjclose"]
    prices = {}
    for stamp, v in zip(item["timestamp"], values):
        day = datetime.fromtimestamp(stamp, NY).date()
        if day < now.date() and v and math.isfinite(v) and v > 0:
            prices[str(day)] = v
    return prices


def news(raw, now):
    if len(raw) > 2000000 or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("unexpected feed")
    feed = ET.fromstring(raw)
    output = {}
    for item in feed.findall(".//item") + feed.findall("{*}entry"):
        title = " ".join((item.findtext("{*}title") or "").split())[:260]
        link = item.find("{*}link")
        url = (link.get("href") or link.text or "").strip() if link is not None else ""
        stamp = (
            item.findtext("{*}pubDate")
            or item.findtext("{*}published")
            or item.findtext("{*}updated")
        )
        if not title or not stamp or not url.startswith("https://"):
            continue
        try:
            issued = (
                datetime.fromisoformat(stamp)
                if stamp[:4].isdigit()
                else parsedate_to_datetime(stamp)
            )
            host = urlsplit(url).hostname
            if not host or not issued.tzinfo or issued > now:
                continue
        except (ValueError, TypeError, OverflowError):
            continue
        firm = FIRMS.search(title)
        output[url] = {
            "title": title,
            "url": url,
            "host": host,
            "published": issued.astimezone(NY).isoformat(),
            "analyst": bool(ANALYST.search(title)),
            "firm": firm.group() if firm else None,
        }
    return sorted(output.values(), key=lambda x: x["published"], reverse=True)[:20]


def request(kind, s, now):
    stop = int(now.timestamp())
    if kind == "prices":
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{s}?interval=1d&range=1y&includePrePost=false"
    elif kind == "accounts":
        fields = ",".join("quarterly" + k for k in FIELDS)
        url = f"https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{s}?symbol={s}&type={fields}&period1={stop - 800 * 86400}&period2={stop}"
    elif kind == "wire":
        url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={s}&region=US&lang=en-US"
    else:
        url = SOURCES[s]
    r = requests.get(url, headers=HEADERS, timeout=12)
    r.raise_for_status()
    if kind == "prices":
        return daily(s, r.json(), now)
    if kind == "accounts":
        return filings(s, r.json(), now)
    return news(r.content, now)


def update(kind, s, root=ROOT):
    path = root / f"{kind}-{s}.json"
    prev = pulse_run.read(path, {})
    now = datetime.now(NY)
    ttl = {"wire": 900, "direct": 1800, "prices": 14400, "accounts": 43200}[kind]
    if time.time() - prev.get("attempt", 0) < (ttl if prev.get("ok") else 1800):
        return
    try:
        value = request(kind, s, now)
        if not value:
            raise ValueError("empty source")
        stamp = datetime.now(NY).isoformat()
        if kind in ("wire", "direct"):
            seen = {r["url"]: r["seen"] for r in prev.get("data", [])}
            for r in value:
                r["seen"] = seen.get(r["url"], stamp)
        record = {"ok": True, "asof": stamp, "data": value}
    except (OSError, LookupError, ValueError, TypeError, ET.ParseError, OverflowError):
        record = prev | {"ok": False}
    pulse_run.save(path, record | {"attempt": time.time()})


def collect():
    jobs = [("direct", s) for s in SOURCES]
    jobs.extend(("prices", s) for s in radar.ALL + BENCH)
    jobs.extend((k, s) for s in radar.STOCKS for k in ("accounts", "wire"))
    with ThreadPoolExecutor(3) as pool:
        futures = [pool.submit(update, k, s) for k, s in jobs]
        for f in futures:
            f.result()


if __name__ == "__main__":
    collect()


def comparisons(prices, s):
    """60 aligned sessions, returns not price levels. Hold the final move out of the fit."""
    bench = prices["QQQ"]
    stock = prices[s]
    links = []
    for peer, series in prices.items():
        if peer == s:
            continue
        dates = sorted(bench)[-62:]
        if len(dates) < 42 or not all(d in stock and d in series for d in dates):
            continue

        def changes(values, dates=dates):
            return [100 * (values[y] / values[x] - 1) for x, y in pairwise(dates)]

        a, b, q = map(changes, (stock, series, bench))
        if min(stdev(v[:-1]) for v in (a, b, q)) < 1e-9:
            continue

        def fit(y, x):
            slope = correlation(y[:-1], x[:-1]) * stdev(y[:-1]) / stdev(x[:-1])
            intercept = fmean(y[:-1]) - slope * fmean(x[:-1])
            return slope, [v - intercept - slope * u for v, u in zip(y, x)]

        beta, spread = fit(a, b)
        scale = stdev(spread[:-1])
        _, xa = fit(a, q)
        _, xb = fit(b, q)
        residual = lead = None
        if min(stdev(xa[:-1]), stdev(xb[:-1]), stdev(xa[1:-1]), stdev(xb[:-2])) > 1e-9:
            residual = correlation(xa[:-1], xb[:-1])
            lead = correlation(xb[:-2], xa[1:-1])
        links.append(
            {
                "s": peer,
                "corr": correlation(a[:-1], b[:-1]),
                "beta": beta,
                "partial": residual,
                "lag": lead,
                "z": spread[-1] / scale if scale > 1e-9 else None,
                "n": len(a) - 1,
                "day": dates[-1],
            }
        )
    return sorted(links, key=lambda x: abs(x["partial"] or 0), reverse=True)


def tape(day, now, cutoff=None):
    end = min(390, max(0, radar.minutes(now)))
    if cutoff is not None:
        end = max(0, min(end, cutoff))
    return {
        "day": str(now.date()),
        "end": end,
        "closes": {
            s: [(bar.close if (bar := slots.get(i)) else None) for i in range(end)]
            for s, slots in day.items()
        },
    }


def reaction(row, session, s):
    t = datetime.fromisoformat(row["published"]).astimezone(NY)
    start = radar.minutes(t) - 1
    if not session or str(t.date()) != session["day"] or start < 0:
        return None

    def move(sym):
        bars = session["closes"].get(sym, [])[start : start + 16]
        return 100 * (bars[-1] / bars[0] - 1) if len(bars) == 16 and all(bars) else None

    a, b = move(s), move("QQQ")
    return a - b if a is not None and b is not None else None


def context(s, session, root=ROOT):
    if s not in radar.STOCKS:
        raise ValueError("outside basket")

    def read(kind, ticker):
        return pulse_run.read(root / f"{kind}-{ticker}.json", {})

    records = {k: read("prices", k) for k in radar.ALL + BENCH}
    today = str(datetime.now(NY).date())
    prices = {
        k: {d: v for d, v in r.get("data", {}).items() if d < today}
        for k, r in records.items()
    }
    events = []
    health = {}
    for kind, symbol in [("wire", s), ("direct", s), ("direct", "FED")]:
        source = read(kind, symbol)
        label = "Yahoo" if kind == "wire" else symbol
        health[label] = {"ok": source.get("ok"), "asof": source.get("asof")}
        for event in source.get("data", []):
            events.append(
                event | {"source": label, "reaction": reaction(event, session, s)}
            )
    events.sort(key=lambda x: x["published"], reverse=True)
    mentions = {}
    for ticker in radar.STOCKS:
        for event in read("wire", ticker).get("data", []):
            if not (
                event["analyst"]
                or (
                    event["firm"]
                    and re.search(
                        r"\b(targets?|rating|cuts?|raises?)\b",
                        event["title"],
                        re.IGNORECASE,
                    )
                )
            ):
                continue
            key = event["url"].split("?")[0]
            mention = mentions.setdefault(
                key, event | {"basket": [], "source": "Yahoo", "reaction": None}
            )
            mention["basket"].append(ticker)
    from . import public_data

    for label in ("BEA", "SEC"):
        source = pulse_run.read(public_data.ROOT / (label + ".json"), {})
        health[label] = {"ok": bool(source), "asof": source.get("asof")}
        for event in source.get("data", []):
            events.append(event | {"source": label, "reaction": None})
    events.sort(key=lambda x: x["published"], reverse=True)
    accounts = read("accounts", s)
    for k, source in [("accounts", accounts), ("prices", records[s])]:
        health[k] = {"ok": source.get("ok"), "asof": source.get("asof")}
    history = [
        [d, prices[s][d], prices["QQQ"][d]]
        for d in sorted(prices[s])
        if d in prices["QQQ"]
    ]
    return {
        "s": s,
        "public": public_data.panel(s),
        "health": health,
        "events": events,
        "mentions": sorted(
            mentions.values(), key=lambda x: x["published"], reverse=True
        ),
        "quarters": accounts.get("data", []),
        "currency": "EUR" if s == "ASML" else "USD",
        "history": history,
        "links": comparisons(prices, s),
        "session": {k: session[k] for k in ("day", "end")}
        | {"a": session["closes"].get(s, []), "b": session["closes"].get("QQQ", [])}
        if session
        else None,
    }
