"""Parameterised plan memory: slots + drift detection."""

def test_read_notes_replays_for_todo(tmp_path, monkeypatch):
    from core import plan_memory
    monkeypatch.setattr(plan_memory, "PLAN_FILE", str(tmp_path / "pm.json"))
    plan_memory.reset_cache()
    steps = [{"tool": "read_text_file", "args": {"path": "notes.md"}, "ok": True}]
    plan_memory.remember("read notes.md file from storage", steps)
    hit = plan_memory.recall("read todo.md file from storage")
    assert hit
    # Should have replaced path with todo.md
    assert hit["steps"][0]["args"]["path"] == "todo.md"

def test_mismatched_fingerprint_skipped(tmp_path, monkeypatch):
    from core import plan_memory, tool_registry
    monkeypatch.setattr(plan_memory, "PLAN_FILE", str(tmp_path / "pm2.json"))
    plan_memory.reset_cache()
    steps = [{"tool": "system_info", "args": {}, "ok": True}]
    plan_memory.remember("check system", steps)
    # Simulate tool registry change: pretend system_info permission changed -> fingerprint mismatch
    # We do by manually altering stored fingerprint
    plans = plan_memory._load()
    plans[0]["toolFingerprint"] = "deadbeef1234"
    plan_memory._save(plans)
    hit = plan_memory.recall("check system")
    assert hit == {}

def test_v1_migration(tmp_path, monkeypatch):
    from core import plan_memory
    import json
    monkeypatch.setattr(plan_memory, "PLAN_FILE", str(tmp_path / "v1.json"))
    plan_memory.reset_cache()
    # Write v1 file (version 1, no fingerprint, no pattern)
    v1 = {"version": 1, "plans": [{"id": "abc", "goal": "check disk", "steps": [{"tool": "disk_usage", "args": {}}], "uses": 1, "hits": 0, "createdAt": 123, "updatedAt": 123}]}
    with open(plan_memory.PLAN_FILE, "w", encoding="utf-8") as fh:
        json.dump(v1, fh)
    plan_memory.reset_cache()
    plans = plan_memory.list_plans()
    assert plans[0].get("version") == 2 or plans[0].get("toolFingerprint")
