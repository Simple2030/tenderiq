"""The decision report: numbers computed here, words written by the agents, rules checked before it leaves.

The language model never does the arithmetic. `build` takes the assumptions and the bid the team
proposes and computes every figure the report shows; the agents write the reasoning around them.
`check` then reads the finished report the way a demanding chair of the board would, and lists every
place it falls short. A report with errors is not shown as a recommendation.
"""

from __future__ import annotations

import copy
import json
from datetime import date, timedelta
from pathlib import Path

from . import bidding, cashflow, finance, intel, market, model, montecarlo, rmi, sensitivity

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


_MC_CACHE: dict[str, dict] = {}


def _simulate(report: dict, a: dict, bid: float) -> dict:
    """The Monte Carlo for this report's inputs, run once per distinct input and remembered, so the
    checker can recompute it without paying for it twice."""
    unc = report.get("uncertainty", {})
    key = json.dumps([report["assumptions"], bid, unc], sort_keys=True, default=str)
    if key not in _MC_CACHE:
        t_irr = a["target_equity_irr"].value if "target_equity_irr" in a else None
        _MC_CACHE[key] = montecarlo.simulate(a, bid, unc.get("distributions", {}), unc.get("correlations", {}),
                                             unc.get("runs", 2000), unc.get("seed", 7), a["target_profit_on_cost"].value, t_irr)
    return copy.deepcopy(_MC_CACHE[key])


