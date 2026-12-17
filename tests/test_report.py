"""The checker is only worth something if it catches bad reports. Each test breaks one rule."""

import copy
import json
import unittest
from pathlib import Path

from feasibility import report, rmi
from feasibility.render import render

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "413-2022-netivot" / "report.json"


def built():
    r = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    return report.build(r, rmi.load())


class Example(unittest.TestCase):
    def test_example_passes(self):
        self.assertEqual(report.check(built()), [])

    def test_renders(self):
        page = render(built())
        self.assertIn('dir="rtl"', page)
        self.assertIn("לגשת בתנאים", page)
        self.assertNotIn("הדוח לא עבר", page)


def errors_after(mutate):
    r = built()
    mutate(r)
    return " | ".join(report.check(r))


class CheckerCatches(unittest.TestCase):
    def assertCaught(self, mutate, phrase):
        self.assertIn(phrase, errors_after(mutate))

    def test_hand_edited_numbers(self):
        self.assertCaught(lambda r: r["numbers"].__setitem__("residual_land_value", 30e6), "edited by hand")

    def test_assumption_without_source(self):
        self.assertCaught(lambda r: r["assumptions"]["price_per_sqm"].__setitem__("source", ""), "no source")

    def test_stale_assumption_not_declared(self):
        self.assertCaught(lambda r: r["assumptions"]["price_per_sqm"].__setitem__("as_of", "2022-01-01"), "days old")

    def test_bid_above_max(self):
        self.assertCaught(lambda r: r["decision"].__setitem__("recommended_bid", 25e6), "above the maximum")

    def test_max_above_residual(self):
        self.assertCaught(lambda r: r["decision"].__setitem__("max_bid", 30e6), "above the residual")

    def test_go_below_target(self):
        def m(r):
            r["decision"]["verdict"] = "לגשת"
            r["numbers"]["at_recommended_bid"]["profit_on_cost"] = 0.10
        self.assertCaught(m, "below the target")

    def test_conditions_that_are_not_conditions(self):
        self.assertCaught(lambda r: r["decision"].__setitem__("conditions", []), "commit to a side")
        self.assertCaught(lambda r: r["decision"]["conditions"][0].__setitem__("owner", ""), "owner")

    def test_ceo_arguing_against_himself(self):
        self.assertCaught(lambda r: r["counter_case"].__setitem__("by", "mike"), "specialist")

    def test_token_counter_case(self):
        self.assertCaught(lambda r: r["counter_case"].__setitem__("argument", "יש סיכון."), "too thin")

    def test_counter_case_left_unanswered(self):
        self.assertCaught(lambda r: r["counter_case"].__setitem__("answer", ""), "no answer")

    def test_premortem_without_early_signals(self):
        self.assertCaught(lambda r: r["premortem"][0].__setitem__("early_signal", ""), "early signal")
        self.assertCaught(lambda r: r.__setitem__("premortem", r["premortem"][:2]), "three causes")

    def test_missing_agent_or_question(self):
        self.assertCaught(lambda r: r["agents"].pop("noa"), "agent noa")
        self.assertCaught(lambda r: r["agents"]["maya"].__setitem__("question", ""), "no question")

    def test_no_flip_fact_or_stop_condition(self):
        self.assertCaught(lambda r: r.__setitem__("flip_fact", ""), "flip fact")
        self.assertCaught(lambda r: r["next_step"].__setitem__("stop", ""), "no stop")

    def test_thin_history_must_be_declared(self):
        self.assertCaught(lambda r: r["numbers"]["bidding"]["curve"].__setitem__("tenders", 3), "sample is thin")

    def test_failed_report_is_not_shown_as_a_recommendation(self):
        r = built()
        r["decision"]["recommended_bid"] = 25e6
        self.assertIn("הדוח לא עבר", render(r))


if __name__ == "__main__":
    unittest.main()
