"""Tier 4: provider circuit breaker, relevance memory, briefing, memory search."""

import time


def test_ai_health_shape(client, auth):
    data = client.get("/api/ai_health", headers=auth).json()
    assert data["ok"] is True
    assert set(data["providers"]) == {"openrouter", "groq", "gemini", "nvidia_nim", "openai", "ollama"}
    for prov in data["providers"].values():
        assert {"calls", "ok", "fail", "successRate", "ready", "cooldownSec"} <= set(prov)


def test_circuit_breaker_cools_failing_provider(server, monkeypatch):
    server.save_ai_config({"ai_prefer_local": False,
                           "ai_provider_order": "openrouter,groq,gemini,nvidia_nim,openai,ollama"})
    monkeypatch.setattr(server, "is_ollama_port_open", lambda: False)
    calls = {"openrouter": 0}

    def fake(prov, *args, **kwargs):
        if prov == "openrouter":
            calls["openrouter"] += 1
            return False, "", ""
        return True, "answer from " + prov, prov.upper()

    monkeypatch.setattr(server, "call_single_provider", fake)
    server.AI_PROVIDER_STATS["openrouter"].update(
        {"calls": 0, "ok": 0, "fail": 0, "cooldownUntil": 0.0, "consecutiveFails": 0})

    for i in range(4):
        text, label = server.query_smart_hybrid_llm(
            "deep architecture question %d about distributed storage" % i, "sys",
            [{"role": "user", "content": "question"}])
        assert text and label

    report = server.ai_provider_report()
    # Two consecutive failures trip the breaker; later calls must skip the provider.
    assert calls["openrouter"] == 2
    assert report["openrouter"]["ready"] is False
    assert report["openrouter"]["cooldownSec"] > 0
    server.AI_PROVIDER_STATS["openrouter"].update({"cooldownUntil": 0.0, "consecutiveFails": 0})


def test_local_first_routing_for_trivial_prompts(server, monkeypatch):
    server.AI_PROVIDER_STATS["ollama"].update({"cooldownUntil": 0.0, "consecutiveFails": 0})
    monkeypatch.setattr(server, "is_ollama_port_open", lambda: True)
    monkeypatch.setattr(server, "call_single_provider",
                        lambda prov, *a, **k: (True, "ok from " + prov, prov.upper()))
    text, label = server.query_smart_hybrid_llm("hello", "sys", [{"role": "user", "content": "hello"}])
    assert label == "OLLAMA"


def test_memory_context_is_ranked(server):
    ctx = server.get_memory_context_string("crypto portfolio risk")
    assert "risk" in ctx.lower() or "crypto" in ctx.lower()
    assert ctx.count("|") < 12


def test_memory_search_endpoint(client, auth):
    data = client.get("/api/memory/search?q=crypto", headers=auth).json()
    assert data["ok"] is True and data["nodes"]
    assert any("crypto" in (n.get("detail", "").lower()) for n in data["nodes"])
    assert client.get("/api/memory/search?q=", headers=auth).json()["nodes"]


def test_briefing_preview_and_settings(client, auth, server):
    data = client.get("/api/briefing", headers=auth).json()
    assert "Good " in data["preview"]
    r = client.post("/api/briefing", json={"time": "07:45", "enabled": True}, headers=auth).json()
    assert r["briefing"]["time"] == "07:45"
    assert server.load_briefing_state()["time"] == "07:45"


def test_briefing_worker_delivers_once(server, monkeypatch):
    delivered = []
    monkeypatch.setattr(server, "speak_async", lambda *a, **k: delivered.append(a and a[0]))
    slept = {"n": 0}

    def fake_sleep(_seconds):
        slept["n"] += 1
        if slept["n"] > 1:          # deliver once, then leave the loop
            raise SystemExit

    monkeypatch.setattr(server.time, "sleep", fake_sleep)
    if server.os.path.exists(server.BRIEFING_FILE):
        server.os.remove(server.BRIEFING_FILE)
    server.BRIEFING_STATE.update({"enabled": True, "time": "00:00", "lastSentDate": ""})
    try:
        server.briefing_worker()
    except SystemExit:
        pass
    assert delivered and "Good " in delivered[0]
    assert server.BRIEFING_STATE["lastSentDate"] == time.strftime("%Y-%m-%d")
    assert server.load_briefing_state()["lastSentDate"] == time.strftime("%Y-%m-%d")
    server.BRIEFING_STATE.update({"enabled": True, "time": "08:00", "lastSentDate": ""})


def _reset_ai_stats(server):
    for prov in server.AI_PROVIDER_NAMES:
        server.AI_PROVIDER_STATS[prov].update(
            {"calls": 0, "ok": 0, "fail": 0, "cooldownUntil": 0.0, "consecutiveFails": 0})


def test_unconfigured_providers_are_not_recorded_as_failures(server, monkeypatch):
    _reset_ai_stats(server)
    monkeypatch.setattr(server, "load_ai_config", lambda: {})
    monkeypatch.setattr(server, "is_ollama_port_open", lambda: False)
    text, label = server.query_smart_hybrid_llm(
        "deep architecture question about distributed storage", "sys",
        [{"role": "user", "content": "question"}])
    assert label == "HYBRID READY"  # honest fallback, not a fake answer
    report = server.ai_provider_report()
    assert all(p["calls"] == 0 for p in report.values()), report


def test_cascade_respects_overall_deadline(server, monkeypatch):
    _reset_ai_stats(server)
    clock = {"t": 1000.0}
    caps = []
    monkeypatch.setattr(server.time, "time", lambda: clock["t"])
    monkeypatch.setattr(server, "load_ai_config", lambda: {
        "ai_prefer_local": False,
        "ai_provider_order": "openrouter,groq,gemini,nvidia_nim,openai,ollama"})
    monkeypatch.setattr(server, "is_ollama_port_open", lambda: False)

    def fake(prov, *args, **kwargs):
        caps.append(kwargs.get("timeout_cap"))
        clock["t"] += 20.0
        return False, "", ""

    monkeypatch.setattr(server, "call_single_provider", fake)
    server.query_smart_hybrid_llm(
        "deep architecture question about distributed storage", "sys",
        [{"role": "user", "content": "question"}], deadline_s=45.0)
    assert len(caps) == 3, caps  # 45s budget, 20s per attempt -> 3 attempts max
    assert caps[0] == 45.0 and caps[1] == 25.0 and caps[2] == 5.0
    _reset_ai_stats(server)


def test_hybrid_llm_signature_drops_dead_force_cloud(server):
    import inspect
    params = inspect.signature(server.query_smart_hybrid_llm).parameters
    assert "deadline_s" in params
    assert "force_cloud" not in params


def test_model_router_ollama_availability_is_probed(server, monkeypatch):
    from core import model_router
    monkeypatch.setattr(model_router, "_ollama_reachable", lambda: False)
    assert model_router._has_key({}, "ollama") is False
    monkeypatch.setattr(model_router, "_ollama_reachable", lambda: True)
    assert model_router._has_key({}, "ollama") is True


def test_brain_router_defers_general_questions(server):
    router = server._get_brain_router()
    assert router is not None
    # Unmatched general questions must NOT be answered by brain's old
    # Ollama-only fallback; they belong to the hybrid cascade.
    assert not router("explain what a black hole is")
    assert not router("tell me something interesting about oceans")


def test_general_question_reaches_hybrid_cascade(server, monkeypatch):
    monkeypatch.setattr(server, "query_smart_hybrid_llm",
                        lambda *a, **k: ("cascade answer", "TEST"))
    reply = server.route_jarvis_command("explain what a black hole is")
    assert reply == "cascade answer"
