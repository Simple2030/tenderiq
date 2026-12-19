"""The analytical layers against known answers: closed forms, textbook values and invariants."""

import json
import math
import random
import unittest
from pathlib import Path

from feasibility import bidding, cashflow, market, model, montecarlo, report, sensitivity

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "413-2022-netivot" / "report.json"


def assumptions():
    return report.load_assumptions(json.loads(EXAMPLE.read_text(encoding="utf-8"))["assumptions"])


class CashFlow(unittest.TestCase):
    def test_irr_textbook(self):
        # -100 now, +110 in one period: 10%; -1000 then 4 x 300: 7.71%
        self.assertAlmostEqual(cashflow.irr([-100, 110]), 0.10, places=8)
        self.assertAlmostEqual(cashflow.irr([-1000, 300, 300, 300, 300]), 0.077138, places=5)
        self.assertIsNone(cashflow.irr([100, 100]))

    def test_npv_and_annualising(self):
        self.assertAlmostEqual(cashflow.annual(0.01), 1.01 ** 12 - 1, places=12)
        flows = [-100] + [0] * 11 + [110]
        self.assertAlmostEqual(cashflow.npv(flows, 0.10), 0.0, places=6)

    def test_s_curve_is_a_distribution(self):
        for n in (1, 7, 30):
            w = cashflow.s_curve(n)
            self.assertAlmostEqual(sum(w), 1.0, places=12)
            self.assertTrue(all(x >= 0 for x in w))
        w = cashflow.s_curve(30)
        self.assertGreater(w[15], w[0])  # slow start, fast middle
        self.assertGreater(w[15], w[-1])

    def test_costs_match_the_static_model_without_indexation_or_growth(self):
        a = sensitivity._set(assumptions(), construction_index_annual=0.0, price_growth_annual=0.0)
        bid = 19.5e6
        cf = cashflow.run(a, bid)
        static = model.compute(a)
        self.assertAlmostEqual(cf.metrics["revenue_net"], static.revenue_net, delta=1.0)
        # land with purchase tax, development costs and all costs before land: everything but finance
        expected = static.costs_ex_land + static.dev_costs + bid * (1 + a["purchase_tax"].value)
        self.assertAlmostEqual(cf.metrics["cost_before_finance"], expected, delta=expected * 1e-6)

    def test_cash_balances(self):
        cf = cashflow.run(assumptions(), 19.5e6)
        self.assertTrue(all(d >= -1e-6 for d in cf.debt))
        self.assertAlmostEqual(cf.debt[-1], 0.0, delta=1.0)  # the credit line is repaid
        # what equity got back, net, is the profit
        self.assertAlmostEqual(sum(cf.equity), cf.metrics["profit"], delta=abs(cf.metrics["profit"]) * 1e-6)

    def test_paying_more_never_helps(self):
        a = assumptions()
        lo, hi = cashflow.run(a, 15e6).metrics, cashflow.run(a, 25e6).metrics
        self.assertGreater(lo["profit"], hi["profit"])
        self.assertGreater(lo["equity_irr"], hi["equity_irr"])

    def test_max_bid_hits_the_target(self):
        a = assumptions()
        b = cashflow.max_bid(a, "equity_irr", 0.20)
        self.assertAlmostEqual(cashflow.run(a, b).metrics["equity_irr"], 0.20, delta=0.002)


