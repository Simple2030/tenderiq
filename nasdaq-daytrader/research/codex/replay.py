"""Run from project root with python -m research.codex.replay (see AUDIT.md)."""

import gzip
import hashlib
import itertools
import json
import math
import statistics as st
from collections import defaultdict
from pathlib import Path

from daytrader import lab
from daytrader.lab_intraday import FAMILIES_H
from research.adhoc import noise, swing

OUT = Path(__file__).parent
END = "2026-12-17"


def measure(rs, n):
    return dict(
        lab.stats(rs, n), total_pct=round(100 * (math.prod(1 + x for x in rs) - 1), 3)
    )


def regression(x, y):
    """OLS with Bartlett Newey-West standard error on intercept, five lags."""
    mx, my = st.mean(x), st.mean(y)
    z = [v - mx for v in x]
    ss = sum(v * v for v in z)
    beta = sum(v * r for v, r in zip(z, y)) / ss
    alpha = my - beta * mx
    u = [
        (r - alpha - beta * q) * (1 / len(x) - mx * v / ss) for q, r, v in zip(x, y, z)
    ]
    var = sum(v * v for v in u)
    for k in range(1, 6):
        var += 2 * (1 - k / 6) * sum(a * b for a, b in zip(u, u[k:]))
    return {
        "beta": round(beta, 4),
        "alpha_ann_pct": round(alpha * 25200, 3),
        "alpha_t": round(alpha / math.sqrt(var), 3) if var > 0 else None,
    }


def hourly():
    result = {}
    for bp in (None, 3.2, 1.5, 0.75, 0.25):
        basket = defaultdict(lambda: [0.0, 0])
        rows = {}
        for s in noise.SYMS:
            days = noise.load(f"data/hourly/{s}.csv.gz")
            series = noise.run(
                {d: b for d, b in days.items() if d <= END},
                1,
                7,
                side_cost=None if bp is None else lambda _, bp=bp: bp / 10000,
            )
            for d, (g, net, n) in series.items():
                basket[d][0] += net / 10
                basket[d][1] += n
            rows[s] = measure(
                [v[1] for v in series.values()], sum(v[2] for v in series.values())
            )
            if s == "QQQ":
                rows["by_year"] = {
                    yr: measure(
                        [v[1] for d, v in series.items() if d.startswith(yr)],
                        sum(v[2] for d, v in series.items() if d.startswith(yr)),
                    )
                    for yr in ("2024", "2025", "2026")
                }
                rows["gross"] = measure(
                    [v[0] for v in series.values()], rows[s]["trades"]
                )
                rows["double"] = measure(
                    [2 * v[1] - v[0] for v in series.values()], rows[s]["trades"]
                )
        rows["basket"] = measure(
            [basket[d][0] for d in sorted(basket)], sum(v[1] for v in basket.values())
        )
        result[str(bp)] = rows
    return result


def swing_hourly():
    data = {
        s: {
            d: b
            for d, b in swing.load(f"data/hourly/{s}.csv.gz").items()
            if len(b) == 7 and d <= END
        }
        for s in swing.SYMS
    }
    rules = {name: r for name, r in swing.RULES.items() if "נרות" in name}
    rules["EMA 2/4"] = lambda bars: swing.ema_rule(bars, 2, 4, True)
    return evaluate(data, rules, 7)


def five():
    data = {
        s: {
            d: b
            for d, b in swing.load(f"paper/bars/{s}_5m.csv.gz").items()
            if "2026-09-24" <= d <= END
        }
        for s in swing.SYMS
    }
    return evaluate(data, swing.RULES, 20)


def evaluate(data, rules, minimum):
    out = swing.facts(data)
    for name, rule in rules.items():
        daily = defaultdict(lambda: [0.0, 0.0, 0.0])
        n = 0
        for days in data.values():
            for d, bars in days.items():
                if len(bars) < minimum:
                    continue
                trades = swing.run_day(bars, rule(bars))
                n += len(trades)
                for k in range(3):
                    daily[d][k] += sum(g - k * c for g, c in trades) / 10
        out[name] = [measure([daily[d][k] for d in sorted(daily)], n) for k in range(3)]
    return out


