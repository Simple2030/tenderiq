"""Two chronological experiments. No retrospective news or L2 imputation."""

import json
from datetime import datetime
from math import erfc, sqrt

from daytrader import entry, pulse_run, radar
from daytrader.data import _load
from daytrader.feeds import ET
from research.codex.rotation import CACHE, OUT, START, digest, paired

STOP = datetime(2026, 12, 18, tzinfo=ET)


def summary(rows):
    out = {}
    for name in entry.BOOKS:
        observed = [r["books"][name] for r in rows]
        stats = {
            key: sum(r[key] for r in observed)
            for key in ("trades", "miss", "attempts", "blocked")
        }
        stats["scenarios"] = [digest([r["r"][k] for r in observed]) for k in range(3)]
        x = stats["scenarios"][1]
        stats["p"] = (
            min(1, erfc(abs(x["t"]) / sqrt(2)) * 36) if x["t"] is not None else 1
        )
        if name.endswith("_cost"):
            diff = paired(
                [r["books"][name]["r"][1] - r["books"][name[:-5]]["r"][1] for r in rows]
            )
            stats["filter"] = diff
        out[name] = stats
    return out


def run():
    tables = {}
    for width, key in [(60, "1h"), (5, "5m")]:
        streams = {s: _load(CACHE / key / f"{s}.gz", s) for s in radar.ALL}
        d = radar.pack(streams, width, STOP)
        model, rows = entry.train(d, width, START)
        clean = [r for r in rows if r["prior"] >= 10 and r["windows"]]
        safe = [r for r in clean if not any(v["miss"] for v in r["books"].values())]
        tables[key] = {
            "sensitivity": summary(safe),
            "retained": len(safe),
            "missing_days": [r["day"] for r in clean if r not in safe],
            "start": rows[0]["day"],
            "end": rows[-1]["day"],
            "sessions": len(rows),
            "eligible": len(clean),
            "empty": [r["day"] for r in rows if not r["windows"]],
            "warmup": sum(r["prior"] < 10 for r in rows),
            "full": summary(rows),
            "last20": summary(clean[-20:]),
            "daily": rows,
        }
        if width == 5:
            pulse_run.save(CACHE / "entry-fit.json", model)
    (OUT / "entry_study.json").write_text(
        json.dumps(tables, allow_nan=False, indent=1) + "\n"
    )


if __name__ == "__main__":
    run()
