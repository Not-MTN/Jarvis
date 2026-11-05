# Phase 5 — HUD audit

**Date:** 2026-11-05
**Scope:** The Electron shell (`hud_app/main.js`, `preload.js`) and the two renderer pages (`index.html` HUD, `control.html` Control Center). Phases 1–3 are complete and Windows-verified; Phase 4 (voice) was accepted earlier. These changes are on the Arena test branch only — not merged to `main`.

## State of the HUD before this phase

Mostly sound. Both windows already ran with `nodeIntegration: false`, `contextIsolation: true`, `webSecurity: true`, a narrow allow-listed preload bridge, navigation/window-open hardening, and an API-token injector scoped to the loopback API. The HUD handles core disconnects honestly (WebSocket reconnect with back-off, "core is offline" state) and `index.html` already renders Telegram data with `textContent`/`data-*` attributes and escaped templates. Telegram rendering in `control.html` was likewise escaped for HTML text contexts.

## Findings and fixes

1. **Inline-handler JS-string injection (`control.html`).** Dozens of inline handlers interpolated values as `onclick="fn('${esc(x)}')"`. `esc()` encodes `'` as `&#39;`, but the HTML parser decodes entities *before* the handler's JavaScript runs, so the quote reappears and terminates the JS string. Values flowing into these handlers include remote-influenced data (Telegram thread/person names and IDs, backup file names, note/reminder IDs). In an Electron renderer, injected script can call the loopback API and the session injector attaches the API token automatically — turning a crafted chat name into local API access. Added a `jsStr()` encoder (JS-escape first, then HTML-escape, plus `<`/newline neutralisation) and applied it to every `'${...}'` handler argument in `control.html` (17 call sites: Telegram select/mute, person notify, daemon toggles, backup restore, schedule blocks, expressions, notes, reminders). A frontend-smoke check now fails if HTML-only escaping ever appears inside a JS-string handler argument again, and unit-exercises `jsStr` against quote/backslash/angle-bracket payloads.
2. **Unsandboxed renderers.** Both windows had `sandbox: false`. The preload bridge only uses `contextBridge`/`ipcRenderer` (plus `process.platform`/`versions`), which are sandbox-compatible, so both windows now run with `sandbox: true`. Static checks pin `sandbox: true`, the absence of `sandbox: false`, and `nodeIntegration: false` for both windows.
3. **Silently swallowed main-process errors.** `main.js` installed empty `uncaughtException`/`unhandledRejection` handlers, making every shell failure invisible. The app still stays alive, but errors are now logged to the console and appended to `storage/hud_main.log` (best-effort, never throws), with a static regression check.

## Noted, deliberately not changed

