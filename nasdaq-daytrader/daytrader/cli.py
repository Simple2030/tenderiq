"""Command line:
  python -m daytrader sim    --days 20            # offline synthetic data (plumbing test)
  python -m daytrader replay --start 2026-11-02 --days 20   # real historical bars (Alpaca keys)
  python -m daytrader live   [--mirror]          # real-time paper trading (Alpaca keys)
"""
from __future__ import annotations

import argparse
import logging
import os
from datetime import date, datetime
from pathlib import Path

from .config import Config
from .engine import Engine
from .feeds import ET, AlpacaMirror, AlpacaReplayFeed, SyntheticFeed, run_alpaca_live, trading_days
from .report import summary, write_all

SYNTH_NOTE = ("⚠️ נתונים סינתטיים (מחירים מומצאים בהליכה אקראית). ההרצה הזו בודקת שהמנוע, העמלות והסיכונים "
              "עובדים כמו שצריך, ולא אומרת כלום על רווחיות האסטרטגיה בשוק האמיתי.")
REPLAY_NOTE = ("נתוני דקה היסטוריים אמיתיים מ-Alpaca שהורצו נר אחר נר. סימולציה עם עמלות והחלקה, "
               "אבל בלי השפעה של הפקודות שלנו על השוק. ביצועי עבר לא מבטיחים ביצועים עתידיים.")
LIVE_NOTE = "מסחר מדומה על נתוני זמן אמת (Alpaca, IEX). כסף וירטואלי בלבד."


def _load_env() -> None:
    p = Path(".env")
    if p.exists():
        for line in p.read_text().splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def _seed_daily_history(eng, symbols) -> None:
    """Live mode: load ~30 days of daily bars + opening volumes so ATR / relative volume work on day 1."""
    from datetime import timedelta
    from .feeds import fetch_alpaca_bars, SESSION_OPEN
    end = datetime.now(ET).replace(hour=0, minute=0, second=0, microsecond=0)
    bars = fetch_alpaca_bars(symbols, end - timedelta(days=45), end, feed="iex")
    by = {}
    for b in bars:
        d = by.setdefault((b.symbol, b.ts.date()), {"day": b.ts.date(), "open": b.open, "high": b.high,
                                                    "low": b.low, "close": b.close, "open_vol": 0.0})
        d["high"], d["low"], d["close"] = max(d["high"], b.high), min(d["low"], b.low), b.close
        if (b.ts.hour * 60 + b.ts.minute) - (9 * 60 + 30) < eng.market.open_window:
            d["open_vol"] += b.volume
    for s in symbols:
        rows = sorted((v for (sym, _), v in by.items() if sym == s), key=lambda r: r["day"])
        eng.market.seed_daily(s, rows)


