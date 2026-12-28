"""Read-only intraday monitor and one fixed, isolated retrospective QQQ experiment."""

import json
import math
import threading
from collections import defaultdict
from datetime import datetime, time, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from statistics import fmean, stdev
from urllib.parse import urlparse

from . import astra, entry_live, intel, pulse_run, radar, terminal
from .committee import POLICY
from .config import CostConfig
from .costs import CostModel
from .data import _load
from .feeds import ET
from .research_features import QUESTIONS

SYMS = ["QQQ", "NVDA", "TSLA", "AMD", "AAPL", "MSFT", "META", "AMZN", "AVGO", "GOOGL"]
CAP = min(POLICY["max_weight"], POLICY["shock_budget"] / POLICY["shock"])
COST = CostModel(CostConfig())


def group(streams, minutes=5, now=None):
    result = defaultdict(lambda: defaultdict(dict))
    for sym, stream in streams.items():
        for b in stream:
            t = b.ts.astimezone(ET)
            offset = t.hour * 60 + t.minute - 570
            if (
                t.second
                or t.microsecond
                or offset % minutes
                or not 0 <= offset < 390
                or t.weekday() > 4
                or (
                    now
                    and (t.date() != now.date() or t + timedelta(minutes=minutes) > now)
                )
                or not all(
                    math.isfinite(x) and x > 0
                    for x in (b.open, b.high, b.low, b.close, b.volume)
                )
                or not b.low <= min(b.open, b.close) <= max(b.open, b.close) <= b.high
            ):
                continue
            slots = result[str(t.date())][sym]
            slots[offset // minutes] = b if offset // minutes not in slots else None
    return result


def series(day, width):
    charts = {}
    for sym in SYMS:
        rows = []
        total = volume = 0
        for i in range(390 // width):
            b = day.get(sym, {}).get(i)
            if not b:
                break
            volume += b.volume
            total += b.volume * (b.high + b.low + b.close) / 3
            rows.append(
                [
                    b.ts.strftime("%H:%M"),
                    b.open,
                    b.high,
                    b.low,
                    b.close,
                    b.volume,
                    total / volume,
                ]
            )
        charts[sym] = rows
    return charts


def signal(charts, n):
    if any(len(charts[s]) < n for s in SYMS):
        return None
    q = charts["QQQ"][:n]
    breadth = sum(charts[s][n - 1][4] > charts[s][n - 1][6] for s in SYMS[1:])
    return {
        "breadth": breadth,
        "above": q[-1][4] > q[-1][6],
        "breakout": q[-1][4] > max(b[2] for b in q[: n // 2]),
    }


def passes(check):
    return bool(
        check and check["above"] and check["breakout"] and check["breadth"] >= 6
    )


def simulate(charts):
    # One diagnostic only. Fixed cash, no compounding, no access to committee funds.
    check = signal(charts, 6)
    q = charts["QQQ"]
    if not check or len(q) < 19:
        return None
    if not passes(check):
        return [0.0] * 3
    entry, exit_price = q[6][1], q[18][1]
    qty = int(100000 * CAP / entry)
    gross = qty * (exit_price - entry)
    friction = qty * (
        COST.fill_price(entry, True)
        - entry
        + exit_price
        - COST.fill_price(exit_price, False)
    )
    friction += COST.fees(qty, entry, False) + COST.fees(qty, exit_price, True)
    return [(gross - k * friction) / 100000 for k in range(3)]


def audit(history):
    rows = [r for charts in history.values() if (r := simulate(charts)) is not None]
    stats = []
    for col in zip(*rows):
        t = (
            fmean(col) * math.sqrt(len(col)) / stdev(col)
            if len(col) > 1 and stdev(col)
            else None
        )
        stats.append(
            {
                "avg": fmean(col) * 100,
                "worst": min(col) * 100,
                "t": t,
                "one": sum(r >= 0.01 for r in col),
                "two": sum(r >= 0.02 for r in col),
                "loss": sum(r < 0 for r in col),
            }
        )
    return {
        "stats": stats,
        "days": len(rows),
        "trades": sum(r[0] != r[1] for r in rows),
        "excluded": len(history) - len(rows),
        "cap": CAP,
    }


def snapshot(history, ledger):
    sources = []
    for k, c in ledger["centres"].items():
        r = c["history"][-1]
        sources.append(
            [
                c["label"],
                r["summary"],
                r["available_at"],
                urlparse(r["source"]).hostname,
                QUESTIONS[k],
            ]
        )
    r = ledger["shadow"]["VOLUME9"]["observations"][-1]["fact"]
    sources.append(
        [
            "מחזורי מסחר",
            f"{len(r['volume'])} מניות בחצי שעת הפתיחה" if r["volume"] else "אין מספיק נתונים",
            r["available_at"],
            "Yahoo Finance",
            QUESTIONS["VOLUME9"],
        ]
    )
    d = ledger["discovery"]
    return {
        "dates": sorted(history),
        "audit": audit(history),
        "sources": sources,
        "trials": d["trials"],
        "forward": len(d["days"]),
        "ideas": astra.review(d["days"])[:8],
        "last": ledger["last_date"],
    }


def view(day, charts, width, now=None):
    n = len(charts["QQQ"])
    count = 30 // width
    stamp = datetime.combine(
        datetime.fromisoformat(day).date(), time(9, 30), ET
    ) + timedelta(minutes=n * width)
    synced = n > 0 and all(len(rows) == n for rows in charts.values())
    fresh = bool(
        now
        and synced
        and 0 <= (now - stamp).total_seconds() < 120
        and now.time() < time(16)
    )
    return {
        "day": day,
        "width": width,
        "charts": charts,
        "synced": synced,
        "fresh": fresh,
        "asof": stamp.isoformat() if n else None,
        "check": signal(charts, count),
    }


def feed():
    streams = radar.download("1m", "1d")
    now = datetime.now(ET)
    day = str(now.date())
    old = view(
        day,
        series(group({s: streams[s] for s in SYMS}, 1, now).get(day, {}), 1),
        1,
        now,
    )
    snap, slots = radar.current(streams, now)
    state = pulse_run.state_now()
    snap["observations"] = pulse_run.observe(state, slots, now)
    if snap["ready"]:
        pulse_run.save(Path("state/panel.json"), snap)
    entry_live.observe(slots, now, public=True)
    try:
        terminal.capture(day, slots)
    except (ValueError, OSError):
        pass
    return old, snap, intel.tape(slots, now, snap["end"])


ASSETS = {
    "/stocky.svg": ("stocky.svg", "image/svg+xml"),
    "/prism.css": ("prism.css", "text/css"),
    "/inter.woff2": ("type/inter.woff2", "font/woff2"),
    "/noto.woff2": ("type/noto.woff2", "font/woff2"),
    "/studio.css": ("studio.css", "text/css"),
    "/heebo.woff2": ("type/heebo.woff2", "font/woff2"),
    "/manrope.woff2": ("type/manrope.woff2", "font/woff2"),
}


def main():
    history = {
        d: series(day, 5)
        for d, day in group(
            {s: _load(Path(f"paper/bars/{s}_5m.csv.gz"), s) for s in SYMS}
        ).items()
    }
    live = {"offline": True}
    panel = pulse_run.read(Path("state/panel.json"), None)

    session = None

    def articles():
        while True:
            try:
                intel.collect()
                terminal.sync()
            except (OSError, ValueError, LookupError, TypeError) as exc:
                print("Intelligence source failed", type(exc).__name__, flush=True)
            threading.Event().wait(300)

    def refresh():
        nonlocal live, panel, session
        while True:
            now = datetime.now(ET)
            if now.weekday() < 5 and time(9, 30) <= now.time() <= time(16, 3):
                try:
                    live, panel, session = feed()
                except (OSError, ValueError, KeyError, TypeError, OverflowError) as exc:
                    print("Monitor waiting:", type(exc).__name__, flush=True)
                    live, panel = {"offline": True}, None
            threading.Event().wait(45)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Host") not in ("127.0.0.1:8765", "localhost:8765"):
                return self.send_error(403)
            mime = "application/json"
            if self.path in ASSETS:
                name, mime = ASSETS[self.path]
                body = (Path(__file__).parent / name).read_bytes()
            elif self.path in ("/", "/equity"):
                body = (
                    Path(__file__)
                    .with_name("terminal.html" if self.path == "/" else "equity.html")
                    .read_bytes()
                )
                mime = "text/html"
            elif self.path in ("/radar", "/classic"):
                body = (
                    Path(__file__)
                    .with_name(
                        "pulse.html" if self.path == "/radar" else "console.html"
                    )
                    .read_bytes()
                )
                mime = "text/html"
            else:
                if self.path.startswith("/context/") and self.path[9:] in radar.STOCKS:
                    obj = intel.context(self.path[9:], session)
                elif self.path == "/terminal-data":
                    obj = terminal.data(panel, history)
                elif self.path == "/pulse":
                    obj = {
                        "sectors": radar.GROUPS,
                        "panel": panel,
                        "lab": pulse_run.report(pulse_run.state_now()),
                        "tracked": pulse_run.track(),
                        "gate": entry_live.panel(),
                    }
                elif self.path == "/desk":
                    ledger = Path("state/astra-ledger.json")
                    if not ledger.exists():
                        ledger = Path("paper/ledger.json")
                    obj = snapshot(history, json.loads(ledger.read_text()))
                elif self.path == "/now":
                    obj = live
                elif self.path.startswith("/day/") and self.path[5:] in history:
                    day = self.path[5:]
                    obj = view(day, history[day], 5)
                else:
                    return self.send_error(404)
                body = json.dumps(obj, allow_nan=False).encode()
            self.send_response(200)
            self.send_header(
                "Content-Type",
                mime if mime.startswith("font/") else mime + "; charset=utf-8",
            )
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; frame-ancestors 'none'; script-src 'unsafe-inline'; style-src 'self' 'unsafe-inline'",
            )
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    threading.Thread(target=refresh, daemon=True).start()
    threading.Thread(target=articles, daemon=True).start()
    from . import watchdog

    for worker in (watchdog.cycle, watchdog.update):
        threading.Thread(target=worker, daemon=True).start()
    server.serve_forever()


if __name__ == "__main__":
    main()
