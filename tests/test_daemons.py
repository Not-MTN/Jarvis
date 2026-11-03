"""Proactive daemons: quiet hours, cooldowns, due-scheduling, endpoints."""

import os
import time

import pytest


@pytest.fixture()
def dam(tmp_path, monkeypatch):
    from core import daemons
    monkeypatch.setattr(daemons, "CONFIG_FILE", str(tmp_path / "daemons.json"))
    monkeypatch.setattr(daemons, "STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(daemons, "BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.setattr(daemons, "ROOT_DIR", str(tmp_path))
    dam = daemons
    dam._RUNTIME["notify"] = None
    yield dam
    dam._RUNTIME["notify"] = None


def _hour(h):
    return time.struct_time((2026, 11, 2, h, 0, 0, 0, 306, 0))


def test_config_defaults_and_roundtrip(dam):
    cfg = dam.load_config()
    assert cfg["enabled"] is True and cfg["intervalMin"] == 15
    saved = dam.save_config({"intervalMin": 5, "quietStart": 22, "quietEnd": 7,
                             "jobs": {"disk": False}})
    assert saved["intervalMin"] == 5
    assert dam.load_config()["jobs"]["disk"] is False
    assert dam.save_config({"intervalMin": 5000})["intervalMin"] == 240


def test_quiet_hours_wraps_midnight(dam):
    dam.save_config({"quietStart": 23, "quietEnd": 8})
    assert dam.in_quiet_hours(now=_hour(23)) is True
    assert dam.in_quiet_hours(now=_hour(3)) is True
    assert dam.in_quiet_hours(now=_hour(7)) is True
    assert dam.in_quiet_hours(now=_hour(8)) is False
    assert dam.in_quiet_hours(now=_hour(15)) is False
    dam.save_config({"quietStart": 9, "quietEnd": 17})
    assert dam.in_quiet_hours(now=_hour(12)) is True
    assert dam.in_quiet_hours(now=_hour(18)) is False


def test_disk_and_backup_jobs_react_to_local_state(dam, monkeypatch):
    dam._job_disk = lambda: {"level": "warning", "title": "Disk", "message": "low"}
    assert dam.JOBS["backup"]["run"]() is None  # no backups dir -> silent
    os.makedirs(dam.BACKUP_DIR, exist_ok=True)
    assert "No backups" in dam.JOBS["backup"]["run"]()["title"]
    old = os.path.join(dam.BACKUP_DIR, "old.zip")
    open(old, "wb").write(b"x")
    os.utime(old, (time.time() - 40 * 3600,) * 2)
    finding = dam.JOBS["backup"]["run"]()
    assert finding and finding["level"] == "info"


def test_run_job_notifies_once_then_respects_cooldown(dam, monkeypatch):
    captured = []
    dam._RUNTIME["notify"] = lambda payload: captured.append(payload)
    dam.save_config({"quietStart": 0, "quietEnd": 0, "cooldownHours": 6})
    monkeypatch.setitem(dam.JOBS["disk"], "run",
                        lambda: {"level": "warning", "title": "Disk low", "message": "9 GB"})
    first = dam.run_job("disk")
    assert first["announced"] is True
    assert captured and captured[0]["title"] == "Disk low"
    second = dam.run_job("disk")
    assert second["announced"] is False and len(captured) == 1


def test_quiet_hours_defer_instead_of_notifying(dam, monkeypatch):
    captured = []
    dam._RUNTIME["notify"] = lambda payload: captured.append(payload)
    # Freeze local hour inside the configured window; the old test depended on
    # the wall-clock hour and failed after 23:00.
    monkeypatch.setattr(dam.time, "localtime", lambda *_args, **_kwargs: _hour(12))
    dam.save_config({"quietStart": 0, "quietEnd": 23, "cooldownHours": 0})
    monkeypatch.setitem(dam.JOBS["disk"], "run",
                        lambda: {"level": "info", "title": "Disk low", "message": "9 GB"})
    result = dam.run_job("disk")
    assert result["quiet"] is True and result["announced"] is False
    assert captured == []
    assert dam.status()["deferred"] == 1
    flushed = dam.flush_deferred()
    assert flushed["flushed"] == 1
    assert captured[0]["deferred"] is True


def test_due_scheduling_honours_interval_and_switches(dam):
    cfg = dam.save_config({"intervalMin": 15, "jobs": {"disk": False}})
    state = {"lastRun": {}}
    now = time.time()
    assert dam._due(cfg, "disk", state, now=now) is False  # disabled
    cfg = dam.save_config({"jobs": {"disk": True}})
    assert dam._due(cfg, "disk", state, now=now) is True
    state["lastRun"]["disk"] = now
    assert dam._due(cfg, "disk", state, now=now + 60) is False
    assert dam._due(cfg, "disk", state, now=now + 31 * 60) is True
    cfg = dam.save_config({"enabled": False})
    assert dam._due(cfg, "disk", state, now=now + 9999) is False


def test_tick_runs_due_jobs_and_reports(dam, monkeypatch):
    dam.save_config({"quietStart": 0, "quietEnd": 0})
    ran = []
    monkeypatch.setattr(dam, "run_job", lambda job_id, force=True: ran.append(job_id) or {"ok": True})
    monkeypatch.setattr(dam, "load_state", lambda: {"lastRun": {}})
    result = dam.tick()
    assert set(result["ran"]) == set(dam.JOBS)
    assert set(ran) == set(dam.JOBS)


def test_status_shape(dam):
    st = dam.status()
    assert st["jobs"] and {"id", "title", "enabled", "everyMin"} <= set(st["jobs"][0])
    assert st["quietNow"] in (True, False)


def test_daemon_endpoints(client, auth):
    st = client.get("/api/daemons", headers=auth).json()
    assert st["ok"] is True and st["jobs"]
    assert client.get("/api/daemons").status_code == 401
    bad = client.post("/api/daemons/run", json={"job": "nope"}, headers=auth)
    assert bad.status_code == 400
    ran = client.post("/api/daemons/run", json={"job": "internet"}, headers=auth).json()
    assert ran["ok"] is True and ran["job"] == "internet"
    cfg = client.post("/api/daemons", json={"intervalMin": 20}, headers=auth).json()
    assert cfg["config"]["intervalMin"] == 20
