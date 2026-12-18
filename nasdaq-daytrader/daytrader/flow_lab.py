"""Bounded independent paper trials. Today's outcomes cannot change today's plan."""

from statistics import median

from . import entry, public_data, pulse, radar

RULES = ("options", "short", "archive", "together")
BOOKS = (*RULES, "learned", "QQQ")


def candidates(frame, context):
    eligible = [
        s
        for s in radar.STOCKS
        if s in frame
        and s in context
        and all(v is not None for v in context[s].values())
    ]
    if len(eligible) < 24:
        return {}
    cutoff = {
        k: median(context[s][k] for s in eligible)
        for k in ("calls", "short", "consensus")
    }
    picks = {}
    # Each specialist chooses the strongest relative mover in its eligible half.
    for s in sorted(eligible, key=lambda s: (-frame[s]["relative"], s)):
        if frame[s]["relative"] <= 0:
            continue
        r = context[s]
        votes = {
            "options": r["calls"] > cutoff["calls"],
            "short": r["short"] < cutoff["short"],
            "archive": r["consensus"] > cutoff["consensus"],
        }
        votes["together"] = all(votes.values())
        for rule, passed in votes.items():
            if passed:
                picks.setdefault(rule, s)
    return picks


def simulate(days, width, start, archive, analysts):
    history = []
    risk = {k: {"cash": 1.0, "peak": 1.0, "pause": 0} for k in BOOKS}
    rows = []
    for stamp, day in sorted(days.items()):
        if stamp < start:
            continue
        prior = public_data.prior(archive, stamp)
        ctx = {s: public_data.features(prior, analysts, s) for s in radar.STOCKS}
        estimates = {k: entry.calibration(history, k) for k in RULES}
        stats = {k: entry.empty() for k in BOOKS}
        samples = {k: [] for k in RULES}
        windows = 0
        for t in entry.schedule(stamp, width):
            f = entry.window(day, t, width)
            if not f:
                continue
            windows += 1
            picks = candidates(f, ctx)
            options = []
            for k, s in picks.items():
                est = entry.hurdle(f[s]["price"], estimates[k])
                if est["pass"]:
                    options.append((est["lower"] - 1.25 * est["cost"], s))
            if options:
                picks["learned"] = max(options)[1]
            picks["QQQ"] = "QQQ"
            for k, s in picks.items():
                r = stats[k]
                r["attempts"] += 1
                result = entry.label(day, t, width, s)
                if result and k in RULES:
                    samples[k].append(result["gross"])
                account = risk[k]
                if (
                    account["pause"]
                    or account["cash"]
                    <= account["peak"] * (1 - pulse.POLICY["stop_drawdown"])
                    or r["miss"]
                    or r["r"][1] <= -pulse.POLICY["day_loss"]
                ):
                    r["blocked"] += 1
                elif not result:
                    r["miss"] += 1
                else:
                    r["trades"] += 1
                    r["r"] = [a + b for a, b in zip(r["r"], result["r"])]
        history.append({"samples": samples})
        for k, account in risk.items():
            net = stats[k]["r"][1]
            account["cash"] += net
            account["peak"] = max(account["cash"], account["peak"])
            account["pause"] = (
                pulse.POLICY["cooldown"]
                if net <= -pulse.POLICY["day_loss"]
                else max(0, account["pause"] - 1)
            )
        rows.append(
            {
                "day": stamp,
                "source": prior.get("date"),
                "windows": windows,
                "books": stats,
            }
        )
    return rows, {k: entry.calibration(history, k) for k in RULES}
