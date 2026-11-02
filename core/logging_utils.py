"""
J.A.R.V.I.S. OS - log plumbing
==============================
`RotatingStream` keeps `storage\\server_debug.log` (and any other Jarvis log)
from growing without limit. It is a drop-in replacement for the raw file object
that `core/server.py` assigns to `sys.stdout`, so every existing `print()` and
`log_msg()` call keeps working while the file rotates itself.

Also provides `tail()` for the `/api/logs` endpoint and `append_jsonl()` used by
the audit trail.
"""

import os
import json
import time
import threading


class RotatingStream:
    """Minimal text stream that renames itself once it passes `max_bytes`."""

    def __init__(self, path, max_bytes=5 * 1024 * 1024, backups=3, encoding="utf-8"):
        self.path = path
        self.max_bytes = int(max_bytes)
        self.backups = max(1, int(backups))
        self.encoding = encoding
        self._lock = threading.Lock()
        self._handle = None
        self._open()

    # -- internals ---------------------------------------------------------
    def _open(self):
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        self._handle = open(self.path, "a", encoding=self.encoding, buffering=1)

    def _rotate(self):
        try:
            self._handle.close()
        except Exception:
            pass
        try:
            for index in range(self.backups - 1, 0, -1):
                src = "%s.%d" % (self.path, index)
                dst = "%s.%d" % (self.path, index + 1)
                if os.path.exists(src):
                    os.replace(src, dst)
            if os.path.exists(self.path):
                os.replace(self.path, self.path + ".1")
        except Exception:
            pass
        self._open()

    def _should_rotate(self):
        try:
            return self._handle.tell() >= self.max_bytes
        except Exception:
            try:
                return os.path.getsize(self.path) >= self.max_bytes
            except Exception:
                return False

    # -- file-like API -----------------------------------------------------
    def write(self, data):
        if data is None:
            return 0
        text = data if isinstance(data, str) else str(data)
        with self._lock:
            try:
                if self._should_rotate():
                    self._rotate()
                self._handle.write(text)
                self._handle.flush()
            except Exception:
                pass
        return len(text)

    def flush(self):
        with self._lock:
            try:
                self._handle.flush()
            except Exception:
                pass

    def close(self):
        with self._lock:
            try:
                self._handle.close()
            except Exception:
                pass

    def fileno(self):
        return self._handle.fileno()

    def isatty(self):
        return False

    def writable(self):
        return True

    @property
    def encoding_name(self):
        return self.encoding


def tail(path, lines=200, max_chars=200_000):
    """Return the last `lines` lines of a text file without loading all of it."""
    lines = max(1, min(int(lines or 200), 2000))
    try:
        size = os.path.getsize(path)
    except Exception:
        return []
    read_bytes = min(size, max_chars)
    try:
        with open(path, "rb") as handle:
            handle.seek(max(0, size - read_bytes))
            chunk = handle.read().decode("utf-8", "replace")
    except Exception:
        return []
    out = chunk.splitlines()[-lines:]
    return out


def append_jsonl(path, record: dict, max_bytes=2 * 1024 * 1024, backups=2):
    """Append one JSON object per line, rotating the file when it gets large."""
    try:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        try:
            if os.path.getsize(path) >= max_bytes:
                for index in range(backups - 1, 0, -1):
                    src = "%s.%d" % (path, index)
                    if os.path.exists(src):
                        os.replace(src, "%s.%d" % (path, index + 1))
                if os.path.exists(path):
                    os.replace(path, path + ".1")
        except Exception:
            pass
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        return True
    except Exception:
        return False


def utc_stamp():
    return time.strftime("%Y-%m-%dT%H:%M:%S")
