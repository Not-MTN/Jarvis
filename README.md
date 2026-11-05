# J.A.R.V.I.S. — Personal AI Operating System

A local-first AI OS for Windows 11: an always-on-top holographic HUD, a full Master
Control Center, a hybrid cloud/local brain, an agent that actually operates the machine and
the web, six specialist bots, a 400 ms Focus Shield, and a personal Telegram messenger
(DMs, groups, channels, media).

Everything runs on your machine. The only outbound traffic is what you enable:
your own AI provider keys, GitHub, and Telegram MTProto.

---

## Quick start

```bat
:: one-time
cd C:\Jarvis
pip install -r requirements.txt

:: every time
Start_Jarvis.bat
```

`Start_Jarvis.bat` runs the **boot doctor**, checks for Telethon, launches the
Python core and Spotify daemon, then opens the Electron HUD plus the Control Center
(`--control-center`). It does not install or update dependencies at startup; use
`pip install -r requirements.txt` when setting up or updating the environment.
The old `core/main.py` voice CLI is retired; use the launcher or `python core/server.py`.

If anything looks wrong, run the doctor — it prints one line per subsystem with a fix:

```bat
python doctor.py            :: human report
python doctor.py --json     :: machine report (same shape as GET /api/doctor)
python doctor.py --fix      :: create missing folders first
python doctor.py --quiet    :: exit code only (0 = all required checks pass)
```

---

## Architecture

| Piece | File | Port |
|---|---|---|
| Core API + WebSocket + HUD/Studio HTML | `core/server.py` | `17780` |
| Telethon MTProto client (personal Telegram) | `core/server.py` | outbound |
| Self-diagnostics engine (shared by CLI + API) | `core/diagnostics.py` | — |
| Doctor CLI | `doctor.py` | — |
| HUD + Control Center renderer | `hud_app/index.html`, `hud_app/control.html` | — |
| Electron shell | `hud_app/main.js` (+ `hud_app/preload.js`) | — |
| Spotify daemon | `services/spotify/spotify_daemon.py` | — |
| Agent Studio | `agents/studio_server.py` | `17779` |
| Biometric lab | `ui/` | `17782` |
| Ollama (optional local brain) | you install it | `11434` |

Startup lock: `127.0.0.1:17777` (a second core exits instead of double-spawning).

---

## 🔧 What to Install (Local + Online)

Jarvis runs **locally** (your PC) + **online** (cloud APIs). For full power:

### Required (already in `pip install -r requirements.txt`)
```bat
pip install -r requirements.txt
# includes: fastapi, uvicorn, telethon, psutil, pillow, pyautogui, pyperclip, cryptography, playwright, edge-tts, sounddevice, soundfile, pygame, faster-whisper
```

### Recommended Add-ons (pick what you need)

**1) Voice & Wake Word** — talk to Jarvis hands-free
```bat
pip install faster-whisper sounddevice soundfile edge-tts pygame
# Optional offline TTS (local, no internet): 
pip install kokoro-onnx
# Download Kokoro models from https://huggingface.co/hexgrad/Kokoro-82M
# Put kokoro-v0_19.onnx + voices-v1.0.bin in C:\Jarvis\core\
# Optional GPU acceleration:
pip install nvidia-cublas-cu12 nvidia-cudnn-cu12
```
- Test: Control Center → Operations → Wake Word → Toggle ON → say "Jarvis, what time is it?"
- If mic fails: check Windows Settings → Privacy → Microphone → allow Electron
- Browser fallback: HUD mic button uses Web Speech API (no install needed)

**2) Browser Automation** — let Jarvis click/type/post anywhere
```bat
pip install playwright
python -m playwright install chromium
```
- Gives Jarvis `browser_open/click/type/extract` tools + encrypted login persistence
- For Instagram/TikTok/X posting: log in once via Jarvis browser, it stays logged in

**3) Local AI Brain** — private, offline, free (no API keys)
```bat
# Install Ollama from https://ollama.com/download
ollama pull qwen2.5:7b
ollama pull qwen2.5-coder:7b   # for coding tasks
ollama pull nomic-embed-text   # for memory search
```
- Vault will show "LOCAL // QWEN" when using Ollama
- If Ollama not running, Jarvis auto-falls back to cloud

