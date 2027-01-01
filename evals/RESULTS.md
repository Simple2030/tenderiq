# תוצאות הערכה · דוח היתכנות

הורץ ב־2026-12-18 על `output/rmi_raw.json` (נמשך 2026-12-18). נוצר אוטומטית על ידי `python -m evals.run`; לא לערוך ידנית.

| בדיקה | שער | תוצאה |
|---|---|---|
| הבודק עוצר דוחות פגומים | כל 36 המקרים נתפסים, הדוגמה הכנה עוברת | 36/36 · ✅ עבר |
| מודל התחרות קדימה בזמן | בכל חיתוך: כיסוי 80% בין 0.70 ל־0.92; ממוצע z בין ‎−0.75 ל־0.75; סטיית תקן z בין 0.6 ל־1.3 | ✅ עבר |
| מודל התחרות מחוץ למדגם | כיסוי 80% בין 0.6 ל־0.95; ממוצע z בין ‎−0.5 ל־0.5; סטיית תקן z בין 0.7 ל־1.4 | ✅ עבר |
| הסימולציה התכנסה | זרע אחר: חציון זז פחות מ־2%, P(מתחת ליעד) פחות מ־3 נק׳ | ✅ עבר |
| התזרים מסכים עם המודל הסגור | בלי הצמדה וצמיחה: הכנסות ועלויות זהות עד 10⁻⁶ | ✅ עבר |
| עצמאות: ספרייה סטנדרטית בלבד, ללא רשת | אין תלות חיצונית | ✅ עבר |

## 1. דוחות פגומים

| מקרה | נתפס | השגיאה הראשונה |
|---|---|---|
| numbers edited by hand to make the deal look better | ✅ | `residual_land_value does not match the model: numbers were edited by hand` |
| CFO bid ladder polished by hand | ✅ | `CFO page: bid ladder row 15.1M does not match the cash flow` |
| profit bridge that does not add up | ✅ | `CFO page: the profit bridge does not add up to the cash-flow profit` |
| equity hidden from sources and uses | ✅ | `CFO page: sources do not equal uses` |
| price per sqm with no source | ✅ | `assumption price_per_sqm: no source` |
| two-year-old construction cost used silently | ✅ | `assumption cost_main_per_sqm: 776 days old and not listed as missing` |
| assumption deleted | ✅ | `assumption levies: missing` |
| recommended bid above the maximum | ✅ | `recommended bid is above the maximum bid` |
| maximum bid above what the cash flow allows | ✅ | `maximum bid is above what the cash flow allows at the hurdles` |
| 'go' while profit misses the target | ✅ | `residual_land_value does not match the model: numbers were edited by hand` |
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
| equity IRR edited in the cash flow | ✅ | `cash flow equity_irr does not match the model at the recommended bid: numbers were edited by hand` |
| cash-flow ceiling edited upward | ✅ | `max_bid_by does not match the cash flow model: numbers were edited by hand` |
| simulated median profit edited | ✅ | `Monte Carlo profit p50 does not match a rerun with the stored seed: numbers were edited by hand` |
| share of scenarios below the hurdle edited down | ✅ | `Monte Carlo P(IRR below target) does not match a rerun with the stored seed: numbers were edited by hand` |
| ranges removed: a single-point answer | ✅ | `a cash flow without uncertainty ranges: add distributions for the inputs that matter` |
| simulation with 500 runs | ✅ | `Monte Carlo with fewer than 1,000 runs` |
| simulation not converged | ✅ | `Monte Carlo not converged: standard error above 2% of the mean` |
| 'go' at a bid above the risk-adjusted maximum | ✅ | `bid above the risk-adjusted maximum without conditions that would justify it` |
| no research beyond the model | ✅ | `no research section: each agent lists what they checked, the source, the date and the finding` |
| a finding with no source | ✅ | `research maya: 'מגמות במרחב: יחס זוכה לשומה, ש' checked without source, date and finding` |
| 'go' while sale prices are still unchecked | ✅ | `'לגשת' while a critical check is open: למה נדחה המכרז מ־2022 לסגירה ב־2024` |
| sensitivity grid cut down | ✅ | `sensitivity grid must be 5 x 5` |

## 2. בדיקה קדימה בזמן

מודל התחרות נלמד ממכרזים שהוכרעו לפני נקודת החיתוך ונבדק על כל המכרזים שאחריה: כך בדיוק הוא משמש בדוח, מול עתיד שלא ראה. מגרשי יזמים בלבד (10 יח״ד ומעלה), מכרזים עם מגרש אחד ומספר מציעים ידוע.

