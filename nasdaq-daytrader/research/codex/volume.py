"""Offline replay using committed intraday bars and a local daily cache."""

import json
from collections import defaultdict
from pathlib import Path

from daytrader.breadth import STOCKS, update
from daytrader.data import _load
from daytrader.lab import load_daily

if __name__ == "__main__":
    days = defaultdict(list)
    for s in (*STOCKS, "QQQ"):
        for b in _load(Path(f"paper/bars/{s}_5m.csv.gz"), s):
            days[b.ts.date()].append(b)
    book = {"equity": 100000, "history": [], "trades": 0}
    for b in load_daily("QQQ"):
        if "2026-09-24" <= str(b.d) <= "2026-12-17":
            update(book, b.d, [days[b.d]], b.c)
    Path(__file__).with_suffix(".json").write_text(json.dumps(book, indent=2) + "\n")
    print(book["metrics"], book["missing_fills"], book["observations"][-1])
