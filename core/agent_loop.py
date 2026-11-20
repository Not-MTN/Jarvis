"""
J.A.R.V.I.S. OS - agent loop
============================
This is the part that makes Jarvis an agent instead of a command matcher.

Loop:  goal  ->  think  ->  call one tool  ->  observe  ->  think  ->  ...  ->  answer

Backends, tried in order:
  1. **Cloud brain** (whatever the provider cascade already has keys for) - best reasoning;
  2. **Ollama** on `127.0.0.1:11434` - fully offline, still a real LLM;
  3. **Rule planner** - no model at all, still executes the obvious tools and reports.

The model is asked for a single JSON decision per step (portable across OpenAI,
Groq, Gemini, DeepSeek and local models), tool output is fed back verbatim, and
anything that needs approval comes back as `needsConfirmation` instead of running.
"""

import json
import os
import re
import time

from core import plan_memory, tool_registry
from core.tool_registry import execute, list_tools, openai_tools  # noqa: F401
import core.tools_pc  # noqa: F401  (registers PC tools)
import core.tools_web  # noqa: F401  (registers web tools)
try:  # browser tools are optional: Playwright may not be installed yet
    import core.tools_browser  # noqa: F401
except Exception:  # pragma: no cover - degraded without the dependency
    pass
try:  # vision tools register themselves on import
    import core.vision  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # Gmail integration (optional: needs connected Gmail app)
    import core.tools_gmail  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # Vercel integration (optional: needs connected Vercel app)
    import core.tools_vercel  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # Calendar integration (optional: needs connected Gmail app)
    import core.tools_calendar  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # Document Q&A / RAG (optional: needs Ollama)
    import core.tools_docs  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # Image generation (optional: needs OpenAI/OpenRouter key)
    import core.tools_image  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # Sandboxed code execution (optional)
    import core.tools_code  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # Smart home (optional: needs Hue / Home Assistant config)
    import core.tools_smarthome  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # Screen capture + OCR (optional: needs PIL/pytesseract)
    import core.tools_screen  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # Multi-step planner (optional)
    import core.tools_planner  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # First-time setup wizard (optional)
    import core.tools_setup  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # Telegram bot (optional: needs bot token)
    import core.tools_telegram  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # System monitoring (optional: needs psutil)
    import core.tools_system  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # Web search + browsing (optional)
    import core.tools_search  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # File search & organization (optional)
    import core.tools_files  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # Desktop notifications (optional)
    import core.tools_notify  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # Multi-profile support (optional)
    import core.tools_profiles  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # Offline TTS/STT (optional: needs piper/espeak/faster-whisper)
    import core.tools_voice_offline  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # File shelf (drag-and-drop storage)
    import core.tools_shelf  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # Conversation memory
    import core.tools_memory  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # Settings
    import core.tools_settings  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # AI cost & rate tracking
    import core.tools_costs  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # Plugin system
    import core.tools_plugins  # noqa: F401
except Exception:  # pragma: no cover
    pass
from core.tools_web import has_internet

MAX_OBSERVATION_CHARS = 1800

SYSTEM_PROMPT = """You are J.A.R.V.I.S., an autonomous desktop agent running on the user's own PC.

You act by calling tools. Reply with EXACTLY ONE JSON object per turn, no prose, no markdown:
  {"thought": "<one short sentence>", "tool": "<tool_name>", "args": { ... }}
When the goal is complete, or no tool is needed, reply:
  {"thought": "<one short sentence>", "final": "<your answer to the user>"}

Rules:
- One tool per turn. Read each observation before deciding the next step.
- Never invent file paths, app names, URLs, or tool results.
- Report only outcomes supported by observations. A queued command is not a completed action.
- Tools marked [confirm] or [dangerous] pause for the user's approval - ask for them only
  when the goal clearly requires it.
- If a tool fails, adapt (different path/query) instead of repeating it verbatim.
- Be concise in "final": 1-4 sentences unless the user asked for detail.
- Offline means web tools fail; keep working with local tools instead.
"""


