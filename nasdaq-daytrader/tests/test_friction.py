from datetime import datetime, timedelta
from types import SimpleNamespace
import pytest
from daytrader import friction as f, execution, pulse


def test_gate_and_time_order():
    assert not f.threshold([[2.0]] * 30, 100)["allow"]
    assert not f.threshold([[50.0]] * 11, 100)["allow"]
    assert f.threshold([[50.0]] * 30, 100)["allow"]
    assert not f.threshold([[80.0]] * 50 + [[1.0]] * 30, 100)["allow"]
    day = "2026-12-18"
    assert list(f.proposals({}, dict(dates=[day] * 21, version=f.VERSION), day)) == []


def test_complete_cost_identity():
    r, c = f.legs(100, 101, 30)
    assert (r[0] - r[1]) * pulse.CASH == pytest.approx(sum(c))
    assert r[0] - r[1] == pytest.approx(r[1] - r[2])
    assert c[-1] > 0


def test_ridge_recovers_intercept_and_uses_only_rolling_window():
    assert f.fit([]) is None
    stats = [[2, 0, 8], [0, 1, 0]]
    assert f.fit([stats] * 12) == pytest.approx([4, 0])
    assert f.fit([[[1, 0, 1000], [0, 1, 1]]] + [stats] * 30) == pytest.approx([4, 0])


def test_no_hindsight_fill_or_free_trade():
    x = {
        "r": [0.01, -0.01, -0.03],
        "gate": {"allow": False},
        "components": [0, 1, 2, 3],
    }
    rows = [{"events": [x, x]}]
    assert f.account(rows, True)["trades"] == 0
    assert f.account(rows, False)["trades"] == 1
    assert f.account(rows, False)["totals"][1] == pytest.approx(-0.01)
    tape = {"AMD": {i: SimpleNamespace(open=80) for i in range(35, 46)}}
    row = dict(
        symbol="AMD",
        t=30,
        revision=execution.REVISION,
        signal={"facts": {"price": 110}, "cost_gate": {"allow": True}},
    )
    assert execution.settle("2026-12-18", tape, row, "AMD")["fills"][0]["qty"] == int(
        pulse.CASH * pulse.WEIGHT / 110
    )


def test_sector_no_stale_earnings_and_zero_denominator():
    from daytrader import sector_watch as sw

    prices = {f"2026-12-{i:02}": float(i) for i in range(1, 22)}
    assert "change" not in sw.summarize(dict(list(prices.items())[:20]), [])
    reports = [
        {"day": d, "NetIncome": 2, "OrdinarySharesNumber": 8}
        for d in ("2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30")
    ]
    assert sw.summarize(prices, reports)["pe_proxy"] == 21
    reports[-1]["NetIncome"] = -9
    assert "pe_proxy" not in sw.summarize(prices, reports)
    assert "pe_proxy" not in sw.summarize(
        {"2027-04-01": 30}, reports[:-1] + [dict(reports[-1], NetIncome=2)]
    )


def test_future_cannot_change_earlier_orders():
    from daytrader.models import Bar
    from daytrader import radar
    from daytrader.feeds import ET

    def session(change):
        return {
            s: {
                t: Bar(
                    s,
                    datetime(2026, 11, 1, tzinfo=ET),
                    100,
                    105,
                    98,
                    100 + change * (t % 7) / 10,
                    1000,
                )
                for t in range(0, 390, 5)
            }
            for s in radar.ALL
        }

    dates = [str((datetime(2026, 11, 1) + timedelta(days=i)).date()) for i in range(14)]
    days = dict.fromkeys(dates, session(0.2))
    sample, _ = f.simulate(days, dates[-2])
    days[dates[-1]] = session(-1.0)
    later, _ = f.simulate(days, dates[-2])
    assert sample["ridge-v1"][0]["events"]
    for k in sample:
        assert sample[k][0] == later[k][0]
