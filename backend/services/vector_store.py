"""Persistent vector store using ChromaDB locally and lightweight SQLite cosine index in serverless runtimes."""

import json
import math
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional, Tuple

try:
    import chromadb
    HAS_CHROMADB = True
except ImportError:
    chromadb = None  # type: ignore[assignment]
    HAS_CHROMADB = False

from backend.config import get_settings
from backend.services.chunking import DocumentChunk
from backend.services.embeddings import EmbeddingError, embed_query, embed_texts


_client_cache: Dict[str, Any] = {}


def _get_chroma_client(persist_path: Optional[str] = None):
    path = str(Path(persist_path or get_settings().chroma_db_path).resolve())
    Path(path).mkdir(parents=True, exist_ok=True)
    if path not in _client_cache:
        _client_cache[path] = chromadb.PersistentClient(path=path)
    return _client_cache[path]


def _get_sqlite_vector_db(persist_path: Optional[str] = None) -> Path:
    base = Path(persist_path or get_settings().chroma_db_path).resolve()
    base.mkdir(parents=True, exist_ok=True)
    db_path = base / "vectors_fallback.sqlite3"
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS vector_chunks (
                chunk_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                document_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                doc_type TEXT NOT NULL,
                page_number INTEGER,
                section_heading TEXT,
                text TEXT NOT NULL,
                embedding_json TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_vc_user ON vector_chunks(user_id, doc_type)")
        conn.commit()
    return db_path


def _cosine_distance(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 1.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 1.0
    sim = max(-1.0, min(1.0, dot / (na * nb)))
    return 1.0 - sim


class _SQLiteUserCollection:
    """Lightweight Chroma-compatible collection interface backed by SQLite."""

    def __init__(self, user_id: int, persist_path: Optional[str] = None):
        self.user_id = str(int(user_id))
        self.name = f"gapfinder_user_{self.user_id}"
        self.db_path = _get_sqlite_vector_db(persist_path)

    def count(self) -> int:
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM vector_chunks WHERE user_id = ?",
                (self.user_id,),
            ).fetchone()
            return int(row[0]) if row else 0


def get_user_collection(user_id: int, persist_path: Optional[str] = None):
    """Return or create the isolated vector collection belonging exclusively to user_id."""
    if HAS_CHROMADB:
        client = _get_chroma_client(persist_path)
        collection_name = f"gapfinder_user_{int(user_id)}"
        return client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine", "user_id": str(user_id)},
        )
    return _SQLiteUserCollection(user_id, persist_path=persist_path)


