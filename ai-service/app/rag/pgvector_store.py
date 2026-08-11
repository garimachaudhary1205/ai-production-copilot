"""Optional pgvector-backed retriever.

If DATABASE_URL is set, docs are chunked, embedded, and stored in a Postgres
`doc_chunks` table, then retrieved via vector similarity — the same interface as the
in-memory HybridRetriever (`.chunks` list + `.search(query, k) -> [(Chunk, score)]`),
so nothing else in the app changes.

Embeddings: to stay self-contained (no guaranteed embeddings API / heavy ML deps),
each chunk is turned into a fixed-length dense vector via **feature hashing** of its
TF-weighted tokens (a.k.a. the hashing trick — a legitimate, deterministic embedding).
That vector is stored in a pgvector `vector(N)` column and queried with the cosine
distance operator `<=>`, so retrieval is real in-database vector search.

If the `vector` extension is unavailable, we fall back to storing the vector as a
float array in a JSONB column and rank in Python — still a Postgres-backed store,
just without the ANN operator. Either way the default path (no DATABASE_URL) is
untouched: `build_retriever` returns the in-memory HybridRetriever.
"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Dict, List, Tuple

from .store import Chunk, HybridRetriever, _chunk_markdown, _tokenize

_DIM = 256


def _embed(tokens: List[str]) -> List[float]:
    """Feature-hash TF-weighted tokens into a unit-normalized dense vector."""
    vec = [0.0] * _DIM
    tf: Dict[str, float] = {}
    for t in tokens:
        tf[t] = tf.get(t, 0.0) + 1.0
    for term, freq in tf.items():
        h = int(hashlib.md5(term.encode()).hexdigest(), 16)
        idx = h % _DIM
        sign = 1.0 if (h >> 8) & 1 else -1.0
        vec[idx] += sign * (1.0 + math.log(freq))
    norm = math.sqrt(sum(v * v for v in vec))
    if norm:
        vec = [v / norm for v in vec]
    return vec


def _to_pgvector(vec: List[float]) -> str:
    return "[" + ",".join(f"{v:.6f}" for v in vec) + "]"


class PgVectorRetriever:
    """Postgres/pgvector store exposing the same interface as HybridRetriever."""

    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        self.chunks: List[Chunk] = []
        self._use_vector = False  # True once the pgvector extension is confirmed

    # ---- indexing -------------------------------------------------------
    def ingest_dir(self, docs_dir: Path) -> "PgVectorRetriever":
        import psycopg

        for path in sorted(docs_dir.glob("*.md")):
            self.chunks.extend(_chunk_markdown(path.name, path.read_text()))
        for c in self.chunks:
            c.tokens = _tokenize(c.text + " " + c.heading)

        with psycopg.connect(self.dsn) as conn:
            with conn.cursor() as cur:
                try:
                    cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
                    self._use_vector = True
                except Exception:
                    self._use_vector = False
                conn.commit()

                cur.execute("DROP TABLE IF EXISTS doc_chunks")
                if self._use_vector:
                    cur.execute(
                        f"CREATE TABLE doc_chunks (id serial PRIMARY KEY, doc text, "
                        f"heading text, body text, embedding vector({_DIM}))"
                    )
                else:
                    cur.execute(
                        "CREATE TABLE doc_chunks (id serial PRIMARY KEY, doc text, "
                        "heading text, body text, embedding jsonb)"
                    )
                for c in self.chunks:
                    emb = _embed(c.tokens)
                    if self._use_vector:
                        cur.execute(
                            "INSERT INTO doc_chunks (doc, heading, body, embedding) "
                            "VALUES (%s, %s, %s, %s)",
                            (c.doc, c.heading, c.text, _to_pgvector(emb)),
                        )
                    else:
                        import json
                        cur.execute(
                            "INSERT INTO doc_chunks (doc, heading, body, embedding) "
                            "VALUES (%s, %s, %s, %s)",
                            (c.doc, c.heading, c.text, json.dumps(emb)),
                        )
                conn.commit()
        return self

    # ---- retrieval ------------------------------------------------------
    def search(self, query: str, k: int = 4, alpha: float = 0.5) -> List[Tuple[Chunk, float]]:
        import psycopg

        q_emb = _embed(_tokenize(query))
        with psycopg.connect(self.dsn) as conn:
            with conn.cursor() as cur:
                if self._use_vector:
                    # Cosine distance operator; similarity = 1 - distance.
                    cur.execute(
                        "SELECT doc, heading, body, 1 - (embedding <=> %s::vector) AS score "
                        "FROM doc_chunks ORDER BY embedding <=> %s::vector LIMIT %s",
                        (_to_pgvector(q_emb), _to_pgvector(q_emb), k),
                    )
                    rows = cur.fetchall()
                    return [
                        (Chunk(doc=d, heading=h, text=b), round(float(s), 4))
                        for d, h, b, s in rows if s and s > 0
                    ]
                # JSONB fallback: pull all, cosine-rank in Python.
                import json
                cur.execute("SELECT doc, heading, body, embedding FROM doc_chunks")
                scored = []
                for d, h, b, emb in cur.fetchall():
                    vec = emb if isinstance(emb, list) else json.loads(emb)
                    score = sum(a * c for a, c in zip(q_emb, vec))
                    if score > 0:
                        scored.append((Chunk(doc=d, heading=h, text=b), round(float(score), 4)))
                scored.sort(key=lambda x: x[1], reverse=True)
                return scored[:k]


def build_retriever(docs_dir: Path):
    """Return a pgvector retriever if DATABASE_URL is set & reachable, else the in-memory one.

    Any failure to connect/import degrades gracefully to the default HybridRetriever, so
    the offline demo and the test suite are never affected.
    """
    from .. import config

    if config.DATABASE_URL:
        try:
            import psycopg  # noqa: F401
            return PgVectorRetriever(config.DATABASE_URL).ingest_dir(docs_dir)
        except Exception as exc:  # pragma: no cover - depends on external Postgres
            import sys
            print(f"[rag] pgvector unavailable ({exc}); using in-memory retriever", file=sys.stderr)
    return HybridRetriever().ingest_dir(docs_dir)
