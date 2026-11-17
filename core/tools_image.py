"""
J.A.R.V.I.S. OS - Image generation
====================================
Generate images via DALL-E 3 (OpenAI/OpenRouter) or Stable Diffusion.

Jarvis can:
  * Generate an image from a text prompt ("a cyberpunk city at night")
  * Save the image to creations/images/
  * Return the image path for display in the HUD

Uses the configured OpenAI/OpenRouter API key. Falls back to a polite
error if no key is configured.
"""

import os
import json
import base64
import urllib.request
import urllib.error
import time

from core.tool_registry import tool

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
IMAGES_DIR = os.path.join(ROOT_DIR, "creations", "images")


def _ensure_dirs():
    os.makedirs(IMAGES_DIR, exist_ok=True)


def _get_api_key() -> str | None:
    try:
        from core.server import load_ai_config
        cfg = load_ai_config()
        return cfg.get("openai_api_key") or cfg.get("openrouter_api_key") or ""
    except Exception:
        return ""


@tool(name="image_generate", category="image", permission="confirm",
      confirm_hint="generate an image",
      description="Generate an image from a text prompt.",
      parameters={"type": "object", "properties": {
          "prompt": {"type": "string", "description": "Image generation prompt"},
          "size": {"type": "string", "description": "Size: 1024x1024, 1792x1024, or 1024x1792 (default 1024x1024)"},
          "model": {"type": "string", "description": "Model: dall-e-3 (default)"}},
          "required": ["prompt"]})
def image_generate(prompt, size="1024x1024", model="dall-e-3"):
    _ensure_dirs()
    api_key = _get_api_key()
    if not api_key:
        return {"ok": False, "error": "no_api_key",
                "message": "No OpenAI/OpenRouter API key configured. Add one via /api/ai/config."}
    try:
        from core.server import load_ai_config
        cfg = load_ai_config()
        base = "https://openrouter.ai/api/v1" if cfg.get("openrouter_api_key") else "https://api.openai.com/v1"
        key = cfg.get("openrouter_api_key") or cfg.get("openai_api_key") or ""
    except Exception:
        base = "https://api.openai.com/v1"
        key = api_key
    payload = {
        "model": model,
        "prompt": prompt,
        "n": 1,
        "size": size,
        "response_format": "b64_json",
    }
    data = json.dumps(payload).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }
    req = urllib.request.Request(base + "/images/generations", data=data,
                                 headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            result = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8")
        except Exception:
            body = str(e)
        return {"ok": False, "error": f"image_error_{e.code}", "message": body[:500]}
    except Exception as e:
        return {"ok": False, "error": str(e)}
    data_items = result.get("data", [])
    if not data_items:
        return {"ok": False, "error": "no_image", "message": "No image was generated."}
    b64 = data_items[0].get("b64_json")
    if not b64:
        url = data_items[0].get("url")
        if url:
            return {"ok": True, "image_url": url, "prompt": prompt,
                    "message": "Image generated, sir."}
        return {"ok": False, "error": "no_image_data", "message": "No image data returned."}
    img_bytes = base64.b64decode(b64)
    file_name = "jarvis-%d.png" % int(time.time() * 1000)
    file_path = os.path.join(IMAGES_DIR, file_name)
    with open(file_path, "wb") as f:
        f.write(img_bytes)
    return {"ok": True, "image_path": file_path, "image_url": "file://" + file_path,
            "prompt": prompt, "size": size, "message": "Image generated, sir."}
