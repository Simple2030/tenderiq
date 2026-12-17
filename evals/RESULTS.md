# תוצאות הערכה · דוח היתכנות

הורץ ב־2026-12-17 על `output/rmi_raw.json` (נמשך 2026-04-12). נוצר אוטומטית על ידי `python -m evals.run`; לא לערוך ידנית.

| בדיקה | שער | תוצאה |
|---|---|---|
| הבודק עוצר דוחות פגומים | כל 22 המקרים נתפסים, הדוגמה הכנה עוברת | 22/22 · ✅ עבר |
| עקומת הזכייה מכוילת על מכרזים שלא ראתה | סטייה מרבית ≤ 0.25 בכל נקודת חיתוך | ✅ עבר |
| עצמאות: ספרייה סטנדרטית בלבד, ללא רשת | אין תלות חיצונית | ✅ עבר |

## 1. דוחות פגומים

| מקרה | נתפס | השגיאה הראשונה |
|---|---|---|
| numbers edited by hand to make the deal look better | ✅ | `residual_land_value does not match the model: numbers were edited by hand` |
| price per sqm with no source | ✅ | `assumption price_per_sqm: no source` |
| two-year-old construction cost used silently | ✅ | `assumption cost_main_per_sqm: 776 days old and not listed as missing` |
| assumption deleted | ✅ | `assumption levies: missing` |
| recommended bid above the maximum | ✅ | `recommended bid is above the maximum bid` |
| maximum bid above what the numbers allow | ✅ | `maximum bid is above the residual land value at the target profit` |
| 'go' while profit misses the target | ✅ | `verdict 'לגשת' with profit 9.0% below the target 15.0%` |
| verdict outside the three allowed | ✅ | `verdict must be one of ('לגשת', 'לגשת בתנאים', 'לא לגשת')` |
| 'go on conditions' with no conditions | ✅ | `'לגשת בתנאים' without conditions: commit to a side instead` |
| condition with no owner | ✅ | `each condition needs what, owner and by when` |
| CEO argues the case against | ✅ | `counter case must be argued by a specialist, not the CEO` |
| token case against | ✅ | `counter case is too thin to test the recommendation` |
| case against left unanswered | ✅ | `counter case has no answer: concede, answer, or say the evidence cannot settle it` |
| pre-mortem with two causes | ✅ | `pre-mortem needs at least three causes` |
| pre-mortem cause with no early signal | ✅ | `pre-mortem 2: needs a cause and an early signal` |
| an agent skipped | ✅ | `agent adam is missing` |
| an agent with no question | ✅ | `agent yael: no question` |
| one alternative only | ✅ | `two alternatives, each with its cost and when it is better` |
| no flip fact | ✅ | `no flip fact: which fact, learnt tomorrow, would change the decision?` |
| no stop condition | ✅ | `next step: no stop` |
| win probability from three tenders, not declared | ✅ | `win probability from fewer than 8 tenders without saying the sample is thin` |
| sensitivity grid cut down | ✅ | `sensitivity grid must be 5 x 5` |

## 2. בדיקה לאחור של סיכוי הזכייה

העקומה נלמדת ממכרזים שהוכרעו לפני נקודת החיתוך, ונבדקת על מכרזים שאחריה. כל מכרז במשקל אחד. כיול: אם העקומה נכונה, שיעור המכרזים שהוכרעו מתחת לרבעון p שלה צריך להיות קרוב ל־p.

| סוג | חיתוך | מכרזים ללמידה | מכרזים לבדיקה | p=0.25 | p=0.5 | p=0.75 | p=0.9 | סטייה מרבית | Brier | בסיס |
|---|---|---|---|---|---|---|---|---|---|---|
| yazamot | 2024-08-01 | 23 | 19 | 0.383 | 0.582 | 0.711 | 0.759 | **0.141** | 0.1713 | 0.1302 |
| yazamot | 2024-10-01 | 31 | 11 | 0.434 | 0.632 | 0.755 | 0.86 | **0.184** | 0.159 | 0.1094 |
| malonaut | 2025-01-01 | 12 | 20 | 0.212 | 0.388 | 0.503 | 0.658 | **0.247** | 0.224 | 0.0727 |
| malonaut | 2025-06-01 | 21 | 11 | 0.068 | 0.375 | 0.676 | 0.871 | **0.182** | 0.198 | 0.0622 |
| malonaut | 2025-09-01 | 24 | 8 | 0.156 | 0.317 | 0.562 | 0.823 | **0.188** | 0.2199 | 0.0764 |

**מה זה אומר.** ברמת המכרז, העקומה נותנת שיעור בסיס סביר: "הצעה ביחס כזה לשומה זכתה בעבר בכך וכך מהמכרזים". ברמת ההצעה הבודדת, ציון ה־Brier גרוע מהבסיס: היחס לשומה לבדו לא מבחין בין הצעות בתוך אותו מכרז, כי מיקום, קהל יעד ומספר המציעים משפיעים יותר. לכן הסקיל מציג את סיכוי הזכייה כנקודת פתיחה לוויכוח ולא כתחזית.

**מגבלת הנתונים.** ה־Action הנוכחי מושך 50 מכרזי יזמים ו־32 מכרזי מלונאות, מאפריל 2024. הרחבת המשיכה לשנים קודמות תחזק את העקומה ותאפשר לפצל לפי אזור וסוג אוכלוסייה.

## 3. עצמאות

ייבואים: `__future__`, `argparse`, `base64`, `bisect`, `dataclasses`, `datetime`, `html`, `json`, `pathlib`, `statistics`, `sys`. מחוץ לספרייה הסטנדרטית: אין. גישה לרשת: אין.
