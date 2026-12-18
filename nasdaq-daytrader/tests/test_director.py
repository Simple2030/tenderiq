import json
from copy import deepcopy
from datetime import date, datetime, time, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from daytrader import centres, director
from daytrader import research_features as rf
from daytrader.feeds import ET
from daytrader.lab import D

DAY = date(2026, 12, 18)
PREV = DAY - timedelta(days=1)


def bar(day, price=100.0):
    return D(day, 100, max(price, 100), min(price, 100), price, 1000)


def before(day):
    return [bar(day - timedelta(days=i), 100 + i % 3) for i in range(61, 0, -1)]


def feed(d, ledger):
    prev = d - timedelta(days=1)
    ledger["centres"]["RATES"]["history"].append(
        {
            "event": str(prev),
            "date": str(prev),
            "available_at": datetime.combine(prev, time(19), ET).isoformat(),
            "source": "fixture",
            "data": {
                "previous_date": str(prev - timedelta(days=1)),
                "value": 2.2,
                "change": 20,
                "curve": [1.9, 2.2, 2.6],
                "previous_curve": [2, 2, 2.5],
            },
        }
    )


def initial():
    return {
        "centres": {"RATES": {"history": []}},
        "portfolio": {"equity": 100000},
        "shadow": {},
    }


def test_first_generation_budget_and_isolation():
    ledger = initial()
    other = deepcopy(ledger)
    state = director.initialize(ledger)
    assert state["trials"] == 16 and len(state["labs"]) == 8
    for i in range(126):
        d = DAY + timedelta(days=i)
        feed(d, ledger)
        director.advance(ledger, before(d), bar(d, 101 + i % 2), [])
        if i == 20:
            assert state["registry"]["17"]["results"] == []
        if i == 21:
            assert state["registry"]["17"]["results"][0]["p"] == pytest.approx(
                state["registry"]["17"]["results"][0]["base"]
            )
    assert len(state["labs"]["RATES"]["active"]) == 5
    assert state["trials"] == 22
    assert state["labs"]["CAPEX"]["events"] == 0
    assert len(state["registry"]["1"]["checks"]) == 2
    assert state["registry"]["1"]["checks"][0]["stable"] is False
    for t in state["registry"].values():
        assert all(not t["after"] or r["day"] > t["after"] for r in t["results"])
        assert all(r["allocation"] <= 0.1 for r in t["results"])
        assert t["stage"] in {"replicate", "archived", "shadow"}
    assert ledger["portfolio"] == other["portfolio"] and ledger["shadow"] == {}
    assert "learning" not in ledger
    saved = json.loads(json.dumps(ledger, allow_nan=False))
    director.advance(ledger, before(d), bar(d, 90), [])
    assert ledger == saved
    assert "22 נוסחאות" in director.report(state)


def test_label_and_future_release_independence():
    a = initial()
    feed(DAY, a)
    b = deepcopy(a)
    feed(DAY + timedelta(days=1), b)
    director.advance(a, before(DAY), bar(DAY, 90), [])
    director.advance(b, before(DAY), bar(DAY, 110), [])
    x, y = (obj["discovery"]["registry"]["1"] for obj in (a, b))
    assert x["weight"] != y["weight"]
    for k in ("p", "x", "side", "allocation"):
        assert x["results"][0][k] == y["results"][0][k]
    with pytest.raises(ValueError):
        rf.snapshot(a, before(DAY) + [bar(DAY)], DAY, [])


def test_expression_language_is_closed():
    with pytest.raises(ValueError):
        director.value(["eval", "x", "x"], {"x": 1})
    with pytest.raises(KeyError):
        director.value("future_return", {"x": 1})
    with pytest.raises(ValueError):
        director.value(
            ["mean", ["mean", ["mean", ["mean", "x", "x"], "x"], "x"], "x"], {"x": 1}
        )
    state = director.initialize({})
    assert not director.register(state, "RATES", "real_level_move")
    assert state["trials"] == 16


@pytest.mark.parametrize("key", list(rf.FACTORS))
def test_each_domain_creates_and_scores_a_novel_formula(key):
    s = director.initialize({})
    lab = s["labs"][key]
    lab["events"] = director.CADENCE[key]
    for i in lab["active"]:
        s["registry"][i]["n"] = lab["events"]
    s["registry"][lab["active"][1]]["recent"] = [0.01] * lab["events"]
    director.propose(s, key)
    child = s["registry"]["17"]
    assert child["parent"] == lab["active"][1]
    facts = {key: {"values": dict.fromkeys((*rf.FACTORS[key], "trend"), 0.5)}}
    call = director.freeze(s, facts, 0.5, 0.25)["17"]
    director.score(child, call, bar(DAY, 102))
    assert child["n"] == 1 and call["allocation"] == 0.1


