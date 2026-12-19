# STOCKY · חלופות קוד ומסלולים חינמיים · 2026-12-19

מקור ספק שנפתח. היתרון נטען אלא אם נבדק במפורש בטבלת המבחנים. מקף מציין שאין ציון.

| כלי | יתרון | ציון | המלצה | מה כדאי לאמץ או לבחון | נימוק | מקור שנפתח |
|---|---|---|---|---|---|---|
| quantstats | דוח ירידות משיא | 10.0 | לבדוק לעומק | לכלול הון פתיחה בשיא | בקרת הפסד כבר מהחודש הראשון. בעלים אישי | [קישור](https://github.com/ranaroussi/quantstats/blob/d1a214fb906e76f974f45cdccf923b601c67a756/README.md) |
| ffn | השוואת הון סופי להתחלה | 10.0 | יש לנו טוב יותר | בדיקת קצה מול נקודות פתיחה וסיום | הדוח הקיים מחובר כבר ליומן העסקאות | [קישור](https://github.com/pmorissette/ffn/blob/3f2fff14f54281ad594e3e1f5e721540deccecf1/README.md) |
| empyrical-reloaded | שרשור תשואות | 10.0 | לבדוק לעומק | סדרת תשואות נטו לבדיקות בלבד | מתאים כביקורת חיצונית. חשבון אישי | [קישור](https://github.com/stefan-jansen/empyrical-reloaded/blob/b057c73e61a2f782786dd49fedfbe84c68a7a80d/README.md) |
| PyPortfolioOpt | מטריצת תלות | 10.0 | לא לקחת | לציין במפורש תדירות ויחידות | אותו חישוב כמו skfolio ופחות פעילות לאחרונה | [קישור](https://github.com/PyPortfolio/PyPortfolioOpt/blob/a6638d2e06dae6f444fd022cfd4b3c528902a85b/README.md) |
| TA-Lib | ממוצע נע | 10.0 | לקחת | להגן על חלון ללא היסטוריה מספיקה | ממשק חישוב חוזר בארגון פעיל | [קישור](https://github.com/TA-Lib/ta-lib-python/blob/47f855c53b4174350a369e3bc4722f15a888ed29/README.md) |
| skfolio | שונות משותפת | 10.0 | לקחת | מטריצה לפי תאריך חיתוך, בתחילה רק במעקב | מודד תנועה משותפת מעבר לציון נפרד לכל אסטרטגיה | [קישור](https://github.com/skfolio/skfolio/blob/fbd426f8b428ed7323be4921a704efdc071473be/README.rst) |
| pyfolio-reloaded | ניתוח התפלגות | — | לבדוק לעומק | עמוד חריגות נפרד | אפשר להרחיב אבחון זנבות | [קישור](https://github.com/stefan-jansen/pyfolio-reloaded/blob/fa1fee0112ac3e55272cc40e5346eb540ea574f6/README.md) |
| pyfolio | דוח ביצועים ותיק | — | לא לקחת | מבנה פרקי הדוח | יש גרסה מתוחזקת יותר באותה משפחה | [קישור](https://github.com/quantopian/pyfolio/blob/4b901f6d73aa02ceb6d04b7d83502e5c6f2e81aa/README.md) |
| QuantInvestStrats | השוואת אסטרטגיות | — | לבדוק לעומק | תבנית ניסוי אחידה | מגוון שיטות דורש בקרת ריבוי ניסויים | [קישור](https://github.com/ArturSepp/QuantInvestStrats/blob/796882fb4108e366f102adfb8bd0d0866cbe49e0/README.md) |
| backtesting.py | מנוע מצומצם | — | לא לקחת | ממשק אסטרטגיה קצר | חפיפה ומגבלות הפצה דורשות בירור | [קישור](https://github.com/kernc/backtesting.py/blob/ca2e2611621e472542ba90f7243a1fa06a7d7108/README.md) |
| backtrader | אסטרטגיה מונעת אירועים | — | לא לקחת | הפרדת ברוקר מאסטרטגיה | חפיפה ופעילות ישנה | [קישור](https://github.com/mementum/backtrader/blob/b853d7c90b6721476eb5a5ea3135224e33db1f14/README.rst) |
| zipline-reloaded | סימולציה לפי אירוע | — | לבדוק לעומק | אימות סדר אירועים במנוע חיצוני | מועמד להשוואת תזמון | [קישור](https://github.com/stefan-jansen/zipline-reloaded/blob/bdf356fa8af4673a87fa9544d5e2040d826b78d8/README.md) |
| nautilus_trader | מנוע אירועים | — | לבדוק לעומק | יומן אירועים עם מזהים | בדיקת עומק דורשת בידוד מהמסחר ובדיקת התקנה | [קישור](https://github.com/nautechsystems/nautilus_trader/blob/2700cbe859d88d9158021db5547844e4e0b0b964/README.md) |
| hikyuu | מסגרת מחקר כמותית | — | לא לקחת | להפריד מילוי מהחלטה | החלפת מנוע רחבה לצורך נקודתי | [קישור](https://github.com/fasiondog/hikyuu/blob/65c4f06f7b087ac121b170bae9170ab6657a1aca/readme.md) |
| akquant | סימולציה בפייתון | — | לא לקחת | חוזה נתונים אחיד | אין הצדקה למנוע נוסף בשלב זה | [קישור](https://github.com/akfamily/akquant/blob/2157417951e96820738d35b12d1a81beadf19ba3/README.md) |
| ta | חילוץ מאפייני מחיר | — | לא לקחת | קטלוג מאפיינים | חופף לתשתית שנבחרה | [קישור](https://github.com/bukosabino/ta/blob/a890410710a6e483c9ba08da7f3dd5089e4b9dff/README.md) |
| tulipindicators | חישובי C | — | לא לקחת | חתימת קלט אחידה | חפיפה ותחזוקה ישנה | [קישור](https://github.com/TulipCharts/tulipindicators/blob/be18abb13e075ba866898dcc7cb52399603302a6/README.md) |
| pandas-ta-classic | עמודות מחושבות | — | לא לקחת | רישום אורך החימום | מיותר במקביל ל־TA-Lib | [קישור](https://github.com/xgboosted/pandas-ta-classic/blob/3cf432df606a1788592ae4f9b4e24d8e006b8526/README.md) |
| pandas_market_calendars | לוחות בורסה | — | לבדוק לעומק | מבחן פתיחה, חגים ושעון קיץ | מועמד לבקרת ימים קצרים | [קישור](https://github.com/rsheftel/pandas_market_calendars/blob/4d7203ee8f94345d74abd191eca4a066f4dd6d11/README.rst) |
| exchange_calendars | שאילתות חלונות מסחר | — | לבדוק לעומק | אימות דקות פעילות | חלופה ללוח הבורסה | [קישור](https://github.com/gerrymanoim/exchange_calendars/blob/eb6e13dbd430ab3dfc9770d19a419defa99b626f/README.md) |
| hftbacktest | שחזור ספר פקודות | — | לא לקחת | להפריד עיכוב ומקום בתור | חסרים במבחן אירועי עומק מתוזמנים | [קישור](https://github.com/nkaz001/hftbacktest/blob/5f3ec40b2afb764e0fea112f941ed85523ef4e88/README.rst) |
| abides | בורסה רב־סוכנית | — | לא לקחת | תסריטי עומס בדויים | מנגנון רחב וישן למשימה | [קישור](https://github.com/abides-sim/abides/blob/c4bf157678928934417aba6073eb0651aeaf6d15/README.md) |
| HFT-Orderbook | ספר פקודות מוגבלות | — | לבדוק לעומק | תור מחיר וזמן | אפשר לבחון קדימות ללא ברוקר | [קישור](https://github.com/Crypto-toolbox/HFT-Orderbook/blob/50b9583e2beb1856786fc8d674bd5ec72a92f65d/README.md) |
| qstrader | מסגרת אירועים | — | לא לקחת | גבולות מודולים | חפיפה ועדכון ישן | [קישור](https://github.com/quantstart/qstrader/blob/e6d86a3ac3dc507b26e27b1f20c2949a69438ef7/README.md) |
| empyrical | מדדי תשואה | — | לא לקחת | בדיקות השוואה | גרסת ההמשך כבר נבחנה | [קישור](https://github.com/quantopian/empyrical/blob/40f61b4f229df10898d46d08f7b1bdc543c0f99c/README.md) |
| zipline | מנוע אירועים ותיק | — | לא לקחת | סדר שלבי יום | עדיפות לבדיקת גרסת ההמשך | [קישור](https://github.com/quantopian/zipline/blob/014f1fc339dc8b7671d29be2d85ce57d3daec343/README.rst) |
| pyalgotrade | אירועים בפייתון | — | לא לקחת | אירוע לכל עדכון מחיר | המאגר בארכיון | [קישור](https://github.com/gbeced/pyalgotrade/blob/273371c89d361cac58bf28f318cc41086c16b100/README.md) |
| lightweight-charts | גרפי מחיר אינטראקטיביים | — | לבדוק לעומק | סימון טריגרים ועסקאות על ציר זמן | נדרש ייחוס ובדיקת תוויות בעברית | [קישור](https://github.com/tradingview/lightweight-charts/blob/f095ffc364579ae2b218aa84649c341411bc7bac/README.md) |
| great_expectations | כללי אימות | — | לבדוק לעומק | חוזה לשדות חסרים ולכפילויות | יש לבחון עלות הפעלה מול בדיקות מקומיות | [קישור](https://github.com/fivetran/great_expectations/blob/8af0e83b93a538f6a7e6438efdaa892ad2fb4f00/README.md) |
| echarts | תרשימי נתונים | — | לבדוק לעומק | מפת חום לתלות בין תיקים | עשוי להתאים למפת קשרים, דורש מבחן RTL | [קישור](https://github.com/apache/echarts/blob/51b1f214ab522b2737f2833b43a55b42fa219dc2/README.md) |
| TradingView | תרגול בדמו | — | לבדוק לעומק | מנגנון תרגול | זכויות שילוב לא אומתו | [קישור](https://www.tradingview.com/pricing/) |
| TipRanks MCP | תחזיות אנליסטים | — | לבדוק לעומק | תיעוד תאריך תחזית והקפאתה | נדרש חשבון ויש הבדלים בתיאור המכסות | [קישור](https://mcp.tipranks.com/) |