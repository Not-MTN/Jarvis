# Jarvis codebase capability and UI audit

**Audit date:** 2026-11-05. **Snapshot:** branch `arena/7fc9c0dc-jarvis`, base `7b79ed8`, package version 19.7.0. This is a source-code audit with the tests described below, not a certification of the app on a real Windows PC. “Implemented” means code exists and is wired on at least one path, not that every external service or device was live-tested. The machine available for this audit is Linux without a desktop, microphones, Spotify, Telegram sessions, model credentials, or Ollama.

## Executive summary

Jarvis is primarily a Windows desktop assistant: an Electron dynamic-island-style HUD and control center, backed by a loopback FastAPI service. It has a real model-provider cascade, tool-calling agent, local persistence, Telegram client, desktop/focus controls, voice pipelines, and Spotify integration. It is not itself a single AI model. The six named specialists are roles/prompts over the shared model infrastructure, with special-case code for HTML generation and image URLs—not six independently trained agents or necessarily six separate models.

Many impressive labels describe intent rather than proven outcomes. In particular: image rendering is delegated to an external URL and is reported complete before the image is verified; the “sub-swarm” argument is not used by the specialist mission; coding-studio QA messages are static text, not evidence of testing; and biometric verification has fail-open cases. Some legacy entry points are inconsistent with the current app. Most hardware, network, account and Windows behavior requires real-device validation.

## Verification performed

- `python -m pytest tests -q` in a fresh external virtual environment with minimal test dependencies: **272 passed**, one Starlette deprecation warning. These tests include mocked dependencies, not proof of real providers, desktop control or microphone operation.
- `npm run test:frontend`: **434 checks passed** in jsdom; the harness clicks 44 HUD and 169 Control Center static buttons against simulated services. This verifies no surfaced JS errors in that mock environment, not that every action achieves its real-world result.
- `npm run test:browser`: **could not run**, because no Chromium/Chrome/Edge executable is installed. Electron and Windows were not launched. External services were not exercised. This environment cannot access the normal AI, Telegram or Spotify service endpoints.
- Scope: inspected architecture, routing, integrations, feature paths and security-sensitive areas, and generated source inventories below. The inventories enumerate definitions and static button markup; they are navigation aids, not proof that every individual function or dynamically generated button was manually tested or exhaustively verified.

## What the user sees

### Electron HUD (`hud_app/index.html`, `main.js`)
A compact, always-on-top, dark, rounded translucent island with cyan/neon accents and a robot avatar; it expands into a command deck. Visual behavior includes face expressions, blinking/mouth and body animation, gaze tracking, music-reactive motion, accessibility/reduced-motion support, and a dizzy response after repeated pokes. Shared catalog defines **24 skins** and **17 expressions**. Layout, position, size, colors, animation and displayed music/status elements are configurable. Placement presets include top center/left/right and bottom dock; Electron supports monitor cycling. It is a 2D SVG/CSS animated character with 3D-styled shading—not evidence of a continuously rendered 3D robot model.

Deck tabs and controls:
- **Comms & Voice:** smart Talk/hands-free, DND, full Control Center, collapse, text composer/send, Quiet; replies expose copy and speak actions.
- **Music & Lyrics:** current track/cover/lyrics where available; previous, play/pause, next, shuffle, repeat, like, lyrics toggle, studio, relink.
- **Telegram:** active/unread/all filtering, select conversation, mute, AI reply, open full view, compose/send, notification quick reply/AI/mute/dismiss.
- **Focus & Audio:** goal; 15/25/50/90-minute starts; pause/resume and end; ambient off, gamma/beta/alpha, brown noise and rain. The frequency labels do not establish clinical or cognitive benefits.

### Master Control Center (`hud_app/control.html`)
Frameless dark glass-panel dashboard, left navigation, top status chips, avatar and an operations drawer. The header includes diagnostics, stop speech, minimize/maximize/close; status controls include expression, push-to-talk, hands-free, DND, and Ctrl+K search.

| Section | What its controls and view are intended to do |
|---|---|
| Dashboard & Telemetry | Greeting, clock, chat, Talk/Hands-Free/DND/Stop Speech, quick 25-minute focus, reminder shortcut, diagnostics, celebrate expression; CPU, RAM, disk, uptime and Telegram status. |
| Voice & Live Chat | Chat, PTT/hands-free, microphone and voice tests, host microphone, diagnostics, wake phrase, voice and Whisper model settings. |
| Specialist Bots | Choose a specialist, send or steer tasks, mode selection, presets for ATLAS, return to Jarvis, preview generated HTML and open studio. |
| Workflow Schema | Add NOVA, ORACLE, QUANT, ATLAS, SOPHIA steps, clear, enter a goal and execute the ordered schema. The backend passes earlier outputs into later prompts sequentially. |
| Telegram Messenger | QR/phone login, code/2FA, sync/logout; filters, chat/history, search, paging, replies, AI-generated reply, sending, mute and other message actions. Account/network access is required. |
| Notifications & Mute | DND, quiet-hour/notification options, recent alerts and clearing, chat/person mute controls. |
| Notes & Reminders | Search, create/pin/tag notes; create, complete and delete reminders. Scheduled delivery depends on the core running. |
| Focus Studio | Preset and custom focus, block keywords, shield level, pause budget and allowed process list; pause, add time and stop. Enforcement is Windows-dependent and can terminate apps. |
| 3D Memory Graph | View/recenter graph, create/delete linked memory facts, reset layout. Memory is stored data displayed as a graph, not a learned neural network. |
| PRISM Picture Lab | Prompt, quality and style; request externally hosted image through PRISM. “Ultra 4K” is actually 1536×1536 in code. |
| Expression Studio | Preview/select/reset facial expressions, timed holds and avatar interaction. |
| Skins & HUD Studio | Choose 24 skins, accent and island placement/content/size, lyrics, animation and other granular settings. |
| Options & Preferences | Address style, response length, voice, focus defaults, provider/model settings, import/export/reset/save preferences. |
| AI Key Vault | Configure provider keys and local model; saved configuration feeds the core cascade. Different auxiliary services do not necessarily share its decryption implementation. |

The **Dr. Jarvis / Ops** drawer covers Doctor, AI Brain, Logs, Audit, Backups, Schedule, Agent, Daemons, Policy, Browser, Metrics, Friends/persons and Customize. It includes agent goal/run/approve-all, tool forge draft/test/install, wake toggle, policy rules, browser sessions/domain allowlist, scheduled focus blocks, backups and restoration, and manual daemon checks. Some controls are rendered dynamically; consult their rendering functions and endpoint inventory below for details.

### Other/legacy surfaces
`ui/index.html` and `ui/island.html` are older alternate UI files, not the main Electron `hud_app` surfaces. Do not assume their labels or controls match the current core: for example the legacy image button calls `generateImage()` but no such function definition appears in that file; its generated “Configure / Sync Access” button has no handler (`ui/index.html:632,910`). `agents/studio_server.py` is a separate HTML-building studio on 17779; `services/biometrics/biometric_studio.py` is a separate lab on 17782. The standard batch launcher starts core, Spotify and Electron, not these two auxiliary servers. `core/main.py` imports `JarvisBrainRouter`, which is not defined in `core/brain.py`; that old CLI entry point is not a reliable substitute for the supported server launch.

## AI: actual execution paths

### Main chat provider cascade (`core/server.py:2949–3270`)
Normal order is **OpenRouter → Groq → Gemini → NVIDIA NIM → OpenAI → Ollama**. Configured order may change it; local preference or certain trivial prompts can put a running Ollama first, while smart/cloud mode pushes Ollama last. Calls are synchronous, use API keys where required, and proceed on errors/no response. Two consecutive failures cause a cooldown that grows from 30 seconds up to 10 minutes. Status and counters appear in AI health. A fallback message asks the user to add a key or start Ollama; it is not an intelligent offline answer.

| Main path | Models actually named in code |
|---|---|
| OpenRouter | Configurable default `deepseek/deepseek-chat`, then DeepSeek, `google/gemini-2.5-flash`, `anthropic/claude-3.5-sonnet`, `meta-llama/llama-3.3-70b-instruct`, `openai/gpt-4o`. |
| Groq | `llama-3.3-70b-versatile`. |
| Gemini | `gemini-2.5-flash`, then `gemini-2.0-flash`. |
| NVIDIA NIM | `nvidia/llama-3.1-nemotron-70b-instruct`. |
| OpenAI | `gpt-4o`. |
| Ollama | Configurable, default `qwen2.5:7b`, provided the local server and model exist. |

These are hard-coded identifiers, not a guarantee providers still offer them or that any configured key has access. xAI is supported by other paths, not the main chat provider list. `core/hybrid_mind.py` and `agents/studio_server.py` contain separate, different cascades and model defaults; do not treat them as one unified router. The task router (`core/model_router.py`) exposes tool/reasoning/vision/embed preferences, but `agent_loop.think()` reads the routing table without using the resulting `routing` value directly (`core/agent_loop.py:358–368`); verify actual routing end-to-end before relying on its settings.

