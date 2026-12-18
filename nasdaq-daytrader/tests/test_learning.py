import json
import math
from copy import deepcopy
from datetime import date, datetime, timedelta

import pytest

from daytrader import committee, learning, specialists
from daytrader.feeds import ET
from daytrader.lab import D

DAY = date(2026, 12, 18)
PREV = DAY - timedelta(days=1)
TS = datetime(2026, 12, 17, 18, tzinfo=ET).isoformat()


def bar(d, close=100.0):
    return D(d, 100.0, max(100.0, close), min(100.0, close), close, 1.0)


def context():
    return [bar(DAY - timedelta(days=i), 100.0 + i % 3) for i in range(61, 0, -1)]


def fact(data, event="a", time=TS, stamp=str(PREV)):
    return {
        "available_at": time,
        "event": event,
        "source": "fixture",
        "date": stamp,
        "data": data,
    }


def with_rates():
    obs = fact({"change": 12.0, "value": 2.0, "previous_date": "2026-12-16"})
    return {"shadow": {}, "centres": {"RATES": {"history": [obs]}}}


def test_decision_stable_under_future_and_label_mutation():
    a = with_rates()
    b = deepcopy(a)
    b["centres"]["RATES"]["history"].append(fact({}, time="2026-12-18T09:30:00-05:00"))
    learning.advance(a, context(), bar(DAY, 120.0))
    learning.advance(b, context(), bar(DAY, 80.0))
    left = a["learning"]["sessions"][0]
    right = b["learning"]["sessions"][0]
    assert left["decision"] == right["decision"]
    assert left["inputs"] == right["inputs"] and len(left["calls"]) == 3
    for name, c in left["calls"].items():
        assert c["p"] == right["calls"][name]["p"] == 0.5
        assert a["learning"]["models"][name] != b["learning"]["models"][name]
    old = deepcopy(a)
    learning.advance(a, context(), bar(DAY, 90.0))
    assert old == a == json.loads(json.dumps(a))


@pytest.mark.parametrize("key", ["EARNINGS", "CAPEX"])
def test_quarter_comparison_and_revision(key):
    obs = fact(
        {"growth_pct": 5, "prior_usd": 10, "usd": 11},
        "Q1",
        "2026-08-01T16:00:00-04:00",
        "2026-06-30",
    )
    new = fact({"growth_pct": 20, "prior_usd": 10, "usd": 12}, "Q2", stamp="2026-09-30")
    ledger = {"centres": {key: {"history": [obs, new]}}}
    result = specialists.extract(key, ledger, PREV, DAY)
    assert result["x"][1] > 0
    assert specialists.extract(key, ledger, DAY, DAY + timedelta(days=3)) is None
    ledger["centres"][key]["history"] = [new]
    assert specialists.extract(key, ledger, PREV, DAY) is None


@pytest.mark.parametrize(
    "key,data",
    [
        (
            "VXN",
            {"change": 10, "value": 22, "previous": 20, "previous_date": "2026-12-16"},
        ),
        ("FOMC", {"published": "2026-12-17T14:00:00-05:00"}),
        ("POLICY", {"title": "Export controls on semiconductor equipment"}),
        (
            "INDEX",
            {
                "notice": {
                    "published": TS,
                    "effective": str(DAY),
                    "additions": ["A", "B", "C"],
                }
            },
        ),
    ],
)
def test_fresh_events(key, data):
    ledger = {"centres": {key: {"history": [fact(data, str(DAY))]}}}
    f = specialists.extract(key, ledger, PREV, DAY)
    assert len(f["x"]) == 3 and f["source"] == "fixture"
    assert specialists.extract(key, ledger, DAY, DAY + timedelta(days=3)) is None


def test_volume_uses_previous_opening_only():
    f = {
        "date": str(PREV),
        "source": "fixture",
        "available_at": TS,
        "count": 9,
        "volume": dict.fromkeys(range(9), 20),
        "median": dict.fromkeys(range(9), 10),
    }
    ledger = {
        "shadow": {
            "VOLUME9": {"observations": [{"fact": f}, {"fact": {"date": str(DAY)}}]}
        }
    }
    assert specialists.extract("VOLUME9", ledger, PREV, DAY)["x"] == pytest.approx(
        [1, math.log(2), 0], abs=1e-6
    )


def test_pause_drawdown_and_tail_limit():
    account = learning.initialize({})["account"]
    assert committee.budget([100.0] * 60, account)["cap"] == 0
    assert committee.budget([100.0] * 61, account)["cap"] == pytest.approx(0.1875)
    assert committee.budget([100.0] * 60 + [70.0], account)["cap"] <= 0.05
    account["cooldown"] = 2
    assert committee.budget([100.0] * 61, account)["reason"] == "cooldown"
    account["equity"] = 94999.0
    assert committee.budget([100.0] * 61, account)["reason"] == "drawdown"


def test_independent_votes_conflict_and_veto():
    a, b, c = "RATES/linear", "FOMC/bins", "VXN/context"
    calls = {k: {"side": 1} for k in [a, b, c]}
    reviews = {k: {"approved": True} for k in calls}
    history = [{"calls": {a: {"side": 1}, c: {"side": 1}}}]
    risk = {"cap": 0.1, "reason": "ok"}
    assert committee.vote(calls, {}, risk, history)["side"] == 0
    assert (
        committee.vote({a: calls[a], b: calls[b]}, reviews, risk, history)["side"] == 0
    )
    assert committee.vote(calls, reviews, risk, history)["reason"] == "redundant"
    history.append({"calls": {a: {"side": -1}}})
    assert committee.vote(calls, reviews, risk, history)["weight"] == 0.1
    assert (
        committee.vote(calls, reviews, {"cap": 0, "reason": "drawdown"}, history)[
            "side"
        ]
        == 0
    )
    calls[c]["side"] = -1
    assert committee.vote(calls, reviews, risk, history)["reason"] == "conflict"


