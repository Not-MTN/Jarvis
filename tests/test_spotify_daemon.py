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


def test_smtc_snapshot_cache_freshness():
    daemon = _daemon()
    assert daemon._fresh_smtc_snapshot() is None
    snap = {"title": "Song", "artist": "Artist", "playing": True,
            "position": 3.0, "duration": 200.0}
    daemon.smtc_snapshot = snap
    daemon.smtc_snapshot_ts = daemon.time.time()
    assert daemon._fresh_smtc_snapshot() == snap
    daemon.smtc_snapshot_ts -= 60  # stale snapshots must not be shown as live
    assert daemon._fresh_smtc_snapshot() is None


def test_smtc_timeout_only_when_worker_stops_completing():
    daemon = _daemon()
    if not daemon.IS_WINDOWS:
        daemon.HAS_WINSDK = True  # exercise the logic off-Windows
    now = daemon.time.time()
    daemon.smtc_last_completed_ts = now
    daemon.smtc_last_attempt_ts = now
    assert daemon._smtc_timed_out() is False
    daemon.smtc_last_completed_ts = 0.0
    daemon.smtc_last_attempt_ts = now - 60
    assert daemon._smtc_timed_out() is True


def test_status_carries_smtc_diagnostics():
    daemon = _daemon()
    status = daemon.canonical_status(state="waiting", reason="smtc_timeout")
    assert status["smtcPhase"] == daemon.smtc_last_phase
    assert status["smtcSnapshotAgeMs"] == -1  # no snapshot taken yet
    assert status["smtcReadAgeMs"] == -1


def test_smtc_worker_not_started_without_windows_winsdk():
    daemon = _daemon()
    daemon.ensure_smtc_worker()
    if not (daemon.IS_WINDOWS and daemon.HAS_WINSDK):
        assert daemon.smtc_worker_started is False
