"""Prospective paper-only screens. Assumes independent, sign-symmetric blocks under H0."""
from math import comb, isfinite
from statistics import fmean


def screen(rows, controls, family, horizon, look=1):
    """A single final look, or summable alpha spending across rolling windows."""
    result = dict(status="waiting", days=min(len(rows),horizon), horizon=horizon, family=family, look=look)
    if len(rows) < horizon:
        return result
    if len(controls) != len(rows) or family < 1 or look < 1:
        return result | {"status": "invalid"}
    rows, controls = rows[:horizon], controls[:horizon]
    for r in rows + controls:
        if (not r or len(r) != 3 or not all(type(x) in (float,int) and isfinite(x) for x in r)
                or not r[0] >= r[1] >= r[2]):
            return result | {"status": "incomplete"}
    diff = [r[1]-b[1] for r,b in zip(rows,controls)]
    # Non-overlapping blocks, no dropped final day. Ties do not count as wins.
    blocks = [sum(diff[i:i+3]) for i in range(0,horizon,3)]
    n = len(blocks)
    wins = sum(x>0 for x in blocks)
    p = sum(comb(n,i) for i in range(wins,n+1)) / 2**n
    adjusted = min(1., p * family * look * (look+1))
    stress = fmean(r[2]-b[2] for r,b in zip(rows,controls))
    passed = (adjusted <= .05 and fmean(diff)>0 and stress>0
              and fmean(r[2] for r in rows)>0)
    return result | dict(status="review" if passed else "unconfirmed", blocks=n,
                         wins=wins, p=p, adjusted=adjusted, excess_bp=fmean(diff)*10000,
                         stress_bp=stress*10000)


def compare_book(logs, family, look):
    rows, controls = [], []
    for log in logs:
        fills=[r for r in log if r["status"]=="done"]
        if not fills or any(not r.get("benchmark") for r in fills):
            return {"status":"missing_benchmark"}
        for values, key in ((rows,False),(controls,True)):
            values.append([sum((r["benchmark"] if key else r)["r"][k] for r in fills)
                           for k in range(3)])
    return screen(rows,controls,family,63,look)


def matched(plans, results, keys, family, gaps):
    # Same fraction invested in QQQ as the equal-weight set of funded shadow books.
    days = sorted(results)[:252]
    rows, controls = [], []
    for d in days:
        calls=plans[d].get("calls",{})
        trades = [k for k in keys if calls.get(k,{}).get("action","CASH")!="CASH"]
        values=[results[d]["experts"][k]["r"] for k in keys]
        if None in values or not results[d]["market"]:
            return {"status":"incomplete"}
        rows.append([fmean(col) for col in zip(*values)])
        controls.append([x*len(trades)/len(keys) for x in results[d]["market"]])
    if days and any(g<=days[-1] for g in gaps):
        return {"status":"incomplete"}
    return screen(rows,controls,family,252)
