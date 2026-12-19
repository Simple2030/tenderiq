"""Unauthenticated public reports. No broker, token, or external model."""

import csv
import json
import math
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from time import sleep

import requests

from . import pulse_run, radar
from .feeds import ET

ROOT = Path("state/public")
OCC = "https://marketdata.theocc.com/volume-query?reportDate={day}&format=csv&volumeQueryType=O&reportType=D&productKind=OSTK&symbolType=ALL&accountType=ALL&porc=BOTH"
FINRA = "https://cdn.finra.org/equity/regsho/daily/CNMSshvol{day}.txt"
HALTS = "https://www.nasdaqtrader.com/rss.aspx?feed=tradehalts"
HEADERS = {
    "User-Agent": "Simple2030 STOCKY research https://github.com/Simple2030/tenderiq"
}


def options(text, day):
    counts = defaultdict(lambda: {"C": 0, "P": 0})
    expected = day.strftime("%m/%d/%Y")
    for row in csv.DictReader(text.splitlines()):
        s = row["underlying"]
        if s not in radar.ALL or row["actype"] != "C":
            continue
        n = int(row["quantity"])
        if n < 0 or row["actdate"] != expected or row["porc"] not in ("C", "P"):
            raise ValueError("invalid OCC row")
        counts[s][row["porc"]] += n
    return {s: row for s, row in counts.items() if row["P"] + row["C"] > 0}


def shorts(text, day):
    result = {}
    for row in csv.DictReader(text.splitlines(), delimiter="|"):
        s = row.get("Symbol")
        if s not in radar.ALL:
            continue
        short, total = float(row["ShortVolume"]), float(row["TotalVolume"])
        if (
            s in result
            or row["Date"] != day.strftime("%Y%m%d")
            or not 0 <= short <= total < math.inf
            or total <= 0
        ):
            raise ValueError("invalid FINRA row")
        result[s] = {"short": short, "total": total}
    return result


def reports(day, root=ROOT):
    path = root / "daily" / (str(day) + ".json")
    report = pulse_run.read(path, {"date": str(day)})
    for key, url, parse in [("occ", OCC, options), ("finra", FINRA, shorts)]:
        if key in report:
            continue
        try:
            r = requests.get(
                url.format(day=day.strftime("%Y%m%d")), timeout=25, headers=HEADERS
            )
            r.raise_for_status()
            parsed = parse(r.content.decode("utf-8-sig"), day)
            if len(parsed) < 24:
                continue
            report[key] = {"seen": datetime.now(ET).isoformat(), "values": parsed}
            pulse_run.save(path, report)
        except (OSError, ValueError, LookupError, TypeError, csv.Error):
            pass
        finally:
            sleep(0.45)
    return report


def archive(root=ROOT):
    return [json.loads(p.read_text()) for p in sorted((root / "daily").glob("*.json"))]


def prior(rows, day):
    # Historical release times aren't in the batch files. Lag by two full sessions.
    eligible = [r for r in rows if r["date"] < day]
    return eligible[-3] if len(eligible) >= 3 else {}


def features(report, analysts, s):
    occ = report.get("occ", {}).get("values", {}).get(s)
    fin = report.get("finra", {}).get("values", {}).get(s)
    targets = analysts.get(s, {}).get("targets", [])
    return {
        "calls": occ["C"] / (occ["C"] + occ["P"]) if occ else None,
        "short": fin["short"] / fin["total"] if fin else None,
        "consensus": targets[0][1] / targets[0][2] - 1
        if targets and targets[0][2] > 0
        else None,
    }


def parse_halts(raw, now):
    from email.utils import parsedate_to_datetime
    from xml.etree import ElementTree

    if len(raw) > 3000000 or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("invalid bulletin")
    feed = ElementTree.fromstring(raw).find("channel")
    stamp = parsedate_to_datetime(feed.findtext("pubDate"))
    items = feed.findall("item")
    if int(feed.findtext("{*}numItems")) != len(items):
        raise ValueError("incomplete halt list")
    active = {}
    for item in items:
        s = item.findtext("{*}IssueSymbol")
        if s not in radar.ALL:
            continue

        def at(d, t):
            return datetime.strptime(
                d + " " + t.split(".")[0], "%m/%d/%Y %H:%M:%S"
            ).replace(tzinfo=ET)

        start = at(item.findtext("{*}HaltDate"), item.findtext("{*}HaltTime"))
        rt = item.findtext("{*}ResumptionTradeTime")
        rd = item.findtext("{*}ResumptionDate")
        if start <= now and (not rt or not rd or at(rd, rt) > now):
            active[s] = start.isoformat()
    return {"published": stamp.isoformat(), "seen": now.isoformat(), "active": active}


def halt_status(s, now, root=ROOT):
    record = pulse_run.read(root / "halts.json", {})
    for k in ("seen", "published"):
        if (
            k not in record
            or not 0 <= (now - datetime.fromisoformat(record[k])).total_seconds() <= 240
        ):
            return "halt_stale"
    if s in record["active"] or "QQQ" in record["active"]:
        return "halt"
    return None


def poll_halts(root=ROOT):
    r = requests.get(HALTS, headers=HEADERS, timeout=12)
    r.raise_for_status()
    pulse_run.save(root / "halts.json", parse_halts(r.content, datetime.now(ET)))


def panel(s, root=ROOT):
    rows = archive(root)
    last = next((r for r in reversed(rows) if "occ" in r and "finra" in r), {})
    a = pulse_run.read(root / "analysts.json", {})
    return {
        "date": last.get("date"),
        "values": features(last, a, s),
        "archive": a.get(s),
        "depth": pulse_run.read(root / "depth.json", {}).get(s),
        "halt": halt_status(s, datetime.now(ET), root),
        "haltAt": pulse_run.read(root / "halts.json", {}).get("seen"),
        "monitored": len(rows),
        "alert": pulse_run.read(root / "validated.json", None),
    }