**Privacy:** `query_smart_hybrid_llm` appends relevant memory and summaries of up to ten active Telegram chats to its system prompt; when a cloud model is called, that context can leave the PC even if unrelated to the question (`core/server.py:3212–3220`). Certain keywords and URLs also trigger web retrieval. Vision uploads the selected image/screenshot to a configured cloud vision provider. PRISM sends the prompt in an external image URL. These behaviors matter more than the broad “local-first” label.

### Agents, specialists and workflows
- **Tool agent:** `agent: <goal>` or Agent panel invokes a bounded think → JSON tool call → observation loop, default six and capped at 12 steps. It tries model-backed decisions, local Ollama, then a limited deterministic rule planner. Safe tools execute directly; confirm/dangerous tools normally pause for approval. Configured policy can override gates. Cancellation is cooperative between steps; it cannot be assumed to interrupt an already running operation.
- Successful plans can be saved and replayed for similar goals, with approvals still applied; failed replay falls back to reasoning. Replay can repeat actions, so inspect the requested plan and permissions.
- **ATLAS** coding/3D; **NOVA** venture strategy; **PRISM** visual prompt/image; **QUANT** finance; **ORACLE** research; **SOPHIA** study. Keyword/name rules can hand off tasks. Each has a persona, voice, skin and stage labels; the code calls the shared model cascade. Normal specialist responses are text; only ATLAS's build branch extracts a single HTML document and writes it under creations, and PRISM constructs an external image URL. Progress percentages are staged UI status, not a measured quality or verification score. Even cancellation/error paths set progress to 100 in `finally` (`core/server.py:3750+`).
- `subAgents` are definitions and `run_sub_swarm` is accepted but not used in `run_team_bot_mission` (`core/server.py:3288–3347,3617`). “Teams,” “QA,” citations and live data in persona prompts are not independent verification. ORACLE's web retrieval is keyword-triggered, not a guarantee that every response has sources; QUANT's numbers are not validated financial advice.
- Workflow executes named specialists sequentially and appends their text to the context; it is not a general workflow scheduler or a parallel autonomous swarm (`core/server.py:5769`).
- Standalone coding studio has a separate cascade, in-memory project histories, single HTML save/iteration, and a static “QA Auditor verified” log line without corresponding actual QA (`agents/studio_server.py:106–145`). Its direct config reader does not decrypt DPAPI values, unlike the core. It hardcodes `C:\\Jarvis` paths and may fail cloud calls with encrypted keys; fallback produces an “AI Engine Busy” HTML document.

### Vision, voice, memory and image
- **Vision:** capture or read an image and ask OpenAI `gpt-4o-mini`, Gemini `gemini-2.0-flash`, OpenRouter `openai/gpt-4o-mini`, NVIDIA `meta/llama-3.2-90b-vision-instruct`, or xAI `grok-2-vision-1212`, in that order when configured (`core/vision.py`). Images are limited to 6 MiB. Screen capture depends on available desktop libraries. Screen diagnostic also has an older local MiniCPM-V path (`tools/screen_tools.py`); it is separate from the cloud cascade.
- **Voice:** renderer captures microphone audio, with host-side Faster-Whisper STT when installed/configured and browser speech support/fallback where available. Wake listening uses an RMS gate and local transcription plus fuzzy phrase matching, not a dedicated always-on neural wake-word model. Hands-free/PTT/barge-in and stop-speaking are wired, but microphone permissions, audio devices and model downloads are prerequisites. Speech synthesis supports Edge TTS, optional Kokoro offline models and system fallback depending on environment (`core/voice.py`, server and `hud_app/voice-engine.js`). Persian handling exists. Output availability and latency vary.
- **Memory:** JSON-backed graph facts can be added, removed, linked and used as prompt context. Search uses local Ollama embeddings (default `nomic-embed-text`) when available and keyword fallback otherwise. It is retrieval, not model fine-tuning. Conversation sessions retain bounded recent turns; plan memory is separate from graph memory.
- **Image:** PRISM asks the model for an enhanced prompt and builds a `image.pollinations.ai` Flux URL with square dimensions 512, 1024 or 1536. The backend returns “rendered” without fetching/validating the image (`core/server.py:3635–3655`). External service uptime, privacy, policy and model availability are outside this code's control; 1536 square is not 4K.

## Features, integrations and constraints

- **Desktop and files:** registered PC tools cover app launching, file listing/reading/writing, system info, notifications, screenshots, disk and shell; exact tool names and permissions are in the appendix. Several operations depend on Windows, installed apps and UI permissions. Shell is marked dangerous and has a blocklist, not a robust sandbox. The separate screen and system APIs have their own guards.
- **Web/browser:** search, fetch, download, RSS and GitHub API; optional Playwright Chromium supplies persistent browsing, extraction, links, screenshots, click/type and navigation with domain/session policies. “Read/post anywhere” is an aspiration: login, page DOM, network, platform restrictions and permissions determine success. Public proxies/search services may receive queries/URLs. A link or AI claim does not prove a source is accessible or verified.
- **Telegram:** Telethon personal-account login (QR or phone/2FA), persistence, dialogs/history, send, search, read, delete, forward, typing, media, notifications, mute and AI reply. Needs a real account, network and session; treat the session as a credential. UI has a bot token setting as well, but this does not make personal-account features available without MTProto login. Verify recipient and generated text before sending.
- **Spotify:** a separate daemon reads Windows media session/status and writes a bridge polled by Electron; actions include media controls and, where integration allows, shuffle/repeat/like. Lyrics/cover rely on external metadata services. Connection and supported controls depend on the actual Windows session and Spotify state. A mock mode exists for testing and is not proof of Spotify connectivity.
- **Focus:** timed sessions, light/standard/deep levels, blocked apps/tabs, allowlists, pause budget, notification/DND control, recovery flag, stats/streak/XP and schedules/Pomodoro. Enforcement can close tabs/terminate processes; protect unsaved work, test allowlists, and do not assume browser-wide perfect blocking. OS behavior is Windows-specific.
- **Operations:** doctor, logs, audit, backups (optional secrets), update/git sync, autostart, metrics, schedules, proactive daemons and tool forge. Forge checks generated Python with an AST allowlist and subprocess test before installation; this reduces risk but should not be treated as a formal security boundary. The forge can persist and register generated code, so review it before approving. Backup/restore and updates can change data/files; confirmation prompts matter.
- **Biometrics lab:** implements voice enrollment/testing with optional Resemblyzer or spectral fallback and pitch gating, but `verify_voiceprint` accepts when no enrollment exists, when features are absent/mismatched, and on exceptions (`services/biometrics/biometric_studio.py:85–112`). The high-pitch gate can reject legitimate speakers. Face model constants exist, but the exposed routes implement voice enrollment/test, not a complete face-auth system. **Do not use this as an authentication or security boundary.** The lab needs additional dependencies including OpenCV, audio devices and optional Resemblyzer and uses hard-coded paths.
- **Planner integration:** TypeScript client/bridge/daemon and Python planner engine provide local vault/task/event integration; some files are duplicated under `hud_app/` and `planner_integration/`. Its dependencies, remote bridge and vault configuration are separate from ordinary chat. Server can install a stub if import fails (`core/server.py:3793–3798`); a loaded UI does not guarantee a functional planner.

## Security and reliability findings

1. **Cloud context leakage by design:** memory and Telegram snippets are included in the main model system prompt (`core/server.py:3212–3220`). Reduce/scope context before using cloud models with sensitive conversations.
2. **Biometrics fail open** as described above; not an access control. It is also an auxiliary service with permissive CORS and no analogous main API token guard.
3. **Confirmation is configurable, not absolute:** policy `allow` bypasses the permission gate; policy-check exceptions are swallowed (`core/tool_registry.py:224–263`). Approve-all similarly deserves caution. Tool timeout does not imply an underlying OS side effect was undone.
4. **Secrets protection is conditional:** Windows DPAPI is attempted, but `dpapi_protect` returns plaintext on non-Windows or encryption failure (`core/server.py:342–375`). Exports, backups including secrets, Telegram sessions and logs require care. The standalone studio's config handling is separate.
5. **Local API defense:** main core normally listens on loopback with token checks, restricted CORS, rate limits, isolated Electron preload and selected destructive-operation confirmations. `/`, `/studio`, `/api/health` are intentionally public; `/studio` serves generated content, which deserves special care. Local token protection does not automatically cover independent auxiliary servers.
6. **Misleading success:** PRISM marks a URL as rendered without verifying delivery; ATLAS may claim preview is live even if no HTML was extracted; studio QA text is not a test; bot progress can end at 100 on cancellation/failure. Inspect actual results and error fields.
7. **Dependency/deployment drift:** startup and README include legacy claims and different counts/models. The optional studio and biometric lab hardcode `C:\\Jarvis`; their startup and credentials are not necessarily handled by the main launcher. Browser smoke requires an installed browser. Test the exact packaged build on Windows.

