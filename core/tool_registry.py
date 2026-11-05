"""
J.A.R.V.I.S. OS - tool registry
===============================
The single place where every capability Jarvis can *do* is declared, described to
the language model and executed under a permission tier.

Design rules
------------
* **Declarative schemas.** Each tool exposes a JSON-Schema `parameters` object, so
  cloud providers (OpenAI-compatible `tools`) and Ollama can call it natively.
* **Three permission tiers.**
    - `safe`      runs without asking (reads, searches, lookups);
    - `confirm`   needs an explicit approval for the step ("open this app", "write");
    - `dangerous` always needs approval and is always audited.
* **Bounded execution.** Every call has a timeout, results are truncated and every
  failure is returned as data instead of an exception.
* **Auditable.** The server passes an `audit` callback, so each invocation lands in
  `storage\\audit.log` with its arguments and outcome.
"""

import json
import time
import inspect
import threading

PERMISSIONS = ("safe", "confirm", "dangerous")
MAX_RESULT_CHARS = 6000

_TOOLS = {}
_LOCK = threading.Lock()


class ToolSpec:
    """A registered capability."""

    def __init__(self, name, handler, description="", parameters=None,
                 permission="safe", category="misc", timeout=30, confirm_hint=""):
        self.name = name
        self.handler = handler
        self.description = description or (handler.__doc__ or "").strip().split("\n")[0]
        self.parameters = parameters or {"type": "object", "properties": {}, "required": []}
        self.permission = permission if permission in PERMISSIONS else "safe"
        self.category = category
        self.timeout = int(timeout)
        self.confirm_hint = confirm_hint

    def public(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
            "permission": self.permission,
            "category": self.category,
            "confirmHint": self.confirm_hint,
        }

    def openai_schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    def __repr__(self):
        return "<Tool %s [%s]>" % (self.name, self.permission)


def tool(name=None, description="", parameters=None, permission="safe",
         category="misc", timeout=30, confirm_hint=""):
    """Decorator used by `core.tools_pc` / `core.tools_web`."""
    def decorator(func):
        spec = ToolSpec(name or func.__name__, func, description=description,
                        parameters=parameters, permission=permission,
                        category=category, timeout=timeout, confirm_hint=confirm_hint)
        register(spec)
        return func
    return decorator


def register(spec: ToolSpec) -> ToolSpec:
    with _LOCK:
        _TOOLS[spec.name] = spec
    return spec


_BUILTINS_LOADED = False


def ensure_builtin_tools() -> int:
    """Import the bundled tool modules once, so `execute()` works standalone.

    The server imports `core.agent_loop` (which imports both suites) at startup,
    but tests and scripts may reach the registry directly; this keeps the
    registry self-sufficient without creating an import cycle.
    """
    global _BUILTINS_LOADED
    if _BUILTINS_LOADED:
        return len(_TOOLS)
    _BUILTINS_LOADED = True
    for module in ("core.tools_pc", "core.tools_web", "core.tools_browser",
                   "core.vision"):
        try:
            __import__(module)
        except Exception:
            pass
    return len(_TOOLS)


def unregister(name: str) -> bool:
    with _LOCK:
        return _TOOLS.pop(name, None) is not None


def get(name: str):
    ensure_builtin_tools()
    return _TOOLS.get(str(name or "").strip())


def names():
    ensure_builtin_tools()
    return sorted(_TOOLS)


def list_tools(category=None, include_dangerous=True) -> list:
    ensure_builtin_tools()
    out = []
    for spec in _TOOLS.values():
        if category and spec.category != category:
            continue
        if not include_dangerous and spec.permission == "dangerous":
            continue
        out.append(spec.public())
    return sorted(out, key=lambda item: (item["category"], item["name"]))


def openai_tools(category=None) -> list:
    return [spec.openai_schema() for spec in _TOOLS.values()
            if spec.category == category or category is None]


def _truncate(value, limit=MAX_RESULT_CHARS):
    if isinstance(value, str):
        return value if len(value) <= limit else value[:limit] + "\n...[truncated]"
    try:
        text = json.dumps(value, ensure_ascii=False, default=str)
    except Exception:
        text = str(value)
    if len(text) <= limit:
        return value
    return text[:limit] + "\n...[truncated]"


