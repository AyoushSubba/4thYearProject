CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS policy_chunks (
    chunk_id        TEXT PRIMARY KEY,
    document_id     TEXT NOT NULL,
    source_title    TEXT NOT NULL,
    url             TEXT NOT NULL,
    page_number     INTEGER,
    clause_id       TEXT NOT NULL,
    all_clauses     TEXT[] DEFAULT '{}',
    effective_date  TEXT,
    status          TEXT NOT NULL CHECK (status IN ('current', 'superseded')),
    code_tags       TEXT[] DEFAULT '{}',
    content         TEXT NOT NULL,
    embedding       vector(384),
    tsv             tsvector GENERATED ALWAYS AS (--automatically generate tsvector for full-text (clause_id+ source_title+content)...
                        to_tsvector('english', coalesce(clause_id, '') || ' ' || coalesce(source_title, '') || ' ' || content)
                    ) STORED
);
--tsbector is a data type in postgres that is used for full-text search.
--coalesce: replace null values with empty string to avoid nulls in tsvector generation..

CREATE INDEX IF NOT EXISTS idx_policy_chunks_tsv ON policy_chunks USING GIN (tsv);
CREATE INDEX IF NOT EXISTS idx_policy_chunks_tags ON policy_chunks USING GIN (code_tags);
CREATE INDEX IF NOT EXISTS idx_policy_chunks_emb ON policy_chunks USING hnsw (embedding vector_cosine_ops);