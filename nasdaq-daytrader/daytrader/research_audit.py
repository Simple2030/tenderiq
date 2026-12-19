"""Read-only model diagnostics for closed replay, never a promotion input."""
import json
import sqlite3
import sys
from collections import defaultdict
from math import isfinite
from statistics import stdev


def panel(db):
    days = sorted(r[0] for r in db.execute("SELECT day FROM sessions ORDER BY day DESC LIMIT 20"))
    data = defaultdict(dict)
    if len(days) < 20:
        return {}
    for day, skill, record in db.execute(
        "SELECT day,skill,record FROM scores WHERE day>=? ORDER BY day,skill", (days[0],)
    ):
        r = json.loads(record)
        if not r.get("gaps") and isfinite(r["r"][1]):
            data[skill][day] = r["r"][1]
    return {k: list(col.values()) for k,col in data.items()
            if list(col)==days and stdev(col.values())>1e-12}


def price_panel(days):
    """Underlying open-to-close changes for instrument dependence only."""
    from . import entry, integrity
    stamps = sorted(days)[-20:]
    if len(stamps) < 20:
        return {}
    common = set.intersection(*(set(days[d]) for d in stamps))
    output = {}
    for symbol in sorted(common):
        values = []
        for d in stamps:
            tape = days[d][symbol]
            stop = 205 if d in entry.SHORT else 385
            if integrity.interval(tape, 5, stop, 5):
                break
            values.append(tape[stop].open / tape[5].open - 1)
        if len(values)==len(stamps) and stdev(values)>1e-12:
            output[symbol] = values
    return output


def diagnose(data):
    import numpy as np
    import pandas as pd
    import talib
    import quantstats
    import empyrical
    from skfolio.moments import EmpiricalCovariance

    if len(data)<2:
        return {"status":"insufficient_complete_series","series":len(data)}
    frame=pd.DataFrame(data, index=pd.date_range("2000-01-01",periods=len(next(iter(data.values())))))
    matrix=EmpiricalCovariance(nearest=False).fit(frame).covariance_
    np.testing.assert_allclose(matrix,frame.cov().to_numpy(),atol=1e-12)
    sd=np.sqrt(np.diag(matrix))
    corr=matrix/np.outer(sd,sd)
    a,b=max(((i,j) for i in range(len(sd)) for j in range(i)),key=lambda ij:abs(corr[ij]))
    for k in frame:
        r=frame[k]
        wealth=(1+r).cumprod()
        np.testing.assert_allclose(empyrical.cum_returns(r),wealth-1,atol=1e-10)
        np.testing.assert_allclose(quantstats.stats.to_drawdown_series(r),
                                   wealth/wealth.cummax().clip(lower=1)-1,atol=1e-10)
        np.testing.assert_allclose(talib.SMA(wealth.to_numpy(),timeperiod=5),
                                   wealth.rolling(5).mean(),atol=1e-10,equal_nan=True)
    return {"status":"cross_checked","series":len(data),"sessions":len(frame),
            "max_abs_pair":[frame.columns[a],frame.columns[b]],"correlation":float(corr[a,b]),
            "overlap_warning":bool(abs(corr[a,b])>=.9),"sample":"replay_only"}


if __name__=="__main__":
    with sqlite3.connect("file:"+sys.argv[1]+"?mode=ro",uri=True) as db:
        report={"strategy_replay":diagnose(panel(db))}
        if len(sys.argv)>2:
            with open(sys.argv[2]) as f:
                report["instrument_changes"]=diagnose(json.load(f))
        print(json.dumps(report,allow_nan=False))
