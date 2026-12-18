"""Domain experiments. No current-day bar or future snapshots are passed to an operator."""

from datetime import datetime, time, timedelta
from math import isfinite, log, sqrt
from statistics import fmean

from .feeds import ET
from .specialists import SPECS, before, bounded, extract

# All features are dimensionless, signed and clipped before symbolic search.
FACTORS = {
    "RATES": ("real_level_move", "slope_move", "belly_move"),
    "VXN": ("implied_gap", "fast_slow", "weekly_slow"),
    "EARNINGS": ("sales_growth", "margin_change", "profit_gap"),
    "CAPEX": ("investment_growth", "intensity_change", "sales_gap"),
    "INDEX": ("turnover", "notice_days", "pre_runup"),
    "FOMC": ("announcement_move", "pre_move", "reversal"),
    "POLICY": ("tightening", "chip_intensity", "title_alignment"),
    "VOLUME9": ("signed_flow", "participation", "concentration"),
}
QUESTIONS = {
    "RATES": "האם שינוי בשיפוע העקום הריאלי מסביר את היום הבא מעבר לשינוי ברמה?",
    "VXN": "האם הפער בין התנודתיות הגלומה לתנודתיות שנמדדה משתנה כשהשוק מאיץ?",
    "EARNINGS": "האם גידול בהכנסות מיקרוסופט מלווה גם בשיפור בשולי הרווח התפעולי?",
    "CAPEX": "האם השקעות אמזון גדלות מהר יותר מהמכירות ומה הקשר ליום הבא?",
    "INDEX": "האם תנועת המדד לפני החלפת ההרכב מתהפכת עם כניסת השינוי?",
    "FOMC": "האם השינוי אחרי הודעת הפד נמשך ביום הבא או מתהפך?",
    "POLICY": "האם כותרת הכלל והתקציר מסכימים לגבי החמרה במגבלות שבבים?",
    "VOLUME9": "האם נפח חריג מפוזר בין מניות עולות או מרוכז במניה בודדת?",
}


def realised(prices):
    # Close-based proxy; not high-frequency integrated variance.
    if len(prices) < 23:
        raise ValueError("short volatility history")
    moves = [log(b / a) ** 2 for a, b in zip(prices[-23:-1], prices[-22:])]
    return [sqrt(252 * fmean(moves[-n:])) for n in (1, 5, 22)]


def window(batches, symbol, start, n):
    wanted = [start + timedelta(minutes=5 * i) for i in range(n)]
    bars = [
        b for batch in batches for b in batch if b.symbol == symbol and b.ts in wanted
    ]
    if [b.ts for b in bars] != wanted or any(min(b.open, b.close) <= 0 for b in bars):
        raise ValueError("incomplete bar window")
    return log(bars[-1].close / bars[0].open)


def factors(key, obs, prices, batches, previous):
    data = obs.get("data", {})
    if key == "RATES":
        a, b, c = [
            (x - y) * 100
            for x, y in zip(data["curve"], data["previous_curve"], strict=True)
        ]
        return [(a + b + c) / 30, (c - a) / 10, (2 * b - a - c) / 10]
    if key == "VXN":
        daily, weekly, monthly = realised(prices)
        return [
            (data["value"] / 100 - monthly) * 5,
            (daily - monthly) * 5,
            (weekly - monthly) * 5,
        ]
    if key in ("CAPEX", "EARNINGS"):
        old, new = abs(data["prior_usd"]), abs(data["usd"])
        y, x = data["prior_secondary"], data["secondary"]
        if min(old, new, x, y) <= 0:
            raise ValueError("unusable quarter")
        if key == "EARNINGS":
            return [
                log(new / old) * 5,
                (x / new - y / old) * 20,
                log((x / y) / (new / old)) * 5,
            ]
        return [
            log(new / old) * 3,
            (new / x - old / y) * 10,
            log((new / old) / (x / y)) * 3,
        ]
    if key == "INDEX":
        event = data["notice"]
        published = datetime.fromisoformat(event["published"]).astimezone(ET)
        cutoff = datetime.combine(previous, time(16), ET)
        if published >= cutoff or len(prices) < 6:
            raise ValueError("no prior window")
        # Five-session return is a market control, not constituent performance.
        return [
            len(set(event["additions"])) / 5,
            (cutoff - published).days / 10,
            log(prices[-1] / prices[-6]) * 20,
        ]
    if key == "FOMC":
        stamp = datetime.fromisoformat(data["published"]).astimezone(ET)
        if stamp.date() != previous or stamp.minute % 5 or stamp.second:
            raise ValueError("unaligned release")
        pre = window(batches, "QQQ", stamp - timedelta(minutes=30), 6)
        post = window(batches, "QQQ", stamp, 6)
        return [post * 100, pre * 100, (post - pre) * 100]
    if key == "POLICY":
        terms = data["terms"]
        direction = terms["tighten"] - terms["relax"]
        if not sum(terms.values()):
            raise ValueError("no policy evidence")
        return [direction / 3, terms["chips"] / 3, -obs["title_score"] * direction / 3]
    start = datetime.combine(previous, time(9, 30), ET)
    ratios = {s: obs["volume"][s] / m for s, m in obs["median"].items()}
    moves = {s: window(batches, s, start, 6) for s in ratios}
    total = sum(ratios.values())
    signed = sum(moves[s] * ratios[s] for s in ratios) / total
    return [
        signed * 100,
        sum((1 if v > 0 else -1 if v < 0 else 0) for v in moves.values()) / 9,
        9 * sum((r / total) ** 2 for r in ratios.values()) - 1,
    ]


def snapshot(ledger, prior, day, batches):
    if not prior or prior[-1].d >= day or any(b.d >= day for b in prior):
        raise ValueError("research cutoff")
    previous = prior[-1].d
    prices = [b.c for b in prior]
    if len(prices) < 23 or not all(isfinite(v) and v > 0 for v in prices):
        return {}, dict.fromkeys(SPECS, "market_history")
    cutoff = datetime.combine(day, time(9, 30), ET)
    trend = bounded(log(prices[-1] / prices[-21]) * 20)
    facts, missing = {}, {}
    for key in SPECS:
        try:
            signal = extract(key, ledger, previous, day)
            if not signal:
                missing[key] = "no_event"
                continue
            if key == "VOLUME9":
                obs = next(
                    r["fact"]
                    for r in reversed(ledger["shadow"][key]["observations"])
                    if r["fact"]["date"] == str(previous)
                )
            else:
                obs = next(
                    r
                    for r in ledger["centres"][key]["history"]
                    if before(r, cutoff)
                    and r["event"] == signal["event"]
                    and r["available_at"] == signal["available_at"]
                )
                if key == "POLICY":
                    obs = obs | {"title_score": signal["x"][0]}
            x = factors(key, obs, prices, batches, previous)
            data = obs.get("data", {})
            facts[key] = {
                "event": signal["event"],
                "available_at": signal["available_at"],
                "source": (data.get("notice") or {}).get("link")
                or data.get("link")
                or signal["source"],
                "market_through": str(previous),
                "values": dict(
                    zip(FACTORS[key], [round(bounded(v), 7) for v in x], strict=True)
                )
                | {"trend": trend},
            }
        except (
            ValueError,
            KeyError,
            TypeError,
            ZeroDivisionError,
            StopIteration,
            IndexError,
            OverflowError,
        ):
            missing[key] = "incomplete"
    return facts, missing
