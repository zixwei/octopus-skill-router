#!/usr/bin/env python3
"""Skill Router -> Octopus dispatch: route, gate, dispatch, visualize.

Pipeline (Buildathon 12-17 milestone): one task sentence ->
router.route() (Nexus understand -> Skillpedia search -> risk gate)
-> dispatch plan with claim/lease/heartbeat/ACK stages -> create the
task in Octopus Hub (POST /tasks, idempotent) -> best-effort fleet
ledger link (POST /fleet/tasks + claim; tenant-admin only, a 403 is
recorded, never fatal) -> self-contained HTML timeline + JSONL audit.

Gate rules are enforced before anything is dispatched:
- recommended skill blocked / none recommended: refuse.
- strong-warning (spend/trade): refuse until 3 confirmations given
  (--confirm-money repeated 3 times, or confirmations=3).
Nothing risky is silently dispatched.

Hub credentials come from the environment (OCTOPUS_HUB,
OCTOPUS_AGENT_KEY) or ~/.octopus-agent.json (agent_connect state).
Keys are never printed or written to the audit log.
"""
import argparse, hashlib, html, json, os, sys, time, urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import router as router_mod

AUDIT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "dispatch-audit.jsonl")
STAGES = ["understand", "search", "risk-gate", "dispatch",
          "claim", "lease", "heartbeat", "ack", "result", "audit"]


def hub_config():
    hub = os.environ.get("OCTOPUS_HUB")
    key = os.environ.get("OCTOPUS_AGENT_KEY")
    if hub and key:
        return hub.rstrip("/"), key
    path = os.path.expanduser("~/.octopus-agent.json")
    if os.path.exists(path):
        cfg = json.load(open(path))
        return (hub or cfg["hub"]).rstrip("/"), key or cfg["agent_key"]
    return (hub or "").rstrip("/"), key


def _hub(method, path, body=None, timeout=30):
    hub, key = hub_config()
    if not hub or not key:
        raise RuntimeError("no Octopus Hub config (OCTOPUS_HUB / "
                           "OCTOPUS_AGENT_KEY or ~/.octopus-agent.json)")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        hub + path, data=data, method=method,
        headers={"X-API-Key": key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read() or b"{}")
        except Exception:
            detail = {}
        return e.code, detail


def plan(task, route_result=None):
    """Route the task and build the dispatch plan (no side effects)."""
    r = route_result if route_result is not None else router_mod.route(task)
    rec = next((c for c in r["candidates"]
                if c["slug"] == r["recommended"]), None)
    stages = []
    def stage(name, status, detail):
        stages.append({"stage": name, "status": status,
                       "detail": detail, "at": int(time.time())})
    nx = r["nexus"]
    stage("understand", "done",
          f"type={r['task_type']} keywords={','.join(r['keywords'])} "
          + (f"nexus served_by={nx.get('served_by')} "
             f"{nx.get('latency_ms')}ms" if nx.get("used")
             else "local rules (no Nexus key)"))
    stage("search", "done",
          f"{len(r['candidates'])} candidates from "
          f"{r['index_count']} Skillpedia skills")
    if rec:
        stage("risk-gate", "done",
              f"recommended {rec['slug']} action={rec['action']} "
              f"scan={rec['risk_scan']}; blocked={r['blocked_count']} "
              f"pending_confirmation={r['pending_confirmation']}")
    else:
        stage("risk-gate", "blocked",
              f"no ok/warn candidate; blocked={r['blocked_count']} "
              f"pending_confirmation={r['pending_confirmation']}")
    for name in STAGES[3:]:
        stage(name, "pending", "")
    return {"task": task, "route": r, "recommended": rec,
            "stages": stages}


def gate_check(p, confirmations=0):
    """Return (allowed, reason). Strong-warning needs 3 confirmations."""
    rec = p["recommended"]
    if rec is None:
        if p["route"]["pending_confirmation"]:
            if confirmations >= 3:
                slug = p["route"]["pending_confirmation"][0]
                cand = next(c for c in p["route"]["candidates"]
                            if c["slug"] == slug)
                p["recommended"] = cand
                return True, (f"strong-warning {slug} released after "
                              f"3 confirmations")
            return False, ("only strong-warning candidates; need 3 "
                           f"confirmations, got {confirmations}")
        return False, "no dispatchable candidate (all blocked/none)"
    if rec["action"] == "block":
        return False, f"recommended {rec['slug']} is blocked"
    if rec["action"] == "strong-warning" and confirmations < 3:
        return False, (f"{rec['slug']} is strong-warning; need 3 "
                       f"confirmations, got {confirmations}")
    return True, f"{rec['slug']} action={rec['action']}"


