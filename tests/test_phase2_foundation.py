"""Security foundation: privacy, approvals, and auxiliary-service boundaries."""
import importlib
import sys
from types import ModuleType

import numpy as np
import pytest


def test_model_prompt_excludes_unrelated_chats_and_memories_by_default(server, monkeypatch):
    seen = []
    monkeypatch.setattr(server, 'load_ai_config', lambda: {})
    monkeypatch.setattr(server, 'TELEGRAM_THREADS', [{'name': 'Private', 'messages': [{'text': 'secret message'}]}])
    monkeypatch.setattr(server, 'get_memory_context_string', lambda q: 'private memory')
    monkeypatch.setattr(server, 'universal_agent_reach', lambda q: pytest.fail('Unexpected web lookup'))
    monkeypatch.setattr(server, '_ai_provider_ready', lambda p: True)
    monkeypatch.setattr(server, 'is_ollama_port_open', lambda: False)
    def provider(prov, cfg, full_msgs, system_prompt, messages, **kwargs):
        seen.extend(full_msgs)
        return True, 'answer', 'model'
    monkeypatch.setattr(server, 'call_single_provider', provider)
    server.query_smart_hybrid_llm('latest news', 'assistant', [{'role': 'user', 'content': 'latest news'}])
    contents = str(seen)
    assert 'secret message' not in contents and 'private memory' not in contents


def test_memory_and_web_require_explicit_boolean_opt_in(server, monkeypatch):
    seen = []
    monkeypatch.setattr(server, 'load_ai_config', lambda: {'ai_include_memory_context': True, 'ai_auto_web': True})
    monkeypatch.setattr(server, 'get_memory_context_string', lambda q: 'memory from user')
    monkeypatch.setattr(server, 'universal_agent_reach', lambda q: 'retrieved web')
    monkeypatch.setattr(server, '_ai_provider_ready', lambda p: True)
    monkeypatch.setattr(server, 'is_ollama_port_open', lambda: False)
    def provider(prov, cfg, full_msgs, *args, **kwargs):
        seen.extend(full_msgs)
        return True, 'answer', 'model'
    monkeypatch.setattr(server, 'call_single_provider', provider)
    server.query_smart_hybrid_llm('latest news', 'assistant', [{'role': 'user', 'content': 'latest news'}])
    assert 'memory from user' in str(seen) and 'retrieved web' in str(seen)


def test_privacy_options_require_boolean(client, auth):
    for key in ('ai_include_memory_context', 'ai_auto_web'):
        assert client.post('/api/options', headers=auth, json={key: 'false'}).status_code == 400


def test_policy_failure_blocks_even_safe_tool(monkeypatch):
    from core import tool_registry, tool_policy
    monkeypatch.setattr(tool_policy, 'check_policy', lambda *a, **k: (_ for _ in ()).throw(RuntimeError('broken')))
    result = tool_registry.execute('system_info')
    assert not result['ok'] and result['policyBlocked']


def test_allow_policy_does_not_bypass_dangerous_confirmation(monkeypatch, tmp_path):
    from core import tool_registry, tool_policy
    monkeypatch.setattr(tool_policy, 'check_policy', lambda *a, **k: {'action': 'allow'})
    target = tmp_path / 'note.txt'
    result = tool_registry.execute('write_text_file', {'path': str(target), 'content': 'test'})
    assert result.get('needsConfirm') and not target.exists()


def test_policy_ask_for_safe_tool_is_enforced_by_agent(monkeypatch):
    from core import agent_loop, tool_policy
    monkeypatch.setattr(tool_policy, 'check_policy', lambda *a, **k: {'action': 'ask'})
    result = agent_loop.run_agent('system status', mode='rules', use_memory=False)
    assert result.get('needsConfirmation') and result['needsConfirmation'][0]['tool'] == 'system_info'


