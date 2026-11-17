"""
J.A.R.V.I.S. OS - Desktop notifications
========================================
Show desktop notifications and schedule reminders.

Jarvis can:
  * Show a notification ("remind me to call Mom at 6pm")
  * Schedule a notification for later

Uses plyer if available (cross-platform), falls back to Windows toast
via win10toast, or prints to console.
"""

import os
import time
import threading

from core.tool_registry import tool

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_SCHEDULED = []
_LOCK = threading.Lock()


def _show(title, message):
    """Show a desktop notification using the best available method."""
    # Try plyer (cross-platform)
    try:
        from plyer import notification
        notification.notify(title=title, message=message, app_name="J.A.R.V.I.S.", timeout=10)
        return True
    except Exception:
        pass
    # Try win10toast (Windows)
    try:
        from win10toast import ToastNotifier
        toaster = ToastNotifier()
        toaster.show_toast(title, message, icon_path=None, duration=10, threaded=True)
        return True
    except Exception:
        pass
    # Fallback: print
    print("[JARVIS NOTIFICATION] %s: %s" % (title, message))
    return True


def _scheduler_loop():
    while True:
        now = time.time()
        due = []
        with _LOCK:
            remaining = []
            for item in _SCHEDULED:
                if item["at"] <= now:
                    due.append(item)
                else:
                    remaining.append(item)
            _SCHEDULED[:] = remaining
        for item in due:
            _show(item["title"], item["message"])
        time.sleep(5)


_scheduler = threading.Thread(target=_scheduler_loop, daemon=True)
_scheduler.start()


@tool(name="notify_send", category="notify", permission="safe",
      description="Show a desktop notification.",
      parameters={"type": "object", "properties": {
          "title": {"type": "string", "description": "Notification title"},
          "message": {"type": "string", "description": "Notification message"}},
          "required": ["title", "message"]})
def notify_send(title, message):
    _show(title, message)
    return {"ok": True, "message": "Notification sent, sir."}


@tool(name="notify_schedule", category="notify", permission="safe",
      description="Schedule a desktop notification for later.",
      parameters={"type": "object", "properties": {
          "title": {"type": "string", "description": "Notification title"},
          "message": {"type": "string", "description": "Notification message"},
          "in_seconds": {"type": "number", "description": "Seconds from now to show"}},
          "required": ["title", "message", "in_seconds"]})
def notify_schedule(title, message, in_seconds):
    item = {
        "title": title,
        "message": message,
        "at": time.time() + float(in_seconds),
    }
    with _LOCK:
        _SCHEDULED.append(item)
    return {"ok": True, "at": item["at"],
            "message": "Notification scheduled for %.0f seconds from now, sir." % float(in_seconds)}
