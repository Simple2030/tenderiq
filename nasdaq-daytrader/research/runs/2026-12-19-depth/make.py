import csv,html,json,hashlib,urllib.parse
from pathlib import Path
from assess import read,save
when='2026-12-19'
def csvwrite(n,rows):
 with open(n+'.csv','w',encoding='utf-8-sig') as f:csv.writer(f,lineterminator=chr(10)).writerows(rows)
def md(rows):
 return '\n'.join('| '+' | '.join(map(str,r))+' |'+ ('\n|'+'---|'*len(r) if i==0 else '') for i,r in enumerate(rows))
def csvread(n):return list(csv.reader(open(n+'.csv',encoding='utf-8-sig')))
def esc(x):return html.escape(str(x))
sources=["https://ir.theice.com/press/news-details/2023/NYSE-Group-Announces-2024-2025-and-2026-Holiday-and-Early-Closings-Calendar/default.aspx","https://ir.theice.com/press/news-details/2024/The-New-York-Stock-Exchange-Will-Close-Markets-on-January-9-to-Honor-the-Passing-of-Former-President-Jimmy-Carter-on-National-Day-of-Mourning/default.aspx?os=io...B0","https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2326253","https://www.nber.org/papers/w20592","https://arxiv.org/abs/1312.0563","https://www.sec.gov/investor/alerts/trading101basics.pdf#page=1","https://docs.feast.dev/v0.52-branch/getting-started/concepts/point-in-time-joins","https://www.reddit.com/r/algotrading/comments/1twdexx/two_weeks_of_building_my_1st_algo/","https://www.interactivebrokers.com/en/pricing/commissions-stocks.php","https://www.freqtrade.io/en/latest/lookahead-analysis/","https://databento.com/equities","https://algoseek.com/pricing/","https://finviz.com/elite","https://simplywall.st/plans","https://www.g2.com/products/weights-biases/pricing","https://classic.nasdaqtrader.com/TraderNews.aspx?id=ETA2024-84","https://www.nasdaqtrader.com/TraderNews.aspx?id=ETA2025-99","https://www.nasdaqtrader.com/TraderNews.aspx?id=ETA2025-1","https://www.investing.com/pro/pricing/warrenai"]
labels=['ICE • לוח חגים וקיצור ימים','ICE • השבתה מיוחדת','Bailey ואחרים • התאמת יתר בבדיקות עבר','Harvey ואחרים • ריבוי השערות','Huang ואחרים • תור פקודות','SEC • ביצוע פקודות שוק','Feast • שיוך לפי זמן','פורום algotrading • בדיקות קדימה והחלקה','IBKR • עמלות מניות','Freqtrade • בדיקות הצצה לעתיד','Databento • מחיר התחלתי','AlgoSeek • TAQ','Finviz • מסלולים','Simply Wall St • מסלולים','G2 • איתור קטגוריית מעקב ניסויים','Nasdaq • חג המולד 2024','Nasdaq • חג המולד 2025','Nasdaq • ינואר 2025','InvestingPro • דף הצעה']
sources.extend(['https://github.com/ernie55ernie/awesome-quant','https://github.com/MaxBenChrist/awesome_time_series_in_python','https://www.mordorintelligence.com/industry-reports/algorithmic-trading-market','https://www.bursagraph.co.il/prices.shtml','https://mcp.tipranks.com/','https://opensource.org/faq','https://www.new.isa.gov.il/images/Fittings/isa/asset_library_pic/al_lobby/al_lobby-637f2c2bb1c37/report_2024.pdf'])
labels.extend(['awesome-quant','awesome_time_series_in_python','Mordor • דוח שוק','בורסה גרף • מחירון','TipRanks • תנאי סף','OSI • שימוש מסחרי','רשות ניירות ערך • רישוי'])
refs=[['מקור','מצב','תאריך בדיקה']]+[[f'[{i+1} · {s}]({sources[i]})','סיכום חיפוש' if i in (2,3,14,15,16,17,25) else 'נפתח',when] for i,s in enumerate(labels)]
old=csvread('prior');grid=old[:1];scores=read('before');inst=read('install');alltools=read('health')
tested={v['repo']:k for k,v in scores.items()}
queries=read('searches')
csvwrite('queries',[['מספר','נבדק','חיפוש','סה״כ','נשמרו','קישור']]+[[i+1,q['date'],q['query'],q['total'],len(q['results']),'https://github.com/search?type=repositories&q='+urllib.parse.quote_plus(q['query'])] for i,q in enumerate(queries)])
def row(n,desc,score,health,license,price,lang,api,metrics,url,terms,found):
 layer,what,choice,why,idea,here,days=desc.split('|');days=int(days)
 maint=1 if days<=2 else 2 if days<=4 else 4
 training=2 if days<=3 else 4
 work=(days*8+maint*12+training)*250
 grid.append([n,layer,what,score,choice,why,idea,here,health,license,price,lang,api,*metrics,days,maint,training,work,url,terms,found,when])
