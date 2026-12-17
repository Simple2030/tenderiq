"""The report as one self-contained HTML page in the Ravid Liraz brand.

Cream background, navy for reading, royal blue for a short emphasis; Heebo, heavy for headings and
regular for text. Pages follow the management guide: a question, what each of the seven saw, the
numbers, the argument against, and what we leave the room with.
"""

from __future__ import annotations

import base64
import html
from pathlib import Path

from .report import AGENTS, check

ASSETS = Path(__file__).resolve().parent / "assets"
BLUE, NAVY, CREAM, MUTED = "#405FF5", "#101D39", "#F8F7F2", "#485575"


def _img(name: str) -> str:
    """An asset as a data URI. Brand images are kept out of the public repository: when one is
    missing, a navy circle with the agent's initial stands in, so the report still renders."""
    path = ASSETS / name
    if not path.exists():
        initial = {k + ".jpg": v[0][0] for k, v in AGENTS.items()}.get(name, "AI")
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="50" fill="{NAVY}"/>'
               f'<text x="50" y="66" font-size="44" font-family="Arial" font-weight="700" fill="#fff" text-anchor="middle">{initial}</text></svg>')
        return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
    mime = "image/png" if name.endswith(".png") else "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def e(x) -> str:
    return html.escape(str(x))


def m(x: float, digits: int = 1) -> str:
    """Millions of shekels, Hebrew style."""
    return f"{x / 1e6:,.{digits}f} מיליון ₪"


def pct(x: float, digits: int = 0) -> str:
    return f"{x * 100:.{digits}f}%"


CSS = f"""
@import url('https://fonts.googleapis.com/css2?family=Heebo:wght@400;700;800&display=swap');
*{{box-sizing:border-box}}
body{{margin:0;background:{CREAM};color:{NAVY};font:17px/1.55 Heebo,Arial,sans-serif}}
.page{{width:min(100%,940px);margin:0 auto;padding:28px 20px 36px;border-bottom:1px solid #e4e1d6}}
.top{{display:flex;justify-content:space-between;align-items:center;padding-bottom:14px;border-bottom:1px solid #e4e1d6;margin-bottom:26px;font-weight:700}}
.top .brand{{display:flex;align-items:center;gap:10px}} .top img{{width:44px;height:44px}}
.top .sec{{color:{BLUE}}}
h1{{font-size:clamp(38px,6.5vw,68px);line-height:1.05;margin:8px 0 14px;font-weight:800}}
h2{{font-size:clamp(28px,4.5vw,44px);line-height:1.1;margin:6px 0 18px;font-weight:800}}
.blue{{color:{BLUE}}} .muted{{color:{MUTED}}}
.lead{{font-size:21px;margin:0 0 18px}}
.navy{{background:{NAVY};color:#fff;border-radius:20px;padding:22px 26px;margin:18px 0}}
.navy .label{{color:#a9b6ff;font-weight:700;margin-bottom:6px}}
.card{{background:#fff;border:1px solid #e9e6dc;border-radius:18px;padding:18px 22px;margin:14px 0}}
.tint{{background:#e6ebfe;border-radius:18px;padding:18px 22px;margin:14px 0}}
.label{{color:{BLUE};font-weight:700}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-top:10px}}
.kpi strong{{display:block;font-size:28px;font-weight:800;line-height:1.1}} .kpi small{{color:#c9d1f3}}
.agent{{display:flex;gap:20px;align-items:flex-start;margin:22px 0}}
.agent img{{width:120px;height:120px;border-radius:50%;flex:none;object-fit:cover}}
.agent h3{{margin:2px 0 6px;font-size:24px;line-height:1.2}}
.agent .q{{margin-top:8px;padding-top:8px;border-top:1px dashed #d8d4c6}}
table{{width:100%;border-collapse:collapse;margin:10px 0}}
th{{background:{NAVY};color:#fff;text-align:right;padding:10px 12px;font-weight:700}}
td{{padding:9px 12px;border-bottom:1px solid #e4e1d6}}
td.num{{color:{BLUE};font-weight:700;direction:ltr;text-align:left;white-space:nowrap}}
.heat td{{text-align:center;font-weight:700;direction:ltr;border:2px solid {CREAM};border-radius:6px}}
.heat td.base{{outline:3px solid {NAVY}}}
.heat th{{text-align:center;direction:ltr;width:15%}} .heat th.corner{{direction:rtl;text-align:right;width:25%;font-size:14px}}
.chip{{display:inline-block;padding:1px 10px;border-radius:99px;font-size:14px;font-weight:700}}
.c-high{{background:#e3f4ea;color:#1d6b3e}} .c-medium{{background:#fdf1dc;color:#8a5a00}} .c-low{{background:#fde4e4;color:#a12828}}
.verdict{{display:inline-block;background:{BLUE};color:#fff;border-radius:12px;padding:6px 18px;font-size:26px;font-weight:800}}
.grid2{{display:grid;grid-template-columns:1fr 1fr;gap:14px}} @media(max-width:700px){{.grid2{{grid-template-columns:1fr}}}}
.foot{{display:flex;justify-content:space-between;color:{MUTED};font-size:15px;margin-top:22px;padding-top:12px;border-top:1px solid #e4e1d6}}
.errors{{background:#fde4e4;color:#a12828;border-radius:14px;padding:14px 20px;font-weight:700}}
svg text{{font-family:Heebo,Arial,sans-serif}}
"""


