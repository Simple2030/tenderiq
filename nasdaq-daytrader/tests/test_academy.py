from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from daytrader import academy as a
from daytrader import cloud_db as db
from daytrader.feeds import ET

FRI = "2026-12-18"
MON = "2026-12-21"
NOW = datetime(2026, 12, 18, 19, tzinfo=ET)


def bars(close=101):
    return {
        s: {
            i: SimpleNamespace(
                open=close if i == 385 else 100,
                high=102,
                low=98,
                close=100 + j * 0.01,
                volume=100 + i,
            )
            for i in range(0, 390, 5)
        }
        for j, s in enumerate(a.radar.ALL)
    }


def ledger(stamp):
    return {
        "last_date": stamp,
        "centres": {
            "RATES": {
                "history": [
                    {
                        "date": FRI,
                        "event": FRI,
                        "available_at": NOW.isoformat(),
                        "source": "test",
                        "data": {
                            "previous_date": "2026-12-17",
                            "change": 1,
                            "value": 2,
                        },
                    }
                ]
            }
        },
    }


def test_plans_outcomes_and_missing_inputs():
    c = db.connect(":memory:")
    days = {FRI: bars()}
    a.advance(
        c,
        days,
        ledger(FRI),
        NOW,
        "1",
        {"authorized": True, "date": MON, "panel": {"H1": "QQQ"}},
    )
    frozen = a.load(c, "plans")[MON]
    assert "RATES" in frozen["calls"] and "CAPEX" not in frozen["calls"]
    assert len(frozen["models"]) == 16 and len(frozen["calls"]) == 9
    assert a.report(c)["human_count"] == 1
    days[MON] = bars()
    a.advance(c, days, ledger(MON), NOW + timedelta(days=3), "2")
    r = a.report(c)
    assert r["days"] == 1 and r["human_days"] == 1
    assert r["experts"]["CAPEX"]["predictions"] == 0
    assert r["experts"]["RATES"]["n"] == 1
    assert r["experts"]["RATES"]["market"] == r["experts"]["RATES"]["human"]
    assert r["experts"]["RATES"]["market"]["net_bp"] < 0
    days[MON] = bars(70)
    a.advance(c, days, ledger(MON), NOW + timedelta(days=3), "3")
    assert a.report(c) == r
    assert a.load(c, "plans")[MON] == frozen


def test_no_future_data_or_late_calls():
    c = db.connect(":memory:")
    days = {FRI: bars(), MON: bars()}
    a.advance(c, days, ledger(FRI), NOW - timedelta(hours=1), "1")
    assert "RATES" not in a.load(c, "plans")[MON]["calls"]
    assert not a.load(c, "results")
    assert not a.human_panel(
        {"authorized": True, "date": MON, "panel": {"H1": "QQQ"}},
        date.fromisoformat(MON),
        NOW + timedelta(days=3),
    )
    assert not a.human_panel(
        {"date": MON, "panel": {"H1": "QQQ"}}, date.fromisoformat(MON), NOW
    )
    a.advance(c, days, ledger(MON), NOW + timedelta(days=3), "2")
    assert a.report(c)["experts"]["trend"]["human"] is None
    assert a.report(c)["experts"]["trend"]["predictions"] == 1


def test_replay_does_not_enter_forward_record():
    c = db.connect(":memory:")
    days = {FRI: bars(), MON: bars()}
    a.advance(c, days, ledger(MON), NOW + timedelta(days=3), "1")
    r = a.report(c)
    assert r["days"] == 0 and r["experts"]["trend"]["n"] == 1
    assert r["experts"]["trend"]["market"] is None
    assert r["trials"] == 64
    assert a.next_day(date(2026, 12, 24)) == date(2026, 12, 28)


def test_dynamic_loss_updates_every_model():
    for m in a.learner().values():
        for i in range(40):
            call = a.forecast({"symbol": "QQQ", "x": [(-1) ** i, 0.2, 0.1]}, m)
            a.learn(m, call, int(i % 2 == 0))
        assert m["loss"][1] < m["loss"][0]
        assert a.forecast({"symbol": "QQQ", "x": [1, 0.2, 0.1]}, m)["winner"] != 0


def test_no_fake_market_edge():
    assert a.paired([[0, 0, 0]] * 50, [[0, 0, 0]] * 50)["t"] is None
    assert a.paired([[0, 0, 0]], [None]) is None
    assert a.returns({}, MON, "QQQ") is None
    assert a.returns({}, MON, "CASH") == [0, 0, 0]
    assert a.returns(bars(), MON, "QQQ")[1] > 0
    assert a.paired([[0.03, 0.02, 0.01]], [[0.02, 0.01, 0.00]])[
        "net_bp"
    ] == pytest.approx(100)


def test_missing_humans_never_pass():
    plans = {str(i): {"humans": {}} for i in range(252)}
    results = {
        d: {
            "human": None,
            "market": a.ZERO,
            "experts": {k: {"r": [0.03, 0.02, 0.01]} for k in a.KEYS},
        }
        for d in plans
    }
    assert a.composite(plans, results, [])["test"] == "no_panel"
    for d, value in plans.items():
        value["humans"] = {"H1": "CASH"}
        results[d]["human"] = a.ZERO
    assert a.composite(plans, results, [])["test"] == "did_not_pass"


def test_research_fails_closed(monkeypatch):
    from daytrader import library

    c = db.connect(":memory:")
    assert set(library.TOPICS) == set(a.KEYS)
    monkeypatch.setattr(library, "sleep", lambda _: None)

    def lookup(topic, now):
        if topic == library.TOPICS["VXN"]:
            raise TimeoutError
        yield "10.1000/test", "study"

    monkeypatch.setattr(library, "candidates", lookup)
    for _ in range(2):
        library.update(c, NOW)
    assert c.execute("select count(*) from reading_checks").fetchone()[0] == 16
    assert len(library.latest(c, "RATES")) == 1
    assert not library.latest(c, "VXN")


def test_delayed_human_enrollment_and_missing_calls():
    plans = {"2026-12-18": {"humans": {}}, "2026-12-21": {"humans": {"A": "CASH"}}}
    results = {
        d: {
            "human": a.ZERO if x["humans"] else None,
            "market": a.ZERO,
            "experts": {k: {"r": a.ZERO} for k in a.KEYS},
        }
        for d, x in plans.items()
    }
    report = a.composite(plans, results, [])
    assert report["market"]["days"] == 2 and report["human"]["days"] == 1
    plans["2026-12-22"] = {"humans": {}}
    results["2026-12-22"] = results["2026-12-18"]
    assert not a.composite(plans, results, [])["stable_panel"]
