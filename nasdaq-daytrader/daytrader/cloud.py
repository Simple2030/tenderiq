"""STOCKY paper-only integration tests, persisted separately from the local run."""

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from . import (
    academy,
    chance,
    entry,
    entry_live,
    execution,
    fast,
    friction,
    intel,
    integrity,
    library,
    public_data,
    pulse,
    pulse_run,
    radar,
    research_audit,
    sector_watch,
    validation_desk,
    watchdog,
)
from . import cloud_db as store
from . import cloud_skills as skills
from .feeds import ET

ROOT = Path("state/ci")
PRIMARY = "entry-v1"
SOURCES = (
    OSError,
    ValueError,
    TypeError,
    LookupError,
    AttributeError,
    OverflowError,
    intel.ET.ParseError,
)


def clock():
    return datetime.now(ET)


def sessions(now):
    bars = radar.fetch_yahoo("QQQ", "1h", "6mo")
    reference = radar.fetch_yahoo("SPY", "1d", "6mo")

    def calendar(series):
        return sorted(
            {
                str(b.ts.astimezone(ET).date())
                for b in series
                if b.ts.astimezone(ET).date() < now.date()
            }
        )

    days = calendar(bars)
    return days if days[-63:] == calendar(reference)[-63:] else []


def nightly(db, now):
    data = radar.download()
    days = radar.pack(data, 5, now)
    if (now.hour, now.minute) < (16, 10):
        days.pop(str(now.date()), None)
    days = {
        k: v
        for k, v in days.items()
        if "QQQ" in v and len(v) >= 25 and k not in academy.CLOSED
    }
    if not days:
        raise RuntimeError("No complete training data. No synthetic fallback.")
    store.replay(db, days)
    # Store only derived ratios, not source files.
    for d in sorted(days)[-4:]:
        if db.execute("SELECT 1 FROM context WHERE day=?", (d,)).fetchone():
            continue
        reports = public_data.reports(date.fromisoformat(d))
        if "occ" in reports and "finra" in reports:
            ratios = {s: public_data.features(reports, {}, s) for s in radar.STOCKS}
            db.execute(
                "INSERT INTO context VALUES(?,?)",
                (d, store.encode({"seen": clock().isoformat(), "values": ratios})),
            )
    print("Closed data through", max(days))
    return days


def news_for(tickers):
    with ThreadPoolExecutor(4) as pool:
        tasks = [
            pool.submit(intel.update, "direct", "FED"),
            pool.submit(public_data.poll_halts),
        ]
        for s in sorted(tickers):
            tasks.append(pool.submit(intel.update, "wire", s))
            if s in intel.SOURCES:
                tasks.append(pool.submit(intel.update, "direct", s))
        for task in tasks:
            try:
                task.result()
            except SOURCES:
                continue


def settle(db, tape, now):
    pending = list(
        db.execute(
            "SELECT * FROM forward WHERE json_extract(payload,'$.status')='pending'"
        )
    )
    for item in pending:
        d = item["day"]
        t = item["slot"]
        if d > str(now.date()) or (
            d == str(now.date()) and radar.minutes(now) < t + 16
        ):
            continue
        row = json.loads(item["payload"])
        if row.get("run") == os.environ.get("GITHUB_RUN_ID", "local"):
            continue
        rs = execution.settle(d, tape.get(d, {}), row, row["symbol"])
        if rs is not None:
            row.update(
                status="done",
                **rs,
                settled=now.isoformat(),
                settlement_run=os.getenv("GITHUB_RUN_ID", "local"),
            )
        elif d < str(now.date()) or radar.minutes(now) >= t + 21:
            issue = integrity.interval(
                tape.get(d, {}).get(row["symbol"], {}), t + 5, t + 15, 1
            )
            row.update(
                status="missing", rejection=issue or "unpriced", source="yahoo_1m"
            )
        else:
            continue
        store.put(db, d, item["book"], row)


