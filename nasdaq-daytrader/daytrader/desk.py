"""Paper-only event settlement. No credentials, orders, broker or portfolio weights."""

from datetime import datetime, time, timedelta
from html import escape
from math import isfinite, prod
from statistics import NormalDist

from .centres import AGENTS
from .config import CostConfig
from .costs import CostModel
from .feeds import ET
from .lab import stats, verdict


def eligible(agent, key, previous, day):
    cutoff = datetime.combine(day, time(9, 30), ET)
    prior = datetime.combine(previous, time(9, 30), ET)
    for row in reversed(agent["history"]):
        timestamp = datetime.fromisoformat(row["available_at"])
        if not row["signal"] or timestamp >= cutoff:
            continue
        if key == "INDEX":
            if row["event"] == str(day):
                return row
        elif prior <= timestamp and cutoff - timestamp < timedelta(days=5):
            return row
    return None


def settle(book, key, agent, previous, bar):
    day = bar.d
    if book["history"] and book["history"][-1][0] >= str(day):
        return
    if not (isfinite(bar.o) and isfinite(bar.c) and min(bar.o, bar.c) > 0):
        raise ValueError("Invalid QQQ session")
    event = eligible(agent, key, previous, day)
    pos = book.get("position")
    if (
        not pos
        and not event
        and not any(
            datetime.fromisoformat(r["available_at"])
            < datetime.combine(day, time(9, 30), ET)
            for r in agent["history"]
        )
    ):
        return
    cfg = CostConfig()
    model = CostModel(cfg)

    def fee(qty, price, sale):
        return (
            model.fees(qty, price, sale)
            + price * qty * cfg.auction_slippage_bps / 10000
        )

    equity = book["equity"]
    friction = gross = 0.0
    if event and pos is None and equity > 0:
        sign = event["signal"]
        qty = int(equity / bar.o)
        while qty and qty * bar.o + fee(qty, bar.o, sign < 0) > equity:
            qty -= 1
        if qty:
            friction = fee(qty, bar.o, sign < 0)
            pos = {
                "side": sign,
                "shares": qty,
                "remaining": AGENTS[key][3],
                "mark": bar.o,
                "entry": str(day),
                "event": event["event"],
                "available_at": event["available_at"],
            }
            book["position"] = pos
            book["trades"] += 1
            book["fills"].append(
                {**pos, "price": bar.o, "cost": friction, "kind": "open"}
            )
    if pos:
        gross = pos["side"] * pos["shares"] * (bar.c - pos["mark"])
        pos.update(mark=bar.c, remaining=pos["remaining"] - 1)
        if pos["remaining"] == 0:
            exit_fee = fee(pos["shares"], bar.c, pos["side"] > 0)
            friction += exit_fee
            book["fills"].append(
                {
                    "date": str(day),
                    "price": bar.c,
                    "kind": "close",
                    "cost": exit_fee,
                    "event": pos["event"],
                }
            )
            del book["position"]
    returns = [(gross - k * friction) / equity for k in range(3)]
    book["equity"] += gross - friction
    book["history"].append([str(day), returns[1]])
    book["scenarios"].append(returns)
    metrics = {}
    for k, label in enumerate(("gross", "net", "double")):
        rs = [v[k] for v in book["scenarios"]]
        metrics[label] = stats(rs, book["trades"]) | {
            "total_pct": round(100 * (prod(1 + r for r in rs) - 1), 4)
        }
    book["metrics"] = metrics
    net = metrics["net"]
    book["screen"] = verdict(net, metrics["double"], net["sharpe"], key)
    book["adjusted_p"] = (
        min(1.0, 2 * 250 * NormalDist().cdf(-abs(net["t"]))) if book["trades"] else None
    )


def report(ledger):
    lines = [
        "# מעקב יומי · כסף מדומה בלבד",
        "",
        f"יום מסחר אחרון {ledger.get('last_date')}",
        "",
    ]
    for key, agent in ledger.get("centres", {}).items():
        book = ledger["shadow"][key]
        lines.extend(["## " + agent["label"], agent["prompt"]])
        if agent.get("error"):
            lines.append(
                "שגיאת מקור · " + agent["error"]["kind"] + " · " + agent["error"]["at"]
            )
        if agent["history"]:
            row = agent["history"][-1]
            action = {0: "מעקב", 1: "קנייה מדומה", -1: "מכירה מדומה בחסר"}[
                row["signal"]
            ]
            lines.extend(
                [
                    f"עובדה מ־{row['date']} · {row['summary']}",
                    f"נאסף ב־{row['available_at']} · [מקור]({row['source']})",
                    f"פירוש בעת הקליטה · {action} · משקל בתיק 0",
                ]
            )
            if key == "INDEX" and row["data"]["notice"]:
                lines.append("[הודעת המדד](" + row["data"]["notice"]["link"] + ")")
        if "metrics" in book:
            lines.append(
                f"{book['trades']} כניסות מדומות · {len(book['history'])} ימים"
            )
            for scenario, name in zip(
                ("gross", "net", "double"), ("ברוטו", "נטו", "עלות כפולה")
            ):
                m = book["metrics"][scenario]
                lines.append(f"{name} {m['total_pct']:+.3f}% · t {m['t']}")
        lines.append("")
    b = ledger["shadow"].get("VOLUME9", {})
    lines.append("## נפח פתיחה")
    if b.get("observations"):
        r = b["observations"][-1]
        lines.append("הכנה בלבד" if r.get("warmup") else "מסחר מדומה")
        lines.append(
            f"Yahoo · {r['fact']['available_at']} · {r['fact'].get('count', '—')} מתוך תשע מעל החציון · {r['interpretation']}"
        )
    else:
        lines.append("ממתין ליום המסחר הבא")
    return "\n\n".join(lines) + "\n"


def panel(ledger):
    rows = []
    for agent in ledger.get("centres", {}).values():
        if agent.get("error") or not agent["history"]:
            rows.append(
                f"<tr><td>{agent['label']}</td><td colspan='3'>המקור לא זמין</td></tr>"
            )
            continue
        row = agent["history"][-1]
        signal = {0: "מעקב", 1: "קנייה מדומה", -1: "מכירה מדומה בחסר"}[row["signal"]]
        rows.append(
            f"<tr><td>{agent['label']}</td><td>{escape(row['summary'])}</td>"
            f"<td><a href='{escape(row['source'])}'>{row['date']}</a></td><td>{signal}</td></tr>"
        )
    volume = ledger["shadow"].get("VOLUME9", {}).get("observations", [])
    if volume:
        r = volume[-1]
        f = r["fact"]
        status = (
            "הכנה בלבד"
            if r.get("warmup")
            else {
                "long": "קנייה מדומה",
                "cash": "מזומן",
                "insufficient_data": "חסר נתון",
            }[r["interpretation"]]
        )
        rows.append(
            f"<tr><td>נפח פתיחה</td><td>{f.get('count', '—')} מתוך 9 מעל החציון</td><td>Yahoo · {f['date']}</td><td>{status}</td></tr>"
        )
    return (
        (
            '<h2>מרכזי הידע · אותות מדומים בלבד</h2><div class="card"><table>'
            "<tr><th>מרכז</th><th>עובדה</th><th>תאריך ומקור</th><th>פירוש בעת הקליטה</th></tr>"
            + "".join(rows)
            + "</table></div>"
        )
        if rows
        else ""
    )
