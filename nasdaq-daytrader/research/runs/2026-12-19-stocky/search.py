import subprocess,json,time,datetime
from pathlib import Path
queries="""quantitative trading performance python
portfolio analytics python
financial risk metrics python
drawdown analysis python
portfolio optimization python
covariance shrinkage finance
asset allocation python
portfolio management backtest
technical analysis python indicators
moving averages trading indicators
technical analysis numpy
financial time series features
stock trading backtesting python
event driven backtesting python
paper trading simulator
market replay order book
transaction cost analysis trading
order book simulator
market impact trading
slippage backtesting
stock market calendars python
trading data validation python
lookahead bias backtesting
walk forward validation trading
awesome quant
awesome algorithmic trading
financial charts javascript
columnar database analytics duckdb
data quality validation python
echarts visualization
backtesting.py in:name
abides in:name
HFT-Orderbook in:name
qstrader in:name""".splitlines()
for i,q in enumerate(queries):
 p=Path(f'raw/q{i}.json')
 if p.exists():continue
 a=subprocess.run(['gh','api','-X','GET','search/repositories','-f','q='+q,'-f','per_page=35','-f','sort=stars'],capture_output=True,text=True)
 if a.returncode:print(a.stderr[:150],flush=True);break
 d=json.loads(a.stdout)
 p.write_text(json.dumps(dict(date=datetime.datetime.now().isoformat(),query=q,total=d['total_count'],results=[r['full_name'] for r in d['items']])))
 time.sleep(2.2)
