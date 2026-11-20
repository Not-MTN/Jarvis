import json
from types import SimpleNamespace

from core import web_navigation as web


def test_agent_reach_uses_argv_and_reads_structured_results(monkeypatch):
    monkeypatch.setattr(web.shutil, 'which', lambda _: '/bin/agent-reach')
    query = '--backend=other & example'
    def run(args, **options):
        assert args == ['/bin/agent-reach', 'web', 'search', '--timeout', '8', '--limit', '4', '--', query]
        assert not options.get('shell')
        return SimpleNamespace(stdout=json.dumps({'ok': True, 'items': [{'title': 'Example'}]}))
    monkeypatch.setattr(web.subprocess, 'run', run)
    assert web.agent_reach('search', query) == [{'title': 'Example'}]


def test_search_fallback_has_sources_not_invented_results(monkeypatch):
    monkeypatch.setattr(web, 'agent_reach', lambda *_: [])
    assert "couldn't retrieve" in web.web_reply('Look up test', lambda *_args, **_: {})
    result = web.web_reply('Jarvis, could you search the web for C++?', lambda q, limit: {
        'results': [{'title': q, 'url': 'https://example.com/'}]})
    assert 'built-in search' in result and '1. C++' in result and 'https://example.com/' in result


def test_read_returns_source_excerpt_and_not_a_success_on_failure(monkeypatch):
    monkeypatch.setattr(web, 'agent_reach', lambda *_: [{'title': 'Page', 'text': 'Source text'}])
    assert 'https://example.com\n\nSource text' in web.web_reply('Read https://example.com', None)
    assert 'without credentials' in web.web_reply('Read https://a:b@example.com', None)
    monkeypatch.setattr(web, 'agent_reach', lambda *_: [])
    assert "couldn't read" in web.web_reply('Read https://example.com', None)


def test_chat_search_uses_agent_reach_before_chat_model(client, auth, monkeypatch):
    monkeypatch.setattr(web, 'agent_reach', lambda *_: [{'url': 'https://example.com/', 'title': 'Source'}])
    response = client.post('/api/chat_sync', headers=auth, json={
        'command': 'Search the web for test', 'speak': False, 'sessionId': 'web-navigation-test',
    })
    assert 'Live search results (Agent Reach)' in response.json()['reply']


def test_browse_reads_rendered_page_or_reports_browser_failure():
    result = web.web_reply('Browse https://example.com', None, lambda url: {
        'ok': True, 'url': url, 'title': 'Example', 'text': 'Rendered content'})
    assert 'Jarvis browser' in result and 'Rendered content' in result
    blocked = web.web_reply('Browse https://example.com', None, lambda _: {
        'ok': False, 'error': 'navigation blocked by allowlist'})
    assert 'could not load' in blocked and 'allowlist' in blocked
