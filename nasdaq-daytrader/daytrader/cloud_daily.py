"""Commit rules before the next session. Score them separately from live observations."""

import json
import os
from datetime import datetime
from pathlib import Path

from . import chance, cloud, entry, entry_live, pulse_run
from . import cloud_db as store
from . import cloud_skills as skills

ROOT = Path("paper/prism")
SCHEMA = """
CREATE TABLE IF NOT EXISTS plans(day TEXT PRIMARY KEY,at TEXT,run TEXT,policy TEXT);
CREATE TABLE IF NOT EXISTS trials(day TEXT,book TEXT,plan TEXT REFERENCES plans,record TEXT,PRIMARY KEY(day,book));
"""


def freeze(db, now, run):
    stamp = str(now.date())
    latest = store.snapshot(db)["through"]
    if (
        not latest
        or latest > stamp
        or (now.hour < 16 and now.weekday() < 5 and now.hour >= 9)
    ):
        return
    rules = {}
    for row in store.active(db):
        uid = row["id"]
        estimate = skills.estimate(store.records(db, uid, latest + "Z"))
        recent = [
            json.loads(r[0])
            for r in db.execute(
                "SELECT record FROM trials WHERE book=? ORDER BY day DESC LIMIT 5",
                (uid,),
            )
        ]
        pause = (
            sum(r["net"] for r in recent) < 0 and sum(r["trades"] for r in recent) >= 5
        )
        rules[uid] = {
            "spec": json.loads(row["spec"]),
            "estimate": estimate,
            "pause": pause,
        }
    db.execute(
        "INSERT OR IGNORE INTO plans VALUES(?,?,?,?)",
        (
            stamp,
            now.isoformat(),
            run,
            store.encode(
                {"version": skills.VERSION, "through": latest, "rules": rules}
            ),
        ),
    )


def evaluate(db, days, run):
    for stamp, day in sorted(days.items()):
        plan = db.execute(
            "SELECT * FROM plans WHERE day<? ORDER BY day DESC LIMIT 1", (stamp,)
        ).fetchone()
        if (
            not plan
            or plan["run"] == run
            or db.execute("SELECT 1 FROM trials WHERE day=?", (stamp,)).fetchone()
        ):
            continue
        policy = json.loads(plan["policy"])
        if (
            policy["version"] != skills.VERSION
            or policy["through"] >= stamp
            or (
                datetime.fromisoformat(stamp).date()
                - datetime.fromisoformat(policy["through"]).date()
            ).days
            > 5
        ):
            continue
        frames = skills.features(day, stamp)
        for uid, rule in policy["rules"].items():
            net = stress = 0.0
            trades = 0
            valid = len(frames) == len(entry.schedule(stamp, 5))
            log = []
            previous = {
                d: json.loads(payload)["log"]
                for d, payload in db.execute(
                    "SELECT day,record FROM trials WHERE book=? AND day<? ORDER BY day",
                    (uid, stamp),
                )
            }
            model = {"dates": sorted(previous)}
            prior = rule["estimate"]
            for t, frame, ranks in frames:
                if (
                    rule["pause"]
                    or prior["probability"] < 0.5
                    or entry_live.risk(log, previous, model)
                ):
                    break
                s = skills.candidate(rule["spec"], frame, ranks)
                if not s or not entry.hurdle(frame["rows"][s]["price"], prior)["pass"]:
                    continue
                result = entry.label(day, t, 5, s)
                if not result:
                    valid = False
                    break
                r = result["r"]
                benchmark = entry.label(day, t, 5, "QQQ")
                log.append({"status": "done", "t": t, "symbol": s, "r": r,
                            "benchmark": {"r":benchmark["r"]} if benchmark else None})
                net += r[1]
                stress += r[2]
                trades += 1
            record = {
                "log": log,
                "net": net,
                "stress": stress,
                "trades": trades,
                "valid": valid,
                "run": run,
            }
            db.execute(
                "INSERT INTO trials VALUES(?,?,?,?)",
                (stamp, uid, plan["day"], store.encode(record)),
            )


