"""Embedding generation via Google GenAI SDK with explicit dev fallback option."""

import hashlib
import math
import time
from typing import List, Tuple

from google import genai

from backend.config import get_settings


class EmbeddingError(Exception):
    """Raised when embeddings cannot be generated."""


def _local_deterministic_embedding(text: str, dim: int = 256) -> List[float]:
    """Explicitly labeled local hashed n-gram embedding for offline tests/dev fallback only."""
    vec = [0.0] * dim
    normalized = text.lower()
    tokens = normalized.split()
    features = tokens + [normalized[i : i + 3] for i in range(max(0, len(normalized) - 2))]
    if not features:
        return vec
    for feat in features:
        digest = hashlib.sha256(feat.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:2], "big") % dim
        sign = 1.0 if (digest[2] & 1) == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec


def embed_texts(texts: List[str], allow_fallback: bool | None = None) -> Tuple[List[List[float]], str]:
    """Generate vector embeddings for a batch of texts.

    Returns (embeddings, embedding_mode) where embedding_mode is 'gemini' or 'local_dev_fallback'.
    """
    if not texts:
        return [], "none"

    settings = get_settings()
    use_fallback = settings.allow_local_embedding_fallback if allow_fallback is None else allow_fallback

    if not settings.has_gemini_key:
        if use_fallback:
            return [_local_deterministic_embedding(t) for t in texts], "local_dev_fallback"
        raise EmbeddingError(
            "GEMINI_API_KEY is missing or not configured. "
            "Configure a valid GEMINI_API_KEY in .env (or set ALLOW_LOCAL_EMBEDDING_FALLBACK=true for local offline development)."
        )

    client = genai.Client(api_key=settings.gemini_api_key)
    embed_models = list(dict.fromkeys([settings.gemini_embedding_model, "gemini-embedding-001"]))
    all_embeddings: List[List[float]] = []
    batch_size = 50

    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        last_exc: Exception | None = None
        for emb_model in embed_models:
            for attempt in range(3):
                try:
                    response = client.models.embed_content(
                        model=emb_model,
                        contents=batch,
                    )
                    for emb in response.embeddings:
                        all_embeddings.append(list(emb.values))
                    last_exc = None
                    break
                except Exception as exc:
                    last_exc = exc
                    if "404" in str(exc) or "NOT_FOUND" in str(exc):
                        break
                    if attempt < 2:
                        time.sleep(1.5 * (attempt + 1))
            if last_exc is None:
                break

        if last_exc is not None:
            if use_fallback:
                return [_local_deterministic_embedding(t) for t in texts], "local_dev_fallback"
            raise EmbeddingError(f"Gemini embedding request failed: {last_exc}") from last_exc

    return all_embeddings, "gemini"


def embed_query(query: str, allow_fallback: bool | None = None) -> Tuple[List[float], str]:
    """Generate an embedding vector for a single search query."""
    vectors, mode = embed_texts([query], allow_fallback=allow_fallback)
    if not vectors:
        raise EmbeddingError("Failed to generate query embedding.")
    return vectors[0], mode
