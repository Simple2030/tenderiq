"""All tunable parameters in one place."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import time

UNIVERSE = ["QQQ", "NVDA", "TSLA", "AMD", "AAPL", "MSFT", "META", "AMZN", "AVGO", "GOOGL"]


@dataclass
class CostConfig:
    # Broker commission (modelled on a per-share "fixed" plan, e.g. IBKR Pro Fixed)
    commission_per_share: float = 0.005
    commission_min: float = 1.00
    commission_max_pct: float = 0.01          # cap: 1% of trade value
    # Regulatory fees, charged on sells only (shorts opening and longs closing)
    sec_fee_rate: float = 0.0000278           # $27.80 per $1M sold
    finra_taf_per_share: float = 0.000166
    finra_taf_max: float = 8.30
    # Execution friction
    slippage_bps: float = 2.0                 # market/stop orders, per side
    half_spread_bps: float = 1.0              # paid crossing the spread, per side


@dataclass
class RiskConfig:
    starting_equity: float = 100_000.0
    risk_per_trade_pct: float = 0.005         # 0.5% of equity lost if the stop is hit
    max_position_pct: float = 0.25            # one position <= 25% of equity
    max_gross_exposure: float = 2.0           # sum of positions <= 2x equity (intraday margin)
    max_open_positions: int = 4
    max_trades_per_day: int = 12
    daily_loss_limit_pct: float = 0.02        # -2%: flatten and stop for the day
    daily_profit_target_pct: float = 0.03     # +3%: flatten and stop (target reached)
    no_new_entries_after: time = time(15, 30)
    flatten_at: time = time(15, 55)


@dataclass
class StrategyConfig:
    opening_range_minutes: int = 15
    min_rel_volume: float = 1.2               # breakout bar volume vs. opening-range average
    reward_risk: float = 2.0                  # take profit at 2R
    breakeven_at_r: float = 1.0               # move stop to entry after +1R
    min_stop_pct: float = 0.003
    max_stop_pct: float = 0.015
    max_entries_per_symbol: int = 2
    allow_shorts: bool = True


@dataclass
class Config:
    universe: list[str] = field(default_factory=lambda: list(UNIVERSE))
    costs: CostConfig = field(default_factory=CostConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
