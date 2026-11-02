# Handoff prompt — J.A.R.V.I.S. v19.5 "Operational autonomy"

Copy everything below the line into the next chat. It is self-contained.

---

You are working in a checkout of **`Not-MTN/Jarvis`** on branch
**`arena/b1e399b7-jarvis`**. Work only on that branch: commit there, push only there
(`git push origin arena/b1e399b7-jarvis`), never switch or create branches. The
working tree is clean at **v19.4** (commit `a941c89` after the patch-bundle commit; verify
with `git log --oneline -1`). Today's version string is `19.4`; your finished work is
**`19.5`**.

Your job: implement the twelve upgrades in the "Suggested next" list below, one commit per
item, verifying as you go. Report per item when you finish it, then close with a full recap.

## What the system already is

Jarvis is a local-first AI OS for Windows 11: an Electron HUD (`hud_app/`) over a FastAPI
core (`core/server.py`, ~5,000 lines, port 17780, token auth via `storage/api_token.txt`),
a cloud/Ollama provider cascade, six specialist bots, a Focus Shield, and Telegram MTProto.
Recent layers you must build on, not duplicate:

| module | role |
|---|---|
| `core/tool_registry.py` | `ToolSpec`, `@tool(...)` decorator, permission tiers `safe`/`confirm`/`dangerous`, `execute(name, args, ctx, confirmed)` → `{ok, tool, result|error, permission, needsConfirm, ms}`, per-call timeout thread, audit callback `ctx["audit"]`, `summary()` |
| `core/tools_pc.py` (16) / `core/tools_web.py` (6) | host + internet tools |
| `core/tools_browser.py` (8) | Playwright bridge on a dedicated thread; `browser_click`/`browser_type` are `confirm` |
| `core/vision.py` (3) | `look_at_screen`, `read_image`, provider cascade |
| `core/agent_loop.py` | `run_agent(goal, llm, max_steps, confirmed, ctx, emit, session_id, mode, use_memory)`; plan→act→observe→answer; capability modes `full`/`offline-llm`/`tools-only`/`degraded` |
| `core/plan_memory.py` | successful runs become replayable plans (`storage/plan_memory.json`) |
| `core/daemons.py` | five proactive checks, quiet hours, deferred digest (`storage/daemons*.json`) |
| `core/wake_word.py` | ambient listener, fuzzy phrase match, injectable transcriber |
| `core/tool_forge.py` | draft → AST audit → isolated subprocess test → install (`tools/generated/`) |
| `core/backup.py`, `core/logging_utils.py`, `core/memory_index.py`, `core/focus_schedule.py` | ops layer |
| `packaging/` + `package.json` + `.github/workflows/release.yml` | PyInstaller core + NSIS installer + release pipeline |

33 tools total (pc 16, web 6, browser 8, vision 3). Suite: 163 tests in `tests/` run with
`/home/user/.venv-test/bin/python -m pytest tests -q` (a venv is already prepared there in
the sandbox; on Windows use your own venv). `ruff check --config ruff.toml core doctor.py
tests` must stay clean.

Read these before writing code: `core/tool_registry.py`, `core/agent_loop.py`, the
`/api/agent/*` endpoints in `core/server.py`, `tests/test_agent.py`,
`tests/test_plan_memory.py`, `hud_app/control.html` (Operations panel: tabs are wired in
`opsTab()` / `opsHighlightTab()` and share `OPS` state + `doctorPanelBody`), and
`README.md` (sections per wave).

## Non-negotiable conventions

1. **Idempotent patches.** Long multi-file patch scripts abort on one bad `assert`. Use a
   small `rep(old, new, label)` helper that records applied/failed labels, `grep -n` the
   real text first, and re-run safely.
2. **Never break the approval gate.** Anything with side effects is `confirm` or
   `dangerous`; destructive endpoints require an explicit `confirm` string. Server code
   passes `ctx={"audit": audit}` so every action lands in `storage/audit.log`.
3. **Never raise from a tool.** Return `{"ok": False, "error": "...", "hint": "..."}`.
   Missing optional dependencies must degrade with an actionable hint.
4. **Tests are hermetic.** `tests/conftest.py` has an autouse fixture that redirects
   `plan_memory.PLAN_FILE` to `tmp_path`; do the same for new state files. Never hit the
   network in tests — inject fakes (see `tests/test_browser.py`, `tests/test_vision.py`).