## Source map

- `core/server.py`: primary state, FastAPI/WebSocket, chat, Telegram, voice, focus, specialists and integrations.
- `core/agent_loop.py`, `tool_registry.py`, `tool_policy.py`, `tools_pc.py`, `tools_web.py`, `tools_browser.py`: agent decision loop, permissions and tools.
- `core/model_router.py`, `hybrid_mind.py`, `brain.py`, `vision.py`, `voice.py`, `wake_word.py`, `vision_gesture.py`: AI, audio, visual and older routing paths.
- `core/memory_index.py`, `plan_memory.py`, `persons.py`, `notes_reminders.py`, `focus_schedule.py`, `planner_engine.py`: personal data and scheduling.
- `core/daemons.py`, `backup.py`, `diagnostics.py`, `metrics.py`, `logging_utils.py`, `paths.py`: operational infrastructure.
- `hud_app/`: current Electron shell, preload, HUD, control center, voice engine, shared avatar and vendor assets. `ui/`: older alternative frontends.
- `services/spotify/`, `services/planner/`, `services/biometrics/`, `agents/`: auxiliary services. `tools/`, `doctor.py`, `apply_upgrade.py`, `packaging/`: support, diagnostics, upgrade and release tooling.
- `tests/`: contract, unit and smoke tests, primarily deterministic/mocked. Large `JARVIS_UPGRADE_v19_PATCH.md` is an upgrade artifact, not the authoritative current runtime.

## Appendices: source-derived inventories

The following are mechanically extracted from the checked-in source, so they include private/helper functions and static markup whether used or not. Line references identify where to inspect implementation. They do not prove that a handler is reachable or functional. Inline dynamically generated controls and JavaScript functions are not exhaustively represented by the static button list. Methods nested inside functions are not included. The API list covers literal FastAPI decorators in the primary core; auxiliary services have their own endpoints.

### Registered built-in agent tools

| Tool | Permission | Description | Source |
|---|---|---|---|
| `browser_status` | safe | Report whether the Chromium browser bridge is ready, plus the current page. | `core/tools_browser.py:535` |
| `browser_open` | safe | Open a web page in Jarvis's own Chromium and return its title and text. | `core/tools_browser.py:545` |
| `browser_extract` | safe | Read text from the current page (whole body or a CSS selector). | `core/tools_browser.py:554` |
| `browser_links` | safe | List the links on the current page. | `core/tools_browser.py:561` |
| `browser_screenshot` | safe | Capture the current browser viewport into creations\\screenshots. | `core/tools_browser.py:569` |
| `browser_click` | confirm | Click a CSS selector or a piece of visible text on the current page. | `core/tools_browser.py:578` |
| `browser_type` | confirm | Type text into a field (CSS selector) and optionally press Enter. | `core/tools_browser.py:588` |
| `browser_back` | safe | Go back one page in the browser. | `core/tools_browser.py:594` |
| `browser_login_state` | safe | Persist or clear the browser login session (cookies/localStorage) encrypted on disk. | `core/tools_browser.py:603` |
| `system_info` | safe | Report OS, CPU, memory, disks, uptime and battery state of this PC. | `core/tools_pc.py:55` |
| `list_processes` | safe | List running processes with pid, name, CPU and memory usage. | `core/tools_pc.py:90` |
| `search_files` | safe | Search files by name fragment across the chosen folder (default: user home). | `core/tools_pc.py:117` |
| `list_dir` | safe | List the contents of a folder with sizes and types. | `core/tools_pc.py:157` |
| `read_text_file` | safe | Read a text/code file and return its contents (secrets are hidden unless allowed). | `core/tools_pc.py:181` |
| `write_text_file` | confirm | Create or overwrite a text file. Requires approval. | `core/tools_pc.py:210` |
| `launch_app` | confirm | Launch an application, open a document or a URL with the default handler. | `core/tools_pc.py:226` |
| `kill_process` | dangerous | Terminate a process by pid or exact name. | `core/tools_pc.py:246` |
| `list_windows` | safe | List visible top-level windows (title + owning process). | `core/tools_pc.py:269` |
| `focus_window` | confirm | Focus a window whose title contains the given text. | `core/tools_pc.py:306` |
| `clipboard_read` | safe | Read the current clipboard text. | `core/tools_pc.py:336` |
| `clipboard_write` | confirm | Copy text into the clipboard. | `core/tools_pc.py:349` |
| `notify` | safe | Show a desktop notification / toast for the user. | `core/tools_pc.py:363` |
| `screenshot_text` | safe | Capture the screen and extract any error text visible on it (needs mss+pillow). | `core/tools_pc.py:392` |
| `shell` | dangerous | Execute a shell command and return stdout/stderr (destructive commands blocked). | `core/tools_pc.py:411` |
| `disk_usage` | safe | Show free/total space for a drive or folder. | `core/tools_pc.py:436` |
| `note_add` | safe | Save a quick note to the user's Jarvis scratchpad. | `core/tools_pc.py:451` |
| `note_list` | safe | List or search saved notes in the Jarvis scratchpad. | `core/tools_pc.py:461` |
| `reminder_add` | safe | Set a timed reminder (in minutes or HH:MM) in Jarvis. | `core/tools_pc.py:473` |
| `reminder_list` | safe | List upcoming active reminders. | `core/tools_pc.py:481` |
| `internet_status` | safe | Check whether this machine currently has internet access. | `core/tools_web.py:78` |
| `web_search` | safe | Search the web and return titles, URLs and snippets. | `core/tools_web.py:90` |
| `fetch_url` | safe | Download a web page and return its readable text. | `core/tools_web.py:148` |
| `download_file` | confirm | Download a URL to creations/downloads and report the saved path. | `core/tools_web.py:175` |
| `github_api` | safe | Query the public GitHub API (repo info, issues, releases, user). | `core/tools_web.py:203` |
| `read_rss` | safe | Read an RSS/Atom feed and return its latest items. | `core/tools_web.py:231` |
| `vision_status` | safe | Report which vision providers are configured. | `core/vision.py:274` |
| `look_at_screen` | safe | Take a screenshot and answer a question about what is on screen. | `core/vision.py:284` |
| `read_image` | safe | Answer a question about an image file on this PC. | `core/vision.py:301` |

### Core API endpoint inventory

