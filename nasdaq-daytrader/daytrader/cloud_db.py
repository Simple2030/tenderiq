"""Local SQLite checkpoint in CI. Only bounded, derived research values are retained."""

import json
import sqlite3
from collections import Counter

from . import cloud_skills as skills

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, started TEXT, kind TEXT, summary TEXT);
CREATE TABLE IF NOT EXISTS agents(name TEXT PRIMARY KEY, fields TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS skills(id TEXT PRIMARY KEY, agent TEXT REFERENCES agents, spec TEXT UNIQUE, parent TEXT REFERENCES skills, born TEXT, retired TEXT);
CREATE TABLE IF NOT EXISTS sessions(day TEXT PRIMARY KEY, coverage INTEGER, windows INTEGER);
CREATE TABLE IF NOT EXISTS scores(day TEXT REFERENCES sessions, skill TEXT REFERENCES skills, record TEXT, PRIMARY KEY(day,skill));
CREATE TABLE IF NOT EXISTS calibration(day TEXT,skill TEXT REFERENCES skills, estimate TEXT, PRIMARY KEY(day,skill));
CREATE TABLE IF NOT EXISTS revisions(day TEXT PRIMARY KEY, parent TEXT, child TEXT, retired TEXT, reason TEXT);
CREATE TABLE IF NOT EXISTS forward(day TEXT, slot INTEGER, book TEXT, payload TEXT NOT NULL, PRIMARY KEY(day,slot,book));
CREATE INDEX IF NOT EXISTS by_book ON forward(book,day);
CREATE TABLE IF NOT EXISTS context(day TEXT PRIMARY KEY, metrics TEXT);
CREATE TABLE IF NOT EXISTS alerts(id TEXT PRIMARY KEY, evidence TEXT);
CREATE INDEX IF NOT EXISTS history ON scores(skill,day);
"""


def encode(x):
    return json.dumps(x, separators=(",", ":"), allow_nan=False, sort_keys=True)


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
        raise ValueError("invalid database")
    db.executescript(SCHEMA)
    for name, spec in skills.seeds().items():
        db.execute(
            "INSERT OR IGNORE INTO agents VALUES(?,?)",
            (name, encode(skills.AGENTS[name])),
        )
        register(db, name, spec, "seed")
    db.commit()
    return db


def register(db, agent, spec, born, parent=None):
    if tuple(spec) not in skills.grammar():
        raise ValueError("unknown skill")
    uid = skills.identity(spec)
    db.execute(
        "INSERT OR IGNORE INTO skills VALUES(?,?,?,?,?,NULL)",
        (uid, agent, encode(spec), parent, born),
    )
    return uid


def active(db):
    return list(db.execute("SELECT * FROM skills WHERE retired IS NULL ORDER BY id"))


def records(db, uid, before):
    return [
        json.loads(r[0])
        for r in db.execute(
            "SELECT record FROM scores WHERE skill=? AND day<? ORDER BY day DESC LIMIT 40",
            (uid, before),
        )
    ]


def evolve(db, day, turn):
    rows = active(db)
    used = {r[0] for r in db.execute("SELECT id FROM skills")}
    ranking = []
    for item in rows:
        score = skills.quality(records(db, item["id"], day + "Z"))
        if score is not None:
            ranking.append((score, item["id"], item))
        elif item["parent"] and len(records(db, item["id"], day + "Z")) >= 20:
            ranking.append((-1e6, item["id"], item))
    # Prefer underrepresented domains, then rank by conservative net outcomes.
    # This prevents a low-turnover family from owning every research slot.
    population = Counter(row["agent"] for row in rows)
    attempts = Counter(r[0] for r in db.execute("SELECT agent FROM skills"))

    def order(x):
        family = x[2]["agent"]
        return (population[family], attempts[family], -x[0], x[1])

    for score, uid, parent in sorted(ranking, key=order):
        if score == -1e6:
            continue
        spec = skills.mutate(json.loads(parent["spec"]), used, turn, parent["agent"])
        if spec is None:
            continue
        retired = None
        if len(rows) >= 12:
            choices = [
                x for x in ranking if x[1] != uid and x[2]["parent"] and x[0] <= 0
            ]
            if not choices:
                return
            retired = min(
                choices, key=lambda x: (-population[x[2]["agent"]], x[0], x[1])
            )[1]
            db.execute("UPDATE skills SET retired=? WHERE id=?", (day, retired))
        child = register(db, parent["agent"], spec, day, uid)
        db.execute(
            "INSERT INTO revisions VALUES(?,?,?,?,?)",
            (
                day,
                uid,
                child,
                retired,
                encode(
                    {
                        "score": score,
                        "objective": "balanced_stressed_vs_qqq",
                        "prior_attempts": attempts[parent["agent"]] - 1,
                    }
                ),
            ),
        )
        return


def replay(db, days):
    last = db.execute("SELECT max(day) FROM sessions").fetchone()[0]
    for stamp, day in sorted(days.items()):
        if last and stamp <= last:
            continue
        frames = skills.features(day, stamp)
        if not frames:
            continue
        db.execute("INSERT INTO sessions VALUES(?,?,?)", (stamp, len(day), len(frames)))
        for row in active(db):
            spec = json.loads(row["spec"])
            record = skills.roll(spec, frames, day)
            uid = row["id"]
            # Freeze the prior estimate before appending today's example.
            previous = skills.estimate(records(db, uid, stamp))
            record["brier"] = (previous["probability"] ** 2) * record["n"] + (
                1 - 2 * previous["probability"]
            ) * record["wins"]
            db.execute("INSERT INTO scores VALUES(?,?,?)", (stamp, uid, encode(record)))
        turn = db.execute("SELECT count(*) FROM sessions").fetchone()[0]
        evolve(db, stamp, turn)
        for r in active(db):
            db.execute(
                "INSERT INTO calibration VALUES(?,?,?)",
                (
                    stamp,
                    r["id"],
                    encode(skills.estimate(records(db, r["id"], stamp + "Z"))),
                ),
            )


def snapshot(db):
    last = db.execute("SELECT max(day) FROM sessions").fetchone()[0]
    summary = {"through": last}
    for table in (
        "agents",
        "skills",
        "scores",
        "sessions",
        "revisions",
        "calibration",
        "forward",
        "runs",
        "context",
    ):
        summary[table] = db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    summary["active"] = len(active(db))
    return summary


def logs(db, book):
    result = {}
    for r in db.execute(
        "SELECT day,payload FROM forward WHERE book=? ORDER BY day,slot", (book,)
    ):
        result.setdefault(r[0], []).append(json.loads(r[1]))
    return result


def put(db, day, book, row):
    key = (day, row["t"], book)
    old = db.execute(
        "SELECT payload FROM forward WHERE day=? AND slot=? AND book=?", key
    ).fetchone()
    if old:
        before = json.loads(old[0])
        if row == before:
            return
        if (
            before["status"] != "pending"
            or row["status"] not in ("done", "missing")
            or any(row.get(k) != v for k, v in before.items() if k != "status")
        ):
            raise ValueError("cannot rewrite a forecast")
        db.execute(
            "UPDATE forward SET payload=? WHERE day=? AND slot=? AND book=?",
            (encode(row), *key),
        )
    else:
        if row["status"] not in ("pending", "skip"):
            raise ValueError("no retrospective fills")
        db.execute("INSERT INTO forward VALUES(?,?,?,?)", (*key, encode(row)))


def feedback(db, uid, stamp):
    """Avoid double-counting replay and forward trades. Pause on recent observed losses."""
    rows = db.execute(
        """SELECT payload FROM forward WHERE book=? AND day<? AND
        day>=date(?, '-14 days') AND json_extract(payload,'$.status')='done'
        ORDER BY day DESC,slot DESC LIMIT 20""",
        (uid, stamp, stamp),
    )
    values = [json.loads(row[0])["r"][1] for row in rows]
    return {
        "n": len(values),
        "net": sum(values),
        "pause": len(values) >= 5 and sum(values) < 0,
    }
