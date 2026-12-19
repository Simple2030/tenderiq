"""Generate only the public paper desk from committed inputs in a clean workspace."""
import json
import shutil
import tempfile
from contextlib import chdir
from datetime import datetime, timedelta
from pathlib import Path

from . import console, entry_live, intel, pulse_run, radar, terminal
from .feeds import ET

ROOT = Path(__file__).resolve().parent
BASE = "/tenderiq/"
PAGES = {"index": "terminal", "classic": "console", "radar": "pulse", "equity": "equity"}


def render(source, stamp):
    for page in PAGES:
        if page != "index":
            source = source.replace('"/' + page + '"', f'"{BASE}{page}.html"')
            source = source.replace('"/' + page + '#', f'"{BASE}{page}.html#')
    for asset in console.ASSETS:
        source = source.replace('"' + asset + '"', f'"{BASE}{asset[1:]}"')
    source = source.replace('href="/"', f'href="{BASE}"')
    for route in ("terminal-data", "desk", "pulse", "now"):
        for quote in ('"', "'"):
            source = source.replace(quote + "/" + route + quote,
                                    quote + BASE + route + ".json" + quote)
    for route, var in (("context", "s"), ("day", '$("dates").value')):
        source = source.replace(f'"/{route}/" + {var}', f'"{BASE}{route}/" + {var} + ".json"')
    source = source.replace("נתונים מתעדכנים", "תמונה שמורה").replace("למנוע המקומי", "לנתוני הענן")
    source = source.replace("תוך־יומיות · מקומי", "מתועדות · ענן").replace("שבעת ימי התיעוד המקומיים האחרונים", "רשומות אחרונות מהענן")
    notice = f'<div class="cloud-note">תמונת מצב בענן · נבנתה ב־<bdi>{stamp} ET</bdi> · נתונים מעוכבים · סימולציה בלבד</div>'
    return source.replace("</header>", "</header>" + notice, 1)


def build(out):
    out.mkdir(parents=True, exist_ok=True)

    def emit(key, payload):
        path = out / (key + ".json")
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")))

    history = {
        d: console.series(day, 5)
        for d, day in console.group({
            s: console._load(Path(f"paper/bars/{s}_5m.csv.gz"), s) for s in console.SYMS
        }).items()
    }
    emit("desk", console.snapshot(history, json.loads(Path("paper/ledger.json").read_text())))
    for d, charts in history.items():
        emit("day/" + d, console.view(d, charts, 5))
    emit("now", console.view(max(history), history[max(history)], 5))
    now = datetime.now(ET)
    days = radar.pack(radar.download("5m", "5d"), 5, now)
    panel = None
    for d, day in sorted(days.items()):
        if not day.get("QQQ"):
            continue
        end = max(day["QQQ"]) + 5
        snap = radar.snapshot(day, end, 5)
        if not snap["ready"]:
            continue
        terminal.save_bars(d, day)
        close = datetime.fromisoformat(d).replace(hour=9, minute=30, tzinfo=ET) + timedelta(minutes=end)
        panel = dict(snap, width=5, date=d, stamp=close.timestamp(), active=False, observations=[])
    intel.collect()
    payload = terminal.data(panel, history)
    import requests
    response = requests.get(terminal.SUMMARY, timeout=20)
    response.raise_for_status()
    payload["cloud"] = response.json()
    if not payload["bars"] or not panel:
        raise RuntimeError("Missing market snapshot. Keep the previous published desk.")
    for row in payload["cloud"].get("journal", []):
        payload["logs"].setdefault(row["at"][:10], []).append(row)
    emit("terminal-data", payload)
    emit("pulse", dict(sectors=radar.GROUPS, panel=panel,
                       lab=pulse_run.report(pulse_run.state_now()),
                       tracked=pulse_run.track(), gate=entry_live.panel()))
    for symbol in radar.STOCKS:
        emit("context/" + symbol, intel.context(symbol, None))
    stamp = datetime.now(ET).strftime("%d.%m.%Y %H:%M")
    for page, name in PAGES.items():
        (out / (page + ".html")).write_text(render((ROOT / (name + ".html")).read_text(), stamp))
    for url, (name, _) in console.ASSETS.items():
        dest = out / url[1:]
        if name.endswith(".css"):
            dest.write_text(render((ROOT / name).read_text(), stamp))
        else:
            shutil.copyfile(ROOT / name, dest)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work, chdir(work):
        Path("paper").symlink_to(ROOT.parent / "paper", target_is_directory=True)
        build(ROOT.parent / "site")
