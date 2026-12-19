"""Monte Carlo over the monthly cash flow: a distribution of outcomes instead of one number.

Each uncertain input gets a distribution (triangular, normal, lognormal or uniform). Inputs that
move together, such as sale price and sales pace, are drawn through a Gaussian copula with the
correlation the analyst states, so a bad price year is also a slow year. Every draw runs the full
monthly model. The result is reproducible from its seed, and reports its own precision (the standard
error of the mean) so a reader can tell whether more runs would change the answer.

Risk is read the way a credit committee reads it: probability of a loss, probability of missing the
target, the 5% value at risk (the profit in the worst 1-in-20 outcome) and the expected shortfall
(the average of the outcomes worse than that).
"""

from __future__ import annotations

import math
import random
from statistics import NormalDist, fmean, pstdev

from . import cashflow
from .model import Assumption

N01 = NormalDist()


def inv_cdf(spec: dict, u: float) -> float:
    """The value at cumulative probability u of the distribution in `spec`."""
    u = min(max(u, 1e-12), 1 - 1e-12)
    kind = spec["dist"]
    if kind == "triangular":
        lo, mode, hi = spec["low"], spec["mode"], spec["high"]
        c = (mode - lo) / (hi - lo) if hi > lo else 0.5
        if u < c:
            return lo + math.sqrt(u * (hi - lo) * (mode - lo))
        return hi - math.sqrt((1 - u) * (hi - lo) * (hi - mode))
    if kind == "normal":
        return NormalDist(spec["mean"], spec["sd"]).inv_cdf(u)
    if kind == "lognormal":  # median and the factor that covers one standard deviation
        return spec["median"] * math.exp(math.log(spec["sigma_factor"]) * N01.inv_cdf(u))
    if kind == "uniform":
        return spec["low"] + u * (spec["high"] - spec["low"])
    raise ValueError(f"unknown distribution {kind}")


def cholesky(m: list[list[float]]) -> list[list[float]]:
    n = len(m)
    L = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = sum(L[i][k] * L[j][k] for k in range(j))
            if i == j:
                d = m[i][i] - s
                if d <= 0:
                    raise ValueError("correlation matrix is not positive definite")
                L[i][j] = math.sqrt(d)
            else:
                L[i][j] = (m[i][j] - s) / L[j][j]
    return L


def correlation_matrix(names: list[str], pairs: dict) -> list[list[float]]:
    m = [[1.0 if i == j else 0.0 for j in range(len(names))] for i in range(len(names))]
    for key, rho in pairs.items():
        x, y = key.split("|")
        if x in names and y in names:
            i, j = names.index(x), names.index(y)
            m[i][j] = m[j][i] = float(rho)
    return m


def draws(specs: dict, correlations: dict, n: int, seed: int) -> list[dict]:
    names = list(specs)
    L = cholesky(correlation_matrix(names, correlations))
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        z = [rng.gauss(0, 1) for _ in names]
        x = [sum(L[i][k] * z[k] for k in range(i + 1)) for i in range(len(names))]
        out.append({name: inv_cdf(specs[name], N01.cdf(x[i])) for i, name in enumerate(names)})
    return out


