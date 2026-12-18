import itertools
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from daytrader import entry as e
from daytrader import entry_live as live
from daytrader import pulse_run, radar
from daytrader.feeds import ET
from daytrader.models import Bar

OPEN = datetime(2026, 12, 18, 9, 30, tzinfo=ET)
NOW = OPEN + timedelta(minutes=30, seconds=40)


def sample():
    day = {}
    for s in radar.ALL:
        day[s] = {
            i: Bar(
                s,
                OPEN + timedelta(minutes=i),
                100,
                102,
                99,
                101 if s == "NVDA" else 100,
                100,
            )
            for i in range(55)
        }
    model = e.prepare([])
    model.update(last="2026-12-17", sessions=40)
    peer = {"name": "NVDA", "lead": 0.3, "corr": 0.65, "sd": 30, "center": 0}
    model["fit"]["AMD"].update(peer=peer, leader=peer)
    for rule in e.RULES:
        model["est"][rule] = {"n": 20, "count": 25, "lower": 30}
    return day, model


def feeds(root, rows=None):
    for key in ("wire-AMD", "direct-FED"):
        pulse_run.save(
            root / (key + ".json"),
            {
                "asof": NOW.isoformat(),
                "ok": True,
                "data": (rows or []) if key.startswith("wire") else [],
            },
        )


def test_timestamps_and_source_outage(tmp_path):
    event = {
        "published": (NOW - timedelta(minutes=3)).isoformat(),
        "seen": NOW.isoformat(),
        "title": "AMD cuts forecast",
        "url": "https://example.org",
    }
    feeds(
        tmp_path,
        [
            event,
            event | {"seen": (NOW + timedelta(minutes=2)).isoformat()},
            event | {"title": "Google cuts forecast"},
        ],
    )
    n = live.news("AMD", NOW, tmp_path)
    assert n["veto"] and len(n["alerts"]) == 1
    assert live.news("AMD", NOW + timedelta(minutes=26), tmp_path)["missing"] == ["AMD"]
    day, model = sample()
    assert live.decide(day, NOW, 30, model, root=tmp_path)["reasons"] == ["news"]


def test_signal_is_immune_to_future_and_cost_veto(tmp_path):
    day, model = sample()
    feeds(tmp_path)
    x = live.decide(day, NOW, 30, model, root=tmp_path)
    assert x["status"] == "pending" and x["candidate"]["s"] == "AMD"
    day["AMD"][35] = replace(day["AMD"][35], open=150)
    assert live.decide(day, NOW, 30, model, root=tmp_path) == x
    model["est"]["agreement"]["lower"] = 1
    assert live.decide(day, NOW, 30, model, root=tmp_path)["reasons"] == ["cost"]
    model["last"] = "2026-12-18"
    assert live.decide(day, NOW, 30, model, root=tmp_path)["reasons"] == ["history"]


def test_intraday_ledger_never_rewrites_or_backfills(tmp_path):
    day, model = sample()
    feeds(tmp_path)
    root = tmp_path / "log"
    assert live.observe(day, NOW, root, tmp_path, model)[0]["status"] == "pending"
    blocked = live.observe(day, NOW, root, tmp_path, model)
    assert len(blocked) == 1
    end = NOW + timedelta(minutes=16)
    log = live.observe(day, end, root, tmp_path, model)
    assert log[0]["status"] == "done"
    gross, net, double = log[0]["r"]
    assert gross == 0 and double == pytest.approx(2 * net) and net < 0
    assert live.observe(day, end, tmp_path / "later", tmp_path, model) == []


def test_volume_normalization_and_coverage():
    day, model = sample()
    model["fit"]["NVDA"]["vol"]["30"] = 500
    for i, b in day["NVDA"].items():
        day["NVDA"][i] = replace(b, close=102)
    _, sig, _ = e.analyze(e.folded(day), 30, 5, model)
    assert sig["NVDA"]["strength"]["flow"] > 0
    del day["QQQ"][24]
    assert not e.window(e.folded(day), 30, 5)


def test_no_overlap_and_calibration_minimum():
    for width in [5, 60]:
        times = e.schedule("2026-12-18", width)
        assert all(
            t + width + (60 if width == 60 else 10) < u
            for t, u in itertools.pairwise(times)
        )
    history = [{"samples": {"lag": [16.0, 8.0]}}] * 9
    assert e.calibration(history, "lag")["lower"] is None
    assert e.calibration(history * 2, "lag")["lower"] == 12


def test_risk_and_pending_veto():
    assert live.risk([{"status": "done", "r": [0, -0.011, 0]}], {}, {}) == "limit"
    assert live.risk([], {"2026-12-17": [{"status": "pending"}]}, {}) == "unpriced"
    assert (
        live.risk([], {"2026-12-17": [{"status": "done", "r": [0, -0.011, 0]}]}, {})
        == "cooldown"
    )


def test_lag_spread_and_entry_guard_are_independent(tmp_path):
    feeds(tmp_path)
    day, model = sample()
    frame = e.window(e.folded(day), 30, 5)
    s = e.signals(frame, 30, model["fit"])["AMD"]["strength"]
    assert s["spread"] > 0 and s["lag"] > 0 and s["flow"] == 0
    model["fit"]["AMD"]["leader"] = None
    assert "agreement" in live.decide(day, NOW, 30, model, root=tmp_path)["reasons"]
    assert live.decide(day, NOW + timedelta(minutes=2), 30, model, root=tmp_path)[
        "reasons"
    ] == ["late"]


def test_price_shock_after_good_headline_still_vetoes(tmp_path):
    feeds(
        tmp_path,
        [
            {
                "published": (NOW - timedelta(minutes=2)).isoformat(),
                "seen": NOW.isoformat(),
                "title": "AMD raises price target",
                "url": "https://example.org",
            }
        ],
    )
    day, model = sample()
    day["AMD"][29] = replace(day["AMD"][29], close=100.6)
    decision = live.decide(day, NOW, 30, model, root=tmp_path)
    assert "news" in decision["reasons"]
    assert decision["news"]["alerts"][0]["flag"] == "repriced"


def test_realized_costs_and_skipped_prices():
    day, _ = sample()
    bars = e.folded(day)
    assert e.label(bars, 30, 5, "AMD")["r"][1] < 0
    del bars["AMD"][40]
    assert e.label(bars, 30, 5, "AMD") is None


def test_future_sessions_cannot_change_past_decisions():
    day, _ = sample()
    a = e.folded(day)
    history = {f"2026-12-{n:02d}": a for n in range(1, 14)}
    _, first = e.train(history, 5, "2026-12-01")
    _, second = e.train(history | {"2026-12-15": {}}, 5, "2026-12-01")
    assert first == second[:-1]
