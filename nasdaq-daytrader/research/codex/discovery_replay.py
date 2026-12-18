"""Isolated retrospective lab. Reconstructed availability, never used as live evidence."""

import csv
import gzip
import hashlib
import itertools
import json
from collections import defaultdict
from datetime import date, datetime, time
from email.utils import parsedate_to_datetime
from pathlib import Path
from xml.etree import ElementTree

from daytrader import breadth, centres, director
from daytrader.data import _load
from daytrader.feeds import ET
from daytrader.lab import D

from .learning_replay import read_series


def curves(files):
    raw = {}
    for file in files:
        for row in csv.DictReader(file.read_text(encoding="utf-8-sig").splitlines()):
            if all(row.get(k) for k in ("5 YR", "10 YR", "30 YR")):
                raw[datetime.strptime(row["Date"], "%m/%d/%Y").date()] = [
                    float(row[k]) for k in ("5 YR", "10 YR", "30 YR")
                ]
    return {
        d: {
            "curve": v,
            "previous_curve": a,
            "previous_date": str(old),
            "value": v[1],
            "change": (v[1] - a[1]) * 100,
        }
        for (old, a), (d, v) in itertools.pairwise(sorted(raw.items()))
    }


def run(folder):
    inputs = folder / "diagnostic"
    files = sorted((folder / "curves").glob("*.csv"))
    if len(files) != 14:
        raise ValueError("Require Treasury 2013 through 2026")
    with gzip.open(inputs / "QQQ.csv.gz", "rt") as f:
        prices = [
            D(date.fromisoformat(r[0]), *map(float, r[1:])) for r in csv.reader(f)
        ]
    signals = {"RATES": curves(files), "VXN": read_series(inputs / "vxn.sample", "VXN")}
    ledger = {
        "centres": {k: {"history": []} for k in (*signals, "POLICY", "FOMC")},
        "shadow": {"VOLUME9": {"observations": []}},
    }
    event_path = Path(__file__).with_name("events.json")
    for e in json.loads(event_path.read_text()):
        key = e["key"]
        observed = datetime.combine(
            date.fromisoformat(e["reported"]), time(23, 59), ET
        ).isoformat()
        if key == "INDEX":
            data = {
                "notice": {
                    "published": observed,
                    "effective": e["period"],
                    "link": e["source"],
                    "additions": e["additions"],
                }
            }
        else:
            data = {
                "usd": e["current_m"] * 1e6,
                "prior_usd": e["previous_year_m"] * 1e6,
                "growth_pct": 100 * (e["current_m"] / e["previous_year_m"] - 1),
                "secondary": e["secondary_m"] * 1e6,
                "prior_secondary": e["secondary_previous_year_m"] * 1e6,
            }
        ledger["centres"].setdefault(key, {"history": []})["history"].append(
            {
                "date": e["reported"] if key == "INDEX" else e["period"],
                "event": e["period"],
                "source": e["source"],
                "available_at": observed,
                "data": data,
            }
        )
    fed = {}
    for item in ElementTree.fromstring((inputs / "fed.sample").read_bytes()).findall(
        "./channel/item"
    ):
        if item.findtext("title") == "Federal Reserve issues FOMC statement":
            stamp = parsedate_to_datetime(item.findtext("pubDate")).astimezone(ET)
            fed[stamp.date()] = {
                "link": item.findtext("link"),
                "published": stamp.isoformat(),
            }
    policy = json.loads((inputs / "policy.sample").read_text())["results"]
    batches = defaultdict(lambda: defaultdict(list))
    archives = []
    for sym in (*breadth.STOCKS, "QQQ"):
        f = Path(f"paper/bars/{sym}_5m.csv.gz")
        archives.append(f)
        for b in _load(f, sym):
            batches[b.ts.date()][b.ts].append(b)
    for i, b in enumerate(prices):
        if not date(2014, 1, 1) <= b.d <= date(2026, 12, 17):
            continue
        old, prev = prices[i - 2].d, prices[i - 1].d
        available = datetime.combine(prev, time(19), ET).isoformat()
        for key, series in signals.items():
            if old in series:
                history = ledger["centres"][key]["history"]
                history.append(
                    {
                        "date": str(old),
                        "event": str(old),
                        "source": "Treasury" if key == "RATES" else "Cboe",
                        "available_at": available,
                        "data": series[old],
                    }
                )
                del history[:-65]
        if prev in fed:
            ledger["centres"]["FOMC"]["history"].append(
                {
                    "date": str(prev),
                    "event": str(prev),
                    "source": "Fed",
                    "available_at": available,
                    "data": fed[prev],
                }
            )
        rules = [r for r in policy if r["publication_date"] == str(prev)]
        if rules:
            ledger["centres"]["POLICY"]["history"].append(
                centres.observe(
                    "POLICY",
                    "Federal Register",
                    json.dumps({"results": rules}),
                    datetime.fromisoformat(available),
                )
            )
        minute = [batches[prev][ts] for ts in sorted(batches.get(prev, {}))]
        if minute:
            hist = ledger["shadow"]["VOLUME9"]["observations"]
            hist.append(breadth.decide(prev, minute, hist))
        director.advance(ledger, prices[i - 61 : i], b, minute)
    state = ledger["discovery"]
    paths = (
        [event_path]
        + files
        + archives
        + [
            inputs / n
            for n in ("QQQ.csv.gz", "vxn.sample", "fed.sample", "policy.sample")
        ]
    )
    return {
        "retrospective": True,
        "sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
        "days": len(state["days"]),
        "events": {k: v["events"] for k, v in state["labs"].items()},
        "trials": state["trials"],
        "registry": {
            i: {
                k: v
                for k, v in t.items()
                if k
                in ("domain", "parent", "expr", "after", "retired", "checks", "stage")
            }
            | director.stats_for(t, state["days"])
            for i, t in state["registry"].items()
        },
    }


if __name__ == "__main__":
    result = run(Path("data"))
    print(
        result["events"],
        result["trials"],
        sum(
            c["repeat_candidate"]
            for r in result["registry"].values()
            for c in r["checks"]
        ),
    )
    Path(__file__).with_suffix(".json").write_text(
        json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        + "\n"
    )
