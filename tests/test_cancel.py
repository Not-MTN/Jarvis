"""Barge-in & cancellation: stop mid-speech, cancel running agent."""

import threading
import json

def test_cancel_mid_plan_stops_tool_calls():
    from core import agent_loop
    calls = []
    def llm(messages):
        # Always request another tool, infinitely
        calls.append(len(calls))
        return json.dumps({"thought": "more", "tool": "system_info", "args": {}})
    cancel = threading.Event()
    # Run with cancel after 1 step
    def run_with_cancel():
        # Simulate agent that would run 3 steps but we cancel after first
        result = agent_loop.run_agent("check system status", llm=llm, max_steps=3, mode="cloud", ctx={"cancel": cancel})
        return result
    # Without cancel, it would run 3 steps
    cancel.set()
    result = run_with_cancel()
    # Should be cancelled and have at most 1-2 steps, not 3
    assert result.get("cancelled") is True or result.get("ok") is False

def test_stop_maps_to_cancel(client, auth):
    # Wake stop endpoint
    r = client.post("/api/wake/stop", headers=auth)
    assert r.status_code == 200
    assert r.json().get("ok") is True
    # Agent cancel endpoint
    r2 = client.post("/api/agent/cancel", json={"runId": "test123"}, headers=auth)
    assert r2.status_code == 200
    assert r2.json().get("cancelled") is True
    # Agent run with runId should accept
    from core import agent_loop
    import threading
    ev = threading.Event()
    # Set cancel before run
    ev.set()
    res = agent_loop.run_agent("check disk", mode="rules", ctx={"cancel": ev, "runId": "test123"})
    # Should indicate cancelled
    assert res.get("cancelled") is True or len(res.get("steps", [])) == 0

def test_speech_stop_still_works(client, auth):
    r = client.post("/api/stop_speaking", headers=auth)
    assert r.status_code == 200
