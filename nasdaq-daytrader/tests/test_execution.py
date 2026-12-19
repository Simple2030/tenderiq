from types import SimpleNamespace

import pytest

from daytrader import cloud_db, pulse, validation_desk
from daytrader import execution as ex


def sample(symbol="AMD"):
    return {
        symbol: {
            i: SimpleNamespace(open=101 if i == 45 else 100) for i in range(35, 46)
        }
    }


def test_tiered_minimum_and_venue():
    assert ex.leg(100, 27, True)["commission"] == 0.35
    assert ex.leg(100, 200, True)["commission"] == pytest.approx(0.7)
    assert ex.leg(100, 100, False)["venue"] == pytest.approx(0.3203 + 0.35 * 0.000735)
    assert ex.leg(100, 100, False)["regulatory"] > 0
    assert not ex.hurdle(100, {"lower": 1})["pass"]


def test_cost_reconciliation_and_clock():
    row = {"revision": ex.REVISION, "t": 30}
    bars = sample() | sample("QQQ")
    a = ex.settle("2026-12-18", bars, row, "AMD")
    buy, sell = a["fills"]
    assert buy["at"].endswith("10:05:00-05:00") and sell["at"].endswith(
        "10:15:00-05:00"
    )
    assert buy["side"] == "buy" and sell["side"] == "sell"
    gross, net, stress = a["r"]
    assert gross > net > stress and net == pytest.approx((gross + stress) / 2)
    assert (gross - net) * pulse.CASH == pytest.approx(buy["cost"] + sell["cost"])
    assert a["benchmark"]["r"] == a["r"]
    assert "benchmark" not in ex.settle("2026-12-18", sample(), row, "AMD")
    del bars["AMD"][40]
    assert ex.settle("2026-12-18", bars, row, "AMD") is None


def test_frozen_skill_score():
    db = cloud_db.connect(":memory:")
    skill = cloud_db.active(db)[0]
    day = "2026-12-18"
    r = {
        "revision": ex.REVISION,
        "t": 30,
        "status": "pending",
        "asof": "2026-12-17",
        "prior": {"probability": 0.8},
    }
    cloud_db.put(db, day, skill["id"], r)
    assert validation_desk.review(db)[skill["agent"]]["brier"] is None
    cloud_db.put(
        db,
        day,
        skill["id"],
        r | {"status": "done"} | ex.settle(day, sample() | sample("QQQ"), r, "AMD"),
    )
    review = validation_desk.review(db)[skill["agent"]]
    assert review["days"] == 1 and review["mean_excess_bp"] == 0
    assert review["brier"] == pytest.approx(0.04)


def test_reconcile_rejects_revised_fees_or_times():
    r = {"revision": ex.REVISION, "t": 30}
    r.update(ex.settle("2026-12-18", sample(), r, "AMD"))
    assert ex.reconciled("2026-12-18", r)
    assert not ex.reconciled("2026-12-17", r)
    r["fills"][0]["commission"] += 0.35
    assert not ex.reconciled("2026-12-18", r)


def test_cloud_buy_sell_is_stored_once(monkeypatch):
    from datetime import datetime

    from daytrader.feeds import ET

    from daytrader import cloud

    db = cloud_db.connect(":memory:")
    day = "2026-12-18"
    row = {
        "t": 30,
        "status": "pending",
        "revision": ex.REVISION,
        "symbol": "AMD",
        "run": "1",
        "signal": {"rules": ["spread", "lag"]},
    }
    cloud_db.put(db, day, "entry-v1", row)
    tape = {day: sample() | sample("QQQ")}
    monkeypatch.setenv("GITHUB_RUN_ID", "2")
    cloud.settle(db, tape, datetime(2026, 12, 18, 10, 15, tzinfo=ET))
    assert cloud_db.logs(db, "entry-v1")[day][0] == row
    cloud.settle(db, tape, datetime(2026, 12, 18, 10, 16, tzinfo=ET))
    result = cloud_db.logs(db, "entry-v1")[day][0]
    assert result["signal"] == row["signal"] and ex.reconciled(day, result)
    assert result["settlement_run"] == "2"
    cloud.settle(db, {}, datetime(2026, 12, 18, 10, 30, tzinfo=ET))
    assert cloud_db.logs(db, "entry-v1")[day][0] == result
