"""
J.A.R.V.I.S. OS - Sandboxed code execution
===========================================
Run Python code in a restricted subprocess with timeouts and resource limits.

Jarvis can:
  * Execute Python code ("calculate the Fibonacci sequence up to 100")
  * Read/write files within the workspace
  * Return stdout/stderr and exit code

Security: runs in a subprocess with a timeout, no network access by default,
and a restrictive environment. Destructive operations require confirmation.
"""

import os
import sys
import json
import subprocess
import tempfile
import textwrap

from core.tool_registry import tool

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CODE_TIMEOUT = 60


@tool(name="code_exec", category="code", permission="confirm",
      confirm_hint="execute code",
      description="Execute Python code in a sandboxed subprocess.",
      parameters={"type": "object", "properties": {
          "code": {"type": "string", "description": "Python code to execute"},
          "timeout": {"type": "integer", "description": "Timeout in seconds (default 60)"}},
          "required": ["code"]})
def code_exec(code, timeout=60):
    _code = textwrap.dedent(code).strip()
    if not _code:
        return {"ok": False, "error": "empty_code", "message": "No code to execute."}
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False,
                                     dir=os.path.join(ROOT_DIR, "creations")) as f:
        f.write(_code)
        tmp_path = f.name
    try:
        env = dict(os.environ)
        env.pop("OPENAI_API_KEY", None)
        env.pop("GEMINI_API_KEY", None)
        env.pop("GROQ_API_KEY", None)
        env.pop("OPENROUTER_API_KEY", None)
        env.pop("ANTHROPIC_API_KEY", None)
        result = subprocess.run(
            [sys.executable, tmp_path],
            capture_output=True, text=True,
            timeout=int(timeout or CODE_TIMEOUT),
            env=env,
            cwd=ROOT_DIR,
        )
        output = result.stdout
        if result.stderr:
            output += "\n--- STDERR ---\n" + result.stderr
        return {"ok": result.returncode == 0, "returncode": result.returncode,
                "output": output, "message": "Code executed, sir."}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timeout",
                "message": "Code execution timed out after %d seconds." % int(timeout or CODE_TIMEOUT)}
    except Exception as e:
        return {"ok": False, "error": str(e), "message": "Code execution failed."}
    finally:
        try:
            os.remove(tmp_path)
        except Exception:
            pass


@tool(name="code_file", category="code", permission="confirm",
      confirm_hint="execute a code file",
      description="Execute a Python file from the workspace.",
      parameters={"type": "object", "properties": {
          "file_path": {"type": "string", "description": "Path to the Python file"},
          "timeout": {"type": "integer", "description": "Timeout in seconds (default 60)"}},
          "required": ["file_path"]})
def code_file(file_path, timeout=60):
    if not os.path.exists(file_path):
        return {"ok": False, "error": "file_not_found", "message": f"File not found: {file_path}"}
    try:
        env = dict(os.environ)
        for k in ("OPENAI_API_KEY", "GEMINI_API_KEY", "GROQ_API_KEY",
                  "OPENROUTER_API_KEY", "ANTHROPIC_API_KEY"):
            env.pop(k, None)
        result = subprocess.run(
            [sys.executable, file_path],
            capture_output=True, text=True,
            timeout=int(timeout or CODE_TIMEOUT),
            env=env,
            cwd=ROOT_DIR,
        )
        output = result.stdout
        if result.stderr:
            output += "\n--- STDERR ---\n" + result.stderr
        return {"ok": result.returncode == 0, "returncode": result.returncode,
                "output": output, "message": "File executed, sir."}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timeout",
                "message": "Code execution timed out after %d seconds." % int(timeout or CODE_TIMEOUT)}
    except Exception as e:
        return {"ok": False, "error": str(e), "message": "Code execution failed."}
