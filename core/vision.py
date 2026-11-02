"""
J.A.R.V.I.S. OS - vision
========================
Jarvis can *look*: capture the screen (or any image) and ask a vision model what it sees.

Why this matters: half of "why is this broken?" lives in pixels, not logs. The
screen tools already extract tracebacks; this module answers the human question --
"what does the error say?", "what is this dialog?", "is the build green?".

Design rules
------------
* **Provider cascade, no lock-in.** OpenAI, Gemini, OpenRouter, NVIDIA NIM and xAI
  are all tried in order; the first key that is configured wins. Any failure falls
  through to the next provider.
* **Nothing leaves the machine without a key.** No key means a clear `no_vision`
  error and a hint, never a silent upload.
* **Images are read from disk or captured fresh**, re-encoded as PNG/JPEG base64 on
  the fly and never persisted to any other location.
"""

import base64
import json
import os
import time

from core.tool_registry import tool

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SHOT_DIR = os.path.join(ROOT_DIR, "creations", "screenshots")
CONFIG_FILE = os.path.join(ROOT_DIR, "storage", "ai_config.json")

MAX_IMAGE_BYTES = 6 * 1024 * 1024

PROVIDERS = (
    {
        "id": "openai",
        "key": "openai_api_key",
        "model": "gpt-4o-mini",
        "url": "https://api.openai.com/v1/chat/completions",
        "style": "openai",
    },
    {
        "id": "gemini",
        "key": "gemini_api_key",
        "model": "gemini-2.0-flash",
        "url": "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent",
        "style": "gemini",
    },
    {
        "id": "openrouter",
        "key": "openrouter_api_key",
        "model": "openai/gpt-4o-mini",
        "url": "https://openrouter.ai/api/v1/chat/completions",
        "style": "openai",
    },
    {
        "id": "nvidia_nim",
        "key": "nvidia_nim_key",
        "model": "meta/llama-3.2-90b-vision-instruct",
        "url": "https://integrate.api.nvidia.com/v1/chat/completions",
        "style": "openai",
    },
    {
        "id": "xai",
        "key": "xai_api_key",
        "model": "grok-2-vision-1212",
        "url": "https://api.x.ai/v1/chat/completions",
        "style": "openai",
    },
)

_CONFIG_LOADER = None


def set_config_loader(loader):
    """The server injects `load_ai_config` so secrets are decrypted properly."""
    global _CONFIG_LOADER
    _CONFIG_LOADER = loader


def get_config() -> dict:
    if callable(_CONFIG_LOADER):
        try:
            return _CONFIG_LOADER() or {}
        except Exception:
            pass
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as fh:
            return json.load(fh) or {}
    except Exception:
        return {}


def _key(value) -> str:
    k = str(value or "").strip().strip('"').strip("'")
    return k[7:].strip() if k.lower().startswith("bearer ") else k


def available() -> list:
    """Provider ids that currently have a key configured."""
    cfg = get_config()
    return [p["id"] for p in PROVIDERS if _key(cfg.get(p["key"]))]


def status() -> dict:
    ready = available()
    return {
        "ready": bool(ready),
        "providers": ready,
        "models": {p["id"]: p["model"] for p in PROVIDERS if p["id"] in ready},
        "hint": "" if ready else "Add an OpenAI, Gemini, OpenRouter, NVIDIA NIM or xAI key.",
        "screenshotDir": SHOT_DIR,
    }


# ------------------------------------------------------------------- capture


def capture_screen(path=None, monitor=0) -> dict:
    """Grab the desktop into `creations/screenshots` and return the path."""
    os.makedirs(SHOT_DIR, exist_ok=True)
    target = path or os.path.join(SHOT_DIR, "screen-%s.png" % time.strftime("%Y%m%d-%H%M%S"))
    try:
        from tools.screen_tools import capture_screen as _capture
        result = _capture(target)
        if isinstance(result, dict):
            result.setdefault("path", target)
            return result
        if isinstance(result, str) and result:
            return {"ok": True, "path": result}
    except Exception:
        pass
    try:
        from PIL import ImageGrab
        image = ImageGrab.grab(all_screens=(monitor is None))
        image.save(target)
        return {"ok": True, "path": target, "bytes": os.path.getsize(target)}
    except Exception:
        pass
    try:
        import mss
        with mss.mss() as sct:
            shot = sct.grab(sct.monitors[monitor or 1])
            with open(target, "wb") as fh:
                fh.write(mss.tools.to_png(shot.rgb, shot.size))
        return {"ok": True, "path": target, "bytes": os.path.getsize(target)}
    except Exception as e:
        return {"ok": False, "error": "screen capture unavailable: %s" % e,
                "hint": "pip install mss pillow"}


