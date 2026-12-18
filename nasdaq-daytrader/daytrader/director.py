"""Closed grammar discovery lab. No eval, executable plugins, portfolio writes or broker."""

import json
from hashlib import sha256
from math import exp, isfinite, prod
from pathlib import Path
from statistics import NormalDist, fmean

from . import committee, learning
from . import research_features as features
from .specialists import SPECS, bounded

VERSION = "discovery-v1"
OPS = ("mean", "diff", "product", "gate", "contrast")
CADENCE = {key: 21 if key in ("VXN", "VOLUME9", "RATES") else 4 for key in SPECS}
MAX_ACTIVE = 5
REVIEW = 63
NAMES = {
    "mean": "ממוצע",
    "diff": "הפרש",
    "product": "מכפלה",
    "gate": "סינון חיובי",
    "contrast": "פער בעוצמה",
}


def value(expr, inputs, depth=0):
    """A depth-limited expression tree of numeric operations on known fields only."""
    if depth > 3:
        raise ValueError("expression too deep")
    if isinstance(expr, str):
        return bounded(inputs[expr])
    if not isinstance(expr, list) or len(expr) != 3 or expr[0] not in OPS:
        raise ValueError("unknown operator")
    op, left, right = expr
    a, b = value(left, inputs, depth + 1), value(right, inputs, depth + 1)
    if op == "mean":
        return (a + b) / 2
    if op == "diff":
        return (a - b) / 2
    if op == "product":
        return bounded(a * b)
    if op == "gate":
        return a if b > 0 else 0.0
    return bounded(abs(a) - abs(b))


def formula(tree):
    if isinstance(tree, str):
        return tree
    return f"{tree[0]}({formula(tree[1])},{formula(tree[2])})"


def canonical(tree):
    if isinstance(tree, str):
        return tree
    op, left, right = tree
    left, right = canonical(left), canonical(right)
    if op in ("mean", "product"):
        left, right = sorted((left, right), key=formula)
    return [op, left, right]


def register(state, key, tree, parent=None):
    # Validate tree and feature vocabulary before it can be registered.
    value(tree, dict.fromkeys((*features.FACTORS[key], "trend"), 0.0))
    tree = canonical(tree)
    name = formula(tree)
    lab = state["labs"][key]
    if name in lab["seen"]:
        return False
    state["trials"] += 1
    ident = str(state["trials"])
    lab["seen"][name] = ident
    lab["active"].append(ident)
    state["registry"][ident] = {
        "domain": key,
        "expr": tree,
        "parent": parent,
        "after": state["last"],
        "weight": 0.0,
        "precision": 1.0,
        "n": 0,
        "gain": 0.0,
        "recent": [],
        "stage": "shadow",
        "results": [],
        "checks": [],
    }
    return True


def initialize(ledger):
    if "discovery" not in ledger:
        state = {
            "version": VERSION,
            "last": ledger.get("last_date"),
            "trials": 0,
            "registry": {},
            "labs": {},
            "days": [],
        }
        for key, names in features.FACTORS.items():
            state["labs"][key] = {"active": [], "seen": {}, "events": 0, "missing": 0}
            register(state, key, names[0])
            register(state, key, ["product", *sorted(names[1:])])
        ledger["discovery"] = state
    state = ledger["discovery"]
    if state["version"] != VERSION or state["trials"] != len(state["registry"]):
        raise ValueError("discovery registry mismatch")
    return state


def quality(trial):
    # Shrink evidence from small samples. No reward for turnover.
    return sum(trial["recent"]) / (len(trial["recent"]) + 20)


