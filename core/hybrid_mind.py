# LEGACY / UNUSED: nothing in the live app imports this module. The real
# hybrid provider cascade is query_smart_hybrid_llm in core/server.py
# (vault-backed keys, circuit breaker, overall deadline). This file is kept
# only because packaging metadata references it; do not build on it.
import os, re, json, time, asyncio, threading, subprocess, urllib.parse
from datetime import datetime
import requests

# ============================================================================
# 1. MULTI-AI HYBRID MIND ROUTER (AUTO-DETECT + TOKEN FAILOVER CASCADE)
# ============================================================================
CLOUD_CASCADE = [
    {
        "name": "Gemini-2.5-Pro",
        "type": "gemini",
        "env_key": "GEMINI_API_KEY",
        "model": "gemini-2.5-pro"
    },
    {
        "name": "Nemotron-Ultra-253B",
        "type": "openai_compat",
        "url": "https://integrate.api.nvidia.com/v1/chat/completions",
        "env_key": "NVIDIA_API_KEY",
        "model": "nvidia/llama-3.1-nemotron-ultra-253b-v1"
    },
    {
        "name": "OpenRouter-Auto",
        "type": "openai_compat",
        "url": "https://openrouter.ai/api/v1/chat/completions",
        "env_key": "OPENROUTER_API_KEY",
        "model": "openrouter/auto"
    },
    {
        "name": "OpenAI-GPT4o",
        "type": "openai_compat",
        "url": "https://api.openai.com/v1/chat/completions",
        "env_key": "OPENAI_API_KEY",
        "model": "gpt-4o"
    }
]

LOCAL_OLLAMA_MODELS = {
    "coding": "qwen2.5-coder:7b",
    "reasoning": "deepseek-r1:8b",
    "general": "qwen2.5:7b",
    "vision": "minicpm-v"
}

def needs_cloud_model(prompt: str, task_type: str = "general") -> bool:
    """Auto-detects whether a task needs frontier cloud models or fast local Ollama."""
    p = prompt.lower()
    heavy_keywords = [
        "full project", "architecture", "push to github", "deploy", "multi-file",
        "refactor entire", "research deeply", "analyze repository", "production"
    ]
    if len(prompt) > 650 or task_type in ("heavy_code", "deep_research"):
        return True
    return any(k in p for k in heavy_keywords)

def query_hybrid_mind(system_prompt: str, user_prompt: str, task_type: str = "general") -> dict:
    """
    Routes automatically between Cloud Cascade and Local Ollama.
    If a cloud model hits token/rate limits (429/402/quota), it automatically
    cascades to the next available cloud model, then falls back to local Ollama.
    """
    use_cloud = needs_cloud_model(user_prompt, task_type)

    if use_cloud:
        for provider in CLOUD_CASCADE:
            api_key = os.environ.get(provider["env_key"], "").strip()
            if not api_key:
                continue
            try:
                if provider["type"] == "gemini":
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{provider['model']}:generateContent?key={api_key}"
                    payload = {
                        "contents": [{"parts": [{"text": f"{system_prompt}\n\nUser: {user_prompt}"}]}]
                    }
                    r = requests.post(url, json=payload, timeout=40)
                    if r.status_code == 200:
                        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                        return {"text": text, "model_used": provider["name"], "tier": "cloud"}
                else:
                    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
                    payload = {
                        "model": provider["model"],
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt}
                        ]
                    }
                    r = requests.post(provider["url"], headers=headers, json=payload, timeout=45)
                    if r.status_code == 200:
                        text = r.json()["choices"][0]["message"]["content"]
                        return {"text": text, "model_used": provider["name"], "tier": "cloud"}
                print(f"[HYBRID MIND] {provider['name']} status {r.status_code} (token/quota limit), cascading to next model...")
            except Exception as e:
                print(f"[HYBRID MIND] {provider['name']} error ({e}), cascading...")

    # Local RTX 4060 Ollama Execution (Primary for fast tasks, Fallback for cloud)
    local_model = LOCAL_OLLAMA_MODELS.get(task_type, "qwen2.5:7b")
    try:
        r = requests.post("http://127.0.0.1:11434/api/chat", json={
            "model": local_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "stream": False
        }, timeout=45)
        if r.status_code == 200:
            return {
                "text": r.json().get("message", {}).get("content", "").strip(),
                "model_used": f"ollama/{local_model}",
                "tier": "local"
            }
    except Exception as e:
        return {"text": f"Hybrid Mind error: {e}", "model_used": "none", "tier": "error"}