5. **Docs and bundle stay in lockstep.** Update `README.md` per item, bump the version to
   `19.5` in `core/server.py` (FastAPI `version=` and the `/api/health` payload),
   `package.json`, and `packaging/version_info.txt` (tests assert parity), then:
   ```bash
   python tools/gen_patch_doc.py        # rewrites JARVIS_UPGRADE_v19_PATCH.md
   python tools/verify_patch_doc.py     # must print BYTE-IDENTICAL, exit 0
   ```
   Add every new file to `FILES` in `tools/gen_patch_doc.py`.
6. **Commit per item** with a message like `v19.5: <item> - <one line>`. Push at the end.

## The twelve items (work in this order)

### 1. Tool policy file — `core/tool_policy.py`
`storage/tool_policy.json`: per-tool and per-category `allow | ask | deny`, plus path/domain
rules (`deny: ["path:*/storage/*", "domain:*.bank.com"]`). Wire into
`tool_registry.execute()` (single choke point) and into `run_agent` so a denied tool is
reported, never executed. Endpoints: `GET /api/policy`, `POST /api/policy {tools, categories,
rules, confirm:"POLICY"}`. Audit every policy change. Default policy must preserve today's
behaviour exactly (safe=allow, confirm=ask, dangerous=ask). UI: a Policy tab in Operations.
Tests: deny short-circuits before the handler runs (spy), `ask` still yields
`needsConfirm`, domain/path rules match, defaults unchanged.

### 2. Browser identity — encrypted `storage_state`
Persist Playwright cookies/localStorage so Jarvis stays logged in across restarts.
`browser_login_state(save|load|clear)` in `core/tools_browser.py`, encrypted with the same
DPAPI helper the config vault uses (`_is_secret_key` / `dpapi_protect` path in
`core/server.py`), never plaintext. Add `browser_navigate`/`browser_domain_allowlist`
enforcement before `goto` (block non-allowlisted domains when the list is non-empty).
Endpoints: `POST /api/browser/session {action: save|clear, confirm:"SESSION"}`,
`GET /api/browser/status` extended with `loggedInDomains`. Tests: state file is unreadable
without the key, allowlist blocks `goto`, clear removes the file.

### 3. Barge-in & cancellation — voice interrupt + agent cancel token
`stop_speaking_immediately()` already exists. Add: (a) a wake phrase variant "stop" that
cancels speech and the running agent; (b) a cancellation token in `run_agent`
(`ctx["cancel"].is_set()` checked between steps) and `POST /api/agent/cancel` that flips it
for a `runId`; (c) `/api/agent/run` accepts `runId` and returns partial steps when cancelled
(`{"ok": false, "cancelled": true, "steps": [...]}`). Tests: cancel mid-plan stops further
tool calls (fake LLM that always requests another tool), "stop" maps to cancel, speech stop
still works.

### 4. Parameterised plan memory — slots + drift detection
Extend `core/plan_memory.py`: values that look like paths/queries become slots
(`<path>`, `<query>`, `<name>`), stored as `pattern` + `slots`. `recall()` returns a plan
whose slots are filled from the new goal; a plan whose `toolFingerprint` (sorted tool names,
`permission`) no longer matches the live registry is skipped and pruned. `remember()` stores
the fingerprint + `version: 2`; migrate v1 entries transparently. Tests: "read notes.md"
replays for "read todo.md" with the right path, mismatched fingerprints are skipped, v1
files migrate.

### 5. Evaluation harness — `tools/eval_suite.py` + `tests/test_eval.py`
A YAML/JSON suite (`evals/goals.json`) of ~25 goals with expected tool sequences and
`forbid` lists ("never call `shell` for 'check disk'"). Runner: `python tools/eval_suite.py
--mode rules --json` replays each goal with a fake LLM (deterministic), asserts the tool
sequence, prints pass rate/latency, exits non-zero on regression. Store the last run in
`storage/eval_last.json`; add a Daemon job "nightly eval" that only notifies on failure.
CI: add a step. Tests: harness detects a deliberately wrong sequence.

### 6. Self-healing doctor — `--fix` for real
`doctor.py` already has `--fix` scaffolding. Map failing diagnostics to safe repairs
(reinstall a pip package, recreate `storage/api_token.txt`, reset a corrupt JSON state file
to its default, restart the Spotify daemon, clear a stale PID) and require `--fix --yes` or
`confirm:"FIX"` over HTTP (`POST /api/doctor/fix`). Every fix is audited and re-runs the
check afterwards, reporting `before/after`. Tests: corrupt a state file → fix recreates it;
a fix that cannot run reports `skipped` with a reason and never raises.

