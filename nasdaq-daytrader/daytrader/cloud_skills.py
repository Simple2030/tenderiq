"""Closed-form hypothesis workers. The grammar is data, never executable model output."""

from hashlib import sha256
from itertools import combinations, product
from math import sqrt
from statistics import fmean, stdev

from . import entry, pulse, radar

AGENTS = {
    "trend": ("move", "fast"),
    "relative": ("relative", "sector"),
    "reversion": ("vwap", "move"),
    "volume": ("burst", "fast"),
    "range": ("break", "calm"),
    "breadth": ("sector", "vwap"),
}
VERSION = "prism-skills-1"
FIELDS = tuple(sorted({x for fs in AGENTS.values() for x in fs}))
MODES = ("follow", "fade")
GATES = ("all", "up", "down", "quiet", "wide")
CUTS = (0.4, 0.55, 0.7)


def grammar():
    return [
        (*fields, mode, gate, cut)
        for fields, (mode, gate, cut) in product(
            combinations(FIELDS, 2), product(MODES, GATES, CUTS)
        )
    ]


def identity(spec):
    return sha256((VERSION + str(tuple(spec))).encode()).hexdigest()[:16]


def seeds():
    return {
        name: (
            *sorted(fields),
            "fade" if name == "reversion" else "follow",
            "all",
            0.55,
        )
        for name, fields in AGENTS.items()
    }


def mutate(parent, used, turn, domain):
    # Keep one field from the originating desk and modify exactly one coordinate.
    space = [
        spec
        for spec in grammar()
        if identity(spec) not in used
        and set(spec[:2]).intersection(AGENTS[domain])
        and sum(x != y for x, y in zip(parent, spec)) == 1
    ]
    return space[turn % len(space)] if space else None


def candidate(spec, frame, ranks):
    a, b, mode, gate, cut = spec
    if not frame["ready"] or gate != "all" and gate not in frame["regime"].split("-"):
        return None

    def score(s):
        return (
            sum(
                ranks[s][f]
                * (-1 if mode == "fade" and f not in ("burst", "calm") else 1)
                for f in (a, b)
            )
            / 2
        )

    best = max(ranks, key=lambda s: (score(s), s))
    return best if score(best) >= cut else None


def estimate(records):
    """Equal weight per prior session. Shrink gross bps and learn probability separately."""
    gross = [r["bps"] for r in records if r["n"]]
    n = sum(r["n"] for r in records)
    wins = sum(r["wins"] for r in records)
    lower = None
    if len(gross) >= 10:
        lower = fmean(gross) * len(gross) / (len(gross) + 5) - 0.5 * stdev(
            gross
        ) / sqrt(len(gross))
    return {
        "n": len(gross),
        "events": n,
        "lower": lower,
        "probability": (wins + 5) / (10 + n),
    }


def roll(spec, frames, day):
    """Counterfactual P&L teaches the next session even for abstentions."""
    calls = []
    gaps = 0
    for t, frame, ranks in frames:
        s = candidate(spec, frame, ranks)
        if not s:
            continue
        y = entry.label(day, t, 5, s)
        q = entry.label(day, t, 5, "QQQ")
        if not y or not q:
            gaps += 1
            continue
        calls.append((y, q))
    return {
        "n": len(calls),
        "wins": sum(y["r"][1] > 0 for y, _ in calls),
        "bps": fmean(y["gross"] for y, _ in calls) if calls else 0.0,
        "r": [sum(y["r"][i] for y, _ in calls) for i in range(3)],
        "edge": sum(y["r"][1] - q["r"][1] for y, q in calls),
        "gaps": gaps,
    }


def features(day, stamp):
    out = []
    for t in entry.schedule(stamp, 5):
        f = radar.snapshot(day, t, 5)
        if f["ready"]:
            out.append((t, f, pulse.ranks(f)))
    return out


def quality(records):
    usable = [min(r["r"][2], r["edge"]) for r in records if not r["gaps"] and r["n"]]
    if len(usable) < 8:
        return None
    # Lower confidence for correlated, sparse results. This is only a research priority.
    return (sum(usable) - stdev(usable) * sqrt(len(usable))) / (20 + len(usable))
