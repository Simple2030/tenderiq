import datetime as dt,subprocess,json,concurrent.futures
from pathlib import Path
def count(d):
 if d['commits']<=100:return
 t=d['defaultBranchRef']['target']
 end=dt.datetime.fromisoformat(d['checked']); start=end-dt.timedelta(days=90)
 u='repos/'+d['nameWithOwner']+'/commits?sha='+t['oid']+'&per_page=100&since='+start.strftime('%Y-%m-%dT%H:%M:%SZ')+'&until='+end.strftime('%Y-%m-%dT%H:%M:%SZ')
 authors=set()
 total=0
 for i in range(1,201):
  batch=json.loads(subprocess.check_output(['gh','api',u+'&page='+str(i),'--jq','map([(.author.login // .commit.author.name),.commit.committer.date])']))
  for a,date in batch:
   if start<=dt.datetime.fromisoformat(date)<=end:
    authors.add(a);total+=1
  if len(batch)<100:break
 else:raise ValueError('too many pages')
 print(d['nameWithOwner'],d['commits'],total,len(authors),flush=True)
 d.update(graphCount=d['commits'],commits=total,authors=len(authors),full=True)
 Path('raw/'+d['nameWithOwner'].split('/')[1]+'.json').write_text(json.dumps(d))
with concurrent.futures.ThreadPoolExecutor(3) as pool:list(pool.map(count,json.load(open('report/health.json'))))