def _top(section: str, n: int) -> str:
    return (
        f'<div class="top"><div class="brand"><img src="{_img("mark.png")}" alt=""><span><span class="blue">AI</span> '
        f'ליזמי נדל״ן</span></div><div class="sec">{n:02d} &nbsp;/&nbsp; {e(section)}</div></div>'
    )


def _foot(meta: dict, n: int, total: int) -> str:
    return f'<div class="foot"><span>{e(meta["prepared_by"])}</span><span>{n:02d} / {total:02d}</span></div>'


def _agent(key: str, a: dict) -> str:
    name, role = AGENTS[key]
    return (
        f'<div class="agent"><img src="{_img(key + ".jpg")}" alt="{e(name)}"><div>'
        f'<div class="label">{e(name)} · {e(role)}</div><h3>{e(a["headline"])}</h3><div>{e(a["finding"])}</div>'
        f'<div class="q"><span class="label">שאלה שעשויה לשנות את ההחלטה · </span>{e(a["question"])}</div></div></div>'
    )


def _heat(sens: dict, bid: float) -> str:
    steps = sens["price_steps"]
    rows = []
    for i, row in enumerate(sens["residual_land_value"]):
        cells = []
        for j, v in enumerate(row):
            ok = v >= bid
            shade = "#dfe6fe" if ok else "#fde4e4"
            color = NAVY if ok else "#a12828"
            base = " base" if steps[i] == 0 and sens["cost_steps"][j] == 0 else ""
            cells.append(f'<td class="{base.strip()}" style="background:{shade};color:{color}">{v / 1e6:,.1f}</td>')
        rows.append(f'<tr><th>{steps[i]:+.0%}</th>{"".join(cells)}</tr>')
    head = "".join(f"<th style='text-align:center'>{c:+.0%}</th>" for c in sens["cost_steps"])
    return (
        f'<table class="heat"><tr><th class="corner">מחיר מכירה ↓ · עלות בנייה ←</th>{head}</tr>{"".join(rows)}</table>'
        f'<div class="muted">שווי קרקע מרבי במיליוני ₪ ברווח היעד. אדום: מתחת להצעה המומלצת ({bid / 1e6:,.1f}). המסגרת: התרחיש הבסיסי.</div>'
    )


