"""Transaction-cost model: commission, regulatory fees, spread and slippage."""
from __future__ import annotations

from .config import CostConfig


class CostModel:
    def __init__(self, cfg: CostConfig):
        self.cfg = cfg

    def commission(self, qty: int, price: float) -> float:
        c = self.cfg
        raw = max(c.commission_min, qty * c.commission_per_share)
        return min(raw, qty * price * c.commission_max_pct)

    def regulatory(self, qty: int, price: float, is_sell: bool) -> float:
        if not is_sell:
            return 0.0
        c = self.cfg
        sec = qty * price * c.sec_fee_rate
        taf = min(qty * c.finra_taf_per_share, c.finra_taf_max)
        return sec + taf

    def fees(self, qty: int, price: float, is_sell: bool) -> float:
        return self.commission(qty, price) + self.regulatory(qty, price, is_sell)

    def fill_price(self, ref_price: float, is_buy: bool, aggressive: bool = True) -> float:
        """Price actually obtained. Market/stop orders pay spread + slippage;
        resting limit orders (profit targets) fill at the limit."""
        if not aggressive:
            return ref_price
        bps = self.cfg.half_spread_bps + self.cfg.slippage_bps
        adj = ref_price * bps / 10_000
        return ref_price + adj if is_buy else ref_price - adj
