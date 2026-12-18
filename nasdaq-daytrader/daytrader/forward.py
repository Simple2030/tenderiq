"""The daily machine.  Run once per trading day after the US close (GitHub Actions does this):

1. Research  - re-run the lab weekly; every strategy family gets LIVE / PROBATION / RETIRED.
2. Data      - archive today's real 5-minute bars, so intraday research grows every day.
3. Trade     - the paper PORTFOLIO trades only LIVE (full weight) and PROBATION (quarter weight)
               strategies.  Every candidate, including the intraday ones, also trades in its own
               SHADOW book, so evidence keeps accumulating without risking the portfolio.
4. Report    - paper/index.html: portfolio vs. QQQ, today's actions, verdicts, shadow books.

Use the saved registry for replay. Weekly selections take effect on later sessions only.
"""
from __future__ import annotations

import csv
import gzip
import json
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path

from . import breadth, noise, centres, desk, learning, director
from .config import UNIVERSE, Config, CostConfig
from .data import fetch_yahoo
from .engine import Engine
from .lab import HOLD, FAMILIES, daily_returns, features, load_daily, regime_maps, run_lab
from .models import Bar
from .strategies import IntradayMomentum, ORB, VWAPReversion

PAPER = Path("paper")
REG, LEDGER, BARS = PAPER / "registry.json", PAPER / "ledger.json", PAPER / "bars"
STATUS_WEIGHT = {"LIVE": 1.0, "PROBATION": 0.25}
INTRADAY = {"ORB": ORB, "IMOM": IntradayMomentum, "VWAPREV": VWAPReversion}
CAPITAL = 100_000.0


# ------------------------------------------------------------------ research registry
def refresh_registry(force: bool = False, log=print) -> dict:
    if REG.exists() and not force:
        reg = json.loads(REG.read_text())
        if date.fromisoformat(reg["updated"]) > date.today() - timedelta(days=7):
            return reg
    log("running research lab (weekly) ...")
    old = json.loads(REG.read_text()) if REG.exists() else {}
    previous = old.get("families", {}).get("OVERNIGHT")
    if old.get("updated") == date.today().isoformat():
        previous = old.get("previous_overnight")
    res = run_lab(log=log)
    reg = {"updated": date.today().isoformat(), "families": res,
           "previous_overnight": previous}
    PAPER.mkdir(parents=True, exist_ok=True)
    REG.write_text(json.dumps(reg, indent=1, default=str, ensure_ascii=False))
    return reg


# ------------------------------------------------------------------ 5-minute archive
def _bars_path(sym: str) -> Path:
    return BARS / f"{sym}_5m.csv.gz"


def archive_5m(symbols: list[str], log=print) -> dict[date, list[list[Bar]]]:
    BARS.mkdir(parents=True, exist_ok=True)
    per_day: dict[date, dict[datetime, list[Bar]]] = defaultdict(lambda: defaultdict(list))
    for s in symbols:
        rows: dict[str, list] = {}
        p = _bars_path(s)
        if p.exists():
            with gzip.open(p, "rt") as f:
                for r in csv.reader(f):
                    rows[r[0]] = r
        try:
            for b in fetch_yahoo(s, "5m", "60d"):
                if b.ts.second == 0:                      # skip the live partial bar
                    rows[b.ts.isoformat()] = [b.ts.isoformat(), b.open, b.high, b.low, b.close, b.volume]
        except Exception as e:                            # keep going with what is archived
            log(f"  5m fetch failed for {s}: {e}")
        with gzip.open(p, "wt", newline="") as f:
            w = csv.writer(f)
            for k in sorted(rows):
                w.writerow(rows[k])
        for r in rows.values():
            ts = datetime.fromisoformat(r[0])
            per_day[ts.date()][ts].append(Bar(s, ts, *map(float, r[1:])))
    out = {}
    for d, by_ts in per_day.items():
        out[d] = [by_ts[t] for t in sorted(by_ts)]
    return out


# ------------------------------------------------------------------ ledger
def _load_ledger() -> dict:
    if LEDGER.exists():
        return json.loads(LEDGER.read_text())
    return {"start": None, "last_date": None, "portfolio": {"equity": CAPITAL, "history": []},
            "shadow": {}, "trades": []}


