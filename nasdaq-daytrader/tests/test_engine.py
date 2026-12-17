from datetime import date, datetime, timedelta

import pytest

from daytrader.broker import PaperBroker
from daytrader.config import Config, CostConfig
from daytrader.costs import CostModel
from daytrader.engine import Engine
from daytrader.feeds import ET, SyntheticFeed, trading_days
from daytrader.models import Bar, Side, Signal

T0 = datetime(2026, 11, 2, 10, 0, tzinfo=ET)


def bar(sym, m, o, h, l, c, v=1000):
    return Bar(sym, T0 + timedelta(minutes=m), o, h, l, c, v)


def test_commission_min_and_cap():
    cm = CostModel(CostConfig())
    assert cm.commission(10, 100) == 1.00              # minimum
    assert cm.commission(1000, 100) == 5.00            # 0.005/share
    assert cm.commission(1000, 0.5) == pytest.approx(5.0)  # 1% cap = $5
    assert cm.regulatory(100, 100, is_sell=False) == 0
    assert cm.regulatory(100, 100, is_sell=True) == pytest.approx(100 * 100 * 0.0000278 + 100 * 0.000166)


def test_entry_fills_next_bar_open_and_stop_wins_tie():
    b = PaperBroker(100_000, CostModel(CostConfig()))
    b.submit_entry(Signal("X", Side.LONG, stop=99, target=102, reason="t"), 100, T0)
    b.on_bar(bar("X", 1, 100, 100.5, 99.8, 100.2))
    pos = b.positions["X"]
    assert pos.entry_price == pytest.approx(100 * (1 + 3 / 10_000))
    trades = b.on_bar(bar("X", 2, 100.2, 105, 98, 100))  # both stop and target in range
    assert trades[0].exit_reason == "stop" and trades[0].net_pnl < 0


def test_gap_through_stop_fills_at_open():
    b = PaperBroker(100_000, CostModel(CostConfig(slippage_bps=0, half_spread_bps=0)))
    b.submit_entry(Signal("X", Side.LONG, stop=99, target=102, reason="t", reward_risk=2), 100, T0)
    b.on_bar(bar("X", 1, 100, 100, 100, 100))
    t = b.on_bar(bar("X", 2, 97, 97.5, 96, 97))[0]
    assert t.exit_price == 97


def test_short_pnl_sign():
    b = PaperBroker(100_000, CostModel(CostConfig(slippage_bps=0, half_spread_bps=0)))
    b.submit_entry(Signal("X", Side.SHORT, stop=101, target=98, reason="t"), 100, T0)
    b.on_bar(bar("X", 1, 100, 100, 100, 100))
    t = b.on_bar(bar("X", 2, 99, 99, 97.5, 98))[0]
    assert t.exit_reason == "target" and t.gross_pnl == pytest.approx(200)


def test_cash_reconciles_with_trades():
    cfg = Config()
    eng = Engine(cfg)
    eng.run(SyntheticFeed(cfg.universe, trading_days(date(2026, 11, 2), 5), seed=3))
    net = sum(t.net_pnl for t in eng.broker.trades)
    assert not eng.broker.positions
    assert eng.broker.equity() == pytest.approx(cfg.risk.starting_equity + net, abs=0.01)
    for d in eng.daily:
        assert d["trades"] <= cfg.risk.max_trades_per_day
    for t in eng.broker.trades:
        assert t.exit_ts.time() <= cfg.risk.flatten_at or t.exit_reason != "eod"


def test_daily_loss_limit_halts():
    cfg = Config()
    cfg.risk.daily_loss_limit_pct = 0.001
    eng = Engine(cfg)
    eng.run(SyntheticFeed(cfg.universe, trading_days(date(2026, 11, 2), 5), seed=1))
    halted = [d for d in eng.daily if d["halt"].startswith("daily loss")]
    assert halted, "expected at least one halted day with a 0.1% loss limit"
    for d in halted:
        assert d["pnl_pct"] > -1.0   # flattened quickly, not left running


def test_target_none_holds_until_stop_or_eod():
    b = PaperBroker(100_000, CostModel(CostConfig()))
    b.submit_entry(Signal("X", Side.LONG, stop=99, target=None, reason="t", reward_risk=None), 10, T0)
    b.on_bar(bar("X", 1, 100, 100.5, 99.8, 100.2))
    assert not b.on_bar(bar("X", 2, 100.2, 150, 99.5, 140))   # no target -> still open
    assert b.positions["X"].last_price == 140


def test_allocator_shrinks_and_probation(tmp_path):
    from daytrader.allocator import Allocator
    a = Allocator(path=tmp_path / "l.json")
    assert a.weight("S") == 1.0
    for _ in range(3):
        a.update("S", 2.0)
    assert 1.0 < a.weight("S") < 1.5               # a few wins: modest increase only
    for _ in range(25):
        a.update("L", -1.0)
    assert a.weight("L") == a.prob_w               # persistent loser -> probation size
    a.save()
    assert Allocator(path=tmp_path / "l.json").weight("L") == a.prob_w   # memory survives restarts


def test_strategies_do_not_profit_on_random_walk():
    """Sanity check against hidden look-ahead: on pure random-walk data no strategy
    should show a large positive edge after costs."""
    cfg = Config()
    cfg.strategy.learning = False
    eng = Engine(cfg)
    eng.run(SyntheticFeed(cfg.universe, trading_days(date(2026, 1, 5), 40), seed=11))
    avg_r = sum(t.r_multiple for t in eng.broker.trades) / len(eng.broker.trades)
    assert avg_r < 0.15


def test_lab_day_trade_costs_and_worst_case():
    from daytrader.lab import F, LabTrade, simulate
    f = F(date(2026, 1, 5), o=100, h=103, l=97, c=101, prev_c=100, gap=0.0, atr_pct=0.02, ret1=0.0,
          ibs=0.5, qqq_trend=True, vix=15)
    rule = lambda f, p: (1, 0.02, 102.0)          # long, 2% stop, target 102: both touched
    t = simulate({"X": [f]}, rule, {}, CostConfig())[0]
    assert t.ret < -0.02                            # worst case: the stop, plus costs
    rule2 = lambda f, p: (1, None, None)            # no stop/target: open -> close minus costs
    t2 = simulate({"X": [f]}, rule2, {}, CostConfig())[0]
    assert 0.009 < t2.ret < 0.01


def test_lab_overnight_uses_close_to_next_open():
    from daytrader.lab import F, sim_overnight
    a = F(date(2026, 1, 5), 100, 101, 99, 100, 100, 0, 0.02, 0, 0.5, True, 15)
    b = F(date(2026, 1, 6), 102, 103, 101, 101, 100, 0.02, 0.02, 0, 0.5, True, 15)
    t = sim_overnight({"QQQ": [a, b]}, {"universe": "QQQ", "regime": "all"}, CostConfig())[0]
    assert t.d == date(2026, 1, 6) and 0.019 < t.ret < 0.02


def test_verdict_rules():
    from daytrader.lab import verdict
    good = {"t": 3.0}
    assert verdict(good, {"sharpe": 0.5}, 0.2, "X") == "LIVE"
    assert verdict(good, {"sharpe": -0.1}, 0.2, "X") == "RETIRED"
    assert verdict({"t": 1.8}, {"sharpe": 0.1}, 0.0, "X") == "PROBATION"
    assert verdict({"t": 5.0}, {"sharpe": 1.0}, 1.0, "DRIFT") == "BENCHMARK"
