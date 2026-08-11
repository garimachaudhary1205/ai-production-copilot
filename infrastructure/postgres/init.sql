-- Postgres bootstrap for the AI Copilot stack.
-- Runs once, on first container start, via /docker-entrypoint-initdb.d/.
-- Enables pgvector and creates the RAG + demo-domain tables the app graduates to
-- when it moves off the in-memory store.

-- ---------------------------------------------------------------------------
-- Extensions
-- ---------------------------------------------------------------------------
CREATE EXTENSION IF NOT EXISTS vector;

-- ---------------------------------------------------------------------------
-- RAG: document chunks with embeddings
-- ---------------------------------------------------------------------------
-- 1536 dims matches common embedding models (e.g. text-embedding-3-small).
-- Adjust the dimension to match whatever embedder the ai-service uses.
CREATE TABLE IF NOT EXISTS doc_chunks (
    id          BIGSERIAL PRIMARY KEY,
    doc_id      TEXT        NOT NULL,
    source      TEXT,
    chunk_index INTEGER     NOT NULL DEFAULT 0,
    content     TEXT        NOT NULL,
    metadata    JSONB       NOT NULL DEFAULT '{}'::jsonb,
    embedding   vector(1536),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Approximate-nearest-neighbour index for cosine similarity search.
-- ivfflat requires ANALYZE + data before it is effective; safe to create empty.
CREATE INDEX IF NOT EXISTS doc_chunks_embedding_idx
    ON doc_chunks
    USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 100);

CREATE INDEX IF NOT EXISTS doc_chunks_doc_id_idx ON doc_chunks (doc_id);

-- ---------------------------------------------------------------------------
-- Demo domain: payments (the sample system the copilot investigates)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS payments (
    id           BIGSERIAL PRIMARY KEY,
    payment_ref  TEXT        NOT NULL UNIQUE,
    user_id      TEXT        NOT NULL,
    amount_cents BIGINT      NOT NULL,
    currency     TEXT        NOT NULL DEFAULT 'USD',
    status       TEXT        NOT NULL DEFAULT 'pending',
    provider     TEXT,
    error_code   TEXT,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS payments_status_idx     ON payments (status);
CREATE INDEX IF NOT EXISTS payments_created_at_idx ON payments (created_at);
CREATE INDEX IF NOT EXISTS payments_user_id_idx    ON payments (user_id);

-- A little seed data so the demo queries return something interesting.
INSERT INTO payments (payment_ref, user_id, amount_cents, currency, status, provider, error_code)
VALUES
    ('pay_1001', 'user_a', 4999, 'USD', 'succeeded', 'stripe', NULL),
    ('pay_1002', 'user_b', 12000, 'USD', 'failed',    'stripe', 'card_declined'),
    ('pay_1003', 'user_c', 2500, 'EUR', 'pending',    'adyen',  NULL)
ON CONFLICT (payment_ref) DO NOTHING;
