from datetime import date, datetime, timedelta

import pytest

from daytrader import (
    archives,
    entry,
    flow_lab,
    pulse_run,
    radar,
    watchdog,
)
from daytrader import public_data as p
from daytrader.feeds import ET

DAY = date(2026, 12, 17)
NOW = datetime(2026, 12, 17, 11, 0, tzinfo=ET)


def test_customer_activity_and_short_files():
    text = "quantity,underlying,symbol,actype,porc,exchange,actdate\n5,NVDA,NVDA,C,P,AMEX,12/17/2026\n8,NVDA,NVDA,C,C,CBOE,12/17/2026\n100,NVDA,NVDA,M,C,CBOE,12/17/2026"
    assert p.options(text, DAY) == {"NVDA": {"P": 5, "C": 8}}
    with pytest.raises(ValueError):
        p.options(text, DAY - timedelta(days=1))
    fin = "Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market\n20261217|NVDA|50.5|3|100|B,Q\n1"
    assert p.shorts(fin, DAY)["NVDA"]["short"] == 50.5
    with pytest.raises(ValueError):
        p.shorts(fin.replace("50.5", "120"), DAY)


def test_two_complete_sessions_excluded():
    rows = [{"date": str(DAY - timedelta(days=n))} for n in (3, 2, 1, 0)]
    assert p.prior(rows, str(DAY)) == rows[0]
    assert p.prior(rows[1:], str(DAY)) == {}


def test_halt_no_quotes_as_reopen(tmp_path):
    raw = b'<rss xmlns:q="urn:test"><channel><pubDate>Thu, 17 Dec 2026 16:00:00 GMT</pubDate><q:numItems>1</q:numItems><item><q:IssueSymbol>AMD</q:IssueSymbol><q:HaltDate>12/17/2026</q:HaltDate><q:HaltTime>10:55:00.125</q:HaltTime><q:ResumptionDate>12/17/2026</q:ResumptionDate><q:ResumptionQuoteTime>10:59:00</q:ResumptionQuoteTime><q:ResumptionTradeTime>11:01:00</q:ResumptionTradeTime></item></channel></rss>'
    pulse_run.save(tmp_path / "halts.json", p.parse_halts(raw, NOW))
    assert p.halt_status("AMD", NOW, tmp_path) == "halt"
    assert p.halt_status("INTC", NOW, tmp_path) is None
    assert p.halt_status("INTC", NOW + timedelta(minutes=6), tmp_path) == "halt_stale"
    assert not p.parse_halts(raw, NOW + timedelta(minutes=2))["active"]


def test_depth_uses_five_levels_only():
    book = archives.snapshot([1020000, 1, 1010000, 3] * 5)
    assert book["spread"] == 1 and book["bid"] == 15 and book["imbalance"] == 0.5


def test_cross_section_selection_and_partial_data():
    frame = {s: {"relative": i + 1} for i, s in enumerate(radar.STOCKS)}
    inputs = {
        s: {"calls": i, "consensus": i, "short": 30 - i}
        for i, s in enumerate(radar.STOCKS)
    }
    assert flow_lab.candidates(frame, inputs)["together"] == radar.STOCKS[-1]
    assert not flow_lab.candidates(frame, {})


def test_alert_requires_all_sessions_and_real_prior_decisions(tmp_path):
    days = [
        str(DAY - timedelta(days=i))
        for i in range(100)
        if (DAY - timedelta(days=i)).weekday() < 5
    ][:63]
    assert watchdog.validation(days, tmp_path) is None
    for d in days:
        start = datetime.fromisoformat(d).replace(tzinfo=ET, hour=9, minute=30)
        rows = [
            {
                "revision": "public-v1",
                "t": t,
                "at": (start + timedelta(minutes=t)).isoformat(),
                "status": "done",
                "reasons": [],
                "asof": str(start.date() - timedelta(days=1)),
                "r": [0.002, 0.0015, 0.001],
            }
            for t in entry.schedule(d, 5)
        ]
        pulse_run.save(tmp_path / (d + ".json"), rows)
    assert watchdog.validation(days, tmp_path)["days"] == 63
    rows[0]["status"] = "pending"
    pulse_run.save(tmp_path / (days[-1] + ".json"), rows)
    assert watchdog.validation(days, tmp_path) is None