def _curve(b: dict) -> str:
    """Share of past tenders a bid at each ratio to appraisal would have won."""
    W, H, pad = 760, 300, 46
    pts = b["curve_points"]
    xmax = max(2.0, b["max_bid_ratio"] * 1.2, b["bid_ratio"] * 1.2)
    xmax = min(xmax, 4.0)
    if pts[-1][0] > xmax:  # the curve keeps rising past the frame: end it at the edge
        pts = [(r, p) for r, p in pts if r <= xmax] + [(xmax, next(p for r, p in pts if r > xmax))]
    X = lambda r: pad + (W - 2 * pad) * min(max(r, 0), xmax) / xmax  # noqa: E731
    Y = lambda p: H - pad - (H - 2 * pad) * p  # noqa: E731
    path = f"M {X(0):.1f} {Y(0):.1f} " + " ".join(f"L {X(r):.1f} {Y(p):.1f}" for r, p in pts)
    grid = "".join(
        f'<line x1="{pad}" x2="{W - pad}" y1="{Y(p):.1f}" y2="{Y(p):.1f}" stroke="#e4e1d6"/>'
        f'<text x="{pad - 8}" y="{Y(p) + 5:.1f}" font-size="13" text-anchor="end" fill="{MUTED}">{int(p * 100)}%</text>'
        for p in (0, 0.25, 0.5, 0.75, 1)
    )
    xt = "".join(
        f'<text x="{X(r):.1f}" y="{H - pad + 20}" font-size="13" text-anchor="middle" fill="{MUTED}">{r:.1f}×</text>'
        for r in [i / 2 for i in range(int(xmax * 2) + 1)]
    )

    def mark(r: float, label: str, color: str, dy: int) -> str:
        return (
            f'<line x1="{X(r):.1f}" x2="{X(r):.1f}" y1="{pad - 10}" y2="{H - pad}" stroke="{color}" stroke-width="2" stroke-dasharray="5 4"/>'
            f'<text x="{X(r) + 6:.1f}" y="{pad + dy}" font-size="14" font-weight="700" fill="{color}" text-anchor="start">{label}</text>'
        )

    marks = mark(1.0, "שומה", MUTED, 150) + mark(b["bid_ratio"], f"ההצעה · {pct(b['p_win'])}", BLUE, 0) + mark(
        b["max_bid_ratio"], "מרבי", NAVY, 20
    )
    return (
        f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="סיכוי זכייה לפי יחס לשומה" style="direction:ltr">'
        f'{grid}{xt}<path d="{path}" fill="none" stroke="{BLUE}" stroke-width="3"/>{marks}</svg>'
        f'<div class="muted">ציר אופקי: ההצעה ביחס לשומת רמ״י. ציר אנכי: שיעור המכרזים בעבר שהצעה כזאת הייתה זוכה בהם. '
        f'{b["curve"]["tenders"]} מכרזים שהוכרעו לפני {e(b["history_until"])}, כל מכרז במשקל אחד.</div>'
    )


