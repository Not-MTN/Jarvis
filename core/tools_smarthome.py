"""
J.A.R.V.I.S. OS - Smart home integration
=========================================
Control Philips Hue, Home Assistant, and other smart home devices.

Jarvis can:
  * Turn lights on/off, set brightness and color
  * Check device status
  * Control scenes ("movie night", "reading time")

Supports Philips Hue (local bridge API) and Home Assistant (REST API).
Configure bridge IP / API key via /api/ai/config or environment variables.
"""

import os
import json
import urllib.request
import urllib.error

from core.tool_registry import tool

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _get_config():
    try:
        from core.server import load_ai_config
        return load_ai_config()
    except Exception:
        return {}


def _hue_request(method, path, payload=None, bridge_ip=None, username=None):
    cfg = _get_config()
    bridge_ip = bridge_ip or cfg.get("hue_bridge_ip") or ""
    username = username or cfg.get("hue_username") or ""
    if not bridge_ip or not username:
        return {"ok": False, "error": "hue_not_configured",
                "message": "Philips Hue not configured. Set hue_bridge_ip and hue_username in AI config."}
    url = "http://%s/api/%s%s" % (bridge_ip, username, path)
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read()
            if not body:
                return {"ok": True}
            return {"ok": True, **json.loads(body.decode("utf-8"))}
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8")
        except Exception:
            body = str(e)
        return {"ok": False, "error": "hue_error_%d" % e.code, "message": body[:500]}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def _ha_request(method, path, payload=None, ha_url=None, ha_token=None):
    cfg = _get_config()
    ha_url = ha_url or cfg.get("home_assistant_url") or ""
    ha_token = ha_token or cfg.get("home_assistant_token") or ""
    if not ha_url or not ha_token:
        return {"ok": False, "error": "ha_not_configured",
                "message": "Home Assistant not configured. Set home_assistant_url and home_assistant_token in AI config."}
    url = ha_url.rstrip("/") + "/api" + path
    data = None
    headers = {"Authorization": "Bearer %s" % ha_token}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read()
            if not body:
                return {"ok": True}
            return {"ok": True, **json.loads(body.decode("utf-8"))}
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8")
        except Exception:
            body = str(e)
        return {"ok": False, "error": "ha_error_%d" % e.code, "message": body[:500]}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@tool(name="hue_lights", category="smarthome", permission="safe",
      description="List Philips Hue lights and their state.",
      parameters={"type": "object", "properties": {}})
def hue_lights():
    return _hue_request("GET", "/lights")


@tool(name="hue_light_state", category="smarthome", permission="confirm",
      confirm_hint="change a Hue light",
      description="Set a Hue light's on/off, brightness, or color.",
      parameters={"type": "object", "properties": {
          "light_id": {"type": "string", "description": "Hue light ID or name"},
          "on": {"type": "boolean", "description": "Turn on or off"},
          "bri": {"type": "integer", "description": "Brightness 1-254"},
          "hue": {"type": "integer", "description": "Hue 0-65535"},
          "sat": {"type": "integer", "description": "Saturation 0-254"}},
          "required": ["light_id"]})
def hue_light_state(light_id, on=None, bri=None, hue=None, sat=None):
    payload = {}
    if on is not None:
        payload["on"] = bool(on)
    if bri is not None:
        payload["bri"] = int(bri)
    if hue is not None:
        payload["hue"] = int(hue)
    if sat is not None:
        payload["sat"] = int(sat)
    if not payload:
        return {"ok": False, "error": "no_changes", "message": "No changes specified."}
    return _hue_request("PUT", "/lights/%s/state" % light_id, payload)


@tool(name="ha_entities", category="smarthome", permission="safe",
      description="List Home Assistant entities and their state.",
      parameters={"type": "object", "properties": {}})
def ha_entities():
    return _ha_request("GET", "/states")


@tool(name="ha_call_service", category="smarthome", permission="confirm",
      confirm_hint="call a Home Assistant service",
      description="Call a Home Assistant service (e.g. turn_on a light).",
      parameters={"type": "object", "properties": {
          "domain": {"type": "string", "description": "Service domain (light, switch, climate, etc.)"},
          "service": {"type": "string", "description": "Service name (turn_on, turn_off, etc.)"},
          "entity_id": {"type": "string", "description": "Entity ID (e.g. light.living_room)"},
          "data": {"type": "object", "description": "Optional service data"}},
          "required": ["domain", "service", "entity_id"]})
def ha_call_service(domain, service, entity_id, data=None):
    payload = data or {}
    payload["entity_id"] = entity_id
    return _ha_request("POST", "/services/%s/%s" % (domain, service), payload)


@tool(name="smarthome_status", category="smarthome", permission="safe",
      description="Check smart home configuration status.",
      parameters={"type": "object", "properties": {}})
def smarthome_status():
    cfg = _get_config()
    hue_cfg = bool(cfg.get("hue_bridge_ip") and cfg.get("hue_username"))
    ha_cfg = bool(cfg.get("home_assistant_url") and cfg.get("home_assistant_token"))
    return {"ok": True, "hue_configured": hue_cfg,
            "home_assistant_configured": ha_cfg,
            "message": "Smart home status, sir."}
