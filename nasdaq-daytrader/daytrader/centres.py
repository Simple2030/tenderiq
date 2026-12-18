"""Public observations for seven deterministic research agents. No broker or keys."""

import csv
import json
import math
import re
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from xml.etree import ElementTree

import requests

from .feeds import ET

# name, operating instruction, QQQ direction, sessions
AGENTS = {
    "RATES": (
        "ריבית ריאלית",
        "השווה את שתי התשואות הריאליות האחרונות לעשר שנים. הדגם מכירה בחסר בעלייה של 10 נקודות בסיס לפחות.",
        -1,
        1,
    ),
    "EARNINGS": (
        "דוחות חברות",
        "השווה את הכנסות הפעילות של מיקרוסופט לרבעון המקביל. הדגם קנייה בצמיחה מעל 20%.",
        1,
        1,
    ),
    "CAPEX": (
        "השקעות בתשתיות",
        "חשב את הגידול השנתי בהוצאות ההון הרבעוניות של אמזון. הדגם החזקה לחמישה ימים בגידול של 30% לפחות.",
        1,
        5,
    ),
    "INDEX": (
        "הרכב המדד",
        "בדוק שינויי הרכב. הדגם קנייה ביום כניסת שלוש חברות לפחות לפי הודעה רשמית שנקלטה מראש.",
        1,
        1,
    ),
    "VXN": (
        "תנודתיות",
        "השווה שתי סגירות של VXN. הדגם קנייה אחרי עלייה של 20% לפחות.",
        1,
        1,
    ),
    "POLICY": (
        "רגולציה",
        "סנן כללים סופיים של BIS לפי הופעת שתי המילים semiconductor ו־export בכותרת. הדגם מכירה בחסר.",
        -1,
        1,
    ),
    "FOMC": (
        "לוח החלטות הריבית",
        "זהה הודעת החלטה של הפד. הדגם קנייה בפתיחה הבאה.",
        1,
        1,
    ),
}
SOURCES = {
    "RATES": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFII10",
    "VXN": "https://cdn.cboe.com/api/global/us_indices/daily_prices/VXN_History.csv",
    "FOMC": "https://www.federalreserve.gov/feeds/press_monetary.xml",
    "POLICY": "https://www.federalregister.gov/api/v1/documents.json?conditions[agencies][]=industry-and-security-bureau&conditions[type][]=RULE&per_page=20",
    "INDEX": "https://en.wikipedia.org/wiki/List_of_NASDAQ-100_companies",
}
FIELDS = {
    "EARNINGS": ("MSFT", "quarterlyOperatingRevenue"),
    "CAPEX": ("AMZN", "quarterlyCapitalExpenditure"),
}
# Dated public releases can also be added when their publisher blocks RSS.
NOTICES = [
    {
        "published": "2026-12-11T20:00:00-05:00",
        "effective": "2026-12-21",
        "additions": ["ANT", "GM", "HLT", "KMB", "MDLN"],
        "removals": ["ALNY", "CRWV", "DXCM", "MCHP", "ODFL"],
        "link": "https://www.nasdaq.com/press-release/nasdaq-announces-annual-reconstitution-nasdaq-100-indexr-2026-12-12",
    }
]


def url_for(key, now):
    if key == "RATES":
        year = now.year
        return (
            f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{year}/all"
            f"?type=daily_treasury_real_yield_curve&field_tdr_date_value={year}&page&_format=csv"
        )
    if key not in FIELDS:
        return SOURCES[key]
    ticker, field = FIELDS[key]
    field += (
        ",quarterlyOperatingIncome"
        if key == "EARNINGS"
        else ",quarterlyOperatingRevenue"
    )
    stop = int(now.timestamp())
    return (
        f"https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{ticker}"
        f"?symbol={ticker}&type={field}&period1={stop - 900 * 86400}&period2={stop}"
    )


