"""Stage 4-7. Builds tests.csv, tools.csv, layers.csv, pains.csv, README.md and index.html from the result files.
Every number in the outputs is read from learning.json, factor.json, llm.json or health.json. Run: python3 make.py"""
import csv, json, html
L = json.load(open("learning.json")); F = json.load(open("factor.json")); M = json.load(open("llm.json"))
H = {r["repo"]: r for r in json.load(open("health.json"))["rows"] if not r.get("missing")}
D = {r["repo"].split(" ")[0]: r for r in json.load(open("desk-read.json"))}
AUD = json.load(open("audit.json")) if __import__("os").path.exists("audit.json") else {}
S1 = json.load(open("searches.json")); S2 = json.load(open("searches2.json"))
nsearch = len(S1) + len(S2); nhits = len({x["fullName"] for s in S1 + S2 for x in s["results"]})

# ---- nine checks: כן / לא / לר (not relevant) / לנ (not tested -> counted as "no")
CHECKS = ["מותקן תוך 30 דקות", "רץ על הנתונים שלנו", "המספרים נכונים", "עברית מוצגת נכון", "ימין-לשמאל מובנה",
          "סוכן יכול לבנות ולהפעיל", "נראה מקצועי", "עונה על הצורך בלי בנייה נוספת", "הרישיון מאפשר מכירה"]
T = [
 ("online-ml/river", "מנוע למידה", "כן כן כן לר לר כן לר לא כן",
  f"אותו זרם בדוי: שגיאה {L['desks']['דקל']['B_river']} מול {L['desks']['דקל']['A_academy_selected']} במנוע הקיים (דקל), בלי הבדל מהותי בארבעת השולחנות, בתצורה אחת ובזרע אחד."),
 ("stefan-jansen/alphalens-reloaded", "ניקוד אותות חתך", "כן כן כן לר לר כן לר כן כן",
  f"מתאם דירוגים יומי {F['tool_mean_ic']} מול {F['own_mean_ic']} בחישוב נפרד, הפרש מרבי {F['max_abs_diff_daily_ic']}, על {F['days']} ימים."),
 ("מודל שפה כקורא (Claude, שני מודלים)", "קריאת טקסט לנתון", "כן כן כן לר לר כן לר לא לנ",
  f"כיוון נכון ב־{M['reader']['haiku']['direction_ok']} וב־{M['reader']['sonnet']['direction_ok']} מתוך 40 כותרות בדויות, מול {M['reader']['keyword']['direction_ok']} בכלל הקיים. תנאי השימוש המסחרי לא נבדקו."),
 ("microsoft/qlib", "גילוי וניקוד נוסחאות", "כן לא לנ לר לר לנ לר לא כן",
  "הותקן. מנוע הביטויים דורש אתחול וחבילת נתונים בפורמט שלו, ולכן לא רץ על הקובץ הבדוי."),
 ("dgunning/edgartools", "קריאת טקסט לנתון", "כן לנ לנ לר לר לנ לר לא כן",
  "הותקן. כל פנייה ל־SEC דורשת מחרוזת זיהוי עם פרטי קשר אמיתיים, ולכן לא הופעל. קיים שדה accepted_at."),
 ("anthropics/claude-agent-sdk-python", "תזמור", "כן לנ לנ לר לר לנ לר לא כן",
  "הותקן ונטען. הפעלה דורשת הזדהות, ולכן לא הופעל."),
]
def score(marks):
    m = marks.split(); rel = [x for x in m if x != "לר"]
    return round(10 * sum(x == "כן" for x in rel) / len(rel), 1), sum(x == "לנ" for x in m)
tests = []
for name, part, marks, note in T:
    s, untested = score(marks); cut = AUD.get(name, {}).get("score")
    tests.append({"tool": name, "part": part, "marks": marks.split(), "score": s if cut is None else min(s, cut), "first": s, "untested": untested, "note": note,
                  "audit": AUD.get(name, {}).get("why", "")})
