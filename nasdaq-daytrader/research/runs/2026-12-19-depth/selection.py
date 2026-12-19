"""Negative control. Fixed random signals independent of subsequent prices."""
import csv,random,statistics,itertools,math,json
from pathlib import Path
seed=19012026
rng=random.Random(seed)
raw=list(csv.DictReader(open('fixture.csv')))
n=len({r['month'] for r in raw})
split=n//2
paths=[]; excess=[]
for j in range(32):
 # One independent hypothetical long/cash decision per portfolio/month.
 on=[rng.getrandbits(1) for _ in raw]
 monthly=[]; alpha=[]
 for m in range(1,n+1):
  same=[(a,int(r['gross_bp']),int(r['round_trip_bp'])) for a,r in zip(on,raw) if int(r['month'])==m]
  monthly.append([sum(a*(b-k*c) for a,b,c in same)/len(same) for k in range(3)]+[sum(a for a,b,c in same)])
  alpha.append([monthly[-1][k]-sum(a for a,b,c in same)*sum(b-k*c for a,b,c in same)/len(same)**2 for k in range(3)]+[monthly[-1][3]])
 paths.append(monthly);excess.append(alpha)
def summary(block):
 def stat(x):
  return [statistics.mean(x),statistics.mean(x)*math.sqrt(len(x))/statistics.stdev(x) if statistics.stdev(x) else None]
 series=list(zip(*block))
 net=series[1]
 flips=list(itertools.product([-1,1],repeat=len(net)))
 p=sum(sum(a*b for a,b in zip(f,net))>=sum(net) for f in flips)/len(flips)
 return dict(months=len(net),trades=sum(series[3]),gross=stat(series[0]),net=stat(net),stress=stat(series[2]),p=p,adjusted=min(1,p*len(paths)))
train=[summary(p[:split]) for p in paths]
chosen=max(range(len(paths)),key=lambda i:train[i]['net'][0])
hold=[summary(p[split:]) for p in paths]
result=dict(seed=seed,winner=chosen,train=train,test=hold,monthly=paths,excess=[summary(p[split:]) for p in excess])
Path('control.json').write_text(json.dumps(result))
print(chosen,train[chosen],hold[chosen],result['excess'][chosen])
