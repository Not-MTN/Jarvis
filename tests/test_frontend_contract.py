"""Static + jsdom-backed contracts for the Electron front end.

The Python suite cannot open a browser, so this module checks the source-level
contracts and then delegates to ``tests/frontend_smoke.js`` when Node/jsdom are
installed. That companion test actually executes both renderer scripts, clicks
every button, and validates the rendered Spotify/lyrics/voice UI.
"""

import collections
import json
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
HUD = os.path.join(ROOT, "hud_app")
PAGES = ("index.html", "control.html")


def read_hud(name):
    with open(os.path.join(HUD, name), encoding="utf-8") as fh:
        return fh.read()


def read_root(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
        return fh.read()


def inline_script(html):
    return "\n".join(re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, re.S | re.I))


# --------------------------------------------------------------- shared modules
def test_both_pages_load_shared_and_voice_modules():
    for page in PAGES:
        html = read_hud(page)
        assert '<script src="jarvis-shared.js"></script>' in html
        assert '<script src="voice-engine.js"></script>' in html
        assert "window.JarvisShared" in html
        assert "SHARED.avatarSvg" in html
        assert "new window.JarvisVoice.Engine" in html


def test_control_center_offline_assets_and_private_telegram_qr():
    control = read_hud("control.html")
    assert '<script src="vendor/three.min.js"></script>' in control
    assert '<script src="vendor/qrcode-generator.js"></script>' in control
    assert "api.qrserver.com" not in control
    assert "cdnjs.cloudflare.com" not in control
    assert "code.createDataURL" in control
    for asset in ("three.min.js", "qrcode-generator.js", "THREE-LICENSE.txt", "QRCODE-LICENSE.txt"):
        assert os.path.isfile(os.path.join(HUD, "vendor", asset))


def test_expression_choreography_is_shared_and_accessible():
    for page in PAGES:
        assert '<link rel="stylesheet" href="avatar-motion.css" />' in read_hud(page)
    for page in ("ui/index.html", "ui/island.html"):
        assert '<link rel="stylesheet" href="../hud_app/avatar-motion.css" />' in read_root(page)
    css = read_hud("avatar-motion.css")
    assert "--pose-left-arm" in css and "--pose-right-arm" in css
    assert ".avatar-head-motion" in css and ".avatar-body-motion" in css
    assert "prefers-reduced-motion" in css and "body.reduce-motion" in css
    assert ".skin-card:focus-visible" in css and ".expr-card:focus-visible" in css
    assert "legacyDizzy" not in read_root("ui/island.html")
    preview = read_root("tools/preview_hud.py")
    assert "jarvis-preview-expression" in preview and "publishExpression" in preview
    assert "expressionUntil" in preview


def test_classic_avatar_is_the_restorable_default_everywhere():
    main = read_hud("main.js")
    assert "require('./jarvis-shared.js')" in main
    assert re.search(r"avatarSkin:\s*'classic'", main)
    assert "skinSchemaVersion: 2" in main
    assert "emptySongFill: 'status'" in main
    for page in PAGES:
        html = read_hud(page)
        assert "'classic'" in html
        assert "avatarSkin" in html
    control = read_hud("control.html")
    assert "ccRestoreClassicAvatar()" in control
    assert "Restore classic avatar" in control
    # The old separate 18-skin catalog is gone from the renderer.
    assert "const SENTINEL_SKINS = SHARED" in control
    assert control.count("const SENTINEL_SKINS =") == 1
    assert "18 RECOGNIZABLE" not in control


