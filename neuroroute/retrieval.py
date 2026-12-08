"""FAISS-backed lightweight knowledge base with citations."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from pathlib import Path

import numpy as np

try:
    import faiss  # type: ignore
except Exception:  # noqa: BLE001 - handle DLL/AppControl load errors gracefully
    faiss = None

from neuroroute.schemas import RetrievalHit, RetrievalResult

logger = logging.getLogger(__name__)


class _NumpyFlatIPIndex:
    """Exact inner-product fallback index when FAISS native DLLs cannot load."""

    def __init__(self, dim: int) -> None:
        self.dim = dim
        self._vectors: np.ndarray | None = None

    def add(self, vectors: np.ndarray) -> None:
        arr = np.asarray(vectors, dtype=np.float32)
        self._vectors = arr if self._vectors is None else np.vstack([self._vectors, arr])

    def search(self, query: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
        if self._vectors is None or len(self._vectors) == 0:
            return np.zeros((1, 0), dtype=np.float32), np.zeros((1, 0), dtype=np.int64)
        scores = np.dot(self._vectors, query.reshape(-1))
        top_idx = np.argsort(-scores)[:k]
        top_scores = scores[top_idx]
        return top_scores.reshape(1, -1).astype(np.float32), top_idx.reshape(1, -1).astype(np.int64)

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


class LocalDenseEmbedder:
    """Zero-download deterministic L2-normalized dense embedder for FAISS."""

    def __init__(self, dim: int = 256) -> None:
        self.dim = dim

    def embed_text(self, text: str) -> np.ndarray:
        vec = np.zeros(self.dim, dtype=np.float32)
        lowered = text.lower()
        tokens = _TOKEN_RE.findall(lowered)

        # Word unigrams and bigrams
        features: list[tuple[str, float]] = []
        for tok in tokens:
            features.append((f"w:{tok}", 1.5))
        for i in range(len(tokens) - 1):
            features.append((f"b:{tokens[i]}_{tokens[i + 1]}", 1.2))

        # Character 3-grams for partial/morphological matching
        compact = re.sub(r"\s+", " ", lowered).strip()
        for i in range(max(0, len(compact) - 2)):
            features.append((f"c:{compact[i:i + 3]}", 0.35))

        for feat, weight in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self.dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign * weight

        norm = float(np.linalg.norm(vec))
        if norm > 0.0:
            vec /= norm
        return vec

    def embed_batch(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        return np.vstack([self.embed_text(t) for t in texts]).astype(np.float32)


class KnowledgeBase:
    """Curated demonstration knowledge base indexed with FAISS IndexFlatIP."""

    def __init__(self, kb_path: Path | str, embedder: LocalDenseEmbedder | None = None) -> None:
        self.kb_path = Path(kb_path)
        self.embedder = embedder or LocalDenseEmbedder()
        self._docs: list[dict] = []
        self._index = None
        self._backend: str = "faiss" if faiss is not None else "numpy"
        self._load_error: str | None = None
        self._initialized = False

    def _ensure_loaded(self) -> None:
        if self._initialized:
            return
        self._initialized = True
        if not self.kb_path.exists():
            self._load_error = f"Knowledge base file not found: {self.kb_path}"
            return
        try:
            raw = json.loads(self.kb_path.read_text(encoding="utf-8"))
            if not isinstance(raw, list) or not raw:
                self._load_error = "Knowledge base is empty or malformed."
                return
            self._docs = raw
            corpus = [
                f"{d.get('title', '')} {' '.join(d.get('tags', []))} {d.get('content', '')}"
                for d in self._docs
            ]
            embeddings = self.embedder.embed_batch(corpus)
            if faiss is not None:
                index = faiss.IndexFlatIP(self.embedder.dim)
                self._backend = "faiss"
            else:
                logger.warning("FAISS unavailable; using exact NumPy inner-product index fallback.")
                index = _NumpyFlatIPIndex(self.embedder.dim)
                self._backend = "numpy"
            index.add(embeddings)
            self._index = index
        except Exception as exc:  # noqa: BLE001
            self._load_error = f"Failed to initialize knowledge base: {exc}"
            self._docs = []
            self._index = None

    def search(self, query: str, top_k: int = 3, min_score: float = 0.12) -> RetrievalResult:
        """Retrieve top-k relevant documents with cosine similarity scores."""
        start = time.perf_counter()
        self._ensure_loaded()

        if self._load_error or self._index is None or not self._docs:
            return RetrievalResult(
                query=query,
                hits=[],
                top_score=0.0,
                latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
                error=self._load_error or "Knowledge base index unavailable.",
            )

        q_vec = self.embedder.embed_text(query).reshape(1, -1)
        k = min(top_k, len(self._docs))
        scores, indices = self._index.search(q_vec, k)

        hits: list[RetrievalHit] = []
        for raw_score, idx in zip(scores[0], indices[0]):
            if idx < 0 or idx >= len(self._docs):
                continue
            # Clamp cosine similarity to [0, 1] for downstream scoring
            score = max(0.0, min(1.0, float(raw_score)))
            if score < min_score:
                continue
            doc = self._docs[int(idx)]
            hits.append(
                RetrievalHit(
                    doc_id=str(doc["doc_id"]),
                    title=str(doc["title"]),
                    content=str(doc["content"]),
                    citation=str(doc["citation"]),
                    score=round(score, 4),
                    tags=list(doc.get("tags", [])),
                )
            )

        top_score = hits[0].score if hits else 0.0
        return RetrievalResult(
            query=query,
            hits=hits,
            top_score=top_score,
            latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
        )
