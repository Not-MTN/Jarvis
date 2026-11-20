"""Agent pack: tool registry, permission gates, offline planning and /api/agent/*."""

import json
import os


# ---------------------------------------------------------------- registry


def test_registry_exposes_pc_and_web_tools():
    from core import agent_loop  # noqa: F401  (import registers every tool)
    tools = agent_loop.list_tools()
    names = {t["name"] for t in tools}
    assert len(names) >= 20
    assert {"system_info", "read_text_file", "web_search", "fetch_url"} <= names
    assert all({"name", "category", "permission"} <= set(t) for t in tools)
    summary = agent_loop.tool_registry.summary()
    assert summary["total"] == len(names)
    assert "write_text_file" in summary["confirmRequired"]
    assert "shell" in summary["dangerous"]


def test_execute_requires_confirmation_for_write(tmp_path):
    from core.tool_registry import execute
    target = str(tmp_path / "note.txt")
    pending = execute("write_text_file", {"path": target, "content": "hi"})
    assert pending.get("needsConfirm") is True
    assert not os.path.exists(target)
    done = execute("write_text_file", {"path": target, "content": "hi"}, confirmed=True)
    assert done.get("ok") is True
    assert open(target, encoding="utf-8").read() == "hi"


def test_secret_files_are_never_read():
    from core.tool_registry import execute
    result = execute("read_text_file", {"path": "storage/api_token.txt"})
    # Either inner result is ok False, or outer ok False with secret/policy block
    txt = json.dumps(result).lower()
    assert "secret" in txt or "blocked" in txt or "policy" in txt or "never" in txt
    # Check inner or outer indicates failure
    if "result" in result:
        inner = result["result"]
        if isinstance(inner, dict):
            assert inner.get("ok") is False or result.get("ok") is False
        else:
            assert result.get("ok") is False
    else:
        assert result.get("ok") is False


def test_secret_refusal_does_not_depend_on_the_file_existing():
    """A fresh install has no storage files; refusal must come first."""
    from core.tool_registry import execute
    for path in ("storage/api_token.txt", "storage/id_rsa", "C:/Jarvis/storage/.env"):
        result = execute("read_text_file", {"path": path})
        txt = json.dumps(result).lower()
        assert "secret" in txt or "blocked" in txt or "policy" in txt, path
        assert "not found" not in txt, path
        if "result" in result and isinstance(result["result"], dict):
            assert result["result"].get("ok") is False or result.get("ok") is False
        else:
            assert result.get("ok") is False


def test_shell_blocklist_refuses_destructive_patterns():
    from core.tool_registry import execute
    for command in ("format c:", "rm -rf /", "shutdown -h now"):
        result = execute("shell", {"command": command}, confirmed=True)
        assert result["ok"] is False or result["result"].get("ok") is False, command
        assert "blocked" in json.dumps(result).lower(), command


def test_unknown_tool_and_bad_args_are_reported_not_raised():
    from core.tool_registry import execute
    assert execute("does_not_exist", {}).get("ok") is False
    result = execute("read_text_file", {"nope": 1})
    assert result.get("ok") is False or result["result"].get("ok") is False


# ---------------------------------------------------------------- agent loop


def test_offline_plan_answers_system_status_without_any_llm():
    from core.agent_loop import run_agent
    result = run_agent("check the system status", mode="rules")
    assert result["ok"] is True
    assert result["backend"] == "rules"
    assert [step["tool"] for step in result["steps"]] == ["system_info"]
    assert "memory" in result["answer"].lower()


def test_offline_plan_writes_a_note_only_after_approval():
    from core.agent_loop import run_agent
    pending = run_agent("save a note saying buy milk", mode="rules")
    assert pending["ok"] is False
    assert pending["needsConfirmation"][0]["tool"] == "write_text_file"
    args = pending["needsConfirmation"][0]["args"]
    assert args["content"] == "buy milk"
    assert args["path"].startswith(os.path.join("creations", "notes"))


def test_offline_plan_does_not_invent_web_searches():
    from core.agent_loop import offline_plan, run_agent
    assert offline_plan("write a poem about the sea") == []
    result = run_agent("write a poem about the sea", mode="rules")
    assert result["ok"] is False
    assert result["steps"] == []
    assert "offline" in result["answer"].lower()


def test_offline_plan_reports_tool_failures_honestly(monkeypatch):
    from core import agent_loop
    monkeypatch.setattr(agent_loop, "execute",
                        lambda *a, **k: {"ok": True, "tool": "web_search",
                                         "result": {"ok": False, "error": "no results"}})
    result = agent_loop.run_agent("search the web for anything", mode="rules")
    assert result["ok"] is False
    assert "failed" in result["answer"].lower()


