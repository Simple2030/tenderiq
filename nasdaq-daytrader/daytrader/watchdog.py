"""Quiet local maintenance. Only a complete prospective result may raise a desktop alert."""

import subprocess
import sys
from datetime import date, datetime
from time import sleep

import requests

from . import (
    entry,
    entry_live,
    execution,
    flow_lab,
    intel,
    public_data,
    pulse_run,
    radar,
)
from .feeds import ET

ROOT = public_data.ROOT
FEEDS = {
    "SEC": "https://www.sec.gov/news/pressreleases.rss",
    "BEA": "https://www.bea.gov/rss/rss.xml",
}


def official(now, root=ROOT):
    for name, url in FEEDS.items():
        path = root / f"{name}.json"
        old = pulse_run.read(path, {})
        try:
            response = requests.get(url, timeout=10, headers=public_data.HEADERS)
            response.raise_for_status()
            rows = intel.news(response.content, now)
            if not rows:
                continue
            seen = {x["url"]: x["seen"] for x in old.get("data", [])}
            stamp = datetime.now(ET).isoformat()
            for row in rows:
                row["seen"] = seen.get(row["url"], stamp)
            pulse_run.save(path, {"data": rows, "asof": stamp})
        except (ValueError, TypeError, LookupError, OSError, intel.ET.ParseError):
            continue


def validation(days, root):
    # The horizon and thresholds are frozen independently of the search loop.
    if len(days) < 63:
        return None
    results = []
    revision = None
    trades = 0
    for d in sorted(days)[-63:]:
        rows = pulse_run.read(root / (d + ".json"), [])
        if [row["t"] for row in rows] != entry.schedule(d, 5):
            return None
        revision = revision or rows[0].get("revision")
        if revision not in ("public-v1", execution.REVISION):
            return None
        if any(
            row.get("revision") != revision
            or row["status"] not in ("done", "skip")
            or set(row["reasons"])
            & {"late", "history", "coverage", "stale", "unpriced", "halt_stale"}
            for row in rows
        ):
            return None
        completed = [r for r in rows if r["status"] == "done"]
        for r in completed:
            if revision == execution.REVISION and not execution.reconciled(d, r):
                return None
            stamp = datetime.fromisoformat(r["at"]).astimezone(ET)
            if (
                str(stamp.date()) != d
                or not r["t"] <= radar.minutes(stamp) < r["t"] + 2
                or not r["asof"] < d
                or r["reasons"]
                or not r["r"][0] >= r["r"][1] >= r["r"][2]
            ):
                return None
        trades += len(completed)
        net = sum(r["r"][1] for r in completed)
        stress = sum(r["r"][2] for r in completed)
        if not net >= 0.01 or not stress > 0:
            return None
        results.append(net)
    if trades < 100:
        return None
    return {
        "through": max(days),
        "days": len(results),
        "min": min(results),
        "trades": trades,
    }


def alert(days, root=ROOT):
    file = root / "validated.json"
    if file.exists():
        return
    passed = validation(days, entry_live.LOG)
    if passed:
        pulse_run.save(file, passed)
        if sys.platform == "darwin":
            subprocess.run(
                [
                    "/usr/bin/osascript",
                    "-e",
                    'display notification "נמדד לפחות אחוז נטו בכל אחד מ־63 ימי סימולציה. נדרשת ביקורת עצמאית." with title "STOCKY • מחקר מדומה"',
                ],
                check=False,
                timeout=10,
            )


def maintain(now, root=ROOT):
    # Fetch only closed sessions. Avoid mid-session calibration and partial-day labels.
    data = radar.download()
    days = {
        k: v
        for k, v in radar.pack(data, 5, now).items()
        if k < str(now.date()) and "QQQ" in v
    }
    if not days:
        return
    for d in sorted(days)[-5:]:
        public_data.reports(date.fromisoformat(d), root)
    archive = public_data.archive(root)
    if len(archive) < 5:
        return
    analysts = pulse_run.read(root / "analysts.json", {})
    results, est = flow_lab.simulate(days, 5, min(days), archive, analysts)
    pulse_run.save(
        root / "shadow.json", {"through": max(days), "est": est, "days": len(results)}
    )
    # The benchmark calendar also includes sessions with no local observations.
    calendar = {"QQQ": radar.fetch_yahoo("QQQ", "1h", "6mo")}
    dates = sorted(
        {str(b.ts.date()) for b in calendar["QQQ"] if b.ts.date() < now.date()}
    )
    if dates and (now.date() - date.fromisoformat(dates[-1])).days <= 5:
        alert(dates, root)
    pulse_run.save(root / "maintenance.json", {"date": str(now.date())})


def cycle():
    while True:
        now = datetime.now(ET)
        if now.weekday() < 5 and 540 <= now.hour * 60 + now.minute <= 970:
            try:
                public_data.poll_halts()
            except (
                OSError,
                ValueError,
                TypeError,
                LookupError,
                AttributeError,
                intel.ET.ParseError,
            ):
                pass
        sleep(65)


def qualified(summary):
    if not isinstance(summary, dict) or summary.get("verified") is not True:
        return False
    proof = summary.get("evidence")
    return (
        isinstance(proof, dict)
        and proof.get("type") == "preregistered_paper"
        and proof.get("days") == 63
        and proof.get("trades", 0) >= 100
        and proof.get("minimum", 0) >= 0.01
        and proof.get("min_stress", 0) > 0
        and summary.get("trial_days", 0) >= 63
        and bool(proof.get("book"))
    )


def cloud_alert(now, root=ROOT):
    if sys.platform != "darwin" or (root / "cloud-notified.json").exists():
        return
    cache = root / "cloud-check.json"
    if pulse_run.read(cache, {}).get("date") == str(now.date()):
        return
    url = "https://raw.githubusercontent.com/Simple2030/tenderiq/main/nasdaq-daytrader/paper/prism/summary.json"
    response = requests.get(url, timeout=12)
    response.raise_for_status()
    summary = response.json()
    if qualified(summary):
        subprocess.run(
            [
                "/usr/bin/osascript",
                "-e",
                'display notification "שיטה שהוגדרה מראש השיגה לפחות 1% נטו בכל אחד מ־63 ימי סימולציה. נדרשת בדיקה עצמאית." with title "STOCKY • מחקר בענן"',
            ],
            check=True,
            timeout=10,
        )
        pulse_run.save(root / "cloud-notified.json", summary["evidence"])
    pulse_run.save(cache, {"date": str(now.date())})


def update():
    while True:
        now = datetime.now(ET)
        try:
            cloud_alert(now)
        except (
            OSError,
            ValueError,
            TypeError,
            LookupError,
            subprocess.SubprocessError,
        ):
            pass
        official(now)
        try:
            if now.hour >= 4 and pulse_run.read(ROOT / "maintenance.json", {}).get(
                "date"
            ) != str(now.date()):
                maintain(now)
        except (
            OSError,
            ValueError,
            TypeError,
            LookupError,
            subprocess.SubprocessError,
        ):
            pass
        sleep(300)