def _book(ledger: dict, name: str) -> dict:
    return ledger["shadow"].setdefault(name, {"equity": CAPITAL, "history": [], "trades": 0})


def _run_intraday(name: str, equity: float, day_batches, warm_days) -> tuple[float, list]:
    cfg = Config()
    cfg.risk.starting_equity = equity
    cfg.strategy.learning = False
    cfg.strategy.enabled = (name,)
    eng = Engine(cfg, strategies=[INTRADAY[name]()])
    for day in warm_days:
        for batch in day:
            for b in batch:
                eng.warmup(b)
    eng.run(day_batches)
    return eng.broker.equity() / equity - 1, eng.broker.trades


def run_daily(force_lab: bool = False, log=print, *, collect=centres.collect) -> dict:
    # Never apply a registry trained through D to D itself, including catch-up runs.
    reg = json.loads(REG.read_text()) if REG.exists() else {"families": {}, "updated": str(date.today())}
    ledger = _load_ledger()
    collect(ledger,log=log)
    learning.initialize(ledger)
    director.initialize(ledger)
    for key in ledger.get("centres", {}):
        book = _book(ledger,key)
        book.update(trials=1,version=1,verdict="SHADOW")
        book.setdefault("scenarios",[])
        book.setdefault("fills",[])
    fams = reg["families"]
    trend, vix = regime_maps()
    daily = {s: load_daily(s, refresh=True) for s in UNIVERSE}
    feats = {s: features(daily[s], trend, vix) for s in UNIVERSE}
    costs = CostConfig()
    # A refresh after the prior close cannot replace an already submitted overnight trade.
    overnight = reg.get("previous_overnight")
    previous_nights = []
    if overnight and overnight.get("current_params"):
        previous_nights = FAMILIES["OVERNIGHT"][0](feats,overnight["current_params"],costs)
    sims = {}
    hourly = None
    def hours(symbol):
        from .lab_intraday import load_hourly
        try:
            return load_hourly(symbol,refresh=True)
        except Exception as exc:
            log(f"hourly data unavailable for {symbol}: {exc}")
            return {}
    for fam, info in fams.items():
        if not info.get("current_params"):
            continue
        if info.get("data") == "hourly":
            from .lab_intraday import sim_hourly
            if hourly is None:
                hourly = {s: hours(s) for s in UNIVERSE}
            if not all(hourly.values()):
                continue
            sims[fam] = sim_hourly(hourly, fam, info["current_params"], costs)
        elif fam in FAMILIES and fam not in HOLD and fam not in {"GAPGO", "GAPFADE"}:
            sims[fam] = FAMILIES[fam][0](feats, info["current_params"], costs)
    minute = archive_5m(UNIVERSE, log)

    closes = {b.d:b.c for b in daily["QQQ"]}
    all_days = [b.d for b in feats["QQQ"]]
    if ledger["last_date"] is None:
        new_days = all_days[-1:]                          # forward test starts with the latest session
        ledger["start"] = new_days[0].isoformat()
    else:
        new_days = [d for d in all_days if d > date.fromisoformat(ledger["last_date"])]
    log(f"processing {len(new_days)} new session(s): {[d.isoformat() for d in new_days]}")

    volume = _book(ledger, breadth.NAME)
    volume.update(trials=1, verdict="SHADOW", version=1)
    volume.setdefault("missing_fills",0)
    if not volume.get("observations"):
        # Opening observations for warm-up never affect forward performance.
        rows=volume["observations"]=[]
        for d in sorted(minute):
            if d in closes and (d < new_days[0] if new_days else d <= all_days[-1]):
                row=breadth.decide(d,minute[d],rows)
                row.update(returns=None,warmup=True)
                rows.append(row)
    if new_days:
        for fam in HOLD:
            info = fams.get(fam,{})
            if info.get("current_params"):
                prior = ledger["shadow"].get(fam,{}).get("end_weight",0.)
                sims[fam] = FAMILIES[fam][0](feats,info["current_params"],costs,
                                             start=max(new_days[0],date.fromisoformat(reg["updated"])+timedelta(days=1)),previous=prior)

        if hourly is None:
            hourly = {"QQQ":hours("QQQ")}
    prior_dates = dict(zip(all_days[1:],all_days))
    qqq = {b.d:b for b in daily["QQQ"]}
    indices = {bar.d:i for i,bar in enumerate(daily["QQQ"])}
    for D in new_days:
        i = indices[D]
        prior_bars = daily["QQQ"][max(0,i-61):i]
        director.advance(ledger, prior_bars, qqq[D], minute.get(prior_bars[-1].d, []))
        learning.advance(ledger,prior_bars,qqq[D])
        for key,agent in ledger.get("centres",{}).items():
            if D in prior_dates:
                desk.settle(ledger["shadow"][key],key,agent,prior_dates[D],qqq[D])
        noise.update(_book(ledger,noise.NAME),D,hourly["QQQ"],closes)
        breadth.update(volume,D,minute.get(D,[]),closes[D])
        sleeves, weights, todays = {}, {}, []
        for fam, info in fams.items():
            if fam not in sims or D <= date.fromisoformat(reg["updated"]):
                continue
            source = sims[fam]
            if fam=="OVERNIGHT" and str(prior_dates[D])<=reg["updated"]:
                if not overnight:
                    continue
                info, source = overnight, previous_nights
            tr = [t for t in source if t.d == D]
            r = daily_returns(tr, [D])[0]
            bk = _book(ledger, fam)
            bk["equity"] *= 1 + r
            bk["trades"] += sum(t.orders for t in tr)
            if fam in HOLD and tr:
                bk["end_weight"] = tr[-1].end_weight
            bk["history"].append([D.isoformat(), round(r, 6)])
            w = STATUS_WEIGHT.get(info["verdict"], 0.0)
            if w:
                sleeves[fam], weights[fam] = r, w
                todays += [{"date": D.isoformat(), "sleeve": fam, "symbol": t.symbol,
                            "side": "long" if t.side > 0 else ("sell" if fam in HOLD else "short"), "ret_pct": round(t.ret * 100, 3)}
                           for t in tr if t.orders]
        if D in minute and minute[D][-1][0].ts.time() == time(15,55):                                   # intraday candidates: shadow books only
            prior = [d for d in sorted(minute) if d < D and minute[d][-1][0].ts.time() == time(15,55)][-20:]
            for name in INTRADAY:
                bk = _book(ledger, name)
                r, trades = _run_intraday(name, bk["equity"], minute[D], [minute[d] for d in prior])
                bk["equity"] *= 1 + r
                bk["trades"] += len(trades)
                bk["history"].append([D.isoformat(), round(r, 6)])
        gross = sum(weights.values())
        port_r = sum(weights[f] * sleeves[f] for f in sleeves) / max(1.0, gross)
        pf = ledger["portfolio"]
        pf["equity"] *= 1 + port_r
        pf["history"].append({"date": D.isoformat(), "ret": round(port_r, 6), "equity": round(pf["equity"], 2),
                              "sleeves": {f: round(sleeves[f], 6) for f in sleeves},
                              "weights": {f: round(weights[f] / max(1.0, gross), 3) for f in weights}})
        ledger["trades"] = (ledger["trades"] + todays)[-500:]
        ledger["last_date"] = D.isoformat()
        log(f"  {D}: portfolio {port_r:+.3%} -> ${pf['equity']:,.0f}")

    PAPER.mkdir(parents=True, exist_ok=True)
    try:
        director.accept_proposals(ledger["discovery"])
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        log(f"::warning::Skipped invalid research proposals ({type(exc).__name__})")
    temporary=LEDGER.with_suffix(".tmp")
    temporary.write_text(json.dumps(ledger,indent=1,ensure_ascii=False,allow_nan=False))
    temporary.replace(LEDGER)
    (PAPER / "discovery.md").write_text(director.report(ledger["discovery"]))
    (PAPER / "desk.md").write_text("[מעבדת הגילוי](discovery.md) · [ועדת ההשקעות וניסוי הלמידה](committee.md)\n\n"+desk.report(ledger))
    (PAPER / "committee.md").write_text(learning.report(ledger["learning"]))
    reg = refresh_registry(force_lab, log)
    from .dashboard import write_dashboard
    write_dashboard(reg, ledger, daily["QQQ"], PAPER / "index.html")
    return ledger