for h,desc in zip(alltools,Path('analysis.txt').read_text().splitlines(),strict=True):
 n=h['nameWithOwner'].split('/')[-1]; k=tested.get(n); org=h['owner']['__typename']=='Organization'
 last=h['defaultBranchRef']['target']['committedDate'][:10]
 flags=['ארגון' if org else 'חשבון אישי']
 for cond,word in [(h['days']<365,'חדש'),(last<'2026-06-19','חצי שנה ללא עדכון'),(h['authors']==1,'מחבר יחיד בחלון'),(h.get('remote'),'התקנה מרחוק בתיעוד'),(h['isArchived'],'בארכיון')]:
  if cond:flags.append(word)
 license={'deepchecks':'AGPL-3.0 / מסחרי','alibi-detect':'BSL • ייצור מסחרי לא אושר','hypothesis':'MPL-2.0 בכפוף לחריגים','limit-order-book':'תג MIT בלבד, לא אומת'}.get(n,(h['licenseInfo'] or {}).get('spdxId'))
 if n not in ('limit-order-book','alibi-detect'):license+=' • מסחרי בתנאים'
 if 'GPL' in license:flags.append('בדיקת חובות הפצה')
 found=[str(j+1) for j,q in enumerate(queries) if h['nameWithOwner'].lower() in [r.lower() for r in q['results']]]
 api='ממשק מקומי נבדק' if k else ('אזכור API או ייבוא' if h.get('api') else 'לא אומת')
 row(n,desc,scores[k]['score'] if k else '—',' · '.join(flags),license,'קוד גלוי בלבד' if n in ('alibi-detect','limit-order-book') else '₪0 לקוד','ל״ר לפונקציה' if k else 'לא אומת',api+' · MCP לא אומת',[last,h['days'],h['stargazerCount'],h['forkCount'],h['issues']['totalCount'],h['commits'],h['authors']],h['readme'],h.get('license','לא אומת'),','.join(found) or ('העמקה ברשומת הסבב הראשון' if n in {r[0] for r in old} else 'איתור ישיר'))
for i,n,price,api,desc in [
(10,'Databento',f'היסטוריה החל מ־USD {0.4:.2f}/GB','API נטען','נתונים|נתוני שוק לפי נפח|לא לקחת|מחיר התחלתי תלוי במוצר|למדוד נפח לפני הורדה|feeds|3'),
(11,'AlgoSeek',f'Equity TAQ USD {1500:,}/חודש','לא אומת','נתונים|עסקאות וציטוטים|לא לקחת|מחיר מנוי|לשמור תנאי עסקה וזמן|feeds|4'),
(12,'Finviz','בסיס חינם, Elite USD %.2f לחודש'%39.5,'קישור API','סריקה|רשימת מעקב|לא לקחת|עיכוב נתונים בגרסה החינמית|הצגה ברורה של השהיה|radar|2'),
(13,'Simply Wall St','מסלול חינם מוגבל','לא אומת','מניות|ניתוח תיקים|לא לקחת|אינו מענה מוכח ברמת דקה|תצוגת הסבר מסוכמת|report|2'),
(18,'InvestingPro','לא אומת בדף הרשמי','לא אומת','נתונים|מחקר מניות|לא לקחת|לא אומתו מחיר וזכות שימוש|קישור טענה למקור|library|3')]:
 row(n,desc,'—','קנייני','מכירה לא אומתה',price,'לא אומת',api+' · MCP לא אומת',['לא אומת']+['ל״ר']*6,sources[i],'לא אומת','דף ספק',)
for r in old[1:]:
 if r[0] not in {x[0] for x in grid}:grid.append(r)
