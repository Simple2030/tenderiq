from pathlib import Path
import datetime as dt,json,subprocess,re,base64,concurrent.futures
end=dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
since=end-dt.timedelta(days=90)
def gh(*args):
 return json.loads(subprocess.check_output(['gh','api',*args],stderr=subprocess.PIPE))
def read(n):
 try:
  owner,repo=n.split('/')
  query='''query{repository(owner:"OWNER",name:"NAME"){nameWithOwner url createdAt pushedAt isArchived stargazerCount forkCount owner{__typename} issues(states:OPEN){totalCount} licenseInfo{spdxId} defaultBranchRef{target{... on Commit{oid committedDate history(first:100,since:"START",until:"END"){totalCount nodes{author{user{login} name}}}}}}}}'''.replace('OWNER',owner).replace('NAME',repo).replace('START',since.isoformat()).replace('END',end.isoformat())
  d=gh('graphql','-f','query='+query)['data']['repository']
  t=d['defaultBranchRef']['target']
  h=t.pop('history')
  d.update(checked=end.isoformat(),days=(end-dt.datetime.fromisoformat(d['createdAt'])).days,idle=(end-dt.datetime.fromisoformat(t['committedDate'])).days,commits=h['totalCount'],authors=len({(a.get('user') or {}).get('login',a['name']) for item in h['nodes'] if (a:=item['author'])}))
  for s in ['readme','license']:
   try:
    o=gh('repos/'+n+'/'+s+'?ref='+t['oid'])
    v=base64.b64decode(o['content']).decode(errors='replace')
    Path('raw/'+repo+'.'+s).write_text(v)
    d[s]=o['html_url']
    if s=='readme':
     d['remote']=bool(re.search(r'(?:curl|wget).*?\|.*?sh\b|(?:bash|sh)\s+<\(curl|iex .*?irm',v,re.I))
     d['api']=bool(re.search(r'\bAPI\b|\bimport\b|::include|#include',v))
   except Exception:pass
  Path('raw/'+repo+'.json').write_text(json.dumps(d))
  print(n,d['licenseInfo'],d['commits'],flush=True)
 except Exception as e:print(n,getattr(e,'output',str(e))[:170],flush=True)
names=Path('report/repos.txt').read_text().split()
assert not set(map(str.lower,names))&set(map(str.lower,Path('report/prior.txt').read_text().split()))
with concurrent.futures.ThreadPoolExecutor(4) as pool:list(pool.map(read,[n for n in names if not Path('raw/'+n.split('/')[1]+'.json').exists()]))
