from datetime import datetime, timedelta
from math import sin

import pytest

from daytrader import intel, pulse_run, radar
from daytrader.feeds import ET
from daytrader.models import Bar

NOW = datetime(2026, 12, 18, 11, tzinfo=ET)


def test_numbers_have_currency_and_no_future_periods():
    def block(name, items):
        return {
            "meta": {"symbol": ["ASML"]},
            "quarterly" + name: [
                {
                    "periodType": "3M",
                    "asOfDate": d,
                    "currencyCode": c,
                    "reportedValue": {"raw": v},
                }
                for d, c, v in items
            ],
        }

    body = {
        "timeseries": {
            "result": [
                block(
                    "OperatingRevenue",
                    [
                        ("2025-09-30", "EUR", 100),
                        ("2026-09-30", "EUR", 120),
                        ("2026-12-31", "EUR", 200),
                    ],
                ),
                block("NetIncome", [("2026-09-30", "EUR", 30)]),
                block("TotalDebt", [("2026-09-30", "USD", 500)]),
            ]
        }
    }
    rows = intel.filings("ASML", body, NOW)
    assert (
        len(rows) == 2
        and rows[-1]["growth"] == pytest.approx(20)
        and rows[-1]["NetIncomeMargin"] == 25
    )
    assert "TotalDebt" not in rows[-1]
    with pytest.raises(ValueError):
        intel.filings("NVDA", body, NOW)


def test_closes_exclude_current_session():
    body = {
        "chart": {
            "result": [
                {
                    "meta": {"symbol": "QQQ"},
                    "timestamp": [NOW.timestamp() - 86400, NOW.timestamp()],
                    "indicators": {"adjclose": [{"adjclose": [50, 100]}]},
                }
            ]
        }
    }
    assert intel.daily("QQQ", body, NOW) == {"2026-12-17": 50}


def test_press_times_links_and_duplicates():
    item = "<item><title>Citi raises price target</title><link>https://test.example/release</link><pubDate>Fri, 18 Dec 2026 15:00:00 GMT</pubDate></item>"
    raw = (
        "<rss>"
        + item * 2
        + item.replace("https://", "javascript:")
        + item.replace("15:00", "17:00").replace("release", "later")
        + "</rss>"
    ).encode()
    news = intel.news(raw, NOW)
    assert len(news) == 1 and news[0]["analyst"] and news[0]["firm"] == "Citi"
    with pytest.raises(ValueError):
        intel.news(b"<!DOCTYPE abc>", NOW)
    assert (
        len(
            intel.news(
                b'<feed xmlns="urn:atom"><entry><title>Press</title><updated>2026-12-18T12:00:00Z</updated><link href="https://example.org/p"/></entry></feed>',
                NOW,
            )
        )
        == 1
    )


def test_spread_fit_excludes_last_day():
    dates = [str((NOW - timedelta(days=i)).date()) for i in range(70, 0, -1)]
    stocks = {
        s: {d: 100 + j * 0.11 + sin(j * f) for j, d in enumerate(dates)}
        for s, f in [("QQQ", 0.4), ("AMD", 0.42), ("NVDA", 0.44)]
    }

    def pair():
        return next(x for x in intel.comparisons(stocks, "AMD") if x["s"] == "NVDA")

    first = pair()
    stocks["AMD"][dates[-1]] *= 1.2
    last = pair()
    assert first["n"] == 60 and last["z"] > first["z"]
    for k in ["beta", "partial", "corr", "lag"]:
        assert first[k] == last[k]


def test_event_needs_complete_prices():
    session = {
        "day": "2026-12-18",
        "closes": {"NVDA": [100] * 30 + [110] * 15, "QQQ": [100] * 45},
    }
    row = {"published": "2026-12-18T10:00:30-05:00"}
    assert intel.reaction(row, session, "NVDA") == pytest.approx(10)
    session["closes"]["NVDA"][34] = None
    assert intel.reaction(row, session, "NVDA") is None
    assert (
        intel.reaction({"published": "2026-12-17T10:00:00-05:00"}, session, "NVDA")
        is None
    )


def test_snapshot_matches_radar_cutoff():
    slots = {i: Bar("NVDA", NOW, 100, 101, 99, 100 + i, 10) for i in range(40)}
    bars = intel.tape({"NVDA": slots}, NOW, 30)
    assert bars["end"] == 30 and len(bars["closes"]["NVDA"]) == 30


def test_intake_keeps_last_success_and_first_seen(tmp_path, monkeypatch):
    from daytrader import public_data

    monkeypatch.setattr(public_data, "ROOT", tmp_path / "public")

    item = {
        "title": "Citi upgrade",
        "url": "https://example.org/stock",
        "published": NOW.isoformat(),
        "firm": "Citi",
        "analyst": True,
    }
    monkeypatch.setattr(intel, "request", lambda *_: [item.copy()])
    for s in ["NVDA", "AMD"]:
        intel.update("wire", s, tmp_path)
    path = tmp_path / "wire-NVDA.json"
    before = pulse_run.read(path, {})
    pulse_run.save(path, before | {"attempt": 0})
    intel.update("wire", "NVDA", tmp_path)
    assert pulse_run.read(path, {})["data"] == before["data"]

    def fail(*_):
        raise TimeoutError

    pulse_run.save(path, before | {"attempt": 0})
    monkeypatch.setattr(intel, "request", fail)
    intel.update("wire", "NVDA", tmp_path)
    c = intel.context("NVDA", None, tmp_path)
    assert not c["health"]["Yahoo"]["ok"] and c["events"][0]["seen"] == before["asof"]
    assert len(c["mentions"]) == 1 and set(c["mentions"][0]["basket"]) == {
        "AMD",
        "NVDA",
    }
    with pytest.raises(ValueError):
        intel.context("../x", None, tmp_path)
    assert len(radar.STOCKS) == 30
