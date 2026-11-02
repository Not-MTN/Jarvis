"""Tier 0/4: config persistence with typed values and secret handling."""


def test_secret_roundtrip(server):
    server.save_ai_config({"groq_api_key": "gsk_unit_test", "voice_speed_pct": "12"})
    cfg = server.load_ai_config()
    assert cfg["groq_api_key"] == "gsk_unit_test"
    assert cfg["voice_speed_pct"] == "12"
    server.save_ai_config({"groq_api_key": ""})


def test_clean_api_key_strips_prefixes(server):
    assert server.clean_api_key("  Bearer abc123  ") == "abc123"
    assert server.clean_api_key('"quoted"') == "quoted"


def test_typed_values_survive_save(server):
    server.save_ai_config({"ai_prefer_local": True, "ai_provider_order": ["groq", "ollama"]})
    cfg = server.load_ai_config()
    assert cfg["ai_prefer_local"] is True
    assert cfg["ai_provider_order"] == ["groq", "ollama"]
    server.save_ai_config({"ai_prefer_local": False,
                           "ai_provider_order": "openrouter,groq,gemini,nvidia_nim,openai,ollama"})


def test_secret_keys_are_detected(server):
    assert server._is_secret_key("groq_api_key")
    assert server._is_secret_key("github_token")
    assert server._is_secret_key("telegram_api_hash")
    assert not server._is_secret_key("voice_speed_pct")


def test_api_token_file_exists_with_expected_shape(server):
    assert len(server.API_TOKEN) >= 32
    assert all(c in "0123456789abcdef" for c in server.API_TOKEN)


def test_ai_route_persists_preference(client, auth, server):
    client.post("/api/ai_route", json={"preferLocal": True, "order": ["groq", "ollama"]}, headers=auth)
    cfg = server.load_ai_config()
    assert cfg["ai_prefer_local"] is True
    assert cfg["ai_provider_order"] == ["groq", "ollama"]
    client.post("/api/ai_route", json={
        "preferLocal": False, "resetCooldowns": True,
        "order": "openrouter,groq,gemini,nvidia_nim,openai,ollama"}, headers=auth)
    cfg = server.load_ai_config()
    assert cfg["ai_provider_order"] == ["openrouter", "groq", "gemini", "nvidia_nim", "openai", "ollama"]
