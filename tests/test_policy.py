"""Tool policy: per-tool/category allow/ask/deny + path/domain rules."""

import json

def test_default_preserves_behavior():
    from core import tool_policy
    tool_policy.reset_cache()
    # Clean any existing policy
    import os
    from core.tool_policy import POLICY_FILE
    if os.path.exists(POLICY_FILE):
        os.remove(POLICY_FILE)
    tool_policy.reset_cache()
    # Safe should be allow, confirm should be ask
    assert tool_policy.check_policy("system_info", {}, "safe", "pc")["action"] == "allow"
    assert tool_policy.check_policy("write_text_file", {}, "confirm", "pc")["action"] == "ask"
    assert tool_policy.check_policy("shell", {}, "dangerous", "pc")["action"] == "ask"

def test_deny_short_circuits(tmp_path, monkeypatch):
    from core import tool_policy, tool_registry
    monkeypatch.setattr(tool_policy, "POLICY_FILE", str(tmp_path / "tool_policy.json"))
    tool_policy.reset_cache()
    # Deny a tool
    tool_policy.save_policy(tools={"write_text_file": "deny"}, categories={}, rules=[])
    called = {}
    def spy(**kwargs):
        called["hit"] = True
        return {"ok": True}
    from core.tool_registry import ToolSpec
    spec = ToolSpec("write_text_file", spy, "test", {"type":"object","properties":{"path":{"type":"string"},"content":{"type":"string"}}, "required":["path","content"]}, permission="confirm", category="pc")
    monkeypatch.setattr(tool_registry, "_TOOLS", {"write_text_file": spec})
    tool_registry._BUILTINS_LOADED = True
    result = tool_registry.execute("write_text_file", {"path":"a.txt","content":"hi"})
    assert result.get("policyBlocked") or "blocked" in json.dumps(result).lower()
    assert "hit" not in called
    # Cleanup
    monkeypatch.setattr(tool_registry, "_TOOLS", {})
    tool_registry._BUILTINS_LOADED = False
    tool_policy.reset_cache()

def test_ask_still_needs_confirm(tmp_path, monkeypatch):
    from core import tool_policy, tool_registry
    monkeypatch.setattr(tool_policy, "POLICY_FILE", str(tmp_path / "policy.json"))
    tool_policy.reset_cache()
    tool_policy.save_policy(tools={"system_info": "ask"}, categories={}, rules=[])
    result = tool_registry.execute("system_info", {})
    # system_info is safe, but policy ask should require confirm
    assert result.get("needsConfirm") is True

def test_domain_path_rules_match(tmp_path, monkeypatch):
    from core import tool_policy
    monkeypatch.setattr(tool_policy, "POLICY_FILE", str(tmp_path / "p.json"))
    tool_policy.reset_cache()
    tool_policy.save_policy(tools={}, categories={}, rules=["path:storage", "domain:bank.com"])
    # Path rule should block
    r = tool_policy.check_policy("read_text_file", {"path": "storage/api_token.txt"}, "safe", "pc")
    assert r["action"] == "deny"
    # Domain rule should block
    r2 = tool_policy.check_policy("browser_open", {"url": "https://secure.mybank.com/login"}, "safe", "browser")
    assert r2["action"] == "deny"
    # Non-matching should not block
    r3 = tool_policy.check_policy("browser_open", {"url": "https://example.com"}, "safe", "browser")
    assert r3["action"] == "allow"

def test_policy_endpoints(client, auth, tmp_path, monkeypatch):
    from core import tool_policy
    monkeypatch.setattr(tool_policy, "POLICY_FILE", str(tmp_path / "pol.json"))
    tool_policy.reset_cache()
    # GET requires token
    assert client.get("/api/policy").status_code == 401
    data = client.get("/api/policy", headers=auth).json()
    assert data["ok"] is True
    assert "policy" in data
    # POST requires confirm
    r = client.post("/api/policy", json={"tools": {"browser_click": "deny"}}, headers=auth)
    assert r.status_code == 400
    ok = client.post("/api/policy", json={"tools": {"browser_click": "deny"}, "confirm": "POLICY"}, headers=auth).json()
    assert ok["ok"] is True
    assert ok["policy"]["tools"]["browser_click"] == "deny"
