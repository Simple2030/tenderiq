"""Bounded search on a fixed panel, independent $100k paper books only."""

from itertools import combinations, product
from math import erfc, sqrt
from statistics import fmean, stdev

from . import integrity
from .committee import POLICY
from .config import CostConfig
from .costs import CostModel
from .radar import STOCKS

CASH = 100000
WEIGHT = min(POLICY["max_weight"], POLICY["shock_budget"] / POLICY["shock"])
MODEL = CostModel(CostConfig())
FIELDS = ("move", "fast", "relative", "vwap", "burst", "sector", "break", "calm")
FILTERS = ("all", "up", "down", "quiet", "wide")
MODES = ("follow", "fade")
SLOTS = list(range(30, 166, 15))
ACTIVE = 12


def rules():
    return [
        (a, b, mode, gate)
        for a, b in combinations(FIELDS, 2)
        for mode, gate in product(MODES, FILTERS)
    ]


def new():
    state = {"version": 1, "last": None, "models": [], "days": [], "lost": []}
    for a, b, mode, gate in [
        ("move", "relative", "follow", "up"),
        ("fast", "burst", "follow", "all"),
        ("vwap", "sector", "fade", "quiet"),
        ("move", "break", "follow", "wide"),
        ("relative", "vwap", "fade", "down"),
        ("fast", "calm", "follow", "all"),
    ]:
        register(state, (a, b, mode, gate))
    return state


def register(state, spec, parent=None):
    n = len(state["models"]) + 1
    state["models"].append(
        {
            "id": n,
            "spec": list(spec),
            "parent": parent,
            "born": state["last"],
            "active": True,
            "memory": {},
            "history": [],
            "missing": 0,
            "peak": CASH,
            "cash": CASH,
            "pause": 0,
        }
    )


def ranks(frame):
    stocks = [s for s in STOCKS if s in frame["rows"]]
    out = {s: {} for s in stocks}
    for field in FIELDS:
        raw = {
            s: (
                -frame["rows"][s]["range"]
                if field == "calm"
                else frame["rows"][s][field]
            )
            for s in stocks
        }
        vals = list(raw.values())
        for s, x in raw.items():
            out[s][field] = sum((x > v) - (x < v) for v in vals) / max(1, len(vals) - 1)
    return out


def forecast(model, frame, rank):
    if (
        not frame["ready"]
        or model["pause"]
        or model["cash"] <= model["peak"] * (1 - POLICY["stop_drawdown"])
    ):
        return None
    a, b, mode, gate = model["spec"]
    regime = frame["regime"]
    if gate != "all" and gate not in regime.split("-"):
        return None
    wins, n = model["memory"].get(regime, [0, 0])
    prob = (wins + 5) / (n + 10)
    scores = {}
    for s, r in rank.items():
        scores[s] = (
            sum(
                -r[f] if mode == "fade" and f not in ("burst", "calm") else r[f]
                for f in (a, b)
            )
            / 2
        )
    leader = max(scores, key=scores.get)
    if scores[leader] < 0.55:
        return None
    # Continue to track blocked candidates to allow recovery without taking risk.
    return {
        "symbol": leader,
        "regime": regime,
        "p": prob,
        "n": n,
        "score": round(scores[leader], 4),
        "take": n < 12 or prob >= 0.45,
    }


def returns(start, stop):
    qty = int(CASH * WEIGHT / start)
    if not qty:
        raise ValueError("insufficient budget")
    gross = (stop - start) * qty
    cost = qty * (
        MODEL.fill_price(start, True) - start + stop - MODEL.fill_price(stop, False)
    )
    cost += MODEL.fees(qty, start, False) + MODEL.fees(qty, stop, True)
    return [(gross - k * cost) / CASH for k in range(3)]


def outcome(day, end, symbol, width):
    # Allow five minutes for dissemination. Ignore every price after the planned exit.
    slots = day.get(symbol, {})
    if integrity.interval(slots, end + 5, end + 15, width):
        return None
    if slots[end + 5].open > CASH * WEIGHT:
        return None
    return returns(slots[end + 5].open, slots[end + 15].open)


