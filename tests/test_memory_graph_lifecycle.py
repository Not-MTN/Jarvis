"""Memory changes must survive reloads, including small user-customized graphs."""

import json


def test_small_and_empty_memory_graphs_do_not_reset(server, monkeypatch, tmp_path):
    path = tmp_path / "memory.json"
    monkeypatch.setattr(server, "MEMORY_FILE", str(path))
    data = {
        "nodes": [
            {"id": "jarvis", "label": "JARVIS"},
            {"id": "research", "label": "Research: a real user note"},
        ],
        "links": [{"source": "jarvis", "target": "research"}],
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    assert server.load_memory_graph() == data
    server.delete_memory_node("research")
    assert [node["id"] for node in server.load_memory_graph()["nodes"]] == ["jarvis"]
    path.write_text('{"nodes": [], "links": []}', encoding="utf-8")
    assert server.load_memory_graph() == {"nodes": [], "links": []}
    assert json.loads(path.read_text(encoding="utf-8"))["nodes"] == []


def test_memory_api_add_and_delete_survive_a_fresh_read(server, client, auth, monkeypatch, tmp_path):
    path = tmp_path / "memory.json"
    monkeypatch.setattr(server, "MEMORY_FILE", str(path))
    path.write_text('{"nodes": [{"id": "jarvis", "label": "JARVIS"}], "links": []}', encoding="utf-8")
    response = client.post("/api/memory_add", headers=auth, json={
        "label": "Research: save this", "detail": "This is my own memory", "connectTo": "jarvis",
    })
    assert response.status_code == 200 and response.json()["ok"] is True
    node = next(n for n in response.json()["memory"]["nodes"] if n["label"] == "Research: save this")
    reread = client.get("/api/memory", headers=auth).json()["memory"]
    assert node in reread["nodes"] and len(reread["links"]) == 1
    deleted = client.post("/api/memory_delete", headers=auth, json={"id": node["id"]})
    assert deleted.status_code == 200 and deleted.json()["ok"] is True
    assert [n["id"] for n in client.get("/api/memory", headers=auth).json()["memory"]["nodes"]] == ["jarvis"]