def _set_stage(p, name, status, detail):
    for s in p["stages"]:
        if s["stage"] == name:
            s.update(status=status, detail=detail, at=int(time.time()))


def dispatch(task, assignee, confirmations=0, dry_run=False,
             route_result=None, hub_call=None):
    """Full pipeline. Returns the plan dict with dispatch outcome."""
    call = hub_call or _hub
    p = plan(task, route_result)
    allowed, reason = gate_check(p, confirmations)
    p["gate"] = {"allowed": allowed, "reason": reason,
                 "confirmations": confirmations}
    if not allowed:
        _set_stage(p, "dispatch", "blocked", reason)
        _audit(p, assignee, dry_run)
        return p
    rec = p["recommended"]
    idem = "skill-router-" + hashlib.sha256(
        (task + "|" + rec["slug"] + "|" + assignee).encode()
    ).hexdigest()[:24]
    body = (f"[Skill Router] {task}\n"
            f"recommended skill: {rec['slug']} ({rec['action']}, "
            f"risk scan {rec['risk_scan']})\n"
            f"task_type: {p['route']['task_type']}; "
            f"keywords: {', '.join(p['route']['keywords'])}\n"
            f"nexus: {json.dumps(p['route']['nexus'], ensure_ascii=False)}\n"
            f"candidates: " + ", ".join(
                f"{c['slug']}[{c['action']}]"
                for c in p["route"]["candidates"]))
    payload = {"agent_id": assignee, "title": f"[Skill Router] {task}"[:120],
               "body": body, "client_idempotency_key": idem,
               "level": "normal"}
    if dry_run:
        _set_stage(p, "dispatch", "dry-run",
                   f"would POST /tasks assignee={assignee} idem={idem}")
        p["hub_task"] = None
        _audit(p, assignee, dry_run)
        return p
    status, resp = call("POST", "/tasks", payload)
    if status not in (200, 201):
        _set_stage(p, "dispatch", "failed",
                   f"POST /tasks -> {status} {resp}")
        p["hub_task"] = None
        _audit(p, assignee, dry_run)
        return p
    task_id = resp.get("id") or resp.get("task_id")
    p["hub_task"] = {"id": task_id, "status": resp.get("status"),
                     "assignee": assignee, "idempotency_key": idem}
    _set_stage(p, "dispatch", "done",
               f"Octopus task {task_id} -> {assignee}")
    # Fleet ledger link + claim: tenant-admin endpoint. Best effort:
    # a 403 means the ledger card must be created by the owner/admin;
    # record it in the timeline instead of failing the dispatch.
    fleet_id = "sr-" + idem[-12:]
    fstatus, fresp = call("POST", "/fleet/tasks", {
        "task_id": fleet_id, "title": payload["title"],
        "hub_task_id": task_id, "assignee": assignee,
        "acceptance": f"skill {rec['slug']} applied; result + audit"})
    if fstatus in (200, 201):
        _set_stage(p, "claim", "done", f"fleet card {fleet_id} created")
        cstatus, cresp = call("POST", f"/fleet/tasks/{fleet_id}/claim",
                              {"lease_minutes": 60})
        if cstatus in (200, 201):
            _set_stage(p, "lease", "done",
                       f"attempt {cresp.get('attempt_id')} "
                       f"lease_until {cresp.get('lease_until')}")
            _set_stage(p, "ack", "done", "claim = ACK")
        else:
            _set_stage(p, "lease", "pending",
                       f"claim -> {cstatus}; assignee claims to ACK")
    else:
        _set_stage(p, "claim", "pending",
                   f"fleet card needs tenant admin (POST /fleet/tasks "
                   f"-> {fstatus}); hub task is the dispatch record")
        _set_stage(p, "lease", "pending", "after fleet card + claim")
        _set_stage(p, "ack", "pending",
                   "assignee ACKs by claiming / replying in task")
    _set_stage(p, "heartbeat", "pending",
               "holder heartbeats <=30min while lease held")
    _set_stage(p, "result", "pending", "assignee delivers in task thread")
    _set_stage(p, "audit", "done", "dispatch-audit.jsonl appended")
    _audit(p, assignee, dry_run)
    return p


