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

if __name__ == "__main__":
    main()