def _tool_manual() -> str:
    lines = ["AVAILABLE TOOLS (name [permission] - description - args):"]
    for spec in list_tools():
        props = (spec["parameters"] or {}).get("properties") or {}
        required = set((spec["parameters"] or {}).get("required") or [])
        arg_bits = []
        for key, meta in props.items():
            bit = key + ("" if key in required else "?")
            if meta.get("type"):
                bit += ":" + str(meta["type"])
            arg_bits.append(bit)
        perm = spec["permission"]
        perm_label = "" if perm == "safe" else " [%s]" % perm
        lines.append("- %s%s - %s - {%s}" % (spec["name"], perm_label,
                                             spec["description"][:110], ", ".join(arg_bits)))
    return "\n".join(lines)


def build_system_prompt() -> str:
    return SYSTEM_PROMPT + "\n\n" + _tool_manual()


def _extract_json(text: str):
    """Pull the first JSON object out of a model reply (tolerates fences/prose)."""
    if not text:
        return None
    cleaned = re.sub(r"```(?:json)?", "", str(text)).strip()
    depth, start = 0, None
    for index, char in enumerate(cleaned):
        if char == "{":
            if depth == 0:
                start = index
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0 and start is not None:
                chunk = cleaned[start:index + 1]
                for candidate in (chunk, chunk.replace("'", '"')):
                    try:
                        parsed = json.loads(candidate)
                        if isinstance(parsed, dict):
                            return parsed
                    except Exception:
                        continue
                start = None
    return None


def _normalize_call(decision: dict):
    tool_name = str(decision.get("tool") or decision.get("action") or "").strip()
    args = decision.get("args") or decision.get("arguments") or {}
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except Exception:
            args = {}
    if not isinstance(args, dict):
        args = {}
    return tool_name, args


OFFLINE_RULES = (
    (("what's on my screen", "whats on my screen", "look at my screen", "look at the screen",
      "what is on screen", "what is on my screen", "on my screen", "why is this failing", "what does the error say", "read the error on screen"),
     "look_at_screen", lambda goal: {"question": goal}),
    (("take a screenshot", "grab a screenshot", "capture the screen", "screenshot of"),
     "screenshot_text", lambda goal: {}),
    (("system info", "system status", "cpu", "memory", "ram", "specs", "spec of this pc", "how much ram"),
     "system_info", lambda goal: {}),
    (("disk", "storage space", "free space", "hard drive"),
     "disk_usage", lambda goal: {}),
    (("running process", "processes", "task manager", "what is running"),
     "list_processes", lambda goal: {"limit": 15}),
    (("clipboard", "what did i copy", "copy that"),
     "clipboard_read", lambda goal: {}),
    (("list files", "ls ", "what's in", "whats in", "folder"),
     "list_dir", lambda goal: {"path": _guess_path(goal) or "."}),
    (("find file", "find the file", "where is", "search for file", "locate"),
     "search_files", lambda goal: {"query": _guess_filename(goal)}),
    (("read ", "open the file", "show me the file", "contents of"),
     "read_text_file", lambda goal: {"path": _guess_path(goal) or ""}),
    (("write a note", "write a file", "write to a file", "create a file", "create a note",
      "save a note", "save the note", "make a note", "note down", "jot down", "save it to"),
     "write_text_file", lambda goal: _write_args(goal)),
    (("notify", "remind me", "pop up a message", "send a notification"),
     "notify", lambda goal: {"title": "Jarvis", "message": goal[:180]}),
    (("open ", "launch ", "start the app", "run the app"),
     "launch_app", lambda goal: {"target": _guess_app(goal)}),
    (("internet", "online status", "am i online", "connection"),
     "internet_status", lambda goal: {}),
    (("github",),
     "github_api", lambda goal: {"path": _guess_github(goal)}),
)


URL_RE = re.compile(
    r"((?:https?://)?(?:[a-z0-9-]+\.)+(?:com|org|net|io|dev|ai|co|app|me|info|news|gov|edu)"
    r"(?:/[^\s\"']*)?)", re.I)


def _guess_url(goal: str):
    match = URL_RE.search(goal or "")
    return match.group(1) if match else ""


def _guess_path(goal: str) -> str:
    match = re.search(r"([A-Za-z]:\\\\[^\"'\\n]+|/[\\w./-]{3,})", goal or "")
    return match.group(1).strip() if match else ""


