import os, sys, re, json, time, subprocess, tempfile, hashlib

# Resolve the same portable data directory as the primary core.
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
from core.paths import get_storage_dir, get_creations_dir

STORAGE_DIR = get_storage_dir()
CREATIONS_DIR = get_creations_dir()
os.makedirs(STORAGE_DIR, exist_ok=True)
os.makedirs(CREATIONS_DIR, exist_ok=True)
if sys.stdout is None or sys.stderr is None:
    _log = open(os.path.join(STORAGE_DIR, "studio_daemon.log"), "a", encoding="utf-8", buffering=1)
    sys.stdout = _log
    sys.stderr = _log

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn, requests

AI_CONFIG_FILE = os.path.join(STORAGE_DIR, "ai_config.json")
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"

app = FastAPI()
from core.auxiliary_security import protect_auxiliary_app
protect_auxiliary_app(app, 17779)

PROJECTS = {}

def load_ai_cfg():
    if os.path.exists(AI_CONFIG_FILE):
        try:
            with open(AI_CONFIG_FILE, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            if not isinstance(cfg, dict):
                return {}
            # The core's vault stores Windows secrets as DPAPI blobs.
            if any(isinstance(v, str) and v.startswith("dpapi:") for v in cfg.values()):
                from core.server import dpapi_unprotect
                cfg = {k: dpapi_unprotect(v) if isinstance(v, str) and v.startswith("dpapi:") else v
                       for k, v in cfg.items()}
            return cfg
        except Exception:
            pass
    return {}

def call_hybrid_coder(system_prompt: str, messages_list: list, temp=0.15) -> tuple[str, str]:
    """Uses Cloud API (Groq 70B / Gemini 2.5 / GPT-4o / xAI / OpenRouter) if configured, else local Qwen2.5-Coder."""
    cfg = load_ai_cfg()
    pref = cfg.get("preferred_provider", "auto")
    providers = [pref] if pref != "auto" else ["gemini", "groq", "openai", "xai", "openrouter", "ollama"]
    if "ollama" not in providers:
        providers.append("ollama")

    full_msgs = [{"role": "system", "content": system_prompt}] + messages_list

    for p in providers:
        try:
            if p == "gemini" and cfg.get("gemini_api_key"):
                key = cfg["gemini_api_key"]
                url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={key}"
                txt = f"System: {system_prompt}\n\n" + "\n".join([f"{m['role']}: {m['content']}" for m in messages_list])
                r = requests.post(url, json={"contents": [{"parts": [{"text": txt}]}]}, timeout=45)
                if r.status_code == 200:
                    return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip(), "Gemini 2.5 Flash (Cloud)"

            elif p == "groq" and cfg.get("groq_api_key"):
                headers = {"Authorization": f"Bearer {cfg['groq_api_key']}", "Content-Type": "application/json"}
                body = {"model": "llama-3.3-70b-versatile", "messages": full_msgs, "temperature": temp, "max_tokens": 8000}
                r = requests.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=body, timeout=30)
                if r.status_code == 200:
                    return r.json()["choices"][0]["message"]["content"].strip(), "Groq Llama-3.3-70B (Cloud)"

            elif p == "openai" and cfg.get("openai_api_key"):
                headers = {"Authorization": f"Bearer {cfg['openai_api_key']}", "Content-Type": "application/json"}
                body = {"model": "gpt-4o", "messages": full_msgs, "temperature": temp}
                r = requests.post("https://api.openai.com/v1/chat/completions", headers=headers, json=body, timeout=45)
                if r.status_code == 200:
                    return r.json()["choices"][0]["message"]["content"].strip(), "OpenAI GPT-4o (Cloud)"

            elif p == "xai" and cfg.get("xai_api_key"):
                headers = {"Authorization": f"Bearer {cfg['xai_api_key']}", "Content-Type": "application/json"}
                body = {"model": "grok-2-latest", "messages": full_msgs, "temperature": temp}
                r = requests.post("https://api.x.ai/v1/chat/completions", headers=headers, json=body, timeout=45)
                if r.status_code == 200:
                    return r.json()["choices"][0]["message"]["content"].strip(), "xAI Grok-2 (Cloud)"

            elif p == "openrouter" and cfg.get("openrouter_api_key"):
                headers = {"Authorization": f"Bearer {cfg['openrouter_api_key']}", "Content-Type": "application/json"}
                body = {"model": "deepseek/deepseek-chat", "messages": full_msgs, "temperature": temp}
                r = requests.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json=body, timeout=45)
                if r.status_code == 200:
                    return r.json()["choices"][0]["message"]["content"].strip(), "OpenRouter DeepSeek-V3 (Cloud)"

            elif p == "ollama":
                r = requests.post(OLLAMA_URL, json={
                    "model": "qwen2.5-coder:7b",
                    "messages": full_msgs,
                    "options": {"temperature": temp, "num_ctx": 12288},
                    "stream": False
                }, timeout=180)
                if r.status_code == 200:
                    c = r.json().get("message", {}).get("content", "").strip()
                    return re.sub(r"<think>.*?</think>", "", c, flags=re.DOTALL).strip(), "Qwen2.5-Coder:7B (Local)"
        except Exception:
            pass
    return "", "Fallback"

