from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from daytrader import pulse, radar
from daytrader import pulse_run as run
from daytrader.feeds import ET
from daytrader.models import Bar

OPEN = datetime(2026, 12, 18, 9, 30, tzinfo=ET)
DATE = str(OPEN.date())


def streams(width=1, n=61):
    def candle(s, j, k):
        v = 100 + j * k * 0.0005
        return Bar(
            s, OPEN + timedelta(minutes=j), v, v + 0.03, v - 0.02, v + 0.01, 100 + j * k
        )

    return {
        s: [candle(s, j, k) for j in range(0, n, width)]
        for k, s in enumerate(radar.ALL, 1)
    }


def start():
    state = pulse.new()
    state["last"] = "2026-12-17"
    state["days"] = [[state["last"], 10]]
    return state


def test_panel_closed_only_and_recovers():
    data = streams()
    assert len(set(radar.STOCKS)) == 30 and "QQQ" not in radar.STOCKS
    data["NVDA"][0] = replace(data["NVDA"][0], volume=0)
    data["AMD"].append(data["AMD"][2])
    panel, day = radar.current(data, OPEN + timedelta(minutes=30, seconds=59))
    assert panel["count"] == 28 and panel["ready"]
    assert 30 not in day["QQQ"]
    panel, _ = radar.current(data, OPEN + timedelta(minutes=33))
    assert (
        panel["count"] == 30 and panel["rows"]["QQQ"]["price"] == data["QQQ"][32].close
    )
    for s in radar.STOCKS[:4]:
        del data[s]
    panel, _ = radar.current(data, OPEN + timedelta(minutes=33))
    assert not panel["ready"]


def test_stale_or_missing_benchmark():
    data = streams(n=30)
    panel, _ = radar.current(data, OPEN + timedelta(minutes=31))
    assert (
        panel["end"] == 30
        and panel["stamp"] == (OPEN + timedelta(minutes=30)).timestamp()
    )
    panel, _ = radar.current(data, OPEN + timedelta(minutes=32))
    assert not panel["ready"]
    del data["QQQ"]
    panel, _ = radar.current(data, OPEN + timedelta(minutes=30))
    assert not panel["ready"]


def test_signal_never_uses_next_prices():
    day = radar.pack(streams(5), 5, OPEN + timedelta(hours=2))[DATE]
    f = radar.snapshot(day, 30, 5)
    s = pulse.new()["models"][0]
    call = pulse.forecast(s, f, pulse.ranks(f))
    assert call and call["p"] == 0.5
    sym = call["symbol"]
    day[sym][35] = replace(day[sym][35], open=200)
    assert f == radar.snapshot(day, 30, 5)
    gross, net, stress = pulse.outcome(day, 30, sym, 5)
    assert gross < 0 and stress < net < gross
    assert stress == pytest.approx(2 * net - gross)
    del day[sym][40]
    assert pulse.outcome(day, 30, sym, 5) is None


def test_no_retroactive_registration_or_repeated_fills(tmp_path):
    state = start()
    data = streams()
    now = OPEN + timedelta(minutes=30, seconds=5)
    day = radar.pack(data, 1, now)[DATE]
    log = run.observe(state, day, now, tmp_path)
    assert log and all(row["status"] == "pending" for row in log)
    assert run.observe(state, day, now + timedelta(seconds=35), tmp_path) == log
    end = OPEN + timedelta(minutes=47)
    full = radar.pack(data, 1, end)[DATE]
    done = run.observe(state, full, end, tmp_path)
    assert all(r["status"] == "done" and r["end"] == 30 for r in done)
    assert run.observe(state, {}, end, tmp_path) == done
    assert sum(m["trades"] for m in run.track(tmp_path)) == len(log)
    assert not run.observe(state, full, end, tmp_path / "late")
    state["last"] = DATE
    assert not run.observe(state, day, now, tmp_path / "future")


def test_no_model_learning_from_today_before_close():
    data = streams(5, 200)
    state = pulse.new()
    run.replay(state, data, OPEN + timedelta(hours=4))
    assert state == pulse.new()
    run.replay(state, data, OPEN + timedelta(hours=7))
    assert state["days"] == [[DATE, 10]]
    assert state["models"][0]["history"][0][1] == 10
    before = deepcopy(state)
    run.replay(state, data, OPEN + timedelta(hours=7))
    assert state == before


def test_risk_and_counterfactual_memory():
    m = pulse.new()["models"][0]
    call = {"regime": "wide-up", "take": True, "p": 0.5}
    pulse.settle(m, DATE, [(call, [-0.01, -0.011, -0.012], [0.0, 0.0, 0.0])] * 3)
    assert m["history"][0][1] == 1 and m["pause"] == 5
    assert m["memory"]["wide-up"] == [0, 3]
    assert pulse.review(m, 1)["reasons"]
    pulse.settle(m, "2026-12-21", [(call, None, None)])
    assert m["missing"] == 1
    assert run.blocked(
        {"loss": DATE, "equity": 1.0, "peak": 1.0, "gap": False}, start()
    )


def test_prior_observations_have_independent_veto(tmp_path):
    run.save(tmp_path / "2026-12-17.json", [{"id": 1, "status": "pending"}])
    assert run.forward_risk(tmp_path, "2026-12-17") == {}
    assert run.blocked(run.forward_risk(tmp_path, DATE)[1], start())
    assert run.track(tmp_path, DATE)[0]["missing"] == 1


def test_search_caps_archives_and_counts_family():
    state = pulse.new()
    for n in range(300):
        state["last"] = str(n)
        state["days"].append([str(n), 10])
        pulse.evolve(state)
    assert len({tuple(m["spec"]) for m in state["models"]}) == len(pulse.rules()) == 280
    assert sum(m["active"] for m in state["models"]) == 12
    assert all(m["born"] is not None for m in state["models"][6:])
    assert all(m["p"] == 1 for m in run.report(state)["models"])


def test_feed_errors_do_not_remove_healthy_symbols(monkeypatch):
    def fetch(s, *args):
        if s == "MU":
            raise TimeoutError
        return [s]

    monkeypatch.setattr(radar, "fetch_yahoo", fetch)
    assert radar.download()["MU"] == [] and radar.download()["QQQ"] == ["QQQ"]
