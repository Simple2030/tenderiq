"""STOCKY's separate forward gate. A decision is written before either fill exists."""

import re
from datetime import datetime, time, timedelta
from pathlib import Path

from . import entry, execution, flow_lab, intel, public_data, pulse, pulse_run, radar
from .feeds import ET

MODEL = Path("paper/entry.json")
CACHE = Path("state/entry.json")
LOG = Path("state/entry-forward")
BAD = re.compile(
    r"\b(cuts?|miss(?:es|ed)?|downgrad\w*|lawsuit|probe|ban(?:ned)?|halt\w*|recall\w*|restrictions?|fraud|warning|resigns?|investigation)\b",
    re.IGNORECASE,
)
GOOD = re.compile(
    r"\b(beat[s]?|raises?|upgrad\w*|approval|contract|buyback)\b", re.IGNORECASE
)
MATERIAL = re.compile(
    r"\b(earnings|forecast|guidance|merger|acquisition|tariffs?|interest rates?|FOMC)\b",
    re.IGNORECASE,
)
NAMES = dict(
    zip(
        radar.STOCKS,
        [
            "Nvidia",
            "Advanced Micro Devices",
            "Broadcom",
            "Micron",
            "Qualcomm",
            "Intel",
            "Apple",
            "Microsoft",
            "Meta Platforms",
            "Alphabet",
            "Amazon",
            "Netflix",
            "Palantir",
            "Adobe",
            "Palo Alto Networks",
            "CrowdStrike",
            "Fortinet",
            "AppLovin",
            "Tesla",
            "Costco",
            "Starbucks",
            "Booking Holdings",
            "Airbnb",
            "DoorDash",
            "Applied Materials",
            "Lam Research",
            "KLA",
            "Marvell",
            "Arm Holdings",
            "ASML",
        ],
        strict=True,
    )
)


def train_closed(streams, now):
    days = radar.pack(streams, 5, now)
    if now.time() < time(16, 10):
        days.pop(str(now.date()), None)
    if len(days) < 40:
        return
    model, _ = entry.train(days, 5)
    old = pulse_run.read(MODEL, {})
    if model["sessions"] >= 40 and model["last"] > (old.get("last") or ""):
        pulse_run.save(MODEL, model)


def latest():
    return max(
        (pulse_run.read(p, {}) for p in (CACHE, MODEL)),
        key=lambda x: x.get("last") or "",
    )


def news(s, cutoff, root=intel.ROOT):
    alerts = []
    missing = []
    sources = [("wire", s, 25), ("direct", "FED", 45)]
    if s in intel.SOURCES:
        sources.append(("direct", s, 45))
    for kind, key, limit in sources:
        item = pulse_run.read(root / f"{kind}-{key}.json", {})
        stamp = datetime.fromisoformat(item["asof"]) if item.get("asof") else None
        if (
            not item.get("ok")
            or not stamp
            or not timedelta(0) <= cutoff - stamp <= timedelta(minutes=limit)
        ):
            missing.append(key)
            continue
        for row in item["data"]:
            pub = datetime.fromisoformat(row["published"])
            seen = datetime.fromisoformat(row["seen"])
            if not pub <= seen <= cutoff or cutoff - pub > timedelta(minutes=60):
                continue
            title = row["title"]
            if kind == "wire" and not (
                re.search(r"\b" + s + r"\b", title)
                or re.search(r"\b" + re.escape(NAMES[s]) + r"\b", title, re.IGNORECASE)
            ):
                continue
            flag = (
                "risk"
                if key == "FED" or BAD.search(title)
                else "positive"
                if GOOD.search(title)
                else "event"
                if MATERIAL.search(title)
                else None
            )
            if flag:
                alerts.append(
                    {k: row[k] for k in ("title", "url", "seen", "published")}
                    | {"flag": flag}
                )
    return {
        "missing": missing,
        "alerts": alerts,
        "veto": bool(missing or any(r["flag"] != "positive" for r in alerts)),
    }


def risk(log, prior, model):
    peak = equity = 1.0
    for day, rows in sorted(prior.items()):
        if any(r["status"] in ("pending", "missing") for r in rows):
            return "unpriced"
        result = sum(r["r"][1] for r in rows if r["status"] == "done")
        equity += result
        peak = max(peak, equity)
        if (
            result <= -pulse.POLICY["day_loss"]
            and sum(d > day for d in model.get("dates", [])) < pulse.POLICY["cooldown"]
        ):
            return "cooldown"
    if any(r["status"] in ("pending", "missing") for r in log):
        return "unpriced"
    net = sum(r["r"][1] for r in log if r["status"] == "done")
    if equity + net <= peak * (1 - pulse.POLICY["stop_drawdown"]):
        return "drawdown"
    if net <= -pulse.POLICY["day_loss"]:
        return "limit"
    return None