def add_document_chunks(
    user_id: int,
    chunks: List[DocumentChunk],
    embeddings: Optional[List[List[float]]] = None,
    persist_path: Optional[str] = None,
    allow_fallback: Optional[bool] = None,
) -> Tuple[int, str]:
    """Store document chunks and their embeddings in the user's isolated vector partition."""
    if not chunks:
        return 0, "none"

    for chunk in chunks:
        if str(chunk.metadata.get("user_id")) != str(user_id):
            raise ValueError("Cross-user chunk insertion blocked.")

    texts = [c.text for c in chunks]
    embedding_mode = "provided"
    if embeddings is None:
        embeddings, embedding_mode = embed_texts(texts, allow_fallback=allow_fallback)

    if HAS_CHROMADB:
        collection = get_user_collection(user_id, persist_path=persist_path)
        collection.upsert(
            ids=[c.chunk_id for c in chunks],
            documents=texts,
            metadatas=[c.metadata for c in chunks],
            embeddings=embeddings,
        )
        return len(chunks), embedding_mode

    db_path = _get_sqlite_vector_db(persist_path)
    with sqlite3.connect(db_path) as conn:
        for chunk, vec in zip(chunks, embeddings):
            meta = chunk.metadata
            conn.execute(
                """
                INSERT OR REPLACE INTO vector_chunks
                (chunk_id, user_id, document_id, filename, doc_type, page_number, section_heading, text, embedding_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    chunk.chunk_id,
                    str(user_id),
                    str(meta.get("document_id", "")),
                    str(meta.get("filename", "Unknown")),
                    str(meta.get("doc_type", "study_material")),
                    int(meta["page_number"]) if meta.get("page_number") is not None else None,
                    str(meta.get("section_heading", "General")),
                    chunk.text,
                    json.dumps(vec),
                ),
            )
        conn.commit()
    return len(chunks), embedding_mode


def delete_document_chunks(
    user_id: int,
    filename: Optional[str] = None,
    document_id: Optional[int] = None,
    persist_path: Optional[str] = None,
) -> int:
    """Delete chunks belonging to a user's document from vector storage."""
    if HAS_CHROMADB:
        collection = get_user_collection(user_id, persist_path=persist_path)
        where_clauses: List[Dict[str, Any]] = [{"user_id": str(user_id)}]
        if document_id is not None:
            where_clauses.append({"document_id": str(document_id)})
        if filename is not None:
            where_clauses.append({"filename": filename})

        where_filter: Dict[str, Any] = (
            where_clauses[0] if len(where_clauses) == 1 else {"$and": where_clauses}
        )

        existing = collection.get(where=where_filter, include=[])
        ids_to_delete = existing.get("ids") or []
        if ids_to_delete:
            collection.delete(ids=ids_to_delete)
        return len(ids_to_delete)

    db_path = _get_sqlite_vector_db(persist_path)
    sql = "DELETE FROM vector_chunks WHERE user_id = ?"
    params: List[Any] = [str(user_id)]
    if document_id is not None:
        sql += " AND document_id = ?"
        params.append(str(document_id))
    if filename is not None:
        sql += " AND filename = ?"
        params.append(filename)
    with sqlite3.connect(db_path) as conn:
        cur = conn.execute(sql, params)
        conn.commit()
        return cur.rowcount


def retrieve_relevant_chunks(
    user_id: int,
    query: str,
    top_k: int = 4,
    document_type: Optional[str] = None,
    persist_path: Optional[str] = None,
    allow_fallback: Optional[bool] = None,
) -> Tuple[List[Dict[str, Any]], str]:
    """Retrieve top_k relevant chunks for a user, strictly filtered by user_id and optional doc_type."""
    if HAS_CHROMADB:
        collection = get_user_collection(user_id, persist_path=persist_path)
        total_count = collection.count()
        if total_count == 0:
            return [], "empty_collection"

        query_vec, embedding_mode = embed_query(query, allow_fallback=allow_fallback)

        where_clauses: List[Dict[str, Any]] = [{"user_id": str(user_id)}]
        if document_type:
            where_clauses.append({"doc_type": document_type})

        where_filter: Dict[str, Any] = (
            where_clauses[0] if len(where_clauses) == 1 else {"$and": where_clauses}
        )

        matching = collection.get(where=where_filter, include=[])
        available = len(matching.get("ids") or [])
        if available == 0:
            return [], embedding_mode

        n_results = min(max(1, top_k), available)
        results = collection.query(
            query_embeddings=[query_vec],
            n_results=n_results,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        docs = (results.get("documents") or [[]])[0]
        metas = (results.get("metadatas") or [[]])[0]
        dists = (results.get("distances") or [[]])[0]

        chunks_out: List[Dict[str, Any]] = []
        for text, meta, dist in zip(docs, metas, dists):
            if str(meta.get("user_id")) != str(user_id):
                continue
            distance_val = float(dist) if dist is not None else 1.0
            similarity_val = round(max(0.0, min(1.0, 1.0 - distance_val)), 4)
            chunks_out.append(
                {
                    "chunk_id": meta.get("chunk_id", ""),
                    "text": text,
                    "filename": meta.get("filename", "Unknown"),
                    "doc_type": meta.get("doc_type", "study_material"),
                    "page_number": meta.get("page_number"),
                    "section_heading": meta.get("section_heading", "General"),
                    "distance": round(distance_val, 4),
                    "similarity": similarity_val,
                }
            )
        return chunks_out, embedding_mode

    db_path = _get_sqlite_vector_db(persist_path)
    with sqlite3.connect(db_path) as conn:
        sql = "SELECT chunk_id, filename, doc_type, page_number, section_heading, text, embedding_json FROM vector_chunks WHERE user_id = ?"
        params: List[Any] = [str(user_id)]
        if document_type:
            sql += " AND doc_type = ?"
            params.append(document_type)
        rows = conn.execute(sql, params).fetchall()

    if not rows:
        return [], "empty_collection"

    query_vec, embedding_mode = embed_query(query, allow_fallback=allow_fallback)
    scored: List[Tuple[float, Dict[str, Any]]] = []
    for chunk_id, fname, dtype, pnum, shead, text, emb_json in rows:
        vec = json.loads(emb_json)
        dist = _cosine_distance(query_vec, vec)
        sim = round(max(0.0, min(1.0, 1.0 - dist)), 4)
        scored.append(
            (
                dist,
                {
                    "chunk_id": chunk_id,
                    "text": text,
                    "filename": fname,
                    "doc_type": dtype,
                    "page_number": pnum,
                    "section_heading": shead or "General",
                    "distance": round(dist, 4),
                    "similarity": sim,
                },
            )
        )
    scored.sort(key=lambda pair: pair[0])
    return [item for _, item in scored[: max(1, top_k)]], embedding_mode


def get_chunks_by_doc_type(
    user_id: int,
    doc_type: str,
    limit: int = 40,
    persist_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Fetch stored chunks for a user filtered by document_type (used for syllabus/past paper extraction)."""
    if HAS_CHROMADB:
        collection = get_user_collection(user_id, persist_path=persist_path)
        if collection.count() == 0:
            return []

        res = collection.get(
            where={"$and": [{"user_id": str(user_id)}, {"doc_type": doc_type}]},
            limit=limit,
            include=["documents", "metadatas"],
        )
        docs = res.get("documents") or []
        metas = res.get("metadatas") or []
        items: List[Dict[str, Any]] = []
        for text, meta in zip(docs, metas):
            if str(meta.get("user_id")) != str(user_id):
                continue
            items.append(
                {
                    "chunk_id": meta.get("chunk_id", ""),
                    "text": text,
                    "filename": meta.get("filename", "Unknown"),
                    "doc_type": meta.get("doc_type", doc_type),
                    "page_number": meta.get("page_number"),
                    "section_heading": meta.get("section_heading", "General"),
                }
            )
        items.sort(key=lambda x: (x["filename"], x.get("page_number") or 0))
        return items

    db_path = _get_sqlite_vector_db(persist_path)
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT chunk_id, filename, doc_type, page_number, section_heading, text
            FROM vector_chunks
            WHERE user_id = ? AND doc_type = ?
            ORDER BY filename ASC, page_number ASC
            LIMIT ?
            """,
            (str(user_id), doc_type, limit),
        ).fetchall()
    return [
        {
            "chunk_id": r[0],
            "text": r[5],
            "filename": r[1],
            "doc_type": r[2],
            "page_number": r[3],
            "section_heading": r[4] or "General",
        }
        for r in rows
    ]
