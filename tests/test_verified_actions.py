from core import verified_actions as actions


def reply(text, **overrides):
    deps = dict(get_volume=lambda: None, spotify_status=lambda: {}, queue_media=lambda _: False,
                telegram_unread=lambda: 'Last sync: 3 unread messages.')
    return actions.verified_reply(text, **(deps | overrides))


def test_volume_and_ambiguous_action():
    assert reply("What's my volume?", get_volume=lambda: 37) == 'System volume is 37 percent.'
    assert 'couldn\'t read' in reply('What percentage did you turn it up to?')
    assert reply('Do it.').startswith('Which action')


def test_messages_do_not_cross_services():
    assert 'authorized Instagram' in reply('Read my unread Instagram messages')
    assert reply('Read my unread Telegram messages') == 'Last sync: 3 unread messages.'


def test_playback_needs_fresh_confirmation(monkeypatch):
    monkeypatch.setattr(actions.time, 'sleep', lambda _: None)
    before = dict(daemonFresh=True, connected=True, active=True, playing=False, updatedAtMs=1)
    assert 'no active Spotify' in reply('Resume Song.')
    assert 'could not confirm' in reply('Resume Song.', spotify_status=lambda: before, queue_media=lambda _: True)
    statuses = iter([before, before | dict(playing=True, updatedAtMs=2)])
    assert reply('Resume Song.', spotify_status=lambda: next(statuses), queue_media=lambda a: a == 'resume') == 'Spotify reports playback resumed.'


def test_latest_video_search_does_not_invent_result(monkeypatch):
    urls = []
    monkeypatch.setattr(actions.webbrowser, 'open', lambda url: urls.append(url) or True)
    assert "haven't verified" in reply("Search for Mr. Beast's latest video.")
    assert urls[0].startswith('https://www.youtube.com/results?')


def test_app_inventory_reports_evidence(monkeypatch):
    monkeypatch.setattr(actions, 'app_inventory', lambda: ['Spotify', 'Calculator'])
    assert 'found Spotify' in reply('Do I have Spotify?')
    assert 'Calculator' in reply('Which apps do I have in my PC?')
    monkeypatch.setattr(actions, 'app_inventory', lambda: None)
    assert "couldn't check" in reply('Do I have Spotify?')


def test_chat_routes_verified_request_before_model(client, auth, server, monkeypatch):
    monkeypatch.setattr(server, '_sys_volume_get', lambda: 42)

    def unexpected_model(*args, **kwargs):
        raise AssertionError('Known device queries must not reach the model')

    monkeypatch.setattr(server, '_fast_llm_reply', unexpected_model)
    data = client.post('/api/chat_sync', headers=auth, json={
        'command': "What's my volume?", 'speak': False, 'sessionId': 'verified-actions-test',
    }).json()
    assert data['reply'] == 'System volume is 42 percent.'


def test_media_uses_only_one_transport_and_does_not_toggle_on_resume(server, monkeypatch):
    calls = []
    monkeypatch.setattr(server, 'send_vk', lambda key: calls.append(('key', key)) or True)
    monkeypatch.setattr(server, 'write_json', lambda path, data: calls.append(('daemon', data['type'])) or True)
    status = dict(daemonFresh=True, connected=True, active=True)
    monkeypatch.setattr(server, 'read_spotify_status', lambda **_: status)
    assert server.trigger_media('toggle') is True
    assert calls == [('daemon', 'toggle')]
    status['active'] = False
    assert server.trigger_media('resume') is False
    assert server.trigger_media('toggle') is True
    assert calls == [('daemon', 'toggle'), ('key', server.VK_MEDIA_PLAY_PAUSE)]
