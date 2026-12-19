import json,csv,html,datetime,urllib.parse
from pathlib import Path
def read(n):return json.loads(Path(n+'.json').read_text())
def lines(n):return [s.split('|') for s in Path(n+'.txt').read_text().splitlines()]
def export(n,rows):
 with open(n+'.csv','w',encoding='utf-8-sig') as f:csv.writer(f,lineterminator=chr(10)).writerows(rows)
def md(rows):
 return '\n'.join('| '+' | '.join(map(str,r))+' |'+ ('\n|'+'---|'*len(r) if i==0 else '') for i,r in enumerate(rows))
date='2026-12-19'
base='https://github.com/Simple2030/tenderiq/blob/dc46cf36b818e369d2102a7fe3577b61b117d805/nasdaq-daytrader/daytrader/'
def link(f):return f'[{f}]({base}{f}.py)'
urls=["https://www.tradingview.com/pricing/","https://trendspider.com/pricing/","https://www.bursagraph.co.il/prices.shtml","https://www.g2.com/categories/financial-analytics/f/securities-market-research-and-trade-analytics","https://www.mordorintelligence.com/industry-reports/algorithmic-trading-market","https://www.reddit.com/r/algotrading/comments/vhvvlj/which_python_libraries_i_should_use_for_algo/","https://opensource.org/faq","https://www.gnu.org/licenses/gpl-faq.html","https://www.new.isa.gov.il/images/Fittings/isa/asset_library_pic/al_lobby/al_lobby-637f2c2bb1c37/report_2024.pdf"]
urls+=['https://mcp.tipranks.com/','https://www.tipranks.com/contact','https://il.tradingview.com/support/solutions/43000754966/','https://github.com/TA-Lib/ta-lib/blob/main/LICENSE','https://github.com/wilsonfreitas/awesome-quant','https://github.com/joelowj/awesome-algorithmic-trading','https://quantstart.com/articles/Beginners-Guide-to-Quantitative-Trading/']
sources=['TradingView • מסלול חינם','TrendSpider • מבצע Standard','בורסה גרף • Stock Monkey LITE','G2 • איתור קטגוריית ניתוח פיננסי','Mordor Intelligence • סקירת שוק ומבנה מודולרי','פורום algotrading • המלצה אישית על Backtrader וקושי בתיעוד','OSI • שימוש מסחרי בכפוף לרישיון','','רשות ניירות ערך • דוח שנתי, נושא רישוי ייעוץ','TipRanks • מסלול MCP ומכסות','TipRanks • כתובת בישראל','TradingView • תיעוד דמו בעברית','TA-Lib • תנאי הפצה של ספריית C upstream','awesome-quant • רשימת כלים','awesome-algorithmic-trading • מפת נושאים','QuantStart • הטיות בדיקת עבר']
sourceRows=[['מקור','מצב','מועד בדיקה']]+[[f'[{s}]({urls[i]})','סיכום חיפוש' if i in (8,15) else 'נפתח',date] for i,s in enumerate(sources) if s]
health=read('health'); scores=read('preliminary');results=read('results');inst=read('installation')
searches=read('searches')
layers=[['חלק','קיים','דרישה','מבחן קבלה מוצע','ממצא','החלטה','כלי','מה בונים מעליו']]+[[r[0],link(r[1]),*r[2:]] for r in lines('layers')]
export('layers',layers)
pain=[['עדיפות','משימה שבועית','סיכון','ראיה לסיכון','מקור']]+[[i,*r] for i,r in enumerate([
['אימות תחזיות','מידע עתידי חודר לבדיקה','חזקה לקיום ההפרדה בקוד, היסק לגבי תקלות',link('academy')],
['בדיקת מילוי','תוצאה רגישה לעיכוב ועלויות','חזקה לתלות בחישוב',link('costs')],
['התאמת סיכון','תיקים נעים יחד','היסק לבעיה בשוק, נמדד רק בדמה',link('allocator')+' ו־results.json'],
['בקרת ימים','טעויות בתזמון ובנתונים חסרים','היסק',link('feeds')],
['דוח ביצועים','הפסד ראשון נשמט כשאין הון פתיחה','היסק, נבדק בדמה',link('report')],
['בחירת מנוע','פערי תיעוד בין חלופות','חלשה, עדות פורום בודדת',f'[דיון]({urls[5]})'],
['בחינת מומחים','בחירת מנצח בדיעבד','היסק',link('validation_desk')]],1)]
grid=[['כלי','חלק','יתרון','ציון','החלטה','נימוק','רכיב מוצע','קיים','בריאות ודגלים','רישיון','מחיר','עברית ו־RTL','ממשק','עדכון בענף','גיל בימים','כוכבים','פיצולים','סוגיות פתוחות','קומיטים בחלון','מחברים בחלון','הקמה בימים','שעות תחזוקה בחודש','שעות הדרכה','עלות עבודה שנה א בש״ח','מקור נפתח','תנאים','איתור','תאריך']]
test=[['כלי','גרסה','פעולה','שניות התקנה','ערכים','פער מרבי','סעיפים לפי הסדר','ציון לפני','אחרי ביקורת']]
free=[['כלי','יתרון','ציון','המלצה','מה כדאי לאמץ או לבחון','נימוק','מקור שנפתח']]
un='לא אומת'
def record(name,desc,score,flags,lic,price,lang,api,metrics,url,terms,discovery,isfree):
 area,what,existing,decision,why,take,days=desc
 days=int(days); maint=1 if days<=2 else 2 if days<=4 else 4
 train=2 if days<=3 else 4
 labor=(days*8+maint*12+train)*250
 grid.append([name,area,what,score,decision,why,take,existing,flags,lic,price,lang,api,*metrics,days,maint,train,labor,url,terms,discovery,date])
 if isfree:free.append([name,what,score,decision,take,why,f'[קישור]({url})'])
