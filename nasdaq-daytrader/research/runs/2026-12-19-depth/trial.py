"""Blind input contract: fabricated OHLC only. Never opens a network connection."""
import csv,json,sys,math,time,statistics,importlib.metadata as meta
from datetime import date,datetime,time as clock,timedelta,timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from decimal import Decimal as D
from types import SimpleNamespace
tool=sys.argv[1]
t0=time.monotonic()
rows=list(csv.DictReader(open('fixture.csv')))
funds=list(dict.fromkeys(r['portfolio'] for r in rows))
closed=set('20240101 20240115 20240219 20240329 20240527 20240619 20240704 20240902 20241128 20241225 20250101 20250109 20250120 20250217 20250418 20250526 20250619 20250704 20250901 20251127 20251225'.split())
short=set('20240703 20241129 20241224 20250703 20251128 20251224'.split())
def session(d):
 code=d.strftime('%Y%m%d')
 if d.weekday()>4 or code in closed:return None
 return [datetime.combine(d,clock(h,m),ZoneInfo('America/New_York')).astimezone(timezone.utc).strftime('%H:%M') for h,m in [(9,30),(13 if code in short else 16,0)]]
def sample(r):
 i=funds.index(r['portfolio']);m=int(r['month'])-1
 day=date(2024+m//12,1+m%12,10)
 while not session(day):day+=timedelta(days=1)
 start=datetime.combine(day,clock(9,30))
 a=10000+1000*i+m*37
 p=[(a+(k-7)*int(r['gross_bp'])//30+((k*13+m)%7)-3)/100 for k in range(21)]
 return start,p
out=[]
def record(label,actual,expected,scope='core'):
 def match(a,b):
  if isinstance(b,list):return isinstance(a,list) and len(a)==len(b) and all(match(x,y) for x,y in zip(a,b))
  if isinstance(b,float):return isinstance(a,(int,float)) and math.isclose(a,b,rel_tol=0,abs_tol=1e-8)
  return a==b
 out.append([label,actual,expected,match(actual,expected),scope])
def stats(returns):
 n=len(returns);s=statistics.stdev(returns)
 return dict(n=n,mean=statistics.mean(returns),t=statistics.mean(returns)*math.sqrt(n)/s if s else None)
metrics={}
if tool in ('exchange-calendars','pandas-market-calendars'):
 if tool=='exchange-calendars':
  import exchange_calendars as xc
  cal=xc.get_calendar('NASDAQ' if '--nasdaq' in sys.argv else 'XNYS')
  sched=cal.schedule.loc['2024':'2025'][['open','close']]
 else:
  import pandas_market_calendars as mc
  sched=mc.get_calendar('NASDAQ' if '--nasdaq' in sys.argv else 'NYSE').schedule(start_date='2024-01-01',end_date='2025-12-31')[['market_open','market_close']]
 observed={idx.date():[t.strftime('%H:%M') for t in vals] for idx,vals in sched.iterrows()}
 d=date(2024,1,1)
 while d.year<=2025:
  record(str(d),observed.get(d),session(d));d+=timedelta(days=1)
 for r in rows:
  t,p=sample(r);record(r['portfolio']+' '+str(t.date()),observed.get(t.date()),session(t.date()),'fixture')
elif tool=='polars':
 import polars as pl
 events=[];checks=[]
 for i,r in enumerate(rows):
  n=r['portfolio'];base=int(r['month'])*100
  for k in [3,10,15]:events.append(dict(n=n,known=base+k,value=i*100+k))
  for k in [0,3,7,10,12,20]:checks.append(dict(n=n,t=base+k))
 def join(ev):
  x=pl.DataFrame(checks).sort('t')
  y=pl.DataFrame(ev).sort('known')
  return x.join_asof(y,left_on='t',right_on='known',by='n',strategy='backward',tolerance=10,check_sortedness=False).to_dicts()
 for v in join(events[::-1]):
  valid=[e for e in events if e['n']==v['n'] and 0<=v['t']-e['known']<=10]
  record(v['n']+' '+str(v['t']),v['value'],max(valid,key=lambda e:e['known'])['value'] if valid else None)
 for cut in [110,510,1210,2010]:
  revised=[dict(e,value=-999) if e['known']>cut else e for e in events]
  record('prefix '+str(cut),[v['value'] for v in join(revised) if v['t']<=cut],[v['value'] for v in join(events) if v['t']<=cut],'stress')
 for ev in (events+[dict(events[0],value=-1)],[dict(events[0],value=-1)]+events):
  record('ties require explicit rejection',next(v['value'] for v in join(ev) if v['n']==funds[0] and v['t']==103),None,'guard')
elif tool=='pandera':
 import pandas as pd,pandera.pandas as pa
 schema=pa.DataFrameSchema({'fund':pa.Column(str,pa.Check.isin(funds)),'month':pa.Column(int,pa.Check.in_range(1,24)),'price':pa.Column(float,[pa.Check.gt(0),pa.Check(lambda s:s.map(math.isfinite))]),'known':pa.Column(int),'decision':pa.Column(int)},unique=['fund','month'],strict=True,checks=[pa.Check(lambda x:x.known<=x.decision),pa.Check(lambda x:len(x)==len(rows))])
 frame=pd.DataFrame([[r['portfolio'],int(r['month']),sample(r)[1][7],5,7] for r in rows],columns=list(schema.columns))
 def validate(f):
  try:schema.validate(f);return True
  except (pa.errors.SchemaError,pa.errors.SchemaErrors):return False
  except ValueError as exc:return type(exc).__name__
 record('complete',validate(frame),True)
 for i in range(len(rows)):
  for c,v in [('fund','?'),('month',25),('price',0.),('price',float('nan')),('price',float('inf')),('known',8)]:
   x=frame.copy();x.at[i,c]=v;record(str(i)+' '+c+' '+str(v),validate(x),False)
 record('missing',validate(frame.iloc[1:]),False)
 record("duplicate",validate(pd.concat([frame.iloc[1:],frame.iloc[1:2]])),False,"guard")
 record("duplicate reset index",validate(pd.concat([frame.iloc[1:],frame.iloc[1:2]],ignore_index=True)),False,"stress")
 record('extra',validate(frame.assign(leak=1)),False)
elif tool in ['backtesting','backtrader']:
 import pandas as pd
 if tool=='backtesting':
  from backtesting import Backtest,Strategy
  class Algo(Strategy):
   def init(self):pass
   def next(self):
    t=self.data.index[-1].strftime('%H:%M')
    if t=='09:36':self.buy(size=10)
    if t=='09:46':self.position.close()
  def run(df,fee):
   s=Backtest(df,Algo,cash=100000,commission=fee,trade_on_close=False).run()
   return [[x.EntryTime.isoformat(),x.ExitTime.isoformat(),float(x.EntryPrice),float(x.ExitPrice),float(x.PnL)] for x in s['_trades'].itertuples()]
 else:
  import backtrader as bt
  class Algo(bt.Strategy):
   def __init__(self):self.pairs=[]
   def next(self):
    t=self.data.datetime.datetime().strftime('%H:%M')
    if t=='09:36':self.buy(size=10)
    if t=='09:46':self.close()
   def notify_order(self,o):
    if o.status==o.Completed:
     x=bt.num2date(o.executed.dt).isoformat();p=o.executed.price
     if o.isbuy():self.entry=(x,p,o.executed.comm)
     else:
      a,b,c=self.entry;self.pairs.append([a,x,b,p,(p-b)*10-c-o.executed.comm])
  def run(df,fee):
   b=bt.Cerebro(stdstats=False);b.adddata(bt.feeds.PandasData(dataname=df,timeframe=bt.TimeFrame.Minutes));b.addstrategy(Algo);b.broker.setcash(100000);b.broker.setcommission(commission=fee)
   return b.run()[0].pairs
 def tape(f):
  frames=[]
  for r in rows:
   if r['portfolio']!=f:continue
   st,p=sample(r)
   frames.append(pd.DataFrame(dict(Open=p,High=[x+.02 for x in p],Low=[x-.02 for x in p],Close=[x+.01 for x in p],Volume=1000),index=pd.date_range(st,periods=len(p),freq='min')))
  return pd.concat(frames)
 for bp in (0,3,6):
  returns=[]
  for f in funds:
   df=tape(f);got=run(df,bp/10000)
   expected=[]
   for r in rows:
    if r['portfolio']!=f:continue
    st,p=sample(r);a,b=D(str(p[7])),D(str(p[17]))
    expected.append([(st+timedelta(minutes=k)).isoformat() for k in (7,17)]+[float(a),float(b),float(10*(b-a-(a+b)*bp/10000))])
   record(f+' '+str(bp),got,expected)
   returns.extend([g[-1]/100000 for g in got])
  metrics[str(bp)]=stats(returns)
 for k in (7,12,17):
  df=tape(funds[0]).iloc[:21];record('missing '+str(k),run(df.drop(df.index[k]),.0003),[],'guard')
elif tool=='STOCKY':
 from daytrader import execution as ex,pulse
 returns=[[],[],[]]
 for idx,r in enumerate(rows):
  st,p=sample(r)
  def settle(tape):return ex.settle(str(st.date()),{'TEST':tape},{'t':2,'revision':ex.REVISION},'TEST')
  tape={i:SimpleNamespace(open=v) for i,v in enumerate(p)}
  x=settle(tape);q=int(pulse.CASH*pulse.WEIGHT/p[7])
  def cost(v,s):
   fill=v*(1+s*.0003);c=min(max(.35,.0035*q),q*fill*.01)
   return q*(.0003*v+.003203+(.0000206*fill if s<0 else 0))+c*1.000735
  fees=cost(p[7],1)+cost(p[17],-1)
  record('ledger '+str(idx),x['r'],[(q*(p[17]-p[7])-k*fees)/pulse.CASH for k in range(3)])
  for k in range(3):returns[k].append(x['r'][k])
  for k in [7,12,17]:record('missing '+str(k),settle({j:v for j,v in tape.items() if j!=k}) is None,True,'stress')
  if idx==0:
   for k in [7,17]:
    for v in [0.,-1.,float('nan'),float('inf'),None,True]:
     try:res='rejected' if settle({**tape,k:SimpleNamespace(open=v)}) is None else 'accepted'
     except Exception as e:res=type(e).__name__
     record('invalid '+str(k)+' '+str(v),res,'rejected','guard')
 metrics={str(k):stats(v) for k,v in enumerate(returns)}
else:raise ValueError(tool)
payload=dict(tool=tool,version=meta.version(tool) if tool!='STOCKY' else '99ca0aa',seconds=time.monotonic()-t0,checks=out,metrics=metrics)
Path(('nasdaq-' if '--nasdaq' in sys.argv else '')+tool+'.json').write_text(json.dumps(payload,ensure_ascii=False,allow_nan=False))
print(tool,len(out),[(a[0],str(a[1])[:64]) for a in out if not a[3]][:5])
