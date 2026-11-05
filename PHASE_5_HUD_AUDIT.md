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
