"""Walk-forward research: the honest way to tune a strategy.

For every fold:  choose parameters on the TRAIN days only -> trade them, untouched,
on the following TEST days.  Only the test-day results are reported, so the score
reflects what the system would have done without knowing the future.
"""
from __future__ import annotations

import itertools
import math
from dataclasses import replace

from .allocator import Allocator
from .config import Config
from .engine import Engine
from .strategies import (IMOMParams, IntradayMomentum, ORB, ORBParams, VWAPRevParams, VWAPReversion)

GRIDS = {
    "ORB": (ORB, ORBParams, {"minutes": [5, 15], "min_rel_volume": [1.0, 1.5, 2.0],
                             "stop_atr": [0.05, 0.10, 0.20], "reward_risk": [None, 2.0]}),
    "IMOM": (IntradayMomentum, IMOMParams, {"threshold": [0.001, 0.002, 0.004], "stop_pct": [0.003, 0.006]}),
    "VWAPREV": (VWAPReversion, VWAPRevParams, {"stretch_atr": [0.25, 0.35, 0.5], "stop_mult": [0.5, 1.0],
                                              "max_market_move": [0.003, 0.006]}),
}


def _combos(grid: dict) -> list[dict]:
    keys = list(grid)
    return [dict(zip(keys, v)) for v in itertools.product(*(grid[k] for k in keys))]


def _run(cfg: Config, strat, warm_days, trade_days) -> Engine:
    eng = Engine(cfg, strategies=[strat], allocator=Allocator())
    for day in warm_days:
        for batch in day:
            for b in batch:
                eng.warmup(b)
    eng.run(b for day in trade_days for b in day)
    return eng


def score(trades, min_trades: int = 8) -> float:
    """t-statistic of mean R: rewards consistency, punishes few or noisy trades."""
    n = len(trades)
    if n < min_trades:
        return -1e9
    rs = [t.r_multiple for t in trades]
    m = sum(rs) / n
    sd = math.sqrt(sum((r - m) ** 2 for r in rs) / (n - 1)) or 1e-9
    return m / sd * math.sqrt(n)


def walk_forward(days, strategy: str, train: int = 20, test: int = 5, warm: int = 15,
                 cfg: Config | None = None, log=print) -> dict:
    cls, pcls, grid = GRIDS[strategy]
    base = cfg or Config()
    cfg = replace(base, strategy=replace(base.strategy, learning=False, enabled=(strategy,)))
    folds, oos_trades = [], []
    i = warm + train
    while i + test <= len(days):
        tr = days[i - train:i]
        best, best_s = None, -1e18
        for p in _combos(grid):
            e = _run(cfg, cls(pcls(**p)), days[i - train - warm:i - train], tr)
            s = score(e.broker.trades)
            if s > best_s:
                best, best_s = p, s
        te = _run(cfg, cls(pcls(**best)), days[i - warm:i], days[i:i + test])
        t_r = [t.r_multiple for t in te.broker.trades]
        folds.append({"test_from": str(days[i][0][0].ts.date()), "params": best, "train_score": round(best_s, 2),
                      "test_trades": len(t_r), "test_pnl": round(sum(t.net_pnl for t in te.broker.trades), 2),
                      "test_avg_r": round(sum(t_r) / len(t_r), 3) if t_r else 0.0})
        log(f"  {strategy} fold {folds[-1]['test_from']}: {best} -> {folds[-1]['test_trades']} trades, "
            f"avg {folds[-1]['test_avg_r']:+.3f}R, ${folds[-1]['test_pnl']:,.0f}")
        oos_trades += te.broker.trades
        i += test
    n = len(oos_trades)
    wins = sum(t.net_pnl for t in oos_trades if t.net_pnl > 0)
    losses = -sum(t.net_pnl for t in oos_trades if t.net_pnl <= 0)
    return {"strategy": strategy, "folds": folds, "oos_trades": n,
            "oos_net_pnl": round(sum(t.net_pnl for t in oos_trades), 2),
            "oos_avg_r": round(sum(t.r_multiple for t in oos_trades) / n, 3) if n else 0.0,
            "oos_profit_factor": round(wins / losses, 2) if losses else None,
            "oos_t_stat": round(score(oos_trades, 2), 2) if n > 2 else None,
            "verdict": verdict(oos_trades)}


def verdict(trades) -> str:
    n = len(trades)
    if n < 30:
        return "not enough trades to judge"
    t = score(trades, 2)
    if t > 2.0:
        return "PASS: positive out-of-sample edge (t>2)"
    if t > 0.5:
        return "PROMISING: positive but not yet significant - collect more data"
    return "FAIL: no out-of-sample edge after costs - do not trade"
