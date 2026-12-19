from datetime import datetime, timedelta

import pytest

from daytrader import cloud, radar
from daytrader import cloud_db as db
from daytrader import cloud_skills as skills
from daytrader.feeds import ET
from daytrader.models import Bar

NOW = datetime(2026, 12, 18, 10, 0, 30, tzinfo=ET)
DAY = "2026-12-18"


def candles(width):
    return {
        s: {
            t: Bar(
                s,
                NOW.replace(hour=9, minute=30, second=0) + timedelta(minutes=t),
                100,
                102,
                99,
                101 if i < 10 else 100,
                100,
            )
            for t in range(0, 350, width)
        }
        for i, s in enumerate(radar.ALL)
    }


def test_learn(tmp_path):
    path = tmp_path / "research.sqlite"
    con = db.connect(path)
    with pytest.raises(ValueError):
        db.register(con, "trend", ("bad",), "seed")
    bars = candles(5)
    days = {str(NOW.date() - timedelta(days=i)): bars for i in range(1, 22)}
    with con:
        db.replay(con, days)
    first = db.snapshot(con)
    assert first["revisions"] and first["active"] <= 12
    assert not con.execute(
        "SELECT * FROM scores JOIN skills ON skill=id WHERE day<=born AND parent IS NOT NULL"
    ).fetchall()
    con.close()
    con = db.connect(path)
    db.replay(con, days)
    assert first == db.snapshot(con)
    calls = cloud.proposals(con, candles(1), 30, DAY)
    assert calls and all(r["asof"] < DAY for r in calls.values())
    assert len(set(map(skills.identity, skills.grammar()))) == 840


def test_future_rejected(monkeypatch):
    con = db.connect(":memory:")
    assert not cloud.record(con, {}, 30, NOW + timedelta(minutes=2), {}, {})
    row = {"status": "pending", "t": 30, "symbol": "AMD", "run": "1"}
    db.put(con, DAY, "a", row)
    with pytest.raises(ValueError):
        db.put(con, DAY, "a", row | {"symbol": "QQQ", "status": "done"})
    with pytest.raises(ValueError):
        db.put(con, DAY, "b", row | {"status": "done"})
    monkeypatch.setenv("GITHUB_RUN_ID", "1")
    tape = {DAY: candles(1)}
    cloud.settle(con, tape, NOW + timedelta(minutes=20))
    assert db.logs(con, "a")[DAY] == [row]
    monkeypatch.setenv("GITHUB_RUN_ID", "2")
    cloud.settle(con, tape, NOW + timedelta(minutes=20))
    assert db.logs(con, "a")[DAY][0]["status"] == "done"


def test_feedback():
    con = db.connect(":memory:")
    for i in range(5):
        row = {"t": 30 + i * 20, "status": "pending"}
        db.put(con, DAY, "a", row)
        db.put(con, DAY, "a", row | {"status": "done", "r": [0, -0.001, -0.002]})
    assert not db.feedback(con, "a", DAY)["pause"]
    assert db.feedback(con, "a", "2026-12-21")["pause"]
    assert not db.feedback(con, "a", "2027-01-10")["pause"]


def test_alert():
    con = db.connect(":memory:")
    dates = []
    for i in range(1, 100):
        day = NOW - timedelta(days=i)
        if day.weekday() > 4:
            continue
        d = str(day.date())
        dates.append(d)
        for t in cloud.entry.schedule(d, 5):
            at = day + timedelta(minutes=t - 30)
            row = {
                "t": t,
                "status": "pending",
                "revision": "public-v1",
                "at": at.isoformat(),
                "asof": "2026-01-01",
                "run": "1",
                "reasons": [],
            }
            db.put(con, d, "a", row)
            db.put(
                con,
                d,
                "a",
                row
                | {
                    "status": "done",
                    "r": [0.003, 0.002, 0.001],
                    "settlement_run": "2",
                    "settled": (at + timedelta(minutes=20)).isoformat(),
                },
            )
        if len(dates) == 63:
            break
    assert not cloud.verify(con, dates[:-1], NOW)
    assert not cloud.verify(con, dates, NOW)  # no matched benchmark
    assert cloud.verify(con, dates, NOW, strict=False)["book"] == "a"
    con.execute("DELETE FROM forward WHERE day=? AND slot=30", (dates[0],))
    assert not cloud.verify(con, dates, NOW, strict=False)


def test_registered_plan_cannot_be_rewritten():
    from daytrader import cloud_daily as daily

    con = db.connect(":memory:")
    con.executescript(daily.SCHEMA)
    bars = candles(5)
    db.replay(con, {"2026-12-17": bars})
    daily.freeze(con, NOW, "1")
    assert not con.execute("SELECT * FROM plans").fetchall()
    close = NOW.replace(hour=17)
    daily.freeze(con, close, "1")
    daily.freeze(con, close, "2")
    assert con.execute("SELECT run FROM plans").fetchone()[0] == "1"
    daily.evaluate(con, {"2026-12-21": bars}, "1")
    assert not con.execute("SELECT * FROM trials").fetchall()
    for run in ["2", "3"]:
        daily.evaluate(con, {"2026-12-21": bars}, run)
    assert con.execute("SELECT count(*) FROM trials").fetchone()[0] == 6
    assert not daily.evidence(con, ["2026-12-21"])


