"""Report every fixed member of both legacy grids. Gap results are diagnostics only."""

import csv
import json
from pathlib import Path

from daytrader.lab import (
    FAMILIES,
    UNIVERSE,
    CostConfig,
    combos,
    daily_returns,
    features,
    load_daily,
    regime_maps,
)
from daytrader.lab_intraday import FAMILIES_H, _q, load_hourly, sim_hourly

from .replay import END, measure


def rows():
    regime = regime_maps()
    feats = {
        s: features([b for b in load_daily(s) if str(b.d) <= END], *regime)
        for s in UNIVERSE
    }
    hours = {
        s: {d: v for d, v in load_hourly(s).items() if str(d) <= END} for s in UNIVERSE
    }
    days = [b.d for b in feats["QQQ"] if b.d.year >= 2014]
    available = sorted(set().union(*hours.values()))
    qs = sorted({_q(d) for d in available})
    test = [d for d in available if _q(d) >= qs[4]]
    for family in [*FAMILIES, *FAMILIES_H]:
        hourly = family in FAMILIES_H
        grid = FAMILIES_H[family] if hourly else FAMILIES[family][1]
        period = test if hourly else days
        for p in combos(grid):
            for k in range(3):
                if hourly:
                    trades = sim_hourly(hours, family, p, CostConfig(), cost_mult=k)
                else:
                    options = (
                        {"start": period[0]}
                        if family in ("TRENDHOLD", "VOLTARGET")
                        else {}
                    )
                    trades = FAMILIES[family][0](
                        feats, p, CostConfig(), cost_mult=k, **options
                    )
                sample = [t for t in trades if t.d >= period[0]]
                yield dict(
                    family=family,
                    params=json.dumps(p, sort_keys=True),
                    cost=k,
                    start=period[0],
                    end=period[-1],
                    **measure(
                        daily_returns(sample, period), sum(t.orders for t in sample)
                    ),
                )


if __name__ == "__main__":
    with Path(__file__).with_suffix(".csv").open("w", newline="") as f:
        writer = None
        for row in rows():
            if writer is None:
                writer = csv.DictWriter(f, fieldnames=list(row), lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)