def _write_llm(path):
    def call(messages):
        return json.dumps({"thought": "write it", "tool": "write_text_file",
                           "args": {"path": path, "content": "hello sir"}})
    return call


def test_agent_stops_for_approval_before_writing(tmp_path):
    from core.agent_loop import run_agent
    target = str(tmp_path / "agent.txt")
    result = run_agent("write a file", llm=_write_llm(target), mode="cloud")
    assert result["ok"] is False
    assert [p["tool"] for p in result["needsConfirmation"]] == ["write_text_file"]
    assert not os.path.exists(target)


def test_agent_executes_once_approved(tmp_path):
    from core.agent_loop import run_agent
    target = str(tmp_path / "agent.txt")
    result = run_agent("write a file", llm=_write_llm(target), mode="cloud",
                       confirmed=["write_text_file"])
    assert result["ok"] is True
    assert open(target, encoding="utf-8").read() == "hello sir"
    assert result["steps"][0]["ok"] is True


def test_extract_json_handles_fences_and_prose():
    from core.agent_loop import _extract_json
    assert _extract_json('```json\n{"final": "x"}\n```') == {"final": "x"}
    assert _extract_json('Sure. {"tool": "system_info", "args": {}} done')["tool"] == "system_info"
    assert _extract_json("no json here") is None


def test_capabilities_modes(monkeypatch):
    from core import agent_loop
    monkeypatch.setattr(agent_loop, "has_internet", lambda: True)
    monkeypatch.setattr(agent_loop, "_ollama_llm", lambda: None)
    assert agent_loop.capabilities(cloud_ready=True)["mode"] == "full"
    assert agent_loop.capabilities(cloud_ready=False)["mode"] == "tools-only"
    monkeypatch.setattr(agent_loop, "has_internet", lambda: False)
    assert agent_loop.capabilities(cloud_ready=False)["mode"] == "degraded"


def test_agent_audit_callback_receives_every_tool(monkeypatch):
    from core.agent_loop import run_agent
    seen = []
    run_agent("check the system status", mode="rules",
              ctx={"audit": lambda action, target, result, detail=None: seen.append(action)})
    assert "tool.system_info" in seen


# ---------------------------------------------------------------- endpoints


def test_agent_tools_endpoint(client, auth):
    data = client.get("/api/agent/tools", headers=auth).json()
    assert data["ok"] is True
    assert data["summary"]["total"] == len(data["tools"])
    assert {t["name"] for t in data["tools"]} >= {"system_info", "web_search"}
    assert client.get("/api/agent/tools").status_code == 401


def test_agent_capabilities_endpoint(client, auth):
    data = client.get("/api/agent/capabilities", headers=auth).json()
    assert data["mode"] in {"full", "offline-llm", "tools-only", "degraded"}


def test_agent_run_endpoint_uses_rules_without_keys(client, auth):
    data = client.post("/api/agent/run", json={"goal": "how much disk space is left"},
                       headers=auth).json()
    assert data["ok"] is True
    assert data["steps"][0]["tool"] == "disk_usage"
    assert data["sessionId"] == "main"


def test_agent_run_rejects_empty_goal(client, auth):
    assert client.post("/api/agent/run", json={"goal": "  "}, headers=auth).status_code == 400


def test_chat_prefix_routes_to_agent(client, auth):
    data = client.post("/api/chat_sync", json={"command": "agent: check the system status"},
                       headers=auth).json()
    assert data["agent"] is True
    assert data["steps"][0]["tool"] == "system_info"


def test_chat_prefix_ignores_plain_commands():
    from core.server import agent_goal_from_command
    assert agent_goal_from_command("agent: tidy downloads") == "tidy downloads"
    assert agent_goal_from_command("Use the agent to index my notes") == "index my notes"
    assert agent_goal_from_command("check my emails") == ""


def test_model_cannot_claim_an_action_without_tools():
    from core.agent_loop import run_agent

    for response in ('Done. I opened the app.', '{"final": "I opened the app."}'):
        result = run_agent('open example app', llm=lambda _: response, use_memory=False)
        assert result['ok'] is False
        assert result['steps'] == []
        assert "didn't run any tools" in result['answer']


def test_model_cannot_overwrite_a_tool_failure():
    from core.agent_loop import run_agent

    replies = iter(['{"tool": "nonexistent_tool", "args": {}}', '{"final": "Everything worked."}'])
    result = run_agent('check the PC', llm=lambda _: next(replies), use_memory=False)
    assert result['ok'] is False
    assert result['steps'][0]['ok'] is False
    assert 'Everything worked' not in result['answer']
