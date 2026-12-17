from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class Side(str, Enum):
    LONG = "long"
    SHORT = "short"


@dataclass(frozen=True)
class Bar:
    symbol: str
    ts: datetime          # bar START time, US/Eastern, timezone-aware
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass
class Signal:
    symbol: str
    side: Side
    stop: float
    target: float | None          # None = no profit target (exit by stop, time or end of day)
    reason: str
    reward_risk: float | None = 2.0
    strategy: str = "ORB"
    late_entry_ok: bool = False   # may enter after the normal no-new-entries cut-off


@dataclass
class Position:
    symbol: str
    side: Side
    qty: int
    entry_price: float
    entry_ts: datetime
    stop: float
    target: float | None
    initial_risk: float           # per share
    reason: str
    strategy: str = "ORB"
    entry_costs: float = 0.0
    last_price: float = 0.0

    @property
    def sign(self) -> int:
        return 1 if self.side is Side.LONG else -1

    def unrealized(self) -> float:
        return self.sign * (self.last_price - self.entry_price) * self.qty


@dataclass
class Trade:
    symbol: str
    side: Side
    qty: int
    entry_ts: datetime
    entry_price: float
    exit_ts: datetime
    exit_price: float
    gross_pnl: float
    costs: float
    net_pnl: float
    r_multiple: float
    reason: str
    exit_reason: str
    strategy: str = "ORB"
    extra: dict = field(default_factory=dict)
