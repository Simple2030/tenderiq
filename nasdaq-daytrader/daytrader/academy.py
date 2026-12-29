"""STOCKY daily paper research. Separate ledgers for replay, plans and subsequent tests."""

import itertools
import json
from datetime import date, datetime, time, timedelta
from math import exp, isfinite, sqrt
from pathlib import Path
from statistics import NormalDist, fmean

from . import integrity
from . import (
    chance,
    cloud_skills,
    entry,
    execution,
    library,
    pulse,
    pulse_run,
    radar,
    specialists,
)
from .cloud_db import encode
from .feeds import ET

KEYS = (*specialists.SPECS, *cloud_skills.AGENTS, "execution", "validation")
MODELS = ("prior", "direction", "interaction", "context")
VERSION = "stocky-forward-1"
# https://www.nyse.com/markets/hours-calendars
from .market_calendar import CLOSED

ZERO = [0.0, 0.0, 0.0]


def next_day(d):
    d += timedelta(days=1)
    while d.weekday() >= 5 or str(d) in CLOSED:
        d += timedelta(days=1)
    return d


def setup(db):
    # Do not use executescript, which would commit the caller's transaction.
    for table in ("academy_history", "academy_plans", "academy_results"):
        db.execute(
            f"CREATE TABLE IF NOT EXISTS {table}(day TEXT PRIMARY KEY, payload TEXT NOT NULL)"
        )


def inputs(previous, target, bars, ledger, cutoff):
    observations = {}
    for k in specialists.SPECS:
        try:
            row = specialists.extract(k, ledger, previous, target)
            if (
                row
                and datetime.fromisoformat(row["available_at"]) <= cutoff
                and all(map(isfinite, row["x"]))
            ):
                observations[k] = dict(row, symbol="QQQ")
        except (ValueError, KeyError, IndexError, TypeError, ArithmeticError):
            continue
    end = 210 if str(previous) in entry.SHORT else 390
    known = datetime.combine(previous, time(9, 30), ET) + timedelta(minutes=end)
    if known > cutoff:
        return observations
    panel = radar.snapshot(bars, end, 5)
    if not panel["ready"]:
        return observations
    ranks = pulse.ranks(panel)

    def add(k, s, values):
        observations[k] = {
            "symbol": s,
            "x": [round(specialists.bounded(x), 6) for x in values],
            "event": str(previous),
            "available_at": known.isoformat(),
            "source": "Yahoo Finance · 5m",
        }

    for key, (a, b) in cloud_skills.AGENTS.items():
        sign = -1 if key == "reversion" else 1
        s = max(ranks, key=lambda s: (sign * (ranks[s][a] + ranks[s][b]), s))
        add(
            key,
            s,
            [
                sign * ranks[s][a],
                sign * ranks[s][b],
                panel["above"] / panel["count"] * 2 - 1,
            ],
        )
    # Liquidity and fee pressure are proxies. No quotes or actual fills are inferred.
    q = panel["rows"]["QQQ"]
    budget = pulse.CASH * pulse.WEIGHT
    qty = int(budget / q["price"])
    if qty:
        cost = execution.hurdle(q["price"], {"lower": None})["cost"]
        add(
            "execution",
            "QQQ",
            [abs(q["move"]) * 100 / cost - 1, q["burst"] - 1, q["range"]],
        )
    moves = [panel["rows"][s]["move"] for s in ranks]
    dispersion = sqrt(fmean((m - panel["median"]) ** 2 for m in moves))
    add(
        "validation",
        "QQQ",
        [panel["median"], dispersion, 2 * sum(v > 0 for v in moves) / len(moves) - 1],
    )
    return observations


def features(x):
    a, b, c = x
    return ([1.0], [1.0, a], [1.0, a, b, a * b], [1.0, a, b, c, a * c, b * c])


def learner():
    return {
        k: {
            "weights": [[0.0] * len(v) for v in features([0, 0, 0])],
            "loss": [0.0] * 4,
            "n": 0,
        }
        for k in KEYS
    }


def forecast(obs, model):
    vectors = features(obs["x"])
    probabilities = [
        1
        / (
            1
            + exp(
                -max(-15, min(15, sum(x * w for x, w in zip(v, weights, strict=True))))
            )
        )
        for v, weights in zip(vectors, model["weights"], strict=True)
    ]
    n = model["n"]
    # Delayed selection and a complexity penalty. The control never inherits a trial's weights.
    winner = (
        min(range(4), key=lambda i: model["loss"][i] + 0.03 * len(vectors[i]))
        if n >= 8
        else 0
    )
    return {
        **obs,
        "trained": n,
        "p": probabilities,
        "winner": winner,
        "action": obs["symbol"] if n >= 8 and probabilities[winner] > 0.55 else "CASH",
    }


