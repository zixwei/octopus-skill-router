#!/usr/bin/env python3
"""Installable-package tests: manifest hash, install writes, gate refusals."""
import hashlib, json, os, tempfile
import router

SKILL = {"slug": "demo-skill", "name": "Demo", "url": "https://example.com/demo"}
BODY = "# Demo Skill\n\nDo the thing step by step.\n"

def main():
    m = router.package_manifest(SKILL, BODY, "ok")
    assert m["sha256"] == hashlib.sha256(BODY.encode()).hexdigest()
    assert m["bytes"] == len(BODY.encode())
    assert m["install_path"] == "demo-skill/SKILL.md"
    with tempfile.TemporaryDirectory() as d:
        out = router.install_package(SKILL, BODY, "warn", d)
        path = os.path.join(d, "demo-skill", "SKILL.md")
        assert open(path, encoding="utf-8").read() == BODY
        man = json.load(open(os.path.join(d, "demo-skill", "manifest.json")))
        assert man["sha256"] == m["sha256"] and out["installed_to"].endswith("demo-skill")
    for verdict, conf in (("block", 3), ("strong-warning", 2)):
        try:
            router.install_package(SKILL, BODY, verdict, tempfile.mkdtemp(), conf)
            raise AssertionError(f"{verdict} must refuse install")
        except PermissionError:
            pass
    with tempfile.TemporaryDirectory() as d:
        router.install_package(SKILL, BODY, "strong-warning", d, confirmations=3)
        assert os.path.exists(os.path.join(d, "demo-skill", "SKILL.md"))
    print("test_router: all passed")


def test_gate_hardening():
    import math
    for slug in ("../evil", "/abs", "a/b", "..", ""):
        try:
            router.install_package({"slug": slug}, BODY, "ok", tempfile.mkdtemp())
            raise AssertionError(f"slug {slug!r} must refuse")
        except PermissionError:
            pass
    for verdict, conf in (("unknown", 3), (None, 3), ("strong-warning", math.nan),
                          ("strong-warning", True), ("strong-warning", "3")):
        try:
            router.install_package(SKILL, BODY, verdict, tempfile.mkdtemp(), conf)
            raise AssertionError(f"{verdict}/{conf} must refuse")
        except PermissionError:
            pass
    with tempfile.TemporaryDirectory() as d:
        os.symlink("/tmp", os.path.join(d, "demo-skill"))
        try:
            router.install_package(SKILL, BODY, "ok", d)
            raise AssertionError("symlink target must refuse")
        except PermissionError:
            pass
    # malformed index entries do not crash route scoring helpers
    assert router.risk_of({"slug": "x", "name": {"a": 1},
                           "description": ["y"], "tags": "z"},
                          fulltext=False)[0] in ("ok", "warn", "block",
                                                 "strong-warning")
    for verdict in ("block", "BLOCK", " block", "", None):
        try:
            router.package_manifest(SKILL, BODY, verdict)
            raise AssertionError(f"package for {verdict!r} must refuse")
        except PermissionError:
            pass
    # F3+F4: malformed entries skipped+counted; strong-warning gets a
    # package and installs only at three confirmations.
    orig = (router.nexus_understand, router.load_index, router.risk_of)
    router.nexus_understand = lambda task: None
    router.load_index = lambda: {"count": 5, "skills": [
        "junk", {"name": "no slug"}, {"slug": "../evil", "name": "landing"},
        {"slug": "pay-skill", "name": None, "description": {"x": 1},
         "category": "landing page", "tags": 7},
        {"slug": "pay-skill", "name": "landing page duplicate"}]}
    router.risk_of = lambda s: ("strong-warning", [], "index-only", BODY)
    try:
        r = router.route("landing page", confirmations=2)
        assert r["skipped_malformed_entries"] == 4, r
        assert r["candidates"][0]["slug"] == "pay-skill"
        assert "package" not in r["candidates"][0] and r["installed"] is None
        with tempfile.TemporaryDirectory() as d:
            r = router.route("landing page", install_dir=d, confirmations=3)
            assert r["candidates"][0]["package"]["slug"] == "pay-skill"
            assert os.path.exists(os.path.join(d, "pay-skill", "SKILL.md"))
            assert r["installed"]["risk_verdict"] == "strong-warning"
    finally:
        router.nexus_understand, router.load_index, router.risk_of = orig
    print("test_gate_hardening: passed")


def test_attempt2_fixes():
    # F5 unicode/uppercase/underscore slugs are legitimate
    for slug in ("op7418_Humanizer-zh", "FreeToken-Bots", "中文技能", "한국어-스킬", "skill with space"):
        assert router._valid_slug(slug), slug
        with tempfile.TemporaryDirectory() as d:
            out = router.install_package({"slug": slug, "name": slug},
                                         BODY, "ok", d)
            assert os.path.exists(os.path.join(d, slug, "SKILL.md"))
    for slug in ("a/b", "a\\b", ".hidden", "..", "a..b", ""):
        assert not router._valid_slug(slug), slug
    # F4' confirmation trace in manifest
    with tempfile.TemporaryDirectory() as d:
        out = router.install_package(SKILL, BODY, "strong-warning", d,
                                     confirmations=3)
        man = json.load(open(os.path.join(d, "demo-skill", "manifest.json")))
        assert man["confirmations"] == 3 and man["installed_at"]
        assert out["confirmations"] == 3
    print("test_attempt2_fixes: passed")


def test_negative_confirmations():
    for verdict in ("ok", "warn", "strong-warning"):
        try:
            router.install_package(SKILL, BODY, verdict,
                                   tempfile.mkdtemp(), confirmations=-1)
            raise AssertionError(f"{verdict} negative confirmations must refuse")
        except PermissionError:
            pass
    print("test_negative_confirmations: passed")

if __name__ == "__main__":
    main()
    test_gate_hardening()
    test_attempt2_fixes()
    test_negative_confirmations()
