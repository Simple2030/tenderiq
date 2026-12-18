"""Intraday research lab on ~3 years of real hourly bars (the longest free intraday
history).  Same discipline as lab.py: walk-forward (train 4 quarters -> test the next
quarter, untouched), full costs, 2x-cost stress, parameter robustness, significance.

Families (all are true day trades - flat by the close):
* FIRSTHOUR - the first hour's direction continues: enter at 10:30, exit at the close,
              only when the first hour moved enough on heavy volume ("stocks in play").
* ORBH      - opening-range breakout on hourly bars: break of the first-hour range,
              stop at the other side of the range, exit at the close.
* LASTHALF  - intraday momentum (Gao, Han, Li & Zhou, 2018): the return from yesterday's
              close to 10:30 predicts the last half hour; enter 15:30, exit at the close.
"""
from __future__ import annotations

import csv
import gzip
import math
import statistics
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import UNIVERSE, CostConfig
from .costs import CostModel
from .lab import LabTrade, combos, daily_returns, stats, verdict

ET = ZoneInfo("America/New_York")
CACHE = Path("data/hourly")


@dataclass
class H:
    t: time
    o: float
    h: float
    l: float
    c: float
    v: float


def load_hourly(symbol: str, refresh: bool = False) -> dict[date, list[H]]:
    path = CACHE / f"{symbol}.csv.gz"
    rows: dict[str, list] = {}
    if path.exists():
        with gzip.open(path, "rt") as f:
            for r in csv.reader(f):
                rows[r[0]] = r
    stale = not path.exists() or path.stat().st_mtime < datetime.now().timestamp() - 20 * 3600
    if refresh or stale:
        import requests
        res = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
                           params={"interval": "60m", "range": "730d"},
                           headers={"User-Agent": "Mozilla/5.0 (research script)"}, timeout=60)
        res.raise_for_status()
        j = res.json()["chart"]["result"][0]
        q = j["indicators"]["quote"][0]
        for i, ts in enumerate(j.get("timestamp") or []):
            dt = datetime.fromtimestamp(ts, ET)
            vals = [q[k][i] for k in ("open", "high", "low", "close")]
            if None in vals or dt.time() >= time(16, 0) or dt.second:
                continue
            rows[dt.isoformat()] = [dt.isoformat(), *vals, q["volume"][i] or 0]
        CACHE.mkdir(parents=True, exist_ok=True)
        with gzip.open(path, "wt", newline="") as f:
            w = csv.writer(f)
            for k in sorted(rows):
                w.writerow(rows[k])
    days: dict[date, list[H]] = {}
    for k in sorted(rows):
        dt = datetime.fromisoformat(k)
        days.setdefault(dt.date(), []).append(H(dt.time(), *map(float, rows[k][1:])))
    # full sessions only: 09:30 ... 15:30 (7 bars)
    return {d: bs for d, bs in days.items() if [b.t for b in bs] == [time(h,30) for h in range(9,16)]}


# ------------------------------------------------------------------ simulation
def _trade(cm: CostModel, costs: CostConfig, cost_mult: float, side: int, entry_px: float, bars: list[H],
           stop: float | None, w: float, equity: float = 100_000, auction_entry: bool = False):
    slip = (costs.half_spread_bps + costs.slippage_bps) / 10_000 * cost_mult
    auc = costs.auction_slippage_bps / 10_000 * cost_mult
    entry = entry_px * (1 + side * (auc if auction_entry else slip))
    exit_ = None
    for b in bars:
        if stop is not None and (b.l <= stop if side > 0 else b.h >= stop):
            px = min(stop, b.o) if side > 0 else max(stop, b.o)       # gap through the stop
            exit_ = px * (1 - side * slip)
            break
    if exit_ is None:
        exit_ = bars[-1].c * (1 - side * auc)                         # market-on-close
    qty = max(1, int(equity * w / entry))
    fees = (cm.fees(qty, entry, is_sell=side < 0) + cm.fees(qty, exit_, is_sell=side > 0)) * cost_mult
    return side * (exit_ / entry - 1) - fees / (qty * entry)


