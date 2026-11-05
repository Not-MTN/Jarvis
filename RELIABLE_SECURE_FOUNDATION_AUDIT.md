# Reliable and secure foundation — combined audit

**Date:** 2026-11-05
**Scope:** Phase 1 reliability and the initial Phase 2 privacy/permission hardening in this Arena working branch. These changes are not yet on GitHub `main` or the user's Windows PC. The automated checks below are complete; **Windows/live-service acceptance and a comprehensive security review remain open**. Do not read this document as a claim that Jarvis is secure against every threat or that all features have been tested.

## Phase 1 — reliability

See `PHASE_1_WORKFLOW_AND_AUDIT.md` for the full details and Windows checklist. Changes include removing the destructive global Python-process kill on quit, fixing Windows batch metacharacters, making startup dependency checks non-mutating, reporting specialist/workflow failures honestly, isolating generated previews, and improving the optional studio's error handling and file writes. The legacy CLI now explains how to start the supported app instead of failing on a nonexistent class.

User-tested **old Windows checkout**, not these changes: the HUD and Control Center opened; after startup the doctor reported the core listening on port 17780. The user-provided `Auto_Sync_GitHub.bat` uses `git reset --hard origin/main` and can discard tracked local modifications. It only fetches `main`, so the changes in this branch will not arrive until separately reviewed and published. Do not run that watcher against unbacked-up tracked changes.

## Phase 2 — implemented hardening

1. **Context minimization.** Main hybrid model requests no longer append unrelated Telegram chat snippets. Saved memory and automatic keyword-triggered web retrieval default to off; explicit options enable them. Chat history and content a user explicitly asks the assistant to process may still be sent to cloud providers. Selecting Telegram AI Draft sends the selected conversation to the configured model cascade, which can include cloud providers. Local preference can still fall back to cloud.
2. **Telegram:** AI reply is a draft, not a sent message; the UI asks the user to review it and uses the existing explicit Send action. Drafts are not inserted if the selected chat/input changes while generating. Manual send paths report failures and preserve input when possible. Incoming Telegram remote commands are disabled because the former implementation had unsafe authorization/allowlist ordering; normal messaging stays available. Existing enabled remote settings no longer activate the bridge. Reintroducing remote commands requires a separately reviewed security design.
3. **Agent authorization:** a policy failure blocks tool execution; policy `ask` also works for tools normally marked safe. A configured `allow` does not bypass built-in approval for confirm/dangerous tools. The API no longer accepts broad approve-all or approval by tool name. The operations panel shows the exact proposed tool and arguments and approves one server-stored, five-minute, single-use action. The model is not called again between review and execution; a changed model response cannot alter that approved action. After execution the agent does not automatically resume. Other direct APIs and internal helper calls must still be evaluated individually; this is not a universal transaction/undo system.
4. **Vault:** API config responses expose only whether secrets are configured, never the secret values. Blank vault fields preserve existing secrets; explicit remove checkboxes delete them. Windows configuration saves reject DPAPI encryption failure and report write failure. On non-Windows, DPAPI is unavailable and existing code may store secrets in plaintext; old plaintext configs/backups may remain on disk. Windows encryption must be tested on the actual user's account.
5. **Biometrics:** missing enrollment, invalid/mismatched samples and exceptions now return failure, not success. Removed the hard-coded high-pitch rejection. The voice comparison is experimental and **not authentication**; no anti-spoofing, calibration, accuracy testing, or face authentication has been established.
6. **Auxiliary studio services:** restricted browser origins and hostnames, and require same-origin headers for mutation requests. These checks defend against ordinary cross-site browser requests and DNS rebinding but are not authentication against a malicious local process. These services remain loopback-only; do not expose them to a network.
7. Tests cover private context defaults, policy failure/ask behavior, exact one-time approvals, draft-only Telegram, disabled remote execution, secret redaction/encryption failure, auxiliary origin guards, and biometrics failure paths. README and the CI frontend smoke step were updated.

