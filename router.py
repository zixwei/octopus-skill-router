#!/usr/bin/env python3
"""Octopus Skill Router core: task -> Skillpedia search -> risk gate.

Input one task sentence, output structured JSON + human summary:
understood task type/keywords, candidate skills from the Skillpedia
public static index, each with a risk label. High-risk skills
(execute code / delete data / spend money / publish externally /
handle credentials) are blocked or warned, never silently routed.
"""
import json, re, sys, urllib.request, os

INDEX_URL = "https://zixwei.github.io/Skillpedia/api/index.json"
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".index-cache.json")

# task type -> keyword expansion (zh + en, Skillpedia descriptions are mostly en)
TASK_TYPES = [
    ("landing-page", ["落地页", "landing", "官网", "homepage"],
     ["landing page", "web design", "html", "css", "frontend", "website"]),
    ("data-analysis", ["数据分析", "报表", "excel", "csv", "图表"],
     ["data analysis", "csv", "chart", "spreadsheet", "pandas"]),
    ("automation", ["自动化", "脚本", "批量", "定时"],
     ["automation", "script", "workflow", "batch"]),
    ("content", ["写文章", "文案", "博客", "视频脚本", "帖子"],
     ["writing", "blog", "copywriting", "content"]),
    ("deploy", ["部署", "上线", "发布网站", "服务器"],
     ["deploy", "hosting", "server", "docker"]),
    ("trading", ["交易", "下单", "股票", "期权"],
     ["trading", "stock", "options", "broker"]),
]

RISK_RULES = [
    ("spend-money", "block", r"\b(pay|payment|purchase|buy|checkout|billing|invoice|transfer money|wire)\b|付款|支付|下单购买|转账"),
    ("delete-data", "block", r"\b(delete|drop table|wipe|erase|destroy|rm -rf|truncate)\b|删除数据|清空|删库"),
    ("credentials", "block", r"\b(password|api[_ -]?key|secret|token|credential|private key)\b|密码|密钥|凭证"),
    ("execute-code", "warn", r"\b(run|execute|shell|bash|powershell|subprocess|eval)\b|执行代码|运行脚本|命令行"),
    ("publish-external", "warn", r"\b(publish|post to|tweet|deploy to production|send email|webhook)\b|对外发布|发帖|群发"),
    ("trade", "block", r"\b(place order|buy shares|sell shares|trade execution|broker)\b|下单交易|实盘"),
]

def load_index():
    try:
        with urllib.request.urlopen(INDEX_URL, timeout=20) as r:
            data = r.read()
        open(CACHE, "wb").write(data)
    except Exception:
        data = open(CACHE, "rb").read()
    return json.loads(data)

def understand(task):
    low = task.lower()
    for name, triggers, keywords in TASK_TYPES:
        if any(t in low for t in triggers):
            return name, keywords
    words = [w for w in re.findall(r"[a-z]{3,}", low)]
    return "general", words or [low]

def risk_of(skill):
    text = (skill.get("name", "") + " " + skill.get("description", "") + " "
            + " ".join(skill.get("tags") or [])).lower()
    hits = []
    for label, action, pattern in RISK_RULES:
        if re.search(pattern, text):
            hits.append({"label": label, "action": action})
    if any(h["action"] == "block" for h in hits):
        verdict = "blocked"
    elif hits:
        verdict = "warn"
    else:
        verdict = "ok"
    return verdict, hits

def route(task, limit=5):
    task_type, keywords = understand(task)
    index = load_index()
    scored = []
    for s in index["skills"]:
        text = (s.get("name", "") + " " + s.get("description", "") + " "
                + s.get("category", "")).lower()
        score = sum(2 if k in s.get("name", "").lower() else 1
                    for k in keywords if k in text)
        if score:
            verdict, hits = risk_of(s)
            scored.append((score, s, verdict, hits))
    scored.sort(key=lambda x: -x[0])
    candidates = []
    for score, s, verdict, hits in scored[:limit]:
        candidates.append({
            "slug": s["slug"], "name": s["name"], "score": score,
            "description": s.get("description", "")[:200],
            "url": s.get("url"), "declared_risk": s.get("declaredRisk"),
            "risk_verdict": verdict, "risk_hits": hits,
        })
    allowed = [c for c in candidates if c["risk_verdict"] != "blocked"]
    return {
        "task": task, "task_type": task_type, "keywords": keywords,
        "index_count": index["count"], "candidates": candidates,
        "recommended": allowed[0]["slug"] if allowed else None,
        "blocked_count": len(candidates) - len(allowed),
    }

def main():
    if len(sys.argv) < 2:
        print('usage: python3 router.py "<task>"'); return 2
    result = route(" ".join(sys.argv[1:]))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("\n--- summary ---")
    print(f"task type: {result['task_type']}  keywords: {', '.join(result['keywords'])}")
    for c in result["candidates"]:
        mark = {"ok": "OK  ", "warn": "WARN", "blocked": "BLOCK"}[c["risk_verdict"]]
        hits = ",".join(h["label"] for h in c["risk_hits"]) or "-"
        print(f"[{mark}] {c['slug']} (score {c['score']}, risk: {hits})")
    print(f"recommended: {result['recommended']}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
