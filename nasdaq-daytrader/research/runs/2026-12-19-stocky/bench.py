"""Run from report dir with the pinned environment. No market data or network."""
from decimal import Decimal as D
import json,csv,math,importlib.metadata as md
from pathlib import Path
import numpy as np,pandas as pd
import quantstats as qs,ffn,empyrical,talib
from pypfopt import risk_models
from skfolio.moments import EmpiricalCovariance
names='אלון ברוש גפן דקל'.split()
months=24
cost=2*3
rows=[]
series=[]
for i,n in enumerate(names):
 p=D(100000)
 seq=[]
 for j in range(1,months+1):
  gross=((j*j*(i+3)*17+89*j+127*i)%1101)-500
  r=D(gross-cost)/10000
  p*=1+r
  rows.append([n,j,gross,cost,r,p])
  seq.append(r)
 series.append(seq)
with open('fixture.csv','w') as f:
 w=csv.writer(f,lineterminator=chr(10));w.writerow(['portfolio','month','gross_bp','round_trip_bp','net','equity_ils']);w.writerows(rows)
data=pd.DataFrame(np.array(series,float).T,columns=names,index=pd.date_range('2024-01-31',periods=months,freq='ME'))
results={}
def check(package,label,actual,reference):
 actual=np.array(actual,float)
 expected=np.array(reference,float)
 assert actual.shape==expected.shape
 diff=np.abs(actual-expected)
 assert np.isfinite(diff).all()
 results[package]=dict(version=md.version(package),label=label,count=diff.size,maximum=float(diff.max()),passed=bool((diff<1e-10).all()),actual=actual.tolist(),expected=expected.tolist())
def wealth(s):
 p=D(1); values=[]
 for r in s:
  p*=1+r
  values.append(p)
 return values
prices=(1+data).cumprod()*100000
curves=list(map(wealth,series))
check('quantstats','ירידה משיא כולל הון פתיחה',[qs.stats.to_drawdown_series(data[c]) for c in names],[[x/max([D(1)]+s[:i+1])-1 for i,x in enumerate(s)] for s in curves])
check('ffn','תשואה כוללת',[[ffn.calc_total_return(pd.Series([100000.]+prices[c].tolist()))] for c in names],[[s[-1]-1] for s in curves])
check('empyrical-reloaded','תשואה מצטברת',[empyrical.cum_returns(data[c]) for c in names],[[x-1 for x in s] for s in curves])
def cov(x,y):
 return sum((a-sum(x)/len(x))*(b-sum(y)/len(y)) for a,b in zip(x,y))/(len(x)-1)
matrix=[[cov(x,y) for y in series] for x in series]
check('PyPortfolioOpt','שונות משותפת חודשית',risk_models.sample_cov(data,returns_data=True,frequency=1),matrix)
window=3
moving=[talib.SMA(prices[c].to_numpy(),timeperiod=window) for c in names]
assert np.isnan(np.array(moving)[:,:window-1]).all()
check('TA-Lib','ממוצע נע בשקלים מהחודש השלישי',np.array(moving)[:,window-1:],[[sum(s[k:k+window])*100000/window for k in range(months-window+1)] for s in curves])
check('skfolio','שונות משותפת חודשית',EmpiricalCovariance().fit(data).covariance_,matrix)
Path('results.json').write_text(json.dumps(results,ensure_ascii=False,allow_nan=False))
print([(n,d['count'],d['maximum'],d['passed']) for n,d in results.items()])
