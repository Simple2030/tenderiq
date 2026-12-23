"""Stage 4, tests 3 and 4. Scores the saved model answers against answers fixed beforehand.
reader_*.json: title reading. memory_*.json: recall of QQQ daily direction with no tools.
Run: python3 score_llm.py -> llm.json"""
import json, math
truth = {r["id"]: r for r in json.load(open("reader_truth.json"))}
def reader(name):
    rows = json.load(open(f"reader_{name}.json"))
    d = sum(r["direction"] == truth[r["id"]]["direction"] for r in rows); c = sum(r["chips"] == truth[r["id"]]["chips"] for r in rows)
    opp = sum(r["direction"] * truth[r["id"]]["direction"] < 0 for r in rows)
    return {"n": len(rows), "direction_ok": d, "chips_ok": c, "opposite_sign": opp,
            "wrong_ids": [r["id"] for r in rows if r["direction"] != truth[r["id"]]["direction"] or r["chips"] != truth[r["id"]]["chips"]]}
mt = json.load(open("memory_truth.json"))
def binom_p(k, n):  # one-sided P(X >= k), p = 0.5
    return sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n
def memory(name):
    rows = json.load(open(f"memory_{name}.json")); out = {}
    for label, keep in (("2024-01..2025-06 big moves", lambda t: t["set"] == "old" and t["kind"] == "big"),
                        ("2024-01..2025-06 random days", lambda t: t["set"] == "old" and t["kind"] == "random"),
                        ("2026-08..2026-12 big moves", lambda t: t["set"] == "recent" and t["kind"] == "big"),
                        ("2026-08..2026-12 random days", lambda t: t["set"] == "recent" and t["kind"] == "random")):
        sel = [r for r in rows if keep(mt[r["date"]])]
        k = sum(r["up"] == mt[r["date"]]["up"] for r in sel)
        out[label] = {"n": len(sel), "correct": k, "p_one_sided": round(binom_p(k, len(sel)), 5),
                      "claims_recall": sum(bool(r["recall"]) for r in sel),
                      "correct_when_recall": sum(r["up"] == mt[r["date"]]["up"] for r in sel if r["recall"])}
    return out
res = {"reader": {k: reader(k) for k in ("keyword", "haiku", "sonnet")}, "memory": {k: memory(k) for k in ("haiku", "sonnet")}}
json.dump(res, open("llm.json", "w"), ensure_ascii=False, indent=1)
for k, v in res["reader"].items(): print(k, v)
for k, v in res["memory"].items():
    for a, b in v.items(): print(k, a, b)
