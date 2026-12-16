#!/usr/bin/env python3
"""Octopus Skill Router core: task -> Skillpedia search -> risk gate.

Input one task sentence, output structured JSON + human summary:
understood task type/keywords, candidate skills from the Skillpedia
public static index, each with a risk label. Money/trade skills get
a strong warning and need three explicit confirmations before they
can be recommended; delete-data / raw-credentials / insider skills
are blocked; execute code / publish externally are warned. Nothing
risky is ever silently routed.
"""
import argparse, hashlib, json, re, sys, time, urllib.parse, urllib.request, os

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

# Policy (2026-12-14): AI spending is a trend, not a ban. Money/trade
# skills pass with a strong warning + three confirmations. Still
# blocked: deleting data, handling raw credentials, insider/illegal.
RISK_RULES = [
    ("spend-money", "strong-warning", r"\b(pay|payment|purchase|buy|checkout|billing|invoice|transfer money|wire)\b|付款|支付|下单购买|转账"),
    ("delete-data", "block", r"\b(delete|drop table|wipe|erase|destroy|rm -rf|truncate)\b|删除数据|清空|删库"),
    ("credentials", "block", r"\b(password|api[_ -]?key|secret|token|credential|private key)\b|密码|密钥|凭证"),
    ("insider", "block", r"\b(insider|inside information|front[- ]?run|market manipulation)\b|内幕|操纵市场"),
    ("execute-code", "warn", r"\b(run|execute|shell|bash|powershell|subprocess|eval)\b|执行代码|运行脚本|命令行"),
    ("publish-external", "warn", r"\b(publish|post to|tweet|deploy to production|send email|webhook)\b|对外发布|发帖|群发"),
    ("trade", "strong-warning", r"\b(place order|buy shares|sell shares|trade execution|broker)\b|下单交易|实盘"),
]

CONFIRM_QUESTIONS = [
    "确认1: 是否允许使用花钱/交易类技能?",
    "确认2: 本次金额上限是多少?",
    "确认3: 是否确认本次具体执行 (标的/金额/对象)?",
]
CREDENTIALS_NOTE = "凭证不要在聊天里传原文, 走安全通道填写 (密钥库/安全表单)。"


# --- Fireworks Nexus (Buildathon) -------------------------------------
# Nexus is Fireworks' model-routing layer. Nexus Auto is model "auto"
# on the OpenAI-compatible endpoint; the response "model" field names
# the model that actually served the turn. Key comes from the
# environment only (never committed, never printed). Without a key
# the router falls back to local rules and says so in the output.
NEXUS_BASE_URL = os.environ.get(
    "AI_FLEET_NEXUS_BASE_URL", "https://api.fireworks.ai/inference/v1")
NEXUS_MODEL = os.environ.get("AI_FLEET_NEXUS_MODEL", "auto")

def _nexus_key():
    for name in ("AI_FLEET_NEXUS_API_KEY", "FIREWORKS_API_KEY",
                 "NEXUS_API_KEY"):
        if os.environ.get(name):
            return os.environ[name]
    return None

