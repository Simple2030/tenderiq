import json
from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest

from daytrader import breadth, forward, lab
from daytrader.feeds import ET
from daytrader.models import Bar
from research.adhoc import noise, swing
from research.codex.replay import regression


def feature(day, opening=100.0, closing=100.0):
    return lab.F(
        day,
        opening,
        max(opening, closing),
        min(opening, closing),
        closing,
        100.0,
        opening / 100 - 1,
        0.01,
        0.0,
        0.5,
        True,
        15.0,
    )


def test_no_gap_on_new_entry_and_cost_on_exit():
    b = feature(date(2026, 6, 1), 110.0, 121.0)
    costs = lab.CostConfig()
    assert lab.hold_day(b, 1.0, 0.0, costs, 0).ret == pytest.approx(0.10)
    assert lab.hold_day(b, 1.0, 1.0, costs, 1).ret == pytest.approx(0.21)
    sell = lab.hold_day(b, 0.0, 1.0, costs, 1)
    assert sell.ret < 0.10 and sell.orders == 1 and sell.end_weight == 0
    assert lab.hold_day(b, 0.0, 1.0, costs, 2).ret == pytest.approx(2 * sell.ret - 0.10)


def test_later_close_cannot_change_open_order():
    b = feature(date(2026, 6, 1))
    prev = replace(b, d=b.d - timedelta(days=3), prev_c=90.0)

    def run(c):
        return lab.sim_trend_hold(
            {"QQQ": [prev, replace(b, c=c)]}, {"ma": 2, "buffer": 0.0}, lab.CostConfig()
        )[0]

    assert run(90.0).side == run(120.0).side == 1


def test_overnight_cannot_read_closing_regime():
    b = feature(date(2026, 6, 1))
    c = replace(b, d=b.d + timedelta(days=1), qqq_trend=False, vix=30.0)
    for regime in ("calm", "uptrend"):
        p = {"universe": "QQQ", "regime": regime}
        assert lab.sim_overnight({"QQQ": [b, c]}, p, lab.CostConfig())
        assert not lab.sim_overnight(
            {"QQQ": [c, replace(b, d=c.d + timedelta(days=1))]}, p, lab.CostConfig()
        )


def test_gap_is_quarantined():
    for name in ("GAPGO", "GAPFADE"):
        assert lab.verdict({"t": 10}, {"sharpe": 2}, 2, name) == "RETIRED"


def opening(d, v):
    return [
        [
            Bar(s, datetime(d.year, d.month, d.day, 9, m, tzinfo=ET), 10, 10, 10, 10, v)
            for s in breadth.STOCKS
        ]
        for m in range(30, 60, 5)
    ]


def seed(d):
    return [
        breadth.decide(d - timedelta(days=i), opening(d - timedelta(days=i), 1), [])
        for i in range(20, 0, -1)
    ]


def test_volume_asof_missing_and_idempotent():
    d = date(2026, 12, 17)
    hist = seed(d)
    bs = opening(d, 2)
    assert breadth.observation(d, bs[:-1]) is None
    assert breadth.observation(d, bs + bs[:1]) is None
    assert breadth.decide(d, bs, hist[:19])["interpretation"] == "insufficient_data"
    row = breadth.decide(d, bs, hist)
    assert row["fact"]["count"] == 9 and row["interpretation"] == "long"
    assert breadth.settle(row, bs, 110) is None
    bs.append(
        [Bar("QQQ", datetime(2026, 12, 17, 10, 5, tzinfo=ET), 100, 110, 90, 100, 1)]
    )
    assert breadth.decide(d, bs, hist + [row]) == row
    book = {
        "observations": [dict(r, returns=None) for r in hist],
        "history": [],
        "trades": 0,
        "equity": 100000.0,
    }
    breadth.update(book, d, bs, 110.0)
    breadth.update(book, d, bs, 120.0)
    assert book["trades"] == 1 and book["verdict"] == "SHADOW"
    g, n, x = book["observations"][-1]["returns"]
    assert g > n > x and x == pytest.approx(2 * n - g)