def _write_args(goal: str) -> dict:
    """'save a note to notes.md saying hello' -> {path, content}."""
    low = goal or ""
    name = _guess_filename(low)
    body = ""
    match = re.search(r"(?:saying|that says|with the text|containing|content:?)\s+(.+)$", low, re.I)
    if match:
        body = match.group(1).strip().strip("'\"")
    if not name or "." not in name:
        name = "note-%s.md" % time.strftime("%Y%m%d-%H%M%S")
    path = os.path.join("creations", "notes", name)
    if not body:
        body = re.sub(r"^(please\s+)?(save|write|create|make|jot down|note down)\s+"
                      r"(a|the)?\s*(note|file)?\s*(to\s+\S+\s+)?(saying|that says|with)?\s*",
                      "", low.strip(), flags=re.I).strip() or low.strip()
    return {"path": path, "content": body[:4000]}


def _guess_app(goal: str) -> str:
    match = re.search(r"(?:open|launch|start|run)\s+(?:the\s+)?([\w .+-]{2,40}?)(?:\s+app)?$", goal or "", re.I)
    return match.group(1).strip() if match else ""


def _guess_github(goal: str) -> str:
    match = re.search(r"([\w.-]+/[\w.-]+)", goal or "")
    return match.group(1) if match else "repos/Not-MTN/Jarvis"


def _guess_filename(goal: str) -> str:
    match = re.search(r"([\w.-]+\.(?:py|js|ts|json|md|txt|pdf|csv|xlsx|html|tsx|yaml|yml|toml))", goal or "")
    if match:
        return match.group(1)
    words = [w for w in re.findall(r"[A-Za-z0-9_.-]{3,}", goal or "")
             if w.lower() not in ("find", "the", "file", "where", "search", "for", "locate", "jarvis")]
    return words[-1] if words else ""


def offline_plan(goal: str) -> list:
    """Deterministic fallback when no model is reachable."""
    low = (goal or "").lower()
    target_url = _guess_url(goal)
    if target_url and re.search(r"\b(open|go to|goto|visit|browse|check|read|load)\b", low):
        return [("browser_open", {"url": target_url})]
    for triggers, tool_name, arg_fn in OFFLINE_RULES:
        if any(trigger in low for trigger in triggers):
            try:
                args = arg_fn(goal)
            except Exception:
                args = {}
            if tool_name == "read_text_file" and not args.get("path"):
                continue
            return [(tool_name, args or {})]
    lookup = re.match(r"^(search|look up|google|find out|what|who|when|where|why|how|news|latest|"
                      r"price|weather|score|define|translate)\b", low.strip())
    if not lookup and not any(word in low for word in ("search", "google", "news", "internet")):
        # Not a lookup and not a known PC task: do not guess a random web query.
        return []
    if has_internet() is False:
        return []
    query = re.sub(r"^(search|look up|google)(\s+the)?(\s+web)?(\s+for)?\s+", "", goal, flags=re.I)
    return [("web_search", {"query": query, "limit": 5})]


def _ollama_available(model="qwen2.5:7b", timeout=1.0) -> bool:
    try:
        import requests
        resp = requests.get("http://127.0.0.1:11434/api/tags", timeout=timeout)
        return resp.status_code == 200
    except Exception:
        return False


def _ollama_llm(messages, model="qwen2.5:7b", timeout=90) -> str:
    try:
        import requests
        resp = requests.post("http://127.0.0.1:11434/api/chat",
                             json={"model": model, "messages": messages, "stream": False,
                                   "options": {"temperature": 0.2}},
                             timeout=timeout)
        if resp.status_code != 200:
            return ""
        return ((resp.json() or {}).get("message") or {}).get("content") or ""
    except Exception:
        return ""


def capabilities(cloud_ready=False, cloud_label="") -> dict:
    """What can Jarvis do right now, online and offline?"""
    online = has_internet()
    local_llm = _ollama_available()
    summary = tool_registry.summary()
    if cloud_ready:
        mode = "full"
    elif local_llm:
        mode = "offline-llm"
    elif online:
        mode = "tools-only"
    else:
        mode = "degraded"
    return {
        "online": online,
        "cloudBrain": bool(cloud_ready),
        "cloudLabel": cloud_label or "",
        "localBrain": bool(local_llm),
        "mode": mode,
        "modes": {"full": "cloud brain + internet + PC tools",
                  "offline-llm": "local Ollama brain + PC tools (no internet)",
                  "tools-only": "no brain reachable: deterministic tool planner",
                  "degraded": "offline with no local model: PC tools only"},
        "tools": summary,
        "toolList": list_tools(),
    }


