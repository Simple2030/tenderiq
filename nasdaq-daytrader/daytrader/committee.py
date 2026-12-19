"""Sequential paper gate. The risk veto is independent of model confidence."""

from math import ceil, isfinite, prod, sqrt
from statistics import NormalDist, fmean, median, stdev

from . import trials
from .lab import stats, verdict
from .specialists import SPECS

MODES = ("linear", "context", "bins")
TRIALS = 250 + len(MODES) * len(SPECS) + 1
BLOCK = 63
POLICY = {
    "max_weight": 0.25,
    "vol_target": 0.08,
    "tail_budget": 0.005,
    "shock": 0.08,
    "shock_budget": 0.015,
    "stop_drawdown": 0.05,
    "day_loss": 0.01,
    "cooldown": 5,
}


def alpha_t(returns, market):
    """OLS intercept t, Bartlett HAC(5). Undefined regressions fail closed."""
    if len(returns) < 8 or len(returns) != len(market):
        return 0.0
    mx = fmean(market)
    z = [v - mx for v in market]
    ss = sum(v * v for v in z)
    if ss <= 1e-14:
        return 0.0
    beta = sum(a * b for a, b in zip(z, returns)) / ss
    intercept = fmean(returns) - beta * fmean(market)
    u = [
        (y - intercept - beta * x) * (1 / len(z) - mx * v / ss)
        for x, y, v in zip(market, returns, z)
    ]
    variance = sum(v * v for v in u)
    for lag in range(1, 6):
        variance += 2 * (1 - lag / 6) * sum(a * b for a, b in zip(u, u[lag:]))
    return intercept / sqrt(variance) if variance > 1e-18 else 0.0


def audit(rows, key, discovery=0):
    """Use completed sessions only. Spending 1/(k(k+1)) bounds repeated looks.

    The Bonferroni factor is the desk-wide census, not this track's own count."""
    calls = [(row, row["calls"][key]) for row in rows if key in row["calls"]]
    trades = sum(bool(c["shares"]) for _, c in calls)
    net = [row["calls"].get(key, {}).get("r", [0, 0, 0])[1] for row in rows]
    stressed = [row["calls"].get(key, {}).get("r", [0, 0, 0])[2] for row in rows]
    skill = [
        (row["base"] - row["up"]) ** 2 - (c["p"] - row["up"]) ** 2 for row, c in calls
    ]
    t = alpha_t(net, [r["market"] for r in rows])
    look = max(1, len(rows) // BLOCK)
    factor = max(TRIALS, trials.total(discovery))
    p = min(1.0, 2 * NormalDist().cdf(-abs(t)) * factor * look * (look + 1))
    score = stats(net, trades)
    stress = stats(stressed, trades)
    # Use the whole domain family as robustness check rather than the tested model alone.
    domain = key.split("/")[0]
    peers = [
        stats(
            [
                r["calls"].get(f"{domain}/{mode}", {}).get("r", [0, 0, 0])[1]
                for r in rows
            ]
        )["sharpe"]
        for mode in MODES
    ]
    screen = verdict(score, stress, median(peers), key)
    veto = []
    if trades < 40 or len(rows) < 126:
        veto.append("sample")
    if screen != "LIVE" or prod(1 + r for r in stressed) <= 1:
        veto.append("cost")
    if t <= 0 or p >= 0.05:
        veto.append("alpha")
    if not skill or fmean(skill) <= 0 or fmean(skill[-20:]) <= 0:
        veto.append("forecast")
    if prod(1 + r for r in net[-BLOCK:]) <= 1:
        veto.append("drift")
    return {
        "approved": not veto,
        "veto": veto,
        "n": len(rows),
        "trades": trades,
        "alpha_t": round(t, 4),
        "adjusted_p": p,
        "trial_factor": factor,
        "screen": screen,
        "family_median_sharpe": median(peers),
    }


def budget(prices, account):
    """Prior closes only. No intraday stops inferred from daily bars."""
    if account["equity"] <= account["peak"] * (1 - POLICY["stop_drawdown"]):
        return {"cap": 0.0, "reason": "drawdown"}
    if account["cooldown"]:
        return {"cap": 0.0, "reason": "cooldown"}
    if len(prices) < 61 or not all(isfinite(v) and v > 0 for v in prices[-61:]):
        return {"cap": 0.0, "reason": "history"}
    r = [b / a - 1 for a, b in zip(prices[-61:-1], prices[-60:])]
    vol = stdev(r[-20:]) * sqrt(252)
    es = fmean(sorted(map(abs, r), reverse=True)[: ceil(0.05 * len(r))])
    cap = min(
        POLICY["max_weight"],
        POLICY["vol_target"] / max(vol, 1e-9),
        POLICY["tail_budget"] / max(es, 1e-9),
        POLICY["shock_budget"] / POLICY["shock"],
    )
    return {
        "cap": cap,
        "vol": vol,
        "tail": es,
        "stress": cap * POLICY["shock"],
        "reason": "ok",
    }


def distinct(rows, left, right):
    if SPECS[left.split("/")[0]][1] == SPECS[right.split("/")[0]][1]:
        return False
    # Reject duplicate or nearly identical directional exposure, including across groups.
    a, b = (
        [r["calls"].get(k, {}).get("side", 0) for r in rows[-252:]]
        for k in (left, right)
    )
    norm = sqrt(sum(x * x for x in a) * sum(x * x for x in b))
    return norm > 0 and abs(sum(x * y for x, y in zip(a, b))) / norm < 0.85


def vote(calls, reviews, risk, rows):
    # One vote per centre, one independent confirmation per economic group.
    eligible = [
        k for k, v in calls.items() if v["side"] and reviews.get(k, {}).get("approved")
    ]
    groups = {SPECS[k.split("/")[0]][1] for k in eligible}
    directions = {calls[k]["side"] for k in eligible}
    reason = risk["reason"]
    if reason == "ok":
        if len(directions) > 1:
            reason = "conflict"
        elif len(groups) < 2:
            reason = "evidence"
        elif not any(
            distinct(rows, a, b) for i, a in enumerate(eligible) for b in eligible[:i]
        ):
            reason = "redundant"
    side = next(iter(directions)) if reason == "ok" else 0
    return {
        "qualified": eligible,
        "groups": sorted(groups),
        "side": side,
        "weight": risk["cap"] if side else 0.0,
        "reason": reason,
    }
