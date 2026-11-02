"""Plan memory: successful agent runs become instantly replayable plans."""

import json
import os

import pytest


@pytest.fixture()
def plans(tmp_path, monkeypatch):
    from core import plan_memory
    monkeypatch.setattr(plan_memory, "PLAN_FILE", str(tmp_path / "plans.json"))
    plan_memory.reset_cache()
    yield plan_memory
    plan_memory.reset_cache()


def test_signature_is_order_and_filler_insensitive(plans):
    a = plans.signature("check the system status")
    b = plans.signature("please check system status")
    assert a == b
    assert plans.signature("check the disk") != a


def test_overlap_matches_meaningful_words(plans):
    assert plans.overlap("check the system status", "check system status") == 1.0
    assert plans.overlap("find my notes", "check the disk") == 0.0


def test_remember_and_recall_roundtrip(plans):
    steps = [{"tool": "system_info", "args": {}, "ok": True, "observation": "{}"}]
    stored = plans.remember("check the system status", steps)
    assert stored["stored"] is True and stored["steps"] == 1
    hit = plans.recall("check system status")
    assert hit["steps"][0]["tool"] == "system_info"
    assert hit["score"] >= 0.72
    assert plans.stats()["plans"] == 1


def test_failed_runs_and_confirmations_are_not_stored(plans):
    assert plans.remember("write a note", [{"tool": "write_text_file", "ok": False}])["stored"] is False
    assert plans.remember("write a note", [{"tool": "write_text_file", "needsConfirm": True}])["stored"] is False
    assert plans.remember("check disk", [], ok=True)["stored"] is False


def test_identical_goal_updates_instead_of_duplicating(plans):
    step = [{"tool": "disk_usage", "args": {}, "ok": True}]
    plans.remember("check the disk", step)
    plans.remember("check disk", step)
    assert plans.stats()["plans"] == 1
    assert plans.list_plans()[0]["uses"] == 2


def test_forget_and_clear(plans):
    plans.remember("check the disk", [{"tool": "disk_usage", "args": {}, "ok": True}])
    plan_id = plans.list_plans()[0]["id"]
    assert plans.forget(plan_id) is True
    assert plans.list_plans() == []
    plans.remember("check the disk", [{"tool": "disk_usage", "args": {}, "ok": True}])
    assert plans.clear() == 1


def test_persistence_across_cache_reset(plans):
    plans.remember("check the disk", [{"tool": "disk_usage", "args": {}, "ok": True}])
    plans.reset_cache()
    assert len(plans.list_plans()) == 1


def test_agent_replays_a_remembered_plan(plans, monkeypatch):
    from core import agent_loop
    first = agent_loop.run_agent("check the system status", mode="rules")
    assert first["ok"] is True and "reusedPlan" not in first
    from core import plan_memory as pm
    calls = []
    real_execute = agent_loop.execute

    def spy(name, args=None, ctx=None, confirmed=False):
        calls.append(name)
        return real_execute(name, args, ctx=ctx, confirmed=confirmed)

    monkeypatch.setattr(agent_loop, "execute", spy)
    second = agent_loop.run_agent("check system status", mode="rules")
    assert second["ok"] is True
    assert second["backend"] == "memory"
    assert second["reusedPlan"]
    assert calls == ["system_info"]


def test_stale_plan_falls_back_to_reasoning(plans, monkeypatch):
    from core import agent_loop
    plans.remember("read the file notes.md",
                   [{"tool": "read_text_file", "args": {"path": "/nope/missing.md"}, "ok": True}])
    result = agent_loop.run_agent("read the file notes.md", mode="rules")
    assert result["backend"] != "memory", result
    assert result["ok"] is False or result["steps"]


def test_plan_memory_endpoints(client, auth):
    data = client.get("/api/memory/plans", headers=auth).json()
    assert data["ok"] is True and "stats" in data
    bad = client.post("/api/memory/plans/forget", json={"all": True}, headers=auth)
    assert bad.status_code == 400
    ok = client.post("/api/memory/plans/forget", json={"all": True, "confirm": "FORGET"},
                     headers=auth).json()
    assert ok["ok"] is True
