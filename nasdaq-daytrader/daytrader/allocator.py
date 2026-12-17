"""The learning layer.

Each strategy earns its risk budget from its own recent results, measured in R
(profit divided by the amount risked).  The estimate is shrunk toward zero so a few
lucky trades don't inflate it, and a strategy that keeps losing drops to a small
'probation' size - it keeps trading a little so the system can notice if it recovers.
State is saved to a JSON file, so the live bot keeps learning from day to day.
"""
from __future__ import annotations

import json
from collections import deque
from pathlib import Path


class Allocator:
    def __init__(self, window: int = 40, prior_trades: float = 10.0, min_w: float = 0.25,
                 max_w: float = 1.5, probation_w: float = 0.1, probation_after: int = 20,
                 probation_below: float = -0.15, path: str | Path | None = None):
        self.window, self.k = window, prior_trades
        self.min_w, self.max_w = min_w, max_w
        self.prob_w, self.prob_n, self.prob_below = probation_w, probation_after, probation_below
        self.path = Path(path) if path else None
        self.hist: dict[str, deque] = {}
        if self.path and self.path.exists():
            for k, v in json.loads(self.path.read_text()).items():
                self.hist[k] = deque(v, maxlen=window)

    def score(self, strategy: str) -> tuple[float, int]:
        h = self.hist.get(strategy, ())
        return (sum(h) / (len(h) + self.k), len(h))

    def weight(self, strategy: str) -> float:
        s, n = self.score(strategy)
        if n >= self.prob_n and s < self.prob_below:
            return self.prob_w
        return max(self.min_w, min(self.max_w, 1.0 + s))

    def update(self, strategy: str, r_multiple: float) -> None:
        self.hist.setdefault(strategy, deque(maxlen=self.window)).append(round(r_multiple, 4))

    def save(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({k: list(v) for k, v in self.hist.items()}))

    def snapshot(self) -> dict:
        return {k: {"trades": self.score(k)[1], "score_R": round(self.score(k)[0], 3),
                    "weight": round(self.weight(k), 2)} for k in self.hist}
