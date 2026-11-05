"""
J.A.R.V.I.S. OS - Self diagnostics
==================================
Shared by `doctor.py` (CLI) and the `/api/doctor` endpoint in `core/server.py`.

Everything here is read-only and side-effect free: it inspects packages, ports,
paths, the local server, Ollama, Telegram, Electron and secret storage, then
returns a structured report so a failing subsystem is easy to spot.
"""

import os
import sys
import json
import time
import socket
import shutil
import platform
import subprocess
import urllib.request

try:
    # Honour JARVIS_HOME / portable installs instead of assuming C:\Jarvis.
    from core.paths import get_base_dir, get_storage_dir, get_creations_dir
    ROOT_DIR = get_base_dir()
    STORAGE_DIR = get_storage_dir()
    CREATIONS_DIR = get_creations_dir()
except Exception:
    ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    if not os.path.isdir(ROOT_DIR):
        ROOT_DIR = r"C:\Jarvis"
    STORAGE_DIR = os.path.join(ROOT_DIR, "storage")
    CREATIONS_DIR = os.path.join(ROOT_DIR, "creations")
API_PORT = 17780

REQUIRED_MODULES = [
    ("fastapi", "web API"),
    ("uvicorn", "async server"),
    ("requests", "cloud AI + GitHub"),
    ("psutil", "process / focus shield"),
    ("numpy", "audio pipeline"),
    ("pyautogui", "keyboard & mouse control"),
    ("PIL", "screen vision"),
    ("pyperclip", "clipboard tools"),
    ("telethon", "personal Telegram MTProto"),
    ("edge_tts", "neural Jarvis voice"),
    ("cryptography", "planner vault crypto"),
]

OPTIONAL_MODULES = [
    ("faster_whisper", "speech-to-text"),
    ("sounddevice", "microphone capture"),
    ("soundfile", "audio io"),
    ("pygame", "audio playback"),
    ("kokoro_onnx", "offline TTS"),
    ("winsdk", "Spotify media sessions"),
]


def _import_version(name):
    try:
        mod = __import__(name)
    except Exception as e:
        return None, str(e).splitlines()[0][:120]
    version = getattr(mod, "__version__", None)
    if version is None:
        try:
            from importlib.metadata import version as pkg_version
            version = pkg_version(name.replace("_", "-"))
        except Exception:
            version = "?"
    return version, ""


def check_python():
    ok = sys.version_info >= (3, 10)
    return {
        "name": "Python runtime",
        "ok": ok,
        "detail": f"{platform.python_version()} on {platform.platform()}",
        "fix": "" if ok else "Install Python 3.11+ (64-bit) and recreate the venv.",
    }


PIP_NAMES = {
    "PIL": "pillow",
    "edge_tts": "edge-tts",
    "faster_whisper": "faster-whisper",
    "kokoro_onnx": "kokoro-onnx",
    "winsdk": "winsdk",
}


def pip_name(module_name: str) -> str:
    return PIP_NAMES.get(module_name, module_name.replace("_", "-"))


def check_modules(include_optional=True):
    checks = []
    for name, purpose in REQUIRED_MODULES:
        version, err = _import_version(name)
        checks.append({
            "name": f"module:{name}",
            "ok": version is not None,
            "detail": f"{version} ({purpose})" if version else f"missing - {purpose}: {err}",
            "fix": "" if version else f'pip install "{pip_name(name)}"',
        })
    if include_optional:
        for name, purpose in OPTIONAL_MODULES:
            version, err = _import_version(name)
            checks.append({
                "name": f"optional:{name}",
                "ok": version is not None,
                "detail": f"{version} ({purpose})" if version else f"missing ({purpose}) - {err}",
                "optional": True,
                "fix": "" if version else f'pip install "{pip_name(name)}"',
            })
    return checks


