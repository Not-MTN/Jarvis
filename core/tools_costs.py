"""
J.A.R.V.I.S. OS - AI Cost & Rate Tracking
===========================================
Track token usage, request counts, and estimated cost per AI provider.

Data stored in storage/ai_costs.json. Each entry:
  { provider, model, tokens_in, tokens_out, cost_usd, timestamp }

Endpoints:
  GET    /api/costs          - summary + recent entries
  POST   /api/costs/record   - record a usage entry (called by agent loop)
  GET    /api/costs/export   - export as JSON
"""

import os
import json
import time

from core.tool_registry import tool

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STORAGE_DIR = os.path.join(ROOT_DIR, "storage")
COSTS_FILE = os.path.join(STORAGE_DIR, "ai_costs.json")
_CACHE = None

# Rough per-1k-token costs (USD) - update as provider pricing changes
COST_RATES = {
    "openrouter": {"in": 0.001, "out": 0.002},
    "openai":     {"in": 0.0015, "out": 0.006},
    "gemini":     {"in": 0.00025, "out": 0.0005},
    "groq":       {"in": 0.0001, "out": 0.0003},
    "nvidia":     {"in": 0.0002, "out": 0.0006},
    "ollama":     {"in": 0.0, "out": 0.0},  # local, free
}


def _ensure_dirs():
    os.makedirs(STORAGE_DIR, exist_ok=True)


def _load():
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    try:
        with open(COSTS_FILE, "r", encoding="utf-8") as f:
            _CACHE = json.load(f)
    except Exception:
        _CACHE = []
    if not isinstance(_CACHE, list):
        _CACHE = []
    return _CACHE


def _save(data):
    global _CACHE
    _CACHE = data
    _ensure_dirs()
    try:
        with open(COSTS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def _estimate_cost(provider, model, tokens_in, tokens_out):
    rates = COST_RATES.get(provider, COST_RATES["openrouter"])
    return round((tokens_in / 1000) * rates["in"] + (tokens_out / 1000) * rates["out"], 6)


@tool(name="costs_get", category="costs", permission="safe",
      description="Get AI cost summary and recent usage.",
      parameters={"type": "object", "properties": {
          "limit": {"type": "integer", "description": "Max recent entries (default 50)"}},
          "required": []})
def costs_get(limit=50):
    data = _load()
    total_cost = sum(e.get("cost_usd", 0) for e in data)
    total_tokens_in = sum(e.get("tokens_in", 0) for e in data)
    total_tokens_out = sum(e.get("tokens_out", 0) for e in data)
    providers = {}
    for e in data:
        p = e.get("provider", "unknown")
        providers[p] = providers.get(p, 0) + e.get("cost_usd", 0)
    recent = list(reversed(data[-int(limit):]))
    return {"ok": True, "summary": {
        "total_cost_usd": round(total_cost, 6),
        "total_tokens_in": total_tokens_in,
        "total_tokens_out": total_tokens_out,
        "total_requests": len(data),
        "by_provider": {k: round(v, 6) for k, v in providers.items()},
    }, "recent": recent, "message": "Cost summary, sir."}


@tool(name="costs_record", category="costs", permission="safe",
      description="Record an AI usage entry.",
      parameters={"type": "object", "properties": {
          "provider": {"type": "string", "description": "AI provider (openrouter, openai, gemini, groq, nvidia, ollama)"},
          "model": {"type": "string", "description": "Model name"},
          "tokens_in": {"type": "integer", "description": "Input tokens"},
          "tokens_out": {"type": "integer", "description": "Output tokens"}},
          "required": ["provider", "model", "tokens_in", "tokens_out"]})
def costs_record(provider, model, tokens_in, tokens_out):
    cost = _estimate_cost(provider, model, int(tokens_in), int(tokens_out))
    entry = {
        "provider": provider,
        "model": model,
        "tokens_in": int(tokens_in),
        "tokens_out": int(tokens_out),
        "cost_usd": cost,
        "timestamp": time.time(),
    }
    data = _load()
    data.append(entry)
    # Keep last 1000 entries
    if len(data) > 1000:
        data = data[-1000:]
    _save(data)
    return {"ok": True, "entry": entry, "message": "Cost recorded, sir."}


@tool(name="costs_export", category="costs", permission="safe",
      description="Export all cost data as JSON.",
      parameters={"type": "object", "properties": {}})
def costs_export():
    return {"ok": True, "data": _load(), "count": len(_load()),
            "message": "Cost data exported, sir."}