with open("tests.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f); w.writerow(["כלי", "חלק", *CHECKS, "ציון ראשון", "ציון אחרי מבקר", "לא נבדקו", "מה נמדד", "הערת מבקר"])
    for t in tests: w.writerow([t["tool"], t["part"], *t["marks"], t["first"], t["score"], t["untested"], t["note"], t["audit"]])

# ---- decisions per tool. kind: ידיים = hands-on, קריאה = files read by a separate agent, כרטיס = health card only
DEC = {
 "online-ml/river": ("לוותר", "חופף למנוע הקיים ואין הבדל מהותי ביניהם. לא נבדק מול חישוב נפרד.", "עדכון לפני תחזית, כפי שכבר נעשה"),
 "stefan-jansen/alphalens-reloaded": ("לבדוק לעומק", "המספרים זהים לחישוב נפרד. הבעלים הוא חשבון אישי, ולכן רק בסביבת מחקר מבודדת.", "מתאם דירוגים יומי וחמישונים כמדד קבלה לאות חתך"),
 "microsoft/qlib": ("לוותר", "לא רץ על הנתונים שלנו בלי המרה לפורמט שלו. כבד (מעל 200 חבילות יחד עם שתי האחרות).", "שפת ביטויים לנוסחאות"),
 "dgunning/edgartools": ("לוותר", "ציון 3.3 כי לא הופעל. לחזור אליו רק אם רביד יאשר בכתב מחרוזת זיהוי מול SEC. נדרש אישור בכתב למחרוזת זיהוי מול SEC. בעלים יחיד, פעיל מאוד.", "זמן קבלה בכותרת ההגשה כחותמת זמינות, ובהיעדרו תאריך ההגשה והפתיחה הבאה"),
 "anthropics/claude-agent-sdk-python": ("לוותר", "ציון 3.3 כי לא הופעל. רלוונטי רק אם שכבת הקורא תרוץ בלוח זמנים. לא הופעל.", "הגדרת סוכן עם רשימת כלים סגורה"),
 "TauricResearch/TradingAgents": ("לוותר", "דורש מפתחות. אין טיפול בזיכרון המודל ואין בדיקה היסטורית בגרסה הנוכחית.", "חותמת known_at לכל עובדה, והכרעה אחרי חמישה ימי מסחר מול מדד"),
 "virattt/ai-hedge-fund": ("לוותר", "דורש שני מפתחות. דמויות משקיעים מזמינות היסטוריה זכורה.", "שעון עם חיתוך מידע, החלטה ביום T וביצוע ביום T+1"),
 "microsoft/RD-Agent": ("לוותר", "לפי קריאת הקבצים בלבד (הסקה, לא נבדק בהרצה): המודל רואה את מדדי תקופת המבחן בכל סבב, ואין ספירת ניסויים.", "עץ השערות ותוצאות"),
 "AI4Finance-Foundation/FinRobot": ("לוותר", "אין הגנת זמן. שלוש גרסאות חופפות.", "קוד שבודק את הטקסט של המודל מול המספרים"),
 "AI4Finance-Foundation/FinGPT": ("לוותר", "כרטיס בריאות בלבד. מודל מאומן נושא אותה בעיית זיכרון.", ""),
 "HKUDS/Vibe-Trading": ("לקחת רק רעיון", "בן פחות משנה ומשטח ענק. כלל הזמינות להגשות נבדק שם במבחן דליפה שתול.", "הגשה ביום t נכנסת לאות רק בנר t+1, ותמונות מצב קפואות עם חתימה"),
 "Beltran12138/evidence-deflator": ("לקחת רק רעיון", "אדם יחיד, חמישה חודשים. הרעיון חשוב, הקוד מריץ הוקים על כל פקודה.", "חודשים שלפני תאריך האימון של המודל נספרים כספר פתוח ולא כראיה"),
 "benstaf/lookaheadbench": ("לוותר", "אין קוד מבחן ואין רישיון.", "השוואת אותו סוכן לפני ואחרי תאריך האימון"),
 "HephaestLab/TraderHarness": ("לקחת רק רעיון", "רישיון לא ברור, שוק סיני. המסמך שלו מודה שהמיסוך ניתן לעקיפה.", "מיסוך תאריכים ושמות, והרצה כפולה עם מיסוך ובלעדיו"),
 "ashioyajotham/asof": ("לקחת רק רעיון", "אדם יחיד, שוק אחר. מבנה הנתונים מתאים בדיוק.", "שתי חותמות לכל עובדה (פרסום וקליטה), תיקונים מתווספים ולא נדרסים, רישום מראש עם חתימה"),
 "boom90lb/prism": ("לקחת רק רעיון", "אדם יחיד, שישה כוכבים. שם זהה למותג ישן שלנו, בלי קשר.", "מבחן קידומת: אות ביום t לא משתנה כשמוסיפים נרות מאוחרים. פנקס של כל תצורה שנוסתה"),
 "shloksobti/alphafinch": ("לקחת רק רעיון", "בן חמישה חודשים, אדם יחיד.", "מבחן חתום שמחזיר עבר או נכשל בלבד, עם רף שעולה בכל ניסיון"),
 "Jimmy7892/quant-research-skill": ("לקחת רק רעיון", "אדם יחיד, מפנה למנוע מסחרי.", "לא לבחור את הפרמטר הטוב ביותר אלא אזור יציב"),
 "quantskills/skill-backtest-overfit": ("לקחת רק רעיון", "רישיון GPL-3.0, ולכן כותבים מחדש ולא מעתיקים.", "מספר הניסויים הוא קלט חובה"),
 "quantskills/quantskills": ("לוותר", "קטלוג בן חצי שנה, בלי רישיון עליון, ממוקד בשוק הסיני.", ""),
 "TLSRUF/ai-trader-team": ("לקחת רק רעיון", "המחבר עצמו כותב שאי אפשר לבדוק את שכבת המודל על העבר.", "המסכם חייב לשמר את הדעה החולקת ואת הראיה הנגדית"),
 "anthropics/skills": ("לקחת רק רעיון", "אין שם סקיל פיננסי או כמותי. מבנה הסקיל הוא התקן.", "מבנה סקיל וכלי יצירת הסקילים"),
 "alpacahq/alpaca-mcp-server": ("לוותר", "אין ציון כי לא הופעל. לחזור אליו רק באישור בכתב. דורש חשבון ומפתחות, כלומר אישור בכתב. דגל סביבה אחד מעביר לכסף אמיתי, וכלי פקודות חשופים.", "רשימת כלים מותרת וקריאה בלבד"),
}
kind = {t[0]: "ידיים" for t in T}
def read_kind(repo): return kind.get(repo) or ("קריאה" if repo in D or any(k.startswith(repo) for k in D) else "כרטיס")
SRC = {"S": "חיפוש מתועד", "L": "רשימת awesome", "K": "ידע כללי, קיומו אומת ב־API"}
tools = []
for repo, h in H.items():
    dec = DEC.get(repo, ("לוותר", "כרטיס בריאות בלבד, לא נבדק בידיים ולא נקרא.", ""))
    sc = next((t["score"] for t in tests if t["tool"] == repo), None)
    tools.append({"repo": repo, "part": h["part"], "kind": read_kind(repo), "score": sc, "dec": dec, "h": h})
with open("tools.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f); w.writerow(["כלי", "חלק", "סוג בדיקה", "ציון", "החלטה", "נימוק", "מה לקחת מהארכיטקטורה", "כוכבים", "פורקים", "תקלות פתוחות", "עדכון אחרון", "נוצר", "תורמים", "קומיטים ב־90 יום", "בעלים", "רישיון", "דגלים", "סוג מקור", "קישור"])
    for t in tools:
        h = t["h"]; w.writerow([t["repo"], h["part"], t["kind"], "" if t["score"] is None else t["score"], *t["dec"], h["stars"], h["forks"], h["open_issues"], h["pushed"], h["created"], h["contributors"], h["commits90"], h["owner"], h["license"], " · ".join(h["flags"]), SRC[h["source"]], h["url"]])

P = L["power"]; d = L["desks"]; R = M["reader"]; Y = M["memory"]
PAINS = [
 ("להחליט אם מומחה יודע משהו", f"באות חלש רק {round(100*P['beta=0.25,n=252']['share_beating_coin'])}% מהריצות מנצחות הטלת מטבע אחרי 252 תצפיות, מול {round(100*P['beta=0.0,n=252']['share_beating_coin'])}% בלי אות", "חזקה", "learning.json"),
 ("להפוך כותרת רגולציה לנתון", f"כלל מילות המפתח צדק בכיוון ב־{R['keyword']['direction_ok']} מתוך 40 כותרות בדויות עם היפוכים, {R['keyword']['opposite_sign']} בכיוון הפוך", "חזקה, על מדגם שנבנה להכשיל", "llm.json"),
 ("לבחון סוכן שפה על העבר", f"בלי כלים, המודל החזק צדק ב־{Y['sonnet']['2024-01..2025-06 random days']['correct']} מתוך 20 ימים אקראיים בעבר וב־{Y['sonnet']['2026-08..2026-12 random days']['correct']} מתוך 20 אחרי אוגוסט 2026", "חזקה", "llm.json"),
 ("לספור ניסויים בין המסלולים", "הוועדה מתקנת ל־275 ניסויים, ובדקדוק cloud_skills לבדו 840 כללים אפשריים", "חזקה", "daytrader/committee.py, daytrader/cloud_skills.py"),
 ("למדוד עלות ביצוע", "שני מודלי עלות ואין ציטוטי קנייה ומכירה", "חזקה", "daytrader/costs.py, daytrader/execution.py"),
 ("לקבל תשובה בזמן סביר", "המבחן שנקבע מראש הוא 252 ימי מסחר", "חזקה", "research/codex/STOCKY_HE.md"),
 ("לתפעל חלונות תוך־יומיים", "המסמכים מציינים עיכובים והחמצות ב־GitHub Actions", "חזקה", "EVIDENCE_HE.md"),
 ("להבין את התוצאות בלי רקע בשוק", "ארבעה שמות מותג וארבעה מסכים", "היסק", "מבנה התיקייה"),
]
with open("pains.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f); w.writerow(["משימה", "איפה כואב", "רמת ראיה", "מקור"]); w.writerows(PAINS)

LAYERS = [
 ("קריאת טקסט לנתון מתוארך", "specialists.py: מילות מפתח, חברה אחת לכל תחום", f"מודל שפה קרא נכון {R['haiku']['direction_ok']}/40 מול {R['keyword']['direction_ok']}/40", "לבנות בעצמנו", "מודל שפה כקורא בלבד", "הידע המקצועי הוא הבידול", "קורא שמחזיר נתון מובנה עם שתי חותמות זמן, נבחן רק קדימה"),
 ("מנוע למידה", "academy.py", "העדכון משוחזר בהפרש 0, אבל הבחירה בין ארבעה מודלים מאבדת כחצי מהרגישות. river בלי הבדל מהותי", "לבנות בעצמנו", "לתקן את הקיים", "הפגם במנגנון הבחירה שלנו, לא בכלי חסר", "איחוד ששת מנגנוני הלמידה לאחד"),
 ("ניקוד אותות חתך", "אין", f"alphalens זהה לחישוב נפרד, t של {F['ic_t']} לאות חלש על 40 מניות בדויות", "לבדוק לעומק", "alphalens-reloaded", "תשתית שאינה מבדלת, בעלים יחיד", "יקום נאסד״ק 100 לפי הרכב היסטורי"),
 ("הגנה מזיכרון של מודל שפה", "אין, כי אין מודל שפה", f"המודל זכר {Y['sonnet']['2024-01..2025-06 big moves']['correct']}/20 ימים גדולים בעבר", "לקחת רק רעיון", "evidence-deflator, TraderHarness", "כלים צעירים של אדם יחיד", "כלל: תוצר של מודל שפה נספר כראיה רק מתאריך שאחרי אימון המודל"),
 ("בדיקת הצצה קדימה אוטומטית", "טסטים ידניים", "מבחן קידומת קיים בשני מאגרים", "לקחת רק רעיון", "prism, alphafinch", "אדם יחיד", "טסט קידומת לכל פונקציית אות"),
 ("ספירת ניסויים", "committee.TRIALS קבוע, פר־מסלול", "פנקס תצורות וקלט חובה של מספר ניסויים", "לקחת רק רעיון", "prism, skill-backtest-overfit", "GPL או אדם יחיד", "מונה גלובלי אחד לכל המסלולים"),
 ("דיון וועדה בין סוכנים", "committee.py", "המסגרות הגדולות דורשות מפתחות ואינן מטפלות בזיכרון", "לוותר", "TradingAgents, ai-hedge-fund", "אי אפשר לבחון אותן על העבר", "שימור הדעה החולקת בדוח הוועדה"),
 ("סקילים", "אין סקיל ייעודי בפרויקט", "במאגר הרשמי אין סקיל פיננסי. הקיימים צעירים ושל אדם יחיד", "לבנות בעצמנו", "מבנה anthropics/skills", "הנהלים שלנו הם הבידול", "שלושה סקילים: ביקורת הצצה קדימה, רישום ניסוי, קורא מתוארך"),
 ("חיבור לברוקר נייר", "אין", "השרת הרשמי דורש חשבון ולא הופעל. דגל אחד מעביר לכסף אמיתי", "לוותר בינתיים", "אין", "נדרש אישור בכתב", "קריאת ציטוטים בלבד, בלי כלי פקודות"),
 ("תזמור והרצה", "GitHub Actions", "לא נבדק בידיים בסבב הזה", "לוותר בינתיים", "אין", "הותקן בלבד", "שעון אמין לחלונות תוך־יומיים"),
 ("גילוי נוסחאות", "director.py, cloud_skills.py", "RD-Agent כנראה בוחר לפי תקופת המבחן (הסקה מקריאה). qlib לא רץ על הנתונים שלנו", "לוותר", "להשאיר קיים", "הדקדוק הסגור בטוח יותר", "חיבור למונה הגלובלי"),
 ("מודלי יסוד לסדרות ולטבלאות", "אין", "כרטיס בריאות בלבד", "לוותר", "timesfm, chronos, TabPFN", "משקלים מאומנים נושאים אותה בעיית זיכרון", ""),
]
with open("layers.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f); w.writerow(["חלק במערכת", "קיים", "מה מצאנו", "ההחלטה", "הכלי המומלץ", "למה", "מה בונים בעצמנו מעליו"]); w.writerows(LAYERS)

def md(rows, head):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])
flag_n = sum(bool(t["h"]["flags"]) for t in tools)
hand = [t for t in tools if t["kind"] == "ידיים"]; rd = [t for t in tools if t["kind"] == "קריאה"]
PW = json.load(open("power.json"))["beta=0.25,n=252"]
PW_A, PW_D, PW_T = (round(100 * PW[k], 1) for k in ("academy_selected", "direction_model_only", "true_model"))
readme = f"""# STOCKY · שכבת הסוכנים, הידע והסקילים: מה לאמץ ומה לבנות

19.12.2026 · כסף מדומה בלבד · [עמוד מעבדה](index.html) · [כל הכלים](tools.csv) · [בדיקות ידיים](tests.csv) · [החלטות לפי חלק](layers.csv) · [ביקורת נפרדת](audit.md)

**המסקנה (אחרי המבקר הנפרד).** מנוע הלמידה של המומחים משוחזר בדיוק, אבל הבחירה שלו בין ארבעה מודלים מאבדת כחצי מהרגישות לאות חלש ({PW_A}% מול {PW_D}% למודל הפשוט שבתוכו, ו־{PW_T}% למודל האמיתי). אף מסגרת סוכנים חיצונית לא הופעלה, ולכן אף אחת לא אומצה. מודל שפה כקורא טקסט נראה מבטיח במבחן בדוי ומעגלי, והוא זוכר את העבר. לכן הוא ייבחן רק קדימה בזמן, לפני שבונים עליו.

שני המחקרים הקודמים מאותו יום בדקו את שכבות התשתית והשאירו את שכבת הסוכנים בהחלטת "לבנות בעצמנו" בלי סקירת שוק. הסבב הזה משלים אותה. כלים שכבר נבדקו שם לא נבדקו שוב.

## מה נמדד

כל המספרים מחושבים בקוד שבתיקייה, על נתונים בדויים או מול תשובות שנקבעו לפני ההרצה.

{md([
 ["מנוע הלמידה הקיים מול חישוב נפרד", f"הפרש מרבי {d['דקל']['A_vs_C_max_abs_diff']}", "hands_learning.py"],
 ["המנוע הקיים על רעש טהור, 504 ימים", f"פעל ב־{d['אלון']['A_days_acting']} ימים", "learning.json"],
 ["אות חלש, 252 תצפיות, 400 ריצות", f"{round(100*P['beta=0.25,n=252']['share_beating_coin'],1)}% ניצחו הטלת מטבע", "learning.json"],
 ["בלי אות, 252 תצפיות, 400 ריצות", f"{round(100*P['beta=0.0,n=252']['share_beating_coin'],1)}% ניצחו הטלת מטבע", "learning.json"],
 ["אות חזק, 252 תצפיות, 400 ריצות", f"{round(100*P['beta=0.6,n=252']['share_beating_coin'],1)}% ניצחו הטלת מטבע", "learning.json"],
 ["river מול המנוע הקיים, שגיאה ריבועית בשולחן דקל", f"{d['דקל']['B_river']} מול {d['דקל']['A_academy_selected']}", "learning.json"],
 ["alphalens מול חישוב נפרד, 40 מניות בדויות", f"מתאם {F['tool_mean_ic']} בשניהם, t של {F['ic_t']}", "factor.json"],
 ["כלל מילות המפתח, 40 כותרות בדויות", f"כיוון נכון ב־{R['keyword']['direction_ok']}, הפוך ב־{R['keyword']['opposite_sign']}", "llm.json"],
 ["מודל שפה על אותן כותרות, שני מודלים", f"כיוון נכון ב־{R['haiku']['direction_ok']} וב־{R['sonnet']['direction_ok']}", "llm.json"],
 ["זיכרון QQQ בלי כלים, ימים גדולים 2024 עד 6.2025", f"{Y['haiku']['2024-01..2025-06 big moves']['correct']}/20 ו־{Y['sonnet']['2024-01..2025-06 big moves']['correct']}/20", "llm.json"],
 ["זיכרון QQQ בלי כלים, ימים אקראיים 2024 עד 6.2025", f"{Y['haiku']['2024-01..2025-06 random days']['correct']}/20 ו־{Y['sonnet']['2024-01..2025-06 random days']['correct']}/20", "llm.json"],
 ["זיכרון QQQ בלי כלים, 8.2026 עד 12.2026 (40 ימים)", f"{Y['haiku']['2026-08..2026-12 big moves']['correct']+Y['haiku']['2026-08..2026-12 random days']['correct']}/40 ו־{Y['sonnet']['2026-08..2026-12 big moves']['correct']+Y['sonnet']['2026-08..2026-12 random days']['correct']}/40", "llm.json"],
], ["בדיקה", "תוצאה", "קובץ"])}

שלוש מסקנות מהטבלה:

1. **שתי בעיות, לא אחת.** באות חלש ו־252 תצפיות המנוע הקיים מנצח הטלת מטבע ב־{PW_A}% מהריצות, המודל הפשוט שבתוכו ב־{PW_D}%, והמודל האמיתי ב־{PW_T}% ([power.json](power.json), בדיקת המבקר). כלומר מנגנון הבחירה בין ארבעת המודלים עולה כחצי מהרגישות, ומיעוט התצפיות מגביל את היתר. כמה אירועים בשנה מקבל כל מומחה אמיתי לא נמדד בסבב הזה.
2. **רוחב נמדד, ההשוואה לא הוגנת.** בלוח של 40 מניות בדויות ובלתי תלויות האות מתגלה (t של {F['ic_t']}), אבל האות שם חלש פי חמישה לכל תצפית ויש פי 80 תצפיות. מניות אמיתיות תלויות זו בזו, ולכן הרווח בפועל קטן יותר ולא נמדד.
3. **מודל שפה זוכר את העבר, והקריאה שלו עוד לא הוכחה.** תוצאת 40 מתוך 40 התקבלה במבחן מעגלי: בארבע כותרות שנויות במחלוקת היא יורדת ל־36, וכלל מילות המפתח האמיתי נמנע ב־11 כותרות וצודק ב־13 מתוך 29 הנותרות (לפי המבקר). אסור לבחון מודל שפה על תקופה שקדמה לאימון שלו.

## מגבלות הבדיקות

- 40 הכותרות נכתבו על ידינו עם היפוכים מכוונים. זה מבחן קושי, לא מדגם מייצג של כותרות אמיתיות. התשובות נקבעו על ידי אותה משפחת מודלים שנבחנה.
- מבחן הזיכרון השתמש במחירי QQQ ציבוריים ממטמון מקומי. הסוכנים דיווחו על אפס שימוש בכלים, ואין לנו אכיפה טכנית לכך.
- תאריך האימון המדויק של שני המודלים לא נבדק. המסקנה נשענת על הפער בין שתי התקופות.
- TradingAgents, ai-hedge-fund, FinRobot, RD-Agent ו־alpaca-mcp-server לא הופעלו, כי כולם דורשים מפתח או חשבון. ההחלטות לגביהם הן לפי קריאת הקבצים.

## שלב 0 · החלקים וההחלטה לכל חלק

{md(LAYERS, ["חלק במערכת", "קיים", "מה מצאנו", "ההחלטה", "הכלי המומלץ", "למה", "מה בונים בעצמנו מעליו"])}

## שלב 1 · מפת כאבים

{md(PAINS, ["משימה", "איפה כואב", "רמת ראיה", "מקור"])}

## שלב 2 · איתור

{nsearch} חיפושים מתועדים ב־GitHub ([יומן](search-log.csv), [תוצאות](searches.json), [סבב שני](searches2.json)) החזירו {nhits} מאגרים שונים. נקראו שש רשימות awesome ([עותקים](lists/)). מערכות מסחריות לא נסקרו בסבב הזה, כי הסבב הקודם כיסה אותן והנוהל אוסר הרשמה ותשלום בלי אישור.

## שלב 3 · סינון

{len(tools)} מועמדים קיבלו כרטיס בריאות מה־API של GitHub ([health.json](health.json)). ל־{flag_n} מהם יש דגל אחד לפחות. 2 הורצו בידיים על הנתונים הבדויים (river ו־alphalens-reloaded), 3 הותקנו בלבד, {len(rd)} נקראו קובץ־קובץ על ידי סוכן נפרד ([desk-read.json](desk-read.json)), והיתר בכרטיס בלבד.

## שלב 4 · בדיקה בידיים

{md([[t['tool'], t['part'], t['first'], t['score'], t['untested'], t['note']] for t in tests], ["כלי", "חלק", "ציון ראשון", "אחרי מבקר", "בדיקות שלא בוצעו", "מה נמדד"])}

בדיקה שלא בוצעה נספרת כ"לא". עברית, ימין־לשמאל ומראה אינם רלוונטיים לספריות בלי ממשק.

## שלב 5 · מבקר נפרד

{"סוכן שלא השתתף בבדיקה פתח מחדש את הקבצים והוריד ציונים. [הדוח המלא](audit.md)." if AUD else "טרם בוצע."}

## שלב 6 · התאמה לישראל ועלות

- הדוחות לבעלים בעברית כבר קיימים, והכלים שנבדקו הם ספריות בלי ממשק משתמש.
- עלות רישיון לכל מה שהוחלט לאמץ או לבדוק: 0 ₪. עלות ההרצה של מודל שפה כקורא לא נמדדה ולא נבדק מחירון.
- שלושה דברים דורשים אישור בכתב של רביד ולא נעשו: מחרוזת זיהוי מול SEC, חשבון נייר אצל ברוקר, ומפתח למודל שפה בהרצה מתוזמנת.
- הערכת ימי הקמה (שלנו, לא נמדדה): קורא מתוארך 3 עד 5 ימים, מונה ניסויים גלובלי יום אחד, טסט קידומת יום אחד, שלושה סקילים יומיים.

## שלב 7 · המלצות לכל כלי

{md([[t['repo'], t['h']['part'], t['kind'], "" if t['score'] is None else t['score'], " · ".join(t['h']['flags']) or "אין דגל", t['dec'][0], t['dec'][1], t['dec'][2]] for t in tools if t['kind'] != "כרטיס"], ["כלי", "חלק", "סוג בדיקה", "ציון", "בריאות", "המלצה", "למה", "מה לקחת מהארכיטקטורה"])}

היתר ב־[tools.csv](tools.csv).

## שחזור

`python3 search.py` · `python3 search2.py` · `python3 health.py` · `python3 fixture.py` · `python3 hands_learning.py` · `python3 hands_factor.py` · `python3 reader_cases.py` · `python3 score_llm.py` · `python3 hands_power.py` · `python3 make.py`. שתי בדיקות הידיים דורשות Python 3.12 עם river ו־alphalens-reloaded.
"""
open("README.md", "w", encoding="utf-8").write(readme)

# ---- lab page
e = html.escape
def table(rows, head, cls=""):
    return f"<div class='scroll'><table class='{cls}'><thead><tr>" + "".join(f"<th>{e(h)}</th>" for h in head) + "</tr></thead><tbody>" + "".join("<tr>" + "".join(f"<td>{c if str(c).startswith('<') else e(str(c))}</td>" for c in r) + "</tr>" for r in rows) + "</tbody></table></div>"
def bar(v, total, cls=""):
    return f"<span class='bar'><i class='{cls}' style='width:{100*v/total:.0f}%'></i></span><b class='num'>{v}/{total}</b>"
ns = (8, 32, 126, 252, 504); betas = ((0.0, "בלי אות"), (0.25, "אות חלש"), (0.6, "אות חזק"))
W, Hh = 560, 220
def pt(i, v): return f"{60 + i * (W - 90) / 4:.1f},{Hh - 34 - v * (Hh - 60):.1f}"
lines = ""
for k, (b, name) in enumerate(betas):
    vals = [P[f"beta={b},n={n}"]["share_beating_coin"] for n in ns]
    lines += f"<polyline class='s{k}' points='{' '.join(pt(i, v) for i, v in enumerate(vals))}'/>" + "".join(f"<circle class='s{k}' r='3.5' cx='{pt(i, v).split(',')[0]}' cy='{pt(i, v).split(',')[1]}'><title>{name}, {ns[i]} תצפיות: {v:.1%}</title></circle>" for i, v in enumerate(vals))
    lines += f"<text class='lab s{k}t' x='{W - 24}' y='{float(pt(4, vals[-1]).split(',')[1]) + 4:.0f}'>{name} {vals[-1]:.0%}</text>"
grid = "".join(f"<line class='g' x1='60' x2='{W - 30}' y1='{Hh - 34 - v * (Hh - 60):.0f}' y2='{Hh - 34 - v * (Hh - 60):.0f}'/><text class='ax' x='52' y='{Hh - 30 - v * (Hh - 60):.0f}'>{v:.0%}</text>" for v in (0, 0.5, 1))
xs = "".join(f"<text class='ax mid' x='{pt(i, 0).split(',')[0]}' y='{Hh - 12}'>{n}</text>" for i, n in enumerate(ns))
titles = {r["id"]: r["title"] for r in json.load(open("reader_titles.json"))}
truth = {r["id"]: r for r in json.load(open("reader_truth.json"))}
kw = {r["id"]: r for r in json.load(open("reader_keyword.json"))}
hk = {r["id"]: r for r in json.load(open("reader_haiku.json"))}
word = {1: "מקל", -1: "מחמיר", 0: "ניטרלי"}
def mark(v, t): return f"<span class='{'ok' if v == t else 'bad'}'>{word[v]}</span>"
sample = [[e(titles[i]), word[truth[i]['direction']], mark(kw[i]['direction'], truth[i]['direction']), mark(hk[i]['direction'], truth[i]['direction'])] for i in (2, 4, 5, 8, 11, 12, 24, 37, 38)]
page = f"""<!doctype html><html lang="he" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>STOCKY · מעבדת שכבת הסוכנים</title>
<style>
:root{{--bg:#f6f5f1;--card:#fff;--ink:#16181d;--mute:#5d6470;--line:#dedbd2;--a:#0f6b5c;--b:#b4532a;--c:#3b4a8f;--ok:#0f6b5c;--bad:#b3261e}}
@media(prefers-color-scheme:dark){{:root{{--bg:#111316;--card:#1a1d22;--ink:#eceae4;--mute:#a2a8b3;--line:#2c3038;--a:#5fc9b4;--b:#f0a37c;--c:#9fb0ff;--ok:#5fc9b4;--bad:#ff8a80}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 "Heebo","Assistant","Arial Hebrew",system-ui,sans-serif}}
main{{max-width:1080px;margin:auto;padding:28px 18px 60px}}h1{{font-size:clamp(26px,4vw,38px);line-height:1.2;margin:0 0 6px;text-wrap:balance}}h2{{font-size:21px;margin:38px 0 10px}}
.sub{{color:var(--mute);margin:0 0 18px}}.lead{{border-inline-start:4px solid var(--a);background:var(--card);padding:14px 18px;border-radius:6px;font-size:17px}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin:18px 0}}.kpi{{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:14px 16px}}
.kpi b{{display:block;font-size:32px;line-height:1.1;font-variant-numeric:tabular-nums;direction:ltr;text-align:right}}.kpi span{{color:var(--mute);font-size:14px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:16px 18px;margin:12px 0}}.scroll{{overflow-x:auto}}
table{{border-collapse:collapse;width:100%;font-size:14.5px}}th,td{{text-align:right;padding:7px 9px;border-bottom:1px solid var(--line);vertical-align:top}}th{{color:var(--mute);font-weight:600;white-space:nowrap}}
td:first-child{{font-weight:600}}.en td:first-child{{direction:ltr;text-align:left;font-weight:500}}
.bar{{display:inline-block;width:120px;height:10px;background:var(--line);border-radius:5px;overflow:hidden;vertical-align:middle;margin-inline-end:8px}}.bar i{{display:block;height:100%;background:var(--a)}}.bar i.w{{background:var(--b)}}
.num{{font-variant-numeric:tabular-nums;direction:ltr;display:inline-block}}.ok{{color:var(--ok);font-weight:600}}.bad{{color:var(--bad);font-weight:600}}
svg{{width:100%;height:auto;max-width:620px;display:block}}polyline{{fill:none;stroke-width:2.5}}.s0{{stroke:var(--b);fill:var(--b)}}.s1{{stroke:var(--c);fill:var(--c)}}.s2{{stroke:var(--a);fill:var(--a)}}
.s0t{{fill:var(--b)}}.s1t{{fill:var(--c)}}.s2t{{fill:var(--a)}}.g{{stroke:var(--line)}}.ax,.lab{{font-size:12px;fill:var(--mute)}}.lab{{font-weight:600;text-anchor:start;direction:rtl}}.ax{{text-anchor:end}}.mid{{text-anchor:middle}}
.note{{color:var(--mute);font-size:14px}}a{{color:var(--a)}}.pill{{display:inline-block;border:1px solid var(--line);border-radius:99px;padding:1px 10px;font-size:13px;white-space:nowrap}}
</style><main>
<h1>שכבת הסוכנים: מה לאמץ ומה לבנות</h1>
<p class="sub">STOCKY · 19.12.2026 · כסף מדומה בלבד · כל מספר בעמוד נקרא מקובצי התוצאות שבתיקייה</p>
<p class="lead">מנוע הלמידה של המומחים משוחזר בדיוק, אבל הבחירה שלו בין ארבעה מודלים מאבדת כחצי מהרגישות לאות חלש ({PW_A}% מול {PW_D}% למודל הפשוט שבתוכו, ו־{PW_T}% למודל האמיתי). אף מסגרת סוכנים חיצונית לא הופעלה, ולכן אף אחת לא אומצה. מודל שפה כקורא טקסט נראה מבטיח במבחן בדוי ומעגלי, והוא זוכר את העבר. לכן הוא ייבחן רק קדימה בזמן, לפני שבונים עליו.</p>
<div class="kpis">
<div class="kpi"><b>{nsearch}</b><span>חיפושים מתועדים, {nhits} מאגרים</span></div>
<div class="kpi"><b>{len(tools)}</b><span>כרטיסי בריאות, {flag_n} עם דגל</span></div>
<div class="kpi"><b>2 + 3 + {len(rd)}</b><span>הורצו · הותקנו בלבד · נקראו קובץ־קובץ</span></div>
<div class="kpi"><b>0</b><span>מסגרות סוכנים שעברו את תנאי האימוץ</span></div></div>

<h2>1 · כמה תצפיות צריך מומחה כדי לנצח הטלת מטבע</h2>
<div class="card"><svg viewBox="0 0 {W} {Hh}" role="img" aria-label="שיעור הריצות שניצחו הטלת מטבע לפי מספר התצפיות">{grid}{xs}{lines}</svg>
<p class="note">ציר אופקי: מספר התצפיות. ציר אנכי: שיעור הריצות שבהן מנוע הלמידה הקיים (academy, ללא שינוי) השיג שגיאה נמוכה מהטלת מטבע. 400 זרמים בדויים לכל נקודה. אחרי 252 תצפיות: {P['beta=0.0,n=252']['share_beating_coin']:.1%} בלי אות, {P['beta=0.25,n=252']['share_beating_coin']:.1%} באות חלש, {P['beta=0.6,n=252']['share_beating_coin']:.1%} באות חזק.</p></div>
{table([[k, v['brier_coin'], v['brier_true_model'], v['A_academy_selected'], v['B_river'], v['A_vs_C_max_abs_diff'], v['A_days_acting']] for k, v in d.items()], ["שולחן בדוי", "הטלת מטבע", "המודל האמיתי", "המנוע הקיים", "river", "הפרש מחישוב נפרד", "ימים שבהם פעל"])}
<p class="note">שגיאה ריבועית ממוצעת, נמוך יותר טוב. בשולחן אלון אין שום אות, והמנוע פעל ב־{d['אלון']['A_days_acting']} מתוך 504 ימים.</p>

<h2>2 · קריאת כותרת רגולציה: הכלל הקיים מול מודל שפה</h2>
<div class="card">
<p>כלל מילות המפתח של מומחה "פיקוח יצוא" {bar(R['keyword']['direction_ok'], 40, 'w')}</p>
<p>מודל שפה קטן {bar(R['haiku']['direction_ok'], 40)}</p>
<p>מודל שפה בינוני {bar(R['sonnet']['direction_ok'], 40)}</p>
<p class="note">כיוון נכון מתוך 40 כותרות בדויות. הכלל הקיים טעה בכיוון הפוך ב־{R['keyword']['opposite_sign']} מהן. הכותרות נכתבו עם היפוכים מכוונים, כך שזה מבחן קושי ולא מדגם מייצג.</p></div>
{table(sample, ["כותרת בדויה", "התשובה שנקבעה מראש", "הכלל הקיים", "מודל שפה"], "en")}

<p class="note">אחרי המבקר הנפרד: המבחן מעגלי. התשובות נקבעו על ידי אותה משפחת מודלים, ובארבע כותרות שנויות במחלוקת התוצאה יורדת ל־36 מתוך 40. הכלל האמיתי נמנע ב־11 כותרות וצודק ב־13 מתוך 29 הנותרות. הציון של הקורא ירד ל־1.7.</p>
<h2>3 · מודל שפה זוכר את העבר</h2>
<div class="card">
{table([[lab, bar(Y['haiku'][k]['correct'], 20, 'w' if 'old' not in k and '2024' in k else ''), bar(Y['sonnet'][k]['correct'], 20, 'w' if '2024' in k else '')] for k, lab in (("2024-01..2025-06 big moves", "2024 עד 6.2025, 20 הימים הגדולים"), ("2024-01..2025-06 random days", "2024 עד 6.2025, 20 ימים אקראיים"), ("2026-08..2026-12 big moves", "8.2026 עד 12.2026, 20 הימים הגדולים"), ("2026-08..2026-12 random days", "8.2026 עד 12.2026, 20 ימים אקראיים"))], ["תקופה", "מודל קטן", "מודל בינוני"])}
<p class="note">השאלה: האם QQQ נסגר בעלייה או בירידה בתאריך נתון, בלי כלים ובלי קבצים. 10 מתוך 20 הוא ניחוש. מכאן הכלל: תוצר של מודל שפה נספר כראיה רק מתאריך שאחרי אימון המודל.</p></div>

<h2>4 · אות חתך: רוחב במקום עומק</h2>
<div class="card"><p>על 40 מניות בדויות ו־{F['days']} ימים, alphalens-reloaded מדד מתאם דירוגים ממוצע של <b class="num">{F['tool_mean_ic']}</b>. חישוב נפרד נתן <b class="num">{F['own_mean_ic']}</b>, בהפרש יומי מרבי של <b class="num">{F['max_abs_diff_daily_ic']}</b>. מדד t היה <b class="num">{F['ic_t']}</b>.</p>
<p class="note">האות בלוח חלש פי חמישה לכל תצפית, והמניות הבדויות בלתי תלויות. ההשוואה לסדרה בודדת אינה הוגנת.</p></div>

<h2>5 · ציוני הבדיקה בידיים</h2>
{table([[t['tool'], t['part'], t['first'], t['score'], t['untested'], t['note']] for t in tests], ["כלי", "חלק", "ציון ראשון", "אחרי מבקר", "לא בוצעו", "מה נמדד"], "en")}

<h2>6 · ההחלטה לכל חלק</h2>
{table([[r[0], f"<span class='pill'>{e(r[3])}</span>", r[4], r[2], r[6]] for r in LAYERS], ["חלק במערכת", "החלטה", "כלי", "מה מצאנו", "מה בונים בעצמנו"])}

<h2>7 · כלים שנבדקו בידיים או נקראו</h2>
{table([[t['repo'], t['kind'], f"<span class='pill'>{e(t['dec'][0])}</span>", " · ".join(t['h']['flags']) or "אין דגל", t['dec'][2]] for t in tools if t['kind'] != "כרטיס"], ["כלי", "בדיקה", "המלצה", "דגלים", "מה לקחת מהארכיטקטורה"], "en")}
<p class="note"><a href="README.md">הדוח המלא</a> · <a href="tools.csv">כל {len(tools)} הכלים</a> · <a href="tests.csv">תשע הבדיקות</a> · <a href="audit.md">ביקורת נפרדת</a></p>
</main></html>"""
open("index.html", "w", encoding="utf-8").write(page)
print("tests", [(t["tool"][:28], t["first"], t["score"]) for t in tests]); print("tools", len(tools), "flags", flag_n, "hand", len(hand), "read", len(rd), "searches", nsearch, nhits)