def proposals(db, day, t, stamp):
    frame = radar.snapshot(entry.folded(day), t, 5)
    if not frame["ready"]:
        return {}
    ranks = pulse.ranks(frame)
    calls = {}
    for skill in store.active(db):
        uid = skill["id"]
        trained = db.execute(
            "SELECT day,estimate FROM calibration WHERE skill=? AND day<? ORDER BY day DESC LIMIT 1",
            (uid, stamp),
        ).fetchone()
        if not trained:
            continue
        proposal = skills.candidate(json.loads(skill["spec"]), frame, ranks)
        estimate = json.loads(trained["estimate"])
        reasons = []
        if (date.fromisoformat(stamp) - date.fromisoformat(trained["day"])).days > 5:
            reasons.append("history")
        if not proposal:
            reasons.append("signal")
        else:
            estimate = execution.hurdle(frame["rows"][proposal]["price"], estimate)
            if not estimate["pass"]:
                reasons.append("cost")
        if estimate["probability"] < 0.5:
            reasons.append("probability")
        calls[uid] = {
            "symbol": proposal,
            "asof": trained["day"],
            "reasons": reasons,
            "prior": estimate,
            "signal": {
                "agent": skill["agent"],
                "spec": json.loads(skill["spec"]),
                "estimate": estimate,
                "ranks": {k: ranks[proposal][k] for k in json.loads(skill["spec"])[:2]}
                if proposal
                else {},
            },
        }
    ctx = db.execute(
        "SELECT day,metrics FROM context WHERE day<? ORDER BY day DESC LIMIT 1 OFFSET 2",
        (stamp,),
    ).fetchone()
    if ctx and (date.fromisoformat(stamp) - date.fromisoformat(ctx["day"])).days <= 10:
        metrics = json.loads(ctx["metrics"])["values"]
        for uid, call in list(calls.items()):
            s = call["symbol"]
            row = metrics.get(s, {})
            votes = [row.get("calls"), row.get("short")]
            reasons = list(call["reasons"])
            if s and (None in votes or votes[0] < 0.5 or votes[1] > 0.5):
                reasons.append("flow")
            calls[uid + "-flow"] = call | {"reasons": reasons, "source": ctx["day"]}
    prior = db.execute(
        "SELECT max(day) FROM sessions WHERE day<?", (stamp,)
    ).fetchone()[0]
    if prior and (date.fromisoformat(stamp) - date.fromisoformat(prior)).days <= 5:
        calls.update(fast.proposals(frame, prior))
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='friction_runs'"
        ).fetchone():
            previous = db.execute(
                "SELECT payload FROM friction_runs WHERE day=? AND version=?",
                (prior, friction.VERSION),
            ).fetchone()
            if previous:
                calls.update(friction.proposals(frame, json.loads(previous[0]), stamp))
    for uid, call in calls.items():
        feedback = store.feedback(db, uid, stamp)
        call["feedback"] = feedback
        if feedback["pause"]:
            call["reasons"].append("forward_loss")
    return calls


def record(db, day, t, now, model, calls):
    stamp = str(now.date())
    if (
        now.weekday() >= 5
        or stamp in academy.CLOSED
        or now.year > 2028
        or not t <= radar.minutes(now) < t + 2
        or t not in entry.schedule(stamp, 5)
    ):
        return 0
    if db.execute(
        "SELECT 1 FROM forward WHERE day=? AND slot=?", (stamp, t)
    ).fetchone():
        return 0
    decision = entry_live.decide(day, now, t, model)
    if "coverage" in decision["reasons"]:
        return 0
    calls[PRIMARY] = {
        "symbol": decision.get("candidate", {}).get("s"),
        "asof": model.get("last"),
        "reasons": decision["reasons"],
        "signal": execution.signal(decision.get("candidate", {})),
    }
    for uid, call in calls.items():
        journals = store.logs(db, uid)
        today = journals.pop(stamp, [])
        stop = entry_live.risk(today, journals, model)
        reasons = call["reasons"]
        if stop:
            reasons.append(stop)
        s = call["symbol"]
        if s and not reasons:
            halt = public_data.halt_status(s, now)
            if halt:
                reasons.append(halt)
            if uid != PRIMARY:
                events = entry_live.news(s, now)
                if events["missing"]:
                    reasons.append("stale")
                elif events["alerts"]:
                    reasons.append("news")
        row = call | {
            "at": now.isoformat(),
            "t": t,
            "status": "skip" if reasons else "pending",
            "run": os.environ.get("GITHUB_RUN_ID", "local"),
            "revision": execution.REVISION,
            "plan": execution.planned(stamp, t) if not reasons else None,
        }
        store.put(db, stamp, uid, row)
    return len(calls)


