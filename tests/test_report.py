"""The checker is only worth something if it catches bad reports. Each test breaks one rule."""

import copy
import json
import unittest
from pathlib import Path

from feasibility import report, rmi
from feasibility.render import render

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "413-2022-netivot" / "report.json"


_BUILT = None


def built():
    """The example, built once (the simulation takes a while) and copied for each test to break."""
    global _BUILT
    if _BUILT is None:
        _BUILT = report.build(json.loads(EXAMPLE.read_text(encoding="utf-8")), rmi.load())
    return copy.deepcopy(_BUILT)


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

    def test_max_above_cash_flow_ceiling(self):
        self.assertCaught(lambda r: r["decision"].__setitem__("max_bid", 30e6), "cash flow allows")

    def test_max_above_residual_without_cash_flow(self):
        r = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        for k in ("months_to_permit", "construction_months"):
            r["assumptions"].pop(k)
        r.pop("uncertainty")
        r = report.build(r)  # static only, no history
        r["decision"]["max_bid"] = r["decision"]["recommended_bid"] = 22e6
        self.assertIn("above the residual", " | ".join(report.check(r)))

    def test_hand_edited_cash_flow_ceiling(self):
        self.assertCaught(lambda r: r["numbers"]["max_bid_by"].__setitem__("equity_irr", 35e6), "cash flow model")

    def test_hand_edited_cash_flow(self):
        self.assertCaught(lambda r: r["numbers"]["cashflow"]["metrics"].__setitem__("equity_irr", 0.35), "cash flow equity_irr")

    def test_research_rules(self):
        self.assertCaught(lambda r: r.pop("research"), "no research section")
        self.assertCaught(lambda r: r["research"].__setitem__("erez", r["research"]["erez"][:1]), "at least two checks")
        self.assertCaught(lambda r: r["research"]["maya"][0].__setitem__("source", ""), "checked without source")
        self.assertCaught(lambda r: [i.__setitem__("status", "פתוח") for i in r["research"]["noa"]], "nothing checked yet")

    def test_go_with_a_critical_check_open(self):
        def m(r):
            r["decision"]["verdict"] = "לגשת"
        self.assertCaught(m, "critical check is open")

    def test_cash_flow_without_ranges(self):
        self.assertCaught(lambda r: r.pop("uncertainty"), "without uncertainty")

    def test_hand_edited_simulation(self):
        self.assertCaught(lambda r: r["numbers"]["montecarlo"]["profit"].__setitem__("p50", 60e6), "rerun with the stored seed")
        self.assertCaught(lambda r: r["numbers"]["montecarlo"].__setitem__("p_equity_irr_below_target", 0.2), "rerun with the stored seed")

    def test_too_few_runs_or_not_converged(self):
        self.assertCaught(lambda r: r["numbers"]["montecarlo"].__setitem__("runs", 500), "fewer than 1,000")
        self.assertCaught(lambda r: r["numbers"]["montecarlo"].__setitem__("standard_error", 5e6), "not converged")

    def test_go_when_most_scenarios_miss_the_hurdle(self):
        def m(r):
            r["decision"]["verdict"] = "לגשת"
            r["numbers"]["montecarlo"]["p_equity_irr_below_target"] = 0.7
        self.assertCaught(m, "misses the hurdle")

    def test_bid_above_risk_adjusted_max_needs_conditions(self):
        def m(r):
            r["decision"]["verdict"] = "לגשת"
            r["numbers"]["risk_adjusted_max"]["bid"] = 15e6
        self.assertCaught(m, "risk-adjusted maximum")

    def test_go_below_target(self):
        def m(r):
            r["decision"]["verdict"] = "לגשת"
            r["numbers"]["cashflow"]["metrics"]["profit_on_cost"] = 0.10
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
        def m(r):
            r["numbers"]["bidding"]["curve"]["tenders"] = 3
            r["missing"] = [x for x in r["missing"] if "מדגם" not in x]
        self.assertCaught(m, "sample is thin")

    def test_failed_report_is_not_shown_as_a_recommendation(self):
        r = built()
        r["decision"]["recommended_bid"] = 25e6
        self.assertIn("הדוח לא עבר", render(r))


if __name__ == "__main__":
    unittest.main()
