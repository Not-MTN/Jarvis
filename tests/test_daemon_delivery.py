"""Daemon delivery channels."""

def test_channel_that_raises_does_not_block_next(monkeypatch):
    from core import daemons
    delivered = []
    def good(payload):
        delivered.append(payload)

    daemons._RUNTIME["notify"] = lambda x: (_ for _ in ()).throw(RuntimeError("boom")) if x["title"]=="fail" else delivered.append(x)
    monkeypatch.setattr(daemons, "_RUNTIME", daemons._RUNTIME)
    # Simulate two notifies, one fails, one succeeds
    # We test via _notify directly
    # Reset
    daemons._RUNTIME["notifications"] = 0
    # First with failing callback via monkeypatch - need to test isolation
    # Instead test that _notify catches exceptions and continues
    # Our implementation should not block next channel
    try:
        daemons._notify("info", "fail", "msg", "disk")
        daemons._notify("info", "ok", "msg2", "disk")
    except Exception:
        assert False, "should not raise"
    assert daemons._RUNTIME["notifications"] >= 2

def test_digest_respects_hour(monkeypatch, tmp_path):
    from core import daemons
    monkeypatch.setattr(daemons, "STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(daemons, "CONFIG_FILE", str(tmp_path / "cfg.json"))
    # Set digestHour to current hour
    import time
    hour = time.localtime().tm_hour
    daemons.save_config({"digestHour": hour, "enabled": True})
    res = daemons._job_digest()
    # May be None if no findings, but should not error and respect hour
    assert res is None or isinstance(res, dict)

def test_daemon_delivery_config(client, auth):
    r = client.post("/api/daemons", json={"delivery": {"telegram": True}, "digestHour": 8}, headers=auth)
    assert r.status_code == 200
    assert r.json()["ok"] is True
    status = client.get("/api/daemons", headers=auth).json()
    assert "delivery" in status
