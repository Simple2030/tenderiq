"""Offline diagnostic. Reconstructed publication times must never seed forward weights."""

import csv
import gzip
import hashlib
import itertools
import json
import sys
from datetime import date, datetime
from pathlib import Path

from daytrader import learning
from daytrader.feeds import ET
from daytrader.lab import D


def read_series(path, key):
    values = []
    for row in csv.DictReader(path.read_text(encoding="utf-8-sig").splitlines()):
        raw = row["DFII10" if key == "RATES" else "CLOSE"]
        if not raw or raw == ".":
            continue
        d = (
            date.fromisoformat(row["observation_date"])
            if key == "RATES"
            else datetime.strptime(row["DATE"], "%m/%d/%Y").date()
        )
        values.append((d, float(raw)))
    return {
        d: {
            "previous_date": str(a),
            "value": p,
            "previous": v,
            "change": round(100 * ((p - v) if key == "RATES" else (p / v - 1)), 6),
        }
        for (a, v), (d, p) in itertools.pairwise(values)
    }


def run(folder):
    q = folder / "QQQ.csv.gz"
    with gzip.open(q, "rt") as f:
        prices = [
            D(date.fromisoformat(r[0]), *map(float, r[1:])) for r in csv.reader(f)
        ]
    paths = {"RATES": folder / "rates.sample", "VXN": folder / "vxn.sample"}
    signals = {k: read_series(p, k) for k, p in paths.items()}
    ledger = {"centres": {k: {"history": []} for k in signals}, "shadow": {}}
    for i, b in enumerate(prices):
        if not date(2014, 1, 1) <= b.d <= date(2026, 12, 17):
            continue
        # Observation D-2, simulated release D-1 evening, decision at D open.
        obs = prices[i - 2].d
        for key, series in signals.items():
            if obs in series:
                history = ledger["centres"][key]["history"]
                history.append(
                    {
                        "date": str(obs),
                        "event": str(obs),
                        "source": paths[key].name,
                        "available_at": datetime.combine(
                            prices[i - 1].d, datetime.min.time(), ET
                        )
                        .replace(hour=19)
                        .isoformat(),
                        "data": series[obs],
                    }
                )
                del history[:-65]
        learning.advance(ledger, prices[i - 61 : i], b)
    state = ledger["learning"]
    return learning.summarize(state) | {
        "first": state["sessions"][0]["day"],
        "last": state["sessions"][-1]["day"],
        "diagnostic_only": True,
        "description": "Reconstructed vintages. Only VXN and rates have input. Production state untouched.",
        "sha256": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [q, *paths.values()]
        },
        "reviews": [
            {
                "day": r["day"],
                "approved": [k for k, v in r["review"].items() if v["approved"]],
            }
            for r in state["sessions"]
            if "review" in r
        ],
    }


if __name__ == "__main__":
    result = run(Path(sys.argv[1]))
    Path(__file__).with_suffix(".json").write_text(json.dumps(result, indent=2) + "\n")
    for key, model in result["models"].items():
        if model["n"]:
            print(
                key,
                model["n"],
                model["trades"],
                [m["total"] for m in model["metrics"]],
                model["brier"],
                model["baseline"],
            )
