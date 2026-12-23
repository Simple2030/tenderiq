"""One census of every hypothesis the desk can select from, across all research tracks.

A multiple-testing factor that counts a single track understates the search: a rule promoted by
one track was still chosen out of everything the desk looked at. Counts come from the code that
defines each track, so adding a rule or a model raises the factor without anyone editing a number.
Hypotheses tried outside this repository are unknown and are not covered.
"""

LEGACY = 250  # declared in research/codex/METHODS.md: experiments that predate the committee


def census(discovery=0):
    """Hypotheses per track. `discovery` is the director's registered formula count (ledger state)."""
    from . import academy, cloud_skills, committee, entry, fast, flow_lab, friction, lab, lab_intraday

    return {
        "legacy": LEGACY,
        "committee": len(committee.MODES) * len(committee.SPECS) + 1,
        "skills_grammar": len(cloud_skills.grammar()),  # the whole space mutate() can reach
        "academy": len(academy.MODELS) * len(academy.KEYS),
        "entry": len(entry.BOOKS) - 1,  # QQQ is the benchmark, not a hypothesis
        "flow": len(flow_lab.BOOKS) - 1,
        "fast": len(fast.BOOKS),
        "friction": len([r for r in friction.RULES if r not in fast.BOOKS]),
        "daily_families": len(lab.FAMILIES),
        "hourly_families": len(lab_intraday.FAMILIES_H),
        "discovery": int(discovery),
    }


def total(discovery=0):
    return sum(census(discovery).values())
