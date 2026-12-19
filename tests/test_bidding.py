import unittest

from feasibility import bidding, rmi
from feasibility.rmi import Lot


def lot(tid, ratio, decided="2024-06-01", n=1, bids=()):
    return Lot("yazamot", str(tid), tid, f"{tid}-{ratio}", 1, 1, "", 10, 1000, 1e6, 0, ratio * 1e6, "",
               decided, n, list(bids))


class WinCurveTest(unittest.TestCase):
    def test_each_tender_weighs_one(self):
        # One tender with nine lots at 2.0, nine tenders with one lot at 0.5: the big tender is one vote.
        lots = [lot(1, 2.0, n=9) for _ in range(9)] + [lot(i, 0.5) for i in range(2, 11)]
        c = bidding.WinCurve.from_lots(lots)
        self.assertEqual(c.n, 10)
        self.assertAlmostEqual(c.p_win(1.0), 0.9)
        self.assertEqual(c.ratio_for(0.5), 0.5)

    def test_monotone(self):
        c = bidding.WinCurve.from_lots([lot(i, r) for i, r in enumerate([0.4, 0.8, 1.0, 1.3, 2.0])])
        ps = [c.p_win(x / 10) for x in range(0, 30)]
        self.assertEqual(ps, sorted(ps))
        self.assertEqual(c.p_win(0.1), 0)
        self.assertEqual(c.p_win(5), 1)

    def test_backtest_does_not_learn_from_the_future(self):
        past = [lot(i, 1.0, "2024-01-01") for i in range(10)]
        future = [lot(100 + i, 3.0, "2024-12-01") for i in range(10)]
        res = bidding.backtest(past + future, "2024-06-01")
        self.assertEqual(res["train_summary"]["median"], 1.0)  # the 3.0s never reached training
        self.assertEqual(res["calibration_expected_vs_observed"]["0.9"], 0.0)

    def test_money_left_on_table(self):
        lots = [lot(1, 1, bids=[100, 80, 50]), lot(2, 1, bids=[100, 90]), lot(3, 1, n=2, bids=[100, 10])]
        res = bidding.money_left_on_table(lots)
        self.assertEqual(res["n"], 2)  # multi-lot tender excluded
        self.assertAlmostEqual(res["median"], 0.15)


class RealData(unittest.TestCase):
    def test_loads_the_rmi_file(self):
        lots = rmi.lots(rmi.load(), "yazamot")
        self.assertGreater(len(lots), 100)
        with_ratio = [x for x in lots if x.win_ratio]
        self.assertGreater(len(with_ratio), 150)
        self.assertTrue(all(x.win_ratio > 0 for x in with_ratio))


if __name__ == "__main__":
    unittest.main()
