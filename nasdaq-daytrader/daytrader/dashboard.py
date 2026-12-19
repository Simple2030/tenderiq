"""Hebrew (RTL) dashboard for the daily machine: paper/index.html (self-contained)."""
from __future__ import annotations

from . import desk, learning
from .centres import AGENTS
import base64
import html
import math
from datetime import date
from pathlib import Path

NAMES = {
    **{key:(v[0],v[1],v[3]==1) for key,v in AGENTS.items()},
    "NOISE_QQQ": ("פריצת טווח תנודה ב־QQQ", "ניסוי שעתי בחשבון צל בלבד", True),
    "VOLUME9": ("נפח פתיחה בתשע מניות", "ניסוי QQQ בחשבון צל בלבד", True),
    "TRENDHOLD": ("החזקת QQQ במגמת עלייה", "מחזיקים את מדד NASDAQ-100 רק כשהוא מעל הממוצע הנע שלו, ויוצאים למזומן כשהוא יורד מתחתיו. המטרה: להשתתף בעליות ולחסוך את רוב המפולות.", False),
    "VOLTARGET": ("QQQ עם ויסות תנודתיות", "מחזיקים יותר QQQ כשהשוק רגוע ופחות כשהוא סוער, כך שהסיכון נשאר קבוע. גישה עם תמיכה מחקרית רחבה.", False),
    "FIRSTHOUR": ("כיוון השעה הראשונה", "מניה שזזה חזק בשעה הראשונה ובנפח גבוה ממשיכה באותו כיוון עד הסגירה. נבדק על נרות שעתיים.", True),
    "ORBH": ("פריצת טווח השעה הראשונה", "פריצה של הגבוה או הנמוך של השעה הראשונה, עם סטופ בצד השני. נבדק על נרות שעתיים.", True),
    "LASTHALF": ("חצי השעה האחרונה", "התנועה מהסגירה של אתמול עד 10:30 נמשכת בחצי השעה האחרונה של היום. נבדק על נרות שעתיים.", True),
    "OVERNIGHT": ("החזקת לילה", "קונים בסגירה ומוכרים בפתיחה של מחר. במניות האלה רוב התשואה ההיסטורית נוצרה בלילה, לא בשעות המסחר.", False),
    "GAPFADE": ("סגירת פער פתיחה", "כשהמניה נפתחת בפער מהסגירה של אתמול, מהמרים שהפער ייסגר במהלך היום.", True),
    "GAPGO": ("המשך פער גדול", "כשהמניה נפתחת בפער גדול, למשל אחרי דוחות, מהמרים שהתנועה תימשך עד הסגירה.", True),
    "REVERSAL": ("היפוך אחרי יום חד", "אחרי ירידה חדה ביום הקודם, קונים בפתיחה ומוכרים בסגירה.", True),
    "DRIFT": ("קנייה בפתיחה ומכירה בסגירה", "נקודת ייחוס: קונים כל יום בפתיחה ומוכרים בסגירה.", True),
    "ORB": ("פריצת טווח פתיחה", "מניות שנפתחות בנפח חריג נוטות להמשיך בכיוון הנר הראשון. נבדקת על נרות של 5 דקות.", True),
    "IMOM": ("מומנטום של סוף יום", "התנועה של QQQ עד 10:00 נמשכת בחצי השעה האחרונה של היום.", True),
    "VWAPREV": ("חזרה לממוצע היומי", "מניה שהתרחקה מאוד מהמחיר הממוצע של היום חוזרת אליו.", True),
}
BADGE = {"LIVE": ("בתיק", "#1a7f37"), "PROBATION": ("בתיק, משקל רבע", "#b7791f"),
         "RETIRED": ("נפסל", "#c62828"), "BENCHMARK": ("נקודת ייחוס", "#666"), "SHADOW": ("מעקב בלבד", "#666")}


def _money(v: float) -> str:
    return f"-${abs(v):,.0f}" if v < 0 else f"${v:,.0f}"


def _pct(v: float, d: int = 1) -> str:
    return f"{v:+.{d}f}%"


