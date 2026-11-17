"""
J.A.R.V.I.S. OS - Document Q&A (RAG)
=====================================
Upload documents (PDF, DOCX, TXT, MD) and ask Jarvis questions about them.

Pipeline:
  1. Ingest: extract text from file, chunk it, embed with local Ollama (nomic-embed-text)
  2. Store: vectors in storage/document_embeddings.json
  3. Query: embed the question, cosine-search top chunks, answer with the LLM cascade

Fully offline - no document leaves your machine.
"""

import os
import json
import hashlib
import threading
import re
import time

from core.tool_registry import tool

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STORAGE_DIR = os.path.join(ROOT_DIR, "storage")
DOCS_DIR = os.path.join(ROOT_DIR, "creations", "documents")
EMBED_FILE = os.path.join(STORAGE_DIR, "document_embeddings.json")
OLLAMA_EMBED_URL = "http://127.0.0.1:11434/api/embeddings"
OLLAMA_CHAT_URL = "http://127.0.0.1:11434/api/chat"
EMBED_MODEL = "nomic-embed-text"
CHAT_MODEL = "qwen2.5:7b"
CHUNK_SIZE = 800
CHUNK_OVERLAP = 100
TOP_K = 5

_CACHE = None


def _ensure_dirs():
    os.makedirs(STORAGE_DIR, exist_ok=True)
    os.makedirs(DOCS_DIR, exist_ok=True)


