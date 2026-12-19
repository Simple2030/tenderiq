"""Validate the frozen report and all adoption gates offline."""
from pathlib import Path
import csv,json,math
def read(name):return json.loads(Path(name+'.json').read_text())
def rows(name):return list(csv.reader(open(name+'.csv',encoding='utf-8-sig')))[1:]
def verify():
 h=read('health')
 assert len({r['nameWithOwner'] for r in h})==len(h)==len(rows('tools'))-4
 assert not {r['nameWithOwner'].lower() for r in h}&set(Path('prior.txt').read_text().lower().split())
 assert len(read('searches'))>=25 and all(q['results'] for q in read('searches'))
 assert len(rows('fixture'))==4*24
 assert len(read('results'))==len(rows('tests'))==len(read('preliminary'))
 for k,r in read('results').items():
  assert Path('proof/'+k+'.png').read_bytes().startswith(b'\x89PNG')
  diffs=[abs(a-b) for x,y in zip(r['actual'],r['expected'],strict=True) for a,b in zip(x,y,strict=True)]
  assert len(diffs)==r['count'] and max(diffs)==r['maximum'] and all(d<1e-10 for d in diffs)
  c=read('preliminary')[k]
  assert c['score']==round(10*c['checks'].count(True)/(9-c['checks'].count(None)),2)
 for row in rows('tools'):
  assert len(row)==28 and row[4] in ['לקחת','לא לקחת','יש לנו טוב יותר','לבדוק לעומק']
  assert (row[0] in read('results'))==(row[3]!='—')
  if row[4]=='לקחת':
   assert float(row[3])>=8.5 and row[8]=='ארגון' and row[13]>='2026-06-19' and 'מסחרי בתנאים' in row[9]
 assert '@DATA@' not in Path('index.html').read_text()
 print('Verified',len(rows('tools')),len(rows('layers')),sum(r['count'] for r in read('results').values()))
if __name__=='__main__':verify()
