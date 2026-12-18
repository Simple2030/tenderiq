"""The report as one self-contained HTML page in the Ravid Liraz brand.

Cream background, navy for reading, royal blue for a short emphasis; Heebo, heavy for headings and
regular for text. Pages follow the management guide: a question, what each of the seven saw, the
numbers, the argument against, and what we leave the room with.
"""

from __future__ import annotations

import base64
import html
from pathlib import Path

from . import charts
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
.stat{{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin:12px 0}}
.stat div{{background:#fff;border:1px solid #e9e6dc;border-radius:14px;padding:10px 14px}}
.stat b{{display:block;font-size:22px;font-weight:800;color:{BLUE};direction:ltr;text-align:right;white-space:nowrap}}
.stat small{{color:{MUTED};font-size:13px}}
table.t td,table.t th{{font-size:15px;padding:7px 10px}}
table.t th{{text-align:center}} table.t th:first-child{{text-align:right}} table.t td.num{{text-align:center}}
.note{{font-size:14px;color:{MUTED};margin-top:6px}}
details{{margin:8px 0}} summary{{cursor:pointer;color:{BLUE};font-weight:700;font-size:15px}}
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


LABELS = {
    "price_per_sqm": "מחיר מכירה למ״ר",
    "cost_main_per_sqm": "עלות בנייה, עיקרי למ״ר",
    "absorption_units_per_month": "קצב מכירה, דירות בחודש",
    "finance_rate_annual": "ריבית שנתית",
    "months_to_permit": "חודשים עד היתר",
    "construction_index_annual": "מדד תשומות שנתי",
}
DIST = {"triangular": "משולשת", "normal": "נורמלית", "lognormal": "לוג־נורמלית", "uniform": "אחידה"}


def lab(k: str) -> str:
    return LABELS.get(k, k)


def stats(items) -> str:
    return '<div class="stat">' + "".join(f"<div><small>{e(a)}</small><b>{e(v)}</b><small>{e(s)}</small></div>" for a, v, s in items) + "</div>"


def table(head, rows, cls="t") -> str:
    th = "".join(f"<th>{e(h)}</th>" for h in head)
    body = "".join("<tr>" + "".join(c if c.startswith("<td") else f"<td>{e(c)}</td>" for c in row) + "</tr>" for row in rows)
    return f'<table class="{cls}"><tr>{th}</tr>{body}</table>'


def num(x) -> str:
    return f'<td class="num">{e(x)}</td>'


def val(k: str, v: float) -> str:
    if "rate" in k or "index" in k or k.endswith("_share") or k.startswith("buyer_"):
        return pct(v, 1)
    return f"{v:,.0f}" if abs(v) >= 100 else f"{v:,.1f}"


def _cashflow_page(r) -> str:
    n, d = r["numbers"], r["decision"]
    cf, mx = n["cashflow"], n["max_bid_by"]
    mt, mo = cf["metrics"], cf["monthly"]
    a = r["assumptions"]
    eq_bal, run = [], 0.0
    for x in mo["equity"]:
        run -= x
        eq_bal.append(max(run, 0.0))
    chart = charts.cashflow(mo["costs"], mo["receipts"], mo["debt"], eq_bal, "תזרים חודשי")
    kp = stats([
        ("תשואה על ההון (IRR)", pct(mt["equity_irr"], 1), f"יעד {pct(a['target_equity_irr']['value'])}" if "target_equity_irr" in a else ""),
        ("IRR פרויקט", pct(mt["project_irr"], 1), "לפני מימון"),
        ("NPV", m(mt["npv"]), f"היוון {pct(a['discount_rate_annual']['value'])}"),
        ("שיא הון עצמי", m(mt["peak_equity"]), f"מכפיל {mt['equity_multiple']:.2f}"),
        ("שיא אשראי", m(mt["peak_debt"]), "יתרה בסוף חודש"),
        ("החזר ההון", f"חודש {mt['equity_payback_month']}", f"מסירה {mt['delivery_month']} · סיום מכירות {mt['sellout_month']}"),
    ])
    st = n["at_recommended_bid"]
    rec = table(["שורה", "בדיקה מהירה", "תזרים חודשי"], [
        ["הכנסות נטו", num(m(n["revenue_net"])), num(m(mt["revenue_net"]))],
        ["מימון וערבויות", num(m(st["finance_cost"])), num(m(mt["interest"] + mt["guarantee_fees"]))],
        ["רווח", num(m(st["profit"])), num(m(mt["profit"]))],
        ["רווח על העלות", num(pct(st["profit_on_cost"], 1)), num(pct(mt["profit_on_cost"], 1))],
    ])
    rows = [["בדיקה מהירה: שווי קרקע שיורי ברווח היעד", num(m(mx["static_residual"], 2))],
            [f"תזרים חודשי: רווח על העלות {pct(a['target_profit_on_cost']['value'])}", num(m(mx["profit_on_cost"], 2))]]
    if mx.get("equity_irr"):
        rows.append([f"תזרים חודשי: תשואה על ההון {pct(a['target_equity_irr']['value'])}", num(m(mx["equity_irr"], 2))])
    if n.get("risk_adjusted_max"):
        ra = n["risk_adjusted_max"]
        rows.append([f"מותאם סיכון: הרף מתקיים ב־{pct(ra['confidence'])} מהתרחישים", num(m(ra["bid"], 2))])
    rows.append(["ההצעה המומלצת", num(m(d["recommended_bid"], 2))])
    return (
        '<h2>מתי הכסף <span class="blue">יוצא ונכנס?</span></h2>'
        f'<p class="lead">התזרים חודש אחר חודש, בליווי בנקאי: הון עצמי קודם, אחריו כספי רוכשים לפי חוק המכר, ורק אז אשראי. עלויות הבנייה מוצמדות למדד ומתפרסות בעקומת S.</p>'
        f'{kp}<div class="card">{chart}<div class="note">עמודות כתומות: עלויות בחודש. עמודות כחולות: תקבולים מרוכשים. הקווים: יתרת האשראי וההון העצמי שבפרויקט. ריחוף מעל עמודה מציג את הסכום.</div></div>'
        f'<div class="grid2"><div class="card"><div class="label">כמה אפשר לשלם, לפי כל רף?</div>{table(["רף", "מחיר מרבי לקרקע"], rows)}'
        '<div class="note">הרף המחייב הוא הנמוך מבין הרפים. המחיר המותאם סיכון נמוך מהבסיס כשהטווחים של ההנחות לא סימטריים.</div></div>'
        f'<div class="card"><div class="label">למה הבדיקה המהירה והתזרים לא מסכימים?</div>{rec}'
        '<div class="note">הבדיקה המהירה מניחה ניצול קבוע של מסגרת האשראי לאורך כל הפרויקט. בתזרים, כספי הרוכשים מממנים את רוב הבנייה, ולכן הריבית בפועל נמוכה בהרבה.</div></div></div>'
    )


def _uncertainty_page(r) -> str:
    n = r["numbers"]
    mc, unc = n["montecarlo"], r["uncertainty"]
    a = r["assumptions"]
    t_irr = a.get("target_equity_irr", {}).get("value")
    pr = mc["profit"]
    h = mc["histogram"]
    hist = charts.histogram(h["edges"], h["counts"], "התפלגות הרווח", lambda v: f"{v / 1e6:,.0f}",
                            [(mc["var5"], f"VaR 5%: {mc['var5'] / 1e6:,.1f}", charts.AMBER), (pr["p50"], f"חציון {pr['p50'] / 1e6:,.1f}", charts.NAVY)],
                            shade_below=mc["var5"])
    kp = stats([
        ("סיכוי להפסד", pct(mc["p_loss"], 1), f"{mc['runs']:,} תרחישים"),
        ("רווח על העלות מתחת ליעד", pct(mc["p_below_target"], 1), f"יעד {pct(a['target_profit_on_cost']['value'])}"),
        ("תשואה על ההון מתחת ליעד", pct(mc.get("p_equity_irr_below_target", 0), 1), f"יעד {pct(t_irr)}" if t_irr else ""),
        ("ES 5%", m(mc["expected_shortfall5"]), "ממוצע 5% הגרועים"),
        ("שגיאת תקן של הממוצע", m(mc["standard_error"], 2), f"{mc['standard_error'] / mc['profit_mean']:.1%} מהממוצע"),
        ("שיא הון, אחוזון 90", m(mc["peak_equity_p90"]), "כמה הון לשריין"),
    ])
    irr = mc["equity_irr"]
    ptab = table(["", "P5", "P10", "P25", "P50", "P75", "P90", "P95"], [
        ["רווח (מיליון ₪)"] + [num(f"{pr[k] / 1e6:,.1f}") for k in ("p5", "p10", "p25", "p50", "p75", "p90", "p95")],
        ["תשואה על ההון", num("—"), num(pct(irr["p10"], 1)), num("—"), num(pct(irr["p50"], 1)), num("—"), num(pct(irr["p90"], 1)), num("—")],
    ])
    drows = sorted(mc["drivers"].items(), key=lambda kv: -abs(kv[1]))
    drivers = charts.hbars([(lab(k), v) for k, v in drows], "מתאם בין כל הנחה לרווח", lambda v: f"{v:+.2f}")
    spec = []
    for k, s in unc["distributions"].items():
        params = " / ".join(val(k, s[p]) for p in ("low", "mode", "high", "mean", "sd") if p in s)
        spec.append([lab(k), DIST.get(s["dist"], s["dist"]), num(params), s.get("why", "")])
    corr = [[" ↔ ".join(lab(x) for x in pair.split("|")), num(f"{v:+.2f}"), num(f"{mc['input_correlation_achieved'].get(pair, 0):+.2f}")]
            for pair, v in unc.get("correlations", {}).items()]
    ra = n.get("risk_adjusted_max")
    ra_html = ""
    if ra:
        rh = ra["histogram"]
        ra_chart = charts.histogram(rh["edges"], rh["counts"], "המחיר המרבי בכל תרחיש", lambda v: f"{v / 1e6:,.0f}",
                                    [(ra["bid"], f"מותאם סיכון {ra['bid'] / 1e6:,.1f}", charts.AMBER),
                                     (r["decision"]["recommended_bid"], "ההצעה", charts.NAVY)])
        w = ra["worth"]
        ra_html = (
            f'<div class="card"><div class="label">כמה שווה הקרקע בכל תרחיש?</div>'
            f'<div>לכל אחד מ־{ra["runs"]} תרחישים חישבנו את המחיר הגבוה ביותר שעדיין עומד ביעד התשואה על ההון. '
            f'המחיר המותאם סיכון הוא האחוזון שמשאיר את היעד ב־{pct(ra["confidence"])} מהתרחישים.</div>{ra_chart}'
            + table(["P10", "P25", "P50", "P75", "P90", "תרחישים שאין בהם מחיר שעומד ביעד"],
                    [[num(f"{w[k] / 1e6:,.1f}") for k in ("p10", "p25", "p50", "p75", "p90")] + [num(pct(ra["below_range"], 1))]])
            + "</div>")
    return (
        '<h2>מה הטווח, ולא רק <span class="blue">הבסיס?</span></h2>'
        f'<p class="lead">סימולציית מונטה קרלו: {mc["runs"]:,} תרחישים, זרע {mc["seed"]}. ההנחות נדגמות יחד עם המתאמים ביניהן (קופולה גאוסית), וכל תרחיש עובר את התזרים החודשי המלא.</p>'
        f'{kp}<div class="card"><div class="label">התפלגות הרווח, במיליוני ₪</div>{hist}'
        '<div class="note">כתום: 5% התרחישים הגרועים. VaR 5% הוא הרווח בגבול שלהם; ES 5% הוא הממוצע שלהם.</div>'
        f'{ptab}</div>'
        f'<div class="card"><div class="label">איזו הנחה מזיזה את התוצאה?</div>{drivers}'
        '<div class="note">מתאם בין ערך ההנחה בתרחיש לבין הרווח. סימן שלילי: ככל שההנחה עולה, הרווח יורד.</div></div>'
        f'<details><summary>ההתפלגויות והמתאמים שהוזנו</summary>{table(["הנחה", "התפלגות", "פרמטרים", "נימוק"], spec)}'
        f'{table(["זוג", "מתאם שהוזן", "מתאם שהתקבל"], corr) if corr else ""}</details>'
        f'{ra_html}'
    )


def _sensitivity_page(r) -> str:
    n = r["numbers"]
    tor = n.get("tornado") or []
    tor_html = ""
    if tor:
        rows = [{"name": lab(t["input"]), "lo": t["profit_at_p10"], "hi": t["profit_at_p90"],
                 "lo_label": val(t["input"], t["p10"]), "hi_label": val(t["input"], t["p90"])} for t in tor]
        chart = charts.tornado(rows, tor[0]["base_profit"], "טורנדו", lambda v: f"{v / 1e6:,.0f}")
        tab = table(["הנחה", "P10", "בסיס", "P90", "רווח ב־P10", "רווח ב־P90", "תשואה על ההון"], [
            [lab(t["input"]), num(val(t["input"], t["p10"])), num(val(t["input"], t["base"])), num(val(t["input"], t["p90"])),
             num(f"{t['profit_at_p10'] / 1e6:,.1f}"), num(f"{t['profit_at_p90'] / 1e6:,.1f}"),
             num(f"{pct(t['irr_at_p10'], 1)} – {pct(t['irr_at_p90'], 1)}")] for t in tor])
        tor_html = (f'<div class="card"><div class="label">טורנדו: הרווח כשכל הנחה לבדה זזה לאחוזון 10 ו־90 שלה</div>{chart}'
                    f'<div class="note">כתום: הרווח כשההנחה באחוזון 10. כחול: באחוזון 90. מיליוני ₪.</div><details><summary>הטבלה</summary>{tab}</details></div>')
    stress = table(["תרחיש", "רווח", "רווח על העלות", "תשואה על ההון", "שיא הון", "שיא אשראי"], [
        [s["scenario"], num(f"{s['profit'] / 1e6:,.1f}"), num(pct(s["profit_on_cost"], 1)),
         num(pct(s["equity_irr"], 1) if s["equity_irr"] is not None else "—"),
         num(f"{s['peak_equity'] / 1e6:,.1f}"), num(f"{s['peak_debt'] / 1e6:,.1f}")] for s in n["stress"]])
    def margin(b, at):
        if at is None:
            return "—"
        k, d = b["input"], at - b["base"]
        if "rate" in k or "index" in k:
            return f"{d * 100:+.1f} נק׳"
        if "months" in k:
            return f"{d:+.1f} חודשים"
        return f"{d / b['base']:+.1%}"

    be = table(["הנחה", "בסיס", "רווח אפס", "מרווח", "יעד רווח", "מרווח"], [
        [lab(b["input"]), num(val(b["input"], b["base"])),
         num(val(b["input"], b["at_zero_profit"]) if b["at_zero_profit"] is not None else "מחוץ לטווח"),
         num(margin(b, b["at_zero_profit"])),
         num(val(b["input"], b["at_target"]) if b["at_target"] is not None else "מחוץ לטווח"),
         num(margin(b, b["at_target"]))] for b in n["breakeven"]])
    return (
        '<h2>מה <span class="blue">שובר</span> את העסקה?</h2>'
        '<p class="lead">שלוש בדיקות: כל הנחה לבדה בקצוות שלה, תרחישי לחץ משולבים, ונקודת השבירה של כל הנחה. כל המספרים בהצעה המומלצת ובתזרים החודשי.</p>'
        f'{tor_html}<div class="card"><div class="label">תרחישי לחץ (מיליוני ₪)</div>{stress}'
        '<div class="note">שיא האשראי בתרחישי הקצב האיטי הוא המספר שצריך להופיע בהסכם הליווי.</div></div>'
        f'<div class="card"><div class="label">נקודות שבירה</div>{be}'
        '<div class="note">באיזה ערך של כל הנחה, כשכל השאר בבסיס, הרווח יורד לאפס או ליעד הרווח על העלות.</div></div>'
    )


def _market_page(r) -> str:
    n = r["numbers"]
    mk, cp = n["market"], n.get("competition")
    t = r["meta"]["tender"]
    reg = mk["regression"]
    names = {"const": "קבוע", "log_bidders": "log(מספר מציעים)", "log_units": "log(יחידות)"}
    reg_html = ""
    if "error" not in reg:
        coef = table(["משתנה", "מקדם", "שגיאת תקן", "t"], [
            [names.get(c["name"], c["name"]), num(f"{c['estimate']:+.3f}"), num(f"{c['se']:.3f}"), num(f"{c['t']:+.2f}")] for c in reg["coefficients"]])
        loo = cp["validation_loo"] if cp else None
        reg_html = (
            '<div class="card"><div class="label">מה קובע כמה מעל השומה יציע הזוכה?</div>'
            f'<div>רגרסיה על מכרזי עבר עם מגרש אחד: log(הצעה זוכה ÷ שומה) מול log(מספר מציעים) ו־log(יחידות). n = {reg["n"]}, R² = {reg["r2"]:.2f}. '
            f'כפל מספר המציעים מזיז את היחס הזוכה ב־{reg["reading"]["doubling_bidders_moves_ratio_by"]:+.0%}.</div>{coef}'
            + (f'<div class="note">בדיקה מחוץ למדגם (השארת אחד בחוץ, {loo["n"]} מכרזים): {pct(loo["coverage80"])} מהזוכים נפלו בתוך טווח ה־80% '
               f'(יעד 80%); ממוצע השגיאה המתוקננת {loo["z_mean"]:+.2f} (יעד 0), סטיית התקן שלה {loo["z_sd"]:.2f} (יעד 1). '
               f'כלומר הטווחים מעט צרים מדי, וההסתברויות להלן אופטימיות במידה.</div>' if loo else "")
            + "</div>")
    comp_html = ""
    if cp:
        sc = table(["מציעים", "יחס זוכה צפוי (חציון)", "טווח 80%", "סיכוי זכייה בהצעה"], [
            [num(k), num(f"{v['median_ratio']:.2f}×"), num(f"{v['pi80'][0]:.2f}× – {v['pi80'][1]:.2f}×"), num(pct(v["p_win_at_bid"]))]
            for k, v in cp["scenarios"].items()])
        b = n.get("bidding")
        cmp = (f' עקומת הזכייה ההיסטורית, שלא יודעת כמה מציעים יהיו, נותנת {pct(b["p_win"])}.' if b else "")
        comp_html = (f'<div class="card"><div class="label">כמה מציעים, ומה הסיכוי שלנו?</div>{sc}'
                     f'<div class="note">ההנחה: {cp["expected_bidders"]} מציעים. ההצעה שלנו היא פי {r["numbers"]["bidding"]["bid_ratio"]:.2f} מהשומה.{cmp}</div></div>')
    ev_html = ""
    if n.get("bid_ev"):
        ev = n["bid_ev"]
        pts = [(g["bid"], g["ev"]) for g in ev["grid"]]
        d = r["decision"]
        chart = charts.curve(pts, "רווח צפוי לפי גובה ההצעה", lambda v: f"{v / 1e6:,.0f}", lambda v: f"{v / 1e6:,.0f}",
                             [(d["recommended_bid"], "ההצעה", charts.NAVY), (ev["best"]["bid"], f"מקסימום {ev['best']['bid'] / 1e6:,.1f}", charts.AMBER)], y0=0)
        rec = min(ev["grid"], key=lambda g: abs(g["bid"] - d["recommended_bid"]))
        ev_html = (
            '<div class="card"><div class="label">איזו הצעה ממקסמת את הרווח הצפוי?</div>'
            f'{chart}<div class="note">רווח צפוי = סיכוי זכייה × רווח בזכייה, במיליוני ₪, לפי ההצעה (ציר אופקי, מיליוני ₪). '
            f'השיא: הצעה של {m(ev["best"]["bid"])}, סיכוי {pct(ev["best"]["p_win"])}, רווח בזכייה {m(ev["best"]["profit"])}. '
            f'ליד ההצעה שלנו: סיכוי {pct(rec["p_win"])}, רווח {m(rec["profit"])}. '
            'המקסימום מתעלם מסיכון: הוא מניח שההנחות של תרחיש הבסיס נכונות, ולכן הוא תקרה לדיון, לא המלצה.</div></div>')
    comps = mk.get("comparables") or []
    comp_rows = [[c["tender"], c.get("neighbourhood") or "", num(c["decided"]), num(c["units"]), num(c["bidders"] if c.get("bidders") else "—"),
                  num(f"{c['ratio']:.2f}×"), num(f"{c['all_in_per_unit'] / 1e3:,.0f}")] for c in comps]
    mine = (r["decision"]["recommended_bid"] + t.get("dev_costs", 0)) / t["units"] if t.get("units") else None
    ratio = mk["ratio"]
    aiu = mk["all_in_per_unit"]
    kp = stats([
        ("יחס זוכה לשומה, חציון", f"{ratio['median']:.2f}×", f"CI90 {ratio['ci90'][0]:.2f}–{ratio['ci90'][1]:.2f} · {ratio['tenders']} מכרזים"),
        ("קרקע ופיתוח ליחידה, חציון", f"{aiu['median'] / 1e3:,.0f} אלף", f"CI90 {aiu['ci90'][0] / 1e3:,.0f}–{aiu['ci90'][1] / 1e3:,.0f} · {aiu['tenders']} מכרזים"),
    ] + ([("שלנו, ליחידה", f"{mine / 1e3:,.0f} אלף", "הצעה ופיתוח ÷ יחידות")] if mine else []))
    return (
        '<h2>מה השוק <span class="blue">משלם?</span></h2>'
        f'<p class="lead">מכרזי רמ״י באותה קטגוריה שהוכרעו לפני {e(r["meta"]["date"])}. רווחי סמך בשיטת bootstrap ברמת המכרז, כדי שמכרז עם הרבה מגרשים לא ישקול יותר.</p>'
        f'{kp}{reg_html}{comp_html}{ev_html}'
        + (f'<div class="card"><div class="label">מכרזים דומים</div>{table(["מכרז", "שכונה", "הוכרע", "יח״ד", "מציעים", "יחס לשומה", "קרקע ופיתוח ליחידה (אלפי ₪)"], comp_rows)}</div>' if comp_rows else "")
    )


def _intel_page(r) -> str:
    it = r["numbers"]["intel"]
    name = it["settlement_name"]
    out = [f'<h2>מי זכה כאן, מתי <span class="blue">ובכמה?</span></h2>'
           f'<p class="lead">כל מה שרמ״י הכריעה ב{e(name)} ובמרחב שלה, מנתוני המכרזים מ־{e(it.get("data_from") or "")} '
           f'(נמשכו {e(it.get("data_fetched") or "")}), עד תאריך הדוח בלבד.</p>']
    hist = it["history"]
    if hist:
        rows = [[num(h["decided"]), h["tender"], h["neighbourhood"] or "", num(h["units"] or "—"),
                 num(f"{h['ratio']:.2f}×" if h["ratio"] else "—"), num(h["bidders"] or "—"),
                 num(f"{h['per_unit'] / 1e3:,.0f}" if h["per_unit"] else "—"), h["winner"] or h["outcome"]] for h in hist]
        out.append(f'<div class="card"><div class="label">היסטוריית המכרזים ב{e(name)}</div>'
                   f'{table(["הוכרע", "מכרז", "שכונה", "יח״ד", "יחס לשומה", "מציעים", "קרקע ופיתוח ליחידה (אלפי ₪)", "זוכה"], rows)}</div>')
    sup = it.get("supply")
    if sup:
        years = " · ".join(f"{y}: {u:,}" for y, u in sup["by_year"].items()) or "—"
        out.append(stats([
            (f"יח״ד שנמכרו ב{name}, 3 שנים", f"{sup['units']:,}", f"{sup['lots']} מגרשים · {years}"),
            ("מגרשים בלי נתון יחידות", f"{sup['units_unknown']}", "לא נספרו"),
        ] + ([("ריכוזיות במרחב (HHI)", f"{it['dominant_region']['hhi']:.2f}",
               f"{it['dominant_region']['distinct_winners']} זוכים שונים · 0 מפוזר, 1 שחקן אחד")] if it.get("dominant_region") and it["dominant_region"]["hhi"] is not None else [])))
    for key, title in (("dominant_settlement", f"השחקנים ב{name}"), ("dominant_region", "השחקנים במרחב")):
        dm = it.get(key)
        if not dm or not dm["top"]:
            continue
        rows = [[x["player"], num(f"{x['units']:,}"), num(pct(x["unit_share"]) if x.get("unit_share") is not None else "—"), num(x["lots"]),
                 num(f"{x['median_ratio']:.2f}×" if x["median_ratio"] else "—"), num(x["last"]),
                 num(f"{x['recent_lots']} / {x['recent_units']:,}")] for x in dm["top"]]
        out.append(f'<div class="card"><div class="label">{e(title)}: מי זכה בהכי הרבה יחידות</div>'
                   f'{table(["שחקן", "יח״ד", "נתח", "מגרשים", "יחס חציוני", "זכייה אחרונה", "12 חודשים אחרונים: מגרשים / יח״ד"], rows)}'
                   '<div class="note">התיאבון של שחקן נמדד במה שזכה בשנה האחרונה. שחקן שזכה הרבה לאחרונה הוא המתחרה שצריך לתמחר מולו, '
                   'אבל ייתכן שגם הגיע לקצה המסגרת שלו. את זה בודקים מחוץ לנתוני רמ״י.</div></div>')
    tr = [t for t in (it.get("trends_region") or []) if t["lots"] >= 3]
    if len(tr) >= 2:
        idx = list(range(len(tr)))
        lbl = {i: t["period"] for i, t in enumerate(tr)}
        c1 = charts.curve([(i, t["median_ratio"] or 0) for i, t in enumerate(tr)], "יחס זוכה לשומה לאורך זמן",
                          lambda v: lbl.get(int(round(v)), ""), lambda v: f"{v:.1f}×", y0=0)
        c2 = charts.curve([(i, t["sold_share"]) for i, t in enumerate(tr)], "שיעור המגרשים שנמכרו",
                          lambda v: lbl.get(int(round(v)), ""), lambda v: f"{v:.0%}", y0=0)
        rows = [[t["period"], num(t["tenders"]), num(t["lots"]), num(pct(t["sold_share"])),
                 num(f"{t['median_ratio']:.2f}×" if t["median_ratio"] else "—"), num(t["median_bidders"] or "—"),
                 num(f"{t['units_sold']:,}")] for t in tr]
        out.append(f'<div class="card"><div class="label">מגמות במרחב, לפי חצי שנה</div><div class="grid2"><div>{c1}<div class="note">יחס זוכה לשומה, חציון</div></div>'
                   f'<div>{c2}<div class="note">שיעור המגרשים שנמכרו</div></div></div>'
                   f'{table(["תקופה", "מכרזים", "מגרשים", "נמכרו", "יחס חציוני", "מציעים (חציון)", "יח״ד שנמכרו"], rows)}</div>')
    oc = it.get("outcomes_region")
    if oc and oc["lots"]:
        rows = [[k, num(v), num(pct(v / oc["lots"]))] for k, v in oc["counts"].items()]
        out.append(f'<div class="card"><div class="label">מה קרה למגרשים במרחב בשנתיים האחרונות</div>{table(["תוצאה", "מגרשים", "שיעור"], rows)}'
                   '<div class="note">מגרשים שלא נמכרו הם הסימן הישיר לשוק שמתקרר: אין הצעות, או הצעות מתחת למחיר המינימום.</div></div>')
    return "".join(out)


def _research_page(r) -> str:
    res = r.get("research") or {}
    cards = []
    for key in ["itay", "noa", "adam", "maya", "yael", "erez"]:
        items = res.get(key) or []
        if not items:
            continue
        name, role = AGENTS[key]
        rows = []
        for i in items:
            ok = i.get("status") == "נבדק"
            chip = f'<span class="chip {"c-high" if ok else "c-low"}">{"נבדק" if ok else "פתוח"}</span>'
            crit = ' <span class="chip c-medium">קריטי</span>' if i.get("critical") else ""
            rows.append([f"<td>{chip}{crit}</td>", i["check"], i.get("finding") or i.get("why") or "",
                         f'<td style="font-size:14px">{e(i.get("source") or "")}<br><span class="muted">{e(i.get("as_of") or "")}</span></td>'])
        cards.append(f'<div class="card"><div class="label">{e(name)} · {e(role)}</div>{table(["סטטוס", "מה נבדק", "מה נמצא", "מקור"], rows)}</div>')
    return ('<h2>מה כל אחד <span class="blue">בדק?</span></h2>'
            '<p class="lead">מעבר למודל, כל סוכן בודק את הנתונים שהזווית שלו דורשת: תחרות, שוק, קצב מכירות, מגמות, תכנון העירייה והשחקנים. '
            'מה שלא נבדק מסומן "פתוח", ובדיקה פתוחה שמוגדרת קריטית לא מאפשרת "לגשת" בלי תנאים.</p>' + "".join(cards))


def render(r: dict) -> str:
    meta, n, d = r["meta"], r["numbers"], r["decision"]
    errors = check(r)
    at = n["at_recommended_bid"]
    b = n.get("bidding")
    sections: list[tuple[str, str]] = []

    # The question
    a = r["assumptions"]
    mc, cp, ra = n.get("montecarlo"), n.get("competition"), n.get("risk_adjusted_max")
    if mc and ra:
        kpis = [
            ("הצעה מומלצת", m(d["recommended_bid"], 2), f"פי {d['recommended_bid'] / b['appraisal']:.2f} מהשומה" if b else ""),
            ("מחיר מרבי מותאם סיכון", m(ra["bid"], 2), f"יעד תשואה ב־{pct(ra['confidence'])} מהתרחישים"),
            ("תשואה על ההון, חציון", pct(mc["equity_irr"]["p50"], 1), f"P10 {pct(mc['equity_irr']['p10'])} · P90 {pct(mc['equity_irr']['p90'])}"),
            ("סיכוי זכייה", pct(cp["p_win_at_bid"]) if cp else pct(b["p_win"]) if b else "—",
             f"ב־{cp['expected_bidders']} מציעים" if cp else "היסטורי"),
            ("סיכוי להפסד", pct(mc["p_loss"], 1), f"רווח P5 {mc['profit']['p5'] / 1e6:,.1f} מ׳"),
        ]
    else:
        kpis = [
            ("מחיר מרבי לקרקע", m(n["residual_land_value"], 2), f"ברווח יעד {pct(a['target_profit_on_cost']['value'])}"),
            ("הצעה מומלצת", m(d["recommended_bid"], 2), f"רווח {pct(at['profit_on_cost'], 1)} על העלות"),
        ]
        if b:
            kpis.append(("סיכוי זכייה היסטורי", pct(b["p_win"]), f"פי {b['bid_ratio']:.2f} מהשומה"))
        kpis.append(("מרווח ביטחון", pct(n["breakeven_price_drop"], 1), "ירידת מחיר עד רווח אפס"))
    kpi_html = "".join(f'<div class="kpi"><small>{e(x)}</small><strong>{e(v)}</strong><small>{e(s)}</small></div>' for x, v, s in kpis)
    err_html = (
        '<div class="errors">הדוח לא עבר את בדיקת האיכות ואינו מוצג כהמלצה:<br>' + "<br>".join(map(e, errors)) + "</div>"
        if errors else ""
    )
    sections.append(("דוח היתכנות",
        f'{err_html}<h1>{e(r["question"]["lead"])}<br><span class="blue">{e(r["question"]["ask"])}</span></h1>'
        f'<p class="lead">{e(r["question"]["sub"])}</p>'
        f'<div class="navy"><div class="label">{e(meta["title"])} · ההחלטה</div>'
        f'<div style="margin:6px 0 10px"><span class="verdict">{e(d["verdict"])}</span></div>{e(d["rationale"])}'
        f'<div class="kpis">{kpi_html}</div></div>'
        f'<p class="muted">{e(meta["data_note"])}</p>'))

    # The seven angles
    order = ["itay", "noa", "adam", "maya", "yael", "erez"]
    sections.append(("שבע זוויות", '<h2>מה כל אחד <span class="blue">רואה?</span></h2>' + "".join(_agent(k, r["agents"][k]) for k in order)))
    if r.get("research"):
        sections.append(("מה נבדק", _research_page(r)))
    if n.get("intel"):
        sections.append(("מודיעין", _intel_page(r)))

    # The numbers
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
    sections.append(("בדיקה מהירה",
        '<h2>כמה אפשר <span class="blue">לשלם?</span></h2>'
        f'<p class="lead">{e(t["units"])} יח״ד על {t["plot_sqm"]:,} מ״ר · תוכנית {e(t["plan"])} · נסגר {e(t["closing"])}. '
        'שווי קרקע שיורי: הכנסות פחות עלויות ורווח יעד, בנוסחה סגורה. זו נקודת הפתיחה; העמודים הבאים בודקים אותה.</p>'
        f'<table><tr><th>שורה</th><th style="text-align:left">סכום</th></tr>{money}</table>'
        f'<div class="card"><div class="label">מה קורה אם טעינו במחיר או בעלות?</div>{_heat(n["sensitivity"], d["recommended_bid"])}</div>'
        f'{bid_html}'))

    if "cashflow" in n:
        sections.append(("תזרים", _cashflow_page(r)))
    if mc:
        sections.append(("אי ודאות", _uncertainty_page(r)))
    if "stress" in n:
        sections.append(("רגישות ולחץ", _sensitivity_page(r)))
    if "market" in n:
        sections.append(("שוק ותחרות", _market_page(r)))

    # Assumptions
    conf = {"high": "גבוהה", "medium": "בינונית", "low": "נמוכה"}
    arow = []
    for k, v in r["assumptions"].items():
        who = AGENTS.get(v.get("owner", ""), ("",))[0]
        x = v["value"]
        shown = pct(x, 1) if isinstance(x, float) and x < 1 else f"{x:,.0f}"
        arow.append(
            f"<tr><td>{e(k)}</td><td class='num'>{shown}</td><td>{e(v['source'])}</td><td style='white-space:nowrap'>{e(v['as_of'])}</td>"
            f"<td><span class='chip c-{e(v.get('confidence', 'medium'))}'>{conf.get(v.get('confidence', 'medium'), '')}</span></td><td>{e(who)}</td></tr>"
        )
    stale = "".join(f"<li>{e(s)}</li>" for s in n["stale_inputs"])
    missing = "".join(f"<li>{e(s)}</li>" for s in r["missing"])
    limits = "".join(f"<li>{e(s)}</li>" for s in n["limits"])
    sections.append(("ההנחות",
        '<h2>על מה זה <span class="blue">נשען?</span></h2>'
        '<p class="lead">לכל מספר יש מקור, תאריך ורמת ודאות. מספר בלי תאריך אינו נתון.</p>'
        f'<table class="t"><tr><th>הנחה</th><th>ערך</th><th>מקור</th><th>נכון ל־</th><th>ודאות</th><th>אחראי</th></tr>{"".join(arow)}</table>'
        f'<div class="grid2"><div class="card"><div class="label">ראיות שחסרות לנו</div><ul>{missing}</ul>'
        f'{"<div class=label>נתונים ישנים</div><ul>" + stale + "</ul>" if stale else ""}</div>'
        f'<div class="card"><div class="label">מה המודל לא מחשב</div><ul class="muted">{limits}</ul></div></div>'))

    # The case against
    cc = r["counter_case"]
    pm = "".join(
        f'<div class="card"><div class="label">{e(p["cause"])}</div>סבירות: {e(p.get("likelihood", "—"))} · '
        f'סימן מוקדם: {e(p["early_signal"])}</div>'
        for p in r["premortem"]
    )
    sections.append(("הטיעון נגד",
        '<h2>למה <span class="blue">לא?</span></h2>'
        + _agent(cc["by"], {"headline": "הטיעון החזק ביותר נגד ההמלצה", "finding": cc["argument"], "question": cc["answer"]}).replace(
            "שאלה שעשויה לשנות את ההחלטה · ", "התשובה · ")
        + '<div class="tint"><div class="label">ניתוח לאחר כישלון</div>'
        f'שנתיים אחרי הזכייה, הפרויקט בהפסד. מה הכי סביר שקרה?</div>{pm}'))

    # Leaving the room
    alts = "".join(
        f'<div class="card"><div class="label">{e(x["name"])}</div>{e(x["cost"])}<div class="muted">עדיפה כאשר: {e(x["when_better"])}</div></div>'
        for x in r["alternatives"]
    )
    conds = "".join(f"<tr><td>{e(c['what'])}</td><td>{e(c['owner'])}</td><td style='white-space:nowrap'>{e(c['by'])}</td></tr>" for c in d.get("conditions") or [])
    cond_html = f'<table><tr><th>תנאי</th><th>אחראי</th><th>עד</th></tr>{conds}</table>' if conds else ""
    ns = r["next_step"]
    sheet = "".join(
        f"<tr><td>{e(k)}</td><td>{e(ns[f])}</td></tr>"
        for k, f in [("הצעד הבא", "action"), ("אחראי", "owner"), ("מועד", "due"), ("מדד הצלחה", "success"), ("תנאי לעצירה", "stop")]
    )
    sections.append(("ההחלטה",
        '<h2>עם מה יוצאים <span class="blue">מהחדר?</span></h2>'
        + _agent("mike", r["agents"]["mike"])
        + f'<div class="grid2">{alts}</div>{cond_html}'
        f'<div class="tint"><div class="label">שאלת הסיום של מייק</div>{e(r["flip_fact"])}</div>'
        f'<table><tr><th>מה מתעדים</th><th>בפרויקט הזה</th></tr>{sheet}</table>'
        '<p class="muted">ההנהלה האנושית מחליטה. הדוח מרכז את הראיות ואת החלופות.</p>'))

    # Retro, once the result is known
    if r.get("retro"):
        rt = r["retro"]
        sections.append(("בדיעבד",
            '<h2>מה קרה <span class="blue">בפועל?</span></h2>'
            f'<div class="navy"><div class="label">התוצאה · נכתב {e(rt["written"])}</div>{e(rt["outcome"])}</div>'
            f'<div class="tint"><div class="label">הלקח שנשמר לפעם הבאה</div>{e(rt["lesson"])}</div>'))

    total = len(sections)
    pages = "".join(f'<section class="page">{_top(title, i)}{body}{_foot(meta, i, total)}</section>'
                    for i, (title, body) in enumerate(sections, 1))
    return (
        f'<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(meta["title"])} · דוח היתכנות</title>'
        f'<meta name="claude:search" content="דוח היתכנות למכרז קרקע של רמ״י: שווי קרקע שיורי, תזרים חודשי בליווי בנקאי ו־IRR, סימולציית מונטה קרלו עם VaR, מחיר מרבי מותאם סיכון, טורנדו, תרחישי לחץ, נקודות שבירה, רגרסיית תחרות לפי מספר מציעים, רווח צפוי לפי הצעה, הטיעון נגד ודף הכרעה. בעברית, רקע שמנת, נייבי וכחול. נקרא גם דוח אפס או ניתוח כלכלי לעסקה.">'
        f"<style>{CSS}</style></head><body>{pages}</body></html>"
    )