def check_window(db, scheduled):
    now = clock()
    targets = entry.schedule(str(now.date()), 5)
    if now.weekday() >= 5:
        return "weekend"
    if str(now.date()) in academy.CLOSED or now.year > 2028:
        return "calendar_closed"
    # Bounded wait for closed bars. Late runners never re-create historical signals.
    targets = [v for v in targets if -1 <= v - radar.minutes(now) <= 8]
    if targets and scheduled:
        target = now.replace(hour=9, minute=30, second=8, microsecond=0) + timedelta(
            minutes=targets[0]
        )
        time.sleep(min(488, max(0, (target - now).total_seconds())))
    tape = radar.pack(radar.download("1m", "5d"), 1, clock())
    if not tape:
        raise RuntimeError("No minute bars available")
    now = clock()
    settle(db, tape, now)
    stamp = str(now.date())
    if not targets or not targets[0] <= radar.minutes(now) < targets[0] + 2:
        return "settlement_only"
    day = tape.get(stamp, {})
    t = targets[0]
    if (
        not entry.window(entry.folded(day), t, 5)
        and scheduled
        and radar.minutes(now) == t
    ):
        time.sleep(22)
        day = radar.pack(radar.download("1m", "1d"), 1, clock()).get(stamp, {})
    calls = proposals(db, day, t, stamp)
    model = pulse_run.read(Path("paper/entry.json"), {})
    if not model:
        raise RuntimeError("Missing paper model")
    primary = entry_live.decide(day, now, t, model)
    tickers = {c["symbol"] for c in calls.values() if c["symbol"] and not c["reasons"]}
    if primary.get("candidate"):
        tickers.add(primary["candidate"]["s"])
    news_for(tickers)
    n = record(db, day, t, clock(), model, calls)
    return f"recorded:{n}" if n else "missed_or_duplicate"


def verify(db, dates, now, *, strict=True):
    if (
        len(set(dates)) < 63
        or len(set(dates)) != len(dates)
        or max(dates) >= str(now.date())
    ):
        return None
    if (now.date() - date.fromisoformat(max(dates))).days > 5:
        return None
    expected = sorted(dates)[-63:]
    books = db.execute(
        "SELECT book FROM forward WHERE day>=? AND day<=? GROUP BY book HAVING count(DISTINCT day)=63 ORDER BY book",
        (expected[0], expected[-1]),
    )
    for row in books:
        uid = row[0]
        logs = store.logs(db, uid)
        with TemporaryDirectory() as folder:
            for day in expected:
                items = logs.get(day, [])
                for r in items:
                    if r["status"] == "done":
                        target = datetime.fromisoformat(day).replace(
                            tzinfo=ET
                        ) + timedelta(minutes=570 + r["t"])
                        settled = datetime.fromisoformat(r["settled"])
                        if (
                            not r.get("run", "").isdigit()
                            or not r.get("settlement_run", "").isdigit()
                            or r["run"] == r["settlement_run"]
                            or settled < target + timedelta(minutes=16)
                        ):
                            return None
                pulse_run.save(Path(folder) / (day + ".json"), items)
            verdict = watchdog.validation(expected, Path(folder))
            if verdict:
                if strict:
                    # Cover all registered books, including failures and repeated windows.
                    count = db.execute(
                        "SELECT count(DISTINCT book) FROM forward"
                    ).fetchone()[0]
                    look = (
                        db.execute(
                            "SELECT count(DISTINCT day) FROM forward WHERE day<=?",
                            (expected[-1],),
                        ).fetchone()[0]
                        - 62
                    )
                    audit = chance.compare_book(
                        [logs[d] for d in expected], max(1, count) * 2, max(1, look)
                    )
                    if audit["status"] != "review":
                        continue
                    verdict["chance"] = audit
                return verdict | {"book": uid}
    return None


