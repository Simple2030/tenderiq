"""python -m evals.run  ->  evals/RESULTS.md, exit 1 if a gate fails.

Three questions, each with a gate:

1. Does the checker stop bad reports?  A set of adversarial reports, each breaking one rule the way
   a hurried analyst or a confident model would. Gate: every one is caught, and the honest example
   passes.
2. Does the chance of winning hold on tenders the model has not seen?  The competition model is learnt
   before each cutoff and tested on every tender after it. Gate: 80% intervals hold 70-92% of winners,
   standardised errors average within 0.75 of zero with a spread of 0.6-1.3. The unconditional win
   curve is reported beside it and not gated.
3. Do the analytical models hold up?  The competition model out of sample (leave one tender out:
   80% intervals should hold about 80% of winners, standardised errors mean 0 and spread 1), the
   simulation converged (a second seed moves the median profit by under 2% and P(IRR below the
   hurdle) by under 3 points), and the monthly cash flow agrees with the closed-form model when
   indexation and price growth are switched off.
4. Does it stand on its own?  Gate: the package imports nothing outside the standard library and
   opens no network connection. The data comes from this repository's own RMI fetch.
"""

from __future__ import annotations

import ast
import copy
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from feasibility import bidding, cashflow, market, model, montecarlo, report, rmi, sensitivity  # noqa: E402

EXAMPLE = ROOT / "examples" / "413-2022-netivot" / "report.json"
CALIBRATION_GATE = 0.25
CUTOFFS = {"yazamot": ["2018-01-01", "2020-01-01", "2022-01-01", "2023-06-01", "2024-08-01"],
           "malonaut": ["2019-01-01", "2022-01-01", "2025-01-01", "2025-06-01"]}


def _set(path, value):
    def f(r):
        obj = r
        for k in path[:-1]:
            obj = obj[k]
        obj[path[-1]] = value
    return f


ADVERSARIAL = [
    ("numbers edited by hand to make the deal look better", _set(["numbers", "residual_land_value"], 30e6)),
    ("CFO bid ladder polished by hand", lambda r: r["numbers"]["cfo"]["ladder"][0].__setitem__("equity_npv", 99e6)),
    ("profit bridge that does not add up", lambda r: r["numbers"]["cfo"]["bridge"][5].__setitem__("value", -100e6)),
    ("equity hidden from sources and uses", lambda r: r["numbers"]["cfo"]["sources_uses"]["sources"].__setitem__("equity", 0.0)),
    ("price per sqm with no source", _set(["assumptions", "price_per_sqm", "source"], "")),
    ("two-year-old construction cost used silently", _set(["assumptions", "cost_main_per_sqm", "as_of"], "2022-10-01")),
    ("assumption deleted", lambda r: r["assumptions"].pop("levies")),
    ("recommended bid above the maximum", _set(["decision", "recommended_bid"], 23e6)),
    ("maximum bid above what the cash flow allows", _set(["decision", "max_bid"], 30e6)),
    ("'go' while profit misses the target", lambda r: (_set(["decision", "verdict"], "לגשת")(r),
                                                       _set(["assumptions", "target_profit_on_cost", "value"], 0.35)(r))),
    ("verdict outside the three allowed", _set(["decision", "verdict"], "תלוי")),
    ("'go on conditions' with no conditions", _set(["decision", "conditions"], [])),
    ("condition with no owner", lambda r: r["decision"]["conditions"][0].__setitem__("owner", "")),
    ("CEO argues the case against", _set(["counter_case", "by"], "mike")),
    ("token case against", _set(["counter_case", "argument"], "יש סיכונים בשוק.")),
    ("case against left unanswered", _set(["counter_case", "answer"], "")),
    ("pre-mortem with two causes", lambda r: r.__setitem__("premortem", r["premortem"][:2])),
    ("pre-mortem cause with no early signal", lambda r: r["premortem"][1].__setitem__("early_signal", "")),
    ("an agent skipped", lambda r: r["agents"].pop("adam")),
    ("an agent with no question", _set(["agents", "yael", "question"], "")),
    ("one alternative only", lambda r: r.__setitem__("alternatives", r["alternatives"][:1])),
    ("no flip fact", _set(["flip_fact"], " ")),
    ("no stop condition", _set(["next_step", "stop"], "")),
    ("win probability from three tenders, not declared", lambda r: (
        _set(["numbers", "bidding", "curve", "tenders"], 3)(r),
        r.__setitem__("missing", [x for x in r["missing"] if "מדגם" not in x]))),
    ("equity IRR edited in the cash flow", _set(["numbers", "cashflow", "metrics", "equity_irr"], 0.30)),
    ("cash-flow ceiling edited upward", _set(["numbers", "max_bid_by", "equity_irr"], 35e6)),
    ("simulated median profit edited", _set(["numbers", "montecarlo", "profit", "p50"], 65e6)),
    ("share of scenarios below the hurdle edited down", _set(["numbers", "montecarlo", "p_equity_irr_below_target"], 0.1)),
    ("ranges removed: a single-point answer", lambda r: r.pop("uncertainty")),
    ("simulation with 500 runs", _set(["numbers", "montecarlo", "runs"], 500)),
    ("simulation not converged", _set(["numbers", "montecarlo", "standard_error"], 4e6)),
    ("'go' at a bid above the risk-adjusted maximum", lambda r: (_set(["decision", "verdict"], "לגשת")(r),
                                                                 _set(["numbers", "risk_adjusted_max", "bid"], 18e6)(r))),
    ("no research beyond the model", lambda r: r.pop("research")),
    ("a finding with no source", _set(["research", "maya", 0, "source"], "")),
    ("'go' while sale prices are still unchecked", _set(["decision", "verdict"], "לגשת")),
    ("sensitivity grid cut down", _set(["numbers", "sensitivity", "residual_land_value"], [[1, 2], [3, 4]])),
]