def render(r: dict) -> str:
    meta, n, d = r["meta"], r["numbers"], r["decision"]
    errors = check(r)
    at = n["at_recommended_bid"]
    b = n.get("bidding")
    pages: list[str] = []
    total = 6 + (1 if r.get("retro") else 0)

    # 1. The question
    kpis = [
        ("מחיר מרבי לקרקע", m(n["residual_land_value"], 2), f"ברווח יעד {pct(r['assumptions']['target_profit_on_cost']['value'])}"),
        ("הצעה מומלצת", m(d["recommended_bid"], 2), f"רווח {pct(at['profit_on_cost'], 1)} על העלות"),
    ]
    if b:
        kpis.append(("סיכוי זכייה היסטורי", pct(b["p_win"]), f"פי {b['bid_ratio']:.2f} מהשומה"))
    kpis.append(("מרווח ביטחון", pct(n["breakeven_price_drop"], 1), "ירידת מחיר עד רווח אפס"))
    kpi_html = "".join(f'<div class="kpi"><small>{e(a)}</small><strong>{e(v)}</strong><small>{e(s)}</small></div>' for a, v, s in kpis)
    err_html = (
        '<div class="errors">הדוח לא עבר את בדיקת האיכות ואינו מוצג כהמלצה:<br>' + "<br>".join(map(e, errors)) + "</div>"
        if errors else ""
    )
    pages.append(
        f'<section class="page">{_top("דוח היתכנות", 1)}{err_html}'
        f'<h1>{e(r["question"]["lead"])}<br><span class="blue">{e(r["question"]["ask"])}</span></h1>'
        f'<p class="lead">{e(r["question"]["sub"])}</p>'
        f'<div class="navy"><div class="label">{e(meta["title"])} · ההחלטה</div>'
        f'<div style="margin:6px 0 10px"><span class="verdict">{e(d["verdict"])}</span></div>{e(d["rationale"])}'
        f'<div class="kpis">{kpi_html}</div></div>'
        f'<p class="muted">{e(meta["data_note"])}</p>{_foot(meta, 1, total)}</section>'
    )

    # 2. The seven angles
    order = ["itay", "noa", "adam", "maya", "yael", "erez"]
    pages.append(
        f'<section class="page">{_top("שבע זוויות", 2)}<h2>מה כל אחד <span class="blue">רואה?</span></h2>'
        + "".join(_agent(k, r["agents"][k]) for k in order)
        + _foot(meta, 2, total) + "</section>"
    )

    # 3. The numbers
    t = meta["tender"]
    rows = [
        ("הכנסות כולל מע״מ", n["revenue_gross"]),
        ("הכנסות נטו ממע״מ", n["revenue_net"]),
        ("עלויות ללא קרקע", n["costs_ex_land"]),
        ("הוצאות פיתוח לרמ״י", n["dev_costs"]),
        ("קרקע, בהצעה המומלצת", d["recommended_bid"]),
        ("מימון, בהצעה המומלצת", at["finance_cost"]),
        ("רווח, בהצעה המומלצת", at["profit"]),
    ]
    money = "".join(f"<tr><td>{e(k)}</td><td class='num'>{m(v)}</td></tr>" for k, v in rows)
    bid_html = ""
    if b:
        mlt = b["money_left_on_table"]
        gap = (f" במכרזים עם מגרש אחד, הזוכה הציע בחציון {pct(mlt['median'])} יותר מהמקום השני ({mlt['n']} מכרזים)."
               if mlt.get("n") else "")
        bid_html = (
            f'<div class="card"><div class="label">איך נראתה התחרות בעבר?</div>{_curve(b)}'
            f'<div style="margin-top:8px">שומת רמ״י: {m(b["appraisal"])}. בחציון המכרזים הזוכה הציע פי {b["curve"]["median"]:.2f} מהשומה; '
            f'ברבע העליון, פי {b["curve"]["p75"]:.2f} ומעלה.{gap}</div></div>'
        )
    pages.append(
        f'<section class="page">{_top("המספרים", 3)}<h2>כמה אפשר <span class="blue">לשלם?</span></h2>'
        f'<p class="lead">{e(t["units"])} יח״ד על {t["plot_sqm"]:,} מ״ר · תוכנית {e(t["plan"])} · נסגר {e(t["closing"])}</p>'
        f'<table><tr><th>שורה</th><th style="text-align:left">סכום</th></tr>{money}</table>'
        f'<div class="card"><div class="label">מה קורה אם טעינו במחיר או בעלות?</div>{_heat(n["sensitivity"], d["recommended_bid"])}</div>'
        f'{bid_html}{_foot(meta, 3, total)}</section>'
    )

    # 4. Assumptions
    conf = {"high": "גבוהה", "medium": "בינונית", "low": "נמוכה"}
    arow = []
    for k, v in r["assumptions"].items():
        who = AGENTS.get(v.get("owner", ""), ("",))[0]
        val = v["value"]
        shown = pct(val, 1) if isinstance(val, float) and val < 1 else f"{val:,.0f}"
        arow.append(
            f"<tr><td>{e(k)}</td><td class='num'>{shown}</td><td>{e(v['source'])}</td><td>{e(v['as_of'])}</td>"
            f"<td><span class='chip c-{e(v.get('confidence', 'medium'))}'>{conf.get(v.get('confidence', 'medium'), '')}</span></td><td>{e(who)}</td></tr>"
        )
    stale = "".join(f"<li>{e(s)}</li>" for s in n["stale_inputs"])
    missing = "".join(f"<li>{e(s)}</li>" for s in r["missing"])
    limits = "".join(f"<li>{e(s)}</li>" for s in n["limits"])
    pages.append(
        f'<section class="page">{_top("ההנחות", 4)}<h2>על מה זה <span class="blue">נשען?</span></h2>'
        f'<p class="lead">לכל מספר יש מקור, תאריך ורמת ודאות. מספר בלי תאריך אינו נתון.</p>'
        f'<table><tr><th>הנחה</th><th>ערך</th><th>מקור</th><th>נכון ל־</th><th>ודאות</th><th>אחראי</th></tr>{"".join(arow)}</table>'
        f'<div class="grid2"><div class="card"><div class="label">ראיות שחסרות לנו</div><ul>{missing}</ul>'
        f'{"<div class=label>נתונים ישנים</div><ul>" + stale + "</ul>" if stale else ""}</div>'
        f'<div class="card"><div class="label">מה המודל לא מחשב</div><ul class="muted">{limits}</ul></div></div>'
        f'{_foot(meta, 4, total)}</section>'
    )

    # 5. The case against
    cc = r["counter_case"]
    pm = "".join(
        f'<div class="card"><div class="label">{e(p["cause"])}</div>סבירות: {e(p.get("likelihood", "—"))} · '
        f'סימן מוקדם: {e(p["early_signal"])}</div>'
        for p in r["premortem"]
    )
    pages.append(
        f'<section class="page">{_top("הטיעון נגד", 5)}<h2>למה <span class="blue">לא?</span></h2>'
        + _agent(cc["by"], {"headline": "הטיעון החזק ביותר נגד ההמלצה", "finding": cc["argument"], "question": cc["answer"]}).replace(
            "שאלה שעשויה לשנות את ההחלטה · ", "התשובה · ")
        + '<div class="tint"><div class="label">ניתוח לאחר כישלון</div>'
        f'שנתיים אחרי הזכייה, הפרויקט בהפסד. מה הכי סביר שקרה?</div>{pm}{_foot(meta, 5, total)}</section>'
    )

    # 6. Leaving the room
    alts = "".join(
        f'<div class="card"><div class="label">{e(a["name"])}</div>{e(a["cost"])}<div class="muted">עדיפה כאשר: {e(a["when_better"])}</div></div>'
        for a in r["alternatives"]
    )
    conds = "".join(f"<tr><td>{e(c['what'])}</td><td>{e(c['owner'])}</td><td style='white-space:nowrap'>{e(c['by'])}</td></tr>" for c in d.get("conditions") or [])
    cond_html = f'<table><tr><th>תנאי</th><th>אחראי</th><th>עד</th></tr>{conds}</table>' if conds else ""
    ns = r["next_step"]
    sheet = "".join(
        f"<tr><td>{e(k)}</td><td>{e(ns[f])}</td></tr>"
        for k, f in [("הצעד הבא", "action"), ("אחראי", "owner"), ("מועד", "due"), ("מדד הצלחה", "success"), ("תנאי לעצירה", "stop")]
    )
    pages.append(
        f'<section class="page">{_top("ההחלטה", 6)}<h2>עם מה יוצאים <span class="blue">מהחדר?</span></h2>'
        + _agent("mike", r["agents"]["mike"])
        + f'<div class="grid2">{alts}</div>{cond_html}'
        f'<div class="tint"><div class="label">שאלת הסיום של מייק</div>{e(r["flip_fact"])}</div>'
        f'<table><tr><th>מה מתעדים</th><th>בפרויקט הזה</th></tr>{sheet}</table>'
        f'<p class="muted">ההנהלה האנושית מחליטה. הדוח מרכז את הראיות ואת החלופות.</p>{_foot(meta, 6, total)}</section>'
    )

    # 7. Retro, once the result is known
    if r.get("retro"):
        rt = r["retro"]
        pages.append(
            f'<section class="page">{_top("בדיעבד", 7)}<h2>מה קרה <span class="blue">בפועל?</span></h2>'
            f'<div class="navy"><div class="label">התוצאה · נכתב {e(rt["written"])}</div>{e(rt["outcome"])}</div>'
            f'<div class="tint"><div class="label">הלקח שנשמר לפעם הבאה</div>{e(rt["lesson"])}</div>{_foot(meta, 7, total)}</section>'
        )

    return (
        f'<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(meta["title"])} · דוח היתכנות</title>'
        f'<meta name="claude:search" content="דוח היתכנות למכרז קרקע של רמ״י: מחיר מרבי לקרקע, טבלת רגישות, סיכוי זכייה מהיסטוריית מכרזים, הטיעון נגד, ניתוח לאחר כישלון ודף הכרעה. מעוצב כמדריך הנהלה בעברית, רקע שמנת, נייבי וכחול. נקרא גם דוח אפס או ניתוח כלכלי לעסקה.">'
        f"<style>{CSS}</style></head><body>{''.join(pages)}</body></html>"
    )
