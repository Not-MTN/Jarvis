"""Metrics page: aggregates, latency, plan hit."""

def test_aggregates_computed_from_seeded_buffer(tmp_path, monkeypatch):
    from core import metrics
    monkeypatch.setattr(metrics, "METRICS_FILE", str(tmp_path / "metrics.json"))
    metrics.reset_cache()
    metrics.clear()
    metrics.record_tool("system_info", 120, True)
    metrics.record_tool("system_info", 200, True)
    metrics.record_tool("shell", 500, False)
    metrics.record_tool("web_search", 80, True)
    metrics.record_agent("rules", True, 1)
    metrics.record_plan_hit(True)
    agg = metrics.aggregates(window="24h")
    assert agg["toolStats"]["system_info"]["count"] == 2
    assert agg["toolStats"]["system_info"]["avgMs"] == 160
    assert agg["toolStats"]["shell"]["successPct"] == 0
    assert agg["slowestTools"][0]["tool"] == "shell"

def test_empty_window_returns_zeros(tmp_path, monkeypatch):
    from core import metrics
    monkeypatch.setattr(metrics, "METRICS_FILE", str(tmp_path / "empty.json"))
    metrics.reset_cache()
    metrics.clear()
    agg = metrics.aggregates(window="24h")
    assert agg["totalEvents"] == 0
    assert agg["planHitRate"] == 0
    assert agg["slowestTools"] == []

def test_endpoint_requires_token(client, auth, tmp_path, monkeypatch):
    from core import metrics
    monkeypatch.setattr(metrics, "METRICS_FILE", str(tmp_path / "m2.json"))
    metrics.reset_cache()
    metrics.record_tool("system_info", 100, True)
    assert client.get("/api/metrics").status_code == 401
    data = client.get("/api/metrics?window=24h", headers=auth).json()
    assert data["ok"] is True
    assert "toolStats" in data
    assert "sparkline" in data
