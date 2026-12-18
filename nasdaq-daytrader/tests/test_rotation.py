from types import SimpleNamespace

import pytest

from daytrader import radar
from research.codex import rotation as sim


def test_unchanged_positions_are_not_churned():
    a = {"leaders": ["X", "Y", "Z"]}
    slots = {
        s: {t: SimpleNamespace(open=100.0) for t in [60, 120, 180]}
        for s in a["leaders"]
    }
    report = sim.execute(slots, [(60, a), (120, a), (180, {})], "leaders")
    assert report["trades"] == 3 and report["orders"] == 6
    gross, net, double = report["returns"]
    assert gross == 0 and double == pytest.approx(2 * net) and net < 0


@pytest.mark.parametrize(
    ("width", "end", "lag", "lookback"), [(5, 35, 5, 30), (60, 60, 0, 60)]
)
def test_opening_decision_never_sees_execution_bar(width, end, lag, lookback):
    prices = {
        s: {
            i: SimpleNamespace(open=100, close=100 + j)
            for i in range(0, end + 1, width)
        }
        for j, s in enumerate(radar.STOCKS)
    }
    p = sim.choices(prices, end, width, lag, lookback)
    prices[radar.STOCKS[0]][end].close = 500
    assert p == sim.choices(prices, end, width, lag, lookback)
    assert p["leaders"] == radar.STOCKS[-3:]


def test_daily_account_is_fixed_capital():
    d = sim.digest([0.011, -0.01, 0.021])
    assert d["total"] == pytest.approx(2.2) and d["one"] == 2 and d["two"] == 1
