"""Regression tests for truthful specialist and workflow results."""


def isolate_bot(server, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "save_bot_state", lambda: None)
    monkeypatch.setattr(server, "CREATIONS_DIR", str(tmp_path))
    monkeypatch.setattr(server, "speak_async", lambda *a, **k: None)
    monkeypatch.setattr(server, "audit", lambda *a, **k: None)
    for bot in server.BOT_PROGRESS.values():
        bot.update(busy=False, pct=0, target=0, stage="Standby", startedAt=0)
    server.BOT_CANCEL.clear()


def test_missing_html_is_failure_not_complete(server, monkeypatch, tmp_path):
    isolate_bot(server, monkeypatch, tmp_path)
    monkeypatch.setattr(server, "query_smart_hybrid_llm", lambda *a, **k: ("No model available", "HYBRID READY"))
    result = server.run_team_bot_mission("coding", "build a website", speak_out=False)
    assert result["ok"] is False
    assert "No complete HTML" in result["error"]
    assert server.BOT_PROGRESS["coding"]["stage"] == "Failed"
    assert server.BOT_PROGRESS["coding"]["pct"] != 100


def test_successful_html_is_preview_not_tested(server, monkeypatch, tmp_path):
    isolate_bot(server, monkeypatch, tmp_path)
    monkeypatch.setattr(server, "query_smart_hybrid_llm", lambda *a, **k: ("<!DOCTYPE html><html><body>Hi</body></html>", "test"))
    result = server.run_team_bot_mission("coding", "build a website", speak_out=False)
    assert result["ok"] and result["htmlPreview"]
    assert (tmp_path / __import__('os').path.basename(result["savedPath"])).exists()
    assert "not been tested" in server.STATE["reply"]


def test_cancel_during_model_call_is_not_success(server, monkeypatch, tmp_path):
    isolate_bot(server, monkeypatch, tmp_path)
    def llm(*args, **kwargs):
        server.BOT_CANCEL.add("research")
        return "answer", "test"
    monkeypatch.setattr(server, "query_smart_hybrid_llm", llm)
    result = server.run_team_bot_mission("research", "Investigate", speak_out=False)
    assert result.get("cancelled") and not result["ok"]
    assert server.BOT_PROGRESS["research"]["stage"] == "Cancelled"
    assert server.BOT_PROGRESS["research"]["pct"] == 0


def test_no_model_response_is_failure(server, monkeypatch, tmp_path):
    isolate_bot(server, monkeypatch, tmp_path)
    monkeypatch.setattr(server, "query_smart_hybrid_llm", lambda *a, **k: ("Configure a key", "HYBRID READY"))
    result = server.run_team_bot_mission("research", "Investigate", speak_out=False)
    assert not result["ok"] and "No AI provider" in result["error"]
    assert server.BOT_PROGRESS["research"]["stage"] == "Failed"


def test_image_url_is_not_reported_as_rendered(server, monkeypatch, tmp_path):
    isolate_bot(server, monkeypatch, tmp_path)
    monkeypatch.setattr(server, "query_smart_hybrid_llm", lambda *a, **k: ("Configure a key", "HYBRID READY"))
    result = server.run_team_bot_mission("image", "red fox", speak_out=False)
    assert result["ok"] and result["imageVerified"] is False
    assert "red%20fox" in result["imageUrl"] and "Configure" not in result["imageUrl"]
    assert "not yet been verified" in result["reply"]


def test_workflow_stops_on_failed_step(client, auth, server, monkeypatch):
    calls = []
    def run(team, *args, **kwargs):
        calls.append(team)
        return {"ok": False, "error": "model unavailable"}
    monkeypatch.setattr(server, "run_team_bot_mission", run)
    result = client.post("/api/workflow_run", headers=auth, json={"goal": "test", "steps": ["research", "coding"]}).json()
    assert not result["ok"] and calls == ["research"]
    assert result["steps"][0]["output"] == "model unavailable"
    assert not result["steps"][0]["ok"]


def test_invalid_workflow_is_rejected(client, auth):
    result = client.post("/api/workflow_run", headers=auth, json={"steps": [{}]})
    assert result.status_code == 400 and not result.json()["ok"]


def test_failed_mission_report_is_not_standby(server, monkeypatch, tmp_path):
    isolate_bot(server, monkeypatch, tmp_path)
    server.BOT_PROGRESS["research"]["stage"] = "Failed"
    assert "ORACLE failed" in server.report_bot_progress()


def test_failed_save_does_not_claim_saved(server, monkeypatch, tmp_path):
    isolate_bot(server, monkeypatch, tmp_path)
    monkeypatch.setattr(server, "CREATIONS_DIR", str(tmp_path / "missing"))
    monkeypatch.setattr(server, "query_smart_hybrid_llm", lambda *a, **k: ("<!DOCTYPE html><html></html>", "test"))
    result = server.run_team_bot_mission("coding", "build a website", speak_out=False)
    assert result["ok"] and not result["savedPath"]
    assert "saving failed" in result["warning"]


def test_shutdown_never_kills_other_python_processes():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "hud_app" / "main.js").read_text(encoding="utf-8")
    assert "taskkill /F /T /IM pythonw.exe" not in source
    assert "taskkill /F /T /IM python.exe" not in source