def test_telegram_ai_reply_is_draft_only(server, monkeypatch):
    monkeypatch.setattr(server, '_find_thread', lambda tid: {'name': 'Test', 'messages': [
        {'from': 'A', 'text': 'Hi'}, {'from': 'B', 'text': 'Hello?'}]})
    monkeypatch.setattr(server, 'query_smart_hybrid_llm', lambda *a, **k: ('Draft reply', 'test'))
    monkeypatch.setattr(server, 'run_tg_coro', lambda *a, **k: pytest.fail('Must not send'))
    result = server.jarvis_auto_reply_telegram('123')
    assert result['ok'] and result['draft'] == 'Draft reply' and result['sent'] is False


def test_unavailable_model_not_used_as_draft(server, monkeypatch):
    monkeypatch.setattr(server, '_find_thread', lambda tid: {'name': 'Test', 'messages': [
        {'from': 'A', 'text': 'Hi'}, {'from': 'B', 'text': 'Hello?'}]})
    monkeypatch.setattr(server, 'query_smart_hybrid_llm', lambda *a, **k: ('Add API keys', 'HYBRID READY'))
    result = server.jarvis_auto_reply_telegram('123')
    assert result['ok'] and 'Add API keys' not in result['draft'] and not result['sent']


def test_remote_telegram_bridge_cannot_be_enabled(client, auth):
    response = client.post('/api/telegram/agent_config', headers=auth, json={'enabled': True})
    assert response.status_code == 409 and not response.json()['enabled']
    assert client.get('/api/telegram/agent_config', headers=auth).json()['enabled'] is False


def test_windows_secret_save_fails_if_dpapi_fails(server, monkeypatch, tmp_path):
    target = tmp_path / 'ai_config.json'
    monkeypatch.setattr(server, 'AI_CONFIG_FILE', str(target))
    monkeypatch.setattr(server, 'HAS_WIN32', True)
    monkeypatch.setattr(server, 'dpapi_protect', lambda value: value)
    with pytest.raises(RuntimeError, match='DPAPI'):
        server.save_ai_config({'openai_api_key': 'secret'})
    assert not target.exists()


def test_auxiliary_service_origin_guards():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from core.auxiliary_security import protect_auxiliary_app
    app = FastAPI()
    protect_auxiliary_app(app, 17779)
    @app.post('/action')
    def action():
        return {'ok': True}
    client = TestClient(app, base_url='http://127.0.0.1:17779')
    assert client.post('/action').status_code == 403
    assert client.post('/action', headers={'Origin': 'https://evil.example'}).status_code == 403
    assert client.post('/action', headers={'Origin': 'http://127.0.0.1:17779'}).status_code == 200
    assert client.post('/action', headers={'Origin': 'http://127.0.0.1:17779', 'Host': 'attacker.example'}).status_code == 403


@pytest.fixture
def biometric(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, 'cv2', ModuleType('cv2'))
    monkeypatch.setitem(sys.modules, 'sounddevice', ModuleType('sounddevice'))
    module = importlib.import_module('services.biometrics.biometric_studio')
    monkeypatch.setattr(module, 'VOICE_EMB_FILE', str(tmp_path / 'voice.npz'))
    return module


def test_biometrics_reject_missing_invalid_and_exception(biometric, monkeypatch):
    assert not biometric.verify_voiceprint(np.zeros(100))[0]
    np.savez(biometric.VOICE_EMB_FILE, emb=np.ones(4), pitch=120)
    monkeypatch.setattr(biometric, 'extract_voice_features', lambda *a: (None, 0))
    assert not biometric.verify_voiceprint(np.zeros(100))[0]
    monkeypatch.setattr(biometric, 'extract_voice_features', lambda *a: (np.ones(3), 120))
    assert not biometric.verify_voiceprint(np.zeros(100))[0]
    monkeypatch.setattr(biometric, 'extract_voice_features', lambda *a: (_ for _ in ()).throw(RuntimeError('bad')))
    assert not biometric.verify_voiceprint(np.zeros(100))[0]


def test_biometrics_match_only_with_valid_sample(biometric, monkeypatch):
    v = np.array([1.0, 0.0], dtype=np.float32)
    np.savez(biometric.VOICE_EMB_FILE, emb=v, pitch=210)
    monkeypatch.setattr(biometric, 'extract_voice_features', lambda *a: (v, 210))
    assert biometric.verify_voiceprint(np.ones(100))[0]


