"""Browser bridge: URL safety, page actions against a fake Chromium, tool wiring."""

import os

import pytest


class FakeLocator:
    def __init__(self, page, selector):
        self.page, self.selector = page, selector

    @property
    def first(self):
        return self

    def inner_text(self, timeout=None):
        return self.page.text

    def click(self, timeout=None):
        self.page.clicks.append(("locator", self.selector))

    def fill(self, text, timeout=None):
        self.page.filled.append((self.selector, text))

    def press(self, key):
        self.page.pressed.append(key)


class FakeText:
    def __init__(self, page, text):
        self.page, self.text = page, text

    @property
    def first(self):
        return self

    def click(self, timeout=None):
        self.page.clicks.append(("text", self.text))


class FakePage:
    url = "https://example.com/"
    text = "Example Domain - this domain is for use in illustrative examples."

    def __init__(self):
        self.clicks, self.filled, self.pressed, self.shots = [], [], [], []
        self.goto_url = ""

    def goto(self, url, wait_until=None, timeout=None):
        self.goto_url = url
        self.url = url

    def wait_for_timeout(self, ms):
        pass

    def title(self):
        return "Example Domain"

    def inner_text(self, selector=None):
        return self.text

    def locator(self, selector):
        return FakeLocator(self, selector)

    def get_by_text(self, text, exact=False):
        return FakeText(self, text)

    def click(self, selector, timeout=None):
        self.clicks.append(("page", selector))

    def screenshot(self, path=None, full_page=False):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(b"\x89PNG fake")
        self.shots.append(path)

    def eval_on_selector_all(self, selector, script):
        return [{"text": "Docs", "href": "https://example.com/docs"},
                {"text": "dup", "href": "https://example.com/docs"},
                {"text": "mail", "href": "mailto:a@b.c"}]

    def go_back(self):
        self.url = "https://example.com/back"


@pytest.fixture()
def bridge(tmp_path, monkeypatch):
    from core import tools_browser
    monkeypatch.setattr(tools_browser, "SHOT_DIR", str(tmp_path / "shots"))
    thread = tools_browser._BrowserThread()
    thread._page = FakePage()
    thread._status.update({"state": "ready"})
    yield thread, tools_browser


def test_clean_url_accepts_and_rejects(bridge):
    _, mod = bridge
    assert mod.clean_url("example.com") == "https://example.com"
    assert mod.clean_url("http://example.com/a?b=1") == "http://example.com/a?b=1"
    for bad in ("", "file:///etc/passwd", "javascript:alert(1)", "ftp://x.com"):
        with pytest.raises(mod.BrowserCommandError):
            mod.clean_url(bad)


def test_open_extract_links_and_screenshot(bridge):
    thread, _ = bridge
    opened = thread._do_open(url="example.com")
    assert opened["url"] == "https://example.com"
    assert "Example Domain" in opened["title"]
    extracted = thread._do_extract(selector="main", max_chars=100)
    assert extracted["text"].startswith("Example Domain")
    links = thread._do_links(limit=5)
    assert links["count"] == 1  # duplicate + mailto filtered
    assert links["links"][0]["href"] == "https://example.com/docs"
    shot = thread._do_screenshot(name="test")
    assert os.path.exists(shot["path"]) and shot["bytes"] > 0


def test_click_and_type_record_actions(bridge):
    thread, _ = bridge
    thread._do_click(selector="#go")
    assert thread._page.clicks[-1] == ("page", "#go")
    thread._do_click(text="Sign in")
    assert thread._page.clicks[-1] == ("text", "Sign in")
    thread._do_type(selector="#q", text="hello", enter=False)
    assert thread._page.filled[-1] == ("#q", "hello")
    assert thread._page.pressed == []


def test_unknown_action_and_missing_selector_are_errors(bridge):
    thread, mod = bridge
    with pytest.raises(mod.BrowserCommandError):
        thread._do_click(selector="", text="")
    with pytest.raises(mod.BrowserCommandError):
        thread._do_type(selector="", text="x")
    result = thread.call("teleport")
    assert result["ok"] is False and "teleport" in result["error"]


def test_tools_use_the_injected_backend(bridge, monkeypatch):
    thread, mod = bridge
    calls = []

    class Backend:
        def status(self):
            return {"state": "ready", "url": "https://x.test"}

        def call(self, action, timeout=40, **kwargs):
            calls.append((action, kwargs))
            return {"ok": True, "action": action}

    monkeypatch.setattr(mod, "_BACKEND", Backend())
    assert mod.browser_status_tool()["state"] == "ready"
    assert mod.browser_open(url="https://x.test")["action"] == "open"
    assert mod.browser_click(selector="#a")["action"] == "click"
    assert mod.browser_type(selector="#q", text="hi", enter=True)["action"] == "type"
    assert [c[0] for c in calls] == ["open", "click", "type"]


def test_browser_tools_are_registered_with_right_permissions():
    from core import tool_registry
    tool_registry.ensure_builtin_tools()
    assert tool_registry.get("browser_open").permission == "safe"
    assert tool_registry.get("browser_click").permission == "confirm"
    assert tool_registry.get("browser_type").permission == "confirm"
    assert tool_registry.get("browser_screenshot").category == "browser"


def test_offline_planner_routes_urls_to_the_browser():
    from core import agent_loop
    assert agent_loop.offline_plan("open python.org")[0][0] == "browser_open"
    assert agent_loop.offline_plan("go to https://docs.python.org/3/")[0][1]["url"].startswith("https")
    # Plain "open spotify" must still launch the app, not the browser.
    assert agent_loop.offline_plan("open spotify")[0][0] == "launch_app"


def test_browser_endpoints(client, auth):
    status = client.get("/api/browser/status", headers=auth).json()
    assert status["ok"] is True and "state" in status
    assert client.get("/api/browser/status").status_code == 401
    missing = client.post("/api/browser/action", json={}, headers=auth)
    assert missing.status_code == 400
    unknown = client.post("/api/browser/action", json={"action": "fly"}, headers=auth)
    assert unknown.status_code == 400
    # Without Playwright installed the bridge answers gracefully instead of crashing.
    result = client.post("/api/browser/action", json={"action": "status"}, headers=auth).json()
    assert result["ok"] is True