assert len({x[0] for x in grid})==len(grid)
csvwrite('decisions',grid)
free=[['כלי','יתרון','ציון','המלצה','נימוק','מה להעתיק כרעיון','מקור']]+[[r[0],r[2],r[3],r[4],r[5],r[6],r[24]] for r in grid[1:] if 'חינם' in r[10] or '₪0' in r[10]]
csvwrite('free',free)
audit=[['כלי','גרסה','שניות התקנה','קבוצות בדיקה','חריגות','הצבעות לפי הסדר','לפני','אחרי']]
for k,s in scores.items():
 audit.append([f'[{k}](proof/{k}.png)',s['version'],round(inst[k]['seconds'],2),s['checks'],s['failed'],' '.join('כן' if a else 'ל״ר' if a is None else 'לא' for a in s['votes']),s['score'],s['score']])
csvwrite('audit',audit)
orig=read('original');fix=read('guarded')
assert all(a==b for a,b in zip(orig['checks'],fix['checks'],strict=True) if a[-1]!='guard')
guard=[['מקרה','מקור','לאחר תיקון']]+[[a[0],a[1],b[1]] for a,b in zip(orig['checks'],fix['checks']) if a[-1]=='guard']
csvwrite('invalid',guard)
metrics=[['מנוע','סבבים','ברוטו','נטו','כפל עלויות']]
for name in ['backtesting','backtrader','original']:
 v=list(read(name)['metrics'].values())
 metrics.append([name,v[0]['n']]+[f"{r['mean']*10000:.4f} (t={r['t']:.2f})" for r in v])
control=read('control');idx=control['winner']
def ctrl(title,z):
 return [title,z['trades']]+[f"{z[s][0]:.2f} (t={z[s][1]:.2f})" for s in ['gross','net','stress']]+[round(z['p'],5),round(z['adjusted'],5)]
