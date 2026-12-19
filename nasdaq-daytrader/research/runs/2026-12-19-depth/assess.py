from pathlib import Path
import json
def read(n):return json.loads(Path(n+'.json').read_text())
def save(n,d):Path(n+'.json').write_text(json.dumps(d,ensure_ascii=False,indent=1))
if __name__=='__main__':
 inst=read('install')
 prev=read('../../report/health')
 tools=dict(zip(inst,['backtesting.py','backtrader','exchange_calendars','pandas_market_calendars','polars','pandera']))
 allrepos=[read('../raw/'+r.split('/')[-1]) for r in Path('repos.txt').read_text().split()]
 assert all(a['nameWithOwner'].split('/')[-1]==r.split('/')[-1] for a,r in zip(allrepos,Path('repos.txt').read_text().split()))
 allrepos.extend([h for h in prev if h['nameWithOwner'].split('/')[-1] in tools.values()])
 save('health',allrepos)
 save('searches',[read('../raw/q'+str(i)) for i in range(27)])
 result={}
 for k,r in tools.items():
  d=read(k); checks=d['checks']
  core=all(c[3] for c in checks if c[4]!='guard')
  scores=[inst[k]['ok'] and inst[k]['seconds']<1800,True,core,None,None,True,None,all(c[3] for c in checks),True]
  result[k]=dict(repo=r,version=d['version'],checks=len(checks),failed=sum(not c[3] for c in checks),votes=scores,score=round(10*scores.count(True)/(9-scores.count(None)),2))
 save('before',result)
 print(result)