## Automated audit results

Run in Linux with isolated test data, mocked external services and an externally installed headless Chromium:

- **325 Python tests passed** after speech language and voice-output changes.
- **437 jsdom frontend smoke checks passed.**
- **176 Chromium browser smoke checks passed.**
- **15 real-core/browser integration checks passed** using synthetic devices and IPC.
- Ruff, Python compilation, JS syntax checks and `git diff --check` passed.

These include mocks; none verifies actual Windows DPAPI, real credentials, Telegram delivery, Spotify, audio hardware, AI providers, full Electron/Windows process lifecycle, or installer behavior. Simulated browser and test dependencies are not packaged deliverables.

### Windows test update

On the user's Windows PC, the revised launcher reached all four steps without the previous batch ampersand errors. The user ran the isolated Phase 1/2 Python suite: **38 passed**, with a third-party Starlette deprecation warning. The mocked Chromium suite passed **176** checks. The frontend suite initially failed its SVG fallback comparison; reproducing with CRLF files showed that the test compared Windows checkout line endings against JavaScript template literals literally. The comparison now normalizes CRLF and retains exact content matching; the Windows rerun passed **435** frontend checks. A real Windows DPAPI save/reload using a dummy key and isolated data passed; this does not test existing keys or restart under a different account. After gracefully stopping the existing Jarvis core, the real-core/browser integration suite passed **15** checks with simulated devices and IPC. The user also ran the fast doctor against the running installation: **24 checks, 0 failures**, including 7 encrypted and 0 plaintext secrets as counted by the doctor. The first cold-start launcher printed a warning before starting the core; its saved report confirmed the sole failure was the not-yet-started core. The launcher preflight was corrected while ordinary doctor runs still require the core. On Windows the updated Phase 1 suite passed 21 tests; a subsequent cold start produced no warning, and the fast doctor reported 24 checks with no failures. Live read-only API checks reported memory context and automatic web lookup disabled, Telegram remote execution disabled and unavailable, and no recognized secret fields exposed in the public configuration. The user subsequently ran the full doctor: **32 checks, 0 required failures, 2 optional warnings** (Ollama not running and default Telegram API credentials); the running core reported idle and Telegram linked. These results do not confirm both app windows opened or exercise live messaging, hardware, or complete Windows acceptance.

## Open findings / release blockers

- **Windows acceptance:** retest the updated branch on the user's PC using the Phase 1 checklist. Test startup/shutdown with an unrelated harmless Python process running, vault save/restart/removal with a dummy key, microphone, Spotify, Telegram drafts and send to a test chat, and focus restoration. Do not ask the user to send keys, tokens, session files, or unredacted private conversations.
- **Security is not complete:** no independent penetration test or thorough end-to-end permission review. Other API endpoints, legacy interfaces, browser redirects, background daemons, file paths and agent integrations may have additional unsafe behavior. The current local API token and auxiliary origin checks are not protection against malware running under the same account.
- **Approval limits:** the Python `run_agent` library still supports legacy name-based confirmation for trusted internal callers/tests; the public agent-run API rejects that and bulk approvals. Other direct APIs have their own confirmation semantics. A tool's timeout does not guarantee its operating-system side effects stopped, and approvals do not make shell or generated tools safe.
- **Sensitive data:** logs, memory, Telegram cache, backups, browser profiles and session files can contain private information even without API keys. Backups' default set includes Telegram cache. Existing plaintext secrets and backup archives need a migration and retention review.
- **Generated content:** sandboxing limits privileges and can break generated apps; the separate studio is not started automatically and lacks local-process authentication. Forge AST checks/subprocess execution are not a hardened sandbox.
- **Automation:** desktop/browser agents can misinterpret untrusted page content. No universal undo, action sandbox, recipient-specific policy, or robust prompt-injection defense has been implemented.
- **External behavior and drift:** model/provider availability, image service availability, privacy policies, and price are external. Provider fallback can use cloud unless configured and controlled more strictly in a future privacy-mode design.