**4) Cloud AI** — strongest models (optional, pick one)
- **OpenAI**: https://platform.openai.com/api-keys → paste in Vault → GPT-4o
- **OpenRouter**: https://openrouter.ai/keys → access DeepSeek, Claude, etc.
- **Gemini**: https://aistudio.google.com/app/apikey → Gemini 2.5 Pro
- **Groq**: https://console.groq.com/keys → Llama 3.3 70B (fast)
- **NVIDIA**: https://build.nvidia.com → Nemotron

**5) Full Internet Reach** — see/post everywhere
```bat
pip install yt-dlp   # YouTube transcripts + TikTok/IG downloads
# For X/Twitter API posting (optional):
# Get Bearer Token at https://developer.twitter.com → paste in Vault as X_BEARER_TOKEN
```
- Now Jarvis can: read any webpage, YouTube transcript, X thread, IG post, TikTok, GitHub, news
- Posting: Jarvis uses browser automation — open any site, log in, Jarvis can post pics/videos/stories

**6) Telegram Persistence** — never log out again
- No install needed! Just QR Login once → session saved to `storage\jarvis_tg_user.session`
- **Fixed in v19.6**: graceful shutdown now preserves session (was killed by taskkill)
- Backup: `storage\backups\jarvis_tg_session_backup.session` auto-created
- If still logging out: check antivirus isn't deleting `.session` files; add `C:\Jarvis\storage` to exclusions

### Verify Everything
```bat
python doctor.py                 # human report
python doctor.py --json          # machine report
python -m pytest tests -q        # 209 tests
```

| Feature | Needs Install? | Without It |
|---------|---------------|------------|
| Chat + Agent | ✅ Nothing | Full, via Ollama or cloud |
| Telegram DMs | ✅ Nothing (Telethon included) | QR login required once |
| Voice talk | ⚠️ faster-whisper + sounddevice | Text chat still works |
| Browser/post | ⚠️ playwright | Web search/fetch still work |
| YouTube transcript | ⚠️ yt-dlp | Page content still via jina |
| Local brain | ⚠️ Ollama app | Cloud fallback |

All installs degrade gracefully — missing deps show install hints in UI, never crash.


---

## Privacy and safety notes (foundation update)

- General model calls no longer attach unrelated Telegram messages. Saved memory and
  automatic web lookups are off by default; Options enables them explicitly. Ordinary
  chat text, previous turns, and explicitly requested content can still be sent to
  the selected cloud provider; local-first is not a guarantee of offline operation.
- Telegram AI Reply prepares a draft for review; press Send to send it. Drafting can
  transmit the selected chat history to a configured cloud model.
- Incoming Telegram remote agent commands are disabled pending a security redesign.
- The separate biometric lab is experimental and must not be used for authentication.
  Auxiliary studio services are loopback-only and have browser-origin guards, not
  protection from malicious processes already running as your user.
- On Windows, config saves fail rather than write new plaintext secrets if DPAPI fails.
  On other systems DPAPI is unavailable and secrets can still be stored in plaintext.
  Existing plaintext data should be treated as sensitive.

## Security model (v19.1)

* **Local API token.** On first boot the core writes `storage\api_token.txt`
  (48 hex chars, user-only ACL). Every `/api/*` and `/ws` request must carry
  `X-Jarvis-Token`. The Electron main process injects the header for renderer
  requests via `webRequest.onBeforeSendHeaders`, so page JavaScript never sees it.
  Public exceptions: `/`, `/studio`, `/api/health`.
* **Locked-down CORS.** Only `null` (Electron `file://`) and the local origins are
  allowed — a random website cannot call the API even if it learns the port.
* **Destructive endpoints require confirmation.** `POST /api/shutdown` needs
  `{"confirm": "SHUTDOWN"}`.
* **Secrets at rest.** API keys, GitHub/Vercel/Telegram tokens are encrypted with
  Windows DPAPI (`dpapi:` prefix, per-user, per-machine) before hitting
  `storage\ai_config.json`. Legacy plaintext keys are migrated automatically on boot.
* **Renderer isolation.** `nodeIntegration: false`, `contextIsolation: true`, a
  narrow `preload.js` bridge with channel allow-lists, CSP on both HTML pages.