def test_public_generated_preview_has_sandbox(client):
    response = client.get('/studio')
    policy = response.headers['content-security-policy']
    assert 'sandbox allow-scripts' in policy
    assert 'allow-same-origin' not in policy
    assert "connect-src 'none'" in policy


def test_legacy_cli_gives_supported_startup_instructions():
    import subprocess
    import sys
    from pathlib import Path
    result = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / 'core' / 'main.py')],
                            capture_output=True, text=True, timeout=10)
    assert result.returncode == 2
    assert 'Start_Jarvis.bat' in result.stderr and 'core/server.py' in result.stderr


def test_studio_failed_generation_does_not_overwrite_project(monkeypatch, tmp_path):
    from agents import studio_server as studio
    monkeypatch.setattr(studio, 'CREATIONS_DIR', str(tmp_path))
    monkeypatch.setattr(studio, 'PROJECTS', {'existing': {'code': '<html>old</html>', 'history': [], 'path': 'old.html'}})
    monkeypatch.setattr(studio, 'call_hybrid_coder', lambda *a, **k: ('', 'Fallback'))
    result = studio.build_or_iterate({'projectId': 'existing', 'prompt': 'change it'})
    import json
    assert result.status_code == 503 and not json.loads(result.body)['ok']
    assert studio.PROJECTS['existing']['code'] == '<html>old</html>'
    assert not list(tmp_path.iterdir())


def test_studio_saves_only_complete_html(monkeypatch, tmp_path):
    from agents import studio_server as studio
    monkeypatch.setattr(studio, 'CREATIONS_DIR', str(tmp_path))
    monkeypatch.setattr(studio, 'PROJECTS', {})
    monkeypatch.setattr(studio, 'call_hybrid_coder', lambda *a, **k: ('not a page', 'test'))
    assert studio.build_or_iterate({'projectId': 'test', 'prompt': 'build'}).status_code == 502
    assert studio.PROJECTS == {}
    monkeypatch.setattr(studio, 'call_hybrid_coder', lambda *a, **k: ('<html><body>OK</body></html>', 'test'))
    import json
    result = studio.build_or_iterate({'projectId': 'test', 'prompt': 'build'})
    data = json.loads(result.body)
    assert data['ok'] and 'not been tested' in data['logs'][-1]
    assert (tmp_path / __import__('os').path.basename(data['savedTo'])).read_text() == data['code']


def test_studio_save_error_preserves_project(monkeypatch, tmp_path):
    from agents import studio_server as studio
    monkeypatch.setattr(studio, 'CREATIONS_DIR', str(tmp_path / 'missing'))
    monkeypatch.setattr(studio, 'PROJECTS', {})
    monkeypatch.setattr(studio, 'call_hybrid_coder', lambda *a, **k: ('<html></html>', 'test'))
    result = studio.build_or_iterate({'projectId': 'test', 'prompt': 'build'})
    assert result.status_code == 500 and not studio.PROJECTS


def test_workflow_does_not_count_steering_as_completed(client, auth, server, monkeypatch):
    monkeypatch.setattr(server, "run_team_bot_mission", lambda *a, **k: {"ok": True, "steered": True})
    data = client.post("/api/workflow_run", headers=auth, json={"goal": "test", "steps": ["research"]}).json()
    assert not data["ok"] and not data["steps"][0]["ok"]
    assert "busy" in data["steps"][0]["output"]


def test_windows_launcher_does_not_mutate_dependencies_on_every_boot():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "Start_Jarvis.bat").read_text(encoding="utf-8")
    assert '-m pip install telethon' not in source
    assert '-c "import telethon"' in source


def test_workflow_does_not_steer_busy_bot(client, auth, server, monkeypatch):
    monkeypatch.setitem(server.BOT_PROGRESS['research'], 'busy', True)
    calls = []
    monkeypatch.setattr(server, 'run_team_bot_mission', lambda *a, **k: calls.append(a))
    result = client.post('/api/workflow_run', headers=auth, json={'goal': 'test', 'steps': ['research']}).json()
    assert not result['ok'] and not calls
    assert 'busy' in result['steps'][0]['output']


def test_windows_launcher_escapes_ampersands_in_messages():
    from pathlib import Path
    lines = (Path(__file__).resolve().parents[1] / 'Start_Jarvis.bat').read_text(encoding='utf-8').splitlines()
    for line in lines:
        if line.lower().startswith(('echo ', 'title ')):
            import re
            assert not re.search(r'(?<!\^)&', line), line


def test_cold_start_preflight_does_not_report_stopped_core_as_failure(monkeypatch):
    from core import diagnostics
    monkeypatch.setattr(diagnostics, '_port_state', lambda port: False)
    preflight = diagnostics.check_ports(core_required=False)
    core = next(item for item in preflight if item['name'] == 'port:17780')
    assert core['ok'] and core['optional'] and 'before launch' in core['detail']
    running_check = next(item for item in diagnostics.check_ports() if item['name'] == 'port:17780')
    assert not running_check['ok'] and not running_check['optional']


def test_launcher_uses_preflight_for_both_doctor_calls():
    from pathlib import Path
    lines = (Path(__file__).resolve().parents[1] / 'Start_Jarvis.bat').read_text(encoding='utf-8').splitlines()
    calls = [line for line in lines if 'doctor.py" --' in line]
    assert len(calls) == 2 and all('--preflight' in line for line in calls)
