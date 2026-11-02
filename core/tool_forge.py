"""
J.A.R.V.I.S. OS - tool forge
============================
Jarvis writes new tools for itself - safely.

A forged tool is a tiny module with a fixed contract:

    TOOL_SPEC = {
        "name": "word_count",
        "description": "Count words in a piece of text.",
        "permission": "safe",
        "parameters": {"type": "object", "properties": {"text": {"type": "string"}},
                       "required": ["text"]},
    }

    def run(args):
        return {"words": len(str(args.get("text", "")).split())}

Nothing is trusted on the way in. `validate_code()` walks the AST and rejects
anything that could escape the intent of a small helper (processes, ctypes,
dynamic imports, `eval`, writes outside `creations\\`, dunder spelunking). A
candidate runs in a **separate, isolated Python process with a timeout** before it
may be installed, and installing still requires an explicit approval.

Lifecycle:  propose()  ->  test_tool()  ->  install()  [confirm: INSTALL]  ->  registry
"""

import ast
import json
import os
import re
import subprocess
import sys
import textwrap
import time

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STORAGE_DIR = os.path.join(ROOT_DIR, "storage")
FORGE_DIR = os.path.join(STORAGE_DIR, "forge")
GENERATED_DIR = os.path.join(ROOT_DIR, "tools", "generated")
REGISTRY_FILE = os.path.join(STORAGE_DIR, "forge_registry.json")

NAME_RE = re.compile(r"^[a-z][a-z0-9_]{2,39}$")
MAX_CODE_BYTES = 24000
TEST_TIMEOUT = 12

FORBIDDEN_MODULES = {
    "subprocess", "ctypes", "multiprocessing", "shutil", "importlib", "socket",
    "pty", "pickle", "marshal", "shelve", "tempfile", "glob", "pathlib", "sys",
}
ALLOWED_MODULES = {
    "re", "json", "math", "datetime", "time", "statistics", "textwrap", "collections",
    "itertools", "functools", "random", "string", "unicodedata", "decimal", "fractions",
    "hashlib", "base64", "html", "csv", "io", "typing", "os.path", "urllib.parse",
    "difflib", "bisect", "heapq", "calendar", "zoneinfo", "uuid", "secrets",
}
FORBIDDEN_CALLS = {"eval", "exec", "compile", "__import__", "open", "input",
                   "globals", "locals", "vars", "breakpoint"}
FORBIDDEN_ATTRS = {"system", "popen", "spawn", "fork", "execv", "execve", "remove",
                   "rmtree", "unlink", "chmod", "kill", "__globals__", "__subclasses__",
                   "__code__", "__loader__", "__builtins__"}
PERMISSIONS = {"safe", "confirm", "dangerous"}
RESERVED_NAMES = {"shell", "write_text_file", "launch_app", "kill_process"}


# ------------------------------------------------------------------ validation


def validate_code(code: str) -> dict:
    """Static audit of a forged tool. Returns {ok, errors, imports, name, permission}."""
    errors = []
    text = str(code or "")
    if not text.strip():
        return {"ok": False, "errors": ["code is empty"]}
    if len(text.encode("utf-8")) > MAX_CODE_BYTES:
        return {"ok": False, "errors": ["code is larger than %d bytes" % MAX_CODE_BYTES]}
    try:
        tree = ast.parse(text)
    except SyntaxError as e:
        return {"ok": False, "errors": ["syntax error: %s (line %s)" % (e.msg, e.lineno)]}

    imports, has_run, spec = set(), False, None
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                errors.append("relative imports are not allowed")
            module = node.module or ""
            imports.add(module.split(".")[0])
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name == "run" and isinstance(node, ast.FunctionDef):
                has_run = True
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id in FORBIDDEN_CALLS:
                if func.id == "open":
                    mode = ""
                    if len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
                        mode = str(node.args[1].value)
                    for kw in node.keywords:
                        if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                            mode = str(kw.value.value)
                    if any(flag in mode for flag in ("w", "a", "x", "+")):
                        errors.append("writing files is not allowed in a forged tool")
                else:
                    errors.append("%s() is not allowed" % func.id)
            if isinstance(func, ast.Attribute) and func.attr in FORBIDDEN_ATTRS:
                errors.append("attribute .%s is not allowed" % func.attr)
        elif isinstance(node, ast.Attribute) and node.attr in ("__globals__", "__subclasses__"):
            errors.append("dunder access is not allowed")

    for module in sorted(imports):
        if module in FORBIDDEN_MODULES:
            errors.append("import %s is not allowed" % module)
        elif module not in ALLOWED_MODULES and module not in {m.split(".")[0] for m in ALLOWED_MODULES}:
            errors.append("import %s is not on the allow-list" % module)

    if not has_run:
        errors.append("the module must define `def run(args):`")

    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "TOOL_SPEC":
                    try:
                        spec = ast.literal_eval(node.value)
                    except Exception:
                        errors.append("TOOL_SPEC must be a literal dict")
    if not isinstance(spec, dict):
        errors.append("the module must define a literal TOOL_SPEC dict")
        spec = {}

    name = str(spec.get("name") or "")
    if name and not NAME_RE.match(name):
        errors.append("TOOL_SPEC name must match [a-z][a-z0-9_]{2,39}")
    if not str(spec.get("description") or "").strip():
        errors.append("TOOL_SPEC needs a description")
    permission = str(spec.get("permission") or "confirm").lower()
    if permission not in PERMISSIONS:
        errors.append("permission must be safe, confirm or dangerous")
    if name in RESERVED_NAMES:
        errors.append("%s is a built-in tool name" % name)

    return {"ok": not errors, "errors": errors, "imports": sorted(imports),
            "name": name, "permission": permission}


