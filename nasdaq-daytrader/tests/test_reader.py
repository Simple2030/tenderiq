from datetime import date, datetime, timedelta

import pytest

from daytrader import reader
from daytrader.feeds import ET

CUTOFF = date(2026, 6, 30)
NOW = datetime(2026, 12, 18, 16, 45, tzinfo=ET)


def make(published, **kw):
    return reader.fact("federalregister.gov/x", published, NOW, "reader-a", CUTOFF, {"direction": -1, "chips": 1}, **kw)


def test_date_only_text_waits_for_the_next_session_open():
    f = make(date(2026, 12, 18))  # a Friday; ingested after the close
    assert f["available_at"] == datetime(2026, 12, 21, 9, 30, tzinfo=ET).isoformat()
    # A holiday is skipped.
    assert reader.next_open(date(2026, 12, 24)) == datetime(2026, 12, 28, 9, 30, tzinfo=ET)


def test_acceptance_time_is_used_and_late_ingestion_wins():
    accepted = datetime(2026, 12, 18, 8, 5, tzinfo=ET)
    assert make(date(2026, 12, 18), accepted_at=accepted)["available_at"] == NOW.isoformat()
    early = reader.available_at(date(2026, 12, 18), accepted - timedelta(hours=1), accepted)
    assert early == accepted
    with pytest.raises(ValueError):
        reader.available_at(date(2026, 12, 18), NOW, datetime(2026, 12, 18, 8, 5))
    with pytest.raises(ValueError):
        reader.available_at(date(2026, 12, 18), NOW.replace(tzinfo=None))


def test_text_from_before_the_model_cutoff_is_never_evidence():
    assert make(date(2025, 4, 9))["evidence"] == "open_book"
    assert make(CUTOFF + timedelta(days=reader.MARGIN_DAYS))["evidence"] == "open_book"
    assert make(CUTOFF + timedelta(days=reader.MARGIN_DAYS + 1))["evidence"] == "forward"
    assert reader.evidence(date(2026, 12, 18), None) == "open_book"
    facts = [make(date(2025, 4, 9)), make(date(2026, 12, 17))]
    assert [f["published"] for f in reader.forward_only(facts)] == ["2026-12-17"]


def test_a_reading_is_numbers_and_labels_only():
    for bad in ({}, {"note": "x" * 81}, {"size": 1e9}, {"flag": True}, {"list": [1]}):
        with pytest.raises(ValueError):
            reader.fact("s", date(2026, 12, 17), NOW, "m", CUTOFF, bad)
    with pytest.raises(ValueError):
        reader.fact("", date(2026, 12, 17), NOW, "m", CUTOFF, {"a": 1})
