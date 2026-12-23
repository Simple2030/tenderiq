"""Stage 4, test 1. The desk's real task: lock a probability before the outcome, learn after it.
Three engines on the same fabricated stream, each number recomputed independently:
  A = the project's own daytrader.academy learner (unchanged code)
  B = river.linear_model.LogisticRegression (candidate to adopt)
  C = an independent re-implementation of A's update rule (checks A's arithmetic)
Run: <venv>/bin/python hands_learning.py   -> learning.json"""
import csv, json, math, sys
from collections import defaultdict
sys.path.insert(0, "../../..")
from daytrader import academy
from river import linear_model, optim
rows = defaultdict(list)
for r in csv.DictReader(open("events.csv", encoding="utf-8-sig")):
    rows[r["desk"]].append(([float(r["x1"]), float(r["x2"]), float(r["x3"])], float(r["p_true"]), int(r["y"])))
def brier(ps, ys): return sum((p - y) ** 2 for p, y in zip(ps, ys)) / len(ys)
out = {}
for desk, data in rows.items():
    ys = [y for _, _, y in data]
    model = {"weights": [[0.0] * len(v) for v in academy.features([0, 0, 0])], "loss": [0.0] * 4, "n": 0}
    own = [[0.0] * len(v) for v in academy.features([0, 0, 0])]
    riv = linear_model.LogisticRegression(optimizer=optim.SGD(0.05), l2=0.002)
    pa, pc, pb, picked, acted = [[] for _ in range(4)], [[] for _ in range(4)], [], [], 0
    for n, (x, _, y) in enumerate(data):
        call = academy.forecast({"x": x, "symbol": "QQQ"}, model)        # locked before the outcome
        for i in range(4): pa[i].append(call["p"][i])
        picked.append(call["p"][call["winner"]]); acted += call["action"] != "CASH"
        for i, v in enumerate(academy.features(x)):                      # independent arithmetic
            z = max(-15, min(15, sum(a * b for a, b in zip(v, own[i]))))
            p = 1 / (1 + math.exp(-z)); pc[i].append(p)
            step = 0.18 / math.sqrt(1 + n / 12)
            own[i] = [0.998 * w + step * (y - p) * a for a, w in zip(v, own[i])]
        feats = {"a": x[0], "b": x[1], "c": x[2], "ab": x[0] * x[1]}
        pb.append(riv.predict_proba_one(feats)[True]); riv.learn_one(feats, bool(y))
        academy.learn(model, call, y)
    oracle = brier([p for _, p, _ in data], ys)
    def window(ps, a, b): return round(brier(ps[a:b], ys[a:b]), 5)
    out[desk] = {
        "n": len(ys), "base_rate": round(sum(ys) / len(ys), 4),
        "brier_coin": window([0.5] * len(ys), 0, None), "brier_true_model": round(oracle, 5),
        "A_academy_selected": window(picked, 0, None), "A_per_model": [window(p, 0, None) for p in pa],
        "B_river": window(pb, 0, None),
        "A_vs_C_max_abs_diff": max(abs(a - c) for i in range(4) for a, c in zip(pa[i], pc[i])),
        "A_first_8": window(picked, 0, 8), "A_first_32": window(picked, 0, 32), "A_first_126": window(picked, 0, 126),
        "A_last_252": window(picked, 252, None), "B_last_252": window(pb, 252, None), "coin_last_252": window([0.5] * len(ys), 252, None),
        "A_days_acting": acted, "A_weights_direction": [round(w, 3) for w in model["weights"][1]],
        "B_weights": {k: round(v, 3) for k, v in riv.weights.items()},
    }
# How many observations until the learner beats the coin? Repeat on 400 fresh fabricated streams per signal strength.
import random
def trial(beta, n, seed):
    rng = random.Random(seed); m = {"weights": [[0.0] * len(v) for v in academy.features([0, 0, 0])], "loss": [0.0] * 4, "n": 0}
    gain = 0.0
    for _ in range(n):
        x = [max(-2, min(2, rng.gauss(0, 1))) for _ in range(3)]
        y = int(rng.random() < 1 / (1 + math.exp(-beta * x[0])))
        c = academy.forecast({"x": x, "symbol": "QQQ"}, m)
        gain += (0.5 - y) ** 2 - (c["p"][c["winner"]] - y) ** 2
        academy.learn(m, c, y)
    return gain / n
power = {}
for beta in (0.0, 0.1, 0.25, 0.6):
    for n in (8, 32, 126, 252, 504):
        g = [trial(beta, n, 1000 * n + s) for s in range(400)]
        power[f"beta={beta},n={n}"] = {"share_beating_coin": round(sum(v > 0 for v in g) / len(g), 3), "mean_brier_gain": round(sum(g) / len(g), 5)}
json.dump({"desks": out, "power": power}, open("learning.json", "w"), ensure_ascii=False, indent=1)
for d, v in out.items(): print(d, {k: v[k] for k in ("brier_coin","brier_true_model","A_academy_selected","B_river","A_vs_C_max_abs_diff","A_last_252","B_last_252","A_days_acting")})
for k, v in power.items(): print(k, v)
