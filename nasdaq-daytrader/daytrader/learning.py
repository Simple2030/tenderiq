"""Daily predict, freeze, settle, learn. All experiments stay inside paper state."""

from datetime import datetime, time
from math import exp, isfinite, prod, sqrt
from statistics import fmean

from . import committee, specialists
from .config import CostConfig
from .costs import CostModel
from .feeds import ET
from .lab import stats

VERSION = "qqq-intraday-v1"
MODES = committee.MODES
START = 100_000.0
POLICY = {"min_edge": 0.035, "decay": 0.995, "step": 0.12, "max_coef": 1.5}
LABELS = {
    "sample": "מעט עסקאות או ימים",
    "cost": "עלות כפולה או סינון בסיסי",
    "alpha": "אין עדות מספקת מעבר לשוק",
    "forecast": "תחזית חלשה מקו הבסיס",
    "drift": "היחלשות בתקופה האחרונה",
    "drawdown": "עצירה עקב ירידה מהשיא",
    "cooldown": "הפסקה אחרי הפסד יומי",
    "history": "נתוני שוק חסרים",
    "conflict": "סתירה בין תחומי מחקר",
    "evidence": "אין אישור משני תחומים שונים",
    "ok": "אושר בסימולציה בלבד",
    "waiting": "ממתינים ליום מסחר חדש",
    "redundant": "חשיפה דומה מדי בין המודלים",
    "invalid": "נתונים לא תקינים",
}


def initialize(ledger):
    if "learning" not in ledger:
        models = {}
        for key in specialists.SPECS:
            for mode, n in zip(MODES, (3, 6, 0)):
                models[f"{key}/{mode}"] = {
                    "coef": [0.0] * n,
                    "n": 0,
                    "bins": {} if mode == "bins" else None,
                    "gain": [],
                    "resets": 0,
                    "status": "SHADOW",
                    "version": VERSION,
                }
        ledger["learning"] = {
            "version": VERSION,
            "models": models,
            "sessions": [],
            "reviews": {},
            "trials": committee.TRIALS,
            "policy": POLICY.copy(),
            "risk_policy": committee.POLICY.copy(),
            "account": {"equity": START, "peak": START, "cooldown": 0, "trades": 0},
        }
    store = ledger["learning"]
    if (
        store["version"] != VERSION
        or store["policy"] != POLICY
        or store["risk_policy"] != committee.POLICY
    ):
        raise ValueError("A policy change requires a new trial version")
    return store


def bucket(x):
    return str((int(x[0] > 0.5) - int(x[0] < -0.5), int(x[1] > 0)))


def predict(model, x, base):
    if model["bins"] is not None:
        wins, count = model["bins"].get(bucket(x), (0.0, 0.0))
        return (wins + 10 * base) / (count + 10)

    score = sum(c * v for c, v in zip(model["coef"], x, strict=True))
    odds = base / (1 - base) * exp(score)
    return odds / (1 + odds)


def update(model, x, p, base, y):
    # Shrink to the rolling base rate. Detect sustained deterioration on scored forecasts.
    gain = (y - base) ** 2 - (y - p) ** 2
    model["gain"] = (model["gain"] + [gain])[-20:]
    model["n"] += 1
    if len(model["gain"]) == 20 and fmean(model["gain"]) < -0.02:
        model["coef"] = [0.0] * len(x)
        if model["bins"] is not None:
            model["bins"] = {}
        model["gain"] = []
        model["resets"] += 1
        return True
    if model["bins"] is not None:
        wins, count = model["bins"].get(bucket(x), (0.0, 0.0))
        model["bins"][bucket(x)] = [
            wins * POLICY["decay"] + y,
            count * POLICY["decay"] + 1,
        ]
        return False
    step = POLICY["step"] / sqrt(1 + model["n"] / 100)
    limit = POLICY["max_coef"]
    model["coef"] = [
        max(-limit, min(limit, POLICY["decay"] * c + step * (y - p) * v))
        for c, v in zip(model["coef"], x, strict=True)
    ]
    return False