def test_summary_alert_is_strict():
    from daytrader.watchdog import qualified

    proof = {
        "type": "preregistered_paper",
        "days": 63,
        "minimum": 0.01,
        "min_stress": 0.001,
        "trades": 100,
        "book": "x",
    }
    summary = {"verified": True, "trial_days": 63, "evidence": proof}
    assert qualified(summary)
    for bad in [
        {"minimum": 0.00999},
        {"trades": 99},
        {"min_stress": 0},
        {"days": 62},
        {"type": "replay"},
    ]:
        assert not qualified(summary | {"evidence": proof | bad})
    assert not qualified({"verified": True})
    assert not qualified(summary | {"verified": False})


def test_preregistered_evidence():
    from daytrader import cloud_daily as daily

    con = db.connect(":memory:")
    con.executescript(daily.SCHEMA)
    dates = []
    for i in range(1, 100):
        day = NOW - timedelta(days=i)
        if day.weekday() > 4:
            continue
        d = str(day.date())
        dates.append(d)
        p = str((day - timedelta(days=1)).date())
        con.execute(
            "INSERT INTO plans VALUES(?,?,?,?)", (p, p + "T18:00:00-05:00", "1", "{}")
        )
        log = [{"status": "done", "t": t, "r": [0.007, 0.006, 0.004]} for t in [30, 50]]
        rec = {
            "log": log,
            "valid": True,
            "run": "2",
            "net": 0.012,
            "stress": 0.008,
            "trades": 2,
        }
        con.execute("INSERT INTO trials VALUES(?,?,?,?)", (d, "a", p, db.encode(rec)))
        if len(dates) == 63:
            break
    assert not daily.evidence(con, sorted(dates))  # no matched benchmark
    assert daily.evidence(con, sorted(dates), strict=False)["trades"] == 126
    con.execute(
        "UPDATE trials SET record=? WHERE day=?", (db.encode(rec | {"log": []}), d)
    )
    assert not daily.evidence(con, sorted(dates), strict=False)


def test_diverse_search(monkeypatch):
    con = db.connect(":memory:")
    monkeypatch.setattr(skills, "quality", lambda rows: -0.01)
    for turn in range(1, 7):
        db.evolve(con, f"2026-12-{turn:02}", turn)
    counts = dict(con.execute("SELECT agent,count(*) FROM skills GROUP BY agent"))
    assert len(counts) == 6 and set(counts.values()) == {2}
    monkeypatch.setattr(skills, "quality", lambda rows: 0.01)
    db.evolve(con, "2026-12-07", 7)
    assert db.snapshot(con)["revisions"] == 6


def test_close_coverage_and_early_close():
    from daytrader.entry import schedule

    assert schedule("2026-12-17", 5)[-1] == 330
    assert schedule(DAY, 5) == list(range(30, 371, 20))
    assert schedule("2026-12-24", 5)[-1] + 15 < 210
    assert schedule("2027-11-26", 5)[-1] + 15 < 210


def test_closed_window_only_settles(monkeypatch):
    con = db.connect(":memory:")
    monkeypatch.setattr(cloud, "clock", lambda: NOW.replace(hour=15, minute=57))
    monkeypatch.setattr(radar, "download", lambda *_: {})
    monkeypatch.setattr(radar, "pack", lambda *_: {DAY: candles(1)})
    assert cloud.check_window(con, True) == "settlement_only"
    assert db.snapshot(con)["forward"] == 0


@pytest.mark.parametrize(
    ("hour", "minute", "expected"),
    [
        (8, 12, "training"),
        (9, 30, "window"),
        (15, 56, "window"),
        (16, 9, "window"),
        (16, 10, "training"),
        (18, 41, "training"),
    ],
)
def test_real_clock_overrides_delayed_cron(hour, minute, expected):
    when = NOW.replace(hour=hour, minute=minute)
    assert cloud.route("auto", when) == expected
    assert cloud.route("auto", when + timedelta(days=1)) == "training"
    assert cloud.route("audit", when) == "audit"


def test_after_close_recovery(tmp_path, monkeypatch):
    monkeypatch.setattr(cloud, "ROOT", tmp_path)
    monkeypatch.setattr(cloud, "clock", lambda: NOW.replace(hour=18, minute=41))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    monkeypatch.setattr(
        cloud, "nightly", lambda con, now: db.replay(con, {DAY: candles(5)})
    )
    for run in ("101", "102"):
        monkeypatch.setenv("GITHUB_RUN_ID", run)
        cloud.run("auto")
        summary = cloud.pulse_run.read(tmp_path / "summary.json", {})
        assert summary["mode"] == "training"
        assert summary["through"] == DAY
        assert summary["new_scores"] == (6 if run == "101" else 0)
        assert summary["last_closed_session"]["automatic"] == 0
        assert len(summary["last_closed_session"]["missing"]) == 18
        assert not summary["verified"]


def test_automatic_coverage_excludes_manual():
    con = db.connect(":memory:")
    for t, kind in [(30, "auto_window"), (50, "window")]:
        con.execute("INSERT INTO runs VALUES(?,?,?,?)", (str(t), DAY, kind, "{}"))
        db.put(con, DAY, cloud.PRIMARY, {"t": t, "run": str(t), "status": "skip"})
    coverage = cloud.coverage(con, DAY)
    assert coverage["automatic"] == 1 and coverage["observed"] == 2
    assert len(coverage["missing"]) == 16
