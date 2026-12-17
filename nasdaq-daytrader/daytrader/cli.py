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


def main() -> None:
    _load_env()
    ap = argparse.ArgumentParser(prog="daytrader")
    sub = ap.add_subparsers(dest="mode", required=True)
    s = sub.add_parser("sim"); s.add_argument("--days", type=int, default=20); s.add_argument("--seed", type=int, default=7)
    s.add_argument("--start", default="2026-11-02")
    r = sub.add_parser("replay"); r.add_argument("--start", required=True); r.add_argument("--days", type=int, default=20)
    r.add_argument("--feed", default="sip", choices=["sip", "iex"])
    l = sub.add_parser("live"); l.add_argument("--feed", default="iex", choices=["sip", "iex"])
    l.add_argument("--mirror", action="store_true", help="also send orders to your Alpaca paper account")
    for p in (s, r, l):
        p.add_argument("--out", default=None); p.add_argument("--quiet", action="store_true")
        p.add_argument("--symbols", default=None, help="comma separated, default = built-in NASDAQ list")
    a = ap.parse_args()
    logging.basicConfig(level=logging.WARNING if a.quiet else logging.INFO, format="%(message)s")

    cfg = Config()
    if a.symbols:
        cfg.universe = [x.strip().upper() for x in a.symbols.split(",") if x.strip()]
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = Path(a.out or f"runs/{a.mode}-{stamp}")

    if a.mode == "live":
        eng = Engine(cfg, mirror=AlpacaMirror() if a.mirror else None)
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
