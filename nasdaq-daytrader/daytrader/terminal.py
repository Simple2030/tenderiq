"""Read-only projections for the local STOCKY trading desk."""

from datetime import datetime
from pathlib import Path

import requests

from . import cloud_skills, entry, entry_live, execution, pulse, pulse_run, radar
from .feeds import ET

CACHE = Path("state/terminal")
SUMMARY = "https://raw.githubusercontent.com/Simple2030/tenderiq/codex/prism-memory/summary.json"


def capture(day, slots):
    save_bars(day, entry.folded(slots))


def save_bars(day, bars):
    if not bars.get("QQQ"):
        return
    pulse_run.save(
        CACHE / (day + ".json"),
        {
            s: [
                [t, b.open, b.high, b.low, b.close, b.volume]
                for t, b in sorted(rows.items())
                if b
            ]
            for s, rows in bars.items()
        },
    )


def backfill(now):
    # Recover chart history missed while the local console was offline.
    # Never manufacture signals or fills from these delayed bars.
    marker = CACHE / "backfill.json"
    if pulse_run.read(marker, {}).get("day") == str(now.date()):
        return
    days = radar.pack(radar.download("5m", "5d"), 5, now)
    updated = False
    for d, bars in days.items():
        if d >= str(now.date()) or len(bars) < 25 or not bars.get("QQQ"):
            continue
        prior = pulse_run.read(CACHE / (d + ".json"), {})
        if len(prior.get("QQQ", [])) <= sum(bool(b) for b in bars["QQQ"].values()):
            save_bars(d, bars)
        updated = True
    if updated:
        pulse_run.save(marker, {"day": str(now.date())})


def sync():
    backfill(datetime.now(ET))
    # Keep the display copy independent from the local experiment ledger.
    ledger = requests.get(
        "https://raw.githubusercontent.com/Simple2030/tenderiq/main/nasdaq-daytrader/paper/ledger.json",
        timeout=12,
    )
    ledger.raise_for_status()
    source = ledger.json()
    if (
        isinstance(source, dict)
        and isinstance(source.get("trades"), list)
        and isinstance(source.get("portfolio"), dict)
    ):
        pulse_run.save(
            CACHE / "portfolio.json",
            {k: source[k] for k in ("last_date", "portfolio", "trades")},
        )

    response = requests.get(SUMMARY, timeout=10)
    response.raise_for_status()
    data = response.json()
    if isinstance(data, dict) and isinstance(data.get("runs"), int):
        pulse_run.save(CACHE / "cloud.json", data)


def journal(rows):
    return [
        {
            "at": r["at"],
            "status": r["status"],
            "symbol": (r.get("candidate") or {}).get("s"),
            "reasons": r.get("reasons", []),
            "signal": r.get("signal") or execution.signal(r.get("candidate") or {}),
            "benchmark": r.get("benchmark"),
            "plan": r.get("plan"),
            "fills": r.get("fills"),
            "revision": r.get("revision"),
            "settled": r.get("settled"),
            "r": r.get("r"),
            "net": r.get("r", [None, None])[1] if r["status"] == "done" else None,
        }
        for r in rows
    ]


def signals(panel):
    if not panel or not panel.get("ready"):
        return {}
    ranks = pulse.ranks(panel)
    return {
        k: cloud_skills.candidate(spec, panel, ranks)
        for k, spec in cloud_skills.seeds().items()
    }


def data(panel, history):
    ledger = pulse_run.read(Path("paper/ledger.json"), {})
    remote = pulse_run.read(CACHE / "portfolio.json", {})
    if remote.get("last_date", "") > ledger.get("last_date", ""):
        ledger = remote
    sessions = {}
    for p in sorted(CACHE.glob("????-??-??.json"))[-6:]:
        sessions[p.stem] = pulse_run.read(p, {})
    if not sessions and history:
        last = max(history)
        sessions[last] = {
            s: [[i * 5, *b[1:6]] for i, b in enumerate(bars)]
            for s, bars in history[last].items()
            if bars
        }
    prices = {
        s: pulse_run.read(
            Path("state/intelligence") / ("prices-" + s + ".json"), {}
        ).get("data", {})
        for s in radar.ALL
    }
    logs = {
        p.stem: journal(pulse_run.read(p, []))
        for p in sorted(entry_live.LOG.glob("????-??-??.json"))[-7:]
    }
    return {
        "clock": datetime.now(ET).isoformat(),
        "bars": sessions,
        "close": {s: dict(sorted(v.items())[-70:]) for s, v in prices.items()},
        "logs": logs,
        "portfolio": ledger.get("portfolio", {}).get("history", [])[-60:],
        "trades": ledger.get("trades", [])[-100:],
        "names": entry_live.NAMES,
        "groups": radar.GROUPS,
        "cloud": pulse_run.read(CACHE / "cloud.json", {}),
        "schedule": {d: entry.schedule(d, 5) for d in sessions},
        "signals": signals(panel),
        "panelDate": (panel or {}).get("date"),
        "end": (panel or {}).get("end"),
    }
