"""
J.A.R.V.I.S. OS - internet tools
================================
Give Jarvis reach beyond the machine: search, read pages, fetch files, query GitHub.

No API keys are required for the core set, everything is plain HTTPS with a
browser-like User-Agent, and each tool degrades to a clear `offline` error instead
of hanging when the network is down.
"""

import io
import os
import re
import json
import socket
import urllib.parse
import urllib.request

from core.tool_registry import tool

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DOWNLOAD_DIR = os.path.join(ROOT_DIR, "creations", "downloads")
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

try:
    import requests
except Exception:
    requests = None


def has_internet(timeout=1.2) -> bool:
    """Fast connectivity probe used by capabilities + graceful offline handling."""
    for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53), ("api.github.com", 443)):
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except Exception:
            continue
    return False


def _http_get(url, timeout=12, headers=None):
    request_headers = {"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.8"}
    request_headers.update(headers or {})
    if requests is not None:
        return requests.get(url, headers=request_headers, timeout=timeout)
    req = urllib.request.Request(url, headers=request_headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read()
        return type("MiniResponse", (), {
            "status_code": getattr(resp, "status", 200),
            "content": body,
            "text": body.decode("utf-8", "replace"),
            "headers": dict(resp.headers),
        })()


def html_to_text(html: str) -> str:
    """Small readability pass: drop scripts/styles/tags, keep sentences."""
    text = str(html or "")
    text = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", text)
    text = re.sub(r"(?is)<!--.*?-->", " ", text)
    text = re.sub(r"(?is)<br\s*/?>", "\n", text)
    text = re.sub(r"(?is)</(p|div|li|h[1-6]|tr)>", "\n", text)
    text = re.sub(r"(?is)<[^>]+>", " ", text)
    for entity, char in (("&nbsp;", " "), ("&amp;", "&"), ("&lt;", "<"),
                         ("&gt;", ">"), ("&quot;", '"'), ("&#39;", "'")):
        text = text.replace(entity, char)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


@tool(name="internet_status", category="web", permission="safe",
      description="Check whether this machine currently has internet access.",
      parameters={"type": "object", "properties": {}, "required": []})
def internet_status():
    online = has_internet()
    return {"online": online, "checkedAt": __import__("time").time(),
            "hint": "" if online else "Offline: cloud models and web tools are unavailable; local Ollama still works."}


@tool(name="web_search", category="web", permission="safe",
      description="Search the web and return titles, URLs and snippets.",
      parameters={"type": "object", "properties": {
          "query": {"type": "string"},
          "limit": {"type": "integer", "description": "default 5"}},
          "required": ["query"]})
def web_search(query, limit=5):
    q = str(query or "").strip()
    if not q:
        return {"ok": False, "error": "empty query"}
    if not has_internet(0.9):
        return {"ok": False, "error": "offline"}
    count = max(1, min(12, int(limit or 5)))
    results = []

    # 1) DuckDuckGo HTML endpoint (no key, no JS).
    try:
        resp = _http_get("https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(q),
                         timeout=10)
        html = resp.text if hasattr(resp, "text") else ""
        if not html and hasattr(resp, "content"):
            html = resp.content.decode("utf-8", "replace")
        pattern = re.compile(
            r'<a[^>]+class="result__a"[^>]+href="(?P<url>[^"]+)"[^>]*>(?P<title>.*?)</a>'
            r'(?:.*?class="result__snippet"[^>]*>(?P<snippet>.*?)</a>)?', re.S)
        for match in pattern.finditer(html or ""):
            url = urllib.parse.unquote(re.sub(r"^//duckduckgo\.com/l/\?uddg=", "",
                                              match.group("url")))
            if url.startswith("//"):
                url = "https:" + url
            results.append({"title": html_to_text(match.group("title"))[:160],
                            "url": url,
                            "snippet": html_to_text(match.group("snippet") or "")[:280]})
            if len(results) >= count:
                break
    except Exception:
        results = results or []

    # 2) Google News RSS fallback - good for current events.
    if not results:
        try:
            url = ("https://news.google.com/rss/search?q=%s&hl=en-US&gl=US&ceid=US:en"
                   % urllib.parse.quote(q))
            resp = _http_get(url, timeout=8)
            body = getattr(resp, "text", "") or getattr(resp, "content", b"").decode("utf-8", "replace")
            import xml.etree.ElementTree as ET
            for item in ET.fromstring(body).findall(".//item")[:count]:
                results.append({"title": (item.findtext("title") or "")[:160],
                                "url": item.findtext("link") or "",
                                "snippet": (item.findtext("pubDate") or "")[:80],
                                "source": "news"})
        except Exception:
            pass

    return {"query": q, "count": len(results), "results": results} if results else \
        {"ok": False, "error": "no results", "query": q}


@tool(name="fetch_url", category="web", permission="safe",
      description="Download a web page and return its readable text.",
      parameters={"type": "object", "properties": {
          "url": {"type": "string"},
          "maxChars": {"type": "integer", "description": "default 4000"}},
          "required": ["url"]})
def fetch_url(url, maxChars=4000):
    target = str(url or "").strip()
    if not re.match(r"^https?://", target):
        return {"ok": False, "error": "url must start with http(s)://"}
    if not has_internet(0.9):
        return {"ok": False, "error": "offline"}
    try:
        resp = _http_get(target, timeout=15)
        status = getattr(resp, "status_code", 200)
        raw = getattr(resp, "text", None)
        if raw is None:
            raw = getattr(resp, "content", b"").decode("utf-8", "replace")
        text = html_to_text(raw)
        limit = max(200, min(20000, int(maxChars or 4000)))
        return {"url": target, "status": status, "chars": len(text),
                "text": text[:limit]}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@tool(name="download_file", category="web", permission="confirm",
      confirm_hint="download a file from the internet to creations/downloads",
      description="Download a URL to creations/downloads and report the saved path.",
      parameters={"type": "object", "properties": {
          "url": {"type": "string"},
          "filename": {"type": "string", "description": "optional file name"}},
          "required": ["url"]})
def download_file(url, filename=""):
    target = str(url or "").strip()
    if not re.match(r"^https?://", target):
        return {"ok": False, "error": "url must start with http(s)://"}
    if not has_internet(0.9):
        return {"ok": False, "error": "offline"}
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    name = os.path.basename(filename or urllib.parse.urlparse(target).path) or "download.bin"
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)[:120]
    dest = os.path.join(DOWNLOAD_DIR, name)
    try:
        resp = _http_get(target, timeout=30)
        content = getattr(resp, "content", None)
        if content is None:
            content = getattr(resp, "text", "").encode("utf-8")
        with open(dest, "wb") as handle:
            handle.write(content)
        return {"ok": True, "path": dest, "bytes": os.path.getsize(dest)}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@tool(name="github_api", category="web", permission="safe",
      description="Query the public GitHub API (repo info, issues, releases, user).",
      parameters={"type": "object", "properties": {
          "path": {"type": "string", "description": "e.g. repos/Not-MTN/Jarvis"},
          "token": {"type": "string", "description": "optional token for private data"}},
          "required": ["path"]})
