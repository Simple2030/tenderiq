"""Bounded, domain-specific predictors. All timestamps refer to New York time."""

from datetime import date, datetime, time
from math import isfinite, log
from statistics import median

from .feeds import ET

# label, dependent evidence group, measurements (fixed before launch)
SPECS = {
    "RATES": ("ריבית", "macro", "שינוי בתשואה הריאלית, רמתה והפתעה מול חציון קודם"),
    "VXN": (
        "תנודתיות",
        "market",
        "שינוי לוגריתמי במדד הפחד, רמה והפתעה מול חציון קודם",
    ),
    "EARNINGS": (
        "דוחות",
        "issuers",
        "צמיחה שנתית בהכנסות פעילות מיקרוסופט והשינוי בקצב הצמיחה",
    ),
    "CAPEX": (
        "השקעות הון",
        "issuers",
        "צמיחת השקעות אמזון, תאוצה ועוצמת השינוי בדולרים",
    ),
    "POLICY": (
        "פיקוח יצוא",
        "policy",
        "כיוון שינוי רגולטורי וזיקה לשבבים לפי כותרת הכלל",
    ),
    "FOMC": (
        "החלטת ריבית",
        "macro",
        "יום המסחר הראשון אחרי הודעה ומרווח הזמן מההודעה הקודמת",
    ),
    "INDEX": ("הרכב המדד", "flows", "שיעור המצטרפות, היקף התחלופה וזמן ההתראה הרשמי"),
    "VOLUME9": (
        "נפח פתיחה",
        "market",
        "רוחב הפעילות, חציון נפח יחסי וריכוזיות בנפח היחסי אתמול",
    ),
}


def bounded(x):
    if not isfinite(x):
        raise ValueError("nonfinite feature")
    return max(-2.0, min(2.0, x))


def before(row, cutoff):
    at = datetime.fromisoformat(row["available_at"])
    return at.tzinfo is not None and at < cutoff


def extract(key, ledger, previous, day):
    """None denotes missing, stale or ineligible input. Never treat it as neutral."""
    cutoff = datetime.combine(day, time(9, 30), ET)
    prior = datetime.combine(previous, time(9, 30), ET)
    if key == "VOLUME9":
        observations = ledger["shadow"].get(key, {}).get("observations", [])
        fact = next(
            (
                r["fact"]
                for r in reversed(observations)
                if r["fact"]["date"] == str(previous)
            ),
            None,
        )
        if not fact or not fact.get("median") or not before(fact, cutoff):
            return None
        ratios = [fact["volume"][s] / m for s, m in fact["median"].items()]
        if len(ratios) != 9 or min(ratios) <= 0:
            return None
        hhi = sum((v / sum(ratios)) ** 2 for v in ratios)
        x = [(fact["count"] - 4.5) / 4.5, log(median(ratios)), 9 * hhi - 1]
        return pack(fact, x)
    rows = [
        r
        for r in ledger.get("centres", {}).get(key, {}).get("history", [])
        if before(r, cutoff)
    ]
    if not rows:
        return None
    r = rows[-1]
    if date.fromisoformat(r["date"]) > datetime.fromisoformat(r["available_at"]).date():
        return None
    data = r["data"]
    # First observation of an event only. Never trade a feed refresh or revision.
    if key == "INDEX":
        r = next(
            (
                v
                for v in reversed(rows)
                if v["event"] == str(day) and v["data"].get("notice")
            ),
            None,
        )
        if not r:
            return None
        notice = r["data"]["notice"]
        published = datetime.fromisoformat(notice["published"])
        if published > datetime.fromisoformat(r["available_at"]) or notice[
            "effective"
        ] != str(day):
            return None
        n = len(set(notice["additions"]))
        x = [
            n / 5,
            (n + len(set(notice.get("removals", [])))) / 10,
            (cutoff - published).days / 10,
        ]
        return pack(r, x)
    first = next(i for i, v in enumerate(rows) if v["event"] == r["event"])
    r = rows[first]
    data = r["data"]
    if not prior <= datetime.fromisoformat(r["available_at"]) < cutoff:
        return None
    past = {v["event"]: v for v in rows[:first]}
    if key in ("EARNINGS", "CAPEX"):
        if not past or r["date"] <= max(v["date"] for v in past.values()):
            return None
        old = rows[first - 1]
        gap = (date.fromisoformat(r["date"]) - date.fromisoformat(old["date"])).days
        if not 75 <= gap <= 105 or (day - date.fromisoformat(r["date"])).days > 120:
            return None
        g = data["growth_pct"]
        scale = 20 if key == "EARNINGS" else 30
        x = [
            g / scale,
            (g - old["data"]["growth_pct"]) / scale,
            (abs(data["usd"]) - abs(data["prior_usd"])) / 10e9,
        ]
    elif key in ("RATES", "VXN"):
        if (day - date.fromisoformat(r["date"])).days > 5 or data["previous_date"] >= r[
            "date"
        ]:
            return None
        delta = data["change"]
        recent = [v["data"]["change"] for v in list(past.values())[-60:]]
        shock = (delta - median(recent)) if recent else 0
        if key == "RATES":
            x = [delta / 10, data["value"] / 3, shock / 10]
        else:
            x = [
                log(data["value"] / data["previous"]) * 5,
                data["value"] / 30,
                shock / 20,
            ]
    elif key == "FOMC":
        released = datetime.fromisoformat(data["published"])
        if not prior <= released <= datetime.fromisoformat(r["available_at"]):
            return None
        gap = (
            (
                released - datetime.fromisoformat(rows[first - 1]["data"]["published"])
            ).days
            if past
            else 0
        )
        x = [1.0, gap / 45, float(0 < gap < 21)]
    else:
        if (day - date.fromisoformat(r["date"])).days > 4:
            return None
        title = data["title"].lower()
        relax = any(
            t in title for t in ("removal", "suspension", "exception", "rescind")
        )
        restrict = any(
            t in title
            for t in ("restriction", "control", "addition", "license requirement")
        )
        chips = any(t in title for t in ("semiconductor", "computing", "chip"))
        x = [float(relax) - float(restrict), float(chips), float("export" in title)]
        if not any(x):
            return None
    return pack(r, x)


def pack(row, x):
    return {
        "event": row.get("event", row["date"]),
        "available_at": row["available_at"],
        "source": row["source"],
        "x": [round(bounded(v), 6) for v in x],
    }
