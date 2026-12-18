import gzip, csv, json, statistics as st
from collections import defaultdict
SYMS=["QQQ","NVDA","TSLA","AMD","AAPL","MSFT","META","AMZN","AVGO","GOOGL"]
def load(path):
    days=defaultdict(list)
    with gzip.open(path,"rt") as f:
        for r in csv.reader(f):
            days[r[0][:10]].append((float(r[1]),float(r[2]),float(r[3]),float(r[4])))
    return dict(sorted(days.items()))
def cost_side(px): return 3e-4 + 0.005/px   # half-spread 1bp + slippage 2bp + commission
def run_day(bars, sig):
    """sig(i)-> desired position in {-1,0,1} decided at close of bar i, executed at open of i+1. Flat at last close."""
    pos=0; entry=0; trades=[]
    for i in range(len(bars)-1):
        want=sig(i)
        if want!=pos:
            px=bars[i+1][0]
            if pos: trades.append((pos*(px/entry-1), cost_side(px)+cost_side(entry)))
            pos=want; entry=px
    if pos:
        px=bars[-1][3]; trades.append((pos*(px/entry-1), cost_side(px)+cost_side(entry)))
    return trades
def streak_rule(bars,k,short):
    c=[b[3] for b in bars]; o=[b[0] for b in bars]
    state=[0]
    def sig(i):
        if i>=k-1:
            if all(c[j]>o[j] for j in range(i-k+1,i+1)): state[0]=1
            elif all(c[j]<o[j] for j in range(i-k+1,i+1)): state[0]=-1 if short else 0
        return state[0]
    return sig
def ema_rule(bars,f,s,short):
    c=[b[3] for b in bars]; ef=es=c[0]; out=[]
    for x in c:
        ef+=2/(f+1)*(x-ef); es+=2/(s+1)*(x-es)
        out.append(1 if ef>es else (-1 if short else 0))
    return lambda i: out[i] if i>=s else 0
def evaluate(data,mk):
    daily=defaultdict(lambda:[0.0,0.0]); allt=[]
    for s,days in data.items():
        for d,bars in days.items():
            if len(bars)<20: continue
            tr=run_day(bars,mk(bars))
            allt+=tr
            daily[d][0]+=sum(g for g,_ in tr)/len(data)
            daily[d][1]+=sum(g-c for g,c in tr)/len(data)
    g=n=1.0
    for d in sorted(daily): g*=1+daily[d][0]; n*=1+daily[d][1]
    return dict(days=len(daily),trades=len(allt),per_day=round(len(allt)/max(1,len(daily)),1),
        gross=round((g-1)*100,2),net=round((n-1)*100,2),
        win=round(100*sum(1 for x,c in allt if x-c>0)/max(1,len(allt)),1),
        avg_gross_bp=round(1e4*st.mean(x for x,_ in allt),2),avg_cost_bp=round(1e4*st.mean(c for _,c in allt),2))
def facts(data):
    r=[];cond_up=[];cond_dn=[]
    for days in data.values():
        for bars in days.values():
            x=[b[3]/b[0]-1 for b in bars]
            for i in range(1,len(x)):
                r.append((x[i-1],x[i]))
                if i>=2 and x[i-1]>0 and x[i-2]>0: cond_up.append(x[i])
                if i>=2 and x[i-1]<0 and x[i-2]<0: cond_dn.append(x[i])
    a=[p for p,_ in r]; b=[q for _,q in r]; ma,mb=st.mean(a),st.mean(b)
    ac=sum((p-ma)*(q-mb) for p,q in r)/(len(r)*st.pstdev(a)*st.pstdev(b))
    return dict(autocorr=round(ac,4),avg_abs_move_bp=round(1e4*st.mean(abs(q) for q in b),1),
        after_2_up_next_bp=round(1e4*st.mean(cond_up),2),after_2_down_next_bp=round(1e4*st.mean(cond_dn),2),
        p_up_after_2_up=round(100*sum(1 for v in cond_up if v>0)/len(cond_up),1),n=len(r),n_after_two_up=len(cond_up))
RULES={"2 נרות עולים/יורדים, לונג+שורט":lambda b:streak_rule(b,2,True),
 "3 נרות עולים/יורדים, לונג+שורט":lambda b:streak_rule(b,3,True),
 "3 נרות, לונג בלבד":lambda b:streak_rule(b,3,False),
 "ממוצעים נעים מהיר 3/8":lambda b:ema_rule(b,3,8,True),
 "ממוצעים נעים 6/18":lambda b:ema_rule(b,6,18,True),
 "ממוצעים נעים איטי 12/36":lambda b:ema_rule(b,12,36,True),
 "ממוצעים 12/36, לונג בלבד":lambda b:ema_rule(b,12,36,False)}
if __name__ == "__main__":
    out={}
    for name,pat in (("5m","paper/bars/%s_5m.csv.gz"),("1h","data/hourly/%s.csv.gz")):
        data={s:load(pat%s) for s in SYMS}
        rules=RULES if name=="5m" else {k:v for k,v in RULES.items() if "נרות" in k}|{"ממוצעים נעים 2/4":lambda b:ema_rule(b,2,4,True)}
        minbars=20 if name=="5m" else 0
        if name=="1h":
            data={s:{d:b for d,b in days.items() if len(b)==7} for s,days in data.items()}
            global_min=0
        res={}
        for k,mk in rules.items():
            if name=="1h":
                # allow short days
                daily=defaultdict(lambda:[0.0,0.0]); allt=[]
                for s,days in data.items():
                    for d,bars in days.items():
                        tr=run_day(bars,mk(bars)); allt+=tr
                        daily[d][0]+=sum(g for g,_ in tr)/10; daily[d][1]+=sum(g-c for g,c in tr)/10
                g=n=1.0
                for d in sorted(daily): g*=1+daily[d][0]; n*=1+daily[d][1]
                res[k]=dict(days=len(daily),trades=len(allt),per_day=round(len(allt)/len(daily),1),gross=round((g-1)*100,2),net=round((n-1)*100,2),
                   win=round(100*sum(1 for x,c in allt if x-c>0)/max(1,len(allt)),1),avg_gross_bp=round(1e4*st.mean(x for x,_ in allt),2) if allt else 0,avg_cost_bp=round(1e4*st.mean(c for _,c in allt),2) if allt else 0)
            else: res[k]=evaluate(data,mk)
        first=min(min(d) for d in data.values()); last=max(max(d) for d in data.values())
        out[name]=dict(period=[first,last],facts=facts(data),rules=res)
    json.dump(out,open("research/adhoc/swing.json","w"),ensure_ascii=False,indent=1)
    for n,o in out.items():
        print(n,o["period"],o["facts"])
        for k,v in o["rules"].items(): print("  ",k,v)
