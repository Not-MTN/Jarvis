"""
J.A.R.V.I.S. OS - Telegram bot
================================
Control Jarvis from Telegram when you're away from your PC.

Needs a Telegram bot token (from @BotFather). Store it via /api/ai/config
as telegram_bot_token, or set TELEGRAM_BOT_TOKEN env var.

Jarvis can:
  * Send messages to a chat
  * Receive updates (polling)
  * Execute commands and reply

Endpoints: /api/telegram/send, /api/telegram/updates, /api/telegram/status
"""

import os
import json
import urllib.request
import urllib.error
import urllib.parse

from core.tool_registry import tool

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _get_token():
    try:
        from core.server import load_ai_config
        cfg = load_ai_config()
        return cfg.get("telegram_bot_token") or os.environ.get("TELEGRAM_BOT_TOKEN") or ""
    except Exception:
        return os.environ.get("TELEGRAM_BOT_TOKEN") or ""


def _tg_request(method, path, payload=None, params=None):
    token = _get_token()
    if not token:
        return {"ok": False, "error": "telegram_not_configured",
                "message": "Telegram bot not configured. Set telegram_bot_token in AI config."}
    url = "https://api.telegram.org/bot%s/%s" % (token, path)
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = resp.read()
            if not body:
                return {"ok": True}
            return {"ok": True, **json.loads(body.decode("utf-8"))}
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8")
        except Exception:
            body = str(e)
        return {"ok": False, "error": "telegram_error_%d" % e.code, "message": body[:500]}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@tool(name="telegram_send", category="telegram", permission="safe",
      description="Send a message via Telegram bot.",
      parameters={"type": "object", "properties": {
          "chat_id": {"type": "string", "description": "Target chat ID"},
          "text": {"type": "string", "description": "Message text"}},
          "required": ["chat_id", "text"]})
def telegram_send(chat_id, text):
    return _tg_request("POST", "sendMessage", {
        "chat_id": chat_id,
        "text": text,
    })


@tool(name="telegram_updates", category="telegram", permission="safe",
      description="Get recent Telegram updates (incoming messages).",
      parameters={"type": "object", "properties": {
          "offset": {"type": "integer", "description": "Update offset"},
          "limit": {"type": "integer", "description": "Max updates (default 10)"}},
          "required": []})
def telegram_updates(offset=0, limit=10):
    return _tg_request("GET", "getUpdates", params={
        "offset": offset,
        "limit": limit,
    })


@tool(name="telegram_status", category="telegram", permission="safe",
      description="Check Telegram bot configuration status.",
      parameters={"type": "object", "properties": {}})
def telegram_status():
    token = _get_token()
    if not token:
        return {"ok": False, "error": "not_configured",
                "message": "Telegram bot not configured."}
    me = _tg_request("GET", "getMe")
    if me.get("ok"):
        return {"ok": True, "bot": me.get("result", {}),
                "message": "Telegram bot is active, sir."}
    return {"ok": False, "error": "bot_error", "message": "Bot token invalid or bot unreachable."}