def plan(store, ledger, prior, day):
    """No current open, high, low or close is an argument to a forecast."""
    if not prior or prior[-1].d >= day:
        raise ValueError("Invalid decision boundary")
    history = store["sessions"]
    base = (sum(r["up"] for r in history[-63:]) + 5) / (min(len(history), 63) + 10)
    prices = [b.c for b in prior[-61:]]
    risk = committee.budget(prices, store["account"])
    regime = 0.0
    if len(prices) >= 21 and all(isfinite(x) and x > 0 for x in prices):
        regime = specialists.bounded((prices[-1] / prices[-21] - 1) / 0.05)
    inputs, calls, skipped = {}, {}, {}
    for key in specialists.SPECS:
        try:
            fact = specialists.extract(key, ledger, prior[-1].d, day)
        except (ValueError, TypeError, KeyError, ZeroDivisionError, OverflowError):
            skipped[key] = "invalid"
            continue
        if fact is None:
            skipped[key] = "no_event"
            continue
        inputs[key] = fact
        for mode in MODES:
            name = f"{key}/{mode}"
            model = store["models"][name]
            x = fact["x"]
            if mode == "context":
                x = x + [regime * v for v in x]
            p = predict(model, x, base)
            edge = p - base
            side = 0
            if abs(edge) >= POLICY["min_edge"] and (p - 0.5) * edge > 0:
                side = 1 if edge > 0 else -1
            calls[name] = {"p": p, "side": side, "x": x, "trained": model["n"]}
    vote = committee.vote(calls, store["reviews"], risk, history)
    if "invalid" in skipped.values():
        vote.update(reason="invalid", side=0, weight=0.0)
    return {
        "day": str(day),
        "cutoff": datetime.combine(day, time(9, 30), ET).isoformat(),
        "base": base,
        "regime": regime,
        "inputs": inputs,
        "calls": calls,
        "skipped": skipped,
        "risk": risk,
        "decision": vote,
        "reviewed_through": store.get("reviewed_through"),
    }


def friction(side, qty, opening, close):
    cfg = CostConfig()
    model = CostModel(cfg)
    return (
        model.fees(qty, opening, side < 0)
        + model.fees(qty, close, side > 0)
        + qty * (opening + close) * cfg.auction_slippage_bps / 10000
    )


def execute(side, weight, equity, bar):
    """Simulated dollar order sized before the open. Closing auction precommitted."""
    if not side or not weight:
        return 0, [0.0, 0.0, 0.0]
    qty = int(equity * weight / bar.o)
    if qty <= 0:
        return 0, [0.0, 0.0, 0.0]
    gross = side * qty * (bar.c - bar.o)
    fees = friction(side, qty, bar.o, bar.c)
    return qty, [(gross - k * fees) / equity for k in range(3)]


def advance(ledger, prior, bar):
    store = initialize(ledger)
    rows = store["sessions"]
    if rows and rows[-1]["day"] >= str(bar.d):
        return
    if not (isfinite(bar.o) and isfinite(bar.c) and min(bar.o, bar.c) > 0):
        raise ValueError("Unsettleable QQQ prices")
    row = plan(store, ledger, prior, bar.d)
    account = store["account"]
    vote = row["decision"]
    qty, rs = execute(vote["side"], vote["weight"], account["equity"], bar)
    row.update(
        market=bar.c / bar.o - 1,
        up=int(bar.c > bar.o),
        qty=qty,
        r=rs,
        opening=bar.o,
        close=bar.c,
    )
    for key, call in row["calls"].items():
        count, returns = execute(call["side"], 0.25, START, bar)
        call.update(shares=count, r=returns)
    # No label is observed before the complete set of forecasts and orders is frozen.
    for key, call in row["calls"].items():
        reset = update(
            store["models"][key], call["x"], call["p"], row["base"], row["up"]
        )
        if reset:
            call["reset"] = True
            store["reviews"].pop(key, None)
    account["equity"] *= 1 + rs[1]
    account["peak"] = max(account["peak"], account["equity"])
    account["trades"] += int(qty > 0)
    account["cooldown"] = max(0, account["cooldown"] - 1)
    if rs[1] <= -committee.POLICY["day_loss"]:
        account["cooldown"] = committee.POLICY["cooldown"]
    rows.append(row)
    if len(rows) % committee.BLOCK == 0:
        for key, model in store["models"].items():
            review = committee.audit(
                rows, key, ledger.get("discovery", {}).get("trials", 0)
            )
            if len(model["gain"]) < 20 or fmean(model["gain"]) <= 0:
                review["approved"] = False
                if "forecast" not in review["veto"]:
                    review["veto"].append("forecast")
            store["reviews"][key] = review
        store["reviewed_through"] = row["day"]
        row["review"] = dict(store["reviews"])


def metrics(series, n):
    return (
        [
            stats(list(rs), n)
            | {"total": round((prod(1 + x for x in rs) - 1) * 100, 4)}
            for rs in zip(*series)
        ]
        if series
        else []
    )


def summarize(store):
    rows = store["sessions"]
    results = {}
    for key, model in store["models"].items():
        calls = [(r, r["calls"][key]) for r in rows if key in r["calls"]]
        n = sum(c["shares"] > 0 for _, c in calls)
        brier = fmean((r["up"] - c["p"]) ** 2 for r, c in calls) if calls else None
        baseline = (
            fmean((r["up"] - r["base"]) ** 2 for r, c in calls) if calls else None
        )
        results[key] = {
            "n": len(calls),
            "trades": n,
            "brier": brier,
            "baseline": baseline,
            "resets": model["resets"],
            "last_gain": fmean(model["gain"]) if model["gain"] else None,
            "review": store["reviews"].get(key),
            "metrics": metrics(
                [r["calls"].get(key, {}).get("r", [0.0, 0.0, 0.0]) for r in rows], n
            ),
        }
    return {
        "version": VERSION,
        "days": len(rows),
        "trials": store["trials"],
        "models": results,
        "committee": metrics([r["r"] for r in rows], store["account"]["trades"]),
        "account": store["account"].copy(),
    }