def github_api(path, token=""):
    if not has_internet(0.9):
        return {"ok": False, "error": "offline"}
    endpoint = str(path or "").strip().lstrip("/")
    url = "https://api.github.com/" + endpoint
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = "Bearer " + token.strip()
    try:
        resp = _http_get(url, timeout=12, headers=headers)
        text = getattr(resp, "text", "") or getattr(resp, "content", b"").decode("utf-8", "replace")
        data = json.loads(text)
        if isinstance(data, dict):
            keep = {k: data.get(k) for k in
                    ("full_name", "description", "stargazers_count", "open_issues_count",
                     "default_branch", "html_url", "updated_at", "language", "message")}
            return {"ok": "message" not in data, "data": {k: v for k, v in keep.items() if v is not None}}
        return {"ok": True, "data": data[:20] if isinstance(data, list) else data}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@tool(name="read_rss", category="web", permission="safe",
      description="Read an RSS/Atom feed and return its latest items.",
      parameters={"type": "object", "properties": {
          "url": {"type": "string"},
          "limit": {"type": "integer", "description": "default 8"}},
          "required": ["url"]})
def read_rss(url, limit=8):
    if not has_internet(0.9):
        return {"ok": False, "error": "offline"}
    try:
        resp = _http_get(str(url), timeout=12)
        body = getattr(resp, "text", "") or getattr(resp, "content", b"").decode("utf-8", "replace")
        import xml.etree.ElementTree as ET
        root = ET.fromstring(body)
        items = []
        for item in root.findall(".//item")[:max(1, min(50, int(limit or 8)))]:
            items.append({"title": (item.findtext("title") or "")[:180],
                          "link": item.findtext("link") or "",
                          "published": item.findtext("pubDate") or ""})
        return {"count": len(items), "items": items}
    except Exception as e:
        return {"ok": False, "error": str(e)}
