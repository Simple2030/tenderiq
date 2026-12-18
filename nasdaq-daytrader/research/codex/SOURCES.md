# ספריית המחקר של שמונת המומחים

עודכן ב־18 בדצמבר 2026. לכל תחום שני מחקרים ושני מאגרי עזר. הבחירה מבוססת על התאמה לשאלה, שיטת המחקר וזמינות קוד שניתן לבחון. חלק מהקישורים הם למאמר מלא, אחרים לתקציר או לאתר המחברים. המאגרים כוללים גם ספריות נפוצות וגם קוד שחזור של מחברי מחקר. לא בוצע דירוג אוניברסלי של מומחיות. בדקתי את דפי הפרויקטים והמטא־נתונים ב־GitHub. הקוד במכונה נכתב בנפרד. לא התקנתי את המאגרים ולא העתקתי מהם קוד.

## ריבית ועקום תשואות

[Diebold ו־Li](https://www.sciencedirect.com/science/article/abs/pii/S0304407605000795) מבחינים בין רמה, שיפוע ועקמומיות בעקום. [Common Shocks in Stocks and Bonds](https://www.nber.org/papers/w28184) בוחן מקורות שונים לתנועה משותפת של מניות ואג״ח. נבחנת האפשרות ששינוי בצורה יוסיף מידע מעבר לתזוזה הכוללת. אנו משתמשים בהפרשים בין תשואות ריאליות לשלוש תקופות לפדיון. אין כאן התאמה מלאה של עקום נלסון־סיגל או זיהוי סיבתי של הפתעה מוניטרית.

לעיון בקוד אפשר להשוות את [Nelson Siegel Svensson](https://github.com/luphord/nelson_siegel_svensson) להתאמת עקום ואת [QuantLib](https://github.com/lballabio/QuantLib) לטיפול בתקופות לפדיון. הנתונים מ[משרד האוצר האמריקאי](https://home.treasury.gov/resource-center/data-chart-center/interest-rates). כשיש רק נקודת עשר שנים, הניסוי החדש נמנע מתחזית.

## תנודתיות

[Corsi](https://academic.oup.com/jfec/article-abstract/7/2/174/856522) מציע למדל תנודתיות באופקי זמן שונים. [Bekaert ו־Hoerova](https://www.nber.org/papers/w18995) מפרידים רכיבי תנודתיות וציפיות לסיכון. הניסוי משווה את [VXN](https://cdn.cboe.com/api/global/us_indices/daily_prices/VXN_History.csv) לתנועה של QQQ לפי סגירות בטווחי יום, שבוע וחודש. הפער הגולמי עלול לשקף תקופות מדידה שונות. הוא אינו אומדן טהור של פרמיית סיכון.

[arch](https://github.com/bashtage/arch) מדגים מודלים של תנודתיות מותנית ו־HARX. [statsmodels](https://github.com/statsmodels/statsmodels) משמש נקודת השוואה לאמידה עם תלות סדרתית. במכונה החישוב משתמש בשורש ממוצע ריבועי תשואות לוגריתמיות שנתיות.

## דוחות כספיים

[Bernard ו־Thomas](https://ideas.repec.org/a/bla/joares/v27y1989ip1-36.html) בוחנים את דפוס התשואה אחרי פרסום רווחים. [Jegadeesh ו־Livnat](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=903767) בוחנים שילוב של הפתעות בהכנסות וברווחים. הניסוי משווה צמיחה, רווח תפעולי ושינוי בשולי הרווח של מיקרוסופט. אין נתוני ציפיות אנליסטים בזמן אמת. כל גידול יכול להיות מתומחר מראש.

[EdgarTools](https://github.com/dgunning/edgartools) מדגים עבודה עם דיווחים ו־XBRL. [yfinance](https://github.com/ranaroussi/yfinance) מאפשר לבחון הבדלים בין שדות בדוחות. נתוני השחזור לקוחים מ[דוחות מיקרוסופט](https://www.microsoft.com/en-us/Investor/earnings/FY-2027-Q1/press-release-webcast). המערכת הפעילה מתאימה צמדי רבעונים לפי תאריך, מטבע וסוג תקופה.

## השקעות הון ובינה מלאכותית

[Titman, Wei ו־Xie](https://www.cambridge.org/core/journals/journal-of-financial-and-quantitative-analysis/article/abs/capital-investments-and-stock-returns/2C5E2AD6BEBB31D61A126FC4AB6FBFA2) מצאו גם קשר שלילי להשקעות חריגות. [Hou, Xue ו־Zhang](https://www.nber.org/papers/w18435) קושרים השקעה ורווחיות לתמחור נכסים. נבדקות שתי השערות מתחרות, השקעה כסימן לביקוש עתידי מול השקעה עודפת שמשקפת סיכון. משתמשים ברכישות ציוד ורכוש של אמזון ביחס למכירות. הנתון כולל תשתיות לוגיסטיות והשקעות אחרות.

[Open Source Asset Pricing](https://github.com/OpenSourceAP/CrossSection) מציג בנייה שקופה של גורמי השקעה. [Qlib](https://github.com/microsoft/qlib) מציג הפרדה בין נתונים, מודלים והערכה. [דוח אמזון לדוגמה](https://ir.aboutamazon.com/news-release/news-release-details/2026/Amazon-com-Announces-Third-Quarter-Results/default.aspx) מפריד בין רכישות ברוטו למדדי תזרים אחרים.

## הרכב המדד וזרימות

[Harris ו־Gurel](https://onlinelibrary.wiley.com/doi/10.1111/j.1540-6261.1986.tb04550.x) בוחנים לחץ מחירים סביב שינוי הרכב מדד. [The Disappearing Index Effect](https://www.nber.org/papers/w30748) מתעד את היחלשות התופעה. שני המחקרים עסקו ב־S&P 500. נבחן כאן קשר אחר, בין מספר המצטרפות, זמן ההתראה ותנועת QQQ בחמישה ימים לבין יום כניסת ההרכב לתוקף. זו אינה מדידה של משקל המצטרפות או של רכישות בפועל.

[Alphalens](https://github.com/quantopian/alphalens) מדגים בחינת תשואות עתידיות סביב גורמים. [bt](https://github.com/pmorissette/bt) מדגים אירועי איזון בתיק. המקור לאירוע הוא [הודעה רשמית של נאסד״ק](https://ir.nasdaq.com/news-releases/news-release-details/annual-changes-nasdaq-100-indexr-2). ב־2023 השתמשנו בעדכון מ־12 בדצמבר שכלל חברה נוספת.

## רגולציה וסחר

[The Economic Effects of Trade Policy Uncertainty](https://policyuncertainty.com/trade_cimpr.html) ו[Measuring Geopolitical Risk](https://www.federalreserve.gov/econres/ifdp/measuring-geopolitical-risk.htm) מדגימים מדידת אי־ודאות באמצעות טקסט. אנו סופרים בנפרד מונחי החמרה, הקלה ושבבים ב[תקצירי כללים סופיים של BIS](https://www.federalregister.gov/agencies/industry-and-security-bureau), ומשווים לכותרת. שלילה, חריג משפטי והבדל בין תאריך פרסום לתחולה הם מקורות טעות.

[quanteda](https://github.com/quanteda/quanteda) מדגים ניתוח מילוני. [Transformers](https://github.com/huggingface/transformers) מציע שיטות סיווג הקשריות להשוואה עתידית. בשלב זה לא הורץ מודל שפה חיצוני. הבדיקה אינה חוות דעת משפטית.

## הפד

[Lucca ו־Moench](https://www.newyorkfed.org/research/staff_reports/sr512.html) מתמקדים בתנועה לפני ההודעה. [Jarociński ו־Karadi](https://pubs.aeaweb.org/doi/10.1257/mac.20180090) מבחינים בין הלם מדיניות לבין מידע שהבנק חושף. המומחה מודד את QQQ בחצי השעה שלפני הפרסום ובחצי השעה שאחריו. שני החלונות חייבים להיות מלאים ולהסתיים לפני ההחלטה ביום הבא. ללא נתוני חוזי ריבית אין זיהוי של הפתעה מוניטרית.

[שחזור ההבחנה בין מידע למדיניות](https://github.com/marekjarocinski/jkshocks_update_fed) ו[שחזור הלמי מדיניות קונבנציונליים ולא קונבנציונליים](https://github.com/marekjarocinski/tshocks_fomc_update) הם קוד מחקר ייעודי של חוקר בתחום. שעת הפרסום נלקחת מ[הפד](https://www.federalreserve.gov/feeds/press_monetary.xml).

## נפח, רוחב וריכוזיות

[Gervais, Kaniel ו־Mingelgrin](https://sites.duke.edu/sgervais/research/gervais-kaniel-mingelgrin-2001/) בוחנים נפח חריג ותשואה עתידית. [Campbell, Grossman ו־Wang](https://academic.oup.com/qje/article-abstract/108/4/905/1899978) בוחנים נפח ותלות בין תשואות עוקבות. נמדדות התנועה המשוקללת בנפח יחסי, ההשתתפות והריכוזיות בפתיחה של תשע מניות. זו קבוצה קבועה שנבחרה בדיעבד. כיווני המחירים אינם נתוני עסקאות יזומות מצד קונים או מוכרים.

[mlfinlab](https://github.com/hudson-and-thames/mlfinlab) מציג מבני נתונים מבוססי נפח. [vectorbt](https://github.com/polakowo/vectorbt) הוא דוגמה להשוואה בין תרחישי בדיקה. המערכת משתמשת ב[ארכיון נרות מקומי](../../paper/bars).

## מנהל המחקר

[Yu ואחרים](https://arxiv.org/abs/2306.12964) ו[AlphaGen](https://github.com/ICT-FinD-Lab/alphagen) בוחנים יצירת גורמים משלימים. [Cranmer](https://arxiv.org/abs/2305.01582) ו[PySR](https://github.com/astroautomata/PySR) מדגימים חיפוש נוסחאות קריאות. [Harvey, Liu ו־Zhu](https://academic.oup.com/rfs/article-abstract/29/1/5/1843824) עוסקים בסכנת ריבוי הבדיקות. היישום כאן מצומצם ומקורי, עם ביטויים מוגבלים ושמירת כל התוצאות. אין בו מנוע למידת חיזוק מלא או טענה לשחזור התוצאות האקדמיות.
