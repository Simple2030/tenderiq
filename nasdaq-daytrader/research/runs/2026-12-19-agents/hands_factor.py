"""Stage 4, test 2. Cross-sectional factor scoring (needed once the universe widens beyond 10 names).
alphalens-reloaded daily rank IC against an independent scipy computation, on the fabricated panel.
Run: <venv>/bin/python hands_factor.py -> factor.json"""
import json, warnings
import numpy as np, pandas as pd
from scipy.stats import spearmanr
warnings.filterwarnings("ignore")
p = pd.read_csv("panel.csv", encoding="utf-8-sig")
days = pd.bdate_range("2030-01-01", periods=p["day"].max() + 2, tz="UTC")       # fictional calendar
p["date"] = p["day"].map(lambda d: days[d - 1])
ret = p.pivot(index="date", columns="ticker", values="fwd_ret")
prices = (1 + ret.shift(1).fillna(0)).cumprod()                                  # price at t; fwd_ret(t) = p(t+1)/p(t)-1
prices.loc[days[len(ret)]] = prices.iloc[-1] * (1 + ret.iloc[-1])
factor = p.set_index(["date", "ticker"])["factor"]
import alphalens as al
data = al.utils.get_clean_factor_and_forward_returns(factor, prices, periods=(1,), quantiles=5, max_loss=0.05)
ic = al.performance.factor_information_coefficient(data)["1D"]
own = p.groupby("date").apply(lambda g: spearmanr(g["factor"], g["fwd_ret"])[0])
both = pd.concat([ic, own], axis=1, keys=["tool", "own"]).dropna()
q = al.performance.mean_return_by_quantile(data)[0]["1D"]
own_q = p.assign(q=p.groupby("date")["factor"].transform(lambda s: pd.qcut(s, 5, labels=False) + 1))
own_spread = own_q[own_q.q == 5].groupby("date")["fwd_ret"].mean().mean() - own_q[own_q.q == 1].groupby("date")["fwd_ret"].mean().mean()
out = {"days": int(len(both)), "tool_mean_ic": round(float(both.tool.mean()), 6), "own_mean_ic": round(float(both.own.mean()), 6),
       "max_abs_diff_daily_ic": float((both.tool - both.own).abs().max()),
       "ic_t": round(float(both.own.mean() / both.own.std() * np.sqrt(len(both))), 2),
       "tool_top_minus_bottom_demeaned": round(float(q.loc[5] - q.loc[1]), 6), "own_top_minus_bottom": round(float(own_spread), 6),
       "planted_ic_note": "factor loads 0.0005 on a 0.015 daily noise: true IC about 0.033"}
json.dump(out, open("factor.json", "w"), ensure_ascii=False, indent=1); print(out)