def learn(model, call, hit):
    for i, vector in enumerate(features(call["x"])):
        p = call["p"][i]
        model["loss"][i] += (hit - p) ** 2
        step = 0.18 / sqrt(1 + model["n"] / 12)
        model["weights"][i] = [
            0.998 * w + step * (hit - p) * x
            for x, w in zip(vector, model["weights"][i], strict=True)
        ]
    model["n"] += 1


def returns(bars, stamp, s):
    if s == "CASH":
        return ZERO
    tape = bars.get(s, {})
    stop = 205 if stamp in entry.SHORT else 385
    if integrity.interval(tape, 5, stop, 5):
        return None
    a, b = tape[5].open, tape[stop].open
    qty = int(pulse.CASH * pulse.WEIGHT / a)
    if not qty:
        return None
    cost = execution.leg(a, qty, True)["cost"] + execution.leg(b, qty, False)["cost"]
    return [(qty * (b - a) - i * cost) / pulse.CASH for i in range(3)]


def human_panel(submission, target, now):
    # Untrusted, optional, consented pseudonyms. Never infer expertise from availability.
    if (
        not isinstance(submission, dict)
        or submission.get("date") != str(target)
        or submission.get("authorized") is not True
    ):
        return {}
    if now >= datetime.combine(target, time(9, 30), ET):
        return {}
    entries = submission.get("panel")
    if not isinstance(entries, dict) or not 1 <= len(entries) <= 50:
        return {}
    if not all(
        isinstance(k, str)
        and k.isascii()
        and k.isalnum()
        and len(k) <= 24
        and s in (*radar.ALL, "CASH")
        for k, s in entries.items()
    ):
        return {}
    return entries


def evaluate(plan, day, bars):
    market = returns(bars, day, "QQQ")
    if market is None:
        return None
    panel = [returns(bars, day, s) for s in plan["humans"].values()]
    human = [fmean(x) for x in zip(*panel)] if panel and None not in panel else None
    results = {}
    for key in KEYS:
        call = plan["calls"].get(key)
        r = returns(bars, day, call["symbol"]) if call else None
        results[key] = {
            "hit": int(r[1] > 0) if r is not None else None,
            "r": r if call and call["action"] != "CASH" else ZERO,
        }
    return {"market": market, "human": human, "experts": results}


def load(db, table):
    return {
        day: json.loads(payload)
        for day, payload in db.execute(
            f"SELECT day,payload FROM academy_{table} ORDER BY day"
        )
    }


def guarded_forecast(obs, model, review):
    """Shrink weak evidence toward a coin flip and abstain during deterioration."""
    call = forecast(obs, model)
    raw = call["p"][call["winner"]]
    confidence = model["n"] / (model["n"] + 20)
    calibrated = 0.5 + (raw - 0.5) * confidence
    call["adjusted_probability"] = calibrated
    call["gate"] = review["state"]
    if review["state"] != "ahead_in_training" or calibrated <= 0.55:
        call["action"] = "CASH"
    return call


def train_panel(history, plans, settled, now):
    """Event reconstruction is a prior only. Never relabel a frozen forward plan."""
    models = learner()
    priors = {k: 0 for k in KEYS}
    checks = {k: [] for k in KEYS}

    def update(key, call, hit):
        p = call["p"][call["winner"]]
        checks[key].append(((p - hit) ** 2, (call["p"][0] - hit) ** 2))
        learn(models[key], call, hit)

    if now.date() >= date(2026, 12, 19):
        seen = set()
        for event in json.loads(
            Path(__file__).with_name("event_seed.json").read_text()
        ):
            k = event["key"]
            d = event["session"]
            if not event["publication"] < d < "2026-09-25" or (d, k) in seen:
                raise ValueError("invalid historical prior")
            seen.add((d, k))
            if k in history.get(d, {}) or d in plans:
                continue
            call = forecast({"symbol": "QQQ", "x": event["x"]}, models[k])
            update(k, call, event["hit"])
            priors[k] += 1
    for stamp in sorted(history):
        if stamp >= str(now.date()) and now.hour < 16 or stamp > str(now.date()):
            continue
        for k, row in history[stamp].items():
            update(k, forecast(row["obs"], models[k]), row["hit"])
    for stamp in sorted(settled):
        if datetime.fromisoformat(settled[stamp]["at"]) > now:
            continue
        for k, call in plans[stamp]["calls"].items():
            hit = settled[stamp]["experts"][k]["hit"]
            if hit is not None:
                update(k, call, hit)
    diagnostics = {}
    for k, pairs in checks.items():
        recent = pairs[-20:]
        improvement = fmean(b - a for a, b in recent) if pairs else None
        diagnostics[k] = {
            "prior": priors[k],
            "n": len(pairs),
            "recent": len(recent),
            "brier": fmean(a for a, b in recent) if recent else None,
            "improvement": improvement,
            "state": "small_sample"
            if len(pairs) < 20
            else ("under_baseline" if improvement <= 0 else "ahead_in_training"),
        }
    return models, priors, diagnostics


