import subprocess,json,time,datetime
from pathlib import Path
queries="""point in time financial data joins
asof join dataframe
order execution simulator python equities
market replay matching engine
market microstructure simulator limit order
order execution latency simulator
backtesting commission slippage stocks
dataset validation pandas schema
time series anomaly missing data
financial market data ingestion python
corporate actions adjusted stock prices
financial data lineage versioning
event sourcing python
market calendar nasdaq trading holidays
time series cross validation purged
backtest overfitting deflated sharpe
multiple hypothesis testing python
conformal prediction time series
model drift monitoring python
online change point detection python
portfolio turnover optimization python
trading risk position sizing
quantitative research experiment tracking
awesome market microstructure
awesome time series analysis
pandera in:name
polars in:name""".splitlines()
for i,q in enumerate(queries):
 p=Path(f'raw/q{i}.json')
 if p.exists():continue
 a=subprocess.run(['gh','api','-X','GET','search/repositories','-f','q='+q,'-f','per_page=35','-f','sort=stars'],capture_output=True,text=True)
 if a.returncode:print(a.stderr[:150],flush=True);break
 d=json.loads(a.stdout)
 p.write_text(json.dumps(dict(date=datetime.datetime.now().isoformat(),query=q,total=d['total_count'],results=[r['full_name'] for r in d['items']])))
 time.sleep(2.2)
