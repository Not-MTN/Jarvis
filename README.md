# J.A.R.V.I.S. — Personal AI Operating System

A local-first AI OS for Windows 11: an always-on-top holographic HUD, a full Master
Control Center, a hybrid cloud/local brain, six specialist bots, a 400 ms Focus Shield,
and a personal Telegram messenger (DMs, groups, channels, media).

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

`Start_Jarvis.bat` stops stale processes, runs the **boot doctor**, installs/updates
Telethon, launches the Python core and the Spotify daemon, then opens the Electron
HUD plus the Control Center (`--control-center`).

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

* **22 tools, three permission tiers** (`core/tool_registry.py`, `core/tools_pc.py`,
  `core/tools_web.py`):

  | tier | behaviour | examples |
  |---|---|---|
  | `safe` | runs immediately | `system_info`, `list_processes`, `search_files`, `list_dir`, `read_text_file`, `list_windows`, `clipboard_read`, `screenshot_text`, `disk_usage`, `internet_status`, `web_search`, `fetch_url`, `github_api`, `read_rss` |
  | `confirm` | asks once per run | `write_text_file`, `launch_app`, `focus_window`, `clipboard_write`, `download_file` |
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
  (`{goal, maxSteps, confirmed[], allowConfirmation}`; `maxSteps` capped at 12).
  A run that hits a `confirm` tool returns `needsConfirmation` **without acting** — re-run
  with the tool names in `confirmed[]`, or press *Approve all + run*.
* **Chat & voice** — `agent: <goal>` works in `/api/chat_sync`, the SSE
  `/api/chat_stream` (steps are appended to the reply and returned in the `done` event)
  and through the HUD composer, so spoken goals work too.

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

87 tests cover the API token, CORS, WebSocket auth, rate limiting, destructive-endpoint
guards, patch allow-list, config crypto/typing, agent tool permissions (confirm gate,
secret-file refusal, shell blocklist), offline planning, `needsConfirmation` flow,
capability modes, focus depth + schedules, Telegram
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