def series(key, text, now):
    values = {}
    curves = {}
    for row in csv.DictReader(text.splitlines()):
        if key == "RATES" and "10 YR" in row:
            stamp, raw = (
                str(datetime.strptime(row["Date"], "%m/%d/%Y").date()),
                row["10 YR"],
            )
        elif key == "RATES":
            stamp, raw = row["observation_date"], row["DFII10"]
        else:
            stamp, raw = (
                str(datetime.strptime(row["DATE"], "%m/%d/%Y").date()),
                row["CLOSE"],
            )
        if key == "RATES" and row.get("5 YR") and row.get("30 YR"):
            try:
                curve = [float(row[f"{t} YR"]) for t in (5, 10, 30)]
                if all(map(math.isfinite, curve)):
                    curves[stamp] = curve
            except ValueError:
                pass
        if raw and raw != "." and date.fromisoformat(stamp) <= now.date():
            values[stamp] = float(raw)
    prior, stamp = sorted(values)[-2:]
    a, b = values[prior], values[stamp]
    if not all(map(math.isfinite, (a, b))) or (key == "VXN" and min(a, b) <= 0):
        raise ValueError("invalid observation")
    change = round((b - a) * 100 if key == "RATES" else (b / a - 1) * 100, 6)
    unit = "נ״ב" if key == "RATES" else "%"
    payload = {
        "previous_date": prior,
        "previous": a,
        "value": b,
        "change": change,
        "unit": unit,
    }
    if stamp in curves and prior in curves:
        payload.update(curve=curves[stamp], previous_curve=curves[prior])
    return (
        stamp,
        stamp,
        payload,
        f"{a:g} ← {b:g} ({change:+.2f} {unit})",
        change >= (10 if key == "RATES" else 20),
    )


def company(key, text, now):
    ticker, field = FIELDS[key]
    blocks = json.loads(text)["timeseries"]["result"]
    block = next((b for b in blocks if field in b), {})
    if block["meta"]["symbol"] != [ticker]:
        raise ValueError("wrong company")
    values = {
        r["asOfDate"]: float(r["reportedValue"]["raw"])
        for r in block[field]
        if r["periodType"] == "3M"
        and r["currencyCode"] == "USD"
        and date.fromisoformat(r["asOfDate"]) <= now.date()
    }
    stamp = max(values)
    prior = str(int(stamp[:4]) - 1) + stamp[4:]
    a, b = values[prior], values[stamp]
    if not all(map(math.isfinite, (a, b))) or (
        max(a, b) >= 0 if key == "CAPEX" else min(a, b) <= 0
    ):
        raise ValueError("inconsistent units")
    growth = (b / a - 1) * 100
    companion = (
        "quarterlyOperatingIncome" if key == "EARNINGS" else "quarterlyOperatingRevenue"
    )
    extra = {}
    for part in blocks:
        if part.get("meta", {}).get("symbol") != [ticker]:
            continue
        for item in part.get(companion, []):
            if item.get("periodType") != "3M" or item.get("currencyCode") != "USD":
                continue
            raw = item.get("reportedValue", {}).get("raw")
            if isinstance(raw, (int, float)) and math.isfinite(raw):
                extra[item["asOfDate"]] = raw
    pair = {}
    if stamp in extra and prior in extra and min(extra[stamp], extra[prior]) > 0:
        pair = {
            "secondary_field": companion,
            "secondary": extra[stamp],
            "prior_secondary": extra[prior],
        }
    return (
        stamp,
        stamp,
        {
            **pair,
            "ticker": ticker,
            "field": field,
            "usd": b,
            "prior_usd": a,
            "prior_period": prior,
            "growth_pct": growth,
        },
        f"{ticker} · {abs(b) / 1e9:.2f} מיליארד דולר, שינוי שנתי {growth:+.1f}%",
        (abs(b) * 10 >= abs(a) * 13 if key == "CAPEX" else b * 5 > a * 6),
    )


