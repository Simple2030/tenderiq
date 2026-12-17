"""Writes CSV/JSON journals and a self-contained HTML report (Hebrew, RTL)."""
from __future__ import annotations

import csv
import html
import json
import math
from pathlib import Path


def summary(engine) -> dict:
    b, cfg = engine.broker, engine.cfg
    trades, days = b.trades, engine.daily
    start = cfg.risk.starting_equity
    end = b.equity()
    wins = [t for t in trades if t.net_pnl > 0]
    losses = [t for t in trades if t.net_pnl <= 0]
    gross_win = sum(t.net_pnl for t in wins)
    gross_loss = -sum(t.net_pnl for t in losses)
    peak, mdd = start, 0.0
    for _, eq in engine.equity_curve:
        peak = max(peak, eq)
        mdd = max(mdd, 1 - eq / peak)
    rets = [d["pnl_pct"] / 100 for d in days]
    mean = sum(rets) / len(rets) if rets else 0.0
    sd = math.sqrt(sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)) if len(rets) > 1 else 0.0
    return {
        "start_equity": start, "end_equity": round(end, 2),
        "total_return_pct": round((end / start - 1) * 100, 2),
        "days": len(days), "trades": len(trades),
        "trades_per_day": round(len(trades) / len(days), 1) if days else 0,
        "win_rate_pct": round(len(wins) / len(trades) * 100, 1) if trades else 0.0,
        "avg_win": round(gross_win / len(wins), 2) if wins else 0.0,
        "avg_loss": round(-gross_loss / len(losses), 2) if losses else 0.0,
        "profit_factor": round(gross_win / gross_loss, 2) if gross_loss else None,
        "avg_r": round(sum(t.r_multiple for t in trades) / len(trades), 2) if trades else 0.0,
        "total_costs": round(b.total_costs, 2),
        "spread_and_slippage": round(b.total_slippage, 2),
        "gross_pnl_before_costs": round(sum(t.gross_pnl for t in trades), 2),
        "max_drawdown_pct": round(mdd * 100, 2),
        "avg_daily_return_pct": round(mean * 100, 3),
        "sharpe_annualized": round(mean / sd * math.sqrt(252), 2) if sd else None,
        "days_hit_3pct": sum(1 for d in days if d["hit_3pct_target"]),
        "green_days": sum(1 for d in days if d["pnl"] > 0),
        "by_strategy": by_strategy(trades),
        "learning": engine.allocator.snapshot(),
    }


def by_strategy(trades) -> dict:
    out = {}
    for name in sorted({t.strategy for t in trades}):
        ts = [t for t in trades if t.strategy == name]
        w = [t.net_pnl for t in ts if t.net_pnl > 0]
        l = [-t.net_pnl for t in ts if t.net_pnl <= 0]
        out[name] = {"trades": len(ts), "net_pnl": round(sum(t.net_pnl for t in ts), 2),
                     "win_rate_pct": round(len(w) / len(ts) * 100, 1),
                     "avg_r": round(sum(t.r_multiple for t in ts) / len(ts), 3),
                     "profit_factor": round(sum(w) / sum(l), 2) if sum(l) else None}
    return out


def write_all(engine, out_dir: Path, title: str, data_note: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    s = summary(engine)
    with open(out_dir / "trades.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["strategy", "symbol", "side", "qty", "entry_time", "entry_price", "exit_time", "exit_price",
                    "gross_pnl", "costs", "net_pnl", "r_multiple", "exit_reason", "entry_reason"])
        for t in engine.broker.trades:
            w.writerow([t.strategy, t.symbol, t.side.value, t.qty, t.entry_ts.isoformat(), f"{t.entry_price:.4f}",
                        t.exit_ts.isoformat(), f"{t.exit_price:.4f}", f"{t.gross_pnl:.2f}", f"{t.costs:.2f}",
                        f"{t.net_pnl:.2f}", f"{t.r_multiple:.3f}", t.exit_reason, t.reason])
    with open(out_dir / "daily.csv", "w", newline="") as f:
        if engine.daily:
            w = csv.DictWriter(f, fieldnames=list(engine.daily[0]))
            w.writeheader()
            w.writerows(engine.daily)
    (out_dir / "summary.json").write_text(json.dumps(s, indent=2, ensure_ascii=False))
    (out_dir / "events.json").write_text(json.dumps(engine.events, indent=1, ensure_ascii=False))
    path = out_dir / "report.html"
    path.write_text(_html(engine, s, title, data_note), encoding="utf-8")
    return path


