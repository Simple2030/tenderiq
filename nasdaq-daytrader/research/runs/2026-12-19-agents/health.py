"""Stage 3. Health card per candidate from the GitHub API. Output: health.json, raw.csv
source: S = found by a documented search, L = awesome list, K = general knowledge (verified here only as existing)."""
import csv, json, re, subprocess
from datetime import datetime, timedelta, timezone
C = """agents|TauricResearch/TradingAgents|S
agents|virattt/ai-hedge-fund|S
agents|AI4Finance-Foundation/FinRobot|S
agents|AI4Finance-Foundation/FinGPT|S
agents|HKUDS/Vibe-Trading|S
agents|TraderAlice/OpenAlice|S
agents|chrisworsey55/atlas-gic|S
agents|microsoft/RD-Agent|K
agents|RndmVariableQ/AlphaAgent|S
agents|shloksobti/alphafinch|L
agents|flash131307/multi-agent-investment|S
agents|ashioyajotham/asof|S
agents|boom90lb/prism|S
agents|TimeCopilot/timecopilot|S
agents|cubexch/ai-fund|S
alpha|microsoft/qlib|S
alpha|RL-MLDM/alphagen|K
alpha|dhj74/AlphaEval|S
alpha|stefan-jansen/alphalens-reloaded|K
alpha|quantopian/alphalens|S
alpha|UePG-21/gpquant|S
alpha|MilesCranmer/PySR|K
alpha|trevorstephens/gplearn|K
text|dgunning/edgartools|S
text|ProsusAI/finBERT|S
text|stefanoamorelli/sec-edgar-mcp|S
text|daniel3303/Equibles|S
text|kamathhrishi/finance-agent|S
text|567-labs/instructor|K
text|pydantic/pydantic-ai|K
validation|benstaf/lookaheadbench|L
validation|Beltran12138/evidence-deflator|L
validation|HephaestLab/TraderHarness|L
validation|myc0576/SmartMoney-Cub|L
validation|eslazarev/purged-cross-validation|S
validation|quantskills/skill-backtest-overfit|S
validation|UKGovernmentBEIS/inspect_ai|K
validation|promptfoo/promptfoo|K
validation|hudson-and-thames/mlfinlab|K
models|online-ml/river|S
models|google-research/timesfm|S
models|amazon-science/chronos-forecasting|K
models|PriorLabs/TabPFN|K
models|soda-inria/tabicl|S
models|google-research/tabfm|S
skills|anthropics/skills|K
skills|quantskills/quantskills|S
skills|Jimmy7892/quant-research-skill|L
skills|TLSRUF/ai-trader-team|L
skills|beepboop2025/market-brief|L
skills|alirezarezvani/claude-skills|S
skills|AhaSignals/value-investor-skill|L
skills|eli-alvarado/us-watchlist-alerts|L
skills|ZhuLinsen/alphasift|L
mcp|alpacahq/alpaca-mcp-server|S
mcp|Alex2Yang97/yahoo-finance-mcp|S
mcp|financial-datasets/mcp-server|K
mcp|OpenBB-finance/OpenBB|K
orchestration|anthropics/claude-agent-sdk-python|S
orchestration|langchain-ai/langgraph|K
orchestration|camel-ai/camel|S
orchestration|microsoft/autogen|K
orchestration|crewAIInc/crewAI|K
orchestration|temporalio/sdk-python|K
orchestration|PrefectHQ/prefect|K"""
now = datetime.now(timezone.utc); since = (now - timedelta(days=90)).strftime("%Y-%m-%dT%H:%M:%SZ")
def api(path, headers=False):
    r = subprocess.run(["gh","api"] + (["-i"] if headers else []) + [path], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""
def count(path):
    t = api(path, True)
    if not t: return None
    m = re.search(r'page=(\d+)>; rel="last"', t)
    if m: return int(m.group(1))
    body = t.split("\r\n\r\n",1)[-1].strip() or "[]"
    try: return len(json.loads(body))
    except Exception: return None
out = []
for line in C.splitlines():
    part, repo, src = line.split("|")
    raw = api(f"repos/{repo}")
    if not raw:
        out.append({"part": part, "repo": repo, "source": src, "missing": True}); continue
    d = json.loads(raw)
    pushed = datetime.fromisoformat(d["pushed_at"].replace("Z","+00:00")); born = datetime.fromisoformat(d["created_at"].replace("Z","+00:00"))
    row = {"part": part, "repo": d["full_name"], "source": src, "stars": d["stargazers_count"], "forks": d["forks_count"],
           "open_issues": d["open_issues_count"], "pushed": d["pushed_at"][:10], "created": d["created_at"][:10],
           "license": (d.get("license") or {}).get("spdx_id"), "owner": d["owner"]["type"], "archived": d["archived"],
           "contributors": count(f"repos/{repo}/contributors?per_page=1&anon=1"),
           "commits90": count(f"repos/{repo}/commits?per_page=1&since={since}"), "description": d.get("description"), "url": d["html_url"]}
    flags = []
    if (now - born).days < 365: flags.append("בן פחות משנה")
    if row["owner"] == "User": flags.append("אדם יחיד")
    if (now - pushed).days > 182: flags.append("לא עודכן חצי שנה")
    if row["license"] in ("GPL-3.0","AGPL-3.0","GPL-2.0"): flags.append("רישיון " + row["license"])
    if row["license"] in (None,"NOASSERTION"): flags.append("רישיון לא ברור")
    if row["archived"]: flags.append("בארכיון")
    row["flags"] = flags; out.append(row)
json.dump({"checked": now.isoformat(timespec="seconds"), "rows": out}, open("health.json","w"), ensure_ascii=False, indent=1)
for r in out:
    if r.get("missing"): print("MISSING", r["repo"]); continue
    print(f"{r['part']:13} {r['repo']:42} ★{r['stars']:<6} c90={r['commits90']} contrib={r['contributors']} {r['pushed']} {r['created'][:7]} {r['license']} {r['source']} {','.join(r['flags'])}")