- `MIDDLEWARE http` → `jarvis_auth_middleware` (`core/server.py:4229`)
- `MIDDLEWARE http` → `jarvis_rate_limit_middleware` (`core/server.py:4268`)
- `GET /api/health` → `get_health` (`core/server.py:4303`)
- `GET /api/doctor` → `get_doctor` (`core/server.py:4325`)
- `GET /api/status` → `get_status` (`core/server.py:4337`)
- `GET /` → `get_studio_sandbox` (`core/server.py:4356`)
- `GET /studio` → `get_studio_sandbox` (`core/server.py:4356`)
- `POST /api/shutdown` → `post_shutdown` (`core/server.py:4361`)
- `POST /api/stop_speaking` → `post_stop_speaking` (`core/server.py:4407`)
- `POST /api/switch_persona` → `post_switch_persona` (`core/server.py:4414`)
- `GET /api/focus` → `get_focus` (`core/server.py:4423`)
- `POST /api/focus` → `post_focus` (`core/server.py:4437`)
- `GET /api/autostart` → `get_autostart` (`core/server.py:4469`)
- `POST /api/autostart` → `post_autostart` (`core/server.py:4489`)
- `GET /api/update` → `get_update_status` (`core/server.py:4514`)
- `POST /api/update` → `post_update` (`core/server.py:4548`)
- `GET /api/screen/capture` → `get_screen_capture` (`core/server.py:4563`)
- `POST /api/screen/diagnose` → `post_screen_diagnose` (`core/server.py:4578`)
- `POST /api/tools/shell` → `post_tools_shell` (`core/server.py:4594`)
- `POST /api/tools/read_file` → `post_tools_read_file` (`core/server.py:4621`)
- `GET /api/daemons` → `get_daemons` (`core/server.py:4701`)
- `POST /api/daemons` → `post_daemons` (`core/server.py:4708`)
- `POST /api/daemons/run` → `post_daemons_run` (`core/server.py:4717`)
- `POST /api/daemons/flush` → `post_daemons_flush` (`core/server.py:4732`)
- `GET /api/wake` → `get_wake` (`core/server.py:4818`)
- `POST /api/wake` → `post_wake` (`core/server.py:4839`)
- `POST /api/wake/test` → `post_wake_test` (`core/server.py:4875`)
- `GET /api/vision/status` → `get_vision_status` (`core/server.py:4894`)
- `POST /api/vision/describe` → `post_vision_describe` (`core/server.py:4901`)
- `GET /api/forge` → `get_forge` (`core/server.py:4918`)
- `POST /api/forge/propose` → `post_forge_propose` (`core/server.py:4928`)
- `POST /api/forge/test` → `post_forge_test` (`core/server.py:4941`)
- `POST /api/forge/install` → `post_forge_install` (`core/server.py:4951`)
- `POST /api/forge/remove` → `post_forge_remove` (`core/server.py:4960`)
- `GET /api/browser/status` → `get_browser_status` (`core/server.py:4972`)
- `POST /api/browser/session` → `post_browser_session` (`core/server.py:4982`)
- `POST /api/browser/allowlist` → `post_browser_allowlist` (`core/server.py:5000`)
- `POST /api/browser/action` → `post_browser_action` (`core/server.py:5014`)
- `GET /api/agent/tools` → `get_agent_tools` (`core/server.py:5045`)
- `GET /api/agent/capabilities` → `get_agent_capabilities` (`core/server.py:5052`)
- `POST /api/agent/run` → `post_agent_run` (`core/server.py:5087`)
- `GET /api/policy` → `get_policy` (`core/server.py:5136`)
- `POST /api/policy` → `post_policy` (`core/server.py:5142`)
- `POST /api/agent/cancel` → `post_agent_cancel` (`core/server.py:5159`)
- `GET /api/metrics` → `get_metrics` (`core/server.py:5187`)
- `POST /api/metrics/clear` → `post_metrics_clear` (`core/server.py:5193`)
- `GET /api/router` → `get_router` (`core/server.py:5203`)
- `POST /api/router` → `post_router` (`core/server.py:5208`)
- `GET /api/persons` → `get_persons` (`core/server.py:5220`)
- `POST /api/persons` → `post_persons` (`core/server.py:5231`)
- `POST /api/telegram/notify_prefs` → `post_tg_notify_prefs` (`core/server.py:5276`)
- `POST /api/telegram/mute` → `post_tg_mute` (`core/server.py:5296`)
- `POST /api/forge/rollback` → `post_forge_rollback` (`core/server.py:5321`)
- `GET /api/telegram/agent_config` → `get_tg_agent_config` (`core/server.py:5330`)
- `POST /api/telegram/agent_config` → `post_tg_agent_config` (`core/server.py:5335`)
- `POST /api/doctor/fix` → `post_doctor_fix` (`core/server.py:5352`)
- `POST /api/wake/stop` → `post_wake_stop` (`core/server.py:5369`)
- `GET /api/logs` → `get_logs` (`core/server.py:5385`)
- `GET /api/audit` → `get_audit` (`core/server.py:5400`)
- `GET /api/backup` → `get_backups` (`core/server.py:5417`)
- `POST /api/backup` → `post_backup` (`core/server.py:5424`)
- `GET /api/ai_health` → `get_ai_health` (`core/server.py:5479`)
- `POST /api/ai_route` → `post_ai_route` (`core/server.py:5496`)
- `GET /api/briefing` → `get_briefing` (`core/server.py:5520`)
- `POST /api/briefing` → `post_briefing` (`core/server.py:5528`)
- `GET /api/memory/search` → `get_memory_search` (`core/server.py:5548`)
- `GET /api/memory/plans` → `get_plan_memory` (`core/server.py:5565`)
- `POST /api/memory/plans/forget` → `post_plan_memory_forget` (`core/server.py:5572`)
- `GET /api/memory/index_status` → `get_memory_index_status` (`core/server.py:5591`)
- `GET /api/focus/schedule` → `get_focus_schedule` (`core/server.py:5600`)
- `POST /api/focus/schedule` → `post_focus_schedule` (`core/server.py:5610`)
- `GET /api/focus/stats` → `get_focus_stats` (`core/server.py:5648`)
- `POST /api/conversation_mode` → `post_conv_mode` (`core/server.py:5663`)
- `GET /api/conversation_mode` → `get_conv_mode` (`core/server.py:5690`)
- `GET /api/ai_config` → `get_ai_cfg` (`core/server.py:5696`)
- `POST /api/ai_config` → `post_ai_cfg` (`core/server.py:5701`)
- `GET /api/team_bots` → `get_team_bots` (`core/server.py:5709`)
- `GET /api/bot_progress` → `get_bot_progress` (`core/server.py:5718`)
- `POST /api/team_cancel` → `post_team_cancel` (`core/server.py:5725`)
- `POST /api/team_dispatch` → `post_team_dispatch` (`core/server.py:5747`)
- `POST /api/workflow_run` → `post_workflow_run` (`core/server.py:5770`)
- `GET /api/memory` → `get_memory` (`core/server.py:5791`)
- `POST /api/memory_add` → `post_memory_add` (`core/server.py:5796`)
- `POST /api/memory_delete` → `post_memory_delete` (`core/server.py:5804`)
- `POST /api/git_sync` → `post_git_sync` (`core/server.py:5811`)
- `POST /api/telegram_qr_login` → `post_tg_qr_login` (`core/server.py:5837`)
- `GET /api/telegram_auth_status` → `get_tg_auth_status` (`core/server.py:5846`)
- `POST /api/telegram_auth_send_code` → `post_tg_send_code` (`core/server.py:5856`)
- `POST /api/telegram_auth_sign_in` → `post_tg_sign_in` (`core/server.py:5874`)
- `POST /api/telegram_auth` → `post_tg_auth` (`core/server.py:5892`)
- `POST /api/telegram_logout` → `post_tg_logout` (`core/server.py:5909`)
- `GET /api/telegram_inbox` → `get_tg_inbox` (`core/server.py:5926`)
- `POST /api/telegram_select` → `post_tg_select` (`core/server.py:5941`)
- `POST /api/telegram_test` → `post_tg_test` (`core/server.py:5960`)
- `POST /api/telegram` → `post_telegram` (`core/server.py:5976`)
- `POST /api/telegram_ai_reply` → `post_tg_ai_reply` (`core/server.py:5992`)
- `POST /api/telegram_search` → `post_tg_search` (`core/server.py:6001`)
- `POST /api/telegram_mark_read` → `post_tg_mark_read` (`core/server.py:6019`)
- `POST /api/telegram_delete` → `post_tg_delete` (`core/server.py:6029`)
- `POST /api/telegram_forward` → `post_tg_forward` (`core/server.py:6039`)
- `POST /api/telegram_typing` → `post_tg_typing` (`core/server.py:6050`)
- `GET /api/tg_media` → `get_tg_media` (`core/server.py:6066`)
- `GET /api/tg_media/{fname}` → `get_tg_media_file` (`core/server.py:6079`)
- `POST /api/audio_phrase` → `post_audio_phrase` (`core/server.py:6089`)
- `GET /api/voice/status` → `get_voice_status` (`core/server.py:6154`)
- `GET /api/voice/diagnose` → `get_voice_diagnose` (`core/server.py:6178`)
- `POST /api/voice/speak` → `post_voice_speak` (`core/server.py:6225`)
- `POST /api/voice/transcribe_text` → `post_voice_transcribe_text` (`core/server.py:6236`)
- `POST /api/voice/listen_once` → `post_voice_listen_once` (`core/server.py:6263`)
- `GET /api/expressions` → `get_expressions` (`core/server.py:6307`)
- `POST /api/expression` → `post_expression` (`core/server.py:6320`)
- `GET /api/notes` → `get_notes` (`core/server.py:6334`)
- `POST /api/notes` → `post_notes` (`core/server.py:6340`)
- `GET /api/reminders` → `get_reminders` (`core/server.py:6361`)
- `POST /api/reminders` → `post_reminders` (`core/server.py:6367`)
- `GET /api/notifications/settings` → `get_notification_settings` (`core/server.py:6389`)
- `POST /api/notifications/settings` → `post_notification_settings` (`core/server.py:6414`)
- `POST /api/notifications/clear` → `post_notifications_clear` (`core/server.py:6447`)
- `GET /api/options` → `get_options` (`core/server.py:6467`)
- `POST /api/options` → `post_options` (`core/server.py:6478`)
- `GET /api/system/telemetry` → `get_system_telemetry` (`core/server.py:6503`)
- `POST /api/system/volume` → `post_system_volume` (`core/server.py:6655`)
- `POST /api/system/brightness` → `post_system_brightness` (`core/server.py:6678`)
- `POST /api/system/gesture` → `post_system_gesture` (`core/server.py:6697`)
- `POST /api/system/screen-read` → `post_system_screen_read` (`core/server.py:6713`)
- `GET /api/sessions` → `get_sessions` (`core/server.py:6797`)
- `POST /api/sessions/clear` → `post_sessions_clear` (`core/server.py:6807`)
- `POST /api/chat_sync` → `post_chat_sync` (`core/server.py:6815`)
- `POST /api/chat_stream` → `post_chat_stream` (`core/server.py:6851`)
- `POST /api/command` → `post_command` (`core/server.py:6924`)
- `POST /api/media` → `post_media` (`core/server.py:6932`)
- `GET /api/media/status` → `get_media_status` (`core/server.py:6939`)
- `POST /api/island/resize` → `post_island_resize` (`core/server.py:6945`)
- `WEBSOCKET /ws` → `websocket_endpoint` (`core/server.py:6953`)

