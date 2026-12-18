"""Locked retrospective design, 2 speeds x 4 paper books. Run from nasdaq-daytrader."""

import json
import math
from hashlib import sha256
from pathlib import Path
from statistics import fmean, stdev

from daytrader import pulse, radar
from daytrader.data import _load, _save

START = "2026-09-18"
END = "2026-12-17"
BOOKS = ("leaders", "laggards", "initial", "QQQ")
OUT = Path("research/codex")
CACHE = Path("data/rotation")


def grid(width, day):
    short = day == "2026-11-27"
    if width == 60:
        return list(range(60, (180 if short else 360) + 1, 60)), 60, 0
    return list(range(35, (185 if short else 365) + 1, 15)), 30, 5


def choices(slots, minute, width, lag, lookback):
    end = minute - lag
    moves = {}
    for s in radar.STOCKS:
        bars = [slots[s][k] for k in range(end - lookback, end, width)]
        moves[s] = bars[-1].close / bars[0].open - 1
    order = sorted(moves, key=lambda s: (moves[s], s))
    return {"leaders": order[-3:], "laggards": order[:3]}


def pnl(start, end, qty):
    model = pulse.MODEL
    cost = qty * (
        model.fill_price(start, True) - start + end - model.fill_price(end, False)
    )
    cost += model.fees(qty, start, False) + model.fees(qty, end, True)
    return (end - start) * qty, cost


def execute(slots, plan, book):
    held = {}
    gross = cost = 0.0
    trades = 0
    for i, (minute, picks) in enumerate(plan):
        if i == len(plan) - 1:
            target = []
        elif book == "QQQ":
            target = ["QQQ"]
        elif book == "initial":
            target = plan[0][1]["leaders"]
        else:
            target = picks[book]
        for s in list(held):
            if s not in target:
                start, qty = held.pop(s)
                end = slots[s][minute].open
                profit, fees = pnl(start, end, qty)
                gross += profit
                cost += fees
                trades += 1
        if (gross - cost) / pulse.CASH <= -pulse.POLICY["day_loss"]:
            # No new entries after realised loss. Liquidate any remaining positions.
            for s, (start, qty) in held.items():
                end = slots[s][minute].open
                profit, fees = pnl(start, end, qty)
                gross += profit
                cost += fees
                trades += 1
            break
        for s in target:
            if s not in held:
                price = slots[s][minute].open
                held[s] = (price, int(pulse.CASH * pulse.WEIGHT / len(target) / price))
    return {
        "trades": trades,
        "orders": 2 * trades,
        "returns": [(gross - cost * k) / pulse.CASH for k in range(3)],
    }


def digest(xs):
    n = len(xs)
    avg = fmean(xs)
    sd = stdev(xs)
    t = avg * math.sqrt(n) / sd if sd else None
    cumul = top = draw = 0.0
    for r in xs:
        cumul += r
        top = max(top, cumul)
        draw = max(draw, top - cumul)
    return {
        "total": sum(xs) * 100,
        "avg": avg * 100,
        "t": t,
        "drawdown_pp": 100 * draw,
        "worst": min(xs) * 100,
        "best": max(xs) * 100,
        "one": sum(x >= 0.01 for x in xs),
        "two": sum(x >= 0.02 for x in xs),
        "positive": sum(x > 0 for x in xs),
    }


def paired(diff):
    n = len(diff)
    m = fmean(diff)
    u = [r - m for r in diff]
    variance = sum(v * v for v in u)
    for lag in range(1, 6):
        variance += 2 * (1 - lag / 6) * sum(x * y for x, y in zip(u[lag:], u))
    se = math.sqrt(max(0, variance)) / n
    t = m / se if se else None
    return {
        "edge_pp": 100 * sum(diff),
        "hac_t": t,
        "p_adjusted": min(1, math.erfc(abs(t) / math.sqrt(2)) * 16) if t else 1,
    }


def summarize(rows):
    results = {}
    for b in BOOKS:
        rs = [r[b] for r in rows]
        results[b] = {
            "trades": sum(r["trades"] for r in rs),
            "scenarios": [digest([r["returns"][k] for r in rs]) for k in range(3)],
        }
        if b in ("leaders", "laggards"):
            for bench in ("initial", "QQQ"):
                results[b][bench] = paired(
                    [r[b]["returns"][1] - r[bench]["returns"][1] for r in rows]
                )
    return results


def evaluate(streams, width):
    days = {}
    for s, bars in streams.items():
        for b in bars:
            date = str(b.ts.date())
            if START <= date <= END:
                slots = days.setdefault(date, {}).setdefault(s, {})
                minute = radar.minutes(b.ts)
                if (
                    minute in slots
                    or b.ts.second
                    or not 0 < b.volume < 1e12
                    or not 0
                    < b.low
                    <= min(b.open, b.close)
                    <= max(b.open, b.close)
                    <= b.high
                    < 1e7
                ):
                    slots[minute] = None
                else:
                    slots[minute] = b
    skipped = []
    rows = []
    for day, slots in sorted(days.items()):
        clock, lookback, lag = grid(width, day)
        needed = range(0, clock[-1] + 1, width)
        if not all(slots.get(s, {}).get(m) for s in radar.ALL for m in needed):
            skipped.append(day)
            continue
        plan = [(m, choices(slots, m, width, lag, lookback)) for m in clock[:-1]] + [
            (clock[-1], {})
        ]
        rows.append({"day": day} | {b: execute(slots, plan, b) for b in BOOKS})
    return {
        "sessions": len(days),
        "excluded": skipped,
        "days": len(rows),
        "start": rows[0]["day"],
        "end": rows[-1]["day"],
        "full": summarize(rows),
        "last20": summarize(rows[-20:]),
        "daily": rows,
    }


def run():
    output = {}
    for width, interval, span in [(60, "1h", "6mo"), (5, "5m", "60d")]:
        folder = CACHE / interval
        if not folder.exists():
            for sym, stream in radar.download(interval, span).items():
                if stream:
                    _save(folder / f"{sym}.gz", stream)
        streams = {s: _load(folder / f"{s}.gz", s) for s in radar.ALL}
        result = evaluate(streams, width)
        result["digest"] = sha256(
            str(
                [
                    (s, b.ts.isoformat(), b.open, b.close, b.volume)
                    for s in radar.ALL
                    for b in streams[s]
                    if START <= str(b.ts.date()) <= END
                ]
            ).encode()
        ).hexdigest()
        output[interval] = result
    common = set.intersection(
        *[{r["day"] for r in x["daily"]} for x in output.values()]
    )
    for item in output.values():
        item["common"] = summarize([r for r in item["daily"] if r["day"] in common])
        item["common_days"] = len(common)
    (OUT / "rotation.json").write_text(
        json.dumps(output, indent=1, allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    run()