def _tool_ok(result: dict) -> bool:
    """`execute()` wraps tool output; a nested `{"ok": false}` means the tool failed."""
    if not result.get("ok"):
        return False
    inner = result.get("result")
    if isinstance(inner, dict) and "ok" in inner:
        return bool(inner.get("ok"))
    return True


def _observation(result: dict) -> str:
    payload = result.get("result", result.get("error", ""))
    if not isinstance(payload, str):
        try:
            payload = json.dumps(payload, ensure_ascii=False, default=str)
        except Exception:
            payload = str(payload)
    if len(payload) > MAX_OBSERVATION_CHARS:
        payload = payload[:MAX_OBSERVATION_CHARS] + "...[truncated]"
    return payload


def run_agent(goal: str, llm=None, max_steps=6, confirmed=None, ctx=None, emit=None,
              session_id="main", mode="auto", use_memory=True) -> dict:
    """
    Execute a goal with tools.

    llm: optional callable `(messages, system_prompt) -> text`. The server passes its
         provider cascade; without it the loop uses Ollama, then the rule planner.
    confirmed: tool names the user already approved for this run.
    emit: optional callback(step_dict) for live progress.
    """
    goal = str(goal or "").strip()
    confirmed = set(confirmed or [])
    ctx = ctx or {}
    started = time.time()
    if not goal:
        return {"ok": False, "error": "empty goal", "steps": []}

    messages = [{"role": "system", "content": build_system_prompt()},
                {"role": "user", "content": "GOAL: " + goal}]
    steps = []
    pending = []
    retry_counts = {}  # step_index -> retry count for self-correction
    backend = "rules"

    def note(event):
        if callable(emit):
            try:
                emit(event)
            except Exception:
                pass

    def finish_model(answer: str) -> dict:
        if not steps:
            return finish("I didn't run any tools, so I can't confirm that anything was done.", ok=False)
        if any(not step.get("ok") for step in steps):
            return finish(_rule_answer(goal, steps), ok=False)
        return finish(answer)

    def finish(answer: str, ok=True, **extra) -> dict:
        """Return a final payload, but never claim success while approvals are pending."""
        if pending:
            # Deduplicate by tool name so self-correction retries never produce dup confirmations
            seen_tools = set()
            deduped = []
            for p in pending:
                if p.get("tool") not in seen_tools:
                    seen_tools.add(p.get("tool"))
                    deduped.append(p)
            return {"ok": False, "needsConfirmation": deduped, "steps": steps,
                    "backend": backend, "mode": backend,
                    "message": "Approve these steps and run the goal again with them confirmed.",
                    "ms": int((time.time() - started) * 1000)}
        # Record metrics (v19.5)
        try:
            from core import metrics as _metrics
            # Check cancellation
            _cancel = (ctx or {}).get("cancel")
            is_cancelled = False
            try:
                if _cancel and hasattr(_cancel, "is_set") and _cancel.is_set():
                    is_cancelled = True
            except Exception:
                pass
            if is_cancelled:
                _metrics.record_cancel(str((ctx or {}).get("runId") or ""))
            else:
                _metrics.record_agent(backend, bool(ok), len(steps))
                for s in steps:
                    _metrics.record_tool(s.get("tool",""), int(s.get("ms",0)), bool(s.get("ok")))
                if "reusedPlan" in extra or backend=="memory":
                    _metrics.record_plan_hit(True)
        except Exception:
            pass
        if ok and steps and use_memory:
            try:
                plan_memory.remember(goal, steps, ok=True)
            except Exception:
                pass
        payload = {"ok": bool(ok), "mode": backend, "backend": backend, "answer": answer,
                   "steps": steps, "ms": int((time.time() - started) * 1000)}
        # Include cancelled flag if relevant
        try:
            _cancel = (ctx or {}).get("cancel")
            if _cancel and hasattr(_cancel, "is_set") and _cancel.is_set():
                payload["cancelled"] = True
        except Exception:
            pass
        payload.update(extra)
        return payload

    def think() -> str:
        nonlocal backend
        # Task-aware routing (v19.5) - use model_router if configured
        try:
            from core import model_router
            routing = model_router.get_routing_table()
            # For tool_json tasks, prefer cheaper model
            # We keep original llm but routing influences which llm callable is chosen
            # If llm is provided, it already implements routing via server's _agent_llm_callable
        except Exception:
            pass
        if llm is not None and mode in ("auto", "cloud"):
            try:
                text = llm(messages)
                if text:
                    backend = "cloud"
                    return text
            except Exception:
                pass
        if mode in ("auto", "local") and _ollama_available():
            text = _ollama_llm(messages)
            if text:
                backend = "ollama"
                return text
        backend = "rules"
        return ""

    if use_memory:
        # Fast path: replay a plan that already worked for a goal like this one.
        try:
            replay = plan_memory.recall(goal)
        except Exception:
            replay = None
        if replay:
            note({"type": "memory_hit", "plan": replay["id"], "score": replay["score"],
                  "steps": replay["steps"]})
            backend = "memory"
            replayed_ok = True
            for index, item in enumerate(replay["steps"]):
                tool_name, args = item["tool"], item.get("args") or {}
                spec = tool_registry.get(tool_name)
                if spec is None:
                    replayed_ok = False
                    break
                approved = tool_name in confirmed or spec.permission == "safe"
                result = execute(tool_name, args, ctx=ctx, confirmed=approved)
                step = {"step": index + 1, "tool": tool_name, "args": args,
                        "thought": "remembered plan", "ok": _tool_ok(result),
                        "permission": result.get("permission", spec.permission),
                        "ms": result.get("ms", 0)}
                if result.get("needsConfirm"):
                    step["needsConfirm"] = True
                    step["message"] = result.get("message")
                    pending.append({"tool": tool_name, "args": args,
                                    "permission": result.get("permission"),
                                    "message": result.get("message")})
                    steps.append(step)
                    note({"type": "step", **step})
                    break
                step["observation"] = _observation(result)
                steps.append(step)
                note({"type": "step", **step})
                if not step["ok"]:
                    replayed_ok = False
                    break
            if replayed_ok and not pending and steps:
                answer = _rule_answer(goal, steps)
                return finish(answer, ok=all(s.get("ok") for s in steps),
                              reusedPlan=replay["id"], planScore=replay["score"])
            if pending:
                return finish("")
            # Stale plan: forget the steps and reason normally instead.
            steps.clear()
            pending.clear()

    # Cancellation token setup (v19.5)
    cancel_event = None
    try:
        cancel_event = (ctx or {}).get("cancel")
        # Also check server's global cancel registry via runId
        if not cancel_event:
            run_id = str((ctx or {}).get("runId") or "").strip()
            if run_id:
                try:
                    import core.server as srv
                    cancel_event = srv._get_cancel_event(run_id) if hasattr(srv, "_get_cancel_event") else None
                except Exception:
                    pass
    except Exception:
        pass

    for step_index in range(max(1, min(12, int(max_steps or 6)))):
        # Cooperative cancellation (v19.5)
        try:
            if cancel_event is not None and hasattr(cancel_event, "is_set") and cancel_event.is_set():
                return {"ok": False, "cancelled": True, "steps": steps, "backend": backend, "mode": backend,
                        "answer": "Cancelled, sir.", "ms": int((time.time() - started) * 1000)}
        except Exception:
            pass
        note({"type": "think", "step": step_index + 1, "backend": backend, "goal": goal})
        reply = think()
        decision = _extract_json(reply) if reply else None

        if decision is None:
            if backend == "rules":
                plan = offline_plan(goal)
                if step_index >= len(plan):
                    # If we still have pending confirmations, ask for them before finishing
                    if pending:
                        seen_tools = set()
                        deduped = []
                        for p in pending:
                            if p.get("tool") not in seen_tools:
                                seen_tools.add(p.get("tool"))
                                deduped.append(p)
                        return {"ok": False, "needsConfirmation": deduped, "steps": steps,
                                "backend": backend, "mode": backend,
                                "message": "Approve these steps and run the goal again with them confirmed.",
                                "ms": int((time.time() - started) * 1000)}
                    observations = [s for s in steps if s.get("ok")]
                    if not steps:
                        return finish("I could not map that to a tool in offline mode, sir. "
                                      "Try: system status, disk usage, list files in <path>, "
                                      "read <file>, search the web for <topic>, or connect a "
                                      "cloud key / Ollama for free-form goals.", ok=False)
                    ok_all = all(s.get("ok") for s in steps)
                    return finish(_rule_answer(goal, observations or steps), ok=ok_all)
                tool_name, args = plan[step_index]
                thought = "offline plan"
            elif reply and not decision:
                # Model answered in prose instead of JSON: treat it as final.
                return finish_model(reply.strip()[:4000])
            else:
                break
        else:
            thought = str(decision.get("thought") or "")[:200]
            if decision.get("final") is not None and not decision.get("tool"):
                return finish_model(str(decision.get("final"))[:4000])
            tool_name, args = _normalize_call(decision)

        if not tool_name:
            if decision and decision.get("final"):
                return finish_model(str(decision.get("final"))[:4000])
            break

        spec = tool_registry.get(tool_name)
        approved = tool_name in confirmed or (spec is not None and spec.permission == "safe")
        result = execute(tool_name, args, ctx=ctx, confirmed=approved)
        step = {"step": step_index + 1, "tool": tool_name, "args": args,
                "thought": thought, "ok": _tool_ok(result),
                "permission": result.get("permission", spec.permission if spec else "?"),
                "ms": result.get("ms", 0)}
        if result.get("needsConfirm"):
            step["needsConfirm"] = True
            pending.append({"tool": tool_name, "args": args,
                            "permission": result.get("permission"),
                            "message": result.get("message")})
            step["message"] = result.get("message")
        else:
            step["observation"] = _observation(result)
        steps.append(step)
        note({"type": "step", **step})

        messages.append({"role": "assistant", "content": reply or json.dumps(
            {"thought": thought, "tool": tool_name, "args": args})})
        messages.append({"role": "user", "content": "OBSERVATION for %s: %s" %
                         (tool_name, _observation(result))})

        # ---------- self-correction: retry failed steps with a different approach ----------
        # Only retry actual failures, not steps awaiting user confirmation.
        if not step.get("ok") and not step.get("needsConfirm") and step_index < max_steps - 1:
            retry_count = retry_counts.get(step_index, 0)
            if retry_count < 2:
                retry_counts[step_index] = retry_count + 1
                messages.append({"role": "user", "content":
                    "The previous tool call failed or returned an error. "
                    "Try a different approach, tool, or arguments to accomplish the goal. "
                    "Do not repeat the same failing call verbatim."})
                note({"type": "retry", "step": step_index + 1, "tool": tool_name,
                      "retry": retry_count + 1})
                continue  # go back to think() with the failure in context

        if pending:
            # Stop at the first approval requirement so the user is asked once.
            break

    answer = ""
    if steps:
        answer = _rule_answer(goal, steps)
    return finish(answer, ok=bool(steps) and all(s.get("ok") for s in steps))