### Python function and method index


**agents/studio_server.py** — `load_ai_cfg`:25, `call_hybrid_coder`:34, `extract_html_block`:96, `build_or_iterate`:106, `open_external`:147, `index`:267

**core/agent_loop.py** — `_tool_manual`:57, `build_system_prompt`:75, `_extract_json`:79, `_normalize_call`:105, `_guess_url`:157, `_guess_path`:162, `_write_args`:167, `_guess_app`:185, `_guess_github`:190, `_guess_filename`:195, `offline_plan`:204, `_ollama_available`:230, `_ollama_llm`:239, `capabilities`:253, `_tool_ok`:281, `_observation`:291, `run_agent`:303, `_rule_answer`:544

**core/agent_reach.py** — `_has`:26, `reach_summary`:42, `fetch_youtube_transcript`:62, `search_social`:83

**core/backup.py** — `_safe_name`:38, `create_backup`:43, `list_backups`:72, `prune_backups`:91, `restore_backup`:100, `maybe_auto_backup`:131

**core/brain.py** — `get_best_model`:44, `load_memory`:64, `is_persian`:73, `synthesize_voice`:76, `play_audio_file`:89, `speak_blocking`:105, `get_hardware_summary`:119, `set_system_volume_pct`:138, `set_screen_brightness`:160, `find_start_menu_shortcut`:217, `play_on_youtube`:243, `open_system_target`:263, `control_browser_tabs`:317, `parse_natural_datetime`:337, `analyze_screen`:367, `call_jarvis_llm`:386, `route_intent`:424

**core/daemons.py** — `_read_json`:60, `_write_json`:68, `load_config`:80, `save_config`:100, `load_state`:131, `save_state`:136, `in_quiet_hours`:140, `_hour_of`:151, `_job_disk`:160, `_job_backup`:171, `_job_update`:186, `_job_internet`:199, `_job_memory`:215, `_job_eval`:229, `_job_digest`:249, `_enabled`:295, `_due`:300, `_cooldown_over`:309, `_notify`:315, `run_job`:371, `tick`:409, `flush_deferred`:421, `status`:435, `_worker`:463, `start`:480, `stop`:491

**core/diagnostics.py** — `_import_version`:59, `check_python`:74, `pip_name`:93, `check_modules`:97, `check_paths`:120, `_port_state`:160, `check_ports`:166, `read_api_token`:186, `check_server`:194, `check_ollama`:217, `check_telegram`:239, `check_electron`:273, `check_secrets`:286, `collect_report`:336

**core/expressions.py** — `resolve_expression`:213, `list_expressions`:220, `parse_expression_command`:224, `infer_expression`:252

**core/focus_schedule.py** — `_read_json`:40, `_write_json`:49, `_minutes_of`:61, `_normalize_block`:69, `load`:94, `save`:115, `due_block`:125, `mark_fired`:141, `add_block`:152, `remove_block`:161, `set_auto_pomodoro`:168, `upcoming`:182

**core/hybrid_mind.py** — `needs_cloud_model`:45, `query_hybrid_mind`:56, class `UniversalAgentReach`:120, `UniversalAgentReach.search_web`:124, `UniversalAgentReach.fetch_page_content`:142, `UniversalAgentReach.push_to_github`:154, class `JarvisConversationState`:168, `JarvisConversationState.__init__`:169, `JarvisConversationState.parse_wake_or_command`:175, `JarvisConversationState.trigger_barge_in`:199

**core/logging_utils.py** — class `RotatingStream`:19, `RotatingStream.__init__`:22, `RotatingStream._open`:32, `RotatingStream._rotate`:38, `RotatingStream._should_rotate`:55, `RotatingStream.write`:65, `RotatingStream.flush`:79, `RotatingStream.close`:86, `RotatingStream.fileno`:93, `RotatingStream.isatty`:96, `RotatingStream.writable`:99, `RotatingStream.encoding_name`:103, `tail`:107, `append_jsonl`:125, `utc_stamp`:148

**core/main.py** — `main`:13

**core/memory_index.py** — `_requests`:33, `_node_text`:41, `_hash`:46, `_load_cache`:50, `_save_cache`:67, `embed`:78, `cosine`:98, `keyword_scores`:109, `search`:120, `status`:170

**core/metrics.py** — `_read_json`:24, `_write_json`:31, `_resolve_file`:42, `_load`:45, `_save`:61, `record`:69, `record_tool`:81, `record_agent`:84, `record_plan_hit`:87, `record_cancel`:90, `record_daemon`:93, `_window_ms`:96, `aggregates`:111, `clear`:189, `reset_cache`:193

**core/model_router.py** — `_load_config`:47, `_is_secret_key`:54, `_has_key`:57, `get_routing_table`:80, `route`:106, `get_config_view`:123, `save_config`:133, `describe`:149

**core/notes_reminders.py** — `_resolve_paths`:26, `_read_json`:40, `_write_json`:48, `reset_cache`:60, `list_notes`:66, `add_note`:86, `update_note`:121, `delete_note`:145, `list_reminders`:160, `_parse_hhmm_to_due_ms`:171, `add_reminder`:186, `complete_reminder`:228, `delete_reminder`:244, `pop_due_reminders`:257, `parse_voice_note_or_reminder`:278

**core/paths.py** — `_jarvis_home`:23, `get_base_dir`:32, `get_storage_dir`:35, `get_creations_dir`:38, `get_backup_dir`:41, `get_capture_dir`:44, `get_tts_cache_dir`:47, `get_tg_media_dir`:50, `ensure_dirs`:54, `refresh`:69

**core/persons.py** — `_resolve_file`:26, `reset_cache`:38, `_default`:46, `_norm_key`:50, `_load`:54, `_save`:81, `_slug`:105, `_load_runtime_cfg`:109, `_in_quiet_hours`:119, `_matches_person`:135, `list_persons`:154, `list_muted_ids`:158, `add_person`:162, `remove_person`:224, `update_person`:236, `_match_entry`:259, `is_muted`:280, `_find_entry`:308, `is_important`:321, `annotate_importance`:332, `should_notify`:365, `learn_from_chat`:428, `set_notify`:473, `get_stats`:531

**core/plan_memory.py** — `_read_json`:26, `_write_json`:32, `normalise`:42, `tokens`:47, `signature`:54, `overlap`:57, `extract_slots`:62, `patternize`:81, `_fingerprint`:89, `_load`:102, `_save`:125, `list_plans`:130, `stats`:133, `remember`:136, `recall`:168, `forget`:223, `clear`:230, `reset_cache`:234

**core/planner_engine.py** — `load_env`:11, `_headers`:51, `decrypt_blob`:57, `encrypt_blob`:64, `pull_raw_vault`:71, `push_raw_vault`:80, `build_view_bundle`:86, `sync_vault`:194, `mutate_vault`:204

