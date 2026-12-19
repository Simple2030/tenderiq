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


# One registry for every cost assumption on the desk. A result is comparable with another
# only when both name the same profile; `execution.compare` prints the gap between them.
PROFILES = {
    # The original research default: fixed per-share plan, 1 bp half-spread, 2 bp slippage a side.
    "fixed-conservative": CostConfig(),
    # IBKR Pro tiered, first 300k shares a month. Venue and clearing fees are added in execution.leg.
    "ibkr-tiered": CostConfig(
        commission_per_share=0.0035,
        commission_min=0.35,
        sec_fee_rate=0.0000206,
        finra_taf_per_share=0.0,
        finra_taf_max=0.0,
    ),
}


def profile(name: str) -> CostModel:
    return CostModel(PROFILES[name])