def advance(db, days, ledger, now, run, submission=None):
    setup(db)
    closed = sorted(
        d
        for d in days
        if "QQQ" in days[d]
        and datetime.combine(date.fromisoformat(d), time(16, 10), ET) <= now
    )
    if not closed:
        return
    history = load(db, "history")
    plans = load(db, "plans")
    settled = load(db, "results")
    # Replay observations and labels are immutable. Past data can train, never prove performance.
    for prev, stamp in itertools.pairwise(closed):
        if stamp in history or stamp in plans or (plans and stamp >= min(plans)):
            continue
        pd, target = map(date.fromisoformat, (prev, stamp))
        if next_day(pd) != target:
            continue
        obs = inputs(
            pd, target, days[prev], ledger, datetime.combine(target, time(9, 30), ET)
        )
        history[stamp] = {}
        for k, o in obs.items():
            r = returns(days[stamp], stamp, o["symbol"])
            if r is not None:
                history[stamp][k] = {"obs": o, "hit": int(r[1] > 0)}
        db.execute(
            "INSERT INTO academy_history VALUES(?,?)", (stamp, encode(history[stamp]))
        )
    for stamp, plan in plans.items():
        if (
            stamp not in closed
            or stamp in settled
            or plan["run"] == run
            or plan["version"] != VERSION
        ):
            continue
        if datetime.fromisoformat(plan["at"]) >= datetime.combine(
            date.fromisoformat(stamp), time(9, 30), ET
        ):
            continue
        result = evaluate(plan, stamp, days[stamp])
        if result:
            result.update(run=run, at=now.isoformat())
            settled[stamp] = result
            db.execute(
                "INSERT INTO academy_results VALUES(?,?)", (stamp, encode(result))
            )
    model, priors, diagnostics = train_panel(history, plans, settled, now)
    db.execute(
        "CREATE TABLE IF NOT EXISTS academy_training(id INTEGER PRIMARY KEY,payload TEXT)"
    )
    db.execute(
        "INSERT OR REPLACE INTO academy_training VALUES(1,?)",
        (encode({"at": now.isoformat(), "models": model, "review": diagnostics}),),
    )
    previous = date.fromisoformat(closed[-1])
    target = next_day(previous)
    if (
        str(target) in plans
        or now >= datetime.combine(target, time(9, 30), ET)
        or target.year > 2028
    ):
        return
    # Wait for the daily source ledger. Do not lock a partial panel before it arrives.
    if ledger.get("last_date") != str(previous):
        return
    obs = inputs(previous, target, days[str(previous)], ledger, now)
    plan = {
        "prior_counts": priors,
        "version": VERSION,
        "at": now.isoformat(),
        "run": run,
        "previous": str(previous),
        "calls": {
            k: guarded_forecast(v, model[k], diagnostics[k]) for k, v in obs.items()
        },
        "models": model,
        "humans": human_panel(submission, target, now),
    }
    db.execute("INSERT INTO academy_plans VALUES(?,?)", (str(target), encode(plan)))


def paired(rows, control):
    # Bartlett HAC(5), paired by session. Never drop missing sessions to get a pass.
    if not rows or any(
        r is None or b is None for r, b in zip(rows, control, strict=True)
    ):
        return None
    diff = [r[1] - b[1] for r, b in zip(rows, control)]
    avg = fmean(diff)
    n = len(diff)
    residual = [x - avg for x in diff]
    variance = sum(x * x for x in residual) + 2 * sum(
        (1 - lag / 6) * sum(x * y for x, y in zip(residual, residual[lag:]))
        for lag in range(1, 6)
    )
    t = sum(diff) / sqrt(variance) if variance > 1e-18 and n >= 30 else None
    return {
        "days": n,
        "net_bp": avg * 10000,
        "t": t,
        "stress_bp": 10000 * fmean(r[2] - b[2] for r, b in zip(rows, control)),
    }


def enrollment(plans, days):
    # The first submitted panel starts the paired test, never select a favourable window.
    first = next((d for d in sorted(plans) if plans[d]["humans"]), None)
    return next((i for i, d in enumerate(days) if first and d >= first), len(days))


