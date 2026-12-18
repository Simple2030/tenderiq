"""Research lab: tests day-trade ideas (enter at the open, exit the same day) on
16 years of real daily bars, with walk-forward selection, cost stress tests and a
strict significance bar.  Only ideas that survive are allowed to trade.

Why daily bars?  A trade that enters at the open and exits by the close can be
simulated from the day's open/high/low/close (stops and targets checked against the
day's low/high, assuming the worst when both are touched).  That gives ~4,000 days of
history per symbol - enough to tell a real edge from luck - while minute data from
free sources only reaches back ~60 days.
"""
from __future__ import annotations

import csv
import gzip
import itertools
import math
import statistics
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .config import UNIVERSE, CostConfig
from .costs import CostModel

CACHE = Path("data/daily")
START = datetime(2010, 1, 1, tzinfo=timezone.utc)


# ------------------------------------------------------------------ data
@dataclass
class D:
    d: date
    o: float
    h: float
    l: float
    c: float
    v: float


def load_daily(symbol: str, refresh: bool = False) -> list[D]:
    path = CACHE / f"{symbol.replace('^', '_')}.csv.gz"
    if path.exists() and not refresh and path.stat().st_mtime > datetime.now().timestamp() - 20 * 3600:
        with gzip.open(path, "rt") as f:
            return [D(date.fromisoformat(r[0]), *map(float, r[1:])) for r in csv.reader(f)]
    import requests
    r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
                     params={"interval": "1d", "period1": int(START.timestamp()),
                             "period2": int(datetime.now(timezone.utc).timestamp()) + 86400},
                     headers={"User-Agent": "Mozilla/5.0 (research script)"}, timeout=60)
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    from zoneinfo import ZoneInfo
    tz = ZoneInfo("America/New_York")
    out = []
    for i, t in enumerate(res["timestamp"]):
        vals = [q[k][i] for k in ("open", "high", "low", "close")]
        if None in vals or min(vals) <= 0:
            continue
        out.append(D(datetime.fromtimestamp(t, tz).date(), *map(float, vals), float(q["volume"][i] or 0)))
    # drop today's bar if the session is not finished (Yahoo shows a live partial bar)
    now = datetime.now(tz)
    if out and out[-1].d == now.date() and (now.hour, now.minute) < (16, 15):
        out.pop()
    CACHE.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", newline="") as f:
        w = csv.writer(f)
        for b in out:
            w.writerow([b.d.isoformat(), b.o, b.h, b.l, b.c, b.v])
    return out


# ------------------------------------------------------------------ features (only info known at the open)
@dataclass
class F:
    d: date
    o: float
    h: float
    l: float
    c: float
    prev_c: float
    gap: float          # open / prev close - 1
    atr_pct: float      # 14-day ATR as % of prev close
    ret1: float         # prev day close-to-close return
    ibs: float          # prev day (close-low)/(high-low)
    qqq_trend: bool     # QQQ prev close above its 200-day average
    vix: float          # VIX prev close


def features(bars: list[D], qqq: dict[date, bool], vix: dict[date, float]) -> list[F]:
    out = []
    for i in range(16, len(bars)):
        b, p, pp = bars[i], bars[i - 1], bars[i - 2]
        trs = [max(x.h - x.l, abs(x.h - y.c), abs(x.l - y.c)) for y, x in zip(bars[i - 15:i - 1], bars[i - 14:i])]
        rng = p.h - p.l
        out.append(F(b.d, b.o, b.h, b.l, b.c, p.c, b.o / p.c - 1, sum(trs) / len(trs) / p.c,
                     p.c / pp.c - 1, (p.c - p.l) / rng if rng else 0.5,
                     qqq.get(p.d, True), vix.get(p.d, 20.0)))
    return out


def regime_maps() -> tuple[dict, dict]:
    q = load_daily("QQQ")
    trend = {}
    for i in range(200, len(q)):
        trend[q[i].d] = q[i].c > sum(x.c for x in q[i - 199:i + 1]) / 200
    vix = {b.d: b.c for b in load_daily("^VIX")}
    return trend, vix


