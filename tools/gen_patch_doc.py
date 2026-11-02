"""
Regenerate JARVIS_UPGRADE_v19_PATCH.md from the files on disk.

Usage:
    python tools/gen_patch_doc.py            # write the bundle
    python tools/verify_patch_doc.py         # prove every block round-trips

The bundle is the shipping artifact: one markdown file with a complete copy of every
runtime/test/CI file under a `### FILE: C:\\Jarvis\\...` header, plus a SHA-256
manifest. Add new files to FILES below (and to tools/verify_patch_doc.py's checks)
before you regenerate.
"""

import hashlib, os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "JARVIS_UPGRADE_v19_PATCH.md")

FILES = [
    ("core/agent_loop.py", "python"),
    ("core/agent_reach.py", "python"),
    ("core/backup.py", "python"),
    ("core/brain.py", "python"),
    ("core/daemons.py", "python"),
    ("core/diagnostics.py", "python"),
    ("core/expressions.py", "python"),
    ("core/focus_schedule.py", "python"),
    ("core/hybrid_mind.py", "python"),
    ("core/logging_utils.py", "python"),
    ("core/main.py", "python"),
    ("core/memory_index.py", "python"),
    ("core/metrics.py", "python"),
    ("core/model_router.py", "python"),
    ("core/notes_reminders.py", "python"),
    ("core/paths.py", "python"),
    ("core/persons.py", "python"),
    ("core/plan_memory.py", "python"),
    ("core/planner_engine.py", "python"),
    ("core/server.py", "python"),
    ("core/tool_forge.py", "python"),
    ("core/tool_policy.py", "python"),
    ("core/tool_registry.py", "python"),
    ("core/tools_browser.py", "python"),
    ("core/tools_pc.py", "python"),
    ("core/tools_web.py", "python"),
    ("core/vision.py", "python"),
    ("core/voice.py", "python"),
    ("core/wake_word.py", "python"),
    ("doctor.py", "python"),
    ("hud_app/main.js", "javascript"),
    ("hud_app/preload.js", "javascript"),
    ("hud_app/index.html", "html"),
    ("hud_app/control.html", "html"),
    ("Start_Jarvis.bat", "bat"),
    ("requirements.txt", "text"),
    ("requirements-dev.txt", "text"),
    ("ruff.toml", "toml"),
    (".github/workflows/ci.yml", "yaml"),
    (".github/workflows/release.yml", "yaml"),
    ("tests/conftest.py", "python"),
    ("tests/test_agent.py", "python"),
    ("tests/test_browser.py", "python"),
    ("tests/test_browser_identity.py", "python"),
    ("tests/test_cancel.py", "python"),
    ("tests/test_config.py", "python"),
    ("tests/test_daemon_delivery.py", "python"),
    ("tests/test_daemons.py", "python"),
    ("tests/test_doctor.py", "python"),
    ("tests/test_doctor_heal.py", "python"),
    ("tests/test_eval.py", "python"),
    ("tests/test_focus.py", "python"),
    ("tests/test_forge.py", "python"),
    ("tests/test_forge_v2.py", "python"),
    ("tests/test_intelligence.py", "python"),
    ("tests/test_metrics.py", "python"),
    ("tests/test_ops.py", "python"),
    ("tests/test_packaging.py", "python"),
    ("tests/test_param_memory.py", "python"),
    ("tests/test_persons.py", "python"),
    ("tests/test_plan_memory.py", "python"),
    ("tests/test_policy.py", "python"),
    ("tests/test_portable.py", "python"),
    ("tests/test_remote_bridge.py", "python"),
    ("tests/test_router.py", "python"),
    ("tests/test_schedule.py", "python"),
    ("tests/test_security.py", "python"),
    ("tests/test_telegram.py", "python"),
    ("tests/test_ui_contract.py", "python"),
    ("tests/test_v197_features.py", "python"),
    ("tests/test_vision.py", "python"),
    ("tests/test_wake_word.py", "python"),
    ("package.json", "json"),
    ("packaging/jarvis.spec", "python"),
    ("packaging/version_info.txt", "text"),
    ("packaging/build_windows.ps1", "powershell"),
    ("packaging/README.md", "markdown"),
    ("evals/goals.json", "json"),
    ("tools/eval_suite.py", "python"),
    ("tools/gen_patch_doc.py", "python"),
    ("tools/verify_patch_doc.py", "python"),
    ("README.md", "markdown"),
]

