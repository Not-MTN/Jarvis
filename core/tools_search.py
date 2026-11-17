"""
J.A.R.V.I.S. OS - Web search + browsing
========================================
Search the web and fetch page content.

Jarvis can:
  * Search for information ("what's the weather in London?", "search for...")
  * Fetch and summarize a web page

Uses DuckDuckGo HTML endpoint (no API key needed). Falls back to a
polite error if offline.
"""

import urllib.request
import urllib.error
import urllib.parse
import re

from core.tool_registry import tool

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "Jarvis/1.0"}


def _fetch(url, timeout=15):
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="ignore")
    except Exception:
        return None


def _strip_html(html):
    if not html:
        return ""
    text = re.sub(r"<script.*?</script>", " ", html, flags=re.S | re.I)
    text = re.sub(r"<style.*?</style>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


@tool(name="web_search", category="search", permission="safe",
      description="Search the web for information.",
      parameters={"type": "object", "properties": {
          "query": {"type": "string", "description": "Search query"},
          "results": {"type": "integer", "description": "Number of results (default 5)"}},
          "required": ["query"]})
def web_search(query, results=5):
    url = "https://duckduckgo.com/html/?q=" + urllib.parse.quote(query)
    html = _fetch(url)
    if not html:
        return {"ok": False, "error": "fetch_failed",
                "message": "Could not reach the search engine. Check your internet connection."}
    results_list = []
    # DuckDuckGo result links
    pattern = re.compile(
        r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.S)
    for m in pattern.finditer(html):
        link = m.group(1)
        title = _strip_html(m.group(2))
        snippet_match = re.search(
            r'class="result__snippet"[^>]*>(.*?)</a>', html[m.end():m.end() + 2000], re.S)
        snippet = _strip_html(snippet_match.group(1)) if snippet_match else ""
        if link and title:
            results_list.append({
                "title": title,
                "url": link,
                "snippet": snippet[:300],
            })
        if len(results_list) >= int(results or 5):
            break
    if not results_list:
        return {"ok": False, "error": "no_results",
                "message": "No search results found."}
    return {"ok": True, "query": query, "results": results_list,
            "count": len(results_list), "message": "Search complete, sir."}


@tool(name="web_browse", category="search", permission="safe",
      description="Fetch and extract text from a web page.",
      parameters={"type": "object", "properties": {
          "url": {"type": "string", "description": "Page URL"}},
          "required": ["url"]})
def web_browse(url):
    html = _fetch(url)
    if not html:
        return {"ok": False, "error": "fetch_failed",
                "message": "Could not fetch the page."}
    text = _strip_html(html)
    title_match = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    title = _strip_html(title_match.group(1)) if title_match else ""
    return {"ok": True, "url": url, "title": title,
            "text": text[:5000], "message": "Page fetched, sir."}
