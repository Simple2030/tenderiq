"""Prefix invariance: what a signal knew at time t must not change when later data exists."""
from dataclasses import replace
from datetime import date, datetime, timedelta

from daytrader import radar
from daytrader.feeds import ET
from daytrader.lab import D, features
from daytrader.models import Bar

KNOWN_AT_OPEN = ("d", "o", "prev_c", "gap", "atr_pct", "ret1", "ibs", "qqq_trend", "vix")


def daily(n=60):
    out, day = [], date(2026, 1, 5)
    for i in range(n):
        c = 100 + 3 * ((i * 7) % 11) / 11 + i * 0.1
        out.append(D(day, c - 0.4, c + 1.2, c - 1.1, c, 1e6 + i))
        day += timedelta(days=1)
    return out


def test_daily_features_ignore_the_same_day_outcome_and_everything_after():
    bars = daily()
    qqq = {b.d: i % 3 > 0 for i, b in enumerate(bars)}
    vix = {b.d: 15 + i % 9 for i, b in enumerate(bars)}
    full = features(bars, qqq, vix)
    for k in (16, 30, 59):
        changed = [replace(b, h=b.h * 2, l=b.l / 2, c=b.c * 1.5, v=1) if i >= k else b for i, b in enumerate(bars)]
        later = {b.d: v for b, v in zip(bars[:k], (qqq[b.d] for b in bars))}
        f = features(changed, {**{b.d: not qqq[b.d] for b in bars[k:]}, **later},
                     {**{b.d: 99.0 for b in bars[k:]}, **{b.d: vix[b.d] for b in bars[:k]}})[k - 16]
        assert [getattr(f, a) for a in KNOWN_AT_OPEN] == [getattr(full[k - 16], a) for a in KNOWN_AT_OPEN]
        assert features(bars[: k + 1], qqq, vix)[-1] == full[k - 16]


def test_intraday_panel_does_not_see_bars_after_the_decision():
    start = datetime(2026, 12, 18, 9, 30, tzinfo=ET)

    def stream(k, n, bump=0.0):
        rows = []
        for j in range(n):
            v = 100 + j * k * 0.0005 + (bump if j > 33 else 0)
            rows.append(Bar("", start + timedelta(minutes=j), v, v + 0.03, v - 0.02, v + 0.01, 100 + j * k))
        return rows

    now = start + timedelta(minutes=33)
    short = {s: [replace(b, symbol=s) for b in stream(k, 34)] for k, s in enumerate(radar.ALL, 1)}
    long = {s: [replace(b, symbol=s) for b in stream(k, 90, bump=25.0)] for k, s in enumerate(radar.ALL, 1)}
    a, _ = radar.current(short, now)
    b, _ = radar.current(long, now)
    assert a["ready"] and a == b
    # The check has teeth: once the later bars are in the past, the panel does change.
    c, _ = radar.current(long, start + timedelta(minutes=60))
    assert c["rows"]["QQQ"]["price"] != a["rows"]["QQQ"]["price"]
