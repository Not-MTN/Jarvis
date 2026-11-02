"""Tier 3: Telegram depth - graceful degradation, media mapping, live mirroring."""

import asyncio
import types

import pytest


@pytest.fixture()
def offline(server, monkeypatch):
    """Simulate an offline / unlinked Telegram without touching the network."""
    def boom(coro, timeout=25):
        try:
            coro.close()
        except Exception:
            pass
        raise RuntimeError("offline (test)")
    monkeypatch.setattr(server, "run_tg_coro", boom)
    return server


def test_search_requires_two_characters(client, auth, offline):
    r = client.post("/api/telegram_search", json={"query": "a"}, headers=auth).json()
    assert r["ok"] is False


def test_endpoints_degrade_when_offline(client, auth, offline):
    assert client.post("/api/telegram_search", json={"query": "hello"}, headers=auth).json()["ok"] is False
    assert client.post("/api/telegram_mark_read", json={"threadId": "1"}, headers=auth).json()["ok"] is False
    assert client.post("/api/telegram_delete", json={"threadId": "1", "messageIds": [1]},
                       headers=auth).json()["ok"] is False
    assert client.post("/api/telegram_forward",
                       json={"threadId": "1", "fromThreadId": "2", "messageIds": [1]},
                       headers=auth).json()["ok"] is False
    assert client.post("/api/telegram", json={"recipient": "1", "message": "hi", "replyTo": 4},
                       headers=auth).status_code == 200


def test_media_endpoint_404_and_traversal_safe(client, auth, offline):
    assert client.get("/api/tg_media?threadId=1&messageId=9", headers=auth).status_code == 404
    assert client.get("/api/tg_media?threadId=&messageId=0", headers=auth).status_code == 400
    assert client.get("/api/tg_media/..%2F..%2Fcore%2Fserver.py", headers=auth).status_code == 404


def test_media_kind_mapping(server):
    photo = types.SimpleNamespace(media=object(), photo=object(), video=None, voice=None,
                                  video_note=None, gif=None, sticker=None, audio=None, document=None)
    nothing = types.SimpleNamespace(media=None, photo=None, video=None, voice=None,
                                    video_note=None, gif=None, sticker=None, audio=None, document=None)
    assert server.tg_media_kind(photo) == "photo"
    assert server.tg_media_kind(nothing) == ""


def test_incoming_message_updates_cache(server):
    server.TELEGRAM_THREADS[:] = [{
        "id": "555", "chat_id": "555", "name": "Unit Test DM", "type": "Personal DM",
        "unread": 0, "messages": [],
    }]
    message = types.SimpleNamespace(id=91, message="live hello", media=None, date=None,
                                    out=False, reply_to_msg_id=None)

    async def get_sender():
        return types.SimpleNamespace(first_name="Neda", title=None, username=None)

    message.get_sender = get_sender
    event = types.SimpleNamespace(chat_id=555, message=message)

    asyncio.run(server._async_handle_incoming(event))

    thread = server.TELEGRAM_THREADS[0]
    assert thread["unread"] == 1
    assert thread["messages"][-1]["text"] == "live hello"
    assert thread["messages"][-1]["direction"] == "in"
    assert server.STATE["tgUnread"] >= 1
    assert server.TELEGRAM_MESSAGES[-1]["threadId"] == "555"


def test_select_accepts_pagination(client, auth, offline):
    r = client.post("/api/telegram_select", json={"threadId": "1", "limit": 40, "beforeId": 500},
                    headers=auth)
    assert r.status_code == 200
    assert "messages" in r.json()