def check_paths():
    checks = []
    for label, path in [
        ("project root", ROOT_DIR),
        ("storage", STORAGE_DIR),
        ("tts cache", os.path.join(STORAGE_DIR, "tts_cache")),
        ("creations", CREATIONS_DIR),
    ]:
        exists = os.path.isdir(path)
        writable = False
        if exists:
            probe = os.path.join(path, ".write_probe")
            try:
                with open(probe, "w", encoding="utf-8") as f:
                    f.write("ok")
                os.remove(probe)
                writable = True
            except Exception:
                writable = False
        checks.append({
            "name": f"path:{label}",
            "ok": exists and writable,
            "detail": f"{path} ({'writable' if writable else 'NOT writable' if exists else 'missing'})",
            "fix": "" if exists and writable else "Re-run Start_Jarvis.bat as the same Windows user and check folder permissions.",
        })

    try:
        usage = shutil.disk_usage(ROOT_DIR)
        free_gb = usage.free / (1024 ** 3)
        checks.append({
            "name": "disk space",
            "ok": free_gb > 2,
            "detail": f"{free_gb:.1f} GB free",
            "fix": "" if free_gb > 2 else "Free up disk space; Whisper models and TTS cache need room.",
        })
    except Exception as e:
        checks.append({"name": "disk space", "ok": False, "detail": str(e), "fix": "Check the drive letter."})
    return checks


def _port_state(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.25)
        return s.connect_ex(("127.0.0.1", port)) == 0


def check_ports(core_required=True):
    expect = [
        (API_PORT, "Jarvis core API", core_required),
        (17779, "Agent Studio", False),
        (17782, "Biometric Lab", False),
        (11434, "Ollama", False),
    ]
    checks = []
    for port, label, required in expect:
        open_now = _port_state(port)
        checks.append({
            "name": f"port:{port}",
            "ok": open_now if required else True,
            "detail": (f"{label} is {'listening' if open_now else 'not running'}" +
                       (" (preflight: checked before launch)" if port == API_PORT and not core_required else "")),
            "optional": not required,
            "fix": "" if open_now or not required else "Start Jarvis (Start_Jarvis.bat) or check server_debug.log.",
        })
    return checks


def read_api_token():
    try:
        with open(os.path.join(STORAGE_DIR, "api_token.txt"), "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""


def check_server(timeout=3.0):
    token = read_api_token()
    url = f"http://127.0.0.1:{API_PORT}/api/health"
    try:
        req = urllib.request.Request(url, headers={"X-Jarvis-Token": token} if token else {})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        return [{
            "name": "core server",
            "ok": bool(data.get("ok")),
            "detail": (f"v{data.get('version', '?')} | mode={data.get('mode')} | "
                       f"ai={data.get('aiBadge')} | telegram={'linked' if data.get('telegram', {}).get('authorized') else 'not linked'}"),
            "fix": "",
        }]
    except Exception as e:
        return [{
            "name": "core server",
            "ok": False,
            "detail": f"no response on 127.0.0.1:{API_PORT} ({e})",
            "fix": "Run Start_Jarvis.bat, then check storage\\server_debug.log.",
        }]


def check_ollama():
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=1.5) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        models = [m.get("name") for m in data.get("models", []) if m.get("name")]
        return [{
            "name": "ollama (local AI)",
            "ok": True,
            "detail": f"{len(models)} model(s): " + (", ".join(models[:6]) or "none pulled"),
            "optional": True,
            "fix": "" if models else "ollama pull qwen2.5:7b",
        }]
    except Exception:
        return [{
            "name": "ollama (local AI)",
            "ok": False,
            "detail": "not running - cloud API keys will be used instead",
            "optional": True,
            "fix": "Install/start Ollama if you want offline intelligence.",
        }]


def check_telegram():
    checks = []
    session = None
    for ext in (".session", ".session-journal"):
        candidate = os.path.join(STORAGE_DIR, "jarvis_tg_user" + ext)
        if os.path.exists(candidate):
            session = candidate
            break
    checks.append({
        "name": "telegram session",
        "ok": bool(session),
        "detail": "session file present" if session else "no session yet - link with QR Login in the HUD",
        "optional": True,
        "fix": "" if session else "Open Telegram panel -> QR Login.",
    })

    api_cfg_ok = False
    try:
        with open(os.path.join(STORAGE_DIR, "ai_config.json"), "r", encoding="utf-8") as f:
            cfg = json.load(f)
        api_cfg_ok = bool(str(cfg.get("telegram_api_id", "")).strip() and str(cfg.get("telegram_api_hash", "")).strip())
    except Exception:
        pass
    checks.append({
        "name": "telegram api_id",
        "ok": api_cfg_ok,
        "detail": "using your own my.telegram.org api_id/api_hash" if api_cfg_ok
                  else "using the shared Telegram Desktop fallback credentials",
        "optional": True,
        "fix": "" if api_cfg_ok else "Get api_id/api_hash from my.telegram.org and paste them in Vault -> Telegram API.",
    })
    return checks