def _pct(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return float("nan")
    k = (len(sorted_vals) - 1) * p
    f, c = math.floor(k), math.ceil(k)
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def pearson(x: list[float], y: list[float]) -> float:
    mx, my = fmean(x), fmean(y)
    sx, sy = pstdev(x), pstdev(y)
    if sx == 0 or sy == 0:
        return 0.0
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / (len(x) * sx * sy)


def simulate(a: dict, bid: float, specs: dict, correlations: dict, n: int = 2000, seed: int = 7,
             target_profit_on_cost: float | None = None, target_equity_irr: float | None = None) -> dict:
    rows = []
    for d in draws(specs, correlations, n, seed):
        b = dict(a)
        for k, v in d.items():
            base = a.get(k)
            b[k] = Assumption(v, base.source, base.as_of, base.confidence) if isinstance(base, Assumption) else v
        m = cashflow.run(b, bid).metrics
        rows.append((d, m))

    profit = sorted(m["profit"] for _, m in rows)
    poc = [m["profit_on_cost"] for _, m in rows]
    eirr = [m["equity_irr"] for _, m in rows if m["equity_irr"] is not None]
    peak = sorted(m["peak_equity"] for _, m in rows)
    var5 = _pct(profit, 0.05)
    tail = [p for p in profit if p <= var5]
    hist_edges, hist_counts = histogram(profit, 30)
    out = {
        "runs": n,
        "seed": seed,
        "profit": {p: _pct(profit, q) for p, q in (("p5", 0.05), ("p10", 0.1), ("p25", 0.25), ("p50", 0.5),
                                                   ("p75", 0.75), ("p90", 0.9), ("p95", 0.95))},
        "profit_mean": fmean(profit),
        "profit_sd": pstdev(profit),
        "standard_error": pstdev(profit) / math.sqrt(n),
        "p_loss": sum(p < 0 for p in profit) / n,
        "var5": var5,
        "expected_shortfall5": fmean(tail) if tail else var5,
        "equity_irr": {p: _pct(sorted(eirr), q) for p, q in (("p10", 0.1), ("p50", 0.5), ("p90", 0.9))} if eirr else None,
        "peak_equity_p90": _pct(peak, 0.9),
        "histogram": {"edges": hist_edges, "counts": hist_counts},
        "input_correlation_achieved": {
            k: pearson([d[k.split("|")[0]] for d, _ in rows], [d[k.split("|")[1]] for d, _ in rows])
            for k in correlations if all(x in specs for x in k.split("|"))
        },
        "drivers": {k: pearson([d[k] for d, _ in rows], [m["profit"] for _, m in rows]) for k in specs},
        "variance_share": variance_share(rows, specs),
        "variance_share_irr": variance_share(rows, specs, "equity_irr"),
        "equity_irr_q": [_pct(sorted(eirr), i / 100) for i in range(101)] if eirr else None,
    }
    if target_profit_on_cost is not None:
        out["p_below_target"] = sum(x < target_profit_on_cost for x in poc) / n
    if target_equity_irr is not None:
        out["p_equity_irr_below_target"] = sum(
            (m["equity_irr"] is None or m["equity_irr"] < target_equity_irr) for _, m in rows) / n
    return out


def variance_share(rows: list[tuple[dict, dict]], specs: dict, metric: str = "profit") -> dict:
    """Each input's share of the explained variance of profit: squared standardised regression
    coefficients, scaled to sum to the R². Unlike a correlation, it accounts for inputs that move
    together, and it answers the CFO's question: which assumption is worth checking first."""
    from .market import ols  # local import: market does not depend on this module

    rows = [(d, m) for d, m in rows if m.get(metric) is not None]
    names = [k for k in specs if len(rows) > len(specs) + 2 and pstdev([d[k] for d, _ in rows]) > 0]
    if not names:
        return {}
    y = [m[metric] for _, m in rows]
    fit = ols([[d[k] for k in names] for d, _ in rows], y, names)
    sy = pstdev(y) or 1.0
    src = {c["name"]: c["estimate"] * pstdev([d[c["name"]] for d, _ in rows]) / sy for c in fit["coefficients"][1:]}
    total = sum(v * v for v in src.values()) or 1.0
    r2 = fit["r2"] or 0.0
    out = {k: r2 * src[k] ** 2 / total for k in names}
    out["_r2"] = r2
    return out


def histogram(values: list[float], bins: int) -> tuple[list[float], list[int]]:
    lo, hi = min(values), max(values)
    if hi == lo:
        hi = lo + 1
    width = (hi - lo) / bins
    counts = [0] * bins
    for v in values:
        counts[min(bins - 1, int((v - lo) / width))] += 1
    return [lo + i * width for i in range(bins + 1)], counts


def max_bid_at_confidence(a: dict, specs: dict, correlations: dict, target_equity_irr: float,
                          confidence: float, low: float, high: float, runs: int = 400, seed: int = 7,
                          tol: float = 100_000) -> dict:
    """The highest bid at which the equity IRR reaches the target in at least `confidence` of draws.

    The equity IRR falls as the bid rises, so each drawn scenario has its own maximum bid: what the
    land is worth to us if that scenario comes true. Their distribution is the answer: the bid met
    by a share `confidence` of scenarios is its (1 - confidence) quantile. The base-case maximum
    assumes every input lands on its best guess; this one asks for a margin against being wrong.
    """
    worth = []
    for d in draws(specs, correlations, runs, seed):
        b = dict(a)
        for k, v in d.items():
            base = a.get(k)
            b[k] = Assumption(v, base.source, base.as_of, base.confidence) if isinstance(base, Assumption) else v

        def ok(bid: float) -> bool:
            irr = cashflow.run(b, bid).metrics["equity_irr"]
            return irr is not None and irr >= target_equity_irr

        if not ok(low):
            worth.append(low)  # this scenario misses the target at any bid in range
            continue
        if ok(high):
            worth.append(high)
            continue
        lo, hi = low, high
        while hi - lo > tol:
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if ok(mid) else (lo, mid)
        worth.append(lo)
    worth.sort()
    edges, counts = histogram(worth, 24)
    return {
        "bid": _pct(worth, 1 - confidence),
        "confidence": confidence,
        "runs": runs,
        "worth": {f"p{q}": _pct(worth, q / 100) for q in (10, 25, 40, 50, 75, 90)},
        "below_range": sum(w <= low for w in worth) / runs,
        "worth_q": [_pct(worth, i / 100) for i in range(101)],
        "histogram": {"edges": edges, "counts": counts},
    }
