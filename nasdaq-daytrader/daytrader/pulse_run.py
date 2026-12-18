"""After-close replay and pre-registered local observations are deliberately separate."""

import json
from datetime import datetime, time
from pathlib import Path

from . import pulse, radar
from .feeds import ET

BOOK = Path("paper/pulse.json")
LOCAL = Path("state/pulse.json")
JOURNAL = Path("state/observations")


def read(path, fallback):
    return json.loads(path.read_text()) if path.exists() else fallback


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    )
    tmp.replace(path)


def state_now():
    state = read(BOOK, pulse.new())
    if LOCAL.exists():
        local = read(LOCAL, None)
        if (local["last"] or "") > (state["last"] or ""):
            state = local
    return state


def replay(state, streams, now):
    days = radar.pack(streams, 5, now)
    for date in sorted(days):
        if date == str(now.date()) and now.time() < time(16, 10):
            continue
        if state["last"] and date <= state["last"]:
            continue
        day = days[date]
        frames = [radar.snapshot(day, t, 5) for t in pulse.SLOTS]
        pulse.advance(state, date, day, frames)
    return state


def report(state):
    reviews = [pulse.review(m, len(state["days"])) for m in state["models"]]
    return {
        "through": state["last"],
        "days": len(state["days"]),
        "lost": state["lost"],
        "models": reviews,
        "slots": sum(r[1] for r in state["days"]),
        "total": len(pulse.rules()),
        "risk": pulse.WEIGHT,
    }


def daily():
    state = read(BOOK, pulse.new())
    streams = radar.download()
    if not streams["QQQ"] or sum(bool(x) for x in streams.values()) < radar.MINIMUM + 1:
        print(
            "::warning::Insufficient data for research basket. Previous registry retained."
        )
        return
    replay(state, streams, datetime.now(ET))
    save(BOOK, state)
    from .entry_live import train_closed

    train_closed(streams, datetime.now(ET))
    info = report(state)
    print(f"Pulse: {info['days']} sessions, {len(info['models'])} trials. Paper only.")


def forward_risk(root, date):
    """Independent veto from prior observed fills. Never re-fit on replayed outcomes."""
    books = {}
    for path in sorted(root.glob("*.json")):
        if path.stem >= date:
            continue
        daily = {}
        for row in read(path, []):
            if row["status"] == "skip":
                continue
            ident = row["id"]
            book = books.setdefault(
                ident, {"equity": 1.0, "peak": 1.0, "gap": False, "loss": None}
            )
            if row["status"] != "done":
                book["gap"] = True
                continue
            daily[ident] = daily.get(ident, 0) + row["result"][1]
        for ident, net in daily.items():
            book = books[ident]
            book["equity"] += net
            book["peak"] = max(book["peak"], book["equity"])
            if net <= -pulse.POLICY["day_loss"]:
                book["loss"] = path.stem
    return books


def blocked(book, state):
    if not book:
        return False
    loss = book["loss"]
    return (
        book["gap"]
        or book["equity"] <= book["peak"] * (1 - pulse.POLICY["stop_drawdown"])
        or bool(
            loss and sum(d > loss for d, _ in state["days"]) < pulse.POLICY["cooldown"]
        )
    )


def observe(state, day, now, root=JOURNAL):
    """Freeze once during a two-minute grace period, never backfill a forecast."""
    date = str(now.date())
    path = root / (date + ".json")
    log = read(path, [])
    clock = radar.minutes(now)
    changed = False
    for row in log:
        if row["status"] != "pending" or clock < row["end"] + 16:
            continue
        values = pulse.outcome(day, row["end"], row["symbol"], 1)
        if values is not None:
            row.update(status="done", result=values)
            changed = True
        elif clock >= row["end"] + 21:
            row.update(status="missing")
            changed = True
    if (
        state["last"]
        and state["last"] < date
        and state["days"]
        and (now.date() - datetime.fromisoformat(state["days"][-1][0]).date()).days <= 5
        and now.weekday() < 5
        and not any(r["status"] == "missing" for r in log)
    ):
        for t in pulse.SLOTS:
            if not t <= clock < t + 2 or any(r["end"] == t for r in log):
                continue
            frame = radar.snapshot(day, t, 1)
            if not frame["ready"]:
                continue
            rank = pulse.ranks(frame)
            risk = forward_risk(root, date)
            calls = []
            for m in state["models"]:
                if not m["active"] or blocked(risk.get(m["id"]), state):
                    continue
                call = pulse.forecast(m, frame, rank)
                if not call or not call["take"]:
                    continue
                net = sum(
                    r["result"][1]
                    for r in log
                    if r.get("id") == m["id"] and r["status"] == "done"
                )
                if net <= -pulse.POLICY["day_loss"] or any(
                    r.get("id") == m["id"] and r["status"] == "pending" for r in log
                ):
                    continue
                calls.append(
                    call | {"id": m["id"], "spec": m["spec"], "status": "pending"}
                )
            for call in calls or [{"status": "skip"}]:
                log.append(
                    call | {"end": t, "at": now.isoformat(), "trained": state["last"]}
                )
            changed = True
    if changed:
        save(path, log)
    return log


def track(root=JOURNAL, today=None):
    """Aggregate by strategy and date, never sum across independent simulated accounts."""
    today = today or str(datetime.now(ET).date())
    models = {}
    for path in sorted(root.glob("*.json")):
        for r in read(path, []):
            if r["status"] == "skip":
                continue
            item = models.setdefault(
                r["id"],
                {"id": r["id"], "pending": 0, "missing": 0, "dates": {}, "trades": 0},
            )
            if r["status"] != "done":
                item["missing" if path.stem < today else r["status"]] += 1
                continue
            item["trades"] += 1
            old = item["dates"].get(path.stem, [0] * 3)
            item["dates"][path.stem] = [a + b for a, b in zip(old, r["result"])]
    for item in models.values():
        values = list(item.pop("dates").values())
        item["days"] = len(values)
        item["avg"] = [100 * sum(x) / len(x) for x in zip(*values)]
        item["t"] = [pulse.metric(x) for x in zip(*values)]
        item["one"] = sum(x[1] >= 0.01 for x in values)
        item["two"] = sum(x[1] >= 0.02 for x in values)
    return list(models.values())


if __name__ == "__main__":
    daily()