def build(report: dict, data: dict | None = None) -> dict:
    """Fill report['numbers'] from the assumptions, the proposed bid and the tender history.

    The history is cut at the report date: a report written before a tender closes must not learn
    from tenders decided after it. Every analysis is deterministic for a given report (seeds are
    stored), so the checker can recompute any figure and catch a hand-edited one.
    """
    a = load_assumptions(report["assumptions"])
    on = report["meta"]["date"]
    res = model.compute(a)
    bid = report["decision"]["recommended_bid"]
    tender = report["meta"]["tender"]
    appraisal = tender.get("appraisal")
    unc = report.get("uncertainty", {})
    t_poc = a["target_profit_on_cost"].value
    t_irr = a["target_equity_irr"].value if "target_equity_irr" in a else None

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
        "limits": [
            "מע״מ על הקרקע מוחזר במלואו; עלות המימון שלו לא מחושבת.",
            "מגורים בלבד: בלי מסחר, תעסוקה ומבני ציבור.",
            "לפני מס חברות ובלי עלויות התקורה של החברה.",
        ],
    }

    if all(k in a for k in cashflow.TIMELINE):
        cf = cashflow.run(a, bid)
        numbers["cashflow"] = {
            "metrics": cf.metrics,
            "monthly": {k: [round(x) for x in getattr(cf, k)] for k in ("costs", "receipts", "equity", "debt", "interest")},
            "units_sold": cf.units_sold,
        }
        numbers["limits"] += [
            "התזרים מניח קצב מכירה קבוע ועליית מחירים אחידה; בפועל המכירות מתרכזות בהשקה ובמסירה.",
            "התפלגויות ההנחות והמתאמים ביניהן הם שיפוט של הצוות, לא אמידה מנתונים.",
        ]
        numbers["max_bid_by"] = {
            "static_residual": res.residual_land_value,
            "profit_on_cost": cashflow.max_bid(a, "profit_on_cost", t_poc),
            "equity_irr": cashflow.max_bid(a, "equity_irr", t_irr) if t_irr is not None else None,
        }
        binding = [v for v in (numbers["max_bid_by"]["profit_on_cost"], numbers["max_bid_by"]["equity_irr"]) if v is not None]
        numbers["max_bid_by"]["binding"] = min(binding) if binding else None

        specs, corr = unc.get("distributions", {}), unc.get("correlations", {})
        if specs:
            numbers["montecarlo"] = _simulate(report, a, bid)
            numbers["tornado"] = sensitivity.tornado(a, bid, specs)
            if t_irr is not None:
                conf = unc.get("confidence", 0.6)
                numbers["risk_adjusted_max"] = montecarlo.max_bid_at_confidence(
                    a, specs, corr, t_irr, conf, 0.0, max(res.revenue_net * 0.4, bid * 2), seed=unc.get("seed", 7))
        numbers["stress"] = sensitivity.stress(a, bid)
        val = lambda k: a[k].value  # noqa: E731
        numbers["breakeven"] = [
            sensitivity.breakeven(a, bid, "price_per_sqm", t_poc, val("price_per_sqm") * 0.4, val("price_per_sqm") * 1.6),
            sensitivity.breakeven(a, bid, "cost_main_per_sqm", t_poc, val("cost_main_per_sqm") * 0.5, val("cost_main_per_sqm") * 2.5),
            sensitivity.breakeven(a, bid, "construction_index_annual", t_poc, -0.05, 0.40),
            sensitivity.breakeven(a, bid, "months_to_permit", t_poc, 0, 120),
            sensitivity.breakeven(a, bid, "finance_rate_annual", t_poc, 0.0, 0.6),
        ]

    if "cashflow" not in numbers:
        numbers["limits"] += [
            "אין תזרים חודשי: המימון הוא ריבית ממוצעת אחת וניצול ממוצע של המסגרת, והוא מגזים בעלות כשכספי רוכשים מממנים את הבנייה.",
            "הצמדת עלויות הבנייה למדד לא מחושבת; יש להוסיף אותה לעלות למ״ר.",
        ]

    if data is not None and appraisal:
        lots = rmi.lots(data, tender["category"])
        if (tender.get("units") or 0) >= rmi.DEVELOPER_MIN_UNITS:
            lots = rmi.developer(lots)
        history = [lot for lot in lots if lot.decided and lot.decided < on]
        curve = bidding.WinCurve.from_lots(history)
        max_bid = numbers.get("max_bid_by", {}).get("binding") or res.residual_land_value
        numbers["bidding"] = {
            "appraisal": appraisal,
            "history_until": on,
            "curve": curve.summary(),
            "curve_points": [[round(curve.ratio_for(p / 20), 3), p / 20] for p in range(1, 21)],
            "bid_ratio": bid / appraisal,
            "p_win": curve.p_win(bid / appraisal),
            "max_bid_ratio": max_bid / appraisal,
            "p_win_at_max": curve.p_win(max_bid / appraisal),
            "money_left_on_table": bidding.money_left_on_table(history),
        }
        code = tender.get("settlement_code")
        region = next((x.region for x in lots if x.settlement == code and x.region is not None), None)
        numbers["intel"] = {
            "settlement": code, "settlement_name": tender.get("settlement") or rmi.settlement_name(data, code), "region": region,
            "history": intel.history(lots, on, code) if code else [],
            "dominant_settlement": intel.dominant(lots, on, settlement=code, k=6) if code else None,
            "dominant_region": intel.dominant(lots, on, region=region, k=8) if region else None,
            "trends_region": intel.trends(lots, on, 6, region) if region else [],
            "trends_all": intel.trends(lots, on, 6),
            "supply": intel.supply(lots, on, code) if code else None,
            "outcomes_region": intel.outcomes(lots, on, region) if region else None,
            "data_from": data.get("date_from"), "data_fetched": (data.get("fetched_at") or "")[:10],
        }
        mk = market.summary(history, on, tender.get("settlement_code"), tender.get("units"))
        numbers["market"] = mk
        rows = [r for r in market.tender_rows(history)]
        reg = mk["regression"]
        if "error" not in reg and "expected_bidders" in a:
            nb = a["expected_bidders"].value
            pred = bidding.predict_ratio(reg, nb, tender["units"], appraisal)
            scen = {}
            for k in sorted({max(2, round(nb * 0.5)), round(nb), round(nb * 1.5)}):
                pk = bidding.predict_ratio(reg, k, tender["units"], appraisal)
                scen[str(k)] = {"median_ratio": pk["median_ratio"], "pi80": pk["pi80"],
                                "p_win_at_bid": bidding.p_win_model(pk, bid / appraisal)}
            loo = bidding.loo_competition(rows)
            d_on = date.fromisoformat(on)
            forward = [bidding.time_split_competition(rows, (d_on - timedelta(days=k)).isoformat(), on) for k in (1095, 730)]
            forward = [f for f in forward if "error" not in f]
            numbers["limits"].append(
                f"מודל התחרות מסביר {reg['r2']:.0%} מהשונות ביחס הזוכה ({reg['n']} מכרזים); מספר המציעים הוא הנחה, "
                + ("והטווחים מחוץ למדגם צרים מדי." if loo.get("coverage80", 0.8) < 0.72 else "ולכן הטווח חשוב יותר מהחציון."))
            if forward:
                bias = sum(f["median_bias"] for f in forward) / len(forward)
                numbers["limits"].append(
                    f"נבדק קדימה בזמן: הזוכים במכרזים שאחרי נקודת הלמידה הציעו בממוצע {abs(bias):.0%} "
                    + ("פחות" if bias < 0 else "יותר") + " מהחציון שהמודל צפה. "
                    + ("לכן סיכוי הזכייה שהדוח נותן הוא שמרני." if bias < -0.05 else
                       "לכן סיכוי הזכייה שהדוח נותן אופטימי." if bias > 0.05 else "ההטיה קטנה."))
            numbers["competition"] = {
                "expected_bidders": nb, "prediction": pred, "scenarios": scen,
                "p_win_at_bid": bidding.p_win_model(pred, bid / appraisal),
                "validation_loo": loo,
                "validation_forward": forward,
            }
            if "cashflow" in numbers:
                hi = max(max_bid, appraisal * pred["pi80"][1])
                numbers["bid_ev"] = bidding.bid_ev(
                    lambda b: cashflow.run(a, b).metrics["profit"], appraisal,
                    lambda r: bidding.p_win_model(pred, r), appraisal * 0.5, hi, 30)
    if "cashflow" in numbers and t_irr is not None:
        numbers["cfo"] = _cfo(a, bid, appraisal, t_irr, numbers)
    report["numbers"] = numbers
    return report