def propose(state, key):
    """Exploit recent forecast skill, explore new operators, keep the original control."""
    lab = state["labs"][key]
    active = lab["active"]
    registry = state["registry"]
    eligible = [i for i in active if registry[i]["n"] >= CADENCE[key]]
    if not eligible:
        return
    parent = max(eligible, key=lambda i: quality(registry[i]))
    expr = registry[parent]["expr"]
    # Shared evidence across domains affects generation only, never a trade.
    evidence = {op: [] for op in OPS}
    for other in state["labs"].values():
        for idx in other["active"]:
            t = registry[idx]
            if isinstance(t["expr"], list) and t["n"] >= CADENCE[t["domain"]]:
                evidence[t["expr"][0]].append(quality(t))
    preferred = max(OPS, key=lambda op: sum(evidence[op]) / (len(evidence[op]) + 2))
    fields = (*features.FACTORS[key], "trend")
    seed = int(sha256(f"{key}-{lab['events']}-{parent}".encode()).hexdigest()[:12], 16)
    for step in range(64):
        j = seed + step
        op = (
            preferred
            if step == 0 and lab["events"] % (CADENCE[key] * 2) == 0
            else OPS[j % len(OPS)]
        )
        left = expr
        if isinstance(left, list) and (formula(left).count("(") >= 3 or j % 3 == 0):
            left = left[1]
        right = fields[(j // len(OPS)) % len(fields)]
        if step >= 16:
            # Explore a second interaction when simple neighbours have been exhausted.
            if isinstance(left, list):
                left = left[1]
            right = [OPS[(j // 7) % len(OPS)], fields[(j + 1) % len(fields)], right]
        if left == right:
            continue
        if op == "mean" or op == "product":
            left, right = sorted([left, right], key=formula)
        new = [op, left, right]
        if not register(state, key, new, parent):
            continue
        prune(state, key)
        return


def prune(state, key):
    active = state["labs"][key]["active"]
    registry = state["registry"]
    if len(active) > MAX_ACTIVE:
        retire = min(active[1:-1], key=lambda i: quality(registry[i]))
        active.remove(retire)
        registry[retire].update(stage="archived", retired=state["last"])


def accept_proposals(state, path=Path("research/codex/proposals.json")):
    """Optional, reviewed JSON only. Called after catch-up and never in historical replay."""
    if not path.exists():
        return
    if path.stat().st_size > 16384:
        raise ValueError("Research proposal exceeds grammar budget")
    proposals = json.loads(path.read_text())
    if not isinstance(proposals, dict) or not proposals.keys() <= SPECS.keys():
        raise ValueError("expected at most one formula per domain")
    for key, tree in proposals.items():
        value(tree, dict.fromkeys((*features.FACTORS[key], "trend"), 0.0))
    for key, tree in proposals.items():
        if register(state, key, tree):
            state["registry"][str(state["trials"])]["origin"] = "reviewed_json"
            prune(state, key)


def freeze(state, facts, base, limit):
    calls = {}
    for key, fact in facts.items():
        for ident in state["labs"][key]["active"]:
            t = state["registry"][ident]
            x = value(t["expr"], fact["values"])
            p = base / (base + (1 - base) * exp(-t["weight"] * x))
            side = (
                1
                if p > 0.5 and p - base >= 0.035
                else -1
                if p < 0.5 and base - p >= 0.035
                else 0
            )
            calls[ident] = {
                "x": x,
                "p": p,
                "base": base,
                "side": side,
                "allocation": min(0.1, limit),
            }
    return calls


def score(trial, call, bar):
    qty, rs = learning.execute(call["side"], call["allocation"], learning.START, bar)
    y = int(bar.c > bar.o)
    p = call["p"]
    gain = (y - call["base"]) ** 2 - (y - p) ** 2
    trial["gain"] += gain
    trial["recent"] = (trial["recent"] + [gain])[-63:]
    trial["n"] += 1
    # Online diagonal Newton update with curvature floor and bounded coefficient.
    x = call["x"]
    trial["precision"] = 0.99 * trial["precision"] + 0.01 + x * x * p * (1 - p)
    trial["weight"] = bounded(
        0.995 * trial["weight"] + (y - p) * x / trial["precision"]
    )
    trial["results"].append(call | {"day": str(bar.d), "shares": qty, "r": rs})


def stats_for(trial, days):
    end = trial.get("retired", days[-1]["date"] if days else "")
    sample = [
        r
        for r in days
        if (not trial["after"] or r["date"] > trial["after"]) and r["date"] <= end
    ]
    by_date = {r["day"]: r["r"] for r in trial["results"]}
    outcomes = [by_date.get(r["date"], [0.0, 0.0, 0.0]) for r in sample]
    trades = sum(r["shares"] > 0 for r in trial["results"])
    metrics = learning.metrics(outcomes, trades)
    alpha = committee.alpha_t([r[1] for r in outcomes], [d["market"] for d in sample])
    return {
        "trades": trades,
        "observations": trial["n"],
        "metrics": metrics,
        "gain": trial["gain"] / trial["n"] if trial["n"] else None,
        "alpha_t": alpha,
    }


def review(state, ident):
    trial = state["registry"][ident]
    s = stats_for(trial, state["days"])
    _, net, stress = s["metrics"]
    k = len(trial["checks"]) + 1
    # Spend half of a separate research error budget over unbounded proposals and looks.
    i = int(ident)
    adjusted = min(
        1.0, 2 * NormalDist().cdf(-abs(s["alpha_t"])) * i * (i + 1) * k * (k + 1)
    )
    # Two consecutive forward blocks must add information, separately from profit.
    rows = trial["results"][-2 * REVIEW :]
    blocks = [rows[:REVIEW], rows[REVIEW:]]

    def skill(r):
        target = r["up"]
        return (target - r["base"]) ** 2 - (target - r["p"]) ** 2

    stable = all(
        len(b) == REVIEW
        and fmean(map(skill, b)) > 0
        and prod(1 + r["r"][2] for r in b) > 1
        for b in blocks
    )
    ok = (
        stable
        and adjusted < 0.025
        and s["alpha_t"] > 0
        and s["trades"] >= 40
        and net["t"] >= 2.5
        and stress["sharpe"] > 0.3
    )
    trial["checks"].append(
        {
            "date": state["last"],
            "adjusted_p": adjusted,
            "stable": stable,
            "repeat_candidate": ok,
            "alpha_t": s["alpha_t"],
        }
    )
    # Always segregated. Even a positive result only requests independent replication.
    trial["stage"] = "replicate" if ok else "shadow"


def advance(ledger, prior, bar, previous_batches):
    state = initialize(ledger)
    if state["last"] and str(bar.d) <= state["last"]:
        return
    if not all(isfinite(v) and v > 0 for v in (bar.o, bar.c)):
        raise ValueError("invalid benchmark")
    facts, gaps = features.snapshot(ledger, prior, bar.d, previous_batches)
    history = state["days"][-63:]
    base = (5 + sum(r["market"] > 0 for r in history)) / (10 + len(history))
    # Standalone experiments each take at most 10%, never aggregated or routed.
    limit = committee.budget(
        [b.c for b in prior],
        {"equity": learning.START, "peak": learning.START, "cooldown": 0},
    )["cap"]
    calls = freeze(state, facts, base, limit)
    state["last"] = str(bar.d)
    state["days"].append(
        {
            "date": state["last"],
            "facts": facts,
            "gaps": gaps,
            "market": bar.c / bar.o - 1,
        }
    )
    for ident, call in calls.items():
        trial = state["registry"][ident]
        score(trial, call, bar)
        trial["results"][-1]["up"] = int(bar.c > bar.o)
        if trial["n"] % REVIEW == 0:
            review(state, ident)
    for key, lab in state["labs"].items():
        if key in facts:
            lab["events"] += 1
            if lab["events"] % CADENCE[key] == 0:
                propose(state, key)
        else:
            lab["missing"] += 1


def report(state):
    lines = [
        "# מעבדת מחקר אוטונומית",
        "",
        f"עד {state['last']} · {len(state['days'])} ימי בדיקה · {state['trials']} נוסחאות נרשמו. כל הניסויים בכסף מדומה בלבד.",
        "",
        "כל תחום מתחיל בשתי נוסחאות. אחרי 21 תצפיות מתאימות, או ארבעה אירועים בתחומים הנדירים, המערכת מציעה שינוי בנוסחה לפי טעויות החיזוי הקודמות ובוחנת אותו רק מהתצפית הבאה. אין לניסויים זכות הצבעה בוועדה.",
        "",
        "[המחקרים, הקוד וההנחות](../research/codex/DISCOVERY_HE.md) · [רשימת השיטות והמקורות](../research/codex/SOURCES.md)",
        "",
        " · ".join(f"{op} — {meaning}" for op, meaning in NAMES.items()),
        "",
    ]
    for key, lab in state["labs"].items():
        lines.extend(
            [
                "## " + SPECS[key][0],
                "",
                features.QUESTIONS[key],
                "",
                f"{lab['events']} תצפיות מתאימות · {lab['missing']} ימים ללא קלט מתאים · {len(lab['active'])} ניסויים פעילים",
                "",
                "| ניסוי | נגזר מניסוי | נוסחה | תחזיות | עסקאות | ברוטו | נטו | עלויות כפולות | מצב |",
                "|---|---|---|---:|---:|---|---|---|---|",
            ]
        )
        for name, ident in lab["seen"].items():
            trial = state["registry"][ident]
            s = stats_for(trial, state["days"])
            metrics = (
                " | ".join(f"{m['total']:+.3f}% ({m['t']})" for m in s["metrics"])
                if s["trades"]
                else "— | — | —"
            )
            label = {
                "shadow": "מעקב",
                "archived": "ארכיון",
                "replicate": "מועמד לשחזור",
            }[trial["stage"]]
            lines.append(
                f"| {ident} | {trial['parent'] or '—'} | `{name}` | {trial['n']} | {s['trades']} | {metrics} | {label} |"
            )
        lines.append("")
    lines.append(
        "תשואות מצטברות עם מדד t יומי בסוגריים. מקף מציין שלא בוצעו עסקאות. לכל ניסוי הון ייחוס נפרד של 100 אלף דולר מדומים."
    )
    return "\n".join(lines) + "\n"