def _rule_answer(goal: str, steps: list) -> str:
    """Deterministic, readable summary of what the tools returned."""
    if not steps:
        return ("No tool could be selected for that, sir. Say what you want done "
                "(for example: find a file, read it, check system status, search the web).")
    parts = []
    for step in steps:
        tool_name = step.get("tool")
        obs = str(step.get("observation") or "")[:600]
        if tool_name == "disk_usage":
            try:
                data = json.loads(obs)
                parts.append("Disk %s: %s GB free of %s GB (%s%% used)." % (
                    data.get("path", "/"), data.get("freeGb", "?"),
                    data.get("totalGb", "?"), data.get("usedPercent", "?")))
                continue
            except Exception:
                pass
        if tool_name == "system_info":
            try:
                data = json.loads(obs)
                parts.append("System: %s, CPU %s%%, memory %s%% used, %s GB free on the main disk." % (
                    data.get("os", "unknown"), data.get("cpuPercent", "?"),
                    (data.get("memory") or {}).get("usedPercent", "?"),
                    ((data.get("disks") or [{}])[0] or {}).get("freeGb", "?")))
                continue
            except Exception:
                pass
        try:
            payload = json.loads(obs)
        except Exception:
            payload = None
        if isinstance(payload, dict) and payload.get("ok") is False:
            parts.append("%s failed: %s" % (tool_name, payload.get("error") or "unknown error"))
            continue
        if len(steps) == 1:
            parts.append(obs[:1200])
            continue
        parts.append("%s: %s" % (tool_name, obs))
    return " | ".join(parts)[:3000]