for i,(h,row) in enumerate(zip(health,lines('choices'),strict=True)):
 n=h['nameWithOwner'].split('/')[-1]; org=h['owner']['__typename']=='Organization'
 lic={'abides':'BSD-3-Clause','pyalgotrade':'Apache-2.0'}.get(n,h['licenseInfo']['spdxId'])
 assert lic!='NOASSERTION'
 latest=h['defaultBranchRef']['target']['committedDate'][:10]
 flags=['ארגון' if org else 'חשבון אישי']
 for ok,msg in [(h['days']<365,'צעיר משנה'),(latest<'2026-06-19','לא פעיל חצי שנה'),(h['authors']==1,'מחבר יחיד בחלון'),(h['remote'],'הורדה להרצה בתיעוד'),(h['isArchived'],'ארכיון'),('GPL' in lic,'לבחון חובות הפצה')]:
  if ok:flags.append(msg)
 sc='—'
 if i<len(scores):
  n=list(scores)[i];s=scores[n];o=results[n];sc=s['score']
  test.append([f'[{n}](proof/{n}.png)',o['version'],o['label'],round(inst[n]['seconds'],2),o['count'],format(o['maximum'],'.3g'),' · '.join('כן' if x else 'ל״ר' if x is None else 'לא' for x in s['checks']),sc,sc])
  if row[3]=='לקחת':assert org and latest>='2026-06-19' and sc>=8.5 and h['days']>=365 and 'GPL' not in lic and h['authors']>1
 record(n,row,sc,' · '.join(flags),lic+' מסחרי בתנאים','₪0 לקוד','ל״ר לחישוב' if sc!='—' else un,('קריאה מקומית נבדקה' if sc!='—' else 'דוגמת קוד או API בתיעוד' if h['api'] else un)+' · MCP לא אומת',[latest,h['days'],h['stargazerCount'],h['forkCount'],h['issues']['totalCount'],h['commits'],h['authors']],h['readme'],h['license'],', '.join(map(str,h['found']+h['lists'])) or 'איתור ישיר',True)
for i,name,price,he,api,desc in [
 (0,'TradingView','מסלול חינם','תיעוד עברי, RTL לא אומת',un,'גרפים|תרגול בדמו|report|לבדוק לעומק|זכויות שילוב לא אומתו|מנגנון תרגול|2'),
 (1,'TrendSpider',f'Standard מבצע USD {43.2:.2f} לחודש בחיוב שנתי',un,un,'סריקה|סריקות מתוזמנות|lab|לא לקחת|עלות קבועה|הפרדת סריקה מאישור|3'),
 (2,'Stock Monkey',f'LITE ₪{105} לחודש','דף עברי, RTL לא אומת',un,'גרפים|סריקה מקומית|report|לא לקחת|מנוי בתשלום|תצוגה מקומית צפופה|2'),
 (9,'TipRanks MCP','מסלול מוגבל חינם',un,'MCP נטען','מידע|תחזיות אנליסטים|feeds|לבדוק לעומק|נדרש חשבון ויש הבדלים בתיאור המכסות|תיעוד תאריך תחזית והקפאתה|3')]:
 record(name,desc.split('|'),'—','מסחרי · אין מדדי קוד','קנייני · מכירה חוזרת לא אומתה',price,he,api,[un]+['ל״ר']*6,urls[i],un,'דף ספק',i in (0,9))