def test_exact_gallery_avatars_and_no_mouse_particles():
    shared = read_hud("jarvis-shared.js")
    assert "function avatarSvg(" in shared
    assert "avatarSvg," in shared
    for page in PAGES:
        html = read_hud(page)
        assert "SHARED.avatarSvg" in html
        assert "avatar-svg-host" in html
    control = read_hud("control.html")
    assert "SHARED.avatarSvg(skinId" in control
    assert "SHARED.avatarSvg(skin, color, size" in control
    assert "<canvas id=\"miniReactor\"" not in control
    index = read_hud("index.html")
    assert "particleCanvas" not in index
    assert "AMBIENT PARTICLE FIELD" not in index
    assert 'id="avatarArt"' in index
    assert 'id="avatarOrbBtn"' in index
    assert 'id="deckAvatarBtn"' not in index
    assert 'id="deckAvatarArt"' not in index
    assert 'id="deckAvatarLive"' not in index
    assert "id=\"deckAvatarPanel\"" in index
    assert "grid-template-columns: var(--deck-avatar-col) minmax(0, 1fr)" in index
    assert "@keyframes avatarGrow" not in index
    for stripped in ("avatarStage", "companion-ribbon", "lyrics-visualizer", "hudAmbient", "avatarMoodBubble", "hudLifeCards"):
        assert stripped not in index
    assert "renderAvatar(true)" in index
    assert "SHARED.avatarSvg(skin, color, 128" in index
    assert 'src="avatar-classic.svg?v=5"' in index
    assert 'id="avatarArtImg"' in index
    assert 'src="avatar-classic-head.svg?v=1"' in index
    assert 'id="avatarHeadImg"' in index
    assert "@keyframes avatarSoftBreathe" in index
    assert "@keyframes avatarSoftMusic" in index
    assert "@keyframes faceSettle" in index
    assert "#avatarOrbBtn .skin-svg-bot { animation: avatarAliveStrong" not in index
    assert "--head-x" in index and "--head-rot" in index and "--body-rot" in index
    assert 'class="avatar-wrap soft-aura"' in index
    assert ".avatar-wrap::before" in index
    assert "border: 0;" in index
    assert "avatar-face-rig" in index
    assert "avatar-expression-layer" not in index
    assert "avatar-reaction" in index
    assert "animateFaceTo(" in index
    assert "scheduleMicroExpression()" not in index
    assert "setActiveAvatarExpression" in index
    assert "width: var(--deck-rig-size); height: var(--deck-rig-size)" in index
    assert 'id="deckAvatarName"' not in index
    assert 'id="deckAvatarHint"' not in index
    assert "Equipped · Classic" not in index
    assert "padding: 4px 8px 4px calc(var(--avatar-size) + 8px)" in index
    assert "#islandShell.expanded #miniVinyl { display: none !important; }" in index
    assert "STATIC_AVATAR" in index
    assert 'xmlns="http://www.w3.org/2000/svg"' in index
    assert os.path.isfile(os.path.join(HUD, "avatar-classic.svg"))
    assert os.path.isfile(os.path.join(HUD, "avatar-classic-head.svg"))
    preview = read_root("tools/preview_hud.py")
    assert "STORAGE_KEY" in preview
    assert "applySettingsPatch" in preview
    assert "avatarSkin: 'classic'" in preview
    assert "window.location.assign('/control.html')" in preview
    assert "localStorage.setItem('jarvis-cc-tab', payload)" in preview
    assert "previewStyle" in preview
    assert "#020617 !important" in preview


def test_compact_island_is_minimal_and_controls_move_to_deck():
    index = read_hud("index.html")
    bar = index.split('<div id="islandBar"', 1)[1].split('<!-- Expanded 5-Tab Command Deck -->', 1)[0]
    assert bar.count("<button") == 1
    assert 'id="avatarOrbBtn"' in bar
    for moved in (
        "personaTag", "statusToast", "micEqBars", "smartTalkBtn", "dndBtn",
        "openStudioBtn", "drawerToggleBtn", "tgBadgePill", "focusBadgePill"
    ):
        assert f'id="{moved}"' not in bar
    for kept in ("avatarArt", "miniVinyl", "islandFlows", "lyricOrTitleText", "islandClock", "islandDate"):
        assert f'id="{kept}"' in bar
    assert "id=\"deckQuickActions\"" in index
    assert "island-actions" not in index
    assert "document.getElementById('islandBar').onclick" in index
    assert "document.getElementById('islandExpandArea').onclick" not in index
    assert 'id="smartTalkBtn"' in index
    for removed in ("openStudioBtn", "btnConvMode", "pttBtn", "talkModeBtn", "wakeBtn", "deckMicBtn", "voiceFixBtn", "hudAutoSpeakChk", "pane-expressions", "deckAvatarBtn", "deckAvatarArt", "deckAvatarLive", "deckAvatarImg"):
        assert f'id="{removed}"' not in index
    assert 'data-pane="expressions"' not in index
    for kept in ("dndBtn", "openFullAppBtn", "drawerToggleBtn", "tgBadgePill", "focusBadgePill"):
        assert f'id="{kept}"' in index


