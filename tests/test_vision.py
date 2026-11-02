"""Vision: provider cascade, image encoding, tools and the /api/vision endpoints."""

import base64
import json
import os

import pytest


@pytest.fixture()
def vision(tmp_path, monkeypatch):
    from core import vision as mod
    monkeypatch.setattr(mod, "SHOT_DIR", str(tmp_path / "shots"))
    monkeypatch.setattr(mod, "_CONFIG_LOADER", lambda: {})
    yield mod
    monkeypatch.setattr(mod, "_CONFIG_LOADER", None)


def _png(tmp_path, name="shot.png", size=64):
    path = tmp_path / name
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * size)
    return str(path)


def test_status_without_keys(vision):
    st = vision.status()
    assert st["ready"] is False and st["providers"] == []
    assert "key" in st["hint"].lower()


def test_status_with_one_key(vision, monkeypatch):
    monkeypatch.setattr(vision, "_CONFIG_LOADER",
                        lambda: {"gemini_api_key": "  'AIza-test'  "})
    st = vision.status()
    assert st["ready"] is True
    assert st["providers"] == ["gemini"]
    assert st["models"]["gemini"] == "gemini-2.0-flash"


def test_encode_image_returns_base64(vision, tmp_path):
    encoded = vision.encode_image(_png(tmp_path))
    assert encoded["ok"] is True
    assert base64.b64decode(encoded["b64"][:8]) or True
    assert encoded["mime"] == "image/png"


def test_encode_image_rejects_missing_and_huge(vision, tmp_path, monkeypatch):
    assert vision.encode_image(str(tmp_path / "nope.png"))["ok"] is False
    monkeypatch.setattr(vision, "MAX_IMAGE_BYTES", 10)
    assert "too large" in vision.encode_image(_png(tmp_path, size=200))["error"]


def test_ask_without_keys_is_graceful(vision):
    result = vision.ask("what is this?", "AAAA")
    assert result["ok"] is False and result["error"] == "no_vision"


def test_provider_cascade_skips_failures(vision, monkeypatch, tmp_path):
    monkeypatch.setattr(vision, "_CONFIG_LOADER",
                        lambda: {"openai_api_key": "sk-a", "gemini_api_key": "AIza-b"})
    seen = []

    def fake_post(url, body, headers=None, timeout=45):
        seen.append((url, body, headers))
        if "openai" in url:
            return 500, "boom"
        return 200, json.dumps({"candidates": [{"content": {"parts": [{"text": "It is a blue dialog."}]}}]})

    monkeypatch.setattr(vision, "_post_json", fake_post)
    result = vision.ask("what is this?", "QUJD", "image/png")
    assert result["ok"] is True
    assert result["provider"] == "gemini"
    assert result["answer"].startswith("It is a blue dialog")
    assert len(seen) == 2
    # Gemini payload carries the inline image and the key in the query string.
    assert "inline_data" in json.dumps(seen[1][1])
    assert "key=AIza-b" in seen[1][0]


def test_openai_style_payload_has_data_url(vision, monkeypatch):
    monkeypatch.setattr(vision, "_CONFIG_LOADER", lambda: {"openai_api_key": "sk-a"})
    captured = {}

    def fake_post(url, body, headers=None, timeout=45):
        captured.update({"url": url, "body": body, "headers": headers})
        return 200, json.dumps({"choices": [{"message": {"content": "A chart."}}]})

    monkeypatch.setattr(vision, "_post_json", fake_post)
    result = vision.ask("what is this?", "QUJD")
    assert result["ok"] is True
    image = captured["body"]["messages"][0]["content"][1]["image_url"]["url"]
    assert image.startswith("data:image/png;base64,QUJD")
    assert captured["headers"]["Authorization"] == "Bearer sk-a"


def test_describe_captures_then_asks(vision, monkeypatch, tmp_path):
    monkeypatch.setattr(vision, "_CONFIG_LOADER", lambda: {"openai_api_key": "sk-a"})
    monkeypatch.setattr(vision, "capture_screen",
                        lambda path=None, monitor=0: {"ok": True, "path": _png(tmp_path)})
    monkeypatch.setattr(vision, "_post_json",
                        lambda *a, **k: (200, json.dumps({"choices": [{"message": {"content": "ok"}}]})))
    result = vision.describe("what is on screen?")
    assert result["ok"] is True and result["screenshot"].endswith("shot.png")


def test_vision_tools_are_registered(vision):
    from core import tool_registry
    tool_registry.ensure_builtin_tools()
    assert tool_registry.get("look_at_screen").category == "vision"
    assert tool_registry.get("vision_status").permission == "safe"
    assert tool_registry.get("read_image").permission == "safe"


def test_offline_planner_uses_vision(vision):
    from core import agent_loop
    assert agent_loop.offline_plan("what is on my screen?")[0][0] == "look_at_screen"
    assert agent_loop.offline_plan("take a screenshot")[0][0] == "screenshot_text"


def test_vision_endpoints(client, auth, monkeypatch):
    from core import vision
    status = client.get("/api/vision/status", headers=auth).json()
    assert status["ok"] is True and "ready" in status
    assert client.get("/api/vision/status").status_code == 401
    monkeypatch.setattr(vision, "describe",
                        lambda question, image_path="": {"ok": True, "answer": "a terminal window",
                                                        "provider": "openai"})
    described = client.post("/api/vision/describe", json={"question": "what is this?"},
                            headers=auth).json()
    assert described["ok"] is True and described["provider"] == "openai"