def route(mode, now):
    # A runner can arrive hours late. Never use the requested cron time as a price timestamp.
    if mode != "auto":
        return mode
    stamp = str(now.date())
    stop = 220 if stamp in entry.SHORT else 400
    if (
        now.weekday() < 5
        and stamp not in academy.CLOSED
        and 0 <= radar.minutes(now) < stop
    ):
        return "window"
    return "training"


def coverage(db, stamp):
    slots = entry.schedule(stamp, 5)
    rows = list(
        db.execute(
            """SELECT DISTINCT f.slot,r.kind FROM forward f
        LEFT JOIN runs r ON json_extract(f.payload,'$.run')=r.id
        WHERE f.day=? AND f.book=?""",
            (stamp, PRIMARY),
        )
    )
    seen = {r[0] for r in rows}
    automatic = {r[0] for r in rows if r[1] == "auto_window"}
    return {
        "date": stamp,
        "expected": len(slots),
        "observed": len(seen.intersection(slots)),
        "automatic": len(automatic.intersection(slots)),
        "missing": [t for t in slots if t not in seen],
        "automatic_slots": sorted(set(slots) & automatic),
        "full_automatic": bool(slots) and set(slots) <= automatic,
    }


def run(mode):
    ROOT.mkdir(parents=True, exist_ok=True)
    now = clock()
    automatic = mode == "auto" and os.getenv("GITHUB_EVENT_NAME") in (
        "schedule",
        "workflow_run",
    )
    if (
        mode == "window"
        and os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch"
        and os.getenv("GITHUB_ACTOR") == "github-actions[bot]"
    ):
        automatic = True
    mode = route(mode, now)
    db = store.connect(ROOT / "prism.sqlite")
    run_id = os.getenv("GITHUB_RUN_ID", now.isoformat())
    try:
        with db:
            before = store.snapshot(db)
            outcome = "training"
            if mode in ("window", "audit"):
                outcome = check_window(db, True)
            if mode in ("training", "audit"):
                complete = nightly(db, clock())
                if complete:
                    academy.nightly(db, complete, clock(), run_id)
                    if os.getenv("GITHUB_ACTIONS") == "true":
                        pulse_run.save(
                            ROOT / "audit_input.json",
                            research_audit.price_panel(complete),
                        )
                    if mode == "training" and os.getenv("GITHUB_ACTIONS") == "true":
                        library.update(db, clock())
                        db.execute(
                            "CREATE TABLE IF NOT EXISTS sector_snapshots(at TEXT PRIMARY KEY,payload TEXT)"
                        )
                        sector = sector_watch.collect(clock())
                        db.execute(
                            "INSERT OR IGNORE INTO sector_snapshots VALUES(?,?)",
                            (sector["observed"], store.encode(sector)),
                        )
            if mode == "training":
                if db.execute(
                    "SELECT 1 FROM forward WHERE json_extract(payload,'$.status')='pending'"
                ).fetchone():
                    settle(db, radar.pack(radar.download("1m", "5d"), 1, now), now)
                result = (
                    verify(db, sessions(now), now, strict=True)
                    if before["sessions"] >= 63
                    else None
                )
                if result:
                    db.execute(
                        "INSERT OR IGNORE INTO alerts VALUES('milestone',?)",
                        (store.encode(result),),
                    )
            db.execute(
                "INSERT OR IGNORE INTO runs VALUES(?,?,?,?)",
                (
                    run_id,
                    now.isoformat(),
                    ("auto_" if automatic else "") + mode,
                    store.encode(
                        store.snapshot(db)
                        | {
                            "outcome": outcome,
                            "trigger": os.getenv("GITHUB_EVENT_NAME", "local"),
                        }
                    ),
                ),
            )
            stats = store.snapshot(db)
            stats["updated"] = clock().isoformat()
            stats["window_coverage"] = coverage(db, str(now.date()))
            stats["trigger"] = os.getenv("GITHUB_EVENT_NAME", "local")
            stats["new_scores"] = stats["scores"] - before["scores"]
            stats["new_observations"] = stats["forward"] - before["forward"]
            if stats["through"]:
                stats["last_closed_session"] = coverage(db, stats["through"])
            stats["mode"] = mode
            stats["outcome"] = outcome
            stats["last_observation"] = db.execute(
                "SELECT max(json_extract(payload,'$.at')) FROM forward"
            ).fetchone()[0]
            stats["windows_today"] = db.execute(
                "SELECT count(distinct slot) FROM forward WHERE day=?",
                (str(now.date()),),
            ).fetchone()[0]
            stats["pending"] = db.execute(
                "SELECT count(*) FROM forward WHERE json_extract(payload,'$.status')='pending'"
            ).fetchone()[0]
            # Keep the complete history in SQLite and publish a bounded read-only view.
            stats["academy"] = academy.report(db)
            if mode in ("training", "audit") and complete:
                selected = sorted(complete)[-21:]
                replay = fast.replay(complete, selected[0])
                audit = friction.report(complete, selected[0])
                db.execute(
                    "CREATE TABLE IF NOT EXISTS friction_runs(day TEXT,version TEXT,payload TEXT,PRIMARY KEY(day,version))"
                )
                db.execute(
                    "INSERT OR IGNORE INTO friction_runs VALUES(?,?,?)",
                    (selected[-1], friction.VERSION, store.encode(audit)),
                )
                report = {
                    "from": selected[0],
                    "through": selected[-1],
                    "books": {k: fast.month(v) for k, v in replay.items()},
                }
                db.execute(
                    "CREATE TABLE IF NOT EXISTS fast_replay(day TEXT PRIMARY KEY,payload TEXT)"
                )
                db.execute(
                    "INSERT OR IGNORE INTO fast_replay VALUES(?,?)",
                    (selected[-1], store.encode(report)),
                )
            if db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='fast_replay'"
            ).fetchone():
                stats["fast_replay"] = json.loads(
                    db.execute(
                        "SELECT payload FROM fast_replay ORDER BY day DESC LIMIT 1"
                    ).fetchone()[0]
                )
            if db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='friction_runs'"
            ).fetchone():
                saved = db.execute(
                    "SELECT payload FROM friction_runs WHERE version=? ORDER BY day DESC LIMIT 1",
                    (friction.VERSION,),
                ).fetchone()
                if saved:
                    experiment = json.loads(saved[0])
                    experiment.pop("history")
                    stats["friction"] = experiment
            if db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='sector_snapshots'"
            ).fetchone():
                latest = db.execute(
                    "SELECT payload FROM sector_snapshots ORDER BY at DESC LIMIT 1"
                ).fetchone()
                if latest:
                    stats["sector"] = json.loads(latest[0])
            stats["validation"] = validation_desk.review(db)
            stats["journal"] = []
            for book, payload in db.execute(
                """SELECT book,payload FROM forward
                WHERE book=? OR json_extract(payload,'$.status')!='skip'
                ORDER BY day DESC,slot DESC,book LIMIT 100""",
                (PRIMARY,),
            ):
                rec = json.loads(payload)
                stats["journal"].append(
                    {
                        "book": book,
                        **{
                            key: rec.get(key)
                            for key in (
                                "at",
                                "symbol",
                                "status",
                                "benchmark",
                                "signal",
                                "reasons",
                                "plan",
                                "fills",
                                "r",
                                "settled",
                                "rejection",
                                "source",
                                "revision",
                            )
                        },
                    }
                )
            stats["verified"] = bool(
                db.execute(
                    "SELECT 1 FROM alerts WHERE id='milestone' AND json_extract(evidence,'$.chance.status')='review'"
                ).fetchone()
            )
        print(
            store.encode(
                {
                    k: v
                    for k, v in stats.items()
                    if k not in ("journal", "academy", "friction")
                }
            )
        )
        pulse_run.save(ROOT / "summary.json", stats)
        if os.getenv("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                f.write("verified=" + str(stats["verified"]).lower() + "\n")
    finally:
        db.close()


if __name__ == "__main__":
    run(sys.argv[1])
