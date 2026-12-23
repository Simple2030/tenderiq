"""Written by the separate reviewer (stage 5), kept as evidence: the same power simulation as hands_learning.py,
with two extra arms: the true model, and the correctly specified sub-model inside academy."""
import sys, math, random
import json, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
from daytrader import academy
def run(beta, n, seed):
    rng = random.Random(seed); m = {"weights": [[0.0]*len(v) for v in academy.features([0,0,0])], "loss": [0.0]*4, "n": 0}
    g_all = g_or = g_skip8 = g_dir = 0.0; first = []
    w = [0.0, 0.0]
    for t in range(n):
        x = [max(-2, min(2, rng.gauss(0, 1))) for _ in range(3)]
        p = 1/(1+math.exp(-beta*x[0])); y = int(rng.random() < p)
        c = academy.forecast({"x": x, "symbol": "QQQ"}, m)
        if t < 8: first.append(c["p"][c["winner"]])
        d = (0.5-y)**2 - (c["p"][c["winner"]]-y)**2
        g_all += d
        if t >= 8: g_skip8 += d
        g_or += (0.5-y)**2 - (p-y)**2
        g_dir += (0.5-y)**2 - (c["p"][1]-y)**2
        academy.learn(m, c, y)
    return g_all/n, g_or/n, g_skip8/max(1,n-8), g_dir/n, first
OUT = {}
for beta in (0.0, 0.25, 0.6):
    for n in (252, 504):
        R = [run(beta, n, 1000*n+s) for s in range(400)]
        sh = lambda i: sum(r[i] > 0 for r in R)/len(R)
        OUT[f"beta={beta},n={n}"] = {"academy_selected": sh(0), "true_model": sh(1), "direction_model_only": sh(3)}
        print(beta, n, "academy", sh(0), "oracle", sh(1), "academy_skip8", sh(2), "direction_model_only", sh(3))
r = run(0.0, 20, 1)[4]; print("first8 picked p", [round(v,4) for v in r])

json.dump(OUT, open(os.path.join(os.path.dirname(__file__), "power.json"), "w"), indent=1)