# ------------------------------------------------------------------ strategy rules
# Each rule sees one day's features and returns (side, stop_dist_pct, target_price|None) or None.
def _regime_ok(f: F, p: dict) -> bool:
    rg = p.get("regime", "all")
    return (rg == "all" or (rg == "calm" and f.vix < 22) or (rg == "stress" and f.vix >= 22)
            or (rg == "uptrend" and f.qqq_trend) or (rg == "downtrend" and not f.qqq_trend))


def gap_fade(f: F, p: dict):
    g = abs(f.gap)
    if not (p["gmin"] <= g <= p["gmax"]) or not _regime_ok(f, p):
        return None
    side = -1 if f.gap > 0 else 1
    return side, (f.atr_pct * p["stop_atr"]) if p["stop_atr"] else None, f.prev_c


def gap_go(f: F, p: dict):
    if abs(f.gap) < p["gmin"] or not _regime_ok(f, p):
        return None
    return (1 if f.gap > 0 else -1), (f.atr_pct * p["stop_atr"]) if p["stop_atr"] else None, None


def reversal(f: F, p: dict):
    if not _regime_ok(f, p):
        return None
    if f.ret1 < -p["k"] * f.atr_pct and (not p["ibs"] or f.ibs < 0.25):
        return 1, f.atr_pct * p["stop_atr"], None
    if p["both"] and f.ret1 > p["k"] * f.atr_pct and (not p["ibs"] or f.ibs > 0.75):
        return -1, f.atr_pct * p["stop_atr"], None
    return None


def drift(f: F, p: dict):
    if not _regime_ok(f, p):
        return None
    return 1, (f.atr_pct * p["stop_atr"]) if p["stop_atr"] else None, None




def combos(grid: dict) -> list[dict]:
    ks = list(grid)
    return [dict(zip(ks, v)) for v in itertools.product(*(grid[k] for k in ks))]


# ------------------------------------------------------------------ simulation
@dataclass
class LabTrade:
    d: date
    symbol: str
    side: int
    weight: float
    ret: float          # net return on the position, after all costs
    orders: int = 1
    end_weight: float = 0.0


def simulate(feats: dict[str, list[F]], rule, p: dict, costs: CostConfig, equity: float = 100_000,
             risk: float = 0.005, cap: float = 0.25, cost_mult: float = 1.0) -> list[LabTrade]:
    """Day trade: market-on-open entry, stop (market) / target (limit) inside the day,
    otherwise market-on-close exit.  Worst case assumed when stop and target share a day."""
    cm = CostModel(costs)
    slip = (costs.half_spread_bps + costs.slippage_bps) / 10_000 * cost_mult      # stop orders
    auc = costs.auction_slippage_bps / 10_000 * cost_mult                         # MOO / MOC
    out = []
    for sym, fs in feats.items():
        for f in fs:
            sig = rule(f, p)
            if sig is None:
                continue
            side, stop_pct, target = sig
            w = cap if stop_pct is None else min(cap, risk / max(stop_pct, 0.002))
            entry = f.o * (1 + side * auc)
            hit_stop = False
            if stop_pct is not None:
                stop = entry * (1 - side * max(stop_pct, 0.002))
                hit_stop = f.l <= stop if side > 0 else f.h >= stop
            hit_tgt = target is not None and (f.h >= target if side > 0 else f.l <= target) \
                and (target - entry) * side > 0
            if hit_stop:
                exit_ = stop * (1 - side * slip)
            elif hit_tgt:
                exit_ = target
            else:
                exit_ = f.c * (1 - side * auc)
            qty = max(1, int(equity * w / f.o))
            fees = (cm.fees(qty, entry, is_sell=side < 0) + cm.fees(qty, exit_, is_sell=side > 0)) * cost_mult
            out.append(LabTrade(f.d, sym, side, w, side * (exit_ / entry - 1) - fees / (qty * entry)))
    return out


