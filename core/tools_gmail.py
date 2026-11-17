"""
J.A.R.V.I.S. OS - Gmail integration
====================================
Send and read email through the connected Gmail app.

These tools are wired into the agent loop so Jarvis can:
  * Read your inbox ("any unread email?")
  * Send email ("email Mom that I'm running late")
  * Search messages ("find the invoice from Acme")

Credentials come from the connected Gmail app via Arena.
"""

import json
import os
import urllib.request
import urllib.parse
import urllib.error

from core.tool_registry import tool

API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"


def _gmail_request(method: str, path: str, payload: dict | None = None,
                   token: str | None = None) -> dict:
    """Make a Gmail API request using the connected app's credentials."""
    if token is None:
        # Try to get token from AI config
        try:
            from core.server import load_ai_config
            cfg = load_ai_config()
            token = cfg.get("gmail_access_token") or ""
        except Exception:
            token = ""
    if not token:
        return {"ok": False, "error": "gmail_not_connected",
                "message": "Gmail is not connected. Connect the Gmail app in Arena."}
    url = API_BASE + path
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
        return {"ok": False, "error": f"gmail_error_{e.code}", "message": body[:500]}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@tool(name="gmail_inbox", category="gmail", permission="safe",
      description="List recent Gmail messages (sender, subject, date, snippet).",
      parameters={"type": "object", "properties": {
          "max_results": {"type": "integer", "description": "Max messages to return (default 10)"},
          "query": {"type": "string", "description": "Gmail search query (e.g. 'is:unread from:boss')"}},
          "required": []})
def gmail_inbox(max_results=10, query=""):
    p = {"maxResults": int(max_results or 10)}
    if query:
        p["q"] = query
    qs = urllib.parse.urlencode(p)
    return _gmail_request("GET", f"/messages?{qs}")


@tool(name="gmail_read", category="gmail", permission="safe",
      description="Read the body of a Gmail message by ID.",
      parameters={"type": "object", "properties": {
          "message_id": {"type": "string", "description": "Gmail message ID"}},
          "required": ["message_id"]})
def gmail_read(message_id):
    return _gmail_request("GET", f"/messages/{message_id}?format=metadata")


@tool(name="gmail_send", category="gmail", permission="confirm",
      confirm_hint="send an email",
      description="Send an email message.",
      parameters={"type": "object", "properties": {
          "to": {"type": "string", "description": "Recipient email address"},
          "subject": {"type": "string", "description": "Email subject"},
          "body": {"type": "string", "description": "Email body text"}},
          "required": ["to", "subject", "body"]})
def gmail_send(to, subject, body):
    # Gmail API v1 send requires raw base64url-encoded RFC 2822 message
    import base64
    import email.mime.text
    mime = email.mime.text.MIMEText(body)
    mime["To"] = to
    mime["Subject"] = subject
    raw = base64.urlsafe_b64encode(mime.as_bytes()).decode("ascii")
    return _gmail_request("POST", "/messages/send", {"raw": raw})


@tool(name="gmail_search", category="gmail", permission="safe",
      description="Search Gmail messages with a query.",
      parameters={"type": "object", "properties": {
          "query": {"type": "string", "description": "Gmail search query"},
          "max_results": {"type": "integer", "description": "Max results (default 10)"}},
          "required": ["query"]})
def gmail_search(query, max_results=10):
    return gmail_inbox(max_results=max_results, query=query)


@tool(name="gmail_profile", category="gmail", permission="safe",
      description="Get the authenticated Gmail profile (address, message count).",
      parameters={"type": "object", "properties": {}})
def gmail_profile():
    return _gmail_request("GET", "/profile")
