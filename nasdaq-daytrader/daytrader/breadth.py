"""Opening volume breadth. One fixed trial, zero portfolio allocation."""

from datetime import datetime, time
from math import isfinite
from statistics import median

from .config import CostConfig
from .costs import CostModel
from .feeds import ET
from .lab import stats, verdict

NAME = "VOLUME9"
STOCKS = ("NVDA", "TSLA", "AMD", "AAPL", "MSFT", "META", "AMZN", "AVGO", "GOOGL")
SOURCE = (
    "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=5m&range=60d"
)


def observation(day, batches):
    slots = {time(9, m) for m in range(30, 60, 5)}
    volumes = {s: {} for s in STOCKS}
    for batch in batches:
        for b in batch:
            ts = b.ts.astimezone(ET)
            if ts.date() != day or b.symbol not in volumes or ts.time() not in slots:
                continue
            seen = volumes[b.symbol]
            if ts.time() in seen or not isfinite(b.volume) or b.volume <= 0:
                return None
            seen[ts.time()] = b.volume
    if any(set(v) != slots for v in volumes.values()):
        return None
    return {s: sum(v.values()) for s, v in volumes.items()}


def decide(day, batches, history):
    """Never inspect fills or end-of-day completeness to decide whether to signal."""
    fact = {
        "date": str(day),
        "source": SOURCE,
        "available_at": datetime.combine(day, time(10), ET).isoformat(),
        "volume": observation(day, batches),
    }
    prior = [
        row["fact"]
        for row in history
        if row["fact"]["date"] < str(day) and row["fact"]["volume"]
    ][-20:]
    if not fact["volume"] or len(prior) < 20:
        return {"fact": fact, "interpretation": "insufficient_data"}
    fact["median"] = {s: median(p["volume"][s] for p in prior) for s in STOCKS}
    fact["count"] = sum(fact["volume"][s] > fact["median"][s] for s in STOCKS)
    return {"fact": fact, "interpretation": "long" if fact["count"] >= 6 else "cash"}


def settle(row, batches, close, equity=100_000):
    action = row["interpretation"]
    if action == "insufficient_data":
        return None
    if action == "cash":
        return [0.0, 0.0, 0.0]
    entry = [
        b.open
        for batch in batches
        for b in batch
        if b.symbol == "QQQ"
        and b.ts.astimezone(ET).time() == time(10, 5)
        and str(b.ts.astimezone(ET).date()) == row["fact"]["date"]
    ]
    if len(entry) != 1 or not all(isfinite(v) and v > 0 for v in (entry[0], close)):
        return None
    price = entry[0]
    cfg = CostConfig()
    cm = CostModel(cfg)
    qty = int(equity / price)
    while (
        qty
        and qty * price * (1 + (cfg.half_spread_bps + cfg.slippage_bps) / 10000)
        + cm.fees(qty, price, False)
        > equity
    ):
        qty -= 1
    if not qty:
        return None
    gross = qty * (close - price) / equity
    friction = (
        cm.fees(qty, price, False)
        + cm.fees(qty, close, True)
        + qty
        * (
            price * (cfg.half_spread_bps + cfg.slippage_bps)
            + close * cfg.auction_slippage_bps
        )
        / 10000
    ) / equity
    row["execution"] = {
        "entry": price,
        "close": close,
        "shares": qty,
        "source": "Yahoo QQQ 5m + 1d",
        "available_at": row["fact"]["date"]
        + "T16:15:00"
        + row["fact"]["available_at"][-6:],
    }
    return [gross - i * friction for i in range(3)]


def update(book, day, batches, close):
    rows = book.setdefault("observations", [])
    if rows and rows[-1]["fact"]["date"] >= str(day):
        return
    row = decide(day, batches, rows)
    row["returns"] = settle(row, batches, close, book["equity"])
    rows.append(row)
    book.update(trials=1, verdict="SHADOW", version=1)
    if row["returns"] is not None:
        net = row["returns"][1]
        book["equity"] *= 1 + net
        book["history"].append([str(day), net])
        book["trades"] += int(row["interpretation"] == "long")
    valid = [r["returns"] for r in rows if r["returns"] is not None]
    book["missing_fills"] = sum(
        not r.get("warmup") and r["interpretation"] == "long" and r["returns"] is None
        for r in rows
    )
    metrics = [stats([r[k] for r in valid], book["trades"]) for k in range(3)]
    book["metrics"] = dict(zip(("gross", "net", "double"), metrics))
    # Single parameter set. Screen only, never automatically promote a new trial.
    book["screen"] = (
        "INCOMPLETE"
        if book["missing_fills"]
        else verdict(metrics[1], metrics[2], metrics[1]["sharpe"], NAME)
    )
