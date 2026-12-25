import unittest
from datetime import date

from feasibility import model
from feasibility.model import Assumption as A


def base(**over):
    a = {
        "units": 100, "avg_unit_sqm": 100, "price_per_sqm": 20000,
        "build_main_sqm": 12000, "cost_main_per_sqm": 6000,
        "build_service_sqm": 6000, "cost_service_per_sqm": 3000,
        "dev_costs_rmi": 10e6, "levies": 2e6, "consultants_per_unit": 40000,
        "soft_cost_rate": 0.08, "contingency_rate": 0.03, "purchase_tax": 0.06,
        "finance_rate_annual": 0.07, "project_years": 3, "credit_utilisation": 0.4,
        "target_profit_on_cost": 0.15,
    }
    a.update(over)
    return {k: A(v, "test", "2024-01-01") for k, v in a.items()}


class ResidualLandValue(unittest.TestCase):
    def test_hand_computed(self):
        # Revenue 200M gross -> 169.4915M net. Hard 72M + 18M = 90M; soft 11% = 9.9M;
        # consultants 4M; levies 2M -> C = 105.9M. D = 10M. f = 0.21, u = 0.4, t = 0.06, p = 0.15.
        R = 200e6 / 1.18
        C = 105.9e6
        L = (R / 1.15 - C * (1 + 0.21 * 0.4) - 10e6 * 1.21) / (1 + 0.06 + 0.21)
        r = model.compute(base())
        self.assertAlmostEqual(r.costs_ex_land, C, places=2)
        self.assertAlmostEqual(r.residual_land_value, L, places=2)

    def test_paying_the_residual_earns_exactly_the_target(self):
        a = base()
        L = model.compute(a).residual_land_value
        self.assertAlmostEqual(model.profit_at_bid(a, L)["profit_on_cost"], 0.15, places=9)

    def test_moves_the_right_way(self):
        L = model.compute(base()).residual_land_value
        self.assertGreater(model.compute(base(price_per_sqm=21000)).residual_land_value, L)
        self.assertLess(model.compute(base(cost_main_per_sqm=6500)).residual_land_value, L)
        self.assertLess(model.compute(base(finance_rate_annual=0.08)).residual_land_value, L)
        self.assertLess(model.compute(base(target_profit_on_cost=0.2)).residual_land_value, L)

    def test_breakeven_price_drop_zeroes_profit(self):
        a = base()
        drop = model.breakeven_price_drop(a, 20e6)
        b = model._with(a, price_per_sqm=1 - drop)
        self.assertAlmostEqual(model.profit_at_bid(b, 20e6)["profit"], 0, delta=500)

    def test_sensitivity_centre_is_the_base(self):
        a = base()
        g = model.sensitivity(a)["residual_land_value"]
        self.assertEqual((len(g), len(g[0])), (5, 5))
        self.assertAlmostEqual(g[2][2], model.compute(a).residual_land_value, places=4)
        self.assertLess(g[0][4], g[2][2])  # lower price, higher cost
        self.assertGreater(g[4][0], g[2][2])

    def test_refuses_missing_and_impossible_inputs(self):
        a = base()
        del a["levies"]
        with self.assertRaises(ValueError):
            model.compute(a)
        with self.assertRaises(ValueError):
            model.compute(base(purchase_tax=6))  # 6 instead of 0.06

    def test_stale_inputs_are_named(self):
        a = base()
        self.assertEqual(model.stale(a, date(2024, 6, 1)), [])
        self.assertEqual(len(model.stale(a, date(2025, 6, 1))), len(a))


if __name__ == "__main__":
    unittest.main()
