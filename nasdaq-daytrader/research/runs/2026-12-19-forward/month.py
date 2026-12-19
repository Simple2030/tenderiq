"""Replay a fixed calendar month. Inputs stay local. Run from a scratch data directory."""

import csv, json, math, statistics, hashlib
from pathlib import Path
from datetime import datetime, date
from daytrader import entry, radar, data, lab
from daytrader.feeds import ET
from daytrader.config import CostConfig
from statistics import NormalDist

START = "2026-11-19"
END = "2026-12-18"


def summary(x, n, miss=0):
    r = list(zip(*x))
    net = r[1]
    t = (
        statistics.mean(net) * math.sqrt(len(net)) / statistics.stdev(net)
        if statistics.stdev(net)
        else None
    )
    eq = peak = 1.0
    dd = 0.0
    for y in net:
        eq *= 1 + y
        peak = max(eq, peak)
        dd = max(dd, 1 - eq / peak)
    return dict(
        gross=100 * (math.prod(1 + y for y in r[0]) - 1),
        net=100 * (eq - 1),
        double=100 * (math.prod(1 + y for y in r[2]) - 1),
        dd=100 * dd,
        n=n,
        mean=n / len(x),
        t=t,
        adjusted_p=min(1, 10 * 2 * NormalDist().cdf(-abs(t)))
        if t is not None
        else None,
        miss=miss,
    )


def daily():
    item = json.load(open("raw/qqq"))["chart"]["result"][0]
    q = item["indicators"]["quote"][0]
    return [
        lab.D(
            datetime.fromtimestamp(t, ET).date(),
            *[q[k][i] for k in ("open", "high", "low", "close", "volume")],
        )
        for i, t in enumerate(item["timestamp"])
        if q["open"][i]
    ]


if __name__ == "__main__":
    streams = {s: data._load(Path("raw") / (s + ".gz"), s) for s in radar.ALL}
    days = radar.pack(
        streams, 5, datetime.fromisoformat(END + "T17:00:00").replace(tzinfo=ET)
    )
    model, rows = entry.train(days, 5, START)
    q = daily()
    assert [str(b.d) for b in q if START <= str(b.d) <= END] == [d["day"] for d in rows]
    result = {
        k: summary(
            [r["books"][k]["r"] for r in rows],
            sum(r["books"][k]["trades"] for r in rows),
            sum(r["books"][k]["miss"] for r in rows),
        )
        for k in entry.BOOKS
    }
    feats = {"QQQ": lab.features(q, {}, {})}
    v = [
        lab.simulate_hold(
            feats,
            {"target": 0.12, "lookback": 20, "trend": False},
            CostConfig(),
            cost_mult=m,
            start=date.fromisoformat(START),
        )
        for m in range(3)
    ]
    for row, items in zip(rows, zip(*v), strict=True):
        assert row["day"] == str(items[0].d)
        row["books"]["VOLTARGET"] = dict(
            r=[x.ret for x in items], trades=items[1].orders, miss=0
        )
    result["VOLTARGET"] = summary(
        [r["books"]["VOLTARGET"]["r"] for r in rows], sum(t.orders for t in v[1])
    )
    print(len(rows), rows[0]["prior"], sum(d["windows"] for d in rows))
    print(
        *[
            (
                k,
                *[
                    round(x[c], 4) if x[c] is not None else None
                    for c in ["gross", "net", "double", "dd", "n", "mean", "t", "miss"]
                ],
            )
            for k, x in result.items()
        ],
        sep="\n",
    )
    Path("monthly.json").write_text(
        json.dumps(
            dict(
                summary=result,
                days=rows,
                hashes={
                    p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in Path("raw").glob("*")
                    if p.suffix == ".gz" or p.name == "qqq"
                },
            ),
            indent=1,
        )
    )
    with open("daily.csv", "w", encoding="utf-8-sig") as f:
        w = csv.writer(f, lineterminator=chr(10))
        w.writerow(
            [
                "תאריך",
                "שיטה",
                "חלונות",
                "סבבים או התאמות",
                "ברוטו באחוזים",
                "נטו באחוזים",
                "עלות כפולה באחוזים",
                "חוסרים",
            ]
        )
        for d in rows:
            for k, x in d["books"].items():
                w.writerow(
                    [
                        d["day"],
                        k,
                        d["windows"],
                        x["trades"],
                        *[round(100 * y, 6) for y in x["r"]],
                        x["miss"],
                    ]
                )
