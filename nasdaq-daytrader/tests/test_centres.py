import json
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from daytrader import centres, desk
from daytrader.feeds import ET
from daytrader.lab import D

NOW = datetime(2026, 12, 18, 18, tzinfo=ET)


def reply(text):
    return SimpleNamespace(content=text.encode(), raise_for_status=lambda: None)


def fundamental(field, ticker, latest):
    periods = [("2025-09-30", 100), ("2026-09-30", latest)]
    return json.dumps(
        {
            "timeseries": {
                "result": [
                    {
                        "meta": {"symbol": [ticker]},
                        field: [
                            {
                                "asOfDate": stamp,
                                "currencyCode": "USD",
                                "periodType": "3M",
                                "reportedValue": {"raw": value},
                            }
                            for stamp, value in periods
                        ],
                    }
                ]
            }
        }
    )


def test_all_seven_sources_and_no_duplicate(monkeypatch):
    table = (
        '<table id="constituents">'
        + "".join(
            f"<tr><td>A{chr(i)}{chr(j)}</td></tr>"
            for i in range(65, 75)
            for j in range(65, 75)
        )
        + "</table>"
    )
    samples = {
        "RATES": "observation_date,DFII10\n2026-12-16,1.10\n2026-12-17,1.20",
        "VXN": "DATE,CLOSE\n12/16/2026,10\n12/17/2026,12",
        "EARNINGS": fundamental("quarterlyOperatingRevenue", "MSFT", 121),
        "CAPEX": fundamental("quarterlyCapitalExpenditure", "AMZN", 130).replace(
            '"raw": ', '"raw": -'
        ),
        "INDEX": table,
        "FOMC": "<rss><channel><item><title>Federal Reserve issues FOMC statement</title><link>f</link><pubDate>Fri, 18 Dec 2026 19:00:00 GMT</pubDate></item></channel></rss>",
        "POLICY": json.dumps(
            {
                "results": [
                    {
                        "title": "Export of semiconductors",
                        "document_number": "a",
                        "publication_date": "2026-12-18",
                        "type": "Rule",
                        "html_url": "doc",
                    }
                ]
            }
        ),
    }
    ledger = {}
    for day in range(2):
        now = NOW + timedelta(days=day)
        urls = {centres.url_for(k, now): k for k in samples}

        def fetch(url, urls=urls, **kwargs):
            return reply(samples[urls[url]])

        for _ in range(2):
            centres.collect(ledger, fetch=fetch, clock=lambda now=now: now)
    assert len(ledger["centres"]) == 7
    for key, a in ledger["centres"].items():
        first, second = a["history"]
        assert first["signal"] == (
            0 if key in centres.FIELDS else centres.AGENTS[key][2]
        )
        assert second["signal"] == 0
        assert first["available_at"] == NOW.isoformat()
        assert first["source"] and first["summary"] and first["interpretation"]
    assert desk.eligible(
        ledger["centres"]["INDEX"], "INDEX", date(2026, 12, 18), date(2026, 12, 21)
    )
    assert not desk.eligible(
        ledger["centres"]["INDEX"], "INDEX", date(2026, 12, 21), date(2026, 12, 22)
    )


def test_bad_source_and_stale_data():
    ledger = {}
    centres.collect(ledger, fetch=lambda *a, **kw: reply("bad"), clock=lambda: NOW)
    assert all(a.get("error") and not a["history"] for a in ledger["centres"].values())
    with pytest.raises(ValueError):
        centres.observe(
            "RATES", "x", "observation_date,DFII10\n2026-01-01,1\n2026-01-02,2", NOW
        )


@pytest.mark.parametrize("key", list(centres.AGENTS))
def test_asof_friction_and_expiry(key):
    side, days = centres.AGENTS[key][2:]
    first = date(2026, 12, 21)
    signal = {"event": str(first), "signal": side, "available_at": NOW.isoformat()}
    agent = {"history": [signal]}
    assert not desk.eligible(agent, key, NOW.date() - timedelta(days=1), NOW.date())
    book = {"trades": 0, "equity": 100000, "history": [], "scenarios": [], "fills": []}
    for i in range(5):
        d = first + timedelta(days=i)
        bar = D(d, 100 + i, 101 + i, 99 + i, 101 + i, 100)
        for _ in range(2):
            desk.settle(
                book,
                key,
                agent,
                first - timedelta(days=3) if i == 0 else d - timedelta(days=1),
                bar,
            )
    assert book["trades"] == 1 and len(book["fills"]) == 2 and "position" not in book
    assert book["fills"][-1]["date"] == str(first + timedelta(days=days - 1))
    assert len(book["history"]) == 5
    assert book["equity"] == pytest.approx(
        100000
        + side * days * book["fills"][0]["shares"]
        - sum(f["cost"] for f in book["fills"])
    )
    assert (
        book["metrics"]["gross"]["total_pct"]
        > book["metrics"]["net"]["total_pct"]
        > book["metrics"]["double"]["total_pct"]
    )


def test_official_release_and_treasury():
    html = """annual reconstitution of the Nasdaq-100 Index effective prior to market open on Monday, December 21, 2026.
    The following three companies will be added to the index: A (Nasdaq: AAA), B (Nasdaq: BBB) and C (Nasdaq: CCC).
    As a result D (Nasdaq: DDD) leaves."""
    assert centres.official_notice(html, "public", NOW)["additions"] == [
        "AAA",
        "BBB",
        "CCC",
    ]
    assert centres.official_notice(html, "public", NOW + timedelta(days=4)) is None
    text = "Date,10 YR\n12/17/2026,2.86\n12/16/2026,2.81\n12/19/2026,10"
    row = centres.observe("RATES", "treasury", text, NOW)
    assert row["data"]["change"] == 5 and not row["meets_rule"]


def test_same_day_manual_capture_does_not_mask_evening_news(monkeypatch):
    monkeypatch.setattr(centres, "AGENTS", {"RATES": centres.AGENTS["RATES"]})
    ledger = {}

    def fetch(url, **kwargs):
        return reply("Date,10 YR\n12/17/2026,2.86\n12/16/2026,2.71")

    centres.collect(ledger, fetch=fetch, clock=lambda: NOW.replace(hour=5))
    centres.collect(ledger, fetch=fetch, clock=lambda: NOW)
    assert [r["signal"] for r in ledger["centres"]["RATES"]["history"]] == [-1, 0]