## Next decision before deployment

Once the user wants to install these changes, inspect the full diff, agree how to publish it, back up `storage` and other personal data outside the repo, and stop the destructive auto-sync watcher before updating. Only publish/merge with the user's explicit approval. Then perform the Windows checklist and record actual results before considering the foundation accepted.

## Voice issue under investigation

The user reports manual Talk timing out and wake word not responding. Wake word was disabled in the live settings. The live app had a loaded small Whisper model; a separate synthetic CPU transcription completed in seconds, but that does not identify whether the running app stalls on transcription or command routing. Added privacy-conscious stage timing (no transcripts or responses), one in-flight renderer upload, and an honest timeout warning. The underlying timeout remains unresolved and needs Windows diagnostics; aborting the browser request does not cancel work already running on the server. Wake word should not be enabled without explaining its continuous microphone and possible cloud-transcription behavior.

### Windows voice investigation update

The live core logged transcription starts that did not finish, while synthetic silence returned. A separate Windows CPU test with locally generated speech loaded the small model in 1.5 seconds and transcribed speech in 3.5 seconds; an earlier tone-only test did not prove speech inference. The core now defaults to CPU (`int8`) instead of trying CUDA first, and logs non-content STT stages; CUDA remains an explicit configuration opt-in. Transcriptions taking over 75 seconds are discarded before command routing to reduce stale execution. This does not cancel work already in command routing, nor prove GPU was the root cause. Windows live voice and wake-word acceptance are still outstanding.

### Windows manual Talk result

The user confirmed manual Talk works after the CPU-default update. Live logs showed spoken utterances transcribed in about four seconds and routed in about one second. Wake word was previously disabled and remains to be enabled and verified; this does not establish other hardware or cloud acceptance.

### Wake-word capture follow-up

The user enabled wake listening on Windows. The listener reported four utterances and transcripts, but zero wake matches, so wake behavior is not yet accepted. The energy gate dropped the first 100–150 ms of speech; it now retains a bounded 250 ms pre-roll, with regression coverage. The old wake module's claim that transcription was local-only was incorrect: the shared cascade can fall back to cloud, which is now documented. This change may improve recognition but is not proven to fix the user's wake-word issue until tested on their microphone.

### Wake listener responsiveness

The user reported delayed or absent responses after wake matching; Windows status showed two wake matches, not proof of end-to-end response. Previously wake transcription and command handling blocked microphone reading. Live capture now dispatches work to one bounded background worker, discarding utterances received while busy rather than executing stale queued commands. Stopping invalidates a transcription that has not yet routed; it cannot cancel a command already in progress. This should avoid blocking capture, but may drop speech while busy and does not make CPU transcription or cloud replies instantaneous. Windows acceptance remains pending. Wake mode must keep listening for its phrase; this implementation transcribes ambient speech, can fall back to cloud, and keeps the latest transcript in runtime status. Hands-free Talk can respond without a wake word and should be turned off for wake-only behavior.

### English recognition and voice output

The user reported English speech being recognized as another language and wake acknowledgments not being audible. Faster-Whisper was not receiving a language at all. Speech recognition now defaults to English, can be switched to auto-detect in Voice & Speech, and supplies the English hint to local Whisper and cloud Whisper services; browser fallback uses English when selected. Windows SAPI English fallback depends on an installed English recognizer. TTS cloud generation now has an eight-second timeout and Windows media playback has failure/open deadlines, so fallback can occur rather than waiting indefinitely. Offline-only TTS no longer falls through to cloud on a Kokoro failure. Tests cover behavior with mocks; actual Windows playback, recognition accuracy, speed and service fallback remain unverified. CPU recognition and model/provider calls still impose latency; wake detection remains experimental and cannot be represented as instantaneous.