def official_notice(text, link, now):
    plain = " ".join(unescape(re.sub("<[^>]+>", " ", text)).split())
    if "annual reconstitution of the Nasdaq-100 Index" not in plain:
        return None
    effective = re.search(
        r"effective prior to market open on [A-Za-z]+, ([A-Za-z]+ [0-9]+, [0-9]{4})",
        plain,
    )
    if not effective or "will be added to the index:" not in plain:
        return None
    stamp = datetime.strptime(effective[1], "%B %d, %Y").date()
    additions = plain.split("will be added to the index:", 1)[1].split(
        "As a result", 1
    )[0][:1400]
    symbols = sorted(set(re.findall(r"\(Nasdaq:\s*([A-Z.]{1,6})\)", additions)))
    if not symbols or not now.date() < stamp <= now.date() + timedelta(days=31):
        return None
    return {
        "published": now.isoformat(),
        "effective": str(stamp),
        "additions": symbols,
        "link": link,
    }


def annual_notice(now, fetch, previous):
    for n in NOTICES + [r["data"].get("notice") for r in reversed(previous)]:
        if (
            n
            and datetime.fromisoformat(n["published"]) <= now
            and date.fromisoformat(n["effective"]) >= now.date()
        ):
            return n
    if now.month != 12 or not 8 <= now.day <= 24:
        return None
    first = date(now.year, 12, 1)
    friday = first + timedelta(days=(4 - first.weekday()) % 7 + 7)
    for d in (friday + timedelta(days=1), friday):
        if d > now.date() + timedelta(days=1):
            continue
        link = f"https://www.nasdaq.com/press-release/nasdaq-announces-annual-reconstitution-nasdaq-100-indexr-{d}"
        try:
            response = fetch(link, timeout=10)
            response.raise_for_status()
            n = official_notice(response.content.decode("utf-8"), link, now)
            if n:
                return n
        except (requests.RequestException, ValueError):
            continue
    return None


def policy_terms(abstract):
    # Count phrases instead of storing the entire external text.
    words = abstract.lower()
    return {
        k: sum(words.count(term) for term in terms)
        for k, terms in {
            "tighten": (
                "license requirement",
                "restrict",
                "prohibit",
                "additional control",
                "imposing",
            ),
            "relax": (
                "license exception",
                "suspension",
                "remov",
                "exempt",
                "rescission",
            ),
            "chips": (
                "semiconductor",
                "advanced computing",
                "integrated circuit",
                "chip manufacturing",
            ),
        }.items()
    }


def parse(key, text, now, notice=None):
    if key in FIELDS:
        return company(key, text, now)
    if key in ("RATES", "VXN"):
        return series(key, text, now)
    if key == "FOMC":
        items = ElementTree.fromstring(text).findall("./channel/item")
        stamp, link = max(
            (
                parsedate_to_datetime(item.findtext("pubDate")).astimezone(ET),
                item.findtext("link"),
            )
            for item in items
            if item.findtext("title", "").strip()
            == "Federal Reserve issues FOMC statement"
            and parsedate_to_datetime(item.findtext("pubDate")) <= now
        )
        return (
            link,
            str(stamp.date()),
            {"link": link, "published": stamp.isoformat()},
            "הודעת החלטת ריבית של הפד",
            True,
        )
    if key == "POLICY":
        rules = [
            r
            for r in json.loads(text)["results"]
            if r["type"] == "Rule"
            and date.fromisoformat(r["publication_date"]) <= now.date()
        ]
        matches = [
            r
            for r in rules
            if all(w in r["title"].lower() for w in ("semiconductor", "export"))
        ]
        latest = max(rules, key=lambda r: r["publication_date"])
        r = max(matches, key=lambda r: r["publication_date"]) if matches else latest
        return (
            r["document_number"],
            r["publication_date"],
            {
                "title": r["title"],
                "link": r["html_url"],
                "latest_checked": latest["publication_date"],
                "terms": policy_terms(r.get("abstract") or ""),
            },
            r["title"],
            bool(matches),
        )
    table = text.split('id="constituents"', 1)[1].split("</table>", 1)[0]
    tickers = sorted(
        set(re.findall(r"<tr[^>]*>\s*<td[^>]*>\s*([A-Z.]{1,6})\s*</td>", table))
    )
    if not 95 <= len(tickers) <= 110:
        raise ValueError("invalid constituents")
    event = notice
    description = f"{len(tickers)} ניירות במקור המשני"
    if event:
        description += (
            f" · {len(event['additions'])} מצטרפות בהודעה ל־{event['effective']}"
        )
    return (
        event["effective"] if event else "snapshot",
        str(now.date()),
        {"tickers": tickers, "notice": event},
        description,
        bool(event and len(event["additions"]) >= 3),
    )


