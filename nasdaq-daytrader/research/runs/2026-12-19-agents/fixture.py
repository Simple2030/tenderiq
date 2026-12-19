"""Fabricated data only. 4 fictional desks x 24 months. Deterministic (seeded).
events.csv: one forecast opportunity per trading day per desk, three bounded features, binary outcome.
panel.csv: 40 fictional tickers x 504 days, one factor and the next-day return."""
import csv, math, random
DESKS = ["אלון", "ברוש", "גפן", "דקל"]
TRUE = {"אלון": (0.0, 0.0), "ברוש": (0.25, 0.0), "גפן": (0.25, -0.20), "דקל": (0.60, 0.0)}  # (linear, interaction)
rng = random.Random(20261219)
with open("events.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f); w.writerow(["desk", "month", "day", "x1", "x2", "x3", "p_true", "y"])
    for d in DESKS:
        a, b = TRUE[d]
        for t in range(504):
            x = [max(-2, min(2, rng.gauss(0, 1))) for _ in range(3)]
            p = 1 / (1 + math.exp(-(a * x[0] + b * x[0] * x[1])))
            w.writerow([d, t // 21 + 1, t + 1, *[round(v, 6) for v in x], round(p, 6), int(rng.random() < p)])
with open("panel.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f); w.writerow(["day", "ticker", "factor", "fwd_ret"])
    for t in range(504):
        for i in range(40):
            z = rng.gauss(0, 1)
            w.writerow([t + 1, f"T{i:02d}", round(z, 6), round(0.0005 * z + rng.gauss(0, 0.015), 8)])