def sim_overnight(feats: dict[str, list[F]], p: dict, costs: CostConfig, cost_mult: float = 1.0,
                  equity: float = 100_000) -> list[LabTrade]:
    """NOT a day trade: buy market-on-close, sell market-on-open next morning."""
    cm = CostModel(costs)
    auc = costs.auction_slippage_bps / 10_000 * cost_mult
    syms = ["QQQ"] if p["universe"] == "QQQ" else list(feats)
    out = []
    for sym in syms:
        fs = feats[sym]
        for a, b in zip(fs, fs[1:]):
            # Pre-submit MOC using only the regime known before this session.
            if p["regime"] == "uptrend" and not a.qqq_trend:
                continue
            if p["regime"] == "calm" and a.vix >= 22:
                continue
            w = 1.0 / len(syms)
            entry, exit_ = a.c * (1 + auc), b.o * (1 - auc)
            qty = max(1, int(equity * w / entry))
            fees = (cm.fees(qty, entry, False) + cm.fees(qty, exit_, True)) * cost_mult
            out.append(LabTrade(b.d, sym, 1, w, exit_ / entry - 1 - fees / (qty * entry)))
    return out


HOLD = {"TRENDHOLD", "VOLTARGET"}


def hold_day(b, target, previous, costs, mult=1., equity=100_000):
    """Prior holdings earn the gap. A precommitted allocation fills at the next open.
    Fractional target weights, whole-share fee proxy, cash yield zero.
    """
    overnight = 1 + previous * b.gap
    drifted = previous * (1+b.gap) / overnight
    if target == previous:  # no rebalance order when inside the band
        target = drifted
    change = target - drifted
    traded = abs(change) > 1e-9
    friction = 0.
    if traded:
        qty = max(1, round(abs(change)*overnight*equity/b.o))
        friction = mult * (abs(change)*overnight*costs.auction_slippage_bps/10000
                           + CostModel(costs).fees(qty,b.o,change<0)/equity)
    capital = overnight - friction
    end = capital * (1 + target*(b.c/b.o-1))
    weight = capital * target * b.c/b.o / end
    side = (1 if change > 0 else -1) if traded else 0
    return LabTrade(b.d, "QQQ", side, 1., end-1, int(traded), weight)


def simulate_hold(feats, p, costs, cost_mult=1., equity=100_000, start=None, previous=0.):
    closes, rets, out = [], [], []
    for b in feats["QQQ"]:
        closes.append(b.prev_c)
        if len(closes)>1:
            rets.append(closes[-1]/closes[-2]-1)
        if start and b.d < start:
            continue
        if "ma" in p:
            n = p["ma"]
            if len(closes)<n:
                continue
            ma = sum(closes[-n:])/n
            threshold = ma*(1-p["buffer"] if previous else 1+p["buffer"])
            target = float(b.prev_c > threshold)
        else:
            n = p["lookback"]
            if len(rets)<max(200,n):
                continue
            rv = statistics.pstdev(rets[-n:])*math.sqrt(252)
            target = min(1., p["target"]/rv) if rv else 1.
            if abs(target-previous)<.1:
                target = previous
            if p["trend"] and b.prev_c < sum(closes[-200:])/200:
                target = 0.
        t = hold_day(b,target,previous,costs,cost_mult,equity)
        previous = t.end_weight
        out.append(t)
    return out


sim_trend_hold = sim_vol_target = simulate_hold


def _wrap(rule):
    return lambda feats, p, costs, cost_mult=1.0: simulate(feats, rule, p, costs, cost_mult=cost_mult)


FAMILIES = {
    "GAPFADE": (_wrap(gap_fade), {"gmin": [0.003, 0.006, 0.01], "gmax": [0.02, 0.04], "stop_atr": [0.5, 1.0, None],
                           "regime": ["all", "calm", "uptrend"]}),
    "GAPGO": (_wrap(gap_go), {"gmin": [0.02, 0.03, 0.05], "stop_atr": [0.5, 1.0, None], "regime": ["all", "calm"]}),
    "REVERSAL": (_wrap(reversal), {"k": [1.0, 1.5, 2.0], "ibs": [True, False], "stop_atr": [0.5, 1.0],
                            "both": [False, True], "regime": ["all", "uptrend"]}),
    "DRIFT": (_wrap(drift), {"stop_atr": [0, 0.5], "regime": ["all", "uptrend", "calm"]}),   # intraday benchmark
    # --- not day trades, tested because the data says that is where these stocks earn ---
    "OVERNIGHT": (sim_overnight, {"universe": ["QQQ", "all"], "regime": ["all", "uptrend", "calm"]}),
    "TRENDHOLD": (sim_trend_hold, {"ma": [100, 200], "buffer": [0.0, 0.02]}),
    "VOLTARGET": (sim_vol_target, {"target": [0.12, 0.16, 0.20], "lookback": [20, 60], "trend": [False, True]}),
}
DAY_TRADE = {"GAPFADE", "GAPGO", "REVERSAL", "DRIFT"}