def extract_html_block(text):
    m = re.search(r"```(?:html)?\s*\n(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if m: return m.group(1).strip()
    idx = text.lower().find("<!doctype html")
    if idx != -1: return text[idx:].strip()
    idx2 = text.lower().find("<html")
    if idx2 != -1: return text[idx2:].strip()
    return text

@app.post("/api/build")
def build_or_iterate(payload: dict):
    project_id = payload.get("projectId", "default_proj")
    raw_prompt = payload.get("prompt", "")
    user_msg = raw_prompt.strip() if isinstance(raw_prompt, str) else ""

    if not user_msg:
        return JSONResponse({"ok": False, "error": "Enter a build request."}, status_code=400)
    if not isinstance(project_id, str) or not project_id.strip() or len(project_id) > 100:
        return JSONResponse({"ok": False, "error": "Invalid project ID."}, status_code=400)
    proj = PROJECTS.get(project_id, {"code": "", "history": [], "path": ""})
    is_followup = bool(proj["code"])
    logs = []

    if not is_followup:
        coder_sys = (
            "You are an Elite Principal Full-Stack Web & Game Engineer. Write a COMPLETE, runnable, single-file HTML5 document (`<!DOCTYPE html><html>...</html>`) with embedded CSS3 and JavaScript.\n"
            "STRICT RULES:\n"
            "1. Output ONLY valid HTML inside ```html ... ``` without placeholders.\n"
            "2. If creating a game: implement a 60FPS `<canvas>` loop, WASD + Arrow Key controls, Score & High-Score HUD, Particle Explosions, and 'Press R to Restart'.\n"
            "3. If building a website/app: implement dark cyberpunk glassmorphism, responsive CSS grid, interactive charts/calculators, OpenSEO meta tags, and state persistence."
        )
        raw_out, model_used = call_hybrid_coder(coder_sys, [{"role": "user", "content": user_msg}])
        code = extract_html_block(raw_out)
        logs.append(f"[Engine • {model_used}] Generated an HTML response.")
    else:
        iter_sys = (
            "You are an Elite Engineer modifying an existing HTML5/JS application based on user chat feedback.\n"
            "Return the COMPLETE, updated `<!DOCTYPE html><html>...</html>` file inside ```html ... ``` with changes applied seamlessly."
        )
        prompt_with_context = f"CURRENT CODE:\n```html\n{proj['code']}\n```\n\nUSER REQUEST:\n{user_msg}\n\nOutput complete updated HTML:"
        raw_out, model_used = call_hybrid_coder(iter_sys, proj["history"][-4:] + [{"role": "user", "content": prompt_with_context}])
        code = extract_html_block(raw_out)
        logs.append(f"[Engine • {model_used}] Generated an updated HTML response.")

    if model_used == "Fallback" or not code:
        return JSONResponse({"ok": False, "error": "No AI provider responded. Configure a provider or start Ollama."}, status_code=503)
    if not re.search(r"<html(?:\s|>)", code, re.I) or not re.search(r"</html\s*>", code, re.I):
        return JSONResponse({"ok": False, "error": "The model did not return a complete HTML document."}, status_code=502)

    slug = re.sub(r'[^a-z0-9]+', '_', project_id.lower()).strip('_')[:60] or 'project'
    suffix = hashlib.sha256(project_id.encode('utf-8')).hexdigest()[:12]
    save_path = os.path.join(CREATIONS_DIR, f"{slug}_{suffix}.html")
    temp_path = None
    try:
        # Atomic replacement preserves the last working version on failed writes.
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=CREATIONS_DIR,
                                         prefix=".studio-", suffix=".tmp", delete=False) as f:
            temp_path = f.name
            f.write(code)
        os.replace(temp_path, save_path)
    except OSError as e:
        if temp_path:
            try:
                os.unlink(temp_path)
            except OSError:
                pass
        return JSONResponse({"ok": False, "error": f"Could not save generated HTML: {e}"}, status_code=500)
    proj["code"] = code
    proj["history"].append({"role": "user", "content": user_msg})
    proj["path"] = save_path
    PROJECTS[project_id] = proj
    logs.append("HTML saved for preview. It has not been tested or verified.")
    return JSONResponse({"ok": True, "code": code, "logs": logs, "savedTo": save_path, "models": model_used})