def composite(plans, results, gaps):
    # Equal capital per independent shadow account, including cash. Freeze a single
    # test horizon, not repeated daily opportunities to declare a winner.
    days = sorted(results)
    rows = []
    for d in days:
        books = [results[d]["experts"][k]["r"] for k in KEYS]
        rows.append([fmean(x) for x in zip(*books)] if None not in books else None)
    market = [results[d]["market"] for d in days]
    people = [results[d]["human"] for d in days]
    start = enrollment(plans, days)
    panel = [set(plans[d]["humans"]) for d in days[start : start + 252]]
    threshold = NormalDist().inv_cdf(1 - 0.05 / (2 * (len(KEYS) * len(MODELS) + 1)))
    out = {
        "market": paired(rows, market),
        "human": paired(rows[start:], people[start:]),
        "threshold": threshold,
        "horizon": 252,
        "test": "waiting",
        "stable_panel": bool(panel and panel[0] and all(v == panel[0] for v in panel)),
    }

    def grade(i, controls, stable):
        if len(rows) < i + 252:
            return "waiting"
        region = rows[i : i + 252]
        block = [paired(region, c[i : i + 252]) for c in controls]
        if (
            not stable
            or None in block
            or any(days[i] <= d <= days[i + 251] for d in gaps)
        ):
            return "incomplete"
        if (
            all(
                c["t"] is not None and c["t"] > threshold and c["stress_bp"] > 0
                for c in block
            )
            and fmean(r[1] for r in region) > 0
        ):
            return "independent_review_required"
        return "did_not_pass"

    out["market_test"] = grade(0, [market], True)
    out["test"] = (
        grade(start, [market, people], out["stable_panel"])
        if start < len(days)
        else "no_panel"
    )
    out["chance"] = chance.matched(plans, results, KEYS, chance.TEAM, gaps)
    for key in ("test", "market_test"):
        if (
            out[key] == "independent_review_required"
            and out["chance"]["status"] != "review"
        ):
            out[key] = "unconfirmed"
    return out


def report(db):
    setup(db)
    plans = load(db, "plans")
    if not plans:
        return None
    results = load(db, "results")
    latest = max(plans)
    plan = plans[latest]
    expected = [d for d in plans if d < latest or d in results]
    dates = sorted(results)
    gaps = [d for d in expected if d not in results]
    gaps.extend(
        b
        for a, b in zip(plans, list(plans)[1:])
        if str(next_day(date.fromisoformat(a))) != b
    )
    market = [results[d]["market"] for d in dates]
    humans = [results[d]["human"] for d in dates]
    start = enrollment(plans, dates)
    experts = {}
    review = {}
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='academy_training'"
    ).fetchone():
        trained = db.execute(
            "SELECT payload FROM academy_training WHERE id=1"
        ).fetchone()
        if trained:
            review = json.loads(trained[0])["review"]
    for k in KEYS:
        model = plan["models"][k]
        rows = [results[d]["experts"][k]["r"] for d in dates]
        hits = [
            (plans[d]["calls"][k], results[d]["experts"][k]["hit"])
            for d in dates
            if results[d]["experts"][k]["hit"] is not None
        ]
        trades = sum(
            plans[d]["calls"].get(k, {}).get("action", "CASH") != "CASH"
            and results[d]["experts"][k]["r"] is not None
            for d in dates
        )
        control = [
            results[d]["market"]
            if plans[d]["calls"].get(k, {}).get("action", "CASH") != "CASH"
            else ZERO
            for d in dates
        ]
        experts[k] = {
            "chance": chance.screen(
                rows, control, chance.members(len(KEYS) * len(MODELS)), 252
            )
            if not gaps
            else {"status": "incomplete"},
            "training": review.get(k),
            "reading": library.latest(db, k),
            "n": model["n"] - plan.get("prior_counts", {}).get(k, 0),
            "total_at_lock": model["n"],
            "loss": [x / model["n"] for x in model["loss"]] if model["n"] else [],
            "call": plan["calls"].get(k),
            "trades": trades,
            "predictions": len(hits),
            "brier": fmean((c["p"][c["winner"]] - y) ** 2 for c, y in hits)
            if hits
            else None,
            "returns_bp": [10000 * fmean(x) for x in zip(*rows)]
            if rows and None not in rows
            else None,
            "market": paired(rows, market),
            "human": paired(rows[start:], humans[start:]),
        }
    return {
        "target": latest,
        "at": plan["at"],
        "version": VERSION,
        "trials": len(MODELS) * len(KEYS),
        "experts": experts,
        "days": len(dates),
        "human_days": sum(h is not None for h in humans),
        "human_count": len(plan["humans"]),
        "gaps": len(gaps),
        "composite": composite(plans, results, gaps),
    }


def nightly(db, days, now, run):
    ledger = pulse_run.read(Path("paper/ledger.json"), {})
    submission = pulse_run.read(Path("paper/human-calls.json"), {})
    advance(db, days, ledger, now, run, submission)