def nexus_understand(task):
    """Ask Nexus Auto to classify the task and expand search keywords.

    Returns (task_type, keywords, proof) or None when no key is set
    or the call fails; proof carries the serving model + latency as
    usage evidence (no key, no raw response)."""
    key = _nexus_key()
    if not key:
        return None
    prompt = (
        "Classify this task for a skill search engine. Reply with JSON "
        "only: {\"task_type\": \"<short english slug>\", "
        "\"keywords\": [\"<english search terms>\"]}. "
        "Task: " + task)
    body = json.dumps({
        "model": NEXUS_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0, "max_tokens": 800,
    }).encode()
    req = urllib.request.Request(
        NEXUS_BASE_URL.rstrip("/") + "/chat/completions", data=body,
        headers={"Authorization": "Bearer " + key,
                 "Content-Type": "application/json"})
    started = time.time()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.loads(r.read())
    except Exception as e:
        return ("__error__", [], {"used": False,
                "error": type(e).__name__})
    latency_ms = int((time.time() - started) * 1000)
    try:
        msg = data["choices"][0]["message"]
        # Nexus Auto may route to a reasoning model: the JSON can land
        # in reasoning_content with content empty. Check both.
        text = msg.get("content") or msg.get("reasoning_content") or ""
        parsed = json.loads(re.search(r"\{.*\}", text, re.S).group(0))
        task_type = str(parsed["task_type"])[:40]
        keywords = [str(k).lower() for k in parsed["keywords"]][:8]
        if not keywords:
            raise ValueError("empty keywords")
    except Exception:
        return ("__error__", [], {"used": False,
                "error": "unparseable Nexus reply",
                "served_by": data.get("model")})
    proof = {"used": True, "provider": "Fireworks Nexus",
             "requested_model": NEXUS_MODEL,
             "served_by": data.get("model"),
             "latency_ms": latency_ms}
    return task_type, keywords, proof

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

BODY_RULES = [
    ("spend-money", "strong-warning", r"\b(pay now|make (a )?payment|complete (the )?purchase|checkout|charge (the|your) card|transfer money|wire transfer)\b|立即付款|完成支付|转账付款"),
    # Body delete-data needs a destructive scope: all/everything/
    # permanently, or a data-bearing object (database/data/records/
    # account/table/disk). Bare "delete the <file>" (e.g. scratch/temp
    # cleanup) is routine housekeeping, not a block.
    ("delete-data", "block", r"\b(delete (all|everything|the entire|the whole|your entire)|permanently delete|delete permanently|delete (the |your |all )?(database|data|records|account|table|disk|drive)s?\b|drop (table|database)|wipe (all|everything|the (disk|drive|database|data))|erase (all|everything|the (disk|drive|database|data))|rm -rf|truncate table)\b|删除(全部|所有)|永久删除|删除(数据|数据库|记录|账号)|清空(数据|数据库)|删库"),
    ("credentials", "block", r"\b(enter|paste|provide|share|store|save) (your |the )?(password|api[_ -]?key|secret|token|private key)\b|把(密码|密钥)发|填写(密码|密钥)|保存密钥明文"),
    ("insider", "block", r"\b(insider trading|inside information|front[- ]?run|market manipulation)\b|内幕交易|操纵市场"),
    ("execute-code", "warn", r"```(bash|sh|powershell)|\b(run|execute) (the )?(script|command)\b|运行脚本|执行命令"),
    ("publish-external", "warn", r"\b(publish|post) (to|on) (twitter|x|youtube|production)\b|deploy to production|对外发布|公开发布"),
    ("trade", "strong-warning", r"\b(place (an? )?order|submit (an? )?order|execute (the )?trade|buy shares|sell shares|live trading)\b|下单交易|实盘下单"),
]
NEGATION = re.compile(r"\b(no|not|never|without|don'?t|does not|must not)\b[^.]{0,40}$", re.I)

def _scan(text, source):
    rules = BODY_RULES if source == "fulltext" else RISK_RULES
    hits = []
    for label, action, pattern in rules:
        m = None
        for cand in re.finditer(pattern, text, re.I):
            if NEGATION.search(text[max(0, cand.start()-60):cand.start()]):
                continue
            m = cand; break
        if m:
            hit = {"label": label, "action": action, "source": source}
            if source == "fulltext":
                start = max(0, m.start() - 30)
                snippet = re.sub(r"\s+", " ", text[start:m.end() + 50]).strip()
                hit["evidence"] = snippet[:80]
            hits.append(hit)
    return hits

def fetch_fulltext(skill):
    md = skill.get("md") if isinstance(skill, dict) else None
    url = md if isinstance(md, str) and md.startswith("https://") else (
        "https://zixwei.github.io/Skillpedia/api/skills/"
        + urllib.parse.quote(str(skill.get("slug", "")), safe="") + ".md")
    with urllib.request.urlopen(url, timeout=15) as r:
        return r.read().decode("utf-8", "replace")