def _svg_lines(series: list[tuple[str, str, list[tuple[str, float]]]], w=900, h=280, log=True) -> str:
    """series: (label, color, [(iso_date, value)]) -> multi-line SVG with a legend."""
    pts_all = [v for _, _, s in series for _, v in s]
    if not pts_all or all(len(s) < 2 for _, _, s in series):
        return '<p class="muted">יתמלא אחרי כמה ימי מסחר.</p>'
    f = (lambda v: math.log(v)) if log else (lambda v: v)
    lo, hi = f(min(pts_all)), f(max(pts_all))
    pad = (hi - lo) * 0.06 or 0.01
    lo, hi = lo - pad, hi + pad
    dates = sorted({d for _, _, s in series for d, _ in s})
    xi = {d: i for i, d in enumerate(dates)}
    X = lambda d: 60 + xi[d] * (w - 75) / max(1, len(dates) - 1)
    Y = lambda v: 12 + (hi - f(v)) * (h - 45) / (hi - lo)
    paths, legend = [], []
    for k, (label, color, s) in enumerate(series):
        if len(s) < 2:
            continue
        d = " ".join(f"{'M' if i == 0 else 'L'}{X(a):.1f},{Y(v):.1f}" for i, (a, v) in enumerate(s))
        paths.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2"/>')
        legend.append(f'<span style="color:{color}">━</span> {html.escape(label)}')
    ticks = []
    for k in range(5):
        v = lo + (hi - lo) * k / 4
        val = math.exp(v) if log else v
        ticks.append(f'<text x="54" y="{Y(val) + 4:.0f}" text-anchor="end">{val:,.2f}</text>')
    yrs = []
    seen = set()
    for dte in dates:
        if dte[:4] not in seen and dte[5:7] in ("01",) or (len(dates) < 400 and dte[8:10] in ("01", "02", "03") and dte[:7] not in seen):
            key = dte[:4] if len(dates) >= 400 else dte[:7]
            if key in seen:
                continue
            seen.add(key)
            yrs.append(f'<text x="{X(dte):.0f}" y="{h - 8}" text-anchor="middle">{key}</text>')
    return (f'<div class="legend">{" &nbsp; ".join(legend)}</div>'
            f'<svg viewBox="0 0 {w} {h}" style="width:100%;direction:ltr" role="img">'
            f'<g font-size="11" fill="#777">{"".join(ticks)}{"".join(yrs)}</g>{"".join(paths)}</svg>')


def _qqq_curve(qqq_bars, start_iso: str, end_iso: str | None = None) -> list[tuple[str, float]]:
    xs = [b for b in qqq_bars if b.d.isoformat() >= start_iso and (end_iso is None or b.d.isoformat() <= end_iso)]
    if not xs:
        return []
    base = next((b.c for b in reversed(qqq_bars) if b.d < xs[0].d), xs[0].o)
    return [(b.d.isoformat(), b.c / base) for b in xs]


def report_style():
    # Standalone report, no connection required.
    root=Path(__file__).parent / "type"
    faces=[]
    for font in ("inter","noto"):
        src=base64.b64encode((root/f"{font}.woff2").read_bytes()).decode()
        license_text=(root/f"LICENSE-{font}.txt").read_text()
        faces.append(f"/* {license_text} */\n@font-face{{font-family:{font};font-weight:100 900;src:url(data:font/woff2;base64,{src})}}")
    return "\n".join(faces)+"""
    body{background:#f1f4f8;color:#132842;font:15px/1.55 inter,noto,sans-serif;font-variant-numeric:tabular-nums}
    .card,.kpi{border-radius:13px;border:1px solid #dce4ee;box-shadow:0 3px 12px #18365c08}
    th{background:#eaf1fb;color:#225cc4}td,th{padding:10px;border-color:#e3eaf1}
    h1,h2{font-weight:680;letter-spacing:-.022em}.muted,.kpi .l{color:#546983}
    .g{color:#00785f}.r{color:#bf2f48}a{color:#225cc4}
    """.rstrip()


