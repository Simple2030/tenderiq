"""Paired cost research. Only completed previous sessions enter the decision rule."""

from math import sqrt, prod
from statistics import fmean, stdev
from . import execution, entry, fast, pulse, radar, integrity

RULES = (*fast.BOOKS, "reclaim-v1", "ridge-v1")
VERSION = "cost-v1"


def pick(frame, key):
    if key != "reclaim-v1":
        return fast.pick(frame, key)
    options = []
    for s in radar.STOCKS:
        r = frame["rows"].get(s)
        if not r or len(r["path"]) < 2:
            continue
        # Cross the trailing 30-minute volume-weighted reference, observed at decision.
        level = r["price"] / (1 + r["vwap"] / 100)
        if r["path"][-2] < level <= r["price"] and r["fast"] > 0:
            options.append(
                (
                    r["vwap"],
                    s,
                    dict(price=r["price"], relative=r["relative"], volume=r["burst"]),
                )
            )
    return max(options) if options else None


def threshold(history, price):
    # Aggregate by day, not by order. Shrink estimates and require a margin over costs.
    prior = [fmean(day) for day in history[-30:] if day]
    cost = execution.hurdle(price, {"lower": None})["cost"]
    n = len(prior)
    lower = None if n < 12 else fmean(prior) * n / (n + 5) - stdev(prior) / sqrt(n)
    return dict(
        days=n,
        cost_bp=cost,
        lower_bp=lower,
        allow=lower is not None and cost is not None and lower > cost * 1.25,
    )


def legs(a, b, qty):
    buy = execution.leg(a, qty, True)
    sell = execution.leg(b, qty, False)
    components = [
        sum(v[x] for v in (buy, sell))
        for x in ("commission", "venue", "regulatory", "friction")
    ]
    gross = qty * (b - a)
    return [(gross - m * sum(components)) / pulse.CASH for m in range(3)], components


def vector(r):
    return [
        1.0,
        *[
            max(-3.0, min(3.0, x))
            for x in (
                r["move"],
                r["fast"] * 3,
                r["vwap"] * 2,
                r["relative"],
                r["sector"],
                r["burst"] - 1,
                r["range"],
                r["break"],
                r["fast"] * (r["burst"] - 1),
                r["relative"] * r["vwap"],
            )
        ],
    ]


def fit(samples):
    """Ridge regression via pivoted elimination on small sufficient statistics."""
    if len(samples) < 12:
        return None
    n = len(samples[0])
    a = [
        [
            sum(s[i][j] for s in samples[-30:]) + (100 if i == j and i else 0)
            for j in range(n + 1)
        ]
        for i in range(n)
    ]
    for i in range(n):
        k = max(range(i, n), key=lambda k: abs(a[k][i]))
        a[i], a[k] = a[k], a[i]
        if abs(a[i][i]) < 1.0e-10:
            return None
        a[i] = [v / a[i][i] for v in a[i]]
        for k in range(n):
            if k != i:
                a[k] = [u - a[k][i] * v for u, v in zip(a[k], a[i])]
    return [r[-1] for r in a]


def rank(frame, beta):
    if not beta:
        return None
    options = []
    for s in radar.STOCKS:
        r = frame["rows"].get(s)
        if r:
            pred = sum(x * y for x, y in zip(vector(r), beta))
            cost = execution.hurdle(r["price"], {"lower": None})["cost"]
            if cost is not None:
                options.append(
                    (
                        pred - cost,
                        s,
                        dict(price=r["price"], forecast_bp=pred, cost_bp=cost),
                    )
                )
    return max(options) if options else None


def accumulate(stats, frame, t, tape):
    for s in radar.STOCKS:
        if s not in frame["rows"] or integrity.interval(tape[s], t + 5, t + 15, 5):
            continue
        x = vector(frame["rows"][s])
        y = max(
            -200.0, min(200.0, 10000 * (tape[s][t + 15].open / tape[s][t + 5].open - 1))
        )
        xy = x + [y]
        for i, u in enumerate(x):
            for j, v in enumerate(xy):
                stats[i][j] += u * v


def decide(k, history, signal):
    gate = threshold(history, signal["price"])
    if k == "ridge-v1":
        gate["allow"] = signal["forecast_bp"] > 1.25 * signal["cost_bp"]
        gate["forecast_bp"] = signal["forecast_bp"]
    return gate


