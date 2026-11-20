"""Deterministic replies for desktop actions that need live evidence."""
import json
import os
import re
import subprocess
import sys
import time
import webbrowser
from urllib.parse import urlencode


def app_inventory():
    if sys.platform != 'win32':
        return None
    try:
        result = subprocess.run(
            ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
             'Get-StartApps | Select-Object -ExpandProperty Name | ConvertTo-Json -Compress'],
            capture_output=True, encoding='utf-8', errors='replace', timeout=8, check=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        names = json.loads(result.stdout) if result.stdout.strip() else []
        return sorted(set(names if isinstance(names, list) else [names]), key=str.casefold)
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return None


def verified_reply(text, *, get_volume, spotify_status, queue_media, telegram_unread):
    """Return None for requests outside this intentionally limited action set."""
    low = re.sub(r'^(?:(?:(?:hey )?jarvis|please|(?:can|could|would) you)\b[, ]*)+', '', text.lower().strip())
    low = low.rstrip('?.! ')
    asks_volume = re.search(r'\bvolume\b', low) and re.search(
        r"^(?:what(?:'s| is| did)|how (?:loud|high)|(?:tell|show) me|check|get)\b", low
    )
    if asks_volume or re.match(r'^(?:so )?what percentage did you turn', low):
        current = get_volume()
        return f'System volume is {current} percent.' if current is not None else "I couldn't read the system volume."
    if re.fullmatch(r'(?:resume|pause)(?: (?:the|my))?(?: (?:song|music|playback|spotify))?', low):
        action = low.split()[0]
        target = action == 'resume'
        before = spotify_status()
        if not (before.get('daemonFresh') and before.get('connected') and before.get('active')):
            return "I can't control playback right now: there's no active Spotify session."
        if before.get('playing') is target:
            return 'Spotify is already playing.' if target else 'Spotify is already paused.'
        if not queue_media(action):
            return "I couldn't send the command to Spotify."
        for _ in range(8):
            time.sleep(0.25)
            after = spotify_status()
            if (after.get('daemonFresh') and after.get('connected') and after.get('active')
                    and after.get('updatedAtMs', 0) > before.get('updatedAtMs', 0)
                    and after.get('playing') is target):
                return 'Spotify reports playback resumed.' if target else 'Spotify reports playback paused.'
        return f'I sent the {action} command to Spotify, but could not confirm it took effect.'
    if re.fullmatch(r'(?:open|launch|run|start) (?:spotify|spot by)', low):
        if sys.platform == 'win32':
            try:
                os.startfile('spotify:')
                return 'I sent Windows a request to open Spotify. I cannot confirm the window opened.'
            except OSError:
                pass
        return "I couldn't open the Spotify desktop app. Check that it's installed."
    if re.fullmatch(r'(?:open|launch|go to) (?:youtube|you tube)', low):
        try:
            if webbrowser.open('https://www.youtube.com/'):
                return 'I sent YouTube to your default browser.'
        except (OSError, webbrowser.Error):
            pass
        return "I couldn't open YouTube in your browser."
    if re.fullmatch(r'(?:do i have spotify(?: installed)?|is spotify installed|(?:which|what) apps (?:do i have(?: (?:on|in) my pc)?|are installed(?: on my pc)?)|list (?:my |installed )?apps)', low):
        apps = app_inventory()
        if apps is None:
            return "I couldn't check the Windows Start menu app list."
        if 'spotify' in low:
            return ('I found Spotify in the Windows Start menu.' if any('spotify' in name.casefold() for name in apps)
                    else "I didn't find Spotify in the Windows Start menu. That doesn't rule out a portable install.")
        return ('Windows Start menu apps (first 20): ' + ', '.join(apps[:20]) + '.'
                if apps else 'Windows returned an empty Start menu app list.')
    if re.search(r'\binstagram\b', low) and re.search(r'\b(?:read|unread|messages|dms|inbox)\b', low):
        return "I don't have an authorized Instagram message integration, so I can't read those messages."
    if re.search(r'\btelegram\b', low) and re.search(r'\bunread\b', low) and re.search(r'\b(?:read|show|list)\b', low):
        return telegram_unread()
    if re.search(r'\b(?:latest|newest|most recent)\b', low) and re.search(r'\b(?:video|upload)\b', low) and re.match(r'^(?:search|find|look up|show|what)', low):
        url = 'https://www.youtube.com/results?' + urlencode({'search_query': text})
        try:
            if webbrowser.open(url):
                return "I sent the YouTube search to your browser, but I haven't verified the latest upload."
        except (OSError, webbrowser.Error):
            pass
        return "I couldn't open the YouTube search or verify the latest upload."
    if low in ('do it', 'go ahead', 'yes do it'):
        return 'Which action should I take? Please tell me the command again.'
    return None
