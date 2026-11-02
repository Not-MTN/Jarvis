"""Task-aware model routing."""

def test_routing_table_respects_config(tmp_path, monkeypatch):
    from core import model_router
    import json, os
    cfg_path = tmp_path / "ai_config.json"
    cfg_path.write_text(json.dumps({"router_tool_model": "openai", "router_reason_model": "gemini", "openai_api_key": "sk-test", "gemini_api_key": "test"}))
    monkeypatch.setattr(model_router, "CONFIG_FILE", str(cfg_path))
    table = model_router.get_routing_table()
    assert table["tool_json"][0] == "openai"
    assert table["reasoning"][0] == "gemini"

def test_unknown_task_falls_back():
    from core import model_router
    prov = model_router.route("unknown_task_xyz")
    assert prov in ("openrouter", "groq", "gemini", "openai", "ollama")

def test_no_key_next_provider(tmp_path, monkeypatch):
    from core import model_router
    import json
    cfg_path = tmp_path / "cfg2.json"
    cfg_path.write_text(json.dumps({"openrouter_api_key": "", "groq_api_key": "test123"}))
    monkeypatch.setattr(model_router, "CONFIG_FILE", str(cfg_path))
    table = model_router.get_routing_table()
    # Should still have groq available for reasoning
    assert "groq" in table["reasoning"] or "groq" in table["tool_json"]

def test_router_endpoints(client, auth):
    r = client.get("/api/router", headers=auth)
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert "routing" in r.json()
    # POST
    r2 = client.post("/api/router", json={"router_tool_model": "groq"}, headers=auth)
    assert r2.status_code == 200
