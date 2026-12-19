from month import *
from daytrader import fast

streams = {s: data._load(Path("raw") / (s + ".gz"), s) for s in radar.ALL}
days = radar.pack(
    streams, 5, datetime.fromisoformat(END + "T17:00:00").replace(tzinfo=ET)
)
rows = fast.replay(days, START)
results = json.load(open("monthly.json"))
with open("fast.csv", "w", encoding="utf-8-sig") as f:
    w = csv.writer(f, lineterminator=chr(10))
    w.writerow(
        [
            "תאריך",
            "שיטה",
            "מניה",
            "כניסה",
            "יציאה",
            "ברוטו באחוזים",
            "נטו באחוזים",
            "כפל עלויות באחוזים",
            "ירידה",
            "התאוששות",
            "יחס נפח",
        ]
    )
    for k, h in rows.items():
        z = fast.month(h)
        print(k, z)
        for day, row in zip(results["days"], h, strict=True):
            assert row["day"] == day["day"]
            day["books"][k] = dict(
                r=row["r"],
                trades=len(row["trades"]),
                miss=len(row["missing"]),
                unready=row["unready"],
            )
            for tr in row["trades"]:
                w.writerow(
                    [
                        day["day"],
                        k,
                        tr["symbol"],
                        *tr["at"],
                        *[x * 100 for x in tr["r"]],
                        *[tr["signal"][s] for s in ("dip", "bounce", "volume")],
                    ]
                )
        results["summary"][k] = summary(
            [r["r"] for r in h], z["round_trips"], z["missing"]
        )
for k, v in results["summary"].items():
    v["tier"] = fast.grade(v["net"] / 100)
    v["adjusted_p"] = (
        min(1, 2 * len(results["summary"]) * NormalDist().cdf(-abs(v["t"])))
        if v["t"]
        else None
    )
Path("monthly.json").write_text(json.dumps(results, indent=1, ensure_ascii=False))
