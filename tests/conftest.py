"""Shared pytest fixtures for the J.A.R.V.I.S. core test suite.

The tests exercise `core/server.py` in-process through FastAPI's TestClient, so
they never open ports, never spawn subprocesses and never touch the network.
"""

import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


@pytest.fixture(scope="session")
def server():
    import core.server as server_module
    return server_module


@pytest.fixture(scope="session")
def client(server):
    from fastapi.testclient import TestClient
    return TestClient(server.api)


@pytest.fixture(scope="session")
def auth(server):
    return {"X-Jarvis-Token": server.API_TOKEN}


@pytest.fixture()
def clean_focus(server):
    """Leave the focus subsystem in standby before and after each test."""
    server.control_focus_timer("stop")
    yield
    server.control_focus_timer("stop")


@pytest.fixture(autouse=True)
def _isolate_runtime_state(tmp_path, monkeypatch):
    """Keep remembered plans, notes, reminders and person entries out of real storage."""
    from core import plan_memory, notes_reminders, persons
    monkeypatch.setattr(plan_memory, "PLAN_FILE", str(tmp_path / "plan_memory.json"))
    monkeypatch.setattr(notes_reminders, "NOTES_FILE", str(tmp_path / "notes.json"))
    monkeypatch.setattr(notes_reminders, "REMINDERS_FILE", str(tmp_path / "reminders.json"))
    monkeypatch.setattr(persons, "PERSONS_FILE", str(tmp_path / "persons.json"))
    plan_memory.reset_cache()
    notes_reminders.reset_cache()
    persons.reset_cache()
    yield
    plan_memory.reset_cache()
    notes_reminders.reset_cache()
    persons.reset_cache()
