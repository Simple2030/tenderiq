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