class MonteCarlo(unittest.TestCase):
    def test_inverse_cdfs(self):
        tri = {"dist": "triangular", "low": 0, "mode": 5, "high": 10}
        self.assertAlmostEqual(montecarlo.inv_cdf(tri, 0.5), 5.0, places=9)
        self.assertAlmostEqual(montecarlo.inv_cdf({"dist": "normal", "mean": 2, "sd": 3}, 0.975), 2 + 3 * 1.959964, places=3)
        self.assertAlmostEqual(montecarlo.inv_cdf({"dist": "uniform", "low": 4, "high": 8}, 0.25), 5.0, places=9)

    def test_cholesky_reconstructs(self):
        m = [[1, 0.5, -0.3], [0.5, 1, 0.2], [-0.3, 0.2, 1]]
        L = montecarlo.cholesky(m)
        for i in range(3):
            for j in range(3):
                self.assertAlmostEqual(sum(L[i][k] * L[j][k] for k in range(3)), m[i][j], places=12)

    def test_draws_reproduce_and_honour_correlation(self):
        specs = {"x": {"dist": "normal", "mean": 0, "sd": 1}, "y": {"dist": "normal", "mean": 0, "sd": 1}}
        d1 = montecarlo.draws(specs, {"x|y": 0.6}, 4000, 3)
        d2 = montecarlo.draws(specs, {"x|y": 0.6}, 4000, 3)
        self.assertEqual(d1, d2)
        r = montecarlo.pearson([d["x"] for d in d1], [d["y"] for d in d1])
        self.assertAlmostEqual(r, 0.6, delta=0.04)

    def test_degenerate_simulation_equals_the_base_case(self):
        a = assumptions()
        price = a["price_per_sqm"].value
        specs = {"price_per_sqm": {"dist": "uniform", "low": price, "high": price}}
        sim = montecarlo.simulate(a, 19.5e6, specs, {}, 50, 1, 0.15, 0.20)
        base = cashflow.run(a, 19.5e6).metrics["profit"]
        self.assertAlmostEqual(sim["profit"]["p5"], base, delta=1.0)
        self.assertAlmostEqual(sim["profit"]["p95"], base, delta=1.0)
        self.assertAlmostEqual(sim["standard_error"], 0.0, delta=1.0)


class Market(unittest.TestCase):
    def test_ols_recovers_a_known_line(self):
        rng = random.Random(5)
        X, y = [], []
        for _ in range(400):
            x = rng.uniform(0, 3)
            X.append([x])
            y.append(0.5 + 2.0 * x + rng.gauss(0, 0.1))
        fit = market.ols(X, y, ["x"])
        est = {c["name"]: c for c in fit["coefficients"]}
        self.assertAlmostEqual(est["x"]["estimate"], 2.0, delta=0.03)
        self.assertAlmostEqual(est["const"]["estimate"], 0.5, delta=0.05)
        self.assertAlmostEqual(math.sqrt(fit["s2"]), 0.1, delta=0.01)
        self.assertGreater(fit["r2"], 0.99)

    def test_ols_exact_fit(self):
        X = [[float(i)] for i in range(6)]
        fit = market.ols(X, [3 - 2 * i for i in range(6)], ["x"])
        self.assertAlmostEqual(fit["coefficients"][1]["estimate"], -2.0, places=9)
        self.assertAlmostEqual(fit["r2"], 1.0, places=9)

    def test_bootstrap_is_deterministic_and_brackets_the_median(self):
        rows = [{"tender_id": i, "ratio": 0.5 + i / 20} for i in range(21)]
        a, b = market.bootstrap_median(rows, "ratio"), market.bootstrap_median(rows, "ratio")
        self.assertEqual(a, b)
        self.assertAlmostEqual(a["median"], 1.0, places=9)
        self.assertLessEqual(a["ci90"][0], 1.0)
        self.assertGreaterEqual(a["ci90"][1], 1.0)


