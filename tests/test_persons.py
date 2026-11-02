"""Persons & friends learning + Telegram notif filtering."""

def test_add_and_list_persons(tmp_path, monkeypatch):
    from core import persons
    monkeypatch.setattr(persons, "PERSONS_FILE", str(tmp_path / "persons.json"))
    persons.reset_cache()
    r = persons.add_person("Alice", "alice123", "friend", "high", True, "111")
    assert r["ok"] is True
    lst = persons.list_persons()
    assert any(p["name"] == "Alice" for p in lst)
    stats = persons.get_stats()
    assert stats["total"] >= 1

def test_should_notify_only_when_enabled(tmp_path, monkeypatch):
    from core import persons
    monkeypatch.setattr(persons, "PERSONS_FILE", str(tmp_path / "p2.json"))
    persons.reset_cache()
    persons.add_person("Bob", "", "friend", "high", False, "222")
    persons.add_person("Carol", "", "friend", "high", True, "333")
    assert persons.should_notify("222", "Bob", "Bob") is False
    assert persons.should_notify("333", "Carol", "Carol") is True
    # Unknown person with empty store should default to True
    # But when store has persons, unknown should be False if filtered? Our logic returns True for unknown unless restrictive config
    # Test that important check works
    assert persons.is_important("Carol", "333") is True

def test_persons_endpoints(client, auth):
    r = client.get("/api/persons", headers=auth).json()
    assert r["ok"] is True
    assert "persons" in r
    # Add via API
    r2 = client.post("/api/persons", json={"action": "add", "name": "TestFriend", "kind": "friend", "notify": True}, headers=auth).json()
    assert r2["ok"] is True
    # Update
    r3 = client.post("/api/persons", json={"action": "notify", "chat_id": "TestFriend", "enabled": False}, headers=auth).json()
    assert r3["ok"] is True

def test_telegram_notify_prefs_endpoint(client, auth):
    r = client.post("/api/telegram/notify_prefs", json={"chat_id": "123", "enabled": False}, headers=auth).json()
    assert r["ok"] is True
    assert r["enabled"] is False