def write_dashboard(reg: dict, ledger: dict, qqq_bars, path: Path) -> None:
    fams = reg["families"]
    pf = ledger["portfolio"]
    hist = pf["history"]
    start = ledger.get("start") or date.today().isoformat()
    eq = pf["equity"]
    port_curve = [(start, 1.0)] + [(h["date"], h["equity"] / 100_000) for h in hist]
    qqq_fwd = _qqq_curve(qqq_bars, start, ledger.get("last_date"))
    qqq_ret = (qqq_fwd[-1][1] - 1) * 100 if qqq_fwd else 0.0
    last = hist[-1] if hist else None

    # --- today's allocation
    if last:
        alloc = "".join(f'<li><b>{NAMES.get(k, (k,))[0]}</b>: משקל {v:.0%}, תשואה היום {_pct(last["sleeves"].get(k, 0) * 100, 2)}</li>'
                        for k, v in last["weights"].items()) or "<li>אין אסטרטגיה מאושרת. התיק במזומן.</li>"
        today = f'<p>יום מסחר {last["date"]}: תשואת התיק {_pct(last["ret"] * 100, 2)}</p><ul>{alloc}</ul>'
    else:
        today = '<p class="muted">עדיין לא עובד יום מסחר.</p>'
    trades = [t for t in ledger["trades"] if last and t["date"] == last["date"]]
    trade_rows = "".join(f'<tr><td>{NAMES.get(t["sleeve"], (t["sleeve"],))[0]}</td><td>{t["symbol"]}</td>'
                         f'<td>{"קנייה" if t["side"] == "long" else ("מכירה" if t["side"]=="sell" else "שורט")}</td>'
                         f'<td class="{"g" if t["ret_pct"] > 0 else "r"}">{_pct(t["ret_pct"], 2)}</td></tr>' for t in trades)

    # --- research table
    order = ["VOLTARGET", "TRENDHOLD", "OVERNIGHT", "FIRSTHOUR", "ORBH", "LASTHALF", "GAPGO", "REVERSAL", "GAPFADE", "DRIFT"]
    rrows = []
    for k in order:
        if k not in fams:
            continue
        x = fams[k]
        o = x["oos"]
        lbl, col = BADGE.get(x["verdict"], (x["verdict"], "#666"))
        nm, desc, day = NAMES[k]
        rrows.append(
            f'<tr><td><b>{nm}</b><div class="muted small">{desc}</div></td><td>{"מסחר יומי" if day else "החזקה"}{"<div class='muted small'>3 שנים, נרות שעתיים</div>" if x.get("data") == "hourly" else ""}</td>'
            f'<td><span class="badge" style="background:{col}">{lbl}</span></td>'
            f'<td class="{"g" if o["cagr_pct"] > 0 else "r"}">{_pct(o["cagr_pct"])}</td><td>{o["sharpe"]}</td>'
            f'<td>{o["maxdd_pct"]}%</td><td>{x["positive_years"]}/{x["years"]}{" רבעונים" if x.get("period") == "quarter" else ""}</td><td>{o["t"]}</td>'
            f'<td>{x["oos_2x_costs"]["sharpe"]}</td></tr>')
    # --- buy & hold QQQ over the same out-of-sample years, as the bar to beat
    first_oos = min((fams[k]["oos_curve"][0][0] for k in fams if fams[k].get("oos_curve")), default=None)
    if first_oos:
        xs = [b for b in qqq_bars if b.d.isoformat() >= first_oos]
        prev = [b for b in qqq_bars if b.d.isoformat() < first_oos][-1:]
        rets = [b.c / a.c - 1 for a, b in zip(prev+xs, (prev+xs)[1:])]
        if rets:
            import statistics
            m, sd = statistics.fmean(rets), statistics.pstdev(rets)
            e, pk, dd = 1.0, 1.0, 0.0
            for r in rets:
                e *= 1 + r; pk = max(pk, e); dd = max(dd, 1 - e / pk)
            cagr = (e ** (252 / len(rets)) - 1) * 100
            rrows.append(f'<tr style="background:#f3f7ff"><td><b>קנה והחזק QQQ</b><div class="muted small">בלי לעשות כלום. זה הרף שכל אסטרטגיה צריכה לנצח.</div></td>'
                         f'<td>החזקה</td><td><span class="badge" style="background:#2b6cb0">רף השוואה</span></td>'
                         f'<td class="g">{_pct(cagr)}</td><td>{m / sd * math.sqrt(252):.2f}</td><td>{dd * 100:.1f}%</td>'
                         f'<td>—</td><td>{m / sd * math.sqrt(len(rets)):.2f}</td><td>—</td></tr>')

    # --- 12-year walk-forward chart
    colors = {"VOLTARGET": "#0f766e", "TRENDHOLD": "#1a7f37", "OVERNIGHT": "#b7791f", "GAPGO": "#7b61ff", "REVERSAL": "#d0548f"}
    series = [(NAMES[k][0], c, [(d, v) for d, v in fams[k]["oos_curve"]]) for k, c in colors.items() if k in fams]
    first = min((fams[k]["oos_curve"][0][0] for k in colors if k in fams and fams[k]["oos_curve"]), default=None)
    if first:
        q = _qqq_curve(qqq_bars, first)
        series.append(("QQQ קנה והחזק", "#2b6cb0", q[::5] + q[-1:]))

    # --- shadow books
    srows = []
    for k, bk in sorted(ledger["shadow"].items(), key=lambda kv: -kv[1]["equity"]):
        status = fams.get(k, {}).get("verdict", "SHADOW")
        lbl, col = BADGE.get(status, (status, "#666"))
        r = (bk["equity"] / 100_000 - 1) * 100
        srows.append(f'<tr><td>{NAMES.get(k, (k,))[0]}</td><td><span class="badge" style="background:{col}">{lbl}</span></td>'
                     f'<td>{len(bk["history"])}</td><td>{bk["trades"]}</td>'
                     f'<td class="{"g" if r > 0 else "r"}">{_pct(r, 2)}</td><td>{_money(bk["equity"])}</td></tr>')

    days_run = len(hist)
    notes = []
    for name in ("VOLUME9","NOISE_QQQ"):
        book = ledger["shadow"].get(name,{})
        metrics = book.get("metrics")
        if metrics:
            notes.append(f'<p>{NAMES[name][0]} · {book["trades"]} עסקאות · מדד t לפני עלויות {metrics["gross"]["t"]}, אחרי עלויות {metrics["net"]["t"]} ובעלות כפולה {metrics["double"]["t"]}</p>')
        if name=="VOLUME9" and book.get("observations"):
            row = book["observations"][-1]
            fact = row["fact"]
            action = {"long":"אות קנייה מדומה","cash":"מזומן","insufficient_data":"אין מספיק נתונים"}[row["interpretation"]]
            if row.get("warmup"):
                continue
            notes.append(f'<p>נתוני Yahoo ליום {fact["date"]} בשעה 10:00 בניו יורק · {fact.get("count","—")} מתוך 9 מעל חציון נפח הפתיחה. פירוש הניסוי — {action}. ביצועים חסרים במצטבר — {book["missing_fills"]}.</p>')
    discovery=ledger.get("discovery",{})
    experiment=ledger.get("learning",{})
    history=experiment.get("sessions",[])
    last_vote=history[-1]["decision"] if history else {"reason":"waiting","weight":0.}
    account=experiment.get("account",{})
    committee_note=(f'<h2>ועדת ההשקעות · חשבון ניסוי נפרד</h2><div class="card">'
                    f'<b>{learning.LABELS[last_vote["reason"]]}</b> · {len(history)} ימי מדידה · '
                    f'{account.get("trades",0)} עסקאות · הון מדומה {account.get("equity",100000):,.2f} דולר · '
                    f'תקציב ביום האחרון {last_vote["weight"]:.1%}</div>')
    page = f"""<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>STOCKY · לוח בקרה</title>
<style>
body{{font-family:system-ui,-apple-system,"Segoe UI",Arial,sans-serif;margin:0;background:#f5f6f8;color:#1d1d1f}}
main{{max-width:1080px;margin:auto;padding:22px}} h1{{font-size:24px;margin:0}} h2{{font-size:17px;margin:30px 0 10px}}
.muted{{color:#6b6b6b}} .small{{font-size:12px;white-space:normal;max-width:330px}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px;margin-top:14px}}
.kpi{{background:#fff;border-radius:10px;padding:12px 14px;box-shadow:0 1px 2px #0001}}
.kpi .l{{font-size:12px;color:#666}} .kpi .v{{font-size:22px;font-weight:650;margin-top:4px;direction:ltr;text-align:right}}
.card{{background:#fff;border-radius:10px;padding:14px 16px;box-shadow:0 1px 2px #0001;overflow-x:auto}}
table{{border-collapse:collapse;width:100%;font-size:13px}} th,td{{padding:7px 8px;border-bottom:1px solid #eee;text-align:right;vertical-align:top}}
th{{color:#555;background:#fafafa;font-weight:600;white-space:nowrap}} .g{{color:#1a7f37}} .r{{color:#c62828}}
.badge{{color:#fff;border-radius:20px;padding:2px 9px;font-size:12px;white-space:nowrap}}
.legend{{font-size:13px;margin-bottom:6px}} .note{{background:#eef4ff;border:1px solid #c6d8ff;border-radius:8px;padding:10px 14px;font-size:14px;line-height:1.6}}
ol,ul{{line-height:1.7;font-size:14px}}
{report_style()}
</style></head><body><main>
<h1>STOCKY · לוח בקרה</h1>
<div class="muted">מסחר מדומה על נתוני אמת · הון התחלתי $100,000 · עודכן {date.today().isoformat()} · מחקר עודכן {reg["updated"]}</div>

<div class="kpis">
<div class="kpi"><div class="l">שווי התיק</div><div class="v">{_money(eq)}</div></div>
<div class="kpi"><div class="l">תשואה מאז ההתחלה ({start})</div><div class="v {"g" if eq >= 100_000 else "r"}">{_pct((eq / 100_000 - 1) * 100, 2)}</div></div>
<div class="kpi"><div class="l">QQQ באותה תקופה</div><div class="v">{_pct(qqq_ret, 2)}</div></div>
<div class="kpi"><div class="l">ימי מסחר במעקב</div><div class="v">{days_run}</div></div>
</div>

<h2>התיק מול QQQ, מאז תחילת המעקב</h2><div class="card">{_svg_lines([("התיק", "#1a7f37", port_curve), ("QQQ", "#2b6cb0", qqq_fwd)], log=False)}</div>

<h2>מה המכונה עשתה ביום המסחר האחרון</h2><div class="card">{today}
{"<table><tr><th>אסטרטגיה</th><th>נייר</th><th>כיוון</th><th>תשואה</th></tr>" + trade_rows + "</table>" if trade_rows else ""}</div>

<h2>תוצאות הבדיקה ההיסטורית</h2>
<div class="note">המערכת בוחרת פרמטרים לפי ארבע שנים קודמות או ארבעה רבעונים קודמים. הסטטוס קובע משקל בתיק המדומה. הוא אינו מעיד על יתרון מובהק מול QQQ. העלויות משוערות והנתונים אינם כוללים דיבידנדים. לשתי אסטרטגיות פער הפתיחה אין ביצוע אפשרי במחיר שנבדק והן חסומות.</div>
<div class="card" style="margin-top:10px"><table><tr><th>אסטרטגיה</th><th>סוג</th><th>סטטוס</th><th>תשואה שנתית</th><th>שארפ</th><th>ירידה מקסימלית</th><th>שנים חיוביות</th><th>מובהקות t</th><th>שארפ בעלות כפולה</th></tr>{"".join(rrows)}</table></div>

<h2>תוצאות לפי תקופות הבדיקה (סולם לוגריתמי)</h2><div class="card">{_svg_lines(series)}</div>

{committee_note}
<div class="card">מעבדת הגילוי · {discovery.get("trials",0)} ניסויים בסימולציה נפרדת · <a href="discovery.md">תוצאות כל הנוסחאות</a></div>
{desk.panel(ledger)}
<h2>ספרי צל: כל המועמדות, כולל המסחר התוך-יומי</h2>
<div class="card"><p class="muted" style="margin-top:0">כל אסטרטגיה סוחרת כאן בספר נפרד עם $100,000 מדומים, גם אם היא לא בתיק. ככה מצטברות ראיות כל יום. אסטרטגיה תוך-יומית תוכל להיכנס לתיק רק אחרי שתצבור מספיק ימים ותעבור את אותו מבחן.</p>
<table><tr><th>אסטרטגיה</th><th>סטטוס</th><th>ימים</th><th>עסקאות</th><th>תשואה</th><th>שווי</th></tr>{"".join(srows) or '<tr><td colspan="6" class="muted">יתמלא מיום המסחר הראשון.</td></tr>'}</table>{"".join(notes)}</div>

<h2>איך המכונה עובדת</h2><div class="card"><ol>
<li><b>מחקר שבועי:</b> כל האסטרטגיות נבדקות מחדש על כל ההיסטוריה ומקבלות ציון: בתיק / ניסיון / נפסל.</li>
<li><b>נתונים יומיים:</b> אחרי כל סגירה המכונה שומרת את נרות ה-5 דקות של היום. המאגר גדל כל יום, וכך גם המחקר התוך-יומי.</li>
<li><b>מסחר:</b> התיק סוחר רק באסטרטגיות מאושרות. אסטרטגיה בניסיון מקבלת רבע משקל. ההחלטות מבוססות רק על מידע שהיה זמין באותו רגע.</li>
<li><b>דיווח:</b> הדף הזה מתעדכן אוטומטית אחרי כל יום מסחר.</li></ol>
<p class="muted">לגבי היעד של 3% ביום: הוא שווה ערך לפי 1,700 בשנה, ואין שום ראיה שמישהו משיג את זה לאורך זמן. המכונה לא רודפת אחריו. היא מחפשת תשואה עם ראיות, ומגינה על ההון מירידות. לימוד וסימולציה בלבד, לא ייעוץ השקעות.</p></div>
</main></body></html>"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page, encoding="utf-8")
