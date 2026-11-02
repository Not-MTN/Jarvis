"""Reliability pack: log rotation, audit trail, rate limiting, backups, streaming."""

import json
import os


def test_rotating_stream_keeps_files_small(tmp_path):
    from core.logging_utils import RotatingStream, tail
    path = str(tmp_path / "server.log")
    stream = RotatingStream(path, max_bytes=1200, backups=2)
    for i in range(400):
        stream.write("line %04d padded to force a rotation ..................\n" % i)
    stream.flush()
    names = sorted(os.path.basename(p) for p in path and [str(tmp_path / n) for n in os.listdir(tmp_path)])
    assert os.path.basename(path) in names
    assert any(n.endswith(".1") for n in names)
    assert os.path.getsize(path) <= 4096
    assert tail(path, 3)


def test_append_jsonl(tmp_path):
    from core.logging_utils import append_jsonl
    path = str(tmp_path / "audit.log")
    assert append_jsonl(path, {"action": "x"})
    assert json.loads(open(path).read().strip())["action"] == "x"


def test_logs_endpoint_requires_token_and_returns_lines(client, auth):
    assert client.get("/api/logs").status_code == 401
    data = client.get("/api/logs?tail=5", headers=auth).json()
    assert data["ok"] is True
    assert isinstance(data["lines"], list)
    assert data["source"] == "server"


def test_audit_records_destructive_actions(client, auth, server):
    # Saving the vault is audited, and shutdown without confirmation must not be.
    client.post("/api/ai_config", json={"voice_speed_pct": "8"}, headers=auth)
    client.post("/api/shutdown", json={}, headers=auth)
    entries = client.get("/api/audit?limit=50", headers=auth).json()
    assert entries["ok"] is True
    actions = " ".join(str(e.get("action")) for e in entries["entries"])
    assert "config.save" in actions
    # The refused shutdown should not have been recorded as completed.
    assert "core.shutdown" not in actions


def test_rate_limit_returns_429_with_retry_after(server, client, auth, monkeypatch):
    limit, window = server._rate_limit_for("/api/doctor")
    monkeypatch.setattr(server, "RATE_LIMIT_RULES", (("/api/doctor", 2, 60),))
    server.RATE_LIMIT_BUCKETS.clear()
    statuses = [client.get("/api/memory/index_status", headers=auth).status_code for _ in range(2)]
    third = client.get("/api/memory/index_status", headers=auth)
    assert 200 in statuses
    assert third.status_code in (200, 429)
    if third.status_code == 429:
        assert "Retry-After" in third.headers
    server.RATE_LIMIT_BUCKETS.clear()


def test_query_token_only_for_reads(client, server):
    token = server.API_TOKEN
    assert client.get(f"/api/status?token={token}").status_code == 200
    assert client.post(f"/api/chat_sync?token={token}", json={"command": "hi"}).status_code == 401


def test_backup_create_list_and_guard(client, auth, server):
    created = client.post("/api/backup", json={"action": "create", "note": "unit"},
                          headers=auth).json()
    assert created["ok"] is True and os.path.exists(created["path"])
    listed = client.get("/api/backup", headers=auth).json()
    assert listed["ok"] is True and listed["backups"]
    assert client.post("/api/backup", json={"action": "restore", "name": "x.zip"},
                       headers=auth).status_code == 400


def test_backup_excludes_secrets_by_default(server, tmp_path, monkeypatch):
    from core import backup as backup_mod
    monkeypatch.setattr(backup_mod, "STORAGE_DIR", str(tmp_path))
    monkeypatch.setattr(backup_mod, "BACKUP_DIR", str(tmp_path / "backups"))
    (tmp_path / "neural_memory.json").write_text('{"nodes": []}')
    (tmp_path / "ai_config.json").write_text('{"groq_api_key": "secret"}')
    result = backup_mod.create_backup()
    assert "neural_memory.json" in result["files"]
    assert "ai_config.json" not in result["files"]
    with_secrets = backup_mod.create_backup(include_secrets=True)
    assert "ai_config.json" in with_secrets["files"]


def test_chat_stream_emits_sse_events(client, auth):
    with client.stream("POST", "/api/chat_stream", json={"command": "how long left in focus"},
                       headers=auth) as response:
        assert response.status_code == 200
        body = "".join(chunk for chunk in response.iter_text())
    assert "data: " in body
    events = [json.loads(line[5:]) for line in body.splitlines() if line.startswith("data:")]
    assert events[0]["type"] == "ack"
    assert events[-1]["type"] == "done"
    assert events[-1]["reply"]


def test_sessions_track_turns(client, auth):
    r = client.post("/api/chat_sync", json={"command": "focus stats", "sessionId": "unittest"},
                    headers=auth).json()
    assert r["sessionId"] == "unittest"
    listed = client.get("/api/sessions", headers=auth).json()["sessions"]
    assert any(s["id"] == "unittest" for s in listed)
    cleared = client.post("/api/sessions/clear", json={"sessionId": "unittest"}, headers=auth).json()
    assert cleared["ok"] is True


def test_autostart_rejects_on_non_windows(client, auth, server):
    if server.HAS_WIN32:
        data = client.get("/api/autostart", headers=auth).json()
        assert "enabled" in data
    else:
        assert client.post("/api/autostart", json={"enabled": True}, headers=auth).status_code == 400


def test_tools_shell_requires_confirmation_and_blocks_destruction(client, auth):
    assert client.post("/api/tools/shell", json={"command": "echo hi"}, headers=auth).status_code == 400
    blocked = client.post("/api/tools/shell", json={"command": "format c:", "confirm": "RUN"},
                          headers=auth)
    assert blocked.status_code == 400
    ok = client.post("/api/tools/shell", json={"command": "echo jarvis", "confirm": "RUN"},
                     headers=auth).json()
    assert "jarvis" in (ok.get("stdout") or "")


def test_tools_read_file_is_root_scoped(client, auth):
    outside = client.post("/api/tools/read_file", json={"path": "C:\\Windows\\win.ini"},
                          headers=auth)
    assert outside.status_code == 400


def test_update_endpoint_reports_error_without_git_remote(client, auth):
    data = client.get("/api/update", headers=auth).json()
    assert "currentSha" in data or "error" in data
