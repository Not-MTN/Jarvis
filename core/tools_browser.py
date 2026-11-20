"""
J.A.R.V.I.S. OS - browser tools
===============================
Give Jarvis hands on the web: open real pages, read them, click, type, screenshot.

Why a worker thread?
--------------------
Playwright's sync API is thread-affine. The tool registry runs every call in a
short-lived worker thread, so a page created in one call cannot be touched by the
next. This module therefore owns **one** long-lived browser thread and funnels
every command through a queue; the calling tool just waits for the result.

Rules
-----
* Read-only actions (`browser_open`, `browser_extract`, `browser_links`,
  `browser_screenshot`) are `safe`.
* Anything that can change state on the web (`browser_click`, `browser_type`)
  is `confirm` and therefore needs an explicit approval.
* Only `http` / `https` URLs are accepted - never `file:` or `javascript:`.
* Missing dependency degrades to a clear, actionable error instead of a crash.
"""

import base64
import json
import fnmatch
import os
import re
import queue
import threading
import time
import urllib.parse

from core.tool_registry import tool

try:
    from core.paths import get_storage_dir, get_base_dir
    ROOT_DIR = get_base_dir()
    STORAGE_DIR = get_storage_dir()
    SHOT_DIR = os.path.join(get_base_dir(), "creations", "screenshots")
except Exception:
    ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    STORAGE_DIR = os.path.join(ROOT_DIR, "storage")
    SHOT_DIR = os.path.join(ROOT_DIR, "creations", "screenshots")

# Browser identity files
BROWSER_STATE_FILE = os.path.join(STORAGE_DIR, "browser_state.enc")
BROWSER_ALLOWLIST_FILE = os.path.join(STORAGE_DIR, "browser_allowlist.json")
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
DEFAULT_TIMEOUT_MS = 20000
IDLE_CLOSE_SECONDS = 600

INSTALL_HINT = ("pip install playwright && python -m playwright install chromium "
                "(then restart Jarvis)")


class BrowserUnavailable(RuntimeError):
    """Playwright or its browser binary is missing."""


class BrowserCommandError(RuntimeError):
    """The page rejected the command (bad selector, navigation failure, ...)."""


def clean_url(url: str) -> str:
    raw = str(url or "").strip()
    if not raw:
        raise BrowserCommandError("empty url")
    scheme = re.match(r"^([a-z][a-z0-9+.-]*):", raw, re.I)
    if scheme and scheme.group(1).lower() not in ("http", "https"):
        raise BrowserCommandError("refusing to browse %s: urls" % scheme.group(1).lower())
    if "://" not in raw:
        raw = "https://" + raw
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        raise BrowserCommandError("refusing to browse %s:// urls" % parsed.scheme)
    return raw



