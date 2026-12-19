import json,glob,pathlib
from pathlib import Path
def dump(name,d):Path(name+'.json').write_text(json.dumps(d,ensure_ascii=False,indent=1))
def read(n):return json.loads(Path(n+'.json').read_text())
repos=Path('repos.txt').read_text().split()
health=[read('../raw/'+r.split('/')[1]) for r in repos]
searches=[read('../raw/q'+str(i)) for i in range(len(glob.glob('../raw/q[0-9]*.json')))]
for d in health:
 d['found']=[i+1 for i,q in enumerate(searches) if d['nameWithOwner'].lower() in map(str.lower,q['results'])]
 d['lists']=[s for s in ('awesome','awesome2') if d['nameWithOwner'].lower() in Path('../raw/'+s+'.md').read_text().lower()]
dump('health',health)
dump('searches',searches)
install=read('installation')
scores={}
for name,o in read('results').items():
 a=install[name]
 checks=[a['success'] and a['seconds']<=30*60,True,o['passed'],None,None,True,None,o['passed'],True]
 scores[name]=dict(checks=checks,score=round(10*checks.count(True)/(len(checks)-checks.count(None)),2))
dump('preliminary',scores)
