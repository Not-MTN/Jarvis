"""
J.A.R.V.I.S. OS - tool policy (v19.5)
======================================
Per-tool / per-category allow | ask | deny + path/domain deny rules.

File: storage/tool_policy.json
{
  "version": 1,
  "tools": {"browser_click": "deny", "read_text_file": "allow"},
  "categories": {"browser": "ask"},
  "rules": ["path:*/storage/*", "domain:*.bank.com"]
}

Behaviour
---------
* Missing file => default policy that preserves today's behaviour:
    safe      -> allow
    confirm   -> ask
    dangerous -> ask
* Explicit per-tool entry wins over category entry, which wins over default.
* Rules are global deny patterns evaluated *before* any allow:
    - path:   checked against any arg named path/file/target (glob via fnmatch)
    - domain: checked against any arg named url/domain/host (substring or fnmatch)
* "deny" short-circuits before the handler runs.
* "allow" permits the tool but does not bypass confirmation for non-safe tools.
* "ask" forces a confirmation even for safe tools.
"""
import json
import os
import fnmatch
import re
import threading
import time

from core.paths import get_storage_dir

POLICY_FILE = os.path.join(get_storage_dir(), "tool_policy.json")
_LOCK = threading.Lock()
_CACHE = {"loaded": False, "policy": None, "mtime": 0}

DEFAULT_POLICY = {
    "version": 1,
    "tools": {},
    "categories": {},
    "rules": [],
}

VALID_VALUES = {"allow", "ask", "deny"}

def _read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default

def _write_json(path, payload):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
        return True
    except Exception:
        return False

def _resolve_file():
    # Re-resolve after JARVIS_HOME changes
    return os.path.join(get_storage_dir(), "tool_policy.json")

def load_policy(force=False) -> dict:
    global POLICY_FILE
    POLICY_FILE = _resolve_file()
    with _LOCK:
        if _CACHE["loaded"] and not force:
            # Check mtime for external edits
            try:
                mtime = os.path.getmtime(POLICY_FILE)
                if mtime == _CACHE["mtime"]:
                    return dict(_CACHE["policy"] or DEFAULT_POLICY)
            except Exception:
                pass
        data = _read_json(POLICY_FILE, None)
        if not isinstance(data, dict):
            policy = dict(DEFAULT_POLICY)
            # Ensure file exists with default
            _CACHE["policy"] = policy
            _CACHE["loaded"] = True
            _CACHE["mtime"] = 0
            return dict(policy)
        # Normalise
        policy = {
            "version": int(data.get("version", 1)),
            "tools": {},
            "categories": {},
            "rules": list(data.get("rules") or []),
        }
        for k, v in (data.get("tools") or {}).items():
            if isinstance(v, str) and v.lower() in VALID_VALUES:
                policy["tools"][str(k)] = v.lower()
        for k, v in (data.get("categories") or {}).items():
            if isinstance(v, str) and v.lower() in VALID_VALUES:
                policy["categories"][str(k)] = v.lower()
        # Filter rules to strings
        policy["rules"] = [str(r) for r in policy["rules"] if isinstance(r, str) and r.strip()]
        _CACHE["policy"] = policy
        _CACHE["loaded"] = True
        try:
            _CACHE["mtime"] = os.path.getmtime(POLICY_FILE)
        except Exception:
            _CACHE["mtime"] = 0
        return dict(policy)

def save_policy(tools=None, categories=None, rules=None) -> dict:
    global POLICY_FILE
    POLICY_FILE = _resolve_file()
    policy = load_policy(force=False)
    if tools is not None:
        if not isinstance(tools, dict):
            raise ValueError("tools must be a dict")
        cleaned = {}
        for k, v in tools.items():
            vv = str(v).lower().strip()
            if vv not in VALID_VALUES:
                raise ValueError(f"invalid policy value for tool {k}: {v}")
            cleaned[str(k)] = vv
        policy["tools"] = cleaned
    if categories is not None:
        if not isinstance(categories, dict):
            raise ValueError("categories must be a dict")
        cleaned = {}
        for k, v in categories.items():
            vv = str(v).lower().strip()
            if vv not in VALID_VALUES:
                raise ValueError(f"invalid policy value for category {k}: {v}")
            cleaned[str(k)] = vv
        policy["categories"] = cleaned
    if rules is not None:
        if not isinstance(rules, list):
            raise ValueError("rules must be a list")
        policy["rules"] = [str(r).strip() for r in rules if str(r).strip()]
    policy["updatedAt"] = int(time.time() * 1000)
    with _LOCK:
        _CACHE["policy"] = dict(policy)
        _CACHE["loaded"] = True
    _write_json(POLICY_FILE, policy)
    try:
        _CACHE["mtime"] = os.path.getmtime(POLICY_FILE)
    except Exception:
        pass
    return dict(policy)