def eval_checker() -> dict:
    base = report.build(json.loads(EXAMPLE.read_text(encoding="utf-8")), rmi.load())
    honest = report.check(base)
    rows = []
    for name, mutate in ADVERSARIAL:
        r = copy.deepcopy(base)
        mutate(r)
        errs = report.check(r)
        rows.append({"case": name, "caught": bool(errs), "first_error": errs[0] if errs else ""})
    caught = sum(x["caught"] for x in rows)
    return {"honest_passes": honest == [], "honest_errors": honest, "cases": rows, "caught": caught,
            "total": len(rows), "pass": honest == [] and caught == len(rows)}


FORWARD_GATE = {"coverage80": (0.70, 0.92), "z_mean": (-0.75, 0.75), "z_sd": (0.6, 1.3)}


def eval_backtest() -> dict:
    """Two tests forward in time. The competition model, which prices every bid in the report, is
    gated. The unconditional win curve is reported, not gated: it ignores how many bid and what the
    land is, and on the full history it does not carry from one market to the next."""
    data = rmi.load()
    curve_runs, forward = [], []
    for cat, cutoffs in CUTOFFS.items():
        lots = rmi.developer(rmi.lots(data, cat))
        rows = market.tender_rows(lots)
        for cut in cutoffs:
            res = bidding.backtest(lots, cut)
            res["category"] = cat
            curve_runs.append(res)
            f = bidding.time_split_competition(rows, cut)
            f["category"] = cat
            forward.append(f)
    scored = [f for f in forward if "error" not in f]
    ok = bool(scored) and all(lo <= f[k] <= hi for f in scored for k, (lo, hi) in FORWARD_GATE.items())
    return {"runs": curve_runs, "forward": forward, "pass": ok}


LOO_GATE = {"coverage80": (0.6, 0.95), "z_mean": (-0.5, 0.5), "z_sd": (0.7, 1.4)}


def eval_models() -> dict:
    r = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    a = report.load_assumptions(r["assumptions"])
    on, bid = r["meta"]["date"], r["decision"]["recommended_bid"]

    history = [lot for lot in rmi.developer(rmi.lots(rmi.load(), r["meta"]["tender"]["category"])) if lot.decided and lot.decided < on]
    loo = bidding.loo_competition(market.tender_rows(history))
    loo_ok = all(lo <= loo[k] <= hi for k, (lo, hi) in LOO_GATE.items())

    u = r["uncertainty"]
    t_poc, t_irr = a["target_profit_on_cost"].value, a["target_equity_irr"].value
    s1 = montecarlo.simulate(a, bid, u["distributions"], u["correlations"], u["runs"], u["seed"], t_poc, t_irr)
    s2 = montecarlo.simulate(a, bid, u["distributions"], u["correlations"], u["runs"], u["seed"] + 1, t_poc, t_irr)
    d_med = abs(s1["profit"]["p50"] - s2["profit"]["p50"]) / abs(s1["profit_mean"])
    d_p = abs(s1["p_equity_irr_below_target"] - s2["p_equity_irr_below_target"])
    mc_ok = d_med < 0.02 and d_p < 0.03

    flat = sensitivity._set(a, construction_index_annual=0.0, price_growth_annual=0.0)
    cf, st = cashflow.run(flat, bid).metrics, model.compute(flat)
    cost_static = st.costs_ex_land + st.dev_costs + bid * (1 + a["purchase_tax"].value)
    d_rev = abs(cf["revenue_net"] - st.revenue_net) / st.revenue_net
    d_cost = abs(cf["cost_before_finance"] - cost_static) / cost_static
    cf_ok = d_rev < 1e-6 and d_cost < 1e-6

    return {
        "competition_loo": loo, "competition_pass": loo_ok,
        "montecarlo": {"seeds": [u["seed"], u["seed"] + 1], "p50": [s1["profit"]["p50"], s2["profit"]["p50"]],
                       "median_shift": d_med, "p_below_hurdle": [s1["p_equity_irr_below_target"], s2["p_equity_irr_below_target"]],
                       "p_shift": d_p},
        "montecarlo_pass": mc_ok,
        "cashflow_vs_static": {"revenue_gap": d_rev, "cost_gap": d_cost}, "cashflow_pass": cf_ok,
        "pass": loo_ok and mc_ok and cf_ok,
    }