# -------------------------------------------------------------------- propose


TEMPLATE = '''"""Forged by Jarvis: {title}

{description}
"""

import json
import re


TOOL_SPEC = {{
    "name": "{name}",
    "description": "{description}",
    "permission": "confirm",
    "parameters": {parameters},
}}


def run(args):
    args = args or {{}}
    payload = {{
        "tool": "{name}",
        "goal": """{description}""",
        "input": args,
        "note": "Drafted by the tool forge. Replace this body with the real logic.",
    }}
    return payload
'''


def propose(name: str, description: str, parameters: dict = None, llm=None,
            sample_args: dict = None) -> dict:
    """Draft a tool module. Uses the model when available, else a safe template."""
    name = re.sub(r"[^a-z0-9_]", "_", str(name or "").strip().lower())[:40]
    if not name or not NAME_RE.match(name):
        return {"ok": False, "error": "invalid_name",
                "hint": "use lowercase letters, digits and underscores, 3-40 chars"}
    description = str(description or "").strip()[:400]
    if not description:
        return {"ok": False, "error": "description_required"}
    params = parameters if isinstance(parameters, dict) else {
        "type": "object",
        "properties": {"input": {"type": "string", "description": "text to work with"}},
        "required": ["input"],
    }
    draft = ""
    if callable(llm):
        prompt = (
            "Write ONE Python module for a Jarvis tool.\n"
            "Hard rules: no imports except re, json, math, datetime, time, statistics,\n"
            "textwrap, collections, itertools, functools, random, string, hashlib, base64,\n"
            "csv, io, difflib, urllib.parse, calendar, uuid, secrets; no open(), eval(), exec(),\n"
            "subprocess, ctypes, sockets, file writes. Define exactly:\n"
            'TOOL_SPEC = {"name": "%s", "description": "%s", "permission": "safe",\n'
            '             "parameters": {json schema}}\n'
            "def run(args):  # returns a JSON-serialisable dict\n"
            "The tool: %s\n"
            "Example args: %s\n"
            "Reply with the module only - no prose, no fences."
            % (name, description, description, json.dumps(sample_args or {}))
        )
        try:
            reply = llm([{"role": "system", "content": "You write small, safe Python tools."},
                         {"role": "user", "content": prompt}]) or ""
            draft = re.sub(r"```(?:python)?", "", reply).strip()
            check = validate_code(draft)
            if not check["ok"]:
                draft = ""
        except Exception:
            draft = ""
    source = draft or TEMPLATE.format(title=description[:80], name=name,
                                      description=description.replace('"', "'")[:200],
                                      parameters=json.dumps(params, indent=4))
    check = validate_code(source)
    return {"ok": check["ok"], "name": name, "code": source, "validation": check,
            "source": "model" if draft else "template"}


# ----------------------------------------------------------------------- test


def _runner_script(path: str, args: dict) -> str:
    return textwrap.dedent('''
        import importlib.util, json, sys
        spec = importlib.util.spec_from_file_location("forged_tool", %r)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        result = module.run(json.loads(%r))
        try:
            print(json.dumps({"ok": True, "result": result}, default=str)[:8000])
        except Exception:
            print(json.dumps({"ok": True, "result": str(result)})[:8000])
    ''' % (path, json.dumps(args or {})))


def test_tool(code: str, sample_args: dict = None, timeout: int = TEST_TIMEOUT) -> dict:
    """Run the candidate in a separate, isolated process before trusting it."""
    check = validate_code(code)
    if not check["ok"]:
        return {"ok": False, "stage": "validation", "errors": check["errors"]}
    os.makedirs(FORGE_DIR, exist_ok=True)
    path = os.path.join(FORGE_DIR, "%s.py" % (check["name"] or "candidate"))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(code)
    started = time.time()
    try:
        proc = subprocess.run([sys.executable, "-I", "-c", _runner_script(path, sample_args or {})],
                              capture_output=True, text=True, timeout=timeout, cwd=FORGE_DIR)
    except subprocess.TimeoutExpired:
        return {"ok": False, "stage": "run", "error": "timeout after %ss" % timeout,
                "path": path}
    except Exception as e:
        return {"ok": False, "stage": "run", "error": str(e), "path": path}
    ms = int((time.time() - started) * 1000)
    if proc.returncode != 0:
        return {"ok": False, "stage": "run", "error": (proc.stderr or "crashed")[-1500:],
                "stdout": (proc.stdout or "")[-800:], "ms": ms, "path": path}
    payload = {}
    for line in reversed((proc.stdout or "").strip().splitlines()):
        try:
            payload = json.loads(line)
            break
        except Exception:
            continue
    if not payload.get("ok"):
        return {"ok": False, "stage": "output", "error": "no JSON result",
                "stdout": (proc.stdout or "")[-800:], "ms": ms, "path": path}
    return {"ok": True, "result": payload.get("result"), "ms": ms, "path": path,
            "name": check["name"]}