def test_cost_and_reset():
    qty, (g, n, x) = learning.execute(-1, 0.1, 100000.0, bar(DAY, 98))
    assert qty == 100 and g > n > x and x == pytest.approx(2 * n - g)
    model = learning.initialize({})["models"]["RATES/linear"]
    for _ in range(20):
        learning.update(model, [1, 1, 1], 0.95, 0.5, 0)
    assert model["resets"] == 1 and model["coef"] == [0, 0, 0]


def test_quarterly_gate_distinguishes_known_edge_from_beta():
    name = "VXN/linear"
    rows = []
    for i in range(252):
        market = (1 if i % 2 else -1) * (0.01 + 0.002 * (i % 5))
        side = 1 if market > 0 else -1
        g = side * market * 0.2
        call = {
            "p": 0.75 if side > 0 else 0.25,
            "shares": 10,
            "side": side,
            "r": [g, g - 0.0001, g - 0.0002],
        }
        rows.append(
            {"calls": {name: call}, "market": market, "base": 0.5, "up": int(side > 0)}
        )
    for row in rows:
        row["calls"]["VXN/context"] = row["calls"][name]
    assert not committee.audit(rows[:63], name)["approved"]
    assert committee.audit(rows, name)["approved"]
    for row in rows:
        row["calls"][name]["r"] = [row["market"]] * 3
    assert "alpha" in committee.audit(rows, name)["veto"]


def test_unseen_days_review_and_version():
    ledger = {"shadow": {}}
    prior = context()
    for i in range(63):
        current = bar(DAY + timedelta(days=i))
        learning.advance(ledger, prior, current)
        prior = prior[1:] + [current]
    state = ledger["learning"]
    assert len(state["reviews"]) == 24 and state["account"]["equity"] == 100000.0
    assert all(not r["approved"] for r in state["reviews"].values())
    assert state["sessions"][-1]["reviewed_through"] is None
    assert "ממתין" not in learning.report(state)
    state["version"] = "changed"
    with pytest.raises(ValueError):
        learning.initialize(ledger)


def test_approved_execution_then_cooling_and_isolation(monkeypatch):
    ledger = {"portfolio": {"equity": 100000.0}, "shadow": {}}
    state = learning.initialize(ledger)

    def approve(store, ledger, prior, day):
        risk = committee.budget([b.c for b in prior], store["account"])
        return {
            "day": str(day),
            "base": 0.5,
            "inputs": {},
            "skipped": {},
            "calls": {},
            "decision": {"side": 1 if risk["cap"] else 0, "weight": risk["cap"]},
        }

    monkeypatch.setattr(learning, "plan", approve)
    prior = context()
    for i in range(7):
        learning.advance(
            ledger, prior, bar(DAY + timedelta(days=i), 92 if i == 0 else 100)
        )
    assert [row["qty"] > 0 for row in state["sessions"]] == [True] + [False] * 5 + [
        True
    ]
    assert ledger["portfolio"] == {"equity": 100000.0}
    assert state["account"]["trades"] == 2


def test_corrupt_fact_cannot_become_vote():
    ledger = with_rates()
    ledger["centres"]["RATES"]["history"][0]["data"]["value"] = float("nan")
    result = learning.plan(learning.initialize(ledger), ledger, context(), DAY)
    assert result["decision"]["reason"] == "invalid"
    assert not result["calls"]


def test_catch_up_same_as_incremental():
    ledger = with_rates()
    catchup = deepcopy(ledger)
    second = DAY + timedelta(days=3)
    later = fact(
        {"change": -12.0, "value": 1.9, "previous_date": str(PREV)},
        "b",
        "2026-12-18T17:00:00-05:00",
        str(DAY),
    )
    catchup["centres"]["RATES"]["history"].append(later)
    for obj in [ledger, catchup]:
        learning.advance(obj, context(), bar(DAY, 103.0))
    ledger["centres"]["RATES"]["history"].append(later)
    for obj in [ledger, catchup]:
        learning.advance(obj, context()[1:] + [bar(DAY, 103.0)], bar(second, 95.0))
    assert ledger["learning"] == catchup["learning"]
    assert all(
        c["trained"] == 1 for c in ledger["learning"]["sessions"][-1]["calls"].values()
    )
    assert "ריבית" in learning.report(ledger["learning"])


def test_two_specialists_can_execute_without_touching_reference():
    ledger = with_rates()
    ledger["portfolio"] = {"equity": 100000.0}
    ledger["centres"]["VXN"] = {
        "history": [
            fact(
                {
                    "change": 20,
                    "value": 30,
                    "previous": 25,
                    "previous_date": "2026-12-16",
                }
            )
        ]
    }
    s = learning.initialize(ledger)
    a, b = "RATES/linear", "VXN/linear"
    for key in (a, b):
        s["models"][key]["coef"] = [1.0, 0.0, 0.0]
        s["reviews"][key] = {"approved": True}
    for i in range(2):
        s["sessions"].append(
            {
                "day": str(PREV - timedelta(days=1 - i)),
                "up": i,
                "calls": {a: {"side": 1}, b: {"side": 1 - i}},
            }
        )
    learning.advance(ledger, context(), bar(DAY, 102))
    last = s["sessions"][-1]
    assert last["decision"]["side"] == 1 and last["qty"] > 0
    assert 100000 < s["account"]["equity"] < 100000 + last["qty"] * 2
    assert ledger["portfolio"]["equity"] == 100000
    assert last["decision"]["weight"] <= 0.1875 + 1e-12
