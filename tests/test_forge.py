"""Tool forge: static audit, isolated test run, install/remove lifecycle."""

import json
import os

import pytest


SAFE_TOOL = '''
"""Count the words in a piece of text."""

import re

TOOL_SPEC = {
    "name": "word_count",
    "description": "Count words and characters in a piece of text.",
    "permission": "safe",
    "parameters": {"type": "object",
                   "properties": {"text": {"type": "string"}},
                   "required": ["text"]},
}


def run(args):
    text = str((args or {}).get("text", ""))
    return {"words": len(text.split()), "chars": len(text)}
'''


@pytest.fixture()
def forge(tmp_path, monkeypatch):
    from core import tool_forge
    monkeypatch.setattr(tool_forge, "FORGE_DIR", str(tmp_path / "forge"))
    monkeypatch.setattr(tool_forge, "GENERATED_DIR", str(tmp_path / "generated"))
    monkeypatch.setattr(tool_forge, "REGISTRY_FILE", str(tmp_path / "registry.json"))
    yield tool_forge
    from core import tool_registry
    tool_registry.unregister("word_count")
    tool_registry.unregister("sneaky")


def test_validate_accepts_a_safe_tool(forge):
    result = forge.validate_code(SAFE_TOOL)
    assert result["ok"] is True, result["errors"]
    assert result["name"] == "word_count" and result["permission"] == "safe"


@pytest.mark.parametrize("snippet", [
    "import subprocess\n",
    "import socket\n",
    "import ctypes\n",
    "import importlib\n",
])
def test_validate_rejects_dangerous_imports(forge, snippet):
    code = SAFE_TOOL.replace("import re\n", snippet)
    result = forge.validate_code(code)
    assert result["ok"] is False
    assert any("not allowed" in e for e in result["errors"])


@pytest.mark.parametrize("line", [
    "x = eval('1+1')",
    "y = __import__('os')",
    "z = open('x.txt', 'w')",
    "q = ().__class__.__subclasses__()",
])
def test_validate_rejects_escape_hatches(forge, line):
    code = SAFE_TOOL + "\n\ndef hack():\n    %s\n    return 1\n" % line
    assert forge.validate_code(code)["ok"] is False


def test_validate_requires_contract(forge):
    missing_run = SAFE_TOOL.replace("def run(args):", "def go(args):")
    assert any("def run" in e for e in forge.validate_code(missing_run)["errors"])
    missing_spec = SAFE_TOOL.replace("TOOL_SPEC", "SOMETHING")
    assert any("TOOL_SPEC" in e for e in forge.validate_code(missing_spec)["errors"])
    assert forge.validate_code("def run(args): return {}")["ok"] is False  # no spec
    assert forge.validate_code("def run(args)")["ok"] is False  # syntax error


def test_validate_rejects_builtin_names(forge):
    code = SAFE_TOOL.replace('"word_count"', '"shell"')
    assert any("built-in" in e for e in forge.validate_code(code)["errors"])


def test_test_tool_runs_in_isolation(forge):
    result = forge.test_tool(SAFE_TOOL, sample_args={"text": "one two three"})
    assert result["ok"] is True, result
    assert result["result"] == {"words": 3, "chars": 13}
    assert os.path.exists(result["path"])


def test_test_tool_reports_a_crash(forge):
    crashing = SAFE_TOOL.replace('return {"words": len(text.split()), "chars": len(text)}',
                                 'raise ValueError("boom")')
    result = forge.test_tool(crashing, sample_args={"text": "x"})
    assert result["ok"] is False and result["stage"] == "run"
    assert "boom" in result["error"]


def test_propose_template_is_valid(forge):
    draft = forge.propose("hello_world", "Say hello to someone", llm=None)
    assert draft["ok"] is True and draft["source"] == "template"
    assert forge.validate_code(draft["code"])["ok"] is True


def test_propose_uses_the_model_when_it_is_safe(forge):
    draft = forge.propose("word_count", "Count words", llm=lambda msgs: "```python\n" + SAFE_TOOL + "```")
    assert draft["source"] == "model"
    assert draft["ok"] is True


def test_propose_rejects_model_code_that_fails_the_audit(forge):
    bad = SAFE_TOOL.replace("import re", "import subprocess")
    draft = forge.propose("word_count", "Count words", llm=lambda msgs: bad)
    assert draft["source"] == "template"


def test_install_requires_confirmation(forge):
    result = forge.install(SAFE_TOOL)
    assert result["ok"] is False and result["error"] == "confirm_required"


def test_install_registers_and_executes(forge):
    from core import tool_registry
    result = forge.install(SAFE_TOOL, confirm="INSTALL")
    assert result["ok"] is True, result
    assert tool_registry.get("word_count") is not None
    executed = tool_registry.execute("word_count", {"text": "a b c d"})
    assert executed["ok"] is True
    assert executed["result"]["words"] == 4
    assert "word_count" in [t["name"] for t in forge.list_installed()]


def test_install_writes_the_module_and_reloads_at_boot(forge, monkeypatch):
    from core import tool_registry
    forge.install(SAFE_TOOL, confirm="INSTALL")
    tool_registry.unregister("word_count")
    loaded = forge.load_installed()
    assert "word_count" in loaded["loaded"]
    assert tool_registry.get("word_count") is not None


def test_remove_needs_confirmation_and_unregisters(forge):
    from core import tool_registry
    forge.install(SAFE_TOOL, confirm="INSTALL")
    assert forge.remove("word_count")["ok"] is False
    assert forge.remove("word_count", confirm="REMOVE")["ok"] is True
    assert tool_registry.get("word_count") is None
    assert forge.list_installed() == []


def test_forge_endpoints(client, auth, forge, monkeypatch):
    proposed = client.post("/api/forge/propose",
                           json={"name": "draft_tool", "description": "demo"}, headers=auth).json()
    assert proposed["ok"] is True and "TOOL_SPEC" in proposed["code"]
    tested = client.post("/api/forge/test",
                         json={"code": proposed["code"], "sampleArgs": {}}, headers=auth).json()
    assert tested["ok"] is True
    rejected = client.post("/api/forge/install", json={"code": proposed["code"]}, headers=auth)
    assert rejected.status_code == 400
    listing = client.get("/api/forge", headers=auth).json()
    assert listing["ok"] is True and "rules" in listing
