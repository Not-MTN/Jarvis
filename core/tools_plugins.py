"""
J.A.R.V.I.S. OS - Plugin System
================================
Drop-in Python modules that auto-register as Jarvis tools.

Place .py files in plugins/ directory. Each module can define:
  TOOLS = [dict(name=..., category=..., permission=..., description=..., parameters=..., func=...)]
or register via the @tool decorator from core.tool_registry.

Endpoints:
  GET    /api/plugins        - list installed plugins
  POST   /api/plugins/reload - reload all plugins
"""

import os
import importlib
import importlib.util
import sys

from core.tool_registry import tool, list_tools

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PLUGINS_DIR = os.path.join(ROOT_DIR, "plugins")


@tool(name="plugins_list", category="plugins", permission="safe",
      description="List all installed plugins and their tools.",
      parameters={"type": "object", "properties": {}})
def plugins_list():
    os.makedirs(PLUGINS_DIR, exist_ok=True)
    plugins = []
    for fn in sorted(os.listdir(PLUGINS_DIR)):
        if fn.endswith(".py") and not fn.startswith("_"):
            plugins.append({
                "name": fn[:-3],
                "file": fn,
                "loaded": fn[:-3] in sys.modules,
            })
    # Get tool names by category
    tools = list_tools()
    return {"ok": True, "plugins": plugins, "total_tools": len(tools),
            "tools": tools, "message": "Plugin list, sir."}


@tool(name="plugins_reload", category="plugins", permission="confirm",
      confirm_hint="reload all plugins",
      description="Reload all plugin modules from the plugins directory.",
      parameters={"type": "object", "properties": {}})
def plugins_reload():
    os.makedirs(PLUGINS_DIR, exist_ok=True)
    reloaded = []
    errors = []
    for fn in sorted(os.listdir(PLUGINS_DIR)):
        if not fn.endswith(".py") or fn.startswith("_"):
            continue
        mod_name = fn[:-3]
        try:
            if mod_name in sys.modules:
                del sys.modules[mod_name]
            spec = importlib.util.spec_from_file_location(
                "plugins." + mod_name, os.path.join(PLUGINS_DIR, fn))
            mod = importlib.util.module_from_spec(spec)
            sys.modules["plugins." + mod_name] = mod
            spec.loader.exec_module(mod)
            reloaded.append(mod_name)
        except Exception as e:
            errors.append({"plugin": mod_name, "error": str(e)})
    return {"ok": len(errors) == 0, "reloaded": reloaded, "errors": errors,
            "message": "Reloaded %d plugin(s), sir." % len(reloaded)}