* **Patch applier allow-list.** Upgrade files may only target `C:\Jarvis` (never
  `.git`, `node_modules`, `storage`, `creations`, or `ai_config.json`).
* **Git tokens are never in `.git/config`.** If a legacy remote was patched with a
  token, boot scrubs it (backup: `.git\config.token-backup`) and moves the token into
  DPAPI storage.
* **Crash recovery.** Focus Shield writes `storage\focus_flag.json`; if the core dies
  mid-session, next boot un-mutes Windows notifications and tells you.

The API docs endpoints are intentionally disabled (`/docs`, `/openapi.json` → 404).

---

## Personal Telegram (MTProto)

1. Control Center → **Telegram** → **QR Login** (fastest) or phone number → **Send Code** → 5-digit code / 2FA password.
2. Every personal DM, group and channel appears in the left chat list with unread counts.
3. Clicking a chat loads history, marks it read, and enables two-way sending.
4. Depth features: server-side search across all chats, reply-quoting, delete,
   forward, typing indicators, photo/document media download, and `Load older messages`
   paging. Live incoming messages are mirrored into the chat list as they arrive.

For production-grade limits, create your own `api_id` / `api_hash` at
[my.telegram.org](https://my.telegram.org) and paste them in **Vault → Telegram API**.
Without them Jarvis uses a shared fallback and logs a warning (it can be rate-limited).

---

## Focus Shield & study timer

* Enforced every **400 ms**: distracting processes are terminated and distracting
  browser tabs are closed/minimized while notifications are silenced (registry + DND).
* **Shield levels:** `light` (notifications only), `standard` (default: apps + tabs),
  `deep` (instant re-block, 350 ms cooldown).
* Per-category toggles (`blockApps`, `blockTabs`), an allow-list (`allowedProcs`) that is
  never touched, and a **pause budget** that auto-resumes the session when spent.
* Milestone callouts at 5 minutes and 1 minute remaining, XP per completed session, and
  daily stats/streaks in `storage\focus_stats.json` (`GET /api/focus/stats`).
* Voice commands: “start focus for 45 minutes to finish the report”, “pause focus”,
  “how long left in focus”, “shield level deep”, “focus stats”, “stop focus”.

---

## Specialist bots

`ATLAS` (coding/3D), `NOVA` (ventures), `PRISM` (visuals), `QUANT` (finance),
`ORACLE` (research), `SOPHIA` (study). Jarvis auto-hands off, the Dynamic Island and HUD
avatar swap to the active bot, live progress percentages stream over the WebSocket, and
you can steer a running bot at any time and return to Jarvis while it keeps working.

---

## Intelligence layer

* Provider cascade: `openrouter → groq → gemini → nvidia_nim → openai → ollama`
  (configurable through `POST /api/ai_route`).
* **Circuit breaker:** two consecutive failures cool a provider for 30 s → up to 10 min,
  then it is retried automatically. `GET /api/ai_health` shows calls, success rate,
  latency, cooldowns and which credentials exist (never the keys).
* **Local-first routing:** trivial commands and `ai_prefer_local` prefer Ollama when it
  is running, saving cloud tokens.
* **Memory relevance:** the neural memory graph is ranked per prompt instead of dumping
  the first ten nodes; `GET /api/memory/search?q=` searches it.
* **Daily briefing:** configurable time (`GET/POST /api/briefing`), spoken summary of
  focus stats, streak, unread Telegram chats and bot activity.

---

## Agent mode: Jarvis actually does things (v19.3)

Chat is no longer only a dispatcher. Prefix a request with `agent:` (or say
*"use the agent to ..."*) and Jarvis runs an autonomous **plan → act → observe → answer**
loop, calling real tools on this PC and on the internet until the goal is met or it needs
your approval. The **Control Center → Operations → Agent** tab shows the same thing with
buttons, including a live mode badge and the tool catalog.

* **33 tools, three permission tiers** (`core/tool_registry.py`, `core/tools_pc.py`,
  `core/tools_web.py`, `core/tools_browser.py`, `core/vision.py`):

  | tier | behaviour | examples |
  |---|---|---|
  | `safe` | runs immediately | `system_info`, `list_processes`, `search_files`, `list_dir`, `read_text_file`, `list_windows`, `clipboard_read`, `screenshot_text`, `disk_usage`, `internet_status`, `web_search`, `fetch_url`, `github_api`, `read_rss`, `browser_status`, `browser_open`, `browser_extract`, `browser_links`, `browser_screenshot`, `browser_back`, `vision_status`, `look_at_screen`, `read_image` |
  | `confirm` | asks once per run | `write_text_file`, `launch_app`, `focus_window`, `clipboard_write`, `download_file`, `browser_click`, `browser_type`, forged tools |
  | `dangerous` | asks every time + always audited | `kill_process`, `shell` |

* **Hard guardrails** — secret-looking files (`api_token`, keys, `.env`, `storage\`) are
  refused by the read tools; `shell` blocks `format`, `del /f`, `shutdown`, `diskpart`,
  `bcdedit`, `mkfs`, `dd if=`, `rm -rf /` and friends; downloads only land in
  `creations\downloads`; every call has a timeout, truncated output and an audit row
  (`tool.<name>`).
* **Smart, and works offline** — `core/agent_loop.py` uses the best brain it can reach and
  degrades cleanly. `GET /api/agent/capabilities` reports the mode:

  | mode | needs | behaviour |
  |---|---|---|
  | `full` | an API key | cloud JSON tool-calling |
  | `offline-llm` | Ollama on `127.0.0.1:11434` | local model, same tools, no internet |
  | `tools-only` | internet only | deterministic planner for common goals |
  | `degraded` | nothing | local tools + rule-based answers |

* **Endpoints** — `GET /api/agent/tools` (catalog + `summary()`),
  `GET /api/agent/capabilities`, `POST /api/agent/run`
  (`{goal, maxSteps}`; `maxSteps` capped at 12). A run needing approval returns
  `needsConfirmation` and a short-lived `approvalId`. Review the exact arguments and
  approve once via `POST /api/agent/approve_step` with `{approvalId, confirm:"APPROVE"}`.
  Only that action runs; the agent does not automatically resume. Bulk and tool-name-only
  approval are disabled in the API.
* **Chat & voice** — `agent: <goal>` works in `/api/chat_sync`, the SSE
  `/api/chat_stream` (steps are appended to the reply and returned in the `done` event)
  and through the HUD composer, so spoken goals work too.

---

## Autonomy stack (v19.4)

Seven upgrades that turn the agent from "calls tools" into "gets things done alone".

### 1. Plan memory — `core/plan_memory.py`
Every successful run is distilled into a reusable plan (tool names + arguments).
A similar goal replays it instantly: **no model call, no latency, works offline**, and
`confirm` tools still ask. Stale plans self-heal — a failing step drops the replay and
falls back to reasoning. `GET /api/memory/plans`, `POST /api/memory/plans/forget`
(`{all:true, confirm:"FORGET"}` clears). `agent` responses carry `reusedPlan` + `planScore`.

### 2. Browser control — `core/tools_browser.py`
Eight Playwright tools: `browser_open`, `browser_extract`, `browser_links`,
`browser_screenshot`, `browser_click`(confirm), `browser_type`(confirm), `browser_back`,
`browser_status`. One long-lived Chromium on its own thread (the sync API is thread-affine),
only `http(s)` URLs, screenshots in `creations\screenshots`. `GET /api/browser/status`,
`POST /api/browser/action {action, args, confirm}`. Needs
`pip install playwright && python -m playwright install chromium`; without it everything
degrades to a clear hint. Say *"open python.org"* and the planner routes it to the browser.

### 3. Vision — `core/vision.py`
`look_at_screen(question)`, `read_image(path, question)`, `vision_status`. Screenshots are
captured (mss → PIL → screen tools), base64-encoded and sent through a provider cascade:
OpenAI → Gemini → OpenRouter → NVIDIA NIM → xAI. No key, no upload. `GET /api/vision/status`,
`POST /api/vision/describe {question, path?}`. "What's on my screen?" now means *what is
literally on the screen*, not an OCR guess.

### 4. Wake word — `core/wake_word.py`
Ambient listening with a 50 ms energy gate and Faster-Whisper transcription of just the spoken
snippet. Fuzzy matching tolerates one typo per word ("jarvus", "jervis") and rejects noise
("harvest"). `GET /api/wake`, `POST /api/wake {enabled, phrase, sensitivity}`,
`POST /api/wake/test {text}`. Detection acknowledges ("Yes, sir?") and routes the rest of the
sentence; audio never leaves the machine. Toggle it from **Operations → Agent**.

### 5. Proactive daemons — `core/daemons.py`
Five quiet checks: disk guard (<10 GB / >92 %), backup freshness (>30 h), update watcher
(commits behind origin), connection watcher (announces coming back online) and memory
janitor (>500 entries). Six-hour cooldown per finding, quiet hours (23:00–08:00) buffer
alerts into one digest. `GET /api/daemons`, `POST /api/daemons {enabled, intervalMin,
quietStart, quietEnd, jobs}`, `POST /api/daemons/run {job?}`, `POST /api/daemons/flush`.
**Operations → Daemons** shows the schedule, last result and a Run button per check.

### 6. Tool forge — `core/tool_forge.py`
Jarvis writes new tools and proves they work before trusting them:
`propose()` (model-drafted, template fallback) → `validate_code()` (AST audit: module
allow-list, no `subprocess`/`ctypes`/`eval`/`exec`, no file writes, no dunder spelunking,
`TOOL_SPEC` + `run(args)` contract) → `test_tool()` (isolated `-I` subprocess, 12 s timeout)
→ `install()` (writes `tools\generated\<name>.py`, registers in the live registry, persists
`storage\forge_registry.json`) → `remove()`. Endpoints: `GET /api/forge`,
`POST /api/forge/{propose,test,install,remove}`; install needs `confirm:"INSTALL"`, remove
needs `"REMOVE"`. UI: **Operations → Agent → Tool Forge**.

### 7. Packaging & release — `packaging/`, `package.json`, `.github/workflows/release.yml`
`packaging/jarvis.spec` freezes the core with PyInstaller (hidden imports for every lazily
imported module, optional libs included only if present). `packaging/build_windows.ps1` runs
the whole chain and prints the installer SHA-256. `package.json` drives electron-builder
(NSIS, per-user install, desktop + Start-menu shortcuts) and ships the frozen core as
`resources/jarvis-core`; `hud_app/main.js` prefers that binary over the venv Python. Tag
`v19.4.0` and CI builds, tests, and attaches the installer + checksums to the release.

| new endpoint | what it does |
|---|---|
| `GET /api/memory/plans`, `POST /api/memory/plans/forget` | inspect / clear remembered plans |
| `GET /api/browser/status`, `POST /api/browser/action` | drive Chromium |
| `GET /api/vision/status`, `POST /api/vision/describe` | look at a screen or an image |
| `GET/POST /api/wake`, `POST /api/wake/test` | wake word control + simulation |
| `GET/POST /api/daemons`, `POST /api/daemons/run|flush` | proactive checks |
| `GET /api/forge`, `POST /api/forge/propose|test|install|remove` | self-authored tools |

---
## Operations: streaming, logs, backups, audit (v19.2)

Everything below lives behind the token and is reachable from the Control Center's
**Dr. Jarvis → Operations** panel (Doctor · AI Brain · Logs · Audit · Backups · Schedule).

* **Streaming chat** — `POST /api/chat_stream` (SSE) acknowledges the command instantly,
  emits heartbeats while tools/bots work, then streams the reply in readable slices.
  The HUD consumes it with a live timer and falls back to `/api/chat_sync` automatically.
* **Log rotation** — `storage\server_debug.log` rotates at 5 MB, keeping 3 archives
  (`core/logging_utils.RotatingStream`). `GET /api/logs?tail=200&source=server|studio|spotify`.
* **Audit trail** — `storage\audit.log` (JSONL, rotating) records shell commands, patch
  applies, git push/pull, config saves, backups, focus/bot cancellation and shutdown.
  `GET /api/audit?limit=100`.
* **Backups** — `GET/POST /api/backup`: create (memory, focus stats, Telegram cache, UI
  settings, bot state — secrets excluded unless `includeSecrets`), restore with
  `{"action":"restore","confirm":"RESTORE"}`. One automatic backup per 24 h, 10 kept.
* **Rate limiting** — per-route buckets (120/min general, 30/min chat, 10/min doctor,
  6/min backup) return `429` with `Retry-After`. Query-string tokens are now accepted for
  `GET` only.
* **Sessions** — `POST /api/chat_sync` and `/api/chat_stream` accept `sessionId`; the last
  40 turns are kept per session (`GET /api/sessions`, `POST /api/sessions/clear`), so the
  HUD and Control Center no longer share one global reply slot.
* **Bot control** — `POST /api/team_cancel` stops one specialist (`teamId`) or all of them;
  missions check the flag between model calls and persist progress to
  `storage\bot_state.json` so restarts keep their status.
* **Schedules** — `GET/POST /api/focus/schedule` adds recurring weekly blocks
  (`days`, `start`, `end`, `minutes`, `level`), `start_now`, and automatic Pomodoro cycles
  (`enabled`, `workMin`, `breakMin`, `cycles`).
* **Semantic memory** — memory recall uses local Ollama embeddings
  (`nomic-embed-text`, override with `ollama_embed_model`) and caches vectors in
  `storage\memory_embeddings.json`; keyword ranking remains the fallback.
  `GET /api/memory/search?q=` reports the `mode` it used.
* **Offline voice** — set `voice_offline: true` in the vault to prefer Kokoro
  (`core/voice.py` models) before edge-tts and the SAPI fallback.
* **Autostart** — `GET/POST /api/autostart` toggles the `HKCU\...\Run` entry that launches
  `Launch_Jarvis.vbs` at login.
* **Update check** — `GET /api/update` shows ahead/behind versus `origin/main`;
  `POST /api/update` with `{"action":"pull","confirm":"PULL"}` applies it through the
  authenticated git path.
* **Screen & tools** — `GET /api/screen/capture`, `POST /api/screen/diagnose` (reads the
  desktop, extracts a traceback), `POST /api/tools/shell` (requires `{"confirm":"RUN"}`,
  destructive commands blocked), `POST /api/tools/read_file` (project-root only).
* **Multi-monitor HUD** — the HUD remembers which display it lives on; `Ctrl+Alt+M`
  cycles displays and re-applies the position preset.
* **Accessibility** — both pages honour `prefers-reduced-motion`, expose `:focus-visible`
  outlines, `aria-live` status text and labelled inputs; `/` focuses search, `Esc` closes
  the operations panel or clears the composer.

---

## Tests & CI

```bat
pip install -r requirements-dev.txt
python -m pytest tests -q
ruff check --config ruff.toml core doctor.py tests
```

165 tests cover the API token, CORS, WebSocket auth, rate limiting, destructive-endpoint
guards, patch allow-list, config crypto/typing, agent tool permissions (confirm gate,
secret-file refusal, shell blocklist), offline planning, `needsConfirmation` flow,
capability modes, plan memory (replay, stale fallback, cooldowns), browser URL safety and
page actions against a fake Chromium, vision provider cascade, wake-word matching and the
audio gate state machine, daemon quiet hours/cooldowns/scheduling, forge AST audit and
sandbox execution, packaging version parity, focus depth + schedules, Telegram
degradation + live mirroring, circuit breaker, briefing, doctor contract, log rotation,
backups (secret exclusion), audit trail, sessions, SSE streaming, sandboxed tools and the
CSP/preload/accessibility UI contracts.
CI (`.github/workflows/ci.yml`) runs `compileall`, ruff, the pytest suite, and `node --check`
over `main.js`, `preload.js` and both inline renderer scripts on every push.

---

## Troubleshooting

| Symptom | Try |
|---|---|
| HUD shows “CORE OFFLINE” | `python doctor.py` → look at `core server` / `port:17780` |
| `401 unauthorized` from a script | send `X-Jarvis-Token` (value in `storage\api_token.txt`) |
| Telegram QR never confirms | check internet, then `python -m pip install -U telethon` |
| No cloud answers | Vault → paste keys; `GET /api/ai_health` shows which provider is ready |
| Focus Shield did not restore notifications | `python doctor.py --fix`, then start/stop a session |
| Electron window is blank | `cd hud_app && npm install`, then rerun `Start_Jarvis.bat` |