def sim_hourly(data: dict[str, dict[date, list[H]]], fam: str, p: dict, costs: CostConfig,
               cost_mult: float = 1.0, risk: float = 0.005, cap: float = 0.25) -> list[LabTrade]:
    cm = CostModel(costs)
    out = []
    syms = ["QQQ"] if p.get("universe") == "QQQ" else list(data)
    for s in syms:
        days = sorted(data[s])
        first_vols: list[float] = []
        for i, d in enumerate(days):
            bs = data[s][d]
            prev = data[s][days[i - 1]] if i else None
            avg_v = statistics.fmean(first_vols[-20:]) if len(first_vols) >= 10 else None
            first_vols.append(bs[0].v)
            if prev is None:
                continue
            pc = prev[-1].c
            o, first = bs[0].o, bs[0]
            r_first = first.c / o - 1
            if fam == "FIRSTHOUR":
                if avg_v is None or abs(r_first) < p["thr"] or first.v < p["relvol"] * avg_v:
                    continue
                side = 1 if r_first > 0 else -1
                if p.get("long_only") and side < 0:
                    continue
                entry_px = bs[1].o
                stop = (first.l if side > 0 else first.h) if p["stop"] == "range" else None
                dist = abs(entry_px - stop) / entry_px if stop else 0.02
                w = min(cap, risk / max(dist, 0.002))
                out.append(LabTrade(d, s, side, w, _trade(cm, costs, cost_mult, side, entry_px, bs[1:], stop, w)))
            elif fam == "ORBH":
                hi, lo = first.h, first.l
                for k in range(1, 5):                                  # breakout confirmed by 10:30..13:30 bars
                    b = bs[k]
                    side = 1 if b.c > hi else (-1 if b.c < lo else 0)
                    if side == 0 or (p.get("long_only") and side < 0):
                        continue
                    if avg_v is not None and first.v < p["relvol"] * avg_v:
                        break
                    entry_px = bs[k + 1].o
                    stop = lo if side > 0 else hi
                    if p["stop"] == "mid":
                        stop = (hi + lo) / 2
                    if (entry_px - stop) * side <= 0:
                        break
                    w = min(cap, risk / max(abs(entry_px - stop) / entry_px, 0.002))
                    out.append(LabTrade(d, s, side, w, _trade(cm, costs, cost_mult, side, entry_px, bs[k + 1:], stop, w)))
                    break
            elif fam == "LASTHALF":
                r = bs[0].c / pc - 1                                    # prev close -> 10:30
                if abs(r) < p["thr"]:
                    continue
                side = 1 if r > 0 else -1
                last = bs[-1]                                           # the 15:30-16:00 bar
                w = cap * 4 if p.get("universe") == "QQQ" else cap      # single ETF can take full size
                out.append(LabTrade(d, s, side, min(w, 1.0),
                                    _trade(cm, costs, cost_mult, side, last.o, [last], None, min(w, 1.0))))
    return out


FAMILIES_H = {
    "FIRSTHOUR": {"thr": [0.003, 0.006, 0.01], "relvol": [1.0, 1.5, 2.0], "stop": ["range", "none"],
                  "long_only": [False, True]},
    "ORBH": {"relvol": [0.0, 1.5], "stop": ["range", "mid"], "long_only": [False, True]},
    "LASTHALF": {"thr": [0.0, 0.002, 0.005], "universe": ["QQQ", "all"]},
}


# ------------------------------------------------------------------ walk-forward by quarter
def _q(d: date) -> int:
    return d.year * 4 + (d.month - 1) // 3


