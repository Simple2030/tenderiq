"""Position sizing and daily guard-rails."""
from __future__ import annotations

import math
from datetime import datetime

from .config import RiskConfig
from .models import Signal


class RiskManager:
    def __init__(self, cfg: RiskConfig):
        self.cfg = cfg
        self.day = None
        self.day_start_equity = cfg.starting_equity
        self.trades_today = 0
        self.halted: str | None = None

    def new_day(self, day, equity: float) -> None:
        self.day = day
        self.day_start_equity = equity
        self.trades_today = 0
        self.halted = None

    def day_pnl_pct(self, equity: float) -> float:
        return equity / self.day_start_equity - 1

    def check_halt(self, equity: float) -> str | None:
        """Returns a reason string the first time a daily limit is breached."""
        if self.halted:
            return None
        pnl = self.day_pnl_pct(equity)
        if pnl <= -self.cfg.daily_loss_limit_pct:
            self.halted = f"daily loss limit {pnl:.2%}"
            return self.halted
        if pnl >= self.cfg.daily_profit_target_pct:
            self.halted = f"daily target reached {pnl:+.2%}"
            return self.halted
        return None

    def size(self, signal: Signal, price: float, equity: float, gross: float,
             open_positions: int, ts: datetime, weight: float = 1.0) -> tuple[int, str]:
        c = self.cfg
        if self.halted:
            return 0, f"halted ({self.halted})"
        if ts.time() >= c.no_new_entries_after and not signal.late_entry_ok:
            return 0, "too late in session"
        if self.trades_today >= c.max_trades_per_day:
            return 0, "max trades per day"
        if open_positions >= c.max_open_positions:
            return 0, "max open positions"
        risk_per_share = abs(price - signal.stop)
        if risk_per_share <= 0:
            return 0, "invalid stop"
        qty = math.floor(equity * c.risk_per_trade_pct * weight / risk_per_share)
        qty = min(qty, math.floor(equity * c.max_position_pct / price))
        room = equity * c.max_gross_exposure - gross
        qty = min(qty, math.floor(max(room, 0) / price))
        if qty <= 0:
            return 0, "no buying power"
        self.trades_today += 1
        return qty, "ok"