def main() -> None:
    _load_env()
    ap = argparse.ArgumentParser(prog="daytrader")
    sub = ap.add_subparsers(dest="mode", required=True)
    s = sub.add_parser("sim"); s.add_argument("--days", type=int, default=20); s.add_argument("--seed", type=int, default=7)
    s.add_argument("--start", default="2026-11-02")
    r = sub.add_parser("replay"); r.add_argument("--start", required=True); r.add_argument("--days", type=int, default=20)
    r.add_argument("--feed", default="sip", choices=["sip", "iex"])
    rs = sub.add_parser("research", help="walk-forward test of every strategy")
    rs.add_argument("--source", default="synthetic", choices=["synthetic", "yahoo", "alpaca"])
    rs.add_argument("--interval", default="5m", choices=["1m", "5m"])
    rs.add_argument("--start", default=None); rs.add_argument("--days", type=int, default=60)
    rs.add_argument("--train", type=int, default=20); rs.add_argument("--test", type=int, default=5)
    rs.add_argument("--warm", type=int, default=15); rs.add_argument("--refresh", action="store_true")
    rs.add_argument("--strategies", default="ORB,IMOM,VWAPREV")
    dl = sub.add_parser("daily", help="the daily machine: research, archive, paper-trade, dashboard")
    dl.add_argument("--force-lab", action="store_true")
    lb = sub.add_parser("lab", help="run the 16-year research lab only")
    l = sub.add_parser("live"); l.add_argument("--feed", default="iex", choices=["sip", "iex"])
    l.add_argument("--mirror", action="store_true", help="also send orders to your Alpaca paper account")
    for p in (s, r, l, rs):
        p.add_argument("--out", default=None); p.add_argument("--quiet", action="store_true")
        p.add_argument("--symbols", default=None, help="comma separated, default = built-in NASDAQ list")
    a = ap.parse_args()
    logging.basicConfig(level=logging.WARNING if getattr(a, "quiet", True) else logging.INFO, format="%(message)s")

    cfg = Config()
    if getattr(a, "symbols", None):
        cfg.universe = [x.strip().upper() for x in a.symbols.split(",") if x.strip()]
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = Path(getattr(a, "out", None) or f"runs/{a.mode}-{stamp}")

    if a.mode in ("daily", "lab"):
        logging.basicConfig(level=logging.WARNING, force=True)
        if a.mode == "lab":
            from .forward import refresh_registry
            refresh_registry(force=True)
        else:
            from .forward import run_daily
            from .pulse_run import daily as run_pulse
            if os.getenv("GITHUB_REPOSITORY") == "Simple2030/tenderiq" and os.getenv("GITHUB_RUN_ID"):
                from . import cloud_daily, cloud
                cloud_daily.daily()
                if (cloud.clock().hour, cloud.clock().minute) < (16, 10):
                    return
            run_daily(force_lab=a.force_lab)
            run_pulse()
            print("dashboard: paper/index.html")
        return

    if a.mode == "research":
        import json
        from .data import load_bars
        from .research import walk_forward
        days = load_bars(a.source, cfg.universe, date.fromisoformat(a.start) if a.start else None,
                         a.days, a.interval, a.refresh)
        print(f"loaded {len(days)} trading days from {a.source}")
        results = [walk_forward(days, st.strip(), a.train, a.test, a.warm, cfg) for st in a.strategies.split(",")]
        out.mkdir(parents=True, exist_ok=True)
        (out / "research.json").write_text(json.dumps(results, indent=2, ensure_ascii=False, default=str))
        print("\n=== OUT-OF-SAMPLE RESULTS ===")
        for x in results:
            print(f"{x['strategy']:>8}: {x['oos_trades']} trades, net ${x['oos_net_pnl']:,.0f}, "
                  f"avg {x['oos_avg_r']:+.3f}R, PF {x['oos_profit_factor']}, t={x['oos_t_stat']} -> {x['verdict']}")
        print(f"\nsaved: {out / 'research.json'}")
        return

    if a.mode == "live":
        from .allocator import Allocator
        alloc = Allocator(path="state/learning.json")
        eng = Engine(cfg, mirror=AlpacaMirror() if a.mirror else None, allocator=alloc)
        _seed_daily_history(eng, cfg.universe)
        title = f"מסחר יומי מדומה בזמן אמת · {datetime.now(ET):%Y-%m-%d}"
        refresh = lambda: write_all(eng, out, title, LIVE_NOTE)
        try:
            run_alpaca_live(eng, cfg.universe, feed=a.feed, on_update=refresh)
        except KeyboardInterrupt:
            print("stopped by user, flattening")
        if eng.broker.positions:
            eng._record_trades(eng.broker.close_all(datetime.now(ET), "manual-stop"))
        if eng._day:
            eng._close_day()
        alloc.save()
        path = write_all(eng, out, title, LIVE_NOTE)
    else:
        days = trading_days(date.fromisoformat(a.start), a.days)
        if a.mode == "sim":
            feed, note, title = SyntheticFeed(cfg.universe, days, a.seed), SYNTH_NOTE, "סימולציה על נתונים סינתטיים"
        else:
            feed, note, title = AlpacaReplayFeed(cfg.universe, days, a.feed), REPLAY_NOTE, f"בדיקה היסטורית · {days[0]} עד {days[-1]}"
        eng = Engine(cfg)
        eng.run(feed)
        path = write_all(eng, out, title, note)

    sm = summary(eng)
    print("\n=== SUMMARY ===")
    for k, v in sm.items():
        print(f"{k:>26}: {v}")
    print(f"\nreport: {path}")