@app.post("/api/open_external")
def open_external(payload: dict):
    proj = PROJECTS.get(payload.get("projectId", ""))
    if proj and proj.get("path") and os.path.exists(proj["path"]):
        os.startfile(proj["path"])
        return JSONResponse({"ok": True})
    return JSONResponse({"ok": False})

STUDIO_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>J.A.R.V.I.S. // Autonomous 5-Agent Studio</title>
<script src="https://cdn.tailwindcss.com"></script>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: #03060E; color: #F8FAFC; font-family: 'Segoe UI', system-ui, sans-serif; height: 100vh; display: flex; flex-direction: column; overflow: hidden; }
  .mono { font-family: 'Consolas', monospace; }
  .bento { background: linear-gradient(180deg, rgba(14,22,42,0.88) 0%, rgba(5,9,18,0.96) 100%); border: 1px solid rgba(56,189,248,0.24); border-radius: 18px; }
  .capsule-btn { background: linear-gradient(180deg, rgba(30,41,59,0.85) 0%, rgba(12,19,36,0.95) 100%); border: 1px solid rgba(56,189,248,0.35); border-radius: 999px; padding: 6px 14px; font-size: 11px; font-weight: 600; color: #E2E8F0; cursor: pointer; transition: 0.15s; }
  .capsule-btn:hover { border-color: #00F0FF; color: #FFF; box-shadow: 0 0 16px rgba(0,240,255,0.35); }
</style>
</head>
<body>
  <header style="height:56px;background:rgba(2,6,23,0.95);border-bottom:1px solid rgba(0,240,255,0.25);padding:0 20px;display:flex;align-items:center;justify-content:space-between;">
    <div style="display:flex;align-items:center;gap:12px;">
      <span style="width:10px;height:10px;border-radius:50%;background:#00F0FF;box-shadow:0 0 10px #00F0FF;"></span>
      <span class="mono" style="font-size:12px;font-weight:800;letter-spacing:0.15em;color:#67E8F9;">J.A.R.V.I.S. // HYBRID CLOUD + LOCAL 5-AGENT CODING STUDIO</span>
    </div>
    <div style="display:flex;align-items:center;gap:8px;">
      <button class="capsule-btn" onclick="quickPreset('snake', 'Build a neon Cyber Snake 60FPS canvas game with particle bursts, WASD/Arrow controls, score and high-score tracker')">Cyber Snake</button>
      <button class="capsule-btn" onclick="quickPreset('shooter', 'Build a 60FPS Space Invaders arcade shooter with enemy waves, laser particles, shields, and boss battle')">Space Shooter</button>
      <button class="capsule-btn" onclick="quickPreset('saas', 'Build an AI Financial Analytics SaaS landing page with dark glassmorphism, interactive ROI calculator, and pricing tiers')">SaaS Website</button>
      <button class="capsule-btn" style="border-color:#C084FC;color:#E9D5FF;" onclick="openExternal()">↗ Open Fullscreen</button>
    </div>
  </header>

  <div style="flex:1;display:grid;grid-template-columns:390px 1fr;gap:16px;padding:16px;overflow:hidden;">
    <div class="bento" style="padding:16px;display:flex;flex-direction:column;justify-content:space-between;overflow:hidden;">
      <div id="chatFeed" style="flex:1;overflow-y:auto;display:flex;flex-direction:column;gap:10px;padding-right:4px;font-size:12px;">
        <div style="background:rgba(15,23,42,0.9);border-left:3px solid #00F0FF;padding:12px;border-radius:12px;color:#CBD5E1;">
          <b style="color:#67E8F9;display:block;margin-bottom:4px;">5-Agent Hybrid Engineering Studio</b>
          Automatically uses your configured Cloud API keys (Groq 70B / Gemini 2.5 / GPT-4o / xAI) or local Qwen2.5-Coder. Describe any game, website, or app—then chat below to iterate!
        </div>
      </div>
      <div style="padding-top:12px;border-top:1px solid rgba(255,255,255,0.1);display:flex;gap:8px;">
        <input id="promptInp" type="text" placeholder="Describe a project or what to change..." style="flex:1;background:#020617;font-size:12px;color:#FFF;padding:8px 12px;border-radius:12px;border:1px solid rgba(0,240,255,0.35);outline:none;" onkeydown="if(event.key==='Enter') sendPrompt()" />
        <button id="sendBtn" class="capsule-btn" style="background:#00F0FF;color:#020617;font-weight:800;" onclick="sendPrompt()">Build ⏎</button>
      </div>
    </div>

    <div class="bento" style="padding:8px;display:flex;flex-direction:column;overflow:hidden;">
      <div class="mono" style="height:32px;padding:0 12px;display:flex;align-items:center;justify-content:space-between;font-size:11px;color:#94A3B8;border-bottom:1px solid rgba(255,255,255,0.06);">
        <span id="vpStatus">SANDBOX VIEWPORT // Click inside to focus keyboard controls</span>
        <button style="background:none;border:none;color:#67E8F9;cursor:pointer;" onclick="reloadIframe()">↻ Restart Preview</button>
      </div>
      <iframe sandbox="allow-scripts" id="previewFrame" style="flex:1;width:100%;border-radius:12px;background:#020617;border:none;margin-top:8px;"></iframe>
    </div>
  </div>

<script>
let curProjId = 'proj_' + Date.now();
let lastCode = '';

function quickPreset(id, prompt) {
  curProjId = id + '_' + Date.now();
  document.getElementById('promptInp').value = prompt;
  sendPrompt();
}

function reloadIframe() {
  const f = document.getElementById('previewFrame');
  f.srcdoc = lastCode;
  setTimeout(() => f.contentWindow && f.contentWindow.focus(), 150);
}

async function openExternal() {
  await fetch('/api/open_external', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ projectId: curProjId })
  });
}