def daily_returns(trades: list[LabTrade], days: list[date]) -> list[float]:
    by: dict[date, list[LabTrade]] = {}
    for t in trades:
        by.setdefault(t.d, []).append(t)
    out = []
    for d in days:
        ts = by.get(d, [])
        gross = sum(t.weight for t in ts)
        scale = 1.0 / gross if gross > 1.0 else 1.0     # never more than 1x equity in total
        out.append(sum(t.weight * scale * t.ret for t in ts))
    return out


def stats(rets: list[float], trades: int | None = None) -> dict:
    n = len(rets)
    if n < 2:
        return {"days": n, "sharpe": 0.0, "t": 0.0, "cagr_pct": 0.0, "maxdd_pct": 0.0, "trades": trades or 0}
    m, sd = statistics.fmean(rets), statistics.pstdev(rets) or 1e-12
    eq, peak, mdd = 1.0, 1.0, 0.0
    for r in rets:
        eq *= 1 + r
        peak = max(peak, eq)
        mdd = max(mdd, 1 - eq / peak)
    years = n / 252
    return {"days": n, "trades": trades, "sharpe": round(m / sd * math.sqrt(252), 2),
            "t": round(m / sd * math.sqrt(n), 2), "cagr_pct": round((eq ** (1 / years) - 1) * 100, 2),
            "maxdd_pct": round(mdd * 100, 1), "avg_daily_pct": round(m * 100, 4)}


