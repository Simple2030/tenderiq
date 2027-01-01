"""Which assumption matters, how much, and how far it can move before the deal breaks.

- Tornado: each uncertain input set to its own 10th and 90th percentile, the others at base. The
  width of the bar is how much that one input alone can swing the profit; sorted widest first. It
  tells the team where an extra week of research is worth the most.
- Break-even: for each input, the value at which profit at the bid falls to zero, and the value at
  which it falls to the target. The distance from base, in percent, is the margin of safety.
- Stress: named scenarios a credit committee asks about, each a set of changes run together.
"""

from __future__ import annotations

from . import cashflow
from .model import Assumption
from .montecarlo import inv_cdf


def _set(a: dict, **values) -> dict:
    b = dict(a)
    for k, v in values.items():
        base = a.get(k)
        b[k] = Assumption(v, base.source, base.as_of, base.confidence) if isinstance(base, Assumption) else v
    return b


def _val(a: dict, k: str) -> float:
    x = a[k]
    return float(x.value if isinstance(x, Assumption) else x)


def tornado(a: dict, bid: float, specs: dict) -> list[dict]:
    base = cashflow.run(a, bid).metrics
    rows = []
    for k, spec in specs.items():
        lo_v, hi_v = inv_cdf(spec, 0.1), inv_cdf(spec, 0.9)
        lo_m = cashflow.run(_set(a, **{k: lo_v}), bid).metrics
        hi_m = cashflow.run(_set(a, **{k: hi_v}), bid).metrics
        rows.append({
            "input": k, "base": _val(a, k), "p10": lo_v, "p90": hi_v,
            "profit_at_p10": lo_m["profit"], "profit_at_p90": hi_m["profit"],
            "irr_at_p10": lo_m["equity_irr"], "irr_at_p90": hi_m["equity_irr"],
            "swing": abs(hi_m["profit"] - lo_m["profit"]),
        })
    rows.sort(key=lambda r: -r["swing"])
    return [dict(r, base_profit=base["profit"]) for r in rows]


def breakeven(a: dict, bid: float, key: str, target_poc: float, lo: float, hi: float) -> dict:
    """Values of `key` at which profit on cost reaches 0 and the target, searched between lo and hi."""
    def poc(x: float) -> float:
        return cashflow.run(_set(a, **{key: x}), bid).metrics["profit_on_cost"]

    def solve(level: float) -> float | None:
        f_lo, f_hi = poc(lo) - level, poc(hi) - level
        if f_lo * f_hi > 0:
            return None
        x0, x1 = lo, hi
        for _ in range(60):
            mid = (x0 + x1) / 2
            f_mid = poc(mid) - level
            if f_lo * f_mid <= 0:
                x1 = mid
            else:
                x0, f_lo = mid, f_mid
        return (x0 + x1) / 2

    base = _val(a, key)
    zero, at_target = solve(0.0), solve(target_poc)
    return {
        "input": key, "base": base, "at_zero_profit": zero, "at_target": at_target,
        "margin_to_zero": None if zero is None else (zero - base) / base,
        "margin_to_target": None if at_target is None else (at_target - base) / base,
    }


STRESS = [
    ("מחירים ‎−10%‎", {"price_per_sqm": 0.90}),
    ("עלות בנייה ‎+10%‎", {"cost_main_per_sqm": 1.10, "cost_service_per_sqm": 1.10}),
    ("ריבית ‎+2 נק׳‎", {"finance_rate_annual": "+0.02"}),
    ("עיכוב בהיתר 12 חודשים", {"months_to_permit": "+12"}),
    ("קצב מכירות חצי", {"absorption_units_per_month": 0.5}),
    ("מיתון: מחיר ‎−10%‎, קצב חצי, ריבית ‎+2‎", {"price_per_sqm": 0.90, "absorption_units_per_month": 0.5,
                                                "finance_rate_annual": "+0.02"}),
]


def stress(a: dict, bid: float, scenarios=STRESS) -> list[dict]:
    base = cashflow.run(a, bid).metrics
    rows = [{"scenario": "בסיס", **{k: base[k] for k in ("profit", "profit_on_cost", "equity_irr", "peak_equity", "peak_debt")}}]
    for name, changes in scenarios:
        vals = {}
        for k, c in changes.items():
            v = _val(a, k)
            vals[k] = v + float(c) if isinstance(c, str) else v * c
        m = cashflow.run(_set(a, **vals), bid).metrics
        rows.append({"scenario": name, **{k: m[k] for k in ("profit", "profit_on_cost", "equity_irr", "peak_equity", "peak_debt")}})
    return rows