**core/server.py** — `log_msg`:84, `audit`:98, `read_json`:165, `write_json`:173, `_to_float`:193, `read_spotify_status`:201, `run_powershell`:285, `send_vk`:299, `_load_or_create_api_token`:314, `dpapi_protect`:342, `dpapi_unprotect`:378, `_is_secret_key`:416, `clean_api_key`:477, `load_ai_config`:484, `save_ai_config`:497, `migrate_secret_storage`:515, `speak_async`:593, `_kokoro_engine`:621, `_speak_kokoro`:649, `_speak_worker`:667, `_play_mp3`:711, `_speak_sapi`:752, `_kill_proc`:785, `stop_speaking_immediately`:792, `play_cached_phrase`:804, `trigger_media`:808, `load_whisper_background`:845, `_pcm_to_wav_bytes`:866, `transcribe_pcm_16k`:881, `set_jarvis_expression`:1025, `expire_jarvis_expression`:1041, `handle_pcm_utterance`:1064, `_voice_for_persona`:1108, `_reg_set`:1187, `set_windows_notifications_enabled`:1195, `_persist_focus_flag`:1222, `restore_focus_after_crash`:1235, `push_focus_block_event`:1261, `load_focus_stats`:1286, `focus_streak`:1291, `_record_focus_result`:1309, `_foreground_window_title`:1336, `enforce_focus_shield`:1353, `start_focus_timer`:1420, `control_focus_timer`:1464, `focus_schedule_worker`:1532, `focus_timer_worker`:1554, `tg_media_kind`:1683, `load_tg_threads`:1730, `save_tg_threads`:1735, `run_tg_coro`:1746, `_publish_tg_auth`:1763, `_ensure_tg_connected`:1771, `_extract_dialog_muted`:1831, `_refresh_tg_unread_counters`:1852, `_async_bind_tg_events`:1865, `_tg_resolve_entity`:1883, `_async_handle_incoming`:1895, `_tg_probe_authorized`:2099, `_async_sync_dialogs`:2121, `sync_dialogs_throttled`:2219, `_find_thread`:2228, `_resolve_peer`:2245, `_async_load_chat_history`:2266, `_async_send_tg_message`:2362, `_async_tg_search`:2414, `_async_tg_mark_read`:2444, `_async_tg_delete`:2458, `_async_tg_forward`:2475, `_async_tg_typing`:2488, `_async_tg_download_media`:2497, `_async_qr_login`:2521, `_async_send_code`:2564, `_async_sign_in`:2583, `_async_logout`:2615, `_telegram_init`:2626, `start_telethon_background_loop`:2642, `run_git_cmd`:2678, `_git_auth_config`:2687, `run_git_auth`:2693, `scrub_token_from_git_remote`:2702, `github_init_and_push_repo`:2731, `github_pull_latest`:2770, `build_arena_ai_prompt_bundle`:2775, `safe_patch_target`:2797, `apply_arena_ai_response_patch`:2817, `load_memory_graph`:2888, `add_memory_node`:2903, `delete_memory_node`:2920, `get_memory_context_string`:2929, `_ai_stats`:2961, `_ai_provider_ready`:2968, `_ai_record_result`:2972, `ai_provider_report`:2992, `is_ollama_port_open`:3007, `call_single_provider`:3015, `universal_agent_reach`:3104, `query_smart_hybrid_llm`:3209, `detect_specialist`:3378, `save_bot_state`:3404, `load_bot_state`:3416, `bot_cancelled`:3435, `set_bot_progress`:3439, `bot_progress_worker`:3462, `bot_elapsed`:3481, `extract_html_if_present`:3486, `_push_agent_step`:3497, `interact_with_active_bot`:3519, `dispatch_specialist`:3564, `switch_persona`:3588, class `BotCancelled`:3607, `_check_cancel`:3611, `run_team_bot_mission`:3617, `report_bot_progress`:3755, `_get_brain_router`:3777, `_fast_llm_reply`:3808, `_focus_voice_control`:3838, `_telegram_voice_send`:3892, `route_jarvis_command`:3910, `execute_command_async`:4123, `jarvis_auto_reply_telegram`:4134, `jarvis_auth_middleware`:4229, `_rate_limit_for`:4260, `jarvis_rate_limit_middleware`:4268, `get_health`:4303, `get_doctor`:4325, `get_status`:4337, `get_studio_sandbox`:4356, `post_shutdown`:4361, `post_stop_speaking`:4407, `post_switch_persona`:4414, `get_focus`:4423, `post_focus`:4437, `_autostart_command`:4463, `get_autostart`:4469, `post_autostart`:4489, `get_update_status`:4514, `post_update`:4548, `get_screen_capture`:4563, `post_screen_diagnose`:4578, `post_tools_shell`:4594, `post_tools_read_file`:4621, `_agent_cloud_ready`:4636, `_agent_llm_callable`:4647, `_daemon_notify`:4676, `get_daemons`:4701, `post_daemons`:4708, `post_daemons_run`:4717, `post_daemons_flush`:4732, `_wake_transcribe`:4737, `_on_wake`:4758, `_wake_listener`:4800, `get_wake`:4818, `post_wake`:4839, `post_wake_test`:4875, `_init_vision_bridge`:4884, `get_vision_status`:4894, `post_vision_describe`:4901, `get_forge`:4918, `post_forge_propose`:4928, `post_forge_test`:4941, `post_forge_install`:4951, `post_forge_remove`:4960, `get_browser_status`:4972, `post_browser_session`:4982, `post_browser_allowlist`:5000, `post_browser_action`:5014, `get_agent_tools`:5045, `get_agent_capabilities`:5052, `agent_goal_from_command`:5064, `run_agent_for_chat`:5072, `post_agent_run`:5087, `get_policy`:5136, `post_policy`:5142, `post_agent_cancel`:5159, `_get_cancel_event`:5179, `get_metrics`:5187, `post_metrics_clear`:5193, `get_router`:5203, `post_router`:5208, `get_persons`:5220, `post_persons`:5231, `post_tg_notify_prefs`:5276, `post_tg_mute`:5296, `post_forge_rollback`:5321, `get_tg_agent_config`:5330, `post_tg_agent_config`:5335, `post_doctor_fix`:5352, `post_wake_stop`:5369, `get_logs`:5385, `get_audit`:5400, `get_backups`:5417, `post_backup`:5424, `reload_cached_state`:5449, `_auto_backup_worker`:5467, `get_ai_health`:5479, `post_ai_route`:5496, `get_briefing`:5520, `post_briefing`:5528, `get_memory_search`:5548, `get_plan_memory`:5565, `post_plan_memory_forget`:5572, `get_memory_index_status`:5591, `get_focus_schedule`:5600, `post_focus_schedule`:5610, `get_focus_stats`:5648, `post_conv_mode`:5663, `get_conv_mode`:5690, `get_ai_cfg`:5696, `post_ai_cfg`:5701, `get_team_bots`:5709, `get_bot_progress`:5718, `post_team_cancel`:5725, `post_team_dispatch`:5747, `post_workflow_run`:5770, `get_memory`:5791, `post_memory_add`:5796, `post_memory_delete`:5804, `post_git_sync`:5811, `post_tg_qr_login`:5837, `get_tg_auth_status`:5846, `post_tg_send_code`:5856, `post_tg_sign_in`:5874, `post_tg_auth`:5892, `post_tg_logout`:5909, `_annotate_tg_importance`:5916, `get_tg_inbox`:5926, `post_tg_select`:5941, `post_tg_test`:5960, `post_telegram`:5976, `post_tg_ai_reply`:5992, `post_tg_search`:6001, `post_tg_mark_read`:6019, `post_tg_delete`:6029, `post_tg_forward`:6039, `post_tg_typing`:6050, `_safe_tg_coro`:6058, `get_tg_media`:6066, `get_tg_media_file`:6079, `post_audio_phrase`:6089, `voice_engine_inventory`:6108, `get_voice_status`:6154, `get_voice_diagnose`:6178, `post_voice_speak`:6225, `post_voice_transcribe_text`:6236, `post_voice_listen_once`:6263, `get_expressions`:6307, `post_expression`:6320, `get_notes`:6334, `post_notes`:6340, `get_reminders`:6361, `post_reminders`:6367, `get_notification_settings`:6389, `post_notification_settings`:6414, `post_notifications_clear`:6447, `get_options`:6467, `post_options`:6478, `get_system_telemetry`:6503, `_sys_volume_get`:6561, `_sys_volume_set`:6583, `_sys_brightness_get`:6610, `_sys_brightness_set`:6633, `post_system_volume`:6655, `post_system_brightness`:6678, `post_system_gesture`:6697, `post_system_screen_read`:6713, `get_session`:6764, `remember_turn`:6775, `get_sessions`:6797, `post_sessions_clear`:6807, `post_chat_sync`:6815, `post_chat_stream`:6851, `post_command`:6924, `post_media`:6932, `get_media_status`:6939, `post_island_resize`:6945, `websocket_endpoint`:6953, `load_briefing_state`:7009, `save_briefing_state`:7016, `compose_briefing`:7021, `reminders_worker`:7056, `briefing_worker`:7087, `_startup_doctor_probe`:7116, `_start_background_services`:7141

**core/tool_forge.py** — `validate_code`:70, `propose`:183, `_runner_script`:234, `_hash_code`:248, `test_tool`:251, `_read_registry`:314, `_write_registry`:323, `list_installed`:333, `_register_module`:338, `install`:366, `remove`:434, `rollback`:468, `load_installed`:547

**core/tool_policy.py** — `_read_json`:50, `_write_json`:57, `_resolve_file`:68, `load_policy`:72, `save_policy`:115, `get_effective`:154, `_matches_rule`:166, `check_policy`:239, `default_preserved`:265, `reset_cache`:269

**core/tool_registry.py** — class `ToolSpec`:33, `ToolSpec.__init__`:36, `ToolSpec.public`:47, `ToolSpec.openai_schema`:57, `ToolSpec.__repr__`:67, `tool`:71, `register`:83, `ensure_builtin_tools`:92, `unregister`:112, `get`:117, `names`:122, `list_tools`:127, `openai_tools`:139, `_truncate`:144, `_filter_args`:156, `_call_with_timeout`:184, `execute`:211, `summary`:285

