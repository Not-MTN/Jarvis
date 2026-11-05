# Phase 3 — Hybrid AI audit

**Date:** 2026-11-05
**Scope:** The hybrid (local + cloud) model routing used by chat, voice replies and the agent bridge. Phases 1–2 (reliability, security/privacy) were already complete and Windows-verified; Phase 4 (voice) was pulled forward and accepted on Windows, so Phase 3 was the next incomplete phase. These changes are on the Arena test branch only — not merged to `main`.

## What "hybrid AI" actually is in this codebase

Three components presented themselves as the hybrid brain; only one is live:

| Component | Status |
| --- | --- |
| `query_smart_hybrid_llm` + `call_single_provider` in `core/server.py` | **Live.** Used by HUD chat, voice replies (`_fast_llm_reply`), specialist bots and the agent LLM bridge. Provider order from `ai_provider_order`, optional local-first (`ai_prefer_local`), per-provider circuit breaker with stats at `/api/ai_health`. |
| `core/model_router.py` | Reporting/config only (`/api/router`). The agent loop read its table and did nothing with it. |
| `core/hybrid_mind.py` | **Dead code.** Nothing in the live app imports it; it carried a divergent env-var cascade and a second web-reach implementation. Now clearly marked legacy at the top of the file (kept because packaging metadata references it). |

## Findings and fixes

1. **No overall deadline (main fix).** The cascade tried providers sequentially with per-request timeouts (OpenRouter alone attempted up to 6 models × 14 s), so one unlucky question could block a chat reply — or a spoken answer — for ~2–3 minutes. `query_smart_hybrid_llm` now takes `deadline_s` (default 45 s; conversational replies pass 30 s), passes the remaining budget to each attempt as `timeout_cap`, and every provider request (including the OpenRouter model loop) is clamped to that budget.
2. **Unconfigured providers counted as failures.** A provider with no API key (or Ollama stopped) returned the same failure as a real outage, was written into the circuit-breaker stats, and could sit in cooldown — so `/api/ai_health` showed "failing" providers that were never configured. `call_single_provider` now returns an `unconfigured` sentinel for missing keys / stopped Ollama, and the cascade skips those silently without recording stats.
3. **Dead `force_cloud` parameter.** It was accepted by `query_smart_hybrid_llm`, never used in the body, and never passed by any caller. Removed; the signature now advertises the real `deadline_s` knob.
4. **Duplicate OpenRouter attempts.** The configured model was tried twice when it matched a built-in fallback entry. The model list is now de-duplicated.
5. **Model router lied about Ollama.** `_has_key(cfg, "ollama")` always returned `True`, so routing tables claimed local models/embeddings were available with Ollama stopped (the user's own doctor run showed Ollama stopped). It now probes 127.0.0.1:11434 with a 5-second cache.
6. **Dead agent-loop block removed.** `think()` fetched the model-router table and discarded it; the comment now states plainly that routing lives in the injected LLM callable.

## Not changed (deliberately)

- Provider credentials, vault/DPAPI handling and the Phase 2 context rules (memory/web opt-in, no unrelated Telegram snippets) are untouched.
- `ai_prefer_local` remains a *preference*: if Ollama fails, the cascade may still use cloud. A strict local-only mode is a product decision, not a bug fix; it is noted here as an open option.
- Specialist handoff rules (Phase 9) and agent tool routing (Phase 10) are out of scope for this phase.

## Automated audit results

Linux, isolated test data, mocked providers, headless Chromium:

- **341 Python tests passed** (5 new Phase 3 regressions: unconfigured providers record no failures; the cascade honours the 45 s deadline with shrinking per-attempt caps; the dead parameter is gone from the signature; Ollama availability is probed; plus the pre-existing circuit-breaker/local-first tests).
- **437 jsdom frontend checks passed.**
- **176 Chromium browser smoke checks passed.**
- **15 real-core/browser integration checks passed** (synthetic devices/IPC).
- Ruff clean.

## Windows verification catch: brain router shadowed the cascade

First Windows check of this phase exposed a deeper defect. The user asked a general question via `POST /api/chat_sync`; it answered correctly in 6.4 s, yet `/api/ai_health` showed **zero calls on every provider** and no `lastProvider`. Root cause: `core/brain.py::route_intent` ended in a private Ollama-only fallback (`call_jarvis_llm`, 40 s timeout, own prompt/history, no stats, no breaker) that answered every unmatched question before `route_jarvis_command` could reach the hybrid cascade. With Ollama stopped it would have returned a canned *"At your service, sir. All local systems are operational"* non-answer and blocked cloud providers entirely. The user's Ollama was running, which masked the shadowing.

Fix: `route_intent` now returns `None` for unmatched input, deferring general questions to `query_smart_hybrid_llm` (which also restores the Phase 2 context rules — the brain fallback injected planner tasks and memory facts into its prompt regardless of the opt-in settings). `call_jarvis_llm` remains only as the screen-analysis fallback, and its conversation history is capped. `brain.py` also could not import off Windows (unguarded `pyautogui.FAILSAFE`, `ctypes.windll`, hard-coded `C:\` storage), silently disabling the router in any non-Windows test environment; platform guards now keep it importable and only Windows actions require Windows. Two regression tests cover the deferral both directly and end-to-end through `route_jarvis_command`. Suites after the fix: **343 Python**, 437 frontend, 176 browser, 15 integration, Ruff clean.

One behaviour change to re-verify on Windows: general questions now follow `ai_provider_order` (OpenRouter first by default) instead of always going to local Ollama. Users who prefer local answers can enable "prefer local" (`ai_prefer_local`) in the AI routing settings; trivial prompts still try Ollama first when it is running.

## Not yet verified

- **Real provider behaviour on Windows**: actual latency, which provider answers first with the user's real keys, and whether the 30 s conversational deadline feels right. Mocks cannot prove this.
- Ollama itself: currently stopped on the user's PC, so local-first routing is untested live. Starting Ollama is optional; cloud remains the working path.
- Cost/quality trade-offs of the provider order are unchanged and were not evaluated.

## Windows acceptance

Accepted on the user's Windows PC at commit `3169fd2`. The same `POST /api/chat_sync` question ("Explain what a black hole is in two sentences") answered in **1.2 s** (6.4 s via the old shadow path), `/api/ai_health` reported `lastProvider: ollama` with `ollama: calls=2 ok=2` (the user's saved routing evidently prefers local), and `nvidia_nim` — never configured — remained at `calls=0` instead of accumulating fake failures. Phase 3 is complete; Phase 4 (voice) was already accepted earlier, so the roadmap continues at Phase 5 (HUD).