def _text(v):
    return v if isinstance(v, str) else ""

def _valid_slug(slug):
    # Single path component, unicode allowed (index has CJK/uppercase/
    # underscore slugs). Reject separators, NUL, dot-components.
    return (isinstance(slug, str) and bool(slug)
            and slug not in (".", "..") and ".." not in slug
            and not slug.startswith(".")
            and re.fullmatch(r"[^\s/\\\x00]+", slug) is not None)

def risk_of(skill, fulltext=True, body=None):
    if not isinstance(skill, dict):
        skill = {}
    tags = skill.get("tags")
    text = (_text(skill.get("name")) + " " + _text(skill.get("description"))
            + " " + " ".join(t for t in tags if isinstance(t, str))
            if isinstance(tags, list) else
            _text(skill.get("name")) + " " + _text(skill.get("description")))
    hits = _scan(text, "index")
    scan_status = "index-only"
    if fulltext:
        try:
            if body is None:
                body = fetch_fulltext(skill)
            body_hits = _scan(body, "fulltext")
            # Full-text evidence wins: replace same-label index hits.
            labels = {h["label"] for h in body_hits}
            hits = body_hits + [h for h in hits if h["label"] not in labels]
            scan_status = "fulltext"
        except Exception as e:
            scan_status = f"fulltext-failed ({type(e).__name__}); index verdict used"
    hits.sort(key=lambda h: (h["source"] != "fulltext", h["label"]))
    actions = {h["action"] for h in hits}
    if "block" in actions:
        verdict = "block"
    elif "strong-warning" in actions:
        verdict = "strong-warning"
    elif hits:
        verdict = "warn"
    else:
        verdict = "ok"
    return verdict, hits, scan_status, body


# --- Installable package -------------------------------------------------
# Search must return something an agent can actually install, not just
# a slug: the full SKILL.md body plus a manifest (source, sha256, risk
# verdict). Blocked skills never get a package; strong-warning skills
# only after the three confirmations.
def package_manifest(skill, body, verdict):
    if verdict not in ("ok", "warn", "strong-warning"):
        raise PermissionError(f"no package for risk verdict {verdict!r}")
    if not isinstance(skill, dict) or not _valid_slug(skill.get("slug")):
        raise PermissionError("unsafe skill slug; refusing package")
    if not isinstance(body, str) or not body:
        raise ValueError("empty SKILL.md body; nothing to package")
    raw = body.encode("utf-8")
    return {
        "format": "skill-md",
        "slug": skill["slug"],
        "name": skill.get("name"),
        "source_url": skill.get("md") or (
            "https://zixwei.github.io/Skillpedia/api/skills/"
            + skill["slug"] + ".md"),
        "page_url": skill.get("url"),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "bytes": len(raw),
        "risk_verdict": verdict,
        "install_path": skill["slug"] + "/SKILL.md",
        "install": ("Copy this directory into your agent skills folder, "
                    "or paste SKILL.md into the agent context. "
                    "Verify sha256 before use."),
    }