def get_effective(tool_name: str, category: str = None) -> str:
    """Return allow|ask|deny for this tool *without* considering rules."""
    policy = load_policy()
    # Per-tool wins
    if tool_name in policy.get("tools", {}):
        return policy["tools"][tool_name]
    # Then category
    if category and category in policy.get("categories", {}):
        return policy["categories"][category]
    # Default: preserve today's behaviour is handled by caller (safe->allow, else ask)
    return ""

def _matches_rule(rule: str, args: dict) -> bool:
    """Check if a deny rule matches tool args."""
    rule = rule.strip()
    if not rule:
        return False
    # Normalise: allow "deny: ..." prefix or bare
    if rule.lower().startswith("deny:"):
        rule = rule[5:].strip()
    low_rule = rule.lower()
    # Path rule: path:pattern
    if low_rule.startswith("path:"):
        pat = rule[5:].strip()
        # Check any path-like arg
        for key in ("path", "file", "target", "filename", "filepath", "root"):
            val = args.get(key)
            if isinstance(val, str) and val.strip():
                # fnmatch with * handling, also substring fallback
                if fnmatch.fnmatch(val, pat) or fnmatch.fnmatch(val.replace("\\", "/"), pat) or pat.lower() in val.lower():
                    return True
                # Also check if pattern is substring like "storage"
                if pat.lower().replace("*","").strip("/") in val.lower():
                    return True
                if fnmatch.fnmatch(val.lower(), pat.lower()):
                    return True
                # Support wildcard without path prefix: "*/storage/*" should match anywhere
                # already via fnmatch; also try regex fallback
                try:
                    # Convert glob to regex
                    import re as _re
                    regex = fnmatch.translate(pat)
                    if _re.match(regex, val):
                        return True
                    # also try with normalized slashes
                    if _re.match(regex, val.replace("\\", "/")):
                        return True
                except Exception:
                    pass
        return False
    # Domain rule: domain:pattern  (matches url args)
    if low_rule.startswith("domain:"):
        pat = rule[7:].strip().lower()
        for key in ("url", "domain", "host", "target"):
            val = args.get(key)
            if isinstance(val, str) and val.strip():
                low_val = val.lower()
                # Extract host if url
                try:
                    from urllib.parse import urlparse
                    parsed = urlparse(val if "://" in val else "https://" + val)
                    host = (parsed.hostname or "").lower()
                except Exception:
                    host = low_val
                # Compare host and full url against pattern
                # Use fnmatch for domain glob: "*.bank.com" matches "secure.bank.com" and "bank.com" ?
                if fnmatch.fnmatch(host, pat) or fnmatch.fnmatch(low_val, pat):
                    return True
                # Also handle wildcard domain: "*.bank.com" should match "sub.bank.com"
                if pat.startswith("*."):
                    base = pat[2:]
                    if host == base or host.endswith("." + base):
                        return True
                # Direct substring
                if pat in host or pat in low_val:
                    return True
        return False
    # Generic rule: treat as path or domain if contains "/" or "."
    # fallback: if rule contains "/" check path, else check url
    for key in ("path", "url", "target", "file", "domain", "host"):
        val = args.get(key)
        if isinstance(val, str) and fnmatch.fnmatch(val.lower(), low_rule):
            return True
    return False

def check_policy(tool_name: str, args: dict, permission: str, category: str = None) -> dict:
    """
    Decide if this tool call is allowed.
    Returns {"action": "allow"|"ask"|"deny", "reason": "...", "rule": "..."}
    """
    args = args or {}
    policy = load_policy()
    # 1) Rules are global deny - highest priority
    for rule in policy.get("rules") or []:
        if _matches_rule(rule, args):
            return {"action": "deny", "reason": f"blocked by policy rule: {rule}", "rule": rule}
    # 2) Per-tool / category
    effective = get_effective(tool_name, category)
    if effective:
        if effective == "deny":
            return {"action": "deny", "reason": f"tool '{tool_name}' is set to 'never' in policy", "rule": "tool:" + tool_name}
        if effective == "allow":
            return {"action": "allow", "reason": f"tool '{tool_name}' is set to 'always allow'", "rule": "tool:" + tool_name}
        if effective == "ask":
            return {"action": "ask", "reason": f"tool '{tool_name}' requires confirmation per policy", "rule": "tool:" + tool_name}
    # 3) Fallback to native permission
    if permission == "safe":
        return {"action": "allow", "reason": "default: safe tools run without confirmation"}
    else:
        return {"action": "ask", "reason": f"default: {permission} tools need approval"}

def default_preserved() -> dict:
    """Return mapping that shows defaults preserve old behaviour."""
    return {"safe": "allow", "confirm": "ask", "dangerous": "ask"}

def reset_cache():
    with _LOCK:
        _CACHE["loaded"] = False
        _CACHE["policy"] = None
        _CACHE["mtime"] = 0