# ------------------------------------------------------------------ walk-forward
def walk_forward(family: str, feats: dict[str, list[F]], train_years: int = 4,
                 costs: CostConfig | None = None, log=print) -> dict:
    costs = costs or CostConfig()
    simf, grid = FAMILIES[family]
    all_days = sorted({f.d for fs in feats.values() for f in fs})
    years = sorted({d.year for d in all_days})
    grid_list = combos(grid)
    # pre-compute every combo once over the full history, then slice by year
    per_combo = {}
    for i, p in enumerate(grid_list):
        per_combo[i] = simf(feats, p, costs)
    oos_rets, oos_dates, oos_trades, folds, all_combo_oos = [], [], [], [], []
    for ty in years[train_years:]:
        train_days = [d for d in all_days if ty - train_years <= d.year < ty]
        test_days = [d for d in all_days if d.year == ty]
        best, best_s = None, -1e9
        for i in per_combo:
            trs = [t for t in per_combo[i] if ty - train_years <= t.d.year < ty]
            if len([t for t in trs if t.weight]) < 40:
                continue
            s = stats(daily_returns(trs, train_days))["sharpe"]
            if s > best_s:
                best, best_s = i, s
        if best is None:
            continue
        if family in HOLD:
            prior = oos_trades[-1].end_weight if oos_trades else 0.
            test_tr = simf({"QQQ": [b for b in feats["QQQ"] if b.d.year <= ty]},
                           grid_list[best], costs, start=test_days[0], previous=prior)
        else:
            test_tr = [t for t in per_combo[best] if t.d.year == ty]
        r = daily_returns(test_tr, test_days)
        oos_rets += r
        oos_dates += test_days
        oos_trades += test_tr
        st = stats(r, sum(t.orders for t in test_tr))
        folds.append({"year": ty, "params": grid_list[best], "train_sharpe": best_s,
                      "test_sharpe": st["sharpe"], "test_return_pct": round((math.prod(1 + x for x in r) - 1) * 100, 2),
                      "trades": sum(t.orders for t in test_tr)})
        log(f"  {family} {ty}: {grid_list[best]} train SR {best_s:.2f} -> test SR {st['sharpe']:.2f}, "
            f"{folds[-1]['test_return_pct']:+.1f}%, {sum(t.orders for t in test_tr)} trades")
        # robustness: how do ALL parameter choices do in this unseen year?
        all_combo_oos.append(statistics.median(
            stats(daily_returns([t for t in per_combo[i] if t.d.year == ty], test_days))["sharpe"]
            for i in per_combo))
    oos = stats(oos_rets, sum(t.orders for t in oos_trades))
    # stress: same chosen parameters with double costs
    stressed = []
    prior = 0.
    for fo in folds:
        p = fo["params"]
        if family in HOLD:
            tr = simf({"QQQ": [b for b in feats["QQQ"] if b.d.year <= fo["year"]]},
                      p, costs, 2., start=date(fo["year"],1,1), previous=prior)
            prior = tr[-1].end_weight
        else:
            tr = [t for t in simf(feats, p, costs, cost_mult=2.0) if t.d.year == fo["year"]]
        stressed += daily_returns(tr, [d for d in all_days if d.year == fo["year"]])
    st2 = stats(stressed, None)
    robust = statistics.median(all_combo_oos) if all_combo_oos else 0.0
    # parameters for trading from now on: best over the most recent `train_years` of data
    last = all_days[-1]
    recent_days = [d for d in all_days if d > last - timedelta(days=365 * train_years)]
    cur, cur_s = None, -1e9
    for i in per_combo:
        trs = [t for t in per_combo[i] if t.d > recent_days[0] - timedelta(days=1)]
        if len([t for t in trs if t.weight]) < 40:
            continue
        sh = stats(daily_returns(trs, recent_days))["sharpe"]
        if sh > cur_s:
            cur, cur_s = i, sh
    eq, curve = 1.0, []
    for d, r in zip(oos_dates, oos_rets):
        eq *= 1 + r
        curve.append((d.isoformat(), round(eq, 5)))
    return {"family": family, "oos": oos, "oos_curve": curve[::5] + curve[-1:],
            "current_params": grid_list[cur] if cur is not None else None, "oos_2x_costs": st2, "median_param_oos_sharpe": round(robust, 2),
            "positive_years": sum(1 for f in folds if f["test_return_pct"] > 0), "years": len(folds),
            "folds": folds, "verdict": verdict(oos, st2, robust, family),
            "day_trade": family in DAY_TRADE}


def verdict(oos: dict, stressed: dict, robust: float, family: str) -> str:
    if family == "DRIFT":
        return "BENCHMARK"
    if family in {"GAPFADE", "GAPGO"}:
        return "RETIRED"  # impossible to observe the gap and enter the same opening cross
    # Operational triage only. See research/codex for the separate multiple-test screen.
    if oos["t"] >= 2.5 and stressed["sharpe"] > 0.3 and robust > 0:
        return "LIVE"
    if oos["t"] >= 1.5 and stressed["sharpe"] > 0 and robust > -0.2:
        return "PROBATION"
    return "RETIRED"


def run_lab(symbols: list[str] | None = None, log=print) -> dict:
    symbols = symbols or UNIVERSE
    trend, vix = regime_maps()
    feats = {s: features(load_daily(s), trend, vix) for s in symbols}
    log(f"loaded {sum(len(v) for v in feats.values())} symbol-days, "
        f"{min(f.d for v in feats.values() for f in v)} .. {max(f.d for v in feats.values() for f in v)}")
    results = {}
    for fam in FAMILIES:
        log(f"\n== {fam} ==")
        results[fam] = walk_forward(fam, feats, log=log)
        o = results[fam]["oos"]
        log(f"  OOS: Sharpe {o['sharpe']}, t {o['t']}, CAGR {o['cagr_pct']}%, maxDD {o['maxdd_pct']}%, "
            f"trades {o['trades']} | 2x costs SR {results[fam]['oos_2x_costs']['sharpe']} | "
            f"median-param SR {results[fam]['median_param_oos_sharpe']} -> {results[fam]['verdict']}")
    try:
        from .lab_intraday import run_lab_h
        results.update(run_lab_h(symbols, log=log))
    except Exception as e:                      # hourly data unavailable: daily lab still stands
        log(f"intraday lab skipped: {e}")
    return results
