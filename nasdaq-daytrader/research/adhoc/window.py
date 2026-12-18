import json, math, sys
from datetime import date
sys.path.insert(0, ".")
from daytrader.config import UNIVERSE, CostConfig
from daytrader.lab import FAMILIES, daily_returns, features, load_daily, regime_maps
from daytrader.lab_intraday import load_hourly, sim_hourly

START, END = date(2026, 10, 19), date(2026, 12, 17)
R = json.load(open("paper/registry.json"))["families"]
trend, vix = regime_maps()
daily = {s: load_daily(s) for s in UNIVERSE}
feats = {s: features(daily[s], trend, vix) for s in UNIVERSE}
days = [f.d for f in feats["QQQ"] if START <= f.d <= END]
hourly = {s: load_hourly(s) for s in UNIVERSE}
costs = CostConfig()
out = {}
for fam, info in R.items():
    p = info["folds"][-1]["params"]                       # chosen BEFORE this period (out-of-sample)
    tr = sim_hourly(hourly, fam, p, costs) if info.get("data") == "hourly" else FAMILIES[fam][0](feats, p, costs)
    tr = [t for t in tr if START <= t.d <= END]
    r = daily_returns(tr, days)
    out[fam] = {"verdict": info["verdict"], "rets": r, "trades": sum(1 for t in tr if t.weight)}
W = {"LIVE": 1.0, "PROBATION": 0.25}
ws = {k: W[v["verdict"]] for k, v in out.items() if v["verdict"] in W}
g = max(1.0, sum(ws.values()))
port = [sum(ws[k] * out[k]["rets"][i] for k in ws) / g for i in range(len(days))]
def grow(rs):
    e = 1.0; c = []
    for r in rs: e *= 1 + r; c.append(e)
    return c
res = {"start": str(days[0]), "end": str(days[-1]), "days": len(days), "weights": {k: round(v/g,3) for k,v in ws.items()},
       "machine": grow(port)}
for k, v in out.items():
    res[k] = {"verdict": v["verdict"], "trades": v["trades"], "curve": grow(v["rets"])}
bh = {}
for s in UNIVERSE:
    xs = {b.d: b for b in daily[s]}
    prev = [b for b in daily[s] if b.d < days[0]][-1]
    bh[s] = [xs[d].c / prev.c for d in days]
res["bh"] = bh
res["days_list"] = [str(d) for d in days]
json.dump(res, open("research/adhoc/window.json", "w"))
print("period", days[0], "->", days[-1], len(days), "sessions; weights", res["weights"])
print(f"MACHINE: {(res['machine'][-1]-1)*100:+.2f}%  -> ${100000*res['machine'][-1]:,.0f}")
for k in out: print(f"  {k:10} {out[k]['verdict']:10} {(res[k]['curve'][-1]-1)*100:+7.2f}%  trades {out[k]['trades']}")
for s in UNIVERSE: print(f"  B&H {s:5} {(bh[s][-1]-1)*100:+7.2f}%")
