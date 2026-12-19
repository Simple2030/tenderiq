from datetime import datetime, date
from types import SimpleNamespace
import json
import pytest
from daytrader import academy, fast, cloud_db, window_watch, entry
from daytrader.feeds import ET


def test_seed_is_prior_only_and_frozen():
    now = datetime(2026, 12, 19, 9, tzinfo=ET)
    models, counts, review = academy.train_panel({}, {}, {}, now)
    assert {k: counts[k] for k in ("CAPEX", "EARNINGS", "FOMC", "INDEX")} == dict(
        CAPEX=11, EARNINGS=17, FOMC=46, INDEX=9
    )
    assert all(models[k]["n"] == v for k, v in counts.items())
    assert academy.train_panel({}, {}, {}, now.replace(day=18))[1]["INDEX"] == 0
    assert review["INDEX"]["state"] == "small_sample"
    con = cloud_db.connect(":memory:")
    academy.setup(con)
    con.execute(
        "INSERT INTO academy_plans VALUES(?,?)", ("2026-12-21", '{"version":"frozen"}')
    )
    academy.advance(con, {"2026-12-18": {"QQQ": {}}}, {}, now, "new")
    assert academy.load(con, "plans") == {"2026-12-21": {"version": "frozen"}}
    assert not academy.load(con, "results")


def test_every_learner_can_abstain():
    for m in academy.learner().values():
        m["n"] = 30
        m["weights"][0][0] = 4
        obs = {"x": [0, 0, 0], "symbol": "QQQ"}
        assert (
            academy.guarded_forecast(obs, m, {"state": "under_baseline"})["action"]
            == "CASH"
        )
        assert (
            academy.guarded_forecast(obs, m, {"state": "ahead_in_training"})["action"]
            == "QQQ"
        )


def test_new_tiers():
    assert [fast.grade(v) for v in (0.0599, 0.06, 0.08, 0.10, 0.15)] == [
        "מתחת ליעד",
        "סביר",
        "הצלחה",
        "מעולה",
        "טירוף",
    ]
    assert (
        fast.month([dict(r=[0.2, 0.17, 0.1], trades=[], unready=1, missing=[])])["tier"]
        == "מדגם חלקי"
    )


def test_independent_fast_books():
    row = dict(
        path=[101, 100, 100.3],
        vwap=-0.2,
        price=100.3,
        burst=1.4,
        relative=0.2,
        fast=0.2,
    )
    frame = {"ready": True, "rows": {"AMD": dict(row, **{"break": 0})}}
    assert fast.pick(frame, fast.BOOKS[0])[1] == "AMD"
    assert fast.pick(frame, fast.BOOKS[1]) is None
    frame["rows"]["AMD"]["break"] = 1
    assert fast.pick(frame, fast.BOOKS[1])[1] == "AMD"
    frame["ready"] = False
    assert fast.pick(frame, fast.BOOKS[0]) is None


@pytest.mark.parametrize("morning,expected", [(True, 8), (False, 10)])
def test_window_monitor_never_invents_coverage(
    monkeypatch, tmp_path, morning, expected
):
    calls = []
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    monkeypatch.setenv("SCHEDULE", "05 9 * * 1-5" if morning else "05 12 * * 1-5")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "out"))
    d = "2026-12-21"
    stamp = datetime.fromisoformat(d).replace(hour=9, tzinfo=ET)
    monkeypatch.setattr(window_watch, "now", lambda: stamp)
    monkeypatch.setattr(window_watch, "wait", lambda t: None)
    slots = entry.schedule(d, 5)

    def fake(*args):
        if args[0] == "workflow":
            calls.append(args)
            return ""
        return json.dumps({"window_coverage": {"date": d, "automatic_slots": slots}})

    monkeypatch.setattr(window_watch, "gh", fake)
    assert window_watch.monitor()
    assert len(calls) == expected
    slots.clear()
    assert not window_watch.monitor()
    calls.clear()
    monkeypatch.setattr(window_watch, "now", lambda: stamp.replace(hour=19))
    assert not window_watch.monitor()
    assert not calls
