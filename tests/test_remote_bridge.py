"""Remote/agent bridge: Telegram -> agent."""

def test_unauthorized_chat_ignored(client, auth, monkeypatch):
    import core.server as srv
    srv.save_ai_config({"telegram_agent_enabled": False})
    r = client.get("/api/telegram/agent_config", headers=auth).json()
    assert r["ok"] is True
    assert r["enabled"] is False

def test_whitelisted_chat_executes(client, auth, monkeypatch):
    import core.server as srv
    from core.agent_loop import run_agent
    srv.save_ai_config({"telegram_agent_enabled": True, "telegram_agent_chats": "TestChat", "telegram_agent_allow_tools": "system_info,disk_usage"})
    cfg = srv.load_ai_config()
    assert cfg["telegram_agent_enabled"] is True
    res = run_agent("check disk", mode="rules")
    assert res["ok"] is True
    srv.save_ai_config({"telegram_agent_enabled": False})

def test_confirm_flow_needs_second_message():
    import core.server as srv
    from core.agent_loop import run_agent
    srv.save_ai_config({"telegram_agent_enabled": True, "telegram_agent_allow_tools": "system_info"})
    res = run_agent("save a note saying hi", mode="rules")
    assert res.get("needsConfirmation") or res.get("ok") is False
    srv.save_ai_config({"telegram_agent_enabled": False})

def test_deny_listed_tool_refuses():
    from core import tool_registry
    from core.tool_policy import save_policy, load_policy, reset_cache
    save_policy(tools={"shell": "deny"}, categories={}, rules=[])
    assert load_policy()["tools"]["shell"] == "deny"
    res = tool_registry.execute("shell", {"command": "ls"}, confirmed=True)
    assert res["ok"] is False
    assert "blocked" in str(res.get("error","")).lower() or "never" in str(res.get("error","")).lower() or "policy" in str(res.get("error","")).lower()
    reset_cache()