def encode_image(path: str) -> dict:
    """Read an image as (base64, mime, bytes)."""
    try:
        size = os.path.getsize(path)
    except Exception as e:
        return {"ok": False, "error": "cannot read image: %s" % e}
    if size > MAX_IMAGE_BYTES:
        return {"ok": False, "error": "image too large (%.1f MB, max %d MB)" %
                (size / 1e6, MAX_IMAGE_BYTES // (1024 * 1024))}
    ext = os.path.splitext(path)[1].lower()
    mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
            ".gif": "image/gif"}.get(ext, "image/png")
    try:
        with open(path, "rb") as fh:
            return {"ok": True, "b64": base64.b64encode(fh.read()).decode("ascii"),
                    "mime": mime, "bytes": size}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# ------------------------------------------------------------------ providers


def _post_json(url, body, headers=None, timeout=45):
    try:
        import requests
        resp = requests.post(url, json=body, headers=headers or {}, timeout=timeout)
        return resp.status_code, resp.text
    except Exception:
        import urllib.request
        req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json", **(headers or {})},
                                     method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return getattr(resp, "status", 200), resp.read().decode("utf-8", "replace")
        except Exception as e:
            return 0, str(e)


def _extract_text(style: str, payload: dict) -> str:
    try:
        if style == "gemini":
            parts = payload["candidates"][0]["content"]["parts"]
            return "\n".join(p.get("text", "") for p in parts).strip()
        return (payload["choices"][0]["message"]["content"] or "").strip()
    except Exception:
        return ""


def ask(question: str, image_b64: str, mime: str = "image/png") -> dict:
    """Send one image + question through the provider cascade."""
    keys = available()
    if not keys:
        return {"ok": False, "error": "no_vision", "hint": status()["hint"]}
    question = str(question or "").strip() or "Describe this image and point out anything wrong."
    started = time.time()
    errors = []
    for provider in PROVIDERS:
        if provider["id"] not in keys:
            continue
        cfg = get_config()
        key = _key(cfg.get(provider["key"]))
        if provider["style"] == "gemini":
            url = provider["url"] % provider["model"] + "?key=" + key
            body = {"contents": [{"role": "user", "parts": [
                {"text": question},
                {"inline_data": {"mime_type": mime, "data": image_b64}}]}],
                "generationConfig": {"temperature": 0.2, "maxOutputTokens": 900}}
            headers = {"Content-Type": "application/json"}
        else:
            url = provider["url"]
            body = {"model": provider["model"], "max_tokens": 900, "temperature": 0.2,
                    "messages": [{"role": "user", "content": [
                        {"type": "text", "text": question},
                        {"type": "image_url",
                         "image_url": {"url": "data:%s;base64,%s" % (mime, image_b64)}}]}]}
            headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
        code, text = _post_json(url, body, headers)
        if code == 200:
            try:
                parsed = json.loads(text)
            except Exception:
                errors.append("%s: unreadable response" % provider["id"])
                continue
            answer = _extract_text(provider["style"], parsed)
            if answer:
                return {"ok": True, "answer": answer[:6000], "provider": provider["id"],
                        "model": provider["model"], "ms": int((time.time() - started) * 1000)}
            errors.append("%s: empty answer" % provider["id"])
        else:
            errors.append("%s: HTTP %s" % (provider["id"], code))
    return {"ok": False, "error": "vision_failed", "details": errors[:5],
            "ms": int((time.time() - started) * 1000)}


def describe(question: str, image_path: str = "", image_b64: str = "", mime="image/png") -> dict:
    """High-level helper: capture if needed, then ask."""
    captured = ""
    if not image_b64:
        if not image_path:
            shot = capture_screen()
            if not shot.get("ok"):
                return shot
            image_path = shot["path"]
            captured = image_path
        encoded = encode_image(image_path)
        if not encoded.get("ok"):
            return encoded
        image_b64, mime = encoded["b64"], encoded["mime"]
    result = ask(question, image_b64, mime)
    if captured:
        result["screenshot"] = captured
    return result


# --------------------------------------------------------------------- tools


@tool(name="vision_status", category="vision", permission="safe",
      description="Report which vision providers are configured.",
      parameters={"type": "object", "properties": {}})
def vision_status():
    return status()


@tool(name="look_at_screen", category="vision", permission="safe", timeout=90,
      description="Take a screenshot and answer a question about what is on screen.",
      parameters={"type": "object", "properties": {
          "question": {"type": "string", "description": "what to look for"},
          "monitor": {"type": "integer", "description": "1 = first monitor"}},
          "required": ["question"]})
def look_at_screen(question, monitor=1):
    shot = capture_screen(monitor=monitor or 1)
    if not shot.get("ok"):
        return shot
    encoded = encode_image(shot["path"])
    if not encoded.get("ok"):
        return encoded
    result = ask(question, encoded["b64"], encoded["mime"])
    result["path"] = shot["path"]
    return result


@tool(name="read_image", category="vision", permission="safe", timeout=90,
      description="Answer a question about an image file on this PC.",
      parameters={"type": "object", "properties": {
          "path": {"type": "string"}, "question": {"type": "string"}},
          "required": ["path"]})
def read_image(path, question="Describe this image in detail."):
    full = path if os.path.isabs(str(path)) else os.path.join(ROOT_DIR, str(path))
    if not os.path.exists(full):
        return {"ok": False, "error": "image not found", "path": full}
    return describe(question, image_path=full)