@pytest.mark.parametrize("key", ["CAPEX", "EARNINGS"])
def test_matching_quarter_even_when_provider_reorders_blocks(key):
    symbol, field = centres.FIELDS[key]
    other = (
        "quarterlyOperatingIncome" if key == "EARNINGS" else "quarterlyOperatingRevenue"
    )

    def block(name, v):
        return {
            "meta": {"symbol": [symbol]},
            name: [
                {
                    "asOfDate": f"{y}-09-30",
                    "reportedValue": {"raw": amount},
                    "periodType": "3M",
                    "currencyCode": "USD",
                }
                for y, amount in zip((2025, 2026), v)
            ],
        }

    data = json.dumps(
        {
            "timeseries": {
                "result": [
                    block(other, [100, 125]),
                    block(field, [-20, -30] if key == "CAPEX" else [180, 200]),
                ]
            }
        }
    )
    obs = centres.company(key, data, datetime.now(ET))[2]
    x = rf.factors(key, {"data": obs}, [], [], PREV)
    assert x[1] > 0 and x[2] > 0


def test_term_structure_and_policy():
    text = "Date,5 YR,10 YR,30 YR\n12/17/2026,2,2.2,3.1\n12/16/2026,2,2,3"
    c = centres.series("RATES", text, datetime(2026, 12, 18))[2]
    assert rf.factors("RATES", {"data": c}, [], [], PREV) == pytest.approx([1, 1, 3])
    terms = centres.policy_terms("an additional control on semiconductor equipment")
    assert terms["chips"] == 1 and terms["tighten"] == 1
    assert (
        rf.factors(
            "POLICY", {"data": {"terms": terms}, "title_score": -1}, [], [], PREV
        )[2]
        > 0
    )


def test_event_window_and_missing_interval():
    stamp = datetime.combine(PREV, time(14), ET)
    batches = [
        [
            SimpleNamespace(
                ts=stamp + timedelta(minutes=5 * i),
                symbol="QQQ",
                open=100,
                close=101 if i >= 0 else 99,
            )
        ]
        for i in range(-6, 6)
    ]
    obs = {"data": {"published": stamp.isoformat()}}
    post, pre, change = rf.factors("FOMC", obs, [], batches, PREV)
    assert post > 0 > pre and change > 0
    with pytest.raises(ValueError):
        rf.factors("FOMC", obs, [], batches[1:], PREV)


def test_reported_cases_have_release_provenance():
    path = Path(__file__).resolve().parents[1] / "research/codex/events.json"
    rows = json.loads(path.read_text())
    assert len(rows) == 40
    for e in rows:
        assert e["source"].startswith("https://")
        assert (e["reported"] < e["period"]) == (e["key"] == "INDEX")


def test_external_ideas_are_passive_and_future_only(tmp_path):
    state = director.initialize({"last_date": str(PREV)})
    inbox = tmp_path / "ideas.json"
    inbox.write_text(json.dumps({"RATES": ["product", "trend", "slope_move"]}))
    director.accept_proposals(state, inbox)
    inbox.write_text(json.dumps({"RATES": ["product", "slope_move", "trend"]}))
    director.accept_proposals(state, inbox)
    assert state["trials"] == 17 and state["registry"]["17"]["after"] == str(PREV)
    inbox.write_text(json.dumps({"RATES": ["shell", "x", "y"]}))
    with pytest.raises(ValueError):
        director.accept_proposals(state, inbox)
    assert state["trials"] == 17


def test_index_and_volatility_factors():
    event = {
        "notice": {"published": "2026-12-11T20:00:00-05:00", "additions": ["x", "y"]}
    }
    assert rf.factors("INDEX", {"data": event}, [100.0] * 23, [], PREV)[0] == 0.4
    assert rf.factors("VXN", {"data": {"value": 20}}, [100.0] * 23, [], PREV) == [
        1.0,
        0.0,
        0.0,
    ]


def test_invalid_proposal_batch_never_partially_applied(tmp_path):
    path = tmp_path / "ideas.json"
    path.write_text(json.dumps({"VXN": "trend", "RATES": "never_observed"}))
    state = director.initialize({})
    with pytest.raises(KeyError):
        director.accept_proposals(state, path)
    assert state["trials"] == 16