def report(store):
    summary = summarize(store)
    rows = store["sessions"]
    last = rows[-1] if rows else None
    a = store["account"]
    reason = last["decision"]["reason"] if last else "waiting"
    lines = [
        "# ועדת ההשקעות · סימולציה בלבד",
        "",
        f"**{LABELS[reason]}** · {len(rows)} ימי מדידה · {a['trades']} עסקאות · שווי מדומה ${a['equity']:,.2f}",
        "",
        "תיק הוועדה נפרד מתיק ההשוואה. החשיפה מתאפסת בכל סגירה. עלויות הביצוע משוערות.",
    ]
    if last:
        lines += [
            "",
            f"{last['day']} · תקרת חשיפה {last['risk']['cap']:.1%} · {last['qty']} יחידות QQQ · {len(last['inputs'])} תחומים עם נתון מתאים.",
            f"תחומים מאשרים בפועל · {len(last['decision']['groups'])}. מועד ביקורת אחרון · {store.get('reviewed_through', 'טרם הגיע')}.",
        ]
    lines += [
        "",
        "נדרשים לפחות 126 ימי מדידה ו־40 עסקאות לניסוי. בדיקה בכל 63 ימי מסחר. מדד השגיאה הוא ממוצע ריבועי ההפרשים בין ההסתברות לתוצאה. ערך נמוך עדיף.",
        "",
        "תשואות מצטברות באחוזים, בסוגריים מדד t של התשואה היומית. מקף מציין שאין מדידה.",
        "",
        "| מודל | תחזיות | עסקאות | שגיאה מול בסיס | ברוטו | נטו | כפול | החלטה |",
        "|---|---:|---:|---|---|---|---|---|",
    ]

    def display(ms):
        if not ms or not ms[0]["trades"]:
            return "— | — | —"
        return " | ".join(f"{v['total']:+.3f}% ({v['t']:.2f})" for v in ms)

    lines.append(
        f"| ועדה | {len(rows)} | {a['trades']} | — | {display(summary['committee'])} | {LABELS[reason]} |"
    )
    for key, v in summary["models"].items():
        domain, mode = key.split("/")
        name = (
            specialists.SPECS[domain][0]
            + " · "
            + {"linear": "ישיר", "context": "מותנה במגמה", "bins": "מצבים דומים"}[mode]
        )
        score = f"{v['brier']:.4f} מול {v['baseline']:.4f}" if v["n"] else "—"
        review = v["review"]
        why = (
            "ממתין לבדיקה"
            if not review
            else (
                "רשאי להצביע"
                if review["approved"]
                else ", ".join(LABELS[k] for k in review["veto"])
            )
        )
        lines.append(
            f"| {name} | {v['n']} | {v['trades']} | {score} | {display(v['metrics'])} | {why} |"
        )
    if last:
        lines += [
            "",
            "## מה למדנו היום",
            "",
            f"נרשמו {len(last['calls'])} תחזיות לפני חישוב התוצאה. ההסתברות הבסיסית לעלייה הייתה {last['base']:.1%}. QQQ סיים את יום המסחר ב"
            + ("עלייה." if last["up"] else "מחיר שאינו גבוה ממחיר הפתיחה."),
            "",
            "| תחום | מועד זמינות | ישיר | מותנה במגמה | מצבים דומים |",
            "|---|---|---|---|---|",
        ]
        for key, (name, _, _) in specialists.SPECS.items():
            if key not in last["inputs"]:
                why = (
                    "נתון לא תקין"
                    if last["skipped"].get(key) == "invalid"
                    else "אין אירוע מתאים או מידע זמין"
                )
                lines.append(f"| {name} | {why} | — | — | — |")
                continue
            predictions = []
            for mode in MODES:
                c = last["calls"][f"{key}/{mode}"]
                predictions.append(
                    f"{c['p']:.1%}" + (" · איפוס" if c.get("reset") else "")
                )
            lines.append(
                f"| {name} | {last['inputs'][key]['available_at']} | "
                + " | ".join(predictions)
                + " |"
            )
    lines += [
        "",
        "## בקרות סיכון",
        "",
        "תרחיש תנועה של 8% ב־QQQ מגביל את תקציב החשיפה ל־18.75% לכל היותר. השינויים החדים ב־60 ימי המסחר הקודמים והתנודתיות ב־20 הימים האחרונים עשויים להקטין אותו. ירידה של 5% מהשיא עוצרת את חשבון הוועדה. הפסד יומי של 1% משבית אותו לחמישה ימי מסחר. הבדיקות מתבצעות אחרי הסגירה. ההפסד בפועל יכול לחרוג מהספים.",
    ]
    lines += ["", "## מדדי המומחים", ""]
    for key, (name, _, desc) in specialists.SPECS.items():
        lines.append(f"- **{name}** · {desc}")
    return "\n".join(lines) + "\n"
