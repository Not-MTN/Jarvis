"""Read-only web commands for the shared voice and text router."""
import json
import re
import shutil
import subprocess
import sys
import webbrowser
from urllib.parse import urlsplit


def _http_url(value):
    try:
        url = urlsplit(value)
        return url.scheme in ('http', 'https') and bool(url.hostname) and url.username is None
    except ValueError:
        return False


def agent_reach(action, target):
    """Use the installed Agent Reach CLI, not the legacy in-repo helper."""
    executable = shutil.which('agent-reach.exe' if sys.platform == 'win32' else 'agent-reach')
    if not executable or executable.lower().endswith(('.bat', '.cmd')):
        return []
    args = [executable, 'web', action, '--timeout', '8']
    if action == 'search':
        args += ['--limit', '4']
    try:
        response = subprocess.run(args + ['--', target], capture_output=True, encoding='utf-8',
                                  errors='replace', timeout=10, check=True)
        data = json.loads(response.stdout)
        items = data.get('items') if isinstance(data, dict) and data.get('ok') is True else None
        return [item for item in items[:4] if isinstance(item, dict)] if isinstance(items, list) else []
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def web_reply(text, search, browser=None):
    """Use observed source text, never model-generated search results."""
    clean = re.sub(r'^(?:(?:hey )?jarvis\b[, ]*|please\b[, ]*|(?:can|could|would) you\b[, ]*)+', '', text.strip(), flags=re.I)
    rendered = re.fullmatch(r'(?:browse|read in chromium|read in jarvis browser)\s+(https?://\S+)', clean, re.I)
    if rendered and browser is not None:
        url = rendered[1]
        if not _http_url(url):
            return 'Please give me a valid HTTP or HTTPS address without credentials.'
        result = browser(url)
        if not result.get('ok'):
            return 'Jarvis browser could not load the page: ' + str(result.get('error') or 'unknown error')[:300]
        source = str(result.get('url') or '')
        body = str(result.get('text') or '').strip()
        if not body:
            return "Jarvis browser opened the page, but found no readable text. It may require sign-in or more time to load."
        return f"Page excerpt (Jarvis browser): {result.get('title') or url}\n{source if _http_url(source) else url}\n\n{body[:1800]}"
    match = re.fullmatch(r'(open|visit|go to|read|browse|summarize)\s+(https?://\S+)', clean, re.I)
    if match:
        verb, url = match.groups()
        url = url.rstrip('.,!?')
        if not _http_url(url):
            return 'Please give me a valid HTTP or HTTPS address without credentials.'
        if verb.lower() in ('open', 'visit', 'go to'):
            try:
                if webbrowser.open(url):
                    return f'I sent this address to your browser: {url}'
            except (OSError, webbrowser.Error):
                pass
            return "I couldn't open your browser."
        for item in agent_reach('read', url):
            body = str(item.get('text') or '').strip()
            if body:
                source = str(item.get('url') or '')
                return f"Page excerpt (Agent Reach): {item.get('title') or url}\n{source if _http_url(source) else url}\n\n{body[:1800]}"
        return "I couldn't read that page with Agent Reach. Check `agent-reach doctor`, or ask me to open the address in your browser."
    match = re.fullmatch(r'(?:search(?: (?:the web|the internet|online))? for|look up|google|find online|research)\s+(.+)', clean, re.I)
    if not match:
        return None
    query = match[1].rstrip(' ?.!')[:500]
    if not query:
        return 'What should I search for?'
    items = agent_reach('search', query)
    source = 'Agent Reach'
    if not any(_http_url(str(item.get('url') or '')) for item in items):
        items = search(query, limit=4).get('results', [])
        source = 'built-in search'
    lines = []
    for item in items[:4]:
        url = str(item.get('url') or '')
        if not _http_url(url):
            continue
        title = str(item.get('title') or url)[:180]
        excerpt = ' '.join(str(item.get('text') or item.get('snippet') or '').split())[:180]
        date = str(item.get('published_at') or '')[:10]
        lines.append(f'{len(lines) + 1}. {title}' + (f' ({date})' if date else '') + f'\n{url}' + (f'\n{excerpt}' if excerpt else ''))
    if not lines:
        return "I couldn't retrieve live search results. Check your connection and `agent-reach doctor`, or ask me to open a website."
    return f'Live search results ({source}):\n\n' + '\n\n'.join(lines)