### 7. Daemon delivery channels — Telegram + digest
`core/daemons.py` gains a delivery list: local HUD (today), Telegram (existing Telethon
client in `core/server.py`), and a `morningDigest` job that summarises the last 24 h of
findings at a configured hour. `POST /api/daemons {delivery:{telegram:true}, digestHour:8}`.
Failures in one channel must not block the others. Tests: a channel that raises does not
prevent the next channel; digest respects the hour and produces one message.

### 8. Forge 2.0 — multiple test cases, versions, rollback, hash pinning
`core/tool_forge.py`: `install()` accepts `cases: [{args, expect}]` (all must pass in the
sandbox before install), writes `tools/generated/<name>@<n>.py` with `storage/forge_registry.json`
tracking versions and a SHA-256 per version. At load, a module whose hash no longer matches
is **refused** (log + status). `POST /api/forge/rollback {name, to, confirm:"ROLLBACK"}`.
Tests: a failing case blocks install, edited file refuses to load, rollback restores the
previous version and hash.

### 9. Task-aware model routing — `core/model_router.py`
Route by task class instead of one cascade: `tool_json` (small/cheap, low temperature),
`reasoning` (strongest available), `vision` (vision providers only), `embed` (Ollama). Config
keys `router_tool_model`, `router_reason_model`, and per-provider overrides; expose
`GET /api/router` + `POST /api/router`. `agent_loop` uses `tool_json` for its JSON decisions
and falls back to the old cascade when unconfigured. Tests: routing table respects config,
unknown task falls back, no key → next provider.

### 10. Remote agent bridge — Telegram → agent
Whitelisted Telegram chats can run agent goals: `POST`-free path — the Telethon handler
calls `run_agent` with `confirmed=[]` and replies with the answer plus a one-line step
summary; `confirm` tools require a second message (`yes <runId>`). Config:
`telegram_agent_enabled`, `telegram_agent_chats`, `telegram_agent_allow_tools` (default:
read-only tools). Every run audited as `agent.remote`. Tests: unauthorized chat ignored,
whitelisted chat executes, confirm flow needs the second message, deny-listed tool refuses.

### 11. Portable mode + signed builds
`JARVIS_HOME` environment variable (default `C:\Jarvis`) respected by every storage path
helper (`storage/`, `creations/`, logs, tokens) — do it via one resolver, not scattered
edits. `packaging/build_windows.ps1` gains `-Portable` (zip layout with `data\` beside the
exe) and signs when `CSC_LINK` is set; document Authenticode + SHA-256 verification in
`packaging/README.md`. Tests: with `JARVIS_HOME` pointed at `tmp_path`, token/log/backup
paths move; default path unchanged.

### 12. Metrics & health page — `core/metrics.py` + `/metrics`
Record per-tool latency/success (ring buffer, `storage/metrics.json`), plan-memory hit
rate, daemon alerts, agent runs and cancellations. `GET /api/metrics?window=24h` returns
aggregates; a **Metrics** tab in Operations renders the top-10 slowest tools, success
percentages and 24 h sparkline (pure CSS bars — no new JS deps). Tests: aggregates are
computed from a seeded buffer, empty window returns zeros, endpoint requires the token.

## Order and dependencies

1 → 2 → 4 → 3 → 5 → 6 → 7 → 8 → 9 → 10 → 11 → 12. Item 1 (policy) and 3 (cancel token) are
choke points: land them before anything that calls `execute()` or `run_agent()`. Item 5
(evals) should exist before 8 and 9 so regressions are caught.

## Definition of done

* Every item has tests; the suite grows from 163 to **200+** and passes wholesale.
* `ruff check` clean, `compileall` clean, `node --check` clean for `main.js`, `preload.js`
  and both inline renderers (`tests/test_ui_contract.py` and CI enforce parts of this).
* Version `19.5` everywhere; `JARVIS_UPGRADE_v19_PATCH.md` regenerated and
  `tools/verify_patch_doc.py` prints `ROUND TRIP: BYTE-IDENTICAL`.
* `README.md` has a "v19.5 — operational autonomy" section with a table of the new
  endpoints, and the test count updated.
* Per-item commit, final push to `arena/b1e399b7-jarvis`, and a report that states for each
  item: what it does, files touched, endpoints, tests added, and how you verified it live
  (boot `python core/server.py`, curl with `X-Jarvis-Token: $(cat storage/api_token.txt)`).

## Do not

* Do not touch `.git`, `storage/` contents, or any secret path.
* Do not make a destructive tool `safe`, add a bypass for the approval gate, or log tokens.
* Do not replace the Operations panel; add tabs to it.
* Do not introduce new npm/Python dependencies unless the feature is impossible without them
  (Playwright and Faster-Whisper are already optional). Anything new must degrade cleanly.
