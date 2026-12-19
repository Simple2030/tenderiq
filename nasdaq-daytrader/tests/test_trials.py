from daytrader import cloud_skills, committee, execution, trials
from daytrader.costs import PROFILES, profile


def test_census_counts_every_track_from_code():
    c = trials.census(discovery=16)
    assert c["skills_grammar"] == len(cloud_skills.grammar()) == 840
    assert c["committee"] == committee.TRIALS - trials.LEGACY == 25
    assert c["discovery"] == 16 and all(v >= 0 for v in c.values())
    assert trials.total(16) == sum(c.values()) > committee.TRIALS


def test_committee_uses_the_desk_wide_factor():
    rows = [
        {"calls": {}, "base": 0.5, "up": 1, "market": 0.001 * (i % 3 - 1)}
        for i in range(130)
    ]
    review = committee.audit(rows, "RATES/linear", discovery=16)
    assert review["trial_factor"] == trials.total(16)
    # More registered formulas can only make the screen stricter.
    assert committee.audit(rows, "RATES/linear", 500)["trial_factor"] > review["trial_factor"]
    assert not review["approved"]


def test_cost_profiles_are_named_and_the_gap_is_visible():
    assert set(PROFILES) == {"fixed-conservative", "ibkr-tiered"}
    assert profile("ibkr-tiered").cfg == execution.TIERED.cfg
    bp = execution.compare(600.0, 31)
    assert bp["fixed-conservative"] > bp["ibkr-tiered"] > 0
    # The legacy research books assume roughly 6 bp a round trip; the tiered books assume less.
    assert 5.5 < bp["fixed-conservative"] < 8
