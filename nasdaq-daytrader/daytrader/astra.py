"""Offline inbox for daily Astra hypotheses. No execution or committee access."""

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from . import director, pulse_run
from .feeds import ET
from .research_features import FACTORS, QUESTIONS

INBOX = Path("state/astra")


CACHE = Path("state/astra-ledger.json")


def install(raw, cache=CACHE):
    ledger = json.loads(raw)
    director.initialize(ledger)
    if (
        not ledger.get("centres")
        or not ledger.get("shadow")
        or not ledger.get("last_date")
    ):
        raise ValueError("incomplete daily ledger")
    if (
        cache.exists()
        and json.loads(cache.read_text())["last_date"] > ledger["last_date"]
    ):
        raise ValueError("refuse older ledger")
    cache.parent.mkdir(exist_ok=True, parents=True)
    tmp = cache.with_suffix(".tmp")
    tmp.write_bytes(raw)
    tmp.replace(cache)


def sync():
    subprocess.run(
        ["git", "fetch", "--no-tags", "origin", "main"], check=True, timeout=60
    )
    install(
        subprocess.check_output(
            ["git", "show", "FETCH_HEAD:nasdaq-daytrader/paper/ledger.json"], timeout=20
        )
    )

    raw = subprocess.run(
        ["git", "show", "FETCH_HEAD:nasdaq-daytrader/paper/pulse.json"],
        capture_output=True,
        check=False,
        timeout=20,
    )
    if raw.returncode == 0:
        incoming = json.loads(raw.stdout)
        if (
            incoming["version"] == 1
            and incoming["last"]
            and incoming["last"] >= (pulse_run.state_now()["last"] or "")
        ):
            pulse_run.save(pulse_run.LOCAL, incoming)

    gate = subprocess.run(
        ["git", "show", "FETCH_HEAD:nasdaq-daytrader/paper/entry.json"],
        capture_output=True,
        check=False,
        timeout=20,
    )
    if gate.returncode == 0:
        from . import entry_live

        model = json.loads(gate.stdout)
        if (
            model.get("version") == 1
            and model.get("last")
            and model["last"] >= (entry_live.latest().get("last") or "")
        ):
            pulse_run.save(entry_live.CACHE, model)


def context():
    ledger = json.loads(
        (CACHE if CACHE.exists() else Path("paper/ledger.json")).read_text()
    )
    return {
        "factors": FACTORS,
        "intraday_research": [
            {k: m[k] for k in ("spec", "trades", "days", "reasons")}
            for m in pulse_run.report(pulse_run.state_now())["models"]
            if m["active"]
        ],
        "through": ledger["last_date"],
        "evaluated": [
            {
                "formula": r["formula"],
                "hits": r["hits"],
                "calls": r["calls"],
                "positive": r["positive"],
                "negative": r["negative"],
            }
            for r in review(ledger["discovery"]["days"])[:16]
        ],
        "questions": QUESTIONS,
        "ops": director.OPS,
        "prior": [
            json.loads(p.read_text())["proposal"]
            for p in sorted(INBOX.glob("*.json"))[-16:]
        ],
    }


def record(payload, day, inbox=INBOX):
    if len(payload) > 4096:
        raise ValueError("oversize")
    item = json.loads(payload)
    if set(item) != {"proposal", "hypothesis", "failure"}:
        raise ValueError("unexpected fields")
    for k in ("hypothesis", "failure"):
        if not isinstance(item[k], str) or not 5 <= len(item[k]) <= 350:
            raise ValueError(k)
    proposal = item["proposal"]
    if not isinstance(proposal, dict) or len(proposal) != 1:
        raise ValueError("one formula per day")
    key, tree = next(iter(proposal.items()))
    if key not in FACTORS or not isinstance(tree, list):
        raise ValueError("unknown experiment")
    state = director.initialize({})
    for p in sorted(inbox.glob("*.json")):
        for domain, old in json.loads(p.read_text())["proposal"].items():
            director.register(state, domain, old)
    if not director.register(state, key, tree):
        raise ValueError("duplicate")
    item.update(day=day.isoformat(), formula=director.formula(director.canonical(tree)))
    inbox.mkdir(exist_ok=True, parents=True)
    with (inbox / (item["day"] + ".json")).open("x") as f:
        json.dump(item, f, ensure_ascii=False)
    return item


def review(days, inbox=INBOX):
    """Forward-only direction diagnostics. No portfolio access, training or selection."""
    out = []
    for file in sorted(inbox.glob("*.json"), reverse=True):
        item = json.loads(file.read_text())
        key, tree = next(iter(item["proposal"].items()))
        calls = []
        positive, negative = [], []
        for row in days:
            if row["date"] <= item["day"] or key not in row["facts"]:
                continue
            x = director.value(tree, row["facts"][key]["values"])
            if x:
                calls.append(x * row["market"] > 0)
                (positive if x > 0 else negative).append(row["market"] > 0)
        out.append(
            item
            | {
                "positive": [sum(positive), len(positive)],
                "negative": [sum(negative), len(negative)],
                "hits": sum(calls),
                "calls": len(calls),
            }
        )
    return out


if __name__ == "__main__":
    if sys.argv[1:] == ["sync"]:
        sync()
    elif sys.argv[1:] == ["context"]:
        print(json.dumps(context(), ensure_ascii=False))
    elif sys.argv[1:] == ["submit"]:
        print(record(sys.stdin.read(4097), datetime.now(ET).date())["formula"])
    else:
        raise SystemExit("sync | context | submit < proposal.json")
