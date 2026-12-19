"""The CFO layer: it must reconcile with the cash flow to the shekel and rank bids consistently."""

import json
import unittest
from pathlib import Path

from feasibility import bidding, cashflow, finance, montecarlo, report

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "413-2022-netivot" / "report.json"
RAW = json.loads(EXAMPLE.read_text(encoding="utf-8"))
A = report.load_assumptions(RAW["assumptions"])
BID = RAW["decision"]["recommended_bid"]
APPRAISAL = RAW["meta"]["tender"]["appraisal"]
HURDLE = A["target_equity_irr"].value


class Reconciliation(unittest.TestCase):
    def test_bridge_sums_to_the_cash_flow_profit(self):
        br = finance.bridge(A, BID)
        self.assertEqual(br[-1]["key"], "profit")
        self.assertAlmostEqual(sum(x["value"] for x in br[:-1]), br[-1]["value"], places=2)
        self.assertAlmostEqual(br[-1]["value"], cashflow.run(A, BID).metrics["profit"], places=2)
        self.assertGreaterEqual(-next(x for x in br if x["key"] == "index")["value"], 0)  # indexation adds cost

    def test_bridge_without_indexation_has_no_index_line(self):
        b = dict(A)
        b["construction_index_annual"] = 0.0
        self.assertAlmostEqual(next(x for x in finance.bridge(b, BID) if x["key"] == "index")["value"], 0.0, places=2)

    def test_sources_equal_uses(self):
        su = finance.sources_uses(A, BID)
        self.assertAlmostEqual(sum(su["sources"].values()), su["uses"], places=2)
        self.assertAlmostEqual(sum(su["shares"].values()), 1.0, places=9)
        self.assertTrue(all(v >= 0 for v in su["sources"].values()))
        self.assertAlmostEqual(su["sources"]["equity"], cashflow.run(A, BID).metrics["peak_equity"], places=2)

    def test_unit_economics(self):
        ue = finance.unit_economics(A, BID)
        self.assertAlmostEqual(ue["price_per_unit"] - ue["cost_per_unit"], ue["profit_per_unit"], places=4)


class Value(unittest.TestCase):
    def test_equity_npv_is_zero_at_the_irr_maximum_bid(self):
        mx = cashflow.max_bid(A, "equity_irr", HURDLE)
        self.assertAlmostEqual(finance.equity_npv(A, mx, HURDLE) / 1e6, 0.0, places=1)
        self.assertGreater(finance.equity_npv(A, mx * 0.8, HURDLE), 0)
        self.assertLess(finance.equity_npv(A, mx * 1.2, HURDLE), 0)

    def test_share_below(self):
        q = [float(i) for i in range(101)]
        self.assertEqual(finance.share_below(q, -1), 0.0)
        self.assertEqual(finance.share_below(q, 200), 1.0)
        self.assertAlmostEqual(finance.share_below(q, 37.5), 0.375)

    def test_ladder_is_monotone(self):
        pw = lambda r: bidding.p_win_model({"mu": 0.1, "sigma": 0.3}, r)  # noqa: E731
        bids = [APPRAISAL * r for r in (0.7, 0.9, 1.1, 1.3)]
        rows = finance.ladder(A, bids, APPRAISAL, HURDLE, pw, [1e7 + i * 2e5 for i in range(101)])
        for lo, hi in zip(rows, rows[1:]):
            self.assertGreater(lo["equity_irr"], hi["equity_irr"])
            self.assertGreater(lo["equity_npv"], hi["equity_npv"])
            self.assertLess(lo["p_win"], hi["p_win"])
            self.assertLessEqual(lo["p_miss_hurdle"], hi["p_miss_hurdle"])

    def test_best_value_bid_never_exceeds_the_zero_npv_bid(self):
        pw = lambda r: bidding.p_win_model({"mu": 0.3, "sigma": 0.3}, r)  # noqa: E731
        mx = cashflow.max_bid(A, "equity_irr", HURDLE)
        best = finance.best_value_bid(A, APPRAISAL, HURDLE, pw, APPRAISAL * 0.5, mx * 1.5, 30)["best"]
        self.assertLessEqual(best["bid"], mx)
        self.assertGreater(best["ev"], 0)

    def test_irr_matrix_moves_the_right_way(self):
        mx = finance.irr_matrix(A, [BID - 2e6, BID, BID + 2e6], [-0.05, 0.0, 0.05])
        g = mx["equity_irr"]
        self.assertAlmostEqual(g[1][1], cashflow.run(A, BID).metrics["equity_irr"], places=9)
        self.assertGreater(g[1][0], g[1][2])  # higher bid, lower return
        self.assertGreater(g[2][1], g[0][1])  # higher price, higher return


class VarianceShare(unittest.TestCase):
    def test_shares_sum_to_r2_and_find_the_only_driver(self):
        rows = []
        import random
        rng = random.Random(1)
        for _ in range(500):
            d = {"x": rng.gauss(0, 1), "z": rng.gauss(0, 1)}
            rows.append((d, {"profit": 3 * d["x"] + rng.gauss(0, 0.1)}))
        vs = montecarlo.variance_share(rows, {"x": {}, "z": {}})
        self.assertAlmostEqual(vs["x"] + vs["z"], vs["_r2"], places=9)
        self.assertGreater(vs["x"], 0.99)
        self.assertLess(vs["z"], 0.01)

    def test_correlated_bystander_gets_no_credit(self):
        # z moves with x but does not touch profit: correlation flatters it, the variance share does not
        import random
        rng = random.Random(2)
        rows = []
        for _ in range(800):
            x = rng.gauss(0, 1)
            d = {"x": x, "z": 0.8 * x + 0.6 * rng.gauss(0, 1)}
            rows.append((d, {"profit": 2 * x + rng.gauss(0, 0.2)}))
        vs = montecarlo.variance_share(rows, {"x": {}, "z": {}})
        corr = montecarlo.pearson([d["z"] for d, _ in rows], [m["profit"] for _, m in rows])
        self.assertGreater(corr, 0.7)
        self.assertLess(vs["z"], 0.01)


if __name__ == "__main__":
    unittest.main()


class Checker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from test_report import built
        cls.built = staticmethod(built)

    def test_clean_report_passes(self):
        self.assertEqual([x for x in report.check(self.built()) if "CFO" in x], [])

    def test_edited_ladder_is_caught(self):
        r = self.built()
        r["numbers"]["cfo"]["ladder"][0]["equity_npv"] += 5e6
        self.assertTrue(any("bid ladder" in x for x in report.check(r)))

    def test_edited_bridge_is_caught(self):
        r = self.built()
        r["numbers"]["cfo"]["bridge"][1]["value"] += 1e6
        self.assertTrue(any("bridge" in x for x in report.check(r)))

    def test_edited_sources_are_caught(self):
        r = self.built()
        r["numbers"]["cfo"]["sources_uses"]["sources"]["equity"] -= 5e6
        self.assertTrue(any("sources do not equal uses" in x for x in report.check(r)))
