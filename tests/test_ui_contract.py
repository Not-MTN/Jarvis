"""Static contracts for the Electron HUD: CSP, preload bridge, token injection."""

import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
HUD = os.path.join(ROOT, "hud_app")


def read(name):
    with open(os.path.join(HUD, name), encoding="utf-8") as f:
        return f.read()


def test_both_pages_declare_a_csp():
    for page in ("index.html", "control.html"):
        html = read(page)
        assert "Content-Security-Policy" in html
        assert "default-src 'self'" in html
        assert "connect-src 'self' http://127.0.0.1:*" in html


def test_renderers_no_longer_require_node():
    for page in ("index.html", "control.html"):
        html = read(page)
        assert "require('electron')" not in html
        assert "window.jarvisIpc" in html


def test_main_process_isolates_renderers():
    main = read("main.js")
    assert main.count("nodeIntegration: false") >= 2
    assert main.count("contextIsolation: true") >= 2
    assert "preload: path.join(__dirname, 'preload.js')" in main
    assert "onBeforeSendHeaders" in main
    assert "X-Jarvis-Token" in main


def test_preload_exposes_narrow_bridge():
    preload = read("preload.js")
    assert "contextBridge.exposeInMainWorld" in preload
    assert "nodeIntegration" not in preload
    for channel in ("get-ui-settings", "save-ui-settings", "jarvis-chat", "relink-spotify", "get-spotify-status"):
        assert channel in preload
    assert "require('fs')" not in preload


def test_island_text_is_clamped():
    html = read("index.html")
    assert "text-overflow: ellipsis" in html
    # The dynamic island must never push the right-hand buttons off the pill.
    assert re.search(r"min-width: 0", html) is not None