def _cfo(a, bid, appraisal, t_irr, numbers) -> dict:
    """The CFO page: bridge, sources and uses, unit economics, the bid ladder and the IRR matrix."""
    out = {
        "hurdle": t_irr,
        "bridge": finance.bridge(a, bid),
        "sources_uses": finance.sources_uses(a, bid),
        "unit_economics": finance.unit_economics(a, bid),
        "equity_npv_at_bid": finance.equity_npv(a, bid, t_irr),
        "irr_matrix": finance.irr_matrix(a, [bid + k * 2e6 for k in range(-3, 4)], [-0.10, -0.05, 0.0, 0.05, 0.10]),
    }
    if not appraisal:
        return out
    comp = numbers.get("competition")
    if comp:
        pred = comp["prediction"]
        p_win, source = (lambda r: bidding.p_win_model(pred, r)), "competition"
    elif "bidding" in numbers:
        return out  # the empirical curve alone is too coarse to price bids against
    else:
        return out
    ra = numbers.get("risk_adjusted_max") or {}
    mx = numbers["max_bid_by"]["binding"]
    marks = {"recommended": bid, "risk_adjusted_max": ra.get("bid"), "max": mx}
    marked = [v for v in marks.values() if v]
    grid = [round(appraisal * r, -5) for r in (0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4)]
    levels = sorted(set(marked) | {g for g in grid if all(abs(g - v) > 0.02 * appraisal for v in marked)})
    out["p_win_source"] = source
    out["marks"] = marks
    out["ladder"] = finance.ladder(a, levels, appraisal, t_irr, p_win, ra.get("worth_q"))
    out["best_value"] = finance.best_value_bid(a, appraisal, t_irr, p_win, appraisal * 0.5,
                                               max(mx or 0, appraisal * 1.5), 40)
    return out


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
    cf = n.get("cashflow")
    if cf:
        ceiling = n["max_bid_by"]["binding"]
        fresh = cashflow.run(a, d["recommended_bid"]).metrics
        for k in ("profit", "profit_on_cost", "equity_irr", "peak_equity", "peak_debt"):
            x, y = cf["metrics"].get(k), fresh.get(k)
            if (x is None) != (y is None) or (y is not None and abs(x - y) > 1e-6 * max(1.0, abs(y))):
                errors.append(f"cash flow {k} does not match the model at the recommended bid: numbers were edited by hand")
    cfo = n.get("cfo")
    if cfo and cf:
        hurdle = cfo["hurdle"]
        bid = d["recommended_bid"]
        if abs(finance.equity_npv(a, bid, hurdle) - cfo["equity_npv_at_bid"]) > 1.0:
            errors.append("CFO page: equity NPV does not match the cash flow: numbers were edited by hand")
        if abs(sum(x["value"] for x in cfo["bridge"][:-1]) - cfo["bridge"][-1]["value"]) > 1.0 or \
                abs(cfo["bridge"][-1]["value"] - fresh["profit"]) > 1.0:
            errors.append("CFO page: the profit bridge does not add up to the cash-flow profit")
        su = cfo["sources_uses"]
        if abs(sum(su["sources"].values()) - su["uses"]) > 1.0:
            errors.append("CFO page: sources do not equal uses")
        for row in cfo.get("ladder", []):
            if abs(finance.equity_npv(a, row["bid"], hurdle) - row["equity_npv"]) > 1.0:
                errors.append(f"CFO page: bid ladder row {row['bid'] / 1e6:,.1f}M does not match the cash flow")
                break
        best = (cfo.get("best_value") or {}).get("best")
        if best and best["ev"] > 0 and best["equity_npv"] < 0:
            errors.append("CFO page: the value-maximising bid destroys value")
        again = cashflow.max_bid(a, "equity_irr", a["target_equity_irr"].value) if "target_equity_irr" in a else None
        if again is not None and abs(again - (n["max_bid_by"]["equity_irr"] or 0)) > 50_000:
            errors.append("max_bid_by does not match the cash flow model: numbers were edited by hand")
        if ceiling is not None and d["max_bid"] > ceiling * 1.0001:
            errors.append("maximum bid is above what the cash flow allows at the hurdles")
    elif d["max_bid"] > recomputed * 1.0001:
        errors.append("maximum bid is above the residual land value at the target profit")
    target = a["target_profit_on_cost"].value
    profit = cf["metrics"]["profit_on_cost"] if cf else n["at_recommended_bid"]["profit_on_cost"]
    mc = n.get("montecarlo")
    if cf and "uncertainty" not in report:
        errors.append("a cash flow without uncertainty ranges: add distributions for the inputs that matter")
    if mc:
        if mc["runs"] < 1000:
            errors.append("Monte Carlo with fewer than 1,000 runs")
        again = _simulate(report, a, d["recommended_bid"])
        for k, x, y in (("profit p50", mc["profit"]["p50"], again["profit"]["p50"]),
                        ("P(IRR below target)", mc.get("p_equity_irr_below_target", 0), again.get("p_equity_irr_below_target", 0)),
                        ("P(loss)", mc["p_loss"], again["p_loss"])):
            if abs(x - y) > 1e-6 * max(1.0, abs(y)):
                errors.append(f"Monte Carlo {k} does not match a rerun with the stored seed: numbers were edited by hand")
        if mc["standard_error"] > 0.02 * abs(mc["profit_mean"]):
            errors.append("Monte Carlo not converged: standard error above 2% of the mean")
        if d.get("verdict") == "לגשת" and mc.get("p_equity_irr_below_target", 0) > 0.5:
            errors.append("'לגשת' while the equity IRR misses the hurdle in most scenarios")
    ra = n.get("risk_adjusted_max")
    if ra and ra.get("bid") is not None and d["recommended_bid"] > ra["bid"] * 1.0001 and d.get("verdict") != "לגשת בתנאים":
        errors.append("bid above the risk-adjusted maximum without conditions that would justify it")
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

    # What each agent checked beyond the model, and what is still open.
    research = report.get("research")
    if research is None:
        errors.append("no research section: each agent lists what they checked, the source, the date and the finding")
    else:
        for key in AGENTS:
            if key == "mike":
                continue
            items = research.get(key) or []
            if len(items) < 2:
                errors.append(f"research {key}: at least two checks")
            if items and not any(i.get("status") == "נבדק" for i in items):
                errors.append(f"research {key}: nothing checked yet")
            for i in items:
                if not _nonempty(i.get("check")):
                    errors.append(f"research {key}: a check with no question")
                if i.get("status") == "נבדק" and not (_nonempty(i.get("source")) and _nonempty(i.get("as_of")) and _nonempty(i.get("finding"))):
                    errors.append(f"research {key}: '{i.get('check', '')[:30]}' checked without source, date and finding")
                if i.get("status") not in ("נבדק", "פתוח"):
                    errors.append(f"research {key}: status must be נבדק or פתוח")
                if i.get("status") == "פתוח" and i.get("critical") and d.get("verdict") == "לגשת":
                    errors.append(f"'לגשת' while a critical check is open: {i.get('check', '')[:40]}")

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
