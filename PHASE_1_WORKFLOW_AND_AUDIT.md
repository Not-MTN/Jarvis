# Phase 1 — reliability foundation: implementation audit

**Date:** 2026-11-05
**Update:** Phase 2 changes and the latest combined verification are documented in `RELIABLE_SECURE_FOUNDATION_AUDIT.md`; earlier findings below are historical where superseded.
**Status:** Phase 1 implementation and available automated audit complete. **Windows/live-integration acceptance is still open**: this Linux sandbox cannot verify your Windows desktop, hardware, credentials, cloud services or packaged installer. This is not a certification that every feature or button works. Do not move to Phase 2 under the assumption that these checks have passed.

## Working agreement

Build on the existing application. At the end of each phase: run relevant checks; review code, failure cases and outstanding risks; report what passed and what was not tested. Ask the user for decisions when product preferences, permissions, destructive behavior or meaningful trade-offs are involved. Track limitations rather than silently accepting failed tests.

## Phase 1 changes

### Startup and shutdown
- Escaped Windows batch metacharacters in launcher messages after a Windows run exposed `Dependency` and `Master` command errors. Regression test added; the updated launcher still needs a Windows re-test.
- Removed the Windows quit command that indiscriminately killed **all** `python.exe` and `pythonw.exe` processes, including unrelated applications. Jarvis asks the core to shut down gracefully; the independently locked Spotify daemon may remain running for reuse. The shutdown path no longer promises to stop every component.
- The batch launcher checks whether Telethon is installed rather than running `pip install` on every startup. Missing Telethon is reported; dependencies can be installed explicitly.
- The obsolete `core/main.py` CLI now exits with clear supported-launch instructions instead of importing a nonexistent class. The supported server and HUD are retained.

### Honest specialist and workflow results
- ATLAS reports failure if no complete HTML was generated. A preview is identified as untested, and saving failure is reported separately. No QA is implied.
- PRISM returns a prepared, unverified external image request rather than claiming a rendered image; the UI waits for load or displays a failure, clears stale imagery, and labels the 1536×1536 option accurately. The image host was added to the UI content security policy.
- Specialists show failed/cancelled stages without overwriting them with 100% success. Model failures are reported; cancellation is checked after model responses. Cancellation remains cooperative and cannot interrupt an in-flight model call.
- The UI and status replies use stage names rather than treating animated percentages as measured progress. The underlying progress bar remains an approximate stage indicator.
- Workflows stop at a failed or busy specialist, reject invalid steps, and do not treat a steering acknowledgement as a completed task. There remains a narrow race between checking a bot's busy state and dispatching it; this is not a full workflow scheduler.
- Specialist dispatch displays failures and restores the draft. The workflow UI displays failures instead of swallowing them.

### Generated content and standalone studio
- Escaped untrusted text in the touched specialist and workflow feeds. Embedded generated previews have script-enabled, opaque-origin sandboxes; the core's public `/studio` preview also receives a restrictive sandbox CSP. Generated applications that need APIs, same-origin storage or external connections may not work inside these previews.
- The Control Center's preview button now describes its actual destination rather than claiming to open port 17779.
- The separate coding studio now uses portable Jarvis paths, reads DPAPI secrets through the core helper, reports missing providers and incomplete HTML, uses atomic file replacement, and preserves prior project state on failure. It no longer claims an automated QA audit ran. Its preview is sandboxed and its chat uses text nodes.
- The studio remains a separate optional service. It is **not started by the standard launcher**, and its permissive CORS/no-token setup still requires security redesign before it is used with sensitive data. No claim is made that the auxiliary studio is production-hardened.
- Added regression tests and enabled the existing frontend smoke suite in CI.

## Final checks in the sandbox

| Check | Result | What it actually proves |
|---|---:|---|
| Python pytest | **290 passed** | Unit/API and regression tests, many using fakes; Linux, isolated data directory. |
| Frontend smoke | **434 passed** | jsdom with mocked bridge/services. |
| Chromium browser smoke | **175 passed** | Real headless browser and mocked preview, including new specialist output/sandbox/image-failure checks and responsive layouts. |
| Core + browser integration | **15 passed** | Real local HTTP/WebSocket with simulated Electron IPC and synthetic devices/data. |
| Ruff, compileall, JS syntax, diff whitespace | **Passed** | Static/compilation checks; not a live-device test. |

Chromium and its supporting libraries were installed outside the repository for this audit. External AI, Spotify, Telegram, microphone and Windows services were **not** used in those checks.

## Remaining acceptance checks — must be performed on Windows

1. Install declared dependencies, run `python doctor.py` and address required failures; launch with `Start_Jarvis.bat`, verify core and HUD, then quit while another harmless Python process runs. Confirm that unrelated process remains alive and verify the desired Spotify-daemon lifecycle.
2. Exercise all key surfaces on the actual PC: HUD/Control Center, chat, focus start/stop and settings restoration, notes/reminders, browser, voice capture and interruption, Spotify, Telegram, and offline/error recovery. Use test accounts/data and avoid irreversible actions.
3. Test configured local/cloud models and PRISM with a non-sensitive prompt. Confirm image load/error state and generated HTML sandbox behavior; verify expectations for previews requiring external resources or same-origin storage.
4. Verify the installed Windows package and autostart/restart paths separately. The tests above do not cover an installer, GPU, webcam, microphone or real operating-system policy.

## Open findings for Phase 2 and later

- **Privacy, high priority:** the current main cloud model path includes snippets of active Telegram chats and relevant memory in prompts. Avoid cloud use with sensitive chats until context sharing is redesigned and explicitly controlled.
- **Biometrics, high priority:** the separate biometric lab has fail-open voice-verification cases. Do not use it to secure access.
- **Auxiliary studio, high priority:** separate unauthenticated service with permissive CORS; do not expose or trust it for sensitive use before security work.
- **Permissions:** some policy settings can bypass approval; shell blocklists and forge checks are not a comprehensive sandbox. Approval and access boundaries need Phase 2 review.
- **Scope limits:** other asynchronous UI paths still contain swallowed errors; not every function and feature has been exercised. Stage progress is not a measure of quality or verified completion. Standalone services, OS-specific operations, provider models, and actual image delivery remain dependent on configuration and external systems.
- The earlier `JARVIS_CODEBASE_AUDIT.md` documents the original snapshot, so its line numbers and descriptions may be historical after these changes.

## Future phases

2. Security, privacy, and permissions. 3. Hybrid AI brain. 4. Voice and presence. 5. HUD and Control Center. 6. Memory and knowledge. 7. PC control. 8. Browser and internet. 9. Specialists. 10. Multi-agent workflows. 11. Communications. 12. Focus and proactive assistance. 13. Advanced experiences. Phase boundaries can change with user priorities; no phase is accepted solely because code was written.