# -------------------------------------------------------------------- install


def _read_registry() -> dict:
    try:
        with open(REGISTRY_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_registry(data: dict) -> bool:
    try:
        os.makedirs(os.path.dirname(REGISTRY_FILE), exist_ok=True)
        with open(REGISTRY_FILE, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
        return True
    except Exception:
        return False


def list_installed() -> list:
    return sorted(({"name": name, **info} for name, info in _read_registry().items()),
                  key=lambda item: item.get("installedAt", 0), reverse=True)


def _register_module(name: str, path: str, spec: dict) -> dict:
    """Import the forged module and expose it through the shared registry."""
    from core import tool_registry

    if tool_registry.get(name) is not None and name not in _read_registry():
        return {"ok": False, "error": "name_conflict", "name": name}

    import importlib.util
    module_name = "jarvis_forged_%s" % name
    module_spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)

    def _call(**kwargs):
        return module.run(kwargs)

    tool_spec = tool_registry.ToolSpec(
        name=name, handler=_call,
        description=str(spec.get("description") or "Forged tool")[:300],
        parameters=spec.get("parameters") or {"type": "object", "properties": {}},
        permission=str(spec.get("permission") or "confirm"),
        category="generated", timeout=30,
        confirm_hint="run the forged tool %s" % name,
    )
    tool_registry.register(tool_spec)
    return {"ok": True, "name": name}


def install(code: str, confirm: str = "", use_llm_spec: bool = True) -> dict:
    """Validate, test-run, then write + register. Requires confirm='INSTALL'."""
    if str(confirm or "").upper() != "INSTALL":
        return {"ok": False, "error": "confirm_required",
                "hint": "send {\"confirm\": \"INSTALL\"} after reviewing the draft"}
    check = validate_code(code)
    if not check["ok"]:
        return {"ok": False, "stage": "validation", "errors": check["errors"]}
    name = check["name"]
    if not NAME_RE.match(name or ""):
        return {"ok": False, "error": "invalid_name"}
    dry = test_tool(code, sample_args={})
    if not dry.get("ok"):
        return {"ok": False, "stage": "test", "error": dry.get("error") or dry.get("errors"),
                "detail": dry}
    os.makedirs(GENERATED_DIR, exist_ok=True)
    target = os.path.join(GENERATED_DIR, "%s.py" % name)
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(code if code.endswith("\n") else code + "\n")
    spec = {}
    tree = ast.parse(code)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "TOOL_SPEC"
                                                for t in node.targets):
            try:
                spec = ast.literal_eval(node.value)
            except Exception:
                spec = {}
    registered = _register_module(name, target, spec)
    if not registered.get("ok"):
        return registered
    registry = _read_registry()
    registry[name] = {
        "description": spec.get("description", "")[:300],
        "permission": spec.get("permission", "confirm"),
        "parameters": spec.get("parameters") or {},
        "installedAt": int(time.time() * 1000),
        "path": os.path.relpath(target, ROOT_DIR),
        "testMs": dry.get("ms"),
    }
    _write_registry(registry)
    return {"ok": True, "name": name, "path": target, "test": dry.get("result"),
            "permission": registry[name]["permission"]}


def remove(name: str, confirm: str = "") -> dict:
    name = str(name or "").strip()
    if str(confirm or "").upper() != "REMOVE":
        return {"ok": False, "error": "confirm_required", "hint": "send confirm: 'REMOVE'"}
    registry = _read_registry()
    if name not in registry:
        return {"ok": False, "error": "not_found", "name": name}
    try:
        from core import tool_registry
        tool_registry.unregister(name)
    except Exception:
        pass
    path = os.path.join(ROOT_DIR, registry[name].get("path", ""))
    try:
        if os.path.exists(path):
            os.remove(path)
    except Exception:
        pass
    registry.pop(name, None)
    _write_registry(registry)
    return {"ok": True, "name": name}


def load_installed() -> dict:
    """Re-register every forged tool at boot (called by the server)."""
    registry = _read_registry()
    loaded, failed = [], []
    for name, info in registry.items():
        path = os.path.join(ROOT_DIR, info.get("path", ""))
        if not os.path.exists(path):
            failed.append(name)
            continue
        result = _register_module(name, path, info)
        (loaded if result.get("ok") else failed).append(name)
    return {"loaded": loaded, "failed": failed}
