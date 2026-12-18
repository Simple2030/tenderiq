"""Small inline SVG charts for the report: no library, no network, the same output for the same numbers.

Rules taken from the data-visualisation method the report follows: one y-axis per chart, 2px lines,
thin bars with a gap, gridlines recessive, every series named on the chart itself, a <title> on every
mark for the hover value, and a table of the same numbers next to each chart. Royal blue and amber
(#D9822B) are the two series colours (checked for colour-blind separation); navy is kept for text.
"""

from __future__ import annotations

import html
import math

BLUE, AMBER, NAVY, MUTED, GRID = "#405FF5", "#D9822B", "#101D39", "#485575", "#e4e1d6"
W, H = 760, 300
L, R, T, B = 64, 24, 24, 44


def _e(x) -> str:
    return html.escape(str(x))


def _frame(body: str, label: str, h: int = H) -> str:
    return (f'<svg viewBox="0 0 {W} {h}" width="100%" role="img" aria-label="{_e(label)}" '
            f'style="direction:ltr;background:#fff;border-radius:12px">{body}</svg>')


def _ticks(lo: float, hi: float, n: int = 5) -> list[float]:
    """Round tick values that cover [lo, hi]."""
    span = hi - lo or 1.0
    raw = span / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw)
    start = (lo // step) * step
    out, v = [], start
    while v <= hi + step * 0.001:
        if v >= lo - step * 0.001:
            out.append(round(v, 10))
        v += step
    return out


class Axes:
    def __init__(self, x0, x1, y0, y1, h=H):
        self.x0, self.x1, self.y0, self.y1, self.h = x0, x1, y0, y1, h

    def X(self, x):
        return L + (W - L - R) * (x - self.x0) / ((self.x1 - self.x0) or 1)

    def Y(self, y):
        return self.h - B - (self.h - T - B) * (y - self.y0) / ((self.y1 - self.y0) or 1)

    def grid(self, yfmt, xticks=None, xfmt=str) -> str:
        out = []
        for v in _ticks(self.y0, self.y1):
            out.append(f'<line x1="{L}" x2="{W - R}" y1="{self.Y(v):.1f}" y2="{self.Y(v):.1f}" stroke="{GRID}"/>'
                       f'<text x="{L - 8}" y="{self.Y(v) + 4:.1f}" font-size="12" text-anchor="end" fill="{MUTED}">{_e(yfmt(v))}</text>')
        for v in xticks or []:
            out.append(f'<text x="{self.X(v):.1f}" y="{self.h - B + 18}" font-size="12" text-anchor="middle" fill="{MUTED}">{_e(xfmt(v))}</text>')
        if self.y0 < 0 < self.y1:
            out.append(f'<line x1="{L}" x2="{W - R}" y1="{self.Y(0):.1f}" y2="{self.Y(0):.1f}" stroke="{NAVY}" stroke-width="1"/>')
        return "".join(out)

    def vmark(self, x, label, color=NAVY, row=0, dash=True) -> str:
        X = self.X(x)
        anchor = "end" if X > W * 0.72 else "start"
        dx = -6 if anchor == "end" else 6
        d = ' stroke-dasharray="5 4"' if dash else ""
        return (f'<line x1="{X:.1f}" x2="{X:.1f}" y1="{T}" y2="{self.h - B}" stroke="{color}" stroke-width="2"{d}/>'
                f'<text x="{X + dx:.1f}" y="{T + 14 + 17 * row}" font-size="13" font-weight="700" fill="{NAVY}" '
                f'text-anchor="{anchor}" paint-order="stroke" stroke="#fff" stroke-width="4">{_e(label)}</text>')


def histogram(edges, counts, label, xfmt, marks=(), color=BLUE, shade_below=None) -> str:
    """Bars for a simulated distribution; `marks` are (x, text, colour) vertical lines.
    Bars left of `shade_below` take the second colour (the outcomes under a threshold)."""
    n = sum(counts) or 1
    ax = Axes(edges[0], edges[-1], 0, max(counts) / n * 1.12)
    bars = []
    for i, c in enumerate(counts):
        x0, x1 = ax.X(edges[i]) + 1, ax.X(edges[i + 1]) - 1
        col = AMBER if shade_below is not None and edges[i + 1] <= shade_below else color
        bars.append(f'<rect x="{x0:.1f}" y="{ax.Y(c / n):.1f}" width="{max(x1 - x0, 1):.1f}" height="{ax.Y(0) - ax.Y(c / n):.1f}" '
                    f'fill="{col}" rx="2"><title>{_e(xfmt(edges[i]))}–{_e(xfmt(edges[i + 1]))}: {c / n:.1%}</title></rect>')
    xt = _ticks(edges[0], edges[-1], 6)
    body = ax.grid(lambda v: f"{v:.0%}", xt, xfmt) + "".join(bars)
    body += "".join(ax.vmark(x, t, c, i) for i, (x, t, c) in enumerate(marks))
    return _frame(body, label)


def cashflow(months_costs, months_receipts, debt, equity_balance, label) -> str:
    """Monthly costs (down, amber) and buyers' receipts (up, blue) as bars; the credit line balance
    and the equity in the project as lines, all on one shekel axis."""
    k = len(months_costs)
    lo = -max(max(months_costs), 1) * 1.15
    hi = max(max(months_receipts), max(debt), max(equity_balance), 1) * 1.08
    ax = Axes(-0.5, k - 0.5, lo, hi)
    bw = (W - L - R) / k * 0.8
    out = [ax.grid(lambda v: f"{v / 1e6:,.0f}", list(range(0, k, 6)), lambda v: f"{int(v)}")]
    for i in range(k):
        c, r = months_costs[i], months_receipts[i]
        if r:
            out.append(f'<rect x="{ax.X(i) - bw / 2:.1f}" y="{ax.Y(r):.1f}" width="{bw:.1f}" height="{ax.Y(0) - ax.Y(r):.1f}" fill="{BLUE}" opacity=".55" rx="1">'
                       f'<title>חודש {i}: תקבולים {r / 1e6:,.2f} מ׳</title></rect>')
        if c:
            out.append(f'<rect x="{ax.X(i) - bw / 2:.1f}" y="{ax.Y(0):.1f}" width="{bw:.1f}" height="{ax.Y(-c) - ax.Y(0):.1f}" fill="{AMBER}" opacity=".55" rx="1">'
                       f'<title>חודש {i}: עלויות {c / 1e6:,.2f} מ׳</title></rect>')

    def line(vals, color, name):
        pts = " ".join(f"{ax.X(i):.1f},{ax.Y(v):.1f}" for i, v in enumerate(vals))
        j = max(range(k), key=lambda i: vals[i])
        return (f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2.5"/>'
                f'<circle cx="{ax.X(j):.1f}" cy="{ax.Y(vals[j]):.1f}" r="4" fill="{color}" stroke="#fff" stroke-width="2"><title>{_e(name)}: {vals[j] / 1e6:,.1f} מ׳ בחודש {j}</title></circle>'
                f'<text x="{ax.X(j) + 8:.1f}" y="{ax.Y(vals[j]) - 6:.1f}" font-size="13" font-weight="700" fill="{NAVY}">{_e(name)} {vals[j] / 1e6:,.1f}</text>')

    out.append(line(equity_balance, NAVY, "הון עצמי בפרויקט"))
    out.append(line(debt, BLUE, "יתרת אשראי"))
    out.append(f'<text x="{W - R}" y="{ax.Y(lo) - 6:.1f}" font-size="12" text-anchor="end" fill="{MUTED}">חודש מתחילת הפרויקט · מיליוני ₪</text>')
    return _frame("".join(out), label)


def tornado(rows, base, label, fmt) -> str:
    """One bar per input from its P10 outcome to its P90 outcome, sorted by swing, around the base."""
    h = T + B + 34 * len(rows)
    lo = min(min(r["lo"], r["hi"]) for r in rows + [{"lo": base, "hi": base}])
    hi = max(max(r["lo"], r["hi"]) for r in rows + [{"lo": base, "hi": base}])
    pad = (hi - lo) * 0.08
    ax = Axes(lo - pad, hi + pad, 0, 1, h)
    left = 190
    X = lambda v: left + (W - left - R) * (v - ax.x0) / (ax.x1 - ax.x0)  # noqa: E731
    out = []
    for v in _ticks(ax.x0, ax.x1, 6):
        out.append(f'<line x1="{X(v):.1f}" x2="{X(v):.1f}" y1="{T}" y2="{h - B}" stroke="{GRID}"/>'
                   f'<text x="{X(v):.1f}" y="{h - B + 18}" font-size="12" text-anchor="middle" fill="{MUTED}">{_e(fmt(v))}</text>')
    for i, r in enumerate(rows):
        y = T + 34 * i + 6
        a, b = sorted((r["lo"], r["hi"]))
        out.append(f'<text x="{left - 10}" y="{y + 15}" font-size="13" text-anchor="end" fill="{NAVY}">{_e(r["name"])}</text>')
        # the outcome at the input's P10 in amber, at its P90 in blue, each drawn from the base
        for v, col, which in ((r["lo"], AMBER, r["lo_label"]), (r["hi"], BLUE, r["hi_label"])):
            x0, x1 = sorted((X(base), X(v)))
            out.append(f'<rect x="{x0:.1f}" y="{y}" width="{max(x1 - x0, 1):.1f}" height="22" fill="{col}" rx="3">'
                       f'<title>{_e(r["name"])} = {_e(which)}: {_e(fmt(v))}</title></rect>')
        out.append(f'<text x="{X(b) + 6:.1f}" y="{y + 15}" font-size="12" fill="{MUTED}">{_e(fmt(b - a))}</text>')
    out.append(f'<line x1="{X(base):.1f}" x2="{X(base):.1f}" y1="{T - 6}" y2="{h - B}" stroke="{NAVY}" stroke-width="2"/>'
               f'<text x="{X(base):.1f}" y="{T - 10}" font-size="12" font-weight="700" text-anchor="middle" fill="{NAVY}">בסיס {_e(fmt(base))}</text>')
    return _frame("".join(out), label, h)


def hbars(rows, label, fmt) -> str:
    """Signed horizontal bars, e.g. each input's correlation with the outcome."""
    h = T + B + 30 * len(rows)
    left, mid = 190, (190 + W - R) / 2
    span = max(abs(v) for _, v in rows) or 1
    X = lambda v: mid + (W - R - mid - 40) * v / span  # noqa: E731
    out = [f'<line x1="{mid}" x2="{mid}" y1="{T - 6}" y2="{h - B + 6}" stroke="{NAVY}"/>']
    for i, (name, v) in enumerate(rows):
        y = T + 30 * i
        x0, x1 = sorted((X(0), X(v)))
        col = BLUE if v >= 0 else AMBER
        out.append(f'<text x="{left - 10}" y="{y + 14}" font-size="13" text-anchor="end" fill="{NAVY}">{_e(name)}</text>'
                   f'<rect x="{x0:.1f}" y="{y}" width="{max(x1 - x0, 1):.1f}" height="20" fill="{col}" rx="3"><title>{_e(name)}: {_e(fmt(v))}</title></rect>'
                   f'<text x="{(x1 + 6) if v >= 0 else (x0 - 6):.1f}" y="{y + 14}" font-size="12" font-weight="700" fill="{NAVY}" '
                   f'text-anchor="{"start" if v >= 0 else "end"}">{_e(fmt(v))}</text>')
    return _frame("".join(out), label, h)


def curve(points, label, xfmt, yfmt, marks=(), color=BLUE, y0=None) -> str:
    """One line over x; `marks` are (x, text, colour) vertical lines."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    lo = min(ys) if y0 is None else y0
    ax = Axes(min(xs), max(xs), lo, max(ys) * 1.1)
    pts = " ".join(f"{ax.X(x):.1f},{ax.Y(y):.1f}" for x, y in points)
    dots = "".join(f'<circle cx="{ax.X(x):.1f}" cy="{ax.Y(y):.1f}" r="6" fill="transparent"><title>{_e(xfmt(x))}: {_e(yfmt(y))}</title></circle>'
                   for x, y in points)
    body = ax.grid(yfmt, _ticks(min(xs), max(xs), 6), xfmt) + f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2.5"/>' + dots
    body += "".join(ax.vmark(x, t, c, i) for i, (x, t, c) in enumerate(marks))
    return _frame(body, label)


def waterfall(items, label, fmt) -> str:
    """Revenue down to profit: the first bar and the last stand on zero, each cost hangs from the
    running total. `items` is [(name, value)], costs negative; the last item is the total."""
    k = len(items)
    h = T + B + 30 * k
    left = 200
    top = max(items[0][1], 1)
    X = lambda v: left + (W - left - R - 70) * v / top  # noqa: E731
    out = []
    for v in _ticks(0, top, 5):
        out.append(f'<line x1="{X(v):.1f}" x2="{X(v):.1f}" y1="{T - 4}" y2="{h - B}" stroke="{GRID}"/>'
                   f'<text x="{X(v):.1f}" y="{h - B + 18}" font-size="12" text-anchor="middle" fill="{MUTED}">{_e(fmt(v))}</text>')
    run = 0.0
    for i, (name, v) in enumerate(items):
        y = T + 30 * i
        last = i == k - 1
        if i == 0 or last:
            a, b, col = 0.0, v, BLUE
        else:
            a, b, col = run + v, run, AMBER
        x0, x1 = sorted((X(a), X(b)))
        out.append(f'<text x="{left - 10}" y="{y + 15}" font-size="13" text-anchor="end" fill="{NAVY}" '
                   f'font-weight="{700 if i == 0 or last else 400}">{_e(name)}</text>'
                   f'<rect x="{x0:.1f}" y="{y + 2}" width="{max(x1 - x0, 1.5):.1f}" height="20" fill="{col}" rx="3">'
                   f'<title>{_e(name)}: {_e(fmt(v))} ({v / top:.1%} מההכנסות)</title></rect>'
                   f'<text x="{x1 + 6:.1f}" y="{y + 16}" font-size="12" fill="{NAVY}">{_e(fmt(v))} · {abs(v) / top:.1%}</text>')
        if not last:
            run = v if i == 0 else run + v
            if i < k - 2:
                out.append(f'<line x1="{X(run):.1f}" x2="{X(run):.1f}" y1="{y + 22}" y2="{y + 32}" stroke="{MUTED}" stroke-dasharray="2 2"/>')
    return _frame("".join(out), label, h)


def equity_path(cum, label, peak_month, payback_month) -> str:
    """The shareholder's cumulative cash: down while equity goes in, up as the project pays back."""
    k = len(cum)
    lo, hi = min(min(cum), 0) * 1.12, max(max(cum), 0) * 1.25 or 1
    ax = Axes(0, k - 1, lo, hi)
    pts = " ".join(f"{ax.X(i):.1f},{ax.Y(v):.1f}" for i, v in enumerate(cum))
    area = f"{ax.X(0):.1f},{ax.Y(0):.1f} " + pts + f" {ax.X(k - 1):.1f},{ax.Y(0):.1f}"
    out = [ax.grid(lambda v: f"{v / 1e6:,.0f}", list(range(0, k, 6)), lambda v: f"{int(v)}"),
           f'<polygon points="{area}" fill="{BLUE}" opacity=".10"/>',
           f'<polyline points="{pts}" fill="none" stroke="{BLUE}" stroke-width="2.5"/>']
    out += [f'<circle cx="{ax.X(i):.1f}" cy="{ax.Y(v):.1f}" r="5" fill="transparent"><title>חודש {i}: {v / 1e6:,.1f} מ׳ ₪</title></circle>'
            for i, v in enumerate(cum)]
    out.append(ax.vmark(peak_month, f"חשיפה מרבית {-cum[peak_month] / 1e6:,.1f} מ׳ · חודש {peak_month}", AMBER, 0))
    end = f"רווח לבעלים {cum[-1] / 1e6:,.1f} מ׳"
    if payback_month is not None and payback_month < k - 2:
        out.append(ax.vmark(payback_month, f"ההון חוזר · חודש {payback_month}", NAVY, 1))
    elif payback_month is not None:
        end = f"ההון והרווח חוזרים בחודש {payback_month} · {cum[-1] / 1e6:,.1f} מ׳"
    out.append(ax.vmark(k - 1, end, BLUE, 2, dash=False))
    out.append(f'<text x="{L + 4}" y="{T + 66}" font-size="12" fill="{MUTED}">חודש מתחילת הפרויקט · מיליוני ₪, מצטבר</text>')
    return _frame("".join(out), label)


def ranked_bars(rows, label, fmt, ref=None, ref_label="") -> str:
    """Horizontal bars from zero, one per row [(name, value, highlight)], with an optional reference line."""
    h = T + B + 28 * len(rows)
    left = 230
    top = max(max(v for _, v, _ in rows), ref or 0) * 1.12 or 1
    X = lambda v: left + (W - left - R) * v / top  # noqa: E731
    out = []
    for v in _ticks(0, top, 5):
        out.append(f'<line x1="{X(v):.1f}" x2="{X(v):.1f}" y1="{T - 4}" y2="{h - B}" stroke="{GRID}"/>'
                   f'<text x="{X(v):.1f}" y="{h - B + 18}" font-size="12" text-anchor="middle" fill="{MUTED}">{_e(fmt(v))}</text>')
    for i, (name, v, hl) in enumerate(rows):
        y = T + 28 * i
        out.append(f'<text x="{left - 10}" y="{y + 14}" font-size="12.5" text-anchor="end" fill="{NAVY}" font-weight="{700 if hl else 400}">{_e(name)}</text>'
                   f'<rect x="{X(0):.1f}" y="{y + 1}" width="{max(X(v) - X(0), 1):.1f}" height="18" fill="{AMBER if hl else BLUE}" rx="3"><title>{_e(name)}: {_e(fmt(v))}</title></rect>'
                   f'<text x="{X(v) + 6:.1f}" y="{y + 14}" font-size="12" fill="{NAVY}">{_e(fmt(v))}</text>')
    if ref is not None:
        out.append(f'<line x1="{X(ref):.1f}" x2="{X(ref):.1f}" y1="{T - 8}" y2="{h - B}" stroke="{NAVY}" stroke-width="2" stroke-dasharray="5 4"/>'
                   f'<text x="{X(ref) + 6:.1f}" y="{T - 10 + 0:.1f}" font-size="12" font-weight="700" fill="{NAVY}">{_e(ref_label)}</text>')
    return _frame("".join(out), label, h)


def two_lines(xs, a, b, label, xfmt, yfmt, a_name, b_name, marks=(), y0=None) -> str:
    """Two measures that share one unit over the same x (e.g. chance of winning and chance of
    missing the hurdle, both probabilities). Each is named at its right end."""
    lo = min(min(a), min(b)) if y0 is None else y0
    hi = max(max(a), max(b)) * 1.1
    ax = Axes(min(xs), max(xs), lo, hi)
    out = [ax.grid(yfmt, _ticks(min(xs), max(xs), 6), xfmt)]
    ya, yb = ax.Y(a[-1]), ax.Y(b[-1])
    off = {a_name: -8, b_name: -8}
    if abs(ya - yb) < 20:  # the two ends meet: one name above its line, the other below
        hi_name, lo_name = (a_name, b_name) if ya <= yb else (b_name, a_name)
        off[hi_name], off[lo_name] = -10, 20
    for vals, col, name, dash in ((a, BLUE, a_name, ""), (b, AMBER, b_name, ' stroke-dasharray="7 4"')):
        pts = " ".join(f"{ax.X(x):.1f},{ax.Y(v):.1f}" for x, v in zip(xs, vals))
        out.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="2.5"{dash}/>')
        out += [f'<circle cx="{ax.X(x):.1f}" cy="{ax.Y(v):.1f}" r="6" fill="transparent"><title>{_e(name)} · {_e(xfmt(x))}: {_e(yfmt(v))}</title></circle>'
                for x, v in zip(xs, vals)]
        out.append(f'<text x="{ax.X(xs[-1]) - 4:.1f}" y="{ax.Y(vals[-1]) + off[name]:.1f}" font-size="12.5" font-weight="700" text-anchor="end" '
                   f'fill="{NAVY}" paint-order="stroke" stroke="#fff" stroke-width="4">{_e(name)}</text>')
    out += [ax.vmark(x, t, c, i) for i, (x, t, c) in enumerate(marks)]
    return _frame("".join(out), label)
