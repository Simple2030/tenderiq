"""Single-position research books. No broker or portfolio mutation."""

from math import sqrt
from statistics import correlation, fmean, median, stdev

from . import integrity
from . import pulse, radar
from .models import Bar

VERSION = 1
RULES = ("lag", "spread", "flow", "agreement")
BOOKS = [r + s for r in RULES for s in ("", "_cost")] + ["QQQ"]
SHORT = {"2026-11-27", "2026-12-24", "2027-11-26", "2028-07-03", "2028-11-24"}


def schedule(day, width):
    if width == 60:
        return [] if day in SHORT else [60, 240]
    # Preserve earlier experiments. Last entry has a five-minute buffer to the close.
    stop = 331 if day < "2026-12-18" else 371
    return list(range(30, 181 if day in SHORT else stop, 20))


def folded(day):
    """Aggregate only full minutes. A hole invalidates that five-minute candle."""
    result = {}
    for s, slots in day.items():
        out = result[s] = {}
        for i in range(0, 390, 5):
            bs = [slots.get(j) for j in range(i, i + 5)]
            if all(bs):
                out[i] = Bar(
                    s,
                    bs[0].ts,
                    bs[0].open,
                    max(b.high for b in bs),
                    min(b.low for b in bs),
                    bs[-1].close,
                    sum(b.volume for b in bs),
                )
    return result


def window(day, end, w):
    values = {}
    for s in radar.ALL:
        bars = [
            day.get(s, {}).get(t) for t in range(end - (60 if w == 60 else 15), end, w)
        ]
        if not all(bars):
            continue
        v = sum(b.volume for b in bars)
        values[s] = {
            "price": bars[-1].close,
            "move": (bars[-1].close / bars[0].open - 1) * 10000,
            "vol": v,
            "pressure": sum(
                (2 * b.close - b.high - b.low)
                / max(0.000001, b.high - b.low)
                * b.volume
                for b in bars
            )
            / v,
        }
    if (
        "QQQ" not in values
        or len(values) < 25
        or any(sum(s in values for s in group) < 3 for group in radar.GROUPS.values())
    ):
        return {}
    for row in values.values():
        row["relative"] = row["move"] - values["QQQ"]["move"]
    return values


def label(day, end, w, s):
    entry = end + w
    exit_at = entry + (60 if w == 60 else 10)
    slots = day.get(s, {})
    if integrity.interval(slots, entry, exit_at, w):
        return None
    a, b = slots[entry].open, slots[exit_at].open
    if a > pulse.CASH * pulse.WEIGHT:
        return None
    return {"gross": 10000 * (b / a - 1), "r": pulse.returns(a, b), "a": a, "b": b}


def fit(history):
    """Prior sessions only. Intraday observations never straddle an overnight boundary."""
    windows = [(t, f) for d in history[-20:] for t, f in d["frames"].items() if f]
    model = {}
    for s in radar.STOCKS:
        volumes = {}
        for t, f in windows:
            if s in f:
                volumes.setdefault(t, []).append(f[s]["vol"])
        peers = []
        for b in radar.GROUPS[radar.SECTOR[s]]:
            if b == s:
                continue
            pairs = [
                (f[s]["relative"], f[b]["relative"], f[s]["ahead"])
                for t, f in windows
                if s in f and b in f and f[s].get("ahead") is not None
            ]
            if len(pairs) < 16:
                continue
            x, y, z = zip(*pairs)
            if min(stdev(x), stdev(y), stdev(z)) < 1e-6:
                continue
            diff = [a - bb for a, bb in zip(x, y)]
            if stdev(diff) < 1e-6:
                continue
            peers.append(
                {
                    "name": b,
                    "corr": correlation(x, y),
                    "lead": correlation(y, z),
                    "center": fmean(diff),
                    "sd": stdev(diff),
                    "n": len(pairs),
                }
            )
        model[s] = {
            "peer": max(peers, key=lambda p: p["corr"], default=None),
            "leader": max(peers, key=lambda p: p["lead"], default=None),
            "vol": {str(k): median(v) for k, v in volumes.items() if len(v) >= 6},
        }
    return model


def signals(frame, t, model):
    out = {}
    for s in radar.STOCKS:
        if s not in frame:
            continue
        x = frame[s]
        m = model[s]
        p, l = m["peer"], m["leader"]
        vol = m["vol"].get(str(t))
        ratio = x["vol"] / vol if vol else None
        gap = z = None
        if l and l["name"] in frame:
            y = frame[l["name"]]["relative"]
            gap = y - x["relative"] if y > 0 else None
        if p and p["name"] in frame:
            z = (x["relative"] - frame[p["name"]]["relative"] - p["center"]) / p["sd"]
        lag = gap is not None and gap >= 20 and l["lead"] >= 0.1
        spread = z is not None and z <= -1.5 and p["corr"] >= 0.25
        flow = (
            ratio is not None
            and ratio >= 1.5
            and x["pressure"] >= 0.4
            and x["move"] > 0
        )
        votes = int(lag) + int(spread) + int(flow)
        strength = {
            "lag": gap * l["lead"] if lag else 0,
            "spread": -z if spread else 0,
            "flow": ratio * x["pressure"] if flow else 0,
            "agreement": votes if votes >= 2 else 0,
        }
        out[s] = {
            "s": s,
            "price": x["price"],
            "lead": l,
            "peer": p,
            "gap": gap,
            "z": z,
            "volume": ratio,
            "pressure": x["pressure"],
            "strength": strength,
        }
    return out