def test_legacy_island_uses_shared_gallery_and_minimal_pill():
    legacy = read_root("ui/island.html")
    assert '<script src="../hud_app/jarvis-shared.js"></script>' in legacy
    assert "const SKINS = SHARED.SKINS;" in legacy
    assert "SHARED.avatarSvg(" in legacy
    assert "18 UPGRADED SKINS" not in legacy
    assert "Quantum Zero" not in legacy
    assert "Skin (1/18)" not in legacy
    assert '<div class="hud-row">' not in legacy
    assert "<canvas" not in legacy
    assert '<div id="avatar-canvas"' in legacy
    assert 'id="legacy-clock"' in legacy and 'id="legacy-date"' in legacy
    assert "updateLegacyClock" in legacy
    assert "renderAmbientWidget()" not in legacy
    assert "/api/command" in legacy
    assert "/api/island/resize" in legacy


def test_preload_whitelists_spotify_status():
    preload = read_hud("preload.js")
    assert "get-spotify-status" in preload
    assert "ALLOWED_INVOKE" in preload and "ALLOWED_SEND" in preload


# --------------------------------------------------------------- settings / UI
def test_no_duplicate_element_ids():
    for page in PAGES:
        ids = re.findall(r'\bid="([^"]+)"', read_hud(page))
        duplicates = {key: count for key, count in collections.Counter(ids).items() if count > 1}
        assert not duplicates, f"{page} has duplicate ids: {duplicates}"


def test_empty_song_filler_is_one_setting_with_seven_choices():
    control = read_hud("control.html")
    index = read_hud("index.html")
    assert control.count('id="emptyFillSelect"') == 1
    assert index.count('data-fill="') == 7
    for fill in ("status", "quote", "focus", "agenda", "clock", "custom", "none"):
        assert f'data-fill="{fill}"' in index
        assert f'<option value="{fill}">' in control
    assert "emptyFillText()" in index
    assert "syncEmptyFillChips()" in index
    assert "ccSyncGranularUi()" in control


def test_animation_and_containment_css_exists():
    index = read_hud("index.html")
    assert index.count("@keyframes") >= 6
    assert "body.reduce-motion" in index
    assert "overflow: hidden" in index
    assert "min-height: 290px" in index and "max-height: 410px" in index
    assert "230px minmax(0, 1fr)" in index
    assert "lyricPop" in index and "islandSheen" in index and "deckIn" in index
    control = read_hud("control.html")
    assert "overflow: hidden" in control
    assert "min-width: 0" in control
    assert "body.reduce-motion" in control


def test_every_static_button_is_wired():
    for page in PAGES:
        html = read_hud(page)
        script = inline_script(html)
        unwired = []
        for tag in re.findall(r"<button\b[^>]*>", html, re.S | re.I):
            has_inline = re.search(r"\bonclick\s*=", tag, re.I) is not None
            has_data = re.search(r"\bdata-[\w-]+\s*=", tag, re.I) is not None
            match = re.search(r'\bid="([^"]+)"', tag)
            identifier = match.group(1) if match else ""
            if "${" in identifier:
                continue
            referenced = bool(identifier) and (
                f"getElementById('{identifier}')" in script or
                f"$id('{identifier}')" in script or
                f"#{identifier}" in script or
                f'"{identifier}"' in script or
                f"'{identifier}'" in script
            )
            if not (has_inline or has_data or referenced):
                unwired.append(tag[:120])
        assert not unwired, f"{page} has unwired buttons: {unwired[:5]}"