def _load_cache():
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    data = {}
    try:
        with open(EMBED_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    _CACHE = data
    return data


def _save_cache(data):
    global _CACHE
    _CACHE = data
    try:
        with open(EMBED_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def _embed(text: str) -> list | None:
    try:
        import requests
        resp = requests.post(OLLAMA_EMBED_URL, json={
            "model": EMBED_MODEL,
            "prompt": text,
        }, timeout=30)
        if resp.status_code == 200:
            return resp.json().get("embedding")
    except Exception:
        pass
    return None


def _cosine(a: list, b: list) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _chunk_text(text: str) -> list:
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks = []
    current = ""
    for s in sentences:
        if len(current) + len(s) > CHUNK_SIZE and current:
            chunks.append(current.strip())
            current = current[-CHUNK_OVERLAP:] if CHUNK_OVERLAP > 0 else ""
        current += " " + s if current else s
    if current.strip():
        chunks.append(current.strip())
    return chunks


def _extract_text(file_path: str) -> str:
    ext = os.path.splitext(file_path)[1].lower()
    try:
        if ext in (".txt", ".md", ".py", ".js", ".ts", ".json", ".csv", ".log"):
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()
        elif ext == ".pdf":
            try:
                import PyPDF2
                reader = PyPDF2.PdfReader(file_path)
                return "\n".join(page.extract_text() or "" for page in reader.pages)
            except Exception:
                return ""
        elif ext == ".docx":
            try:
                import docx
                doc = docx.Document(file_path)
                return "\n".join(p.text for p in doc.paragraphs)
            except Exception:
                return ""
        else:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()
    except Exception:
        return ""


@tool(name="document_ingest", category="document", permission="confirm",
      confirm_hint="ingest a document into Jarvis memory",
      description="Ingest a document file (PDF, DOCX, TXT, MD) into Jarvis's document memory.",
      parameters={"type": "object", "properties": {
          "file_path": {"type": "string", "description": "Path to the document file"},
          "label": {"type": "string", "description": "Human-readable label for the document"}},
          "required": ["file_path", "label"]})
def document_ingest(file_path, label=""):
    _ensure_dirs()
    if not os.path.exists(file_path):
        return {"ok": False, "error": "file_not_found", "message": "File not found: " + file_path}
    text = _extract_text(file_path)
    if not text.strip():
        return {"ok": False, "error": "empty_document", "message": "No text could be extracted."}
    chunks = _chunk_text(text)
    if not chunks:
        return {"ok": False, "error": "no_chunks", "message": "Document produced no chunks."}
    cache = _load_cache()
    doc_id = hashlib.sha1((file_path + label).encode()).hexdigest()[:16]
    embedded_chunks = []
    for i, chunk in enumerate(chunks):
        emb = _embed(chunk)
        if emb:
            embedded_chunks.append({
                "id": doc_id + "-" + str(i),
                "doc_id": doc_id,
                "chunk_index": i,
                "text": chunk,
                "embedding": emb,
                "label": label or os.path.basename(file_path),
                "source": file_path,
            })
    if not embedded_chunks:
        return {"ok": False, "error": "embed_failed", "message": "Could not embed document chunks."}
    cache[doc_id] = {
        "doc_id": doc_id,
        "label": label or os.path.basename(file_path),
        "source": file_path,
        "chunks": len(embedded_chunks),
        "ingested_at": time.time(),
    }
    embeddings_key = "_embeddings"
    if embeddings_key not in cache:
        cache[embeddings_key] = {}
    cache[embeddings_key][doc_id] = embedded_chunks
    _save_cache(cache)
    return {"ok": True, "doc_id": doc_id, "label": label or os.path.basename(file_path),
            "chunks": len(embedded_chunks), "message": "Document ingested, sir."}


@tool(name="document_query", category="document", permission="safe",
      description="Ask a question about ingested documents.",
      parameters={"type": "object", "properties": {
          "question": {"type": "string", "description": "Question to ask about the documents"},
          "top_k": {"type": "integer", "description": "Number of chunks to retrieve (default 5)"}},
          "required": ["question"]})
def document_query(question, top_k=5):
    cache = _load_cache()
    embeddings_key = "_embeddings"
    all_chunks = []
    for doc_id, chunks in cache.get(embeddings_key, {}).items():
        all_chunks.extend(chunks)
    if not all_chunks:
        return {"ok": False, "error": "no_documents",
                "message": "No documents ingested yet. Use document_ingest first."}
    q_emb = _embed(question)
    if not q_emb:
        return {"ok": False, "error": "embed_failed", "message": "Could not embed question."}
    scored = []
    for c in all_chunks:
        sim = _cosine(q_emb, c["embedding"])
        scored.append((sim, c))
    scored.sort(key=lambda x: x[0], reverse=True)
    top = scored[: int(top_k or TOP_K)]
    context = "\n\n---\n\n".join(c["text"] for _, c in top)
    sources = list({c["label"] for _, c in top})
    answer = _llm_answer(question, context, sources)
    return {"ok": True, "question": question, "answer": answer,
            "sources": sources, "chunks_used": len(top)}


def _llm_answer(question: str, context: str, sources: list) -> str:
    import requests
    system = ("You are J.A.R.V.I.S. Answer the user's question using ONLY the provided "
              "document context. If the answer isn't in the context, say so. Cite sources.")
    prompt = "Context:\n" + context + "\n\nQuestion: " + question + "\n\nAnswer:"
    try:
        resp = requests.post(OLLAMA_CHAT_URL, json={
            "model": CHAT_MODEL,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "options": {"temperature": 0.3},
        }, timeout=60)
        if resp.status_code == 200:
            text = ((resp.json() or {}).get("message") or {}).get("content", "")
            if text:
                src = ", ".join(sources)
                return text + "\n\nSources: " + src
    except Exception:
        pass
    return "I couldn't generate an answer from the documents, sir."


@tool(name="document_list", category="document", permission="safe",
      description="List all ingested documents.",
      parameters={"type": "object", "properties": {}})
def document_list():
    cache = _load_cache()
    embeddings_key = "_embeddings"
    docs = []
    for doc_id, meta in cache.items():
        if doc_id == embeddings_key:
            continue
        if isinstance(meta, dict) and "label" in meta:
            docs.append({
                "doc_id": doc_id,
                "label": meta.get("label", ""),
                "source": meta.get("source", ""),
                "chunks": meta.get("chunks", 0),
            })
    return {"ok": True, "documents": docs, "count": len(docs)}
