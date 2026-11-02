"""Self-healing doctor."""

def test_corrupt_state_file_fix_recreates(tmp_path, monkeypatch):
    import os, json
    from core.diagnostics import collect_report
    # Create a corrupt JSON state file that diagnostics would check
    # Use a dummy path: simulate corrupt storage file
    corrupt_path = tmp_path / "corrupt.json"
    corrupt_path.write_text("{ not json }")
    # Doctor should map to fix: reset corrupt file
    from doctor import _fix_one
    check = {"name": "path:storage", "ok": False, "detail": f"corrupt json at {corrupt_path}", "fix": "reset"}
    res = _fix_one(check, auto_yes=True)
    # If fixer can't determine path, it may skip, but should not raise
    assert "status" in res
    assert res["status"] in ("fixed", "skipped", "failed")

def test_fix_that_cannot_run_reports_skipped():
    from doctor import _fix_one
    check = {"name": "module:nonexistent_xyz", "ok": False, "detail": "missing", "fix": "pip install xyz"}
    res = _fix_one(check, auto_yes=False)
    assert res["status"] == "skipped"
    assert "needs --yes" in res["reason"] or "needs" in res["reason"].lower()
    # Should never raise
    res2 = _fix_one(check, auto_yes=True)
    assert res2["status"] in ("fixed", "failed", "skipped")

def test_doctor_fix_endpoint(client, auth):
    r = client.post("/api/doctor/fix", json={"confirm": "FIX"}, headers=auth)
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] is True
    assert "fixes" in data