def decide(day, now, t, model, stop=None, root=intel.ROOT):
    result = {
        "at": now.isoformat(),
        "t": t,
        "status": "skip",
        "asof": model.get("last"),
        "reasons": [],
    }
    if not t <= radar.minutes(now) < t + 2 or t not in entry.schedule(
        str(now.date()), 5
    ):
        return result | {"reasons": ["late"]}
    if (
        model.get("version") != entry.VERSION
        or model.get("sessions", 0) < 20
        or not model.get("last")
        or not 1
        <= (now.date() - datetime.fromisoformat(model["last"]).date()).days
        <= 5
    ):
        return result | {"reasons": ["history"]}
    frame, sig, calls = entry.analyze(entry.folded(day), t, 5, model)
    if not frame:
        return result | {"reasons": ["coverage"]}
    result["coverage"] = len(frame) - 1
    result["research"] = {
        r: {"s": c["s"], "estimate": c["estimate"]} for r, c in calls.items()
    }
    c = calls.get("agreement")
    if not c:
        result["reasons"].append("agreement")
        # Explain the closest candidate without promoting it.
        c = max(sig.values(), key=lambda x: sum(v > 0 for v in x["strength"].values()))
    result["candidate"] = c
    c["estimate"] = execution.hurdle(c["price"], model["est"]["agreement"])
    events = news(c["s"], now, root)
    # Measure only prices already closed when the headline is processed.
    for event in events["alerts"]:
        published = datetime.fromisoformat(event["published"]).astimezone(ET)
        start = radar.minutes(published) - 1
        last = radar.minutes(now) - 1
        if published.date() != now.date() or start < 0 or start >= last:
            continue
        a, b = (day.get(s, {}) for s in (c["s"], "QQQ"))
        if all(a.get(k) and b.get(k) for k in range(start, last + 1)):
            event["relative_bp"] = 10000 * (
                a[last].close / a[start].close - b[last].close / b[start].close
            )
            if abs(event["relative_bp"]) >= 50:
                event["flag"] = "repriced"
                events["veto"] = True
    result["news"] = events
    if events["missing"]:
        result["reasons"].append("stale")
    if any(r["flag"] != "positive" for r in events["alerts"]):
        result["reasons"].append("news")
    if not c["estimate"]["pass"]:
        result["reasons"].append("cost")
    if stop:
        result["reasons"].append(stop)
    if not result["reasons"]:
        result["status"] = "pending"
    return result


def public_check(record, day, now):
    record["revision"] = execution.REVISION
    symbol = record.get("candidate", {}).get("s")
    if not symbol:
        return
    halt = public_data.halt_status(symbol, now)
    if halt:
        record["reasons"].append(halt)
        record["status"] = "skip"
    root = public_data.ROOT
    reports = [
        r
        for r in public_data.archive()
        if r["date"] < str(now.date())
        and all(
            r.get(k, {}).get("seen", "9999") <= now.isoformat()
            for k in ("occ", "finra")
        )
    ]
    if len(reports) < 3:
        return
    source = reports[-3]
    analysts = pulse_run.read(root / "analysts.json", {})
    ctx = {s: public_data.features(source, analysts, s) for s in radar.STOCKS}
    frame = entry.window(entry.folded(day), record["t"], 5)
    if not frame:
        return
    choices = flow_lab.candidates(frame, ctx)
    memory = pulse_run.read(root / "shadow.json", {})
    estimates = (
        memory.get("est", {}) if memory.get("through", "9999") < str(now.date()) else {}
    )
    record["shadow"] = {
        "source": source["date"],
        "values": ctx[symbol],
        "picks": choices,
        "pass": [
            k
            for k, s in choices.items()
            if k in estimates
            and execution.hurdle(frame[s]["price"], estimates[k])["pass"]
        ],
    }


def observe(day, now, root=LOG, news_root=intel.ROOT, model=None, public=False):
    date = str(now.date())
    path = root / (date + ".json")
    log = pulse_run.read(path, [])
    minute = radar.minutes(now)
    changed = False
    for row in log:
        if row["status"] != "pending" or minute < row["t"] + 16:
            continue
        result = execution.settle(date, day, row, row["candidate"]["s"])
        if result is not None:
            row.update(status="done", **result, settled=now.isoformat())
            changed = True
        elif minute >= row["t"] + 21:
            row["status"] = "missing"
            changed = True
    for t in entry.schedule(date, 5):
        if not t <= minute < t + 2 or any(r["t"] == t for r in log):
            continue
        model = latest() if model is None else model
        prior = {
            f.stem: pulse_run.read(f, []) for f in root.glob("*.json") if f.stem < date
        }
        record = decide(day, now, t, model, risk(log, prior, model), news_root)
        if record["reasons"] == ["coverage"] and minute == t:
            continue
        if public:
            public_check(record, day, now)
        record["signal"] = execution.signal(record.get("candidate", {}))
        if record["status"] == "pending":
            record["revision"] = execution.REVISION
            record["plan"] = execution.planned(date, t)
        log.append(record)
        changed = True
    if changed:
        pulse_run.save(path, log)
    return log


def panel():
    now = datetime.now(ET)
    log = pulse_run.read(LOG / (str(now.date()) + ".json"), [])
    return {
        "date": str(now.date()),
        "log": log,
        "schedule": entry.schedule(str(now.date()), 5) if now.weekday() < 5 else [],
        "last": latest().get("last"),
    }
