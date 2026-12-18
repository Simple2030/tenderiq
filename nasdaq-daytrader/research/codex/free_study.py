"""Historical sensitivity only. No real-time order book, headlines or hindsight labels."""

import json
from math import erfc, sqrt

from daytrader import flow_lab, public_data, pulse_run, radar
from daytrader.data import _load
from research.codex.entry_study import STOP
from research.codex.rotation import CACHE, OUT, START, digest


def summary(rows):
    result = {}
    for k in flow_lab.BOOKS:
        samples = [row["books"][k] for row in rows]
        stats = [digest([s["r"][i] for s in samples]) for i in range(3)]
        t = stats[1]["t"]
        result[k] = {
            "trades": sum(s["trades"] for s in samples),
            "miss": sum(s["miss"] for s in samples),
            "scenarios": stats,
            "p": min(1, erfc(abs(t) / sqrt(2)) * 60) if t is not None else 1,
        }
    return result


def run():
    files = public_data.archive()
    analysts = pulse_run.read(public_data.ROOT / "analysts.json", {})
    if len(files) < 66 or len(analysts) < 30:
        raise ValueError("incomplete context")
    result = {}
    for width, key in [(60, "1h"), (5, "5m")]:
        streams = {s: _load(CACHE / key / f"{s}.gz", s) for s in radar.ALL}
        days = radar.pack(streams, width, STOP)
        rows, est = flow_lab.simulate(days, width, START, files, analysts)
        clean = [
            r
            for r in rows
            if r["windows"]
            and r["source"]
            and not any(b["miss"] for b in r["books"].values())
        ]
        result[key] = {
            "first": rows[0]["day"],
            "last": rows[-1]["day"],
            "sessions": len(rows),
            "clean": len(clean),
            "full": summary(rows),
            "sensitivity": summary(clean),
            "last20": summary(rows[-20:]),
            "daily": rows,
            "calibration": est,
        }
    (OUT / "free_study.json").write_text(
        json.dumps(result, allow_nan=False, indent=1) + "\n"
    )


if __name__ == "__main__":
    run()