def test_daily_uses_old_registry_and_isolates_shadow(monkeypatch, tmp_path):
    day = date(2026, 12, 17)
    bars = [
        lab.D(day - timedelta(days=i), 100, 110, 99, 110, 100)
        for i in range(25, -1, -1)
    ]
    old = {
        "updated": "2026-12-16",
        "families": {"DRIFT": {"current_params": {"stop_atr": 0}, "verdict": "LIVE"}},
    }
    for k, v in {
        "PAPER": tmp_path,
        "LEDGER": tmp_path / "ledger.json",
        "REG": tmp_path / "registry.json",
        "UNIVERSE": ["QQQ"],
        "regime_maps": lambda: ({}, {}),
        "load_daily": lambda *a, **kw: bars,
        "archive_5m": lambda *a: {b.d: opening(b.d, 1) for b in bars},
        "refresh_registry": lambda *a: {"updated": str(day), "families": {}},
    }.items():
        monkeypatch.setattr(forward, k, v)
    monkeypatch.setattr("daytrader.lab_intraday.load_hourly", lambda *args, **kw: {})
    forward.REG.write_text(json.dumps(old))
    result = forward.run_daily(collect=lambda *a,**kw:None)
    assert result["portfolio"]["history"][0]["weights"] == {"DRIFT": 1.0}
    assert result["shadow"]["VOLUME9"]["history"] == [[str(day), 0.0]]
    assert forward.run_daily(collect=lambda *a,**kw:None) == result
    assert len(result["discovery"]["days"])==1
    assert result["discovery"]["trials"]==16
    assert "מעבדת מחקר" in (tmp_path/"discovery.md").read_text()
    assert len(result["learning"]["sessions"]) == 1
    assert result["learning"]["account"]["trades"] == 0
    assert len(result["learning"]["models"]) == 24
    assert "ועדת ההשקעות" in (tmp_path/"committee.md").read_text()
    assert "נפח פתיחה" in (tmp_path / "index.html").read_text()


def test_report_math():
    assert regression([-0.01, 0.02, 0.03], [0, 0.06, 0.08])["beta"] == pytest.approx(2)
    bars = [(1, 2, 1, c) for c in [2, 2, 0.5, 0.5, 2]]
    facts = swing.facts({"QQQ": {"d": bars}})
    assert (facts["n"], facts["n_after_two_up"]) == (4, 1)
    days = {
        "a": [("a", 100, 100, 100, 100, 1)] * 2,
        "b": [("a", 100, 110, 100, 110, 1), ("b", 111, 115, 111, 115, 1)],
    }
    g, n, count = noise.run(days, 1, 2, look=1, side_cost=lambda _: 0.001)["b"]
    assert count == 1 and g - n == pytest.approx(0.002)


def test_noise_fills_at_next_open_and_uses_daily_cross():
    from daytrader import noise
    from daytrader.lab_intraday import H

    base = [H(t, 100, 100, 100, 100, 10) for t in noise.SLOTS]
    current = [H(base[0].t, 100, 110, 100, 110, 10)] + [
        H(b.t, 111, 113, 111, 113, 10) for b in base[1:]
    ]
    assert noise.simulate(current[:-1], [base] * 14, 100, 115, 100000) is None
    result = noise.simulate(current, [base] * 14, 100, 115, 100000)
    first = result["orders"][0]
    assert first["entry"] == 111 and first["exit"] == 115
    g, n, x = result["returns"]
    assert g > n > x and 2 * n - g == pytest.approx(x)


def test_refresh_does_not_replace_overnight_selection_twice(monkeypatch, tmp_path):
    registry = tmp_path / "registry.json"
    old = {"current_params": {"regime": "all"}}
    registry.write_text(
        json.dumps({"updated": "2000-01-01", "families": {"OVERNIGHT": old}})
    )
    monkeypatch.setattr(forward, "PAPER", tmp_path)
    monkeypatch.setattr(forward, "REG", registry)
    monkeypatch.setattr(
        forward,
        "run_lab",
        lambda **kw: {"OVERNIGHT": {"current_params": {"regime": "calm"}}},
    )
    for _ in range(2):
        assert forward.refresh_registry(True)["previous_overnight"] == old