def _filter_args(spec: ToolSpec, args: dict) -> dict:
    """Drop unknown keys and coerce obvious type mismatches before calling."""
    props = (spec.parameters or {}).get("properties") or {}
    clean = {}
    for key, value in (args or {}).items():
        if props and key not in props:
            continue
        expected = (props.get(key) or {}).get("type") if props else None
        if expected == "integer":
            try:
                value = int(value)
            except Exception:
                continue
        elif expected == "number":
            try:
                value = float(value)
            except Exception:
                continue
        elif expected == "boolean":
            value = bool(value)
        elif expected == "string":
            value = "" if value is None else str(value)
        elif expected == "array" and isinstance(value, str):
            value = [v.strip() for v in value.split(",") if v.strip()]
        clean[key] = value
    return clean


def _call_with_timeout(spec: ToolSpec, args: dict, ctx: dict):
    """Run the handler, enforcing the tool timeout even if it blocks on I/O."""
    result = {}

    def runner():
        try:
            kwargs = dict(args)
            try:
                signature = inspect.signature(spec.handler)
                if "ctx" in signature.parameters:
                    kwargs["ctx"] = ctx
            except Exception:
                pass
            result["value"] = spec.handler(**kwargs)
        except TypeError as e:
            result["error"] = "bad arguments: %s" % e
        except Exception as e:
            result["error"] = "%s: %s" % (type(e).__name__, e)

    thread = threading.Thread(target=runner, daemon=True)
    thread.start()
    thread.join(spec.timeout)
    if thread.is_alive():
        return None, "timeout after %ss" % spec.timeout
    return result.get("value"), result.get("error")


def execute(name: str, args: dict = None, ctx: dict = None, confirmed: bool = False) -> dict:
    """Run a tool. Returns `{ok, tool, result|error, ms, permission, needsConfirm}`."""
    ctx = ctx or {}
    audit = ctx.get("audit")
    ensure_builtin_tools()
    spec = get(name)
    if spec is None:
        return {"ok": False, "tool": name, "error": "unknown tool", "available": names()}

    args = _filter_args(spec, args or {})
    started = time.time()

    # --- Policy choke point (v19.5) -------------------------------------------------
    try:
        from core import tool_policy
        decision = tool_policy.check_policy(spec.name, args, spec.permission, spec.category)
        action = decision.get("action", "")
        if action == "deny":
            if callable(audit):
                try:
                    audit("tool.policy_deny", spec.name, "blocked", {"args": args, "rule": decision.get("rule", "")})
                except Exception:
                    pass
            ms = int((time.time() - started) * 1000)
            return {"ok": False, "tool": spec.name, "error": decision.get("reason", "blocked by policy"),
                    "policyBlocked": True, "rule": decision.get("rule", ""), "ms": ms,
                    "permission": spec.permission}
        elif action == "allow":
            # Safe tools may run; confirm/dangerous actions still require
            # explicit per-run approval even when policy allows the tool.
            pass
        elif action == "ask":
            # Policy forces confirmation
            if not confirmed:
                if callable(audit):
                    try:
                        audit("tool.confirm_required", spec.name, "blocked", {"args": args, "policy": "ask"})
                    except Exception:
                        pass
                return {"ok": False, "tool": spec.name, "needsConfirm": True,
                        "permission": spec.permission,
                        "message": "Approve this step first: %s" % (spec.confirm_hint or spec.description),
                        "args": args, "policy": "ask"}
            # else confirmed -> proceed
    except Exception:
        return {"ok": False, "tool": spec.name, "error": "Tool policy unavailable; action blocked.",
                "policyBlocked": True, "permission": spec.permission}

    if spec.permission != "safe" and not confirmed:
        if callable(audit):
            try:
                audit("tool.confirm_required", spec.name, "blocked", {"args": args})
            except Exception:
                pass
        return {"ok": False, "tool": spec.name, "needsConfirm": True,
                "permission": spec.permission,
                "message": "Approve this step first: %s" % (spec.confirm_hint or spec.description),
                "args": args}

    value, error = _call_with_timeout(spec, args, ctx)
    ms = int((time.time() - started) * 1000)

    if callable(audit):
        try:
            audit("tool." + spec.name, str(value)[:200] if error is None else "error",
                  "ok" if error is None else "error", {"args": args, "ms": ms})
        except Exception:
            pass

    if error is not None:
        return {"ok": False, "tool": spec.name, "error": error, "ms": ms,
                "permission": spec.permission}
    return {"ok": True, "tool": spec.name, "result": _truncate(value), "ms": ms,
            "permission": spec.permission}


def summary() -> dict:
    counts = {}
    for spec in _TOOLS.values():
        counts[spec.category] = counts.get(spec.category, 0) + 1
    return {"total": len(_TOOLS), "byCategory": counts,
            "confirmRequired": [s.name for s in _TOOLS.values() if s.permission == "confirm"],
            "dangerous": [s.name for s in _TOOLS.values() if s.permission == "dangerous"]}