- `hud_app/main.ts` is a 0-byte placeholder and `cryptoEnvelope.ts` / `plannerClient.ts` (22 KB) are unreferenced TypeScript files. They do not run (Electron loads `main.js`); left in place as possible work-in-progress, recorded here so they are not mistaken for the live shell.
- One runtime-generated JS literal in the notes "read aloud" button inserts `ccEsc(JSON.stringify(...))` (a JSON string literal, where JSON's own escaping plus HTML-decoding round-trips safely). Left as-is; the pattern to copy for new code is `jsStr` or `data-*` attributes.
- Visual design, layout, avatar behaviour and polling cadence were out of scope; the HUD's existing reconnect/state handling tested well in the browser suites.

## Automated audit results

Linux, isolated data, mocked services, headless Chromium (no real Electron):

- **343 Python tests passed** (unchanged; HUD work is JS-side).
- **448 jsdom frontend checks passed** (11 new Phase 5 checks).
- **176 Chromium browser smoke checks passed.**
- **15 real-core/browser integration checks passed.**
- `node --check` passes for `main.js`/`preload.js`.

## Not yet verified (needs Windows)

- **Real Electron with `sandbox: true`**: HUD and Control Center must open, and IPC-dependent features must work — the canary is changing a UI setting, restarting, and seeing it persist (settings flow through the preload bridge). jsdom/Chromium tests cannot prove Electron sandbox compatibility.
- Toasts/notifications, tray, global shortcuts (F8/F9) and Spotify IPC under the sandboxed preload.

## Follow-up round (user-reported HUD problems, same phase)

The user reported: Spotify playing in the desktop app but the HUD Music section says not connected / shows nothing; the HUD should auto-close after a while unless pinned; the dynamic island blocks clicks behind it in both collapsed and expanded states; HUD sections generally need work. All are Phase 5 scope, so the phase stayed open.

**Spotify chain (desktop app → daemon → status file → shell → renderer).** Each link was inspected. Defects fixed: (1) `winsdk` — the SMTC library the daemon needs to read Windows media sessions — was not in `requirements.txt` at all, so a standard install silently fell back to scraping the Spotify window title, which modern Spotify builds no longer fill with "Artist - Song"; it is now a Windows-only requirement. (2) When no Spotify SMTC session exists the daemon fell back to the *current* media session, which could mislabel a browser/video track as Spotify; removed. (3) With winsdk missing the daemon reported the misleading `waiting_for_spotify`; it now reports `winsdk_missing`, and the HUD maps that to "Install winsdk so Jarvis can read Spotify playback: pip install winsdk". (4) A failed daemon spawn (e.g. no `pythonw`) vanished silently in the Electron shell; spawn errors now go to `storage/hud_main.log` via `logMainError`. The status file's `reason` field remains the fastest diagnosis: `daemon_not_running` (file stale/missing) vs `winsdk_missing` vs `waiting_for_spotify`.

**Auto-collapse + pin.** The expanded HUD now collapses back to the island after `hudAutoCollapseSec` (default 45 s) without interaction. Interaction = pointer over the island, clicks/keys, an unfinished chat input, or Jarvis speaking/listening/replying. A 📌 pin button next to the collapse toggle pins it open; the choice persists in UI settings (`hudPinned`, sanitised in the main process).

**Click-through.** Pass-through relied solely on `mousemove` hit-testing, so the state went stale whenever the island changed size without pointer movement (expand/collapse, pane switches, notifications, auto-fit) or the pointer left the window. The renderer now remembers the last pointer position and re-evaluates on `ResizeObserver` changes, every second, and on pointer-leave (which forces click-through).

**Sections UI.** The concrete, reproducible section defects (music honesty, blocking geometry, persistence of open state) are fixed above. A broader visual redesign of every section was *not* attempted blind: it needs the user's per-section problem list (what is hard to read/click, at what size) to avoid churning working layouts. Recorded as open Phase 5 feedback, not silently dropped.

Automated results after this round: 343 Python, **456 frontend** (8 new checks), 176 browser, 15 integration, Ruff clean; the daemon module loads and its canonical status honours the new reason. Still needs Windows: real Spotify playback appearing in the island and Music pane (with winsdk installed into the Jarvis venv), auto-collapse/pin behaviour in the real shell, and click-through against real desktop windows.

### Stale-daemon self-healing (Windows verification catch)

Windows testing of the follow-up round showed the daemon chain alive (`smtc: True`, winsdk already installed) but the status presenting a **YouTube video as the Spotify track, state paused** — written by daemon PID 4120, a pre-update daemon still holding the single-instance lock (`Another Spotify link daemon is already running` in the log), so the fixed daemon could never start. Daemons are detached and survive Jarvis restarts by design; nothing replaced one whose code predated an update. Fix: the daemon now reports `daemonVersion` (2) in its status, the shared normaliser passes it (and the PID) through, and the Electron shell kills a fresh-but-stale-version daemon exactly once per PID, letting the normal stale-file respawn start the current build. Frontend checks pin the version plumbing; the daemon module verifies the field directly. The user's immediate unstick (works on `c29e45d` without repulling): kill the PID from `spotify_status.json` (`Stop-Process -Id $s.daemonPid -Force`), wait ~15 s for the HUD to respawn the daemon, then check the status while Spotify plays.

### Third Windows catch: hung daemon, parked-pointer collapse blocker, pin feedback

Retest showed: (1) the new v2 daemon's status file frozen at `reason: starting_up` with a live PID — its first SMTC await hung, and one hung `poll_media()` froze the loop before any error could be logged; the daemon now bounds each poll with a 6 s `asyncio.wait_for` and reports `smtc_timeout` instead of freezing. (2) Auto-collapse never fired: the 1 s hit-region refresh called `noteHudInteraction()` for a pointer merely *resting* over the island, resetting the idle timer every second; only real pointer movement/clicks/keys (and Jarvis speaking/listening or new replies) now count. The default delay also dropped 45 s → 20 s (a stored 45 from the one shipped build is migrated). (3) The pin *did* toggle but with no observable effect while collapse never fired; the button now swaps 📌/📍, keeps its highlighted state, and toasts the new mode. The shell's stale-daemon restart also no longer requires a *fresh* file — a hung daemon leaves a stale one — and on Windows it verifies via `tasklist` that the recorded PID is still a Python process before killing it (PID-reuse guard). Daemon build is now version 3; new pytest coverage checks the status contract. Suites: 345 Python, 460 frontend, 176 browser, 15 integration, Ruff clean.

### Fourth Windows catch: SMTC awaits never complete on the main loop

With the stale-daemon self-heal working (v2 killed, v3 running), every poll still reported `smtc_timeout`: awaiting winsdk operations on the daemon's main asyncio loop never completes on this machine — a known WinRT/winsdk behaviour where completion callbacks do not fire in that context. The SMTC read now runs via `asyncio.to_thread` on a dedicated STA thread (`CoInitializeEx` apartment-threaded) with its own event loop, bounded at 8 s, and action execution is bounded at 6 s as well. Daemon build is version 4 (the shell restarts v3 automatically). A console-side experiment remains available if this still fails: running `request_async()` in the venv Python directly would separate "winsdk async is broken machine-wide" from "daemon context" — but the thread shape is the documented-reliable pattern either way. Remaining Windows verification: Spotify track visible in island/Music pane on v4; plus the still-unreported pin/auto-collapse and click-through verdicts. Suites: 346 Python, 460 frontend, 176 browser, 15 integration, Ruff clean.

### Fifth Windows catch: timeout layering defeated the STA read

v4 still reported `smtc_timeout` on every poll. Inspection found a self-inflicted flaw on top of the Windows behaviour: `poll_media` allowed the STA thread read 8 s, but the daemon main loop cancelled the whole poll at 6 s, so any SMTC read slower than 6 s could *never* be used; each retry also spawned another `to_thread` read whose late result was discarded. The read path is restructured (daemon v5): one dedicated background SMTC worker thread continuously caches the latest snapshot (7 s freshness), the status loop never awaits SMTC, a wedged Windows media call can strand at most that one thread, and `_smtc_timed_out` now means "no read has completed in 12 s" rather than "this poll was cancelled". The status payload also carries `smtcPhase` (which call the worker is in: request_async / sessions / media_properties / timeline / idle), `smtcLastError`, `smtcSnapshotAgeMs` and `smtcReadAgeMs`, so a single status printout names the wedged call. Four new pytest cases cover snapshot freshness, timeout semantics, diagnostics and worker gating. Suites: 350 Python, 460 frontend, 176 browser, 15 integration, Ruff clean. Windows verification still pending: real track in the island/Music pane on v5, or a status printout showing which phase wedges.

### Sixth Windows result: playback works via title fallback; SMTC wedged at request_async

First working playback on Windows: `state: playing`, real track, via the window-title fallback — while `smtcPhase: request_async` and `smtcReadAgeMs: -1` prove the SMTC worker has never completed even one read; Windows' media-session service (NPSM) is not answering `request_async` at all on this machine (a documented failure mode in which even plain console apps hang the same way). Consequence: title fallback gives track identity but only estimated position/duration and weak pause detection — "not real-time synced", exactly as the user reported. True sync requires SMTC to answer. Shell-side backstop added: a same-version daemon reporting `smtc_timeout` continuously for 90 s is restarted once per PID (tasklist identity check unchanged), so if the Windows service recovers, Jarvis picks it up without manual PID hunting. Remaining Windows-side step for the user: check/restart the per-user "Now Playing Session Manager" service (`Get-Service NPSMSvc*`) and fully restart Spotify, then watch `smtcPhase` leave `request_async` and `smtcReadAgeMs` become a small live number. Suites: 350 Python, 461 frontend, 176 browser, 15 integration, Ruff clean (previous round).