def daily():
    def load(s):
        return [b for b in lab.load_daily(s) if str(b.d) <= END]

    q = load("QQQ")
    trend = {
        b.d: b.c > st.mean(x.c for x in q[i - 199 : i + 1])
        for i, b in enumerate(q)
        if i >= 200
    }
    vix = {b.d: b.c for b in load("^VIX")}
    feats = {s: lab.features(load(s), trend, vix) for s in lab.UNIVERSE}
    days = [b.d for b in q if b.d.year >= 2014]
    x = [b.c / a.c - 1 for a, b in itertools.pairwise(q) if b.d.year >= 2014]
    result = {"QQQ": measure(x, 1), "period": [str(days[0]), str(days[-1])]}
    result["benchmark_costs"] = []
    start = next(b for b in reversed(q) if b.d < days[0]).c
    fees = lab.CostModel(lab.CostConfig())
    qty = int(100000 / start)
    for k in range(3):
        net = x.copy()
        net[0] -= k * (0.0001 + fees.fees(qty, start, False) / (qty * start))
        net[-1] -= k * (0.0001 + fees.fees(qty, q[-1].c, True) / (qty * q[-1].c))
        result["benchmark_costs"].append(measure(net, 1))
    grid = sum(len(lab.combos(g)) for _, g in lab.FAMILIES.values()) + sum(
        len(lab.combos(g)) for g in FAMILIES_H.values()
    )
    result["grid"] = grid
    result["tests"] = grid + 11 + 20 + 1 + 1 + 10 + 2
    result["threshold"] = round(st.NormalDist().inv_cdf(1 - 0.025 / result["tests"]), 3)
    window = defaultdict(list)
    counts = defaultdict(int)
    registry = json.loads((OUT / "window_params.json").read_text())
    for family, weight in [("TRENDHOLD", 4), ("VOLTARGET", 4), ("OVERNIGHT", 1)]:
        info = lab.walk_forward(family, feats, log=lambda *_: None)
        result[family] = {"folds": info["folds"]}
        for k in range(3):
            ts = []
            prior = 0.0
            for fold in info["folds"]:
                if family in getattr(lab, "HOLD", ()):
                    trades = lab.simulate_hold(
                        {"QQQ": [b for b in feats["QQQ"] if b.d.year <= fold["year"]]},
                        fold["params"],
                        lab.CostConfig(),
                        k,
                        start=lab.date(fold["year"], 1, 1),
                        previous=prior,
                    )
                    prior = trades[-1].end_weight
                else:
                    trades = lab.FAMILIES[family][0](
                        feats, fold["params"], lab.CostConfig(), cost_mult=k
                    )
                ts.extend(t for t in trades if t.d.year == fold["year"])
            rs = lab.daily_returns(ts, days)
            result[family][k] = dict(
                measure(rs, sum(getattr(t, "orders", 1) for t in ts)),
                **regression(x, rs),
            )
            p = registry[family]
            wdays = [d for d in days if str(d) >= "2026-10-19"]
            trades = lab.FAMILIES[family][0](feats, p, lab.CostConfig(), cost_mult=k)
            counts[k] += sum(
                getattr(t, "orders", 1) for t in trades if t.d in wdays and t.weight
            )
            window[k].append([r * weight / 9 for r in lab.daily_returns(trades, wdays)])
    result["window"] = [
        measure(list(map(sum, zip(*window[k]))), counts[k]) for k in range(3)
    ]
    result["window_qqq"] = measure(x[-len(wdays) :], 1)
    return result


if __name__ == "__main__":
    result = {"daily": daily(), "five": five(), "hourly": hourly()}
    result["swing_hourly"] = swing_hourly()
    from daytrader.lab_intraday import load_hourly

    if hasattr(lab, "HOLD"):
        from daytrader import noise as shadow

        book = {"equity": 100000, "history": [], "trades": 0}
        prices = {b.d: b.c for b in lab.load_daily("QQQ") if str(b.d) <= END}
        hours = load_hourly("QQQ")
        for day in prices:
            if str(day) >= "2024-02-12":
                shadow.update(book, day, hours, prices)
        result["shadow_noise"] = {
            "metrics": book["metrics"],
            "gaps": [d for d, r in book["sessions"].items() if not r],
            "totals": [
                round(
                    (
                        math.prod(
                            1 + r["returns"][k] for r in book["sessions"].values() if r
                        )
                        - 1
                    )
                    * 100,
                    3,
                )
                for k in range(3)
            ],
        }
    result["sha256"] = {
        str(p): hashlib.sha256(gzip.decompress(p.read_bytes())).hexdigest()
        for folder in ("paper/bars", "data/daily", "data/hourly")
        for p in sorted(Path(folder).glob("*.gz"))
    }
    (OUT / ("replay.json" if hasattr(lab, "HOLD") else "legacy.json")).write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    )
