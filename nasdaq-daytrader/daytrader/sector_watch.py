"""Read-only sector context. No feed item is a trade instruction."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from math import sqrt
from statistics import stdev
import re
from . import intel

WATCH = ("QQQ", "SMH", "NVDA", "ANT", "MSFT", "GOOGL", "AVGO", "AMD", "AMZN")
TOPICS = {
    "policy": r"sanction|tariff|export control|regulat|geopolit|embargo|conflict|war\b",
    "macro": r"fed\b|interest rate|treasury|inflation|oil price|payroll",
    "compute": r"data cent|capex|chip|semiconductor|gpu|compute|inference",
}


def summarize(prices, accounts):
    out = {}
    stamps = sorted(prices)[-21:]
    if stamps:
        out["through"] = stamps[-1]
    if (
        len(stamps) == 21
        and (date.fromisoformat(stamps[-1]) - date.fromisoformat(stamps[0])).days <= 37
    ):
        values = [prices[t] for t in stamps]
        out.update(
            change=values[-1] / values[0] - 1,
            volatility=stdev(b / a - 1 for a, b in zip(values, values[1:])) * sqrt(252),
        )
    if accounts:
        last = accounts[-1]
        out.update(
            quarter=last["day"],
            growth=last.get("growth"),
            margin=last.get("OperatingIncomeMargin"),
        )
        q = accounts[-4:]
        if (
            len(q) == 4
            and all(
                75
                <= (date.fromisoformat(b["day"]) - date.fromisoformat(a["day"])).days
                <= 105
                for a, b in zip(q, q[1:])
            )
            and all(r.get("NetIncome") is not None for r in q)
            and last.get("OrdinarySharesNumber", 0) > 0
            and stamps
            and 0
            <= (date.fromisoformat(stamps[-1]) - date.fromisoformat(last["day"])).days
            <= 105
        ):
            profit = sum(r["NetIncome"] for r in q)
            if profit > 0:
                out["pe_proxy"] = (
                    prices[stamps[-1]] * last["OrdinarySharesNumber"] / profit
                )
    return out


def collect(now):
    def load(job):
        kind, s = job
        try:
            return intel.request(kind, s, now)
        except (
            OSError,
            LookupError,
            ValueError,
            TypeError,
            AttributeError,
            OverflowError,
            intel.ET.ParseError,
        ):
            return None

    jobs = [("prices", s) for s in WATCH] + [("accounts", s) for s in WATCH[2:]]
    jobs += [("wire", s) for s in WATCH] + [("direct", s) for s in intel.SOURCES]
    with ThreadPoolExecutor(4) as pool:
        values = dict(zip(jobs, pool.map(load, jobs)))
    stocks = {
        s: summarize(values["prices", s] or {}, values.get(("accounts", s)) or [])
        for s in WATCH
    }
    links = {}
    for (kind, s), items in values.items():
        if kind not in ("direct", "wire"):
            continue
        for item in items or []:
            if now - datetime.fromisoformat(item["published"]) <= timedelta(days=3):
                links[item["url"]] = item["title"]
    return dict(
        observed=datetime.now(intel.NY).isoformat(),
        stocks=stocks,
        topics={
            key: sum(bool(re.search(pattern, title, re.I)) for title in links.values())
            for key, pattern in TOPICS.items()
        },
        headlines=len(links),
        missing=[kind + "-" + s for (kind, s), v in values.items() if not v],
    )
