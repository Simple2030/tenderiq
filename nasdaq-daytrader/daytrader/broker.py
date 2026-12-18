"""Simulated broker: holds the ledger and fills orders against incoming bars.

Rules that keep the simulation honest:
* An entry decided on a bar's close fills at the NEXT bar's open (no look-ahead).
* Stops fill at the stop price, or at the open if price gapped through it.
* If stop and target are both inside one bar, we assume the stop hit first.
* Every fill pays commission, SEC/FINRA fees on sells, spread and slippage.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .costs import CostModel
from .models import Bar, Position, Side, Signal, Trade


@dataclass
class PendingEntry:
    signal: Signal
    qty: int
    created: datetime


class PaperBroker:
    def __init__(self, starting_cash: float, costs: CostModel, mirror=None):
        self.cash = starting_cash
        self.costs = costs
        self.positions: dict[str, Position] = {}
        self.pending: dict[str, PendingEntry] = {}
        self.trades: list[Trade] = []
        self.total_costs = 0.0      # commissions + regulatory fees
        self.total_slippage = 0.0   # spread + slippage paid inside fill prices
        self.mirror = mirror  # optional AlpacaMirror that copies orders to a real paper account

    # ---------- account ----------
    def equity(self) -> float:
        return self.cash + sum(p.sign * p.last_price * p.qty for p in self.positions.values())

    def gross_exposure(self) -> float:
        return sum(p.last_price * p.qty for p in self.positions.values())

    # ---------- orders ----------
    def submit_entry(self, signal: Signal, qty: int, ts: datetime) -> None:
        if qty > 0 and signal.symbol not in self.positions:
            self.pending[signal.symbol] = PendingEntry(signal, qty, ts)

    def on_bar(self, bar: Bar) -> list[Trade]:
        """Process one bar: fill pending entry at open, then check exits."""
        closed: list[Trade] = []
        pe = self.pending.pop(bar.symbol, None)
        if pe is not None:
            self._fill_entry(pe, bar)
        pos = self.positions.get(bar.symbol)
        if pos is not None:
            t = self._check_exits(pos, bar)
            if t:
                closed.append(t)
            else:
                pos.last_price = bar.close
        return closed

    def _fill_entry(self, pe: PendingEntry, bar: Bar) -> None:
        s = pe.signal
        is_buy = s.side is Side.LONG
        price = self.costs.fill_price(bar.open, is_buy)
        slip = abs(price - bar.open) * pe.qty
        # Re-anchor stop/target to the real fill so the planned R is preserved.
        risk = (price - s.stop) if is_buy else (s.stop - price)
        if risk <= 0:
            return  # gapped beyond the stop: skip the trade
        fees = self.costs.fees(pe.qty, price, is_sell=not is_buy)
        sign = 1 if is_buy else -1
        self.cash -= sign * price * pe.qty + fees
        self.total_costs += fees
        self.total_slippage += slip
        if s.reward_risk:            # keep planned R:R relative to the real fill
            target = price + sign * s.reward_risk * risk
        else:
            target = s.target            # fixed level (e.g. VWAP) or None
            if target is not None and sign * (target - price) <= 0:
                self.cash += sign * price * pe.qty + fees   # target already passed: cancel
                self.total_costs -= fees
                self.total_slippage -= slip
                return
        self.positions[s.symbol] = Position(
            symbol=s.symbol, side=s.side, qty=pe.qty, entry_price=price, entry_ts=bar.ts,
            stop=s.stop, target=target, initial_risk=risk, reason=s.reason, strategy=s.strategy,
            entry_costs=fees, last_price=bar.close,
        )
        if self.mirror:
            self.mirror.submit(s.symbol, pe.qty, "buy" if is_buy else "sell")

    def _check_exits(self, pos: Position, bar: Bar) -> Trade | None:
        long = pos.side is Side.LONG
        stop_hit = bar.low <= pos.stop if long else bar.high >= pos.stop
        target_hit = pos.target is not None and (bar.high >= pos.target if long else bar.low <= pos.target)
        if stop_hit:
            ref = min(pos.stop, bar.open) if long else max(pos.stop, bar.open)
            return self._close(pos, ref, bar.ts, "stop" if pos.stop != pos.entry_price else "breakeven", aggressive=True)
        if target_hit:
            ref = max(pos.target, bar.open) if long else min(pos.target, bar.open)
            return self._close(pos, ref, bar.ts, "target", aggressive=False)
        return None

    def move_stop(self, symbol: str, new_stop: float) -> None:
        if symbol in self.positions:
            self.positions[symbol].stop = new_stop

    def close_position(self, symbol: str, ref_price: float, ts: datetime, reason: str) -> Trade | None:
        self.pending.pop(symbol, None)
        pos = self.positions.get(symbol)
        return self._close(pos, ref_price, ts, reason, aggressive=True) if pos else None

    def close_all(self, ts: datetime, reason: str) -> list[Trade]:
        self.pending.clear()
        return [self._close(p, p.last_price, ts, reason, aggressive=True) for p in list(self.positions.values())]

    def _close(self, pos: Position, ref: float, ts: datetime, reason: str, aggressive: bool) -> Trade:
        long = pos.side is Side.LONG
        price = self.costs.fill_price(ref, is_buy=not long, aggressive=aggressive)
        self.total_slippage += abs(price - ref) * pos.qty
        fees = self.costs.fees(pos.qty, price, is_sell=long)
        self.cash += pos.sign * price * pos.qty - fees
        self.total_costs += fees
        gross = pos.sign * (price - pos.entry_price) * pos.qty
        costs = pos.entry_costs + fees
        trade = Trade(
            symbol=pos.symbol, side=pos.side, qty=pos.qty, entry_ts=pos.entry_ts,
            entry_price=pos.entry_price, exit_ts=ts, exit_price=price, gross_pnl=gross,
            costs=costs, net_pnl=gross - costs,
            r_multiple=(gross - costs) / (pos.initial_risk * pos.qty) if pos.initial_risk else 0.0,
            reason=pos.reason, exit_reason=reason, strategy=pos.strategy,
        )
        del self.positions[pos.symbol]
        self.trades.append(trade)
        if self.mirror:
            self.mirror.submit(pos.symbol, pos.qty, "sell" if long else "buy")
        return trade
