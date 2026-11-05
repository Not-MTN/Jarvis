"""
J.A.R.V.I.S. OS - Task-aware model routing (v19.5)
===================================================
Route by task class instead of one cascade:
  tool_json   -> small/cheap, low temperature (JSON tool calls)
  reasoning  -> strongest available
  vision     -> vision providers only
  embed      -> Ollama

Config keys: router_tool_model, router_reason_model, router_vision_model, router_embed_model
Per-provider overrides: ai_provider_order, preferred_provider etc.
Exposed via GET /api/router + POST /api/router

agent_loop uses router for its JSON decisions and falls back to old cascade when unconfigured.
"""
import json
import os
import re
import time

from core.paths import get_storage_dir

CONFIG_FILE = os.path.join(get_storage_dir(), "ai_config.json")

DEFAULT_ROUTER = {
    "tool_json": "groq",        # small/cheap for JSON
    "reasoning": "openrouter", # strongest
    "vision": "openai",         # vision capable
    "embed": "ollama",          # local embeddings
}

TASK_FALLBACK = {
    "tool_json": ["groq", "openrouter", "gemini", "openai", "ollama"],
    "reasoning": ["openrouter", "groq", "gemini", "openai", "ollama"],
    "vision": ["openai", "gemini", "openrouter", "nvidia_nim", "xai"],
    "embed": ["ollama", "openai"],
}

# Map task -> config key
CONFIG_KEY_MAP = {
    "tool_json": "router_tool_model",
    "reasoning": "router_reason_model",
    "vision": "router_vision_model",
    "embed": "router_embed_model",
}

def _load_config():
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as fh:
            return json.load(fh) or {}
    except Exception:
        return {}

def _is_secret_key(k):
    return k.endswith(("_key", "_token")) or k == "telegram_api_hash"

_ollama_probe = {"at": 0.0, "ok": False}


def _ollama_reachable() -> bool:
    """Probe the local Ollama port (cached briefly) instead of assuming it runs."""
    now = time.time()
    if now - _ollama_probe["at"] < 5.0:
        return _ollama_probe["ok"]
    ok = False
    try:
        import socket
        with socket.create_connection(("127.0.0.1", 11434), timeout=0.15):
            ok = True
    except Exception:
        ok = False
    _ollama_probe.update({"at": now, "ok": ok})
    return ok


def _has_key(cfg: dict, provider: str) -> bool:
    # Check if provider has a key configured
    mapping = {
        "openrouter": "openrouter_api_key",
        "groq": "groq_api_key",
        "gemini": "gemini_api_key",
        "openai": "openai_api_key",
        "nvidia_nim": "nvidia_nim_key",
        "xai": "xai_api_key",
        "ollama": "ollama_model",  # ollama doesn't need key, just running
    }
    key_name = mapping.get(provider)
    if not key_name:
        return False
    if provider == "ollama":
        return _ollama_reachable()
    val = str(cfg.get(key_name) or "").strip()
    if val.startswith("dpapi:"):
        # If encrypted, we consider it present if non-empty
        return len(val) > 10
    return bool(val)

def get_routing_table():
    """Return routing table respecting config overrides."""
    cfg = _load_config()
    table = {}
    for task in DEFAULT_ROUTER:
        # Check config override
        cfg_key = CONFIG_KEY_MAP.get(task)
        override = str(cfg.get(cfg_key) or "").strip().lower()
        if override and override in TASK_FALLBACK.get(task, []):
            primary = override
        else:
            primary = DEFAULT_ROUTER[task]
        # Build provider list: primary first, then fallback without dup
        fallbacks = TASK_FALLBACK.get(task, [])
        ordered = [primary] + [p for p in fallbacks if p != primary]
        # Filter to only those with keys (or ollama)
        available = []
        for prov in ordered:
            if _has_key(cfg, prov):
                available.append(prov)
        # If none available, keep at least primary for fallback logic
        if not available:
            available = [primary]
        table[task] = available
    return table

def route(task: str, providers_available: list = None):
    """Choose best provider for task given available providers."""
    task = str(task or "").lower().strip()
    routing = get_routing_table()
    if task not in routing:
        # Unknown task falls back to reasoning cascade
        task = "reasoning"
        routing = get_routing_table()
    candidates = routing.get(task, [])
    if providers_available is not None:
        for prov in candidates:
            if prov in providers_available:
                return prov
        # If none match, return first candidate or first available
        return candidates[0] if candidates else (providers_available[0] if providers_available else "openrouter")
    return candidates[0] if candidates else "openrouter"

def get_config_view():
    cfg = _load_config()
    routing = get_routing_table()
    return {
        "routing": routing,
        "overrides": {k: cfg.get(v, "") for k, v in CONFIG_KEY_MAP.items()},
        "defaults": DEFAULT_ROUTER,
        "tasks": list(DEFAULT_ROUTER.keys()),
    }

def save_config(updates: dict):
    from core.server import load_ai_config, save_ai_config
    # Map incoming keys to our config keys
    allowed = set(CONFIG_KEY_MAP.values()) | set(CONFIG_KEY_MAP.keys())
    clean = {}
    for k, v in (updates or {}).items():
        if k in CONFIG_KEY_MAP:
            # task name like "tool_json" -> map to router_tool_model
            clean[CONFIG_KEY_MAP[k]] = str(v).strip().lower()
        elif k in CONFIG_KEY_MAP.values():
            clean[k] = str(v).strip().lower()
    if not clean:
        return get_config_view()
    save_ai_config(clean)
    return get_config_view()

def describe():
    return {
        "ok": True,
        "routing": get_routing_table(),
        "config": get_config_view(),
    }
