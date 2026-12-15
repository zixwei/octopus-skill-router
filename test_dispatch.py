#!/usr/bin/env python3
"""Unit tests for dispatch gate + pipeline (fake route, fake Hub)."""
import dispatch as d

def fake_route(action="ok", pending=None):
    cand = {"slug": "demo-skill", "name": "Demo", "score": 3,
            "description": "", "url": None, "declared_risk": None,
            "action": action, "risk_verdict": action, "risk_hits": [],
            "risk_scan": "fulltext"}
    if action == "strong-warning":
        cand["confirmations_required"] = 3
    return {"task": "t", "task_type": "general", "keywords": ["demo"],
            "nexus": {"used": False, "reason": "test"},
            "index_count": 17000, "candidates": [cand],
            "recommended": "demo-skill" if action in ("ok", "warn") else None,
            "pending_confirmation": pending or
            (["demo-skill"] if action == "strong-warning" else []),
            "blocked_count": 1 if action == "block" else 0}

def fake_hub_factory(fleet_status=403):
    calls = []
    def call(method, path, body=None):
        calls.append((method, path))
        if path == "/tasks":
            assert body["client_idempotency_key"].startswith("skill-router-")
            return 201, {"id": "task-123", "status": "submitted"}
        if path == "/fleet/tasks":
            return fleet_status, {"id": body["task_id"]}
        if path.endswith("/claim"):
            return 201, {"attempt_id": "sr-x#1", "lease_until": "soon"}
        return 404, {}
    return call, calls

def test_ok_dispatches():
    call, calls = fake_hub_factory()
    p = d.dispatch("做个落地页", "xuse", route_result=fake_route(),
                   hub_call=call)
    assert p["gate"]["allowed"] and p["hub_task"]["id"] == "task-123"
    stages = {s["stage"]: s["status"] for s in p["stages"]}
    assert stages["dispatch"] == "done"
    assert stages["claim"] == "pending"  # fleet needs tenant admin
    assert ("POST", "/tasks") in calls

def test_fleet_claim_lease_ack():
    call, _ = fake_hub_factory(fleet_status=201)
    p = d.dispatch("t", "xuse", route_result=fake_route(), hub_call=call)
    stages = {s["stage"]: s["status"] for s in p["stages"]}
    assert stages["claim"] == stages["lease"] == stages["ack"] == "done"

def test_strong_warning_needs_three():
    call, calls = fake_hub_factory()
    r = fake_route("strong-warning")
    p = d.dispatch("t", "xuse", confirmations=2, route_result=r,
                   hub_call=call)
    assert not p["gate"]["allowed"] and not calls
    p = d.dispatch("t", "xuse", confirmations=3,
                   route_result=fake_route("strong-warning"), hub_call=call)
    assert p["gate"]["allowed"] and p["hub_task"]["id"] == "task-123"

def test_blocked_refused():
    call, calls = fake_hub_factory()
    p = d.dispatch("t", "xuse", route_result=fake_route("block"),
                   hub_call=call)
    assert not p["gate"]["allowed"] and not calls

def test_dry_run_no_hub_call():
    call, calls = fake_hub_factory()
    p = d.dispatch("t", "xuse", dry_run=True, route_result=fake_route(),
                   hub_call=call)
    assert p["gate"]["allowed"] and not calls
    assert {s["stage"]: s["status"] for s in p["stages"]}["dispatch"] == "dry-run"

def test_html_timeline():
    call, _ = fake_hub_factory()
    p = d.dispatch("做个落地页", "xuse", route_result=fake_route(),
                   hub_call=call)
    page = d.render_html(p)
    for word in ("claim", "lease", "heartbeat", "ack", "demo-skill",
                 "task-123"):
        assert word in page

if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(); print("PASS", name)
