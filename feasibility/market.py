"""What the RMI record says about the market: land cost per unit, what drives the winning price, and
the comparable tenders.

- Land cost per housing unit, all-in (winning bid plus development costs, divided by units), is the
  figure developers compare across cities. Reported with its spread, by tender.
- A regression of the winning ratio (winning bid / appraisal, in logs) on the number of bidders and
  the size of the tender says how much competition, rather than the land, sets the price. With a
  few dozen tenders the estimates are wide; the standard errors and R² are reported so nobody reads
  more into them than they hold.
- Bootstrap confidence intervals resample whole tenders, never lots, for the same reason the win
  curve weighs tenders: lots in one tender are not independent.
- Comparables: the closest tenders by settlement and size, with what was paid.
"""

from __future__ import annotations

import math
import random
from statistics import fmean, median

from .rmi import Lot


def solve(A: list[list[float]], b: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting."""
    n = len(A)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-12:
            raise ValueError("singular matrix")
        M[c], M[p] = M[p], M[c]
        for r in range(n):
            if r != c:
                f = M[r][c] / M[c][c]
                M[r] = [x - f * y for x, y in zip(M[r], M[c])]
    return [M[i][n] / M[i][i] for i in range(n)]


def inverse(A: list[list[float]]) -> list[list[float]]:
    n = len(A)
    cols = [solve(A, [1.0 if i == j else 0.0 for i in range(n)]) for j in range(n)]
    return [[cols[j][i] for j in range(n)] for i in range(n)]


def ols(X: list[list[float]], y: list[float], names: list[str]) -> dict:
    """Least squares with an intercept, classical standard errors, t-statistics and R²."""
    n, k = len(y), len(X[0]) + 1
    Z = [[1.0] + row for row in X]
    ZtZ = [[sum(Z[r][i] * Z[r][j] for r in range(n)) for j in range(k)] for i in range(k)]
    Zty = [sum(Z[r][i] * y[r] for r in range(n)) for i in range(k)]
    beta = solve(ZtZ, Zty)
    fitted = [sum(b * z for b, z in zip(beta, row)) for row in Z]
    resid = [a - f for a, f in zip(y, fitted)]
    sse = sum(e * e for e in resid)
    ybar = fmean(y)
    sst = sum((v - ybar) ** 2 for v in y)
    dof = n - k
    s2 = sse / dof if dof > 0 else float("nan")
    inv = inverse(ZtZ)
    se = [math.sqrt(max(s2 * inv[i][i], 0)) for i in range(k)]
    return {
        "n": n,
        "s2": s2,
        "cov": [[s2 * inv[i][j] for j in range(k)] for i in range(k)],
        "r2": 1 - sse / sst if sst else None,
        "coefficients": [
            {"name": nm, "estimate": b, "se": s, "t": b / s if s else None}
            for nm, b, s in zip(["const"] + names, beta, se)
        ],
    }


def tender_rows(lots: list[Lot]) -> list[dict]:
    """One row per lot with a result, carrying the figures developers compare."""
    rows = []
    for lot in lots:
        if not (lot.winning_bid and lot.appraisal):
            continue
        rows.append({
            "tender": lot.tender, "tender_id": lot.tender_id, "decided": lot.decided,
            "settlement": lot.settlement, "neighbourhood": lot.neighbourhood, "units": lot.units,
            "appraisal": lot.appraisal, "winning_bid": lot.winning_bid, "dev_costs": lot.dev_costs or 0.0,
            "ratio": lot.win_ratio, "bidders": len(lot.bids) if lot.single_lot else None,
            "all_in_per_unit": (lot.winning_bid + (lot.dev_costs or 0)) / lot.units if lot.units else None,
            "single_lot": lot.single_lot,
        })
    return rows


def bootstrap_median(rows: list[dict], key: str, n: int = 2000, seed: int = 11) -> dict:
    """Median across tenders of `key` (each tender's own median counts once), with a 90% bootstrap interval."""
    by_tender: dict[int, list[float]] = {}
    for r in rows:
        if r.get(key) is not None:
            by_tender.setdefault(r["tender_id"], []).append(r[key])
    groups = list(by_tender.values())
    if len(groups) < 5:
        return {"tenders": len(groups), "error": "too few tenders"}
    per_tender = [median(g) for g in groups]  # one value per tender, as in the win curve
    rng = random.Random(seed)
    meds = sorted(median(rng.choices(per_tender, k=len(per_tender))) for _ in range(n))
    point = median(per_tender)
    return {"tenders": len(groups), "median": point, "ci90": [meds[int(0.05 * n)], meds[int(0.95 * n) - 1]]}


def regression_data(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r["single_lot"] and r["bidders"] and r["bidders"] >= 2 and r["units"]]


FEATURES = ["log_bidders", "log_units", "log_appraisal_per_unit"]


def features_of(names: list[str], bidders: float, units: float, appraisal: float | None) -> list[float]:
    """The regression's inputs for one tender, in the order `names` lists them."""
    val = {"log_bidders": math.log(bidders), "log_units": math.log(units)}
    if appraisal:
        val["log_appraisal_per_unit"] = math.log(appraisal / units)
    return [val[n] for n in names]


def feature_names(data: list[dict]) -> list[str]:
    """Appraisal per unit joins the model when every tender has it. On the full RMI history it is the
    strongest predictor (cheap land per unit, mostly the periphery, is bid far above its appraisal;
    expensive land close to it), and it raises the out-of-sample fit; region and year add nothing once
    it is in."""
    return FEATURES if all(r.get("appraisal") for r in data) else FEATURES[:2]


def competition_regression(rows: list[dict]) -> dict:
    """log(winning ratio) on log(bidders), log(units) and log(appraisal per unit), single-lot tenders."""
    data = regression_data(rows)
    if len(data) < 8:
        return {"n": len(data), "error": "too few single-lot tenders"}
    names = feature_names(data)
    X = [features_of(names, r["bidders"], r["units"], r.get("appraisal")) for r in data]
    y = [math.log(r["ratio"]) for r in data]
    res = ols(X, y, names)
    res["features"] = names
    b = res["coefficients"][1]["estimate"]
    res["reading"] = {"doubling_bidders_moves_ratio_by": 2**b - 1}
    if "log_appraisal_per_unit" in names:
        res["reading"]["doubling_appraisal_per_unit_moves_ratio_by"] = 2 ** res["coefficients"][3]["estimate"] - 1
    return res


def comparables(rows: list[dict], settlement: int | None, units: int | None, before: str, k: int = 8) -> list[dict]:
    """The closest tenders decided before `before`: same settlement first, then by size."""
    pool = [r for r in rows if r["decided"] and r["decided"] < before and r["units"]]

    def distance(r: dict) -> tuple:
        same = 0 if settlement is not None and r["settlement"] == settlement else 1
        size = abs(math.log(r["units"] / units)) if units else 0
        return (same, size)

    seen, out = set(), []
    for r in sorted(pool, key=distance):
        if r["tender_id"] in seen:
            continue
        seen.add(r["tender_id"])
        out.append(r)
        if len(out) == k:
            break
    return out


def summary(lots: list[Lot], before: str, settlement: int | None, units: int | None) -> dict:
    rows = [r for r in tender_rows(lots) if r["decided"] and r["decided"] < before]
    return {
        "lots": len(rows),
        "tenders": len({r["tender_id"] for r in rows}),
        "ratio": bootstrap_median(rows, "ratio"),
        "all_in_per_unit": bootstrap_median(rows, "all_in_per_unit"),
        "regression": competition_regression(rows),
        "comparables": comparables(rows, settlement, units, before),
    }
