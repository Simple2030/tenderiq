"""Once per calendar day, collect public bibliographic metadata. Never execute or trade on it."""

import re
from datetime import datetime
from time import sleep

import requests

from .feeds import ET

TOPICS = {
    "RATES": "yield curve equity returns",
    "VXN": "implied volatility stock returns",
    "EARNINGS": "earnings announcement drift",
    "CAPEX": "capital investment stock returns",
    "POLICY": "trade policy uncertainty stocks",
    "FOMC": "monetary policy announcements stock market",
    "INDEX": "index inclusion price effects",
    "VOLUME9": "trading volume stock returns",
    "trend": "intraday momentum stock market",
    "relative": "industry momentum stock returns",
    "reversion": "short term reversal stock returns",
    "volume": "volume intraday stock liquidity",
    "range": "trading range breakout rules",
    "breadth": "market breadth stock returns",
    "execution": "optimal execution market impact",
    "validation": "forecast evaluation probability scoring",
}


def setup(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS reading(agent TEXT,doi TEXT,title TEXT,seen TEXT, PRIMARY KEY(agent,doi))"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS reading_checks(day TEXT,agent TEXT,status TEXT,PRIMARY KEY(day,agent))"
    )


def candidates(topic, now):
    r = requests.get(
        "https://api.crossref.org/works",
        params={
            "query.title": topic,
            "filter": "type:journal-article,until-pub-date:" + str(now.date()),
            "select": "DOI,title",
            "rows": 10,
        },
        headers={
            "User-Agent": "StockyPaperResearch/1.0 (https://github.com/Simple2030/tenderiq)"
        },
        timeout=6,
    )
    r.raise_for_status()
    for item in r.json()["message"]["items"]:
        doi = item["DOI"].lower()
        title = " ".join(re.sub("<[^>]*>", "", item["title"][0]).split())[:220]
        if (
            re.fullmatch(r"10\.[0-9]{4,9}/[-a-z0-9._;()/]+", doi)
            and len(set(topic.split()) & set(re.findall("[a-z]+", title.lower()))) >= 2
        ):
            yield doi, title


def update(db, now):
    setup(db)
    day = str(now.date())
    for k, topic in TOPICS.items():
        if db.execute(
            "SELECT 1 FROM reading_checks WHERE day=? AND agent=?", (day, k)
        ).fetchone():
            continue
        state = "no_new_match"
        try:
            for doi, title in candidates(topic, now):
                if db.execute(
                    "INSERT OR IGNORE INTO reading VALUES(?,?,?,?)",
                    (k, doi, title, datetime.now(ET).isoformat()),
                ).rowcount:
                    state = "added"
                    break
        except (OSError, ValueError, TypeError, LookupError, AttributeError) as exc:
            state = "unavailable"
            if getattr(getattr(exc, "response", None), "status_code", None) in (
                403,
                429,
            ):
                db.executemany(
                    "INSERT OR IGNORE INTO reading_checks VALUES(?,?,?)",
                    [(day, key, "limited") for key in TOPICS],
                )
                return
        db.execute("INSERT INTO reading_checks VALUES(?,?,?)", (day, k, state))
        sleep(1.1)


def latest(db, key):
    setup(db)
    return [
        dict(r)
        for r in db.execute(
            "SELECT doi,title,seen FROM reading WHERE agent=? ORDER BY seen DESC LIMIT 3",
            (key,),
        )
    ]
