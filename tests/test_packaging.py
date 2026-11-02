"""Packaging: versions stay in step, build scripts are sane, release workflow valid."""

import ast
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _read(*parts):
    with open(os.path.join(ROOT, *parts), "r", encoding="utf-8") as fh:
        return fh.read()


def test_package_json_points_at_the_hud_and_bundles_the_core():
    pkg = json.loads(_read("package.json"))
    assert pkg["main"] == "hud_app/main.js"
    assert pkg["scripts"]["pack:core"].startswith("pyinstaller")
    assert pkg["scripts"]["dist"].startswith("electron-builder")
    extra = pkg["build"]["extraResources"][0]
    assert extra["from"] == "dist/jarvis-core"
    assert extra["to"] == "jarvis-core"
    assert os.path.exists(os.path.join(ROOT, pkg["build"]["win"]["icon"]))


def test_versions_agree_everywhere():
    pkg_version = json.loads(_read("package.json"))["version"]           # 19.4.0
    major_minor = ".".join(pkg_version.split(".")[:2])                    # 19.4
    server = _read("core", "server.py")
    assert 'version="%s"' % major_minor in server
    assert '"version": "%s"' % major_minor in server
    spec_version = _read("packaging", "version_info.txt")
    numeric = ", ".join(pkg_version.split(".")) + ", 0"
    assert "filevers=(%s)" % numeric in spec_version
    assert "StringStruct('ProductVersion', '%s')" % pkg_version in spec_version


def test_pyinstaller_spec_is_valid_python_and_lists_the_agent_modules():
    spec = _read("packaging", "jarvis.spec")
    ast.parse(spec)  # the spec is ordinary Python
    for module in ("core.server", "core.agent_loop", "core.tool_registry", "core.tools_pc",
                   "core.tools_web", "core.tools_browser", "core.vision", "core.wake_word",
                   "core.daemons", "core.plan_memory", "core.tool_forge"):
        assert module in spec, module
    assert "jarvis-core" in spec
    assert "console=False" in spec


def test_hud_prefers_the_frozen_core():
    main_js = _read("hud_app", "main.js")
    assert "getCoreLaunch" in main_js
    assert "process.resourcesPath" in main_js
    assert "jarvis-core" in main_js
    # fallback for a developer checkout
    assert "core\\\\server.py" in main_js or "core/server.py" in main_js


def test_build_script_is_complete():
    script = _read("packaging", "build_windows.ps1")
    for needle in ("PyInstaller", "electron-builder", "jarvis-core.exe", "Get-FileHash",
                   "Jarvis-Setup-", "SkipCore", "SkipInstaller"):
        assert needle in script, needle
    assert "$ErrorActionPreference = 'Stop'" in script


def test_release_workflow_triggers_on_tags_and_attaches_assets():
    yaml = pytest_importorskip("yaml")
    data = yaml.safe_load(_read(".github", "workflows", "release.yml"))
    assert "v*" in data[True]["push"]["tags"] or "v*" in data["on"]["push"]["tags"]
    job = data["jobs"]["windows-installer"]
    assert job["runs-on"] == "windows-latest"
    text = json.dumps(job)
    assert "packaging/jarvis.spec" in text
    assert "electron-builder" in text
    assert "softprops/action-gh-release" in text
    assert "python -m pytest tests" in text


def pytest_importorskip(name):
    import importlib
    try:
        return importlib.import_module(name)
    except Exception:  # pragma: no cover
        import pytest
        pytest.skip("%s not installed" % name)
