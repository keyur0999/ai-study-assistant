"""Embedding service supporting Gemini, OpenAI, and deterministic local fallback."""

from __future__ import annotations

import hashlib
import logging
import math
import re
from collections import Counter
from typing import Sequence

import httpx
import numpy as np

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-zA-Z0-9]+")
_STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
        "has", "have", "in", "is", "it", "its", "of", "on", "or", "that",
        "the", "this", "to", "was", "were", "will", "with", "what", "when",
        "where", "which", "who", "why", "how", "does", "did", "do", "can",
        "could", "would", "should", "about", "into", "over", "after", "before",
    }
)
LOCAL_DIM = 512


def _stem_token(token: str) -> str:
    """Lightweight suffix normalization so plurals/gerunds align locally."""
    t = token.lower()
    if len(t) > 5 and t.endswith("ies"):
        return t[:-3] + "y"
    if len(t) > 5 and t.endswith("ing"):
        return t[:-3]
    if len(t) > 4 and t.endswith("ed"):
        return t[:-2]
    if len(t) > 4 and t.endswith("es"):
        return t[:-2]
    if len(t) > 3 and t.endswith("s") and not t.endswith("ss"):
        return t[:-1]
    return t


def _local_embed_text(text: str, dim: int = LOCAL_DIM) -> list[float]:
    """Deterministic signed feature-hashing vector with unigrams, bigrams, and char trigrams.

    Gives solid local semantic-lexical retrieval inside ChromaDB/NumPy when no
    external embedding API key is configured. Vectors are L2-normalized so dot
    product equals cosine similarity.
    """
    raw_tokens = [_stem_token(t) for t in _TOKEN_RE.findall(text.lower())]
    content_tokens = [t for t in raw_tokens if len(t) >= 2 and t not in _STOPWORDS]
    if not content_tokens:
        content_tokens = [t for t in raw_tokens if len(t) >= 1]
    if not content_tokens:
        return [0.0] * dim

    features: Counter[str] = Counter()
    for tok in content_tokens:
        features[f"u:{tok}"] += 1.5
        # Character trigrams help match morphology and slight spelling variants
        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                features[f"c:{tok[i:i+3]}"] += 0.35
    for i in range(len(content_tokens) - 1):
        features[f"b:{content_tokens[i]}_{content_tokens[i+1]}"] += 1.0

    vec = np.zeros(dim, dtype=np.float32)
    for feat, weight in features.items():
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        h = int.from_bytes(digest, "little")
        idx = h % dim
        sign = 1.0 if ((h >> 1) & 1) == 0 else -1.0
        # Sublinear TF scaling prevents repeated boilerplate terms dominating
        vec[idx] += sign * (1.0 + math.log(weight))

    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    return vec.tolist()


class EmbeddingService:
    """Produces consistent normalized vectors for document chunks and queries."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @property
    def provider(self) -> str:
        return self.settings.effective_embedding_provider()

    def embed_texts(self, texts: Sequence[str], *, is_query: bool = False) -> list[list[float]]:
        if not texts:
            return []
        provider = self.provider
        try:
            if provider == "gemini":
                return self._embed_gemini(texts, is_query=is_query)
            if provider == "openai":
                return self._embed_openai(texts)
        except Exception as exc:
            logger.warning(
                "External embedding provider '%s' failed (%s); falling back to local embeddings.",
                provider,
                exc,
            )
        return [_local_embed_text(t) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        return self.embed_texts([query], is_query=True)[0]

    def _embed_gemini(self, texts: Sequence[str], *, is_query: bool) -> list[list[float]]:
        model = self.settings.gemini_embedding_model
        key = self.settings.gemini_api_key.strip()
        task_type = "RETRIEVAL_QUERY" if is_query else "RETRIEVAL_DOCUMENT"
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:batchEmbedContents?key={key}"
        )
        results: list[list[float]] = []
        # Gemini batch endpoint supports up to 100 items per call
        for start in range(0, len(texts), 50):
            batch = texts[start : start + 50]
            payload = {
                "requests": [
                    {
                        "model": f"models/{model}",
                        "content": {"parts": [{"text": t[:6000]}]},
                        "taskType": task_type,
                    }
                    for t in batch
                ]
            }
            with httpx.Client(timeout=30.0) as client:
                resp = client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()
            for emb in data["embeddings"]:
                results.append(self._normalize(emb["values"]))
        return results

    def _embed_openai(self, texts: Sequence[str]) -> list[list[float]]:
        model = self.settings.openai_embedding_model
        key = self.settings.openai_api_key.strip()
        url = "https://api.openai.com/v1/embeddings"
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        results: list[list[float]] = []
        for start in range(0, len(texts), 64):
            batch = [t[:8000] for t in texts[start : start + 64]]
            with httpx.Client(timeout=30.0) as client:
                resp = client.post(url, headers=headers, json={"model": model, "input": batch})
                resp.raise_for_status()
                data = resp.json()
            items = sorted(data["data"], key=lambda item: item["index"])
            for item in items:
                results.append(self._normalize(item["embedding"]))
        return results

    @staticmethod
    def _normalize(values: list[float]) -> list[float]:
        arr = np.asarray(values, dtype=np.float32)
        norm = float(np.linalg.norm(arr))
        if norm > 0:
            arr /= norm
        return arr.tolist()
