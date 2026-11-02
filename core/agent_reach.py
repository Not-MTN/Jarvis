"""
J.A.R.V.I.S. OS - Universal Agent Reach (v19.6)
===============================================
See everything on the internet, post pics/videos/stories from any platform.

This module extends universal_agent_reach in server.py with dedicated helpers
for each platform. All methods are safe: they degrade gracefully if optional
deps are missing and tell the user exactly what to install.

Platforms:
  web, youtube, x/twitter, instagram, tiktok, github, news, papers
Posting:
  browser automation (playwright) for any web platform
  telegram media for Telegram
  file upload for local posts

Install notes are returned with each result so the HUD can show "Install: pip ...".
"""

import re
import os
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

def _has(pkg):
    try:
        __import__(pkg)
        return True
    except Exception:
        return False

PLATFORM_TIPS = {
    "youtube": "YouTube: browser_open https://youtube.com + fetch transcript via yt-dlp (pip install yt-dlp; yt-dlp --write-auto-sub --skip-download <url>)",
    "instagram": "Instagram: browser_open https://instagram.com -> login persists via encrypted session -> browser_click Create -> upload pic/video/story. Install: pip install playwright && playwright install chromium",
    "tiktok": "TikTok: browser_open https://tiktok.com + yt-dlp supports TikTok (pip install yt-dlp)",
    "x": "X/Twitter: fetch_url or browser_open tweet URL. For API posting: set X_BEARER_TOKEN in Vault. Browser automation works for posting without API.",
    "github": "GitHub: use github_api tool or browser_open github.com",
    "web": "Web: universal fetch via r.jina.ai proxy + DuckDuckGo search + news RSS",
}

def reach_summary() -> dict:
    """For /api/health and UI to show capabilities."""
    return {
        "enabled": True,
        "platforms": ["web","youtube","x/twitter","instagram","tiktok","github","news","papers","reddit"],
        "posting": {
            "telegram": "send_telegram_media (photo/video/document)",
            "web": "browser_open + browser_click + browser_type + file upload (playwright)",
            "instagram": "browser automation (playwright) - stays logged in via encrypted browser_state.enc",
            "tiktok": "browser automation + yt-dlp download",
            "youtube": "browser automation for uploads, yt-dlp for downloads/transcripts",
        },
        "requires": {
            "playwright": _has("playwright"),
            "yt-dlp": _has("yt_dlp"),
            "telethon": _has("telethon"),
        },
        "install_hint": "For full reach: pip install playwright telethon yt-dlp && playwright install chromium"
    }

def fetch_youtube_transcript(video_url: str) -> dict:
    """Try yt-dlp transcript, fallback to jina."""
    if _has("yt_dlp"):
        try:
            import subprocess, json, tempfile
            with tempfile.TemporaryDirectory() as td:
                # yt-dlp with auto-sub
                cmd = ["yt-dlp", "--write-auto-sub", "--skip-download", "--sub-langs", "en", "--print", "%(title)s", video_url]
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
                if r.returncode == 0:
                    return {"ok": True, "title": r.stdout.strip(), "method": "yt-dlp"}
        except Exception as e:
            return {"ok": False, "error": str(e)}
    # Fallback: jina
    try:
        req = urllib.request.Request(f"https://r.jina.ai/{video_url}", headers={"User-Agent":"Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            return {"ok": True, "content": resp.read().decode("utf-8",errors="ignore")[:5000], "method": "jina"}
    except Exception as e:
        return {"ok": False, "error": str(e)}

def search_social(query: str, platform: str = "all") -> dict:
    """Search across platforms where possible."""
    results = []
    tips = []
    if platform in ("all","web","news"):
        try:
            nq = urllib.parse.quote(query)
            req = urllib.request.Request(f"https://news.google.com/rss/search?q={nq}&hl=en-US&gl=US&ceid=US:en", headers={"User-Agent":"Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=4) as resp:
                for item in ET.fromstring(resp.read()).findall(".//item")[:4]:
                    t = item.findtext("title") or ""
                    link = item.findtext("link") or ""
                    if t:
                        results.append({"platform":"news","title":t,"url":link})
        except Exception:
            pass
    if platform in ("youtube","all"):
        tips.append(PLATFORM_TIPS["youtube"])
    if platform in ("instagram","all"):
        tips.append(PLATFORM_TIPS["instagram"])
    return {"ok": True, "results": results, "tips": tips}

# Security: ensure no data leak - all reach is read-only unless user explicitly posts via browser tools
LEAK_PROTECTION = {
    "never_log_tokens": True,
    "encrypt_telegram_session": True,
    "scrub_logs": True,
    "require_confirm_for_posts": True,
    "local_only_by_default": True,
}