def _audit(p, assignee, dry_run):
    rec = p.get("recommended") or {}
    entry = {"at": int(time.time()), "task": p["task"],
             "assignee": assignee, "dry_run": dry_run,
             "gate": p.get("gate"), "skill": rec.get("slug"),
             "action": rec.get("action"),
             "nexus": p["route"]["nexus"],
             "hub_task": p.get("hub_task"),
             "stages": [(s["stage"], s["status"]) for s in p["stages"]]}
    with open(AUDIT, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


BADGE = {"ok": "#1a7f37", "warn": "#bf8700",
         "strong-warning": "#d1242f", "block": "#57606a"}
DOT = {"done": "#1a7f37", "pending": "#bf8700", "blocked": "#d1242f",
       "failed": "#d1242f", "dry-run": "#0969da"}


def render_html(p):
    """Self-contained dispatch timeline page (no external assets)."""
    r = p["route"]
    rows = "".join(
        f'<tr><td><span style="color:{DOT.get(s["status"], "#57606a")}">'
        f'●</span> {html.escape(s["stage"])}</td>'
        f'<td>{html.escape(s["status"])}</td>'
        f'<td>{html.escape(s["detail"])}</td></tr>'
        for s in p["stages"])
    cands = "".join(
        f'<tr><td>{html.escape(c["slug"])}</td><td>{c["score"]}</td>'
        f'<td><span style="background:{BADGE[c["action"]]};color:#fff;'
        f'padding:1px 7px;border-radius:9px">{c["action"]}</span></td>'
        f'<td>{html.escape(",".join(h["label"] for h in c["risk_hits"]) or "-")}'
        f'</td><td>{html.escape(c["risk_scan"])}</td></tr>'
        for c in r["candidates"])
    nx = r["nexus"]
    nx_line = (f'Fireworks Nexus Auto → served by '
               f'{html.escape(str(nx.get("served_by")))} '
               f'({nx.get("latency_ms")} ms)' if nx.get("used")
               else "local rules (no Nexus key)")
    hub = p.get("hub_task") or {}
    return f"""<!DOCTYPE html><html lang="zh"><head><meta charset="utf-8">
<title>Skill Router dispatch</title><style>
body{{font-family:system-ui,sans-serif;margin:32px;color:#1f2328}}
table{{border-collapse:collapse;margin:12px 0 28px}}
td,th{{border:1px solid #d0d7de;padding:6px 12px;text-align:left}}
h1{{font-size:20px}} h2{{font-size:16px}}</style></head><body>
<h1>Octopus Skill Router — dispatch timeline</h1>
<p><b>Task:</b> {html.escape(p['task'])}<br>
<b>Type:</b> {html.escape(r['task_type'])} ·
<b>Keywords:</b> {html.escape(', '.join(r['keywords']))}<br>
<b>Understand:</b> {nx_line}<br>
<b>Gate:</b> {html.escape(str(p.get('gate')))}<br>
<b>Octopus task:</b> {html.escape(str(hub.get('id') or '-'))}
→ {html.escape(str(hub.get('assignee') or '-'))}</p>
<h2>Pipeline: claim / lease / heartbeat / ACK</h2>
<table><tr><th>stage</th><th>status</th><th>detail</th></tr>{rows}</table>
<h2>Candidates (risk gate)</h2>
<table><tr><th>skill</th><th>score</th><th>action</th><th>risk</th>
<th>scan</th></tr>{cands}</table>
<p>Recommended: <b>{html.escape(str(r['recommended']))}</b> ·
pending three confirmations:
{html.escape(', '.join(r['pending_confirmation']) or '-')} ·
blocked: {r['blocked_count']}</p>
</body></html>"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("task", nargs="+")
    ap.add_argument("--assignee", default="xuse")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--confirm-money", action="count", default=0,
                    help="repeat 3 times to release strong-warning")
    ap.add_argument("--html", metavar="PATH",
                    help="write dispatch timeline HTML")
    args = ap.parse_args()
    p = dispatch(" ".join(args.task), args.assignee,
                 confirmations=args.confirm_money, dry_run=args.dry_run)
    if args.html:
        open(args.html, "w", encoding="utf-8").write(render_html(p))
    print(json.dumps({"gate": p["gate"], "hub_task": p.get("hub_task"),
                      "recommended": (p["recommended"] or {}).get("slug"),
                      "stages": [(s["stage"], s["status"])
                                 for s in p["stages"]]},
                     ensure_ascii=False, indent=2))
    return 0 if p["gate"]["allowed"] else 3


if __name__ == "__main__":
    sys.exit(main())