def walk_forward_h(fam: str, data, train_q: int = 4, costs: CostConfig | None = None, log=print) -> dict:
    costs = costs or CostConfig()
    grid = combos(FAMILIES_H[fam])
    all_days = sorted({d for s in data.values() for d in s})
    quarters = sorted({_q(d) for d in all_days})
    per = {i: sim_hourly(data, fam, p, costs) for i, p in enumerate(grid)}
    oos, oos_d, oos_tr, folds, med = [], [], [], [], []
    for tq in quarters[train_q:]:
        trd = [d for d in all_days if tq - train_q <= _q(d) < tq]
        ted = [d for d in all_days if _q(d) == tq]
        best, bs = None, -1e9
        for i, tr in per.items():
            x = [t for t in tr if tq - train_q <= _q(t.d) < tq]
            if len(x) < 30:
                continue
            sh = stats(daily_returns(x, trd))["sharpe"]
            if sh > bs:
                best, bs = i, sh
        if best is None:
            continue
        tt = [t for t in per[best] if _q(t.d) == tq]
        r = daily_returns(tt, ted)
        oos += r; oos_d += ted; oos_tr += tt
        label = f"{tq // 4}Q{tq % 4 + 1}"
        folds.append({"year": label, "params": grid[best], "train_sharpe": bs,
                      "test_sharpe": stats(r)["sharpe"], "test_return_pct": round((math.prod(1 + x for x in r) - 1) * 100, 2),
                      "trades": len(tt)})
        log(f"  {fam} {label}: {grid[best]} train SR {bs:.2f} -> test {folds[-1]['test_return_pct']:+.1f}%, {len(tt)} trades")
        med.append(statistics.median(stats(daily_returns([t for t in per[i] if _q(t.d) == tq], ted))["sharpe"] for i in per))
    st = stats(oos, len(oos_tr))
    stressed = []
    for fo in folds:
        year, quarter = fo["year"].split("Q")
        tq = int(year)*4 + int(quarter)-1
        tr = [t for t in sim_hourly(data, fam, fo["params"], costs, cost_mult=2.0) if _q(t.d) == tq]
        stressed += daily_returns(tr, [d for d in all_days if _q(d) == tq])
    st2 = stats(stressed)
    robust = statistics.median(med) if med else 0.0
    recent = [d for d in all_days if _q(d) >= quarters[-1] - train_q + 1]
    cur, cs = None, -1e9
    for i, tr in per.items():
        x = [t for t in tr if t.d >= recent[0]]
        if len(x) >= 30:
            sh = stats(daily_returns(x, recent))["sharpe"]
            if sh > cs:
                cur, cs = i, sh
    eq, curve = 1.0, []
    for d, r in zip(oos_d, oos):
        eq *= 1 + r
        curve.append((d.isoformat(), round(eq, 5)))
    return {"family": fam, "oos": st, "oos_curve": curve[::2] + curve[-1:], "current_params": grid[cur] if cur is not None else None,
            "oos_2x_costs": st2, "median_param_oos_sharpe": round(robust, 2),
            "positive_years": sum(1 for f in folds if f["test_return_pct"] > 0), "years": len(folds),
            "period": "quarter", "folds": folds, "verdict": verdict(st, st2, robust, fam), "day_trade": True,
            "data": "hourly"}


def run_lab_h(symbols: list[str] | None = None, log=print) -> dict:
    data = {s: load_hourly(s) for s in (symbols or UNIVERSE)}
    days = sorted({d for v in data.values() for d in v})
    log(f"\nintraday lab: {sum(len(v) for v in data.values())} symbol-days of hourly bars, {days[0]} .. {days[-1]}")
    out = {}
    for fam in FAMILIES_H:
        log(f"\n== {fam} (hourly) ==")
        out[fam] = walk_forward_h(fam, data, log=log)
        o = out[fam]
        log(f"  OOS: Sharpe {o['oos']['sharpe']}, t {o['oos']['t']}, CAGR {o['oos']['cagr_pct']}%, maxDD {o['oos']['maxdd_pct']}%, "
            f"trades {o['oos']['trades']} | 2x SR {o['oos_2x_costs']['sharpe']} | median SR {o['median_param_oos_sharpe']} -> {o['verdict']}")
    return out
