"""The decision report: numbers computed here, words written by the agents, rules checked before it leaves.

The language model never does the arithmetic. `build` takes the assumptions and the bid the team
proposes and computes every figure the report shows; the agents write the reasoning around them.
`check` then reads the finished report the way a demanding chair of the board would, and lists every
place it falls short. A report with errors is not shown as a recommendation.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from . import bidding, model, rmi

AGENTS = {
    "itay": ("איתי", "סמנכ״ל פיתוח עסקי ויוזמות"),
    "noa": ("נועה", "סמנכ״לית תכנון"),
    "adam": ("אדם", "אדריכל"),
    "maya": ("מאיה", "סמנכ״לית שיווק ומכירות"),
    "yael": ("יעל", "סמנכ״לית כספים"),
    "erez": ("ארז", "יזם"),
    "mike": ("מייק", "מנכ״ל"),
}

VERDICTS = ("לגשת", "לגשת בתנאים", "לא לגשת")
MIN_TENDERS = 8


def load_assumptions(raw: dict) -> dict:
    return {
        k: model.Assumption(v["value"], v["source"], v["as_of"], v.get("confidence", "medium"), v.get("note", ""))
        for k, v in raw.items()
    }


def build(report: dict, data: dict | None = None) -> dict:
    """Fill report['numbers'] from the assumptions, the proposed bid and the tender history.

    The history is cut at the report date: a report written before a tender closes must not learn
    from tenders decided after it.
    """
    a = load_assumptions(report["assumptions"])
    on = report["meta"]["date"]
    res = model.compute(a)
    bid = report["decision"]["recommended_bid"]
    tender = report["meta"]["tender"]
    appraisal = tender.get("appraisal")

    numbers = {
        "revenue_gross": res.revenue_gross,
        "revenue_net": res.revenue_net,
        "costs_ex_land": res.costs_ex_land,
        "dev_costs": res.dev_costs,
        "residual_land_value": res.residual_land_value,
        "at_recommended_bid": model.profit_at_bid(a, bid),
        "breakeven_price_drop": model.breakeven_price_drop(a, bid),
        "sensitivity": model.sensitivity(a),
        "stale_inputs": model.stale(a, date.fromisoformat(on)),
        "limits": list(model.LIMITS),
    }
    if data is not None and appraisal:
        history = [lot for lot in rmi.lots(data, tender["category"]) if lot.decided and lot.decided < on]
        curve = bidding.WinCurve.from_lots(history)
        numbers["bidding"] = {
            "appraisal": appraisal,
            "history_until": on,
            "curve": curve.summary(),
            "curve_points": [[round(curve.ratio_for(p / 20), 3), p / 20] for p in range(1, 21)],
            "bid_ratio": bid / appraisal,
            "p_win": curve.p_win(bid / appraisal),
            "max_bid_ratio": res.residual_land_value / appraisal,
            "p_win_at_max": curve.p_win(res.residual_land_value / appraisal),
            "money_left_on_table": bidding.money_left_on_table(history),
        }
    report["numbers"] = numbers
    return report


def _nonempty(x) -> bool:
    return bool(x and str(x).strip())


def check(report: dict) -> list[str]:
    """Every way the report falls short of the standard. An empty list means it may be presented."""
    errors: list[str] = []
    for key in ("meta", "question", "assumptions", "agents", "numbers", "alternatives", "decision",
                "counter_case", "premortem", "flip_fact", "missing", "next_step"):
        if key not in report:
            errors.append(f"missing section: {key}")
    if errors:
        return errors

    on = date.fromisoformat(report["meta"]["date"])
    missing_text = " ".join(report["missing"])

    # Every figure has a source and a date; an old one is named as missing, not used silently.
    for k, v in report["assumptions"].items():
        if not _nonempty(v.get("source")):
            errors.append(f"assumption {k}: no source")
        try:
            age = (on - date.fromisoformat(v["as_of"])).days
        except (KeyError, ValueError):
            errors.append(f"assumption {k}: no valid date")
            continue
        if age > 365 and k not in missing_text:
            errors.append(f"assumption {k}: {age} days old and not listed as missing")
    for k in model.REQUIRED:
        if k not in report["assumptions"]:
            errors.append(f"assumption {k}: missing")
    if errors:
        return errors

    # The numbers are the model's, not the writer's.
    a = load_assumptions(report["assumptions"])
    n = report["numbers"]
    recomputed = model.compute(a).residual_land_value
    if abs(recomputed - n["residual_land_value"]) > max(1.0, 0.005 * abs(recomputed)):
        errors.append("residual_land_value does not match the model: numbers were edited by hand")
    grid = n.get("sensitivity", {}).get("residual_land_value")
    if not grid or len(grid) != 5 or any(len(row) != 5 for row in grid):
        errors.append("sensitivity grid must be 5 x 5")

    d = report["decision"]
    if d.get("verdict") not in VERDICTS:
        errors.append(f"verdict must be one of {VERDICTS}")
    if d["recommended_bid"] > d["max_bid"] * 1.0001:
        errors.append("recommended bid is above the maximum bid")
    if d["max_bid"] > recomputed * 1.0001:
        errors.append("maximum bid is above the residual land value at the target profit")
    target = a["target_profit_on_cost"].value
    profit = n["at_recommended_bid"]["profit_on_cost"]
    if d.get("verdict") == "לגשת" and profit < target - 1e-6:
        errors.append(f"verdict 'לגשת' with profit {profit:.1%} below the target {target:.1%}")
    if d.get("verdict") == "לגשת בתנאים":
        conds = d.get("conditions") or []
        if not conds:
            errors.append("'לגשת בתנאים' without conditions: commit to a side instead")
        for c in conds:
            if not (_nonempty(c.get("what")) and _nonempty(c.get("owner")) and _nonempty(c.get("by"))):
                errors.append("each condition needs what, owner and by when")
    if d.get("verdict") == "לא לגשת" and recomputed > 0 and profit >= target and not _nonempty(d.get("rationale")):
        errors.append("'לא לגשת' while the numbers clear the target needs a rationale")

    b = n.get("bidding")
    if b is None:
        if "היסטוריית מכרזים" not in missing_text:
            errors.append("no win probability and history not listed as missing")
    elif b["curve"]["tenders"] < MIN_TENDERS and "מדגם" not in missing_text:
        errors.append(f"win probability from fewer than {MIN_TENDERS} tenders without saying the sample is thin")

    # The team, the argument against, the ways it fails.
    for key in AGENTS:
        ag = report["agents"].get(key)
        if not ag:
            errors.append(f"agent {key} is missing")
            continue
        for field in ("headline", "finding", "question"):
            if not _nonempty(ag.get(field)):
                errors.append(f"agent {key}: no {field}")
    cc = report["counter_case"]
    if cc.get("by") not in AGENTS or cc.get("by") == "mike":
        errors.append("counter case must be argued by a specialist, not the CEO")
    if len(cc.get("argument", "")) < 80:
        errors.append("counter case is too thin to test the recommendation")
    if not _nonempty(cc.get("answer")):
        errors.append("counter case has no answer: concede, answer, or say the evidence cannot settle it")
    if len(report["premortem"]) < 3:
        errors.append("pre-mortem needs at least three causes")
    for i, p in enumerate(report["premortem"]):
        if not (_nonempty(p.get("cause")) and _nonempty(p.get("early_signal"))):
            errors.append(f"pre-mortem {i + 1}: needs a cause and an early signal")
    if len(report["alternatives"]) < 2:
        errors.append("two alternatives, each with its cost and when it is better")
    if not _nonempty(report["flip_fact"]):
        errors.append("no flip fact: which fact, learnt tomorrow, would change the decision?")
    ns = report["next_step"]
    for field in ("action", "owner", "due", "success", "stop"):
        if not _nonempty(ns.get(field)):
            errors.append(f"next step: no {field}")
    return errors


def save(report: dict, path: str | Path) -> None:
    Path(path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
