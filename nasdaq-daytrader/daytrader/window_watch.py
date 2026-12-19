"""Observe committed slots. Never replay an expired decision. Manual runs only inspect."""

import json
import os
import subprocess
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")


def now():
    return datetime.now(NY)


def wait(target):
    time.sleep(max(0, (target - now()).total_seconds()))


def gh(*args):
    return subprocess.check_output(["gh", *args], timeout=45, text=True)


def monitor():
    # Use the same holiday and slot lists as the engine. No trade data is written here.
    from .market_calendar import CLOSED, schedule

    current = now()
    d = str(current.date())
    manual = os.environ.get("GITHUB_EVENT_NAME") != "schedule"
    slot_list = schedule(d, 5)
    start = current.replace(hour=9, minute=30, second=0, microsecond=0)
    if manual:
        summary = json.loads(
            gh(
                "api",
                "repos/Simple2030/tenderiq/contents/summary.json?ref=codex/prism-memory",
                "-H",
                "Accept: application/vnd.github.raw+json",
            )
        )
        print("Read-only inspection", summary.get("last_closed_session"))
        return True
    if current.weekday() > 4 or d in CLOSED or current.year > 2028:
        return True
    morning = os.environ["SCHEDULE"].split()[1] == "9"
    targets = [t for t in slot_list if (t < 190) == morning]
    for t in targets:
        deadline = start + timedelta(minutes=t)
        wait(deadline - timedelta(minutes=5))
        if now() >= deadline:
            print("Late start. No replay", t, flush=True)
            continue
        try:
            gh(
                "workflow",
                "run",
                "prism-cloud.yml",
                "--ref",
                "main",
                "-f",
                "mode=window",
            )
            print("Requested", d, t, flush=True)
        except (subprocess.SubprocessError, OSError) as err:
            print("Fallback failed", t, type(err).__name__, flush=True)
    if not targets:
        return True
    wait(start + timedelta(minutes=targets[-1] + 9))
    summary = json.loads(
        gh(
            "api",
            "repos/Simple2030/tenderiq/contents/summary.json?ref=codex/prism-memory",
            "-H",
            "Accept: application/vnd.github.raw+json",
        )
    )
    evidence = summary.get("window_coverage", {})
    auto = (
        set(evidence.get("automatic_slots", [])) if evidence.get("date") == d else set()
    )
    missing = sorted(set(targets if morning else slot_list) - auto)
    result = f"STOCKY {d} | automatic {len(auto.intersection(slot_list))}/{len(slot_list)} | missing in scope {missing}"
    print(result)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
        print(result, file=f)
    return not missing


if __name__ == "__main__":
    if not monitor():
        raise SystemExit(1)
