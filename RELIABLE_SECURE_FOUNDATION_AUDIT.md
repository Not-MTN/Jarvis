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

- **312 Python tests passed** after the cold-start preflight fix.
- **435 jsdom frontend smoke checks passed.**
- **176 Chromium browser smoke checks passed.**
- **15 real-core/browser integration checks passed** using synthetic devices and IPC.
- Ruff, Python compilation, JS syntax checks and `git diff --check` passed.

These include mocks; none verifies actual Windows DPAPI, real credentials, Telegram delivery, Spotify, audio hardware, AI providers, full Electron/Windows process lifecycle, or installer behavior. Simulated browser and test dependencies are not packaged deliverables.

### Windows test update

On the user's Windows PC, the revised launcher reached all four steps without the previous batch ampersand errors. The user ran the isolated Phase 1/2 Python suite: **38 passed**, with a third-party Starlette deprecation warning. The mocked Chromium suite passed **176** checks. The frontend suite initially failed its SVG fallback comparison; reproducing with CRLF files showed that the test compared Windows checkout line endings against JavaScript template literals literally. The comparison now normalizes CRLF and retains exact content matching; the Windows rerun passed **435** frontend checks. A real Windows DPAPI save/reload using a dummy key and isolated data passed; this does not test existing keys or restart under a different account. After gracefully stopping the existing Jarvis core, the real-core/browser integration suite passed **15** checks with simulated devices and IPC. The user also ran the fast doctor against the running installation: **24 checks, 0 failures**, including 7 encrypted and 0 plaintext secrets as counted by the doctor. The first cold-start launcher printed a warning before starting the core; its saved report has not yet been inspected. The launcher preflight has been corrected not to require the not-yet-started core, while ordinary doctor runs still require it; the correction still needs Windows verification. These results do not confirm both app windows opened or exercise live services, hardware, or complete Windows acceptance.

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
