"""python -m feasibility.dashboard [--data output/rmi_raw.json] [--out dashboard.html]

One self-contained page over the whole RMI history: who won, where, when and for how much, how the
market moves, and who dominates each settlement and region. The data is embedded, the charts are
drawn in the page, and nothing is fetched: it opens offline and on a phone.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import intel, rmi
from .render import BLUE, CREAM, MUTED, NAVY, _img

CATS = rmi.CATEGORIES


def rows(data: dict) -> list[dict]:
    out = []
    for lot in rmi.lots(data):
        if not lot.decided:
            continue
        out.append({
            "c": lot.category, "t": lot.tender, "d": lot.decided, "r": lot.region, "s": lot.settlement,
            "sn": rmi.settlement_name(data, lot.settlement), "n": lot.neighbourhood, "u": lot.units or 0,
            "a": round(lot.appraisal or 0), "dv": round(lot.dev_costs or 0), "w": round(lot.winning_bid or 0),
            "p": intel.players_of(lot), "o": intel.outcome(lot),
            "b": len(lot.bids) if lot.single_lot and lot.bids else 0, "pl": lot.plans[:3],
        })
    return out


PAGE = r"""<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>מודיעין מכרזי רמ״י</title>
<meta name="claude:search" content="דשבורד מכרזי רמ״י: מי זכה, מתי ובכמה, יחס הצעה זוכה לשומה לאורך זמן, שיעור מגרשים שנמכרו, מספר מציעים, השחקנים המובילים לפי יישוב ומרחב ותיאבון לפי זכיות אחרונות, וכל המכרזים עם הזוכים.">
<style>
@import url('https://fonts.googleapis.com/css2?family=Heebo:wght@400;700;800&display=swap');
*{box-sizing:border-box}body{margin:0;background:__CREAM__;color:__NAVY__;font:15px/1.5 Heebo,Arial,sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:16px}
header{display:flex;align-items:center;gap:10px;justify-content:space-between;border-bottom:1px solid #e4e1d6;padding-bottom:12px}
header img{width:40px;height:40px}h1{font-size:clamp(26px,4vw,40px);margin:14px 0 4px;font-weight:800}.blue{color:__BLUE__}.muted{color:__MUTED__}
.filters{position:sticky;top:0;z-index:5;background:__CREAM__;display:flex;flex-wrap:wrap;gap:8px;padding:10px 0;border-bottom:1px solid #e4e1d6}
select,input{font:inherit;padding:7px 10px;border:1px solid #d8d4c6;border-radius:10px;background:#fff;color:__NAVY__;min-width:0}
input{flex:1 1 160px}button{font:inherit;border:0;background:__NAVY__;color:#fff;border-radius:10px;padding:7px 14px;cursor:pointer}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:14px 0}
.kpi{background:__NAVY__;color:#fff;border-radius:16px;padding:12px 16px}.kpi small{color:#c9d1f3;display:block}.kpi b{font-size:26px;font-weight:800}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}@media(max-width:760px){.grid{grid-template-columns:1fr}}
.card{background:#fff;border:1px solid #e9e6dc;border-radius:16px;padding:14px 16px;margin:12px 0;overflow:hidden}
.label{color:__BLUE__;font-weight:700;margin-bottom:6px}.note{font-size:13px;color:__MUTED__}
.scroll{overflow:auto;max-height:520px}table{width:100%;border-collapse:collapse;font-size:14px}
th{position:sticky;top:0;background:__NAVY__;color:#fff;text-align:right;padding:8px;font-weight:700;cursor:pointer;white-space:nowrap}
td{padding:7px 8px;border-bottom:1px solid #eee;vertical-align:top}td.n{direction:ltr;text-align:left;white-space:nowrap;color:__BLUE__;font-weight:700}
tr:hover td{background:#f3f5ff}.chip{display:inline-block;padding:0 8px;border-radius:99px;font-size:12px;font-weight:700}
.ok{background:#e3f4ea;color:#1d6b3e}.no{background:#fde4e4;color:#a12828}a.pl{color:__NAVY__;text-decoration:underline dotted;cursor:pointer}
svg text{font-family:Heebo,Arial,sans-serif}.tip{position:fixed;pointer-events:none;background:__NAVY__;color:#fff;padding:6px 10px;border-radius:8px;font-size:13px;display:none;z-index:9}
</style></head><body><div class="wrap">
<header><div style="display:flex;align-items:center;gap:10px"><img src="__MARK__" alt=""><b><span class="blue">AI</span> ליזמי נדל״ן</b></div><span class="muted">__META__</span></header>
<h1>מכרזי רמ״י: <span class="blue">מי, מתי ובכמה</span></h1>
<p class="muted">כל מגרש שרמ״י הכריעה בו: שומה, הוצאות פיתוח, הצעה זוכה, מספר מציעים והזוכה. הנתונים נמשכים ב־GitHub Action של המאגר ומוטמעים בעמוד.</p>
<div class="filters">
<select id="fc"></select><select id="fz"><option value="">כל הגדלים</option><option value="dev">מגרשי יזמים: 10 יח״ד ומעלה</option><option value="small">מגרשים קטנים: עד 9 יח״ד</option></select><select id="fr"></select><select id="fs"></select>
<select id="fy0"></select><select id="fy1"></select>
<input id="fp" placeholder="חיפוש שחקן, שכונה או מכרז"><button id="reset">איפוס</button><span id="pchip"></span></div>
<div class="kpis" id="kpis"></div>
<div class="grid"><div class="card"><div class="label">יחס זוכה לשומה, חציון לפי חצי שנה</div><div id="ch1"></div></div>
<div class="card"><div class="label">שיעור המגרשים שנמכרו</div><div id="ch2"></div></div>
<div class="card"><div class="label">מספר מציעים, חציון (מכרזים עם מגרש אחד)</div><div id="ch3"></div></div>
<div class="card"><div class="label">יח״ד שנמכרו</div><div id="ch4"></div></div></div>
<div class="card"><div class="label">השחקנים: מי זכה בהכי הרבה</div><div class="note">התיאבון: כמה זכה השחקן ב־12 החודשים האחרונים בטווח המסונן. לחיצה על שם מסננת לפיו.</div><div class="scroll"><table id="tp"></table></div></div>
<div class="grid"><div class="card"><div class="label">יישובים</div><div class="scroll"><table id="ts"></table></div></div>
<div class="card"><div class="label">מה קרה למגרשים</div><table id="to"></table><div class="note">אין הצעות, הצעות לא תקינות או מתחת למינימום: הסימן הישיר לשוק שמתקרר.</div></div></div>
<div class="card"><div class="label">כל המגרשים</div><div class="note" id="cnt"></div><div class="scroll"><table id="tl"></table></div></div>
<p class="note">יחס לשומה: הצעה זוכה ÷ שומת רמ״י. קרקע ופיתוח ליחידה: (הצעה זוכה + הוצאות פיתוח) ÷ יח״ד. מספר המציעים נספר רק במכרזים עם מגרש אחד, כי במכרז מרובה מגרשים רשימת ההצעות משותפת.</p>
</div><div class="tip" id="tip"></div>
<script>
const D=__DATA__, CATS=__CATS__;
const $=id=>document.getElementById(id), fmt=(x,d=0)=>x==null||isNaN(x)?'—':x.toLocaleString('he-IL',{maximumFractionDigits:d,minimumFractionDigits:d});
const M=x=>!x?'—':x>=1e9?fmt(x/1e9,1)+' מיליארד':fmt(x/1e6,1)+' מ׳', med=a=>{a=a.filter(x=>x!=null&&!isNaN(x)).sort((x,y)=>x-y);if(!a.length)return null;const m=a.length>>1;return a.length%2?a[m]:(a[m-1]+a[m])/2};
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const nice=(mx,cap)=>{mx=cap?Math.min(mx,cap):mx;if(!(mx>0))return{top:1,step:.25};const raw=mx/4,m=Math.pow(10,Math.floor(Math.log10(raw))),st=[1,2,2.5,5,10].map(x=>x*m).find(x=>x>=raw);return{top:Math.ceil(mx/st)*st,step:st}};
const half=d=>d.slice(0,4)+'-H'+(+d.slice(5,7)<=6?1:2);
let player=null, sortL={k:'d',dir:-1};
function opts(el,items,all){el.innerHTML=`<option value="">${all}</option>`+items.map(([v,t])=>`<option value="${esc(v)}">${esc(t)}</option>`).join('')}
const years=[...new Set(D.map(x=>x.d.slice(0,4)))].sort();
opts($('fc'),Object.entries(CATS),'כל הקטגוריות');opts($('fr'),[...new Set(D.map(x=>x.r).filter(x=>x!=null))].sort((a,b)=>a-b).map(r=>[r,'מרחב '+r]),'כל המרחבים');
opts($('fy0'),years.map(y=>[y,'מ־'+y]),'מכל השנים');opts($('fy1'),years.map(y=>[y,'עד '+y]),'עד היום');
function settlements(){const f=D.filter(x=>(!$('fc').value||x.c==$('fc').value)&&(!$('fr').value||x.r==$('fr').value));const m={};f.forEach(x=>m[x.s]=x.sn);
 const cur=$('fs').value;opts($('fs'),Object.entries(m).sort((a,b)=>a[1].localeCompare(b[1],'he')),'כל היישובים');$('fs').value=m[cur]?cur:''}
function size(x){const z=$('fz').value;return !z||(z=='dev'?(x.u==0||x.u>=10):(x.u>0&&x.u<10))}
function filtered(){const c=$('fc').value,r=$('fr').value,s=$('fs').value,y0=$('fy0').value,y1=$('fy1').value,q=$('fp').value.trim();
 return D.filter(x=>size(x)&&(!c||x.c==c)&&(!r||x.r==r)&&(!s||x.s==s)&&(!y0||x.d.slice(0,4)>=y0)&&(!y1||x.d.slice(0,4)<=y1)&&(!player||x.p.includes(player))&&
  (!q||x.p.some(p=>p.includes(q))||(x.n||'').includes(q)||x.t.includes(q)||x.sn.includes(q)))}
const tip=$('tip');function hover(ev,t){if(!t){tip.style.display='none';return}tip.textContent=t;tip.style.display='block';tip.style.left=Math.min(ev.clientX+12,innerWidth-200)+'px';tip.style.top=(ev.clientY+12)+'px'}
function line(el,pts,yf,minN,cap){const W=520,H=220,L=48,R=30,T=14,B=34;pts=pts.filter(p=>p.y!=null);if(pts.length<2){el.innerHTML='<div class="note">אין מספיק נתונים בסינון הזה</div>';return}
 const ys=pts.map(p=>p.y),nk=nice(Math.max(...ys),cap),y1=nk.top,X=i=>L+(W-L-R)*i/(pts.length-1),Y=v=>H-B-(H-T-B)*v/y1;let g='';
 for(let v=0;v<=y1+1e-9;v+=nk.step){g+=`<line x1="${L}" x2="${W-R}" y1="${Y(v)}" y2="${Y(v)}" stroke="#e4e1d6"/><text x="${L-6}" y="${Y(v)+4}" font-size="11" text-anchor="end" fill="__MUTED__">${yf(v)}</text>`}
 const step=Math.ceil(pts.length/7);pts.forEach((p,i)=>{if(i%step==0)g+=`<text x="${X(i)}" y="${H-B+16}" font-size="11" text-anchor="middle" fill="__MUTED__">${p.x}</text>`});
 g+=`<polyline points="${pts.map((p,i)=>X(i)+','+Y(p.y)).join(' ')}" fill="none" stroke="__BLUE__" stroke-width="2.5"/>`;
 pts.forEach((p,i)=>g+=`<circle cx="${X(i)}" cy="${Y(p.y)}" r="${p.n<minN?3:4}" fill="${p.n<minN?'#fff':'__BLUE__'}" stroke="__BLUE__" stroke-width="2" data-t="${esc(p.x+': '+yf(p.y)+' · '+p.n+' מגרשים')}"/><circle cx="${X(i)}" cy="${Y(p.y)}" r="12" fill="transparent" data-t="${esc(p.x+': '+yf(p.y)+' · '+p.n+' מגרשים')}"/>`);
 el.innerHTML=`<svg viewBox="0 0 ${W} ${H}" width="100%" style="direction:ltr">${g}</svg>`;
 el.querySelectorAll('[data-t]').forEach(c=>{c.onmousemove=ev=>hover(ev,c.dataset.t);c.onmouseleave=ev=>hover(ev)})}
function bars(el,pts,yf){const W=520,H=220,L=56,R=12,T=14,B=34;if(!pts.length){el.innerHTML='<div class="note">אין נתונים</div>';return}
 const nk=nice(Math.max(...pts.map(p=>p.y))),y1=nk.top,bw=(W-L-R)/pts.length,Y=v=>H-B-(H-T-B)*v/y1;let g='';
 for(let v=0;v<=y1+1e-9;v+=nk.step){g+=`<line x1="${L}" x2="${W-R}" y1="${Y(v)}" y2="${Y(v)}" stroke="#e4e1d6"/><text x="${L-6}" y="${Y(v)+4}" font-size="11" text-anchor="end" fill="__MUTED__">${yf(v)}</text>`}
 const step=Math.ceil(pts.length/7);pts.forEach((p,i)=>{const x=L+bw*i+1;g+=`<rect x="${x}" y="${Y(p.y)}" width="${Math.max(bw-2,1)}" height="${H-B-Y(p.y)}" rx="2" fill="__BLUE__" data-t="${esc(p.x+': '+yf(p.y))}"/>`;
  if(i%step==0)g+=`<text x="${x+bw/2}" y="${H-B+16}" font-size="11" text-anchor="middle" fill="__MUTED__">${p.x}</text>`});
 el.innerHTML=`<svg viewBox="0 0 ${W} ${H}" width="100%" style="direction:ltr">${g}</svg>`;
 el.querySelectorAll('[data-t]').forEach(c=>{c.onmousemove=ev=>hover(ev,c.dataset.t);c.onmouseleave=ev=>hover(ev)})}
function table(el,head,rows){el.innerHTML='<tr>'+head.map((h,i)=>`<th data-i="${i}">${h}</th>`).join('')+'</tr>'+rows.join('')}
function draw(){$('pchip').innerHTML=player?`<button id="px" style="background:__BLUE__">שחקן: ${esc(player)} ✕</button>`:'';if(player)$('px').onclick=()=>{player=null;draw()};const f=filtered(),sold=f.filter(x=>x.w),ratio=x=>x.a?x.w/x.a:null;
 const last=f.reduce((m,x)=>x.d>m?x.d:m,'0000'),cut=last!='0000'?new Date(new Date(last).getTime()-365*864e5).toISOString().slice(0,10):'';
 $('kpis').innerHTML=[['מגרשים',fmt(f.length),`${new Set(f.map(x=>x.t)).size} מכרזים`],['נמכרו',f.length?fmt(100*sold.length/f.length)+'%':'—',fmt(sold.length)+' מגרשים'],
  ['יחס זוכה לשומה, חציון',(med(sold.map(ratio))??0).toFixed(2)+'×',''],['יח״ד שנמכרו',fmt(sold.reduce((s,x)=>s+x.u,0)),''],
  ['שולם לרמ״י',M(sold.reduce((s,x)=>s+x.w,0)),'הצעות זוכות'],['זוכים שונים',fmt(new Set(sold.map(x=>x.p.join('|'))).size),player?'מסונן: '+player:'']]
  .map(([a,b,c])=>`<div class="kpi"><small>${a}</small><b>${b}</b><small>${esc(c)}</small></div>`).join('');
 const by={};f.forEach(x=>(by[half(x.d)]=by[half(x.d)]||[]).push(x));const ps=Object.keys(by).sort();
 line($('ch1'),ps.map(p=>({x:p,y:med(by[p].filter(x=>x.w).map(ratio)),n:by[p].length})),v=>v.toFixed(1)+'×',3);
 line($('ch2'),ps.map(p=>({x:p,y:by[p].filter(x=>x.w).length/by[p].length,n:by[p].length})),v=>Math.round(v*100)+'%',3,1);
 line($('ch3'),ps.map(p=>({x:p,y:med(by[p].filter(x=>x.b).map(x=>x.b)),n:by[p].filter(x=>x.b).length})),v=>v.toFixed(0),2);
 bars($('ch4'),ps.map(p=>({x:p,y:by[p].filter(x=>x.w).reduce((s,x)=>s+x.u,0)})),v=>fmt(v));
 const P={};sold.forEach(x=>x.p.forEach(p=>{const a=P[p]=P[p]||{l:0,u:0,w:0,r:[],s:new Set(),last:'',rl:0,ru:0};a.l++;a.u+=x.u;a.w+=x.w/x.p.length;if(x.a)a.r.push(x.w/x.a);a.s.add(x.sn);if(x.d>a.last)a.last=x.d;if(x.d>=cut){a.rl++;a.ru+=x.u}}));
 const tu=Object.values(P).reduce((s,a)=>s+a.u,0)||1;
 table($('tp'),['שחקן','יח״ד','נתח','מגרשים','שולם','יחס חציוני','יישובים','זכייה אחרונה','12 חודשים: מגרשים / יח״ד'],Object.entries(P).sort((a,b)=>b[1].u-a[1].u||b[1].l-a[1].l).slice(0,60).map(([p,a])=>
  `<tr><td><a class="pl" data-p="${esc(p)}">${esc(p)}</a></td><td class="n">${fmt(a.u)}</td><td class="n">${fmt(100*a.u/tu,1)}%</td><td class="n">${a.l}</td><td class="n">${M(a.w)}</td><td class="n">${(med(a.r)??0).toFixed(2)}×</td><td>${esc([...a.s].slice(0,4).join(', '))}${a.s.size>4?' ועוד':''}</td><td class="n">${a.last}</td><td class="n">${a.rl} / ${fmt(a.ru)}</td></tr>`));
 document.querySelectorAll('a.pl').forEach(a=>a.onclick=()=>{player=a.dataset.p;draw()});
 const S={};f.forEach(x=>{const a=S[x.sn]=S[x.sn]||{n:0,s:0,u:0,r:[],last:''};a.n++;if(x.w){a.s++;a.u+=x.u;if(x.a)a.r.push(x.w/x.a)}if(x.d>a.last)a.last=x.d});
 table($('ts'),['יישוב','מגרשים','נמכרו','יח״ד','יחס חציוני','אחרון'],Object.entries(S).sort((a,b)=>b[1].u-a[1].u).map(([s,a])=>`<tr><td>${esc(s)}</td><td class="n">${a.n}</td><td class="n">${a.s}</td><td class="n">${fmt(a.u)}</td><td class="n">${a.r.length?med(a.r).toFixed(2)+'×':'—'}</td><td class="n">${a.last}</td></tr>`));
 const O={};f.forEach(x=>O[x.o]=(O[x.o]||0)+1);
 table($('to'),['תוצאה','מגרשים','שיעור'],Object.entries(O).sort((a,b)=>b[1]-a[1]).map(([o,n])=>`<tr><td><span class="chip ${o=='נמכר'?'ok':'no'}">${esc(o)}</span></td><td class="n">${n}</td><td class="n">${fmt(100*n/f.length,1)}%</td></tr>`));
 const key={d:x=>x.d,sn:x=>x.sn,u:x=>x.u,a:x=>x.a,w:x=>x.w,r:x=>x.a&&x.w?x.w/x.a:0,b:x=>x.b,pu:x=>x.u&&x.w?(x.w+x.dv)/x.u:0}[sortL.k];
 const L2=[...f].sort((a,b)=>(key(a)>key(b)?1:key(a)<key(b)?-1:0)*sortL.dir).slice(0,400);
 $('cnt').textContent=f.length>400?`מוצגים 400 מתוך ${fmt(f.length)}; צמצמו בסינון`:`${fmt(f.length)} מגרשים`;
 const cols=[['d','הוכרע'],['sn','יישוב'],[null,'מכרז ושכונה'],['u','יח״ד'],['a','שומה'],['w','זוכה'],['r','יחס'],['b','מציעים'],['pu','קרקע ופיתוח ליחידה'],[null,'זוכה / תוצאה']];
 $('tl').innerHTML='<tr>'+cols.map(([k,h])=>`<th ${k?`data-k="${k}"`:''}>${h}${sortL.k==k?(sortL.dir<0?' ▼':' ▲'):''}</th>`).join('')+'</tr>'+L2.map(x=>`<tr><td class="n">${x.d}</td><td>${esc(x.sn)}</td><td>${esc(x.t)}<br><span class="note">${esc(x.n)} ${esc(x.pl.join(' '))}</span></td><td class="n">${x.u||'—'}</td><td class="n">${M(x.a)}</td><td class="n">${M(x.w)}</td><td class="n">${x.a&&x.w?(x.w/x.a).toFixed(2)+'×':'—'}</td><td class="n">${x.b||'—'}</td><td class="n">${x.u&&x.w?fmt((x.w+x.dv)/x.u/1e3)+' א׳':'—'}</td><td>${x.p.length?x.p.map(p=>`<a class="pl" data-p="${esc(p)}">${esc(p)}</a>`).join(', '):`<span class="chip no">${esc(x.o)}</span>`}</td></tr>`).join('');
 $('tl').querySelectorAll('th[data-k]').forEach(th=>th.onclick=()=>{sortL={k:th.dataset.k,dir:sortL.k==th.dataset.k?-sortL.dir:-1};draw()});
 $('tl').querySelectorAll('a.pl').forEach(a=>a.onclick=()=>{player=a.dataset.p;draw()})}
['fc','fr'].forEach(id=>$(id).onchange=()=>{settlements();draw()});['fs','fy0','fy1','fz'].forEach(id=>$(id).onchange=draw);$('fp').oninput=draw;
$('reset').onclick=()=>{['fc','fr','fs','fy0','fy1','fp'].forEach(id=>$(id).value='');$('fz').value='dev';player=null;settlements();draw()};
$('fc').value='yazamot';$('fz').value='dev';settlements();draw();
</script></body></html>"""


def build(data: dict) -> str:
    meta = f"{len(rows(data)):,} מגרשים · מ־{data.get('date_from', '')} · נמשך {(data.get('fetched_at') or '')[:10]}"
    page = PAGE
    for k, v in {"__CREAM__": CREAM, "__NAVY__": NAVY, "__BLUE__": BLUE, "__MUTED__": MUTED}.items():
        page = page.replace(k, v)
    return (page.replace("__MARK__", _img("mark.png")).replace("__META__", meta)
            .replace("__CATS__", json.dumps(CATS, ensure_ascii=False))
            .replace("__DATA__", json.dumps(rows(data), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", default=str(rmi.DEFAULT_PATH))
    ap.add_argument("--out", default="dashboard.html")
    args = ap.parse_args()
    Path(args.out).write_text(build(rmi.load(args.data)), encoding="utf-8")
    print(args.out)


if __name__ == "__main__":
    main()