def settle(model, date, items):
    totals = [0.0, 0.0, 0.0]
    trades = 0
    missing = 0
    relative = 0.0
    brier = 0.0
    predictions = 0
    stopped = False
    for call, rs, bench in items:
        if rs is None or bench is None:
            if call["take"] and not stopped:
                missing += 1
                stopped = True
            continue
        cell = model["memory"].setdefault(call["regime"], [0, 0])
        hit = int(rs[1] > 0)
        cell[0] += hit
        cell[1] += 1
        brier += (call["p"] - hit) ** 2
        predictions += 1
        if not call["take"] or stopped:
            continue
        totals = [x + y for x, y in zip(totals, rs)]
        trades += 1
        relative += rs[1] - bench[1]
        stopped = totals[1] <= -POLICY["day_loss"]
    model["missing"] += missing
    model["pause"] = max(0, model["pause"] - 1)
    if stopped:
        model["pause"] = POLICY["cooldown"]
    model["cash"] += totals[1] * CASH
    model["peak"] = max(model["peak"], model["cash"])
    model["history"].append(
        [
            date,
            trades,
            *[round(r, 10) for r in totals],
            round(relative, 10),
            missing,
            round(brier, 6),
            predictions,
        ]
    )


def quality(model):
    # Shrink small-sample, stressed performance. Winners only nominate edits.
    h = model["history"][-21:]
    return sum(r[4] for r in h) / (20 + len(h)) if not model["missing"] else -1


def evolve(state):
    if len(state["days"]) < 5:
        return
    live = [m for m in state["models"] if m["active"]]
    used = {tuple(m["spec"]) for m in state["models"]}
    space = rules()
    if len(used) >= len(space):
        return
    ranked = sorted(live, key=quality, reverse=True)
    choice = None
    for parent in ranked:
        variants = [
            v
            for v in space
            if v not in used and sum(a != b for a, b in zip(v, parent["spec"])) == 1
        ]
        if variants:
            choice = variants[len(state["days"]) % len(variants)]
            break
    if not choice:
        choice = next(v for v in space if v not in used)
        parent = None
    if len(live) >= ACTIVE:
        retired = next(
            (m for m in reversed(ranked) if len(m["history"]) >= 5), ranked[-1]
        )
        retired["active"] = False
    register(state, choice, parent["id"] if parent else None)


def advance(state, date, day, frames):
    if state["last"] and date <= state["last"]:
        return
    valid = [f for f in frames if f["ready"]]
    if len(valid) < 8:
        state["lost"].append(date)
        state["last"] = date
        return
    active = [m for m in state["models"] if m["active"]]
    log = {m["id"]: [] for m in active}
    for frame in valid:
        rank = ranks(frame)
        t = frame["end"]
        benchmark = outcome(day, t, "QQQ", 5)
        for m in active:
            call = forecast(m, frame, rank)
            if call:
                log[m["id"]].append(
                    (call, outcome(day, t, call["symbol"], 5), benchmark)
                )
    for m in active:
        settle(m, date, log[m["id"]])
    state["last"] = date
    state["days"].append([date, len(valid)])
    evolve(state)


def metric(stream):
    if len(stream) < 2 or stdev(stream) == 0:
        return None
    return fmean(stream) * sqrt(len(stream)) / stdev(stream)


def review(model, looks):
    h = model["history"]
    series = [[r[i] for r in h] for i in (2, 3, 4, 5)]
    t = [metric(xs) for xs in series]
    avg = [100 * fmean(xs) if xs else None for xs in series]
    # Conservative family budget for all possible formulas and repeated daily looks.
    p = (
        min(1.0, erfc(abs(t[1]) / sqrt(2)) * len(rules()) * looks * (looks + 1))
        if t[1] is not None
        else 1.0
    )
    count = sum(r[1] for r in h)
    samples = sum(r[8] for r in h)
    reasons = []
    if model["missing"]:
        reasons.append("חסר מחיר ביצוע")
    if len(h) < 63 or count < 100:
        reasons.append("מדגם קטן")
    if p > 0.05 or (t[1] or 0) <= 0:
        reasons.append("אין מובהקות מתוקנת")
    if (avg[2] or 0) <= 0:
        reasons.append("אין רווח בעלות כפולה")
    if (avg[3] or 0) <= 0:
        reasons.append("אין יתרון מול QQQ")
    if model["cash"] <= model["peak"] * (1 - POLICY["stop_drawdown"]) or model["pause"]:
        reasons.append("עצירת סיכון")
    return {
        k: model[k]
        for k in ("id", "spec", "parent", "born", "active", "missing", "memory")
    } | {
        "days": len(h),
        "trades": count,
        "avg": avg,
        "t": t,
        "p": p,
        "reasons": reasons,
        "one": sum(r >= 0.01 for r in series[1]),
        "two": sum(r >= 0.02 for r in series[1]),
        "worst": 100 * min(series[1], default=0),
        "loss": sum(r < 0 for r in series[1]),
        "brier": sum(r[7] for r in h) / samples if samples else None,
    }
