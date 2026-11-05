"""Spotify daemon: status contract and Windows-only detection guards.

The daemon is imported (never run) so these tests exercise its pure status
shape and the non-Windows behaviour without touching real media sessions.
"""

import asyncio
import importlib.util
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_spec = importlib.util.spec_from_file_location(
    "spotify_daemon", os.path.join(ROOT, "services", "spotify", "spotify_daemon.py"))


def _daemon():
    module = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(module)
    return module


def test_canonical_status_carries_daemon_version_and_pid():
    daemon = _daemon()
    status = daemon.canonical_status(state="waiting", reason="waiting_for_spotify")
    assert status["daemonVersion"] == daemon.DAEMON_VERSION >= 3
    assert status["daemonPid"] == os.getpid()
    assert status["connected"] is True


def test_session_lookup_needs_winsdk():
    daemon = _daemon()
    if daemon.HAS_WINSDK:
        return  # Windows with winsdk: a real session manager is consulted.
    assert asyncio.run(daemon.get_spotify_session()) is None


def test_smtc_thread_read_is_safe_without_winsdk():
    daemon = _daemon()
    if daemon.HAS_WINSDK:
        return  # Windows with winsdk: reads a real media session instead.
    # The STA-thread reader must degrade to None, never raise or hang.
    assert daemon._read_smtc_sync() is None