**core/tools_browser.py** — class `BrowserUnavailable`:57, class `BrowserCommandError`:61, `clean_url`:65, `_get_allowlist`:81, `_set_allowlist`:95, `_is_domain_allowed`:104, `_dpapi_protect`:136, `_dpapi_unprotect`:175, `browser_get_allowlist`:202, `browser_set_allowlist`:205, `browser_clear_allowlist`:208, `_shot_path`:216, class `_BrowserThread`:223, `_BrowserThread.__init__`:226, `_BrowserThread._start`:236, `_BrowserThread._run`:245, `_BrowserThread._shutdown`:286, `_BrowserThread.call`:301, `_BrowserThread.status`:321, `_BrowserThread.close`:347, `_BrowserThread._do_save_state`:353, `_BrowserThread._do_load_state`:374, `_BrowserThread._do_clear_state`:404, `_BrowserThread._do_set_allowlist`:419, `_BrowserThread._do_open`:431, `_BrowserThread._do_extract`:447, `_BrowserThread._do_links`:453, `_BrowserThread._do_screenshot`:468, `_BrowserThread._do_click`:474, `_BrowserThread._do_type`:491, `_BrowserThread._do_back`:504, `set_backend`:515, `browser_status`:521, `run_action`:525, `browser_status_tool`:535, `browser_open`:545, `browser_extract`:554, `browser_links`:561, `browser_screenshot`:569, `browser_click`:578, `browser_type`:588, `browser_back`:594, `browser_login_state`:603, `browser_save_state`:618, `browser_load_state`:621, `browser_clear_state`:624, `get_browser_state_path`:627, `screenshot_b64`:630

**core/tools_pc.py** — `_is_windows`:38, `_looks_secret`:42, `_truncate`:47, `system_info`:55, `list_processes`:90, `search_files`:117, `list_dir`:157, `read_text_file`:181, `write_text_file`:210, `launch_app`:226, `kill_process`:246, `list_windows`:269, `focus_window`:306, `clipboard_read`:336, `clipboard_write`:349, `notify`:363, `screenshot_text`:392, `shell`:411, `disk_usage`:436, `note_add`:451, `note_list`:461, `reminder_add`:473, `reminder_list`:481

**core/tools_web.py** — `has_internet`:32, `_http_get`:43, `html_to_text`:59, `internet_status`:78, `web_search`:90, `fetch_url`:148, `download_file`:175, `github_api`:203, `read_rss`:231

**core/vision.py** — `set_config_loader`:75, `get_config`:81, `_key`:94, `available`:99, `status`:105, `capture_screen`:119, `encode_image`:152, `_post_json`:175, `_extract_text`:192, `ask`:202, `describe`:248, `vision_status`:274, `look_at_screen`:284, `read_image`:301

**core/vision_gesture.py** — class `GestureController`:43, `GestureController.__init__`:44, `GestureController.status`:59, `GestureController._hint`:69, `GestureController.start`:78, `GestureController.stop`:93, `GestureController.toggle`:104, `GestureController._loop`:108, `gesture_status`:215, `gesture_start`:219, `gesture_stop`:223, `gesture_toggle`:227

**core/voice.py** — `_add_cuda_paths`:7, `_safe_load`:24, class `JarvisVoiceEngine`:75, `JarvisVoiceEngine.__init__`:76, `JarvisVoiceEngine.is_persian`:130, `JarvisVoiceEngine.record_and_transcribe`:133, `JarvisVoiceEngine._speak_persian`:175, `JarvisVoiceEngine._speak_edge`:201, `JarvisVoiceEngine.speak`:228

**core/wake_word.py** — `normalise`:40, `_edit_distance`:45, `word_matches`:59, `split_phrase`:70, `match_transcript`:74, `energy_threshold`:89, `_rms`:98, class `Listener`:111, `Listener.__init__`:114, `Listener.status`:144, `Listener._set`:176, `Listener.process_transcript`:181, `Listener.feed_audio`:215, `Listener._handle_utterance`:245, `Listener.start`:259, `Listener.stop`:278, `Listener._capture_loop`:283, `configure`:309, `listener`:343, `status`:347, `start`:351, `stop`:355, `simulate`:359

**doctor.py** — `_ensure_dirs`:26, `_fix_one`:55, `run_fixes`:124, `render`:146, `main`:179

**services/biometrics/biometric_studio.py** — `estimate_fundamental_pitch_hz`:37, `extract_voice_features`:60, `verify_voiceprint`:85, `api_enroll_voice`:115, `api_test_voice`:128, `index`:224

**services/spotify/spotify_daemon.py** — `log`:109, `_num`:116, `canonical_status`:124, `safe_write_status`:156, `http_get_json`:167, `parse_lrc_lines`:183, `plain_to_timed_lines`:196, `fetch_metadata_background`:205, `compute_current_lyric`:276, `track_changed`:289, `get_spotify_pids`:311, `get_spotify_hwnd`:325, `get_spotify_win32_title`:357, `get_spotify_session`:394, `set_spotify_internal_volume`:407, `execute_action`:421, `mock_status`:473, `poll_media`:514, `main`:589, `acquire_daemon_lock`:610

**tools/eval_suite.py** — `load_goals`:31, `run_one`:48, `main`:87

**tools/gen_patch_doc.py** — `fence_for`:268

**tools/os_tools.py** — `run_shell`:5, `read_file`:37, `patch_file`:55, `write_file`:79

**tools/preview_hud.py** — class `PreviewHandler`:292, `PreviewHandler.__init__`:293, `PreviewHandler.handle`:296, `PreviewHandler.end_headers`:303, `PreviewHandler.do_GET`:308, `PreviewHandler.log_message`:328

**tools/screen_tools.py** — `capture_screen_base64`:9, `extract_error_from_screen`:25

### Static button inventory (current Electron pages)


**hud_app/index.html**

