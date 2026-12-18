"""How likely a bid is to win, from what won before: the base rate a bid strategy starts from.

The residual land value says the most we can pay. Whether that is enough to win is a separate
question, answered by history: in past tenders of the same kind, how high above or below the RMI
appraisal did the winning bid land? If 70% of winners paid at most 1.3x the appraisal, a bid at
1.3x would have won about 70% of those tenders, other things equal.

Other things are rarely equal (location, timing, the number of bidders), so the estimate is a base
rate to argue from, not a forecast. `backtest` measures how well it held on tenders decided after
the ones it learnt from.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from statistics import median

from .rmi import Lot


@dataclass
class WinCurve:
    """Winning ratio (winning bid / appraisal) as a weighted distribution.

    Lots in one tender are decided on the same day by the same bidders, so they move together: in
    this data 93 lots came from two tenders in one month. Each tender therefore carries a weight of
    one, shared among its lots; the effective sample is the number of tenders, not lots.
    """

    ratios: list[float]  # sorted
    weights: list[float]  # aligned with ratios, summing to the number of tenders
    tenders: int

    @classmethod
    def from_lots(cls, lots: list[Lot]) -> "WinCurve":
        counts: dict[int, int] = {}
        usable = [lot for lot in lots if lot.win_ratio]
        for lot in usable:
            counts[lot.tender_id] = counts.get(lot.tender_id, 0) + 1
        pairs = sorted((lot.win_ratio, 1 / counts[lot.tender_id]) for lot in usable)
        return cls([r for r, _ in pairs], [w for _, w in pairs], len(counts))

    @property
    def n(self) -> int:
        return self.tenders

    def p_win(self, ratio: float) -> float:
        """Weighted share of past tenders whose winning ratio was at or below `ratio`."""
        if not self.ratios:
            raise ValueError("no history to estimate from")
        idx = bisect_right(self.ratios, ratio)
        return sum(self.weights[:idx]) / sum(self.weights)

    def ratio_for(self, p: float) -> float:
        """The lowest ratio to appraisal that would have won a weighted share `p` of past tenders."""
        if not 0 < p <= 1:
            raise ValueError("p must be in (0, 1]")
        total, acc = sum(self.weights), 0.0
        for r, w in zip(self.ratios, self.weights):
            acc += w
            if acc / total >= p - 1e-9:
                return r
        return self.ratios[-1]

    def summary(self) -> dict:
        q = self.ratio_for
        return {"tenders": self.n, "lots": len(self.ratios), "p25": q(0.25), "median": q(0.5), "p75": q(0.75), "p90": q(0.9)}


def money_left_on_table(lots: list[Lot]) -> dict:
    """In single-lot tenders: how far the winner bid above the runner-up, as a share of the winning bid."""
    gaps = [
        (lot.bids[0] - lot.bids[1]) / lot.bids[0]
        for lot in lots
        if lot.single_lot and len(lot.bids) >= 2 and lot.bids[0] > 0
    ]
    if not gaps:
        return {"n": 0}
    gaps.sort()
    return {"n": len(gaps), "median": median(gaps), "p75": gaps[int(0.75 * (len(gaps) - 1))]}


def split_by_date(lots: list[Lot], cutoff: str) -> tuple[list[Lot], list[Lot]]:
    train = [lot for lot in lots if lot.win_ratio and lot.decided and lot.decided < cutoff]
    test = [lot for lot in lots if lot.win_ratio and lot.decided and lot.decided >= cutoff]
    return train, test


def backtest(lots: list[Lot], cutoff: str) -> dict:
    """Learn the curve from lots decided before `cutoff`; test it on lots decided after.

    Calibration (lot level): if the curve is right, the share of later winning ratios that fall
    below its p-quantile should be about p. Reported for p = 0.25, 0.5, 0.75, 0.9.

    Brier score (bid level, single-lot tenders): every bid submitted is a prediction (p_win at its
    ratio) and an outcome (won or not). Compared with a no-skill baseline that gives every bid the
    test set's overall win rate. Lower is better; below the baseline means the curve adds information.
    """
    train, test = split_by_date(lots, cutoff)
    curve = WinCurve.from_lots(train)
    if curve.n < 8 or len({lot.tender_id for lot in test}) < 5:
        return {"cutoff": cutoff, "train_tenders": curve.n, "error": "not enough tenders on one side"}

    test_curve = WinCurve.from_lots(test)
    calibration = {}
    for p in (0.25, 0.5, 0.75, 0.9):
        observed = test_curve.p_win(curve.ratio_for(p))  # weighted by tender, like the curve
        calibration[str(p)] = round(observed, 3)

    preds, outcomes = [], []
    for lot in test:
        if not (lot.single_lot and lot.appraisal and len(lot.bids) >= 2):
            continue
        for i, bid in enumerate(lot.bids):
            preds.append(curve.p_win(bid / lot.appraisal))
            outcomes.append(1.0 if i == 0 else 0.0)
    brier = baseline = None
    if preds:
        base_rate = sum(outcomes) / len(outcomes)
        brier = sum((p - o) ** 2 for p, o in zip(preds, outcomes)) / len(preds)
        baseline = sum((base_rate - o) ** 2 for o in outcomes) / len(outcomes)

    max_gap = max(abs(calibration[k] - float(k)) for k in calibration)
    return {
        "cutoff": cutoff,
        "train_tenders": curve.n,
        "test_tenders": test_curve.n,
        "train_summary": {k: round(v, 3) for k, v in curve.summary().items()},
        "calibration_expected_vs_observed": calibration,
        "calibration_max_gap": round(max_gap, 3),
        "bids_scored": len(preds),
        "brier": round(brier, 4) if brier is not None else None,
        "brier_baseline": round(baseline, 4) if baseline is not None else None,
    }


# ---------------------------------------------------------------------------------------------
# Competition model: the winning ratio given how many will bid
# ---------------------------------------------------------------------------------------------

N01 = __import__("statistics").NormalDist()


def predict_ratio(reg: dict, bidders: float, units: float, appraisal: float | None = None) -> dict:
    """Predicted log winning ratio and its predictive spread from the competition regression.

    The spread adds the residual variance to the uncertainty of the coefficients at this point,
    so a tender unlike the ones the model learnt from gets a wider interval, as it should.
    """
    import math

    from .market import features_of

    names = reg.get("features") or ["log_bidders", "log_units"]
    x = [1.0] + features_of(names, bidders, units, appraisal)
    k = len(x)
    beta = [c["estimate"] for c in reg["coefficients"]]
    mu = sum(b * v for b, v in zip(beta, x))
    var_mean = sum(x[i] * reg["cov"][i][j] * x[j] for i in range(k) for j in range(k))
    sigma = math.sqrt(reg["s2"] + var_mean)
    return {"mu": mu, "sigma": sigma, "median_ratio": math.exp(mu),
            "pi80": [math.exp(mu + s * 1.2816 * sigma) for s in (-1, 1)]}


def p_win_model(pred: dict, ratio: float) -> float:
    import math

    return N01.cdf((math.log(ratio) - pred["mu"]) / pred["sigma"]) if ratio > 0 else 0.0


def loo_competition(rows: list[dict]) -> dict:
    """Leave-one-tender-out check of the competition model: fit without a tender, predict it.

    If the model is honest about its uncertainty, about 80% of tenders fall inside their 80%
    interval, and the standardised errors have mean near 0 and spread near 1.
    """
    import math
    from statistics import fmean, pstdev

    from .market import feature_names, features_of, ols, regression_data

    data = regression_data(rows)
    names = feature_names(data)
    z, inside = [], 0
    for i, r in enumerate(data):
        rest = data[:i] + data[i + 1:]
        if len(rest) < 6:
            return {"n": len(data), "error": "too few tenders"}
        reg = ols([features_of(names, x["bidders"], x["units"], x.get("appraisal")) for x in rest],
                  [math.log(x["ratio"]) for x in rest], names)
        reg["features"] = names
        pred = predict_ratio(reg, r["bidders"], r["units"], r.get("appraisal"))
        zi = (math.log(r["ratio"]) - pred["mu"]) / pred["sigma"]
        z.append(zi)
        inside += abs(zi) <= 1.2816
    return {"n": len(data), "coverage80": inside / len(data), "z_mean": fmean(z), "z_sd": pstdev(z)}


def time_split_competition(rows: list[dict], cutoff: str, until: str | None = None) -> dict:
    """The competition model learnt on tenders decided before `cutoff`, tested on those decided
    from `cutoff` to `until`: the honest test, since a bid is always priced against a future the
    model has not seen. Leave-one-out mixes past and future and cannot see a market that turned.

    median_bias is how far the actual winners fell from the predicted median, as a ratio: -0.18
    means future winners bid 18% below what the model expected.
    """
    import math
    from statistics import fmean, pstdev

    from .market import competition_regression, regression_data

    train = [r for r in rows if r["decided"] and r["decided"] < cutoff]
    test = regression_data([r for r in rows if r["decided"] and r["decided"] >= cutoff and (until is None or r["decided"] < until)])
    reg = competition_regression(train)
    if "error" in reg or len(test) < 10:
        return {"cutoff": cutoff, "train": reg.get("n", 0), "test": len(test), "error": "too few tenders on one side"}
    z, resid = [], []
    for r in test:
        p = predict_ratio(reg, r["bidders"], r["units"], r.get("appraisal"))
        resid.append(math.log(r["ratio"]) - p["mu"])
        z.append(resid[-1] / p["sigma"])
    return {"cutoff": cutoff, "train": reg["n"], "test": len(test),
            "coverage80": sum(abs(x) <= 1.2816 for x in z) / len(z), "z_mean": fmean(z), "z_sd": pstdev(z),
            "median_bias": math.exp(fmean(resid)) - 1}


def bid_ev(profit_at, appraisal: float, p_win, low: float, high: float, steps: int = 40) -> dict:
    """Expected profit of each bid: chance of winning times the profit if we win.

    A higher bid wins more often and earns less when it does; the peak of the product is the bid
    that maximises expected profit. It is a reference point, not the answer: it ignores the cost of
    tying up equity in a tender we lose and the value of the next tender.
    """
    grid = []
    for k in range(steps + 1):
        b = low + (high - low) * k / steps
        p = p_win(b / appraisal)
        prof = profit_at(b)
        grid.append({"bid": b, "p_win": p, "profit": prof, "ev": p * prof})
    best = max(grid, key=lambda g: g["ev"])
    return {"grid": grid, "best": best}
