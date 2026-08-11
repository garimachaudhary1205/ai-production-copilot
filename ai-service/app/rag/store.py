"""Hybrid retrieval over the docs knowledge base.

Pure-Python so the demo runs with no heavy ML deps. It implements the real
production shape: chunk -> index -> (vector search + keyword search) -> fuse -> rerank.

- Vector search: TF-IDF cosine similarity (a real sparse embedding).
- Keyword search: BM25.
- Fusion: min-max normalize each signal, weighted sum.
- Rerank: boost candidates whose text contains the query as a contiguous phrase.

Swap `_embed`/`_vector_scores` for dense embeddings (Voyage/OpenAI) and the index
for pgvector to productionize — the interface stays the same.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Tuple

_TOKEN_RE = re.compile(r"[a-z0-9_]+")


def _tokenize(text: str) -> List[str]:
    return _TOKEN_RE.findall(text.lower())


@dataclass
class Chunk:
    doc: str          # source filename
    heading: str      # nearest markdown heading
    text: str
    tokens: List[str] = field(default_factory=list)

    @property
    def citation(self) -> str:
        return f"{self.doc}#{self.heading}" if self.heading else self.doc


def _chunk_markdown(doc_name: str, content: str) -> List[Chunk]:
    """Split a markdown doc into chunks at headings, keeping the heading as context."""
    chunks: List[Chunk] = []
    heading = ""
    buf: List[str] = []

    def flush() -> None:
        body = "\n".join(buf).strip()
        if body:
            chunks.append(Chunk(doc=doc_name, heading=heading, text=body))

    for line in content.splitlines():
        if line.startswith("#"):
            flush()
            buf = []
            heading = line.lstrip("#").strip()
        else:
            buf.append(line)
    flush()
    return chunks


class HybridRetriever:
    def __init__(self) -> None:
        self.chunks: List[Chunk] = []
        self._df: Dict[str, int] = {}       # document frequency per term
        self._idf: Dict[str, float] = {}
        self._avg_len: float = 0.0

    # ---- indexing -------------------------------------------------------
    def ingest_dir(self, docs_dir: Path) -> "HybridRetriever":
        for path in sorted(docs_dir.glob("*.md")):
            self.chunks.extend(_chunk_markdown(path.name, path.read_text()))
        self._build_index()
        return self

    def _build_index(self) -> None:
        self._df = {}
        total_len = 0
        for c in self.chunks:
            c.tokens = _tokenize(c.text + " " + c.heading)
            total_len += len(c.tokens)
            for term in set(c.tokens):
                self._df[term] = self._df.get(term, 0) + 1
        n = max(1, len(self.chunks))
        self._avg_len = total_len / n
        # Smoothed idf, shared by both the TF-IDF vectors and BM25.
        self._idf = {t: math.log(1 + (n - df + 0.5) / (df + 0.5)) for t, df in self._df.items()}

    # ---- scoring --------------------------------------------------------
    def _tfidf_vector(self, tokens: List[str]) -> Dict[str, float]:
        tf: Dict[str, float] = {}
        for t in tokens:
            tf[t] = tf.get(t, 0.0) + 1.0
        return {t: (1 + math.log(f)) * self._idf.get(t, 0.0) for t, f in tf.items()}

    @staticmethod
    def _cosine(a: Dict[str, float], b: Dict[str, float]) -> float:
        if not a or not b:
            return 0.0
        common = set(a) & set(b)
        dot = sum(a[t] * b[t] for t in common)
        na = math.sqrt(sum(v * v for v in a.values()))
        nb = math.sqrt(sum(v * v for v in b.values()))
        return dot / (na * nb) if na and nb else 0.0

    def _bm25(self, q_tokens: List[str], c: Chunk, k1: float = 1.5, b: float = 0.75) -> float:
        score = 0.0
        c_len = len(c.tokens)
        counts: Dict[str, int] = {}
        for t in c.tokens:
            counts[t] = counts.get(t, 0) + 1
        for t in set(q_tokens):
            if t not in counts:
                continue
            idf = self._idf.get(t, 0.0)
            freq = counts[t]
            denom = freq + k1 * (1 - b + b * c_len / (self._avg_len or 1))
            score += idf * (freq * (k1 + 1)) / (denom or 1)
        return score

    @staticmethod
    def _normalize(scores: List[float]) -> List[float]:
        if not scores:
            return scores
        lo, hi = min(scores), max(scores)
        if hi - lo < 1e-9:
            return [0.0 for _ in scores]
        return [(s - lo) / (hi - lo) for s in scores]

    def search(self, query: str, k: int = 4, alpha: float = 0.5) -> List[Tuple[Chunk, float]]:
        """Return top-k (chunk, fused_score). alpha weights vector vs keyword."""
        if not self.chunks:
            return []
        q_tokens = _tokenize(query)
        q_vec = self._tfidf_vector(q_tokens)

        vec_scores = [self._cosine(q_vec, self._tfidf_vector(c.tokens)) for c in self.chunks]
        kw_scores = [self._bm25(q_tokens, c) for c in self.chunks]
        vec_n = self._normalize(vec_scores)
        kw_n = self._normalize(kw_scores)

        fused: List[Tuple[int, float]] = []
        q_lower = query.lower()
        for i, c in enumerate(self.chunks):
            score = alpha * vec_n[i] + (1 - alpha) * kw_n[i]
            # Rerank: contiguous-phrase overlap is a strong precision signal.
            if len(q_lower) > 3 and q_lower in c.text.lower():
                score += 0.15
            fused.append((i, score))

        fused.sort(key=lambda x: x[1], reverse=True)
        return [(self.chunks[i], round(s, 4)) for i, s in fused[:k] if s > 0]