def observe(key, source, text, now, notice=None):
    event, stamp, payload, summary, trigger = parse(key, text, now, notice)
    age = (now.date() - date.fromisoformat(stamp)).days
    if key in FIELDS and age > 160 or key in ("RATES", "VXN") and age > 5:
        raise ValueError("stale data")
    return {
        "event": event,
        "available_at": now.isoformat(),
        "source": source,
        "date": stamp,
        "data": payload,
        "summary": summary,
        "meets_rule": trigger,
    }


def collect(ledger, fetch=requests.get, clock=lambda: datetime.now(ET), log=print):
    desk = ledger.setdefault("centres", {})
    for key, (label, prompt, side, days) in AGENTS.items():
        agent = desk.setdefault(
            key, {"label": label, "prompt": prompt, "version": 1, "history": []}
        )
        now = clock()
        source = url_for(key, now)
        # Retry failed sources on the same day, never replace a successful capture.
        if agent["history"]:
            last = datetime.fromisoformat(agent["history"][-1]["available_at"])
            if last.date() == now.date() and (last.hour >= 16 or now.hour < 16):
                continue
        sources = [source]
        if key == "RATES":
            sources.append(SOURCES["RATES"])
        elif key in FIELDS:
            sources.append(source.replace("query1.", "query2."))
        for address in sources:
            try:
                response = fetch(
                    address,
                    timeout=25,
                    headers={"User-Agent": "Mozilla/5.0 (research script)"},
                )
                response.raise_for_status()
                notice = (
                    annual_notice(clock(), fetch, agent["history"])
                    if key == "INDEX"
                    else None
                )
                row = observe(
                    key, address, response.content.decode("utf-8-sig"), clock(), notice
                )
                break
            except (
                requests.RequestException,
                ValueError,
                KeyError,
                IndexError,
                TypeError,
                ElementTree.ParseError,
            ) as exc:
                failure = {
                    "at": clock().isoformat(),
                    "source": address,
                    "kind": type(exc).__name__,
                }
        else:
            agent["error"] = failure
            log(f"::warning::{key} failed ({failure['kind']})")
            continue
        agent.pop("error", None)
        previous = agent["history"]
        seen = any(r["event"] == row["event"] and r["meets_rule"] for r in previous)
        # Never turn a rediscovered old filing or old release into news.
        fresh = (now.date() - date.fromisoformat(row["date"])).days <= 1
        if key in FIELDS:
            fresh = bool(previous and row["date"] > max(r["date"] for r in previous))
        if key == "INDEX":
            fresh = row["event"] > str(now.date())
            if previous:
                before = set(previous[-1]["data"]["tickers"])
                current = set(row["data"]["tickers"])
                row["data"].update(
                    added=sorted(current - before), removed=sorted(before - current)
                )
        row["signal"] = side if row["meets_rule"] and fresh and not seen else 0
        row["interpretation"] = (
            "long" if row["signal"] > 0 else "short" if row["signal"] < 0 else "watch"
        )
        previous.append(row)
        log(f"{key} {row['date']} {row['interpretation']}")