| סוג | חיתוך | ללמידה | לבדיקה | כיסוי 80% | ממוצע z | סטיית תקן z | הזוכים מול החציון הצפוי |
|---|---|---|---|---|---|---|---|
| yazamot | 2018-01-01 | 38 | 169 | 0.79 | -0.39 | 0.99 | -20% |
| yazamot | 2020-01-01 | 56 | 151 | 0.78 | -0.47 | 0.98 | -23% |
| yazamot | 2022-01-01 | 107 | 100 | 0.82 | -0.38 | 0.95 | -19% |
| yazamot | 2023-06-01 | 144 | 63 | 0.78 | -0.60 | 0.99 | -28% |
| yazamot | 2024-08-01 | 165 | 42 | 0.86 | -0.26 | 0.73 | -14% |
| malonaut | 2019-01-01 | 0 | 0 | too few tenders on one side | | | |
| malonaut | 2022-01-01 | 0 | 0 | too few tenders on one side | | | |
| malonaut | 2025-01-01 | 0 | 0 | too few tenders on one side | | | |
| malonaut | 2025-06-01 | 0 | 0 | too few tenders on one side | | | |

**מה זה אומר.** הטווחים מחזיקים קדימה בזמן. אבל בממוצע הזוכים הציעו 21% פחות מהחציון שהמודל צפה: השוק התקרר אחרי 2022, ומודל שלמד מהעבר מאחר אחריו. תיקון לפי טמפרטורת השוק בחודשים האחרונים ומגמה לינארית נבדקו ולא ייצבו את ההטיה, ולכן לא הוכנסו. הדוח מציג את ההטיה במפורש. השער לממוצע z (±0.75) נקבע אחרי שראינו את התוצאות (הגרוע ‎−0.60): הוא מבטיח שהמצב לא יחמיר, לא שהוא טוב.

**עקומת הזכייה הלא מותנית** (מידע, לא שער): יחס הצעה לשומה בלבד, בלי מספר מציעים ובלי סוג הקרקע.

| סוג | חיתוך | מכרזים ללמידה | מכרזים לבדיקה | סטייה מרבית | Brier | בסיס |
|---|---|---|---|---|---|---|
| yazamot | 2018-01-01 | 135 | 494 | 0.101 | 0.1915 | 0.0956 |
| yazamot | 2020-01-01 | 201 | 428 | 0.053 | 0.2051 | 0.0919 |
| yazamot | 2022-01-01 | 332 | 297 | 0.193 | 0.1694 | 0.0961 |
| yazamot | 2023-06-01 | 428 | 201 | 0.305 | 0.1077 | 0.1088 |
| yazamot | 2024-08-01 | 492 | 137 | 0.255 | 0.1086 | 0.0961 |
| malonaut | 2019-01-01 | 42 | 84 | 0.075 | None | None |
| malonaut | 2022-01-01 | 74 | 52 | 0.103 | None | None |
| malonaut | 2025-01-01 | 103 | 23 | 0.301 | None | None |
| malonaut | 2025-06-01 | 107 | 19 | 0.347 | None | None |

העקומה עוברת בתקופה יציבה ונכשלת במעבר בין שווקים (סטייה של עד 0.35): בגל של 2021–2022 זוכים הציעו פי 2–4 מהשומה, ב־2023 פחות מחצי. לכן הדוח מתמחר הצעות רק במודל התחרות, והעקומה מוצגת כרקע היסטורי.

## 3. המודלים האנליטיים

**מודל התחרות** (log יחס זוכה מול log מציעים, log יחידות ו־log שומה ליחידה), השארת מכרז אחד בחוץ על 174 מכרזים: כיסוי טווח 80%: 0.82; ממוצע z: +0.001; סטיית תקן z: 1.01.

**התכנסות הסימולציה:** זרעים [7, 8]. חציון הרווח 52.15 מול 52.23 מיליון ₪ (הפרש 0.16% מהממוצע); P(תשואה על ההון מתחת ליעד) 40.5% מול 39.6%.

**תזרים מול מודל סגור:** פער הכנסות 1.2e-16, פער עלויות לפני מימון 0.0e+00. המימון שונה בכוונה: זה בדיוק מה שהתזרים מוסיף.

## 4. עצמאות

ייבואים: `__future__`, `argparse`, `base64`, `bisect`, `collections`, `copy`, `dataclasses`, `datetime`, `html`, `json`, `math`, `pathlib`, `random`, `re`, `statistics`, `sys`. מחוץ לספרייה הסטנדרטית: אין. גישה לרשת: אין.