- L1156: **<![CDATA[ .avatar-eye-left,.avatar-eye-right,.avatar-brow-left,.avatar-brow-right,.avatar-pupil,.avatar-lid,.skin-mouth,** — `id=avatarOrbBtn`
- L1322: **Comms & Voice** — `data-pane=comms`
- L1323: **Music & Lyrics** — `data-pane=music`
- L1324: **Telegram** — `data-pane=telegram`
- L1325: **Focus & Audio** — `data-pane=focus`
- L1328: **Quiet** — `id=stopVoiceBtn`
- L1329: **Full Control Center** — `id=openFullAppBtn`
- L1334: **◎ Talk** — `id=smartTalkBtn`
- L1337: **!** — `id=dndBtn`
- L1338: **⊞** — `id=openStudioBtn`
- L1339: **▴** — `id=drawerToggleBtn`
- L1357: **Send ↵** — `id=hudSendBtn`
- L1372: **Prev** — `data-media=prev`
- L1373: **Play** — `id=deckPlayBtn`
- L1374: **Next** — `data-media=next`
- L1375: **Shuffle** — `id=deckShuffleBtn`
- L1376: **Repeat** — `id=deckRepeatBtn`
- L1377: **Like** — `id=deckLikeBtn`
- L1378: **Lyrics On** — `id=islandLyricsToggle`
- L1379: **Studio** — `id=openIslandStudioBtn`
- L1380: **Relink** — `id=relinkSpBtn`
- L1422: **Active** — `data-tgf=unmuted`
- L1423: **Unread** — `data-tgf=unread`
- L1424: **All** — `data-tgf=all`
- L1432: **Mute** — `id=hudTgMuteActiveBtn`
- L1433: **AI Reply** — `id=hudTgAiReplyBtn`
- L1434: **Full View ↗** — `id=hudTgOpenFullBtn`
- L1442: **Send** — `id=hudTgSendBtn`
- L1458: **15m** — `data-fmin=15`
- L1459: **25m Pomodoro** — `data-fmin=25`
- L1460: **50m Deep** — `data-fmin=50`
- L1461: **90m Lock** — `data-fmin=90`
- L1464: **Pause / Resume** — `id=focusPauseBtn`
- L1465: **End Session** — `id=focusStopBtn`
- L1475: **Off** — `data-amb=off`
- L1476: **>> 40Hz Gamma** — `data-amb=gamma`
- L1477: **BETA 14Hz Beta** — `data-amb=beta`
- L1478: **ALPHA 10Hz Alpha** — `data-amb=alpha`
- L1479: **Brown Noise** — `data-amb=brown`
- L1480: **Cyber Rain** — `data-amb=rain`
- L1498: **Mute Chat** — `id=notifMuteChatBtn`
- L1499: **✕** — `id=notifCloseBtn`
- L1505: **Reply** — `id=notifSendBtn`
- L1506: **AI** — `id=notifAiBtn`

**hud_app/control.html**

- L500: **Dr. Jarvis** — `toggleDoctorPanel()`
- L501: **Stop Speech (Esc)** — `fetch('http://127.0.0.1:17780/api/stop_speaking',{method:'POST'})`
- L502: **-** — `winAct('min')`
- L503: **[]** — `winAct('max')`
- L504: **X** — `winAct('close')`
- L512: **◉ neutral** — `switchTab('expr')`
- L514: **● Push-to-Talk** — `ccTogglePtt()`
- L515: **○ Hands-Free** — `ccToggleHandsFree()`
- L516: **! Alerts on** — `ccToggleDnd()`
- L521: **⌘ Search Ctrl K** — `openPalette()`
- L539: **Dashboard & Telemetry** — `switchTab('dash')`
- L543: **Voice & Live Chat** — `switchTab('voice')`
- L547: **Specialist Bots** — `switchTab('bots')`
- L551: **Workflow Schema** — `switchTab('workflow')`
- L557: **Telegram Messenger** — `switchTab('apps')`
- L561: **Notifications & Mute** — `switchTab('notify')`
- L567: **Notes & Reminders** — `switchTab('notes')`
- L571: **Focus Studio** — `switchTab('focus')`
- L575: **3D Memory Graph** — `switchTab('memory')`
- L579: **PRISM Picture Lab** — `switchTab('image')`
- L585: **Expression Studio** — `switchTab('expr')`
- L589: **Skins & HUD Studio** — `switchTab('ui')`
- L593: **Options & Preferences** — `switchTab('options')`
- L597: **AI Key Vault** — `switchTab('vault')`
- L603: **Show / Hide Top HUD** — `toggleHudVisibility()`
- L605: **Ops** — `toggleDoctorPanel()`
- L606: **♫ Spotify** — `ipcRenderer.invoke('relink-spotify')`
- L624: **MIC** — `ccTogglePtt()`
- L626: **Send** — `const i=document.getElementById('dashAskInp');ccSendChat(i.value);i.value='';`
- L633: **● Talk Push-to-Talk · F9** — `ccTogglePtt()`
- L634: **○ Hands-Free Continuous · F8** — `ccToggleHandsFree()`
- L635: **× Do Not Disturb Silence alerts** — `ccToggleDnd()`
- L636: **× Stop Speech Barge-in · Esc** — `ccStopSpeech()`
- L637: **• Focus 25 Pomodoro shield** — `ccQuickFocus(25)`
- L638: **• Reminder Smart scheduler** — `switchTab('notes');setTimeout(()=>document.getElementById('remTextInp').focus(),80)`
- L639: **+ Diagnostics Doctor & logs** — `toggleDoctorPanel()`
- L640: **★ Celebrate Victory face** — `ccPokeExpression('celebrating')`
- L656: **Open chat →** — `switchTab('voice')`
- L660: **All →** — `switchTab('notes')`
- L664: **All →** — `switchTab('notes')`
- L675: **Clear** — `ccClearChat()`
- L679: **What can you do?** — `ccSendChat('What can you do?')`
- L680: **Remind me in 10 min…** — `ccSendChat('Remind me in 10 minutes to stretch')`
- L681: **Take a note…** — `ccSendChat('Take a note: ideas for the weekend')`
- L682: **Look happy** — `ccSendChat('Look happy')`
- L683: **System status** — `ccSendChat('System status')`
- L684: **Do not disturb** — `ccSendChat('Mute notifications')`
- L687: **MIC** — `ccTogglePtt()`
- L689: **Send** — `ccSendFromComposer()`
- L698: **Push-to-Talk** — `ccTogglePtt()`
- L699: **Hands-Free** — `ccToggleHandsFree()`
- L703: **Test Mic (3s)** — `ccTestMic()`
- L704: **Test Voice** — `ccTestVoice()`
- L705: **Host Mic** — `ccHostListen()`
- L708: **Fix microphone & wake word** — `ccFixVoice()`
- L709: **Diagnose** — `ccVoiceDiagnose()`
- L733: **⟳** — `ccLoadVoiceStatus()`
- L742: **♫ Relink** — `ccRelinkSpotify()`
- L770: **Clear** — `ccClearNotifications()`
- L780: **All** — `data-f=all`
- L781: **Unread** — `data-f=unread`
- L782: **Important** — `data-f=important`
- L783: **Muted** — `data-f=muted`
- L788: **Mute shown** — `ccBulkMute(true)`
- L789: **Unmute shown** — `ccBulkMute(false)`
- L815: **~ Poke** — `ccPokeExpression('dizzy')`
- L815: **Reset** — `ccPokeExpression(CC.options.default_expression||'neutral', 1)`
- L824: **Change avatar skin →** — `switchTab('ui')`
- L842: **Save note** — `ccAddNote()`
- L853: **5m** — `data-m=5`
- L853: **15m** — `data-m=15`
- L853: **30m** — `data-m=30`
- L853: **1h** — `data-m=60`
- L853: **4h** — `data-m=240`
- L853: **At…** — `data-m=at`
- L860: **Add reminder** — `ccAddReminder()`
- L885: **Brief** — `data-v=brief`
- L885: **Balanced** — `data-v=balanced`
- L885: **Detailed** — `data-v=detailed`
- L901: **Manage API keys →** — `switchTab('vault')`
- L907: **⬇ Export settings** — `ccExportSettings()`
- L910: **↺ Restore recommended defaults** — `ccResetOptions()`
- L921: **Save preferences** — `ccSaveOptionsForm()`
- L934: **Build 3D Three.js Landing Page** — `quickBotPrompt('coding', 'Build an interactive 3D Three.js Cyberpunk AI SaaS Landing Page with rotating 3D geometry, mouse parallax, and pricing cards')`
- L935: **Build 60FPS Space Game** — `quickBotPrompt('coding', 'Build a 60FPS playable Neon Space Shooter game with WASD controls, laser particles, enemy waves, and score HUD')`
- L955: **Back to Jarvis** — `returnToJarvis()`
- L960: **Toggle 3D/Game Preview** — `toggleBotPreviewPane()`
- L961: **Fullscreen Studio (Port 17779)** — `ipcRenderer.send('system-action', 'studio')`
- L978: **Send / Steer Live** — `sendToTeamBot()`
- L992: **25m Pomodoro Study** — `startFocusApp(25, 'study', 'Pomodoro Study')`
- L993: **50m Deep Work** — `startFocusApp(50, 'work', 'Deep Work Block')`
- L994: **90m Exam Lock-In** — `startFocusApp(90, 'study', 'Exam Lock-In')`
- L995: **10m Recharge Break** — `startFocusApp(10, 'break', 'Recharge Break')`
- L1040: **Start Custom Focus** — `startCustomFocusApp()`
- L1041: **Pause** — `controlFocusApp('pause')`
- L1042: **+5m** — `controlFocusApp('add_time')`
- L1043: **Stop** — `controlFocusApp('stop')`
- L1076: **+ NOVA (Ideas)** — `addWfStep('idea')`
- L1077: **+ ORACLE (Web)** — `addWfStep('research')`
- L1078: **+ QUANT (Finance)** — `addWfStep('finance')`
- L1079: **+ ATLAS (3D/Code)** — `addWfStep('coding')`
- L1080: **+ SOPHIA (Study)** — `addWfStep('study')`
- L1081: **Clear** — `clearWfSteps()`
- L1085: **Execute Animated Schema** — `runWorkflowUI()`
- L1141: **↩ Restore classic avatar** — `ccRestoreClassicAvatar()`
- L1162: **QR Login** — `tgQrLogin()`
- L1164: **Send Code** — `tgSendLoginCode()`
- L1167: **Verify & Sync** — `tgVerifyLoginCode()`
- L1168: **Sync** — `testTelegramConn()`
- L1169: **Logout** — `tgLogout()`
- L1178: **All** — `ccTgFilter('all')`
- L1179: **Unread** — `ccTgFilter('unread')`
- L1180: **Important** — `ccTgFilter('important')`
- L1181: **Muted** — `ccTgFilter('muted')`
- L1196: **Alerts on** — `ccToggleActiveThreadMute()`
- L1197: **Let Jarvis Read & Reply** — `jarvisAutoReplyApp()`
- L1202: **Load older messages** — `tgLoadOlder()`
- L1212: **Send Message** — `queueOrSendTg()`
- L1227: **Synthesize Artwork** — `generateImageTeam()`
- L1253: **+ Add 3D Neural Node** — `addMemoryNodeUI()`
- L1261: **Reset Layout** — `reset3DGraphPositions()`
- L1262: **Recenter 3D Core** — `reset3DGraphCamera()`
- L1290: **Save Full Hybrid Cascade Vault** — `saveVaultConfig()`
- L1302: **Close** — `toggleDoctorPanel()`
- L1305: **Doctor** — `opsTab('doctor')`
- L1306: **AI Brain** — `opsTab('ai')`
- L1307: **Logs** — `opsTab('logs')`
- L1308: **Audit** — `opsTab('audit')`
- L1309: **Backups** — `opsTab('backups')`
- L1310: **Schedule** — `opsTab('schedule')`
- L1311: **Agent** — `opsTab('agent')`
- L1312: **Daemons** — `opsTab('daemons')`
- L1313: **Policy** — `opsTab('policy')`
- L1314: **Browser** — `opsTab('browser')`
- L1315: **Metrics** — `opsTab('metrics')`
- L1316: **Friends** — `opsTab('persons')`
- L1317: **Customize** — `opsTab('custom')`
