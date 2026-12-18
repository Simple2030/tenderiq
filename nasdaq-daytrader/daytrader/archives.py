"""Optional offline import of five-level LOBSTER samples and dated analyst archives."""

import csv
import io
import json
from itertools import zip_longest
from pathlib import Path
from zipfile import ZipFile

from .public_data import ROOT
from .radar import STOCKS


def snapshot(row):
    if len(row) != 20:
        raise ValueError("expected five levels")
    levels = list(map(int, row))
    ask, bid = sum(levels[1::4]), sum(levels[3::4])
    if bid + ask <= 0 or not 0 < levels[2] < levels[0]:
        return None
    return {
        "bid": bid,
        "ask": ask,
        "spread": (levels[0] - levels[2]) / 10000,
        "imbalance": (bid - ask) / (bid + ask),
    }


def depth(path, s):
    day = "2012-06-21"
    prefix = f"{s}_{day}_34200000_57600000_"
    with ZipFile(path) as archive:

        def rows(field):
            info = archive.getinfo(prefix + field + "_5.csv")
            if info.file_size > 250000000:
                raise ValueError("unexpected archive")
            return csv.reader(io.TextIOWrapper(archive.open(info)))

        count = buy = sell = 0
        last = None
        for event, book in zip_longest(rows("message"), rows("orderbook")):
            if not event or not book:
                raise ValueError("unpaired order book")
            if int(event[1]) == 4:
                # LOBSTER side denotes the resting order, opposite the aggressor.
                if int(event[5]) == -1:
                    buy += int(event[3])
                elif int(event[5]) == 1:
                    sell += int(event[3])
            last = book
            count += 1
        return {
            "date": day,
            "events": count,
            "buy": buy,
            "sell": sell,
            "last": snapshot(last) if last else None,
        }


def analysts(folder):
    import duckdb

    def query(name):
        result = duckdb.execute(
            "select * from read_parquet(?) where symbol in (select unnest(?))",
            [str(folder / (name + ".parquet")), STOCKS],
        )
        fields = [x[0] for x in result.description]
        return [dict(zip(fields, r)) for r in result.fetchall()]

    out = {s: {"targets": [], "eps": [], "ratings": []} for s in STOCKS}
    for r in query("stock_analyst_price_targets"):
        if (
            r["median"]
            and r["current"]
            and r["current"] > 0
            and str(r["report_date"]) < "2026-08-03"
        ):
            out[r["symbol"]]["targets"].append(
                [str(r["report_date"]), float(r["median"]), float(r["current"])]
            )
    for r in query("stock_analyst_recommendations"):
        if r["period"] == "0m" and str(r["report_date"]) < "2026-08-03":
            out[r["symbol"]]["ratings"].append(
                [
                    str(r["report_date"]),
                    *[
                        int(r[k] or 0)
                        for k in ("strong_buy", "buy", "hold", "sell", "strong_sell")
                    ],
                ]
            )
    for r in query("stock_earning_estimates"):
        if r["period_type"] == "quarterly" and r["estimate_avg_eps"] is not None:
            out[r["symbol"]]["eps"].append(
                [
                    str(r["report_date"]),
                    float(r["estimate_avg_eps"]),
                    r["currency"],
                    r["number_of_analysts"],
                ]
            )
    for data in out.values():
        for values in data.values():
            values.sort(reverse=True)
    return out


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True, parents=True)
    for name, obj in [
        ("analysts", analysts(Path("."))),
        ("depth", {s: depth(s + ".zip", s) for s in ["AAPL", "MSFT", "AMZN"]}),
    ]:
        (ROOT / (name + ".json")).write_text(json.dumps(obj, allow_nan=False))
