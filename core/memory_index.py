"""
J.A.R.V.I.S. OS - semantic memory index
=======================================
Embeds neural-memory nodes with a *local* Ollama embedding model
(`nomic-embed-text` by default) and caches the vectors in
`storage\\memory_embeddings.json`.

Design rules:
  * fully offline - never calls a cloud provider;
  * degrades silently - if Ollama or the model is missing, callers get the same
    keyword ranking Jarvis has always used;
  * cache is keyed by node id + text hash, so editing one node only re-embeds
    that node.
"""

import os
import re
import json
import math
import hashlib
import threading

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STORAGE_DIR = os.path.join(ROOT_DIR, "storage")
CACHE_FILE = os.path.join(STORAGE_DIR, "memory_embeddings.json")
OLLAMA_EMBED_URL = "http://127.0.0.1:11434/api/embeddings"
DEFAULT_MODEL = "nomic-embed-text"

_LOCK = threading.Lock()
_CACHE = None


def _requests():
    try:
        import requests
        return requests
    except Exception:
        return None


def _node_text(node: dict) -> str:
    return " ".join([str(node.get("label", "")), str(node.get("detail", "")),
                     str(node.get("group", ""))]).strip()


def _hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def _load_cache() -> dict:
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    data = None
    try:
        with open(CACHE_FILE, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except Exception:
        data = None
    if not isinstance(data, dict):
        data = {"model": DEFAULT_MODEL, "vectors": {}}
    data.setdefault("vectors", {})
    _CACHE = data
    return _CACHE


def _save_cache(cache: dict) -> None:
    try:
        os.makedirs(STORAGE_DIR, exist_ok=True)
        tmp = CACHE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(cache, handle)
        os.replace(tmp, CACHE_FILE)
    except Exception:
        pass


def embed(text: str, model: str = DEFAULT_MODEL, timeout: float = 4.0):
    """Return a vector for `text`, or None when local embeddings are unavailable."""
    requests = _requests()
    if requests is None or not str(text or "").strip():
        return None
    try:
        res = requests.post(OLLAMA_EMBED_URL,
                            json={"model": model, "prompt": text[:2000]},
                            timeout=timeout)
        if res.status_code != 200:
            return None
        payload = res.json()
        vector = payload.get("embedding") or payload.get("embeddings")
        if isinstance(vector, list) and vector and isinstance(vector[0], (int, float)):
            return [float(x) for x in vector]
    except Exception:
        return None
    return None


def cosine(a, b) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if not na or not nb:
        return 0.0
    return dot / (na * nb)


def keyword_scores(query: str, nodes: list) -> dict:
    words = {w for w in re.findall(r"[a-z0-9]{3,}", (query or "").lower())}
    scores = {}
    for node in nodes:
        hay = _node_text(node).lower()
        hits = sum(1 for w in words if w in hay)
        if hits:
            scores[node.get("id")] = hits * 10.0 + float(node.get("importance", 0) or 0)
    return scores


def search(query: str, nodes: list, top_k: int = 8, model: str = DEFAULT_MODEL):
    """Rank memory nodes for a query. Returns (nodes, mode) with mode in
    {'semantic', 'keyword', 'recent'}."""
    nodes = [n for n in (nodes or []) if isinstance(n, dict)]
    if not nodes:
        return [], "recent"
    query = str(query or "").strip()
    if not query:
        ranked = sorted(nodes, key=lambda n: -float(n.get("importance", 0) or 0))
        return ranked[:top_k], "recent"

    keyword = keyword_scores(query, nodes)
    query_vec = embed(query, model)
    if not query_vec:
        ranked = sorted(nodes, key=lambda n: (-keyword.get(n.get("id"), 0.0),
                                              -float(n.get("importance", 0) or 0)))
        return ranked[:top_k], "keyword"

    cache = _load_cache()
    vectors = cache.setdefault("vectors", {})
    changed = False
    scored = []
    for node in nodes:
        text = _node_text(node)
        key = str(node.get("id") or _hash(text))
        stamp = _hash(text)
        entry = vectors.get(key)
        if not isinstance(entry, dict) or entry.get("hash") != stamp or entry.get("model") != model:
            vec = embed(text, model)
            if not vec:
                continue
            entry = {"hash": stamp, "model": model, "vector": vec}
            vectors[key] = entry
            changed = True
        similarity = cosine(query_vec, entry.get("vector"))
        blended = similarity * 100.0 + keyword.get(node.get("id"), 0.0) * 0.5
        scored.append((blended, node))
    if changed:
        cache["model"] = model
        _save_cache(cache)

    if not scored:
        ranked = sorted(nodes, key=lambda n: (-keyword.get(n.get("id"), 0.0),
                                              -float(n.get("importance", 0) or 0)))
        return ranked[:top_k], "keyword"

    scored.sort(key=lambda pair: -pair[0])
    return [node for _, node in scored[:top_k]], "semantic"


def status() -> dict:
    cache = _load_cache()
    return {"cacheFile": CACHE_FILE, "model": cache.get("model", DEFAULT_MODEL),
            "cachedVectors": len(cache.get("vectors") or {}),
            "ollamaReachable": embed("ping", timeout=2.0) is not None}
