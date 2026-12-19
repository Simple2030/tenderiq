"""Historical reconstruction only. Filing periods, announcement date and label must be ordered."""

from datetime import timedelta, datetime
from pathlib import Path
import re, calendar, math
from month import *
from daytrader import specialists, execution, pulse

source = json.load(open("events_input.json"))
dates = [b for b in daily() if b.d < date(2026, 9, 25)]
out = []


def label(k, pub, s, x, effective=None):
    target = next((b for b in dates if b.d > pub), None)
    if effective:
        target = next((b for b in dates if b.d == effective), None)
    if not target:
        return
    assert pub < target.d
    qty = int(pulse.CASH * pulse.WEIGHT / target.o)
    fees = (
        execution.leg(target.o, qty, True)["cost"]
        + execution.leg(target.c, qty, False)["cost"]
    )
    out.append(
        dict(
            key=k,
            publication=str(pub),
            session=str(target.d),
            source=s,
            x=[round(specialists.bounded(v), 6) for v in x],
            hit=int(qty * (target.c - target.o) > fees),
        )
    )


for year, p, e, n, m, url in source["ix"]:
    label(
        "INDEX",
        date(year, 12, p),
        url,
        [n / 5, (n + m) / 10, (e - p - 1) / 10],
        date(year, 12, e),
    )
prev = None
for stamp in sorted(
    set(re.findall(r"monetary(\d{8})a.htm", Path("raw/fed").read_text()))
):
    d = datetime.strptime(stamp, "%Y%m%d").date()
    if prev:
        gap = (d - prev).days
        label(
            "FOMC",
            d,
            "https://www.federalreserve.gov/newsevents/pressreleases/monetary"
            + stamp
            + "a.htm",
            [1, gap / 45, float(gap < 21)],
        )
    prev = d
old = {}
for row in source["issuers"]:
    key = row["k"]
    y = int(key[1:5])
    q = int(key[-1])
    quarter = 4 * y + q
    is_ms = key[0] == "m"
    k = "EARNINGS" if is_ms else "CAPEX"
    vals = [int(v.replace(",", "")) * 1e6 for v in row["nums"]]
    b, a = vals if is_ms else vals[::-1]
    pub = datetime.strptime(row["dt"], "%B %d, %Y").date()
    growth = 100 * (b / a - 1)
    if (k, quarter - 1) in old:
        scale = 20 if is_ms else 30
        label(
            k,
            pub,
            row["url"],
            [growth / scale, (growth - old[k, quarter - 1]) / scale, (b - a) / 1e10],
        )
    old[k, quarter] = growth
from collections import Counter

rules = json.load(open("raw/bis"))["results"]
counts = Counter(r["publication_date"] for r in rules)
for rule in rules:
    d = date.fromisoformat(rule["publication_date"])
    if counts[str(d)] != 1:
        continue
    title = rule["title"].lower()
    relax = any(t in title for t in ("removal", "suspension", "exception", "rescind"))
    restrict = any(
        t in title
        for t in ("restriction", "control", "addition", "license requirement")
    )
    x = [
        float(relax) - float(restrict),
        float(any(t in title for t in ("semiconductor", "computing", "chip"))),
        float("export" in title),
    ]
    if any(x):
        label("POLICY", d, rule["html_url"], x)
for k, file, url in [
    ("RATES", "rates", "https://fred.stlouisfed.org/series/DFII10"),
    (
        "VXN",
        "vxn",
        "https://cdn.cboe.com/api/global/us_indices/daily_prices/VXN_History.csv",
    ),
]:
    last = None
    prevs = []
    for r in csv.DictReader(
        Path("raw/" + file).read_text(encoding="utf-8-sig").splitlines()
    ):
        raw = r.get("DFII10") or r.get("CLOSE")
        if not raw or raw == ".":
            continue
        value = float(raw)
        d = (
            date.fromisoformat(r["observation_date"])
            if k == "RATES"
            else datetime.strptime(r["DATE"], "%m/%d/%Y").date()
        )
        if last and d >= date(2025, 1, 1):
            change = 100 * (value - last if k == "RATES" else value / last - 1)
            shock = change - statistics.median(prevs[-60:]) if prevs else 0
            x = (
                [change / 10, value / 3, shock / 10]
                if k == "RATES"
                else [math.log(value / last) * 5, value / 30, shock / 20]
            )
            prevs.append(change)
            if (
                d >= date(2026, 1, 1)
                and d < dates[-1].d
                and any(b.d == d for b in dates)
            ):
                label(k, d, url, x)
        last = value
assert len(set((x["session"], x["key"]) for x in out)) == len(out)
print(Counter(r["key"] for r in out))
print(sorted((x["session"], x["source"]) for x in out if x["key"] == "FOMC")[:1])
Path("event_seed.json").write_text(
    json.dumps(sorted(out, key=lambda r: (r["session"], r["key"])), indent=1) + "\n"
)
