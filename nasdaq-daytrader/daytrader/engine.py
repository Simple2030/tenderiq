"""Event loop that wires data -> strategy -> risk -> broker -> journal."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Iterable

from .broker import PaperBroker
from .config import Config
from .costs import CostModel
from .models import Bar, Side, Trade
from .risk import RiskManager
from .allocator import Allocator
from .state import MarketState
from .strategies import Strategy, default_strategies

log = logging.getLogger("daytrader")


class Engine:
    def __init__(self, cfg: Config, mirror=None, strategies: list[Strategy] | None = None,
                 allocator: Allocator | None = None):
        self.cfg = cfg
        self.broker = PaperBroker(cfg.risk.starting_equity, CostModel(cfg.costs), mirror=mirror)
        self.risk = RiskManager(cfg.risk)
        self.market = MarketState()
        self.strategies = [x for x in (strategies or default_strategies()) if x.name in cfg.strategy.enabled]
        self.allocator = allocator or Allocator()
        self.equity_curve: list[tuple[datetime, float]] = []
        self.events: list[dict] = []
        self.daily: list[dict] = []
        self._day = None
        self._flattened = False

    # ---------- helpers ----------
    def _event(self, ts: datetime, kind: str, msg: str) -> None:
        self.events.append({"ts": ts.isoformat(), "kind": kind, "msg": msg})
        log.info("%s %-8s %s", ts.strftime("%Y-%m-%d %H:%M"), kind, msg)

    def _record_trades(self, trades: Iterable[Trade]) -> None:
        for t in trades:
            if self.cfg.strategy.learning:
                self.allocator.update(t.strategy, t.r_multiple)
            self._event(t.exit_ts, "EXIT", f"[{t.strategy}] {t.symbol} {t.side.value} x{t.qty} @ {t.exit_price:.2f} "
                        f"[{t.exit_reason}] net ${t.net_pnl:,.2f} ({t.r_multiple:+.2f}R, costs ${t.costs:.2f})")

    def _start_day(self, ts: datetime) -> None:
        if self._day is not None:
            self._close_day()
        self._day = ts.date()
        self._flattened = False
        self.risk.new_day(self._day, self.broker.equity())
        self._trade_idx_start = len(self.broker.trades)
        self._cost_start = self.broker.total_costs
        self._event(ts, "DAY", f"session start, equity ${self.broker.equity():,.2f}")

    def _close_day(self) -> None:
        trades = self.broker.trades[self._trade_idx_start:]
        eq = self.broker.equity()
        wins = [t for t in trades if t.net_pnl > 0]
        self.daily.append({
            "date": self._day.isoformat(),
            "start_equity": round(self.risk.day_start_equity, 2),
            "end_equity": round(eq, 2),
            "pnl": round(eq - self.risk.day_start_equity, 2),
            "pnl_pct": round(self.risk.day_pnl_pct(eq) * 100, 3),
            "trades": len(trades),
            "win_rate": round(len(wins) / len(trades) * 100, 1) if trades else 0.0,
            "costs": round(self.broker.total_costs - self._cost_start, 2),
            "hit_3pct_target": self.risk.day_pnl_pct(eq) >= self.cfg.risk.daily_profit_target_pct - 1e-9,
            "halt": self.risk.halted or "",
        })

    # ---------- main entry points ----------
    def on_bar(self, bar: Bar) -> None:
        if self._day != bar.ts.date():
            self._start_day(bar.ts)
        self.market.update(bar)
        if self._flattened:
            return
        self._record_trades(self.broker.on_bar(bar))

        pos = self.broker.positions.get(bar.symbol)
        if pos is not None and pos.target is not None and pos.stop != pos.entry_price:
            if pos.sign * (bar.close - pos.entry_price) >= self.cfg.strategy.breakeven_at_r * pos.initial_risk:
                self.broker.move_stop(bar.symbol, pos.entry_price)
                self._event(bar.ts, "STOP->BE", f"{bar.symbol} stop moved to breakeven {pos.entry_price:.2f}")

        for strat in self.strategies:
            has_pos = bar.symbol in self.broker.positions or bar.symbol in self.broker.pending
            sig = strat.on_bar(bar, self.market, has_pos)
            if sig is None:
                continue
            w = self.allocator.weight(sig.strategy) if self.cfg.strategy.learning else 1.0
            qty, why = self.risk.size(sig, bar.close, self.broker.equity(), self.broker.gross_exposure(),
                                      len(self.broker.positions) + len(self.broker.pending), bar.ts, w)
            if qty <= 0:
                self._event(bar.ts, "SKIP", f"[{sig.strategy}] {sig.symbol} {sig.side.value}: {why}")
                continue
            self.broker.submit_entry(sig, qty, bar.ts)
            self._event(bar.ts, "ENTRY", f"[{sig.strategy} w={w:.2f}] {sig.symbol} {sig.side.value} x{qty} "
                        f"stop {sig.stop:.2f} | {sig.reason}")

    def warmup(self, bar: Bar) -> None:
        """Feed a past bar to the strategy only (opening range / VWAP), no trading."""
        if self._day != bar.ts.date():
            self._start_day(bar.ts)
        self.market.update(bar)
        for strat in self.strategies:
            strat.on_bar(bar, self.market, True)

    def on_minute_end(self, ts: datetime) -> None:
        if self._flattened or self._day is None:
            return
        eq = self.broker.equity()
        self.equity_curve.append((ts, eq))
        reason = self.risk.check_halt(eq)
        if reason:
            self._event(ts, "HALT", reason + " -> flatten all, no more trades today")
            self._record_trades(self.broker.close_all(ts, "daily-limit"))
            self._flattened = True
        elif ts.time() >= self.cfg.risk.flatten_at:
            self._event(ts, "FLAT", "end of day -> flatten all positions")
            self._record_trades(self.broker.close_all(ts, "eod"))
            self._flattened = True

    def run(self, minute_batches: Iterable[list[Bar]]) -> None:
        for batch in minute_batches:
            for bar in batch:
                self.on_bar(bar)
            if batch:
                self.on_minute_end(batch[0].ts)
        if self._day is not None:
            if self.broker.positions:
                self._record_trades(self.broker.close_all(self.equity_curve[-1][0], "eod"))
            self._close_day()
