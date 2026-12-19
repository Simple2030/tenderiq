"""Stage 2. Documented GitHub searches for the agent, knowledge and skills layer.
Run: python3 search.py   (needs an authenticated gh CLI). Output: searches.json, search-log.csv"""
import csv, json, subprocess, time
from datetime import datetime, timezone

QUERIES = [
    ("agents", "multi-agent llm trading"), ("agents", "trading agents llm framework"),
    ("agents", "llm hedge fund agents"), ("agents", "financial analyst agent llm"),
    ("agents", "quant research agent autonomous"), ("agents", "llm stock prediction agent memory"),
    ("alpha", "formulaic alpha mining"), ("alpha", "alpha factor mining reinforcement learning"),
    ("alpha", "symbolic regression alpha factors"), ("alpha", "llm alpha factor generation"),
    ("alpha", "quantitative investment platform machine learning"), ("alpha", "factor analysis alphalens"),
    ("text", "sec edgar filings python"), ("text", "earnings call transcript llm analysis"),
    ("text", "financial sentiment analysis finbert"), ("text", "financial news llm dataset point-in-time"),
    ("text", "financial llm open source finetune"), ("text", "structured extraction llm pydantic"),
    ("validation", "llm lookahead bias backtest"), ("validation", "deflated sharpe ratio"),
    ("validation", "combinatorial purged cross validation"), ("validation", "llm evaluation framework agents"),
    ("models", "time series foundation model forecasting"), ("models", "tabular foundation model"),
    ("models", "online learning python streaming"), ("models", "conformal prediction time series"),
    ("skills", "claude skills trading"), ("skills", "claude code plugin stock"),
    ("skills", "claude skills finance investing"), ("skills", "awesome claude skills"),
    ("mcp", "mcp server stock market data"), ("mcp", "mcp server alpaca trading"),
    ("mcp", "mcp server sec edgar"), ("mcp", "mcp server financial data"),
    ("orchestration", "agent orchestration framework python"), ("orchestration", "durable workflow agents python"),
    ("lists", "awesome llm finance"), ("lists", "awesome quant"), ("lists", "awesome ai in finance"),
    ("lists", "awesome systematic trading"),
]
FIELDS = "fullName,description,stargazersCount,forksCount,openIssuesCount,pushedAt,createdAt,license,owner,isArchived,url"
out, log = [], []
for i, (part, q) in enumerate(QUERIES, 1):
    r = subprocess.run(["gh", "search", "repos", q, "--sort", "stars", "--limit", "12", "--json", FIELDS],
                       capture_output=True, text=True)
    rows = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else []
    at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out.append({"n": i, "part": part, "query": q, "at": at, "error": r.stderr.strip()[:200], "results": rows})
    log.append([i, part, q, at, len(rows), "; ".join(x["fullName"] for x in rows[:5])])
    time.sleep(2.2)
json.dump(out, open("searches.json", "w"), ensure_ascii=False, indent=1)
w = csv.writer(open("search-log.csv", "w", newline="", encoding="utf-8-sig"))
w.writerow(["מספר", "חלק", "חיפוש", "זמן (UTC)", "תוצאות", "חמש הראשונות"]); w.writerows(log)
print(len(out), sum(len(x["results"]) for x in out), [x["n"] for x in out if x["error"]])