def pick(signals_by_symbol, rule):
    options = [v for v in signals_by_symbol.values() if v["strength"][rule] > 0]
    return max(options, key=lambda x: (x["strength"][rule], x["s"]), default=None)


def calibration(days, rule):
    # Equal weight by session, including blocked proposals with measurable outcomes.
    samples = [d["samples"][rule] for d in days[-40:] if d["samples"].get(rule)]
    means = [fmean(v) for v in samples]
    n = len(means)
    return {
        "n": n,
        "count": sum(map(len, samples)),
        "lower": fmean(means) - 0.5 * stdev(means) / sqrt(n) if n >= 10 else None,
    }


def hurdle(price, estimate):
    amount = int(pulse.CASH * pulse.WEIGHT / price) * price
    if not amount:
        return {"pass": False, "cost": None, **estimate}
    cost = -pulse.returns(price, price)[1] * pulse.CASH / amount * 10000
    return {
        "cost": cost,
        "pass": estimate["lower"] is not None and estimate["lower"] > 1.25 * cost,
        **estimate,
    }


def prepare(history):
    return {
        "version": VERSION,
        "last": history[-1]["date"] if history else None,
        "sessions": len(history),
        "dates": [d["date"] for d in history[-10:]],
        "fit": fit(history),
        "est": {k: calibration(history, k) for k in RULES},
    }


def analyze(day, t, w, model):
    frame = window(day, t, w)
    if not frame:
        return {}, {}, {}
    sig = signals(frame, t, model["fit"])
    calls = {}
    for rule in RULES:
        c = pick(sig, rule)
        if c:
            calls[rule] = c | {"estimate": hurdle(c["price"], model["est"][rule])}
    return frame, sig, calls


def empty():
    return {"r": [0.0, 0.0, 0.0], "trades": 0, "miss": 0, "attempts": 0, "blocked": 0}


def process(history, day, stamp, width, books=None):
    model = prepare(history)
    frames = {}
    samples = {r: [] for r in RULES}
    performance = {k: empty() for k in BOOKS}
    for t in schedule(stamp, width):
        frame, _, calls = analyze(day, t, width, model)
        if not frame:
            continue
        frames[t] = frame
        results = {s: label(day, t, width, s) for s in frame}
        q = results["QQQ"]
        for s, row in frame.items():
            item = results[s]
            row["ahead"] = item["gross"] - q["gross"] if item and q else None
        for rule, c in calls.items():
            item = results[c["s"]]
            if item:
                samples[rule].append(item["gross"])
        if books is None or len(history) < 10:
            continue
        for name, stats in performance.items():
            rule = name.removesuffix("_cost")
            c = calls.get(rule)
            if rule != "QQQ" and not c:
                continue
            stats["attempts"] += 1
            account = books[name]
            if (
                account["pause"]
                or account["cash"]
                <= account["peak"] * (1 - pulse.POLICY["stop_drawdown"])
                or stats["r"][1] <= -pulse.POLICY["day_loss"]
                or stats["miss"]
                or (name.endswith("_cost") and not c["estimate"]["pass"])
            ):
                stats["blocked"] += 1
                continue
            item = q if name == "QQQ" else results[c["s"]]
            if item is None:
                stats["miss"] += 1
                continue
            stats["trades"] += 1
            stats["r"] = [a + b for a, b in zip(stats["r"], item["r"])]
    if books is not None:
        for name, v in books.items():
            net = performance[name]["r"][1]
            v["cash"] += net
            v["peak"] = max(v["peak"], v["cash"])
            v["pause"] = (
                pulse.POLICY["cooldown"]
                if net <= -pulse.POLICY["day_loss"]
                else max(0, v["pause"] - 1)
            )
    return {"date": stamp, "frames": frames, "samples": samples}, performance


def train(days, width, start=None):
    history = []
    books = {name: {"cash": 1.0, "peak": 1.0, "pause": 0} for name in BOOKS}
    rows = []
    for stamp, day in sorted(days.items()):
        test = start and stamp >= start
        prior = len(history)
        item, perf = process(history, day, stamp, width, books if test else None)
        if test:
            rows.append(
                {
                    "day": stamp,
                    "windows": len(item["frames"]),
                    "prior": prior,
                    "books": perf,
                }
            )
        if item["frames"]:
            history.append(item)
    return prepare(history), rows
