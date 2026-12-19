"""Fixed, long-only ten-minute shadow experiments. No broker or real orders."""

from math import prod
from statistics import fmean, stdev
from . import radar, pulse, execution, integrity, entry

BOOKS = ("rebound-v1", "breakout-v1")
TIERS = ((0.15, "טירוף"), (0.10, "מעולה"), (0.08, "הצלחה"), (0.06, "סביר"))


def grade(net):
    return next(
        (label for floor, label in TIERS if round(net, 12) >= floor), "מתחת ליעד"
    )


def pick(frame, book):
    choices = []
    if not frame["ready"]:
        return None
    for s in radar.STOCKS:
        row = frame["rows"].get(s)
        if not row:
            continue
        path = row["path"]
        dip = 100 * (path[-2] / max(path[:-1]) - 1)
        bounce = 100 * (path[-1] / path[-2] - 1)
        if book == BOOKS[0]:
            if not (dip <= -0.35 and bounce >= 0.1 and row["vwap"] < 0):
                continue
            strength = min(-dip, bounce)
        elif book == BOOKS[1]:
            if not (
                row["break"] == 1
                and row["burst"] >= 1.3
                and row["fast"] >= 0.1
                and row["relative"] > 0
            ):
                continue
            strength = row["relative"] * row["burst"]
        else:
            raise ValueError(book)
        choices.append(
            (
                strength,
                s,
                {
                    "dip": dip,
                    "bounce": bounce,
                    "volume": row["burst"],
                    "relative": row["relative"],
                    "price": row["price"],
                },
            )
        )
    return max(choices) if choices else None


def proposals(frame, prior):
    for book in BOOKS:
        choice = pick(frame, book)
        yield (
            book,
            dict(
                symbol=choice[1] if choice else None,
                asof=prior,
                reasons=[] if choice else ["signal"],
                signal={"rules": [book], "facts": choice[2] if choice else {}},
            ),
        )


def replay(days, start):
    results = {k: [] for k in BOOKS}
    for d, tape in sorted(days.items()):
        if d < start:
            continue
        for book in BOOKS:
            results[book].append(
                dict(day=d, trades=[], missing=[], unready=0, r=[0.0, 0.0, 0.0])
            )
        for t in entry.schedule(d, 5):
            frame = radar.snapshot(tape, t, 5)
            for book in BOOKS:
                row = results[book][-1]
                if row["r"][1] <= -pulse.POLICY["day_loss"] or row["missing"]:
                    continue
                if not frame["ready"]:
                    row["unready"] += 1
                    continue
                c = pick(frame, book)
                if not c:
                    continue
                _, s, signal = c
                slots = tape[s]
                if integrity.interval(slots, t + 5, t + 15, 5):
                    row["missing"].append([s, t])
                    continue
                a, b = slots[t + 5].open, slots[t + 15].open
                qty = int(pulse.CASH * pulse.WEIGHT / a)
                if not qty:
                    continue
                cost = sum(
                    execution.leg(p, qty, buy)["cost"]
                    for p, buy in [(a, True), (b, False)]
                )
                r = [(qty * (b - a) - m * cost) / pulse.CASH for m in range(3)]
                row["trades"].append(
                    dict(symbol=s, t=t, at=execution.planned(d, t), signal=signal, r=r)
                )
                row["r"] = [x + y for x, y in zip(row["r"], r)]
    return results


def month(rows):
    returns = [r["r"][1] for r in rows]
    n = sum(len(r["trades"]) for r in rows)
    missing = sum(len(r["missing"]) for r in rows)
    unready = sum(r["unready"] for r in rows)
    equity = peak = 1.0
    dd = 0.0
    for x in returns:
        equity *= 1 + x
        peak = max(peak, equity)
        dd = max(dd, 1 - equity / peak)
    return dict(
        days=len(rows),
        round_trips=n,
        sides=2 * n,
        missing=missing,
        unready=unready,
        gross=prod(1 + r["r"][0] for r in rows) - 1,
        net=equity - 1,
        double=prod(1 + r["r"][2] for r in rows) - 1,
        drawdown=dd,
        t=fmean(returns) * len(rows) ** 0.5 / stdev(returns)
        if len(rows) > 1 and stdev(returns)
        else None,
        tier=grade(equity - 1) if rows and not (missing or unready) else "מדגם חלקי",
    )
