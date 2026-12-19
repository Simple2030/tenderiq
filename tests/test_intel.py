"""Market intelligence on hand-made lots, where every answer is known."""

import unittest

from feasibility import intel
from feasibility.rmi import Lot


def lot(tender, decided, winner, bid, appraisal=10e6, units=100, settlement=1, region=1, bids=(), lots_in_tender=1):
    return Lot(category="yazamot", tender=tender, tender_id=hash(tender) % 10**6, lot_id=tender + decided, region=region,
               settlement=settlement, neighbourhood="", units=units, area_sqm=None, appraisal=appraisal, dev_costs=1e6,
               winning_bid=bid, winner=winner, decided=decided, lots_in_tender=lots_in_tender, bids=list(bids))


LOTS = [
    lot("1/2023", "2023-03-01", "אלפא בניה בע''''מ", 12e6, bids=[12e6, 9e6, 8e6]),
    lot("2/2023", "2023-09-01", 'אלפא בניה בע"מ, דני כהן', 15e6, units=200),
    lot("3/2024", "2024-02-01", "בטא נדל״ן בעמ", 8e6, settlement=2),
    lot("4/2024", "2024-05-01", "אין הצעות למתחם זה", None),
    lot("5/2024", "2024-06-01", "הצעות לא תקינות", None, region=2),
    lot("6/2025", "2025-01-01", "אלפא בניה בע\"מ  ,  רשימת מציעים", 11e6),
]


class Names(unittest.TestCase):
    def test_spellings_are_one_player(self):
        self.assertEqual(intel.normalise("אלפא בניה בע''''מ"), 'אלפא בניה בע"מ')
        self.assertEqual(intel.normalise("בטא נדל״ן בעמ"), 'בטא נדל"ן בע"מ')
        self.assertEqual(intel.players_of(LOTS[5]), ['אלפא בניה בע"מ'])
        self.assertEqual(intel.players_of(LOTS[1]), ['אלפא בניה בע"מ', "דני כהן"])

    def test_unsold_lots_have_no_players_and_a_reason(self):
        self.assertEqual(intel.players_of(LOTS[3]), [])
        self.assertEqual(intel.outcome(LOTS[3]), "אין הצעות")
        self.assertEqual(intel.outcome(LOTS[4]), "הצעות לא תקינות")
        self.assertEqual(intel.outcome(LOTS[0]), "נמכר")


class Players(unittest.TestCase):
    def test_table_counts_and_appetite(self):
        t = {r["player"]: r for r in intel.player_table(LOTS, "2025-06-01")}
        a = t['אלפא בניה בע"מ']
        self.assertEqual((a["lots"], a["units"]), (3, 400))
        self.assertAlmostEqual(a["paid"], 12e6 + 15e6 / 2 + 11e6)
        self.assertEqual((a["first"], a["last"]), ("2023-03-01", "2025-01-01"))
        self.assertEqual((a["recent_lots"], a["recent_units"]), (1, 100))  # the 2025 win only
        self.assertIn("דני כהן", a["partners"])
        self.assertTrue(a["company"])

    def test_nothing_from_after_the_report_date(self):
        t = {r["player"]: r for r in intel.player_table(LOTS, "2024-01-01")}
        self.assertEqual(t['אלפא בניה בע"מ']["lots"], 2)
        self.assertNotIn('בטא נדל"ן בע"מ', t)

    def test_dominance_in_a_settlement(self):
        dm = intel.dominant(LOTS, "2025-06-01", settlement=1)
        self.assertEqual(dm["top"][0]["player"], 'אלפא בניה בע"מ')
        self.assertAlmostEqual(dm["top"][0]["unit_share"], 400 / 600)
        self.assertGreater(dm["hhi"], 0.5)


class Trends(unittest.TestCase):
    def test_periods_and_sold_share(self):
        rows = {r["period"]: r for r in intel.trends(LOTS, "2025-06-01", 6)}
        self.assertEqual(sorted(rows), ["2023-H1", "2023-H2", "2024-H1", "2025-H1"])
        h = rows["2024-H1"]
        self.assertEqual((h["lots"], h["sold_share"]), (3, 1 / 3))
        self.assertEqual(rows["2023-H1"]["median_bidders"], 3)
        self.assertAlmostEqual(rows["2023-H1"]["median_ratio"], 1.2)

    def test_supply_and_outcomes(self):
        sup = intel.supply(LOTS, "2025-06-01", 1, years=3)
        self.assertEqual((sup["units"], sup["lots"]), (400, 3))
        oc = intel.outcomes(LOTS, "2025-06-01", since_days=3650)
        self.assertEqual(oc["counts"]["נמכר"], 4)
        self.assertEqual(oc["counts"]["אין הצעות"], 1)


if __name__ == "__main__":
    unittest.main()
