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
    auction_slippage_bps: float = 1.0         # market-on-open / market-on-close: no spread, small impact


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
    breakeven_at_r: float = 1.0               # target-based trades: stop to entry after +1R
    learning: bool = True                     # adaptive risk per strategy (allocator.py)
    enabled: tuple = ("ORB", "IMOM", "VWAPREV")


@dataclass
class Config:
    universe: list[str] = field(default_factory=lambda: list(UNIVERSE))
    costs: CostConfig = field(default_factory=CostConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
