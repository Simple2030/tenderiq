from pathlib import Path
import json, html, csv

r = json.load(open("monthly.json"))
keys = list(r["summary"])
names = [
    "פיגור אחרי מובילה",
    "פיגור עם סינון עלות",
    "פער בין מניות",
    "פער עם סינון עלות",
    "לחץ קנייה",
    "לחץ עם סינון עלות",
    "שילוב אותות",
    "שילוב עם סינון עלות",
    "QQQ קנייה ומכירה חוזרת",
    "QQQ התאמת חשיפה",
    "התאוששות מירידה",
    "פריצה עם נפח",
]


def table(rows):
    return (
        "<div><table>"
        + "".join(
            "<tr>" + "".join(f"<{t}>{html.escape(str(c))}</{t}>" for c in row) + "</tr>"
            for i, row in enumerate(rows)
            for t in ["td" if i else "th"]
        )
        + "</table></div>"
    )


grid = [
    [
        "שיטה",
        "סבבים או התאמות",
        "ממוצע ביום",
        "ברוטו",
        "נטו",
        "עלות כפולה",
        "ירידה משיא",
        "t יומי",
        "מילוי חסר",
    ]
]


def fmt(p):
    return f"{p:+.2f}%"


for k, n in zip(keys, names, strict=True):
    x = r["summary"][k]
    grid.append(
        [
            n,
            x["n"],
            round(x["mean"], 2),
            *[fmt(x[v]) for v in ("gross", "net", "double")],
            fmt(-x["dd"]),
            round(x["t"], 2) if x["t"] else "—",
            x["miss"],
        ]
    )
trades = [["יום", "חלונות", "התאוששות", "נטו", "פריצה", "נטו", "שילוב עם סינון", "נטו"]]
for d in r["days"]:
    line = [d["day"], d["windows"]]
    for k in ["rebound-v1", "breakout-v1", "agreement_cost"]:
        b = d["books"][k]
        line.extend([b["trades"], fmt(100 * b["r"][1])])
    trades.append(line)
with open("by-day.csv", "w", encoding="utf-8-sig") as f:
    csv.writer(f, lineterminator=chr(10)).writerows(trades)
Path("index.html").write_text(
    """<!doctype html><html dir="rtl" lang="he"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>STOCKY • בדיקת חודש</title>
<style>body{font:17px/1.55 Arial;background:#f4f7f8;color:#143448;margin:4% auto;width:min(95%,1160px)}b,a{color:#007369}header{letter-spacing:3px;border-bottom:1px solid #ccd7da;padding-bottom:14px}p{max-width:84ch}div{overflow:auto;border:1px solid #dce4e8;border-radius:12px;background:white}table{width:100%;border-spacing:0;white-space:nowrap}th,td{padding:11px;text-align:right;border-bottom:1px solid #e8edef}th{background:#17394a;color:white}td:not(:first-child){direction:ltr;font-variant-numeric:tabular-nums}td:nth-child(5){font-weight:bold}tr:last-child,tr:nth-last-child(2){background:#e6f3f0}tr:hover{background:#e6effa}h1{font-size:clamp(28px,4vw,44px);line-height:1.1}</style>
<header><b>STOCKY</b> • 19.11.2026 – 18.12.2026</header><h1>אף שיטה לא עברה את רף 6% נטו</h1><p>שחזור היסטורי בלבד. כל שורה היא חשבון נפרד. אין לסכם עסקאות בין השיטות. שתי השורות האחרונות הן ניסויי תנועה מהירה עם החזקה לעשר דקות. שורת התאמת החשיפה מחזיקה גם בלילה.</p>
<p>יעדי המשתמש לחודש נטו · 6% סביר · 8% הצלחה · 10% מעולה · 15% טירוף</p>"""
    + table(grid)
    + """<p>הסינון הקיים חסם את כל הכניסות בארבע גרסאות המסננות עלויות. השיטות החדשות נוסחו לאחר בחינת החודש ולכן הן בדיקה ראשונית בלבד. ב־16 בדצמבר חסר נר של QQQ. דילגנו על חלונות עם קלט חסר ולא השלמנו מחיר. מספר המילויים החסרים בטבלה נפרד מחלונות שלא היה בהם אות תקין.</p><h2>פעילות יומית מדומה</h2>"""
    + table(trades)
    + """<p><a href="fast.csv">כל הכניסות והיציאות בשתי השיטות המהירות</a> · <a href="daily.csv">יומן השיטות הוותיקות</a> · <a href="monthly.json">נתוני חישוב</a></p></html>"""
)
print(trades[-1], len(keys), len(r["days"]))