async function sendPrompt() {
  const inp = document.getElementById('promptInp');
  const txt = inp.value.trim();
  if (!txt) return;
  inp.value = '';

  const feed = document.getElementById('chatFeed');
  const userLine = document.createElement('div');
  userLine.style.cssText = 'background:rgba(0,240,255,0.15);border:1px solid rgba(0,240,255,0.35);padding:10px;border-radius:12px;color:#A5F3FC;margin-left:24px;text-align:right;';
  userLine.textContent = txt;
  feed.appendChild(userLine);
  feed.scrollTop = feed.scrollHeight;

  const btn = document.getElementById('sendBtn');
  btn.disabled = true; btn.textContent = '...';

  try {
    const res = await fetch('/api/build', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ projectId: curProjId, prompt: txt })
    });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || 'Build failed.');
    lastCode = data.code;
    reloadIframe();
    const result = document.createElement('div');
    result.style.cssText = 'background:rgba(15,23,42,0.9);border-left:3px solid #10B981;padding:10px;border-radius:12px;color:#CBD5E1;white-space:pre-wrap;';
    result.textContent = (data.logs || []).join('\n');
    feed.appendChild(result);
    feed.scrollTop = feed.scrollHeight;
    document.getElementById('vpStatus').textContent = `Engine: ${data.models} • Saved: ${data.savedTo}`;
  } catch (error) {
    const result = document.createElement('div');
    result.textContent = 'Build failed: ' + (error.message || 'Studio unavailable.');
    feed.appendChild(result);
    inp.value = txt;
  } finally {
    btn.disabled = false; btn.textContent = 'Build ⏎';
  }
}

const urlParams = new URLSearchParams(window.location.search);
if (urlParams.get('q')) {
  document.getElementById('promptInp').value = urlParams.get('q');
  sendPrompt();
}
</script>
</body>
</html>"""

@app.get("/", response_class=HTMLResponse)
def index():
    return STUDIO_HTML

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=17779, log_config=None)