def _svg_equity(curve, start, w=900, h=260) -> str:
    if len(curve) < 2:
        return "<p>אין מספיק נתונים לגרף</p>"
    step = max(1, len(curve) // 1500)
    pts = curve[::step] + [curve[-1]]
    vals = [v for _, v in pts] + [start]
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.08 or 1
    lo, hi = lo - pad, hi + pad
    X = lambda i: 50 + i * (w - 60) / (len(pts) - 1)
    Y = lambda v: 10 + (hi - v) * (h - 40) / (hi - lo)
    path = " ".join(f"{'M' if i == 0 else 'L'}{X(i):.1f},{Y(v):.1f}" for i, (_, v) in enumerate(pts))
    color = "#1a7f37" if pts[-1][1] >= start else "#c62828"
    ticks = "".join(f'<text x="44" y="{Y(lo + (hi - lo) * k / 4) + 4:.0f}" text-anchor="end">'
                    f'${(lo + (hi - lo) * k / 4) / 1000:,.1f}k</text>' for k in range(5))
    return (f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="עקומת הון" style="width:100%;direction:ltr">'
            f'<g font-size="11" fill="#666">{ticks}</g>'
            f'<line x1="50" x2="{w-10}" y1="{Y(start):.1f}" y2="{Y(start):.1f}" stroke="#999" stroke-dasharray="4 4"/>'
            f'<path d="{path}" fill="none" stroke="{color}" stroke-width="2"/></svg>')


def _html(engine, s, title, data_note) -> str:
    cfg = engine.cfg
    money = lambda v: f"-${abs(v):,.2f}" if v < 0 else f"${v:,.2f}"
    pf = s["profit_factor"] if s["profit_factor"] is not None else "—"
    kpis = [("הון סופי", money(s["end_equity"])), ("תשואה כוללת", f'{s["total_return_pct"]:+.2f}%'),
            ("תשואה יומית ממוצעת", f'{s["avg_daily_return_pct"]:+.3f}%'),
            ("ימים שהגיעו ל-3%", f'{s["days_hit_3pct"]} / {s["days"]}'),
            (f'עסקאות ({s["trades_per_day"]} ליום)', s["trades"]), ("אחוז הצלחה", f'{s["win_rate_pct"]}%'),
            ("Profit Factor", pf), ("ירידה מקסימלית", f'{s["max_drawdown_pct"]}%'),
            ("עמלות ואגרות", money(s["total_costs"])), ("מרווח והחלקה", money(s["spread_and_slippage"])), ("רווח לפני עמלות", money(s["gross_pnl_before_costs"]))]
    kpi_html = "".join(f'<div class="kpi"><div class="l">{k}</div><div class="v">{v}</div></div>' for k, v in kpis)
    day_rows = "".join(
        f'<tr><td>{d["date"]}</td><td class="{"g" if d["pnl"] > 0 else "r"}">{money(d["pnl"])}</td>'
        f'<td class="{"g" if d["pnl"] > 0 else "r"}">{d["pnl_pct"]:+.2f}%</td><td>{d["trades"]}</td>'
        f'<td>{d["win_rate"]}%</td><td>{money(d["costs"])}</td><td>{"✔" if d["hit_3pct_target"] else ""}</td>'
        f'<td>{html.escape(d["halt"])}</td></tr>' for d in engine.daily)
    trade_rows = "".join(
        f'<tr><td>{t.entry_ts:%m-%d %H:%M}</td><td>{t.strategy} · {t.symbol}</td><td>{"קנייה" if t.side.value == "long" else "שורט"}</td>'
        f'<td>{t.qty}</td><td>{t.entry_price:.2f}</td><td>{t.exit_ts:%H:%M}</td><td>{t.exit_price:.2f}</td>'
        f'<td>{t.exit_reason}</td><td>{money(t.costs)}</td>'
        f'<td class="{"g" if t.net_pnl > 0 else "r"}">{money(t.net_pnl)}</td><td>{t.r_multiple:+.2f}</td></tr>'
        for t in engine.broker.trades[-300:])
    c, r = cfg.costs, cfg.risk
    lw = s.get("learning", {})
    strat_rows = "".join(
        f'<tr><td>{k}</td><td>{v["trades"]}</td><td class="{"g" if v["net_pnl"] > 0 else "r"}">{money(v["net_pnl"])}</td>'
        f'<td>{v["win_rate_pct"]}%</td><td>{v["avg_r"]:+.3f}</td><td>{v["profit_factor"] if v["profit_factor"] is not None else "—"}</td>'
        f'<td>{lw.get(k, {}).get("weight", 1.0)}</td></tr>' for k, v in s.get("by_strategy", {}).items())
    return f"""<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title>
<style>
body{{font-family:system-ui,-apple-system,"Segoe UI",Arial,sans-serif;margin:0;background:#f6f7f9;color:#1d1d1f}}
main{{max-width:1100px;margin:auto;padding:24px}} h1{{margin:0 0 4px;font-size:24px}} h2{{font-size:17px;margin:28px 0 10px}}
.note{{background:#fff4e5;border:1px solid #f0c36d;padding:10px 14px;border-radius:8px;font-size:14px}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:10px}}
.kpi{{background:#fff;border-radius:10px;padding:12px 14px;box-shadow:0 1px 2px #0001}}
.kpi .l{{font-size:12px;color:#666}} .kpi .v{{font-size:20px;font-weight:600;margin-top:4px;direction:ltr;text-align:right}}
.card{{background:#fff;border-radius:10px;padding:14px;box-shadow:0 1px 2px #0001;overflow-x:auto}}
table{{border-collapse:collapse;width:100%;font-size:13px}} th,td{{padding:6px 8px;border-bottom:1px solid #eee;text-align:right;white-space:nowrap}}
th{{color:#555;font-weight:600;background:#fafafa;position:sticky;top:0}} .g{{color:#1a7f37}} .r{{color:#c62828}}
ul{{font-size:14px;line-height:1.7}}
</style></head><body><main>
<h1>{html.escape(title)}</h1><div style="color:#666;font-size:14px;margin-bottom:12px">אסטרטגיות: {" + ".join(x.name for x in engine.strategies)} · הון התחלתי {money(r.starting_equity)} · יעד יומי {r.daily_profit_target_pct:.0%}</div>
<div class="note">{data_note}</div>
<h2>תמונת מצב</h2><div class="kpis">{kpi_html}</div>
<h2>עקומת הון</h2><div class="card">{_svg_equity(engine.equity_curve, r.starting_equity)}</div>
<h2>ביצועים לפי אסטרטגיה</h2><div class="card"><table><tr><th>אסטרטגיה</th><th>עסקאות</th><th>נטו</th><th>הצלחה</th><th>R ממוצע</th><th>Profit Factor</th><th>משקל נוכחי (למידה)</th></tr>{strat_rows}</table></div>
<h2>ביצועים לפי יום</h2><div class="card"><table><tr><th>תאריך</th><th>רווח/הפסד</th><th>%</th><th>עסקאות</th><th>הצלחה</th><th>עלויות</th><th>3%?</th><th>עצירה</th></tr>{day_rows}</table></div>
<h2>יומן עסקאות</h2><div class="card" style="max-height:520px"><table><tr><th>כניסה</th><th>אסטרטגיה · מניה</th><th>כיוון</th><th>כמות</th><th>מחיר כניסה</th><th>יציאה</th><th>מחיר יציאה</th><th>סיבה</th><th>עלויות</th><th>נטו</th><th>R</th></tr>{trade_rows}</table></div>
<h2>כללי המערכת</h2><div class="card"><ul>
<li>סיכון לעסקה: {r.risk_per_trade_pct:.1%} מההון · פוזיציה מקסימלית {r.max_position_pct:.0%} · עד {r.max_open_positions} פוזיציות פתוחות · עד {r.max_trades_per_day} עסקאות ביום</li>
<li>עצירה יומית: הפסד {r.daily_loss_limit_pct:.0%} או רווח {r.daily_profit_target_pct:.0%} ← סגירת הכול וסיום היום</li>
<li>אין כניסות אחרי {r.no_new_entries_after:%H:%M}, סגירת כל הפוזיציות ב-{r.flatten_at:%H:%M} (שעון ניו יורק). אין החזקה ללילה.</li>
<li>עמלה ${c.commission_per_share}/מניה (מינימום ${c.commission_min:.2f}) · עמלת SEC ו-FINRA TAF במכירות · מרווח {c.half_spread_bps} נ"ב + החלקה {c.slippage_bps} נ"ב לכל צד</li>
<li>כניסה במחיר הפתיחה של הנר הבא (בלי הצצה לעתיד). אם סטופ ויעד באותו נר, מניחים שהסטופ נפגע.</li>
</ul></div></main></body></html>"""