INTRO = """# J.A.R.V.I.S. v19.7 — Voice · Mute-Proof Notifications · Expressions · Control Center · Intelligence · Operations · Personal · Security

Complete drop-in bundle: every file below is the **whole** file. Copy each block over the
same path under `C:\\Jarvis` (or let the sync script apply the `### FILE:` headers). Nothing
in `storage\\` is replaced, so your keys, Telegram session and memory graph survive.

---

## Wave 6 (v19.7) — talk to Jarvis, silence that stays silent, a new face & a new Control Center

- **Voice that actually works end-to-end** — `core/server.py` 4-tier STT cascade (`faster_whisper` → `groq_whisper` → `openai_whisper` → `windows_sapi`), fixed negative TTS rate strings, `POST /api/audio_phrase {wait:true}` returns `{heard,text,reply,engine,expression}`, plus `GET /api/voice/status`, `POST /api/voice/{speak,transcribe_text,listen_once}`. `core/wake_word.py` ignores Jarvis's own TTS (`should_ignore`) and honours Hands-Free (`is_conversation_mode`). Chat keeps 8 turns of memory.
- **Renderer capture without Node** — HUD + Control Center encode PCM with `btoa` (no `Buffer` crash), resume suspended `AudioContext`, apply mic gain, and fall back WebAudio → Web Speech → host microphone. `F9` Push-to-Talk / `F8` Hands-Free now reach exactly one window (focused Control Center, else HUD) so F8 no longer toggles twice.
- **Mute-proof notifications** — `core/persons.py` `muted_ids/is_muted/should_notify` (DND → quiet hours → local mute → silent → Telegram mute → channels/groups → important-only) and `annotate_importance()`; muted chats are excluded from unread counters, banners, briefings and spoken alerts. `POST /api/telegram/mute`, `GET/POST /api/notifications/settings`, `POST /api/notifications/clear`.
- **17 expressions** — `core/expressions.py` catalog + voice commands ("wink at me", "put on your sunglasses") + reply-sentiment inference; `GET /api/expressions`, `POST /api/expression`.
- **Quick Notes & Smart Reminders** — `core/notes_reminders.py` + `reminders_worker()`; natural language ("remind me in 10 minutes to…", "take a note…"); `GET/POST /api/notes`, `GET/POST /api/reminders`.
- **Options & telemetry** — whitelisted `GET/POST /api/options` (never exposes keys), `GET /api/system/telemetry` (CPU/RAM/disk/uptime/muted-vs-unmuted unread).
- **Master Control Center v19.7** (`hud_app/control.html`) — live status bar (core link, mode, expression, voice engine, Push-to-Talk, Hands-Free, DND, CPU/RAM/disk), sidebar live avatar, `Ctrl+K` command palette, toasts, 9 themes, and new workspaces: Dashboard, Voice & Live Chat, Notifications & Mute Manager (All/Unread/Important/Muted + per-chat 🔔/🔕 + bulk), Expression Studio, Notes & Reminders, Options & Preferences (export/import). Telegram gets the same filters + per-chat mute. Opening the Control Center no longer silently switches Jarvis to the ATLAS persona.

## Wave 5 (v19.6) — intelligence, operations & personal

- **`core/paths.py`** — one `JARVIS_HOME` resolver (`get_base_dir/get_storage_dir/get_backup_dir + refresh()`) moves *all* persisted data for portable/USB mode. `packaging/build_windows.ps1 -Portable` builds `dist/portable/data/storage + Start-Portable.bat + Jarvis-Portable-<version>.zip` + SHA-256; `CSC_LINK/CSC_KEY_PASSWORD` signs both installer and portable zip via Authenticode.
- **`core/tool_policy.py`** — `storage/tool_policy.json` `{tools, categories, rules}` with allow/ask/deny + domain/path glob rules (substring + fnmatch). Registry choke-point: `execute()` checks policy before handler; `deny` short-circuits with `policyBlocked`, `allow` bypasses confirm. `GET/POST /api/policy` (401 without token, `confirm` gate).
- **`core/tools_browser.py` v19.6** — encrypted `storage/browser_state.enc` (DPAPI on Windows → Fernet elsewhere, `_dpapi_protect/_dpapi_unprotect`) + `storage/browser_allowlist.json` (`_set_allowlist/_is_domain_allowed` enforced in `_do_open`). `status()` adds `loggedInDomains/allowlist/hasState`. `browser_login_state` tool.
- **`core/agent_loop.py` v19.6** — cancel token (`threading.Event` `_AGENT_CANCEL`) honored between steps; `POST /api/agent/cancel` + `POST /api/wake/stop` (barge-in) maps to `stop_speaking_immediately()`; metrics hook (`core/metrics.py`) + router hook (`core/model_router.py`).
- **`core/plan_memory.py` v2** — fully rewritten: `patternize()` slots `\\w+\\.(?:md|txt|...)` → `<path>`, `extract_slots()` + slot-aware `recall()` (path boost 0.75 if both have path + share token), fingerprint drift pruning, respects `PLAN_FILE` monkeypatch.
- **`tools/eval_suite.py` + `evals/goals.json`** — 25 golden goals replayed in `rules` mode → `storage/eval_last.json` + `daemons.JOBS[\"eval\"]` nightly sample-5.
- **`doctor.py` v19.6** — `FIXERS` dict + `_fix_one()` + `run_fixes --fix --yes` + `POST /api/doctor/fix` with audit/skipped-needs---yes; corrupts JSON fix, `cannot-run` guidance.
- **`core/daemons.py` v19.6** — `DEFAULTS delivery{ hud,telegram,webhook}+digestHour` + isolated `_notify()` + `_job_eval/_job_digest` + `delivery` in `status()`.
- **`core/tool_forge.py` 2.0** — `test_tool(cases)` multi-case expect, versioned `tools/generated/<name>@<n>.py`, `storage/forge_registry.json` SHA-256 pin, `rollback()` + hash-refuse `load_installed()`.
- **`core/model_router.py`** — `router_*_model` overrides + `get_routing_table/route` + `GET/POST /api/router` (task → provider; local model routing).
- **`core/persons.py`** — `storage/persons.json` `learn_from_chat/should_notify/is_important` + `GET/POST /api/persons` + `GET/POST /api/telegram/notify_prefs` filtered in `telegram_incoming`.
- **`core/metrics.py`** — 2000-event ring buffer `record_tool/record_agent/record_plan_hit` + `aggregates(window)` + `GET/POST /api/metrics` + sparkline/slowest; Metrics tab heatmap.
- **`core/server.py` v19.6** — portable paths + 12 new endpoint groups (policy/browser/metrics/router/telegram-bridge etc.) + Telegram filtering (persons) + wake barge-in.
- **`hud_app/control.html` v19.6** — 5 new Operations tabs Policy/Browser/Metrics/Friends/Customize + `opsLoad*` + accent/opacity + Telegram filter; CSS `--accent-hex/rgb/glass/radius` + `prefers-reduced-motion`.

## Wave 4 (v19.4) — the autonomy stack

- **`core/plan_memory.py`** — every successful run becomes a reusable plan; similar goals
  replay instantly (offline, no model call) while still honouring `confirm` tools. Stale
  plans fall back to reasoning. `GET /api/memory/plans`,
  `POST /api/memory/plans/forget`.
- **`core/tools_browser.py`** — eight Playwright tools on one long-lived Chromium thread.
  `browser_open/extract/links/screenshot/back` are safe, `browser_click/type` need approval.
  Only http(s) URLs. `GET /api/browser/status`, `POST /api/browser/action`.
- **`core/vision.py`** — `look_at_screen`, `read_image`, `vision_status`; capture → base64 →
  cascade across OpenAI, Gemini, OpenRouter, NVIDIA NIM and xAI. No key means no upload.
  `GET /api/vision/status`, `POST /api/vision/describe`.
- **`core/wake_word.py`** — ambient listening: 50 ms energy gate, local Whisper on the spoken
  snippet, fuzzy phrase matching ("jarvus" works, "harvest" does not), then the rest of the
  sentence runs through the normal router. `GET/POST /api/wake`, `POST /api/wake/test`.
- **`core/daemons.py`** — five proactive checks (disk, backup age, update gap, connectivity,
  memory size) with six-hour cooldowns, quiet hours and a deferred digest.
  `GET/POST /api/daemons`, `POST /api/daemons/run|flush`; Run buttons in the Daemons tab.
- **`core/tool_forge.py`** — Jarvis writes tools for itself: model draft (template fallback),
  AST audit, isolated subprocess test, then `confirm: "INSTALL"`. Installed modules live in
  `tools\\generated\\` and register into the live registry; `remove` needs `"REMOVE"`.
- **Packaging** — `packaging/jarvis.spec` (PyInstaller core), `packaging/build_windows.ps1`
  (core + NSIS installer + SHA-256), `package.json` (electron-builder), and
  `.github/workflows/release.yml` (tag `v*` → build, test, attach installer).

## Wave 3 (v19.3) — Jarvis becomes an agent that acts

- **`core/tool_registry.py`** — every capability declared once with a JSON-Schema, three
  permission tiers (`safe` / `confirm` / `dangerous`), per-call timeout, truncated results
  and an audit row for every invocation. `execute()` never raises: failures come back as data.
- **`core/tools_pc.py` (16 tools)** — system info, processes, file search/list/read/write,
  launch app, kill process, list/focus windows, clipboard read/write, desktop notification,
  screen text, shell and disk usage. Reads refuse secret-looking paths; `shell` blocks
  destructive commands (`format`, `del /f`, `shutdown`, `diskpart`, `bcdedit`, `mkfs`,
  `dd if=`, `rm -rf /`, fork bombs).
- **`core/tools_web.py` (6 tools)** — connectivity probe, DuckDuckGo search (Google News RSS
  fallback), page fetch as text, download into `creations\\downloads`, GitHub API and RSS.
- **`core/agent_loop.py`** — plan → act → observe → answer with JSON tool calls. Backends in
  order: cloud cascade → local Ollama (`qwen2.5:7b` by default) → deterministic planner.
  Capability modes: `full`, `offline-llm`, `tools-only`, `degraded`.
- **Approval gate** — a run that needs a `confirm`/`dangerous` tool returns
  `needsConfirmation` **without acting**; re-run with `confirmed: [...]` (or
  `allowConfirmation: true`) to proceed. Every action lands in `storage\\audit.log`.
- **API & UI** — `GET /api/agent/tools`, `GET /api/agent/capabilities`,
  `POST /api/agent/run`; `agent: <goal>` works in chat and voice (both `/api/chat_sync` and
  the SSE stream); Control Center gets an **Agent** tab with a mode badge, tool catalog and
  Run / Approve-all buttons.
- **Tests** — `tests/test_agent.py` covers registry shape, the confirm gate, secret-file
  refusal, the shell blocklist, offline planning, the approval loop, capability modes and
  the new endpoints.

## Wave 2 (v19.2) — what this bundle adds on top of v19.1

**Streaming & latency**
- `POST /api/chat_stream` (SSE): instant acknowledgement, heartbeats while tools/bots work,
  then the reply delivered in readable slices. HUD shows a live timer and falls back to
  `/api/chat_sync` if streaming is unavailable.

**Reliability & observability**
- Log rotation (`storage\\server_debug.log` → 5 MB × 3) via `core/logging_utils.RotatingStream`.
- `GET /api/logs?tail=&source=server|studio|spotify` and `GET /api/audit?limit=`.
- Audit trail in `storage\\audit.log` (JSONL, rotating): shell, patch, git, config saves,
  backups, bot/focus cancellation, shutdown.
- Rate limiting per route with `429` + `Retry-After`; query-string tokens accepted for
  `GET` only.
- Backups: `GET/POST /api/backup`, automatic daily snapshot, 10 kept, secrets excluded by
  default, restore requires `confirm: "RESTORE"`.
- Bot cancel (`POST /api/team_cancel`) and persisted bot state (`storage\\bot_state.json`).
- Per-session conversations (`sessionId`, `/api/sessions`, `/api/sessions/clear`).

**Intelligence & voice**
- Semantic memory via local Ollama embeddings (`nomic-embed-text`), cached in
  `storage\\memory_embeddings.json`, keyword fallback preserved.
- Offline Kokoro voice (`voice_offline: true`) ahead of edge-tts → SAPI fallback.
- `GET /api/memory/index_status` shows whether embeddings are live.

**Focus depth**
- `core/focus_schedule.py` + `GET/POST /api/focus/schedule`: recurring weekly blocks,
  `start_now`, and automatic Pomodoro cycling (work/break, cycle count).
- Scheduled blocks fire automatically; stop clears the Pomodoro chain.

**Product & security hardening**
- Autostart toggle (`GET/POST /api/autostart`, Windows Run key → `Launch_Jarvis.vbs`).
- Update check (`GET /api/update` ahead/behind, `POST /api/update` with `confirm: "PULL"`).
- Screen tools wired: `GET /api/screen/capture`, `POST /api/screen/diagnose`.
- Sandboxed tools: `POST /api/tools/shell` (`confirm: "RUN"`, destructive blocklist),
  `POST /api/tools/read_file` (project-root only). All audited.
- Multi-monitor HUD (`hudDisplay`, `Ctrl+Alt+M` cycles displays).
- Accessibility: `prefers-reduced-motion`, `:focus-visible`, `aria-live`, labelled inputs,
  `/` focuses search, `Esc` closes Operations.
- Control Center **Operations** panel: Doctor · AI Brain · Logs · Audit · Backups · Schedule.

## Wave 1 (v19.1) — included again so one bundle covers a clean install

* **Security:** local API token (`storage\\api_token.txt`) on every `/api/*` + `/ws` call
  (public: `/`, `/studio`, `/api/health`); Electron `contextIsolation` + `preload.js`
  channel allow-lists; CSP on both pages; CORS allow-list; DPAPI-encrypted secrets;
  git token scrubbing; patch allow-list; shutdown confirmation; `/docs` disabled.
* **Resilience:** `core/diagnostics.py` (32 checks) + `doctor.py` CLI
  (`--json/--fix/--quiet/--fast`), `GET /api/doctor`, boot verdict in `/api/health`,
  doctor gate in `Start_Jarvis.bat`, focus crash recovery.
* **Focus:** shield levels, category toggles, allow-list, pause budget + auto-resume,
  milestone callouts, daily stats/streak (`GET /api/focus/stats`).
* **Telegram:** server-side search, reply quoting, delete, forward, typing, media download,
  older-message paging, reconnect backoff, live incoming mirroring, rich bubbles.
* **Intelligence:** provider circuit breaker, `/api/ai_health`, `/api/ai_route`,
  local-first routing, relevance memory, daily briefing.
* **Housekeeping:** `requirements.txt`, `requirements-dev.txt`, README, pytest suite,
  GitHub Actions CI.

---

## Apply

1. Copy every file below over its path under `C:\\Jarvis` (create `tests\\`,
   `.github\\workflows\\` if missing).
2. `cd C:\\Jarvis && pip install -r requirements.txt`
3. `python doctor.py` — expect exit code 0 (or a short, specific fix list).
4. Start with `Start_Jarvis.bat`. The Electron shell injects the API token automatically;
   external scripts must send `X-Jarvis-Token` from `C:\\Jarvis\\storage\\api_token.txt`.
5. Optional: `pip install -r requirements-dev.txt && python -m pytest tests -q` (210 tests).
6. Optional, for browser control: `pip install playwright && python -m playwright install chromium`.
7. Optional, to build the installer on Windows: `powershell -File packaging\\build_windows.ps1`.

> Verify with `python doctor.py --json` and the manifest table at the very bottom of this
> document (SHA-256 per file).

"""

def fence_for(text):
    fence = "```"
    while fence in text:
        fence += "`"
    return fence

parts = [INTRO]
digest_lines = []

for rel, lang in FILES:
    path = os.path.join(ROOT, rel)
    text = open(path, encoding="utf-8").read()
    if not text.endswith("\n"):
        text += "\n"
    fence = fence_for(text)
    win_path = "C:\\Jarvis\\" + rel.replace("/", "\\")
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    digest_lines.append((rel, len(text.splitlines()), len(text.encode("utf-8")), sha))
    parts.append(f"### FILE: {win_path}\n\n{fence}{lang}\n{text}{fence}\n\n")

tail = ["---\n\n## File manifest (verify after applying)\n\n",
        "| File | Lines | Bytes | SHA-256 (first 16) |\n|---|---|---|---|\n"]
for rel, lines, size, sha in digest_lines:
    tail.append(f"| `{rel}` | {lines} | {size} | `{sha[:16]}` |\n")
tail.append("\nGenerated for J.A.R.V.I.S. v19.7 — Windows 11, Python 3.11+.\n")

open(OUT, "w", encoding="utf-8").write("".join(parts) + "".join(tail))
print("wrote", OUT, os.path.getsize(OUT), "bytes,", len(FILES), "files")
