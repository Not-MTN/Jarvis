"""
J.A.R.V.I.S. OS - Calendar integration
======================================
Google Calendar / Outlook integration via the connected Gmail app credentials.

Jarvis can:
  * Read today's agenda ("what's on my calendar?")
  * List upcoming events
  * Create events ("schedule a meeting tomorrow at 2pm")
  * Check free/busy ("am I free at 3pm?")

Credentials come from the connected Gmail app in Arena (same OAuth token).
"""

import json
import urllib.request
import urllib.error
import urllib.parse
import datetime

from core.tool_registry import tool

CALENDAR_BASE = "https://www.googleapis.com/calendar/v3/users/me"


def _calendar_request(method: str, path: str, payload: dict | None = None,
                      token: str | None = None) -> dict:
    """Make a Google Calendar API request using the connected Gmail app's credentials."""
    if token is None:
        try:
            from core.server import load_ai_config
            cfg = load_ai_config()
            token = cfg.get("gmail_access_token") or ""
        except Exception:
            token = ""
    if not token:
        return {"ok": False, "error": "calendar_not_connected",
                "message": "Calendar is not connected. Connect the Gmail app in Arena."}
    url = CALENDAR_BASE + path
    data = None
    headers = {"Authorization": f"Bearer {token}"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read()
            if not body:
                return {"ok": True}
            return {"ok": True, **json.loads(body.decode("utf-8"))}
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8")
        except Exception:
            body = str(e)
        return {"ok": False, "error": f"calendar_error_{e.code}", "message": body[:500]}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def _iso(dt: datetime.datetime) -> str:
    return dt.isoformat() + "Z"


@tool(name="calendar_today", category="calendar", permission="safe",
      description="List today's calendar events.",
      parameters={"type": "object", "properties": {
          "time_zone": {"type": "string", "description": "IANA time zone (default local)"}},
          "required": []})
def calendar_today(time_zone=""):
    now = datetime.datetime.utcnow()
    start = _iso(now.replace(hour=0, minute=0, second=0, microsecond=0))
    end = _iso(now.replace(hour=23, minute=59, second=59, microsecond=0))
    params = {
        "timeMin": start,
        "timeMax": end,
        "singleEvents": "true",
        "orderBy": "startTime",
        "maxResults": 50,
    }
    if time_zone:
        params["timeZone"] = time_zone
    qs = urllib.parse.urlencode(params)
    return _calendar_request("GET", f"/calendars/primary/events?{qs}")


@tool(name="calendar_list", category="calendar", permission="safe",
      description="List upcoming calendar events.",
      parameters={"type": "object", "properties": {
          "max_results": {"type": "integer", "description": "Max events (default 10)"},
          "days": {"type": "integer", "description": "Days ahead to look (default 7)"}},
          "required": []})
def calendar_list(max_results=10, days=7):
    now = datetime.datetime.utcnow()
    start = _iso(now)
    end = _iso(now + datetime.timedelta(days=int(days or 7)))
    params = {
        "timeMin": start,
        "timeMax": end,
        "singleEvents": "true",
        "orderBy": "startTime",
        "maxResults": int(max_results or 10),
    }
    qs = urllib.parse.urlencode(params)
    return _calendar_request("GET", f"/calendars/primary/events?{qs}")


@tool(name="calendar_freebusy", category="calendar", permission="safe",
      description="Check if a time slot is free or busy.",
      parameters={"type": "object", "properties": {
          "start": {"type": "string", "description": "ISO 8601 start time"},
          "end": {"type": "string", "description": "ISO 8601 end time"}},
          "required": ["start", "end"]})
def calendar_freebusy(start, end):
    body = {
        "timeMin": start,
        "timeMax": end,
        "items": [{"id": "primary"}],
    }
    return _calendar_request("POST", "/freebusy", body)


@tool(name="calendar_create", category="calendar", permission="confirm",
      confirm_hint="create a calendar event",
      description="Create a calendar event.",
      parameters={"type": "object", "properties": {
          "summary": {"type": "string", "description": "Event title"},
          "description": {"type": "string", "description": "Event description"},
          "start": {"type": "string", "description": "ISO 8601 start time"},
          "end": {"type": "string", "description": "ISO 8601 end time"},
          "attendees": {"type": "array", "items": {"type": "string"},
                        "description": "Attendee email addresses"}},
          "required": ["summary", "start", "end"]})
def calendar_create(summary, start, end, description="", attendees=None):
    event = {
        "summary": summary,
        "description": description or "",
        "start": {"dateTime": start},
        "end": {"dateTime": end},
    }
    if attendees:
        event["attendees"] = [{"email": a} for a in attendees]
    return _calendar_request("POST", "/calendars/primary/events", event)