def valid_log(r):
    log = r["log"]
    slots = [item["t"] for item in log]
    return (
        len(log) == r["trades"]
        and slots == sorted(set(slots))
        and all(
            item["status"] == "done" and item["r"][0] >= item["r"][1] >= item["r"][2]
            for item in log
        )
        and sum(item["r"][1] for item in log) == r["net"]
        and sum(item["r"][2] for item in log) == r["stress"]
    )


def evidence(db, dates, *, strict=True):
    if len(set(dates)) < 63 or dates != sorted(set(dates)):
        return
    expected = dates[-63:]
    for (uid,) in db.execute("SELECT DISTINCT book FROM trials ORDER BY book"):
        rows = list(
            db.execute(
                "SELECT t.day,t.record,p.at,p.run FROM trials t JOIN plans p ON t.plan=p.day WHERE t.book=? AND t.day BETWEEN ? AND ? ORDER BY t.day",
                (uid, expected[0], expected[-1]),
            )
        )
        if [r[0] for r in rows] != expected:
            continue
        results = []
        for d, payload, at, run in rows:
            r = json.loads(payload)
            if not (
                run.isdigit()
                and run != r["run"]
                and r["run"].isdigit()
                and at[:10] < d
                and r["valid"]
                and valid_log(r)
                and all(x["t"] in entry.schedule(d, 5) for x in r["log"])
                and r["net"] >= 0.01
                and r["stress"] > 0
            ):
                break
            results.append(r)
        n = sum(r["trades"] for r in results)
        if len(results) == 63 and n >= 100:
            audit = None
            if strict:
                count, windows = db.execute("SELECT count(DISTINCT book), count(DISTINCT day) FROM trials").fetchone()
                audit = chance.compare_book([r["log"] for r in results], count*2, max(1,windows-62))
                if audit["status"] != "review":
                    continue
            return {
                "chance": audit,
                "book": uid,
                "days": 63,
                "through": expected[-1],
                "trades": n,
                "minimum": min(r["net"] for r in results),
                "min_stress": min(r["stress"] for r in results),
                "type": "preregistered_paper",
            }


def daily():
    now = cloud.clock()
    run = os.environ["GITHUB_RUN_ID"]
    ROOT.mkdir(parents=True, exist_ok=True)
    db = store.connect(ROOT / "prism.sqlite")
    db.executescript(SCHEMA)
    try:
        with db:
            if now.hour < 16:
                cloud.check_window(db, True)
            days = cloud.nightly(db, now)
            evaluate(db, days, run)
            freeze(db, now, run)
            count = db.execute("SELECT count(DISTINCT day) FROM trials").fetchone()[0]
            if count >= 63:
                dates = cloud.sessions(now)
                if (
                    dates
                    and (now.date() - datetime.fromisoformat(dates[-1]).date()).days
                    <= 5
                ):
                    result = evidence(db, dates, strict=True)
                    if result:
                        db.execute(
                            "INSERT OR IGNORE INTO alerts VALUES('preregistered',?)",
                            (store.encode(result),),
                        )
            db.execute(
                "INSERT OR IGNORE INTO runs VALUES(?,?,?,?)",
                (run, now.isoformat(), "daily", store.encode(store.snapshot(db))),
            )
            stats = store.snapshot(db)
            alert = db.execute(
                "SELECT evidence FROM alerts WHERE id='preregistered' AND json_extract(evidence,'$.chance.status')='review'"
            ).fetchone()
            stats.update(
                plans=db.execute("SELECT count(*) FROM plans").fetchone()[0],
                trial_days=count,
                updated=now.isoformat(),
                verified=bool(alert),
                evidence=json.loads(alert[0]) if alert else None,
            )
            pulse_run.save(ROOT / "summary.json", stats)
            print("STOCKY", store.encode(stats))
    finally:
        db.close()
