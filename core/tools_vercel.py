"""
J.A.R.V.I.S. OS - Vercel integration
=====================================
Deploy and manage Vercel projects through Jarvis.

These tools are wired into the agent loop so Jarvis can:
  * List projects and deployments
  * Trigger deployments
  * Check build status ("is the site live?")
  * Manage environment variables

Credentials come from the connected Vercel app via Arena.
"""

import json
import urllib.request
import urllib.error
import urllib.parse

from core.tool_registry import tool

API_BASE = "https://api.vercel.com"


def _vercel_request(method: str, path: str, payload: dict | None = None,
                    token: str | None = None, team_id: str | None = None) -> dict:
    """Make a Vercel API request using the connected app's credentials."""
    if token is None:
        try:
            from core.server import load_ai_config
            cfg = load_ai_config()
            token = cfg.get("vercel_token") or ""
        except Exception:
            token = ""
    if not token:
        return {"ok": False, "error": "vercel_not_connected",
                "message": "Vercel is not connected. Connect the Vercel app in Arena."}
    url = API_BASE + path
    params = []
    if team_id:
        params.append(("teamId", team_id))
    if params:
        url += "?" + urllib.parse.urlencode(params)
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
        return {"ok": False, "error": f"vercel_error_{e.code}", "message": body[:500]}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@tool(name="vercel_projects", category="vercel", permission="safe",
      description="List your Vercel projects.",
      parameters={"type": "object", "properties": {
          "team_id": {"type": "string", "description": "Vercel team ID (optional)"}},
          "required": []})
def vercel_projects(team_id=""):
    return _vercel_request("GET", "/v10/projects", team_id=team_id or None)


@tool(name="vercel_deployments", category="vercel", permission="safe",
      description="List recent deployments for a project.",
      parameters={"type": "object", "properties": {
          "project_id": {"type": "string", "description": "Vercel project ID"},
          "team_id": {"type": "string", "description": "Vercel team ID (optional)"},
          "limit": {"type": "integer", "description": "Max deployments (default 10)"}},
          "required": ["project_id"]})
def vercel_deployments(project_id, team_id="", limit=10):
    return _vercel_request("GET", f"/v12/deployments?limit={int(limit)}",
                           team_id=team_id or None)


@tool(name="vercel_deploy", category="vercel", permission="confirm",
      confirm_hint="deploy to Vercel",
      description="Create a new deployment for a Vercel project.",
      parameters={"type": "object", "properties": {
          "project_id": {"type": "string", "description": "Vercel project ID"},
          "name": {"type": "string", "description": "Deployment name (project name)"},
          "target": {"type": "string", "description": "Target: production or preview"},
          "team_id": {"type": "string", "description": "Vercel team ID (optional)"}},
          "required": ["project_id", "name", "target"]})
def vercel_deploy(project_id, name, target, team_id=""):
    return _vercel_request("POST", "/v13/deployments",
                           {"name": name, "project": project_id, "target": target},
                           team_id=team_id or None)


@tool(name="vercel_deployment_status", category="vercel", permission="safe",
      description="Check the status of a specific deployment.",
      parameters={"type": "object", "properties": {
          "deployment_id": {"type": "string", "description": "Deployment ID or URL"},
          "team_id": {"type": "string", "description": "Vercel team ID (optional)"}},
          "required": ["deployment_id"]})
def vercel_deployment_status(deployment_id, team_id=""):
    return _vercel_request("GET", f"/v12/deployments/{deployment_id}",
                           team_id=team_id or None)


@tool(name="vercel_project_status", category="vercel", permission="safe",
      description="Get details for a Vercel project (framework, Git repo, settings).",
      parameters={"type": "object", "properties": {
          "project_id": {"type": "string", "description": "Vercel project ID or name"},
          "team_id": {"type": "string", "description": "Vercel team ID (optional)"}},
          "required": ["project_id"]})
def vercel_project_status(project_id, team_id=""):
    return _vercel_request("GET", f"/v10/projects/{project_id}",
                           team_id=team_id or None)


@tool(name="vercel_env_vars", category="vercel", permission="safe",
      description="List environment variables for a Vercel project.",
      parameters={"type": "object", "properties": {
          "project_id": {"type": "string", "description": "Vercel project ID or name"},
          "team_id": {"type": "string", "description": "Vercel team ID (optional)"}},
          "required": ["project_id"]})
def vercel_env_vars(project_id, team_id=""):
    return _vercel_request("GET", f"/v10/projects/{project_id}/env",
                           team_id=team_id or None)
