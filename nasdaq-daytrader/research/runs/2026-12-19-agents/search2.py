"""Stage 2, round 2. Shorter queries (gh search matches every word), plus awesome-list sections.
Output: searches2.json, appended to search-log.csv, lists/*.md"""
import csv, json, os, subprocess, time, base64
from datetime import datetime, timezone
QUERIES = [
    ("agents", "trading agents"), ("agents", "ai hedge fund"), ("agents", "financial agent llm"),
    ("agents", "quant agent"), ("agents", "fingpt"), ("agents", "finrobot"),
    ("alpha", "alpha mining"), ("alpha", "factor mining"), ("alpha", "qlib"), ("alpha", "alphalens"),
    ("alpha", "symbolic regression"), ("text", "edgar"), ("text", "finbert"), ("text", "earnings call"),
    ("text", "structured outputs llm"), ("validation", "lookahead bias llm"), ("validation", "llm evals"),
    ("models", "time series foundation model"), ("models", "online machine learning"),
    ("skills", "claude skills"), ("skills", "claude skills quant"), ("skills", "claude code trading"),
    ("mcp", "alpaca mcp"), ("mcp", "financial mcp server"), ("mcp", "yahoo finance mcp"),
    ("orchestration", "agent framework"), ("orchestration", "claude agent sdk"),
]
FIELDS = "fullName,description,stargazersCount,forksCount,openIssuesCount,pushedAt,createdAt,license,owner,isArchived,url"
out = []; log = []
for i, (part, q) in enumerate(QUERIES, 41):
    r = subprocess.run(["gh","search","repos",q,"--sort","stars","--limit","10","--json",FIELDS],capture_output=True,text=True)
    rows = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else []
    at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out.append({"n": i, "part": part, "query": q, "at": at, "error": r.stderr.strip()[:200], "results": rows})
    log.append([i, part, q, at, len(rows), "; ".join(x["fullName"] for x in rows[:5])])
    time.sleep(2.2)
json.dump(out, open("searches2.json","w"), ensure_ascii=False, indent=1)
csv.writer(open("search-log.csv","a",newline="",encoding="utf-8")).writerows(log)
os.makedirs("lists", exist_ok=True)
for repo in ["georgezouq/awesome-ai-in-finance","leoncuhk/awesome-quant-ai","ComposioHQ/awesome-claude-skills","BehiSecc/awesome-claude-skills","karanb192/awesome-claude-skills","Persdre/awesome-llm-finance"]:
    r = subprocess.run(["gh","api",f"repos/{repo}/readme","--jq",".content"],capture_output=True,text=True)
    if r.returncode == 0:
        open(f"lists/{repo.replace('/','__')}.md","wb").write(base64.b64decode(r.stdout))
for s in out:
    print(f"#{s['n']} [{s['part']}] {s['query']}")
    for r in s["results"][:8]:
        print(f"   {r['fullName']} ★{r['stargazersCount']} push {r['pushedAt'][:10]} born {r['createdAt'][:7]} {(r.get('license') or {}).get('key','-')} {r['owner'].get('type','')[:4]} | {(r['description'] or '')[:60]}")