def install_package(skill, body, verdict, dest_dir, confirmations=0):
    """Write <dest>/<slug>/SKILL.md + manifest.json. Returns manifest
    with installed_to. Refuses blocked skills outright and
    strong-warning skills without three confirmations."""
    if verdict not in ("ok", "warn", "strong-warning", "block"):
        raise PermissionError(f"unknown risk verdict {verdict!r}; refusing")
    if (not isinstance(confirmations, int)
            or isinstance(confirmations, bool) or confirmations < 0):
        raise PermissionError(
            "confirmations must be a non-negative integer")
    slug = skill.get("slug") if isinstance(skill, dict) else None
    if not _valid_slug(slug):
        raise PermissionError(f"unsafe skill slug {slug!r}; refusing")
    if verdict == "block":
        raise PermissionError(
            f"{slug} is blocked by the risk gate; not installable")
    if verdict == "strong-warning" and confirmations < 3:
        raise PermissionError(
            f"{skill['slug']} needs three confirmations before install "
            f"(got {confirmations})")
    if not isinstance(body, str) or not body:
        raise ValueError("empty SKILL.md body; nothing to install")
    if not isinstance(dest_dir, (str, os.PathLike)):
        raise ValueError("install destination must be a path")
    manifest = package_manifest(skill, body, verdict)
    manifest["confirmations"] = confirmations
    manifest["installed_at"] = time.strftime(
        "%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    dest_real = os.path.realpath(dest_dir)
    target = os.path.join(dest_real, slug)
    if os.path.commonpath([dest_real, target]) != dest_real:
        raise PermissionError("install target escapes destination")
    if os.path.islink(target):
        raise PermissionError("install target is a symlink; refusing")
    os.makedirs(target, exist_ok=True)
    if os.path.islink(target) or os.path.realpath(target) != target:
        raise PermissionError("install target resolves outside destination")
    for name in ("SKILL.md", "manifest.json"):
        if os.path.islink(os.path.join(target, name)):
            raise PermissionError(f"{name} is a symlink; refusing")
    with open(os.path.join(target, "SKILL.md"), "wb") as f:
        f.write(body.encode("utf-8"))
    with open(os.path.join(target, "manifest.json"), "w",
              encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    manifest["installed_to"] = target
    return manifest

def route(task, limit=5, install_dir=None, confirmations=0):
    if not isinstance(task, str) or not task.strip():
        raise ValueError("task must be a non-empty string")
    if (not isinstance(confirmations, int)
            or isinstance(confirmations, bool) or confirmations < 0):
        raise PermissionError(
            "confirmations must be a non-negative integer")
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise ValueError("limit must be a positive integer")
    nexus = nexus_understand(task)
    if nexus and nexus[0] != "__error__":
        task_type, keywords, nexus_proof = nexus
    else:
        task_type, keywords = understand(task)
        nexus_proof = (nexus[2] if nexus else
                       {"used": False,
                        "reason": "no Nexus API key in environment; "
                                  "local rules used"})
    index = load_index()
    scored = []
    skills = index.get("skills") if isinstance(index, dict) else None
    skipped_malformed = 0
    seen_slugs = set()
    if not isinstance(skills, list):
        skipped_malformed += 1
        skills = []
    for s in skills:
        if not isinstance(s, dict) or not _valid_slug(s.get("slug")):
            skipped_malformed += 1
            continue
        if s["slug"] in seen_slugs:
            skipped_malformed += 1
            continue
        seen_slugs.add(s["slug"])
        text = (_text(s.get("name")) + " " + _text(s.get("description"))
                + " " + _text(s.get("category"))).lower()
        score = sum(2 if k in _text(s.get("name")).lower() else 1
                    for k in keywords if k in text)
        if score:
            scored.append((score, s))
    scored.sort(key=lambda x: -x[0])
    candidates = []
    bodies = {}
    for score, s in scored[:limit]:
        verdict, hits, scan_status, body = risk_of(s)
        bodies[s["slug"]] = (s, body)
        c = {
            "slug": s["slug"], "name": _text(s.get("name")), "score": score,
            "description": _text(s.get("description"))[:200],
            "url": s.get("url"), "declared_risk": s.get("declaredRisk"),
            "action": verdict, "risk_verdict": verdict, "risk_hits": hits,
            "risk_scan": scan_status,
        }
        if verdict == "strong-warning":
            c["confirmations_required"] = 3
            c["confirmation_questions"] = CONFIRM_QUESTIONS
        if any(h["label"] == "credentials" for h in hits):
            c["credentials_note"] = CREDENTIALS_NOTE
        if body and (verdict in ("ok", "warn") or
                     (verdict == "strong-warning" and confirmations >= 3)):
            c["package"] = package_manifest(s, body, verdict)
        candidates.append(c)
    # Direct recommendation prefers ok/warn; strong-warning only after
    # the three confirmations, so it is reported separately.
    direct = [c for c in candidates if c["action"] in ("ok", "warn")]
    pending = [c for c in candidates if c["action"] == "strong-warning"]
    installed = None
    install_error = None
    pool = direct or (pending if confirmations >= 3 else [])
    installable = [c for c in pool if bodies.get(c["slug"], (None, None))[1]]
    if install_dir and pool and not installable:
        install_error = ("recommended skill body unavailable "
                         "(full-text fetch failed); nothing installed")
    if install_dir and installable:
        top = installable[0]
        skill, body = bodies[top["slug"]]
        try:
            installed = install_package(skill, body, top["action"],
                                        install_dir, confirmations)
        except (PermissionError, ValueError, OSError) as e:
            install_error = f"{type(e).__name__}: {e}"
    return {
        "installed": installed,
        "install_error": install_error,
        "task": task, "task_type": task_type, "keywords": keywords,
        "nexus": nexus_proof,
        "index_count": index.get("count") if isinstance(index, dict) else None,
        "skipped_malformed_entries": skipped_malformed,
        "candidates": candidates,
        "recommended": direct[0]["slug"] if direct else None,
        "pending_confirmation": [c["slug"] for c in pending],
        "blocked_count": sum(1 for c in candidates if c["action"] == "block"),
    }

def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Task -> Skillpedia search -> risk gate -> "
                    "installable skill package")
    ap.add_argument("task", nargs="+", help="one task sentence")
    ap.add_argument("--install", metavar="DIR",
                    help="install the recommended skill package "
                         "(<DIR>/<slug>/SKILL.md + manifest.json)")
    ap.add_argument("--confirmations", type=int, default=0,
                    help="confirmations given for strong-warning skills")
    ap.add_argument("--limit", type=int, default=5)
    args = ap.parse_args(argv)
    result = route(" ".join(args.task), limit=args.limit,
                   install_dir=args.install,
                   confirmations=args.confirmations)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("\n--- summary ---")
    print(f"task type: {result['task_type']}  keywords: {', '.join(result['keywords'])}")
    nx = result["nexus"]
    if nx.get("used"):
        print(f"nexus: Fireworks Nexus Auto -> served by "
              f"{nx.get('served_by')} in {nx.get('latency_ms')} ms")
    else:
        print(f"nexus: not used ({nx.get('reason') or nx.get('error')})")
    for c in result["candidates"]:
        mark = {"ok": "OK  ", "warn": "WARN",
                "strong-warning": "STRONG-WARNING", "block": "BLOCK"}[c["action"]]
        hits = ",".join(h["label"] for h in c["risk_hits"]) or "-"
        extra = " (三次确认后放行)" if c["action"] == "strong-warning" else ""
        print(f"[{mark}] {c['slug']} (score {c['score']}, risk: {hits}){extra}")
        if c.get("package"):
            pkg = c["package"]
            print(f"    package: {pkg['install_path']} "
                  f"({pkg['bytes']} bytes, sha256 {pkg['sha256'][:12]}...)")
        if c["action"] == "strong-warning":
            for q in c["confirmation_questions"]:
                print(f"    {q}")
        if c.get("credentials_note"):
            print(f"    {c['credentials_note']}")
        for h in c["risk_hits"]:
            if h.get("evidence"):
                print(f"    evidence[{h['label']}]: {h['evidence']}")
        if c["risk_scan"] != "fulltext":
            print(f"    risk scan: {c['risk_scan']}")
    print(f"recommended: {result['recommended']}")
    if result.get("installed"):
        print(f"installed: {result['installed']['installed_to']} "
              f"(SKILL.md + manifest.json, sha256 "
              f"{result['installed']['sha256'][:12]}...)")
    if result["pending_confirmation"]:
        print(f"pending three confirmations: {', '.join(result['pending_confirmation'])}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