def check_electron():
    exe = os.path.join(ROOT_DIR, "hud_app", "node_modules", "electron", "dist", "electron.exe")
    found = os.path.exists(exe)
    node = shutil.which("node")
    return [{
        "name": "electron HUD",
        "ok": found or bool(node),
        "detail": ("electron.exe bundled" if found else
                   ("node found, run npm install in hud_app" if node else "neither electron.exe nor node found")),
        "fix": "" if found or node else "cd C:\\Jarvis\\hud_app && npm install",
    }]


def check_secrets():
    checks = []
    encrypted = 0
    plaintext = 0
    try:
        with open(os.path.join(STORAGE_DIR, "ai_config.json"), "r", encoding="utf-8") as f:
            cfg = json.load(f)
        for k, v in cfg.items():
            if (k.endswith("_key") or k.endswith("_token")) and str(v).strip():
                if str(v).startswith("dpapi:"):
                    encrypted += 1
                else:
                    plaintext += 1
    except Exception:
        pass
    secure_os = sys.platform.startswith("win")
    checks.append({
        "name": "secret encryption (DPAPI)",
        "ok": (plaintext == 0) if secure_os else True,
        "detail": (f"{encrypted} encrypted, {plaintext} plaintext" if secure_os else
                   "non-Windows host - DPAPI unavailable, secrets stay plaintext"),
        "fix": "" if plaintext == 0 or not secure_os else "Save the Vault once to re-encrypt every stored key.",
    })

    token_file = os.path.join(STORAGE_DIR, "api_token.txt")
    checks.append({
        "name": "api token",
        "ok": os.path.exists(token_file),
        "detail": "local API token present" if os.path.exists(token_file) else "no token yet (created on next boot)",
        "fix": "" if os.path.exists(token_file) else "Start the server once.",
    })

    git_cfg = os.path.join(ROOT_DIR, ".git", "config")
    token_in_remote = False
    try:
        with open(git_cfg, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if "url = https://" in line and "@github.com" in line:
                    token_in_remote = True
    except Exception:
        pass
    checks.append({
        "name": "git remote token",
        "ok": not token_in_remote,
        "detail": "remote URL contains an embedded token" if token_in_remote else "no token embedded in .git/config",
        "fix": "" if not token_in_remote else "Jarvis scrubs it automatically on next boot (token moves to DPAPI storage).",
    })
    return checks


def collect_report(deep=True, preflight=False):
    checks = []
    checks.append(check_python())
    checks.extend(check_paths())
    checks.extend(check_ports(core_required=not preflight))
    if deep:
        checks.extend(check_modules(include_optional=True))
        if not preflight:
            checks.extend(check_server())
        checks.extend(check_ollama())
        checks.extend(check_telegram())
        checks.extend(check_electron())
    else:
        checks.extend(check_modules(include_optional=False))
        checks.extend(check_secrets())

    required = [c for c in checks if not c.get("optional")]
    failed_required = [c for c in required if not c["ok"]]
    failed_optional = [c for c in checks if c.get("optional") and not c["ok"]]
    return {
        "ok": len(failed_required) == 0,
        "generatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "root": ROOT_DIR,
        "summary": {
            "total": len(checks),
            "requiredFailed": len(failed_required),
            "optionalFailed": len(failed_optional),
        },
        "checks": checks,
        # Rich entries (name + detail + fix) for required failures, so the CLI and the
        # HUD can show a next step without re-scanning the checks list.
        "failed": [
            {"name": c["name"], "detail": c.get("detail", ""), "fix": c.get("fix", "")}
            for c in failed_required
        ],
        "failedNames": [c["name"] for c in failed_required],
        "warnings": [c["name"] for c in failed_optional],
    }


if __name__ == "__main__":
    print(json.dumps(collect_report(), indent=2))
