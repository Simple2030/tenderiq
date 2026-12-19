from month import *
from daytrader import friction
streams={s:data._load(Path('raw')/(s+'.gz'),s) for s in radar.ALL}
days=radar.pack(streams,5,datetime.fromisoformat(END+'T17:00:00').replace(tzinfo=ET))
d=friction.report(days,START)
d.pop('history')
print(len(d['dates']))
for k,x in d["books"].items():
 for variant in ('raw','filtered'):
  y=x[variant];print(k,variant,y['trades'],[round(100*z,4) for z in y['totals']], [round(z,2) for z in y['components']],y['t'],x['gaps'])
Path("costs.json").write_text(json.dumps(d,indent=1))