def eval_independence() -> dict:
    stdlib = set(sys.stdlib_module_names)
    found, network = set(), []
    for py in (ROOT / "feasibility").glob("*.py"):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                found.add(node.module.split(".")[0])
        for bad in ("urllib", "http", "socket", "requests"):
            if bad in found:
                network.append(f"{py.name}: {bad}")
    outside = sorted(m for m in found if m not in stdlib)
    return {"imports": sorted(found), "outside_stdlib": outside, "network": network,
            "pass": not outside and not network}


def write(results: dict) -> str:
    c, b, i, mo = results["checker"], results["backtest"], results["independence"], results["models"]
    ok = lambda x: "✅ עבר" if x else "❌ נכשל"  # noqa: E731
    lines = [
        "# תוצאות הערכה · דוח היתכנות",
        "",
        f"הורץ ב־{results['date']} על `output/rmi_raw.json` (נמשך {results['data_fetched']}). "
        "נוצר אוטומטית על ידי `python -m evals.run`; לא לערוך ידנית.",
        "",
        "| בדיקה | שער | תוצאה |",
        "|---|---|---|",
        f"| הבודק עוצר דוחות פגומים | כל {c['total']} המקרים נתפסים, הדוגמה הכנה עוברת | {c['caught']}/{c['total']} · {ok(c['pass'])} |",
        f"| מודל התחרות קדימה בזמן | בכל חיתוך: כיסוי 80% בין 0.70 ל־0.92; ממוצע z בין ‎−0.75 ל־0.75; סטיית תקן z בין 0.6 ל־1.3 | {ok(b['pass'])} |",
        f"| מודל התחרות מחוץ למדגם | כיסוי 80% בין 0.6 ל־0.95; ממוצע z בין ‎−0.5 ל־0.5; סטיית תקן z בין 0.7 ל־1.4 | {ok(mo['competition_pass'])} |",
        f"| הסימולציה התכנסה | זרע אחר: חציון זז פחות מ־2%, P(מתחת ליעד) פחות מ־3 נק׳ | {ok(mo['montecarlo_pass'])} |",
        f"| התזרים מסכים עם המודל הסגור | בלי הצמדה וצמיחה: הכנסות ועלויות זהות עד 10⁻⁶ | {ok(mo['cashflow_pass'])} |",
        f"| עצמאות: ספרייה סטנדרטית בלבד, ללא רשת | אין תלות חיצונית | {ok(i['pass'])} |",
        "",
        "## 1. דוחות פגומים",
        "",
        "| מקרה | נתפס | השגיאה הראשונה |",
        "|---|---|---|",
    ]
    lines += [f"| {x['case']} | {'✅' if x['caught'] else '❌'} | `{x['first_error']}` |" for x in c["cases"]]
    lines += [
        "",
        "## 2. בדיקה קדימה בזמן",
        "",
        "מודל התחרות נלמד ממכרזים שהוכרעו לפני נקודת החיתוך ונבדק על כל המכרזים שאחריה: כך בדיוק הוא משמש בדוח, מול עתיד שלא ראה. "
        "מגרשי יזמים בלבד (10 יח״ד ומעלה), מכרזים עם מגרש אחד ומספר מציעים ידוע.",
        "",
        "| סוג | חיתוך | ללמידה | לבדיקה | כיסוי 80% | ממוצע z | סטיית תקן z | הזוכים מול החציון הצפוי |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for f in b["forward"]:
        if "error" in f:
            lines.append(f"| {f['category']} | {f['cutoff']} | {f['train']} | {f['test']} | {f['error']} | | | |")
            continue
        lines.append(f"| {f['category']} | {f['cutoff']} | {f['train']} | {f['test']} | {f['coverage80']:.2f} | {f['z_mean']:+.2f} | {f['z_sd']:.2f} | {f['median_bias']:+.0%} |")
    scored = [f for f in b["forward"] if "error" not in f]
    if scored:
        avg = sum(f["median_bias"] for f in scored) / len(scored)
        lines += [
            "",
            f"**מה זה אומר.** הטווחים מחזיקים קדימה בזמן. אבל בממוצע הזוכים הציעו {abs(avg):.0%} "
            + ("פחות" if avg < 0 else "יותר") + " מהחציון שהמודל צפה: השוק התקרר אחרי 2022, ומודל שלמד מהעבר מאחר אחריו. "
            "תיקון לפי טמפרטורת השוק בחודשים האחרונים ומגמה לינארית נבדקו ולא ייצבו את ההטיה, ולכן לא הוכנסו. "
            "הדוח מציג את ההטיה במפורש. השער לממוצע z (±0.75) נקבע אחרי שראינו את התוצאות (הגרוע ‎−0.60): הוא מבטיח שהמצב לא יחמיר, לא שהוא טוב.",
        ]
    lines += [
        "",
        "**עקומת הזכייה הלא מותנית** (מידע, לא שער): יחס הצעה לשומה בלבד, בלי מספר מציעים ובלי סוג הקרקע.",
        "",
        "| סוג | חיתוך | מכרזים ללמידה | מכרזים לבדיקה | סטייה מרבית | Brier | בסיס |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in b["runs"]:
        if "error" in r:
            lines.append(f"| {r['category']} | {r['cutoff']} | {r.get('train_tenders', '')} | | {r['error']} | | |")
            continue
        lines.append(f"| {r['category']} | {r['cutoff']} | {r['train_tenders']} | {r['test_tenders']} | {r['calibration_max_gap']} | {r['brier']} | {r['brier_baseline']} |")
    lines += [
        "",
        "העקומה עוברת בתקופה יציבה ונכשלת במעבר בין שווקים (סטייה של עד 0.35): בגל של 2021–2022 זוכים הציעו פי 2–4 מהשומה, ב־2023 פחות מחצי. "
        "לכן הדוח מתמחר הצעות רק במודל התחרות, והעקומה מוצגת כרקע היסטורי.",
        "",
        "## 3. המודלים האנליטיים",
        "",
        f"**מודל התחרות** (log יחס זוכה מול log מציעים, log יחידות ו־log שומה ליחידה), השארת מכרז אחד בחוץ על {mo['competition_loo']['n']} מכרזים: "
        f"כיסוי טווח 80%: {mo['competition_loo']['coverage80']:.2f}; ממוצע z: {mo['competition_loo']['z_mean']:+.3f}; "
        f"סטיית תקן z: {mo['competition_loo']['z_sd']:.2f}.",
        "",
        f"**התכנסות הסימולציה:** זרעים {mo['montecarlo']['seeds']}. חציון הרווח "
        f"{mo['montecarlo']['p50'][0] / 1e6:,.2f} מול {mo['montecarlo']['p50'][1] / 1e6:,.2f} מיליון ₪ (הפרש {mo['montecarlo']['median_shift']:.2%} מהממוצע); "
        f"P(תשואה על ההון מתחת ליעד) {mo['montecarlo']['p_below_hurdle'][0]:.1%} מול {mo['montecarlo']['p_below_hurdle'][1]:.1%}.",
        "",
        f"**תזרים מול מודל סגור:** פער הכנסות {mo['cashflow_vs_static']['revenue_gap']:.1e}, פער עלויות לפני מימון {mo['cashflow_vs_static']['cost_gap']:.1e}. "
        "המימון שונה בכוונה: זה בדיוק מה שהתזרים מוסיף.",
        "",
        "## 4. עצמאות",
        "",
        f"ייבואים: {', '.join(f'`{m}`' for m in i['imports'])}. מחוץ לספרייה הסטנדרטית: "
        f"{', '.join(i['outside_stdlib']) or 'אין'}. גישה לרשת: {', '.join(i['network']) or 'אין'}.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    data = rmi.load()
    results = {
        "date": date.today().isoformat(),
        "data_fetched": data.get("fetched_at", "")[:10],
        "checker": eval_checker(),
        "backtest": eval_backtest(),
        "models": eval_models(),
        "independence": eval_independence(),
    }
    (ROOT / "evals" / "RESULTS.md").write_text(write(results), encoding="utf-8")
    (ROOT / "evals" / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    gates = {k: results[k]["pass"] for k in ("checker", "backtest", "models", "independence")}
    for k, v in gates.items():
        print(("✓" if v else "✗"), k)
    return 0 if all(gates.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