# ------------------------------------------------------------------- IPC / API
def _allowed_channels(preload, name):
    block = re.search(rf"const {name} = new Set\(\[(.*?)\]\);", preload, re.S)
    assert block, f"missing {name} in preload.js"
    return set(re.findall(r"'([^']+)'", block.group(1)))


def test_all_renderer_ipc_channels_are_whitelisted():
    preload = read_hud("preload.js")
    allowed = _allowed_channels(preload, "ALLOWED_INVOKE") | _allowed_channels(preload, "ALLOWED_SEND")
    for page in PAGES:
        html = read_hud(page)
        channels = set(re.findall(r"(?:ipc|ipcRenderer)\.(?:invoke|send)\(\s*['\"]([^'\"]+)", html))
        assert channels
        assert channels <= allowed, f"{page} uses unwhitelisted IPC: {channels - allowed}"


def test_all_static_ui_api_paths_are_registered(server):
    routes = {route.path for route in server.api.routes}
    seen = set()
    for relative in ("hud_app/index.html", "hud_app/control.html", "ui/island.html"):
        html = read_root(relative)
        # Paths appear as '/api/x', API + '/api/x', or inside template literals.
        # Ignore external URLs such as https://lrclib.net/api/get — only the
        # local core's API surface is being validated here.
        for match in re.finditer(r"/api/[A-Za-z0-9_/?=&.\-${}]+", html):
            prefix = html[max(0, match.start() - 60):match.start()]
            if re.search(r"https?://(?!127\.0\.0\.1|localhost)[A-Za-z0-9.-]+$", prefix):
                continue
            base = match.group(0).split("?")[0].split("${")[0].split("`")[0].split("'")[0].split('"')[0]
            if "$" in base or "{" in base or base.endswith("/"):
                continue
            seen.add(base)
            assert base in routes, f"{relative} calls unregistered API route {base}"
    assert len(seen) >= 60, f"expected the full UI API surface, found only {len(seen)} paths"


def test_new_core_routes_exist(server):
    routes = {route.path for route in server.api.routes}
    for route in ("/api/voice/diagnose", "/api/media/status", "/api/island/resize"):
        assert route in routes


def test_hud_npm_start_does_not_overwrite_the_electron_entrypoint():
    pkg = json.loads(read_hud("package.json"))
    assert pkg["main"] == "main.js"
    assert pkg["scripts"]["start"] == "electron ."
    assert not any("--outfile=main.js" in script for script in pkg["scripts"].values())


def test_windows_launchers_are_portable():
    batch = read_root("Start_Jarvis.bat")
    vbs = read_root("Launch_Jarvis.vbs")
    assert r"C:\Jarvis" not in batch
    assert r"C:\Jarvis" not in vbs
    assert "%~dp0" in batch and "JARVIS_HOME" in batch
    assert "taskkill /F /T /IM python" not in batch
    assert "taskkill /F /T /IM electron" not in batch
    assert "ScriptFullName" in vbs and "Start_Jarvis.bat" in vbs
    assert "get_storage_dir()" in read_root("core/diagnostics.py")


# ------------------------------------------------------------ full DOM smoke test
def test_frontend_dom_smoke():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is not installed")
    probe = subprocess.run(
        [node, "-e", "require.resolve('jsdom')"],
        cwd=ROOT, capture_output=True, text=True, timeout=20
    )
    if probe.returncode != 0:
        pytest.skip("jsdom is not installed (run: npm install --ignore-scripts)")
    result = subprocess.run(
        [node, os.path.join("tests", "frontend_smoke.js")],
        cwd=ROOT, capture_output=True, text=True, timeout=120
    )
    assert result.returncode == 0, (
        "frontend DOM smoke test failed:\n" + result.stdout + "\n" + result.stderr
    )
    assert "frontend smoke:" in result.stdout
