# Zarattini-Aziz-Barbon (2024) "noise area" intraday momentum, tested on our data with our costs
import gzip, csv, json, math, statistics as st
from collections import defaultdict
SYMS=["QQQ","NVDA","TSLA","AMD","AAPL","MSFT","META","AMZN","AVGO","GOOGL"]
def load(path):
    days=defaultdict(list)
    with gzip.open(path,"rt") as f:
        for r in csv.reader(f):
            days[r[0][:10]].append((r[0][11:16],float(r[1]),float(r[2]),float(r[3]),float(r[4]),float(r[5])))
    return dict(sorted(days.items()))
def cost_side(px): return 3e-4+0.005/px
def run(days, step, full, look=14, cost_mult=1.0, side_cost=None):
    """decide every `step` bars at bar close, fill at next bar open; flat at close. returns {date:(gross,net,ntrades)}"""
    fee = side_cost or cost_side
    dates=[d for d in days if len(days[d])==full]
    moves=defaultdict(list)  # bar index -> list of |close/open-1| per past day
    out={}; prev_close=None
    for d in dates:
        bars=days[d]; o=bars[0][1]
        if prev_close and all(len(moves[i])>=look for i in range(full)):
            hi=max(o,prev_close); lo=min(o,prev_close)
            pos=0; entry=0; g=c=0.0; n=0; pv=vv=0.0
            for i in range(full-1):
                t,_,h,l,cl,v=bars[i]; pv+=(h+l+cl)/3*v; vv+=v
                if (i+1)%step: continue
                vwap=pv/vv if vv else cl
                sig=st.mean(moves[i][-look:])
                ub=hi*(1+sig); lb=lo*(1-sig)
                want=pos
                if pos==0:
                    if cl>ub and cl>vwap: want=1
                    elif cl<lb and cl<vwap: want=-1
                elif pos==1 and cl<max(ub,vwap): want=-1 if (cl<lb and cl<vwap) else 0
                elif pos==-1 and cl>min(lb,vwap): want=1 if (cl>ub and cl>vwap) else 0
                if want!=pos:
                    px=bars[i+1][1]
                    if pos: g+=pos*(px/entry-1); c+=fee(px)+fee(entry); n+=1
                    pos=want; entry=px
            if pos:
                px=bars[-1][4]; g+=pos*(px/entry-1); c+=fee(px)+fee(entry); n+=1
            out[d]=(g,g-c*cost_mult,n)
        for i in range(full): moves[i].append(abs(bars[i][4]/o-1))
        prev_close=bars[-1][4]
    return out
def summ(series):
    ds=sorted(series); g=n=1.0; rets=[]; peak=1; dd=0; tr=0
    for d in ds:
        a,b,k=series[d]; g*=1+a; n*=1+b; rets.append(b); tr+=k; peak=max(peak,n); dd=max(dd,1-n/peak)
    yrs=len(ds)/252; sd=st.pstdev(rets) or 1e-9
    return dict(first=ds[0],last=ds[-1],days=len(ds),trades=tr,gross=round((g-1)*100,1),net=round((n-1)*100,1),
        cagr=round((n**(1/yrs)-1)*100,1),sharpe=round(st.mean(rets)/sd*math.sqrt(252),2),
        t=round(st.mean(rets)/sd*math.sqrt(len(rets)),2),maxdd=round(dd*100,1))
if __name__ == "__main__":
    res={}
    for name,pat,step,full in (("1h","data/hourly/%s.csv.gz",1,7),("5m/30min","paper/bars/%s_5m.csv.gz",6,78)):
        per={};
        for s in SYMS: per[s]=run(load(pat%s),step,full)
        port=defaultdict(lambda:[0,0,0])
        for s in SYMS:
            for d,(a,b,k) in per[s].items(): port[d][0]+=a/10; port[d][1]+=b/10; port[d][2]+=k
        res[name]={"QQQ":summ(per["QQQ"]),"סל 10":summ(port)}|{s:summ(per[s]) for s in SYMS[1:]}
        # buy & hold QQQ same days
        q=load(pat%"QQQ"); ds=sorted(per["QQQ"]); res[name]["QQQ קנה והחזק"]=round((q[ds[-1]][-1][4]/q[ds[0]][0][1]-1)*100,1)
        # yearly for hourly
        if name=="1h":
            for y in ("2024","2025","2026"):
                sub={d:v for d,v in per["QQQ"].items() if d[:4]==y}; res[name]["QQQ "+y]=summ(sub)
                sub={d:tuple(v) for d,v in port.items() if d[:4]==y}; res[name]["סל "+y]=summ(sub)
            res[name]["QQQ 2x עלויות"]=summ(run(load(pat%"QQQ"),step,full,cost_mult=2))
    json.dump(res,open("research/adhoc/noise.json","w"),ensure_ascii=False,indent=1)
    for n,r in res.items():
        print("==",n)
        for k,v in r.items(): print(" ",k,v)