def simulate(days, start):
    samples = []
    history = {k: [] for k in RULES}
    result = {k: [] for k in RULES}
    for stamp, tape in sorted(days.items()):
        beta = fit(samples)
        stats = [[0.0] * 12 for _ in range(11)]
        today = {k: [] for k in RULES}
        rows = {k: dict(day=stamp, unready=0, missing=0, events=[]) for k in RULES}
        for t in entry.schedule(stamp, 5):
            frame = radar.snapshot(tape, t, 5)
            if frame["ready"]:
                accumulate(stats, frame, t, tape)
            for k in RULES:
                row = rows[k]
                if not frame["ready"]:
                    row["unready"] += 1
                    continue
                choice = rank(frame, beta) if k == "ridge-v1" else pick(frame, k)
                if not choice:
                    continue
                _, symbol, signal = choice
                slots = tape[symbol]
                gate = decide(k, history[k], signal)
                # Reserve a whole-share quantity from the signal, never the exit.
                size = int(pulse.CASH * pulse.WEIGHT / signal["price"])
                if not size or integrity.interval(slots, t + 5, t + 15, 5):
                    row["missing"] += 1
                    row["events"].append(
                        dict(t=t, symbol=symbol, gate=gate, missing=True)
                    )
                    continue
                a, b = slots[t + 5].open, slots[t + 15].open
                qty = min(size, int(pulse.CASH * pulse.WEIGHT / a))
                if not qty:
                    row["missing"] += 1
                    row["events"].append(
                        dict(t=t, symbol=symbol, gate=gate, missing=True)
                    )
                    continue
                today[k].append(10000 * (b / a - 1))
                r, costs = legs(a, b, qty)
                row["events"].append(
                    dict(t=t, symbol=symbol, gate=gate, qty=qty, r=r, components=costs)
                )
        if stats[0][0]:
            samples.append(stats)
        for k in RULES:
            history[k].append(
                today[k] if not rows[k]["missing"] and not rows[k]["unready"] else []
            )
            if stamp >= start:
                result[k].append(rows[k])
    history["beta"] = fit(samples)
    return result, history


def account(rows, filtered):
    equity = peak = 1.0
    maxdd = 0.0
    costs = [0.0] * 4
    daily = []
    trades = blocked = 0
    for row in rows:
        ret = [0.0] * 3
        for trade in row["events"]:
            if ret[1] <= -pulse.POLICY["day_loss"]:
                break
            if filtered and not trade["gate"]["allow"]:
                blocked += 1
                continue
            if trade.get("missing"):
                break
            trades += 1
            costs = [a + b for a, b in zip(costs, trade["components"])]
            ret = [a + b for a, b in zip(ret, trade["r"])]
        daily.append(ret)
        equity *= 1 + ret[1]
        peak = max(peak, equity)
        maxdd = max(maxdd, 1 - equity / peak)
    net = [r[1] for r in daily]
    return dict(
        trades=trades,
        blocked=blocked,
        components=costs,
        dd=maxdd,
        t=fmean(net) * sqrt(len(net)) / stdev(net)
        if len(net) > 1 and stdev(net)
        else None,
        totals=[prod(1 + x for x in col) - 1 for col in zip(*daily)],
        daily=daily,
    )


def report(days, start):
    result, history = simulate(days, start)
    dates = [d["day"] for d in result[RULES[0]]]
    return dict(
        version=VERSION,
        dates=dates,
        history={k: h[-30:] if h else [] for k, h in history.items()},
        books={
            k: dict(
                raw=account(v, False),
                filtered=account(v, True),
                gaps=sum(r["unready"] + r["missing"] for r in v),
            )
            for k, v in result.items()
        },
    )


def proposals(frame, prior, stamp):
    if (
        not prior
        or len(prior["dates"]) < 21
        or prior["version"] != VERSION
        or not prior["dates"]
        or prior["dates"][-1] >= stamp
    ):
        return
    for k in RULES:
        choice = (
            rank(frame, prior["history"]["beta"]) if k == "ridge-v1" else pick(frame, k)
        )
        if not choice:
            continue
        _, symbol, signal = choice
        gate = decide(k, prior["history"][k], signal)
        yield (
            "cost-" + k,
            dict(
                symbol=symbol,
                asof=prior["dates"][-1],
                reasons=[] if gate["allow"] else ["cost"],
                signal=dict(rules=[k], facts=signal, cost_gate=gate),
            ),
        )