ct=[['חלון','עסקאות','ברוטו','נטו','עלות כפולה','p','p מתוקן']]+[ctrl(n,control[k][idx]) for n,k in [('בחירה','train'),('מבחן','test'),('מבחן מול חשיפה זהה','excess')]]
csvwrite('all-trials',[['שיטה',*ct[0]]]+[[i,*ctrl(k,v)] for k in ('train','test','excess') for i,v in enumerate(control[k])])
calendar=[r for r in read('exchange-calendars')['checks'] if r[-1]=='core']
for k in ['exchange-calendars','pandas-market-calendars']:assert read(k)['checks']==read('nasdaq-'+k)['checks']
total=len(grid)-1;nc=len(queries);v=len(scores)
print(total,len(free)-1,nc,v,len(calendar),sum(bool(r[1]) for r in calendar),sum(not c[3] for c in orig['checks']))
layers=[['שכבה','דרישה','מבחן קבלה מוצע','ממצא','החלטה','כלי','אחריות STOCKY']]+[x.split('|') for x in Path('layers.txt').read_text().splitlines()]
csvwrite('layers',layers)
pains=[['עדיפות','משימה','סיכון','עוצמת ראיה','מקור']]+[[i+1,*a] for i,a in enumerate([
['בדיקת קלט','שיבוש רווח או קריסת חישוב','חזקה בסביבת הדמה','original.json'],
['בקרת פקודות','פער בין מועד מתוכנן למילוי','חזקה בקלט החסר','backtrader.json ו־backtesting.json'],
['בקרת זמינות','שתי גרסאות עם זמן זהה','חזקה בבדיקה','polars.json ומקור 7'],
['אימות יום מסחר','שני לוחות תלויים באותה הנחת בסיס','חזקה לכינויים','nasdaq-*.json ומקורות 1–2'],
['הערכת שיטות','הצלחה מקרית בריבוי ניסויים','חזקה להדגמה בלבד','control.json ומקורות 3–4'],
['אמידת החלקה','אין אומדן למילוי בתור','חלשה לגבי היקף הפגיעה','מקורות 5,6,8'],
['השוואה אנושית','הטיית בחירת מומחים','היסק','אין קבוצת ייחוס בקלט']])]
base='https://github.com/Simple2030/tenderiq/blob/99ca0aa/nasdaq-daytrader/daytrader/'
Path('README.md').write_text(f'''# STOCKY • ביקורת עומק למנהל המחקר הכמותי • {when}

**החלטה ראשונה — להגן על יומן הדמה לפני הוספת מנועים.** בקלט מלא כל המנועים עברו את החוזה שלהם. [מסלול התחשבנות הדמה]({base}execution.py) נכשל ב־{sum(not a[3] for a in orig['checks'])} מתוך {len(guard)-1} מקרי מחיר פסול. [התיקון המוצע](guard.patch) עבר {len(fix['checks'])} בדיקות בסביבה מבודדת, ושמר על כל התוצאות התקינות. לא הוחל בייצור. אין ראיה שמחיר פסול כזה הגיע בפועל לספק או ליומן.

[מעבדה אינטראקטיבית](index.html) · [כל הכרטיסים](decisions.csv) · [חינם](free.csv) · [החלטות](layers.csv) · [תיעוד סבב ראשון](../2026-12-19-stocky/README.md)

## מפת המערכת
{md(layers)}

המלצות תכנון מתאריך הבדיקה. קוד להשוואה [אחסון]({base}cloud_db.py), [ארכיון]({base}archives.py), [למידה]({base}academy.py), [ביקורת]({base}validation_desk.py), [תשואות]({base}report.py) ו[סיכונים]({base}risk.py). ההמלצות הקודמות לחישוב מדעי נשארות מצומצמות לפעולות שנבחנו.

## עבודה שבועית ומפת כאבים
{md(pains)}

הדירוג משקף שיקול מקצועי לפי סכנת זיהום התוצאות. עדות פורום אינה ראיון מאומת עם בעל תפקיד. אין אומדן שכיחות תקלות בסביבת אמת.

## איתור ובריאות
בסבב זה {nc} [חיפושים חדשים](queries.csv) כולל [תוצאות גולמיות](searches.json) ושתי רשימות קהילתיות, לצד מקורות ספקים, דוח שוק ואתר השוואה. הטבלה המשולבת מכילה {total} כלים ייחודיים, מהם {len(free)-1} בעלי קוד פתוח או מסלול חינמי מזוהה. הוספנו {total-len(old)+1} כלים חדשים. מועמדים שהוזכרו בלבד בסבב הראשון קיבלו בדיקה ראשונה, בלי שורה כפולה. מאגרים שנבדקו קודם הוחרגו לפי prior.txt. רשימת המועמדים מכוונת לכיסוי כשלים, ללא דירוג נתח שוק.

כל שורות המאגרים מציגות קישור ל־README ולרישיון ככל שנמצא. הנתונים נפתחו דרך GitHub, כולל פעילות לפי תאריך קומיט בברירת המחדל. [נתוני בריאות](health.json) כוללים את תאריך הדגימה, בעל המאגר, גיל בימים, כוכבים, פיצולים, סוגיות פתוחות ללא PR, קומיטים ומחברים ייחודיים בחלון של {90} יום כולל בוטים. ספירה בעימוד מעל מאה. חשבון אישי אינו הוכחה למתחזק יחיד. ב־MLflow נמצאה דוגמת הורדה להרצה ישירה, שלא הופעלה. דגל ההתקנה נסרק ב־README בלבד. הבחנה בין מאגרים על פי שם מלא חיונית כשיש אותו שם לשני בעלים. ב־limit-order-book קיים תג MIT אך לא אומת קובץ רישוי תואם לבעל המאגר. הוחרג מהחינם.

## התקנה ומבחן מעשי
בחרנו שני מנועי סימולציה לבדיקת אותה פקודה, שני לוחות לשגיאות שעון, מנוע שיוך אירועים ובודק סכימה. ההתקנה לכל כלי נעשתה בסביבה נפרדת עם חבילות מוכנות וללא שימוש במטמון חבילות. זמן ההתקנה כולל יצירת סביבה. פלטי הפונקציות שנבחרו הושוו לחישובים עצמאיים. נתוני הקלט הם אותם ארבעה תיקי דמה על פני שני תריסרי חודשים. מכל שורה נבנה מקטע של דקות בדויות. הלוח הציבורי הוא מידע תפעולי. אין מחירי שוק אמיתיים.

{md(audit)}

סדר הבחינות הוא זמן התקנה עד חצי שעה, ריצה, נכונות חישוב רגיל, עברית, RTL, אוטומציה, עיצוב, מענה מלא כולל מקרי קצה, אפשרות שימוש מסחרי בתנאי רישיון. מספר הסעיפים החיוביים מחולק במספר הרלוונטיים וכפול עשר. סעיפי תצוגה הוחרגו בפונקציות נטולות ממשק. הכמות בעמודת בדיקות מונה קבוצות השוואה, כולל וקטורים בעסקאות. אין משמעות להשוואת הכמות בין כלים. צילומי המסך מראים את תוצאות הפונקציות בממשק המעבדה.

## בדיקת דקה, פקודות ועלויות
{md(metrics)}

יחידות הן נקודות בסיס ממוצעות לסבב ביחס להון פתיחה, עם t תיאורי בלבד. הנתונים בדויים ותלויים זה בזה. המנועים החיצוניים קיבלו כמות קבועה של {10} יחידות ותעריף בדוי של {3} נקודות בסיס לצד, עם כפל עלות ותרחיש ללא עלות. פקודה בסיום דקת 09:36 מיועדת לפתיחה ב־09:37, ויציאה ב־09:47. בדקנו לכל זוג את שני הזמנים, שני המחירים והרווח הנקי. בהיעדר דקה המנועים השתמשו בבר הבא או שמרו על עסקה כשחסרה דקת ביניים. שניהם נכשלו בדרישה המקומית לפסילה מלאה. זו התנהגות מובנת של מנוע אירועים.

שורת original משתמשת בגודל העסקה של STOCKY, עיגול למניות שלמות, מינימום עמלה, דמי זירה, רגולציה וחיכוך לפי [קוד העלויות]({base}costs.py) ו־execution. הבדיקה נועדה לאימות חשבוני של המודל המקומי. היא אינה משווה איכות מנועים לפי גובה הרווח ואינה מאשרת תעריף ברוקר עדכני או החלקה. לא נמדדו נזילות, מילוי חלקי, עומק, פערי קישוריות או השפעת פקודה על המחיר. כמות STOCKY מחושבת לפי מחיר פתיחה בזמן המילוי, ולכן אין להסיק שכמות זו הייתה ניתנת להזמנה מראש.

{md(guard)}

מפתח 7 מציין כניסה ו־17 יציאה. התיקון נוגע רק למחירי פתיחה בשתי נקודות במסלול הנוכחי. הוא אינו מסנן את מחירי הביניים או את מסלול התאימות הישן. בדיקות החוסר ב־STOCKY בדקו נוכחות בר ולא את איכות כל שדותיו.

## מידע וזמני מסחר
- Polars שייך נכון את האירועים לפי זמן קליטה, סמל וחלון תוקף, ושינוי ערכים עתידיים לא שינה את העבר. אותו צמד רשומות סותרות עם זמן זהה החזיר ערכים שונים לפי סדר. דרוש בידוד כפילויות טרם הקישור.
- Pandera דחה חוסרים, מחיר בלתי סופי, מידע מאוחר ועמודה זרה. מפתח כפול עם אינדקס חוזר יצר ValueError במקום שגיאת סכימה. איפוס אינדקס שמר על הדחייה והחזיר חריג סכימה תקין. אין להמיר שגיאה לאישור.
- לוח ICE קודד בנפרד עם אזור הזמן של ניו יורק ויום האבל החריג. נבדקו {len(calendar)} תאריכים מהם {sum(bool(r[1]) for r in calendar)} ימי מסחר. שורות הקלט החוזרות אינן ימים חדשים. בשני המימושים כינוי NASDAQ משתמש בלוח NYSE. שתי הרצות הכינוי עברו בדיוק עם אותן תוצאות. בהתקנות שנבדקו ראו exchange_calendars/calendar_utils.py ו־pandas_market_calendars/calendars/nyse.py. נבדקו מול הודעות Nasdaq גם חג המולד בשתי השנים ויום האבל. אין אימות נפרד של מלוא הלוח ישירות מנאסד״ק.

## בקרת בחירת מנצח אקראי
{md(ct)}

[כל המסלולים](all-trials.csv) · [בחירה וחישוב](selection.py). יצירת {len(control['train'])} רצפי השקעה או מזומן מזרע קבוע. בחירת מזהה {idx} לפי ממוצע נטו על המחצית הראשונה בלבד. זהו ניסוי ביקורת על סדרה ידועה מראש, לא מדגם שוק נסתר. כל תקופה כוללת {control['train'][idx]['months']} חודשים. יחידות הן ממוצע חודשי בנקודות בסיס. ברירת המחדל לסבב בדוי היא {6} נקודות בסיס. תיק הייחוס מפזר בכל חודש את אותו משקל כולל על פני כל התיקים. העלות היחידה האחידה מתקזזת במלואה בהפרש. מחזור שונה או עלויות תלויות נייר לא נבדקו.

הסתברות חד־צדדית חושבה בהיפוכי סימן לכל צירופי החודשים. הנחת סימטריה ועצמאות מתאימה אינה מבוססת כאן. תיקון בונפרוני מכסה כל משפחת השוואות בנפרד ושמרני לבחירה אחת שנקבעה מראש. התוצאה ממחישה מדוע גם t גבוה בסדרת דמה אינו מוכיח חיזוי. אין השוואה מוכחת לסוחר אנושי.

## ביקורת עצמאית והחלטה
המבקר פתח מחדש את הראיות, הרישיונות ותוצאות ההרצה, אימת את מספרי המנועים, את השיוך, את מסלולי האקראיות, את תיקון המובהקות ואת כינויי הלוחות. לא הופחתו ציונים. הוא ציין במפורש תלות בין לוחות, חזרות על תאריכים, מגבלות ההחלקה, גבולות תיקון הקלט ומגבלות המבחן הסטטיסטי שתועדו לעיל. אין אישור למוצר קנייני מעצם ציון הרישיון. אף אחד מששת המועמדים החדשים לבדיקה לא עבר את כל שערי האימוץ. הסף הוא {8.5} יחד עם ארגון פעיל, רישיון מתאים וללא דגל. כפילות או פחות מ־{7} מובילים לוויתור. חוסר היצע מתחת ל־{8} מצדיק פיתוח מקומי רק לאחר בדיקה מספקת. אין ציון לכלי שלא הופעל.

## עלות והתאמה לישראל
האומדנים בשקלים לעבודה בלבד לפי הנחות תכנון בדויות תואמות לסבב הראשון. יום של {8} שעות בתעריף {250} ₪ לשעה. לכל שורה שעות הקמה, הדרכה ותחזוקה חודשית כפול {12}. ההנחה היא שרת מקומי קיים בעלות שולית אפס. רישוי מסחרי, מס, המרת מטבע, אחסון חיצוני ונתוני זמן אמת אינם כלולים. לא הוצאה עלות ספק. תיעוד עברי אינו בדיקת ממשק RTL. עברית, שקלים ושעון ישראל נשארים בשכבת התצוגה. לפני הפצת מידע או ייעוץ בישראל נדרשים בירור רישוי נפרד ובדיקת תנאי נתונים. לא התקבלה חוות דעת משפטית.

## מקורות והבדלה בין טענה לממצא
כל המקורות נבדקו בתאריך בראש הדוח. נתוני ספק, מחירים ויתרונות שלא הופעלו הם טענות מסומנות לפי תיאור. חסרים מסומנים במפורש. סקירת G2 ודו״ח השוק שימשו לאיתור קטגוריות בלבד. נכללו גם המועמדים הישראליים מהסבב הראשון. פרטי המקורות לכל מאגר נמצאים בשורתו. סוגיות פתוחות אינן בהכרח באגים.

{md(refs)}
''')
def table(rows):
 def cell(x):
  s=esc(x)
  if s.startswith('https://'):return f'<a href="{s}">מקור ↗</a>'
  if s.startswith('[') and '](' in s:
   a,b=s[1:-1].split('](',1);return f'<a href="{b}">{a}</a>'
  return s
 return '<div class="scroll"><table>'+''.join('<tr>'+''.join(f'<{t}>{cell(x)}</{t}>' for x in r)+'</tr>' for i,r in enumerate(rows) for t in ['td' if i else 'th'])+'</table></div>'
payload={}
for k,s in scores.items():
 d=read(k)
 payload[k]=dict(score=s['score'],version=s['version'],items=sorted(d['checks'],key=lambda x:x[3]))
for k in ('original','guarded'):
 payload[k]=dict(score='פנימי',version='בדיקת תיקון',items=[c for c in read(k)['checks'] if c[-1]=='guard'])
tpl=Path('lab.in').read_text()
for k,vv in dict(DATA=json.dumps(payload,ensure_ascii=False),ALL=table(grid),FREE=table(free),METRIC=table(metrics),CT=table(ct),GUARD=table(guard),LAYERS=table(layers),SOURCES=table(refs),N=total,M=len(free)-1).items():tpl=tpl.replace('@'+k+'@',str(vv))
Path('index.html').write_text(tpl)