def test_ai_config_never_returns_secrets(client, auth, server, monkeypatch, tmp_path):
    monkeypatch.setattr(server, 'AI_CONFIG_FILE', str(tmp_path / 'ai_config.json'))
    response = client.post('/api/ai_config', headers=auth, json={'openai_api_key': 'private_test_key'}).json()
    assert response['ok'] and response['secretConfigured']['openai_api_key'] is True
    assert 'private_test_key' not in str(response) and 'openai_api_key' not in response['config']
    response = client.get('/api/ai_config', headers=auth).json()
    assert 'private_test_key' not in str(response)
    assert server.load_ai_config()['openai_api_key'] == 'private_test_key'
    response = client.post('/api/ai_config', headers=auth, json={'openai_api_key': ''}).json()
    assert not response['secretConfigured']['openai_api_key']


def test_browser_action_respects_safe_tool_ask(client, auth, monkeypatch):
    from core import tool_policy
    monkeypatch.setattr(tool_policy, 'check_policy', lambda *a, **k: {'action': 'ask'})
    result = client.post('/api/browser/action', headers=auth, json={'action': 'open', 'args': {'url': 'https://example.com'}}).json()
    assert result.get('needsConfirm') and not result['ok']


def test_agent_approval_is_exact_and_single_use(client, auth, server, monkeypatch):
    from core import agent_loop, tool_registry
    calls = []
    monkeypatch.setattr(agent_loop, 'run_agent', lambda *a, **k: {'ok': False, 'needsConfirmation': [
        {'tool': 'write_text_file', 'args': {'path': 'one.txt', 'content': 'original'}}], 'steps': []})
    monkeypatch.setattr(tool_registry, 'execute', lambda name, args, **kwargs: calls.append((name, args, kwargs['confirmed'])) or {'ok': True, 'result': {'ok': True}})
    result = client.post('/api/agent/run', headers=auth, json={'goal': 'write note'}).json()
    assert result['approvalId']
    approved = client.post('/api/agent/approve_step', headers=auth, json={'approvalId': result['approvalId'], 'confirm': 'APPROVE', 'args': {'path': 'other.txt'}})
    assert approved.json()['ok'] and calls == [('write_text_file', {'path': 'one.txt', 'content': 'original'}, True)]
    assert client.post('/api/agent/approve_step', headers=auth, json={'approvalId': result['approvalId'], 'confirm': 'APPROVE'}).status_code == 400


def test_agent_bulk_or_name_based_approval_is_rejected(client, auth):
    for data in ({'approveAll': True}, {'confirmed': ['shell']}):
        response = client.post('/api/agent/run', headers=auth, json={'goal': 'test', **data})
        assert response.status_code == 400 and response.json()['error'] == 'bulk_approval_disabled'


def test_failed_config_write_is_reported(client, auth, server, monkeypatch):
    monkeypatch.setattr(server, 'write_json', lambda *a: False)
    response = client.post('/api/ai_config', headers=auth, json={'ollama_model': 'test'})
    assert response.status_code == 500 and not response.json()['ok']


def test_incoming_telegram_commands_never_execute(server, monkeypatch):
    import asyncio
    from types import SimpleNamespace
    called = []
    monkeypatch.setattr(server, 'TG_CLIENT', SimpleNamespace())
    monkeypatch.setattr(server, 'TELEGRAM_THREADS', [])
    monkeypatch.setattr(server, 'TELEGRAM_MESSAGES', [])
    monkeypatch.setattr(server, 'save_tg_threads', lambda *a: None)
    monkeypatch.setattr(server, 'route_jarvis_command', lambda *a, **k: called.append('executed'))
    monkeypatch.setattr(server, 'load_ai_config', lambda: {'telegram_agent_enabled': True})
    message = SimpleNamespace(id=1, message='jarvis open browser', media=None, date=None,
                              out=False, reply_to_msg_id=None, silent=False)
    event = SimpleNamespace(chat_id=12345, message=message)
    asyncio.run(server._async_handle_incoming(event))
    assert not called