class Competition(unittest.TestCase):
    def reg(self, slope):
        rng = random.Random(9)
        rows = []
        for i in range(60):
            bidders = rng.randint(2, 20)
            units = rng.randint(20, 300)
            ratio = math.exp(-1.0 + slope * math.log(bidders) + rng.gauss(0, 0.2))
            rows.append({"tender_id": i, "ratio": ratio, "bidders": bidders, "units": units, "single_lot": True})
        return rows

    def test_prediction_moves_with_bidders_and_is_calibrated(self):
        rows = self.reg(0.5)
        fit = market.competition_regression(rows)
        few, many = bidding.predict_ratio(fit, 3, 100), bidding.predict_ratio(fit, 12, 100)
        self.assertGreater(many["median_ratio"], few["median_ratio"])
        self.assertAlmostEqual(fit["reading"]["doubling_bidders_moves_ratio_by"], 2 ** 0.5 - 1, delta=0.06)
        loo = bidding.loo_competition(rows)
        self.assertAlmostEqual(loo["coverage80"], 0.8, delta=0.12)
        self.assertAlmostEqual(loo["z_sd"], 1.0, delta=0.25)

    def test_win_probability_is_monotone(self):
        pred = bidding.predict_ratio(market.competition_regression(self.reg(0.5)), 8, 100)
        ps = [bidding.p_win_model(pred, r) for r in (0.3, 0.6, 1.0, 1.5, 3.0)]
        self.assertEqual(ps, sorted(ps))
        self.assertTrue(0 <= ps[0] and ps[-1] <= 1)


class Sensitivity(unittest.TestCase):
    def test_breakeven_lands_on_the_target(self):
        a = assumptions()
        be = sensitivity.breakeven(a, 19.5e6, "price_per_sqm", 0.15, 8000, 30000)
        at = cashflow.run(sensitivity._set(a, price_per_sqm=be["at_target"]), 19.5e6).metrics["profit_on_cost"]
        self.assertAlmostEqual(at, 0.15, delta=0.001)
        zero = cashflow.run(sensitivity._set(a, price_per_sqm=be["at_zero_profit"]), 19.5e6).metrics["profit"]
        self.assertAlmostEqual(zero, 0.0, delta=2e5)

    def test_stress_hurts(self):
        rows = {s["scenario"]: s for s in sensitivity.stress(assumptions(), 19.5e6)}
        base = rows.pop("בסיס")
        for name, s in rows.items():
            self.assertLessEqual(s["profit"], base["profit"] + 1.0, name)


if __name__ == "__main__":
    unittest.main()


class Forward(unittest.TestCase):
    def rows(self, shift_after=None):
        rng = random.Random(4)
        rows = []
        for i in range(160):
            year = 2016 + i // 20
            b, u = rng.randint(2, 20), rng.randint(20, 300)
            ap = u * rng.uniform(1e5, 1e6)
            mu = 1.0 + 0.4 * math.log(b) - 0.3 * math.log(ap / u) + 3.0
            if shift_after and year >= shift_after:
                mu -= 0.5
            rows.append({"tender_id": i, "decided": f"{year}-06-01", "ratio": math.exp(mu + rng.gauss(0, 0.3)),
                         "bidders": b, "units": u, "appraisal": ap, "single_lot": True})
        return rows

    def test_stable_market_is_unbiased_forward(self):
        f = bidding.time_split_competition(self.rows(), "2021-01-01")
        self.assertLess(abs(f["z_mean"]), 0.35)
        self.assertAlmostEqual(f["coverage80"], 0.8, delta=0.12)

    def test_a_market_that_cools_shows_as_negative_bias(self):
        f = bidding.time_split_competition(self.rows(shift_after=2021), "2021-01-01")
        self.assertLess(f["median_bias"], -0.3)
        self.assertLess(f["z_mean"], -1.0)

    def test_appraisal_per_unit_joins_the_model(self):
        reg = market.competition_regression(self.rows())
        self.assertIn("log_appraisal_per_unit", reg["features"])
        self.assertAlmostEqual(reg["coefficients"][3]["estimate"], -0.3, delta=0.08)


class DeveloperLots(unittest.TestCase):
    def test_small_plots_are_left_out(self):
        from feasibility import rmi
        lots = [rmi.Lot.__new__(rmi.Lot) for _ in range(4)]
        for lot, u in zip(lots, (1, 9, 10, None)):
            object.__setattr__(lot, "units", u)
        self.assertEqual([x.units for x in rmi.developer(lots)], [10, None])