def _get_allowlist() -> list:
    try:
        with open(BROWSER_ALLOWLIST_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
            if isinstance(data, list):
                return [str(x).strip().lower() for x in data if str(x).strip()]
            if isinstance(data, dict):
                lst = data.get("allow") or data.get("domains") or []
                if isinstance(lst, list):
                    return [str(x).strip().lower() for x in lst if str(x).strip()]
    except Exception:
        pass
    return []

def _set_allowlist(domains: list):
    try:
        os.makedirs(os.path.dirname(BROWSER_ALLOWLIST_FILE), exist_ok=True)
        with open(BROWSER_ALLOWLIST_FILE, "w", encoding="utf-8") as fh:
            json.dump([str(d).strip() for d in domains if str(d).strip()], fh, indent=2)
        return True
    except Exception:
        return False

def _is_domain_allowed(url: str) -> bool:
    allow = _get_allowlist()
    if not allow:
        return True
    try:
        raw = str(url or "").strip()
        if "://" not in raw:
            raw = "https://" + raw
        parsed = urllib.parse.urlparse(raw)
        host = (parsed.hostname or "").lower()
        if not host:
            host = raw.lower()
        for pat in allow:
            pat = pat.strip().lower()
            if not pat:
                continue
            # Support wildcards like *.example.com and plain domains
            if fnmatch.fnmatch(host, pat):
                return True
            if pat.startswith("*."):
                base = pat[2:]
                if host == base or host.endswith("." + base):
                    return True
            # Also allow full url pattern
            if fnmatch.fnmatch(raw.lower(), pat):
                return True
            if pat in host:
                return True
        return False
    except Exception:
        return False

def _dpapi_protect(plain: str) -> str:
    # Try to use server's DPAPI helper, else fallback to base64+FERNET
    try:
        import core.server as srv
        if hasattr(srv, "dpapi_protect"):
            enc = srv.dpapi_protect(plain)
            if enc != plain:
                return enc
    except Exception:
        pass
    # Non-Windows fallback: use cryptography Fernet if available
    try:
        from cryptography.fernet import Fernet
        key_file = os.path.join(STORAGE_DIR, "browser_state.key")
        key = None
        if os.path.exists(key_file):
            try:
                with open(key_file, "rb") as fh:
                    key = fh.read().strip()
                    # validate
                    Fernet(key)
            except Exception:
                key = None
        if not key:
            key = Fernet.generate_key()
            try:
                os.makedirs(STORAGE_DIR, exist_ok=True)
                with open(key_file, "wb") as fh:
                    fh.write(key)
            except Exception:
                pass
        f = Fernet(key)
        token = f.encrypt(plain.encode("utf-8"))
        return "fernet:" + token.decode("ascii")
    except Exception:
        pass
    # Last resort: simple base64 (still not plaintext JSON)
    return "b64:" + base64.b64encode(plain.encode("utf-8")).decode("ascii")

def _dpapi_unprotect(stored: str) -> str:
    if not isinstance(stored, str):
        return stored
    if stored.startswith("dpapi:"):
        try:
            import core.server as srv
            if hasattr(srv, "dpapi_unprotect"):
                return srv.dpapi_unprotect(stored)
        except Exception:
            pass
    if stored.startswith("fernet:"):
        try:
            from cryptography.fernet import Fernet
            key_file = os.path.join(STORAGE_DIR, "browser_state.key")
            with open(key_file, "rb") as fh:
                key = fh.read().strip()
            f = Fernet(key)
            return f.decrypt(stored[7:].encode("ascii")).decode("utf-8")
        except Exception:
            return ""
    if stored.startswith("b64:"):
        try:
            return base64.b64decode(stored[4:]).decode("utf-8")
        except Exception:
            return ""
    return stored

def browser_get_allowlist():
    return _get_allowlist()

def browser_set_allowlist(domains):
    return _set_allowlist(domains or [])

def browser_clear_allowlist():
    try:
        if os.path.exists(BROWSER_ALLOWLIST_FILE):
            os.remove(BROWSER_ALLOWLIST_FILE)
        return True
    except Exception:
        return False

def _shot_path(hint: str = "") -> str:
    os.makedirs(SHOT_DIR, exist_ok=True)
    stem = "".join(ch for ch in str(hint or "") if ch.isalnum() or ch in "-_")[:40]
    name = "%s-%s.png" % (stem or "browser", time.strftime("%Y%m%d-%H%M%S"))
    return os.path.join(SHOT_DIR, name)


class _BrowserThread:
    """Owns Playwright; executes one command at a time on a single thread."""

    def __init__(self):
        self._queue = queue.Queue()
        self._thread = None
        self._ready = threading.Event()
        self._lock = threading.Lock()
        self._status = {"state": "idle", "url": "", "title": "", "error": ""}
        self._last_used = 0.0
        self._closed = False

    # ---------------------------------------------------------------- lifecycle
    def _start(self):
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._thread = threading.Thread(target=self._run, name="jarvis-browser",
                                            daemon=True)
            self._thread.start()
            self._ready.wait(8)

    def _run(self):
        try:
            from playwright.sync_api import sync_playwright
        except Exception as e:
            self._status.update({"state": "unavailable",
                                 "error": "playwright missing: %s" % e})
            self._ready.set()
            return
        try:
            self._pw = sync_playwright().start()
            headless = os.environ.get("JARVIS_BROWSER_HEADLESS", "1") not in ("0", "false", "no")
            self._browser = self._pw.chromium.launch(headless=headless, timeout=25000)
            self._context = self._browser.new_context(user_agent=USER_AGENT,
                                                      viewport={"width": 1440, "height": 900},
                                                      locale="en-US")
            self._page = self._context.new_page()
            self._page.set_default_timeout(DEFAULT_TIMEOUT_MS)
            self._status.update({"state": "ready", "error": ""})
        except Exception as e:  # browser binary not downloaded, sandbox, ...
            self._status.update({"state": "unavailable",
                                 "error": "chromium unavailable: %s" % e})
            self._ready.set()
            return
        self._ready.set()
        while True:
            item = self._queue.get()
            if item is None:
                break
            action, kwargs, future = item
            try:
                result = getattr(self, "_do_" + action)(**kwargs)
                future["result"] = {"ok": True, **result}
            except BrowserUnavailable as e:
                future["result"] = {"ok": False, "error": str(e), "hint": INSTALL_HINT}
            except Exception as e:
                future["result"] = {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}
            finally:
                future["done"] = True
                future["event"].set()
        self._shutdown()

    def _shutdown(self):
        for closer in ("_context", "_browser"):
            obj = getattr(self, closer, None)
            try:
                obj.close()
            except Exception:
                pass
        try:
            self._pw.stop()
        except Exception:
            pass
        self._status["state"] = "closed"
        self._closed = True

    # ------------------------------------------------------------------- call
    def call(self, action: str, timeout=40, **kwargs) -> dict:
        if not hasattr(self, "_do_" + action):
            return {"ok": False, "error": "unknown browser action: %s" % action}
        self._start()
        if self._status.get("state") == "unavailable":
            return {"ok": False, "error": self._status.get("error") or "browser unavailable",
                    "hint": INSTALL_HINT}
        future = {"event": threading.Event(), "done": False, "result": None}
        self._queue.put((action, kwargs, future))
        if not future["event"].wait(timeout):
            return {"ok": False, "error": "browser action timed out after %ss" % timeout}
        self._last_used = time.time()
        result = future["result"] or {"ok": False, "error": "no result"}
        self._status["url"] = getattr(getattr(self, "_page", None), "url", self._status.get("url", ""))
        try:
            self._status["title"] = self._page.title()[:200] if self._page else ""
        except Exception:
            pass
        return result

    def status(self) -> dict:
        domains = []
        # Try to load domains from saved state
        try:
            if os.path.exists(BROWSER_STATE_FILE):
                with open(BROWSER_STATE_FILE, "r", encoding="utf-8") as fh:
                    enc = fh.read()
                plain = _dpapi_unprotect(enc)
                if plain:
                    st = json.loads(plain)
                    for c in st.get("cookies", []):
                        d = c.get("domain", "").lstrip(".")
                        if d and d not in domains:
                            domains.append(d)
        except Exception:
            pass
        return {"state": self._status.get("state", "idle"),
                "url": self._status.get("url", ""),
                "title": self._status.get("title", ""),
                "error": self._status.get("error", ""),
                "hint": INSTALL_HINT if self._status.get("state") == "unavailable" else "",
                "threadAlive": bool(self._thread and self._thread.is_alive()),
                "loggedInDomains": domains,
                "allowlist": _get_allowlist(),
                "hasState": os.path.exists(BROWSER_STATE_FILE)}

    def close(self):
        if self._thread and self._thread.is_alive():
            self._queue.put(None)
            self._thread.join(timeout=5)

    # ----- storage_state identity (v19.5)
    def _do_save_state(self):
        try:
            state = self._context.storage_state()
            payload = json.dumps(state, ensure_ascii=False)
            enc = _dpapi_protect(payload)
            try:
                os.makedirs(os.path.dirname(BROWSER_STATE_FILE), exist_ok=True)
                with open(BROWSER_STATE_FILE, "w", encoding="utf-8") as fh:
                    fh.write(enc)
            except Exception as e:
                return {"ok": False, "error": str(e)}
            # Extract domains for status
            domains = set()
            for c in state.get("cookies", []):
                d = c.get("domain", "").lstrip(".")
                if d:
                    domains.add(d)
            return {"ok": True, "saved": True, "path": BROWSER_STATE_FILE, "domains": sorted(domains)}
        except Exception as e:
            return {"ok": False, "error": f"save_state failed: {e}"}

    def _do_load_state(self):
        try:
            if not os.path.exists(BROWSER_STATE_FILE):
                return {"ok": False, "error": "no saved session"}
            with open(BROWSER_STATE_FILE, "r", encoding="utf-8") as fh:
                enc = fh.read()
            plain = _dpapi_unprotect(enc)
            if not plain:
                return {"ok": False, "error": "decrypt failed"}
            state = json.loads(plain)
            # Recreate context with storage_state
            try:
                self._context.close()
            except Exception:
                pass
            self._context = self._browser.new_context(user_agent=USER_AGENT,
                                                      viewport={"width": 1440, "height": 900},
                                                      locale="en-US",
                                                      storage_state=state)
            self._page = self._context.new_page()
            self._page.set_default_timeout(DEFAULT_TIMEOUT_MS)
            domains = set()
            for c in state.get("cookies", []):
                d = c.get("domain", "").lstrip(".")
                if d:
                    domains.add(d)
            return {"ok": True, "loaded": True, "domains": sorted(domains)}
        except Exception as e:
            return {"ok": False, "error": f"load_state failed: {e}"}

    def _do_clear_state(self):
        try:
            if os.path.exists(BROWSER_STATE_FILE):
                os.remove(BROWSER_STATE_FILE)
            # also clear key on non-win
            kf = os.path.join(STORAGE_DIR, "browser_state.key")
            if os.path.exists(kf):
                try:
                    os.remove(kf)
                except Exception:
                    pass
            return {"ok": True, "cleared": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _do_set_allowlist(self, domains=None):
        try:
            lst = domains or []
            if isinstance(lst, str):
                lst = [x.strip() for x in lst.split(",") if x.strip()]
            _set_allowlist(lst)
            return {"ok": True, "allowlist": _get_allowlist()}
        except Exception as e:
            return {"ok": False, "error": str(e)}


    # --------------------------------------------------------------- actions
    def _do_open(self, url="", screenshot=False, wait_ms=800):
        target = clean_url(url)
        # Domain allowlist check (v19.5)
        if not _is_domain_allowed(target):
            raise BrowserCommandError(f"navigation blocked by allowlist: {target} not in allowed domains {_get_allowlist()}")
        response = self._page.goto(target, wait_until="domcontentloaded", timeout=DEFAULT_TIMEOUT_MS)
        if not _is_domain_allowed(self._page.url):
            raise BrowserCommandError("redirected outside the browser allowlist")
        if response is not None and response.status >= 400:
            raise BrowserCommandError(f"site returned HTTP {response.status}")
        if wait_ms:
            self._page.wait_for_timeout(int(wait_ms))
        payload = {"url": self._page.url, "title": self._page.title()[:300],
                   "text": (self._page.inner_text("body") or "")[:2500]}
        if screenshot:
            path = _shot_path("open")
            self._page.screenshot(path=path, full_page=False)
            payload["screenshot"] = path
        return payload

    def _do_extract(self, selector="body", max_chars=4000):
        max_chars = max(200, min(20000, int(max_chars or 4000)))
        locator = self._page.locator(selector).first
        text = locator.inner_text(timeout=DEFAULT_TIMEOUT_MS)
        return {"url": self._page.url, "selector": selector, "text": (text or "")[:max_chars]}

    def _do_links(self, limit=30):
        limit = max(1, min(200, int(limit or 30)))
        raw = self._page.eval_on_selector_all(
            "a[href]", "els => els.map(e => ({text: (e.innerText||'').trim(), href: e.href}))")
        seen, out = set(), []
        for item in raw or []:
            href = item.get("href") or ""
            if not href.startswith("http") or href in seen:
                continue
            seen.add(href)
            out.append({"text": (item.get("text") or "")[:120], "href": href[:500]})
            if len(out) >= limit:
                break
        return {"url": self._page.url, "links": out, "count": len(out)}

    def _do_screenshot(self, name="", full_page=False):
        path = _shot_path(name)
        self._page.screenshot(path=path, full_page=bool(full_page))
        return {"path": path, "url": self._page.url,
                "bytes": os.path.getsize(path) if os.path.exists(path) else 0}

    def _do_click(self, selector="", text="", wait_ms=600):
        target = str(selector or "").strip()
        if not target and not text:
            raise BrowserCommandError("need a selector or visible text to click")
        if target:
            try:
                self._page.click(target, timeout=8000)
            except Exception:
                if not text:
                    raise
                self._page.get_by_text(str(text), exact=False).first.click(timeout=8000)
        else:
            self._page.get_by_text(str(text), exact=False).first.click(timeout=8000)
        if wait_ms:
            self._page.wait_for_timeout(int(wait_ms))
        return {"url": self._page.url, "title": self._page.title()[:200]}

    def _do_type(self, selector="", text="", enter=True, wait_ms=400):
        target = str(selector or "").strip()
        if not target:
            raise BrowserCommandError("need a selector for the input field")
        box = self._page.locator(target).first
        box.click(timeout=8000)
        box.fill(str(text or ""), timeout=8000)
        if enter:
            box.press("Enter")
        if wait_ms:
            self._page.wait_for_timeout(int(wait_ms))
        return {"url": self._page.url, "submitted": bool(enter)}

    def _do_back(self, wait_ms=500):
        self._page.go_back()
        if wait_ms:
            self._page.wait_for_timeout(int(wait_ms))
        return {"url": self._page.url}


_DEFAULT_BACKEND = _BrowserThread()
_BACKEND = _DEFAULT_BACKEND


def set_backend(backend):
    """Testing hook: swap in a fake with the same `.call()` / `.status()` shape."""
    global _BACKEND
    _BACKEND = backend or _DEFAULT_BACKEND


def browser_status() -> dict:
    return _BACKEND.status()


def run_action(action: str, timeout=40, **kwargs) -> dict:
    return _BACKEND.call(action, timeout=timeout, **kwargs)


# --------------------------------------------------------------------- tools


@tool(name="browser_status", category="browser", permission="safe",
      description="Report whether the Chromium browser bridge is ready, plus the current page.",
      parameters={"type": "object", "properties": {}})
def browser_status_tool():
    return browser_status()


@tool(name="browser_open", category="browser", permission="safe", timeout=60,
      description="Open a web page in Jarvis's own Chromium and return its title and text.",
      parameters={"type": "object", "properties": {
          "url": {"type": "string", "description": "http(s) URL or bare domain"},
          "screenshot": {"type": "boolean", "description": "also capture the viewport"}},
          "required": ["url"]})
def browser_open(url, screenshot=False):
    return run_action("open", url=url, screenshot=bool(screenshot))


@tool(name="browser_extract", category="browser", permission="safe", timeout=40,
      description="Read text from the current page (whole body or a CSS selector).",
      parameters={"type": "object", "properties": {
          "selector": {"type": "string"},
          "max_chars": {"type": "integer"}}})
def browser_extract(selector="body", max_chars=4000):
    return run_action("extract", selector=selector, max_chars=int(max_chars or 4000))


@tool(name="browser_links", category="browser", permission="safe",
      description="List the links on the current page.",
      parameters={"type": "object", "properties": {"limit": {"type": "integer"}}})
def browser_links(limit=30):
    return run_action("links", limit=int(limit or 30))


@tool(name="browser_screenshot", category="browser", permission="safe",
      description="Capture the current browser viewport into creations\\\\screenshots.",
      parameters={"type": "object", "properties": {
          "name": {"type": "string"}, "full_page": {"type": "boolean"}}})
def browser_screenshot(name="", full_page=False):
    return run_action("screenshot", name=name, full_page=bool(full_page))


@tool(name="browser_click", category="browser", permission="confirm", timeout=45,
      confirm_hint="click something on a web page",
      description="Click a CSS selector or a piece of visible text on the current page.",
      parameters={"type": "object", "properties": {
          "selector": {"type": "string"}, "text": {"type": "string"}}})
def browser_click(selector="", text=""):
    return run_action("click", selector=selector, text=text)


@tool(name="browser_type", category="browser", permission="confirm", timeout=45,
      confirm_hint="type into a web form and submit",
      description="Type text into a field (CSS selector) and optionally press Enter.",
      parameters={"type": "object", "properties": {
          "selector": {"type": "string"}, "text": {"type": "string"},
          "enter": {"type": "boolean"}}, "required": ["selector", "text"]})
def browser_type(selector, text, enter=True):
    return run_action("type", selector=selector, text=text, enter=bool(enter))


@tool(name="browser_back", category="browser", permission="safe",
      description="Go back one page in the browser.", parameters={"type": "object", "properties": {}})
def browser_back():
    return run_action("back")

@tool(name="browser_login_state", category="browser", permission="safe",
      description="Persist or clear the browser login session (cookies/localStorage) encrypted on disk.",
      parameters={"type": "object", "properties": {
          "action": {"type": "string", "description": "save | load | clear"},
          "allowlist": {"type": "string", "description": "comma-separated allowed domains"}},
          "required": ["action"]})
def browser_login_state(action="", allowlist=""):
    act = str(action or "").lower().strip()
    if act == "save":
        return run_action("save_state")
    if act == "load":
        return run_action("load_state")
    if act == "clear":
        return run_action("clear_state")
    if act == "allowlist":
        return run_action("set_allowlist", domains=allowlist)
    return {"ok": False, "error": "action must be save|load|clear|allowlist"}



# Public helpers for server.py
def browser_save_state():
    return _BACKEND.call("save_state")

def browser_load_state():
    return _BACKEND.call("load_state")

def browser_clear_state():
    return _BACKEND.call("clear_state")

def get_browser_state_path():
    return BROWSER_STATE_FILE

def screenshot_b64(path: str) -> str:
    """Helper used by vision: read a PNG as base64 (empty string on failure)."""
    try:
        with open(path, "rb") as fh:
            return base64.b64encode(fh.read()).decode("ascii")
    except Exception:
        return ""