export('tools',grid);export('free',free);export('tests',test)
export('search-log',[['מזהה','מועד ישראל','מילות חיפוש','תוצאות מדווחות','נשמרו','קישור']]+[[i,a['date'],a['query'],a['total'],len(a['results']),'https://github.com/search?type=repositories&q='+urllib.parse.quote_plus(a['query'])] for i,a in enumerate(searches,1)])
counts=[len(grid)-1,len(health),len(searches),len(results),sum(x['count'] for x in results.values()),len(layers)-1]
print(counts)
Path('free.md').write_text('# STOCKY · חלופות קוד ומסלולים חינמיים · '+date+'\n\nמקור ספק שנפתח. היתרון נטען אלא אם נבדק במפורש בטבלת המבחנים. מקף מציין שאין ציון.\n\n'+md(free))
Path('audit.md').write_text(f'''# ביקורת נפרדת · {date}

מבקר עצמאי שלא השתתף בהתקנה פתח את המקורות, הרישיונות, קובצי ההתקנה והפלטים. הוא דיווח שחישב בנפרד {counts[4]} ערכים, ללא חריגה מסף {1e-10:g}. לא הפחית ציון. ציונים ננעלו לאחר הביקורת. תיחום הביקורת לפעולות הספריות בלבד.

{md(test)}

סדר הסעיפים הוא התקנה עד חצי שעה, הרצה על הקלט, דיוק, עברית, RTL, הפעלה מסקריפט, עיצוב, פונקציה ישירה ללא מימוש מחדש ורישיון מסחרי. כל כן שווה משקל. הציון הוא עשר כפול שיעור הכן בסעיפים הרלוונטיים. סעיפי תצוגה אינם רלוונטיים לפונקציות שנבדקו. הפעלה היא הרצת חבילה מוכנה ולא הידור ממקור.

## פערים שהמבקר רשם
- סביבת התקנה משותפת ומטמון. משך התקנה אינו מבחן נקי לכל כלי.
- אין ציון לממשק, לשאר פונקציות הספרייה או לרווחיות. לא נבדקו כל רישיונות התלויות. יש לבדוק את רכיב C בהפצת TA-Lib. [נוסח המקור נפתח בהמשך]({urls[12]}), התאמת הבינארי לגרסה עוד טעונה אימות.
- חשבון אישי אינו מוכיח תלות במתחזק יחיד. הושלמה ספירה בעימוד למאגרים עם יותר ממאה קומיטים במקום דגימת הדף הראשון.
- המלצות המבקר היו לבחור skfolio, להשתמש ב־TA-Lib אם נדרשת תשתית אינדיקטורים, לוותר על הכפילות של PyPortfolioOpt ו־ffn ולחקור בנפרד את שתי הספריות האחרות.
- בהרצה הראשונית נפלה טעות בשם הפרמטר periods בסקריפט הבדיקה. היא תוקנה לפני הניקוד. לא נעשה שינוי בסף.
''')
cost=sum(r[23] for r in grid[1:] if r[4]=='לקחת')
Path('README.md').write_text(f'''# STOCKY | החלטות תשתית ומחקר · {date}

**לבחור ב־skfolio למדידת תלות וב־TA-Lib לממוצע נע, בסביבת מחקר מבודדת.** הסיכון המרכזי הוא לספור שיטות שנעות יחד כהצלחות עצמאיות. הניסוי מאמת את החשבון בלבד. אין עדות ליתרון בשוק או על מומחה אנושי. שום רכיב לא הוכנס למסחר או להרצה היומית.

[מעבדה מקומית](index.html) · [טבלת חינם](free.md) · [כל הכרטיסים](tools.csv) · [ביקורת](audit.md) · [חיפושים](search-log.csv)

היקף של {counts[0]} מועמדים, מהם {counts[1]} מאגרי קוד. בוצעו {counts[2]} חיפושים ב־GitHub. מתוך הרשימה נבדקו בפועל {counts[3]} ספריות. בעל התפקיד הוא מנהל מחקר כמותי במסחר מדומה. מועד הבדיקה של כל שורה ומקור הוא {date} לפי ישראל. אין כאן דירוג נתח שוק. זמנים בתבנית שימשו להכוונת ההיקף, אין הצהרה שהושקע יום מלא.

## פירוק והחלטה לפי חלק
מקורות הקוד הפנימיים נפתחו בגרסה המקושרת. דרישות, מבחני קבלה והחלטות הם הצעת מחקר, ולא תוצאת מבחן אלא אם מצוין במפורש. אין צורך עסקי ממופה לגיאומטריה, מפות, מכרזים או תלת־ממד.

{md(layers)}

## כאבים לפי סדר עדיפות מוצע
הדירוג הוא הערכת מחקר ללא ראיונות. רמת הראיה מתייחסת למנגנון או לסיכון, ללא אומדן שכיחות בפועל.

{md(pain)}

## מדוע נבחרו המועמדים
כיסוי של סיכום, מסלול תשואה, ירידה מהון פתיחה, אינדיקטור ומדידת תלות משני מימושים. אפשר לבחון כל פעולה בלי הרשמה ובלי מקור נתוני שוק. הרשימה להלן היא גם מפתח לצילומי הפלט במעטפת המעבדה. הממשק נבנה לצפייה בתוצאות.

{md(test)}

[הסבר הניקוד ויומן הפערים](audit.md). סף אימוץ לתשתית הוא {8.5} עם הרשאת שימוש מסחרי, ארגון פעיל בחצי השנה האחרונה וללא דגל מהותי. דגל מעביר לבדיקה, כפילות או ציון מתחת ל־{7} מובילים לוויתור. פער בהיצע מתחת ל־{8} ושכבה מבדלת מצדיקים פיתוח עצמי. מקף משמעו שלא נבדק, אין להסיק ממנו שהחלופות נכשלו. רישיון GPL או AGPL מחייב בדיקה פרטנית לפני שילוב. אין להסיק ממנו אוטומטית איסור מכירה.

## ישראל ועלות משוערת
הקלט בשקלים ושמות התיקים בעברית. אין המרת מטבע, מס, התאמה לנייר ישראלי או בדיקת ממשק ספק בעברית. שכבת התצוגה בעברית נשארת מקומית. השימוש תחום למחקר בדוי. לפני ייעוץ או הפצה יש לבדוק רישוי ישראלי וזכויות שימוש חוזר בנתונים בנפרד. אין קביעה משפטית לגבי חובת רישוי.

לשתי הבחירות יחד עלות עבודה משוערת לשנה ראשונה **{cost:,} ₪** לפי הנחות תכנון בדויות בלבד. תעריף {250} ₪ לשעה, {8} שעות ליום, הקמה לפי שורת הכלי, הדרכה חד־פעמית ותחזוקה חודשית כפול {12}. הקמה קצרה עד יומיים מניחה שעת תחזוקה בחודש, עד ארבעה ימים שעתיים ומעבר לכך ארבע שעות. הדרכה של שעתיים עד שלושה ימי הקמה וארבע שעות מעבר לכך. השרת המקומי הקיים הונח בעלות שולית אפס. אין הצעת מחיר, תשלום או התחייבות. חשמל, ענן בתשלום, מסים, מנוי ומידע ברישוי מחוץ לאומדן העבודה. בכלי מסחרי יש להוסיף את המחיר המפורסם לפי תנאי הספק במועד הרכישה. אין שער חליפין משוער. לא בוצעה הרשמה, פנייה או הפעלת ניסיון.

## קריאת המקורות
{md(sourceRows)}

המקורות המסחריים ודברי הפורום הם טענות. דף TipRanks מציג מכסות שונות למפתח ולחשבון, יש לברר מסלול לפני הסתמכות. מחיר TrendSpider הוא מבצע מותנה. G2 ודוח השוק שימשו לאיתור ולמיפוי הקטגוריה בלבד. כל כתובות ה־README והרישיונות בטבלת הכלים נפתחו בקוד בגרסאות מוצמדות. שדות פעילות נמשכו מ־GitHub ולא מהספק. אין שימוש בכוכבים בציון. [נתוני המקור](health.json) כוללים מזהי גרסה, חיפוש ורשימות איתור. [תוצאות חיפוש](searches.json) מכילות את ראש הרשימה לפי כוכבים בלבד. הוסרו אזכורים קודמים לפי [רשימת החרגה](prior.txt) וסריקת קוד, כולל [DuckDB הקיים]({base}archives.py).

כרטיסי הבריאות מודדים גיל מהקמת המאגר, עדכון כקומיט בענף ברירת המחדל, סוגיות פתוחות ללא בקשות מיזוג ומחברים ייחודיים כולל בוטים לפי חשבון או שם ב־{90} ימים. תאריך וכמות מדווחים ב־UTC. חשבון אישי אינו ראיה למתחזק יחיד. סריקת פקודות מרוחקות מתייחסת לדוגמות README בלבד. ב־NautilusTrader נמצאו מסלולי התקנת כלי עזר דרך צינור למעטפת. לא הורצו. מחיר קוד אפס פירושו עיון וקבלת הקוד לפי הרישיון, ללא שירות או זכויות נתונים. סימון ממשק בתיעוד מבוסס חיפוש אוטומטי של API או דוגמת יבוא. תוצאות לספקים ולכלים שלא הותקנו הן לפי תיאור בלבד.

## שחזור
הרצת bench.py בסביבת Python 3.12 עם הגרסאות ב־versions.txt מתוך תיקייה זו יוצרת fixture.csv ו־results.json. מחירי הבסיס נגזרים משרשור תשואות סינתטיות בלבד. בכל חודש נוכו {2*3} נקודות בסיס בדויות לסבב אחד. עבור סדרות התשואה נבדקו כל החודשים. לממוצע נע חלון של שלושה חודשים ושני חודשי החימום נבדקו כריקים. שונות משותפת מדגמית חושבה ללא שנתון. חישוב הייחוס משתמש ב־Decimal. סף מוחלט {1e-10:g}. אין כאן ניסוי בתדירות דקה או סימולציית החלקה.

להפקת העמוד מחדש מריצים python3.12 build.py על הקבצים השמורים. סקריפטי איסוף נפרדים מופעלים מתיקיית האב שבה תיקיות report ו־raw, עם gh מחובר ובכפוף להרשאה. כדי לשחזר איסוף חדש יש לשמור את שתי רשימות awesome כ־raw/awesome.md ו־raw/awesome2.md בהתאמה, להריץ search.py ואז collect.py, להריץ score.py מתוך report, להריץ count.py מהאב ושוב score.py. להשוואה היסטורית משתמשים בקבצים השמורים. התקנות עתידיות ומקורות חיים עשויים להשתנות. אין להריץ איסוף חדש על עותק הראיות המקורי.
''')
def table(rows):
 def cell(x):
  x=html.escape(str(x))
  if x.startswith('https://'):return f'<a href="{x}">מקור ↗</a>'
  if x.startswith('[') and '](' in x:
   title,url=x[1:-1].split('](',1)
   return f'<a href="{url}">{title}</a>'
  return x
 return '<div class="wrap"><table>'+''.join('<tr>'+''.join(f'<{tag}>{cell(c)}</{tag}>' for c in row)+'</tr>' for i,row in enumerate(rows) for tag in ['th' if i==0 else 'td'])+'</table></div>'
display=[r.copy() for r in grid]
for r in display[1:]:r[7]=link(r[7])
template=Path('lab.html.in').read_text()
for k,val in dict(DATA=json.dumps(results,ensure_ascii=False),NAMES=json.dumps(list(dict.fromkeys(r['portfolio'] for r in csv.DictReader(open('fixture.csv')))),ensure_ascii=False),FREE=table(free),GRID=table(display),LAYERS=table(layers),PAIN=table(pain),SOURCES=table(sourceRows),STATS=' · '.join(str(v)+' '+s for v,s in zip(counts,['כלים','מאגרי קוד','חיפושים','הרצות ספרייה','ערכים שנבדקו','שכבות'])),COST=f'{cost:,}').items():template=template.replace('@'+k+'@',val)
Path('index.html').write_text(template)
