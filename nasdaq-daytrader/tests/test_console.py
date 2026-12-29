import json
from datetime import datetime, timedelta

import pytest

from daytrader import astra, console
from daytrader.feeds import ET
from daytrader.models import Bar

START = datetime(2026, 12, 18, 9, 30, tzinfo=ET)


def tape(n=19):
    return {
        s: [
            Bar(
                s,
                START + timedelta(minutes=i * 5),
                100 + i,
                101 + i,
                99 + i,
                100 + i,
                100,
            )
            for i in range(n)
        ]
        for s in console.SYMS
    }


def charts(streams):
    return console.series(console.group(streams)["2026-12-18"], 5)


def test_no_partial_stale_or_missing():
    now = START + timedelta(minutes=6)
    rows = console.series(console.group(tape(), 5, now)["2026-12-18"], 5)
    assert len(rows["QQQ"]) == 1
    assert console.view("2026-12-18", rows, 5, now)["fresh"]
    assert not console.view("2026-12-18", rows, 5, now + timedelta(minutes=1))["fresh"]
    rows["AMD"] = []
    assert not console.view("2026-12-18", rows, 5, now)["fresh"]


def test_breakout_and_next_open_costs():
    a = charts(tape())
    before = console.signal(a, 6)
    assert console.passes(before)
    assert console.signal(charts(tape(5)), 6) is None
    a["QQQ"][6][1] = 119
    assert console.signal(a, 6) == before
    gross, net, double = console.simulate(a)
    assert gross < 0 and double < net < gross
    assert double == pytest.approx(2 * net - gross)
    assert console.audit({"a": a})["stats"][1]["t"] is None


def test_broken_or_duplicate_bars_never_forward_fill():
    streams = tape()
    streams["NVDA"].pop(3)
    streams["QQQ"].append(streams["QQQ"][6])
    c = charts(streams)
    assert len(c["NVDA"]) == 3 and len(c["QQQ"]) == 6
    assert console.simulate(c) is None
    assert console.audit({"x": c})["excluded"] == 1


def test_inbox_exclusive_and_new_days_only(tmp_path):
    values = {
        "proposal": {"RATES": ["gate", "slope_move", "trend"]},
        "hypothesis": "testable",
        "failure": "if wrong",
    }
    day = START.date()
    astra.record(json.dumps(values), day, tmp_path)
    with pytest.raises(ValueError):
        astra.record(json.dumps(values), day + timedelta(days=1), tmp_path)
    values["proposal"]["RATES"][0] = "diff"
    with pytest.raises(FileExistsError):
        astra.record(json.dumps(values), day, tmp_path)
    values["proposal"]["RATES"][0] = "eval"
    with pytest.raises(ValueError):
        astra.record(json.dumps(values), day, tmp_path)
    rows = [
        {
            "date": d,
            "facts": {"RATES": {"values": {"slope_move": 1, "trend": 1}}},
            "market": 0.01,
        }
        for d in ("2026-12-18", "2026-12-21")
    ]
    result = astra.review(rows, tmp_path)[0]
    assert result["calls"] == result["hits"] == 1 and result["positive"] == [1, 1]


def test_cache_does_not_regress(tmp_path):
    cache = tmp_path / "desk.json"
    ledger = {
        "last_date": "2026-12-18",
        "shadow": {"VOLUME9": {}},
        "centres": {"RATES": {}},
    }
    astra.director.initialize(ledger)
    astra.install(json.dumps(ledger).encode(), cache)
    ledger["last_date"] = "2026-12-17"
    with pytest.raises(ValueError):
        astra.install(json.dumps(ledger).encode(), cache)
    assert json.loads(cache.read_text())["last_date"] == "2026-12-18"


def test_snapshot_without_opening_volume():
    fact = {"volume": None, "available_at": "2026-12-24T10:00:00-05:00"}
    ledger = {
        "centres": {},
        "shadow": {"VOLUME9": {"observations": [{"fact": fact}]}},
        "discovery": {"trials": [], "days": []},
        "last_date": "2026-12-24",
    }
    assert console.snapshot({}, ledger)["sources"][0][1] == "אין מספיק נתונים"
