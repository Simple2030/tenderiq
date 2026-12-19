"""Offline invariants for the deep review snapshot."""
import csv,json,math
from pathlib import Path
from assess import read
def table(name):return list(csv.reader(open(name+'.csv',encoding='utf-8-sig')))
def verify():
 rows=table('decisions')[1:]
 assert len(rows)==len({r[0].lower() for r in rows}) and 30<=len(rows)<=80
 assert all(len(r)==28 and r[4] in ('לקחת','לא לקחת','לבדוק לעומק','יש לנו טוב יותר') for r in rows)
 assert len(read('searches'))>=25
 assert len({s['query'] for s in read('searches')})==len(read('searches'))
 assert len(table('fixture'))-1==4*24
 for k,s in read('before').items():
  votes=s['votes']
  assert len(votes)==9 and s['score']==round(votes.count(True)*10/(9-votes.count(None)),2)
  cases=read(k)['checks']
  assert len(cases)==s['checks'] and sum(not c[3] for c in cases)==s['failed']
  assert all(c[3] for c in cases if c[4]!='guard')
  assert Path('proof/'+k+'.png').read_bytes().startswith(b'\x89PNG')
  assert next(r for r in rows if r[0]==s['repo'])[3]==str(s['score'])
  assert not any(r[0]==s['repo'] and r[4]=='לקחת' for r in rows)
 for k in ('backtesting','backtrader'):
  for bp in (0,3,6):
   trades=[trade for c in read(k)['checks'] if c[0].endswith(' '+str(bp)) and c[-1]=='core' for trade in c[1]]
   assert len(trades)==96
   for start,end,a,b,net in trades:
    assert start.endswith('09:37:00') and end.endswith('09:47:00')
    assert abs(net-10*(b-a-(a+b)*bp/10000))<1e-8
 for k in ('exchange-calendars','pandas-market-calendars'):
  assert read('nasdaq-'+k)['checks']==read(k)['checks']
 for a,b in zip(read('original')['checks'],read('guarded')['checks'],strict=True):
  assert b[3] and (a[-1]=='guard' or a==b)
 c=read('control')
 assert c['winner']==max(range(len(c['train'])),key=lambda j:c['train'][j]['net'][0])
 for name in ('train','test','excess'):
  for r in c[name]:assert r['adjusted']==min(1,len(c[name])*r['p'])
 print('Verified',len(rows),'tools,',len(read('before')),'installs,',len(c['train']),'selection paths')
if __name__=='__main__':verify()