# ============================================================================
# 2. UNIVERSAL AGENT REACH (ENTIRE WEB, GITHUB, YOUTUBE, REDDIT, SOCIALS)
# ============================================================================
class UniversalAgentReach:
    """Gives Jarvis and every specialist bot unrestricted search & page extraction."""

    @staticmethod
    def search_web(query: str, max_results: int = 6) -> list:
        """Searches across the entire web using DuckDuckGo Lite / HTML JSON."""
        url = f"https://html.duckduckgo.com/html/?q={urllib.parse.quote(query)}"
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        results = []
        try:
            resp = requests.get(url, headers=headers, timeout=12)
            matches = re.findall(r'<a rel="nofollow" class="result__a" href="(.*?)">(.*?)</a>', resp.text)
            snippets = re.findall(r'<a class="result__snippet".*?>(.*?)</a>', resp.text)
            for i, (href, title) in enumerate(matches[:max_results]):
                clean_title = re.sub(r"<.*?>", "", title)
                clean_snip = re.sub(r"<.*?>", "", snippets[i]) if i < len(snippets) else ""
                results.append({"title": clean_title, "url": href, "snippet": clean_snip})
        except Exception as e:
            results.append({"error": str(e)})
        return results

    @staticmethod
    def fetch_page_content(url: str) -> str:
        """Extracts clean readable text from any documentation page, article, or repo."""
        try:
            jina_url = f"https://r.jina.ai/{url}"
            r = requests.get(jina_url, timeout=15)
            if r.status_code == 200:
                return r.text[:12000]
        except Exception as e:
            return f"Could not read page: {e}"
        return ""

    @staticmethod
    def push_to_github(repo_dir: str, commit_msg: str) -> str:
        """Allows the Coding Team Bot to stage, commit, and push code directly to GitHub."""
        try:
            subprocess.check_call(["git", "add", "-A"], cwd=repo_dir)
            subprocess.check_call(["git", "commit", "-m", commit_msg], cwd=repo_dir)
            subprocess.check_call(["git", "push"], cwd=repo_dir)
            return f"Successfully committed and pushed '{commit_msg}' to GitHub."
        except Exception as e:
            return f"GitHub push status: {e}"


# ============================================================================
# 3. DUAL-MODE VOICE ENGINE WITH MID-SENTENCE BARGE-IN INTERRUPTION
# ============================================================================
class JarvisConversationState:
    def __init__(self):
        self.conversation_mode = False
        self.is_speaking = False
        self.stop_speaking_flag = threading.Event()
        self.active_bot_interjections = []

    def parse_wake_or_command(self, transcript: str):
        """
        Supports:
        1. 'Hey Jarvis, conversation mode' -> Locks continuous conversation mode ON.
        2. 'Hey Jarvis, do X for me, done' -> Immediate one-shot command execution.
        3. Mid-sentence barge-in -> Immediately stops TTS playback and processes new input.
        """
        clean = transcript.strip().lower()
        if "conversation mode" in clean:
            self.conversation_mode = True
            return ("mode_switch", "Conversation mode activated. Speak freely anytime—you can interrupt me mid-sentence.")
        if clean in ("exit conversation", "stop conversation", "standby mode"):
            self.conversation_mode = False
            return ("mode_switch", "Returning to wake-word standby.")

        if self.conversation_mode:
            return ("execute", transcript)

        # One-shot command pattern: "hey jarvis ... done"
        m = re.search(r"(?:hey jarvis|jarvis)\s+(.*?)(?:\s+done)?$", clean)
        if m:
            return ("execute", m.group(1).strip())
        return ("ignore", "")

    def trigger_barge_in(self):
        """Called by mic VAD loop when user speaks while Jarvis is talking."""
        if self.is_speaking:
            self.stop_speaking_flag.set()
            try:
                import pygame
                if pygame.mixer.get_init():
                    pygame.mixer.music.stop()
            except Exception:
                pass
            self.is_speaking = False